import { test } from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { isVaultWrite } from './post-write-sync.mjs';

const HOOKS = path.dirname(new URL(import.meta.url).pathname);

test('isVaultWrite matches only paths inside the vault', () => {
  const vault = '/tmp/fake-vault';
  assert.equal(isVaultWrite({ tool_input: { file_path: '/tmp/fake-vault/global/n.md' } }, vault), true);
  assert.equal(isVaultWrite({ tool_input: { file_path: '/tmp/fake-vault-evil/n.md' } }, vault), false);
  assert.equal(isVaultWrite({ tool_input: { file_path: '/somewhere/else.md' } }, vault), false);
  assert.equal(isVaultWrite({ tool_input: {} }, vault), false);
  assert.equal(isVaultWrite(null, vault), false);
});

test('handler exits 0 on garbage stdin and non-vault paths', () => {
  const handler = path.join(HOOKS, 'post-write-sync.mjs');
  const out1 = execFileSync(process.execPath, [handler], { input: 'garbage' }).toString();
  assert.equal(out1, '');
  const out2 = execFileSync(process.execPath, [handler], {
    input: JSON.stringify({ tool_input: { file_path: '/not/the/vault.md' } }),
  }).toString();
  assert.equal(out2, '');
});
