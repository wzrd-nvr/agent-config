import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync, execSync } from 'node:child_process';

const HOOKS = path.dirname(new URL(import.meta.url).pathname);
const HANDLER = path.join(HOOKS, 'session-start.mjs');

function tmpRepo() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'repo-'));
  const g = (c) => execSync(c, { cwd: dir, stdio: 'pipe' });
  g('git init -q'); g('git config user.email t@t.t'); g('git config user.name t');
  g('git checkout -q -b main'); fs.writeFileSync(path.join(dir, 'x.js'), 'x'); g('git add -A'); g('git commit -q -m seed');
  return dir;
}
function tmpVault() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  fs.mkdirSync(path.join(dir, 'global'), { recursive: true });
  fs.writeFileSync(path.join(dir, 'global', 'fb-note.md'),
    '---\nname: fb-note\ndescription: always loaded feedback\nmetadata:\n  type: feedback\n  scope: global\n---\nbody');
  return dir;
}

test('session-start emits SessionStart additionalContext with recall + cheatsheet + contract', () => {
  const repo = tmpRepo(); const vault = tmpVault();
  const out = execFileSync(process.execPath, [HANDLER], {
    input: JSON.stringify({ cwd: repo }),
    env: { ...process.env, VAULT_DIR: vault, DASH_REPO: repo, MV_SKIP_ISSUE_REFRESH: '1' },
  }).toString();
  const j = JSON.parse(out);
  assert.equal(j.hookSpecificOutput.hookEventName, 'SessionStart');
  const ctx = j.hookSpecificOutput.additionalContext;
  assert.match(ctx, /# Recall — branch: main/);
  assert.match(ctx, /fb-note — always loaded feedback/);
  assert.match(ctx, /## Memory tools/);
  assert.match(ctx, /## Memory capture contract/);
  assert.match(ctx, /NEVER write to memory without approval/);
});

test('session-start exits 0 and stays silent on a broken vault', () => {
  const repo = tmpRepo();
  const out = execFileSync(process.execPath, [HANDLER], {
    input: '{}',
    env: { ...process.env, VAULT_DIR: '/nonexistent/vault', DASH_REPO: repo, MV_SKIP_ISSUE_REFRESH: '1' },
  }).toString();
  assert.equal(out, '');
});
