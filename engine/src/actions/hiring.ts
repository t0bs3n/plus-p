// Personnel procurement of the player program (SP2.EXE): request list ('Personalbeschaffung',
// P_BESCH_ANFORD with the profile P_BESCH_ANFORDMA and the autopilot P_B_AUTOFKT), applicant selection
// (P_BESCH_AUSWAHL) and the per-alternative copies of the personnel files (P3_35ca).
//
// Specification: spec/personal_1.md sections 1, 7, 8; SPIELER.md 2.4.13, 2.4.14, 2.4.16 and 5 (no. 19 to 23).
// Reference port: port/sp2ref/personal1.py (verified against the original in the emulator).
//
// Every action is one dialog session of the original: open the dialog, do the action, close it with OK.
// Rule set 1997 reproduces the files of the original byte for byte, including the bytes a request record
// inherits from the record buffer of the dialog. Rule set 2026 applies the corrections decided in
// ENTSCHEIDUNGEN.md (see the RULES2026 comments).
import * as rt from '../../rt/rt.ts';
import { Game, settings, field, ValidationError } from '../game.ts';

export type Rules = 1997 | 2026;
/** recruiting channel: 0 personnel consultant, 1 advertisement, 2 labour office (BfA) */
export type Channel = 0 | 1 | 2;

export const QUALIFICATION_CODES = ['a0', 'a1', 'a2', 'a3', 'a4', 'b0', 'b1', 'b2', 'b3', 'b4', 'b5'];
export const CHANNEL_NAMES = ['consultant', 'advertisement', 'labourOffice'];

/** RULES2026 #19: valid request profile (wage: tariff of the level up to these caps) */
export const REQUEST_LIMITS_2026 = {
  count: [1, 99], age: [16, 64], performanceLevel: [50, 150], hourlyWageMax: 200, salaryMax: 900000,   // one salary limit for the whole game (staff.ts SALARY_MAX_2026)
} as const;

// ------------------------------------------------------------------ records
const REC = 95;
const off = (rec: string, id: string) => field(rec, id).off;
// one 95-byte layout for staff, requests and applicants (port/ref/personal_a_NOTES.md)
const F = {
  pnr: off('personnel', 'personnelNumber'), age: off('personnel', 'age'), nameLen: off('request', 'nameLength'),
  q: off('personnel', 'qualification'), wage: off('personnel', 'wage'), pos: off('personnel', 'position'),
  lg: off('personnel', 'performanceLevel'), flag: off('applicant', 'hireFlag'), ka: off('personnel', 'shortTimeFlag'),
  entry: off('personnel', 'entryPeriod'), chan: off('request', 'channel'), count: off('request', 'count'),
};
const MA = {
  consultant: off('mapar', 'recruitCostConsultant'), advert: off('mapar', 'recruitCostAdvert'),
  bfa: off('mapar', 'recruitCostLabourOffice'), tariff: off('mapar', 'tariffWage'),
};
const POS_NEW = 8;            // position 'neu' (not deployed)
const FLAG_HIRE = 0, FLAG_NO = 1;
const FLAG_HIRED = 2;         // RULES2026 #22: hired in this alternative (record kept, the period computation skips it)

const view = (b: Uint8Array) => new rt.View(b);
const getW = (b: Uint8Array, o: number): number => view(b).get('w', o);
const setW = (b: Uint8Array, o: number, v: number) => view(b).set('w', o, v);
const getR = (b: Uint8Array, o: number): rt.R => view(b).get('r', o);
const setR = (b: Uint8Array, o: number, v: rt.R | number) => view(b).set('r', o, rt.q(v));
const sbyte = (v: number) => (v > 127 ? v - 256 : v);
const latin1 = (b: Uint8Array) => rt.decode(b, 'latin-1');
const cp437 = (b: Uint8Array) => rt.decode(b, 'cp437');

function int16(v: number, what: string): number {
  // the original assigns Val results with range checking (seg22:039d): outside int16 -> runtime error 201
  if (!(Number.isInteger(v) && v >= -32768 && v <= 32767)) throw new rt.RunError(201, what);
  return v;
}
function ovf16(v: number): number { return rt.ovf16(v); }

// ------------------------------------------------------------------ files
/** the personnel files of company u in the current period (paths as the original spells them) */
class PersonnelFiles {
  fs: rt.VFS; u: number; period: number;
  constructor(game: Game, u: number) {
    if (!(Number.isInteger(u) && u >= 1 && u <= game.companies)) throw new ValidationError(`company 1..${game.companies}`);
    this.fs = game.fs; this.u = u; this.period = game.period;
  }
  /** DOS path below the data directory -> VFS path (existing components resolved case-insensitively) */
  path(dos: string): string { return this.fs.resolve(['arbdat', ...dos.split('\\')]); }
  get mu() { return `PERSDAT\\MU${this.u}_P${this.period}.DAT`; }
  get ben() { return `PERSDAT\\BEN_U${this.u}.DAT`; }
  get bes() { return `PERSDAT\\BES_U${this.u}.DAT`; }
  tmpMu(k: number) { return `PERSDAT\\TMP\\MU${this.u}.T${k}`; }
  tmpBes(k: number) { return `PERSDAT\\TMP\\BESCH\\BES_U${this.u}.T${k}`; }
  tmpBen(k: number) { return `PERSDAT\\TMP\\BESCH\\BEN_U${this.u}.T${k}`; }

