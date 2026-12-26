"""
tests/test_commit_msg.py -- the commit-message validator.

The validator is what makes .claude/rules/commit-messages.md enforceable
instead of aspirational, so it gets tested like any other rule in the project.

No network access. Run with:  python -m pytest tests/ -q
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from check_commit_msg import check


def _rules(message: str) -> set[str]:
    return {problem.rule for problem in check(message)}


def test_accepts_a_minimal_message():
    assert check("feat: add a version flag") == []


def test_accepts_scope():
    assert check("refactor(datasources): split the module by domain") == []


def test_accepts_a_full_message():
    message = (
        "fix(http): stop retrying a query the endpoint rejected\n"
        "\n"
        "A response carrying success:false is a malformed request, not a rate\n"
        "limit. Retrying it extended the ban.\n"
        "\n"
        "Closes: #12\n"
    )
    assert check(message) == []


def test_rejects_an_unknown_type():
    assert "type" in _rules("feature: add a thing")


def test_rejects_a_missing_type():
    assert "format" in _rules("add a thing")


def test_rejects_a_missing_space_after_the_colon():
    assert "format" in _rules("feat:add a thing")


def test_rejects_an_uppercase_subject():
    assert "subject-case" in _rules("feat: Add a thing")


def test_rejects_a_trailing_period():
    assert "subject-period" in _rules("fix: handle an empty table.")


def test_rejects_a_vague_subject():
    assert "subject-vague" in _rules("fix: fixes the bug")


def test_rejects_an_overlong_header():
    assert "header-length" in _rules("feat: " + "x" * 80)


def test_rejects_a_missing_blank_line_after_the_header():
    assert "body-separation" in _rules("feat: add a thing\nbecause it is useful")


def test_requires_a_breaking_change_note():
    rules = _rules("feat(cli)!: rename the export command")
    assert "breaking-note" in rules


def test_accepts_breaking_change_with_a_note():
    message = (
        "feat(cli)!: rename the export command\n"
        "\n"
        "BREAKING CHANGE: use `alphabase export` instead of `alphabase run`.\n"
    )
    assert check(message) == []


def test_rejects_an_empty_message():
    assert "empty" in _rules("   \n\n")


def test_reports_every_problem_not_just_the_first():
    rules = _rules("feat: Add a thing.")
    assert {"subject-case", "subject-period"} <= rules
