# AlphaBase — development notes for Claude

A local-first research data foundation for market data. Public repo:
<https://github.com/skyline93/alphabase>

Field-level conventions live in `.claude/rules/`:

| file | governs |
|---|---|
| `python.md` | how the code is written — structure, types, errors, tests, dependencies |
| `commit-messages.md` | the commit format, enforced by `tools/check_commit_msg.py` |
| `versioning.md` | version bumps, the changelog, release steps |
| `readme.md` | what belongs in the README and what stays out of it |

The rules below are specific to this project and override general preference.

## Commands

```bash
ruff check . && ruff format --check .
mypy
pytest tests/ -q
python -m alphabase.core.contract          # contract must load and validate
python tools/gen_contract_doc.py --check   # docs/contract.md in sync
```

Run these before saying a change is done. `python tools/gen_contract_doc.py`
regenerates the doc after a contract change — never hand-edit `docs/contract.md`.

## The three rules that shape everything

1. **The contract is the stable interface.** `contracts/` defines every field
   once. Consumers read canonical fields; they never see akshare or an upstream
   column name. If a change would alter what a consumer sees, it belongs in the
   contract with a version bump, not in a caller.

2. **The store holds source-observed facts only.** No field that needs manual
   entry. No field that is computed from other stored fields — those are
   computed at read time by the consumer. The validator enforces this; do not
   weaken it to make a field fit.

3. **A source change stays in its adapter.** Column maps, URL quirks and
   parameter handling live in `alphabase/datasources/`. Nothing above that
   layer may branch on which source was used.

## Layout

```
alphabase/core/contract/   contract loading, validation, queries
alphabase/core/http/       transport: cache, pacing, backoff, circuit breaker
alphabase/core/report.py   fact-table assembly and export
alphabase/datasources/     source functions, grouped by domain
alphabase/cli.py           typer CLI
contracts/                 TOML contract + open caliber questions
docs/                      generated contract doc, source survey, gaps, plan
```

## Conventions

- English for code, comments, docs. Chinese market data keeps its original
  labels as data (`cn` fields, source column names, Excel output headers).
- Files over 300 lines should be split; over 500 must be.
- Ruff with `RUF001/2/3` ignored on purpose: fullwidth punctuation inside
  Chinese data labels is data, not a typo.
- Missing data is `NULL` plus a reason code from `contracts/missing.toml`.
  Never estimate, interpolate, or backfill.
- `restatable = true` on a dataset means its historical rows get rewritten.
  Never use such a dataset for a retrospective judgement, and never derive a
  percentile from it.
- The package version lives only in `alphabase/__init__.py`; `pyproject.toml`
  reads it dynamically. `tests/test_version.py` keeps it in step with
  `CHANGELOG.md`.
- The distribution is named `alphabase-market` because `alphabase` on PyPI
  belongs to an unrelated project. The import name and the CLI command stay
  `alphabase`. That split is deliberate — do not "simplify" it.

## Before committing

- `pytest` green, `ruff` clean, `mypy` clean, contract validates, docs in sync.
- Commit message follows `.claude/rules/commit-messages.md`
  (`feat(scope): lowercase subject`); `python tools/check_commit_msg.py --message "..."`
  to check before committing.
- `.data/` and `*.xlsx` stay out of git.
- README changes keep the English and Chinese versions in step, and keep code
  conventions, directory trees and version numbers out (`.claude/rules/readme.md`).
- Every bug fix gets a test that fails before the fix.
