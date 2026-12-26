# Implementation plan

> Status: phase 0 (contract) is done and validated. This document records the
> decisions behind the design and what comes next.

## 1. What this project is

A local-first research data foundation. The hard part is not calling an API --
it is keeping a growing, queryable set of facts over time, without
re-fetching what you already have, and without a source upgrade breaking the
pipeline.

Three constraints shape everything:

1. **The contract is frozen.** Consumers read canonical fields. The outside
   world may change; the contract does not.
2. **A source may be swapped.** If an interface changes shape or disappears, one
   adapter is fixed and the contract stays put.
3. **A market may be added.** Hong Kong or US data must not require touching
   the core.

## 2. Architecture

```
alphabase/                the installable package
contracts/                the only stable interface
  fields/<category>.toml  global field registry
  <dataset>.toml          dataset contracts
  missing.toml            missing-value reason codes
  _review.toml            open caliber questions
        |
        |  validated on load
        v
alphabase/datasources/  the only place that knows an upstream source
        |
        |  raw -> provider records -> canonical records
        v
alphabase/core/
  contract/               loading, validation, queries
  http/                   transport: cache, pacing, backoff, circuit breaker
  report.py               assembling and exporting a fact table
        |
        v
.data/                    the local store (SQLite + raw payloads)
```

### 2.1 The scope rule

**The store holds source-observed facts only.**

* A field that needs a human to type it is not in the contract. There is no
  `MANUAL` policy and no manual-entry path: the data either comes from a
  source or it does not exist.
* A field that has to be computed from other stored fields is not in the
  contract either. Percentiles, ratios, streak counts and concentration
  measures are computed by the consumer at read time. They are derived
  artefacts, not facts, and storing them would freeze a calculation that
  should follow its inputs.

The second rule has a hard consequence worth stating explicitly: a valuation
percentile is **not** something the store can hand you. The stored PE rows are
rolling -- a restatement of last year's earnings rewrites them -- so a
percentile read off them is wrong. The percentile has to be recomputed from
unadjusted prices and reported earnings. Storing it would make it look
authoritative while being wrong.

### 2.2 Where the data actually comes from

The survey in [docs/data-sources.md](data-sources.md) covers the akshare
interfaces in detail. The two findings that shaped the design:

* **Most per-company fields have a market-wide endpoint.** The earnings
  report table, the balance sheet and cash flow summaries, the shareholder
  counts, the pledge ratios, the dividend table -- all of them cover every
  listed company per reporting period in roughly a dozen requests. The number
  of requests scales with the number of *periods*, not with the number of
  *companies*.
* **The expensive interfaces are the per-company ones.** Full financial
  statements, dividend history and company profiles cost one request per
  company. These are what the depth layer is for.

Consequence: the store is built in two layers. A broad layer over the whole
market (cheap, per reporting period) and a deep layer over a smaller universe
(expensive, per company). The broad layer gives breadth; the deep layer gives
the fields the broad endpoints do not carry.

### 2.3 Anti-rate-limit measures

The upstream quote servers limit per IP and drop the connection when a client
asks too often. The transport layer handles this with:

| measure | why |
|---|---|
| disk cache | the same question is asked once |
| request pacing | a mandatory gap between two requests to the same host |
| exponential backoff | waits grow 5s -> 10s -> 20s with jitter |
| shared cooldown | one host, one clock: retries cannot extend a ban |
| circuit breaker | after N failures the host is skipped for the rest of the run |
| proxy fallback | a broken proxy in the environment falls back to direct |
| bounded waiting | all waits are capped, then the call degrades instead of hanging |

The distinction that matters most: **a rate limit is handled by waiting, a
wrong query by stopping.** A response that explicitly reports failure is not
retried and does not count towards the circuit breaker -- otherwise one
malformed query takes down every other endpoint on that host.

## 3. Storage

SQLite, via the standard library. No third-party dependency, one file, safe
against half-written state, and directly queryable from pandas.

Four zones:

| zone | content | why |
|---|---|---|
| `raw_payload` | every upstream response, gzipped, content-addressed | re-normalise without re-fetching; audit trail |
| `provider_record` | each adapter's own rows, JSON columns | compare sources, detect a source that stopped delivering |
| `canonical_record` | one typed table per dataset | the fact table consumers query |
| `missing_reason` | field-level missing matrix | distinguish "not applicable" from "source failed" |

Canonical tables use **real columns**, not JSON, so that questions like
"every company with ROE below 8 and a debt ratio above 70" stay a SQL query.
When the contract gains a field, the table gains a column.

The data directory is `./.data` by default and can be pointed elsewhere
(`--data-dir` / `NOTELITE_DATA_DIR`).

## 4. Multi-market extension

