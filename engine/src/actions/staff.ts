// Actions on the existing staff of a company: the personnel window of the player program SP2.EXE
// (list, Personalkartei, Bestand, Personaleinsatz und Bedarf, Kurzarbeit, Lohnänderung).
//
// Specification: spec/personal_1.md (window, card, wages, stock), spec/personal_2.md (Bedarf, Einsatz,
// Entwicklung, Freisetzung); German summary in SPIELER.md 2.4. Verified Python port: port/sp2ref/personal1.py
// and personal2.py. Differential test of this module against the original: test/test_staff.py.
//
// State model. As in the original, every action edits the files directly:
//   ARBDAT/PERSDAT/MU<u>_P<n>.DAT   staff of company u (the working file of the alternative being edited)
//   ARBDAT/PERSDAT/MA_P<n>.DAT      personnel parameters of the period (read only)
//   ARBDAT/PERSDAT/ABF<u>.DAT       guard of the severance pre-computation (one int16 period per alternative)
//   ARBDAT/FIN/ums<u>_<k>.idt       transfer counter of alternative k
//   ARBDAT/u_<u>_temp.dat           record k-1 = decision alternative k (staff minutes written by the Einsatz view)
// Which alternative's personnel files are live is handled elsewhere (actions/hiring.ts); here `alt` only selects
// the ABF slot, the transfer counter and the alternative record that receives the staff minutes.
//
// Rule sets. Every action takes `rules` (default: settings(game.fs).rules, else 1997).
//   1997: the effect on the files is byte-identical to the original dialogs.
//   2026: the corrections decided in ENTSCHEIDUNGEN.md section 2 / SPIELER.md section 5 for these dialogs.
//         Each one is marked `RULES2026 #n` (n = item number of SPIELER.md section 5).
//
// Persons are addressed by their record index in the staff file (0-based, = position in the personnel list);
// the read model gives index and personnel number. Record indexes are stable within a period.
import { R, q as toReal, radd, rsub, rmul, rdiv, rint, round_ as Round, trunc as Trunc, fromBytes } from '../../rt/r48.ts';
import { View, ValR } from '../../rt/bprt.ts';
import { decode, encode } from '../../rt/py.ts';
import { Game, settings, ValidationError } from '../game.ts';

export type Rules = 1997 | 2026;
export interface StaffOptions {
  /** company number */
  u: number;
  /** decision alternative being edited (1..4); default: the chosen alternative in haupt.dta */
  alt?: number;
  /** rule set; default: settings(game.fs).rules, else 1997 */
  rules?: Rules;
}

// ------------------------------------------------------------------------------------------- constants
const REC = 95;                     // personnel record size
const MA_SIZE = 840;                // MA_P record size
const ALT_SIZE = 3263;              // company record size
const NONE = 2500;                  // rec+0x34 'no leaving period' marker (also kept during in-house training)
const C0 = new R(0), C100 = toReal(100), C1000 = toReal(1000), C20 = toReal(20), C15 = toReal(1.5), C075 = toReal(0.75);
const C11 = fromBytes([0x81, 0xcd, 0xcc, 0xcc, 0xcc, 0x0c]);   // the Real48 constant 1.1 of the original

/** a-levels (q 0..4) are paid per hour, b-levels (q 5..10) per period */
export const QUAL_CODES = ['a0', 'a1', 'a2', 'a3', 'a4', 'b0', 'b1', 'b2', 'b3', 'b4', 'b5'];
const POS_LABELS_1997 = ['Maschine 1', 'Maschine 2', 'Maschine 3', 'Maschine 4', 'Marketing', 'For.+ Entw.', 'Vertrieb', 'Finanzen', 'n. einges.'];
const POS_LABELS_2026 = ['Maschine 1', 'Maschine 2', 'Maschine 3', 'Maschine 4', 'Marketing', 'Forschung und Entwicklung', 'Vertrieb', 'Verwaltung', 'nicht eingesetzt'];   // RULES2026 #29
/** maximum hourly wage (both rule sets) */
export const WAGE_MAX = 200;
/** RULES2026 #17: one salary limit for the single and the percentage wage change */
export const SALARY_MAX_2026 = 900000;
/** maximum cut of the short-time work dialog per a-level */
export const SHORT_TIME_MAX = [192, 192, 192, 168, 144];
/** RULES2026 #24: overtime input range */
export const OVERTIME_MAX = 90;
/** RULES2026 #26: performance level below which the help warns that a qualification may fail */
export const QUALIFY_WARN_LG = 90;

/** messages of the card's pre-checks and toggles (code -> text, P_MSG_DIALOG string table) */
export const MESSAGES: Record<number, string> = {
  1: 'Da dieser Arbeiter das Mindestalter für eine Frühpensionierung noch nicht erreicht hat, ist diese Eingabe nicht möglich !',
  2: 'Da dieser Arbeiter der niedrigsten Qualifikationsstufe in der Verwaltung/Produktion angehört, ist eine Minderqualifikation nicht mehr möglich !',
  3: 'Da diese Kündigung schon angelaufen ist, kann sie nicht mehr zurückgenommen werden ! Der Arbeiter verläßt nach der Kündigungsfrist das Unternehmen.',
  4: 'Da dieser Arbeiter, bedingt durch Kündigung oder Pensionierung in der nächsten Periode das Unternehmen verläßt, ist die Maßnahme nicht durchführbar.',
  5: 'Da dieser Arbeiter in der nächsten Periode weitergebildet wird und damit nicht einsetzbar ist, ist der Mindereinsatz nicht sinnvoll.',
  6: 'Da dieser Arbeiter für die nächste Periode pensioniert ist und das Unternehmen verläßt, kann er nicht mehr gekündigt werden.',
  7: 'Da dieser Mitarbeiter das gesetzliche Pensionsalter erreicht hat, ist eine Rücknahme der Pensionierung nicht mehr möglich.',
  8: 'Da diesem Mitarbeiter schon die Kündigung ausgesprochen wurde, kann er nicht gleichzeitig frühpensioniert werden.',
  9: 'Da dieser Mitarbeiter fortgebildet bzw. qualifiziert wird, ist eine Kündigung zu diesem Zeitpunkt nicht sinnvoll.',
  10: 'Da dieser Mitarbeiter bereits frühpensioniert wird, ist eine Kündigung nicht möglich.',
  12: 'FRÜHPENSIONIERUNG: Dieser Mitarbeiter kann nicht entwickelt werden.',
  13: 'KRANKHEIT: Dieser Mitarbeiter kann nicht entwickelt werden.',
  14: 'KÜNDIGUNG: Dieser Mitarbeiter kann nicht entwickelt werden.',
  15: 'Dieser Mitarbeiter ist in dieser Periode gesperrt, da er letzte Periode schon entwickelt wurde.',
  16: 'Dieser Mitarbeiter kann nicht mehr weiter qualifiziert werden! ==> höchste Qualifikationsstufe!',
  17: 'Dieser Mitarbeiter befindet sich gerade auf einem Qualifizierungslehrgang.',
  18: 'Dieser Mitarbeiter ist aufgrund der letzten Entwicklungsmaßnahme noch gesperrt.',
  19: 'Dieser Mitarbeiter ist schon für ein Inhouse Training vorgesehen.',
};
export const SHORT_TIME_MESSAGES = {
  hired: 'Es wurden in dieser Periode schon Bewerber dieser Qualifikationsstufe eingestellt. Kurzarbeit ist für diese Stufe nicht möglich.',          // P_KURZ_2
  consecutive: 'Für diese Qualifikationsstufe ist in der letzten Periode schon Kurzarbeit beantragt worden. Kurzarbeit ist nicht zwei Perioden hintereinander möglich.',   // P_KURZ_1
  noStaff: 'Da diese Qual.stufe bei ihnen nicht besetzt ist, hat die angeordnete Kurzarbeit keine Auswirkungen',
};

