// bprt: Borland Pascal 7 runtime for the translated PLUS-P port. TypeScript twin of port/bprt.py.
// Memory-faithful: globals live in a 64 KB data segment at their original offsets, heap records are byte
// blocks at their original segment numbers, files live in a virtual file system (VFS) with DOS rules.
import { R, q, trunc as _trunc, round_ as _round, rint, rfrac, toBytes, fromBytes, fromWords, fromFrac, rdiv, rmul, radd } from './r48.ts';
import { strReal } from './bpstr.ts';
import { PyDict, encode, decode, concatB, RuntimeError } from './py.ts';

export class RunError extends Error {
  code: number;
  constructor(code: number, where = '') { super(`runtime error ${code} ${where}`); this.code = code; }
}

const num = (v: any): number => {
  if (typeof v === 'boolean') return v ? 1 : 0;
  if (v instanceof R) return Math.trunc(v.v);
  return Math.trunc(v);
};

// ------------------------------------------------------------------ memory views
/** accessor object for X.kind (e.g. r = L.r; r[-0xc] = ...) */
export class Acc {
  v: View; kind: string;
  constructor(v: View, kind: string) { this.v = v; this.kind = kind; }
  __getitem__(off: any) { return this.v.get(this.kind, num(off)); }
  __setitem__(off: any, val: any) { this.v.set(this.kind, num(off), val); }
}
export class View {
  buf: Uint8Array; base: number; seg: number | null;
  bp?: number; _saved_sp?: number;
  constructor(buf: Uint8Array, base = 0, seg: number | null = null) { this.buf = buf; this.base = base; this.seg = seg; }
  get(kind: string, off: number): any {
    const o = this.base + off, b = this.buf;
    switch (kind) {
      case 'b': return b[o];
      case 'sb': return b[o] > 127 ? b[o] - 256 : b[o];
      case 'w': { const v = b[o] | (b[o + 1] << 8); return v & 0x8000 ? v - 0x10000 : v; }
      case 'uw': return b[o] | (b[o + 1] << 8);
      case 'l': return (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24));
      case 'r': return fromBytes(b.subarray(o, o + 6));
      case 's': { const n = b[o]; return b.slice(o + 1, o + 1 + n); }
      case 'p': return [b[o + 2] | (b[o + 3] << 8), b[o] | (b[o + 1] << 8)];
    }
    throw new Error('view kind ' + kind);
  }
  set(kind: string, off: number, val: any) {
    const o = this.base + off, b = this.buf;
    switch (kind) {
      case 'b': case 'sb': b[o] = num(val) & 0xff; return;
      case 'w': case 'uw': { const v = num(val); b[o] = v & 0xff; b[o + 1] = (v >> 8) & 0xff; return; }
      case 'l': { const v = Number(BigInt.asUintN(32, BigInt(num(val)))); b[o] = v & 0xff; b[o + 1] = (v >>> 8) & 0xff; b[o + 2] = (v >>> 16) & 0xff; b[o + 3] = (v >>> 24) & 0xff; return; }
      case 'r': b.set(toBytes(val), o); return;
      case 'p': { const sg = num(val[0]), of = num(val[1]); b[o] = of & 0xff; b[o + 1] = (of >> 8) & 0xff; b[o + 2] = sg & 0xff; b[o + 3] = (sg >> 8) & 0xff; return; }
      case 's': throw new Error('use setstr(off, maxlen, value)');
    }
    throw new Error('view kind ' + kind);
  }
  setstr(off: number, maxlen: number, val: Uint8Array) {
    const v = val.subarray(0, maxlen); const o = this.base + off;
    this.buf[o] = v.length; this.buf.set(v, o + 1);
  }
  bytes_at(off: number, n: number) { const o = this.base + off; return this.buf.slice(o, o + n); }
  put_bytes(off: number, data: Uint8Array) { this.buf.set(data, this.base + off); }
  sub(off: number) { return new View(this.buf, this.base + off, this.seg); }
  get b() { return new Acc(this, 'b'); }
  get sb() { return new Acc(this, 'sb'); }
  get w() { return new Acc(this, 'w'); }
  get uw() { return new Acc(this, 'uw'); }
  get l() { return new Acc(this, 'l'); }
  get r() { return new Acc(this, 'r'); }
  get s() { return new Acc(this, 's'); }
  get p() { return new Acc(this, 'p'); }
  ptr(off = 0) { return [this.seg, this.base + off]; }
}

