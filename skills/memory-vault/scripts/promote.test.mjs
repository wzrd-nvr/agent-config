// <SKILL_DIR>/scripts/promote.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { promote } from './promote.mjs';
import { parseNote } from './lib.mjs';

function tmpVault() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  fs.mkdirSync(path.join(dir, 'global'), { recursive: true });
  fs.mkdirSync(path.join(dir, 'branches', 'feat-x'), { recursive: true });
  fs.writeFileSync(path.join(dir, 'branches', 'feat-x', 'x.md'),
    '---\nname: x\ndescription: d\nmetadata:\n  type: project\n  scope: branch\n  branch: feat-x\n  status: active\n---\nbody');
  return dir;
}

test('promote moves note to global and updates metadata', () => {
  const dir = tmpVault();
  const moved = promote('feat-x', dir);
  assert.deepEqual(moved, ['x.md']);
  assert.ok(!fs.existsSync(path.join(dir, 'branches', 'feat-x')));
  const { data } = parseNote(fs.readFileSync(path.join(dir, 'global', 'x.md'), 'utf8'));
  assert.equal(data.metadata.scope, 'global');
  assert.equal(data.metadata.status, 'merged');
  assert.equal(data.metadata.branch, undefined);
  assert.match(fs.readFileSync(path.join(dir, 'MEMORY.md'), 'utf8'), /global\/x\.md/);
});
