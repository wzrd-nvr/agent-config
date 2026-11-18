// <SKILL_DIR>/scripts/build-index.mjs
import fs from 'node:fs';
import path from 'node:path';
import { DEFAULT_VAULT, listNotes } from './lib.mjs';

const ORDER = ['user', 'feedback', 'project', 'issue', 'reference', 'other'];
const HEADING = { user: 'User', feedback: 'Feedback', project: 'Projects', issue: 'Issues', reference: 'Reference', other: 'Other' };

export function buildIndex(vault = DEFAULT_VAULT) {
	const notes = listNotes(vault).sort((a, b) => a.rel.localeCompare(b.rel));
	const byType = {};
	for (const n of notes) {
		const t = n.data.metadata?.type || 'other';
		(byType[t] ||= []).push(n);
	}
	let out = '# Dash Project Memory\n';
	for (const t of ORDER) {
		const list = byType[t];
		if (!list) continue;
		out += `\n## ${HEADING[t]}\n`;
		for (const n of list) {
			const title = n.data.name || path.basename(n.rel, '.md');
			const hook = n.data.description || '';
			const md = n.data.metadata || {};
			const suffix = md.scope === 'branch' ? ` _(branch: ${md.branch})_` : '';
			out += `- [${title}](${n.rel}) — ${hook}${suffix}\n`;
		}
	}
	fs.writeFileSync(path.join(vault, 'MEMORY.md'), out);
	return out;
}

if (import.meta.url === `file://${process.argv[1]}`) {
	buildIndex();
	console.log('MEMORY.md rebuilt');
}
