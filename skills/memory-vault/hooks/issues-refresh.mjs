// detached worker: refresh issue mirror, then sync
import { execSync } from 'node:child_process';
import { syncIssues } from '../scripts/sync-issues.mjs';
import { logLine } from './lib-hooks.mjs';
import { syncJob } from './sync-job.mjs';

try {
  execSync('gh auth status', { stdio: 'ignore' });
  syncIssues();
  syncJob('issues');
  logLine('issues-refresh: mirror refreshed');
} catch (e) {
  logLine(`issues-refresh: skipped (${String(e.message).split('\n')[0]})`);
}
process.exit(0);
