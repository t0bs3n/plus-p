// Security: what a team can read and write, validation of submissions, keys.
import { loadImage } from '../../engine/node/image.ts';
import { Game, Record, staff, advancePeriod } from '../../engine/src/index.ts';
import { Api, TeamSync, b64encode, NetError } from '../../web/net.ts';
import { classify, setSpecialPayment } from '../ownership.ts';
import { startServer, check, rejects, summary } from './helpers.ts';

const img = loadImage();
const REC = 3263;

async function raw(base: string, path: string, init: RequestInit = {}) {
  const r = await fetch(base + path, init);
  return { status: r.status, body: await r.text() };
}

async function main() {
  const srv = await startServer();
  try {
    const c = await Api.create(srv.base, { name: 'Sec', companies: 3, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'moderated' });
    const master = new Api(srv.base, c.id, c.masterKey);
    const k = (u: number) => c.joinKeys[u - 1].key;
    const t1 = await TeamSync.join(new Api(srv.base, c.id, k(1)), img);
    const t2 = await TeamSync.join(new Api(srv.base, c.id, k(2)), img);

    // team 2 makes current decisions and personnel changes; team 1 must not see them
    t2.game.setDecision(2, 1, 'price', 77.5, 1);
    t2.game.setDecision(2, 3, 'price', 88.5, 2);
    staff.dismiss(t2.game, { u: 2, alt: 1 }, [staff.staffList(t2.game, { u: 2, alt: 1 })[3].idx]);
    t2.touch(); await t2.flush();
    check(t2.state === 'saved', 'team 2 saved its changes');

    console.log('reading');
    await rejects(t1.api.state(2), 403, 'team 1 cannot fetch the state of company 2');
    await t1.reload();
    const g1 = t1.game, full = Game.load(await master.backup(), img);
    const temp2 = g1.fs.readFile('ARBDAT/u_2_temp.dat')!;
    const rec5 = temp2.subarray(4 * REC);
    check([0, 1, 2, 3].every(k => temp2.subarray(k * REC, (k + 1) * REC).every((b, i) => b === rec5[i])), 'team 1 sees company 2 alternatives only as the previous-period record');
    check((full.alternative(2, 1).get('price', 1) as number) === 77.5 && (g1.alternative(2, 1).get('price', 1) as number) !== 77.5, 'company 2 current price is on the server but not in team 1 blob');
    const mu2 = 'ARBDAT/PERSDAT/MU2_P1.DAT';
    const fullMu2 = full.fs.readFile(full.fs.resolve(mu2.split('/')))!, teamMu2 = g1.fs.readFile(g1.fs.resolve(mu2.split('/')))!;
    check(!(fullMu2.length === teamMu2.length && fullMu2.every((b, i) => b === teamMu2[i])), 'company 2 current staff file (with the dismissal) is not in team 1 blob');
    const leaks: string[] = [];
    for (const [p] of g1.fs.list()) {
      const o = classify(p, g1.period);
      if (o.kind === 'leader') leaks.push(p);
      if (o.kind === 'company' && o.u !== 1 && o.cls === 'private') leaks.push(p);
    }
    check(leaks.length === 0, `team 1 blob has no leader files and no private files of others${leaks.length ? ': ' + leaks.join(', ') : ''}`);
    check(!g1.fs.isfile('ARBDAT/ber_2.txt') && g1.fs.isfile('ARBDAT/ber_1.txt'), 'team 1 has its own report, not that of company 2');
    check((g1.haupt.get('chosenAlternative', 2) as number) === 1, 'chosen alternatives of others are hidden');

    console.log('writing');
    const sub = (t: TeamSync, files: { [p: string]: Uint8Array }, extra: object = {}) =>
      t.api.submit({ period: t.period, rev: t.rev, files: Object.fromEntries(Object.entries(files).map(([p, d]) => [p, b64encode(d)])), ...extra });
    const t1temp = () => Uint8Array.from(t1.game.fs.readFile('ARBDAT/u_1_temp.dat')!);
    await rejects(sub(t1, { 'ARBDAT/u_2_temp.dat': temp2 }), 403, 'team 1 cannot write company 2 decisions');
    await rejects(sub(t1, { 'ARBDAT/PERSDAT/MU2_P1.DAT': teamMu2 }), 403, 'team 1 cannot write company 2 staff');
    await rejects(sub(t1, { 'HAUPT/haupt.dta': g1.fs.readFile('HAUPT/haupt.dta')! }), 403, 'team 1 cannot write haupt.dta');
    await rejects(sub(t1, { 'ARBDAT/env.tmp': g1.fs.readFile('ARBDAT/env.tmp')! }), 403, 'team 1 cannot write the environment');
    await rejects(sub(t1, { 'ARBDAT/sonderz.dat': new Uint8Array(120) }), 403, 'team 1 cannot write special payments');
    await rejects(sub(t1, { '../meta.json': new Uint8Array(3) }), 403, 'path traversal refused');
    await rejects(sub(t1, { 'ARBDAT/u_1.udt': g1.fs.readFile('ARBDAT/u_1.udt')! }), 403, 'team 1 cannot rewrite its history');
    { const d = t1temp(); new Record('company', d, 0).set('price', 99999, 1); await rejects(sub(t1, { 'ARBDAT/u_1_temp.dat': d }), 400, 'price outside the range refused'); }
    { const d = t1temp(); new Record('company', d, 0).set('advertisingShare', 150, 1); await rejects(sub(t1, { 'ARBDAT/u_1_temp.dat': d }), 400, 'share 150 % refused'); }
    { const d = t1temp(); new Record('company', d, 0).set('maintenanceRate', 20); await rejects(sub(t1, { 'ARBDAT/u_1_temp.dat': d }), 400, 'maintenance rate 20 refused'); }
    { const d = t1temp(); new Record('company', d, 0).set('cash', 1e9); await rejects(sub(t1, { 'ARBDAT/u_1_temp.dat': d }), 403, 'writing a result field (cash) refused'); }
    { const d = t1temp(); new Record('company', d, 4 * REC).set('price', 50, 1); await rejects(sub(t1, { 'ARBDAT/u_1_temp.dat': d }), 403, 'changing record 5 (previous period) refused'); }
    { const d = t1temp(); new Record('company', d, 0).set('marketResearchBought', 1); new Record('company', d, 0).set('marketResearchCost', 1); await rejects(sub(t1, { 'ARBDAT/u_1_temp.dat': d }), 400, 'market research at a forged price refused'); }
    await rejects(sub(t1, { 'ARBDAT/u_1_temp.dat': t1temp().subarray(0, 3263 * 4) }), 400, 'truncated decision file refused');
    await rejects(sub(t1, { 'ARBDAT/PERSDAT/MU1_P1.DAT': new Uint8Array(100) }), 400, 'staff file with a broken record size refused');
    await rejects(sub(t1, {}, { chosen: 7 }), 400, 'chosen alternative 7 refused');
    await rejects(sub(t1, { 'ARBDAT/PERSDAT/KU2.DAT': new Uint8Array(6) }), 403, 'team 1 cannot write the dismissal list of company 2');
    await rejects(sub(t1, { 'ARBDAT/PERSDAT/KU1.DAT': Uint8Array.of(9, 0, 1, 0, 5, 0) }), 400, 'dismissal list of another period refused');
    await rejects(sub(t1, { 'ARBDAT/PERSDAT/KU1.DAT': new Uint8Array(7) }), 400, 'dismissal list with a broken record size refused');
    // a valid change still works and lands only in company 1
    { const d = t1temp(); new Record('company', d, 0).set('price', 71.25, 3); const r = await sub(t1, { 'ARBDAT/u_1_temp.dat': d }); check(r.ok, 'valid price accepted'); t1.rev = r.rev; }
    // stale revision (another device of the same team saved in between)
    await rejects(t1.api.submit({ period: 1, rev: t1.rev - 1, files: {} }), 409, 'submission on an outdated revision refused');

    console.log('keys');
    await rejects(new Api(srv.base, c.id, 'AAAA-BBBB').status(), 403, 'wrong key refused');
    await rejects(new Api(srv.base, c.id, '').status(), 401, 'missing key refused');
    await rejects(new Api(srv.base, 'ZZZZZZ', k(1)).status(), 404, 'unknown game');
    await rejects(t1.api.compute(1), 403, 'team key cannot compute a period');
    await rejects(t1.api.backup(), 403, 'team key cannot download the backup');
    await rejects(t1.api.lock(true), 403, 'team key cannot lock');
    await rejects(t1.api.payment(1, 1e6), 403, 'team key cannot set a special payment');
    await rejects(t1.api.setName('Hijack', 2), 403, 'team 1 cannot rename company 2');
    check((await master.status()).role === 'master', 'master key accepted');
    check((await new Api(srv.base, c.id.toLowerCase(), k(2).toLowerCase().replace('-', ' ')).status()).company === 2, 'keys are case- and separator-insensitive');
    const st1 = await t1.api.status();
    check(st1.teams === undefined && st1.log === undefined && !JSON.stringify(st1).includes(k(2)), 'team status does not reveal other keys or the log');

    console.log('locking and stale periods');
    await master.lock(true);
    await rejects(sub(t1, {}, { final: true }), 423, 'submission while locked refused');
    await master.lock(false);
    await master.payment(2, 250000);
    check((await master.status()).teams![1].specialPayment === 250000, 'special payment recorded');
    const before = await master.backup();
    await master.compute(1);
    await rejects(t1.api.submit({ period: 1, files: {} }), 409, 'stale submission for period 1 refused after the computation');
    await rejects(master.compute(1), 409, 'second compute of the same period refused');
    await t1.flush(); // nothing to send
    t1.game.setDecision(1, 1, 'price', 70, 1); t1.touch(); await t1.flush();
    check(t1.state === 'stale', 'client notices that its period is over');
    await t1.poll();
    check(t1.period === 2 && t1.state === 'saved', 'client reloads the new period');
    const full2 = Game.load(await master.backup(), img);
    {
      const withPay = Game.load(before, img), noPay = Game.load(before, img);
      setSpecialPayment(noPay, 2, 0);
      advancePeriod(withPay); advancePeriod(noPay);
      const ni = (g: Game) => g.company(2).get('netIncome') as number;
      check(ni(full2) === ni(withPay) && ni(withPay) > ni(noPay) + 100000 && (await master.status()).teams![1].specialPayment === 0,
        `special payment booked by the period computation and reset (net income ${Math.round(ni(noPay))} -> ${Math.round(ni(full2))})`);
    }

    console.log('http');
    check((await raw(srv.base, '/api/games/' + c.id + '/state', { headers: { authorization: 'Bearer ' + c.masterKey } })).status === 200, 'master can view the whole game');
    check((await raw(srv.base, `/api/games/${c.id}/state?company=3`, { headers: { authorization: 'Bearer ' + c.masterKey } })).status === 200, 'master can view company 3');
    check((await raw(srv.base, '/api/games/' + c.id + '/submit', { method: 'POST', headers: { authorization: 'Bearer ' + k(1) }, body: '{bad' })).status === 400, 'malformed JSON refused');
    check((await raw(srv.base, '/api/nothing')).status === 404, 'unknown path 404');
    // brute force brake
    let last = 0;
    for (let i = 0; i < 35; i++) last = (await raw(srv.base, '/api/games/' + c.id, { headers: { authorization: 'Bearer WRONG-' + i } })).status;
    check(last === 429, 'repeated wrong keys are slowed down (429)');
  } catch (e) { check(false, 'unexpected error: ' + ((e as NetError).message ?? e)); console.error(e); }
  finally { await srv.stop(); }
  summary('security');
}
await main();