const s16 = (v: number) => { v &= 0xffff; return v & 0x8000 ? v - 0x10000 : v; };
const real = (n: number) => toReal(n);
/** Pascal `div` on integers (truncates toward zero) */
const idiv = (a: number, b: number) => Math.trunc(a / b);

// ------------------------------------------------------------------------------------------- records
/** typed view of one 95-byte personnel record (layout: data/fields.ts, rec 'personnel') */
export class Person {
  readonly buf: Uint8Array;
  readonly v: View;
  constructor(buf: Uint8Array) { this.buf = buf; this.v = new View(buf, 0); }
  private b(o: number): number { return this.v.get('b', o); }
  private sb(o: number): number { return this.v.get('sb', o); }
  private w(o: number): number { return this.v.get('w', o); }
  private r(o: number): R { return this.v.get('r', o); }
  get pnr() { return this.w(0x00); }
  get age() { return this.w(0x02); }
  get name() { return decode(this.buf.slice(0x05, 0x05 + Math.min(this.buf[0x04], 15)), 'latin-1'); }
  get q() { return this.sb(0x14); }                 // qualification 0..10 = a0..a4, b0..b5
  set q(x: number) { this.v.set('b', 0x14, x); }
  get qByte() { return this.b(0x14); }              // the same byte read unsigned (some original code does)
  get wage() { return this.r(0x15); }               // DM/h (a-levels) or DM/period (b-levels)
  set wage(x: R) { this.v.set('r', 0x15, x); }
  get pos() { return this.sb(0x1b); }               // 0..3 machine 1..4, 4 Marketing, 5 R&D, 6 Sales, 7 Administration, 8 new
  set pos(x: number) { this.v.set('b', 0x1b, x); }
  get lg() { return this.r(0x1c); }                 // performance level (Leistungsgrad) %
  set lg(x: R) { this.v.set('r', 0x1c, x); }
  get hours() { return this.w(0x22); }
  get overtimePremium() { return this.r(0x24); }
  get overtime() { return this.w(0x2a); }
  set overtime(x: number) { this.v.set('w', 0x2a, x); }
  get severance() { return this.r(0x2c); }
  set severance(x: R) { this.v.set('r', 0x2c, x); }
  set dept(x: number) { this.v.set('b', 0x32, x); }
  get ku() { return this.b(0x33); }                 // KÜ: dismissed / resigned (with P: early retirement)
  set ku(x: number) { this.v.set('b', 0x33, x); }
  get leave() { return this.w(0x34); }              // period of leaving; 2500 = none; with QU: end of the course
  set leave(x: number) { this.v.set('w', 0x34, x); }
  get qu() { return this.b(0x36); }                 // qualification measure
  set qu(x: number) { this.v.set('b', 0x36, x); }
  get me() { return this.b(0x37); }                 // Mindereinsatz (q already lowered by one)
  set me(x: number) { this.v.set('b', 0x37, x); }
  get kr() { return this.b(0x38); }                 // sick
  get p() { return this.b(0x39); }                  // retirement (with KÜ: early retirement)
  set p(x: number) { this.v.set('b', 0x39, x); }
  get ka() { return this.b(0x3a); }                 // short-time work
  set ka(x: number) { this.v.set('b', 0x3a, x); }
  get kaHours() { return this.w(0x3b); }
  set kaHours(x: number) { this.v.set('w', 0x3b, x); }
  get it() { return this.b(0x3d); }                 // in-house training
  set it(x: number) { this.v.set('b', 0x3d, x); }
  get itCost() { return this.r(0x3e); }
  set itCost(x: R) { this.v.set('r', 0x3e, x); }
  get hired() { return this.w(0x50); }              // entry period
  get culture() { return this.r(0x53); }
  get targetLg() { return this.r(0x59); }           // LG after the in-house training; 100 after a passed course
  set targetLg(x: R) { this.v.set('r', 0x59, x); }
}

/** the MA_P table of the period (Real[q] / int[q] arrays, q = 0..10) */
class MaParams {
  readonly v: View;
  constructor(buf: Uint8Array) { this.v = new View(buf, 0); }
  qualificationCost(q: number): R { return this.v.get('r', 0x000 + q * 6); }
  qualificationDuration(q: number): R { return this.v.get('r', 0x042 + q * 6); }
  noticePeriod(q: number): number { return this.v.get('w', 0x084 + q * 2); }
  trainingCostPerPoint(q: number): R { return this.v.get('r', 0x09a + q * 6); }
  tariff(q: number): R { return this.v.get('r', 0x2fe + q * 6); }
  get retirementAge(): number { return this.v.get('w', 0x340); }
  get earlyRetirementAge(): number { return this.v.get('w', 0x342); }
}

// ------------------------------------------------------------------------------------------- context
/** everything an action needs; files are read once and written back by commit() */
class Ctx {
  g: Game; u: number; alt: number; rules: Rules; n: number;
  staffPath: string; staffData: Uint8Array; persons: Person[];
  ma: MaParams;
  staffDirty = false;

  constructor(g: Game, o: StaffOptions) {
    this.g = g; this.u = o.u;
    if (!(Number.isInteger(o.u) && o.u >= 1 && o.u <= g.companies)) throw new ValidationError(`company ${o.u} does not exist`);
    this.rules = o.rules ?? settings(g.fs).rules ?? 1997;
    this.alt = o.alt ?? defaultAlternative(g, o.u);
    if (!(this.alt >= 1 && this.alt <= 4)) throw new ValidationError('alternative 1..4');
    this.n = g.period;
    this.staffPath = this.path(`ARBDAT/PERSDAT/MU${this.u}_P${this.n}.DAT`);
    const d = g.fs.readFile(this.staffPath);
    if (!d) throw new Error('missing staff file ' + this.staffPath);
    this.staffData = d;
    this.persons = [];
    for (let k = 0; (k + 1) * REC <= d.length; k++) this.persons.push(new Person(d.subarray(k * REC, (k + 1) * REC)));
    const ma = g.fs.readFile(this.path(`ARBDAT/PERSDAT/MA_P${this.n}.DAT`));
    if (!ma || ma.length < MA_SIZE) throw new Error('missing MA_P file of period ' + this.n);
    const last = Math.floor(ma.length / MA_SIZE) - 1;            // P10_1de3 reads all records; the last one stays
    this.ma = new MaParams(ma.slice(last * MA_SIZE, (last + 1) * MA_SIZE));
  }
  get is2026() { return this.rules >= 2026; }
  path(p: string) { return this.g.fs.resolve(p.split('/')); }
  person(idx: number): Person {
    if (!(Number.isInteger(idx) && idx >= 0 && idx < this.persons.length)) throw new ValidationError(`no person with index ${idx}`);
    return this.persons[idx];
  }
  commit() {
    if (this.staffDirty) this.g.fs.writeFile(this.staffPath, this.staffData);
    // RULES2026 #10: the staff minutes of the alternative always follow the staff (the original only
    // recomputes them when the production view of the Einsatz window is painted)
    if (this.staffDirty && this.is2026) writeStaffMinutes(this);
  }
}

function defaultAlternative(g: Game, u: number): number {
  const a = g.haupt.get('chosenAlternative', u) as number;
  return a >= 1 && a <= 4 ? a : 1;
}

function readAltRecord(c: Ctx, k: number): View {
  const d = c.g.fs.readFile(c.path(`ARBDAT/u_${c.u}_temp.dat`));
  if (!d || d.length < k * ALT_SIZE) throw new Error(`missing record ${k} of u_${c.u}_temp.dat`);
  return new View(d.slice((k - 1) * ALT_SIZE, k * ALT_SIZE), 0);
}

