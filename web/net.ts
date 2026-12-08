// PLUS-P multiplayer client: API calls to the server (server/SERVER.md, or the PHP store php/PHP.md) and the synchronisation of a team's
// game state. Runs in the browser and in Node (tests). The team works on its team blob with the normal engine
// actions; TeamSync sends the changed decision and personnel files to the server (debounced) and picks up
// new periods.
import * as rt from '../engine/rt/rt.ts';
import { Game, hiring, settings, advancePeriod, packFS, type Image } from '../engine/src/index.ts';
import { writablePaths } from '../server/paths.ts';
import { applySubmission, teamFS, setCompanyName, setSpecialPayment, SubmissionError } from '../server/ownership.ts';
import { nextDeadline, validateSchedule } from '../server/schedule.ts';
import { deriveJoinKey, gzip, gunzip } from './codec.ts';

export class NetError extends Error {
  status: number; code: string;
  constructor(status: number, code: string, msg: string) { super(msg); this.status = status; this.code = code; }
}

export function b64encode(u8: Uint8Array): string {
  let s = '';
  for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode(...u8.subarray(i, i + 0x8000));
  return btoa(s);
}
export function b64decode(s: string): Uint8Array { return Uint8Array.from(atob(s), c => c.charCodeAt(0)); }

export interface CreateGame {
  name?: string; companies: number; size: number; labourMarket: number; cycle: number; rules: number;
  mode: 'moderated' | 'automatic'; schedule?: unknown; deadline?: string | null; lockAtDeadline?: boolean;
}
export interface Created { id: string; masterKey: string; joinKeys: { company: number; key: string }[]; period: number; mode: string; deadline: string | null; }
export interface TeamInfo { company: number; name: string; joinKey: string; state: 'none' | 'draft' | 'submitted'; lastChange: string | null; saves: number; rev: number; specialPayment: number; }
export interface Status {
  id: string; name: string; mode: 'moderated' | 'automatic'; rules: number; companies: number; period: number; version: number;
  locked: boolean; open: boolean; closedReason: string | null; computing: boolean; deadline: string | null; schedule: any;
  lockAtDeadline: boolean; lastComputed: string | null; serverTime: string; names: string[]; role: 'team' | 'master';
  company?: number; team?: { state: string; lastChange: string | null; saves: number; rev: number; rejected?: { period: number; reason: string } | null };
  teams?: TeamInfo[]; log?: any[];
  backend?: 'php'; ready?: boolean;                            // PHP backend only
  mail?: { count: number; last: number; lastIn: number };      // messages the viewer can read (number of the last one, last one from others)
}
/** a message between teams and the game master (from/to 0 = game master) */
export interface MailMsg { n: number; t: string; period: number; from: number; to: number[]; text: string; }

// ------------------------------------------------------------------ backends
/** Node: server/ (computes on the server). PHP: php/ (a store; the game master's browser computes).
 *  style 'query': api.php?r=/games/ID, 'rewrite': /api/games/ID through the .htaccess rewrite. */
export type Backend = { kind: 'node' } | { kind: 'php'; style: 'query' | 'rewrite' };
const backends = new Map<string, Promise<Backend>>();
const cleanBase = (b: string) => b.trim().replace(/\/+$/, '').replace(/\/(index\.html?|api\.php)$/i, '');

/** which backend serves `base`: the build can fix it (window.PLUSP_BACKEND = 'php'), else /api/health tells */
export function detectBackend(base: string): Promise<Backend> {
  base = cleanBase(base);
  const fixed = (globalThis as any).PLUSP_BACKEND;
  if (fixed === 'php') return Promise.resolve({ kind: 'php', style: 'query' });
  if (fixed === 'node') return Promise.resolve({ kind: 'node' });
  let p = backends.get(base);
  if (!p) {
    p = (async (): Promise<Backend> => {
      const probe = async (url: string) => { try { const r = await fetch(url); return r.ok ? await r.json() : null; } catch { return null; } };
      const a = await probe(base + '/api/health');
      if (a && a.ok) return a.backend === 'php' ? { kind: 'php', style: 'rewrite' } : { kind: 'node' };
      const b = await probe(base + '/api.php?r=/health');
      if (b && b.ok && b.backend === 'php') return { kind: 'php', style: 'query' };
      throw new NetError(0, 'no_server', `no PLUS-P server at ${base || 'this address'}`);
    })();
    backends.set(base, p);
    p.catch(() => backends.delete(base));
  }
  return p;
}
function apiUrl(base: string, be: Backend, path: string, query = ''): string {
  if (be.kind === 'php' && be.style === 'query') return `${base}/api.php?r=${encodeURIComponent(path)}${query ? '&' + query.replace(/^\?/, '') : ''}`;
  return `${base}/api${path}${query ? '?' + query.replace(/^\?/, '') : ''}`;
}
const authHeaders = (key: string) => ({ authorization: 'Bearer ' + key, 'x-plusp-key': key });