export class Frame extends View {
  constructor(size: number) { size = (size + 16) & ~1; super(new Uint8Array(size), size, null); }
}

/** typed access helpers used by the translated code: X.kind[off] */
export function ga(v: any, kind: string, off: any) {
  if (v instanceof View) return v.get(kind, typeof off === 'number' ? off : num(off));
  const seq = v[kind];
  if (seq instanceof PyDict) return seq.getv(off);
  return seq[off < 0 ? off + seq.length : off];
}
export function sa(v: any, kind: string, off: any, val: any) {
  if (v instanceof View) { v.set(kind, typeof off === 'number' ? off : num(off), val); return; }
  const seq = v[kind];
  if (seq instanceof PyDict) { seq.set(off, val); return; }
  seq[off < 0 ? off + seq.length : off] = val;
}

// ------------------------------------------------------------------ virtual file system
export function dos83(p: string): string {
  if (p === '.' || p === '..') return p;
  const i = p.indexOf('.');
  if (i < 0) return p.slice(0, 8);
  return p.slice(0, i).slice(0, 8) + '.' + p.slice(i + 1).slice(0, 3);
}

interface VEntry { path: string; data: Uint8Array; size: number; }
export class VFS {
  files = new Map<string, VEntry>();
  dirs = new Map<string, string>([['', '']]);
  static key(p: string) { return p.toLowerCase(); }
  /** resolve components case-insensitively like bprt.hostpath; returns the real-case path */
  resolve(parts: string[]): string {
    let cur = '';
    for (const p of parts) {
      const cand = cur ? cur + '/' + p : p;
      const k = VFS.key(cand);
      const hit = this.files.get(k)?.path ?? this.dirs.get(k);
      cur = hit ?? cand;
    }
    return cur;
  }
  isdir(p: string) { return this.dirs.has(VFS.key(p)); }
  isfile(p: string) { return this.files.has(VFS.key(p)); }
  parent(p: string) { const i = p.lastIndexOf('/'); return i < 0 ? '' : p.slice(0, i); }
  entry(p: string) { return this.files.get(VFS.key(p)); }
  create(p: string): VEntry {
    const e = { path: p, data: new Uint8Array(256), size: 0 };
    this.files.set(VFS.key(p), e); return e;
  }
  remove(p: string) { return this.files.delete(VFS.key(p)); }
  mkdir(p: string) { const parts = p.split('/'); for (let i = 1; i <= parts.length; i++) { const d = parts.slice(0, i).join('/'); if (!this.dirs.has(VFS.key(d))) this.dirs.set(VFS.key(d), d); } }
  writeFile(p: string, data: Uint8Array) { this.mkdir(this.parent(p)); const e = this.entry(p) ?? this.create(p); e.data = data.slice(); e.size = data.length; }
  readFile(p: string): Uint8Array | null { const e = this.entry(p); return e ? e.data.slice(0, e.size) : null; }
  list(): [string, Uint8Array][] { return [...this.files.values()].map(e => [e.path, e.data.slice(0, e.size)]); }
}

/** a Python-like file object on a VFS entry (unbuffered, like DOS typed files) */
export class VFile {
  e: VEntry; pos = 0; closed = false;
  constructor(e: VEntry) { this.e = e; }
  tell() { return this.pos; }
  seek(p: number, whence = 0) { this.pos = whence === 0 ? p : whence === 1 ? this.pos + p : this.e.size + p; return this.pos; }
  read(n = -1): Uint8Array {
    const end = n < 0 ? this.e.size : Math.min(this.e.size, this.pos + n);
    const out = this.e.data.slice(Math.min(this.pos, this.e.size), end);
    this.pos = Math.max(this.pos, end); return out;
  }
  write(b: Uint8Array) {
    const end = this.pos + b.length;
    if (end > this.e.data.length) { const nd = new Uint8Array(Math.max(end, this.e.data.length * 2)); nd.set(this.e.data.subarray(0, this.e.size)); this.e.data = nd; }
    if (this.pos > this.e.size) this.e.data.fill(0, this.e.size, this.pos);
    this.e.data.set(b, this.pos); this.pos = end;
    if (end > this.e.size) this.e.size = end;
    return b.length;
  }
  truncate(size: number | null = null) { const s = size ?? this.pos; if (s < this.e.size) this.e.size = s; else if (s > this.e.size) { this.seek(s); } return s; }
  readline(): Uint8Array {
    const d = this.e.data; let i = this.pos;
    while (i < this.e.size && d[i] !== 10) i++;
    const end = i < this.e.size ? i + 1 : i;
    const out = d.slice(this.pos, end); this.pos = end; return out;
  }
  close() { this.closed = true; }
  flush() {}
}

