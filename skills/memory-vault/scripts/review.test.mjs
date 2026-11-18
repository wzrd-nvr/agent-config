import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { reviewNotes } from './review.mjs';

test('reviewNotes buckets broken, stale, unverified and excludes ok/na', () => {
  const vault = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  fs.mkdirSync(path.join(vault, 'global'), { recursive: true });
  const repo = fs.mkdtempSync(path.join(os.tmpdir(), 'repo-'));
  const g = (c) => execSync(c, { cwd: repo, stdio: 'pipe' });
  g('git init -q'); g('git config user.email t@t.t'); g('git config user.name t');
  fs.writeFileSync(path.join(repo, 'a.js'), 'v1'); g('git add -A'); g('git commit -q -m seed --date="2026-01-01T00:00:00"');
  fs.writeFileSync(path.join(repo, 'a.js'), 'v2'); g('git add -A'); g('git commit -q -m change --date="2026-07-01T00:00:00"');
  const w = (name, md) => fs.writeFileSync(path.join(vault, 'global', name),
    `---\nname: ${name.replace('.md','')}\ndescription: d\nmetadata:\n${md}\n---\nx`);
  w('brk.md', '  type: project\n  scope: global\n  verified: 2026-06-01\n  sources: gone.js');
  w('stl.md', '  type: reference\n  scope: global\n  verified: 2026-02-01\n  sources: a.js');
  w('unv.md', '  type: project\n  scope: global');
  w('okc.md', '  type: project\n  scope: global\n  verified: 2026-08-01\n  sources: a.js');
  w('fb.md',  '  type: feedback\n  scope: global');
  const r = reviewNotes(vault, repo);
  assert.deepEqual(r.broken.map((n) => n.data.name), ['brk']);
  assert.deepEqual(r.stale.map((n) => n.data.name), ['stl']);
  assert.deepEqual(r.unverified.map((n) => n.data.name), ['unv']);
});
