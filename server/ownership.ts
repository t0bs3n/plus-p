// Which file of the virtual file system belongs to whom, what a team may see and what it may write.
// The game state is the set of data files of the original (engine/src/game.ts). Every path is classified
// (classify) as public, leader-only, shared-with-per-company-parts, or owned by one company. From that the
// server builds the blob a team may load (teamBlob) and checks what a team sends back (validateSubmission).
import * as rt from '../engine/rt/rt.ts';
import { Game, Record, field, decisionRange, settings, cloneFS } from '../engine/src/game.ts';
import { FIELDS, RECORD_SIZES } from '../engine/data/fields.ts';
import type { Field } from '../engine/data/fields.ts';

export const COMPANY_REC = RECORD_SIZES.company;     // 3263 bytes, u_<u>_temp.dat holds 5 of them
export const PERSON_REC = 95;                         // personnel, request and applicant records

/** input: the team edits it during the period (decision alternatives, personnel files);
 *  private: the team's own reports, statistics, mailbox; history: earlier periods of its own data */
export type CompanyClass = 'input' | 'private' | 'history' | 'carry';
export type Owner =
  | { kind: 'public' }
  | { kind: 'shared' }                                // public, but holds per-company parts (redacted, merged by the server)
  | { kind: 'leader' }
  | { kind: 'company'; u: number; cls: CompanyClass };

const P = (re: string) => new RegExp('^' + re + '$', 'i');
const PUBLIC = [
  'CONFIG\\.PP', '_plusp\\.json', 'ARBDAT/env\\.edt', 'ARBDAT/env\\.tmp', 'ARBDAT/fin\\.dat', 'ARBDAT/FIN/fin\\d+\\.dat',
  'ARBDAT/FIN/end_um\\.dat', 'ARBDAT/greennam', 'ARBDAT/greenname', 'ARBDAT/img\\.dat', 'ARBDAT/absatz',
  'ARBDAT/PERSDAT/A_P\\d+\\.DAT', 'ARBDAT/PERSDAT/MA_P\\d+\\.DAT', 'ARBDAT/PERSDAT/MUSTDAT/[^/]+',
  'ARBDAT/PERSDAT/MU0_P\\d+\\.DAT', 'ARBDAT/PERSDAT/BEN_[PAB]\\.TMP',
].map(P);
const SHARED = ['HAUPT/haupt\\.dta', '_hiring\\.json', 'ARBDAT/sonderz\\.dat', 'ARBDAT/working\\.dat'].map(P);
const LEADER = ['ARBDAT/KONTROLL/abskontr\\.pas', 'ARBDAT/news0\\.dat', 'ARBDAT/MAIL/u0e\\.txt', 'ARBDAT/MAIL/news0\\.dat', 'ARBDAT/greennam\\.0'].map(P);
/** per-company files; the first capture group is the company number */
const COMPANY: [RegExp, CompanyClass | 'mu'][] = [
  [P('ARBDAT/u_(\\d+)_temp\\.dat'), 'input'],
  [P('ARBDAT/PERSDAT/MU(\\d+)_P(\\d+)\\.DAT'), 'mu'],                 // input in the current period, history before
  [P('ARBDAT/PERSDAT/(?:BEN|BES)_U(\\d+)\\.DAT'), 'input'],
  [P('ARBDAT/PERSDAT/TMP/MU(\\d+)\\.T[1-4]'), 'input'],
  [P('ARBDAT/PERSDAT/TMP/BESCH/(?:BEN|BES)_U(\\d+)\\.T[1-4]'), 'input'],
  [P('ARBDAT/PERSDAT/ABF(\\d+)\\.DAT'), 'input'],
  [P('ARBDAT/PERSDAT/KU(\\d+)\\.DAT'), 'input'],                       // RULES2026 #30: dismissals of this period
  [P('ARBDAT/FIN/ums(\\d+)_[1-4]\\.idt'), 'input'],
  [P('ARBDAT/PERSDAT/TMP/BESCH/BEN_S(\\d+)\\.T[1-4]'), 'private'],
  [P('ARBDAT/u_(\\d+)\\.udt'), 'history'],
  [P('ARBDAT/ber_(\\d+)\\.txt'), 'private'],
  [P('ARBDAT/ex_(\\d+)\\.txt'), 'private'],
  [P('ARBDAT/oje(\\d+)\\.pas'), 'private'],
  [P('ARBDAT/KONTROLL/pro_(\\d+)\\.sim'), 'private'],
  [P('ARBDAT/KONTROLL/wfile(\\d+)'), 'carry'],
  [P('ARBDAT/greennam\\.(\\d+)'), 'private'],
  [P('ARBDAT/MAIL/u(\\d+)e\\.txt'), 'private'],
  [P('ARBDAT/MAIL/news(\\d+)\\.dat'), 'private'],
  [P('ARBDAT/B(\\d+)\\.DAT'), 'private'],
  [P('ANALYSE/BER_(\\d+)_K\\.TXT'), 'private'],
];