  exists(dos: string) { return this.fs.isfile(this.path(dos)); }
  /** all 95-byte records of a file (a partial record at the end is ignored, like Eof/Read of a typed file); null if missing */
  read(dos: string): Uint8Array[] | null {
    const d = this.fs.readFile(this.path(dos));
    if (!d) return null;
    const out: Uint8Array[] = [];
    for (let k = 0; (k + 1) * REC <= d.length; k++) out.push(d.slice(k * REC, (k + 1) * REC));
    return out;
  }
  /** Rewrite + records; the file keeps an existing name, a new one gets the spelling given. A missing
   *  directory makes the original's Rewrite fail: nothing is written then. */
  write(dos: string, recs: Uint8Array[]): boolean {
    const p = this.path(dos);
    if (!this.fs.isfile(p) && !this.fs.isdir(this.fs.parent(p))) return false;
    this.fs.writeFile(p, rt.concatB(...recs));
    return true;
  }
  /** Reset, and Rewrite when the file does not exist (dialog constructors) */
  ensure(dos: string) { if (!this.exists(dos)) this.write(dos, []); }
  erase(dos: string) { this.fs.remove(this.path(dos)); }

  /** MA_P<n>.DAT (labour-market and cost tables); null if it cannot be read */
  maP(periodText = String(this.period)): Uint8Array | null {
    const d = this.fs.readFile(this.path(`PERSDAT\\MA_P${periodText}.DAT`));
    return d && d.length >= 840 ? d.slice(0, 840) : null;
  }
}

/** settings of this module per game (rule set 2026 only): which alternative's personnel state is in the live files */
const STATE_FILE = '_hiring.json';
function liveAlternatives(fs: rt.VFS): Record<string, number> {
  const d = fs.readFile(STATE_FILE);
  return d ? JSON.parse(new TextDecoder().decode(d)).live ?? {} : {};
}
/** the alternative whose personnel state the live files hold (1 after a period computation: all copies are equal) */
export function liveAlternative(game: Game, u: number): number { return liveAlternatives(game.fs)[u] ?? 1; }
function setLiveAlternative(fs: rt.VFS, u: number, k: number) {
  const live = liveAlternatives(fs); live[u] = k;
  fs.writeFile(STATE_FILE, new TextEncoder().encode(JSON.stringify({ live })));
}

export function rulesOf(game: Game, override?: Rules): Rules {
  const r = override ?? settings(game.fs).rules ?? 1997;
  if (r !== 1997 && r !== 2026) throw new ValidationError('rules must be 1997 or 2026');
  return r;
}

// ------------------------------------------------------------------ random numbers
/** System.Random of SP2 (Borland LCG on RandSeed, DS:31a2). The seed is part of the caller's state. */
export class Random {
  seed: number;
  constructor(seed = Math.floor(Math.random() * 2 ** 32)) { this.seed = seed >>> 0; }
  next(n: number): number {
    this.seed = (Math.imul(this.seed, 0x08088405) + 1) >>> 0;
    return Math.floor((this.seed * (n & 0xffff)) / 2 ** 32);
  }
  /** P11_16e8: integer in lo+1 .. hi-1 (repeat Random(hi) until > lo) */
  intAbove(lo: number, hi: number): number { for (;;) { const x = this.next(hi); if (x > lo) return x; } }
  /** P11_1670: the same as a Real */
  realAbove(lo: number, hi: number): rt.R { return rt.q(this.intAbove(lo, hi)); }
}

// ------------------------------------------------------------------ cost and defaults
function tariff(ma: Uint8Array, q: number): rt.R { return getR(ma, MA.tariff + q * 6); }

/** P11_32f5: recruiting cost per person for qualification q and channel ch; -1 if MA_P cannot be read */
function costPerPerson(pf: PersonnelFiles, q: number, ch: number): rt.R {
  const ma = pf.maP();
  if (!ma) return rt.q(-1);
  const table = ch === 0 ? MA.consultant : ch === 1 ? MA.advert : MA.bfa;
  return getR(ma, table + sbyte(q & 0xff) * 6);
}

export interface RequestCost { perPerson: number; cost: number; text: string }
/** cost display of the request profile (P11_3456): cost per person of the channel and level * count.
 *  Exactly this amount is booked by the period computation, also when no applicant is found (no. 21). */
