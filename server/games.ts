// Multiplayer game logic: create games, authenticate keys, team state and submissions, the game master's
// actions and the period computation. Storage goes through the Store interface (store.ts) only.
import { Game, advancePeriod, packFS, type Image } from '../engine/src/index.ts';
import type * as rt from '../engine/rt/rt.ts';
import type { Store, GameMeta, Mode, Schedule, TeamMeta, LogEntry, MailMsg } from './store.ts';
import { code, groupedKey, hashKey, sameHash, normKey } from './keys.ts';
import { teamFS, applySubmission, setCompanyName, setSpecialPayment, specialPayments, SubmissionError, type Submission } from './ownership.ts';
import { validateSchedule, nextDeadline, ScheduleError } from './schedule.ts';

export class ApiError extends Error {
  status: number; code: string;
  constructor(status: number, codeName: string, msg?: string) { super(msg ?? codeName); this.status = status; this.code = codeName; }
}
export type Who = { role: 'master' } | { role: 'team'; u: number };

export interface CreateInput {
  name?: string; companies?: number; size?: number; labourMarket?: number; cycle?: number; rules?: number;
  mode?: Mode; schedule?: unknown; deadline?: string | null; lockAtDeadline?: boolean; leader?: string;
}

const now = () => new Date().toISOString();

export class GameService {
  store: Store; img: Image; template: () => rt.VFS;
  /** small caches: start snapshots per (game, period) and team blobs per (game, version, company) */
  private snapCache = new Map<string, Game>();
  private blobCache = new Map<string, Uint8Array>();
  computing = new Set<string>();

  constructor(store: Store, img: Image, template: () => rt.VFS) { this.store = store; this.img = img; this.template = template; }

  // ------------------------------------------------------------------ create
  async create(inp: CreateInput) {
    const n = Number(inp.companies ?? 4), size = Number(inp.size ?? 1), am = Number(inp.labourMarket ?? 1), cyc = Number(inp.cycle ?? 1);
    const rules = Number(inp.rules ?? 2026), mode: Mode = inp.mode === 'automatic' ? 'automatic' : 'moderated';
    if (!(Number.isInteger(n) && n >= 2 && n <= 20)) throw new ApiError(400, 'bad_input', 'companies must be 2..20');
    for (const [k, v] of [['size', size], ['labourMarket', am], ['cycle', cyc]] as [string, number][])
      if (![0, 1, 2].includes(v)) throw new ApiError(400, 'bad_input', `${k} must be 0, 1 or 2`);
    if (rules !== 1997 && rules !== 2026) throw new ApiError(400, 'bad_input', 'rules must be 1997 or 2026');
    let schedule: Schedule;
    try { schedule = validateSchedule(inp.schedule); } catch (e) { throw new ApiError(400, 'bad_schedule', (e as Error).message); }
    let deadline = nextDeadline(schedule, Date.now());
    if (inp.deadline) { const t = Date.parse(inp.deadline); if (!Number.isFinite(t)) throw new ApiError(400, 'bad_input', 'deadline'); deadline = new Date(t).toISOString(); }
    if (mode === 'automatic' && !deadline) throw new ApiError(400, 'bad_schedule', 'automatic mode needs a schedule with a future deadline');
    const name = String(inp.name ?? '').trim().slice(0, 60) || 'PLUS-P';
    const g = Game.create(this.template(), this.img, { companies: n, size, labourMarket: am, cycle: cyc, rules: rules as 1997 | 2026, leader: String(inp.leader ?? 'Planspielleiter').slice(0, 18) });
    const masterKey = groupedKey(3);
    const joinKeys = Array.from({ length: n }, () => groupedKey(2));
    const teams: { [u: string]: TeamMeta } = {};
    for (let u = 1; u <= n; u++) teams[u] = { state: 'none', lastChange: null, saves: 0, rev: 0 };
    let id = '';
    const blob = g.serialize();
    for (let attempt = 0; ; attempt++) {
      id = code(6);
      const meta: GameMeta = {
        id, name, created: now(), mode, companies: n, size, labourMarket: am, cycle: cyc, rules: rules as 1997 | 2026,
        masterKeyHash: hashKey(masterKey), joinKeys, period: g.period, version: 1, locked: false,
        schedule, deadline, lockAtDeadline: inp.lockAtDeadline ?? true, teams, lastComputed: now(), blob: '',
      };
      try { await this.store.create(id, meta, blob, { period: g.period, blob }); break; }
      catch (e: any) { if (e.code !== 'EEXIST' || attempt > 20) throw e; }
    }
    await this.store.appendLog(id, { t: now(), type: 'create', companies: n, size, labourMarket: am, cycle: cyc, rules, mode, period: g.period, deadline });
    return { id, masterKey, joinKeys: joinKeys.map((key, i) => ({ company: i + 1, key })), period: g.period, mode, deadline };
  }

