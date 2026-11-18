---
name: memory-vault
description: Maintain the Dash Obsidian memory vault — capture notes, keep the graph/index consistent (sync), recall branch-aware context, and promote branch notes to global on merge. Use when reading or writing Dash project memory, when a branch merges, or when the memory graph/index may have drifted.
---

# Memory Vault

Vault: `~/.claude/projects/<Dash repo path with every non-alphanumeric character as ->/memory`
(override with `VAULT_DIR`). Dash repo: `~/Documents/GitHub/dash` (override with `DASH_REPO`).
Scripts: `~/.claude/skills/memory-vault/scripts`

Notes obey: `filename == frontmatter name == wikilink target` (kebab-case). Layout:
`global/` (stable + merged), `branches/<branch>/` (active branch work), `archive/`.

## Modes

### capture
Create a note. Choose folder by scope: branch work → `branches/<current-branch>/`,
otherwise `global/`. Write frontmatter per the schema below, then run **sync**.
```yaml
---
name: <kebab-slug>            # == filename
description: <one-line recall hook>
metadata:
  type: user | feedback | project | reference
  scope: global | branch
  branch: <branch>            # only when scope: branch
  status: active | merged | archived
---
```

### sync  (run after ANY memory change)
Normalizes filenames, rebuilds `MEMORY.md`, and reports broken links.
```bash
node ~/.claude/skills/memory-vault/scripts/build-index.mjs
node ~/.claude/skills/memory-vault/scripts/lint.mjs   # must print "lint OK"
```
Then commit:
```bash
git -C <vault> add -A
git -C <vault> commit -m "memory: <what changed>"
```

### recall
Ranked, branch-aware surfacing. Pass a topic to steer it, or omit to auto-derive from git state.
Always-loads user/feedback + current-branch (and ancestor-branch) notes; ranks global
project/reference/issue notes by relevance and adds their linked neighbors.
```bash
node ~/.claude/skills/memory-vault/scripts/recall.mjs "optional topic"
```

### sync-issues  (read-only mirror of GitHub issues)
Pulls OPEN issues from the Dash repo into the vault as `type: issue` notes so recall surfaces
them. Label an issue `branch:<name>` to scope it to
that branch's folder; otherwise it lands in `global/`. Closed issues move to `archive/` on
re-sync. Never writes to GitHub. Requires an authenticated `gh`.
```bash
node ~/.claude/skills/memory-vault/scripts/sync-issues.mjs
```
Then run **sync** (build-index is already run by sync-issues) and commit the vault.

### review  (accuracy audit)
Lists notes whose source anchors broke, went stale, or were never verified — for a
reconfirm-or-archive pass. Staleness is computed against the Dash repo via git.
```bash
node ~/.claude/skills/memory-vault/scripts/review.mjs
```

## Automation (hooks — Unit C)
Registered in the Dash repo's `.claude/settings.local.json` (gitignored) + `.git/hooks/post-merge`.
On a new machine, run `zsh ~/.claude/skills/memory-vault/install.sh [dash-repo-path]` once to
create the vault and register both:
- **SessionStart** → injects ranked recall for the current branch, this tools cheatsheet, and the
  inline capture contract; kicks a detached GitHub-issue mirror refresh (skipped if `gh` is
  unauthenticated).
- **PostToolUse (Write|Edit)** → any write inside the vault triggers a detached sync
  (index + lint + auto-commit `memory: auto-sync (<trigger>)`), lockfile-guarded (`.sync.lock`).
- **Stop** → backstop sync at session end.
- **git post-merge (Dash repo)** → on `main`, promotes `branches/<name>/` notes whose branch is
  merged, then syncs.

Hooks always exit 0; failures log to `<vault>/.logs/hooks.log`. Manual **sync** is now rarely
needed. To disable: remove the three `memory-vault/hooks` entries from
`dash/.claude/settings.local.json` and delete `dash/.git/hooks/post-merge`.

**Capture stays human-gated:** propose a note inline (name, type, scope, one-line description),
get approval, then write it — never write memory without approval.

## Source anchoring (project & reference notes)
Anchor code-related notes to the files they describe so drift is detectable:
```yaml
metadata:
  verified: 2026-07-27                        # date you last confirmed this note true
  sources: utils/db.js:47, models/Payments.js  # repo-relative files (optionally :line)
```
- `recall` tags a surfaced note `[stale]` if a source changed since `verified`, `[broken]` if a
  source file is gone.
- `lint` FAILS on a broken anchor (missing source file).
- To reconfirm a note, re-check it and set `verified:` to today, then run **sync**.
- Applies to `project`/`reference` notes only; `feedback`/`user` (guidance) and `issue`
  (GitHub-managed) notes are never anchored.

### promote  (when a branch merges to main)
Move that branch's notes into `global/`, then sync + commit.
```bash
node ~/.claude/skills/memory-vault/scripts/promote.mjs <branch>
```

### branch  (optional, rare — big isolated effort)
Physically branch the vault: `git -C <vault> checkout -b vault/<effort>`.
WARNING: Claude auto-loads whatever is checked out — return to the default branch
(`git -C <vault> checkout main`) when done, or memory will reflect the wrong state.

## Migration caveat (one-time script)
`scripts/migrate-once.mjs` infers a note's branch from prose and can guess wrong on notes
that merely mention the word "branch". After running it, review `branches/<...>/` folder
names against real git branches (`git -C <dash-repo> show-ref --heads`) and re-scope any
that don't match a real/active branch (global if merged or branchless).