export class FileVar {
  name: Uint8Array = new Uint8Array(0); fh: VFile | null = null; recsize = 128; text = false; mode: string | null = null;
  close() { if (this.fh) this.fh.close(); this.fh = null; }
}

class IOFail extends Error { code: number; constructor(c: number) { super('io ' + c); this.code = c; } }

// ------------------------------------------------------------------ machine
export class Machine {
  fs: VFS; ds_seg: number; segs: PyDict; heap_next: number; G: View;
  files = new Map<any, FileVar>(); inoutres = 0; cwd = ''; trace: any = null; sp = 0xFFF0;
  RANDSEED = 0x2be4; codeseg: any = null; gamedir = '';
  /** rule set: 1997 = exactly the original; 2026 = corrected (ENTSCHEIDUNGEN.md) */
  rules = 1997;
  /** 1997 only: 1 = end a staff iteration after a deletion (avoids the original's crash, RULES2026 #10) */
  guard = 0;
  constructor(fs: VFS, ds: Uint8Array, ds_seg: number, heap: Map<number, Uint8Array> | null = null, heap_next = 0x9000) {
    this.fs = fs; this.ds_seg = ds_seg;
    this.segs = new PyDict();
    this.segs.set(ds_seg, Uint8Array.from(ds));
    if (heap) for (const [sg, d] of heap) this.segs.set(sg, Uint8Array.from(d));
    this.heap_next = heap_next;
    this.G = new View(this.segs.getv(ds_seg), 0, ds_seg);
  }
  // ---- frames
  frame(size: number) {
    const bp = this.sp - 4;
    const v = new View(this.segs.getv(this.ds_seg), bp, this.ds_seg);
    v.bp = bp; v._saved_sp = this.sp;
    this.sp = bp - size - 2;
    if (this.sp < 0xaa6e) throw new RunError(202, 'stack overflow');
    return v;
  }
  leave(L: View) { this.sp = L._saved_sp!; }
  link(bp: number) { const v = new View(this.segs.getv(this.ds_seg), bp, this.ds_seg); v.bp = bp; return v; }
  // ---- memory
  at(ptr: any[]) {
    const seg = num(ptr[0]), off = num(ptr[1]);
    if (!this.segs.has(seg)) throw new RunError(216, `bad pointer ${seg.toString(16)}:${off.toString(16)}`);
    return new View(this.segs.getv(seg), off, seg);
  }
  getmem(size: number) {
    const seg = this.heap_next; this.heap_next += Math.floor((size + 15) / 16) + 1;
    this.segs.set(seg, new Uint8Array(size));
    return [seg, 0];
  }
  freemem(_ptr: any, _size: number) {}
  // ---- RandSeed
  random(n: number) {
    const a = this.RANDSEED, G = this.G;
    let seed = (G.get('uw', a) | (G.get('uw', a + 2) << 16)) >>> 0;
    seed = (Math.imul(seed, 0x08088405) + 1) >>> 0;
    G.set('uw', a, seed & 0xffff); G.set('uw', a + 2, seed >>> 16);
    return Math.floor(seed * (n & 0xffff) / 2 ** 32) & 0xffff;
  }
  randomize() { this.G.set('uw', this.RANDSEED, 0x1234); this.G.set('uw', this.RANDSEED + 2, 0x5678); }
  // ---- files
  hostpath(name: any): string {
    let s = name instanceof Uint8Array ? decode(name, 'cp437') : String(name);
    s = s.replace(/\\/g, '/');
    if (s.length > 1 && s[1] === ':') s = s.slice(2);
    if (s.startsWith('/')) s = s.replace(/^\/+/, '');
    else if (this.cwd) s = this.cwd + '/' + s;
    const parts = s.split('/').filter(p => p && p !== '.').map(dos83);
    return this.fs.resolve(parts);
  }
  local_file() { return {}; }
  fv(addr: any): FileVar {
    let key: any = addr;
    if (typeof addr === 'number') key = `${this.ds_seg}:${addr}`;
    else if (Array.isArray(addr)) key = `${num(addr[0])}:${num(addr[1])}`;
    let f = this.files.get(key);
    if (!f) { f = new FileVar(); this.files.set(key, f); }
    return f;
  }
  ioresult() { const r = this.inoutres; this.inoutres = 0; return r; }
  _io(code: number) { if (code && this.inoutres === 0) this.inoutres = code; }
  private missing(hp: string) { return this.fs.isdir(this.fs.parent(hp)) ? 2 : 3; }

