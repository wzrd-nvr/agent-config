// <HOOKS>/post-merge.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { autoPromote } from './post-merge.mjs';

function fixture() {
  const repo = fs.mkdtempSync(path.join(os.tmpdir(), 'repo-'));
  const g = (c) => execSync(c, { cwd: repo, stdio: 'pipe' });
  g('git init -q'); g('git config user.email t@t.t'); g('git config user.name t');
  g('git checkout -q -b main'); fs.writeFileSync(path.join(repo, 'a'), '1'); g('git add -A'); g('git commit -q -m seed');
  g('git checkout -q -b feat-x'); fs.writeFileSync(path.join(repo, 'b'), '2'); g('git add -A'); g('git commit -q -m feat');
  g('git checkout -q main'); g('git merge -q feat-x');
  g('git checkout -q -b feat-open'); fs.writeFileSync(path.join(repo, 'c'), '3'); g('git add -A'); g('git commit -q -m wip');
  g('git checkout -q main');

  const vault = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  const w = (rel, name, branch) => {
    fs.mkdirSync(path.dirname(path.join(vault, rel)), { recursive: true });
    fs.writeFileSync(path.join(vault, rel),
      `---\nname: ${name}\ndescription: d\nmetadata:\n  type: project\n  scope: branch\n  branch: ${branch}\n  status: active\n---\nbody`);
  };
  w('branches/feat-x/merged-note.md', 'merged-note', 'feat-x');
  w('branches/feat-open/open-note.md', 'open-note', 'feat-open');
  return { repo, vault, g };
}

test('autoPromote promotes only merged-branch notes, from main', () => {
  const { repo, vault } = fixture();
  const r = autoPromote(repo, vault);
  assert.deepEqual(r.promoted, [{ branch: 'feat-x', moved: ['merged-note.md'] }]);
  assert.ok(fs.existsSync(path.join(vault, 'global', 'merged-note.md')));
  assert.ok(!fs.existsSync(path.join(vault, 'branches', 'feat-x')));
  assert.ok(fs.existsSync(path.join(vault, 'branches', 'feat-open', 'open-note.md')));
});

test('autoPromote no-ops when not on main', () => {
  const { repo, vault, g } = fixture();
  g('git checkout -q feat-open');
  const r = autoPromote(repo, vault);
  assert.equal(r.promoted.length, 0);
  assert.match(r.skipped, /not main/);
  assert.ok(fs.existsSync(path.join(vault, 'branches', 'feat-x', 'merged-note.md')));
});