  // ------------------------------------------------------------------ auth
  async meta(id: string): Promise<GameMeta> {
    const m = await this.store.readMeta(String(id).toUpperCase());
    if (!m) throw new ApiError(404, 'no_game', 'no such game');
    return m;
  }
  authenticate(m: GameMeta, key: string | null | undefined): Who {
    if (!key) throw new ApiError(401, 'no_key', 'key required');
    if (sameHash(key, m.masterKeyHash)) return { role: 'master' };
    const k = normKey(key);
    const i = m.joinKeys.findIndex(j => normKey(j) === k);
    if (i >= 0) return { role: 'team', u: i + 1 };
    throw new ApiError(403, 'bad_key', 'wrong key');
  }
  requireMaster(w: Who) { if (w.role !== 'master') throw new ApiError(403, 'not_master', 'game master key required'); }

  private async load(m: GameMeta) { return Game.load(await this.store.readBlob(m.id, m), this.img); }
  private async startOf(m: GameMeta): Promise<Game | null> {
    const k = `${m.id}:${m.period}`;
    let g = this.snapCache.get(k);
    if (!g) {
      const b = await this.store.readSnapshot(m.id, m.period);
      if (!b) return null;
      g = Game.load(b, this.img);
      if (this.snapCache.size > 32) this.snapCache.delete(this.snapCache.keys().next().value!);
      this.snapCache.set(k, g);
    }
    return g;
  }

  // ------------------------------------------------------------------ status
  submissionsOpen(m: GameMeta, at = Date.now()): { open: boolean; reason?: string } {
    if (this.computing.has(m.id)) return { open: false, reason: 'computing' };
    if (m.locked) return { open: false, reason: 'locked' };
    if (m.deadline && Date.parse(m.deadline) <= at && (m.mode === 'automatic' || m.lockAtDeadline)) return { open: false, reason: 'deadline' };
    return { open: true };
  }
  private infoCache = new Map<string, { version: number; names: string[]; pays: number[] }>();
  private async info(m: GameMeta) {
    const c = this.infoCache.get(m.id);
    if (c && c.version === m.version) return c;
    const g = await this.load(m);
    const v = { version: m.version, names: Array.from({ length: m.companies }, (_, i) => g.companyName(i + 1)), pays: specialPayments(g) };
    this.infoCache.set(m.id, v);
    return v;
  }
  async status(m: GameMeta, w: Who) {
    const { names, pays } = await this.info(m);
    const sub = this.submissionsOpen(m);
    const base = {
      id: m.id, name: m.name, mode: m.mode, rules: m.rules, companies: m.companies, period: m.period, version: m.version,
      locked: m.locked, open: sub.open, closedReason: sub.reason ?? null, computing: this.computing.has(m.id),
      deadline: m.deadline, schedule: m.schedule, lockAtDeadline: m.lockAtDeadline, lastComputed: m.lastComputed,
      serverTime: now(), names, mail: await this.mailSummary(m.id, w),
    };
    if (w.role === 'team') return { ...base, role: 'team', company: w.u, team: m.teams[w.u] };
    const log = await this.store.readLog(m.id, 40);
    return {
      ...base, role: 'master',
      teams: Array.from({ length: m.companies }, (_, i) => ({ company: i + 1, name: names[i], joinKey: m.joinKeys[i], ...m.teams[i + 1], specialPayment: pays[i] ?? 0 })),
      log,
    };
  }

