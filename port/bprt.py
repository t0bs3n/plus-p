"""bprt - a small Borland Pascal 7 runtime for the PLUS-P reference port.

The reference port is *memory faithful*: globals live in a 64 KB data segment (DS) at their
original offsets, heap records (company data etc.) are byte blocks at their original segment
numbers, and every typed access goes through views that reproduce the original byte layout.
This lets every ported procedure be compared byte-for-byte against the original running in
the emulator (le1emu.py). Semantic names come later, on top of this layer.

Conventions used by ported code
  m            : Machine (one per run)
  G            : view of DS (globals).   G.b[a], G.w[a] (int16), G.uw[a] (uint16), G.l[a] (int32),
                 G.r[a] (Real48 -> R), G.s[a] (Pascal string bytes), G.p[a] (far pointer -> (seg,off))
  m.at(ptr)    : view at a far pointer (e.g. company record U = m.at(G.p[0xa768 + u*4]))
  Frame(n)     : local stack frame bytes, addressed with negative offsets like the original (L.r[-0x2ea + i*6])
  R            : Real48 value type (exact BP arithmetic via operators)
"""
import os, struct, math
from r48 import R, q, radd, rsub, rmul, rdiv, rcmp, trunc as _trunc, round_ as _round, rint, rfrac, to_bytes, from_bytes, RealOverflow
import bpstr

class RunError(Exception):
    def __init__(s, code, where=''):
        super().__init__(f'runtime error {code} {where}'); s.code = code

# ------------------------------------------------------------------ memory views
class _Acc:
    __slots__ = ('v', 'kind')
    def __init__(s, v, kind): s.v = v; s.kind = kind
    def __getitem__(s, off): return s.v.get(s.kind, off)
    def __setitem__(s, off, val): s.v.set(s.kind, off, val)

class View:
    """typed access to a byte block starting at base"""
    def __init__(s, buf, base=0, seg=None):
        s.buf = buf; s.base = base; s.seg = seg
        s.b = _Acc(s, 'b'); s.sb = _Acc(s, 'sb'); s.w = _Acc(s, 'w'); s.uw = _Acc(s, 'uw'); s.l = _Acc(s, 'l')
        s.r = _Acc(s, 'r'); s.s = _Acc(s, 's'); s.p = _Acc(s, 'p')
    def get(s, kind, off):
        o = s.base + off
        bf = s.buf
        if kind == 'b': return bf[o]
        if kind == 'sb': return bf[o] - 256 if bf[o] > 127 else bf[o]
        if kind == 'w': return struct.unpack_from('<h', bf, o)[0]
        if kind == 'uw': return struct.unpack_from('<H', bf, o)[0]
        if kind == 'l': return struct.unpack_from('<i', bf, o)[0]
        if kind == 'r': return from_bytes(bytes(bf[o:o + 6]))
        if kind == 's': n = bf[o]; return bytes(bf[o + 1:o + 1 + n])
        if kind == 'p': off_, seg = struct.unpack_from('<HH', bf, o); return (seg, off_)
        raise KeyError(kind)
    def set(s, kind, off, val):
        o = s.base + off
        bf = s.buf
        if kind in ('b', 'sb'): bf[o] = int(val) & 0xff
        elif kind == 'w' or kind == 'uw': struct.pack_into('<H', bf, o, int(val) & 0xffff)
        elif kind == 'l': struct.pack_into('<I', bf, o, int(val) & 0xffffffff)
        elif kind == 'r': bf[o:o + 6] = to_bytes(val)
        elif kind == 'p': struct.pack_into('<HH', bf, o, val[1] & 0xffff, val[0] & 0xffff)
        elif kind == 's': raise TypeError('use setstr(off, maxlen, value)')
        else: raise KeyError(kind)
    def setstr(s, off, maxlen, val):
        val = bytes(val)[:maxlen]
        o = s.base + off
        s.buf[o] = len(val); s.buf[o + 1:o + 1 + len(val)] = val
    def bytes_at(s, off, n): o = s.base + off; return bytes(s.buf[o:o + n])
    def put_bytes(s, off, data): o = s.base + off; s.buf[o:o + len(data)] = data
    def sub(s, off): return View(s.buf, s.base + off, s.seg)
    def ptr(s, off=0):
        """far pointer to this view+off (only meaningful for heap/DS views)"""
        return (s.seg, s.base + off)