/** owner of a path in a game whose current period is `period` (unknown files are leader-only: deny by default) */
export function classify(path: string, period: number): Owner {
  for (const re of LEADER) if (re.test(path)) return { kind: 'leader' };
  for (const re of SHARED) if (re.test(path)) return { kind: 'shared' };
  for (const [re, cls] of COMPANY) {
    const m = re.exec(path); if (!m) continue;
    const u = Number(m[1]);
    if (u < 1) continue;
    if (cls === 'mu') return { kind: 'company', u, cls: Number(m[2]) === period ? 'input' : 'history' };
    return { kind: 'company', u, cls };
  }
  for (const re of PUBLIC) if (re.test(path)) return { kind: 'public' };
  return { kind: 'leader' };
}

export { writablePaths } from './paths.ts';
import { writablePaths } from './paths.ts';

// ------------------------------------------------------------------ team blob
function setTempToPrevious(d: Uint8Array): Uint8Array {
  // records 1..4 (the alternatives being edited) := record 5 (the unchanged state after the last period)
  const out = Uint8Array.from(d);
  if (out.length >= 5 * COMPANY_REC) for (let k = 0; k < 4; k++) out.set(out.subarray(4 * COMPANY_REC, 5 * COMPANY_REC), k * COMPANY_REC);
  return out;
}

/** The state company u may load: public files, its own files, and for the other companies only their
 *  state at the start of the period (from `start`, the game as it was right after the last period
 *  computation), with all four alternatives replaced by the unchanged previous-period record. Nothing of
 *  another company's current input, reports, statistics or mail is included. u = 0: leader view (everything). */
export function teamFS(cur: Game, start: Game | null, u: number): rt.VFS {
  if (u === 0) return cloneFS(cur.fs);
  const n = cur.period, fs = new rt.VFS();
  for (const d of cur.fs.dirs.values()) if (d) fs.mkdir(d);
  const startFiles = new Map<string, Uint8Array>();
  if (start && start.period === n) for (const [p, d] of start.fs.list()) startFiles.set(p.toLowerCase(), d);
  for (const [p, d] of cur.fs.list()) {
    const o = classify(p, n);
    if (o.kind === 'public') { fs.writeFile(p, d); continue; }
    if (o.kind === 'leader') continue;
    if (o.kind === 'shared') { fs.writeFile(p, redactShared(p, d, u, cur.companies)); continue; }
    if (o.u === u) { fs.writeFile(p, d); continue; }
    // another company: previous-period state only, and only what the period computation (preview) needs
    if (o.cls === 'private') continue;
    if (o.cls === 'carry') { const s = startFiles.get(p.toLowerCase()); if (s) fs.writeFile(p, s); continue; }
    if (o.cls === 'history') {
      if (/\.udt$/i.test(p)) fs.writeFile(p, d);           // past results (also shown in the comparison of all companies)
      const m = /MU\d+_P(\d+)\.DAT$/i.exec(p);
      if (m && Number(m[1]) === n - 1) fs.writeFile(p, d);   // last period's staff: read by the sales computation
      continue;
    }
    const s = startFiles.get(p.toLowerCase());
    if (/_temp\.dat$/i.test(p)) { fs.writeFile(p, setTempToPrevious(s ?? d)); continue; }
    if (/ums\d+_\d\.idt$/i.test(p)) continue;              // created by measures during the period: not part of the start state
    if (s) fs.writeFile(p, s);                             // never the current version of another company's input
  }
  return fs;
}

