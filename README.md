# AlphaBase

**English** | [简体中文](README.zh-CN.md)

[![CI](https://github.com/skyline93/alphabase/actions/workflows/ci.yml/badge.svg)](https://github.com/skyline93/alphabase/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Ruff](https://img.shields.io/badge/lint-ruff-261230.svg)](https://github.com/astral-sh/ruff)
[![mypy](https://img.shields.io/badge/types-mypy-blue.svg)](https://mypy-lang.org/)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

A local-first research data foundation for market data. Contract-driven,
source-swappable, built to accumulate.

```bash
pip install alphabase-market
alphabase export --index 000300
```

## Why

The hard part of working with market data is not calling an API. It is keeping a
growing, queryable set of facts without re-fetching what you already have — and
without an upstream change quietly altering what your numbers mean.

AlphaBase treats that as a data-contract problem rather than a caching problem.

## What you get

- **A contract, not a wrapper.** Every field is defined once in `contracts/`:
  its canonical name, its type and unit, and its *caliber* — the measurement
  basis the value was produced under. Consumers read canonical fields and never
  see the upstream interface.
- **Source swaps that stay local.** Each field carries an ordered chain of
  providers. If a source changes shape or disappears, the chain moves on and the
  contract does not move.
- **Failures that degrade.** The transport layer caches, paces and backs off; a
  rate limit is waited out, a rejected query stops immediately, and a broken
  proxy falls back to a direct connection. A bad upstream never crashes the run.
- **Absence recorded as a fact.** A missing value is `NULL` plus a reason code,
  never an estimate, an interpolation, or a zero.

## Scope

AlphaBase is a data foundation, not a trading system. It does not stream quotes,
manage portfolios, or render a UI. Two things are deliberately absent from the
contract: fields that would need a human to type them in, and fields that can be
computed from other stored facts — percentiles, ratios and streaks are computed
at read time, so they cannot go stale behind their inputs.

## Install

```bash
pip install alphabase-market
```

The distribution is called `alphabase-market` because `alphabase` on PyPI is an
unrelated project. The import name and the command are both plain `alphabase`:

```python
from alphabase.core.contract import load_contracts
```

One caveat, stated plainly: installing this alongside the other `alphabase`
package puts two different projects on the same import name, and pip will not
warn you. Keep them in separate environments.

Python 3.11+ is required. Reading and validating the contract needs no
third-party dependency at all; the data sources use akshare, pandas and openpyxl.

## Usage

Fetch an index's constituents with market data and financials:

```bash
alphabase export                              # writes an .xlsx in the working directory
alphabase export --offline                    # use only what is already cached
alphabase export --refresh                    # ignore the cache and fetch again
alphabase export --data-dir ~/alphabase-data  # keep the store somewhere else
```

Inspect the contract:

```bash
python -m alphabase.core.contract   # every dataset, its fields and provider chains
```

From a checkout, the CLI is also available as `python main.py ...` or
`python -m alphabase ...`.

## Documentation

- [docs/contract.md](docs/contract.md) — the data contract, generated from the
  contract files
- [docs/data-sources.md](docs/data-sources.md) — which upstream interface
  provides which field, what it costs, and which sources are safe to cache
- [docs/data-gaps.md](docs/data-gaps.md) — what cannot be obtained, and why
- [docs/implementation-plan.md](docs/implementation-plan.md) — the design
  decisions and the roadmap

## Status

Early stage. The contract is frozen at v1.0.0 and guarded by tests; the transport
layer, the data sources and the CLI work. The persistent store and the
incremental scheduler are next; see the implementation plan.

## Contributing

Issues and pull requests are welcome. Start with
[CONTRIBUTING.md](CONTRIBUTING.md) — it covers the setup, the conventions in
`.claude/rules/`, and how to add a data source.

## License

MIT — see [LICENSE](LICENSE).