  // ------------------------------------------------------------------ team state
  /** the blob company u may load (u = 0: the whole game, game master only) */
  async teamBlob(m: GameMeta, u: number): Promise<Uint8Array> {
    const k = `${m.id}:${m.version}:${u}`;
    const hit = this.blobCache.get(k); if (hit) return hit;
    const g = await this.load(m);
    const blob = u === 0 ? g.serialize() : packFS(teamFS(g, await this.startOf(m), u));
    if (this.blobCache.size > 64) this.blobCache.delete(this.blobCache.keys().next().value!);
    this.blobCache.set(k, blob);
    return blob;
  }

  async submit(id: string, w: Who, body: Submission & { rev?: number }) {
    if (w.role !== 'team') throw new ApiError(403, 'not_team', 'submissions come from a team key');
    const u = w.u;
    return this.store.withLock(id, async () => {
      const m = await this.meta(id);
      if (body.period !== m.period) throw new ApiError(409, 'stale_period', `period ${body.period} is over, the game is in period ${m.period}`);
      const open = this.submissionsOpen(m);
      if (!open.open) throw new ApiError(423, 'closed_' + open.reason, `submissions are closed (${open.reason})`);
      const t = m.teams[u];
      if (body.rev !== undefined && body.rev !== t.rev) throw new ApiError(409, 'conflict', `state changed elsewhere (revision ${t.rev}, yours ${body.rev})`);
      const g = await this.load(m);
      let res;
      try { res = applySubmission(g, u, body); }
      catch (e) { if (e instanceof SubmissionError) throw new ApiError(e.status, e.status === 409 ? 'stale_period' : e.status === 403 ? 'forbidden' : 'invalid', e.message); throw e; }
      const changed = res.files.length > 0 || body.chosen !== undefined || body.live !== undefined;
      t.rev += res.files.length ? 1 : 0;
      t.saves += 1; t.lastChange = now();
      if (body.final) t.state = 'submitted'; else if (changed && t.state !== 'submitted') t.state = 'draft';
      if (body.final === false) t.state = 'draft';
      m.version += 1;
      await this.store.commit(id, m, { blob: g.serialize() });
      await this.store.appendLog(id, { t: t.lastChange!, type: 'submit', company: u, period: m.period, final: !!body.final, files: res.files, fields: res.fields.slice(0, 200), chosen: body.chosen });
      return { ok: true, period: m.period, rev: t.rev, state: t.state, savedAt: t.lastChange, files: res.files.length };
    });
  }

