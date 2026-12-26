# AlphaBase

**English** | [简体中文](README.zh-CN.md)

[![CI](https://github.com/skyline93/alphabase/actions/workflows/ci.yml/badge.svg)](https://github.com/skyline93/alphabase/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Ruff](https://img.shields.io/badge/lint-ruff-261230.svg)](https://github.com/astral-sh/ruff)
[![mypy](https://img.shields.io/badge/types-mypy-blue.svg)](https://mypy-lang.org/)
[![pytest](https://img.shields.io/badge/tests-pytest-0A9EDC.svg)](https://pytest.org)
[![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey.svg)](#requirements)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

A local-first research data foundation for market data.

```bash
pip install alphabase
alphabase export --index 000300
```

The problem it solves is not "how do I call an API" but "how do I keep a growing,
queryable set of facts without re-fetching everything, and without a source
upgrade breaking my pipeline".

## What it is

* A **contract** (`contracts/`) that defines every field once: its canonical
  name, its type and unit, and above all its **caliber** -- the measurement
  basis the value was produced under.
* A **transport layer** that talks to the outside world without ever crashing
  the program: disk cache, request pacing, exponential backoff, a shared
  per-host cooldown, a circuit breaker, and a fallback to a direct connection
  when the environment's proxy is broken.
* **Data sources** that fetch facts and map them onto the contract's field
  names.
* A **local store** that keeps accumulating over time, so the same question is
  never answered from the network twice.

## Design rules

These are the rules the code enforces, not aspirations:

1. **The contract is the only stable interface.** Consumers read canonical
   fields. They never see akshare, never see a source column name.
2. **The store holds source-observed facts only.** A value that has to be
   computed from other values is computed by the consumer at read time, not
   stored. A value that needs a human to type it does not belong in the store.
3. **Every field has an ordered fallback chain.** If a source changes shape or
   disappears, the chain moves on to the next source and the contract does not
   change.
4. **A missing value is a recorded fact.** It is stored as NULL together with
   a reason code. It is never estimated, never interpolated, never filled in
   with a neighbouring value.
5. **The caliber travels with the data.** "Operating revenue" and "net profit
   excluding non-recurring items" are not interchangeable, and no downstream
   layer is allowed to silently unify them.

## Requirements

* **Python 3.11+** -- the contract files are TOML, read with the standard
  library, so Python 3.11 is a hard floor.
* Runtime: `akshare`, `pandas`, `openpyxl`, `typer`, `rich`
* Development only: `ruff`, `mypy`, `pytest`, `bandit`, `pip-audit`
  (see `requirements-dev.txt`)

No third-party dependency is needed to read or validate the contract.

Supported platforms: macOS, Linux and Windows. CI runs on Ubuntu against
Python 3.11, 3.12 and 3.13.

## Usage

Load and inspect the contract:

```bash
python -m alphabase.core.contract          # summary of every dataset
```

Regenerate the contract documentation:

```bash
python tools/gen_contract_doc.py          # writes docs/contract.md
python tools/gen_contract_doc.py --check  # verify it is in sync (CI does this)
```

Run the example export (index constituents with market data and financials):

```bash
alphabase export                              # write an .xlsx in the working directory
alphabase export --offline                    # use only what is already cached
alphabase export --refresh                    # ignore the cache and fetch again
alphabase export --data-dir ~/alphabase-data  # keep the store somewhere else
alphabase export --help                       # all options
```

From a checkout (no install), the same command is available as
`python main.py ...` or `python -m alphabase ...`.

The command line is built with [typer](https://typer.tiangolo.com) and the
output is rendered with [rich](https://rich.readthedocs.io): a progress
spinner while fetching, a fetch-log table and a data preview at the end.

## Development

```bash
pip install -e .
pip install -r requirements-dev.txt

ruff check . && ruff format --check .
mypy
pytest tests/ -q
python -m alphabase.core.contract
python tools/gen_contract_doc.py --check
```

CI runs the same checks on every push across the supported Python versions,
plus a dependency audit and a Bandit scan. See [CONTRIBUTING.md](CONTRIBUTING.md)
for the design rules a change has to respect.

### Code size

A file over 300 lines should be split; one over 500 lines must be. This keeps
every module reviewable and is enforced by review rather than by a linter.

## Documentation

* [docs/contract.md](docs/contract.md) -- the contract, generated from the
  contract files
* [docs/data-sources.md](docs/data-sources.md) -- which akshare interface
  provides which field, how many requests it costs, and which sources are
  safe to cache forever
* [docs/data-gaps.md](docs/data-gaps.md) -- what cannot be obtained, and why
* [docs/implementation-plan.md](docs/implementation-plan.md) -- the plan and
  the decisions behind it

## Status

The contract is frozen at v1.0.0 and validated by tests. The transport layer
and the data sources work. The persistent store (SQLite, four zones: raw
payloads, provider records, canonical records, missing-value matrix) and the
incremental scheduler are the next milestones -- see the implementation plan.

## License

MIT -- see [LICENSE](LICENSE).