/** public files with per-company parts: only the own part is kept, the others are reset to neutral values */
export function redactShared(path: string, d: Uint8Array, u: number, companies: number): Uint8Array {
  const name = path.toLowerCase();
  if (name.endsWith('haupt.dta')) {
    const h = new Record('haupt', Uint8Array.from(d));
    for (let v = 1; v <= companies; v++) if (v !== u) h.set('chosenAlternative', 1, v);
    return h.buf;
  }
  if (name.endsWith('_hiring.json')) {
    try {
      const j = JSON.parse(new TextDecoder().decode(d));
      const live = j.live ?? {};
      return new TextEncoder().encode(JSON.stringify({ ...j, live: live[u] !== undefined ? { [u]: live[u] } : {} }));
    } catch { return new TextEncoder().encode('{"live":{}}'); }
  }
  if (name.endsWith('sonderz.dat')) {
    const out = new Uint8Array(d.length);
    out.set(d.subarray((u - 1) * 6, u * 6), (u - 1) * 6);
    // a zero Real48 is six zero bytes
    return out;
  }
  return Uint8Array.from(d);
}

// ------------------------------------------------------------------ submission validation
export class SubmissionError extends Error {
  status: number;
  constructor(msg: string, status = 400) { super(msg); this.status = status; }
}

const TYPE_SIZE: { [t: string]: number } = { byte: 1, sbyte: 1, char: 1, int16: 2, uint16: 2, int32: 4, real: 6 };
function fieldSize(f: Field) { return f.type === 'string' ? (f.len ?? 0) + 1 : f.type === 'bytes' ? (f.len ?? 1) : TYPE_SIZE[f.type]; }
function* indexCombos(f: Field): Generator<number[]> {
  const dims = f.dims ?? [];
  const rec = function* (pre: number[]): Generator<number[]> {
    if (pre.length === dims.length) { yield pre; return; }
    const d = dims[pre.length];
    for (let i = d.from; i <= d.to; i++) yield* rec([...pre, i]);
  };
  yield* rec([]);
}
function offsetOf(f: Field, idx: number[]) {
  let o = f.off; (f.dims ?? []).forEach((d, i) => { o += (idx[i] - d.from) * d.stride; }); return o;
}

/** fields of the company record a team may change: the decisions, plus what the player actions write
 *  (staff minutes of the deployment view, written by the staff actions under rule set 2026) */
const TEAM_STATE_FIELDS = new Set(['staffMinutes']);
interface Slot { f: Field; idx: number[]; off: number; size: number; }
const SLOTS: Slot[] = [];
const OWNER_OF_BYTE: (Slot | null)[] = new Array(COMPANY_REC).fill(null);
for (const f of FIELDS) {
  if (f.rec !== 'company' || !(f.role === 'decision' || TEAM_STATE_FIELDS.has(f.id))) continue;
  for (const idx of indexCombos(f)) {
    const s = { f, idx, off: offsetOf(f, idx), size: fieldSize(f) };
    SLOTS.push(s);
    for (let i = s.off; i < s.off + s.size && i < COMPANY_REC; i++) OWNER_OF_BYTE[i] = s;
  }
}
/** decision fields without a range in the data dictionary: plain sanity limits */
const NO_RANGE_LIMITS: { [id: string]: [number, number] } = {
  rawMaterialOrder: [0, 99_999_999], rawMaterialPriceOffer: [0, 1_000_000], plannedSales: [0, 99_999_999], debtorDiscountRate: [0, 100],
};