export function requestCost(game: Game, u: number, q: number, channel: number, count: number): RequestCost {
  const pf = new PersonnelFiles(game, u);
  const per = costPerPerson(pf, q, channel);
  const cost = rt.rmul(per, count);
  return { perPerson: per.v, cost: cost.v, text: latin1(rt.StrR(cost, 12, 2)).replace(/^ +/, '') };
}

/** P11_3128: profile defaults of a qualification (age by level, wage = tariff, LG 100, channel, count 1) */
const DEFAULT_AGE = [20, 30, 40, 50, 58, 20, 30, 30, 40, 50, 58];
const DEFAULT_CHANNEL: Channel[] = [2, 2, 2, 1, 0, 2, 2, 1, 1, 1, 0];
/** applies the defaults of qualification q to a request buffer; false if MA_P cannot be read (only q is set) */
function applyDefaults(pf: PersonnelFiles, buf: Uint8Array, q: number): boolean {
  buf[F.q] = q & 0xff;
  const ma = pf.maP(String(pf.period).slice(0, 2));   // the original truncates the period to 2 digits here
  if (!ma) return false;
  if (q >= 0 && q <= 10) {
    setW(buf, F.age, DEFAULT_AGE[q]);
    setR(buf, F.wage, tariff(ma, q));
    setR(buf, F.lg, 100);
    buf[F.chan] = DEFAULT_CHANNEL[q];
  }
  setW(buf, F.count, 1);
  return true;
}

export interface RequestProfile {
  qualification: number; performanceLevel: number; wage: number; age: number; count: number; channel: number;
}
/** defaults shown when the qualification of a request is chosen */
export function requestDefaults(game: Game, u: number, q: number): RequestProfile {
  const pf = new PersonnelFiles(game, u);
  const buf = new Uint8Array(REC);
  if (!applyDefaults(pf, buf, q)) throw new Error('MA_P file missing');
  return profileOf(buf);
}

function profileOf(r: Uint8Array): RequestProfile {
  return { qualification: sbyte(r[F.q]), performanceLevel: getR(r, F.lg).v, wage: getR(r, F.wage).v,
    age: getW(r, F.age), count: getW(r, F.count), channel: r[F.chan] };
}

// ------------------------------------------------------------------ request list
export interface RequestLine extends RequestProfile { index: number; qcode: string; cost: RequestCost }

/** the requests of the alternative being edited (BEN_U<u>.DAT), in file order, with their cost */
export function listRequests(game: Game, u: number): RequestLine[] {
  const pf = new PersonnelFiles(game, u);
  return (pf.read(pf.ben) ?? []).map((r, index) => {
    const p = profileOf(r);
    return { index, ...p, qcode: QUALIFICATION_CODES[p.qualification] ?? '?', cost: requestCost(game, u, p.qualification, p.channel, p.count) };
  });
}

/** the request dialog's working state: the list (pbhelp<u>.tmp) and the record buffer G_4ae6 */
class RequestSession {
  pf: PersonnelFiles; rules: Rules; recs: Uint8Array[]; buf: Uint8Array;
  constructor(game: Game, u: number, rules: Rules) {
    this.pf = new PersonnelFiles(game, u); this.rules = rules;
    // P11_273f / P11_28a4: BEN_U is created if missing ('ben_u<u>.dat') and copied into the working list
    if (!this.pf.exists(this.pf.ben)) this.pf.write('PERSDat\\ben_u' + u + '.dat', []);
    this.recs = this.pf.read(this.pf.ben)!;
    // P11_2d22 (list filling) reads every record into the buffer: the buffer holds the last one.
    // At program start the buffer is zero; this model starts every session from a fresh buffer.
    this.buf = this.recs.length ? this.recs[this.recs.length - 1].slice() : new Uint8Array(REC);
  }
  /** OK (P11_2fa6): BEN_U := the records with count <> 0, name length byte cleared; working file erased */
  commit() {
    const out: Uint8Array[] = [];
    for (const r of this.recs) {
      const rec = r.slice(); rec[F.nameLen] = 0;
      if (getW(rec, F.count) !== 0) out.push(rec);
    }
    this.pf.write(this.pf.ben, out);
    const help = `PERSDAT\\pbhelp${this.pf.u}.tmp`;
    if (this.pf.exists(help)) this.pf.erase(help);
  }
  /** P11_243a: exchange sort ascending by qualification, wage, channel */
  sort() {
    const less = (a: Uint8Array, b: Uint8Array) => {      // P11_22b3
      if (a[F.q] !== b[F.q]) return a[F.q] < b[F.q];
      const wa = getR(a, F.wage).v, wb = getR(b, F.wage).v;
      if (wa !== wb) return wa < wb;
      return a[F.chan] < b[F.chan];
    };
    const r = this.recs;
    for (let i = 0; i + 1 < r.length; i++) {
      let a = r[i];
      for (let j = i; j < r.length; j++) {
        const b = r[j];
        if (less(b, a)) { r[j] = a; r[i] = b; a = b; }
      }
    }
  }
  /** P11_2589: first record equal in qualification, wage and channel */
  find(rec: Uint8Array): number {
    return this.recs.findIndex(r => r[F.q] === rec[F.q] && getR(r, F.wage).v === getR(rec, F.wage).v && r[F.chan] === rec[F.chan]);
  }
  checkIndex(i: number) {
    if (!(Number.isInteger(i) && i >= 0 && i < this.recs.length)) throw new RangeError(`request index ${i} outside 0..${this.recs.length - 1}`);
  }
}

