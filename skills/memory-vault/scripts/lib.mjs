import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

// Hooks set DASH_REPO; run by hand, the scripts expect to be started from the Dash checkout.
export const DEFAULT_REPO = process.env.DASH_REPO || process.cwd();
// Claude Code keeps per-project data under ~/.claude/projects/<project path with separators as dashes>.
export const DEFAULT_VAULT = process.env.VAULT_DIR
  || path.join(os.homedir(), '.claude', 'projects', DEFAULT_REPO.replace(/[^A-Za-z0-9]/g, '-'), 'memory');

const NOTE_DIRS = ['global', 'branches', 'archive'];

export function slugify(s) {
  return String(s).toLowerCase().trim()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

function stripQuotes(v) {
  return v.trim().replace(/^["']|["']$/g, '');
}

export function parseNote(content) {
  const m = content.match(/^---\n([\s\S]*?)\n---\n?([\s\S]*)$/);
  if (!m) return { data: { metadata: {} }, body: content };
  const [, fm, body] = m;
  const data = { metadata: {} };
  let inMeta = false;
  for (const line of fm.split('\n')) {
    if (!line.trim()) continue;
    if (/^metadata:\s*$/.test(line)) { inMeta = true; continue; }
    const meta = line.match(/^\s{2,}([A-Za-z0-9_]+):\s*(.*)$/);
    const top = line.match(/^([A-Za-z0-9_]+):\s*(.*)$/);
    if (inMeta && meta) data.metadata[meta[1]] = stripQuotes(meta[2]);
    else if (top) { inMeta = false; data[top[1]] = stripQuotes(top[2]); }
  }
  return { data, body };
}

export function serializeNote(data, body) {
  const md = data.metadata || {};
  // A line break inside a value would start a new frontmatter key, e.g. from an issue title.
  const oneLine = (v) => String(v).replace(/[\r\n]+/g, ' ');
  const lines = ['---'];
  if (data.name != null) lines.push(`name: ${oneLine(data.name)}`);
  if (data.description != null) lines.push(`description: ${oneLine(data.description)}`);
  lines.push('metadata:');
  for (const k of ['type', 'scope', 'branch', 'status', 'issue', 'url', 'verified', 'sources']) {
    if (md[k] != null && md[k] !== '') lines.push(`  ${k}: ${oneLine(md[k])}`);
  }
  lines.push('---');
  return lines.join('\n') + '\n' + body.replace(/^\n+/, '');
}

export function listNotes(vault = DEFAULT_VAULT) {
  const out = [];
  const walk = (d) => {
    if (!fs.existsSync(d)) return;
    for (const entry of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, entry.name);
      if (entry.isDirectory()) walk(p);
      else if (entry.name.endsWith('.md')) {
        const content = fs.readFileSync(p, 'utf8');
        out.push({ path: p, rel: path.relative(vault, p), ...parseNote(content), content });
      }
    }
  };
  for (const dir of NOTE_DIRS) walk(path.join(vault, dir));
  return out;
}

export function findWikilinks(body) {
  return [...body.matchAll(/\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]/g)].map((m) => m[1].trim());
}
