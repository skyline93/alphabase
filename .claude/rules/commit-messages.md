# Commit message rules

Every commit message must pass `tools/check_commit_msg.py`, which CI runs over
the commits in a push or pull request. The rules below are what it enforces;
the style notes are what it cannot check.

## Format

```
<type>(<scope>)!: <subject>
<BLANK LINE>
<body>
<BLANK LINE>
<footer>
```

Only the first line is mandatory. `scope` and `!` are optional.

## Type — pick exactly one

| type | use for |
|---|---|
| `feat` | a new capability for a user of the package or CLI |
| `fix` | a bug in existing behaviour |
| `docs` | documentation only |
| `test` | tests only, no production change |
| `refactor` | restructuring with no behaviour change |
| `perf` | a change made for speed or memory, behaviour otherwise identical |
| `build` | packaging, dependencies, `pyproject.toml` |
| `ci` | the pipeline, workflow files, quality tooling |
| `chore` | maintenance that fits nowhere else |
| `revert` | undo a previous commit (quote the reverted subject) |

If a commit needs two types it is two commits. `feat` and `fix` are the only
types that may appear in the changelog; everything else is housekeeping.

## Subject

- Imperative mood, as if completing "if applied, this commit will ...":
  `add retry on rate limit`, not `added` / `adds`.
- Lowercase the first letter. No trailing period.
- Say what changed *for the reader of the log*, not which file you touched.
  `fix: wait out a rate limit instead of failing` beats
  `fix: change variable in client.py`.
- Header ≤ 72 characters total, scope included.

## Scope

Use the area of the code, not the layer number: `contract`, `http`, `cli`,
`datasources`, `docs`, `ci`, `release`. Omit it when the change is
project-wide.

## Body

- Separate from the subject by one blank line, wrapped at 72 columns.
- Explain **why** the change is needed and what the alternatives were. The diff
  already shows what changed.
- Mention consequences a reader would otherwise discover the hard way: a
  behaviour change, a migration, an ordering requirement.
- No "as discussed" or ticket numbers without a linked reference.

## Footer

- `BREAKING CHANGE: <what breaks and what to do>` when a released interface
  changes. A `!` after the type or scope also marks it, but the footer is where
  the migration note goes.
- `Refs: #123` for issues, `Closes: #123` to close one.
- Keep any required trailer lines (attribution) last.

## What not to do

- No `wip`, `fixes`, `update`, `misc`, `changes` — say what changed.
- No commit that mixes a refactor with a behaviour change; the reviewer cannot
  tell which lines to trust.
- No reformatting of untouched code in a functional commit. Separate it, and
  say so in the subject.
- Never commit commented-out code, debugging output, or a temporary hack
  without a TODO naming the condition for removing it.

## Examples

```
feat(cli): add --version

Printing the package version without importing the data sources keeps
`alphabase --version` fast enough for shell prompts.
```

```
fix(http): stop retrying a query the endpoint rejected

A response carrying success:false is a malformed request, not a rate limit.
Retrying it extended the ban and counted towards the circuit breaker, taking
down the other endpoints on the same host.
```

```
refactor(datasources)!: split the module by domain

BREAKING CHANGE: import from alphabase.datasources.market instead of
alphabase.datasources. The old single module no longer exists.
```