/** the engine for the PHP backend (creating a game and computing periods happen in the game master's browser) */
let ENGINE: { img: Image; template: () => rt.VFS } | null = null;
export function useEngine(img: Image, template: () => rt.VFS) { ENGINE = { img, template }; }
function engine() { if (!ENGINE) throw new Error('engine not configured (net.useEngine)'); return ENGINE; }

/** server/ownership.ts decodes base64 with Node's Buffer; in the browser a minimal stand-in is installed for the call */
function withBuffer<T>(fn: () => T): T {
  const G = globalThis as any;
  if (typeof G.Buffer !== 'undefined') return fn();
  G.Buffer = { from: (s: string, enc: string) => { if (enc !== 'base64') throw new Error('Buffer shim: base64 only'); return b64decode(s); } };
  try { return fn(); } finally { delete G.Buffer; }
}
const pause = () => new Promise(r => setTimeout(r, 0));

export interface Pending { period: number; rev?: number; files?: { [path: string]: string }; chosen?: number | null; live?: number | null; savedAt?: string | null; }
export interface SubsData { period: number; version: number; subs: { [u: string]: Pending | null }; revs: { [u: string]: number }; names: string[]; payments: number[]; }
export type Progress = (step: 'begin' | 'load' | 'check' | 'compute' | 'pack' | 'upload' | 'commit', i?: number, n?: number) => void;
export interface Computed { ok: boolean; period: number; ms: number; next: string | null; rejected?: { company: number; reason: string }[]; }

/** a team's pending submission put on top of its team blob (PHP backend: the blob is the start of the period) */
export function applyPending(g: Game, u: number, p: Pending | null | undefined) {
  if (!p) return;
  for (const [path, b64] of Object.entries(p.files ?? {})) g.fs.writeFile(g.fs.resolve(path.split('/')), b64decode(b64));
  if (p.chosen && p.chosen !== (g.haupt.get('chosenAlternative', u) as number)) g.chooseAlternative(u, p.chosen);
  if (p.live) {
    const d = g.fs.readFile('_hiring.json');
    let j: any = {};
    try { j = d ? JSON.parse(new TextDecoder().decode(d)) : {}; } catch { j = {}; }
    const live = j.live ?? {};
    if (live[u] !== p.live) { live[u] = p.live; g.fs.writeFile('_hiring.json', new TextEncoder().encode(JSON.stringify({ ...j, live }))); }
  }
}

/** The game master's part of a period computation on the PHP backend: names, special payments and every
 *  team's pending submission are merged into the full game with the server's own validation
 *  (server/ownership.ts applySubmission: a submission that fails is rejected as a whole, with the reason);
 *  then the period is computed. Returns the rejected submissions. */
export function mergeSubmissions(g: Game, d: SubsData): { company: number; reason: string }[] {
  const rejected: { company: number; reason: string }[] = [];
  withBuffer(() => {
    for (let u = 1; u <= g.companies; u++) {
      const name = d.names[u - 1];
      if (name && name !== g.companyName(u)) { try { setCompanyName(g, u, name); } catch { /* checked by PHP already */ } }
      const pay = Number(d.payments[u - 1] ?? 0);
      if (pay) setSpecialPayment(g, u, pay);
    }
    for (let u = 1; u <= g.companies; u++) {
      const s = d.subs[u];
      if (!s || s.period !== g.period) continue;
      try { applySubmission(g, u, { period: s.period, files: s.files ?? {}, chosen: s.chosen ?? undefined, live: s.live ?? undefined }); }
      catch (e) { rejected.push({ company: u, reason: e instanceof SubmissionError ? e.message : String((e as Error).message ?? e) }); }
    }
  });
  return rejected;
}

/** the blobs a computation uploads: the full game and one team view per company (teamFS of server/ownership.ts) */
export function teamBlobs(g: Game): Uint8Array[] {
  const out: Uint8Array[] = [];
  for (let u = 1; u <= g.companies; u++) out.push(packFS(teamFS(g, g, u)));
  return out;
}

