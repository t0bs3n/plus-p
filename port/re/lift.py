"""Borland Pascal 7 (Windows, NE) -> readable pseudocode lifter.

Recursive-descent disassembly per procedure, symbolic register/stack tracking per basic
block, Real48 runtime calls turned into arithmetic, string literals and real constants inlined.
Output is not compilable Pascal, it is a reading aid.
"""
import sys, os, struct, re, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ne import NE
import capstone
from capstone import x86

RTL = {  # seg24 offsets (BP7 System unit), name, kind
 '005d':('RunError','x'), '0061':('Halt','x'), '0388':('IOResult','ax'), '038f':('IOCheck','nop'),
 '039d':('RangeCheckL','rangel'), '03bf':('RangeError','x'), '03c5':('OverflowError','x'), '03cb':('StackCheck','nop'),
 '03ef':('CtorHelper','nop'), '0439':('DtorHelper','nop'), '048f':('ObjCheck','nop'),
 '1833':('RAdd','r+'), '1839':('RSub','r-'), '1845':('RMul','r*'), '184b':('RDiv','r/'),
 '1855':('RCmp','rcmp'), '1859':('RFloat','rfloat'), '185d':('Trunc','rtrunc'), '1865':('Round','rround'),
 '18a7':('Int','rfun'), '18f8':('Frac','rfun'), '196b':('Cos','rfun'), '197e':('Sin','rfun'), '1a09':('Ln','rfun'),
 '1ab2':('Exp','rfun'), '0f26':('LMul','l*'), '0f63':('LDivMod','l/'), '104f':('LMulOvf','l*'),
 '1cf2':('Random','random'), '1d87':('Randomize','nop0'),
 '10c0':('StrLoad','s'), '10da':('StrStore','s'), '113f':('StrConcat','s'), '116b':('Pos','s'), '11b1':('StrCmp','s'),
 '11dc':('CharToStr','s'), '11ee':('StrN','s'), '1268':('Delete','s'), '2394':('UpCase','s'),
 '04a0':('AssignText','s'), '0527':('ResetText','s'), '052c':('RewriteText','s'), '0531':('AppendText','s'), '0586':('CloseText','s'),
 '0ab2':('Assign','s'), '0af6':('Reset','s'), '0aff':('Rewrite','s'), '0b77':('Close','s'), '0bab':('ReadRec','s'), '0bb2':('WriteRec','s'),
 '0c49':('Seek','s'), '0c79':('Erase','s'), '22e7':('FileSize','s'), '2302':('Eof','s'), '0b5b':('Truncate','s'),
 '07af':('WriteLn','s'), '07d5':('WriteEnd','s'), '085c':('WriteChar','s'), '08ec':('WriteStr','s'), '097c':('WriteLong','s'),
 '0a14':('WriteReal','s'), '076a':('ReadLn','s'), '0a71':('EofText','s'), '0a62':('SeekEof','s'), '0a67':('SeekEoln','s'), '0a6c':('Eoln','s'), '08ac':('ReadStr','s'),
 '21be':('StrL','s'), '223a':('StrR','s'), '2209':('ValL','s'), '229d':('ValR','s'),
 '0cf6':('StrL2','s'), '0d79':('StrR2','s'), '0d43':('ValL2','s'), '0dde':('ValR2','s'),
 '0f0e':('Move','s'), '235c':('Move2','s'), '2380':('FillChar','s'), '12d7':('SetLoad','s'), '136c':('SetOp','s'),
 '13c8':('SetDiff','s'), '138c':('SetBit','s'), '0e16':('Rtl0e16','s'), '0c91':('Rtl0c91','s'),
 '012d':('GetMem','s'), '0147':('FreeMem','s'), '0167':('MemAvail','s'), '0195':('MaxAvail','s'), '1437':('Rtl1437','s'),
 '23ab':('VirtCall','s'), '0002':('Rtl0002','s'),
}

def real48(ax, bx, dx):
    b = struct.pack('<HHH', ax & 0xffff, bx & 0xffff, dx & 0xffff)
    e = b[0]
    if e == 0: return 0.0
    sign = -1 if b[5] & 0x80 else 1
    mant = 1.0
    frac = ((b[5] & 0x7f) << 32) | (b[4] << 24) | (b[3] << 16) | (b[2] << 8) | b[1]
    mant += frac / float(1 << 39)
    return sign * mant * 2.0 ** (e - 129)

def fmtreal(v):
    # exact: repr of the float is the exact Real48 value (round-trips); mark as Real literal
    s = repr(v)
    if s.endswith('.0') and abs(v) < 1e15: s = s[:-2]
    return s

class V:
    """symbolic value. k: 'c' const, 'e' expr string, 'm' memory word (addr,size), 'p' piece of wide value"""
    __slots__ = ('k', 'v', 'a', 'i', 'w')
    def __init__(s, k, v, a=None, i=None, w=None):
        s.k, s.v, s.a, s.i, s.w = k, v, a, i, w
    def __str__(s):
        if s.k == 'c': return str(s.v) if -1024 < s.v < 1024 else hex(s.v)
        if s.k == 'm': return f"{s.a.name(s.w)}"
        if s.k == 'p': return f"{s.v}.w{s.i}"
        if s.k == 'l': return f"({s.v})"
        return s.v

