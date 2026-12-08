// Test helpers for the PHP backend: run the built upload folder (dist/allinkl) with `php -S` on a free port,
// with a config.php for the test and a router that does what the .htaccess files do on Apache.
import { spawn, type ChildProcess } from 'node:child_process';
import { cpSync, writeFileSync, existsSync, readFileSync } from 'node:fs';
import * as net from 'node:net';
import * as path from 'node:path';
import { loadImage, loadTemplate } from '../../engine/node/image.ts';
import { cloneFS } from '../../engine/src/index.ts';
import { useEngine } from '../../web/net.ts';
import { ROOT, tempDir, sleep } from '../../server/test/helpers.ts';
export { check, rejects, summary, sleep, until, tempDir, ROOT } from '../../server/test/helpers.ts';

export const DIST = path.join(ROOT, 'dist', 'allinkl');
export const CREATE_KEY = 'test-create-key-123';

/** the engine for the game master's computations in Node (the browser bundle does the same with its assets) */
const tpl = loadTemplate();
export const img = loadImage();
useEngine(img, () => cloneFS(tpl));

const ROUTER = `<?php
// php -S router: what .htaccess does on Apache (deny data/, config, lib, docs; /api/... -> api.php)
$p = urldecode(parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH));
if (preg_match('#(^|/)(data(/|$)|config\\.php$|config\\.sample\\.php$|lib\\.php$|[^/]*\\.md$|\\.ht)#i', $p) || str_contains($p, '..')) { http_response_code(403); echo 'Forbidden'; return true; }
if (preg_match('#^/api/(.*)$#', $p, $m)) { $_GET['r'] = '/' . $m[1]; require __DIR__ . '/api.php'; return true; }
return false;
`;

export interface PhpServer { base: string; dir: string; proc: ChildProcess; output: string[]; stop(): Promise<void>; }

async function freePort(): Promise<number> {
  return new Promise((res, rej) => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = (s.address() as net.AddressInfo).port; s.close(() => res(p)); }); s.on('error', rej); });
}

export async function startPhp(opts: { config?: Record<string, string>; workers?: number } = {}): Promise<PhpServer> {
  if (!existsSync(path.join(DIST, 'api.php'))) throw new Error('dist/allinkl missing: run sh web/build.sh');
  const dir = tempDir('plusp-php-');
  cpSync(DIST, dir, { recursive: true });
  const conf = { create_key: `'${CREATE_KEY}'`, ...(opts.config ?? {}) };
  writeFileSync(path.join(dir, 'config.php'), `<?php\nreturn [\n${Object.entries(conf).map(([k, v]) => `  '${k}' => ${v},`).join('\n')}\n];\n`);
  writeFileSync(path.join(dir, 'router.php'), ROUTER);
  const port = await freePort();
  const proc = spawn('php', ['-S', `127.0.0.1:${port}`, '-t', dir, path.join(dir, 'router.php')], {
    cwd: dir, env: { ...process.env, PHP_CLI_SERVER_WORKERS: String(opts.workers ?? 4) }, stdio: ['ignore', 'pipe', 'pipe'],
  });
  const output: string[] = [];
  proc.stdout!.on('data', (d: Buffer) => output.push(d.toString()));
  proc.stderr!.on('data', (d: Buffer) => output.push(d.toString()));
  const base = `http://127.0.0.1:${port}`;
  for (let i = 0; ; i++) {
    try { const r = await fetch(base + '/api.php?r=/health'); if (r.ok) break; } catch { /* not up yet */ }
    if (i > 100) throw new Error('php -S did not start: ' + output.join(''));
    await sleep(100);
  }
  return {
    base, dir, proc, output,
    stop: () => new Promise<void>(res => { if (proc.exitCode !== null) return res(); proc.once('exit', () => res()); proc.kill('SIGTERM'); }),
  };
}

