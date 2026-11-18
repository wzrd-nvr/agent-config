// <HOOKS>/post-merge.mjs
import fs from 'node:fs';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { DEFAULT_VAULT, DEFAULT_REPO } from '../scripts/lib.mjs';
import { promote } from '../scripts/promote.mjs';
import { logLine } from './lib-hooks.mjs';
import { syncJob } from './sync-job.mjs';

export function autoPromote(repo = DEFAULT_REPO, vault = DEFAULT_VAULT) {
  const out = { promoted: [], skipped: '' };
  let current = '';
  try { current = execSync('git branch --show-current', { cwd: repo }).toString().trim(); }
  catch { out.skipped = 'not a git repo'; return out; }
  if (current !== 'main') { out.skipped = `on ${current}, not main`; return out; }
  const bdir = path.join(vault, 'branches');
  if (!fs.existsSync(bdir)) return out;
  let merged = [];
  try {
    merged = execSync("git branch --merged main --format='%(refname:short)'", { cwd: repo })
      .toString().split('\n').map((s) => s.trim()).filter(Boolean);
  } catch { out.skipped = 'merged-list failed'; return out; }
  for (const name of fs.readdirSync(bdir)) {
    if (!merged.includes(name)) continue;
    const moved = promote(name, vault);
    if (moved.length) out.promoted.push({ branch: name, moved });
  }
  return out;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  try {
    const r = autoPromote();
    if (r.promoted.length) syncJob('post-merge');
    logLine(`post-merge: ${JSON.stringify(r)}`);
  } catch (e) {
    logLine(`post-merge: error ${e.message}`);
  }
  process.exit(0);
}