/** input of the request profile. Numbers are taken as they are; strings are the text typed into the
 *  edit field (1997: parsed with Val like the original, also invalid text). Omitted fields keep the
 *  value shown in the dialog. */
export interface RequestInput {
  qualification?: number; performanceLevel?: number | string; wage?: number | string;
  age?: number | string; count?: number | string; channel?: Channel;
}

/** the profile dialog of the original (P11_352a): combo change (P11_3746) and OK (P11_3bef) */
function profile1997(pf: PersonnelFiles, buf: Uint8Array, inp: RequestInput) {
  // a new selection in the qualification combo resets all fields to the defaults of that level
  if (inp.qualification !== undefined && inp.qualification !== sbyte(buf[F.q])) applyDefaults(pf, buf, inp.qualification);
  // OK: combo index -> q (range-checked 0..10), radio buttons -> channel, edits via Val
  const q = inp.qualification ?? (sbyte(buf[F.q]) >= 0 && sbyte(buf[F.q]) <= 10 ? sbyte(buf[F.q]) : -1);
  if (!(q >= 0 && q <= 10)) throw new rt.RunError(201, 'qualification');
  const shownChannel = buf[F.chan] === 2 ? 2 : buf[F.chan] === 1 ? 1 : 0;
  // edit texts: what the player typed (cut to the edit's length limit) or what SetupWindow showed;
  // GetDlgItemText reads at most 9 characters
  const text = (v: number | string | undefined, limit: number, shown: Uint8Array) =>
    (typeof v === 'string' ? rt.encode(v.slice(0, limit), 'cp437') : shown).subarray(0, 9);
  const real = (v: number | string | undefined, limit: number, shown: Uint8Array) =>
    typeof v === 'number' ? rt.q(v) : rt.ValR(text(v, limit, shown))[0];
  const int = (v: number | string | undefined, limit: number, shown: Uint8Array, what: string) =>
    int16(typeof v === 'number' ? v : rt.ValL(text(v, limit, shown))[0], what);
  const lg = real(inp.performanceLevel, 3, rt.StrR(getR(buf, F.lg), 3, 0));
  const wage = real(inp.wage, 9, rt.StrR(getR(buf, F.wage), 8, 2));
  const age = int(inp.age, 2, rt.StrL(getW(buf, F.age), 3), 'age');
  const count = int(inp.count, 2, rt.StrL(getW(buf, F.count), 3), 'count');
  buf[F.q] = q;
  buf[F.chan] = inp.channel ?? shownChannel;
  setR(buf, F.lg, lg); setR(buf, F.wage, wage); setW(buf, F.age, age); setW(buf, F.count, count);
}

/** RULES2026 #19: the same dialog with range checks; invalid input is rejected, nothing is stored */
function profile2026(pf: PersonnelFiles, buf: Uint8Array, inp: RequestInput) {
  const L = REQUEST_LIMITS_2026;
  const num = (v: number | string | undefined, what: string, cur: number): number => {
    if (v === undefined) return cur;
    const n = typeof v === 'number' ? v : Number(String(v).trim().replace(',', '.'));
    if (!Number.isFinite(n)) throw new ValidationError(`${what}: not a number`);
    return n;
  };
  const range = (v: number, [lo, hi]: readonly [number, number], what: string, integer = true) => {
    if ((integer && !Number.isInteger(v)) || !(v >= lo && v <= hi)) throw new ValidationError(`${what}: ${v} outside ${lo}..${hi}`);
    return v;
  };
  const rec = buf.slice();
  if (inp.qualification !== undefined && inp.qualification !== sbyte(rec[F.q])) {
    range(inp.qualification, [0, 10], 'qualification');
    if (!applyDefaults(pf, rec, inp.qualification)) throw new Error('MA_P file missing');
  }
  const q = range(sbyte(rec[F.q]), [0, 10], 'qualification');
  const ma = pf.maP();
  if (!ma) throw new Error('MA_P file missing');
  const t = tariff(ma, q).v, wmax = q <= 4 ? L.hourlyWageMax : L.salaryMax;
  const count = range(num(inp.count, 'count', getW(rec, F.count)), L.count, 'count');
  const age = range(num(inp.age, 'age', getW(rec, F.age)), L.age, 'age');
  const lg = range(num(inp.performanceLevel, 'performance level', getR(rec, F.lg).v), L.performanceLevel, 'performance level', false);
  const wage = range(num(inp.wage, 'wage', getR(rec, F.wage).v), [t, wmax], 'wage', false);
  const ch = range(inp.channel ?? rec[F.chan], [0, 2], 'channel');
  setW(rec, F.count, count); setW(rec, F.age, age); setR(rec, F.lg, lg); setR(rec, F.wage, wage); rec[F.chan] = ch;
  buf.set(rec);
}