/** mode Automatisch on the PHP backend: the dashboard computes when the deadline has passed (server time) */
export function computeDue(st: Status | null): boolean {
  return !!st && st.backend === 'php' && st.role === 'master' && st.mode === 'automatic' && !!st.ready && !st.computing && !!st.deadline
    && Date.parse(st.serverTime) >= Date.parse(st.deadline);
}

/** one key (team or game master) on one game */
export class Api {
  base: string; key: string; id: string;
  constructor(base: string, id: string, key: string) { this.base = cleanBase(base); this.id = id.toUpperCase().trim(); this.key = key.trim(); }
  backend(): Promise<Backend> { return detectBackend(this.base); }

  static async create(base: string, inp: CreateGame, createKey?: string, onProgress?: Progress): Promise<Created> {
    base = cleanBase(base);
    const be = await detectBackend(base);
    if (be.kind === 'php') return Api.createPhp(base, be, inp, createKey, onProgress);
    const r = await fetch(apiUrl(base, be, '/games'), {
      method: 'POST', headers: { 'content-type': 'application/json', ...(createKey ? authHeaders(createKey) : {}) }, body: JSON.stringify(inp),
    });
    return json(r);
  }
  /** PHP: the game is made in this browser, then stored (create, upload the blobs, commit) */
  private static async createPhp(base: string, be: Backend, inp: CreateGame, createKey?: string, onProgress?: Progress): Promise<Created> {
    const E = engine();
    const n = Number(inp.companies), rules = Number(inp.rules ?? 2026);
    // checks before the game is made (PHP repeats them)
    if (!(Number.isInteger(n) && n >= 2 && n <= 20)) throw new NetError(400, 'bad_input', 'companies must be 2..20');
    let deadline = inp.deadline ?? null;
    if (!deadline && inp.schedule) { try { deadline = nextDeadline(validateSchedule(inp.schedule), Date.now()); } catch (e) { throw new NetError(400, 'bad_schedule', (e as Error).message); } }
    onProgress?.('compute'); await pause();
    const g = Game.create(E.template(), E.img, { companies: n, size: Number(inp.size ?? 1), labourMarket: Number(inp.labourMarket ?? 1), cycle: Number(inp.cycle ?? 1), rules: rules as 1997 | 2026, leader: 'Planspielleiter' });
    const r = await fetch(apiUrl(base, be, '/games'), {
      method: 'POST', headers: { 'content-type': 'application/json', ...(createKey ? authHeaders(createKey) : {}) }, body: JSON.stringify({ ...inp, deadline }),
    });
    const c = await json(r);
    const api = new Api(base, c.id, c.masterKey);
    await api.store(g, c.token, onProgress);
    onProgress?.('commit');
    await api.post('commit', { token: c.token, expectPeriod: 0, expectVersion: c.version, period: g.period, deadline: c.deadline, names: Array.from({ length: n }, (_, i) => g.companyName(i + 1)) });
    return { id: c.id, masterKey: c.masterKey, joinKeys: c.joinKeys, period: g.period, mode: c.mode, deadline: c.deadline };
  }

