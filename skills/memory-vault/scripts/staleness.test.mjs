import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { parseSources, noteStaleness } from './staleness.mjs';

function tmpRepoWithFile(name, contents) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'repo-'));
  const g = (c) => execSync(c, { cwd: dir, stdio: 'pipe' });
  g('git init -q'); g('git config user.email t@t.t'); g('git config user.name t');
  fs.writeFileSync(path.join(dir, name), contents);
  g('git add -A'); g(`git commit -q -m seed --date="2026-01-01T00:00:00"`);
  return { dir, g };
}
const note = (metadata, body = '') => ({ data: { name: 'n', description: 'd', metadata }, body });

test('parseSources splits comma list and trims', () => {
  assert.deepEqual(parseSources(note({ sources: ' a.js:1 , b.js ' })), ['a.js:1', 'b.js']);
  assert.deepEqual(parseSources(note({})), []);
});

test('feedback note is n/a; missing verified is unverified', () => {
  const { dir } = tmpRepoWithFile('a.js', 'x');
  assert.equal(noteStaleness(note({ type: 'feedback' }), dir).status, 'n/a');
  assert.equal(noteStaleness(note({ type: 'project', sources: 'a.js' }), dir).status, 'unverified');
});

test('ok when verified after last change; stale when a source changed after verified', () => {
  const { dir, g } = tmpRepoWithFile('a.js', 'v1');
  // verified in the future relative to the seed commit => ok
  assert.equal(noteStaleness(note({ type: 'project', sources: 'a.js', verified: '2026-06-01' }), dir).status, 'ok');
  // change the file after that verified date
  fs.writeFileSync(path.join(dir, 'a.js'), 'v2');
  g('git add -A'); g('git commit -q -m change --date="2026-07-01T00:00:00"');
  const r = noteStaleness(note({ type: 'project', sources: 'a.js:5', verified: '2026-06-01' }), dir);
  assert.equal(r.status, 'stale');
  assert.deepEqual(r.changed, ['a.js']);
});

test('broken when a source file does not exist', () => {
  const { dir } = tmpRepoWithFile('a.js', 'x');
  const r = noteStaleness(note({ type: 'reference', sources: 'gone.js', verified: '2026-06-01' }), dir);
  assert.equal(r.status, 'broken');
  assert.deepEqual(r.missing, ['gone.js']);
});

test('malformed verified date does not throw and is not stale', () => {
  const { dir } = tmpRepoWithFile('a.js', 'x');
  const r = noteStaleness(note({ type: 'project', sources: 'a.js', verified: 'not-a-date' }), dir);
  assert.notEqual(r.status, 'stale'); // degrades to ok, no throw
});

test('source names are never run through a shell', () => {
  const name = '$(touch pwned)';
  const { dir } = tmpRepoWithFile(name, 'x');
  noteStaleness(note({ type: 'project', sources: name, verified: '2026-06-01' }), dir);
  assert.equal(fs.existsSync(path.join(dir, 'pwned')), false);
  assert.equal(fs.existsSync(path.join(process.cwd(), 'pwned')), false);
});

test('sources outside the repo count as missing', () => {
  const { dir } = tmpRepoWithFile('a.js', 'x');
  const r = noteStaleness(note({ type: 'project', sources: '../a.js', verified: '2026-06-01' }), dir);
  assert.deepEqual(r.missing, ['../a.js']);
});