/** 'Einfg': a new request from the profile dialog; returns its position in the sorted list */
export function addRequest(game: Game, u: number, inp: RequestInput = {}, opts: { rules?: Rules } = {}): number {
  const s = new RequestSession(game, u, rulesOf(game, opts.rules));
  if (s.rules === 1997) {
    // P11_23ec: a0, age 20, wage 10.00, LG 100, BfA, count 1 - on top of the buffer's leftovers
    const b = s.buf;
    b[F.q] = 0; setW(b, F.age, 20); setR(b, F.wage, 10); setR(b, F.lg, 100); b[F.chan] = 2; setW(b, F.count, 1);
    profile1997(s.pf, b, inp);
  } else {
    // RULES2026: a clean record with the profile defaults of the chosen level
    s.buf = new Uint8Array(REC);
    if (!applyDefaults(s.pf, s.buf, inp.qualification ?? 0)) throw new Error('MA_P file missing');
    profile2026(s.pf, s.buf, { ...inp, qualification: undefined });
  }
  s.recs.push(s.buf.slice());     // P11_2647: appended at the end, then the list is sorted
  s.sort();
  const pos = s.find(s.buf);
  s.commit();
  return pos;
}

/** double click: edit request i in the profile dialog; 1997 writes it back in place (no re-sort,
 *  returns i), 2026 re-sorts (RULES2026 #20) and returns the new position */
export function editRequest(game: Game, u: number, index: number, inp: RequestInput, opts: { rules?: Rules } = {}): number {
  const s = new RequestSession(game, u, rulesOf(game, opts.rules));
  s.checkIndex(index);
  s.buf = s.recs[index].slice();
  if (s.rules === 1997) profile1997(s.pf, s.buf, inp);
  else profile2026(s.pf, s.buf, inp);
  s.recs[index] = s.buf.slice();
  let pos = index;
  if (s.rules === 2026) { s.sort(); pos = s.find(s.buf); }
  s.commit();
  return pos;
}

/** 'Entf' (P11_206d): count of request i := 0, then all count-0 requests are dropped */
export function deleteRequest(game: Game, u: number, index: number, opts: { rules?: Rules } = {}) {
  const s = new RequestSession(game, u, rulesOf(game, opts.rules));
  s.checkIndex(index);
  setW(s.recs[index], F.count, 0);
  s.recs = s.recs.filter(r => getW(r, F.count) !== 0);
  s.commit();
}

/** 'alle loeschen' (after the question 'Wollen sie alle Anforderungen löschen ?' answered Yes) */
export function clearRequests(game: Game, u: number, opts: { rules?: Rules } = {}) {
  const s = new RequestSession(game, u, rulesOf(game, opts.rules));
  s.recs = [];
  s.commit();
}

/** autopilot table (dialog field, qualification, channel) of P11_1c6a */
const AUTO_TABLE_1997: [number, Channel][] = [[0, 2], [1, 2], [2, 2], [3, 1], [4, 1], [5, 2], [6, 2], [7, 1], [8, 1], [9, 0], [10, 0]];
/** random wage and age bands of P11_1740 for a level nobody holds: [[wage lo, hi], [age lo, hi]] */
const AUTO_BANDS: [number, number][][] = [
  [[10, 15], [16, 22]], [[12, 20], [18, 22]], [[17, 28], [20, 30]], [[20, 35], [25, 40]], [[30, 50], [30, 50]],
  [[2000, 3500], [16, 22]], [[4000, 6000], [18, 25]], [[6000, 9000], [22, 35]], [[7500, 10000], [26, 40]],
  [[10000, 15000], [35, 55]], [[15000, 25000], [45, 65]],
];