def C(n): return V('c', n)
def E(s): return V('e', s)

class Lin:
    """linear combination {term: coef} + const, used for index arithmetic"""
    def __init__(s, terms=None, const=0):
        s.t = dict(terms or {}); s.c = const
    @staticmethod
    def of(v):
        if v.k == 'c': return Lin({}, v.v if v.v < 0x8000 else v.v - 0x10000)
        if v.k == 'l': return v.v
        return Lin({str(v): 1}, 0)
    def add(s, o, sign=1):
        r = Lin(s.t, s.c + sign * o.c)
        for k, c in o.t.items():
            r.t[k] = r.t.get(k, 0) + sign * c
            if r.t[k] == 0: del r.t[k]
        return r
    def mul(s, k):
        return Lin({a: c * k for a, c in s.t.items()}, s.c * k)
    def __str__(s):
        parts = []
        for a, c in s.t.items():
            parts.append(a if c == 1 else f"{a}*{c}")
        if s.c or not parts: parts.append(str(s.c) if -10 < s.c < 10 else (hex(s.c) if s.c > 0 else '-' + hex(-s.c)))
        return ' + '.join(parts).replace('+ -', '- ')

def L_(lin):
    if not lin.t: return C(lin.c & 0xffff)
    if len(lin.t) == 1 and lin.c == 0 and list(lin.t.values())[0] == 1:
        return E(list(lin.t.keys())[0])
    return V('l', lin)

class Addr:
    """memory address: seg name, base expr string, disp int"""
    def __init__(s, seg, base, disp):
        s.seg, s.base, s.disp = seg, base, disp
    def key(s): return (s.seg, s.base, str(s.disp))
    def plus(s, d):
        if isinstance(s.disp, Lin): return Addr(s.seg, s.base, s.disp.add(Lin({}, d)))
        return Addr(s.seg, s.base, s.disp + d)
    def name(s, size=2, typ=None):
        t = {1: 'b', 2: 'w', 4: 'L', 6: 'R', 8: 'D'}.get(size, f'x{size}') if typ is None else typ
        if s.base == 'bp':
            if s.disp < 0: return f"{t}loc_{-s.disp:x}"
            return f"{t}arg_{s.disp:x}"
        if s.seg == 'ptr':
            return f"{t}{s.base}[{s.disp}]"
        if s.base == 'lin':
            lin = s.disp
            terms = dict(lin.t); bp = terms.pop('bp', 0)
            c = lin.c
            idx = str(Lin(terms, 0)) if terms else ''
            if bp:
                where = f"loc_{-c:x}" if c < 0 else f"arg_{c:x}"
            else:
                where = f"G_{c & 0xffff:04x}" if s.seg == 'ds' else f"{s.seg}:{c & 0xffff:04x}"
            return f"{t}{where}[{idx}]"
        if s.base is None:
            return f"{t}G_{s.disp & 0xffff:04x}" if s.seg in ('ds', None) else f"{t}[{s.seg}:{s.disp & 0xffff:04x}]"
        d = s.disp & 0xffff
        ds = '' if d == 0 else (f"+{d:x}" if d < 0x8000 else f"-{0x10000 - d:x}")
        return f"{t}[{s.seg}:{s.base}{ds}]"

