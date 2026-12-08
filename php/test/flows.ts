// The same client flows (web/net.ts, as the UI uses them) against both backends: the Node server (server/) and
// the PHP store (dist/allinkl under php -S). Afterwards the two computed games are compared byte for byte.
import { Game, staff, hiring } from '../../engine/src/index.ts';
import { Api, TeamSync, NetError } from '../../web/net.ts';
import { startServer } from '../../server/test/helpers.ts';
import { startPhp, check, rejects, summary, img, CREATE_KEY } from './helpers.ts';

async function flow(label: string, base: string): Promise<Uint8Array> {
  const L = (s: string) => `[${label}] ${s}`;
  const c = await Api.create(base, { name: 'Flows', companies: 2, size: 1, labourMarket: 1, cycle: 1, rules: 2026, mode: 'moderated' }, CREATE_KEY);
  check(c.period === 1 && c.joinKeys.length === 2, L('create: game with 2 join keys'));
  const master = new Api(base, c.id, c.masterKey);
  const st = await master.status();
  check(st.role === 'master' && st.teams!.map(t => t.joinKey).join() === c.joinKeys.map(k => k.key).join(), L('master status lists the join keys'));
  const [a, b] = await Promise.all(c.joinKeys.map(k => TeamSync.join(new Api(base, c.id, k.key), img)));
  check(a.u === 1 && b.u === 2 && a.period === 1, L('two teams joined'));
  await a.api.setName('Nordwerk');
  check((await b.api.status()).names[0] === 'Nordwerk', L('rename visible to the other team'));

  a.game.setDecision(1, 1, 'price', 63.5, 1);
  hiring.addRequest(a.game, 1, { qualification: 2, count: 4, channel: 1 });
  a.touch(); await a.flush();
  check(a.state === 'saved' && !a.submitted, L('team 1 draft saved'));
  check((await master.status()).teams![0].state === 'draft', L('dashboard: team 1 in progress'));
  staff.dismiss(a.game, { u: 1, alt: 1 }, [staff.staffList(a.game, { u: 1, alt: 1 })[4].idx]);
  a.touch(); await a.flush(true);
  check(a.submitted, L('team 1 submitted'));
  b.game.setDecision(2, 1, 'price', 66, 1); b.game.chooseAlternative(2, 1); b.touch(); await b.flush(true);
  check((await master.status()).teams!.every(t => t.state === 'submitted'), L('dashboard: both submitted'));

  await master.payment(2, 120000);
  check((await master.status()).teams![1].specialPayment === 120000, L('special payment shown'));
  await master.lock(true);
  await rejects(b.api.submit({ period: 1, rev: b.rev, files: {}, final: true }), 423, L('locked: submission refused'));
  await master.lock(false);
  const dl = '2031-03-04T09:00:00.000Z';
  check((await master.schedule({ deadline: dl })).deadline === dl && (await a.api.status()).deadline === dl, L('deadline set, teams see it'));
  await master.schedule({ deadline: null });
  // the game master looks at company 1 (with its current work)
  const view = await master.state(1);
  const vg = Game.load(view.blob, img);
  const { applyPending } = await import('../../web/net.ts');
  applyPending(vg, 1, view.pending);
  check((vg.alternative(1, 1).get('price', 1) as number) === 63.5, L('game master view of company 1 shows its current price'));

  const r = await master.compute(1);
  check(r.period === 2, L('period 1 computed'));
  await rejects(master.compute(1), 409, L('second compute of period 1 refused'));
  await rejects(a.api.submit({ period: 1, files: {} }), 409, L('stale submission refused'));
  await a.poll(); await b.poll();
  check(a.period === 2 && b.period === 2 && a.game.report(1).length > 500, L('teams picked up period 2 and its report'));
  const full = await master.backup();
  check(Game.load(full, img).period === 2, L('backup is period 2'));
  try { await new Api(base, c.id, 'XXXX-YYYY').status(); check(false, L('wrong key')); } catch (e) { check((e as NetError).status === 403, L('wrong key refused')); }
  return full;
}

async function main() {
  const node = await startServer({ env: { PLUSP_CREATE_KEY: CREATE_KEY } });
  const php = await startPhp();
  try {
    const a = await flow('node', node.base);
    const b = await flow('php', php.base);
    const ga = Game.load(a, img), gb = Game.load(b, img);
    // company names, game ids and keys are not in the blob; everything else must match
    const diff = [...new Map(ga.fs.list())].filter(([p, d]) => { const e = gb.fs.readFile(p); return !e || e.length !== d.length || e.some((x, i) => x !== d[i]); }).map(([p]) => p);
    check(diff.length === 0 && ga.fs.list().length === gb.fs.list().length, `the same flow computed by both backends gives byte-identical games${diff.length ? ': ' + diff.slice(0, 6).join(', ') : ''}`);
  } catch (e) { check(false, 'unexpected error: ' + ((e as Error).message ?? e)); console.error(e); }
  finally { await node.stop(); await php.stop(); }
  summary('flows (node + php)');
}
await main();
