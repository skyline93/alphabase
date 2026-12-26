"""
tests/test_version.py -- the release invariants.

A version number that disagrees with itself is a release bug that only shows up
after publishing, so it is checked here instead: one source of truth, a
changelog entry that matches it, and a PEP 440 string.

No network access. Run with:  python -m pytest tests/ -q
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import alphabase

# PEP 440, restricted to the forms this project actually uses: X.Y.Z with an
# optional pre-release or post-release suffix.
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[.-]?(?:a|b|rc|post|dev)\d+)?$")


def _changelog() -> str:
    return (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_version_is_pep440():
    assert VERSION_RE.match(alphabase.__version__), f"not a valid version: {alphabase.__version__}"


def test_pyproject_reads_the_version_from_the_package():
    """The version is declared once. pyproject must not repeat it."""
    with (ROOT / "pyproject.toml").open("rb") as fp:
        project = tomllib.load(fp)["project"]

    assert "version" in project.get("dynamic", []), "version should be dynamic, not hard-coded"
    assert "version" not in project, "pyproject still hard-codes a version"
    # The distribution name carries a suffix: "alphabase" is taken on PyPI by an
    # unrelated project. The import name stays "alphabase" -- this split is
    # deliberate, so a test pins it rather than leaving it to memory.
    assert project["name"] == "alphabase-market"
    assert alphabase.__name__ == "alphabase"


def test_setuptools_resolves_the_same_version():
    with (ROOT / "pyproject.toml").open("rb") as fp:
        dynamic = tomllib.load(fp)["tool"]["setuptools"]["dynamic"]

    assert dynamic["version"] == {"attr": "alphabase.__version__"}


def test_changelog_has_an_entry_for_the_current_version():
    changelog = _changelog()
    heading = f"## [{alphabase.__version__}]"
    assert heading in changelog, f"CHANGELOG.md has no '{heading}' section"


def test_changelog_keeps_an_unreleased_section():
    """Work in progress goes under Unreleased, not into the released section."""
    assert "## [Unreleased]" in _changelog()


def test_changelog_is_ordered_newest_first():
    versions = [int(v) for v in re.findall(r"^## \[(\d+)\.\d+\.\d+\]", _changelog(), re.M)]
    assert versions == sorted(versions, reverse=True), "released versions are not newest-first"


def test_readme_does_not_pin_a_version():
    """A version in the README goes stale; the changelog is the place for it."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert alphabase.__version__ not in readme, "README pins the current version"
