// Deadlines: weekly rules in a time zone (e.g. every Monday 10:00 Europe/Berlin) or explicit timestamps.
import type { Schedule } from './store.ts';

export class ScheduleError extends Error {}

function tzOffsetMs(t: number, tz: string): number {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: tz, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  }).formatToParts(new Date(t));
  const v = (k: string) => Number(parts.find(p => p.type === k)!.value);
  return Date.UTC(v('year'), v('month') - 1, v('day'), v('hour'), v('minute'), v('second')) - Math.floor(t / 1000) * 1000;
}
/** the UTC instant of a wall-clock time in a time zone */
export function zonedTime(y: number, mo: number, d: number, h: number, mi: number, tz: string): number {
  const guess = Date.UTC(y, mo - 1, d, h, mi);
  let t = guess - tzOffsetMs(guess, tz);
  t = guess - tzOffsetMs(t, tz);
  return t;
}
function localDate(t: number, tz: string) {
  const parts = new Intl.DateTimeFormat('en-US', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit', weekday: 'short' }).formatToParts(new Date(t));
  const v = (k: string) => parts.find(p => p.type === k)!.value;
  const wd = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].indexOf(v('weekday')) + 1;
  return { y: Number(v('year')), m: Number(v('month')), d: Number(v('day')), wd };
}

export function validateSchedule(s: any): Schedule {
  if (!s || s.kind === 'none' || s.kind === undefined) return { kind: 'none' };
  if (s.kind === 'weekly') {
    const days = Array.isArray(s.days) ? s.days.map(Number) : [];
    if (!days.length || days.some((d: number) => !Number.isInteger(d) || d < 1 || d > 7)) throw new ScheduleError('weekly.days: ISO weekdays 1..7');
    if (typeof s.time !== 'string' || !/^([01]\d|2[0-3]):[0-5]\d$/.test(s.time)) throw new ScheduleError('weekly.time: HH:MM');
    const tz = typeof s.tz === 'string' && s.tz ? s.tz : 'Europe/Berlin';
    try { new Intl.DateTimeFormat('en-US', { timeZone: tz }); } catch { throw new ScheduleError('unknown time zone ' + tz); }
    return { kind: 'weekly', days: [...new Set<number>(days)].sort(), time: s.time, tz };
  }
  if (s.kind === 'list') {
    if (!Array.isArray(s.deadlines) || s.deadlines.length > 500) throw new ScheduleError('list.deadlines: array of timestamps');
    const ds = s.deadlines.map((x: unknown) => { const t = Date.parse(String(x)); if (!Number.isFinite(t)) throw new ScheduleError('bad timestamp ' + x); return new Date(t).toISOString(); });
    return { kind: 'list', deadlines: ds.sort() };
  }
  throw new ScheduleError('schedule.kind: none, weekly or list');
}

/** first deadline of the schedule strictly after `after` (ms), or null */
export function nextDeadline(s: Schedule, after: number): string | null {
  if (s.kind === 'list') { const d = s.deadlines.find(x => Date.parse(x) > after); return d ?? null; }
  if (s.kind === 'weekly') {
    const [hh, mm] = s.time.split(':').map(Number);
    const base = localDate(after, s.tz);
    for (let i = 0; i <= 8; i++) {
      const dt = new Date(Date.UTC(base.y, base.m - 1, base.d + i));        // calendar arithmetic, no DST issues
      const wd = ((dt.getUTCDay() + 6) % 7) + 1;
      if (!s.days.includes(wd)) continue;
      const t = zonedTime(dt.getUTCFullYear(), dt.getUTCMonth() + 1, dt.getUTCDate(), hh, mm, s.tz);
      if (t > after) return new Date(t).toISOString();
    }
    return null;
  }
  return null;
}
