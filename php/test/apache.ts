// The upload folder under a real Apache 2.4 with .htaccess (AllowOverride All, mod_rewrite, mod_headers, PHP),
// installed in a subfolder as on shared hosting: the .htaccess files must protect data/, config.php, lib.php
// and the docs; the app must work from the subfolder through api.php (and through the /api/ rewrite).
// Skipped when apache2 is not installed.
import { spawnSync } from 'node:child_process';
import { cpSync, writeFileSync, mkdirSync, existsSync, readdirSync, chmodSync, readFileSync } from 'node:fs';
import * as net from 'node:net';
import * as path from 'node:path';
import { Game } from '../../engine/src/index.ts';
import { Api, TeamSync } from '../../web/net.ts';
import { DIST, check, summary, tempDir, sleep, img, CREATE_KEY } from './helpers.ts';

const MOD = '/usr/lib/apache2/modules';
async function freePort(): Promise<number> {
  return new Promise((res, rej) => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = (s.address() as net.AddressInfo).port; s.close(() => res(p)); }); s.on('error', rej); });
}

async function main() {
  if (!existsSync('/usr/sbin/apache2') || !existsSync(`${MOD}/libphp8.3.so`)) { console.log('apache2 with mod_php not installed: skipped'); return; }
  const root = tempDir('plusp-apache-');
  chmodSync(root, 0o755);
  const www = path.join(root, 'www'), app = path.join(www, 'plusp');
  mkdirSync(app, { recursive: true });
  cpSync(DIST, app, { recursive: true });
  writeFileSync(path.join(app, 'config.php'), `<?php\nreturn ['create_key' => '${CREATE_KEY}'];\n`);
  writeFileSync(path.join(www, 'index.html'), 'root');
  spawnSync('chown', ['-R', 'www-data:www-data', root]);
  const port = await freePort();
  const conf = path.join(root, 'httpd.conf');
  writeFileSync(conf, `
ServerRoot "${root}"
Listen 127.0.0.1:${port}
ServerName localhost
PidFile ${root}/httpd.pid
ErrorLog ${root}/error.log
LogLevel warn
User www-data
Group www-data
${['mpm_prefork', 'authz_core', 'authn_core', 'access_compat', 'dir', 'mime', 'rewrite', 'headers', 'env', 'setenvif'].map(m => `LoadModule ${m}_module ${MOD}/mod_${m}.so`).join('\n')}
LoadModule php_module ${MOD}/libphp8.3.so
TypesConfig /etc/mime.types
DocumentRoot "${www}"
<Directory />
  AllowOverride None
  Require all denied
</Directory>
<Directory "${www}">
  AllowOverride All
  Require all granted
</Directory>
<FilesMatch "\\.php$">
  SetHandler application/x-httpd-php
</FilesMatch>
AccessFileName .htaccess
`);
  const start = spawnSync('apache2', ['-f', conf, '-k', 'start'], { env: { ...process.env, APACHE_RUN_DIR: root, APACHE_LOCK_DIR: root, APACHE_LOG_DIR: root }, encoding: 'utf8' });
  if (start.status !== 0) { check(false, 'apache2 start: ' + start.stderr); summary('php apache'); return; }
  const base = `http://127.0.0.1:${port}/plusp`;
  try {
    for (let i = 0; i < 50; i++) { try { if ((await fetch(base + '/api.php?r=/health')).ok) break; } catch { /* starting */ } await sleep(100); }
    const get = async (p: string) => { const r = await fetch(base + p); return { status: r.status, body: await r.text() }; };
    check((await get('/')).body.includes('PLUSP_BACKEND'), 'index.html served as the folder index');
    const h = JSON.parse((await get('/api.php?r=/health')).body);
    check(h.backend === 'php' && h.configured === true, 'api.php answers, configured');
    check(JSON.parse((await get('/api/health')).body).backend === 'php', 'pretty path /api/health through the .htaccess rewrite');

    // a short game through the client code, against the subfolder installation
    (globalThis as any).PLUSP_BACKEND = 'php';
    const c = await Api.create(base + '/', { name: 'Apache', companies: 2, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'moderated' }, CREATE_KEY);
    const master = new Api(base, c.id, c.masterKey);
    const t = await TeamSync.join(new Api(base, c.id, c.joinKeys[0].key), img);
    t.game.setDecision(1, 1, 'price', 61, 1); t.touch(); await t.flush(true);
    check(t.submitted, 'team submitted through Apache');
    const r = await master.compute(1);
    check(r.period === 2 && (Game.load(await master.backup(), img).company(1).get('price', 1) as number) === 61, 'game master computed period 1 through Apache');
    // Authorization header (instead of X-PlusP-Key) reaches PHP
    const ar = await fetch(`${base}/api.php?r=/games/${c.id}`, { headers: { authorization: 'Bearer ' + c.joinKeys[1].key } });
    check(ar.status === 200 && (await ar.json()).company === 2, 'Authorization: Bearer header reaches PHP');

    // what the .htaccess files must protect
    const gdir = readdirSync(path.join(app, 'data')).find(n => n.startsWith('g_'))!;
    const blob = readdirSync(path.join(app, 'data', gdir)).find(n => n.endsWith('.blob'))!;
    for (const p of [`/data/${gdir}/meta.json`, `/data/${gdir}/${blob}`, `/data/${gdir}/log.jsonl`, '/data/.secret', '/data/', `/data/${gdir}/`, '/config.php', '/config.sample.php', '/lib.php', '/INSTALL.md', '/.htaccess', '/data/.htaccess']) {
      const g = await get(p);
      check(g.status === 403 || g.status === 404, `${p}: ${g.status}`);
    }
    check(!readFileSync(path.join(root, 'error.log'), 'utf8').includes('PHP Fatal'), 'no PHP errors in the Apache log');
  } catch (e) { check(false, 'unexpected error: ' + ((e as Error).message ?? e)); console.error(e); }
  finally {
    spawnSync('apache2', ['-f', conf, '-k', 'stop'], { env: { ...process.env, APACHE_RUN_DIR: root, APACHE_LOCK_DIR: root, APACHE_LOG_DIR: root } });
  }
  summary('php apache');
}
await main();
