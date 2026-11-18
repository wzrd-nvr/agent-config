// <SKILL_DIR>/scripts/lint.mjs
import fs from 'node:fs';
import path from 'node:path';
import { DEFAULT_VAULT, DEFAULT_REPO, listNotes, findWikilinks } from './lib.mjs';
import { noteStaleness } from './staleness.mjs';

export function lint(vault = DEFAULT_VAULT, repo = DEFAULT_REPO) {
  const notes = listNotes(vault);
  const errors = [];
  const slugs = new Set(notes.map((n) => path.basename(n.rel, '.md')));
  for (const n of notes) {
    const file = path.basename(n.rel, '.md');
    if (n.data.name && n.data.name !== file)
      errors.push(`name/filename mismatch: ${n.rel} (name: ${n.data.name})`);
  }
  for (const n of notes) {
    for (const link of findWikilinks(n.body)) {
      if (!slugs.has(link)) errors.push(`unresolved link [[${link}]] in ${n.rel}`);
    }
  }
  const indexPath = path.join(vault, 'MEMORY.md');
  const index = fs.existsSync(indexPath) ? fs.readFileSync(indexPath, 'utf8') : '';
  for (const n of notes) {
    if (!index.includes(`(${n.rel})`)) errors.push(`note missing from MEMORY.md: ${n.rel}`);
  }
  for (const n of notes) {
    const st = noteStaleness(n, repo);
    if (st.status === 'broken') {
      for (const f of st.missing) errors.push(`broken source anchor ${f} in ${n.rel}`);
    }
  }
  return errors;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const errors = lint();
  if (errors.length) { console.error(errors.join('\n')); process.exit(1); }
  console.log('lint OK');
}
