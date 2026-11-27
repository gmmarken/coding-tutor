"""Fail if anything that looks like a secret is in the repo (committed or about to be).

The app reads the Anthropic key from the environment (the launcher loads it from the macOS
Keychain), so no key ever belongs in a file here. This test checks every file git would
commit: tracked files plus new files that aren't ignored.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "Anthropic API key": re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    "key assigned in code or config": re.compile(
        r"(ANTHROPIC_API_KEY|api_key)\s*[=:]\s*['\"][A-Za-z0-9_\-]{20,}['\"]"),
    "private key block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
}


def repo_files() -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout
        return [ROOT / f for f in out.splitlines() if f]
    except (OSError, subprocess.CalledProcessError):  # not a git checkout: walk the tree
        skip = {".venv", "data", ".git", "__pycache__", ".pytest_cache"}
        return [p for p in ROOT.rglob("*") if p.is_file() and not skip & set(p.relative_to(ROOT).parts)]


def find_secrets(text: str) -> list[str]:
    return [name for name, pattern in PATTERNS.items() if pattern.search(text)]


def test_no_secrets_in_the_repo():
    hits = []
    for path in repo_files():
        if not path.is_file() or path.suffix in {".duckdb", ".png", ".jpg"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for name in find_secrets(text):
            hits.append(f"{path.relative_to(ROOT)}: {name}")
    assert not hits, "Possible secrets (never commit keys; use the Keychain or env):\n" + "\n".join(hits)


def test_env_files_are_ignored():
    ignored = (ROOT / ".gitignore").read_text().splitlines()
    assert ".env" in ignored


@pytest.mark.parametrize("text, found", [
    ("ANTHROPIC_API_KEY=sk-ant-api03-" + "x" * 40, True),
    ('client = Anthropic(api_key="' + "a" * 32 + '")', True),  # built up so this file stays clean
    ("token = ghp_" + "a" * 36, True),
    ("Set ANTHROPIC_API_KEY or run `ant auth login`", False),
    ('export ANTHROPIC_API_KEY="$key"', False),
    ("security add-generic-password -a \"$USER\" -s coding-tutor-anthropic -w", False),
])
def test_the_detector_itself(text, found):
    assert bool(find_secrets(text)) is found
