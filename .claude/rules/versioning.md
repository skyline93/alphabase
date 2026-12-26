# Versioning and release rules

Reusable for any library project. Semantic Versioning for the package, Keep a
Changelog for the history, one source of truth for the number.

## One source of truth

The version is declared in exactly **one** place: the package's `__version__`.
`pyproject.toml` reads it dynamically and must not repeat it.

```toml
[project]
dynamic = ["version"]

[tool.setuptools.dynamic]
version = { attr = "mypkg.__version__" }
```

Duplicate declarations drift, and the drifted copy is always the one that ends
up in the published artifact. A test enforces this (`tests/test_version.py`).

## Semantic Versioning

`MAJOR.MINOR.PATCH`, and the meaning is about the **public interface**, not
about effort or perceived importance:

| bump | when |
|---|---|
| `MAJOR` | a released interface breaks — a field, a function signature, the meaning of a stored value, the CLI |
| `MINOR` | something new is added and nothing breaks |
| `PATCH` | a bug fix, a doc fix, an internal change with no interface effect |

Pre-`1.0.0` follows the same rules, with one difference: the interface is
explicitly unstable, so a `MINOR` bump may break it. Say so in the changelog
anyway — the reader's expectation is not the version number's problem.

Anything marked `BREAKING CHANGE:` in a commit is a `MAJOR` (or a `MINOR` while
pre-`1.0.0`). If the release does not match the commits, one of the two is
wrong.

## The changelog

`CHANGELOG.md`, Keep a Changelog format:

- `## [Unreleased]` at the top, always present. Work in progress lands here.
- On release, move those entries under `## [X.Y.Z] - YYYY-MM-DD`.
- Sections: `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`.
  Leave out the ones you did not use.
- Write for a user of the package: what changed for them and what to do about
  it. "Refactored the parser" is not a changelog entry; "rejects a contract
  field without a caliber" is.
- Newest version first. A test checks the ordering.
- The version in the newest `## [X.Y.Z]` heading must equal `__version__`.

## Releasing

1. Decide the bump from the commits since the last tag (see the table above).
2. Move the `Unreleased` entries under the new version heading.
3. Bump `__version__`.
4. `pytest` — `tests/test_version.py` fails if the three places disagree.
5. Commit as `chore(release): 0.2.0`.
6. Tag `v0.2.0` (the `v` prefix is part of the tag name, not the version).
7. Push the commit and the tag together: `git push && git push --tags`.
8. Publish from the tag, never from a working tree.

## Tags

- Annotated tags (`git tag -a`), not lightweight: they carry the date and the
  author, which a release page needs.
- Tag name is `v` + the package version, exactly, with no extra suffix.
- Never move or delete a published tag. A wrong release is superseded by a new
  patch release, not rewritten — anyone who already installed it has the old
  artifact.

## Versioned artefacts are more than the package

This project also versions the **data contract**, per dataset, in `contracts/`.
The two version sequences are independent and must not be conflated:

- the **package** version changes when the code changes;
- a **dataset** version changes when the meaning of its fields changes — a new
  field, a changed caliber, a changed grain. That can happen without a release,
  and a release can happen without a dataset version change.

When a dataset version changes, note it in the changelog entry for the release
that ships it, so a reader can tell "the code moved" from "the data means
something different now".
