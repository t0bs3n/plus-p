// Exact Borland Pascal 7 'Real' (6-byte Real48) semantics. TypeScript twin of port/r48.py.
// Every Real48 value is exactly representable as a JS number (40-bit mantissa); values are held in
// the class R. Every operation re-implements the System unit's rounding (nearest, ties away from zero).

export class RealOverflow extends Error {
  constructor(msg = 'runtime error 205') { super(msg); }
}

export class R {
  v: number;
  constructor(v: number) { this.v = v; }
  valueOf(): number { return this.v; }
  toString(): string { return `R(${this.v})`; }
}

const TWO40 = 1n << 40n;

function bitlen(x: bigint): number { return x === 0n ? 0 : x.toString(2).length; }

// frexp for a positive finite double: x = m * 2^e, m in [0.5, 1)
function frexp(x: number): [number, number] {
  let e = Math.floor(Math.log2(x)) + 1;
  let m = x / 2 ** e;
  while (m >= 1) { m /= 2; e += 1; }
  while (m < 0.5) { m *= 2; e -= 1; }
  return [m, e];
}

/** number -> [sign, exp (BP biased), mant (40 bit incl. hidden)]; zero -> [0,0,0n] */
export function unpack(x: number): [number, number, bigint] {
  if (x === 0) return [0, 0, 0n];
  const s = x < 0 ? -1 : 1;
  const [m, e] = frexp(Math.abs(x));
  const mant = BigInt(Math.trunc(m * 2 ** 40));
  return [s, e + 128, mant];
}

/** value = s * M * 2^e2 (M > 0) -> rounded Real48 (nearest, ties away) */
export function pack(s: number, M: bigint, e2: number): R {
  if (M === 0n) return new R(0);
  const nb = bitlen(M);
  if (nb > 40) {
    const sh = nb - 40;
    let qv = M >> BigInt(sh);
    const rem = M - (qv << BigInt(sh));
    if (rem >= (1n << BigInt(sh - 1))) qv += 1n;
    M = qv; e2 += sh;
    if (M >> 40n) { M >>= 1n; e2 += 1; }
  } else {
    M <<= BigInt(40 - nb); e2 -= (40 - nb);
  }
  const expb = e2 + 39 + 129;
  if (expb <= 0) return new R(0);
  if (expb > 255) throw new RealOverflow();
  return new R(s * Number(M) * 2 ** e2);
}

function gcd(a: bigint, b: bigint): bigint { while (b) { [a, b] = [b, a % b]; } return a; }

/** exact rational sign * n / d (n, d > 0) -> Real48 (same steps as r48._fromfrac) */
export function fromFrac(s: number, n: bigint, d: bigint): R {
  if (n === 0n) return new R(0);
  const g = gcd(n, d); n /= g; d /= g;
  const sh = Math.max(0, 48 - (bitlen(n) - bitlen(d)));
  const num = n << BigInt(sh);
  const qn = num / d, rem = num % d;
  const M = qn * 2n + (rem ? 1n : 0n);
  return pack(s, M, -sh - 1);
}

/** exact decomposition of a finite double: |x| = M * 2^e (M integer) */
function decompose(x: number): [bigint, number] {
  const [m, e] = frexp(Math.abs(x));
  return [BigInt(m * 2 ** 53), e - 53];
}

/** quantise any number to Real48 (as RFloat / assignment would) */
export function q(x: R | number | boolean): R {
  if (x instanceof R) return x;
  if (typeof x === 'boolean') x = x ? 1 : 0;
  if (x === 0) return new R(0);
  if (!Number.isFinite(x)) throw new Error('q: non-finite');
  const s = x < 0 ? -1 : 1;
  if (Number.isInteger(x) && Math.abs(x) <= Number.MAX_SAFE_INTEGER) return pack(s, BigInt(Math.abs(x)), 0);
  const [M, e] = decompose(x);
  return pack(s, M, e);
}

