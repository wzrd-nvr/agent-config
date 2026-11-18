---
name: resume
description: Restores a session from a per-conversation handoff file written by /summarize (.claude/handoffs/<branch>--<session-id>.md), after a /clear or in a new session. Prefers the handoff matching the current git branch, falling back to the most recent handoff overall (or one named via args), verifies it against current git state, loads the Context Map files, and resumes at the execution pointer. Use when the user invokes /resume or asks to pick up a prior session.
allowed-tools: Read, Glob, Bash(ls:*), Bash(git branch:*), Bash(git status:*), Bash(git diff:*), Bash(git log:*), Bash(git rev-parse:*)
---

# /resume — Session State Restorer

Use this skill when the user types `/resume`, or asks to continue a prior session. It rehydrates context from a handoff that `/summarize` wrote to `.claude/handoffs/<session-id>.md`. Its job is to load context faithfully and confirm the plan — **not** to edit until the user confirms.

Handoffs are named `<branch>--<session-id>.md`, so the branch prefix identifies which handoff belongs to the work in the current checkout. A `/clear` (or a new session) starts a *new* session id, so the live `$CLAUDE_CODE_SESSION_ID` will NOT match the prior handoff — do not look it up by the current id. Select by **current branch first**, then by recency.

## 1. Find the available handoffs

Determine the current branch, then list its handoffs newest-first:

```bash
git branch --show-current          # sanitize for matching: replace / and whitespace with -  (empty → detached)
ls -t .claude/handoffs/<branch>--*.md 2>/dev/null   # handoffs for THIS branch, newest first
```

- **If `/resume` was given an argument**, treat it as a session id (or unique prefix) and select `.claude/handoffs/*<arg>*.md` — an explicit argument overrides branch matching.
- **Otherwise, if the branch query returns matches**, select the most recently modified one (first line) — that is this branch's latest handoff.
- **If the branch query returns nothing**, fall back to all handoffs by recency: `ls -t .claude/handoffs/*.md 2>/dev/null`, and select the newest. Note to the user that no handoff matched the current branch and you fell back to the most recent overall.
- **If more than one candidate is plausible**, before committing, read the `## Session` and `## KPI / Objective` line of each and briefly list them (filename + mtime + objective) so the user can redirect if your pick is wrong.
- **If the directory is empty/missing**, also `Glob` for legacy `**/handoff.md` and `**/session-state.{md,json}`. If still nothing, tell the user no handoff exists and stop — do not fabricate state.

## 2. Read the chosen handoff, then detect drift against current git state

Read the selected file. Then run:

```bash
git rev-parse --short HEAD
git status --short --branch
```

Compare to the handoff's **Git Anchor**:
- If HEAD differs, the repo moved since the handoff was written. Run `git log --oneline <handoff-sha>..HEAD` to see what changed and flag it.
- If the dirty/changed file set differs materially, flag that too.
- Treat the handoff as a **stale hint** where it conflicts with live git state — the working tree is ground truth.

## 3. Load the Context Map

Read every file listed in the handoff's **Context Map** (and the `target_file` from the Execution Pointer) so you actually hold the code, not just its description. Skip files that no longer exist and note them.

## 4. Confirm, then resume

Emit a tight restoration brief to the user:
- which handoff was loaded (filename + its Session id + mtime), and the other candidates if any
- one-line objective (from KPI / Objective)
- where work stopped (Execution Pointer) and the immediate next instruction
- any drift detected in step 2, and any Context Map files now missing
- open questions / blockers needing their input

Then ask the user to confirm before making any edits. Honor the handoff's Anti-Context — do not re-attempt approaches it lists as rejected. Once confirmed, proceed from the execution pointer, using the verify commands to check your work.
