"""Exact re-implementation of BP7 System real-to-text conversion (Str/Write for Real48)."""
import math
from r48 import R, rmul, rdiv, _unpack, from_bytes, to_bytes, q

_POW = [bytes.fromhex(h) for h in ['810000000000', '8e000000401c', '9b000020bc3e', 'a80010a5d468', 'b604bfc91b0e',
                                    'c3acc5eb782d', 'd0cdce1bc253', 'def978393f01', 'eb2ba8adc51d', 'f8c97bce9740']]

def _x10(b):
    """seg24:2170 - multiply a positive Real48 (bytes) by 10 using x + x/4, exponent+3"""
    e = b[0]
    if e == 0: return b
    m = ((b[5] | 0x80) << 32) | int.from_bytes(b[1:5], 'little')   # 40 bit with hidden
    V = m << 8
    s = V + (V >> 2)
    if s >> 48:
        s >>= 1; e += 1
    s += 0x80
    if s >> 48:
        s >>= 1; e += 1
    e += 3
    m40 = (s >> 8) & ((1 << 40) - 1)
    out = bytearray([e & 0xff]) + bytearray((m40 & ((1 << 39) - 1)).to_bytes(5, 'little'))
    return bytes(out)

def _scale10(x, n):
    """seg24:20e4 - x * 10^n (n in -38..38) with BP's table method"""
    an = abs(n)
    tv = _POW[an // 4]
    for _ in range(an & 3): tv = _x10(tv)
    t = from_bytes(tv)
    return rmul(x, t) if n >= 0 else rdiv(x, t)

def _digits(x):
    """seg24:1f6f - 12 decimal digits and decimal exponent of |x|"""
    b = to_bytes(x)
    if b[0] == 0: return '000000000000', 0
    ax = (b[0] - 0x80) & 0xff
    if ax >= 0x80: ax -= 0x100
    prod = ax * 0x4d + 5
    cx = (prod >> 8)
    if cx >= 0x80: cx -= 0x100
    cx = ((prod & 0xffff) >> 8)
    if cx >= 0x80: cx -= 0x100
    if cx == -39: cx += 1
    y = _scale10(R(abs(float(x))), -cx)
    yb = to_bytes(y)
    if yb[0] < 0x81:
        yb = _x10(yb); cx -= 1
    m = ((yb[5] | 0x80) << 32) | int.from_bytes(yb[1:5], 'little')
    V = (m << 8) >> (0x84 - yb[0])
    out = []
    for _ in range(12):
        out.append(chr(0x30 + ((V >> 44) & 0xf)))
        V &= (1 << 44) - 1
        V = (V * 10) & ((1 << 48) - 1)
    return ''.join(out), cx

def real_to_str(x, dec):
    """seg24:1e77 - unpadded text of x with dec decimals (dec<0: scientific with -dec digits)"""
    x = q(x)
    neg = float(x) < 0
    dec = max(-11, min(11, dec))
    digs, e10 = _digits(x)
    buf = list(digs) + ['']
    if dec >= 0:
        si = dec + e10 + 1
        if si < 0:
            buf = ['']; si = None
    else:
        si = -dec
    if si is not None:
        if si >= 12: si = 11
        c = buf[si]; buf[si] = ''
        buf = buf[:si + 1]
        if c and c >= '5':
            k = si - 1
            while True:
                if k < 0:
                    buf = ['1', '']; e10 += 1; break
                buf[k] = chr(ord(buf[k]) + 1)
                if buf[k] <= '9': break
                buf[k] = ''
                buf = buf[:k + 1]
                k -= 1
    digs = ''.join(buf)
    pos = [0]
    def nd():
        i = pos[0]
        if i < len(digs): pos[0] += 1; return digs[i]
        return '0'
    out = []
    if dec >= 0:
        if neg: out.append('-')
        if e10 < 0: out.append('0')
        else:
            for _ in range(e10 + 1): out.append(nd())
        if dec:
            out.append('.')
            cx = -1 if e10 >= 0 else e10; dx = dec
            while True:
                cx += 1
                if cx == 0: break
                out.append('0'); dx -= 1
                if dx == 0: break
            if dx:
                for _ in range(dx): out.append(nd())
        return ''.join(out)
    out.append('-' if neg else ' ')
    out.append(nd())
    dx = dec + 1
    if dx != 0:
        out.append('.')
        while dx != 0:
            out.append(nd()); dx += 1
    out.append('E')
    ee = e10
    out.append('-' if ee < 0 else '+')
    ee = abs(ee)
    out.append(chr(0x30 + ee // 10)); out.append(chr(0x30 + ee % 10))
    return ''.join(out)

def str_real(x, width, dec):
    """Str(x:width:dec) / Write(x:width:dec)"""
    if dec < 0:
        dec = 6 - width
        if dec > -2: dec = -2
    s = real_to_str(x, dec)
    return s.rjust(width)