class Frame(View):
    """procedure locals; offsets are the original negative bp offsets (e.g. L.r[-0x2ea])"""
    def __init__(s, size):
        size = (size + 16) & ~1
        super().__init__(bytearray(size), size, None)

# ------------------------------------------------------------------ machine
class Machine:
    def __init__(s, gamedir, ds_bytes, ds_seg, heap=None, heap_next=0x9000):
        s.gamedir = gamedir
        s.ds_seg = ds_seg
        s.segs = {ds_seg: bytearray(ds_bytes)}
        for seg, data in (heap or {}).items(): s.segs[seg] = bytearray(data)
        s.heap_next = heap_next
        s.G = View(s.segs[ds_seg], 0, ds_seg)
        s.files = {}          # file variable address (seg,off) -> FileVar
        s.inoutres = 0
        s.cwd = ''
        s.trace = None
        s.sp = 0xFFF0          # stack pointer inside DS (frames live there, like the original SS=DS)
        s.rules = 1997         # rule set: 1997 = exactly the original; 2026 = corrected (ENTSCHEIDUNGEN.md)
        s.guard = 0            # 1997 only: 1 = end a staff iteration after a deletion (avoids the original's crash, RULES2026 #10)

    # ---- stack frames
    def frame(s, size):
        """allocate a procedure frame of `size` bytes of locals below the current sp.
        Returns a View whose base is the frame pointer bp: locals are L.x[-offset] exactly as in the
        original code, L.bp is the bp word (static link for nested procedures), L.ptr(-off) a far pointer.
        Use:  L = m.frame(n); try: ... finally: m.leave(L)"""
        bp = s.sp - 4          # room for return address / saved bp, like the original layout
        v = View(s.segs[s.ds_seg], bp, s.ds_seg)
        v.bp = bp; v._saved_sp = s.sp
        s.sp = bp - size - 2
        if s.sp < 0xaa6e: raise RunError(202, 'stack overflow')
        return v
    def leave(s, L):
        s.sp = L._saved_sp
    def link(s, bp):
        """View of a parent frame from a static link word (nested procedures)"""
        v = View(s.segs[s.ds_seg], bp, s.ds_seg); v.bp = bp; return v

    # ---- memory
    def at(s, ptr):
        seg, off = ptr
        if seg not in s.segs: raise RunError(216, f'bad pointer {seg:x}:{off:x}')
        return View(s.segs[seg], off, seg)
    def getmem(s, size):
        seg = s.heap_next; s.heap_next += (size + 15) // 16 + 1
        s.segs[seg] = bytearray(size)
        return (seg, 0)
    def freemem(s, ptr, size):
        pass

    # ---- RandSeed (System) at DS:2be4
    RANDSEED = 0x2be4   # LE1; SP2 uses 0x31a2 (set m.RANDSEED accordingly)
    def random(s, n):
        a = s.RANDSEED
        seed = s.G.uw[a] | (s.G.uw[a + 2] << 16)
        seed = (seed * 0x08088405 + 1) & 0xffffffff
        s.G.uw[a] = seed & 0xffff; s.G.uw[a + 2] = seed >> 16
        return ((seed * (n & 0xffff)) >> 32) & 0xffff
    def randomize(s):
        # deterministic test seed (the Wine/emulator test binaries are patched the same way)
        s.G.uw[s.RANDSEED] = 0x1234; s.G.uw[s.RANDSEED + 2] = 0x5678

    # ---- files
    def hostpath(s, name):
        if isinstance(name, bytes): name = name.decode('cp437')
        name = name.replace('\\', '/')
        if len(name) > 1 and name[1] == ':': name = name[2:]
        name = name.lstrip('/') if name.startswith('/') else (os.path.join(s.cwd, name) if s.cwd else name)
        parts = [dos83(p) for p in name.split('/') if p and p != '.']
        cur = s.gamedir
        for p in parts:
            cand = os.path.join(cur, p)
            if not os.path.exists(cand) and os.path.isdir(cur):
                low = {x.lower(): x for x in os.listdir(cur)}
                if p.lower() in low: cand = os.path.join(cur, low[p.lower()])
            cur = cand
        return cur
    def local_file(s):
        """a fresh key for a file variable that lives in a procedure frame"""
        return ('local', object())
    def fv(s, addr):
        """file variable at address addr = (seg,off) or DS offset or Frame-local key"""
        if isinstance(addr, int): addr = (s.ds_seg, addr)
        f = s.files.get(addr)
        if f is None: f = s.files[addr] = FileVar()
        return f
    def ioresult(s):
        r = s.inoutres; s.inoutres = 0; return r
    def _io(s, code):
        if code and s.inoutres == 0: s.inoutres = code

    def assign(s, addr, name):
        f = s.fv(addr); f.name = bytes(name); f.close()
    def reset(s, addr, recsize=128):
        f = s.fv(addr); f.close(); f.text = False; f.recsize = recsize
        if s.inoutres: return
        hp = s.hostpath(f.name)
        try:
            f.fh = open(hp, 'r+b')
        except FileNotFoundError:
            s._io(2 if os.path.isdir(os.path.dirname(hp)) else 3)
        except PermissionError:
            try: f.fh = open(hp, 'rb')
            except Exception: s._io(5)
        except IsADirectoryError:
            s._io(5)
    def rewrite(s, addr, recsize=128):
        f = s.fv(addr); f.close(); f.text = False; f.recsize = recsize
        if s.inoutres: return
        hp = s.hostpath(f.name)
        try: f.fh = open(hp, 'w+b')
        except (FileNotFoundError, NotADirectoryError): s._io(3)
    def reset_text(s, addr):
        f = s.fv(addr); f.close(); f.text = True
        if s.inoutres: return
        hp = s.hostpath(f.name)
        try: f.fh = open(hp, 'rb'); f.mode = 'r'
        except FileNotFoundError: s._io(2 if os.path.isdir(os.path.dirname(hp)) else 3)
    def rewrite_text(s, addr):
        f = s.fv(addr); f.close(); f.text = True
        if s.inoutres: return
        hp = s.hostpath(f.name)
        try: f.fh = open(hp, 'wb'); f.mode = 'w'
        except (FileNotFoundError, NotADirectoryError): s._io(3)
    def append_text(s, addr):
        f = s.fv(addr); f.close(); f.text = True
        if s.inoutres: return
        hp = s.hostpath(f.name)
        try:
            fh = open(hp, 'r+b')
            data = fh.read()
            # BP Append: positions before a trailing Ctrl-Z in the last 128-byte block
            pos = len(data)
            tail_start = max(0, len(data) - (len(data) % 128 or 128))
            z = data.find(b'\x1a', tail_start)
            if z >= 0: pos = z
            fh.seek(pos); fh.truncate(); f.fh = fh; f.mode = 'w'
        except FileNotFoundError: s._io(2)
    def close(s, addr):
        f = s.fv(addr)
        if s.inoutres: return
        if f.fh is None:
            s._io(103); return
        f.close()
    def erase(s, addr):
        f = s.fv(addr)
        if s.inoutres: return
        try: os.remove(s.hostpath(f.name))
        except FileNotFoundError: s._io(2)
    def filesize(s, addr):
        f = s.fv(addr)
        if s.inoutres: return 0
        if f.fh is None: s._io(103); return 0
        cur = f.fh.tell(); f.fh.seek(0, 2); n = f.fh.tell(); f.fh.seek(cur)
        return n // f.recsize
    def seek(s, addr, n):
        f = s.fv(addr)
        if s.inoutres: return
        if f.fh is None: s._io(103); return
        f.fh.seek(n * f.recsize)
    def truncate(s, addr):
        """Truncate(f): cut a typed file at the current position"""
        f = s.fv(addr)
        if s.inoutres: return
        if f.fh is None: s._io(103); return
        f.fh.truncate()
    def eof(s, addr):
        f = s.fv(addr)
        if s.inoutres: return False
        if f.fh is None: s._io(103); return True
        if f.text:
            pos = f.fh.tell(); c = f.fh.read(1); f.fh.seek(pos)
            return c == b'' or c == b'\x1a'
        cur = f.fh.tell(); f.fh.seek(0, 2); n = f.fh.tell(); f.fh.seek(cur)
        return cur >= n
    def read_rec(s, addr, view, off=0):
        f = s.fv(addr)
        if s.inoutres: return
        if f.fh is None: s._io(103); return
        data = f.fh.read(f.recsize)
        if len(data) < f.recsize: s._io(100); data = data + b'\0' * 0
        view.put_bytes(off, data)
    def write_rec(s, addr, view, off=0):
        f = s.fv(addr)
        if s.inoutres: return
        if f.fh is None: s._io(103); return
        f.fh.write(view.bytes_at(off, f.recsize))
    # text output
    def w_str(s, addr, val, width=0):
        f = s.fv(addr)
        if s.inoutres: return
        if f.fh is None: s._io(103); return
        val = bytes(val)
        if width > len(val): val = b' ' * (width - len(val)) + val
        f.fh.write(val)
    def w_long(s, addr, val, width=0):
        s.w_str(addr, str(int(val)).encode(), width)
    def w_char(s, addr, ch, width=0):
        s.w_str(addr, bytes([ch & 0xff]) if isinstance(ch, int) else bytes(ch), width)
    def w_real(s, addr, val, width=17, dec=-1):
        s.w_str(addr, bpstr.str_real(val, width, dec).encode())
    def w_ln(s, addr):
        s.w_str(addr, b'\r\n')
    def r_ln(s, addr):
        f = s.fv(addr)
        if f.fh is None: s._io(103); return b''
        line = f.fh.readline()
        return line.rstrip(b'\r\n')