  // ------------------------------------------------------------------ mail (same rules as php/lib.php)
  static MAIL_MAX_TEXT = 1000; static MAIL_MAX_TOTAL = 3000; static MAIL_RATE = 20;
  mailVisible(all: MailMsg[], w: Who) { return w.role === 'master' ? all : all.filter(x => x.from === w.u || x.to.includes(w.u)); }
  async mailSummary(id: string, w: Who) {
    const v = this.mailVisible(await this.store.readMail(id), w), me = w.role === 'master' ? 0 : w.u;
    const inc = v.filter(x => x.from !== me);
    return { count: v.length, last: v.length ? v[v.length - 1].n : 0, lastIn: inc.length ? inc[inc.length - 1].n : 0 };
  }
  async mail(id: string, w: Who) { return { messages: this.mailVisible(await this.store.readMail(id), w) }; }
  async sendMail(id: string, w: Who, b: { to?: unknown; text?: unknown }) {
    const from = w.role === 'master' ? 0 : w.u;
    const text = String(b.text ?? '').replace(/\r\n?/g, '\n').replace(/[\x00-\x09\x0b-\x1f\x7f]/g, '').trim();
    if (!text) throw new ApiError(400, 'bad_input', 'empty message');
    if ([...text].length > GameService.MAIL_MAX_TEXT) throw new ApiError(400, 'bad_input', `message longer than ${GameService.MAIL_MAX_TEXT} characters`);
    return this.store.withLock(id, async () => {
      const m = await this.meta(id);
      if (!Array.isArray(b.to) || !b.to.length) throw new ApiError(400, 'bad_input', 'no recipient');
      const to: number[] = [];
      for (const r of b.to) {
        if (!(typeof r === 'number' && Number.isInteger(r) && r >= 0 && r <= m.companies)) throw new ApiError(400, 'bad_input', 'recipient');
        if (r !== from && !to.includes(r)) to.push(r);
      }
      if (!to.length) throw new ApiError(400, 'bad_input', 'no recipient');
      to.sort((a, c) => a - c);
      const all = await this.store.readMail(id);
      if (all.length >= GameService.MAIL_MAX_TOTAL) throw new ApiError(429, 'mail_full', 'the mailbox of this game is full');
      const since = Date.now() - 600_000;
      if (all.filter(x => x.from === from && Date.parse(x.t) >= since).length >= GameService.MAIL_RATE) throw new ApiError(429, 'too_many', 'too many messages, try again in a few minutes');
      const msg: MailMsg = { n: (all.length ? all[all.length - 1].n : 0) + 1, t: now(), period: m.period, from, to, text };
      await this.store.appendMail(id, msg);
      return { ok: true, message: msg };
    });
  }

  async setName(id: string, w: Who, u: number, name: string) {
    if (w.role === 'team' && u !== w.u) throw new ApiError(403, 'forbidden', 'own company only');
    return this.store.withLock(id, async () => {
      const m = await this.meta(id);
      if (!(Number.isInteger(u) && u >= 1 && u <= m.companies)) throw new ApiError(400, 'bad_input', 'company');
      const g = await this.load(m);
      let clean;
      try { clean = setCompanyName(g, u, String(name ?? '')); } catch (e) { throw new ApiError(400, 'invalid', (e as Error).message); }
      m.version += 1;
      await this.store.commit(id, m, { blob: g.serialize() });
      await this.store.appendLog(id, { t: now(), type: 'name', company: u, name: clean, by: w.role });
      return { ok: true, name: clean };
    });
  }

  // ------------------------------------------------------------------ game master
  async setLocked(id: string, locked: boolean) {
    return this.store.withLock(id, async () => {
      const m = await this.meta(id);
      m.locked = !!locked; m.version += 1;
      await this.store.commit(id, m);
      await this.store.appendLog(id, { t: now(), type: locked ? 'lock' : 'unlock', period: m.period });
      return { ok: true, locked: m.locked };
    });
  }

  async setSchedule(id: string, inp: { schedule?: unknown; deadline?: string | null; lockAtDeadline?: boolean; mode?: Mode }) {
    return this.store.withLock(id, async () => {
      const m = await this.meta(id);
      if (inp.schedule !== undefined) {
        try { m.schedule = validateSchedule(inp.schedule); } catch (e) { throw new ApiError(400, 'bad_schedule', (e as ScheduleError).message); }
        m.deadline = nextDeadline(m.schedule, Date.now());
      }
      if (inp.deadline !== undefined) {
        if (inp.deadline === null || inp.deadline === '') m.deadline = null;
        else { const t = Date.parse(inp.deadline); if (!Number.isFinite(t)) throw new ApiError(400, 'bad_input', 'deadline'); m.deadline = new Date(t).toISOString(); }
      }
      if (inp.lockAtDeadline !== undefined) m.lockAtDeadline = !!inp.lockAtDeadline;
      if (inp.mode === 'automatic' || inp.mode === 'moderated') m.mode = inp.mode;
      if (m.mode === 'automatic' && !m.deadline) throw new ApiError(400, 'bad_schedule', 'automatic mode needs a deadline');
      m.version += 1;
      await this.store.commit(id, m);
      await this.store.appendLog(id, { t: now(), type: 'schedule', schedule: m.schedule, deadline: m.deadline, mode: m.mode });
      return { ok: true, deadline: m.deadline, schedule: m.schedule, mode: m.mode };
    });
  }