/** check one alternative record against the server's version of it; returns the list of changed fields */
export function checkAlternative(g: Game, u: number, k: number, oldRec: Uint8Array, newRec: Uint8Array, rules: number): string[] {
  const changed = new Map<Slot, true>();
  for (let i = 0; i < COMPANY_REC; i++) {
    if (oldRec[i] === newRec[i]) continue;
    const s = OWNER_OF_BYTE[i];
    if (!s) {
      const f = FIELDS.find(f => f.rec === 'company' && i >= f.off && i < f.off + fieldSize(f));
      throw new SubmissionError(`alternative ${k}: byte 0x${i.toString(16)} (${f ? f.id : 'unknown field'}) is not a decision field`, 403);
    }
    changed.set(s, true);
  }
  const R = new Record('company', newRec);
  const out: string[] = [];
  for (const s of changed.keys()) {
    const f = s.f, v = R.get(f.id, ...s.idx), where = `${f.id}${s.idx.length ? '[' + s.idx.join(',') + ']' : ''}`;
    out.push(where);
    if (f.id === 'staffMinutes') { if (typeof v !== 'number' || !Number.isFinite(v) || v < 0) throw new SubmissionError(`alternative ${k}: ${where} invalid`); continue; }
    if (f.id === 'productionPreference') { if (!['A', 'B', 'C'].includes(String(v))) throw new SubmissionError(`alternative ${k}: ${where} must be A, B or C`); continue; }
    if (f.id === 'marketResearchCost') {
      const price = g.environment().get('marketResearchPrice') as number;
      if (v !== 0 && Math.abs((v as number) - price) > 1e-6) throw new SubmissionError(`alternative ${k}: ${where} must be 0 or ${price}`);
      continue;
    }
    if (typeof v !== 'number' || !Number.isFinite(v)) throw new SubmissionError(`alternative ${k}: ${where} is not a number`);
    const range = decisionRange(f, rules) ?? NO_RANGE_LIMITS[f.id];
    if (range && !(v >= range[0] && v <= range[1])) throw new SubmissionError(`alternative ${k}: ${where} = ${v} outside ${range[0]}..${range[1]}`);
  }
  // consistency of the market research booking: bought <=> cost booked
  const bought = R.get('marketResearchBought') as number, cost = R.get('marketResearchCost') as number;
  if (changed.size && ((bought === 0) !== (cost === 0)) && out.some(x => x.startsWith('marketResearch')))
    throw new SubmissionError(`alternative ${k}: market research flag and cost do not match`);
  return out;
}

export interface Submission {
  period: number;
  files?: { [path: string]: string };   // base64
  chosen?: number;                      // chosen alternative (haupt.dta)
  live?: number;                        // alternative whose personnel state is in the live files (_hiring.json)
  final?: boolean;                      // 'Entscheidungen abgeben'
}

const MAX_PERSON_RECORDS = 3000;

