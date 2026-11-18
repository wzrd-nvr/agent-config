// <HOOKS>/sync-job.mjs
import path from 'node:path';
import { execSync } from 'node:child_process';
import { DEFAULT_VAULT, DEFAULT_REPO } from '../scripts/lib.mjs';
import { buildIndex } from '../scripts/build-index.mjs';
import { lint } from '../scripts/lint.mjs';
import { acquireLock, releaseLock, logLine } from './lib-hooks.mjs';

export function syncJob(trigger = 'manual', vault = DEFAULT_VAULT, repo = DEFAULT_REPO) {
  const lock = path.join(vault, '.sync.lock');
  if (!acquireLock(lock)) { logLine(`sync-job(${trigger}): lock held, skipped`, vault); return false; }
  try {
    buildIndex(vault);
    const errs = lint(vault, repo);
    if (errs.length) logLine(`sync-job(${trigger}): lint errors: ${errs.join(' | ')}`, vault);
    const dirty = execSync("git status --porcelain -- . ':(exclude).sync.lock' ':(exclude).logs'", { cwd: vault }).toString().trim();
    if (dirty) {
      execSync("git add -A -- . ':(exclude).sync.lock' ':(exclude).logs'", { cwd: vault });
      execSync(`git commit -q -m "memory: auto-sync (${trigger})"`, { cwd: vault });
      logLine(`sync-job(${trigger}): committed`, vault);
    }
    return true;
  } catch (e) {
    logLine(`sync-job(${trigger}): error ${e.message}`, vault);
    return false;
  } finally {
    releaseLock(lock);
  }
}

if (import.meta.url === `file://${process.argv[1]}`) {
  syncJob(process.argv[2] || 'manual');
  process.exit(0);
}
