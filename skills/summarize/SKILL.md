---
name: summarize
description: Serializes the active session into a dense, on-disk handoff file (.claude/handoffs/<branch>--<session-id>.md) so a fresh model can resume after /clear or /compact with zero context loss. The filename leads with the git branch so the agent working that branch can find its handoff at a glance, and is suffixed with the session id so concurrent conversations never clobber each other. Use when the user invokes /summarize or is about to clear/compact.
allowed-tools: Bash(git status:*), Bash(git diff:*), Bash(git log:*), Bash(git rev-parse:*), Bash(git branch:*), Bash(echo:*), Bash(ls:*), Bash(rm:*), Write, Read
---

# /summarize — Session State Serializer

Use this skill when the user types `/summarize`, or when they are about to `/clear` or `/compact` and want the session preserved. Its job is to **write a dense, machine-ingestible handoff file to disk** that lets a fresh agent resume with zero re-derivation. It is a serializer, not a chat turn.

The handoff MUST be written to a file — chat output does not survive `/clear`. The companion `/resume` skill reads this file back in.

The file path **leads with the git branch and is keyed to the session id** so two conversations never write the same file while the branch makes the right handoff obvious: `.claude/handoffs/<branch>--$CLAUDE_CODE_SESSION_ID.md`.

## 1. Capture the live working-tree state, branch, AND the session id FIRST

Run these in order and read the output. They are the source of truth — do not rely on memory of earlier diffs:

```bash
echo "session: ${CLAUDE_CODE_SESSION_ID:-default}"
branch=$(git branch --show-current 2>/dev/null); echo "branch: ${branch:-detached}"
git rev-parse --short HEAD
git status --short --branch
git diff HEAD --stat
git diff HEAD
git log --oneline -12
```

Capture the `session:` and `branch:` values — together they form the filename in step 3. If the session variable is empty, fall back to the literal `default`. For the branch component:
- Sanitize it for use in a filename: replace every `/` (and any whitespace) with `-` (e.g. `feature/auth` → `feature-auth`).
- If `git branch --show-current` is empty (detached HEAD), use `detached`.
- If the directory is not a git repository, use `nogit`.

If the directory is not a git repository, skip the rest of this block silently and rely on the conversation + edited-file history. Record `git_anchor` as `"(not a git repo)"`.

## 2. Reconcile the session delta

Fold three inputs into the handoff below:
- The **objective(s)** the user stated this session (the KPI / business goal).
- The **conversation history** — decisions made, tasks finished, the exact point work stopped, approaches abandoned, and open questions.
- The **git output from step 1** — map concrete changed files/functions to milestones and the execution pointer.

## 3. Carry forward the prior handoff for this branch

Find the most recent existing handoff for this branch, so its history survives into the new one and the stale file can be removed:

```bash
ls -t .claude/handoffs/<branch>--*.md 2>/dev/null
```

- **If the newest match is a *different* session's file**, read it and distill its essence — objective, completed milestones, key decisions, and anti-context — into a compact **Prior Handoff Digest** (5–12 dense lines) for the new handoff's `## Prior Handoff Digest` section. The chain of history must survive even though the old file gets deleted in step 4. Record its filename as the deletion target for step 4.
- **If the only match is this session's own earlier handoff** (same `<session>` — a re-run in the same conversation), there is nothing to carry forward separately; you overwrite it in place. Set the digest section to `- (none — same-session update)` and delete nothing.
- **If there are no matches**, set the digest section to `- (none — first handoff on this branch)`.

## 4. Write the handoff file, then prune the superseded one

Write the content below to **`.claude/handoffs/<branch>--<session>.md`**, where `<branch>` is the sanitized `branch:` value and `<session>` is the `session:` value captured in step 1 (e.g. `.claude/handoffs/feature-auth--185925b0-df27-4ca6-9a1e-6e8d1587e5f1.md`). The Write tool creates parent dirs. Overwrite any existing file at that exact path (re-running `/summarize` in the same conversation updates its own handoff and never touches another conversation's).

After the new file is written, delete the superseded prior handoff identified in step 3 — only a *different-session* file for **this same branch**, never the file you just wrote and never another branch's handoff:

```bash
rm .claude/handoffs/<branch>--<old-session>.md
```

If step 3 found no different-session file (or you are at all unsure which to remove), delete nothing. Then emit a single confirmation line to chat: the path written, whether a prior handoff was folded in and pruned, and a one-line summary — nothing else.

### Authoring rules — STRICT

- Populate **every** section. Use `- (none)` for sections with no entries; never omit a heading.
- Values must be **dense and specific** — cite real relative paths, functions, classes, line scopes, and commands pulled from step 1. No conversational fluff, no hedging, no restating the obvious.
- The **anti-context** section is the highest-value part: record what was tried and rejected and *why*, so the next agent does not repeat dead ends.
- `immediate_next_instruction` must be a single precise engineering directive actionable with zero additional context.
- Keep prose terse — fragments over sentences. This file is read by a model, not a human reviewer.

### Exact file template

```markdown
# Session Handoff

> Generated by /summarize. Read this fully, then read the files in the Context Map before acting. Do NOT trust any prior auto-summary — this file is the source of truth.

## KPI / Objective
<the specific metric or business goal being pursued>

## Session
- id: <session value from step 1>

## Git Anchor
- HEAD: <short sha>  branch: <branch>
- Dirty/changed files: <from git status --short, or "(clean)">

## Prior Handoff Digest (carried forward — superseded file was deleted)
- <condensed objective + key milestones / decisions / anti-context from the previous handoff, or one of the "(none …)" markers from step 3>

## Completed Milestones
- <task + files/functions changed>
- ...

## Context Map (files that matter)
- `path/to/file` — <one-line role / why it matters>
- ... (3–8 entries, the minimum a new agent must understand)

## Decision Log
- Chose <X> over <Y> because <Z>
- ...

## Anti-Context (tried and rejected — do NOT repeat)
- <approach> failed because <reason>
- ...

## Execution Pointer
- target_file: `<relative path to modify next>`
- target_scope: `<class / function / line block where work stopped>`
- immediate_next_instruction: <one precise directive, zero extra context needed>

## Repro / Verify Commands
- build: `<command>`
- test: `<command>`  (expected: <green criteria>)
- run: `<command>`

## Technical State
- new_dependencies: <npm/pip packages, env vars, feature flags added — or none>
- active_blockers: <unresolved bugs, failing tests, missing credentials — or none>

## Open Questions (need user input)
- <question>
- ...

## User Constraints (stated this session, not in CLAUDE.md)
- <preference / guardrail>
- ...
```
