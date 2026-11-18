import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { DEFAULT_VAULT } from '../scripts/lib.mjs';
import { recallRanked, renderRecall } from '../scripts/recall.mjs';
import { readStdinJson, spawnDetached, logLine } from './lib-hooks.mjs';

const HOOKS = path.dirname(fileURLToPath(import.meta.url));
const SCRIPTS = path.join(HOOKS, '..', 'scripts');

const CHEATSHEET = `## Memory tools (memory-vault skill)
- recall: \`node ${SCRIPTS}/recall.mjs "topic"\` — ranked, branch-aware memory (auto-derives query from git state if omitted)
- review: \`node ${SCRIPTS}/review.mjs\` — list broken/stale/unverified notes for a reconfirm-or-archive pass
- sync-issues: \`node ${SCRIPTS}/sync-issues.mjs\` — refresh the GitHub issue mirror (auto-runs at session start)
- promote: \`node ${SCRIPTS}/promote.mjs <branch>\` — move merged-branch notes to global (auto-runs on merge to main)
- sync (index+lint+commit) runs automatically in the background after any vault write; manual: \`node ${HOOKS}/sync-job.mjs manual\``;

const CAPTURE_CONTRACT = `## Memory capture contract (human-gated)
When something memory-worthy emerges (a decision, correction, constraint, or non-obvious why),
propose it INLINE immediately: state the note name (kebab slug), type (user|feedback|project|reference),
scope (global or branch:<name>), and a one-line description, then ask for approval.
On approval, write the note to the vault per the memory-vault SKILL.md schema (add sources:/verified:
frontmatter for project/reference notes) — background sync handles index/lint/commit.
NEVER write to memory without approval.`;

async function main() {
  const payload = await readStdinJson();
  if (!fs.existsSync(DEFAULT_VAULT)) throw new Error(`vault missing: ${DEFAULT_VAULT}`);
  if (process.env.MV_SKIP_ISSUE_REFRESH !== '1') spawnDetached(path.join(HOOKS, 'issues-refresh.mjs'));
  const r = recallRanked({ cwd: payload?.cwd || process.cwd() });
  const additionalContext = [renderRecall(r), CHEATSHEET, CAPTURE_CONTRACT].join('\n\n');
  process.stdout.write(JSON.stringify({
    hookSpecificOutput: { hookEventName: 'SessionStart', additionalContext },
  }));
}

main().catch((e) => logLine(`session-start: error ${e.message}`));
// no process.exit(): a large additionalContext write to a pipe can be truncated by exit(0).
// Nothing holds the event loop (stdin consumed, spawn unref'd), so the process exits 0 naturally.
