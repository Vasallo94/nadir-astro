# Nadir — usage log

Raw stream of friction, bugs, doc gaps, missing features, and naming problems
observed while dogfooding Nadir before the public release.

This log is intentionally low-ceremony: append-only, grouped by date, terse
entries. **Triage and conversion into GitHub issues / sprint tasks happens
elsewhere** — don't reformat or close entries here.

## How to read this log

Entries use one of five categories:

- `[bug]` — clear malfunction.
- `[docs-unclear]` — docstring or resource markdown is ambiguous or wrong.
- `[ux-friction]` — works but clunky.
- `[missing-feature]` — desired capability has no tool.
- `[naming]` — confusing or wrong tool/parameter/field name.

Severity: `blocker` (can't proceed), `annoying` (degrades flow), `nice-to-have`.

## How to append (assistant)

Follow the `nadir-astro` user-level skill at
`~/.claude/skills/nadir-astro/SKILL.md`. In short:

1. Detect the friction (user reports, or agent notices).
2. Confirm with Enrique before writing.
3. Read this file to find today's `## YYYY-MM-DD` header (or add one).
4. Append a new entry using the template below.

```markdown
### [<category>] <one-line title>

- **When**: ISO timestamp or session description
- **Context**: what the user was trying to do
- **What happened**: actual behavior
- **Expected**: what was expected
- **Proposal** (optional): suggested fix
- **Severity**: blocker | annoying | nice-to-have
```

---

## 2026-05-15

*(First entry will land during the upcoming solar telescope session.)*