/** P11_1740: average wage and age of the current staff with qualification q, else random from the bands */
function staffAverage(pf: PersonnelFiles, q: number, rnd: Random): { wage: rt.R; age: number } {
  if (!pf.exists(pf.mu)) pf.write(`PERSDat\\mu${pf.u}_p${pf.period}.dat`, []);   // Reset failed -> Rewrite
  let sum = rt.q(0), ages = 0, n = 0;
  for (const r of pf.read(pf.mu)!) {
    if (r[F.q] !== q) continue;
    sum = rt.radd(sum, getR(r, F.wage)); ages = ovf16(ages + getW(r, F.age)); n = ovf16(n + 1);
  }
  if (n > 0) return { wage: rt.rdiv(sum, n), age: rt.idiv(ages, n) };
  const [[wl, wh], [al, ah]] = AUTO_BANDS[q];
  const wage = rnd.realAbove(wl, wh);
  return { wage, age: rnd.intAbove(al, ah) };
}

/** 'Autofunktion' (P11_1c6a): the list is replaced by one request per level with a count > 0:
 *  LG random 81..149, wage and age = staff average of the level or random.
 *  counts: 11 numbers a0..a4, b0..b5, or null for Cancel (1997: Cancel empties the list).
 *  rnd: SP2's random generator (its seed is the caller's state). Returns the new list. */
export function autoRequests(game: Game, u: number, counts: number[] | null, opts: { rules?: Rules; random?: Random } = {}): RequestLine[] {
  const s = new RequestSession(game, u, rulesOf(game, opts.rules));
  const rnd = opts.random ?? new Random();
  if (counts && counts.length !== 11) throw new ValidationError('11 counts (a0..a4, b0..b5) expected');
  if (s.rules === 2026) {
    if (counts === null) return listRequests(game, u);              // RULES2026 #20: Cancel changes nothing
    for (const c of counts) if (!(Number.isInteger(c) && c >= 0 && c <= REQUEST_LIMITS_2026.count[1])) throw new ValidationError(`count ${c} outside 0..99`);
  } else if (counts) counts.forEach(c => int16(c, 'count'));
  s.recs = [];
  const ma = s.rules === 2026 ? s.pf.maP() : null;
  if (s.rules === 2026 && !ma) throw new Error('MA_P file missing');
  for (let q = 0; q <= 10; q++) {
    const n = counts ? counts[q] : 0;
    if (!(n > 0)) continue;
    // P11_1b8c: written from the buffer, so the other bytes are those of the previous record (1997)
    const b = s.rules === 2026 ? new Uint8Array(REC) : s.buf;
    setW(b, F.count, n);
    b[F.q] = q;
    b[F.chan] = s.rules === 2026 ? DEFAULT_CHANNEL[q] : AUTO_TABLE_1997[q][1];   // RULES2026 #20: one channel table
    setR(b, F.lg, rnd.realAbove(80, 150));
    const avg = staffAverage(s.pf, q, rnd);
    let age = avg.age, wage = avg.wage;
    if (s.rules === 2026) {     // RULES2026 #19: the generated request must pass the profile's checks
      const [alo, ahi] = REQUEST_LIMITS_2026.age;
      age = Math.min(Math.max(age, alo), ahi);
      const t = tariff(ma!, q);
      if (wage.v < t.v) wage = t;
    }
    setW(b, F.age, age); setR(b, F.wage, wage);
    s.recs.push(b.slice());
  }
  s.commit();
  return listRequests(game, u);
}

// ------------------------------------------------------------------ applicant selection
export type BlockReason = 'shortTimeWork' | 'hiredInOtherAlternative' | 'hired';
export interface ApplicantLine {
  index: number; name: string; qualification: number; qcode: string; performanceLevel: number; wage: number; age: number;
  /** marked 'einstellen ja' */
  hire: boolean;
  /** 2026: already hired in this alternative */
  hired: boolean;
  /** why the hire mark cannot be set */
  blocked: BlockReason | null;
}

/** P12_0538: qualifications a0..a4 that cannot be hired because someone of that level is on short-time work */
function blockedQualifications(pf: PersonnelFiles): boolean[] {
  const bl = new Array(11).fill(false);
  for (const r of pf.read(pf.mu) ?? []) if (r[F.q] <= 4 && r[F.ka] !== 0) bl[r[F.q]] = true;
  return bl;
}

/** identity of an offer across the alternatives' copies (everything but the number and the hire flag) */
function sameOffer(a: Uint8Array, b: Uint8Array): boolean {
  for (let i = 0; i < REC; i++) if (i !== F.pnr && i !== F.pnr + 1 && i !== F.flag && a[i] !== b[i]) return false;
  return true;
}

/** RULES2026 #22: offers hired in another alternative (by position; the 2026 files keep all offers) */
function hiredElsewhere(game: Game, pf: PersonnelFiles, offers: Uint8Array[]): boolean[] {
  const live = liveAlternative(game, pf.u);
  const out = offers.map(() => false);
  for (let k = 1; k <= 4; k++) {
    if (k === live) continue;
    const other = pf.read(pf.tmpBes(k)) ?? [];
    offers.forEach((r, i) => { if (other[i] && other[i][F.flag] === FLAG_HIRED && sameOffer(other[i], r)) out[i] = true; });
  }
  return out;
}