class Lifter:
    def __init__(s, path):
        s.n = NE(path)
        s.ent = s.n.entries()
        s.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
        s.md.detail = True
        s.rel = {}
        for sg in s.n.segs:
            if sg['data']: s.rel[sg['n']] = s.n.reloc_targets(sg)
        s.syssegs = 24
        s.retsize = {}
        s.names = {}
        s.datas = s.n.segs[s.n.autodata - 1]['data']

    def tgt(s, segn, off):
        r = s.rel.get(segn, {}).get(off)
        if not r: return None
        t = r[1]
        if t[0] == 'movable':
            e = s.ent.get(t[1]); return ('seg', e[0], e[1]) if e else None
        return t

    def ins_at(s, segn, off):
        d = s.n.segs[segn - 1]['data']
        for i in s.md.disasm(d[off:off + 16], off): return i
        return None

    def calc_ret(s, segn, off, depth=0):
        key = (segn, off)
        if key in s.retsize: return s.retsize[key]
        seen = set(); todo = [off]; res = None
        while todo and res is None:
            o = todo.pop()
            while o not in seen:
                seen.add(o)
                i = s.ins_at(segn, o)
                if i is None: break
                m = i.mnemonic
                if m == 'retf': res = i.operands[0].imm if i.operands else 0; break
                if m == 'ret': res = ('near', i.operands[0].imm if i.operands else 0); break
                if m.startswith('j') and i.operands and i.operands[0].type == x86.X86_OP_IMM:
                    t = i.operands[0].imm
                    if m == 'jmp': o = t; continue
                    todo.append(t)
                if m == 'jmp': break
                o = i.address + i.size
        s.retsize[key] = res
        return res

    # ---------- procedure discovery
    def discover(s):
        procs = collections.defaultdict(set)
        for segn, rel in s.rel.items():
            seg = s.n.segs[segn - 1]
            if seg['flags'] & 1: continue
            for o, (atype, t) in rel.items():
                if t[0] == 'movable':
                    e = s.ent.get(t[1])
                    if e: procs[e[0]].add(e[1])
                elif t[0] == 'seg' and atype == 3:
                    procs[t[1]].add(t[2])
        # near calls and prologues
        for seg in s.n.segs:
            if seg['flags'] & 1 or not seg['data']: continue
            d = seg['data']
            for m in re.finditer(rb'\x55\x89\xe5', d):
                procs[seg['n']].add(m.start())
        s.procs = procs
        return procs

    # ---------- lifting
    def is_noreturn_call(s, segn, i):
        if i.mnemonic != 'lcall': return False
        t = s.tgt(segn, i.address + 1)
        return bool(t and t[0] == 'seg' and t[1] == s.syssegs and RTL.get(f"{t[2]:04x}", ('', ''))[1] == 'x')

    def lift_proc(s, segn, entry):
        d = s.n.segs[segn - 1]['data']
        insns = {}; starts = {entry}; todo = [entry]; nearcalls = set()
        preds = collections.defaultdict(set); checks = set()
        while todo:
            o = todo.pop()
            while o not in insns and 0 <= o < len(d):
                i = s.ins_at(segn, o)
                if i is None: break
                insns[o] = i
                m = i.mnemonic
                nx = i.address + i.size
                if m in ('retf', 'ret', 'iret'): break
                if m == 'call' and i.operands and i.operands[0].type == x86.X86_OP_IMM:
                    nearcalls.add(i.operands[0].imm)
                if m.startswith('j') or m.startswith('loop') or m == 'jcxz':
                    if i.operands and i.operands[0].type == x86.X86_OP_IMM:
                        t = i.operands[0].imm
                        if m != 'jmp':
                            f = s.ins_at(segn, nx)
                            if f is not None and s.is_noreturn_call(segn, f) and t == f.address + f.size:
                                checks.add(o); o = t; continue
                        starts.add(t); todo.append(t); preds[t].add(o)
                        if m == 'jmp': break
                        starts.add(nx); preds[nx].add(o)
                    else:
                        break
                if s.is_noreturn_call(segn, i): break
                o = nx
        if not insns: return None
        order = sorted(insns)
        out = []
        st = State(s, segn); st.checks = checks; st.snaps = collections.defaultdict(list)
        prev = None
        for o in order:
            i = insns[o]
            if o in starts and o != entry:
                falls = prev is not None and prev.address + prev.size == o and prev.mnemonic not in ('jmp', 'ret', 'retf') and not s.is_noreturn_call(segn, prev)
                incoming = list(st.snaps.get(o, []))
                st.flush_all(out, keepstack=True)
                if falls: incoming.append(st.snapshot())
                back = any(p >= o for p in preds.get(o, ()))
                out.append(f"L_{o:04x}:")
                st.merge(incoming, back)
            elif prev is not None and prev.address + prev.size != o and not (prev.mnemonic.startswith('j') and prev.address in checks):
                st.flush_all(out)
                out.append(f"L_{o:04x}: ; (unreferenced)")
                st.reset()
            st.step(i, out)
            prev = i
        st.flush_all(out)
        end = order[-1] + insns[order[-1]].size
        return out, end, nearcalls

