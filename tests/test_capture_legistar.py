"""capture_legistar.py keeps every version, marks removals, and detects tampering."""

import importlib.util
import json
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "capture_legistar", Path(__file__).resolve().parents[1] / "scripts" / "capture_legistar.py"
)
cap = importlib.util.module_from_spec(spec)
sys.modules["capture_legistar"] = cap  # dataclasses look the module up by name
spec.loader.exec_module(cap)


class FakeLegistar:
    """Answers the API paths the capture asks for from an editable dict."""

    def __init__(self):
        self.event = {"EventId": 1, "EventDate": "2026-12-08T00:00:00", "EventBodyName": "City Council",
                      "EventMinutesFile": None}
        self.items = [
            {"EventItemId": 10, "EventItemEventId": 1, "EventItemMatterId": 100, "EventItemTitle": "Item A"},
            {"EventItemId": 11, "EventItemEventId": 1, "EventItemMatterId": 101, "EventItemTitle": "Item B"},
        ]
        self.votes = {10: [], 11: []}

    def __call__(self, url: str):
        path = url.replace(cap.API_BASE, "").split("?")[0]
        if path == "/events":
            body = [self.event]
        elif path == "/events/1/eventitems":
            body = self.items
        elif path.startswith("/eventitems/") and path.endswith("/votes"):
            body = self.votes.get(int(path.split("/")[2]), [])
        elif path.endswith("/histories") or path.endswith("/attachments"):
            body = []
        elif path.startswith("/matters/"):
            body = {"MatterId": int(path.split("/")[2]), "MatterStatusName": "Agenda Ready"}
        else:
            return cap.Response(status=404, body=b"", error="HTTP 404")
        return cap.Response(status=200, body=json.dumps(body).encode(), server_date="2026-12-01T12:00:00Z")


def run(tmp_path, fake):
    return cap.main(["--dir", str(tmp_path), "--since", "2026-12-01", "--until", "2026-12-31"], fetch=fake)


def stats(tmp_path):
    return cap.stats(cap.Store(tmp_path))


def test_first_run_stores_every_record_once(tmp_path):
    assert run(tmp_path, FakeLegistar()) == 0
    s = stats(tmp_path)
    assert s["kinds"]["event"]["records"] == 1
    assert s["kinds"]["eventitem"]["records"] == 2
    assert s["kinds"]["matter"]["records"] == 2
    assert s["total_versions"] == 5


def test_unchanged_second_run_adds_no_versions(tmp_path):
    fake = FakeLegistar()
    run(tmp_path, fake)
    run(tmp_path, fake)
    assert stats(tmp_path)["total_versions"] == 5
    assert stats(tmp_path)["runs"] == 2


def test_changed_field_adds_a_version_with_a_diff(tmp_path):
    fake = FakeLegistar()
    run(tmp_path, fake)
    fake.event = dict(fake.event, EventMinutesFile="https://example/minutes.pdf")
    run(tmp_path, fake)
    found = cap.changes(cap.Store(tmp_path), "")
    assert len(found) == 1
    assert found[0]["kind"] == "event"
    assert found[0]["changed"] == {"EventMinutesFile": {"from": None, "to": "https://example/minutes.pdf"}}


def test_item_pulled_from_agenda_is_marked_removed_not_deleted(tmp_path):
    fake = FakeLegistar()
    run(tmp_path, fake)
    fake.items = fake.items[:1]
    run(tmp_path, fake)
    store = cap.Store(tmp_path)
    row = store.db.execute("SELECT removed, versions FROM entities WHERE kind='eventitem' AND key='11'").fetchone()
    assert row == (1, 2)
    first = store.db.execute(
        "SELECT record FROM versions WHERE kind='eventitem' AND key='11' AND seq=1").fetchone()[0]
    assert json.loads(first)["EventItemTitle"] == "Item B"


