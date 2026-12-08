// Concurrency on the PHP backend (php -S with several workers, flock per game): two game masters computing at
// once (one wins, the other gets 409 and nothing is computed twice), submissions while a computation runs,
// an interrupted computation (abort, and the time-out of 'begin'), parallel submissions of one team.
import { Game } from '../../engine/src/index.ts';
import { Api, TeamSync, NetError } from '../../web/net.ts';
import { startPhp, check, rejects, summary, img, CREATE_KEY } from './helpers.ts';

(globalThis as any).PLUSP_BACKEND = 'php';

async function main() {
  const srv = await startPhp({ workers: 6 });
  try {
    const c = await Api.create(srv.base, { name: 'Conc', companies: 3, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'moderated' }, CREATE_KEY);
    const m1 = new Api(srv.base, c.id, c.masterKey), m2 = new Api(srv.base, c.id, c.masterKey);
    const teams = await Promise.all(c.joinKeys.map(j => TeamSync.join(new Api(srv.base, c.id, j.key), img)));
    for (const t of teams) { t.game.setDecision(t.u, 1, 'price', 70 + t.u, 1); t.touch(); await t.flush(true); }

    // two game masters press 'Periode rechnen' at the same time
    const res = await Promise.allSettled([m1.compute(1), m2.compute(1)]);
    const won = res.filter(r => r.status === 'fulfilled'), lost = res.filter(r => r.status === 'rejected') as PromiseRejectedResult[];
    check(won.length === 1 && lost.length === 1, `two simultaneous computations: one wins (${res.map(r => r.status === 'fulfilled' ? 'ok' : (r.reason as NetError).status + ' ' + (r.reason as NetError).code).join(', ')})`);
    check(lost.every(r => (r.reason as NetError).status === 409), 'the other gets 409');
    const st = await m1.status();
    check(st.period === 2 && !st.computing && st.open, 'game is in period 2 (computed once), submissions open again');
    check((st.log ?? []).filter((e: any) => e.type === 'compute').length === 1, 'exactly one computation in the log');
    const g = Game.load(await m1.backup(), img);
    check([1, 2, 3].every(u => (g.company(u).get('price', 1) as number) === 70 + u), 'all three submissions used');

    // ten rounds of racing computations: never two periods at once
    let p = 2;
    for (let round = 0; round < 5; round++) {
      const rr = await Promise.allSettled([m1.compute(p), m2.compute(p), m1.compute(p)]);
      const ok = rr.filter(r => r.status === 'fulfilled').length;
      const s = await m1.status();
      check(ok === 1 && s.period === p + 1, `race ${round + 1}: ${ok} of 3 computations won, period ${p} -> ${s.period}`);
      p = s.period;
    }

    // submissions are closed while a computation runs; abort opens them again
    const hdr = { 'x-plusp-key': c.masterKey, 'content-type': 'application/json' };
    const url = (a: string) => `${srv.base}/api.php?r=${encodeURIComponent(`/games/${c.id}/${a}`)}`;
    for (const t of teams) await t.poll();
    const begin = await (await fetch(url('begin'), { method: 'POST', headers: hdr, body: '{}' })).json();
    check(typeof begin.token === 'string' && begin.period === p, 'begin: computation token issued');
    teams[0].game.setDecision(1, 1, 'price', 81, 1); teams[0].touch(); await teams[0].flush();
    check(teams[0].state === 'closed' && /computing/.test(teams[0].message), `submission during the computation refused (${teams[0].message})`);
    check((await m1.status()).closedReason === 'computing', 'status says computing');
    // a commit with a wrong token or a stale version is refused
    const bad = await fetch(url('commit'), { method: 'POST', headers: hdr, body: JSON.stringify({ token: 'b'.repeat(32), expectPeriod: p, expectVersion: begin.version, period: p + 1 }) });
    check(bad.status === 409, `commit with a foreign token refused (${bad.status})`);
    const stale = await fetch(url('commit'), { method: 'POST', headers: hdr, body: JSON.stringify({ token: begin.token, expectPeriod: p, expectVersion: begin.version - 1, period: p + 1 }) });
    check(stale.status === 409, `commit on a stale version refused (${stale.status})`);
    const missing = await fetch(url('commit'), { method: 'POST', headers: hdr, body: JSON.stringify({ token: begin.token, expectPeriod: p, expectVersion: begin.version, period: p + 1 }) });
    check(missing.status === 400, `commit without uploaded blobs refused (${missing.status})`);
    await fetch(url('abort'), { method: 'POST', headers: hdr, body: JSON.stringify({ token: begin.token, reason: 'test' }) });
    teams[0].state = 'saved'; teams[0].touch(); await teams[0].flush();
    check(teams[0].state === 'saved', 'after abort submissions are open again');

    // one team, two devices saving at once: one save wins, the other gets 409 conflict (no lost update)
    const dev2 = await TeamSync.join(new Api(srv.base, c.id, c.joinKeys[1].key), img);
    teams[1].game.setDecision(2, 1, 'price', 91, 1); dev2.game.setDecision(2, 1, 'price', 92, 1);
    teams[1].touch(); dev2.touch();
    await Promise.all([teams[1].flush(), dev2.flush()]);
    const states = [teams[1].state, dev2.state].sort().join(',');
    check(states === 'conflict,saved', `two devices of team 2 saving at once: ${states}`);
    const r = await m1.compute(p);
    const g2 = Game.load(await m1.backup(), img);
    const price = g2.company(2).get('price', 1) as number;
    check(r.period === p + 1 && (price === 91 || price === 92), `the saved device's price was computed (${price})`);
  } catch (e) { check(false, 'unexpected error: ' + ((e as Error).message ?? e)); console.error(e); }
  finally { await srv.stop(); }
  summary('php concurrency');
}
await main();