function blockReason(r: Uint8Array, i: number, bl: boolean[], elsewhere: boolean[] | null): BlockReason | null {
  if (elsewhere && r[F.flag] === FLAG_HIRED) return 'hired';
  if (r[F.q] <= 10 && bl[r[F.q]]) return 'shortTimeWork';
  if (elsewhere && elsewhere[i]) return 'hiredInOtherAlternative';
  return null;
}

/** the offers of the last period computation (BES_U<u>.DAT) with their marks */
export function listApplicants(game: Game, u: number, opts: { rules?: Rules } = {}): { applicants: ApplicantLine[]; blockedQualifications: number[] } {
  const rules = rulesOf(game, opts.rules);
  const pf = new PersonnelFiles(game, u);
  const offers = pf.read(pf.bes) ?? [];
  const bl = blockedQualifications(pf);
  const elsewhere = rules === 2026 ? hiredElsewhere(game, pf, offers) : null;
  return {
    blockedQualifications: bl.flatMap((b, q) => (b ? [q] : [])),
    applicants: offers.map((r, index) => ({
      index, name: cp437(view(r).get('s', 4)), qualification: sbyte(r[F.q]), qcode: QUALIFICATION_CODES[r[F.q]] ?? '?',
      performanceLevel: getR(r, F.lg).v, wage: getR(r, F.wage).v, age: getW(r, F.age),
      hire: r[F.flag] === FLAG_HIRE, hired: r[F.flag] === FLAG_HIRED && rules === 2026, blocked: blockReason(r, index, bl, elsewhere),
    })),
  };
}

/** the applicant dialog's constructor: BES_U is created if missing ('bes_u<u>.dat') */
function openApplicants(game: Game, u: number, rules: Rules) {
  const pf = new PersonnelFiles(game, u);
  if (!pf.exists(pf.bes)) pf.write('PERSDat\\bes_u' + u + '.dat', []);
  const offers = pf.read(pf.bes)!;
  return { pf, offers, bl: blockedQualifications(pf), elsewhere: rules === 2026 ? hiredElsewhere(game, pf, offers) : null };
}

/** double click on applicant i (P12_0c6e): sets the mark 'einstellen ja' (hire = true) or 'nein'.
 *  Refused for a blocked level (warning P_BESCH_WARNUNG). Written to BES_U at once. */
export function markApplicant(game: Game, u: number, index: number, hire: boolean, opts: { rules?: Rules } = {}): { changed: boolean; refused: BlockReason | null } {
  const rules = rulesOf(game, opts.rules);
  const { pf, offers, bl, elsewhere } = openApplicants(game, u, rules);
  if (offers.length === 0) return { changed: false, refused: null };
  if (!(Number.isInteger(index) && index >= 0 && index < offers.length)) throw new RangeError(`applicant index ${index} outside 0..${offers.length - 1}`);
  const r = offers[index];
  if (r[F.flag] === FLAG_HIRE === hire) return { changed: false, refused: null };
  const why = blockReason(r, index, bl, elsewhere);
  // 1997: a blocked level cannot be toggled at all; 2026: removing a mark is always possible
  if (why && (rules === 1997 || hire)) return { changed: false, refused: why };
  r[F.flag] = r[F.flag] === FLAG_HIRE ? FLAG_NO : FLAG_HIRE;
  pf.write(pf.bes, offers);
  return { changed: true, refused: null };
}

/** 'alle einstellen' (hire = true, P12_040f: blocked levels are skipped with one warning) or
 *  'keine(n) einstellen' (hire = false, P12_035b) */
export function markAllApplicants(game: Game, u: number, hire: boolean, opts: { rules?: Rules } = {}): { changed: number; refused: boolean } {
  const rules = rulesOf(game, opts.rules);
  const { pf, offers, bl, elsewhere } = openApplicants(game, u, rules);
  let changed = 0, refused = false;
  offers.forEach((r, i) => {
    if (hire) {
      const why = blockReason(r, i, bl, elsewhere);
      if (why) { if (why !== 'hired') refused = true; return; }
      if (r[F.flag] !== FLAG_HIRE) { r[F.flag] = FLAG_HIRE; changed++; }
    } else if (r[F.flag] === FLAG_HIRE) { r[F.flag] = FLAG_NO; changed++; }
  });
  if (changed) pf.write(pf.bes, offers);
  return { changed, refused };
}

/** OK of the applicant dialog, question 'Speichern ?' answered Yes (P12_1101): the marked applicants get
 *  the next personnel numbers and are appended to the staff file with position 'neu' and entry period
 *  = current period. 1997: they are removed from BES_U, the others stay (and are lost for the labour pool,
 *  SPIELER.md 5 no. 22). 2026: the offers stay in BES_U, the hired ones flagged 'hired'. */
