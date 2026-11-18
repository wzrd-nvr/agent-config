// <SKILL_DIR>/scripts/promote.mjs
import fs from 'node:fs';
import path from 'node:path';
import { DEFAULT_VAULT, listNotes, serializeNote } from './lib.mjs';
import { buildIndex } from './build-index.mjs';

export function promote(branch, vault = DEFAULT_VAULT) {
  const notes = listNotes(vault).filter(
    (n) => n.data.metadata?.scope === 'branch' && n.data.metadata?.branch === branch
  );
  const moved = [];
  for (const n of notes) {
    n.data.metadata.scope = 'global';
    n.data.metadata.status = 'merged';
    delete n.data.metadata.branch;
    const base = path.basename(n.rel);
    const dest = path.join(vault, 'global', base);
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.writeFileSync(dest, serializeNote(n.data, n.body));
    fs.rmSync(n.path);
    moved.push(base);
  }
  const bdir = path.join(vault, 'branches', branch);
  if (fs.existsSync(bdir) && fs.readdirSync(bdir).length === 0) fs.rmdirSync(bdir);
  buildIndex(vault);
  return moved;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const branch = process.argv[2];
  if (!branch) { console.error('usage: promote.mjs <branch>'); process.exit(1); }
  const moved = promote(branch);
  console.log(`Promoted ${moved.length} note(s) to global: ${moved.join(', ') || '(none)'}`);
}
