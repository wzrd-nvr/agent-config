import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { DEFAULT_REPO } from './lib.mjs';

const ANCHORED = new Set(['project', 'reference']);

export function parseSources(note) {
  const s = note.data?.metadata?.sources;
  if (!s) return [];
  return String(s).split(',').map((x) => x.trim()).filter(Boolean);
}

export function noteStaleness(note, repo = DEFAULT_REPO) {
  const md = note.data?.metadata || {};
  if (!ANCHORED.has(md.type)) return { status: 'n/a', missing: [], changed: [] };
  const sources = parseSources(note);
  if (!md.verified || !sources.length) return { status: 'unverified', missing: [], changed: [] };

  const missing = [];
  const changed = [];
  const verifiedTs = Date.parse(md.verified);
  for (const src of sources) {
    const file = src.split(':')[0];
    const abs = path.resolve(repo, file);
    if (!abs.startsWith(path.resolve(repo) + path.sep)) { missing.push(file); continue; }
    if (!fs.existsSync(abs)) { missing.push(file); continue; }
    try {
      const out = execFileSync('git', ['-C', repo, 'log', '-1', '--format=%at', '--', file],
        { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim();
      const lastTs = out ? Number(out) * 1000 : NaN;
      if (Number.isFinite(verifiedTs) && Number.isFinite(lastTs) && lastTs > verifiedTs) changed.push(file);
    } catch { /* unparseable date / not a repo — do not flag */ }
  }
  if (missing.length) return { status: 'broken', missing, changed };
  if (changed.length) return { status: 'stale', missing, changed };
  return { status: 'ok', missing, changed };
}
