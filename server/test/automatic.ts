// Mode Automatisch: periods are computed by the server's scheduler at deadlines a few seconds apart.
import { loadImage } from '../../engine/node/image.ts';
import { Game } from '../../engine/src/index.ts';
import { Api, TeamSync } from '../../web/net.ts';
import { startServer, check, summary, until, sleep } from './helpers.ts';
import { nextDeadline, validateSchedule } from '../schedule.ts';

const img = loadImage();

async function main() {
  // the scheduler looks every 1.5 s, so there is a window after each deadline before the computation
  const srv = await startServer({ env: { PLUSP_TICK_MS: '1500' } });
  try {
    const t0 = Date.now();
    const deadlines = [t0 + 5000, t0 + 11000].map(t => new Date(t).toISOString());
    const c = await Api.create(srv.base, { name: 'Auto', companies: 2, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'automatic', schedule: { kind: 'list', deadlines } });
    check(c.deadline === deadlines[0], 'first deadline set from the schedule');
    const master = new Api(srv.base, c.id, c.masterKey);
    const a = await TeamSync.join(new Api(srv.base, c.id, c.joinKeys[0].key), img);
    const b = await TeamSync.join(new Api(srv.base, c.id, c.joinKeys[1].key), img);
    a.game.setDecision(1, 1, 'price', 66, 1); a.touch(); await a.flush(true);
    check(a.state === 'saved' && a.submitted, 'team 1 submitted before the deadline');

    // after the deadline, before the computation: the submission does not count for this period
    await until(async () => Date.now() > Date.parse(deadlines[0]) + 100, 8000, 50);
    b.game.setDecision(2, 1, 'price', 99, 1); b.touch(); await b.flush(true);
    check(b.state === 'closed' || b.state === 'stale', `submission after the deadline refused (${b.state}: ${b.message})`);

    const st = await until(async () => { const s = await master.status(); return s.period === 2 ? s : null; }, 8000);
    check(!!st, 'scheduler computed period 1 at the deadline');
    check(st?.deadline === deadlines[1], 'next deadline taken from the schedule');
    const g = Game.load(await master.backup(), img);
    check((g.company(1).get('price', 1) as number) === 66, 'decision submitted before the deadline was used');
    check((g.company(2).get('price', 1) as number) !== 99, 'decision submitted after the deadline was not used');
    const log = (st?.log ?? []).filter((e: any) => e.type === 'compute');
    check(log.length === 1 && log[0].by === 'scheduler', 'log records the computation by the scheduler');

    // the late team picks up period 2 and submits for it
    await b.poll();
    check(b.period === 2, 'late team now works on period 2');
    b.game.setDecision(2, 1, 'price', 99, 1); b.touch(); await b.flush(true);
    check(b.state === 'saved', 'its submission goes into period 2');

    const st2 = await until(async () => { const s = await master.status(); return s.period === 3 ? s : null; }, 12000);
    check(!!st2, 'scheduler computed period 2 at the second deadline');
    check(st2?.deadline === null, 'no further deadline: the game waits');
    const g3 = Game.load(await master.backup(), img);
    check((g3.company(2).get('price', 1) as number) === 99, 'late decision counted in period 2');

    // the game master moves to a weekly schedule
    const r = await master.schedule({ schedule: { kind: 'weekly', days: [1], time: '10:00', tz: 'Europe/Berlin' } });
    check(r.deadline === nextDeadline(validateSchedule({ kind: 'weekly', days: [1], time: '10:00', tz: 'Europe/Berlin' }), Date.now()) && new Date(r.deadline).getUTCDay() === 1,
      `weekly schedule: next deadline ${r.deadline}`);
    await sleep(2000);
    check((await master.status()).period === 3, 'nothing computed before the weekly deadline');
  } finally { await srv.stop(); }
  summary('automatic');
}
await main();
