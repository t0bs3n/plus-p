// Mode Automatisch on the PHP backend: PHP closes submissions at the deadline (no process runs), the open
// dashboard computes when the deadline has passed (the logic of web/ui.ts mpPoll: net.computeDue), the next
// deadline comes from the schedule. Plus: weekly deadlines computed by PHP equal those of server/schedule.ts.
import { Game } from '../../engine/src/index.ts';
import { Api, TeamSync, computeDue } from '../../web/net.ts';
import { nextDeadline, validateSchedule } from '../../server/schedule.ts';
import { startPhp, check, summary, until, sleep, img, CREATE_KEY } from './helpers.ts';

async function main() {
  const srv = await startPhp();                     // no PLUSP_BACKEND: the client detects the backend (/api/health)
  try {
    const t0 = Date.now();
    const deadlines = [t0 + 6000, t0 + 13000].map(t => new Date(t).toISOString());
    const c = await Api.create(srv.base, { name: 'Auto', companies: 2, size: 0, labourMarket: 0, cycle: 1, rules: 2026, mode: 'automatic', schedule: { kind: 'list', deadlines } }, CREATE_KEY);
    check(c.deadline === deadlines[0], 'first deadline set from the schedule');
    const master = new Api(srv.base, c.id, c.masterKey);
    check((await master.backend()).kind === 'php', 'client detected the PHP backend through /api/health');
    const a = await TeamSync.join(new Api(srv.base, c.id, c.joinKeys[0].key), img);
    const b = await TeamSync.join(new Api(srv.base, c.id, c.joinKeys[1].key), img);
    a.game.setDecision(1, 1, 'price', 66, 1); a.touch(); await a.flush(true);
    check(a.state === 'saved' && a.submitted, 'team 1 submitted before the deadline');
    check(!computeDue(await master.status()), 'dashboard: nothing to compute before the deadline');

    await until(async () => Date.now() > Date.parse(deadlines[0]) + 200, 10000, 50);
    b.game.setDecision(2, 1, 'price', 99, 1); b.touch(); await b.flush(true);
    check(b.state === 'closed' && /deadline/.test(b.message), `PHP refused the submission after the deadline (${b.state}: ${b.message})`);
    const stc = await master.status();
    check(stc.period === 1 && !stc.open && stc.closedReason === 'deadline', 'status: period 1, submissions closed (deadline)');

    // the open dashboard: on its next poll it sees the passed deadline and computes
    check(computeDue(stc), 'dashboard: computation due');
    const r = await master.compute(stc.period, undefined, 'auto');
    check(r.period === 2 && r.next === deadlines[1], `dashboard computed period 1, next deadline ${r.next}`);
    const st = await master.status();
    check(st.period === 2 && st.open && st.deadline === deadlines[1] && !computeDue(st), 'period 2 open until the second deadline');
    const g = Game.load(await master.backup(), img);
    check((g.company(1).get('price', 1) as number) === 66, 'decision submitted before the deadline was used');
    check((g.company(2).get('price', 1) as number) !== 99, 'decision submitted after the deadline was not used');
    const log = (st.log ?? []).filter((e: any) => e.type === 'compute');
    check(log.length === 1 && log[0].by === 'auto' && log[0].deadline === deadlines[0], 'log records the automatic computation at the deadline');

    await b.poll();
    check(b.period === 2, 'late team now works on period 2');
    b.game.setDecision(2, 1, 'price', 99, 1); b.touch(); await b.flush(true);
    check(b.state === 'saved', 'its submission goes into period 2');

    await until(async () => computeDue(await master.status()), 15000, 300);
    const r2 = await master.compute(undefined, undefined, 'auto');
    check(r2.period === 3 && r2.next === null, 'second deadline: computed, the list has run out (the game waits)');
    check((Game.load(await master.backup(), img).company(2).get('price', 1) as number) === 99, 'late decision counted in period 2');

    // weekly schedules: PHP's next deadline equals server/schedule.ts for several zones and days
    for (const s of [{ days: [1], time: '10:00', tz: 'Europe/Berlin' }, { days: [3, 5], time: '23:30', tz: 'America/New_York' }, { days: [7], time: '00:15', tz: 'Asia/Tokyo' }, { days: [1, 2, 3, 4, 5, 6, 7], time: '08:00', tz: 'Europe/Oslo' }]) {
      const sched = { kind: 'weekly', ...s };
      const res = await master.schedule({ schedule: sched });
      const ts = nextDeadline(validateSchedule(sched), Date.now());
      check(res.deadline === ts, `weekly ${s.days.join(',')} ${s.time} ${s.tz}: PHP ${res.deadline} = TypeScript ${ts}`);
    }
    await sleep(500);
    const st3 = await master.status();
    check(st3.period === 3 && !computeDue(st3) && st3.open, 'nothing computed before the weekly deadline; submissions open');
  } finally { await srv.stop(); }
  summary('php automatic');
}
await main();
