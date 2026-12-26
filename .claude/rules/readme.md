# README rules

The README is a landing page, not a manual. Its only job is to let a stranger
decide, in under a minute, whether this project solves their problem — and then
tell them where to go next.

Reusable for any open-source project.

## What belongs in it

| section | answers |
|---|---|
| title + one line | what is this, in a single sentence |
| badges | is it alive, is it usable, what does it run on |
| why / problem | why does this exist instead of the obvious alternative |
| what you get | the three to five things a user actually cares about |
| scope | what it deliberately does not do |
| install | the shortest command that works |
| minimal example | the smallest thing that produces a visible result |
| documentation links | where the detail lives |
| status | honest maturity, and what is next |
| contributing + license | the two links every repository needs |

## What does not

These belong somewhere else, linked from the README rather than written into it:

- **Code style and lint rules** → `CONTRIBUTING.md`, `.claude/rules/`, linter config.
- **The development workflow** — the full `ruff` / `mypy` / `pytest` command list.
  One line pointing at `CONTRIBUTING.md` is enough.
- **Internal architecture** — directory trees, module responsibilities,
  layer diagrams. A contributor reads these once; a visitor does not.
- **Release process, versioning policy, changelog** → `CHANGELOG.md`, `CONTRIBUTING.md`.
- **The entire API reference.** Link to generated documentation.
- **Contribution mechanics** — branching, review, commit conventions.

Test: if a section only helps someone *changing* the project, it is not README
material.

## Badges

- All of them true. A badge that claims Python 3.13 while CI tests only 3.12 is
  worse than no badge.
- Prefer six to eight. Beyond that they stop being read.
- Dynamic ones (CI status, PyPI version) point at the real repository; static
  ones (license, language) come from shields.io.
- Do not add a package badge before the package exists — "package not found" is
  the first thing a visitor sees.

## Writing

- **Concrete over abstract.** `alphabase export --index 000300` beats "export
  market data easily".
- **Every code block must run.** A snippet with an undefined variable is a bug
  report waiting to happen.
- **Install and first run above the fold**, before any explanation.
- **Short sections, scannable headings.** No wall of text above the example.
- **Say what it does not do.** An honest scope section builds more trust than an
  exhaustive feature list, and it prevents the issue that starts "I expected
  this to…".
- **Numbers age.** "120+ fields" survives a while; "exactly 124 fields" is wrong
  by the next release. Never put the version number in the README — it is in the
  changelog, the tag and the package metadata already.
- **Plain English.** No marketing adjectives. The reader is deciding whether to
  spend an evening on this.

## Translations

- The English README is the source of truth; translations link to it and it links
  back, at the top of both.
- Keep the section structure identical, so a reader switching languages does not
  get lost.
- Translate the prose, not the identifiers: commands, field names and paths stay
  as they are.
- A translation that has fallen behind is worse than none — update it in the same
  pull request as the English change, or mark it stale explicitly.

## Review checklist

- [ ] The first line says what the project is, without jargon.
- [ ] Install command and a minimal example are both above the fold.
- [ ] Every badge is true and every link resolves.
- [ ] No version number, no directory tree, no lint rules.
- [ ] Scope section names at least one real limitation.
- [ ] `CONTRIBUTING.md` and `LICENSE` are linked.
- [ ] The translated README matches this one section for section.
