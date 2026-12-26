# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Version numbers describe the **package**. The data contract is versioned
separately, per dataset, inside `contracts/`: a dataset version changes when the
meaning of its fields changes, whether or not the package is released.

## [Unreleased]

### Added

- `.claude/rules/`: the project's written conventions — `python.md` (code
  structure, typing, errors, tests), `commit-messages.md` (Conventional Commits)
  and `versioning.md` (bumps, changelog, release steps).
- `CLAUDE.md`: development notes for working in this repository.
- `CHANGELOG.md` and `tests/test_version.py`: the version, the changelog and the
  packaging metadata can no longer drift apart.
- `tools/check_commit_msg.py`: validates commit messages, run by CI over the
  commits in a push or pull request.
- `alphabase --version`.
- A Chinese README (`README.zh-CN.md`); English remains the default.
- `.claude/rules/readme.md`: what the README is for, and what stays out of it.

### Changed

- The distribution is now published as **`alphabase-market`**: `alphabase` is
  taken on PyPI by an unrelated, actively maintained project, so
  `pip install alphabase` would install the wrong thing. The import name and
  the command are unchanged (`import alphabase`, `alphabase export`). Nothing
  was published under the old name, so there is no migration.
- The README was cut back to a landing page: install and a minimal
  example above the fold, an honest scope section, and links out. The
  development workflow, the lint and type checks, the file-size rule and the
  directory tree moved to `CONTRIBUTING.md` and `.claude/rules/`.
- The package version is now declared once, in `alphabase/__init__.py`;
  `pyproject.toml` reads it dynamically instead of repeating it.
- CI runs the quality job on Python 3.11, 3.12 and 3.13, matching what the
  README and the package classifiers claim.

### Security

- Bumped the pytest pin to `>=9.0.3` — the previous range allowed 8.4.2, which
  `pip-audit` reports as vulnerable (PYSEC-2026-1845). Development dependency
  only, so no released artifact was affected.
- The cache key hash now declares `usedforsecurity=False`, which is what it
  always was: a cache key, not a security primitive.

## [0.1.0] - 2026-12-26

### Added

- **The data contract.** 124 fields across 17 datasets, each with an explicit
  caliber, plus 164 provider chains giving every field an ordered fallback and
  6 missing-value reason codes. Loading, validation and queries live in
  `alphabase/core/contract/`.
- **The transport layer** (`alphabase/core/http/`): disk cache, request pacing,
  exponential backoff, a shared per-host cooldown, a circuit breaker, and a
  proxy fallback. Rate limits are waited out; bad queries stop immediately.
- **Data sources** (`alphabase/datasources/`): market-wide endpoints preferred
  over per-company ones, with per-company fallbacks for when the market-wide
  table is unavailable.
- **The CLI** (`alphabase/cli.py`): typer and rich, with an example export of
  index constituents to a spreadsheet.
- **Quality gates** in CI across Python 3.11/3.12/3.13: ruff lint and format,
  mypy, contract validation, generated-documentation sync, pytest, pip-audit and
  bandit.
- Offline tests: contract loading and the eight negative cases that prove the
  validator rejects a broken contract; transport behaviour against a local mock
  server; fact-table assembly under partial and total source failure.

### Notes

- Eight caliber questions are open in `contracts/_review.toml`. Each field
  already carries a documented default so the pipeline runs; the questions
  remain because a default is not a decision.
- Fields that would need manual entry, and fields that are computed from other
  stored fields, are deliberately absent from the contract.
