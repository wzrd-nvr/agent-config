const STOP = new Set(['the','a','an','and','or','of','to','in','on','for','is','are','be','vs','with','at','by','as','it','this','that']);
const DESC_WEIGHT = 3;

export function tokenize(text) {
  return String(text || '').toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((t) => t.length >= 2 && !STOP.has(t));
}

// BM25 over a two-field doc (description repeated DESC_WEIGHT times to weight it).
export function rankNotes(notes, query, opts = {}) {
  const topK = opts.topK ?? 6;
  const minScore = opts.minScore ?? 0;
  const q = tokenize(query);
  if (!q.length || !notes.length) return [];

  const docs = notes.map((note) => {
    const descTokens = tokenize(note.data?.description);
    const bodyTokens = tokenize(note.body);
    const tokens = [...Array(DESC_WEIGHT).fill(descTokens).flat(), ...bodyTokens];
    const tf = {};
    for (const t of tokens) tf[t] = (tf[t] || 0) + 1;
    return { note, tf, len: tokens.length || 1 };
  });

  const N = docs.length;
  const df = {};
  for (const d of docs) for (const t of Object.keys(d.tf)) df[t] = (df[t] || 0) + 1;
  const avgdl = docs.reduce((s, d) => s + d.len, 0) / N;
  const k1 = 1.5, b = 0.75;

  const scored = docs.map((d) => {
    let score = 0;
    for (const t of q) {
      const f = d.tf[t]; if (!f) continue;
      const idf = Math.log(1 + (N - df[t] + 0.5) / (df[t] + 0.5));
      score += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * d.len / avgdl));
    }
    return { note: d.note, score };
  });

  return scored.filter((s) => s.score > minScore)
    .sort((a, b2) => b2.score - a.score)
    .slice(0, topK);
}
