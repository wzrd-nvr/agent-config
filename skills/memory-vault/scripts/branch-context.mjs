import { execFileSync } from 'node:child_process';

const RECENT_COMMITS = 10;

function git(cwd, args) {
  return execFileSync('git', args, { cwd, stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim();
}

export function resolveBranch(cwd = process.cwd()) {
  try {
    const repoRoot = git(cwd, ['rev-parse', '--show-toplevel']);
    let branch = '';
    try { branch = git(cwd, ['branch', '--show-current']); } catch { branch = ''; }
    return { repoRoot, branch };
  } catch {
    return { repoRoot: '', branch: '' };
  }
}

export function ancestorBranches(repoRoot, branch) {
  if (!repoRoot || !branch) return [];
  let heads = [];
  try {
    heads = git(repoRoot, ['for-each-ref', '--format=%(refname:short)', 'refs/heads'])
      .split('\n').map((s) => s.trim()).filter(Boolean);
  } catch { return []; }
  const out = new Set();
  for (const other of heads) {
    if (other === branch) continue;
    try {
      execFileSync('git', ['merge-base', '--is-ancestor', other, branch], { cwd: repoRoot, stdio: 'ignore' });
      out.add(other); // exit 0 => other is an ancestor of branch
    } catch { /* not an ancestor */ }
  }
  if (heads.includes('main')) out.add('main');
  out.delete(branch);
  return [...out];
}

export function autoContext(repoRoot, branch) {
  if (!repoRoot) return '';
  const parts = [];
  if (branch) parts.push(branch.split(/[-/]/).join(' '));
  try { parts.push(git(repoRoot, ['log', '--format=%s', '-n', String(RECENT_COMMITS)])); } catch {}
  try { parts.push(git(repoRoot, ['status', '--porcelain']).split('\n').map((l) => l.slice(3)).join(' ')); } catch {}
  try { parts.push(git(repoRoot, ['diff', '--name-only'])); } catch {}
  return parts.filter(Boolean).join(' ').trim();
}
