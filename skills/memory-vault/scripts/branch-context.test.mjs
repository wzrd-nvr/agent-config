import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { resolveBranch, ancestorBranches, autoContext } from './branch-context.mjs';

function tmpRepo() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'repo-'));
  const g = (cmd) => execSync(cmd, { cwd: dir, stdio: 'pipe' });
  g('git init -q');
  g('git config user.email t@t.t'); g('git config user.name t');
  g('git checkout -q -b main');
  fs.writeFileSync(path.join(dir, 'f.txt'), 'hello apr rounding');
  g('git add -A'); g('git commit -q -m "seed apr rounding work"');
  return { dir, g };
}

test('resolveBranch returns the checked-out branch and repo root', () => {
  const { dir } = tmpRepo();
  const r = resolveBranch(dir);
  assert.equal(r.branch, 'main');
  assert.equal(fs.realpathSync(r.repoRoot), fs.realpathSync(dir));
});

test('ancestorBranches finds a parent and excludes a sibling', () => {
  const { dir, g } = tmpRepo();
  g('git checkout -q -b feature');            // feature descends from main
  const anc = ancestorBranches(dir, 'feature');
  assert.ok(anc.includes('main'));
  assert.ok(!anc.includes('feature'));
});

test('autoContext includes a recent commit subject; not-a-repo is empty', () => {
  const { dir } = tmpRepo();
  const ctx = autoContext(dir, 'main');
  assert.match(ctx, /apr rounding/);
  const none = resolveBranch(os.tmpdir());     // tmpdir root is not a repo
  assert.equal(none.branch, '');
});