def dos83(p):
    """DOS truncates every path component to 8.3 (e.g. 'greenname' -> 'greennam')"""
    if p in ('.', '..'): return p
    base, dot, ext = p.partition('.')
    return base[:8] + (dot + ext[:3] if dot else '')

class FileVar:
    def __init__(s): s.name = b''; s.fh = None; s.recsize = 128; s.text = False; s.mode = None
    def close(s):
        if s.fh is not None:
            try: s.fh.close()
            except Exception: pass
        s.fh = None

# ------------------------------------------------------------------ helpers mirroring System routines
def Trunc(x): return _trunc(x)
def Round(x): return _round(x)
def Int(x): return rint(q(x))
def Frac(x): return rfrac(q(x))
def Sqrt(x):
    """System Sqrt, bit-exact (Newton iteration in Real48, verified against the runtime)"""
    x = q(x)
    if float(x) < 0: raise RunError(207)
    from sp2ref.absatz import sqrt48
    return sqrt48(x)
def StrL(n, width=0): return str(int(n)).rjust(width).encode()
def StrR(x, width=17, dec=-1): return bpstr.str_real(x, width, dec).encode()
def Copy(sv, index, count):
    sv = bytes(sv)
    if index < 1: index = 1
    if index > len(sv): return b''
    return sv[index - 1:index - 1 + max(0, count)]