def test_new_vote_rows_are_captured(tmp_path):
    fake = FakeLegistar()
    run(tmp_path, fake)
    fake.votes[10] = [{"VoteId": 500, "VoteEventItemId": 10, "VotePersonName": "Member", "VoteValueName": "Aye"}]
    run(tmp_path, fake)
    assert stats(tmp_path)["kinds"]["vote"]["records"] == 1


def test_ledger_verifies_and_detects_an_edit(tmp_path):
    run(tmp_path, FakeLegistar())
    ok, _ = cap.verify(cap.Store(tmp_path))
    assert ok
    ledger = next((tmp_path / "ledger").glob("*.ndjson"))
    text = ledger.read_text()
    ledger.write_text(text.replace("Item A", "Item Z", 1))
    ok, msg = cap.verify(cap.Store(tmp_path))
    assert not ok
    assert "hash" in msg


def test_rebuild_from_ledger_matches_and_next_run_writes_nothing(tmp_path):
    fake = FakeLegistar()
    run(tmp_path, fake)
    before = stats(tmp_path)
    (tmp_path / "legistar.sqlite").unlink()  # a fresh machine has only the ledger
    run(tmp_path, fake)
    after = stats(tmp_path)
    assert after["total_versions"] == before["total_versions"]
    assert after["kinds"] == before["kinds"]


def test_api_failure_is_partial_not_silent(tmp_path):
    fake = FakeLegistar()

    def flaky(url):
        if "/votes" in url:
            return cap.Response(status=500, body=b"", error="HTTP 500")
        return fake(url)

    assert run(tmp_path, flaky) == 2
    store = cap.Store(tmp_path)
    status, failed = store.db.execute("SELECT status, failed_requests FROM runs").fetchone()
    assert status == "partial"
    assert failed == 2


def test_run_states_success_then_no_change(tmp_path):
    fake = FakeLegistar()
    assert run(tmp_path, fake) == 0
    assert run(tmp_path, fake) == 0
    store = cap.Store(tmp_path)
    states = [r[0] for r in store.db.execute("SELECT status FROM runs ORDER BY started_at")]
    assert states == ["success", "no_change"]
    assert stats(tmp_path)["runs_ok"] == 2


def test_refused_meeting_list_is_blocked(tmp_path):
    def refused(url):
        return cap.Response(status=403, body=b"", error="HTTP 403")

    assert run(tmp_path, refused) == cap.EXIT_CODES["blocked"] != 0
    status = cap.Store(tmp_path).db.execute("SELECT status FROM runs").fetchone()[0]
    assert status == "blocked"


def test_unreachable_meeting_list_is_failed(tmp_path):
    def down(url):
        return cap.Response(status=500, body=b"", error="HTTP 500")

    assert run(tmp_path, down) == cap.EXIT_CODES["failed"] != 0
    status = cap.Store(tmp_path).db.execute("SELECT status FROM runs").fetchone()[0]
    assert status == "failed"


def test_status_reports_streak_and_last_healthy(tmp_path):
    assert run(tmp_path, FakeLegistar()) == 0

    def refused(url):
        return cap.Response(status=403, body=b"", error="HTTP 403")

    run(tmp_path, refused)
    run(tmp_path, refused)
    st = cap.run_status(cap.Store(tmp_path))
    assert st["state"] == "blocked"
    assert st["healthy"] is False
    assert st["failure_streak"] == 2
    assert st["last_healthy_run"]["status"] == "success"
    assert "HTTP 403" in st["latest_run"]["error"]

    assert run(tmp_path, FakeLegistar()) == 0
    st = cap.run_status(cap.Store(tmp_path))
    assert st["state"] == "no_change" and st["failure_streak"] == 0 and st["healthy"] is True


def test_legacy_ok_counts_as_healthy():
    assert "ok" in cap.HEALTHY_STATUSES
    assert not {"partial", "blocked", "failed"} & cap.HEALTHY_STATUSES
