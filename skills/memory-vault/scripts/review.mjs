import { DEFAULT_VAULT, DEFAULT_REPO, listNotes } from './lib.mjs';
import { noteStaleness } from './staleness.mjs';

export function reviewNotes(vault = DEFAULT_VAULT, repo = DEFAULT_REPO) {
  const out = { broken: [], stale: [], unverified: [] };
  for (const n of listNotes(vault)) {
    const st = noteStaleness(n, repo).status;
    if (st === 'broken') out.broken.push(n);
    else if (st === 'stale') out.stale.push(n);
    else if (st === 'unverified') out.unverified.push(n);
  }
  return out;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const r = reviewNotes();
  console.log(`# Memory review — repo: ${DEFAULT_REPO}\n`);
  console.log('## Broken (source file gone — fix or archive)');
  for (const n of r.broken) console.log(`- ${n.data.name} — ${n.data.description || ''}`);
  console.log('\n## Stale (source changed since verified — reconfirm)');
  for (const n of r.stale) console.log(`- ${n.data.name} — ${n.data.description || ''}   [verified: ${n.data.metadata.verified}]`);
  console.log('\n## Unverified (no sources/verified date)');
  for (const n of r.unverified) console.log(`- ${n.data.name} — ${n.data.description || ''}`);
}