// ================================================================================= read model
export interface PersonView {
  idx: number; pnr: number; name: string; age: number;
  q: number; qual: string; salaried: boolean;
  wage: number; wageUnit: 'DM/Std.' | 'DM/Per.';
  position: number; positionLabel: string; deployed: boolean;
  lg: number; hours: number; overtime: number; overtimePremium: number;
  severance: number; entryPeriod: number; yearsOfService: number; culture: number;
  sick: boolean; shortTime: boolean; shortTimeHours: number;
  leavePeriod: number | null;
  /** measures and states that act in the coming period computation */
  pending: PendingMeasure[];
  /** pre-check code per card action (0 = allowed; see MESSAGES) */
  checks: { qualify: number; train: number; dismiss: number; earlyRetire: number; reduce: number };
}
export type PendingMeasure =
  | { kind: 'qualification'; from: string; to: string; endPeriod: number; cost: number }
  | { kind: 'training'; points: number; targetLg: number; cost: number }
  | { kind: 'dismissal'; leavePeriod: number | null }
  | { kind: 'earlyRetirement' } | { kind: 'retirement' }
  | { kind: 'reducedDeployment'; actualQual: string }
  | { kind: 'shortTime'; hours: number };

function personView(c: Ctx, p: Person, idx: number): PersonView {
  const q = p.q, sal = q >= 5;
  const pending: PendingMeasure[] = [];
  if (p.qu) pending.push({ kind: 'qualification', from: QUAL_CODES[q] ?? '?', to: QUAL_CODES[q + 1] ?? '?', endPeriod: p.leave, cost: c.ma.qualificationCost(q).v });
  if (p.it) pending.push({ kind: 'training', points: Round(rdiv(rsub(p.targetLg, p.lg), 2)), targetLg: p.targetLg.v, cost: p.itCost.v });
  if (p.ku && p.p) pending.push({ kind: 'earlyRetirement' });
  if (p.ku && !p.p) pending.push({ kind: 'dismissal', leavePeriod: p.leave !== 0 && p.leave !== NONE ? p.leave : null });
  if (p.p && !p.ku) pending.push({ kind: 'retirement' });
  if (p.me) pending.push({ kind: 'reducedDeployment', actualQual: QUAL_CODES[q + 1] ?? '?' });
  if (p.ka) pending.push({ kind: 'shortTime', hours: p.kaHours });
  const labels = c.is2026 ? POS_LABELS_2026 : POS_LABELS_1997;
  return {
    idx, pnr: p.pnr, name: p.name, age: p.age, q, qual: QUAL_CODES[q] ?? '?', salaried: sal,
    wage: p.wage.v, wageUnit: sal ? 'DM/Per.' : 'DM/Std.',
    position: p.pos, positionLabel: q === 10 && p.pos !== 8 ? 'Gesch.führung' : labels[p.pos] ?? '?', deployed: p.pos !== 8,
    lg: p.lg.v, hours: p.hours, overtime: p.overtime, overtimePremium: p.overtimePremium.v,
    severance: p.severance.v, entryPeriod: p.hired, yearsOfService: (c.n - p.hired) / 4, culture: p.culture.v,
    sick: !!p.kr, shortTime: !!p.ka, shortTimeHours: p.kaHours,
    leavePeriod: p.leave !== 0 && p.leave !== NONE ? p.leave : null,
    pending,
    checks: { qualify: checkQualify(c, p), train: checkTrain(c, p), dismiss: checkDismiss(c, p), earlyRetire: checkEarlyRetire(c, p), reduce: checkReduce(c, p) },
  };
}

/** the personnel list of company u (file order), with every person's data, pending measures and checks */
export function staffList(g: Game, o: StaffOptions): PersonView[] {
  const c = new Ctx(g, o);
  return c.persons.map((p, i) => personView(c, p, i)).filter(v => v.pnr !== 0);
}

/** 'Personal - Bestand' (P13_32e8): counts per qualification; rows as in the dialog, plus the wage classes
 *  and the b total that the original computes but does not show */
export function stock(g: Game, o: StaffOptions) {
  const c = new Ctx(g, o);
  const total = Array(11).fill(0), rows = Array.from({ length: 11 }, () => ({ new: 0, dismissed: 0, sick: 0, course: 0, retired: 0 }));
  const aClasses = [0, 0, 0, 0], bClasses = [0, 0, 0, 0];
  let q5 = 0;                         // quirk (1997): a record with q > 10 is booked to the previous record's q
  for (const p of c.persons) {
    const q = p.qByte, w = p.wage.v;
    if (q <= 10) { q5 = q; total[q]++; }
    if (q <= 4) aClasses[w <= 20 ? 0 : w <= 30 ? 1 : w <= 40 ? 2 : 3]++;
    else if (q <= 10) bClasses[w <= 3000 ? 0 : w <= 7500 ? 1 : w <= 12000 ? 2 : 3]++;
    if (q > 10 && c.is2026) continue;
    const r = rows[q5];
    if (p.pos === 8) r.new++;
    if (p.ku === 1) r.dismissed++;
    if (p.kr === 1) r.sick++;
    if (p.qu === 1) r.course++;
    if (p.p === 1) r.retired++;
  }
  return { columns: QUAL_CODES, total, rows, aWageClasses: aClasses, bWageClasses: bClasses, bTotal: total.slice(5).reduce((a, b) => a + b, 0) };
}

// ------------------------------------------------------------------------- Personaleinsatz und Bedarf
/** available production minutes per machine type t 1..4 and a-level g 1..5 (P12_1f82 / LE1 P8_54de step 1):
 *  persons with q 0..4 on a machine, not in a course and not sick, give hours*60*LG/100, plus overtime, or
 *  minus the short-time cut. Index [t-1][g-1]. */
function staffMinutes(c: Ctx): R[][] {
  const m = Array.from({ length: 4 }, () => Array<R>(5).fill(C0));
  for (const p of c.persons) {
    if (!(p.q >= 0 && p.q <= 4) || p.qu || p.kr || p.pos + 1 > 4) continue;
    const t = p.pos, g = p.q;
    const a = radd(m[t][g], rdiv(rmul(real(s16(p.hours * 60)), p.lg), C100));
    m[t][g] = p.ka ? rsub(a, rdiv(rmul(real(s16(p.kaHours * 60)), p.lg), C100))
                   : radd(a, rdiv(rmul(real(s16(p.overtime * 60)), p.lg), C100));
  }
  return m;
}

/** write the staff minutes into the alternative record (U[0x70e + t*30 + g*6]), as the production view of the
 *  Einsatz window does when it is painted. The period computation uses these values as the staff limit. */
function writeStaffMinutes(c: Ctx) {
  const rec = c.g.alternative(c.u, c.alt), U = new View(rec.buf, rec.base);
  const m = staffMinutes(c);
  for (let t = 1; t <= 4; t++) for (let g = 1; g <= 5; g++) U.set('r', 0x70e + t * 30 + g * 6, m[t - 1][g - 1]);
  c.g.saveAlternative(c.u, c.alt, rec);
}

/** Opening the production view of the Einsatz window: recompute the staff minutes of alternative `alt` and
 *  store them in the alternative (1997: the only way they are updated; 2026: done after every staff change). */
export function updateStaffMinutes(g: Game, o: StaffOptions) {
  const c = new Ctx(g, o);
  writeStaffMinutes(c);
}

const ADMIN_WEIGHTS = [1, 1, 3, 2, 1];          // b0 : b1 : b2 : b3 : b4

/** colour value of a grid cell: 0 red, 100 yellow, 200 green */
export type CellColour = 0 | 100 | 200;