def Pos(sub, sv):
    i = bytes(sv).find(bytes(sub)); return i + 1
def Concat(*parts):
    return b''.join(bytes(p) for p in parts)[:255]
def UpCase(c):
    return c - 32 if 0x61 <= c <= 0x7a else c
def sx16(v): v &= 0xffff; return v - 0x10000 if v & 0x8000 else v
def sx32(v): v &= 0xffffffff; return v - 0x100000000 if v & 0x80000000 else v
def ovf16(v):
    """integer overflow check ({$Q+}) for 16-bit results"""
    if not -32768 <= v <= 32767: raise RunError(215)
    return v
def rng(v, lo, hi):
    """range check ({$R+})"""
    if not lo <= v <= hi: raise RunError(201)
    return v

# ------------------------------------------------------------------ Val / text input
import re as _re
from fractions import Fraction as _Fr
def ValL(s):
    """Val(s, longint, code) -> (value, code)"""
    s = bytes(s).decode('cp437')
    m = _re.match(r'^\s*([+-]?(\$[0-9A-Fa-f]+|\d+))$', s)
    if not m:
        # error position (1-based) of first bad char
        i = 0
        while i < len(s) and s[i] == ' ': i += 1
        if i < len(s) and s[i] in '+-': i += 1
        while i < len(s) and s[i].isdigit(): i += 1
        return 0, (i + 1 if s else 1)
    t = m.group(1)
    v = int(t.replace('$', ''), 16 if '$' in t else 10)
    return v, 0
