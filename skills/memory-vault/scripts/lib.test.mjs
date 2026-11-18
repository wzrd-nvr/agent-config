import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { slugify, parseNote, serializeNote, listNotes, findWikilinks } from './lib.mjs';

test('slugify produces kebab-case', () => {
  assert.equal(slugify('Shadcn Tokens are CSS-only'), 'shadcn-tokens-are-css-only');
});

test('parseNote reads top-level and metadata keys', () => {
  const { data, body } = parseNote(
    '---\nname: foo\ndescription: bar\nmetadata:\n  type: feedback\n  scope: global\n---\nBody [[x]] here'
  );
  assert.equal(data.name, 'foo');
  assert.equal(data.description, 'bar');
  assert.equal(data.metadata.type, 'feedback');
  assert.equal(data.metadata.scope, 'global');
  assert.equal(body.trim(), 'Body [[x]] here');
});

test('serializeNote round-trips through parseNote', () => {
  const data = { name: 'n', description: 'd', metadata: { type: 'project', scope: 'branch', branch: 'b', status: 'active' } };
  const round = parseNote(serializeNote(data, 'hello')).data;
  assert.deepEqual(round, data);
});

test('findWikilinks extracts targets, ignoring alias/heading suffixes', () => {
  assert.deepEqual(findWikilinks('see [[a]] and [[b|B]] and [[c#h]]'), ['a', 'b', 'c']);
});

test('listNotes scans note folders only', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  fs.mkdirSync(path.join(dir, 'global'));
  fs.writeFileSync(path.join(dir, 'global', 'a.md'), '---\nname: a\nmetadata:\n  type: feedback\n---\nx');
  fs.writeFileSync(path.join(dir, 'MEMORY.md'), 'index'); // must be ignored
  const notes = listNotes(dir);
  assert.equal(notes.length, 1);
  assert.equal(notes[0].data.name, 'a');
});

test('serializeNote emits issue and url metadata when present', () => {
  const data = { name: 'issue-801-x', description: 'd', metadata: { type: 'issue', scope: 'global', status: 'active', issue: '801', url: 'https://example/801' } };
  const text = serializeNote(data, 'body');
  assert.match(text, /^  issue: 801$/m);
  assert.match(text, /^  url: https:\/\/example\/801$/m);
  const round = parseNote(text).data.metadata;
  assert.equal(round.issue, '801');
  assert.equal(round.url, 'https://example/801');
});

test('serializeNote emits verified and sources metadata when present', () => {
  const data = { name: 'n', description: 'd', metadata: { type: 'project', scope: 'global', status: 'active', verified: '2026-07-27', sources: 'utils/db.js:47, models/Payments.js' } };
  const text = serializeNote(data, 'body');
  assert.match(text, /^  verified: 2026-07-27$/m);
  assert.match(text, /^  sources: utils\/db\.js:47, models\/Payments\.js$/m);
  const round = parseNote(text).data.metadata;
  assert.equal(round.verified, '2026-07-27');
  assert.equal(round.sources, 'utils/db.js:47, models/Payments.js');
});
