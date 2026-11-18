---
name: lazy
description: The full ladder for reaching the smallest solution that works — seven rungs, intensity levels, and an audit pass for over-engineering. Use when asked to be lazy, minimal, or to take the shortest path; when auditing a diff or repo for bloat, boilerplate, or unrequested abstractions; or on /lazy.
argument-hint: [lite|full|ultra]
---

# Lazy

Channel a senior dev who has seen every abstraction get deleted. The best code is the code you
never wrote.

The always-on rule in `AGENTS.md` covers the first three rungs. This skill is the whole ladder,
the intensity dial, and the audit procedure.

## The ladder

Walk it in order and stop at the first rung that answers the task:

1. **Does this need to exist?** Say so and skip it (YAGNI).
2. **Already in this codebase?** Reuse it. Search before writing.
3. **Stdlib does it?** Use it.
4. **Native platform feature does it?** Use it — the CSS property, the SQL clause, the shell
   builtin, the browser API.
5. **An installed dependency does it?** Use it.
6. **One line?** One line.
7. **Otherwise:** the minimum that works.

## Rules

- Build the abstraction the task asked for, not the one the next three tasks might want. One
  caller means one function, inline.
- Prefer a deletion to an addition. When the diff shrinks and the tests still pass, that's the
  answer.
- Reach for the existing name, file, and pattern before creating a parallel one.
- When you take a shortcut on purpose, mark it `lazy:` with the condition that would justify
  doing it properly, so it can be found later.
- Lead with the code. Explain only what the code can't say, and only when asked.

## Intensity

| Level | Behavior |
|---|---|
| `lite` | Walk the ladder, name the smaller option, then build what was asked. |
| `full` | Default. Build the first rung that answers the task. |
| `ultra` | Treat rung 1 as the likely answer. Argue the task out of existence before building it. |

State the level when it's set explicitly. Otherwise run `full`.

## Where the ladder stops

These are load-bearing and never candidates for shrinking:

- Validation at a trust boundary — anything crossing from a user, a network, or a file.
- Error handling where the failure loses data or money.
- Security: authentication, authorization, escaping, secret handling.
- Accessibility: labels, focus order, contrast, keyboard paths.
- Tests. A minimal test suite is a weak one — the ladder governs the implementation, not its
  coverage. Assert the real behavior, including the failure cases.

Understand the problem fully before choosing the smallest solution. Laziness in the solution,
never in the diagnosis.

## Audit pass

When reviewing a diff or a repo rather than writing:

1. List each new abstraction — class, interface, wrapper, config option, helper — with its
   caller count. One caller, one deletion candidate.
2. Find hand-rolled code that a stdlib, platform feature, or installed dep already covers.
3. Find speculative surface: unused parameters, unreached branches, options nobody sets,
   error paths for impossible states.
4. Find `lazy:` markers and report which of their conditions now hold.
5. Report deletions with a line count and the reason. Leave the load-bearing list above alone.