export function radd(a: R | number, b: R | number): R {
  const A = q(a), B = q(b);
  let [sa, ea, ma] = unpack(A.v);
  let [sb, eb, mb] = unpack(B.v);
  if (ea === 0) return B;
  if (eb === 0) return A;
  if (ea < eb || (ea === eb && ma < mb)) { [sa, ea, ma, sb, eb, mb] = [sb, eb, mb, sa, ea, ma]; }
  const d = ea - eb;
  if (d > 40) {
    const ua = unpack(A.v);
    return (ua[1] === ea && ua[2] === ma) ? new R(A.v) : new R(B.v);
  }
  const G = 8n;
  const MA = ma << G;
  const MB = d < 64 ? (mb << G) >> BigInt(d) : 0n;
  const M = sa === sb ? MA + MB : MA - MB;
  if (M === 0n) return new R(0);
  return pack(sa, M, ea - 129 - 39 - 8);
}

export function rsub(a: R | number, b: R | number): R { return radd(a, new R(-q(b).v)); }

export function rmul(a: R | number, b: R | number): R {
  const A = q(a), B = q(b);
  const [sa, ea, ma] = unpack(A.v), [sb, eb, mb] = unpack(B.v);
  if (ea === 0 || eb === 0) return new R(0);
  return pack(sa * sb, ma * mb, (ea - 129 - 39) + (eb - 129 - 39));
}

export function rdiv(a: R | number, b: R | number): R {
  const A = q(a), B = q(b);
  if (B.v === 0) throw new ZeroDivisionError('runtime error 200');
  if (A.v === 0) return new R(0);
  const [sa, ea, ma] = unpack(A.v), [sb, eb, mb] = unpack(B.v);
  // a/b = (ma/mb) * 2^((ea-168)-(eb-168))
  const e = (ea - 168) - (eb - 168);
  let n = ma, d = mb;
  if (e >= 0) n <<= BigInt(e); else d <<= BigInt(-e);
  return fromFrac(sa * sb, n, d);
}

export class ZeroDivisionError extends Error {}

export function rcmp(a: R | number, b: R | number): number {
  const x = q(a).v, y = q(b).v;
  return (x > y ? 1 : 0) - (x < y ? 1 : 0);
}

export function trunc(a: R | number): number { return Math.trunc(q(a).v); }

export function round_(a: R | number): number {
  const x = q(a).v;
  const r = Math.floor(Math.abs(x) + 0.5);
  return x >= 0 ? r : -r;
}

export function rint(a: R | number): R {
  const x = a instanceof R ? a.v : a;
  return Math.abs(x) < 2 ** 53 ? new R(Math.trunc(x) + 0) : q(a);
}

export function rfrac(a: R | number): R { return rsub(a, rint(a)); }

export function toBytes(x: R | number): Uint8Array {
  const v = q(x).v;
  const [s, e, m] = unpack(v);
  const out = new Uint8Array(6);
  if (e === 0) return out;
  let frac = m & ((1n << 39n) - 1n);
  out[0] = e;
  for (let i = 1; i < 6; i++) { out[i] = Number(frac & 0xffn); frac >>= 8n; }
  if (s < 0) out[5] |= 0x80;
  return out;
}

export function fromBytes(b: ArrayLike<number>): R {
  const e = b[0];
  if (e === 0) return new R(0);
  const sign = b[5] & 0x80 ? -1 : 1;
  const frac = (b[5] & 0x7f) * 2 ** 32 + ((b[1] | (b[2] << 8) | (b[3] << 16)) + b[4] * 2 ** 24);
  return new R(sign * (2 ** 39 + frac) * 2 ** (e - 129 - 39));
}

export function fromWords(ax: number, bx: number, dx: number): R {
  const b = new Uint8Array(6);
  b[0] = ax & 0xff; b[1] = (ax >> 8) & 0xff; b[2] = bx & 0xff; b[3] = (bx >> 8) & 0xff; b[4] = dx & 0xff; b[5] = (dx >> 8) & 0xff;
  return fromBytes(b);
}

export { TWO40 };