/** 'Personaleinsatz und Bedarf': head counts per cell, production requirement (P12_2473) and administration
 *  requirement (P12_1894) of alternative `alt`. Pure: the minutes are computed, not stored. */
export function deployment(g: Game, o: StaffOptions) {
  const c = new Ctx(g, o);
  const U = readAltRecord(c, c.alt);
  const env = new View(g.environment('current').buf, 0);

  // cell counts (P13_0029, P13_0213): persons in a course or sick are not counted
  const prodCount = Array.from({ length: 5 }, () => Array(5).fill(0));     // [row 0..3 machine, 4 new][a0..a4]
  const adminCount = Array.from({ length: 5 }, () => Array(5).fill(0));    // [row 0..3 Mkt/F&E/Vert/Verw, 4 new][b0..b4]
  let b5Placed = 0, b5New = 0;
  for (const p of c.persons) {
    if (p.qu || p.kr) continue;
    if (p.q >= 0 && p.q <= 4) {
      const row = p.pos >= 0 && p.pos <= 3 ? p.pos : p.pos === 8 ? 4 : -1;
      if (row >= 0) prodCount[row][p.q]++;
    } else if (p.q >= 5 && p.q <= 9) {
      const row = p.pos >= 4 && p.pos <= 7 ? p.pos - 4 : p.pos === 8 ? 4 : -1;
      if (row >= 0) adminCount[row][p.q - 5]++;
    } else if (p.q === 10) { if (p.pos === 8) b5New++; else b5Placed++; }
  }

  // production requirement
  const minutes = staffMinutes(c);
  const need: R[] = [];
  for (let t = 1; t <= 4; t++) {
    let acc = C0;
    for (let p = 1; p <= 3; p++) acc = radd(acc, rmul(env.get('r', -0x3b + p * 65 + t * 6), real(U.get('l', 0x67a + p * 8))));
    need.push(acc);
  }
  const production = [];
  for (let t = 1; t <= 4; t++) for (let gq = 1; gq <= 5; gq++) {
    const bedarf = rmul(need[t - 1], real(env.get('w', 0x1bc + t * 10 + gq * 2)));
    const diff = rsub(minutes[t - 1][gq - 1], bedarf);
    const colour: CellColour = diff.v < -5000 ? 0 : diff.v < 0 ? 100 : diff.v < 28000 ? 200 : 0;
    production.push({ machine: t, qual: QUAL_CODES[gq - 1], persons: prodCount[t - 1][gq - 1], available: minutes[t - 1][gq - 1].v, required: bedarf.v, difference: diff.v, colour });
  }

  // administration requirement: one person per 20,000 DM of budget, administration head count div 20 + 1,
  // spread over b0..b4 as 1:1:3:2:1
  const base: number[] = [];
  for (const off of [0xa32, 0xaad, 0xa71]) {
    let acc = C0;
    for (let i = 1; i <= 3; i++) acc = radd(U.get('r', off + i * 6), acc);
    base.push(s16(Round(rdiv(rdiv(acc, C1000), C20))));
  }
  const headcount = U.get('w', 0xa06);
  base.push(s16(idiv(headcount, 20) + 1));
  const departments = ['Marketing', 'Forschung und Entwicklung', 'Vertrieb', 'Verwaltung'];
  const admin = [];
  for (let i = 0; i < 4; i++) for (let j = 0; j < 5; j++) {
    const target = s16(Round(rmul(rdiv(real(base[i]), real(8)), real(ADMIN_WEIGHTS[j]))));
    const a = adminCount[i][j];
    admin.push({ department: departments[i], qual: QUAL_CODES[5 + j], persons: a, required: target, colour: (a >= target ? 200 : a !== 0 ? 100 : 0) as CellColour });
  }
  const mgmt = managementTarget(headcount, b5Placed);
  return {
    alternative: c.alt,
    production, newProduction: prodCount[4], machineMinutesNeeded: need.map(x => x.v),
    admin, newAdmin: adminCount[4], management: { persons: b5Placed, newPersons: b5New, required: mgmt.target, colour: mgmt.colour },
    transfers: readTransfers(c),
  };
}

/** management cell: target number of b5 by head count, colour by the placed b5 (too many turn red again) */
function managementTarget(h: number, a: number): { target: number; colour: CellColour } {
  if (h <= 100) return { target: 1, colour: a === 1 ? 200 : a >= 2 && a <= 5 ? 100 : 0 };
  if (h <= 500) return { target: 2, colour: a === 2 ? 200 : a === 1 || (a >= 3 && a <= 6) ? 100 : 0 };
  return { target: 3, colour: a === 3 ? 200 : a === 2 || (a >= 4 && a <= 7) ? 100 : 0 };
}

function transfersPath(c: Ctx) { return c.path(`ARBDAT/FIN/ums${c.u}_${c.alt}.idt`); }
function readTransfers(c: Ctx): number {
  const d = c.g.fs.readFile(transfersPath(c));
  return d && d.length >= 2 ? s16(d[0] | (d[1] << 8)) : 0;
}

// ================================================================================= personnel window
export interface OpenResult {
  opened: boolean; reason?: string;
  /** the severance pre-computation ran */
  severanceComputed: boolean;
  /** persons flagged for retirement because they reached the retirement age */
  retired: number[];
}

/** Opening the personnel window (P10_2d57 + SetupWindow): severance pre-computation guarded by ABF<u>.DAT, then
 *  the retirement flag for everybody whose age equals the retirement age. Call it when the player enters the
 *  personnel area; the other actions assume it ran in this period. */
export function openPersonnel(g: Game, o: StaffOptions): OpenResult {
  const c = new Ctx(g, o);
  const abfPath = c.path(`ARBDAT/PERSDAT/ABF${c.u}.DAT`);
  let abf = g.fs.readFile(abfPath);
  if (!abf) {
    // 1997: a missing guard file keeps the window from opening
    if (!c.is2026) return { opened: false, reason: `ABF${c.u}.DAT fehlt`, severanceComputed: false, retired: [] };
    abf = Uint8Array.of(0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff);       // RULES2026 #15: create it
  }
  if (abf.length < 8) throw new Error(`ABF${c.u}.DAT is shorter than one record`);
  const rec0 = abf.slice(0, 8), rv = new View(rec0, 0);
  let ran = false;
  if (rv.get('w', (c.alt - 1) * 2) !== c.n) {
    rv.set('w', (c.alt - 1) * 2, c.n);
    // 1997 bug: the record is written at record position alt-1 but always read at 0, so for alternatives 2..4
    // the pre-computation runs at every opening. RULES2026 #15: read and write record 0.
    const at = c.is2026 ? 0 : (c.alt - 1) * 8;
    const out = new Uint8Array(Math.max(abf.length, at + 8));
    out.set(abf); out.set(rec0, at);
    g.fs.writeFile(abfPath, out);
    computeSeverance(c);
    ran = true;
  }
  const retired: number[] = [];
  c.persons.forEach((p, i) => {
    if (c.ma.retirementAge === p.age) { if (!p.p) retired.push(i); p.p = 1; c.staffDirty = true; }
  });
  c.commit();
  return { opened: true, severanceComputed: ran, retired };
}

/** P10_125c: base = Int(1.5*wage*hours) (a-levels) or Int(1.5*salary); with at least 4 periods of service
 *  the severance is years * 1.1 times ... (1997: the stored value, so it compounds; RULES2026 #14: the base). */
function computeSeverance(c: Ctx) {
  for (const p of c.persons) {
    const base = p.qByte <= 4 ? rint(rmul(rmul(C15, p.wage), real(p.hours))) : rint(rmul(C15, p.wage));
    const service = s16(c.n - p.hired);
    if (c.is2026) {
      p.severance = service >= 4 ? rint(rmul(rmul(rdiv(real(service), real(4)), C11), base)) : base;
    } else {
      if (base.v > p.severance.v) p.severance = base;
      if (service >= 4) p.severance = rint(rmul(rmul(rdiv(real(service), real(4)), C11), p.severance));
    }
  }
  c.staffDirty = true;
}