`entity` is normalised to `market:symbol` (`CN:SH600519`, `HK:00700`,
`US:AAPL`). Normalisation happens only at the adapter boundary; the contract
and the consumers see one shape.

Adding a market:

1. add `adapters/<market>/` and the market's metadata (calendar, currency,
   reporting periods, code format)
2. write the adapters, declaring which fields they provide
3. extend the contract's provider chains for that market; fields that do not
   apply are excluded through the applicable-market matrix
4. record fixtures and run the offline contract tests
5. register the market's cursor so the scheduler picks it up

**The core does not change.** That is the acceptance criterion for this part
of the design.

Cross-market caliber differences are expressed in the contract, never in
`if market == ...` branches. "Operating revenue" in the A-share sense and in
the US sense are different numbers; the caliber travels with the row.

## 5. Phases

| phase | content | status |
|---|---|---|
| 0 | contract: field registry, dataset contracts, reason codes, validator, tests | **done** |
| 1 | store: models, SQLite schema, catalogue (coverage / missing / cursor) | next |
| 2 | adapter framework: protocol, normalisation, failure classification, fixtures | |
| 3 | A-share adapters: the eight highest-value sources | |
| 4 | incremental ingest: per-unit transactions, resume, backfill by reporting period | |
| 5 | derived layer (outside the store): percentiles, ratios, streaks, concentration | |
| 6 | second market, to prove the architecture holds | |

### Phase 0 -- what exists

* 124 fields, 17 datasets, 164 provider chains, 6 reason codes
* `alphabase/core/contract/` loads and validates them; 17 offline tests, 8 of which
  deliberately break the contract to prove the validator complains
* `docs/contract.md` is generated from the contract, so it cannot drift

Three design flaws were found by the validator while it was being written,
and are worth keeping in mind:

1. **A market was declared without adapters.** Fixed by splitting
   `market_scope` (must have providers) from `planned_markets` (declared, not
   implemented yet). This is also the contract-level landing point for adding
   a market.
2. **A derived field carried a source provider.** If a value is computed, it
   does not belong in the store.
3. **A field was applicable to a market the dataset does not cover.** Pledge
   ratios are an A-share concept; the dataset now says so.

### Phase 3 -- the first eight adapters

Ordered by how static the data is, how easily it is obtained, and what it costs:

| adapter | dataset | cost |
|---|---|---|
| main financial indicators (per company) | `financial.quarterly` | 1 request per company |
| full financial statements (per company) | `financial.statement` | ~10 per statement per company |
| dividend history (per company) | `dividend.event` | 1 request per company |
| unadjusted daily prices (per company) | `market.quote` | 1 request per company |
| earnings report table (market-wide) | `financial.quarterly` | ~12 per period |
| balance sheet summary (market-wide) | `financial.statement` | ~12 per period |
| cash flow summary (market-wide) | `financial.statement` | ~12 per period |
| industry classification (market-wide) | `structure.industry` | 1 request |

## 6. Decisions

| decision | choice | why |
|---|---|---|
| storage engine | SQLite (stdlib) | zero dependencies, transactional, queryable; `core/store.py` abstracts it so DuckDB remains an option |
| data directory | `./.data`, configurable | keeps the accumulated data out of the source tree |
| universe | broad layer (whole market) + deep layer (index members, watchlist) | the two layers cost the same order of magnitude but carry different fields |
| dependencies | none beyond akshare / pandas / openpyxl for the runtime | the contract must be readable and validatable with the standard library alone |
| contract format | TOML via stdlib `tomllib` | no YAML dependency, and it is a data format with a parser in the standard library |
| file size | a file over 300 lines should be split; over 500 lines must be | keeps every module reviewable |
| language | English for code, comments and documentation | the project is meant to be usable by anyone; the Chinese market data keeps its original labels as data |

## 7. Quality gates

Enforced in CI on every push:

| check | tool |
|---|---|
| lint | `ruff check` (pycodestyle, pyflakes, isort, pyupgrade, bugbear, comprehensions, simplify, ruff) |
| format | `ruff format --check` |
| types | `mypy` over `core`, `datasources`, `tools`, `tests`, `main.py` |
| contract | `python -m alphabase.core.contract` -- the contract must load and validate |
| tests | `pytest` |
| dependencies | `pip-audit` |
| security | `bandit` |

## 8. Open questions

Eight caliber questions are open, listed in `contracts/_review.toml` and
rendered into [docs/contract.md](contract.md). The three with the widest
reach:

* **Which revenue measure** the fact table carries for financial companies.
* **Whether the fallback source for net profit excluding non-recurring items**
  is genuinely equivalent to the primary one -- this decides whether that
  field has a real fallback at all.
* **Whether rolling valuation ratios should stay in the store at all**, given
  that they are rewritten after every restatement.
