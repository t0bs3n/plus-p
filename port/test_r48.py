import sys, os, random, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rtlemu import RTL
import r48
from r48 import R
r = RTL(); random.seed(7)
def words(x): return struct.unpack('<HHH', r48.to_bytes(x))
def rnd(lo=100, hi=160):
    exp = random.randint(lo, hi); frac = random.getrandbits(39); s = random.choice([0, 0x80])
    b = bytearray([exp]) + bytearray(frac.to_bytes(5, 'little')); b[5] |= s
    return r48.from_bytes(bytes(b))
bad = {}
def chk(name, got, exp):
    if got != exp: bad[name] = bad.get(name, 0) + 1
for t in range(3000):
    a, b = rnd(), rnd()
    if t % 3 == 0: b = r48.from_bytes(r48.to_bytes(a)[:4] + r48.to_bytes(b)[4:])
    for off, f, nm in [(0x1833, r48.radd, 'add'), (0x1839, r48.rsub, 'sub'), (0x1845, r48.rmul, 'mul'), (0x184b, r48.rdiv, 'div')]:
        e = r.rop(off, words(a), words(b))
        if e is None: continue
        try: g = words(f(a, b))
        except Exception: g = None
        chk(nm, g, e)
    # cmp
    res = r.call(0x1855, dict(zip(['ax','bx','dx','cx','si','di'], words(a) + words(b))))
    fl = res['flags']; cf = fl & 1; zf = (fl >> 6) & 1
    emu_cmp = 0 if zf else (-1 if cf else 1)
    chk('cmp', r48.rcmp(a, b), emu_cmp)
    # trunc/round on moderate values
    c = rnd(110, 158)
    for off, f, nm in [(0x185d, r48.trunc, 'trunc'), (0x1865, r48.round_, 'round')]:
        res = r.call(off, dict(zip(['ax', 'bx', 'dx'], words(c))))
        if res is None or isinstance(res, tuple): continue
        v = (res['dx'] << 16) | res['ax']
        if v & 0x80000000: v -= 1 << 32
        chk(nm, f(c), v)
    # float from longint
    n = random.randint(-2**31, 2**31 - 1)
    res = r.call(0x1859, dict(ax=n & 0xffff, dx=(n >> 16) & 0xffff))
    chk('float', words(r48.q(n)), (res['ax'], res['bx'], res['dx']))
# exact .5 rounding cases
for v in [0.5, 1.5, 2.5, -0.5, -1.5, -2.5, 3.4999, 1e6 + 0.5]:
    c = r48.q(v); res = r.call(0x1865, dict(zip(['ax', 'bx', 'dx'], words(c))))
    x = (res['dx'] << 16) | res['ax']; x = x - (1 << 32) if x & 0x80000000 else x
    chk('round.5', r48.round_(c), x)
print('mismatches:', bad or 'none')
