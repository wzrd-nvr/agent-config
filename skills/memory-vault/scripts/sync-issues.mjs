import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { slugify, serializeNote, listNotes, DEFAULT_VAULT, DEFAULT_REPO } from './lib.mjs';
import { buildIndex } from './build-index.mjs';

const ISSUE_STATE = 'open';

export function fetchIssues(repo, state) {
  const isPath = repo.startsWith('/') || repo.startsWith('.');
  const args = [
    ...(isPath ? [] : ['-R', repo]),
    'issue', 'list', '--state', state, '--limit', '500',
    '--json', 'number,title,body,labels,url,updatedAt,state',
  ];
  const out = execFileSync('gh', args, { cwd: isPath ? repo : undefined, stdio: ['ignore', 'pipe', 'pipe'] }).toString();
  return JSON.parse(out);
}

// Issue text is written by anyone with access to the repo, and the branch becomes a vault path.
function safeBranch(branch) {
  const valid = /^[A-Za-z0-9._/-]+$/.test(branch)
    && branch.split('/').every((part) => part !== '' && part !== '.' && part !== '..');
  return valid ? branch : '';
}

// Only labels scope an issue to a branch: applying one needs triage access, unlike writing an issue body.
function branchFromIssue(issue) {
  for (const l of issue.labels || []) {
    const m = /^branch:(.+)$/.exec(l.name || '');
    if (m) return safeBranch(m[1].trim());
  }
  return '';
}

export function issueToNote(issue) {
  const name = `issue-${issue.number}-${slugify(issue.title)}`;
  const closed = String(issue.state || '').toUpperCase() === 'CLOSED';
  const branch = branchFromIssue(issue);
  const data = {
    name,
    description: issue.title,
    metadata: {
      type: 'issue',
      scope: branch ? 'branch' : 'global',
      status: closed ? 'closed' : 'active',
      issue: issue.number,
      url: issue.url,
    },
  };
  if (branch) data.metadata.branch = branch;
  const labels = (issue.labels || []).map((l) => l.name).join(', ');
  const body = `[#${issue.number}](${issue.url}) · labels: ${labels || '(none)'}\n\n${issue.body || ''}`;
  let destRel;
  if (closed) destRel = `archive/${name}.md`;
  else if (branch) destRel = `branches/${branch}/${name}.md`;
  else destRel = `global/${name}.md`;
  return { data, body, destRel };
}

export function syncIssues({ vault = DEFAULT_VAULT, repo = DEFAULT_REPO, state = ISSUE_STATE, fetch = fetchIssues } = {}) {
  const open = fetch(repo, state);
  const closed = fetch(repo, 'closed');
  const existing = new Map(
    listNotes(vault).filter((n) => n.data.metadata?.type === 'issue')
      .map((n) => [String(n.data.metadata.issue), n])
  );
  const result = { added: [], updated: [], archived: [] };

  const writeNote = (issue, bucket) => {
    const { data, body, destRel } = issueToNote(issue);
    const dest = path.resolve(vault, destRel);
    if (!dest.startsWith(path.resolve(vault) + path.sep)) throw new Error(`refusing to write outside vault: ${destRel}`);
    const prev = existing.get(String(issue.number));
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.writeFileSync(dest, serializeNote(data, body));
    if (prev && path.resolve(prev.path) !== path.resolve(dest)) fs.rmSync(prev.path);
    result[bucket].push(destRel);
  };

  for (const issue of open) {
    const prev = existing.get(String(issue.number));
    if (!prev) writeNote(issue, 'added');
    else writeNote(issue, 'updated');
  }
  for (const issue of closed) {
    if (existing.has(String(issue.number))) writeNote(issue, 'archived');
  }

  buildIndex(vault);
  return result;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const r = syncIssues({});
  console.log(`Issues synced — added ${r.added.length}, updated ${r.updated.length}, archived ${r.archived.length}`);
}
