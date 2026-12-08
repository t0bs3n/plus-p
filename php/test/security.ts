// Security of the PHP store: what a team can read and write, keys, deadlines, sizes, path tricks, data files,
// and the game master's validation of submissions (rejected with a reason the team sees).
import { Game, Record, staff } from '../../engine/src/index.ts';
import { Api, TeamSync, b64encode, NetError } from '../../web/net.ts';
import { classify } from '../../server/ownership.ts';
import { readdirSync, readFileSync } from 'node:fs';
import * as path from 'node:path';
import { startPhp, check, rejects, summary, img, CREATE_KEY } from './helpers.ts';

(globalThis as any).PLUSP_BACKEND = 'php';
const REC = 3263;

async function main() {
  const srv = await startPhp();
  const raw = async (p: string, init: RequestInit = {}) => { const r = await fetch(srv.base + p, init); return { status: r.status, body: await r.text(), headers: r.headers }; };
  const api = (id: string, action = '', q = '') => `/api.php?r=${encodeURIComponent(`/games/${id}${action ? '/' + action : ''}`)}${q ? '&' + q : ''}`;
  try {
    console.log('creating');
    await rejects(Api.create(srv.base, { companies: 3, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'moderated' }), 403, 'creating a game without the creation key refused');
    await rejects(Api.create(srv.base, { companies: 3, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'moderated' }, 'wrong'), 403, 'creating a game with a wrong creation key refused');
    await rejects(Api.create(srv.base, { companies: 30, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'moderated' }, CREATE_KEY), 400, '30 companies refused');
    const c = await Api.create(srv.base, { name: 'Sec', companies: 3, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'moderated' }, CREATE_KEY);
    const master = new Api(srv.base, c.id, c.masterKey);
    const k = (u: number) => c.joinKeys[u - 1].key;
    const t1 = await TeamSync.join(new Api(srv.base, c.id, k(1)), img);
    const t2 = await TeamSync.join(new Api(srv.base, c.id, k(2)), img);

    // team 2 works; team 1 must not see any of it
    t2.game.setDecision(2, 1, 'price', 77.5, 1);
    t2.game.setDecision(2, 3, 'price', 88.5, 2);
    staff.dismiss(t2.game, { u: 2, alt: 1 }, [staff.staffList(t2.game, { u: 2, alt: 1 })[3].idx]);
    t2.touch(); await t2.flush();
    check(t2.state === 'saved', 'team 2 saved its changes');

    console.log('reading');
    await rejects(t1.api.state(2), 403, 'team 1 cannot fetch the team blob of company 2');
    await rejects(t1.api.state(0), 403, 'team 1 cannot fetch the full game blob');
    await rejects(t1.api.submission(2), 403, 'team 1 cannot read the pending submission of company 2');
    await rejects(t1.api.backup(), 403, 'team 1 cannot download the backup');
    { const r = await raw(api(c.id, 'submissions'), { headers: { 'x-plusp-key': k(1) } }); check(r.status === 403, `team 1 cannot list all submissions (${r.status})`); }
    const own = await t1.api.submission();
    check(own.company === 1 && Object.keys(own.files ?? {}).length === 0, 'team 1 reads only its own (empty) submission');
    await t1.reload();
    const g1 = t1.game;
    const temp2 = g1.fs.readFile('ARBDAT/u_2_temp.dat')!, rec5 = temp2.subarray(4 * REC);
    check([0, 1, 2, 3].every(k => temp2.subarray(k * REC, (k + 1) * REC).every((b, i) => b === rec5[i])), 'team 1 sees company 2 alternatives only as the previous-period record');
    check((g1.alternative(2, 1).get('price', 1) as number) !== 77.5, 'company 2 current price not in team 1 data');
    const leaks: string[] = [];
    for (const [p] of g1.fs.list()) { const o = classify(p, g1.period); if (o.kind === 'leader' || (o.kind === 'company' && o.u !== 1 && o.cls === 'private')) leaks.push(p); }
    check(leaks.length === 0 && !g1.fs.isfile('ARBDAT/ber_2.txt') && g1.fs.isfile('ARBDAT/ber_1.txt'), `team 1 blob has no leader files and no private files of others${leaks.length ? ': ' + leaks.join(', ') : ''}`);
    const st1 = await t1.api.status();
    check(st1.teams === undefined && st1.log === undefined && !JSON.stringify(st1).includes(k(2)) && !JSON.stringify(st1).includes('Hash'), 'team status reveals no keys, hashes, other teams or the log');

    console.log('writing');
    const sub = (t: TeamSync, files: { [p: string]: Uint8Array }, extra: object = {}) =>
      t.api.submit({ period: t.period, rev: t.rev, files: Object.fromEntries(Object.entries(files).map(([p, d]) => [p, b64encode(d)])), ...extra });
    const t1temp = () => Uint8Array.from(t1.game.fs.readFile('ARBDAT/u_1_temp.dat')!);
    await rejects(sub(t1, { 'ARBDAT/u_2_temp.dat': temp2 }), 403, 'team 1 cannot write company 2 decisions');
    await rejects(sub(t1, { 'ARBDAT/PERSDAT/MU2_P1.DAT': new Uint8Array(95) }), 403, 'team 1 cannot write company 2 staff');
    await rejects(sub(t1, { 'HAUPT/haupt.dta': g1.fs.readFile('HAUPT/haupt.dta')! }), 403, 'team 1 cannot write haupt.dta');
    await rejects(sub(t1, { 'ARBDAT/sonderz.dat': new Uint8Array(120) }), 403, 'team 1 cannot write special payments');
    await rejects(sub(t1, { 'ARBDAT/u_1.udt': g1.fs.readFile('ARBDAT/u_1.udt')! }), 403, 'team 1 cannot rewrite its history');
    await rejects(sub(t1, { '../meta.json': new Uint8Array(3) }), 403, 'path traversal in a file name refused');
    await rejects(sub(t1, { 'ARBDAT/../../meta.json': new Uint8Array(3) }), 403, 'path traversal inside a path refused');
    await rejects(sub(t1, { 'ARBDAT/u_1_temp.dat': t1temp().subarray(0, REC * 4) }), 400, 'truncated decision file refused by PHP');
    await rejects(sub(t1, { 'ARBDAT/PERSDAT/MU1_P1.DAT': new Uint8Array(100) }), 400, 'staff file with a broken record size refused by PHP');
    await rejects(sub(t1, { 'ARBDAT/PERSDAT/MU1_P1.DAT': new Uint8Array(95 * 3001) }), 400, 'staff file with too many records refused');
    await rejects(sub(t1, {}, { chosen: 7 }), 400, 'chosen alternative 7 refused');
    await rejects(t1.api.submit({ period: 1, rev: t1.rev, files: { 'ARBDAT/u_1_temp.dat': '***not base64***' } }), 400, 'invalid base64 refused');
    await rejects(t1.api.submit({ period: 2, rev: t1.rev, files: {} }), 409, 'submission for a future period refused');
    await rejects(t1.api.submit({ period: 1, rev: t1.rev + 5, files: {} }), 409, 'submission on an outdated revision refused');
    {
      const big = 'A'.repeat(9 * 1024 * 1024);
      const r = await raw(api(c.id, 'submit'), { method: 'POST', headers: { 'x-plusp-key': k(1), 'content-type': 'application/json' }, body: JSON.stringify({ period: 1, files: { 'ARBDAT/PERSDAT/MU1_P1.DAT': big } }) });
      check(r.status === 413, `oversized submission refused (${r.status})`);
    }
    check((await raw(api(c.id, 'submit'), { method: 'POST', headers: { 'x-plusp-key': k(1) }, body: '{bad' })).status === 400, 'malformed JSON refused');

    console.log('keys');
    await rejects(new Api(srv.base, c.id, 'AAAA-BBBB').status(), 403, 'wrong key refused');
    await rejects(new Api(srv.base, c.id, '').status(), 401, 'missing key refused');
    await rejects(new Api(srv.base, 'ZZZZZZ', k(1)).status(), 404, 'unknown game');
    for (const [what, p] of [['begin', () => t1.api.computeHere(1)], ['lock', () => t1.api.lock(true)], ['payment', () => t1.api.payment(1, 1e6)], ['schedule', () => t1.api.schedule({ deadline: null })], ['rename company 2', () => t1.api.setName('Hijack', 2)]] as [string, () => Promise<unknown>][])
      await rejects(p(), 403, `team key cannot ${what}`);
    for (const a of ['begin', 'commit', 'upload', 'abort', 'submissions']) { const r = await raw(api(c.id, a, 'token=' + 'a'.repeat(32) + '&slot=full'), { method: 'POST', headers: { 'x-plusp-key': k(1) }, body: '{}' }); check(r.status === 403, `team key cannot ${a} (${r.status})`); }
    check((await new Api(srv.base, c.id.toLowerCase(), k(2).toLowerCase().replace('-', ' ')).status()).company === 2, 'keys are case- and separator-insensitive');
    check((await raw(api(c.id), { headers: { authorization: 'Bearer ' + k(3) } })).status === 200, 'Authorization: Bearer header accepted too');
    { const r = await raw(api('../../data'), { headers: { 'x-plusp-key': k(1) } }); check(r.status === 404, `path traversal in the game id refused (${r.status})`); }
    { const r = await raw('/api.php?r=' + encodeURIComponent('/games/' + c.id + '/state') + '&company=../../meta', { headers: { 'x-plusp-key': c.masterKey } }); check(r.status === 400, `path trick in company refused (${r.status})`); }

    console.log('data files');
    const gdir = readdirSync(path.join(srv.dir, 'data')).find(n => n.startsWith('g_'))!;
    check(!gdir.includes(c.id), `game directory name not derived from the id alone (${gdir})`);
    const meta = JSON.parse(readFileSync(path.join(srv.dir, 'data', gdir, 'meta.json'), 'utf8'));
    check(!JSON.stringify(meta).includes(c.masterKey) && !c.joinKeys.some(j => JSON.stringify(meta).includes(j.key)) && meta.joinKeyHashes.length === 3, 'meta.json stores only salted key hashes');
    for (const p of [`/data/${gdir}/meta.json`, '/data/.secret', '/config.php', '/lib.php', '/INSTALL.md', '/data/'])
      check((await raw(p)).status === 403, `${p} not served (403)`);
    check(readFileSync(path.join(srv.dir, 'data', '.htaccess'), 'utf8').includes('Require all denied') && readFileSync(path.join(srv.dir, '.htaccess'), 'utf8').includes('config\\.php'), '.htaccess files deny data/ and config.php on Apache');

    console.log('validation in the game master browser');
    // team 3 forges a value through the API (bypassing the client range check): PHP stores it, the game master rejects it
    const t3 = await TeamSync.join(new Api(srv.base, c.id, k(3)), img);
    { const d = Uint8Array.from(t3.game.fs.readFile('ARBDAT/u_3_temp.dat')!); new Record('company', d, 0).set('price', 99999, 1); await t3.api.submit({ period: 1, rev: t3.rev, files: { 'ARBDAT/u_3_temp.dat': b64encode(d) }, final: true }); }
    { const d = t1temp(); new Record('company', d, 0).set('cash', 1e9); const r = await sub(t1, { 'ARBDAT/u_1_temp.dat': d }); check(r.ok, 'team 1 forged cash: stored by PHP (it does not know the fields)'); }

    console.log('locking and deadlines');
    await master.lock(true);
    await rejects(t2.api.submit({ period: 1, rev: t2.rev, files: {}, final: true }), 423, 'submission while locked refused');
    await master.lock(false);
    await master.schedule({ deadline: new Date(Date.now() - 1000).toISOString() });
    await rejects(t2.api.submit({ period: 1, rev: t2.rev, files: {}, final: true }), 423, 'submission after the deadline refused (moderated, lockAtDeadline)');
    await master.schedule({ deadline: null });
    await master.payment(2, 250000);
    check((await master.status()).teams![1].specialPayment === 250000, 'special payment recorded');
    await rejects(master.payment(2, -5), 400, 'negative special payment refused');

    const before = await master.backup();
    const r = await master.compute(1);
    check(r.period === 2 && r.rejected?.length === 2 && r.rejected.some(x => x.company === 3 && /price/.test(x.reason)) && r.rejected.some(x => x.company === 1 && /cash/.test(x.reason)),
      `forged submissions rejected by the game master: ${r.rejected?.map(x => `${x.company}: ${x.reason}`).join(' | ')}`);
    const full = Game.load(await master.backup(), img), start = Game.load(before, img);
    check((full.company(3).get('price', 1) as number) !== 99999 && full.company(1).get('cash') !== 1e9, 'forged values not in the computed game');
    check(!r.rejected!.some(x => x.company === 2) && (start.alternative(2, 1).get('price', 1) as number) !== 77.5 && (full.company(2).get('price', 1) as number) === 77.5, 'valid submission of team 2 was used (price 77.5)');
    const s3 = await t3.api.status();
    check(s3.team?.rejected?.period === 1 && /price/.test(s3.team.rejected.reason), `team 3 sees why its submission was rejected: "${s3.team?.rejected?.reason}"`);
    check((await t2.api.status()).team?.rejected == null, 'team 2 has no rejection');
    await rejects(t1.api.submit({ period: 1, files: {} }), 409, 'stale submission for period 1 refused after the computation');
    await rejects(master.compute(1), 409, 'second compute of the same period refused');
    t2.game.setDecision(2, 1, 'price', 70, 1); t2.touch(); await t2.flush();
    check(t2.state === 'stale', 'client notices that its period is over');
    await t2.poll();
    check(t2.period === 2 && t2.state === 'saved', 'client reloads the new period');

    console.log('brake');
    let last = 0;
    for (let i = 0; i < 35; i++) last = (await raw(api(c.id), { headers: { 'x-plusp-key': 'WRONG-' + i } })).status;
    check(last === 429, `repeated wrong keys are slowed down (${last})`);
  } catch (e) { check(false, 'unexpected error: ' + ((e as NetError).message ?? e)); console.error(e); }
  finally { await srv.stop(); }
  summary('php security');
}
await main();
