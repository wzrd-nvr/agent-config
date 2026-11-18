import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { spawnDetached, logLine, acquireLock, releaseLock } from './lib-hooks.mjs';

const HOOKS = path.dirname(new URL(import.meta.url).pathname);

function runStdinProbe(input) {
  const code = `import('${path.join(HOOKS, 'lib-hooks.mjs')}').then(async (m) => process.stdout.write(JSON.stringify(await m.readStdinJson())));`;
  return execFileSync(process.execPath, ['--input-type=module', '-e', code], { input }).toString();
}

test('readStdinJson parses valid JSON, null on garbage/empty', () => {
  assert.equal(runStdinProbe('{"a":1}'), '{"a":1}');
  assert.equal(runStdinProbe('not json'), 'null');
  assert.equal(runStdinProbe(''), 'null');
});

test('spawnDetached runs the script disconnected', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'det-'));
  const marker = path.join(dir, 'marker');
  const script = path.join(dir, 'job.mjs');
  fs.writeFileSync(script, `import fs from 'node:fs'; fs.writeFileSync(${JSON.stringify(marker)}, 'ran');`);
  spawnDetached(script);
  for (let i = 0; i < 40 && !fs.existsSync(marker); i++) await new Promise((r) => setTimeout(r, 50));
  assert.ok(fs.existsSync(marker));
});

test('logLine creates .logs and appends; never throws on bad vault', () => {
  const vault = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  logLine('hello world', vault);
  const log = fs.readFileSync(path.join(vault, '.logs', 'hooks.log'), 'utf8');
  assert.match(log, /hello world\n$/);
  logLine('no crash', '/nonexistent/deeply/bad');
});

test('acquireLock: fresh acquire, contended skip, stale takeover', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'lock-'));
  const lock = path.join(dir, '.sync.lock');
  assert.equal(acquireLock(lock), true);
  assert.equal(acquireLock(lock), false);
  const past = new Date(Date.now() - 10 * 60 * 1000);
  fs.utimesSync(lock, past, past);
  assert.equal(acquireLock(lock), true);
  releaseLock(lock);
  assert.equal(fs.existsSync(lock), false);
  releaseLock(lock); // idempotent, no throw
});
