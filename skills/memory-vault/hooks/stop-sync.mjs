import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnDetached } from './lib-hooks.mjs';

const HOOKS = path.dirname(fileURLToPath(import.meta.url));
spawnDetached(path.join(HOOKS, 'sync-job.mjs'), ['stop']);
process.exit(0);