  assign(addr: any, name: Uint8Array) { const f = this.fv(addr); f.name = Uint8Array.from(name); f.close(); }
  reset(addr: any, recsize = 128) {
    const f = this.fv(addr); f.close(); f.text = false; f.recsize = recsize;
    if (this.inoutres) return;
    const hp = this.hostpath(f.name);
    if (this.fs.isdir(hp) && !this.fs.isfile(hp)) { this._io(5); return; }
    const e = this.fs.entry(hp);
    if (!e) { this._io(this.missing(hp)); return; }
    f.fh = new VFile(e);
  }
  rewrite(addr: any, recsize = 128) {
    const f = this.fv(addr); f.close(); f.text = false; f.recsize = recsize;
    if (this.inoutres) return;
    const hp = this.hostpath(f.name);
    if (!this.fs.isdir(this.fs.parent(hp))) { this._io(3); return; }
    const e = this.fs.entry(hp) ?? this.fs.create(hp);
    e.size = 0; f.fh = new VFile(e);
  }
  reset_text(addr: any) {
    const f = this.fv(addr); f.close(); f.text = true;
    if (this.inoutres) return;
    const hp = this.hostpath(f.name);
    const e = this.fs.entry(hp);
    if (!e) { this._io(this.missing(hp)); return; }
    f.fh = new VFile(e); f.mode = 'r';
  }
  rewrite_text(addr: any) {
    const f = this.fv(addr); f.close(); f.text = true;
    if (this.inoutres) return;
    const hp = this.hostpath(f.name);
    if (!this.fs.isdir(this.fs.parent(hp))) { this._io(3); return; }
    const e = this.fs.entry(hp) ?? this.fs.create(hp);
    e.size = 0; f.fh = new VFile(e); f.mode = 'w';
  }
  append_text(addr: any) {
    const f = this.fv(addr); f.close(); f.text = true;
    if (this.inoutres) return;
    const hp = this.hostpath(f.name);
    const e = this.fs.entry(hp);
    if (!e) { this._io(2); return; }
    const data = e.data.subarray(0, e.size);
    let pos = data.length;
    const tail = Math.max(0, data.length - (data.length % 128 || 128));
    const z = data.indexOf(0x1a, tail);
    if (z >= 0) pos = z;
    const fh = new VFile(e); fh.seek(pos); fh.truncate(); f.fh = fh; f.mode = 'w';
  }
  close(addr: any) {
    const f = this.fv(addr);
    if (this.inoutres) return;
    if (!f.fh) { this._io(103); return; }
    f.close();
  }
  erase(addr: any) {
    const f = this.fv(addr);
    if (this.inoutres) return;
    if (!this.fs.remove(this.hostpath(f.name))) this._io(2);
  }
  filesize(addr: any) {
    const f = this.fv(addr);
    if (this.inoutres) return 0;
    if (!f.fh) { this._io(103); return 0; }
    return Math.floor(f.fh.e.size / f.recsize);
  }
  seek(addr: any, n: number) {
    const f = this.fv(addr);
    if (this.inoutres) return;
    if (!f.fh) { this._io(103); return; }
    f.fh.seek(n * f.recsize);
  }
  truncate(addr: any) {
    const f = this.fv(addr);
    if (this.inoutres) return;
    if (!f.fh) { this._io(103); return; }
    f.fh.truncate();
  }
  eof(addr: any) {
    const f = this.fv(addr);
    if (this.inoutres) return false;
    if (!f.fh) { this._io(103); return true; }
    if (f.text) { const p = f.fh.pos; return p >= f.fh.e.size || f.fh.e.data[p] === 0x1a; }
    return f.fh.pos >= f.fh.e.size;
  }
  read_rec(addr: any, view: View, off = 0) {
    const f = this.fv(addr);
    if (this.inoutres) return;
    if (!f.fh) { this._io(103); return; }
    const data = f.fh.read(f.recsize);
    if (data.length < f.recsize) this._io(100);
    view.put_bytes(off, data);
  }
  write_rec(addr: any, view: View, off = 0) {
    const f = this.fv(addr);
    if (this.inoutres) return;
    if (!f.fh) { this._io(103); return; }
    f.fh.write(view.bytes_at(off, f.recsize));
  }
  // text output
  w_str(addr: any, val: any, width = 0) {
    const f = this.fv(addr);
    if (this.inoutres) return;
    if (!f.fh) { this._io(103); return; }
    let v: Uint8Array = typeof val === 'string' ? encode(val, 'latin-1') : Uint8Array.from(val);
    if (width > v.length) v = concatB(new Uint8Array(width - v.length).fill(32), v);
    f.fh.write(v);
  }
  w_long(addr: any, val: any, width = 0) { this.w_str(addr, encode(String(num(val)), 'latin-1'), width); }
  w_char(addr: any, ch: any, width = 0) { this.w_str(addr, typeof ch === 'number' ? Uint8Array.of(ch & 0xff) : Uint8Array.from(ch), width); }
  w_real(addr: any, val: any, width = 17, dec = -1) { this.w_str(addr, encode(strReal(val, width, dec), 'latin-1')); }
  w_ln(addr: any) { this.w_str(addr, Uint8Array.of(13, 10)); }
  r_ln(addr: any) {
    const f = this.fv(addr);
    if (!f.fh) { this._io(103); return new Uint8Array(0); }
    let line = f.fh.readline(); let n = line.length;
    while (n && (line[n - 1] === 10 || line[n - 1] === 13)) n--;
    return line.slice(0, n);
  }
  read_str(addr: any, maxlen = 255) {
    const f = this.fv(addr);
    if (this.inoutres) return new Uint8Array(0);
    if (!f.fh) { this._io(103); return new Uint8Array(0); }
    const out: number[] = [];
    while (out.length < maxlen) {
      const p = f.fh.pos;
      if (p >= f.fh.e.size) break;
      const c = f.fh.e.data[p];
      if (c === 13 || c === 10 || c === 0x1a) break;
      out.push(c); f.fh.pos++;
    }
    return Uint8Array.from(out);
  }
  readln(addr: any) {
    const f = this.fv(addr);
    if (this.inoutres) return;
    if (!f.fh) { this._io(103); return; }
    const fh = f.fh;
    while (true) {
      if (fh.pos >= fh.e.size) return;
      const c = fh.e.data[fh.pos++];
      if (c === 0x1a) { fh.pos--; return; }
      if (c === 13) { if (fh.pos < fh.e.size && fh.e.data[fh.pos] === 10) fh.pos++; return; }
      if (c === 10) return;
    }
  }
  eof_text(addr: any) {
    const f = this.fv(addr);
    if (this.inoutres) return true;
    if (!f.fh) { this._io(103); return true; }
    const p = f.fh.pos; return p >= f.fh.e.size || f.fh.e.data[p] === 0x1a;
  }
}