export function hireMarked(game: Game, u: number, opts: { rules?: Rules } = {}): { index: number; personnelNumber: number }[] {
  const rules = rulesOf(game, opts.rules);
  const { pf, offers, bl, elsewhere } = openApplicants(game, u, rules);
  if (offers.length === 0) return [];                  // 'Keine Angebote vorhanden!': OK just closes
  if (!pf.exists(pf.mu)) pf.write(`persdat\\mu${u}_p${pf.period}.dat`, []);
  const staff = pf.read(pf.mu)!;
  let max = 0;
  for (const r of staff) max = Math.max(max, getW(r, F.pnr));
  const hired: { index: number; personnelNumber: number }[] = [];
  const newStaff: Uint8Array[] = [];
  if (rules === 1997) {
    // P12_0f5a: only offers with number 0 take part (and stay)
    const keep = offers.map((r, i) => ({ r, i })).filter(x => getW(x.r, F.pnr) === 0);
    for (const { r, i } of keep) {
      if (r[F.flag] === FLAG_HIRE) {
        max = ovf16(max + 1); setW(r, F.pnr, max);
        const p = r.slice(); p[F.pos] = POS_NEW; setW(p, F.entry, pf.period);
        newStaff.push(p); hired.push({ index: i, personnelNumber: max });
      } else setW(r, F.pnr, 0);
    }
    pf.write(pf.bes, keep.map(x => x.r).filter(r => getW(r, F.pnr) === 0));
  } else {
    offers.forEach((r, i) => {
      if (r[F.flag] !== FLAG_HIRE || blockReason(r, i, bl, elsewhere)) return;
      max = ovf16(max + 1);
      const p = r.slice(); setW(p, F.pnr, max); p[F.pos] = POS_NEW; setW(p, F.entry, pf.period);
      newStaff.push(p); hired.push({ index: i, personnelNumber: max });
      r[F.flag] = FLAG_HIRED;
    });
    pf.write(pf.bes, offers);
  }
  pf.write(pf.mu, [...staff, ...newStaff]);
  return hired;
}

// ------------------------------------------------------------------ alternatives
/** P3_35ca as used by 'Alternative wechseln' (from = the alternative edited so far, to = the new one):
 *  each live file (staff, applicants, requests) is saved as the copy of `from`, then the copy of `to`
 *  becomes the live file. A missing copy leaves the live file as it is (the new alternative inherits). */
export function switchAlternative(game: Game, u: number, from: number, to: number, opts: { rules?: Rules } = {}) {
  const rules = rulesOf(game, opts.rules);
  for (const k of [from, to]) if (!(Number.isInteger(k) && k >= 1 && k <= 4)) throw new ValidationError('alternative 1..4');
  const pf = new PersonnelFiles(game, u);
  const pairs: [string, (k: number) => string][] = [
    [`persdat\\MU${u}_P${pf.period}.DAT`, k => pf.tmpMu(k)],
    [pf.bes, k => pf.tmpBes(k)], [pf.ben, k => pf.tmpBen(k)],
  ];
  for (const [live, tmp] of pairs) {
    copyRecords(pf, live, tmp(from));        // P3_33fa: nothing happens if the source cannot be opened
    copyRecords(pf, tmp(to), live);
  }
  if (rules === 2026) setLiveAlternative(game.fs, u, to);
}

function copyRecords(pf: PersonnelFiles, src: string, dst: string) {
  const recs = pf.read(src);
  if (recs) pf.write(dst, recs);
}

/** RULES2026 #23 (SPIELER.md 5): before the period computation the live personnel files must hold the
 *  state of the CHOSEN alternative (haupt.dta), not of the one edited last. Call it right before
 *  Game.computePeriod (it also returns all offers that were not hired to the labour pool, #22, which
 *  the period computation does for offers marked 0). No-op under rule set 1997. */
export function commitChosenAlternative(game: Game, u: number, opts: { rules?: Rules } = {}): { chosen: number; switched: boolean } {
  const rules = rulesOf(game, opts.rules);
  const chosen = game.haupt.get('chosenAlternative', u) as number;
  if (rules === 1997) return { chosen, switched: false };
  const live = liveAlternative(game, u);
  const switched = chosen !== live;
  if (switched) switchAlternative(game, u, live, chosen, { rules });
  const pf = new PersonnelFiles(game, u);
  const offers = pf.read(pf.bes);
  if (offers && offers.length) {
    for (const r of offers) if (r[F.flag] !== FLAG_HIRED) r[F.flag] = FLAG_HIRE;   // back to the pool
    pf.write(pf.bes, offers);
  }
  return { chosen, switched };
}

/** commitChosenAlternative for every company */
export function commitAllChosenAlternatives(game: Game, opts: { rules?: Rules } = {}) {
  for (let u = 1; u <= game.companies; u++) commitChosenAlternative(game, u, opts);
}
