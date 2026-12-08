// PLUS-P game API on top of the translated engine.
// The game state is the set of data files of the original (virtual file system); the engine (gen/) runs the
// original procedures on it. This module gives named access to the records (data/fields.ts), validated
// decision input, the period computation, new games and (de)serialisation.
import * as rt from '../rt/rt.ts';
import { P, STEPS } from '../gen/index.ts';
import { neues_spiel } from '../gen/neuesspiel.ts';
import { FIELDS, RECORD_SIZES, type Field } from '../data/fields.ts';

/** initial memory image of LE1.EXE (data segment and code segments, see port/mkimage.py) */
export interface Image { ds: Uint8Array; dsSeg: number; heapNext: number; codeSegs: Map<number, Uint8Array>; }

export const SIZE = { klein: 0, mittel: 1, gross: 2 } as const;

/** settings of the new version, stored as _plusp.json in the game root (the original never reads it) */
export interface Settings { rules?: 1997 | 2026; /** solo mode: computer-run companies and their management style */ opponents?: { [u: string]: string }; }
export function settings(fs: rt.VFS): Settings {
  const d = fs.readFile('_plusp.json');
  return d ? JSON.parse(new TextDecoder().decode(d)) : {};
}
export function setSettings(fs: rt.VFS, s: Settings) { fs.writeFile('_plusp.json', new TextEncoder().encode(JSON.stringify(s))); }

export function makeMachine(fs: rt.VFS, img: Image): rt.Machine {
  const m = new rt.Machine(fs, img.ds, img.dsSeg, null, img.heapNext);
  for (const [para, data] of img.codeSegs) m.segs.set(para, Uint8Array.from(data));
  m.rules = settings(fs).rules ?? 1997;
  return m;
}

/** step accessor over the machine (the driver part of P2_0c7f 'Neue Periode') */
class StepAccess {
  m: rt.Machine; ds: number; skip = new rt.PySet();
  constructor(m: rt.Machine) { this.m = m; this.ds = m.ds_seg; }
  b(a: number) { return this.m.G.get('b', a); }
  w(a: number) { return this.m.G.get('w', a); }
  setw(a: number, v: number) { this.m.G.set('w', a, v); }
  U(u: number) { return this.m.at(this.m.G.get('p', 0xa768 + u * 4)); }
  Uset(u: number, off: number, kind: string, v: number) { this.U(u).set(kind === 'b' ? 'b' : 'w', off, v); }
  Uget(u: number, off: number, kind: string) { return kind === 'b' ? this.U(u).get('b', off) : this.U(u).get('uw', off); }
}

export function runStep(m: rt.Machine, step: any[]) {
  const [name, kind, seg, off, argf] = step;
  const A = new StepAccess(m);
  if (kind === 'py') { argf(A); return; }
  const fn = P[`P${seg}_${off.toString(16).padStart(4, '0')}`];
  if (!fn) throw new Error('missing procedure for step ' + name);
  if (kind === 'bankrupt') {
    for (let u = 1; u <= A.b(0xa551); u++) if (A.Uget(u, 0xcb2, 'b') !== 0) fn(m, 0, u, m.ds_seg, 0xa56b);
    return;
  }
  const args = argf(A);
  if (args === null || args === undefined) return;
  fn(m, ...args);
}

// ------------------------------------------------------------------ records
const RECSIZE: Record<string, number> = RECORD_SIZES as any;
const byRec = new Map<string, Map<string, Field>>();
for (const f of FIELDS) {
  if (!byRec.has(f.rec)) byRec.set(f.rec, new Map());
  byRec.get(f.rec)!.set(f.id, f);
}
export function field(rec: string, id: string): Field {
  const f = byRec.get(rec)?.get(id);
  if (!f) throw new Error(`unknown field ${rec}.${id}`);
  return f;
}
function fieldOffset(f: Field, idx: number[]): number {
  const dims = f.dims ?? [];
  if (idx.length !== dims.length) throw new Error(`${f.rec}.${f.id} needs ${dims.length} index(es)`);
  let o = f.off;
  dims.forEach((d, i) => {
    if (!Number.isInteger(idx[i]) || idx[i] < d.from || idx[i] > d.to) throw new RangeError(`${f.id}: index ${d.name}=${idx[i]} outside ${d.from}..${d.to}`);
    o += (idx[i] - d.from) * d.stride;
  });
  return o;
}

