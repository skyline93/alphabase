"""
tools/check_commit_msg.py -- validate commit messages against
.claude/rules/commit-messages.md.

The rules exist so the log stays readable and the changelog can be written from
it. A validator that only lives in a document gets ignored, so this runs in CI
over the commits in a push or a pull request.

Usage:
    python tools/check_commit_msg.py --range origin/main..HEAD
    python tools/check_commit_msg.py --message "feat(cli): add --version"
    python tools/check_commit_msg.py --file .git/COMMIT_EDITMSG
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass

TYPES = {
    "feat",
    "fix",
    "docs",
    "test",
    "refactor",
    "perf",
    "build",
    "ci",
    "chore",
    "revert",
}

HEADER_RE = re.compile(
    r"^(?P<type>[a-z]+)"
    r"(?:\((?P<scope>[a-z0-9][a-z0-9/._-]*)\))?"
    r"(?P<breaking>!)?"
    r": (?P<subject>.+)$"
)

MAX_HEADER = 72
MAX_BODY_LINE = 100  # a little slack over 72 for quoted output and URLs


@dataclass(frozen=True)
class Problem:
    rule: str
    detail: str


def check(message: str) -> list[Problem]:
    """Validate one commit message. Returns every problem found, not just the first."""
    problems: list[Problem] = []
    lines = message.strip("\n").splitlines()
    if not lines or not any(line.strip() for line in lines):
        return [Problem("empty", "the commit message is empty")]

    header = lines[0]

    match = HEADER_RE.match(header)
    if not match:
        problems.append(
            Problem(
                "format",
                f"header does not match '<type>(<scope>): <subject>': {header!r}",
            )
        )
    else:
        kind = match.group("type")
        if kind not in TYPES:
            problems.append(
                Problem("type", f"unknown type {kind!r}; use one of {', '.join(sorted(TYPES))}")
            )

        subject = match.group("subject")
        if subject[:1].isupper():
            problems.append(Problem("subject-case", "start the subject in lowercase"))
        if subject.endswith("."):
            problems.append(Problem("subject-period", "do not end the subject with a period"))
        if not subject.strip():
            problems.append(Problem("subject-empty", "the subject is empty"))
        if subject.startswith(("fixes ", "updates ", "changes ")):
            problems.append(
                Problem("subject-vague", "describe what changed, not that something changed")
            )

    if len(header) > MAX_HEADER:
        problems.append(
            Problem("header-length", f"header is {len(header)} characters, max {MAX_HEADER}")
        )

    body_lines = lines[1:]
    if body_lines:
        if body_lines[0].strip():
            problems.append(Problem("body-separation", "leave a blank line after the header"))
        for index, line in enumerate(body_lines, start=2):
            if len(line) > MAX_BODY_LINE:
                problems.append(
                    Problem(
                        "body-length",
                        f"line {index} is {len(line)} characters, max {MAX_BODY_LINE}",
                    )
                )

    joined = "\n".join(lines)
    if match and match.group("breaking") and "BREAKING CHANGE:" not in joined:
        problems.append(
            Problem(
                "breaking-note",
                "a '!' marking implies a 'BREAKING CHANGE:' footer explaining the migration",
            )
        )
    return problems


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def messages_in_range(rev_range: str) -> list[tuple[str, str]]:
    """Return (sha, message) for every commit in the range, oldest first."""
    out = _git("log", "--format=%H%x00%B%x01", rev_range)
    entries = []
    for chunk in out.split("\x01"):
        chunk = chunk.strip()
        if not chunk:
            continue
        sha, _, message = chunk.partition("\x00")
        entries.append((sha[:7], message))
    return entries


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate commit messages")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--range", dest="rev_range", help="git revision range, e.g. origin/main..HEAD"
    )
    source.add_argument("--message", help="a literal commit message")
    source.add_argument("--file", help="a file containing a commit message")
    args = parser.parse_args()

    if args.rev_range:
        entries = messages_in_range(args.rev_range)
        if not entries:
            print(f"no commits in range {args.rev_range}")
            return 0
    elif args.message:
        entries = [("message", args.message)]
    else:
        with open(args.file, encoding="utf-8") as fp:
            entries = [("file", fp.read())]

    failed = 0
    for label, message in entries:
        problems = check(message)
        subject = message.strip().splitlines()[0] if message.strip() else ""
        if problems:
            failed += 1
            print(f"FAIL  {label}  {subject}")
            for problem in problems:
                print(f"        [{problem.rule}] {problem.detail}")
        else:
            print(f"ok    {label}  {subject}")

    print()
    print(f"{len(entries) - failed}/{len(entries)} commit message(s) valid")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
