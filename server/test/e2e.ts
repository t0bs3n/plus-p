// End-to-end: a moderated game with 3 teams. Each team fetches its state, changes decisions and personnel
// through the engine on its team blob (as the web UI does) and submits; the game master computes two periods.
// The same actions applied locally to the full game with the engine must give a byte-identical game.
import { loadImage } from '../../engine/node/image.ts';
import { Game, advancePeriod, buyMarketResearch, staff, hiring } from '../../engine/src/index.ts';
import { Api, TeamSync, normaliseLive } from '../../web/net.ts';
import { startServer, check, summary } from './helpers.ts';

const img = loadImage();

/** the decisions of team u in period n (deterministic, no random-number actions) */
export function play(g: Game, u: number, n: number) {
  if (n === 1) {
    g.setDecision(u, 1, 'price', 60 + u, 1);
    g.setDecision(u, 1, 'advertisingBudget', 100000 + u * 1000, 2);
    g.setDecision(u, 1, 'newMediumTermCredit', 50000 * u);
    hiring.addRequest(g, u, { qualification: u, count: 3 + u, channel: 1 });
    const o1 = { u, alt: 1 }, list = staff.staffList(g, o1);
    staff.train(g, o1, [list[u].idx], 5);
    staff.dismiss(g, o1, [list[10 + u].idx]);
    hiring.switchAlternative(g, u, 1, 2);
    g.setDecision(u, 2, 'price', 65 + u, 1);
    staff.changeWagesPercent(g, { u, alt: 2 }, [staff.staffList(g, { u, alt: 2 })[0].idx], 2);
    if (u === 2) g.chooseAlternative(u, 2); else hiring.switchAlternative(g, u, 2, 1);
    if (u === 3) buyMarketResearch(g, u);
  } else {
    const apps = hiring.listApplicants(g, u).applicants.filter(a => !a.blocked);
    for (const a of apps.slice(0, 2)) hiring.markApplicant(g, u, a.index, true);
    const hired = hiring.hireMarked(g, u);
    if (!hired.length && u !== 2) throw new Error(`team ${u}: nobody hired in period 2`);   // team 2 chose alternative 2, which had no request
    g.setDecision(u, 1, 'plannedProduction', 80000 + 1000 * u, 1);
    g.setDecision(u, 1, 'maintenanceRate', 70 + u);
    staff.qualify(g, { u, alt: 1 }, [staff.staffList(g, { u, alt: 1 })[5].idx]);
  }
}

function compareGames(a: Game, b: Game, what: string) {
  const fa = new Map(a.fs.list()), fb = new Map(b.fs.list());
  const diff: string[] = [];
  for (const [p, d] of fa) { const e = fb.get(p); if (!e || e.length !== d.length || e.some((x, i) => x !== d[i])) diff.push(p); }
  for (const p of fb.keys()) if (!fa.has(p)) diff.push(p + ' (missing on server)');
  const dirsA = [...a.fs.dirs.values()].sort().join('|'), dirsB = [...b.fs.dirs.values()].sort().join('|');
  check(diff.length === 0 && fa.size === fb.size, `${what}: all ${fa.size} files byte-identical${diff.length ? ' DIFF: ' + diff.slice(0, 8).join(', ') : ''}`);
  check(dirsA === dirsB, `${what}: same directories`);
  const sa = a.serialize(), sb = b.serialize();
  const blobSame = sa.length === sb.length && sa.every((x, i) => x === sb[i]);
  check(blobSame, `${what}: whole game blob byte-identical (${sa.length} bytes)`);
}

async function main() {
  const srv = await startServer();
  try {
    const created = await Api.create(srv.base, { name: 'E2E', companies: 3, size: 1, labourMarket: 1, cycle: 1, rules: 2026, mode: 'moderated' });
    check(created.joinKeys.length === 3 && /^[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}$/.test(created.masterKey), 'game created with master key and 3 join keys');
    const master = new Api(srv.base, created.id, created.masterKey);
    const local = Game.load(await master.backup(), img);
    check(local.period === 1, 'backup is period 1');

    const teams: TeamSync[] = [];
    for (const jk of created.joinKeys) {
      const t = await TeamSync.join(new Api(srv.base, created.id, jk.key), img);
      check(t.u === jk.company && t.period === 1, `team ${jk.company} joined, period 1`);
      teams.push(t);
    }
    await teams[0].api.setName('Alpha AG');
    check((await master.status()).names[0] === 'Alpha AG', 'team 1 set its company name');
    local.fs.writeFile('HAUPT/haupt.dta', Game.load(await master.backup(), img).fs.readFile('HAUPT/haupt.dta')!);

    for (const n of [1, 2]) {
      for (const t of teams) {
        play(t.game, t.u, n);
        normaliseLive(local, t.u);          // what the team client does when it loads the period
        play(local, t.u, n);
        t.touch();
        await t.flush(true);
        check(t.state === 'saved' && t.submitted, `period ${n}: team ${t.u} submitted (${t.state}${t.message ? ': ' + t.message : ''})`);
      }
      const st = await master.status();
      check(st.teams!.every(x => x.state === 'submitted'), `period ${n}: dashboard shows all teams submitted`);
      const r = await master.compute(n);
      check(r.period === n + 1, `period ${n} computed by the game master in ${r.ms} ms`);
      advancePeriod(local);
      compareGames(Game.load(await master.backup(), img), local, `after period ${n}`);
      for (const t of teams) { await t.poll(); check(t.period === n + 1, `team ${t.u} picked up period ${n + 1}`); }
    }
    // the report of a team is the one of the full game
    check(teams[1].game.report(2) === local.report(2) && local.report(2).length > 1000, 'team 2 sees its results report');
  } finally { await srv.stop(); }
  summary('e2e');
}
await main();
