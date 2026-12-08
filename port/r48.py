"""Exact Borland Pascal 7 'Real' (6-byte Real48) semantics.

Every Real48 value is exactly representable as a Python float (40-bit mantissa), so values are
held in the float subclass R; every arithmetic operation re-implements the System unit's rounding
(verified bit-for-bit against the original runtime under emulation, see rtlemu.py / test_r48.py).
"""
import struct, math
from fractions import Fraction

class RealOverflow(Exception):
    pass

def _unpack(x):
    """float -> (sign, exp(BP biased), mant 40-bit incl hidden) ; zero -> (0,0,0)"""
    if x == 0: return (0, 0, 0)
    s = -1 if x < 0 else 1
    m, e = math.frexp(abs(x))      # abs = m * 2^e, m in [0.5,1)
    mant = int(m * (1 << 40))      # exact for Real48 values
    return (s, e + 128, mant)       # value = mant * 2^(exp-129-39)

def _pack(s, M, e2):
    """value = s * M * 2^e2 (M>0 int, arbitrary size) -> rounded Real48 float (nearest, ties away)"""
    if M == 0: return R(0.0)
    nb = M.bit_length()
    if nb > 40:
        sh = nb - 40
        q = M >> sh
        rem = M - (q << sh)
        if rem >= (1 << (sh - 1)): q += 1
        M = q; e2 += sh
        if M >> 40: M >>= 1; e2 += 1
    else:
        M <<= (40 - nb); e2 -= (40 - nb)
    # exponent byte = e2 + 39 + 129 + ... : value = M * 2^e2 with M in [2^39,2^40)
    expb = e2 + 39 + 129
    if expb <= 0: return R(0.0)
    if expb > 255: raise RealOverflow('runtime error 205')
    return R(math.ldexp(s * M, e2))

def q(x):
    """quantise an arbitrary number to Real48 (as RFloat/assignment would)"""
    if isinstance(x, R): return x
    if isinstance(x, int):
        if x == 0: return R(0.0)
        return _pack(-1 if x < 0 else 1, abs(x), 0)
    if isinstance(x, float):
        if x == 0: return R(0.0)
        fr = Fraction(x)
        return _pack(-1 if fr < 0 else 1, abs(fr.numerator), 0) if fr.denominator == 1 else _fromfrac(fr)
    if isinstance(x, Fraction): return _fromfrac(x)
    raise TypeError(type(x))

def _fromfrac(fr):
    if fr == 0: return R(0.0)
    s = -1 if fr < 0 else 1
    fr = abs(fr)
    # scale to >= 2^42 integer part
    k = 0
    n, d = fr.numerator, fr.denominator
    sh = max(0, 48 - (n.bit_length() - d.bit_length()))
    qn, rem = divmod(n << sh, d)
    M = qn * 2 + (1 if rem else 0)   # sticky bit
    return _pack(s, M, -sh - 1)

def radd(a, b):
    a = q(a); b = q(b)
    sa, ea, ma = _unpack(a); sb, eb, mb = _unpack(b)
    if ea == 0: return b
    if eb == 0: return a
    if (ea, ma) < (eb, mb): sa, ea, ma, sb, eb, mb = sb, eb, mb, sa, ea, ma
    d = ea - eb
    if d > 40:            # the runtime returns the larger operand unchanged (verified, seg24:1522)
        return R(float(a)) if (ea, ma) == _unpack(float(a))[1:] else R(float(b))
    G = 8
    MA = ma << G
    MB = (mb << G) >> d if d < 64 else 0
    M = MA + MB if sa == sb else MA - MB
    if M == 0: return R(0.0)
    return _pack(sa, M, ea - 129 - 39 - G)

def rsub(a, b):
    return radd(a, -q(b))

def rmul(a, b):
    a = q(a); b = q(b)
    sa, ea, ma = _unpack(a); sb, eb, mb = _unpack(b)
    if ea == 0 or eb == 0: return R(0.0)
    return _pack(sa * sb, ma * mb, (ea - 129 - 39) + (eb - 129 - 39))

def rdiv(a, b):
    a = q(a); b = q(b)
    if b == 0: raise ZeroDivisionError('runtime error 200')
    if a == 0: return R(0.0)
    return _fromfrac(Fraction(float(a)) / Fraction(float(b)))

def rcmp(a, b):
    a = float(q(a)); b = float(q(b))
    return (a > b) - (a < b)

def trunc(a):
    a = float(q(a)); return int(a)

def round_(a):
    a = float(q(a))
    r = math.floor(abs(a) + 0.5)
    return int(r if a >= 0 else -r)

def rint(a):
    return R(float(math.trunc(float(a)))) if abs(a) < 2**53 else q(a)

def rfrac(a):
    return rsub(a, rint(a))

class R(float):
    """Real48 value. Arithmetic follows BP7 rounding. Ints are converted exactly (RFloat)."""
    __slots__ = ()
    def __add__(s, o): return radd(s, o)
    def __radd__(s, o): return radd(o, s)
    def __sub__(s, o): return rsub(s, o)
    def __rsub__(s, o): return rsub(o, s)
    def __mul__(s, o): return rmul(s, o)
    def __rmul__(s, o): return rmul(o, s)
    def __truediv__(s, o): return rdiv(s, o)
    def __rtruediv__(s, o): return rdiv(o, s)
    def __neg__(s): return R(-float(s))
    def __abs__(s): return R(abs(float(s)))
    def __repr__(s): return f"R({float(s)!r})"

def to_bytes(x):
    x = q(x)
    s, e, m = _unpack(float(x))
    if e == 0: return b'\0' * 6
    frac = m & ((1 << 39) - 1)
    b = bytearray([e]) + bytearray(frac.to_bytes(5, 'little'))
    if s < 0: b[5] |= 0x80
    return bytes(b)

def from_bytes(b):
    e = b[0]
    if e == 0: return R(0.0)
    sign = -1 if b[5] & 0x80 else 1
    frac = ((b[5] & 0x7f) << 32) | int.from_bytes(b[1:5], 'little')
    return R(math.ldexp(sign * ((1 << 39) | frac), e - 129 - 39))

def from_words(ax, bx, dx):
    return from_bytes(struct.pack('<HHH', ax & 0xffff, bx & 0xffff, dx & 0xffff))
