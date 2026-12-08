// Mail between teams and the game master (SPIELER.md 3.8) on both backends: who reads what, validation, limits.
import { Api } from '../../web/net.ts';
import { startServer } from '../../server/test/helpers.ts';
import { startPhp, check, rejects, summary, CREATE_KEY } from './helpers.ts';

async function flow(label: string, base: string) {
  const L = (s: string) => `[${label}] ${s}`;
  const c = await Api.create(base, { name: 'Post', companies: 3, size: 1, labourMarket: 1, cycle: 1, rules: 2026, mode: 'moderated' }, CREATE_KEY);
  const master = new Api(base, c.id, c.masterKey);
  const [t1, t2, t3] = c.joinKeys.map(k => new Api(base, c.id, k.key));
  check((await t1.status()).mail?.count === 0, L('empty mailbox in the status'));
  const r = await t1.sendMail([2], 'Hallo Unternehmen 2,\nwollen wir reden? <b>fett</b>');
  check(r.ok && r.message.n === 1 && r.message.from === 1 && r.message.to.join() === '2' && r.message.period === 1, L('team 1 writes to team 2'));
  const s2 = await t2.status(), s3 = await t3.status(), sm = await master.status(), s1 = await t1.status();
  check(s2.mail?.count === 1 && s2.mail.lastIn === 1, L('team 2 sees one new message'));
  check(s3.mail?.count === 0, L('team 3 does not see it'));
  check(sm.mail?.count === 1 && sm.mail.lastIn === 1, L('the game master sees the copy'));
  check(s1.mail?.count === 1 && s1.mail.lastIn === 0, L('the sender sees its own message, not as new'));
  check((await t3.mail()).length === 0 && (await t2.mail())[0].text.includes('<b>fett</b>'), L('lists: team 3 empty, team 2 gets the text unchanged (escaped by the UI)'));
  await master.sendMail([1, 2, 3], 'Deadline ist Freitag.');
  check((await t3.mail()).length === 1 && (await t1.mail()).length === 2, L('game master writes to everyone'));
  const m2 = await t2.sendMail([0, 2, 2, 3], '  Antwort  ');
  check(m2.message.to.join() === '0,3' && m2.message.text === 'Antwort', L('own company and duplicates dropped, text trimmed'));
  await rejects(t1.sendMail([], 'x'), 400, L('no recipient refused'));
  await rejects(t1.sendMail([1], 'x'), 400, L('only oneself refused'));
  await rejects(t1.sendMail([4], 'x'), 400, L('unknown company refused'));
  await rejects(t1.sendMail([2], '   '), 400, L('empty text refused'));
  await rejects(t1.sendMail([2], 'x'.repeat(1001)), 400, L('text over 1000 characters refused'));
  check((await t1.sendMail([2], 'ä'.repeat(1000))).ok, L('1000 characters (umlauts) accepted'));
  await rejects(new Api(base, c.id, 'XXXX-YYYY').mail(), 403, L('wrong key cannot read mail'));
  let n = 0; try { for (let i = 0; i < 25; i++) { await t3.sendMail([0], 'Nachricht ' + i); n++; } } catch (e: any) { check(e.status === 429, L(`rate limit after ${n} messages -> HTTP ${e.status}`)); }
  check(n === 20, L(`team 3 could send 20 messages within 10 minutes (sent ${n})`));
  const all = await master.mail();
  check(all.length === 4 + 20 && all.every((m, i) => m.n === i + 1), L('the game master reads all messages, numbered in order'));
}

const node = await startServer({ env: { PLUSP_CREATE_KEY: CREATE_KEY } });
const php = await startPhp();
try { await flow('node', node.base); await flow('php', php.base); }
catch (e) { check(false, 'unexpected error: ' + ((e as Error).message ?? e)); console.error(e); }
finally { await node.stop(); await php.stop(); }
summary('mail (node + php)');
