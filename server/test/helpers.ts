// Test helpers: start the server as a child process on a free port with its own data directory.
import { spawn, type ChildProcess } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');

export interface Running { base: string; proc: ChildProcess; dataDir: string; output: string[]; stop(signal?: NodeJS.Signals): Promise<void>; }

export function tempDir(prefix = 'plusp-test-') { return mkdtempSync(path.join(os.tmpdir(), prefix)); }

export async function startServer(opts: { dataDir?: string; env?: Record<string, string> } = {}): Promise<Running> {
  const dataDir = opts.dataDir ?? tempDir();
  const proc = spawn(process.execPath, [path.join(ROOT, 'server', 'main.ts')], {
    env: { ...process.env, PORT: '0', HOST: '127.0.0.1', PLUSP_DATA: dataDir, PLUSP_TICK_MS: '500', ...(opts.env ?? {}) },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  const output: string[] = [];
  const base = await new Promise<string>((resolve, reject) => {
    const to = setTimeout(() => reject(new Error('server did not start: ' + output.join(''))), 20000);
    proc.stdout!.on('data', (d: Buffer) => {
      output.push(d.toString());
      const m = /on http:\/\/[^:]+:(\d+)/.exec(output.join(''));
      if (m) { clearTimeout(to); resolve(`http://127.0.0.1:${m[1]}`); }
    });
    proc.stderr!.on('data', (d: Buffer) => output.push(d.toString()));
    proc.on('exit', c => reject(new Error('server exited ' + c + ': ' + output.join(''))));
  });
  return {
    base, proc, dataDir, output,
    stop: (signal: NodeJS.Signals = 'SIGTERM') => new Promise<void>(res => { if (proc.exitCode !== null) return res(); proc.once('exit', () => res()); proc.kill(signal); }),
  };
}

let failures = 0, passes = 0;
export function check(cond: unknown, what: string) {
  if (cond) { passes++; console.log('  ok   ' + what); }
  else { failures++; console.log('  FAIL ' + what); }
}
export async function rejects(p: Promise<unknown>, status: number, what: string) {
  try { await p; check(false, `${what} (expected HTTP ${status}, got success)`); }
  catch (e: any) { check(e.status === status, `${what} -> HTTP ${e.status} ${e.code ?? ''}${e.status === status ? '' : ' (expected ' + status + ')'}`); }
}
export function summary(name: string) {
  console.log(`${name}: ${passes} passed, ${failures} failed`);
  if (failures) process.exitCode = 1;
  return failures === 0;
}
export const sleep = (ms: number) => new Promise(r => setTimeout(r, ms));
export async function until<T>(fn: () => Promise<T | null | undefined | false>, ms: number, step = 200): Promise<T | null> {
  const end = Date.now() + ms;
  while (Date.now() < end) { const v = await fn(); if (v) return v; await sleep(step); }
  return null;
}
