import { readFileSync } from 'node:fs';
import { R, radd, rsub, rmul, rdiv, q, toBytes, fromBytes, trunc, round_, rint } from '../rt/r48.ts';
import { strReal } from '../rt/bpstr.ts';
const V = JSON.parse(readFileSync(new URL('./r48_vectors.json', import.meta.url), 'utf8'));
const hx = (h: string) => Uint8Array.from(h.match(/../g)!.map(x => parseInt(x, 16)));
const th = (b: Uint8Array) => Array.from(b).map(x => x.toString(16).padStart(2, '0')).join('');
let bad = 0; const byop: Record<string, number> = {};
for (const v of V) {
  const a = fromBytes(hx(v.a)), b = fromBytes(hx(v.b));
  let r: any;
  try {
    switch (v.op) {
      case 'add': r = th(toBytes(radd(a, b))); break;
      case 'sub': r = th(toBytes(rsub(a, b))); break;
      case 'mul': r = th(toBytes(rmul(a, b))); break;
      case 'div': r = th(toBytes(rdiv(a, b))); break;
      case 'q': { const dv = new DataView(hx(v.x).buffer); r = th(toBytes(q(dv.getFloat64(0, true)))); break; }
      case 'str': r = strReal(a, v.w, v.d); break;
      case 'trunc': r = trunc(a); break;
      case 'round': r = round_(a); break;
      case 'int': r = th(toBytes(rint(a))); break;
    }
  } catch (e) { r = 'ERR'; }
  if (r !== v.r) { bad++; byop[v.op] = (byop[v.op] || 0) + 1; if (bad < 8) console.log('MISMATCH', v, r); }
}
console.log(`${V.length} vectors, ${bad} mismatches`, byop);