def ValR(s):
    """Val(s, real, code) -> (R, code)   (verified against seg24:229d for decimal inputs)"""
    s = bytes(s).decode('cp437')
    m = _re.match(r'^\s*([+-]?\d+(\.\d+)?([eE][+-]?\d+)?)$', s)
    if not m:
        i = 0
        while i < len(s) and s[i] == ' ': i += 1
        if i < len(s) and s[i] in '+-': i += 1
        while i < len(s) and (s[i].isdigit() or s[i] == '.'): i += 1
        return R(0.0), (i + 1 if s else 1)
    return q(_Fr(m.group(1))), 0

def _read_text_line(m, addr):
    f = m.fv(addr)
    return f
Machine.read_str = lambda s, addr, maxlen=255: _read_str(s, addr, maxlen)
def _read_str(m, addr, maxlen):
    """Read(f, s): characters up to end of line (not consuming it)"""
    f = m.fv(addr)
    if m.inoutres: return b''
    if f.fh is None: m._io(103); return b''
    out = bytearray()
    while len(out) < maxlen:
        pos = f.fh.tell(); c = f.fh.read(1)
        if c in (b'', b'\r', b'\n', b'\x1a'):
            f.fh.seek(pos); break
        out += c
    return bytes(out)
def _readln(m, addr):
    """ReadLn(f): skip to after the next end of line"""
    f = m.fv(addr)
    if m.inoutres: return
    if f.fh is None: m._io(103); return
    while True:
        c = f.fh.read(1)
        if c in (b'', b'\x1a'):
            if c: f.fh.seek(f.fh.tell() - 1)
            return
        if c == b'\r':
            pos = f.fh.tell()
            if f.fh.read(1) != b'\n': f.fh.seek(pos)
            return
        if c == b'\n': return
Machine.readln = _readln
def _eof_text(m, addr):
    f = m.fv(addr)
    if m.inoutres: return True
    if f.fh is None: m._io(103); return True
    pos = f.fh.tell(); c = f.fh.read(1); f.fh.seek(pos)
    return c == b'' or c == b'\x1a'
Machine.eof_text = _eof_text
def GetDir(m, drive=0):
    """GetDir(0, s): current directory of the game (root of drive C: in the test setup)"""
    return b'C:\\' + m.cwd.replace('/', '\\').encode()

def idiv(a, b):
    """Pascal 'div' (truncates toward zero)"""
    if b == 0: raise RunError(200)
    qv = abs(a) // abs(b)
    return qv if (a >= 0) == (b >= 0) else -qv
def imod(a, b):
    """Pascal 'mod' (sign of the dividend)"""
    return a - idiv(a, b) * b
def K(ax, bx, dx):
    """Real48 constant from the three immediate words found in the assembly (mov ax/bx/dx, imm)"""
    from r48 import from_words
    return from_words(ax, bx, dx)
