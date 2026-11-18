// <SKILL_DIR>/scripts/lint.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { lint } from './lint.mjs';
import { buildIndex } from './build-index.mjs';
import { execSync } from 'node:child_process';
import { noteStaleness } from './staleness.mjs'; // ensure module resolves in this suite

function tmpVault() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  fs.mkdirSync(path.join(dir, 'global'), { recursive: true });
  return dir;
}

test('lint passes for a consistent vault', () => {
  const dir = tmpVault();
  fs.writeFileSync(path.join(dir, 'global', 'a.md'),
    '---\nname: a\ndescription: d\nmetadata:\n  type: feedback\n---\nlinks [[b]]');
  fs.writeFileSync(path.join(dir, 'global', 'b.md'),
    '---\nname: b\ndescription: d\nmetadata:\n  type: feedback\n---\nno links');
  buildIndex(dir);
  assert.deepEqual(lint(dir), []);
});

test('lint flags unresolved link, name mismatch, and missing index entry', () => {
  const dir = tmpVault();
  fs.writeFileSync(path.join(dir, 'global', 'a.md'),
    '---\nname: WRONG\ndescription: d\nmetadata:\n  type: feedback\n---\n[[ghost]]');
  fs.writeFileSync(path.join(dir, 'MEMORY.md'), '# empty index\n');
  const errs = lint(dir).join('\n');
  assert.match(errs, /name\/filename mismatch/);
  assert.match(errs, /unresolved link \[\[ghost\]\]/);
  assert.match(errs, /missing from MEMORY\.md/);
});

test('lint flags a broken source anchor but not a stale one', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  fs.mkdirSync(path.join(dir, 'global'), { recursive: true });
  const repo = fs.mkdtempSync(path.join(os.tmpdir(), 'repo-'));
  const g = (c) => execSync(c, { cwd: repo, stdio: 'pipe' });
  g('git init -q'); g('git config user.email t@t.t'); g('git config user.name t');
  fs.writeFileSync(path.join(repo, 'exists.js'), 'x'); g('git add -A'); g('git commit -q -m seed');
  // broken: cites a missing file
  fs.writeFileSync(path.join(dir, 'global', 'brk.md'),
    '---\nname: brk\ndescription: d\nmetadata:\n  type: project\n  scope: global\n  verified: 2026-06-01\n  sources: gone.js\n---\nbody');
  // valid-anchor note
  fs.writeFileSync(path.join(dir, 'global', 'okc.md'),
    '---\nname: okc\ndescription: d\nmetadata:\n  type: project\n  scope: global\n  verified: 2026-06-01\n  sources: exists.js\n---\nbody');
  buildIndex(dir);
  const errs = lint(dir, repo).join('\n');
  assert.match(errs, /broken source anchor gone\.js in global\/brk\.md/);
  assert.doesNotMatch(errs, /okc\.md/);
});
