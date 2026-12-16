"""Manifest, exclusion, and Cloudflare Pages _headers checks for publish.py."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location(
    "publish_script", ROOT / ".github" / "scripts" / "publish.py"
)
pub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pub)


def test_site_files_excludes_repo_only_paths_and_includes_public_assets():
    files = pub.site_files()
    assert "index.html" in files
    assert "public-data/projects.json" in files
    assert "_headers" in files
    for forbidden in (
        "README.md",
        "AGENTS.md",
        "CLAUDE.md",
        "LICENSE.md",
        "build.py",
        "check_links.py",
        "docs/cloudflare-cutover.md",
        ".github/workflows/publish.yml",
        "data/projects.csv",
        "content/brief-1.md",
        "scripts/pull_legistar.py",
        "tests/test_publish_manifest.py",
    ):
        assert forbidden not in files, f"{forbidden} must not be published"


def test_verify_files_skips_cloudflare_platform_config_files():
    sample = ["index.html", "_headers", "_redirects", "styles.css", "brief/1/index.html"]
    assert pub.verify_files(sample) == ["index.html", "styles.css", "brief/1/index.html"]


def test_cloudflare_headers_file_has_core_security_and_cache_rules():
    headers_path = ROOT / "_headers"
    assert headers_path.is_file()
    text = headers_path.read_text(encoding="utf-8")
    assert "\t" not in text, "_headers should use spaces, not tabs"
    for required in (
        "/*",
        "X-Content-Type-Options: nosniff",
        "Referrer-Policy: strict-origin-when-cross-origin",
        "Strict-Transport-Security:",
        "Permissions-Policy: camera=(), microphone=(), geolocation=()",
        "Content-Security-Policy:",
        "https://thesanjosesource.substack.com",
        "https://static.cloudflareinsights.com",
    ):
        assert required in text, f"Missing {required!r} in _headers"
