// <SKILL_DIR>/scripts/migrate-once.mjs
import fs from 'node:fs';
import path from 'node:path';
import { parseNote, serializeNote, slugify } from './lib.mjs';
import { buildIndex } from './build-index.mjs';

const ORPHANS = new Set([
  'page-manager-audit', 'page-manager-current', 'page-manager-deploy-orchestration',
  'page-designer-system', 'deploy-build-pipeline',
]);
const DROP = new Set(['feedback_no_coauthor']);
const PREFIX = /^(feedback|project|reference|user)_/;

function inferType(base, data) {
  if (data.metadata?.type) return data.metadata.type;
  const m = base.match(PREFIX);
  return m ? m[1] : 'reference';
}

function inferBranch(body) {
  const m = body.match(/branch[:\s`]+([A-Za-z0-9._/-]+)/i);
  return m ? m[1].replace(/[`.]+$/, '') : '';
}

export function migrate(vault) {
  const rootFiles = fs.readdirSync(vault)
    .filter((f) => f.endsWith('.md') && f !== 'MEMORY.md')
    .filter((f) => fs.statSync(path.join(vault, f)).isFile());

  const moves = [];
  const linkMap = new Map(); // any old key -> new slug

  // First pass: decide destination + new slug for each note
  const plan = [];
  for (const file of rootFiles) {
    const base = file.replace(/\.md$/, '');
    if (DROP.has(base)) { fs.rmSync(path.join(vault, file)); continue; }
    const raw = fs.readFileSync(path.join(vault, file), 'utf8');
    const { data, body } = parseNote(raw);
    if (!data.metadata) data.metadata = {};
    const slug = data.name ? slugify(data.name) : slugify(base.replace(PREFIX, ''));
    data.name = slug;
    data.metadata.type = inferType(base, data);

    let destDir;
    if (ORPHANS.has(base)) {
      data.metadata.scope = 'global';
      data.metadata.status = 'archived';
      destDir = path.join(vault, 'archive');
    } else {
      const branch = data.metadata.type === 'project' ? inferBranch(body) : '';
      if (branch) {
        data.metadata.scope = 'branch';
        data.metadata.branch = branch;
        data.metadata.status = data.metadata.status || 'active';
        destDir = path.join(vault, 'branches', branch);
      } else {
        data.metadata.scope = 'global';
        data.metadata.status = data.metadata.status || 'active';
        destDir = path.join(vault, 'global');
      }
    }
    // register candidate link keys -> new slug
    for (const key of [slug, base, slugify(base), slugify(base.replace(PREFIX, ''))]) {
      linkMap.set(key, slug);
    }
    plan.push({ file, data, body, destDir, slug });
  }

  // Second pass: rewrite wikilinks, write to destination, remove original
  const unresolved = [];
  for (const p of plan) {
    const rewritten = p.body.replace(/\[\[([^\]|#]+)([#|][^\]]*)?\]\]/g, (m, target, suffix = '') => {
      const key = target.trim();
      const mapped = linkMap.get(key) || linkMap.get(slugify(key));
      if (!mapped) { unresolved.push(`[[${key}]] in ${p.slug}`); return m; }
      return `[[${mapped}${suffix || ''}]]`;
    });
    fs.mkdirSync(p.destDir, { recursive: true });
    const dest = path.join(p.destDir, `${p.slug}.md`);
    fs.writeFileSync(dest, serializeNote(p.data, rewritten));
    fs.rmSync(path.join(vault, p.file));
    moves.push({ from: p.file, to: path.relative(vault, dest) });
  }

  buildIndex(vault);
  return { moves, unresolved };
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const vault = process.env.VAULT_DIR
    || '/Users/anivar/.claude/projects/-Users-anivar-Documents-GitHub-dash/memory';
  const { moves, unresolved } = migrate(vault);
  console.log(`Migrated ${moves.length} notes.`);
  for (const m of moves) console.log(`  ${m.from} -> ${m.to}`);
  if (unresolved.length) {
    console.log(`\n${unresolved.length} unresolved link(s) (fix manually):`);
    for (const u of unresolved) console.log(`  ${u}`);
  }
}