class State:
    REG16 = ['ax', 'bx', 'cx', 'dx', 'si', 'di', 'es', 'ds', 'ss', 'cs']
    def __init__(s, L, segn):
        s.L = L; s.segn = segn; s.reset()
    def reset(s):
        s.r = {r: E(r) for r in State.REG16}
        s.r['ds'] = E('ds'); s.r['ss'] = E('ss'); s.r['cs'] = E('cs')
        s.stack = []
        s.flags = None
        s.pending = []  # pending word stores to combine
    def snapshot(s):
        return (dict(s.r), list(s.stack))
    def merge(s, incoming, back):
        s.pending = []
        if not incoming or back:
            s.reset(); 
            if incoming and not back: pass
            return
        r0, st0 = incoming[0]
        s.r = {}
        for reg in State.REG16:
            vals = [inc[0][reg] for inc in incoming]
            if all(str(v) == str(vals[0]) for v in vals): s.r[reg] = vals[0]
            else: s.r[reg] = E(reg + '?')
        if all(len(inc[1]) == len(st0) and all(str(a) == str(b) for a, b in zip(inc[1], st0)) for inc in incoming):
            s.stack = list(st0)
        else:
            s.stack = []
        s.flags = None
    def flush_all(s, out, keepstack=False):
        s.flush_stores(out)
        if keepstack: return
        if s.stack:
            out.append(f"    ; stack: {', '.join(str(x) for x in s.stack)}")
            s.stack = []

    def flush_stores(s, out):
        if not s.pending: return
        # combine stores of pieces of the same wide value at consecutive addresses
        ps = s.pending; s.pending = []
        used = [False] * len(ps)
        for k, (addr, val, size) in enumerate(ps):
            if used[k]: continue
            if val.k == 'p' and val.i == 0:
                w = val.w
                grp = [k]
                for j in range(1, w):
                    for kk, (a2, v2, sz2) in enumerate(ps):
                        if not used[kk] and kk not in grp and v2.k == 'p' and v2.v == val.v and v2.i == j and a2.key() == addr.plus(2 * j).key():
                            grp.append(kk); break
                if len(grp) == w:
                    for g in grp: used[g] = True
                    out.append(f"    {addr.name(2 * w)} := {val.v}")
                    continue
            used[k] = True
            out.append(f"    {addr.name(size)} := {val}")

    # ----- operand helpers
    def reg(s, name):
        name = name.lower()
        if name in s.r: return s.r[name]
        if name in ('al', 'bl', 'cl', 'dl'):
            v = s.r[name[0] + 'x']
            if v.k == 'c': return C(v.v & 0xff)
            return E(f"lo({v})") if not str(v).startswith('b') else v
        if name in ('ah', 'bh', 'ch', 'dh'):
            v = s.r[name[0] + 'x']
            if v.k == 'c': return C((v.v >> 8) & 0xff)
            return E(f"hi({v})")
        return E(name)
    def setreg(s, name, val):
        name = name.lower()
        if name in s.r: s.r[name] = val; return
        if name[1] in 'lh' and name[0] in 'abcd':
            full = name[0] + 'x'
            old = s.r[full]
            if name[1] == 'l':
                if val.k == 'c' and old.k == 'c': s.r[full] = C((old.v & 0xff00) | (val.v & 0xff))
                else: s.r[full] = val if True else val
            else:
                if val.k == 'c' and old.k == 'c': s.r[full] = C((old.v & 0xff) | ((val.v & 0xff) << 8))
                elif val.k == 'c' and val.v == 0: s.r[full] = old
                else: s.r[full] = E(f"({old} with hi={val})")
            return
        s.r[name] = val

    def addr(s, op, ins):
        mem = op.mem
        seg = ins.reg_name(mem.segment) if mem.segment else None
        base = ins.reg_name(mem.base) if mem.base else None
        idx = ins.reg_name(mem.index) if mem.index else None
        disp = mem.disp
        if base == 'bp' and idx is None:
            return Addr('ss', 'bp', disp if disp < 0x8000 else disp - 0x10000)
        if seg is None: seg = 'ss' if base == 'bp' else 'ds'
        segv = str(s.r.get(seg, E(seg)))
        lin = Lin({}, disp if disp < 0x8000 else disp - 0x10000)
        ptr = None
        for rr in (base, idx):
            if rr:
                if rr == 'bp':
                    lin = lin.add(Lin({'bp': 1}, 0)); continue
                v = s.r.get(rr, E(rr))
                if v.k == 'e' and str(v).endswith('^') and segv == str(v) + 'seg':
                    ptr = str(v); continue
                lin = lin.add(Lin.of(v))
        if ptr is None:
            for k in list(lin.t):
                if k.endswith('^') and segv == k + 'seg' and lin.t[k] == 1:
                    ptr = k; del lin.t[k]; break
        if ptr:
            return Addr('ptr', ptr, lin)
        if not lin.t:
            return Addr('ds' if segv == 'ds' else segv, None, lin.c)
        return Addr(segv, 'lin', lin)

    def val(s, op, ins, size=None):
        if op.type == x86.X86_OP_REG: return s.reg(ins.reg_name(op.reg))
        if op.type == x86.X86_OP_IMM: return C(op.imm & 0xffff)
        a = s.addr(op, ins)
        return V('m', None, a, None, op.size)

    def store(s, op, ins, val, out):
        if op.type == x86.X86_OP_REG:
            s.setreg(ins.reg_name(op.reg), val); return
        a = s.addr(op, ins)
        # invalidate registers that alias this memory (rough)
        for r, v in list(s.r.items()):
            if v.k == 'm' and v.a.key() == a.key(): s.r[r] = E(str(v))
        s.pending.append((a, val, op.size))
        if len(s.pending) > 6: s.flush_stores(out)

    def wide(s, regs):
        """interpret registers as one wide value (ax,bx,dx) or (cx,si,di) or (ax,dx)"""
        vs = [s.r[r] for r in regs]
        w = len(regs)
        if all(v.k == 'c' for v in vs):
            if w == 3: return fmtreal(real48(*[v.v for v in vs]))
            if w == 2: return str((vs[0].v | (vs[1].v << 16)) - (1 << 32 if vs[1].v & 0x8000 else 0))
        if all(v.k == 'p' and v.v == vs[0].v and v.i == k for k, v in enumerate(vs)):
            return vs[0].v
        if all(v.k == 'm' for v in vs) and all(vs[k].a.key() == vs[0].a.plus(2 * k).key() for k in range(w)):
            return vs[0].a.name(2 * w)
        if w == 2 and vs[1].k == 'e' and str(vs[1]).startswith('sx('):
            return str(vs[0])
        if w == 2 and vs[1].k == 'c' and vs[1].v == 0:
            return str(vs[0])
        return '{' + ':'.join(str(v) for v in reversed(vs)) + '}'

    def setwide(s, regs, expr):
        for k, r in enumerate(regs): s.r[r] = V('p', expr, None, k, len(regs))

    def pop_args(s, nbytes):
        nwords = nbytes // 2
        args = s.stack[-nwords:] if nwords else []
        s.stack = s.stack[:-nwords] if nwords else s.stack
        if len(args) < nwords: args = ['?'] * (nwords - len(args)) + args
        # merge far pointer pairs (seg, off) and longs
        res = []; k = 0
        while k < len(args):
            a = args[k]
            if isinstance(a, V) and k + 1 < len(args):
                b = args[k + 1]
                sa = str(a)
                if sa in ('ss', 'ds', 'cs') or (a.k == 'e' and sa.startswith('es')):
                    res.append(f"@{str(b)}" if not str(b).startswith('@') else str(b)); k += 2; continue
                if a.k == 'p' and isinstance(b, V) and b.k == 'p' and b.v == a.v:
                    # wide pushed hi first
                    grp = [a, b]; j = k + 2
                    while j < len(args) and isinstance(args[j], V) and args[j].k == 'p' and args[j].v == a.v: grp.append(args[j]); j += 1
                    res.append(a.v); k = j; continue
            res.append(str(a)); k += 1
        return res

    def strlit(s, segv, off):
        if segv == 'cs':
            d = s.L.n.segs[s.segn - 1]['data']
        elif segv == 'ds':
            d = s.L.datas
        else:
            return None
        if off >= len(d): return None
        n = d[off]
        if n == 0: return "''"
        if off + 1 + n > len(d): return None
        t = d[off + 1:off + 1 + n]
        if sum(32 <= c < 127 or c >= 0x80 for c in t) >= n * 0.8:
            u = t.decode('cp437').replace("'", "''")
            u = ''.join(ch if ch.isprintable() else f'#{ord(ch)}' for ch in u)
            return "'" + u + "'"
        return None

    def step(s, i, out):
        m = i.mnemonic; ops = i.operands
        o = lambda k: ops[k]
        try:
            s._step(i, m, ops, out)
        except Exception as ex:
            s.flush_stores(out)
            out.append(f"    ;?? {i.mnemonic} {i.op_str}  ({ex})")

    def _step(s, i, m, ops, out):
        if m in ('push',):
            if ops[0].type == x86.X86_OP_REG and i.reg_name(ops[0].reg) in ('cs', 'ds', 'ss') and False: pass
            v = s.val(ops[0], i)
            # string literal detection: push cs/ds ; push di(=imm)
            s.stack.append(v)
            if len(s.stack) >= 2:
                sg, of = s.stack[-2], s.stack[-1]
                if str(sg) in ('cs', 'ds') and of.k == 'c':
                    lit = s.strlit(str(sg), of.v)
                    if lit and str(sg) == 'cs':
                        s.stack[-2:] = [E('cs'), E(lit)]
                    elif str(sg) == 'ds':
                        lit2 = s.strlit('ds', of.v)
                        s.stack[-2:] = [E('ds'), E(f"G_{of.v:04x}" + (f"{{={lit2}}}" if lit2 and len(lit2) > 4 else ''))]
            return
        if m == 'pop':
            v = s.stack.pop() if s.stack else E('pop?')
            s.store(ops[0], i, v if isinstance(v, V) else E(str(v)), out); return
        if m in ('mov',):
            v = s.val(ops[1], i)
            s.store(ops[0], i, v, out); return
        if m == 'lea':
            a = s.addr(ops[1], i)
            s.setreg(i.reg_name(ops[0].reg), E(a.name(0, typ='')) if a.base == 'bp' else E(f"&{a.name(0, typ='')}"))
            return
        if m in ('les', 'lds'):
            a = s.addr(ops[1], i)
            p = a.name(4, typ='')
            s.setreg(i.reg_name(ops[0].reg), E(p + '^'))
            s.r['es' if m == 'les' else 'ds'] = E(p + '^seg'); return
        if m in ('xor',) and ops[0].type == x86.X86_OP_REG and ops[1].type == x86.X86_OP_REG and ops[0].reg == ops[1].reg:
            s.setreg(i.reg_name(ops[0].reg), C(0)); s.flags = ('z', '0'); return
        if m == 'movzx' or (m == 'mov' and False): pass
        if m in ('add', 'sub', 'and', 'or', 'xor', 'adc', 'sbb', 'imul', 'shl', 'shr', 'sar', 'sal') and len(ops) == 2:
            a = s.val(ops[0], i); b = s.val(ops[1], i)
            sym = {'add': '+', 'sub': '-', 'and': 'and', 'or': 'or', 'xor': 'xor', 'adc': '+c+', 'sbb': '-b-', 'imul': '*', 'shl': 'shl', 'sal': 'shl', 'shr': 'shr', 'sar': 'sar'}[m]
            if m in ('add', 'sub') and a.k in ('c', 'l', 'e', 'm', 'p') and b.k in ('c', 'l', 'e', 'm', 'p') and not (a.k == 'c' and b.k == 'c'):
                res = L_(Lin.of(a).add(Lin.of(b), 1 if m == 'add' else -1))
            elif m in ('shl', 'sal') and b.k == 'c' and a.k != 'c':
                res = L_(Lin.of(a).mul(1 << b.v))
            elif m == 'imul' and b.k == 'c' and a.k != 'c':
                res = L_(Lin.of(a).mul(b.v))
            elif a.k == 'c' and b.k == 'c' and m in ('add', 'sub', 'and', 'or', 'xor', 'shl', 'shr'):
                r = {'+': a.v + b.v, '-': a.v - b.v, 'and': a.v & b.v, 'or': a.v | b.v, 'xor': a.v ^ b.v, 'shl': a.v << b.v, 'shr': a.v >> b.v}[sym] & 0xffff
                res = C(r)
            elif m == 'or' and ops[0].type == x86.X86_OP_REG and ops[1].type == x86.X86_OP_REG and ops[0].reg == ops[1].reg:
                s.flags = ('test', str(a)); return
            else:
                res = E(f"({a} {sym} {b})")
            if ops[0].type == x86.X86_OP_MEM:
                s.store(ops[0], i, res, out)
            else:
                s.setreg(i.reg_name(ops[0].reg), res)
            s.flags = ('arith', str(res)); s.last_arith = (m, str(a), str(b))
            return
        if m == 'imul' and len(ops) == 3:
            a = s.val(ops[1], i); b = s.val(ops[2], i)
            r = L_(Lin.of(a).mul(b.v if b.v < 0x8000 else b.v - 0x10000)) if b.k == 'c' and a.k != 'c' else E(f"({a} * {b})")
            s.setreg(i.reg_name(ops[0].reg), r); return
        if m in ('mul', 'imul', 'div', 'idiv') and len(ops) == 1:
            b = s.val(ops[0], i)
            if m in ('mul', 'imul') and b.k == 'c' and ops[0].size == 2 and s.r['ax'].k != 'c':
                s.r['ax'] = L_(Lin.of(s.r['ax']).mul(b.v)); s.r['dx'] = E('hiprod'); return
            if m in ('mul', 'imul') and s.r['ax'].k == 'c' and ops[0].size == 2 and b.k != 'c':
                s.r['ax'] = L_(Lin.of(b).mul(s.r['ax'].v)); s.r['dx'] = E('hiprod'); return
            if ops[0].size == 1:
                a = s.reg('al')
                if m in ('mul', 'imul'): s.r['ax'] = E(f"({a} * {b})")
                else: s.r['ax'] = E(f"({s.r['ax']} div {b})")
                return
            a = s.r['ax']
            if m in ('mul', 'imul'):
                s.setwide(['ax', 'dx'], f"({a} * {b})")
            else:
                num = s.wide(['ax', 'dx'])
                s.r['ax'] = E(f"({num} div {b})"); s.r['dx'] = E(f"({num} mod {b})")
            return
        if m in ('cwd', 'cdq'):  # capstone shows 0x99 as cdq in 16-bit
            s.r['dx'] = E(f"sx({s.r['ax']})"); return
        if m == 'cbw':
            s.r['ax'] = E(f"{s.reg('al')}"); return
        if m in ('inc', 'dec', 'neg', 'not'):
            a = s.val(ops[0], i)
            res = E({'inc': f"({a} + 1)", 'dec': f"({a} - 1)", 'neg': f"-({a})", 'not': f"not({a})"}[m])
            if ops[0].type == x86.X86_OP_MEM: s.store(ops[0], i, res, out)
            else: s.setreg(i.reg_name(ops[0].reg), res)
            s.flags = ('arith', str(res)); return
        if m == 'xchg':
            a = s.val(ops[0], i); b = s.val(ops[1], i)
            s.store(ops[0], i, b, out); s.store(ops[1], i, a, out); return
        if m in ('cmp', 'test'):
            a = s.val(ops[0], i); b = s.val(ops[1], i)
            s.flags = (m, str(a), str(b)); return
        if m.startswith('j') and m != 'jmp':
            if i.address in getattr(s, 'checks', ()):
                return
            s.flush_stores(out)
            t = ops[0].imm
            out.append(f"    if {s.cond(m)} goto L_{t:04x}")
            s.snaps[t].append(s.snapshot())
            return
        if m == 'jcxz':
            s.flush_stores(out); out.append(f"    if {s.r['cx']} = 0 goto L_{ops[0].imm:04x}"); return
        if m == 'jmp':
            s.flush_stores(out)
            if ops[0].type == x86.X86_OP_IMM:
                s.snaps[ops[0].imm].append(s.snapshot())
                out.append(f"    goto L_{ops[0].imm:04x}")
            else: out.append(f"    goto *{i.op_str}")
            return
        if m == 'call':
            s.flush_stores(out)
            if ops[0].type == x86.X86_OP_IMM:
                t = ops[0].imm
                rs = s.L.calc_ret(s.segn, t)
                n = rs[1] if isinstance(rs, tuple) else (rs or 0)
                args = s.pop_args(n)
                out.append(f"    near_{t:04x}({', '.join(args)})")
                s.r['ax'] = E(f"ret_{t:04x}"); s.setwide(['ax', 'dx'], f"near_{t:04x}()")
            else:
                out.append(f"    call {i.op_str}")
            return
        if m == 'lcall':
            s.flush_stores(out)
            t = s.L.tgt(s.segn, i.address + 1)
            s.farcall(t, i, out); return
        if m in ('retf', 'ret'):
            s.flush_all(out)
            out.append(f"    return  ; ax={s.r['ax']} dx={s.r['dx']} bx={s.r['bx']}")
            return
        if m in ('leave',): return
        if m == 'enter': return
        if m in ('cld', 'std', 'nop', 'clc', 'stc', 'cli', 'sti', 'wait', 'fwait'): return
        if m.startswith('rep') or m in ('movsb', 'movsw', 'stosb', 'stosw', 'lodsb', 'lodsw', 'scasb', 'cmpsb'):
            s.flush_stores(out)
            out.append(f"    {m} {i.op_str}  ; cx={s.r['cx']} es:di={s.r['es']}:{s.r['di']} ds:si={s.r['ds']}:{s.r['si']} al/ax={s.r['ax']}")
            return
        if m in ('pushf', 'popf', 'sahf', 'lahf'): return
        s.flush_stores(out)
        out.append(f"    ;asm {m} {i.op_str}")

    def cond(s, m):
        f = s.flags
        neg = {'je': '=', 'jne': '<>', 'jl': '<', 'jge': '>=', 'jle': '<=', 'jg': '>', 'jb': '<u', 'jae': '>=u', 'jbe': '<=u', 'ja': '>u',
               'js': '<0', 'jns': '>=0', 'jo': 'ovf', 'jno': 'noovf', 'jp': 'par', 'jnp': 'npar'}
        op = neg.get(m, m)
        if f is None: return f"flags({m})"
        if f[0] == 'cmp': return f"{f[1]} {op} {f[2]}"
        if f[0] == 'rcmp':
            op2 = {'<u': '<', '>=u': '>=', '<=u': '<=', '>u': '>', '=': '=', '<>': '<>'}.get(op, op)
            return f"{f[1]} {op2} {f[2]}"
        if f[0] == 'test':
            if len(f) == 2:
                return f"{f[1]} {op} 0"
            return f"({f[1]} and {f[2]}) {op} 0"
        if f[0] in ('arith', 'z'): return f"[{f[1]}] {op} 0"
        if f[0] == 'carry': return f"{f[1]}({m})"
        return f"flags({m})"

    def farcall(s, t, i, out):
        if t is None:
            out.append(f"    callf ?? {i.op_str}"); s.stack = []; return
        if t[0] in ('imp', 'impn'):
            out.append(f"    {t[1]}.{t[2]}({', '.join(str(x) for x in s.stack)})"); s.stack = []
            s.r['ax'] = E(f"{t[1]}_{t[2]}()"); return
        segn, off = t[1], t[2]
        if segn == s.L.syssegs:
            key = f"{off:04x}"
            name, kind = RTL.get(key, (f"rtl_{key}", 's'))
            s.rtl(name, kind, segn, off, out); return
        rs = s.L.calc_ret(segn, off)
        n = rs if isinstance(rs, int) else 0
        args = s.pop_args(n)
        pname = s.L.names.get((segn, off), f"P{segn}_{off:04x}")
        out.append(f"    {pname}({', '.join(args)})")
        s.setwide(['ax', 'bx', 'dx'], f"{pname}()")
        s.r['ax'] = E(f"{pname}()"); s.r['dx'] = E(f"hiword({pname}())")

    def rtl(s, name, kind, segn, off, out):
        R1 = ['ax', 'bx', 'dx']; R2 = ['cx', 'si', 'di']
        if kind == 'nop': return
        if kind == 'nop0': out.append(f"    {name}()"); return
        if kind == 'rangel':
            return  # range check, value stays in dx:ax
        if kind in ('r+', 'r-', 'r*', 'r/'):
            a = s.wide(R1); b = s.wide(R2)
            s.setwide(R1, f"({a} {kind[1]} {b})"); return
        if kind == 'rcmp':
            s.flags = ('rcmp', s.wide(R1), s.wide(R2)); return
        if kind == 'rfloat':
            v = s.wide(['ax', 'dx'])
            s.setwide(R1, f"{v}" if True else f"float({v})"); return
        if kind in ('rtrunc', 'rround'):
            v = s.wide(R1)
            s.setwide(['ax', 'dx'], f"{name}({v})"); return
        if kind == 'rfun':
            v = s.wide(R1)
            s.setwide(R1, f"{name}({v})"); return
        if kind in ('l*', 'l/'):
            a = s.wide(['ax', 'dx']); b = s.wide(['cx', 'bx'])
            if kind == 'l*': s.setwide(['ax', 'dx'], f"({a} * {b})")
            else:
                s.setwide(['ax', 'dx'], f"({a} div {b})"); s.r['cx'] = E(f"({a} mod {b})"); s.r['bx'] = E(f"hi({a} mod {b})")
            return
        if kind == 'random':
            n = s.stack.pop() if s.stack else '?'
            s.r['ax'] = E(f"Random({n})"); return
        if kind == 'ax':
            s.r['ax'] = E(f"{name}()"); return
        if kind == 'x':
            out.append(f"    {name}({s.r['ax']})"); return
        # stack-arg runtime call
        rs = s.L.calc_ret(segn, off)
        n = rs if isinstance(rs, int) else 0
        if name in ('WriteLn', 'WriteEnd', 'ReadLn', 'EofText', 'Eoln', 'SeekEof', 'SeekEoln'):
            args = s.pop_args(4)
        else:
            args = s.pop_args(n)
        if (name.startswith('Write') and name not in ('WriteLn', 'WriteEnd', 'WriteRec')) or name == 'ReadStr':
            # file pointer stays on stack
            out.append(f"    {name}({', '.join(args)})")
            return
        out.append(f"    {name}({', '.join(args)})")
        if name in ('ValR', 'ValR2'): s.setwide(R1, f"Val({args[0] if args else ''})")
        elif name in ('ValL', 'ValL2', 'FileSize', 'Pos'): s.setwide(['ax', 'dx'], f"{name}({', '.join(args)})")
        elif name in ('EofText', 'Eoln', 'Eof', 'SeekEof', 'SeekEoln', 'IOResult'): s.r['ax'] = E(f"{name}({', '.join(args)})")
        else: s.r['ax'] = E(f"{name}()")