  async specialPayment(id: string, u: number, amount: number) {
    return this.store.withLock(id, async () => {
      const m = await this.meta(id);
      if (!(Number.isInteger(u) && u >= 1 && u <= m.companies)) throw new ApiError(400, 'bad_input', 'company');
      const g = await this.load(m);
      try { setSpecialPayment(g, u, Number(amount)); } catch (e) { throw new ApiError(400, 'invalid', (e as Error).message); }
      m.version += 1;
      await this.store.commit(id, m, { blob: g.serialize() });
      await this.store.appendLog(id, { t: now(), type: 'payment', company: u, amount: Number(amount), period: m.period });
      return { ok: true };
    });
  }

  /** 'Neue Periode'. expectPeriod guards against a double click computing two periods. */
  async compute(id: string, by: 'master' | 'scheduler', expectPeriod?: number) {
    return this.store.withLock(id, async () => {
      const m = await this.meta(id);
      if (expectPeriod !== undefined && expectPeriod !== m.period) throw new ApiError(409, 'stale_period', `the game is in period ${m.period}`);
      if (by === 'scheduler' && !(m.mode === 'automatic' && m.deadline && Date.parse(m.deadline) <= Date.now())) return null;
      this.computing.add(id);
      try {
        const g = await this.load(m);
        const from = g.period, t0 = Date.now();
        advancePeriod(g);
        const ms = Date.now() - t0;
        const blob = g.serialize();
        const passed = m.deadline;
        m.period = g.period; m.version += 1; m.lastComputed = now(); m.locked = false;
        const submitted = Object.entries(m.teams).map(([u, t]) => ({ company: Number(u), state: t.state }));
        for (const t of Object.values(m.teams)) { t.state = 'none'; t.saves = 0; t.rev += 1; t.lastChange = null; }
        // next deadline: from the schedule, after the deadline just passed and after now; skipped ones are logged
        const after = Math.max(Date.now(), passed ? Date.parse(passed) : 0);
        const skipped = m.schedule.kind === 'list' ? m.schedule.deadlines.filter(d => Date.parse(d) > (passed ? Date.parse(passed) : 0) && Date.parse(d) <= Date.now()) : [];
        if (m.schedule.kind !== 'none') m.deadline = nextDeadline(m.schedule, after);
        else if (passed && Date.parse(passed) <= Date.now()) m.deadline = null;
        await this.store.commit(id, m, { blob, snapshot: { period: m.period, blob } });
        await this.store.appendLog(id, { t: m.lastComputed!, type: 'compute', by, from, to: m.period, ms, deadline: passed, next: m.deadline, submitted, skipped });
        return { ok: true, period: m.period, ms, next: m.deadline };
      } finally { this.computing.delete(id); }
    });
  }

  async log(id: string, limit?: number): Promise<LogEntry[]> { return this.store.readLog(id, limit); }

  // ------------------------------------------------------------------ scheduler (mode Automatisch)
  /** compute every automatic game whose deadline has passed (also catches up after a restart) */
  async tick(): Promise<string[]> {
    const done: string[] = [];
    for (const id of await this.store.list()) {
      const m = await this.store.readMeta(id);
      if (!m || m.mode !== 'automatic' || !m.deadline || Date.parse(m.deadline) > Date.now() || this.computing.has(id)) continue;
      try { const r = await this.compute(id, 'scheduler'); if (r) done.push(id); }
      catch (e) { await this.store.appendLog(id, { t: now(), type: 'error', where: 'scheduler', message: String((e as Error).message) }).catch(() => {}); }
    }
    return done;
  }
}