/** a typed view of one record (a copy of the bytes, or a window into a file buffer) */
export class Record {
  rec: string; buf: Uint8Array; base: number;
  constructor(rec: string, buf: Uint8Array, base = 0) { this.rec = rec; this.buf = buf; this.base = base; }
  private v() { return new rt.View(this.buf, this.base); }
  get(id: string, ...idx: number[]): number | string | Uint8Array {
    const f = field(this.rec, id), o = fieldOffset(f, idx), v = this.v();
    switch (f.type) {
      case 'byte': return v.get('b', o);
      case 'sbyte': return v.get('sb', o);
      case 'char': return String.fromCharCode(v.get('b', o));
      case 'int16': return v.get('w', o);
      case 'uint16': return v.get('uw', o);
      case 'int32': return v.get('l', o);
      case 'real': return (v.get('r', o) as rt.R).v;
      case 'string': return rt.decode(v.get('s', o), 'cp437');
      case 'bytes': return v.bytes_at(o, f.len ?? 1);
    }
    throw new Error('type ' + f.type);
  }
  set(id: string, value: number | string, ...idx: number[]) {
    const f = field(this.rec, id), o = fieldOffset(f, idx), v = this.v();
    switch (f.type) {
      case 'byte': case 'sbyte': v.set('b', o, value); return;
      case 'char': v.set('b', o, typeof value === 'string' ? rt.encode(value, 'cp437')[0] : value); return;
      case 'int16': case 'uint16': v.set('w', o, value); return;
      case 'int32': v.set('l', o, value); return;
      case 'real': v.set('r', o, rt.q(Number(value))); return;
      case 'string': v.setstr(o, f.len ?? 255, rt.encode(String(value), 'cp437')); return;
    }
    throw new Error('cannot set ' + f.type);
  }
  /** all fields of this record as a plain object (arrays for dimensioned fields) */
  toJSON(filter?: (f: Field) => boolean) {
    const out: any = {};
    for (const f of byRec.get(this.rec)!.values()) {
      if (filter && !filter(f)) continue;
      const dims = f.dims ?? [];
      const rec = (prefix: number[]): any => {
        if (prefix.length === dims.length) { try { return this.get(f.id, ...prefix); } catch { return null; } }
        const d = dims[prefix.length]; const arr = [];
        for (let i = d.from; i <= d.to; i++) arr.push(rec([...prefix, i]));
        return arr;
      };
      out[f.id] = rec([]);
    }
    return out;
  }
}

export class ValidationError extends Error {}

/** RULES2026: input ranges that differ from the original (ENTSCHEIDUNGEN.md section 2) */
export const RANGES_2026: { [id: string]: [number, number] } = {
  advertisingBudget: [0, 2_000_000], distributionBudget: [0, 2_000_000], productPolicyBudget: [0, 2_000_000],  // no. 3
  advertisingShare: [0, 100], salesPromotionShare: [0, 100], directMailShare: [0, 100],
  logisticsShare: [0, 100], warehouseShare: [0, 100], travellingSalesShare: [0, 100],
  innovationShare: [0, 100], variationShare: [0, 100], serviceShare: [0, 100],
};
/** valid input range of a decision field under the given rule set */
export function decisionRange(f: Field, rules: number): [number, number] | undefined {
  return (rules >= 2026 && RANGES_2026[f.id]) || f.range;
}

// ------------------------------------------------------------------ the game
export class Game {
  fs: rt.VFS; img: Image;
  constructor(fs: rt.VFS, img: Image) { this.fs = fs; this.img = img; }