// ================================================================================= pre-checks (Kartei)
/** Qualifizieren (P14_0803); later rules override earlier ones */
function checkQualify(c: Ctx, p: Person): number {
  let code = 0;
  if (p.q === 4 || p.q === 10) code = 16;
  if (p.qu && p.leave !== courseEnd(c, p.q)) code = 17;
  if (!p.qu && !p.it && p.targetLg.v !== 0) code = 18;
  if (p.ku === 1 || p.kr) code = p.p ? 12 : p.kr ? 13 : 14;
  if (p.it) code = 19;
  return code;
}
/** Fortbildung (P14_0a31) */
function checkTrain(c: Ctx, p: Person): number {
  let code = 0;
  if (p.ku === 1 || p.kr) code = p.p ? 12 : p.kr ? 13 : 14;
  if (!p.qu && !p.it && p.targetLg.v !== 0) code = 15;
  if (p.qu) code = 17;
  return code;
}
/** Entlassung (P14_09c7) */
function checkDismiss(c: Ctx, p: Person): number {
  if (p.ku === 0) return p.p === 1 ? 6 : p.qu === 1 || p.it === 1 ? 9 : 0;
  if (p.ku === 1) {
    if (p.p) return 10;
    // RULES2026 #30: a dismissal given in this period (leaving period = this period + notice period) can be
    // withdrawn until the period is computed; the original allowed that only inside the same card session
    if (c.is2026 && p.leave === s16(c.ma.noticePeriod(p.q) + c.n) && dismissedNow(c).has(p.pnr)) return 0;
    return p.leave !== 0 ? 3 : 0;
  }
  return 0;
}
/** Frühpensionierung (P14_0970) */
function checkEarlyRetire(c: Ctx, p: Person): number {
  if (p.p === 0) return p.age < c.ma.earlyRetirementAge ? 1 : p.ku === 1 ? 8 : 0;
  if (p.p === 1) return p.age >= c.ma.retirementAge ? 7 : 0;
  return 0;
}
/** Mindereinsatz (P14_0900), only when it is not set yet */
function checkReduce(c: Ctx, p: Person): number {
  if (p.me !== 0) return 0;
  if (p.q === 0 || p.q === 5) return 2;
  // 1997 bug: compares the leaving period with n-1 instead of n+1 (SPIELER.md 5, no. 27)
  const leavingNext = c.is2026 ? p.leave === c.n + 1 : s16(c.n - 1) === p.leave;
  if (p.p === 1 || (p.ku === 1 && leavingNext)) return 4;
  if (p.qu === 1) return 5;
  return 0;
}
/** end of a qualification course started now: Trunc(period + duration[q]) */
function courseEnd(c: Ctx, q: number): number { return s16(Trunc(radd(real(c.n), c.ma.qualificationDuration(q)))); }

// ================================================================================= the card session
/** card modes of the original (P_FREISETZUNG); 7 = 'blocked' card */
const Mode = { Qualify: 0, Train: 1, Dismiss: 2, EarlyRetire: 3, Reduce: 4, Wage: 5, Blocked: 7 } as const;
type Mode = typeof Mode[keyof typeof Mode];

export interface PersonOutcome {
  idx: number; pnr: number;
  /** pre-check code that blocked the measure (0 = not blocked) */
  blocked: number;
  /** message of the toggle (Frühpensionierung re-checks inside the toggle) or of the pre-check */
  message?: string;
  /** RULES2026 #26 and similar hints that do not block */
  warning?: string;
  /** the record changed */
  changed: boolean;
  /** cost shown on the card for this measure (DM) */
  cost?: number;
}
export interface ActionResult {
  persons: PersonOutcome[];
  /** marked persons the original would not reach (1997: more than 100 marked, more than 350 for the % change) */
  notProcessed: number[];
}

/** the marked list entries in list order. 1997: LB_GETSELITEMS fetches at most `max` of them (and the card
 *  loop sets a count above 30 to 100, so 31..100 marked persons are all reached). RULES2026 #16: all. */
function marked(c: Ctx, idxs: number[], max: number): { take: number[]; rest: number[] } {
  const sorted = [...new Set(idxs)].sort((a, b) => a - b);
  for (const i of sorted) c.person(i);
  if (c.is2026) return { take: sorted, rest: [] };
  return { take: sorted.slice(0, max), rest: sorted.slice(max) };
}

interface CardState { delta: number; base: number }

/** P14_0ad7 (data part): a leaving period that has passed is cleared; in the training card an already planned
 *  training is undone in the record (LG := LG before the training) and its delta becomes the slider value */
function cardOpen(c: Ctx, p: Person, mode: Mode): CardState {
  if (p.leave !== 0 && p.leave < c.n) p.leave = 0;
  const st: CardState = { delta: 0, base: 0 };
  if (mode === Mode.Train) {
    if (p.it) {
      const rl = Round(p.lg), rt = Round(p.targetLg);
      st.base = s16(rl + idiv(rt - rl, 2));
      p.lg = real(st.base);
      st.delta = s16(s16(Round(p.targetLg)) - st.base);
    } else st.base = s16(Round(p.lg));
  }
  return st;
}

/** P14_15ce: closing the card applies the training and the dismissal */
function cardClose(c: Ctx, p: Person, mode: Mode, st: CardState) {
  if (mode === Mode.Train) {
    const d = st.delta;
    if (d > 0 && d <= 15) {
      p.it = 1;
      p.targetLg = radd(real(d), p.lg);
      p.lg = rsub(p.lg, real(d));                 // the training period itself runs at reduced LG
      p.itCost = rmul(real(d), c.ma.trainingCostPerPoint(p.q));
      if (!p.qu) p.leave = NONE;
    } else {
      p.targetLg = C0; p.itCost = C0; p.it = 0;
      if (!p.qu) p.leave = 0;
    }
  }
  if (mode === Mode.Dismiss) {
    const notice = c.ma.noticePeriod(p.q);
    if (p.ku === 1 && (p.leave === 0 || p.leave === NONE)) {
      p.leave = s16(notice + c.n);
      p.lg = rmul(p.lg, C075);
    } else if (p.ku === 0 && s16(p.leave - c.n) === notice) {
      p.leave = 0;
      p.lg = rdiv(p.lg, C075);
    }
  }
}

/** One card per marked person: pre-check, open, the measure (if not blocked), close, write back. The original
 *  writes the record back after every card, also when the measure was blocked or nothing was changed. */
function cardLoop(c: Ctx, idxs: number[], mode: Mode, check: ((c: Ctx, p: Person) => number) | null,
                  act: (p: Person, st: CardState, out: PersonOutcome) => void): ActionResult {
  const { take, rest } = marked(c, idxs, 100);
  const persons: PersonOutcome[] = [];
  for (const idx of take) {
    const p = c.person(idx), before = p.buf.slice();
    const code = check ? check(c, p) : 0;
    const out: PersonOutcome = { idx, pnr: p.pnr, blocked: code, changed: false };
    if (code) out.message = MESSAGES[code];
    const m = code ? Mode.Blocked : mode;
    const st = cardOpen(c, p, m);
    if (!code) act(p, st, out);
    cardClose(c, p, m, st);
    out.changed = before.some((b, i) => b !== p.buf[i]);
    persons.push(out);
  }
  c.staffDirty = true;
  c.commit();
  return { persons, notProcessed: rest };
}

