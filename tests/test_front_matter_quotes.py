"""Front matter keeps a closing quotation mark at the end of a value (Dec. 12, 2026)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_fm", ROOT / "build.py")
build = importlib.util.module_from_spec(_spec)
sys.modules["build_fm"] = build
_spec.loader.exec_module(build)


def test_value_ending_in_quote_keeps_it():
    meta, _ = build.parse_front_matter('---\ndek: staff noting that "overtime use is down."\n---\nbody')
    assert meta["dek"] == 'staff noting that "overtime use is down."'


def test_wrapping_quotes_still_dropped():
    meta, _ = build.parse_front_matter("---\ntitle: \"Quoted title\"\neyebrow: 'Single'\n---\n")
    assert meta["title"] == "Quoted title"
    assert meta["eyebrow"] == "Single"