SP2_SHIFT = {  # SP2.EXE: System unit at segment 22, entries shifted against LE1
 '185d':'1833','1863':'1839','186f':'1845','1875':'184b','187f':'1855','1883':'1859','1887':'185d','188f':'1865',
 '18d1':'18a7','1922':'18f8','1995':'196b','19a8':'197e','1a33':'1a09','1adc':'1ab2','1d1c':'1cf2','1db1':'1d87',
 '21e8':'21be','2233':'2209','2264':'223a','22c7':'229d','2311':'22e7','232c':'2302','2386':'235c','23aa':'2380','23c2':'2394',
 '0d20':'0cf6','0d6d':'0d43','0da3':'0d79','0e08':'0dde','0e40':'0e16','0f38':'0f0e','0f50':'0f26','0f8d':'0f63','1079':'104f',
 '10ea':'10c0','1104':'10da','1169':'113f','1195':'116b','11db':'11b1','1206':'11dc','1218':'11ee','1292':'1268','1301':'12d7',
 '1396':'136c','13b6':'138c','13f2':'13c8','1461':'1437','0adc':'0ab2','0b20':'0af6','0b29':'0aff','0ba1':'0b77','0bd5':'0bab',
 '0bdc':'0bb2','0c73':'0c49','0ca3':'0c79','0cbb':'0c91','09a6':'097c','0a3e':'0a14','0a9b':'0a71','0a8c':'0a62','0a91':'0a67','0a96':'0a6c',
}
def use_sp2():
    global RTL
    base = dict(RTL)
    new = {k: v for k, v in base.items() if k < '0900'}   # identical low part (up to the text routines)
    for k, v in SP2_SHIFT.items():
        if v in base: new[k] = base[v]
    new['22fa'] = ('FilePos', 's'); new['091d'] = ('WritePChar', 's')
    RTL.clear(); RTL.update(new)