/** Qualifizieren (card mode 0): on = start a qualification course q -> q+1 for the coming period(s), off = cancel
 *  one started in this period. Cost (booked by the period computation when the course ends): MA_P
 *  qualification cost of the level. Blocked: highest level, course from an earlier period, developed last
 *  period, dismissal/early retirement, sick, in-house training planned. */
export function qualify(g: Game, o: StaffOptions, idxs: number[], on = true): ActionResult {
  const c = new Ctx(g, o);
  return cardLoop(c, idxs, Mode.Qualify, checkQualify, (p, _st, out) => {
    out.cost = c.ma.qualificationCost(p.q).v;
    if (c.is2026 && on && p.lg.v < QUALIFY_WARN_LG)      // RULES2026 #26: hint of the help, no block
      out.warning = `Der Leistungsgrad liegt unter ${QUALIFY_WARN_LG} %: Der Mitarbeiter besteht die Qualifizierung nicht unbedingt innerhalb einer Periode.`;
    if (!!p.qu === on) return;
    if (p.qu) { p.qu = 0; if (!(p.leave > 1000)) p.leave = 0; }
    else { p.qu = 1; p.leave = courseEnd(c, p.q); }
  });
}

/** Fortbildung = in-house training (card mode 1): raise the LG by `points` (0..15; 0 = no training / undo).
 *  During the period the LG is lowered by the same amount; afterwards LG = old LG + points.
 *  Cost = points * MA_P training cost per point of the level. */
export function train(g: Game, o: StaffOptions, idxs: number[], points: number): ActionResult {
  if (!(Number.isInteger(points) && points >= 0 && points <= 15)) throw new ValidationError('Fortbildung: 0 bis 15 Punkte');
  const c = new Ctx(g, o);
  return cardLoop(c, idxs, Mode.Train, checkTrain, (p, st, out) => {
    st.delta = points;
    out.cost = rmul(real(points), c.ma.trainingCostPerPoint(p.q)).v;
  });
}

/** Entlassung (card mode 2): on = dismiss (leaving period = n + notice period of the level, LG x 0.75 at once).
 *  1997: a dismissal can only be withdrawn in the card session that set it, so `on = false` is blocked (code 3)
 *  once it has been applied. RULES2026 #30: withdrawn until the period is computed (leaving period and LG are
 *  restored). Cost shown: the pre-computed severance. */
export function dismiss(g: Game, o: StaffOptions, idxs: number[], on = true): ActionResult {
  const c = new Ctx(g, o);
  const r = cardLoop(c, idxs, Mode.Dismiss, checkDismiss, (p, _st, out) => {
    out.cost = p.severance.v;
    if (!!p.ku !== on) p.ku = p.ku === 0 ? 1 : 0;
  });
  if (c.is2026) {
    const set = dismissedNow(c);
    for (const x of r.persons) if (x.changed) { if (on) set.add(x.pnr); else set.delete(x.pnr); }
    writeDismissedNow(c, set);
  }
  return r;
}

/** RULES2026 #30: the dismissals the team gave in this period, per alternative, in KU<u>.DAT (a file of the new
 *  version, the period computation does not read it): records of three int16 (period, alternative, person
 *  number). Only these can be withdrawn; a resignation by the employee looks the same in the staff file. */
export const dismissedPath = (u: number) => `ARBDAT/PERSDAT/KU${u}.DAT`;
function dismissedNow(c: Ctx): Set<number> {
  const d = c.g.fs.readFile(c.path(dismissedPath(c.u))), out = new Set<number>();
  if (d) for (let i = 0; i + 6 <= d.length; i += 6) {
    const w = (k: number) => d[i + k] | (d[i + k + 1] << 8);
    if (w(0) === c.n && w(2) === c.alt) out.add(w(4));
  }
  return out;
}
function writeDismissedNow(c: Ctx, set: Set<number>) {
  const path = c.path(dismissedPath(c.u)), d = c.g.fs.readFile(path) ?? new Uint8Array(0), keep: number[][] = [];
  for (let i = 0; i + 6 <= d.length; i += 6) {
    const w = (k: number) => d[i + k] | (d[i + k + 1] << 8);
    if (w(0) === c.n && w(2) !== c.alt) keep.push([w(0), w(2), w(4)]);   // other alternatives of this period; older periods are dropped
  }
  for (const pnr of [...set].sort((a, b) => a - b)) keep.push([c.n, c.alt, pnr]);
  const out = new Uint8Array(keep.length * 6);
  keep.forEach((r, k) => r.forEach((v, j) => { out[k * 6 + j * 2] = v & 0xff; out[k * 6 + j * 2 + 1] = (v >> 8) & 0xff; }));
  c.g.fs.writeFile(path, out);
}

/** Frühpensionierung (card mode 3): on = early retirement (needs the early-retirement age, no dismissal; the
 *  person leaves after the next period computation, severance x 1.1); off = withdraw (not at the legal age). */
export function earlyRetire(g: Game, o: StaffOptions, idxs: number[], on = true): ActionResult {
  const c = new Ctx(g, o);
  return cardLoop(c, idxs, Mode.EarlyRetire, checkEarlyRetire, (p, _st, out) => {
    out.cost = rmul(p.severance, C11).v;
    if (!!p.p === on) return;
    let msg = 0;
    if (p.p === 0) {
      if (p.age < c.ma.earlyRetirementAge) msg = 1;
      else if (p.ku === 1) msg = 8;
      else { p.p = 1; p.ku = 1; }
    } else if (p.p === 1) {
      if (p.age >= c.ma.retirementAge) msg = 7;
      else { p.p = 0; if (p.ku) p.ku = 0; }
    }
    if (msg) out.message = MESSAGES[msg];
  });
}

/** Mindereinsatz (card mode 4): on = deploy one level lower for the coming period (q - 1 at once, wage unchanged);
 *  off = back to the own level. */
export function reduceDeployment(g: Game, o: StaffOptions, idxs: number[], on = true): ActionResult {
  const c = new Ctx(g, o);
  return cardLoop(c, idxs, Mode.Reduce, checkReduce, (p) => {
    if (!!p.me === on) return;
    if (p.me === 1) {
      p.me = 0;
      if (!(p.q + 1 >= 0 && p.q + 1 <= 10)) throw new ValidationError('Qualifikation außerhalb a0..b5');
      p.q = p.q + 1;
    } else if (p.me === 0) {
      // the pre-check ran already; the toggle repeats it (P14_12b2) with the same result
      if (!(p.q - 1 >= 0 && p.q - 1 <= 10)) throw new ValidationError('Qualifikation außerhalb a0..b5');
      p.me = 1; p.q = p.q - 1;
    }
  });
}

/** limits of the single wage change: [tariff, 200] DM/h for a-levels; b-levels [tariff, 900,000] DM/period */
export function wageLimits(g: Game, o: StaffOptions, idx: number) {
  const c = new Ctx(g, o), p = c.person(idx);
  return { min: c.ma.tariff(p.q).v, max: p.qByte <= 4 ? WAGE_MAX : c.is2026 ? SALARY_MAX_2026 : 900000, unit: p.qByte <= 4 ? 'DM/Std.' : 'DM/Per.' };
}

/** Lohn einer Person (card mode 5, OK of the card): wage or salary of the marked persons.
 *  1997 (P14_0663): a value that is not a number or equals the old wage changes nothing; otherwise it is capped
 *  at 200 DM/h or 900,000 DM/period and raised to the tariff. A string is parsed like the edit field (Val).
 *  RULES2026 #17: one range [tariff, max] with max 200 DM/h or 900,000 DM/period; outside -> ValidationError. */
