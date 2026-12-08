// Exact re-implementation of BP7 System real-to-text conversion (Str/Write for Real48).
// TypeScript twin of port/bpstr.py.
import { R, q, rmul, rdiv, toBytes, fromBytes } from './r48.ts';

function hex(h: string): Uint8Array { const b = new Uint8Array(h.length / 2); for (let i = 0; i < b.length; i++) b[i] = parseInt(h.substr(i * 2, 2), 16); return b; }
const POW = ['810000000000', '8e000000401c', '9b000020bc3e', 'a80010a5d468', 'b604bfc91b0e',
  'c3acc5eb782d', 'd0cdce1bc253', 'def978393f01', 'eb2ba8adc51d', 'f8c97bce9740'].map(hex);

function mant(b: Uint8Array): bigint {
  return (BigInt(b[5] | 0x80) << 32n) | BigInt((b[1] | (b[2] << 8) | (b[3] << 16)) + b[4] * 2 ** 24);
}

/** seg24:2170: multiply a positive Real48 (bytes) by 10 using x + x/4, exponent+3 */
function x10(b: Uint8Array): Uint8Array {
  let e = b[0];
  if (e === 0) return b;
  const m = mant(b);
  const V = m << 8n;
  let s = V + (V >> 2n);
  if (s >> 48n) { s >>= 1n; e += 1; }
  s += 0x80n;
  if (s >> 48n) { s >>= 1n; e += 1; }
  e += 3;
  let m40 = (s >> 8n) & ((1n << 39n) - 1n);
  const out = new Uint8Array(6); out[0] = e & 0xff;
  for (let i = 1; i < 6; i++) { out[i] = Number(m40 & 0xffn); m40 >>= 8n; }
  return out;
}

/** seg24:20e4: x * 10^n (n in -38..38) with BP's table method */
function scale10(x: R, n: number): R {
  const an = Math.abs(n);
  let tv = POW[Math.floor(an / 4)];
  for (let i = 0; i < (an & 3); i++) tv = x10(tv);
  const t = fromBytes(tv);
  return n >= 0 ? rmul(x, t) : rdiv(x, t);
}

/** seg24:1f6f: 12 decimal digits and decimal exponent of |x| */
function digits(x: R): [string, number] {
  const b = toBytes(x);
  if (b[0] === 0) return ['000000000000', 0];
  let ax = (b[0] - 0x80) & 0xff;
  if (ax >= 0x80) ax -= 0x100;
  const prod = ax * 0x4d + 5;
  let cx = ((prod & 0xffff) >> 8);
  if (cx >= 0x80) cx -= 0x100;
  if (cx === -39) cx += 1;
  const y = scale10(new R(Math.abs(x.v)), -cx);
  let yb = toBytes(y);
  if (yb[0] < 0x81) { yb = x10(yb); cx -= 1; }
  const m = mant(yb);
  let V = (m << 8n) >> BigInt(0x84 - yb[0]);
  let out = '';
  for (let i = 0; i < 12; i++) {
    out += String.fromCharCode(0x30 + Number((V >> 44n) & 0xfn));
    V &= (1n << 44n) - 1n;
    V = (V * 10n) & ((1n << 48n) - 1n);
  }
  return [out, cx];
}

/** seg24:1e77: unpadded text of x with dec decimals (dec<0: scientific with -dec digits) */
export function realToStr(xin: R | number, dec: number): string {
  const x = q(xin);
  const neg = x.v < 0;
  dec = Math.max(-11, Math.min(11, dec));
  let [digs, e10] = digits(x);
  let buf: string[] = [...digs, ''];
  let si: number | null;
  if (dec >= 0) {
    si = dec + e10 + 1;
    if (si < 0) { buf = ['']; si = null; }
  } else si = -dec;
  if (si !== null) {
    if (si >= 12) si = 11;
    const c = buf[si]; buf[si] = '';
    buf = buf.slice(0, si + 1);
    if (c && c >= '5') {
      let k = si - 1;
      while (true) {
        if (k < 0) { buf = ['1', '']; e10 += 1; break; }
        buf[k] = String.fromCharCode(buf[k].charCodeAt(0) + 1);
        if (buf[k] <= '9') break;
        buf[k] = '';
        buf = buf.slice(0, k + 1);
        k -= 1;
      }
    }
  }
  digs = buf.join('');
  let pos = 0;
  const nd = () => (pos < digs.length ? digs[pos++] : '0');
  const out: string[] = [];
  if (dec >= 0) {
    if (neg) out.push('-');
    if (e10 < 0) out.push('0');
    else for (let i = 0; i < e10 + 1; i++) out.push(nd());
    if (dec) {
      out.push('.');
      let cx = e10 >= 0 ? -1 : e10, dx = dec;
      while (true) {
        cx += 1;
        if (cx === 0) break;
        out.push('0'); dx -= 1;
        if (dx === 0) break;
      }
      if (dx) for (let i = 0; i < dx; i++) out.push(nd());
    }
    return out.join('');
  }
  out.push(neg ? '-' : ' ');
  out.push(nd());
  let dx = dec + 1;
  if (dx !== 0) {
    out.push('.');
    while (dx !== 0) { out.push(nd()); dx += 1; }
  }
  out.push('E');
  let ee = e10;
  out.push(ee < 0 ? '-' : '+');
  ee = Math.abs(ee);
  out.push(String.fromCharCode(0x30 + Math.floor(ee / 10)), String.fromCharCode(0x30 + (ee % 10)));
  return out.join('');
}

/** Str(x:width:dec) / Write(x:width:dec) */
export function strReal(x: R | number, width: number, dec: number): string {
  if (dec < 0) { dec = 6 - width; if (dec > -2) dec = -2; }
  return realToStr(x, dec).padStart(width);
}
