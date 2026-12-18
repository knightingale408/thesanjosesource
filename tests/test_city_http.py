"""city_http: one set of headers, one polite retry on a block, then a loud stop."""

import email.message
import importlib.util
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import city_http  # noqa: E402

spec = importlib.util.spec_from_file_location("capture_legistar", ROOT / "scripts" / "capture_legistar.py")
cap = importlib.util.module_from_spec(spec)
sys.modules["capture_legistar"] = cap
spec.loader.exec_module(cap)

URL = "https://sanjose.legistar.com/LegislationDetail.aspx?ID=1&GUID=00000000-0000-0000-0000-000000000000"


def http_error(url, code):
    return urllib.error.HTTPError(url, code, "x", email.message.Message(), io.BytesIO(b"Access Denied"))


class FakeOpen:
    """Stands in for the network: answers each call with the next queued code."""

    def __init__(self, *codes):
        self.codes = list(codes)
        self.calls = []

    def __call__(self, url, sent, timeout, opener):
        self.calls.append((url, dict(sent)))
        code = self.codes.pop(0)
        if code == 200:
            return io.BytesIO(b"ok")
        raise http_error(url, code)


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    city_http.reset()
    sleeps = []
    monkeypatch.setattr(city_http.time, "sleep", sleeps.append)
    yield sleeps
    city_http.reset()


def test_headers_live_in_one_place():
    assert city_http.headers() == {"User-Agent": "Mozilla/5.0"}
    assert city_http.headers("application/json") == {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}


def test_block_then_ok_retries_once_with_same_headers(monkeypatch, quiet):
    fake = FakeOpen(403, 200)
    monkeypatch.setattr(city_http, "_open", fake)
    assert city_http.urlopen(URL, accept="application/json").read() == b"ok"
    assert len(fake.calls) == 2
    assert fake.calls[0] == fake.calls[1]  # same URL, same headers: no other identity
    assert quiet == [city_http.BLOCK_RETRY_DELAY]


def test_block_twice_stops_with_one_plain_line(monkeypatch, quiet):
    fake = FakeOpen(403, 403)
    monkeypatch.setattr(city_http, "_open", fake)
    with pytest.raises(SystemExit) as info:
        city_http.urlopen(URL, accept="application/json")
    exc = info.value
    assert isinstance(exc, city_http.CityBlocked)
    line = str(exc.code)
    assert "\n" not in line
    assert line.startswith("BLOCKED: sanjose.legistar.com answered HTTP 403 (Access Denied)")
    assert "User-Agent: Mozilla/5.0; Accept: application/json" in line
    assert city_http.RUNBOOK in line
    assert len(fake.calls) == 2
    assert quiet == [city_http.BLOCK_RETRY_DELAY]


def test_blocked_host_is_not_asked_again(monkeypatch):
    fake = FakeOpen(403, 403)
    monkeypatch.setattr(city_http, "_open", fake)
    with pytest.raises(city_http.CityBlocked):
        city_http.urlopen(URL)
    with pytest.raises(city_http.CityBlocked) as info:
        city_http.urlopen(URL.replace("ID=1", "ID=2"))
    assert len(fake.calls) == 2
    assert "earlier in this run" in info.value.line


def test_other_errors_pass_through_without_retry(monkeypatch, quiet):
    fake = FakeOpen(404)
    monkeypatch.setattr(city_http, "_open", fake)
    with pytest.raises(urllib.error.HTTPError) as info:
        city_http.urlopen(URL)
    assert info.value.code == 404
    assert len(fake.calls) == 1 and quiet == []


def test_block_is_not_swallowed_by_ordinary_error_handlers(monkeypatch):
    monkeypatch.setattr(city_http, "_open", FakeOpen(403, 403))
    with pytest.raises(SystemExit):
        try:
            city_http.urlopen(URL)
        except (urllib.error.HTTPError, urllib.error.URLError, OSError, Exception):
            pytest.fail("a block must not look like an ordinary error")


def test_every_city_fetcher_uses_the_shared_module():
    """No script that talks to Legistar sets its own User-Agent."""
    offenders = []
    for path in sorted((ROOT / "scripts").glob("*.py")) + sorted((ROOT / "tools").glob("*.py")):
        if path.name == "city_http.py":
            continue
        text = path.read_text(encoding="utf-8")
        if "legistar" not in text.lower():
            continue
        if "User-Agent" in text or "Mozilla/5.0" in text or "urllib.request.urlopen(" in text:
            offenders.append(path.relative_to(ROOT).as_posix())
    assert offenders == []


def test_capture_marks_any_refusal_blocked_and_says_so(tmp_path, capsys):
    """A 403 on a later call (not the meeting list) is still a blocked run, never a success."""

    def fake(url):
        path = url.replace(cap.API_BASE, "").split("?")[0]
        if path == "/events":
            body = [{"EventId": 1, "EventDate": "2026-12-08T00:00:00", "EventBodyName": "City Council"}]
        elif path == "/events/1/eventitems":
            return cap.Response(status=403, body=b"", error="HTTP 403 blocked")
        else:
            body = []
        return cap.Response(status=200, body=json.dumps(body).encode())

    code = cap.main(["--dir", str(tmp_path), "--since", "2026-12-01", "--until", "2026-12-31"], fetch=fake)
    assert code == cap.EXIT_CODES["blocked"]
    status = cap.Store(tmp_path).db.execute("SELECT status FROM runs").fetchone()[0]
    assert status == "blocked"
    err = capsys.readouterr().err
    assert "BLOCKED: webapi.legistar.com answered HTTP 403" in err
    assert "Headers sent: User-Agent: Mozilla/5.0; Accept: application/json, */*" in err


def test_capture_fetch_turns_block_into_403_response(monkeypatch):
    monkeypatch.setattr(city_http, "_open", FakeOpen(403, 403))
    resp = cap.http_fetch(cap.API_BASE + "/events")
    assert resp.status == 403 and "blocked" in resp.error
