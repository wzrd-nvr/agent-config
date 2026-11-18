import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { DEFAULT_VAULT } from '../scripts/lib.mjs';

export async function readStdinJson() {
  try {
    if (process.stdin.isTTY) return null;
    let raw = '';
    for await (const chunk of process.stdin) raw += chunk;
    return raw.trim() ? JSON.parse(raw) : null;
  } catch { return null; }
}

export function spawnDetached(scriptPath, args = []) {
  spawn(process.execPath, [scriptPath, ...args], { detached: true, stdio: 'ignore' }).unref();
}

export function logLine(msg, vault = DEFAULT_VAULT) {
  try {
    const dir = path.join(vault, '.logs');
    fs.mkdirSync(dir, { recursive: true });
    fs.appendFileSync(path.join(dir, 'hooks.log'), `${new Date().toISOString()} ${msg}\n`);
  } catch { /* logging must never throw */ }
}

export function acquireLock(lockPath, staleMs = 120_000) {
  try {
    fs.writeFileSync(lockPath, String(process.pid), { flag: 'wx' });
    return true;
  } catch {
    try {
      const age = Date.now() - fs.statSync(lockPath).mtimeMs;
      if (age < staleMs) return false;
      fs.writeFileSync(lockPath, String(process.pid));
      return true;
    } catch { return false; }
  }
}

export function releaseLock(lockPath) {
  try { fs.rmSync(lockPath, { force: true }); } catch { /* ignore */ }
}