def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    path, outdir = args[0], args[1]
    segs = [int(x) for x in args[2].split(',')] if len(args) > 2 else None
    if '--sp2' in sys.argv: use_sp2()
    L = Lifter(path)
    if '--sp2' in sys.argv: L.syssegs = 22
    procs = L.discover()
    os.makedirs(outdir, exist_ok=True)
    for segn in sorted(procs):
        if segn == L.syssegs or (segs and segn not in segs): continue
        seg = L.n.segs[segn - 1]
        if seg['flags'] & 1: continue
        entries = sorted(procs[segn])
        done = set(); lines = []
        q = list(entries)
        allp = set(entries)
        res = {}
        while q:
            e = q.pop(0)
            if e in done: continue
            done.add(e)
            r = L.lift_proc(segn, e)
            if not r: continue
            body, end, nears = r
            res[e] = (body, end)
            for nc in nears:
                if nc not in allp: allp.add(nc); q.append(nc)
        for e in sorted(res):
            if e - 1 in res:
                fi = L.ins_at(segn, e - 1)
                if fi is not None and fi.mnemonic == 'inc' and fi.op_str == 'bp': continue
            body, end = res[e]
            rs = L.calc_ret(segn, e)
            lines.append(f"\nPROC P{segn}_{e:04x}  (ret {rs}, ends ~{end:04x})")
            lines.extend(body)
        open(os.path.join(outdir, f"seg{segn:02d}.pas.txt"), 'w').write('\n'.join(lines))
        print(segn, len(res), 'procs')

if __name__ == '__main__':
    main()