  /** 'Neues Spiel' of the leader program on a fresh installation template (persdat\mustdat + config.pp) */
  /** opts.open (default true): also run the opening 'Neue Periode' (period 0 -> 1) that the leader runs in the
   *  original before the teams can log in (after 'Neues Spiel' all companies are locked) */
  static create(template: rt.VFS, img: Image, opts: { companies: number; size?: number; labourMarket?: number; cycle?: number; leader?: string; open?: boolean; rules?: 1997 | 2026 }): Game {
    const fs = cloneFS(template);
    setSettings(fs, { rules: opts.rules ?? 2026 });
    const m = makeMachine(fs, img);
    P.P15_48d2(m); P.P18_2164(m, 0);
    if (!(opts.companies >= 1 && opts.companies <= 20)) throw new ValidationError('companies must be 1..20');
    neues_spiel(m, opts.companies, rt.encode(opts.leader ?? 'Planspielleiter', 'cp437'), opts.size ?? 0, opts.labourMarket ?? 0, opts.cycle ?? 0);
    for (const f of m.files.values()) f.close();
    const g = new Game(fs, img);
    if (opts.open ?? true) g.computePeriod();
    return g;
  }

  /** compute one period ('Neue Periode'); returns the new period number */
  /** Runs on a copy of the game state and replaces the state only when the period computation finished, so a
   *  runtime error can never leave a half-computed game. Rule set 1997: if the original's own staff-file bug
   *  stops the computation (a person deleted twice, MODELL.md 8 no. 10), the period is computed again with the
   *  guard for that single bug (Machine.guard) and `lastGuarded` is set. */
  lastGuarded = false;
  computePeriod(): number {
    const run = (guard: number) => {
      const fs = cloneFS(this.fs);
      const m = makeMachine(fs, this.img); m.guard = guard;
      try { for (const st of STEPS) runStep(m, st); }
      finally { for (const f of m.files.values()) f.close(); }
      return fs;
    };
    let fs: rt.VFS;
    this.lastGuarded = false;
    try { fs = run(0); }
    catch (e) {
      if ((settings(this.fs).rules ?? 1997) >= 2026) throw e;
      fs = run(1); this.lastGuarded = true;
    }
    this.fs = fs;
    return this.period;
  }

  // ---- files
  private file(path: string): Uint8Array {
    const d = this.fs.readFile(this.fs.resolve(path.split('/')));
    if (!d) throw new Error('missing file ' + path);
    return d;
  }
  private writeRecordAt(path: string, size: number, index: number, rec: Record) {
    const full = this.fs.resolve(path.split('/'));
    const e = this.fs.entry(full); if (!e) throw new Error('missing file ' + path);
    if ((index + 1) * size > e.size) throw new Error(`${path}: record ${index} beyond end`);
    e.data.set(rec.buf.subarray(rec.base, rec.base + size), index * size);
  }
  get haupt() { return new Record('haupt', this.file('HAUPT/haupt.dta')); }
  get period(): number { return this.haupt.get('period') as number; }
  get companies(): number { return this.haupt.get('companyCount') as number; }

