// <SKILL_DIR>/scripts/build-index.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { buildIndex } from './build-index.mjs';

function tmpVault() {
	const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
	fs.mkdirSync(path.join(dir, 'global'), { recursive: true });
	fs.mkdirSync(path.join(dir, 'branches', 'feat-x'), { recursive: true });
	fs.writeFileSync(path.join(dir, 'global', 'terse-comments.md'),
		'---\nname: terse-comments\ndescription: keep comments terse\nmetadata:\n  type: feedback\n  scope: global\n---\nbody');
	fs.writeFileSync(path.join(dir, 'branches', 'feat-x', 'thing.md'),
		'---\nname: thing\ndescription: the thing\nmetadata:\n  type: project\n  scope: branch\n  branch: feat-x\n---\nbody');
	return dir;
}

test('buildIndex writes grouped MEMORY.md with correct paths', () => {
	const dir = tmpVault();
	const out = buildIndex(dir);
	assert.match(out, /## Feedback/);
	assert.match(out, /## Projects/);
	assert.match(out, /- \[terse-comments\]\(global\/terse-comments\.md\) — keep comments terse/);
	assert.match(out, /- \[thing\]\(branches\/feat-x\/thing\.md\) — the thing _\(branch: feat-x\)_/);
	assert.equal(fs.readFileSync(path.join(dir, 'MEMORY.md'), 'utf8'), out);
});

test('buildIndex groups issue notes under ## Issues', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  fs.mkdirSync(path.join(dir, 'global'), { recursive: true });
  fs.writeFileSync(path.join(dir, 'global', 'issue-801-x.md'),
    '---\nname: issue-801-x\ndescription: leaked keys\nmetadata:\n  type: issue\n  scope: global\n  status: active\n  issue: 801\n---\nb');
  const out = buildIndex(dir);
  assert.match(out, /## Issues/);
  assert.match(out, /- \[issue-801-x\]\(global\/issue-801-x\.md\) — leaked keys/);
});