export function setWage(g: Game, o: StaffOptions, idxs: number[], wage: number | string): ActionResult {
  const c = new Ctx(g, o);
  let v: R | null;
  if (typeof wage === 'string') { const [x, code] = ValR(encode(wage, 'latin-1')); v = code === 0 ? x : null; }
  else v = Number.isFinite(wage) ? toReal(wage) : null;
  if (c.is2026) {
    if (v === null) throw new ValidationError('Lohn: keine Zahl');
    for (const i of idxs) {
      const p = c.person(i), min = c.ma.tariff(p.q).v, max = p.qByte <= 4 ? WAGE_MAX : SALARY_MAX_2026;
      if (!(v.v >= min && v.v <= max)) throw new ValidationError(`Lohn von ${p.name}: ${min} bis ${max} ${p.qByte <= 4 ? 'DM/Std.' : 'DM/Per.'}`);
    }
  }
  return cardLoop(c, idxs, Mode.Wage, null, (p) => {
    if (v === null || v.v === p.wage.v) return;
    let w = v;
    const max = p.qByte <= 4 ? WAGE_MAX : 900000;
    if (!(real(max).v >= w.v)) w = real(max);
    const tariff = c.ma.tariff(p.q);
    if (!(tariff.v <= w.v)) w = tariff;
    p.wage = w;
  });
}

/** Lohnänderung in Prozent (P10_28a7): wage := (1 + pct/100) * wage for the marked persons, then kept within
 *  [tariff, 200] DM/h or [tariff, 999,999] DM/period (RULES2026 #17: 900,000). pct -100..100.
 *  `cancel` = the dialog was cancelled: 1997 still runs the loop with 0 % (clamping all marked wages);
 *  RULES2026 #18: nothing happens. 1997 processes at most 350 marked persons. */
export function changeWagesPercent(g: Game, o: StaffOptions, idxs: number[], pct: number, opts: { cancel?: boolean } = {}): ActionResult {
  if (!(Number.isInteger(pct) && pct >= -100 && pct <= 100)) throw new ValidationError('Value is not in the range -100 to 100.');
  const c = new Ctx(g, o);
  if (opts.cancel) { if (c.is2026) return { persons: [], notProcessed: [] }; pct = 0; }
  const { take, rest } = marked(c, idxs, 350);
  const salaryMax = real(c.is2026 ? SALARY_MAX_2026 : 999999);
  const persons: PersonOutcome[] = [];
  for (const idx of take) {
    const p = c.person(idx), before = p.buf.slice();
    p.wage = rmul(radd(rdiv(real(pct), C100), real(1)), p.wage);
    const q = p.qByte;
    if (q <= 10) {
      const max = q <= 4 ? real(WAGE_MAX) : salaryMax;
      if (p.wage.v > max.v) p.wage = max;
      const tariff = c.ma.tariff(q);
      if (!(tariff.v <= p.wage.v)) p.wage = tariff;
    }
    persons.push({ idx, pnr: p.pnr, blocked: 0, changed: before.some((b, i) => b !== p.buf[i]) });
  }
  c.staffDirty = true;
  c.commit();
  return { persons, notProcessed: rest };
}

/** what the card shows for a person and a mode (without changing anything): pre-check, LG 'x % ==> y %', cost */
export function cardInfo(g: Game, o: StaffOptions, idx: number, mode: 0 | 1 | 2 | 3 | 4 | 5) {
  const c = new Ctx(g, o);
  const p = new Person(c.person(idx).buf.slice());
  const checks = [checkQualify, checkTrain, checkDismiss, checkEarlyRetire, checkReduce];
  const blocked = mode === 5 ? 0 : checks[mode](c, p);
  const st = cardOpen(c, p, blocked ? Mode.Blocked : mode);
  const lg = p.lg;
  const pendingDismissal = p.ku !== 0 || (p.leave !== 0 && !p.it && !p.qu && p.leave !== NONE);
  let lgNow = pendingDismissal ? s16(Round(rdiv(lg, C075))) : s16(Round(lg));
  let lgAfter = p.ku !== 0 && (p.leave === 0 || p.leave === NONE) ? rmul(lg, C075).v
              : p.ku === 0 && p.leave !== 0 && !p.qu && p.leave !== NONE ? rdiv(lg, C075).v : lg.v;
  if (mode === 1 && !blocked) { lgNow = s16(st.base - st.delta); lgAfter = st.base + st.delta; }
  const q = p.q;
  let cost: number | undefined, text: string | undefined;
  if (mode === 0) { cost = c.ma.qualificationCost(q).v; text = `Ausbildung von ${QUAL_CODES[q] ?? '?'} nach ${QUAL_CODES[q + 1] ?? '?'}`; }
  if (mode === 1) cost = rmul(real(st.delta), c.ma.trainingCostPerPoint(q)).v;
  if (mode === 2) cost = p.severance.v;
  if (mode === 3) cost = rmul(p.severance, C11).v;
  const leaves = p.leave >= c.n && p.leave !== NONE ? (p.qu ? `(ist in Per. ${p.leave - 1} weg)` : `(ist ab Per. ${p.leave} weg)`) : null;
  return {
    idx, pnr: p.pnr, mode, blocked, message: blocked ? MESSAGES[blocked] : undefined, lgNow, lgAfter, cost, text, leaves,
    trainingPoints: mode === 1 ? st.delta : undefined, measureSet: [p.qu, p.it, p.ku, p.p, p.me, 0][mode] === 1,
    wage: mode === 5 ? { value: p.wage.v, ...wageLimits(g, o, idx) } : undefined,
  };
}

// ================================================================================= Kurzarbeit
/** state of the short-time work dialog per a-level (P11_075d): on if anybody of the level has KA; hours of the
 *  last record of the level (short-time hours stay one period after KA ends, which blocks two periods in a row) */
export function shortTimeState(g: Game, o: StaffOptions) {
  const c = new Ctx(g, o);
  const s = loadShortTime(c);
  return [0, 1, 2, 3, 4].map(q => ({ qual: QUAL_CODES[q], on: !!s.flags[q], hours: s.hours[q], max: SHORT_TIME_MAX[q], blocked: shortTimeBlock(c, s, q) }));
}
function loadShortTime(c: Ctx) {
  const flags = [0, 0, 0, 0, 0], hours = [0, 0, 0, 0, 0];
  for (const p of c.persons) if (p.q >= 0 && p.q <= 4) { if (p.ka) flags[p.q] = 1; hours[p.q] = p.kaHours; }
  return { flags, hours };
}
/** why a click on the box of level q is refused (null = allowed) */
function shortTimeBlock(c: Ctx, s: { flags: number[]; hours: number[] }, q: number): string | null {
  if (c.persons.some(p => p.q === q && p.hired === c.n)) return SHORT_TIME_MESSAGES.hired;               // P_KURZ_2
  if (!s.flags[q] && s.hours[q] !== 0) return SHORT_TIME_MESSAGES.consecutive;                           // P_KURZ_1
  return null;
}

/** 'Lohnersparnis' (P_KURZ_3) for `hours` of short-time work of level q: total saving in DM per period and the
 *  average per person. 1997 (P11_00d9, P11_0675): all persons of the level, a person on Mindereinsatz at its real
 *  level. RULES2026 #28: only persons who work in the period (not sick, not in a course, not leaving). */
export function shortTimeSavings(g: Game, o: StaffOptions, q: number, hours: number) {
  const c = new Ctx(g, o);
  let n = 0, sum = C0;
  for (const p of c.persons) {
    let lvl = p.q;
    if (c.is2026) {
      if (p.kr || p.qu || p.ku || p.p) continue;
    } else if (p.me === 1) {
      if (!(lvl >= 0 && lvl <= 3)) continue;
      lvl = lvl + 1;
    }
    if (lvl !== q) continue;
    n++; sum = radd(sum, p.wage);
  }
  const total = rmul(real(hours), sum);
  const average = n ? rdiv(total, real(n)) : C0;
  return { persons: n, totalPerPeriod: total.v, averagePerPerson: average.v, message: n === 0 ? SHORT_TIME_MESSAGES.noStaff : undefined };
}

