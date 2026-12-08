// Restart: games, submissions and keys survive a server restart (also a hard kill); a deadline that passed
// while the server was down is computed right after the start.
import { readdirSync } from 'node:fs';
import * as path from 'node:path';
import { loadImage } from '../../engine/node/image.ts';
import { Game } from '../../engine/src/index.ts';
import { Api, TeamSync } from '../../web/net.ts';
import { startServer, check, summary, until, sleep, tempDir } from './helpers.ts';

const img = loadImage();

async function main() {
  const dataDir = tempDir();
  let srv = await startServer({ dataDir });
  let mod: Awaited<ReturnType<typeof Api.create>>, auto: Awaited<ReturnType<typeof Api.create>>;
  try {
    mod = await Api.create(srv.base, { name: 'Moderiert', companies: 2, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'moderated' });
    const t = await TeamSync.join(new Api(srv.base, mod.id, mod.joinKeys[1].key), img);
    t.game.setDecision(2, 1, 'price', 81.5, 2); t.touch(); await t.flush(true);
    check(t.state === 'saved', 'team 2 saved before the restart');
    auto = await Api.create(srv.base, { name: 'Automatisch', companies: 2, size: 0, labourMarket: 0, cycle: 1, rules: 1997, mode: 'automatic',
      schedule: { kind: 'list', deadlines: [new Date(Date.now() + 2500).toISOString(), new Date(Date.now() + 3_600_000).toISOString()] } });
  } finally { await srv.stop('SIGKILL'); }
  check(true, 'server killed (SIGKILL)');
  await sleep(3500);                                   // the automatic game's first deadline passes while the server is down

  srv = await startServer({ dataDir });
  try {
    const m = new Api(srv.base, mod.id, mod.masterKey);
    const st = await m.status();
    check(st.period === 1 && st.teams![1].state === 'submitted', 'moderated game and submission state survived');
    const t = await TeamSync.join(new Api(srv.base, mod.id, mod.joinKeys[1].key), img);
    check((t.game.alternative(2, 1).get('price', 2) as number) === 81.5, 'team 2 decision survived');
    const r = await m.compute(1);
    check(r.period === 2, 'period computed after the restart');
    check((Game.load(await m.backup(), img).company(2).get('price', 2) as number) === 81.5, 'decision used in the computation');

    const am = new Api(srv.base, auto.id, auto.masterKey);
    const ast = await until(async () => { const s = await am.status(); return s.period === 2 ? s : null; }, 5000);
    check(!!ast, 'missed deadline caught up after the restart');
    check(!!ast && Date.parse(ast.deadline!) > Date.now(), 'next deadline is in the future');
    check((ast?.log ?? []).some((e: any) => e.type === 'compute' && e.by === 'scheduler'), 'catch-up logged');
    const files = readdirSync(path.join(dataDir, mod.id)).sort();
    check(files.includes('meta.json') && files.includes('log.jsonl') && files.filter(f => /^state-\d+\.blob$/.test(f)).length === 1 && !files.some(f => f.endsWith('.tmp')),
      `storage layout: ${files.join(', ')}`);
    check(readdirSync(path.join(dataDir, mod.id, 'periods')).join(',') === 'p001.blob,p002.blob', 'period snapshots kept');
  } finally { await srv.stop(); }
  summary('restart');
}
await main();