// ------------------------------------------------------------------ helpers mirroring System routines
export function Trunc(x: any) { return _trunc(x); }
export function Round(x: any) { return _round(x); }
export function Int(x: any) { return rint(q(x)); }
export function Frac(x: any) { return rfrac(q(x)); }
export function sqrt48(ain: any): R {
  const a = q(ain);
  if (a.v === 0) return new R(0);
  if (a.v < 0) throw new RunError(207);
  const ba = toBytes(a);
  let cl = (ba[0] + 0x80) & 0xff;
  cl = (((cl & 0x80 ? cl - 0x100 : cl) >> 1) & 0xff);
  cl = (cl + 0x80) & 0xff;
  const target = (cl - 0x14) & 0xff;
  const bx = ba.slice(); bx[0] = cl;
  let x = fromBytes(bx);
  while (true) {
    let t = radd(rdiv(a, x), x);
    const bt = toBytes(t); bt[0] = (bt[0] - 1) & 0xff;
    t = bt[0] ? fromBytes(bt) : new R(0);
    const d = radd(t, new R(-x.v));
    const de = toBytes(d)[0];
    x = t;
    if (!(de >= target)) break;
  }
  return x;
}
export function Sqrt(x: any) { const v = q(x); if (v.v < 0) throw new RunError(207); return sqrt48(v); }
export function StrL(n: any, width = 0) { return encode(String(num(n)).padStart(width), 'latin-1'); }
export function StrR(x: any, width = 17, dec = -1) { return encode(strReal(x, width, dec), 'latin-1'); }
export function Copy(sv: Uint8Array, index: number, count: number) {
  if (index < 1) index = 1;
  if (index > sv.length) return new Uint8Array(0);
  return sv.slice(index - 1, index - 1 + Math.max(0, count));
}
export function Pos(sub: Uint8Array, sv: Uint8Array) {
  outer: for (let i = 0; i + sub.length <= sv.length; i++) { for (let j = 0; j < sub.length; j++) if (sv[i + j] !== sub[j]) continue outer; return i + 1; }
  return 0;
}
export function Concat(...parts: Uint8Array[]) { return concatB(...parts).slice(0, 255); }
export function UpCase(c: number) { return c >= 0x61 && c <= 0x7a ? c - 32 : c; }
export function sx16(v: any) { v = num(v) & 0xffff; return v & 0x8000 ? v - 0x10000 : v; }
export function sx32(v: any) { v = Number(BigInt.asUintN(32, BigInt(num(v)))); return v >= 0x80000000 ? v - 0x100000000 : v; }
export function ovf16(v: number) { if (!(v >= -32768 && v <= 32767)) throw new RunError(215); return v; }
export function rng(v: number, lo: number, hi: number) { if (!(lo <= v && v <= hi)) throw new RunError(201); return v; }
export function idiv(a: any, b: any) {
  a = num(a); b = num(b);
  if (b === 0) throw new RunError(200);
  const qv = Math.floor(Math.abs(a) / Math.abs(b));
  return ((a >= 0) === (b >= 0) ? qv : -qv) + 0;
}
export function imod(a: any, b: any) { return num(a) - idiv(a, b) * num(b); }
export function K(ax: number, bx: number, dx: number) { return fromWords(ax, bx, dx); }

