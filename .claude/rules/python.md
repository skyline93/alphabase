# Python code rules

Concise, project-agnostic rules. Apply to every Python file you write or edit.

## Structure

- One responsibility per module. A file over **300 lines should be split**;
  over **500 lines must be split**. Split along seams the reader already sees
  (layer, data kind, command group), never by "part 1 / part 2".
- A package beats a module once there are more than about five functions of
  distinct kinds. Prefer `pkg/{models,parser,validation}.py` over one file with
  three sections.
- Public API is declared in `__init__.py` with `__all__`. Anything not needed
  by a caller stays private (`_prefix`).
- No circular imports. If two modules need each other, the shared piece belongs
  in a third module they both import.
- Entry points stay thin: parse arguments, call a library function, exit.
  Logic lives in the package so it can be tested without the CLI.

## Types

- Annotate every public function's parameters and return.
- Use modern syntax: `list[str]`, `dict[str, int]`, `str | None`. No
  `typing.List` / `typing.Optional`.
- `from __future__ import annotations` at the top of every module.
- Return concrete types. Avoid `Any` in a signature; when it is unavoidable,
  narrow it immediately at the boundary.

## Errors

- Raise a specific exception, never a bare `Exception`. Define your own class
  only when a caller needs to react to it differently.
- Catch only what you can handle. A bare `except Exception: pass` is a bug
  unless the failure is genuinely irrelevant, in which case leave a comment
  saying why.
- Distinguish "bad input" from "transient failure": the first stops, the second
  retries. Conflating them turns one bad request into an outage.
- No silent fallbacks. If you degrade, say so in a log line and in the return
  value.

## Data

- Validate at the boundary (parse, network, disk) and trust inside. Do not
  re-check the same invariant in every layer.
- Do not mix measurement bases in one field. If two numbers mean different
  things, give them different names.
- Absence is data: prefer an explicit `None` plus a reason over a magic value
  (`0`, `-1`, `""`).
- Keep raw input alongside processed output when reprocessing is plausible.

## I/O

- Never write to stdout from library code; use `logging`. The CLI owns the
  user-facing output.
- `pathlib.Path` for paths. No string concatenation, no `os.path.join`.
- Always specify `encoding="utf-8"` on text I/O.
- Do not interpolate untrusted values into SQL, shell commands or URLs. Use
  parameters and argument lists.

## Naming and comments

- Names say what, not how: `fetch_quotes`, not `do_quotes_thing`.
- A comment explains *why*. The code already says *what*. Delete any comment
  that restates the line below it.
- Docstrings on modules and on non-obvious functions; explain the contract of
  the function (inputs, outputs, failure modes), not the implementation.
- No commented-out code. Version control remembers it.

## Tests

- Every bug fix gets a test that fails before the fix.
- Prefer testing behaviour over implementation: call the public function, assert
  on its observable result.
- Error paths get tests too, especially "one input failed, the rest still
  worked".
- No network, no sleeping, no reliance on wall-clock time or on the developer's
  machine. Stub the boundary instead.
- A test that cannot fail is not a test.

## Dependencies

- Justify every new dependency. Standard library first; if a package is needed,
  it must earn its transitive weight.
- Pin a compatible range (`>=X,<Y`), not a bare version.
- Never import an optional dependency at module import time unless the module
  is genuinely about that dependency.

## Language

- English for identifiers, comments, docstrings, log messages and
  documentation. Non-English strings are data (labels, user-facing content in
  another language), never prose.
