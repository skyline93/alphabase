# Contributing

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
pip install -r requirements-dev.txt
```

## Checks

Every change has to pass the same gates CI runs:

```bash
ruff check .
ruff format --check .
mypy
pytest tests/ -q
python -m alphabase.core.contract
python tools/gen_contract_doc.py --check
```

## Rules

The conventions this project applies are kept in `.claude/rules/` so they can be
followed (and reviewed) as written rules rather than habits:

| file | governs |
|---|---|
| [`.claude/rules/python.md`](.claude/rules/python.md) | code structure, typing, errors, I/O, tests, dependencies |
| [`.claude/rules/commit-messages.md`](.claude/rules/commit-messages.md) | commit format — Conventional Commits, enforced by CI |
| [`.claude/rules/versioning.md`](.claude/rules/versioning.md) | version bumps, the changelog, release steps |
| [`.claude/rules/readme.md`](.claude/rules/readme.md) | what belongs in the README (a landing page, not a manual) |

Check a commit message before committing:

```bash
python tools/check_commit_msg.py --message "feat(cli): add --version"
```

## Principles

* **The contract is the stable interface.** If a change would alter what a
  downstream consumer sees, it belongs in the contract (with a version bump),
  not in a caller.
* **The store holds source-observed facts only.** Do not add a field that has
  to be computed from other fields, or one that has to be typed in by hand.
  Either compute it at read time, or leave it out.
* **A change to a data source stays in its adapter.** Column mappings, URL
  details and parameter quirks do not leak upwards.
* **A file over 300 lines should be split; over 500 lines must be.** Keep the
  modules reviewable.
* **English** for code, comments and documentation. Chinese market data keeps
  its original labels as data.

## Releasing

Follow [`.claude/rules/versioning.md`](.claude/rules/versioning.md): move the
`Unreleased` changelog entries under the new version, bump `__version__`, commit
as `chore(release): X.Y.Z`, then tag `vX.Y.Z` and push the commit and the tag
together.

## Adding a data source

1. Add the provider to the field in the relevant dataset contract, with a tier
   that reflects how trustworthy it is relative to the existing chain.
2. Implement the fetch/normalise function in `alphabase/datasources/`.
3. Add offline tests using a recorded fixture.
4. Regenerate `docs/contract.md`.