// ---- Val
export function ValL(sv: Uint8Array): [number, number] {
  const s = decode(sv, 'cp437');
  const m = /^\s*([+-]?(\$[0-9A-Fa-f]+|\d+))$/.exec(s);
  if (!m) {
    let i = 0;
    while (i < s.length && s[i] === ' ') i++;
    if (i < s.length && '+-'.includes(s[i])) i++;
    while (i < s.length && /\d/.test(s[i])) i++;
    return [0, s ? i + 1 : 1];
  }
  const t = m[1];
  const neg = t.startsWith('-');
  const body = t.replace(/^[+-]/, '');
  const v = body.startsWith('$') ? parseInt(body.slice(1), 16) : parseInt(body, 10);
  return [neg ? -v : v, 0];
}
export function ValR(sv: Uint8Array): [R, number] {
  const s = decode(sv, 'cp437');
  const m = /^\s*([+-]?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(s);
  if (!m) {
    let i = 0;
    while (i < s.length && s[i] === ' ') i++;
    if (i < s.length && '+-'.includes(s[i])) i++;
    while (i < s.length && /[\d.]/.test(s[i])) i++;
    return [new R(0), s ? i + 1 : 1];
  }
  const sign = m[1] === '-' ? -1 : 1;
  const frac = m[3] ?? '';
  let n = BigInt(m[2] + frac), d = 10n ** BigInt(frac.length);
  const ex = m[4] ? parseInt(m[4], 10) : 0;
  if (ex > 0) n *= 10n ** BigInt(ex); else if (ex < 0) d *= 10n ** BigInt(-ex);
  if (n === 0n) return [new R(0), 0];
  return [fromFrac(sign, n, d), 0];
}
export function GetDir(m: Machine, _drive = 0) { return encode('C:\\' + m.cwd.replace(/\//g, '\\'), 'latin-1'); }

/** CRC-32 (zlib) for state traces */
const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
export function crc32(b: Uint8Array, crc = 0) {
  crc = (crc ^ 0xffffffff) >>> 0;
  for (let i = 0; i < b.length; i++) crc = CRC[(crc ^ b[i]) & 0xff] ^ (crc >>> 8);
  return (crc ^ 0xffffffff) >>> 0;
}

export { rmul };
