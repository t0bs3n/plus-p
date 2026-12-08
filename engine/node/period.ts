// Node driver: run one 'Neue Periode' of the translated engine on a game directory.
// usage: node period.ts GAMEDIR OUTDIR [--trace FILE]
import { readFileSync, writeFileSync, readdirSync, statSync, mkdirSync, rmSync } from 'node:fs';
import { join, dirname } from 'node:path';
import * as rt from '../rt/rt.ts';
import { P, STEPS } from '../gen/index.ts';

const IMG = new URL('../image/', import.meta.url).pathname;

export function loadDir(dir: string): rt.VFS {
  const fs = new rt.VFS();
  const walk = (abs: string, rel: string) => {
    for (const name of readdirSync(abs)) {
      if (name === '.gitkeep') continue;          // placeholder that keeps empty template folders in git
      const a = join(abs, name), r = rel ? rel + '/' + name : name;
      if (statSync(a).isDirectory()) { fs.mkdir(r); walk(a, r); }
      else fs.writeFile(r, new Uint8Array(readFileSync(a)));
    }
  };
  walk(dir, '');
  return fs;
}
export function saveDir(fs: rt.VFS, dir: string) {
  rmSync(dir, { recursive: true, force: true }); mkdirSync(dir, { recursive: true });
  for (const d of fs.dirs.values()) if (d) mkdirSync(join(dir, d), { recursive: true });
  for (const [p, data] of fs.list()) { mkdirSync(dirname(join(dir, p)), { recursive: true }); writeFileSync(join(dir, p), data); }
}
export function machine(fs: rt.VFS): rt.Machine {
  const meta = JSON.parse(readFileSync(IMG + 'image.json', 'utf8'));
  const ds = new Uint8Array(readFileSync(IMG + 'ds.bin'));
  const m = new rt.Machine(fs, ds, meta.ds_seg, null, meta.heap_next);
  for (const para of Object.keys(meta.code_segs)) m.segs.set(parseInt(para, 16), new Uint8Array(readFileSync(IMG + `seg_${para}.bin`)));
  const cfg = fs.readFile('_plusp.json');
  if (cfg) m.rules = JSON.parse(new TextDecoder().decode(cfg)).rules ?? 1997;
  return m;
}

/** step accessor over the machine (difftest.MA) */
class MA {
  m: rt.Machine; ds: number; skip = new rt.PySet();
  constructor(m: rt.Machine) { this.m = m; this.ds = m.ds_seg; }
  b(a: number) { return this.m.G.get('b', a); }
  w(a: number) { return this.m.G.get('w', a); }
  setw(a: number, v: number) { this.m.G.set('w', a, v); }
  U(u: number) { return this.m.at(this.m.G.get('p', 0xa768 + u * 4)); }
  Uset(u: number, off: number, kind: string, v: number) { const U = this.U(u); if (kind === 'b') U.set('b', off, v); else U.set('w', off, v); }
  Uget(u: number, off: number, kind: string) { const U = this.U(u); return kind === 'b' ? U.get('b', off) : U.get('uw', off); }
}

export function portStep(m: rt.Machine, step: any[]) {
  const [name, kind, seg, off, argf] = step;
  const A = new MA(m);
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

export function stateHash(m: rt.Machine) {
  let h = rt.crc32(m.segs.getv(m.ds_seg).subarray(0, 0xaa6e));
  for (const sg of m.segs.keys().sort((a: number, b: number) => a - b)) if (sg >= 0x8dd1 && sg !== m.ds_seg) h = rt.crc32(m.segs.getv(sg), h);
  return h;
}
export function installTrace(m: rt.Machine, out: string[]) {
  for (const k of Object.keys(P)) {
    const fn = P[k];
    if (!(k.startsWith('P') && typeof fn === 'function')) continue;
    P[k] = (mm: rt.Machine, ...a: any[]) => { const r = fn(mm, ...a); out.push(`${k} ${stateHash(mm).toString(16).padStart(8, '0')}`); return r; };
  }
}

export function runPeriod(fs: rt.VFS, trace?: string[]) {
  const m = machine(fs);
  if (trace) installTrace(m, trace);
  for (const st of STEPS) portStep(m, st);
  for (const f of m.files.values()) f.close();
  return m;
}

if (import.meta.main ?? process.argv[1]?.endsWith('period.ts')) {
  const [gamedir, outdir] = process.argv.slice(2);
  const ti = process.argv.indexOf('--trace');
  const trace: string[] | undefined = ti > 0 ? [] : undefined;
  const fs = loadDir(gamedir);
  const t = Date.now();
  try { runPeriod(fs, trace); }
  finally {
    if (trace) writeFileSync(process.argv[ti + 1], trace.join('\n') + '\n');
  }
  console.log(`period done in ${((Date.now() - t) / 1000).toFixed(2)}s`);
  saveDir(fs, outdir);
}
