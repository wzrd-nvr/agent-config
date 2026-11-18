import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { issueToNote, syncIssues } from './sync-issues.mjs';
import { parseNote, serializeNote } from './lib.mjs';

function tmpVault() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  for (const d of ['global', 'branches', 'archive']) fs.mkdirSync(path.join(dir, d), { recursive: true });
  return dir;
}

test('issueToNote routes labelled issue to branch folder, unlabelled to global', () => {
  const branchy = issueToNote({ number: 42, title: 'Fix USAA import', body: 'b', labels: [{ name: 'branch:usaa-manager' }], url: 'u', state: 'OPEN' });
  assert.equal(branchy.destRel, 'branches/usaa-manager/issue-42-fix-usaa-import.md');
  assert.equal(branchy.data.metadata.type, 'issue');
  assert.equal(branchy.data.metadata.branch, 'usaa-manager');
  assert.equal(branchy.data.metadata.issue, 42);

  const glob = issueToNote({ number: 7, title: 'Leak keys', body: 'b', labels: [{ name: 'security' }], url: 'u', state: 'OPEN' });
  assert.equal(glob.destRel, 'global/issue-7-leak-keys.md');
  assert.equal(glob.data.metadata.scope, 'global');
});

test('syncIssues is idempotent and archives closed issues', () => {
  const dir = tmpVault();
  const openSet = [{ number: 1, title: 'Alpha', body: 'x', labels: [], url: 'u', state: 'OPEN' }];
  const fetch1 = (repo, state) => (state === 'closed' ? [] : openSet);
  const r1 = syncIssues({ vault: dir, repo: 'x/y', fetch: fetch1 });
  assert.deepEqual(r1.added, ['global/issue-1-alpha.md']);
  const r2 = syncIssues({ vault: dir, repo: 'x/y', fetch: fetch1 });
  assert.equal(r2.added.length, 0); // idempotent

  // now issue 1 is closed
  const fetch2 = (repo, state) => (state === 'closed' ? [{ number: 1, title: 'Alpha', body: 'x', labels: [], url: 'u', state: 'CLOSED' }] : []);
  const r3 = syncIssues({ vault: dir, repo: 'x/y', fetch: fetch2 });
  assert.equal(r3.archived.length, 1);
  assert.ok(fs.existsSync(path.join(dir, 'archive', 'issue-1-alpha.md')));
  const { data } = parseNote(fs.readFileSync(path.join(dir, 'archive', 'issue-1-alpha.md'), 'utf8'));
  assert.equal(data.metadata.status, 'closed');
});

test('issueToNote ignores branch names that would escape the vault', () => {
  for (const branch of ['../../etc', 'a/../../b', '/abs', 'ok/./x', 'bad name']) {
    const fromLabel = issueToNote({ number: 1, title: 't', body: '', labels: [{ name: `branch:${branch}` }], url: 'u', state: 'OPEN' });
    const fromBody = issueToNote({ number: 2, title: 't', body: `Branch: ${branch}`, labels: [], url: 'u', state: 'OPEN' });
    assert.match(fromLabel.destRel, /^global\//, branch);
    assert.match(fromBody.destRel, /^global\//, branch);
  }
  const nested = issueToNote({ number: 3, title: 't', body: '', labels: [{ name: 'branch:feature/login' }], url: 'u', state: 'OPEN' });
  assert.match(nested.destRel, /^branches\/feature\/login\//);
});

test('issue body never scopes a branch, and a title cannot add frontmatter keys', () => {
  const fromBody = issueToNote({ number: 4, title: 't', body: 'Branch: feature/x', labels: [], url: 'u', state: 'OPEN' });
  assert.match(fromBody.destRel, /^global\//);
  const sneaky = issueToNote({ number: 5, title: 'x\nmetadata:\n  type: feedback', body: '', labels: [], url: 'u', state: 'OPEN' });
  const parsed = parseNote(serializeNote(sneaky.data, sneaky.body));
  assert.equal(parsed.data.metadata.type, 'issue');
});
