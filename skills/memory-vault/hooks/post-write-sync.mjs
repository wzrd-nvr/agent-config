import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { readStdinJson, spawnDetached } from './lib-hooks.mjs';
import { DEFAULT_VAULT } from '../scripts/lib.mjs';

export function isVaultWrite(payload, vault = DEFAULT_VAULT) {
  const p = payload?.tool_input?.file_path;
  if (!p) return false;
  const abs = path.resolve(p);
  return abs === vault || abs.startsWith(vault + path.sep);
}

const HOOKS = path.dirname(fileURLToPath(import.meta.url));

if (import.meta.url === `file://${process.argv[1]}`) {
  const payload = await readStdinJson();
  if (isVaultWrite(payload)) spawnDetached(path.join(HOOKS, 'sync-job.mjs'), ['post-write']);
  process.exit(0);
}
