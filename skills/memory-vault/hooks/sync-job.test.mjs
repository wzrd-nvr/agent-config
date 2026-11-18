// <HOOKS>/sync-job.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { syncJob } from './sync-job.mjs';
import { acquireLock, releaseLock } from './lib-hooks.mjs';

function tmpVault() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  const g = (c) => execSync(c, { cwd: dir, stdio: 'pipe' });
  g('git init -q'); g('git config user.email t@t.t'); g('git config user.name t');
  fs.mkdirSync(path.join(dir, 'global'), { recursive: true });
  fs.writeFileSync(path.join(dir, 'global', 'note-a.md'),
    '---\nname: note-a\ndescription: d\nmetadata:\n  type: feedback\n  scope: global\n---\nbody');
  return { dir, g };
}
function tmpRepo() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'repo-'));
  const g = (c) => execSync(c, { cwd: dir, stdio: 'pipe' });
  g('git init -q'); g('git config user.email t@t.t'); g('git config user.name t');
  g('git checkout -q -b main'); fs.writeFileSync(path.join(dir, 'x'), 'x'); g('git add -A'); g('git commit -q -m seed');
  return dir;
}

test('syncJob indexes, commits when dirty, no-ops when clean', () => {
  const { dir } = tmpVault();
  const repo = tmpRepo();
  assert.equal(syncJob('test', dir, repo), true);
  assert.ok(fs.readFileSync(path.join(dir, 'MEMORY.md'), 'utf8').includes('note-a'));
  const log1 = execSync('git log --oneline', { cwd: dir }).toString();
  assert.match(log1, /memory: auto-sync \(test\)/);
  assert.equal(syncJob('test', dir, repo), true);
  const log2 = execSync('git log --oneline', { cwd: dir }).toString();
  assert.equal(log1, log2); // clean second run adds no commit
  assert.equal(fs.existsSync(path.join(dir, '.sync.lock')), false);
});

test('syncJob skips when lock is held', () => {
  const { dir } = tmpVault();
  const repo = tmpRepo();
  const lock = path.join(dir, '.sync.lock');
  assert.equal(acquireLock(lock), true);
  assert.equal(syncJob('test', dir, repo), false);
  releaseLock(lock);
});