  private async call(method: string, action: string, body?: unknown, query = ''): Promise<Response> {
    const be = await this.backend();
    return fetch(apiUrl(this.base, be, `/games/${this.id}${action ? '/' + action : ''}`, query), {
      method, headers: { ...authHeaders(this.key), ...(body !== undefined ? { 'content-type': 'application/json' } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  }
  private async post(action: string, body: unknown): Promise<any> { return json(await this.call('POST', action, body)); }

  async status(): Promise<Status> {
    const st: Status = await json(await this.call('GET', ''));
    if (st.backend === 'php' && st.role === 'master') for (const t of st.teams ?? []) t.joinKey = deriveJoinKey(this.key, this.id, t.company);
    return st;
  }
  /** the game blob (team: its team view; master: ?company=u, 0 = whole game). PHP: with the pending submission. */
  async state(company?: number): Promise<{ blob: Uint8Array; period: number; rev: number; company: number; pending?: Pending | null }> {
    const r = await this.call('GET', 'state', undefined, company !== undefined ? `company=${company}` : '');
    if (!r.ok) await json(r);
    const out = {
      blob: await gunzip(new Uint8Array(await r.arrayBuffer())), period: Number(r.headers.get('x-plusp-period')),
      rev: Number(r.headers.get('x-plusp-rev')), company: Number(r.headers.get('x-plusp-company')), pending: undefined as Pending | null | undefined,
    };
    if ((await this.backend()).kind === 'php' && out.company > 0) {
      const p = await this.submission(company);
      if (p.period === out.period) { out.pending = p; out.rev = p.rev ?? out.rev; }
    }
    return out;
  }
  /** PHP: the pending submission of the team (master: of company u) */
  async submission(company?: number): Promise<Pending> { return json(await this.call('GET', 'submission', undefined, company !== undefined ? `company=${company}` : '')); }
  async submit(body: unknown): Promise<any> { return json(await this.call('POST', 'submit', body)); }
  async mail(): Promise<MailMsg[]> { return (await json(await this.call('GET', 'mail'))).messages ?? []; }
  async sendMail(to: number[], text: string): Promise<{ ok: boolean; message: MailMsg }> { return json(await this.call('POST', 'mail', { to, text })); }
  async setName(name: string, company?: number): Promise<any> { return json(await this.call('POST', 'name', { name, company })); }
  async lock(locked: boolean): Promise<any> { return json(await this.call('POST', 'lock', { locked })); }
  async schedule(inp: unknown): Promise<any> { return json(await this.call('POST', 'schedule', inp)); }
  async payment(company: number, amount: number): Promise<any> { return json(await this.call('POST', 'payment', { company, amount })); }
  async backup(): Promise<Uint8Array> { const r = await this.call('GET', 'backup'); if (!r.ok) await json(r); return gunzip(new Uint8Array(await r.arrayBuffer())); }

  /** 'Periode rechnen'. Node: on the server. PHP: here, in this browser (see computeHere). */
  async compute(period?: number, onProgress?: Progress, by: 'master' | 'auto' = 'master'): Promise<Computed> {
    if ((await this.backend()).kind === 'php') return this.computeHere(period, onProgress, by);
    return json(await this.call('POST', 'compute', { period }));
  }

  /** PHP backend: close submissions (begin), download the whole game and all pending submissions, validate and
   *  merge them, compute the period with the engine, build every team view, upload, commit with optimistic
   *  locking (the commit fails if another computation or a change happened meanwhile). */
  async computeHere(period?: number, onProgress?: Progress, by: 'master' | 'auto' = 'master'): Promise<Computed> {
    const E = engine();
    const st = await this.status();
    if (st.role !== 'master') throw new NetError(403, 'not_master', 'game master key required');
    if (period !== undefined && st.period !== period) throw new NetError(409, 'stale_period', `the game is in period ${st.period}`);
    const skew = Date.parse(st.serverTime) - Date.now();
    onProgress?.('begin');
    const b = await this.post('begin', {});
    try {
      onProgress?.('load');
      const full = await this.state(0);
      const d: SubsData = await json(await this.call('GET', 'submissions'));
      if (full.period !== b.period || d.period !== b.period || d.version !== b.version) throw new NetError(409, 'conflict', 'the game changed while loading, please try again');
      onProgress?.('check'); await pause();
      const g = Game.load(full.blob, E.img);
      const rejected = mergeSubmissions(g, d);
      onProgress?.('compute'); await pause();
      const t0 = Date.now();
      advancePeriod(g);
      const ms = Date.now() - t0;
      onProgress?.('pack'); await pause();
      await this.store(g, b.token, onProgress);
      // next deadline as the Node server sets it (server/games.ts compute)
      const now = Date.now() + skew, passed = st.deadline;
      let deadline: string | null = passed;
      const sched = st.schedule && st.schedule.kind ? st.schedule : { kind: 'none' };
      if (sched.kind !== 'none') deadline = nextDeadline(sched, Math.max(now, passed ? Date.parse(passed) : 0));
      else if (passed && Date.parse(passed) <= now) deadline = null;
      onProgress?.('commit');
      const names = Array.from({ length: g.companies }, (_, i) => g.companyName(i + 1));
      const r = await this.post('commit', { token: b.token, expectPeriod: b.period, expectVersion: b.version, period: g.period, deadline, names, rejected, used: d.revs, ms, by });
      return { ok: true, period: r.period, ms, next: r.next, rejected };
    } catch (e) {
      try { await this.post('abort', { token: b.token, reason: String((e as Error).message ?? e) }); } catch { /* the token runs out by itself */ }
      throw e;
    }
  }
  /** PHP: upload the whole game and the team views of game g under a computation token */
  private async store(g: Game, token: string, onProgress?: Progress) {
    const blobs = [g.serialize(), ...teamBlobs(g)];
    for (let i = 0; i < blobs.length; i++) {
      onProgress?.('upload', i + 1, blobs.length);
      const q = i === 0 ? `token=${token}&slot=full` : `token=${token}&slot=team&company=${i}`;
      const r = await fetch(apiUrl(this.base, await this.backend(), `/games/${this.id}/upload`, q), {
        method: 'POST', headers: { ...authHeaders(this.key), 'content-type': 'application/octet-stream' }, body: (await gzip(blobs[i])) as BodyInit,
      });
      await json(r);
    }
  }
}

async function json(r: Response): Promise<any> {
  let d: any = null;
  try { d = await r.json(); } catch { /* not JSON */ }
  if (!r.ok) throw new NetError(r.status, d?.error ?? 'http_' + r.status, d?.message ?? `HTTP ${r.status}`);
  return d;
}

// ------------------------------------------------------------------ alternatives at the start of a period
const sameBytes = (a: Uint8Array | null, b: Uint8Array | null) => a === b || (!!a && !!b && a.length === b.length && a.every((x, i) => x === b[i]));

/** Which alternative's personnel state the live files of company u hold, made consistent at the start of a
 *  period. After a period computation all four personnel copies are equal and the front end starts on
 *  alternative 1, but _hiring.json still names the alternative chosen in the previous period; if the team
 *  then edited the live files as alternative 1, the 2026 commit before the next computation would switch
 *  them away (the edits would be lost). The solo front end avoids this in its close handler; a team client
 *  calls this when it loads a state. While all copies are equal it records alternative 1 as live (no file
 *  content changes) and returns 1; otherwise it returns the recorded live alternative (rule set 2026) or
 *  null when unknown (1997, which does not record it). */
export function normaliseLive(g: Game, u: number): number | null {
  const n = g.period, rd = (p: string) => g.fs.readFile(g.fs.resolve(p.split('/')));
  const groups: [string, (k: number) => string][] = [
    [`ARBDAT/PERSDAT/MU${u}_P${n}.DAT`, k => `ARBDAT/PERSDAT/TMP/MU${u}.T${k}`],
    [`ARBDAT/PERSDAT/BEN_U${u}.DAT`, k => `ARBDAT/PERSDAT/TMP/BESCH/BEN_U${u}.T${k}`],
    [`ARBDAT/PERSDAT/BES_U${u}.DAT`, k => `ARBDAT/PERSDAT/TMP/BESCH/BES_U${u}.T${k}`],
  ];
  const allEqual = groups.every(([live, tmp]) => { const l = rd(live); return [1, 2, 3, 4].every(k => sameBytes(l, rd(tmp(k)))); });
  const rules = settings(g.fs).rules ?? 1997;
  if (allEqual) {
    if (rules >= 2026 && hiring.liveAlternative(g, u) !== 1) hiring.switchAlternative(g, u, 1, 1);
    return 1;
  }
  return rules >= 2026 ? hiring.liveAlternative(g, u) : null;
}

// ------------------------------------------------------------------ team synchronisation
export type SyncState = 'saved' | 'dirty' | 'saving' | 'error' | 'closed' | 'conflict' | 'stale';

const same = (a: Uint8Array | undefined, b: Uint8Array | null) => !!a && !!b && a.length === b.length && a.every((x, i) => x === b[i]);

export class TeamSync {
  api: Api; img: Image; u: number; game!: Game; period = 0; rev = 0;
  /** the alternative the front end should edit after loading (null: unknown, keep the remembered one) */
  alt: number | null = 1;
  state: SyncState = 'saved'; message = ''; lastSaved: string | null = null; submitted = false;
  debounceMs = 1500;
  onChange: (() => void) | null = null;
  onNewPeriod: ((from: number, to: number) => void) | null = null;
  private synced = new Map<string, Uint8Array>();
  private syncedChosen = 1; private syncedLive: number | undefined = undefined;
  private timer: any = null; private inflight: Promise<void> | null = null;

  constructor(api: Api, img: Image, u: number) { this.api = api; this.img = img; this.u = u; }

  /** join with a team key: fetch the team state */
  static async join(api: Api, img: Image): Promise<TeamSync> {
    const st = await api.status();
    if (st.role !== 'team' || !st.company) throw new NetError(403, 'not_team', 'this is not a team key');
    const s = new TeamSync(api, img, st.company);
    await s.reload();
    s.submitted = st.team?.state === 'submitted';
    return s;
  }
  /** (re)load the team state from the server; unsent changes are dropped */
  async reload() {
    const r = await this.api.state();
    this.adopt(r.blob, r.period, r.rev, r.pending);
  }
  /** pending: PHP backend, the team's saved changes of this period (put on top of the team blob) */
  adopt(blob: Uint8Array, period: number, rev: number, pending?: Pending | null) {
    this.game = Game.load(blob, this.img); this.period = period; this.rev = rev;
    applyPending(this.game, this.u, pending);
    this.synced.clear();
    for (const p of writablePaths(this.game, this.u)) { const d = this.game.fs.readFile(p); if (d) this.synced.set(p, d); }
    this.syncedChosen = this.chosen(); this.syncedLive = this.liveEntry();
    this.alt = normaliseLive(this.game, this.u);     // may record alternative 1 as live; sent with the first change
    this.state = 'saved'; this.message = ''; this.submitted = false;
    clearTimeout(this.timer); this.timer = null;
  }
  chosen(): number { return this.game.haupt.get('chosenAlternative', this.u) as number; }
  /** this company's entry in _hiring.json (which alternative's personnel state the live files hold), if any */
  liveEntry(): number | undefined {
    const d = this.game.fs.readFile('_hiring.json');
    if (!d) return undefined;
    try { const v = JSON.parse(new TextDecoder().decode(d)).live?.[this.u]; return typeof v === 'number' ? v : undefined; } catch { return undefined; }
  }

  /** what differs from the last state the server acknowledged */
  changes() {
    const files: { [p: string]: string } = {}; const raw = new Map<string, Uint8Array>();
    for (const p of writablePaths(this.game, this.u)) {
      const d = this.game.fs.readFile(p);
      if (d && !same(this.synced.get(p), d)) { files[p] = b64encode(d); raw.set(p, d); }
    }
    const chosen = this.chosen(), live = this.liveEntry();
    return { files, raw, chosen: chosen !== this.syncedChosen ? chosen : undefined, live: live !== undefined && live !== this.syncedLive ? live : undefined };
  }
  dirty() { const c = this.changes(); return c.raw.size > 0 || c.chosen !== undefined || c.live !== undefined; }

  /** call after every local change: saves to the server after a short pause */
  touch() {
    if (this.state === 'conflict' || this.state === 'stale') return;
    this.state = 'dirty'; this.submitted = false; this.onChange?.();
    clearTimeout(this.timer);
    this.timer = setTimeout(() => { void this.flush(); }, this.debounceMs);
  }

  /** send the changes now; final = 'Entscheidungen abgeben' */
  async flush(final = false): Promise<void> {
    clearTimeout(this.timer); this.timer = null;
    if (this.inflight) { await this.inflight; if (!final && !this.dirty()) return; }
    const run = async () => {
      const c = this.changes();
      if (!final && !c.raw.size && c.chosen === undefined && c.live === undefined) { if (this.state === 'dirty') this.state = 'saved'; this.onChange?.(); return; }
      this.state = 'saving'; this.onChange?.();
      try {
        const r = await this.api.submit({ period: this.period, rev: this.rev, files: c.files, chosen: c.chosen, live: c.live, final: final || undefined });
        for (const [p, d] of c.raw) this.synced.set(p, d);
        if (c.chosen !== undefined) this.syncedChosen = c.chosen;
        if (c.live !== undefined) this.syncedLive = c.live;
        this.rev = r.rev; this.lastSaved = r.savedAt; this.submitted = r.state === 'submitted';
        this.state = this.dirty() ? 'dirty' : 'saved'; this.message = '';
      } catch (e) {
        const err = e as NetError;
        this.message = err.message;
        if (err.code === 'stale_period') this.state = 'stale';
        else if (err.code === 'conflict') this.state = 'conflict';
        else if (err.code?.startsWith('closed_')) this.state = 'closed';
        else this.state = 'error';
      }
      this.onChange?.();
      if (this.state === 'dirty') this.timer = setTimeout(() => { void this.flush(); }, this.debounceMs);
    };
    this.inflight = run();
    try { await this.inflight; } finally { this.inflight = null; }
  }

  /** poll the server; loads a new period when it has been computed. Returns the status. */
  async poll(): Promise<Status> {
    const st = await this.api.status();
    if (st.period !== this.period) {
      const from = this.period;
      await this.reload();
      this.onNewPeriod?.(from, this.period);
    } else if (st.team) this.submitted = st.team.state === 'submitted' && this.state === 'saved';
    return st;
  }
}