/** Validate a team submission against the current game and apply it. Throws SubmissionError. */
export function applySubmission(g: Game, u: number, sub: Submission): { files: string[]; fields: string[] } {
  const n = g.period;
  if (!Number.isInteger(sub.period)) throw new SubmissionError('period missing');
  if (sub.period !== n) throw new SubmissionError(`stale submission: period ${sub.period}, game is in period ${n}`, 409);
  const rules = settings(g.fs).rules ?? 1997;
  const allowed = new Map(writablePaths(g, u).map(p => [p.toLowerCase(), p]));
  const decoded: [string, Uint8Array][] = [];
  for (const [p, b64] of Object.entries(sub.files ?? {})) {
    const target = allowed.get(p.toLowerCase());
    if (!target) throw new SubmissionError(`not writable for company ${u}: ${p}`, 403);
    if (typeof b64 !== 'string') throw new SubmissionError(`${p}: content must be base64`);
    decoded.push([target, new Uint8Array(Buffer.from(b64, 'base64'))]);
  }
  const fields: string[] = [];
  // check everything before writing anything
  for (const [p, d] of decoded) {
    const old = g.fs.readFile(p);
    const name = p.toLowerCase();
    if (name.endsWith('_temp.dat')) {
      if (!old || d.length !== old.length || d.length !== 5 * COMPANY_REC) throw new SubmissionError(`${p}: must be 5 records of ${COMPANY_REC} bytes`);
      for (let i = 4 * COMPANY_REC; i < 5 * COMPANY_REC; i++) if (d[i] !== old[i]) throw new SubmissionError(`${p}: record 5 (previous period) must not change`, 403);
      for (let k = 1; k <= 4; k++)
        fields.push(...checkAlternative(g, u, k, old.subarray((k - 1) * COMPANY_REC, k * COMPANY_REC), d.subarray((k - 1) * COMPANY_REC, k * COMPANY_REC), rules).map(f => `${k}:${f}`));
    } else if (name.endsWith('.idt')) {
      if (d.length !== 2) throw new SubmissionError(`${p}: must be 2 bytes`);
      const v = d[0] | (d[1] << 8); if (v > 5000) throw new SubmissionError(`${p}: transfer counter out of range`);
    } else if (/abf\d+\.dat$/.test(name)) {
      if (d.length !== 8) throw new SubmissionError(`${p}: must be 8 bytes`);
    } else if (/persdat\/ku\d+\.dat$/.test(name)) {
      if (d.length % 6 !== 0 || d.length > 6 * 4 * MAX_PERSON_RECORDS) throw new SubmissionError(`${p}: must be records of 6 bytes`);
      for (let i = 0; i < d.length; i += 6) if ((d[i] | (d[i + 1] << 8)) !== n || !((d[i + 2] | (d[i + 3] << 8)) >= 1 && (d[i + 2] | (d[i + 3] << 8)) <= 4))
        throw new SubmissionError(`${p}: records must belong to period ${n} and alternatives 1..4`);
    } else {
      if (d.length % PERSON_REC !== 0) throw new SubmissionError(`${p}: must be whole records of ${PERSON_REC} bytes`);
      if (d.length / PERSON_REC > MAX_PERSON_RECORDS) throw new SubmissionError(`${p}: too many records`);
    }
  }
  if (sub.chosen !== undefined && !(Number.isInteger(sub.chosen) && sub.chosen >= 1 && sub.chosen <= 4)) throw new SubmissionError('chosen must be 1..4');
  if (sub.live !== undefined && !(Number.isInteger(sub.live) && sub.live >= 1 && sub.live <= 4)) throw new SubmissionError('live must be 1..4');
  // apply
  for (const [p, d] of decoded) g.fs.writeFile(p, d);
  if (sub.chosen !== undefined && sub.chosen !== (g.haupt.get('chosenAlternative', u) as number)) g.chooseAlternative(u, sub.chosen);
  if (sub.live !== undefined) setLive(g, u, sub.live);
  return { files: decoded.map(([p]) => p), fields };
}

function setLive(g: Game, u: number, k: number) {
  const d = g.fs.readFile('_hiring.json');
  let j: any = {};
  try { j = d ? JSON.parse(new TextDecoder().decode(d)) : {}; } catch { j = {}; }
  const live = j.live ?? {};
  if (live[u] === k) return;
  live[u] = k;
  g.fs.writeFile('_hiring.json', new TextEncoder().encode(JSON.stringify({ ...j, live })));
}

export function setCompanyName(g: Game, u: number, name: string) {
  const clean = name.replace(/[\u0000-\u001f]/g, '').trim().slice(0, 20);
  const enc = rt.encode(clean, 'cp437');
  if (rt.decode(enc, 'cp437') !== clean) throw new SubmissionError('name contains characters the game cannot store');
  const h = g.haupt; h.set('companyName', clean, u);
  g.fs.writeFile(g.fs.resolve(['HAUPT', 'haupt.dta']), h.buf);
  return clean;
}

export function setSpecialPayment(g: Game, u: number, amount: number) {
  const f = field('sonderz', 'specialPayment');
  if (!(Number.isFinite(amount) && amount >= f.range![0] && amount <= f.range![1])) throw new SubmissionError(`special payment must be ${f.range![0]}..${f.range![1]}`);
  const p = g.fs.resolve(['ARBDAT', 'sonderz.dat']);
  const d = g.fs.readFile(p) ?? new Uint8Array(RECORD_SIZES.sonderz);
  const rec = new Record('sonderz', Uint8Array.from(d.length >= RECORD_SIZES.sonderz ? d : new Uint8Array(RECORD_SIZES.sonderz)));
  rec.set('specialPayment', amount, u);
  g.fs.writeFile(p, rec.buf);
}
export function specialPayments(g: Game): number[] {
  const d = g.fs.readFile(g.fs.resolve(['ARBDAT', 'sonderz.dat']));
  if (!d || d.length < RECORD_SIZES.sonderz) return [];
  const rec = new Record('sonderz', d); const out = [];
  for (let u = 1; u <= g.companies; u++) out.push(rec.get('specialPayment', u) as number);
  return out;
}