/** Kurzarbeit dialog with OK. `plan[q]` = desired cut in hours for a-level q (0 = no short-time work; levels not
 *  in the plan stay as they are). A change is a click on the level's box: refused if applicants of the level were
 *  hired in this period or if the level had short-time work last period; turning it on asks for the hours
 *  (0..192 a0-a2, 168 a3, 144 a4). OK (P11_087f) then writes every a-level record: KA and the hours of its level,
 *  overtime 0 while on short-time work. */
export function setShortTime(g: Game, o: StaffOptions, plan: Partial<Record<0 | 1 | 2 | 3 | 4, number>>) {
  const c = new Ctx(g, o);
  const s = loadShortTime(c);
  const levels: { qual: string; refused?: string }[] = [];
  for (const [k, h] of Object.entries(plan)) {
    const q = Number(k);
    if (!(q >= 0 && q <= 4)) throw new ValidationError('Kurzarbeit nur für a0 bis a4');
    if (!(Number.isInteger(h) && h! >= 0 && h! <= SHORT_TIME_MAX[q])) throw new ValidationError(`Die Zahl soll zwischen 0 und ${SHORT_TIME_MAX[q]} sein.`);
    const out: { qual: string; refused?: string } = { qual: QUAL_CODES[q] };
    levels.push(out);
    const click = (): boolean => {
      const why = shortTimeBlock(c, s, q);
      if (why) { out.refused = why; return false; }
      return true;
    };
    if (s.flags[q]) {
      if (h === s.hours[q]) continue;
      if (!click()) continue;
      s.hours[q] = 0; s.flags[q] = 0;
    }
    if (h! > 0) {
      if (!click()) continue;
      s.hours[q] = h!; s.flags[q] = 1;
    }
  }
  for (const p of c.persons) {
    if (!(p.q >= 0 && p.q <= 4)) continue;
    if (s.flags[p.q]) { p.ka = 1; p.kaHours = s.hours[p.q]; p.overtime = 0; }
    else { p.ka = 0; p.kaHours = s.hours[p.q]; }
  }
  c.staffDirty = true;
  c.commit();
  return { levels, state: [0, 1, 2, 3, 4].map(q => ({ qual: QUAL_CODES[q], on: !!s.flags[q], hours: s.hours[q] })) };
}

// ================================================================================= Einsatz (deployment)
/** LG points subtracted for an overtime change old -> new (negative = gain); P13_2407 */
function overtimeLgDelta(c: Ctx, nw: number, old: number): number {
  let d = 0;
  if (nw < old) {
    if (nw >= 60) d = 0;
    if (nw >= 40 && nw < 60) d = old >= 60 ? -2 : 0;
    if (nw >= 20 && nw < 40) d = old >= 60 ? -3 : old >= 40 ? -1 : 0;
    if (nw >= 10 && nw < 20) d = old >= 60 ? -4 : old >= 40 ? -2 : old >= 20 ? -1 : 0;
    if (nw < 10) d = old >= 60 ? -4 : old >= 40 ? -3 : old >= 20 ? (c.is2026 ? -2 : -4) : old >= 10 ? -3 : 0;   // RULES2026 #25
  }
  if (nw > old) {
    if (nw < 10) d = 0;
    if (nw >= 10 && nw < 20) d = old < 10 ? 3 : 0;
    if (nw >= 20 && nw < 40) d = old < 10 ? 4 : old < 20 ? 1 : 0;
    if (nw >= 40 && nw < 60) d = old < 10 ? 5 : old < 20 ? 2 : old < 40 ? 1 : 0;
    if (nw >= 60) { if (old < 10) d = 7; else if (old < 20) d = 4; else if (old < 40) d = 3; else if (old < 60) d = 2; if (old > 60) d = 0; }
  }
  return d;
}

/** Personaleinsatz: assign person `idx` to row 1..4 of its column (a-levels: machine type 1..4; b-levels:
 *  1 Marketing, 2 F&E, 3 Vertrieb, 4 Verwaltung; b5 anywhere = management). A move from one place to another is a
 *  transfer: LG - 3 and the transfer counter of the alternative + 1 (culture -0.002 each). a-levels: the overtime
 *  is set to `overtime` with an LG change by the size of the change (more overtime costs LG, less gains).
 *  1997: there is no overtime input, so the overtime always becomes 0. RULES2026 #24: input 0..90 hours, none
 *  during short-time work; default = keep the current overtime.
 *  The Einsatz window then repaints the production view, which stores the staff minutes in the alternative. */
export function deploy(g: Game, o: StaffOptions, idx: number, row: number, overtime?: number) {
  const c = new Ctx(g, o);
  const p0 = c.person(idx);
  if (!(Number.isInteger(row) && row >= 1 && row <= 4)) throw new ValidationError('Einsatzstelle: Zeile 1 bis 4');
  if (p0.qu || p0.kr) throw new ValidationError('Personen in Qualifizierung oder krank können nicht eingesetzt werden');
  const aLevel = p0.q >= 0 && p0.q <= 4;
  if (!(p0.q >= 0 && p0.q <= 10)) throw new ValidationError('Qualifikation außerhalb a0..b5');
  let ot = 0;
  if (c.is2026) {
    ot = overtime ?? (aLevel ? p0.overtime : 0);
    if (aLevel) {
      if (!(Number.isInteger(ot) && ot >= 0 && ot <= OVERTIME_MAX)) throw new ValidationError('Mehr als 90 Überstunden sind unzulässig.');
      if (p0.ka && ot > 0) throw new ValidationError('Bei Kurzarbeit sind Überstunden unzulässig.');
    } else if (ot) throw new ValidationError('Überstunden sind nur in der Produktion möglich.');
  } else if (overtime) throw new ValidationError('1997: keine Überstundeneingabe');

  let transfers = readTransfers(c);
  // P13_2407 works on the list's copy of the record and writes it over the first record with the same PNR
  const p = new Person(p0.buf.slice());
  let target: number, d = 0;
  if (aLevel) { target = row; d = overtimeLgDelta(c, ot, p.overtime); }
  else target = row + 4;
  const transfer = p.pos !== 8 && target - 1 !== p.pos;
  if (transfer) { transfers++; d += 3; }
  p.pos = target - 1;
  if (target <= 4) {
    if (!(real(d).v >= p.lg.v)) p.lg = rsub(p.lg, real(d));
    p.overtime = ot;
    p.dept = 4;
  } else p.dept = target - 5;
  const at = c.is2026 ? idx : c.persons.findIndex(x => x.pnr === p.pnr);
  c.persons[at].buf.set(p.buf);
  c.staffDirty = true;
  g.fs.writeFile(transfersPath(c), Uint8Array.of(transfers & 0xff, (transfers >> 8) & 0xff));
  c.commit();
  if (!c.is2026) writeStaffMinutes(c);
  return { idx, pnr: p.pnr, transfer, transfers, lg: p.lg.v, overtime: p.overtime, position: p.pos };
}

/** Undo a measure of this period ('rückgängig' on the card, or switching short-time work off). */
export function undoMeasure(g: Game, o: StaffOptions, idxs: number[], measure: 'qualification' | 'training' | 'dismissal' | 'earlyRetirement' | 'reducedDeployment'): ActionResult {
  switch (measure) {
    case 'qualification': return qualify(g, o, idxs, false);
    case 'training': return train(g, o, idxs, 0);
    case 'dismissal': return dismiss(g, o, idxs, false);
    case 'earlyRetirement': return earlyRetire(g, o, idxs, false);
    case 'reducedDeployment': return reduceDeployment(g, o, idxs, false);
  }
}