  /** company record of the current state (after the last computed period), or of the previous period */
  company(u: number, which: 'current' | 'previous' = 'current'): Record {
    const d = this.file(`ARBDAT/u_${u}.udt`), n = d.length / RECSIZE.company;
    const k = which === 'current' ? n - 1 : n - 2;
    if (k < 0) throw new Error('no such period record');
    return new Record('company', d.slice(k * RECSIZE.company, (k + 1) * RECSIZE.company));
  }
  /** decision alternative 1..4 of company u (u_N_temp.dat) */
  alternative(u: number, alt: number): Record {
    if (!(alt >= 1 && alt <= 4)) throw new RangeError('alternative 1..4');
    const d = this.file(`ARBDAT/u_${u}_temp.dat`);
    return new Record('company', d.slice((alt - 1) * RECSIZE.company, alt * RECSIZE.company));
  }
  saveAlternative(u: number, alt: number, rec: Record) { this.writeRecordAt(`ARBDAT/u_${u}_temp.dat`, RECSIZE.company, alt - 1, rec); }
  /** fin.dat: key figures of company u (current or previous period) */
  fin(u: number, which: 'current' | 'previous' = 'current'): Record {
    const d = this.file('ARBDAT/fin.dat'), k = which === 'current' ? u - 1 : this.companies + u - 1;
    return new Record('fin', d.slice(k * RECSIZE.fin, (k + 1) * RECSIZE.fin));
  }
  /** every period record of company u (u_N.udt), oldest first */
  history(u: number): Record[] {
    const d = this.file(`ARBDAT/u_${u}.udt`), n = d.length / RECSIZE.company, out: Record[] = [];
    for (let k = 0; k < n; k++) out.push(new Record('company', d.slice(k * RECSIZE.company, (k + 1) * RECSIZE.company)));
    return out;
  }
  /** result report of company u for the last computed period (text with the original's markup characters) */
  report(u: number): string {
    const d = this.fs.readFile(this.fs.resolve(['ARBDAT', `ber_${u}.txt`]));
    return d ? rt.decode(d, 'cp437') : '';
  }
  companyName(u: number): string { return (this.haupt.get('companyName', u) as string) || `Unternehmen ${u}`; }
  environment(which: 'current' | 'previous' = 'current'): Record {
    const d = this.file('ARBDAT/env.tmp'), k = which === 'current' ? 0 : 1;
    return new Record('environment', d.slice(k * RECSIZE.environment, (k + 1) * RECSIZE.environment));
  }
  chooseAlternative(u: number, alt: number) {
    if (!(alt >= 1 && alt <= 4)) throw new ValidationError('alternative 1..4');
    const h = this.haupt; h.set('chosenAlternative', alt, u);
    this.writeRecordAt('HAUPT/haupt.dta', RECSIZE.haupt, 0, h);
  }
  /** set one decision field in an alternative, with the range check of the data dictionary */
  setDecision(u: number, alt: number, id: string, value: number | string, ...idx: number[]) {
    const f = field('company', id);
    if (f.role !== 'decision') throw new ValidationError(`${id} is not a decision field`);
    const range = decisionRange(f, settings(this.fs).rules ?? 1997);
    if (range && typeof value === 'number' && !(value >= range[0] && value <= range[1]))
      throw new ValidationError(`${id}: ${value} outside ${range[0]}..${range[1]}`);
    const rec = this.alternative(u, alt);
    rec.set(id, value, ...idx);
    this.saveAlternative(u, alt, rec);
  }

  // ---- persistence
  serialize(): Uint8Array { return packFS(this.fs); }
  static load(blob: Uint8Array, img: Image): Game { return new Game(unpackFS(blob), img); }
}

export function cloneFS(src: rt.VFS): rt.VFS {
  const fs = new rt.VFS();
  for (const d of src.dirs.values()) if (d) fs.mkdir(d);
  for (const [p, data] of src.list()) fs.writeFile(p, data);
  return fs;
}

// simple container: magic 'PPG1', then entries: u8 kind (1 dir, 2 file), u16 name length, name (utf-8), u32 size, data
export function packFS(fs: rt.VFS): Uint8Array {
  const enc = new TextEncoder(); const parts: Uint8Array[] = [enc.encode('PPG1')];
  const u16 = (n: number) => Uint8Array.of(n & 0xff, n >> 8);
  const u32 = (n: number) => Uint8Array.of(n & 0xff, (n >> 8) & 0xff, (n >> 16) & 0xff, (n >>> 24) & 0xff);
  for (const d of fs.dirs.values()) { if (!d) continue; const nb = enc.encode(d); parts.push(Uint8Array.of(1), u16(nb.length), nb); }
  for (const [p, data] of fs.list()) { const nb = enc.encode(p); parts.push(Uint8Array.of(2), u16(nb.length), nb, u32(data.length), data); }
  return rt.concatB(...parts);
}
export function unpackFS(b: Uint8Array): rt.VFS {
  const dec = new TextDecoder(); if (dec.decode(b.subarray(0, 4)) !== 'PPG1') throw new Error('not a PLUS-P game file');
  const fs = new rt.VFS(); let o = 4;
  while (o < b.length) {
    const kind = b[o]; const n = b[o + 1] | (b[o + 2] << 8); const name = dec.decode(b.subarray(o + 3, o + 3 + n)); o += 3 + n;
    if (kind === 1) fs.mkdir(name);
    else { const size = (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16)) + b[o + 3] * 2 ** 24; o += 4; fs.writeFile(name, b.subarray(o, o + size)); o += size; }
  }
  return fs;
}
