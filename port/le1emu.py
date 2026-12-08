"""Emulate LE1.EXE (PLUS-P Spielleiter, Borland Pascal 7 / Win16) procedures in Unicorn.

Not a Windows emulator: segments are loaded at real-mode paragraphs, relocations are applied
directly, DOS int 21h file services are served from a host directory, Windows imports are
stubbed (UI calls are no-ops), and GetMem/FreeMem are served by a Python allocator.
Purpose: an introspectable oracle for differential testing of the Python port.
"""
import sys, os, struct, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 're'))
from ne import NE
from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UcError, UC_HOOK_INTR, UC_HOOK_CODE
from unicorn.x86_const import *

EXE_DEFAULT = os.path.join(HERE, '..', 'run', 'LE1_test.EXE')

# Windows imports: (module, ordinal) -> (name, argbytes, return value)
IMPORTS = {
    ('USER', 1): ('MessageBox', 12, 1), ('USER', 92): ('SetDlgItemText', 8, 0), ('USER', 93): ('GetDlgItemText', 10, 0),
    ('USER', 104): ('MessageBeep', 2, 0), ('USER', 125): ('InvalidateRect', 8, 0), ('USER', 124): ('UpdateWindow', 2, 0),
    ('USER', 111): ('SendMessage', 10, 0), ('USER', 22): ('SetFocus', 2, 0), ('USER', 37): ('SetWindowText', 6, 0),
    ('USER', 36): ('GetWindowText', 8, 0), ('USER', 179): ('GetSystemMetrics', 2, 0),
    ('USER', 174): ('LoadIcon', 6, 1), ('USER', 173): ('LoadCursor', 6, 1),
    ('KERNEL', 169): ('GetFreeSpace', 2, 0), ('KERNEL', 25): ('GlobalCompact', 4, 0),
    ('USER', 56): ('MoveWindow', 12, 0), ('USER', 62): ('SetScrollPos', 8, 0), ('USER', 91): ('GetDlgItem', 4, 1),
    ('USER', 135): ('?135', 2, 0), ('USER', 68): ('?68', 4, 0), ('USER', 66): ('GetDC?', 2, 1), ('USER', 64): ('?64', 4, 0),
    ('USER', 421): ('wvsprintf', 12, 0), ('KEYBOARD', 5): ('AnsiToOem', 8, 1), ('KEYBOARD', 6): ('OemToAnsi', 8, 1), ('USER', 114): ('?114', 2, 0), ('USER', 113): ('?113', 2, 0),
}

class Emu:
    def __init__(s, gamedir, exe=EXE_DEFAULT, trace=False, sysseg=24, sysvar=0x2bc0):
        """sysseg: segment of the BP System unit (LE1: 24, SP2: 22); sysvar: DS base of the System
        variables block (LE1 0x2bc0, SP2 0x317e; RandSeed at +0x24, Test8086 at +0x2a, FileMode at +0x2b)"""
        s.gamedir = gamedir
        s.sysseg = sysseg; s.sysvar = sysvar
        s.n = n = NE(exe)
        s.mu = mu = Uc(UC_ARCH_X86, UC_MODE_16)
        mu.mem_map(0, 0x110000)
        s.ents = n.entries()
        # layout
        para = 0x100
        s.segbase = {}
        for sg in n.segs:
            size = max(sg['len'], sg['minalloc']) + 16
            if sg['n'] == n.autodata: size = 0x10000
            s.segbase[sg['n']] = para
            para += (size + 15) // 16
        s.ds = s.segbase[n.autodata]
        s.thunkseg = para; para += 0x100
        s.stubseg = para; para += 1
        s.heapseg = para
        s.heap_next = para
        # load data
        for sg in n.segs:
            if sg['data']: mu.mem_write(s.segbase[sg['n']] * 16, sg['data'])
        mu.mem_write(s.stubseg * 16, b'\xf4')
        # imports -> thunks
        s.thunks = {}; s.thunk_by_off = {}
        def thunk_for(mod, ordn):
            key = (mod, ordn)
            if key not in s.thunks:
                off = len(s.thunks) * 4
                s.thunks[key] = off; s.thunk_by_off[off] = key
                nb = IMPORTS.get(key, ('?', 0, 0))[1]
                mu.mem_write(s.thunkseg * 16 + off, bytes([0xCA, nb & 0xff, nb >> 8, 0x90]))
            return s.thunks[key]
        # relocations
        for sg in n.segs:
            if not sg['data']: continue
            base = s.segbase[sg['n']] * 16
            data = bytearray(sg['data'])
            for atype, rtype, off, a, b in sg['relocs']:
                kind = rtype & 3; additive = rtype & 4
                if kind == 0:
                    if a == 0xff:
                        e = s.ents[b]; tseg, toff = e
                    else:
                        tseg, toff = a, b
                    tsel = s.segbase[tseg]
                elif kind in (1, 2):
                    mod = n.mods[a - 1]
                    ordn = b if kind == 1 else n.impname(a, b)
                    toff = thunk_for(mod, ordn); tsel = s.thunkseg
                else:
                    continue  # osfixup (FPU emulation) - unused
                o = off; guard = 0
                while True:
                    nxt = struct.unpack_from('<H', data, o)[0]
                    if atype == 3:
                        if additive:
                            cur = struct.unpack_from('<H', data, o)[0]
                            struct.pack_into('<HH', data, o, (cur + toff) & 0xffff, tsel)
                        else:
                            struct.pack_into('<HH', data, o, toff, tsel)
                    elif atype == 2:
                        struct.pack_into('<H', data, o, tsel)
                    elif atype == 5:
                        if additive:
                            cur = struct.unpack_from('<H', data, o)[0]; struct.pack_into('<H', data, o, (cur + toff) & 0xffff)
                        else:
                            struct.pack_into('<H', data, o, toff)
                    elif atype == 0:
                        data[o] = toff & 0xff
                    if additive or nxt == 0xffff: break
                    o = nxt; guard += 1
                    if guard > 10000: break
            mu.mem_write(base, bytes(data))
        # runtime library patches: GetMem / FreeMem served from Python
        s.sys = s.segbase[sysseg]
        mu.mem_write(s.sys * 16 + 0x012d, b'\xca\x02\x00')   # GetMem(size): retf 2
        mu.mem_write(s.sys * 16 + 0x0147, b'\xca\x06\x00')   # FreeMem(p,size): retf 6
        mu.mem_write(s.sys * 16 + 0x0167, b'\xcb')   # MemAvail -> big
        mu.mem_write(s.sys * 16 + 0x0195, b'\xcb')   # MaxAvail -> big
        # system variables
        s.mu.mem_write(s.ds * 16 + sysvar + 0x2a, b'\x00')  # Test8086 = 8086 code paths
        s.mu.mem_write(s.ds * 16 + sysvar + 0x2b, b'\x02')  # FileMode
        s.files = {}; s.next_handle = 5
        s.allocs = []
        s.cwd = ''
        s.trace = trace
        s.log = []
        mu.hook_add(UC_HOOK_INTR, s._intr)
        mu.hook_add(UC_HOOK_CODE, s._thunk_hook, begin=s.thunkseg * 16, end=s.thunkseg * 16 + 0xfff)
        mu.hook_add(UC_HOOK_CODE, s._mem_hook, begin=s.sys * 16 + 0x012d, end=s.sys * 16 + 0x012d)
        mu.hook_add(UC_HOOK_CODE, s._free_hook, begin=s.sys * 16 + 0x0147, end=s.sys * 16 + 0x0147)
        mu.hook_add(UC_HOOK_CODE, s._avail_hook, begin=s.sys * 16 + 0x0167, end=s.sys * 16 + 0x0167)
        mu.hook_add(UC_HOOK_CODE, s._avail_hook, begin=s.sys * 16 + 0x0195, end=s.sys * 16 + 0x0195)
        s.stack_top = 0xFFF0
        mu.hook_add(UC_HOOK_CODE, s._runerr_hook, begin=s.sys * 16 + 0x005d, end=s.sys * 16 + 0x005d)

    # ---------- memory helpers
    def lin(s, seg, off): return seg * 16 + off
    def r8(s, seg, off): return s.mu.mem_read(seg * 16 + off, 1)[0]
    def r16(s, seg, off): return struct.unpack('<H', s.mu.mem_read(seg * 16 + off, 2))[0]
    def w16(s, seg, off, v): s.mu.mem_write(seg * 16 + off, struct.pack('<H', v & 0xffff))
    def rbytes(s, seg, off, n): return bytes(s.mu.mem_read(seg * 16 + off, n))
    def wbytes(s, seg, off, b): s.mu.mem_write(seg * 16 + off, bytes(b))
    def far(s, seg, off):
        o, sg = struct.unpack('<HH', s.mu.mem_read(seg * 16 + off, 4)); return sg, o
    def alloc(s, size):
        seg = s.heap_next; s.heap_next += (size + 15) // 16 + 1
        if s.heap_next * 16 > 0x10FFF0: raise MemoryError('emu heap')
        s.mu.mem_write(seg * 16, b'\0' * size)
        return seg, 0

    # ---------- hooks
    def _mem_hook(s, mu, addr, size, ud):
        sp = mu.reg_read(UC_X86_REG_SP); ss = mu.reg_read(UC_X86_REG_SS)
        n = s.r16(ss, sp + 4)
        seg, off = s.alloc(n)
        s.allocs.append((seg, n))
        mu.reg_write(UC_X86_REG_AX, off); mu.reg_write(UC_X86_REG_DX, seg)
    def _runerr_hook(s, mu, addr, size, ud):
        sp = mu.reg_read(UC_X86_REG_SP); ss = mu.reg_read(UC_X86_REG_SS)
        ip = s.r16(ss, sp); cs = s.r16(ss, sp + 2)
        inv = {v: k for k, v in s.segbase.items()}
        raise RuntimeError(f'RunError {mu.reg_read(UC_X86_REG_AX)} called from seg{inv.get(cs, hex(cs))}:{ip:04x}')
    def _avail_hook(s, mu, addr, size, ud):
        mu.reg_write(UC_X86_REG_AX, 0); mu.reg_write(UC_X86_REG_DX, 0x0010)
    def _free_hook(s, mu, addr, size, ud):
        pass
    def _thunk_hook(s, mu, addr, size, ud):
        off = addr - s.thunkseg * 16
        key = s.thunk_by_off.get(off)
        name, nb, ret = IMPORTS.get(key, (None, 0, 0))
        if name is None:
            raise RuntimeError(f'unknown import {key}')
        mu.reg_write(UC_X86_REG_AX, ret); mu.reg_write(UC_X86_REG_DX, 0)
        if name in ('AnsiToOem', 'OemToAnsi'):
            sp = mu.reg_read(UC_X86_REG_SP); ss = mu.reg_read(UC_X86_REG_SS)
            doff, dseg, soff, sseg = (s.r16(ss, sp + k) for k in (4, 6, 8, 10))
            i = 0
            while True:
                c = s.r8(sseg, soff + i); s.mu.mem_write(dseg * 16 + doff + i, bytes([c])); i += 1
                if c == 0 or i > 512: break
        if s.trace: s.log.append(('api', name))
    def hostpath(s, name):
        name = name.replace('\\', '/')
        if len(name) > 1 and name[1] == ':': name = name[2:]
        if name.startswith('/'):
            name = name.lstrip('/')
        else:
            name = os.path.join(s.cwd, name) if s.cwd else name
        # case-insensitive resolution
        def dos83(p):
            base, dot, ext = p.partition('.')
            return base[:8] + (dot + ext[:3] if dot else '')
        parts = [dos83(p) for p in name.split('/') if p and p != '.']
        cur = s.gamedir
        for i, p in enumerate(parts):
            cand = os.path.join(cur, p)
            if not os.path.exists(cand) and os.path.isdir(cur):
                low = {x.lower(): x for x in os.listdir(cur)}
                if p.lower() in low: cand = os.path.join(cur, low[p.lower()])
                elif i < len(parts) - 1:
                    # DOS 8.3 truncation
                    pass
            cur = cand
        return cur
    def _setcf(s, cf):
        fl = s.mu.reg_read(UC_X86_REG_FLAGS)
        s.mu.reg_write(UC_X86_REG_FLAGS, (fl | 1) if cf else (fl & ~1))
    def _intr(s, mu, intno, ud):
        if intno != 0x21:
            raise RuntimeError(f'int {intno:x}')
        ax = mu.reg_read(UC_X86_REG_AX); ah = ax >> 8
        bx = mu.reg_read(UC_X86_REG_BX); cx = mu.reg_read(UC_X86_REG_CX); dx = mu.reg_read(UC_X86_REG_DX)
        ds = mu.reg_read(UC_X86_REG_DS)
        def cstr(seg, off):
            b = bytearray()
            while True:
                c = s.r8(seg, off + len(b))
                if c == 0: break
                b.append(c)
            return b.decode('cp437')
        err = 0; res = None
        if ah in (0x3c, 0x3d):
            fn = cstr(ds, dx); hp = s.hostpath(fn)
            try:
                if ah == 0x3c:
                    os.makedirs(os.path.dirname(hp), exist_ok=True) if os.path.isdir(os.path.dirname(os.path.dirname(hp))) else None
                    f = open(hp, 'w+b')
                else:
                    mode = ax & 3
                    if not os.path.exists(hp): raise FileNotFoundError
                    f = open(hp, 'r+b' if mode else 'rb')
                h = s.next_handle; s.next_handle += 1; s.files[h] = f; res = h
                if s.trace: s.log.append(('open', fn, ah))
            except FileNotFoundError:
                err = 2 if os.path.isdir(os.path.dirname(hp)) else 3
                if s.trace: s.log.append(('openfail', fn, hp))
            except IsADirectoryError:
                err = 5
        elif ah == 0x3e:
            f = s.files.pop(bx, None)
            if f: f.close()
            else: err = 6
        elif ah == 0x3f:
            f = s.files.get(bx)
            if not f: err = 6
            else:
                data = f.read(cx); s.wbytes(ds, dx, data); res = len(data)
        elif ah == 0x40:
            f = s.files.get(bx)
            if bx in (1, 2): res = cx
            elif not f: err = 6
            else:
                if cx == 0: f.truncate(); res = 0
                else: f.write(s.rbytes(ds, dx, cx)); res = cx
        elif ah == 0x41:
            hp = s.hostpath(cstr(ds, dx))
            try: os.remove(hp)
            except FileNotFoundError: err = 2
        elif ah == 0x42:
            f = s.files.get(bx)
            pos = (cx << 16) | dx
            if pos & 0x80000000: pos -= 1 << 32
            f.seek(pos, ax & 0xff)
            p = f.tell(); res = p & 0xffff; mu.reg_write(UC_X86_REG_DX, p >> 16)
        elif ah == 0x19:
            res = 2  # C:
            mu.reg_write(UC_X86_REG_AX, (ax & 0xff00) | 2); s._setcf(False); return
        elif ah == 0x47:
            si = mu.reg_read(UC_X86_REG_SI)
            s.wbytes(ds, si, s.cwd.replace('/', '\\').encode('cp437') + b'\0'); res = 0x0100
        elif ah == 0x0e:
            mu.reg_write(UC_X86_REG_AX, (ax & 0xff00) | 26); return
        elif ah == 0x2c:
            mu.reg_write(UC_X86_REG_CX, 0x0c00); mu.reg_write(UC_X86_REG_DX, 0); return
        elif ah == 0x2a:
            mu.reg_write(UC_X86_REG_CX, 1996); mu.reg_write(UC_X86_REG_DX, 0x0401); mu.reg_write(UC_X86_REG_AX, 1); return
        elif ah == 0x36:
            mu.reg_write(UC_X86_REG_AX, 64); mu.reg_write(UC_X86_REG_BX, 0x7fff); mu.reg_write(UC_X86_REG_CX, 512); mu.reg_write(UC_X86_REG_DX, 0x7fff); return
        elif ah == 0x56:
            src = s.hostpath(cstr(ds, dx)); es = mu.reg_read(UC_X86_REG_ES); di = mu.reg_read(UC_X86_REG_DI)
            dst = s.hostpath(cstr(es, di))
            try: os.rename(src, dst)
            except OSError: err = 5
        elif ah == 0x44:
            mu.reg_write(UC_X86_REG_DX, 0 if bx in s.files else 0x80); res = None
        elif ah == 0x4c:
            raise SystemExit(f'program halt {ax & 0xff}')
        else:
            raise RuntimeError(f'int21 ah={ah:x}')
        if err:
            mu.reg_write(UC_X86_REG_AX, err); s._setcf(True)
        else:
            if res is not None: mu.reg_write(UC_X86_REG_AX, res)
            s._setcf(False)

    # ---------- calling
    def call(s, segn, off, args=(), max_insns=0):
        """call far Pascal procedure: args are 16-bit words in source order (as pushed)"""
        mu = s.mu
        ss = s.ds; sp = s.stack_top
        for w in args:
            sp -= 2; s.w16(ss, sp, w)
        sp -= 2; s.w16(ss, sp, s.stubseg)
        sp -= 2; s.w16(ss, sp, 0)
        mu.reg_write(UC_X86_REG_SS, ss); mu.reg_write(UC_X86_REG_SP, sp)
        mu.reg_write(UC_X86_REG_DS, s.ds); mu.reg_write(UC_X86_REG_ES, s.ds)
        mu.reg_write(UC_X86_REG_BP, 0)
        mu.reg_write(UC_X86_REG_CS, s.segbase[segn]);
        try:
            mu.emu_start(s.segbase[segn] * 16 + off, s.stubseg * 16, count=max_insns)
        except UcError as e:
            cs = mu.reg_read(UC_X86_REG_CS); ip = mu.reg_read(UC_X86_REG_IP)
            inv = {v: k for k, v in s.segbase.items()}
            raise RuntimeError(f'emu error {e} at seg{inv.get(cs, hex(cs))}:{ip:04x}')
        cs = mu.reg_read(UC_X86_REG_CS); ip = mu.reg_read(UC_X86_REG_IP)
        if cs != s.stubseg:
            inv = {v: k for k, v in s.segbase.items()}
            raise RuntimeError(f'stopped at seg{inv.get(cs, hex(cs))}:{ip:04x}')
        return mu.reg_read(UC_X86_REG_AX), mu.reg_read(UC_X86_REG_DX)

    def code_segments(s):
        """{paragraph: bytes} of all code segments (string constants live there)"""
        out = {}
        for sg in s.n.segs:
            if sg['n'] == s.n.autodata: continue
            size = max(sg['len'], sg['minalloc'])
            out[s.segbase[sg['n']]] = s.rbytes(s.segbase[sg['n']], 0, size)
        return out

    def call_near(s, segn, off, args=()):
        mu = s.mu
        hlt_off = max(s.n.segs[segn - 1]['len'], s.n.segs[segn - 1]['minalloc']) + 2
        mu.mem_write(s.segbase[segn] * 16 + hlt_off, b'\xf4')
        ss = s.ds; sp = s.stack_top
        for w in args:
            sp -= 2; s.w16(ss, sp, w)
        sp -= 2; s.w16(ss, sp, hlt_off)
        mu.reg_write(UC_X86_REG_SS, ss); mu.reg_write(UC_X86_REG_SP, sp)
        mu.reg_write(UC_X86_REG_DS, s.ds); mu.reg_write(UC_X86_REG_ES, s.ds); mu.reg_write(UC_X86_REG_BP, 0)
        mu.reg_write(UC_X86_REG_CS, s.segbase[segn])
        try:
            mu.emu_start(s.segbase[segn] * 16 + off, s.segbase[segn] * 16 + hlt_off)
        except UcError as e:
            cs = mu.reg_read(UC_X86_REG_CS); ip = mu.reg_read(UC_X86_REG_IP)
            inv = {v: k for k, v in s.segbase.items()}
            raise RuntimeError(f'emu error {e} at seg{inv.get(cs, hex(cs))}:{ip:04x}')
        cs = mu.reg_read(UC_X86_REG_CS); ip = mu.reg_read(UC_X86_REG_IP)
        if cs != s.segbase[segn] or ip != hlt_off:
            inv = {v: k for k, v in s.segbase.items()}
            raise RuntimeError(f'stopped at seg{inv.get(cs, hex(cs))}:{ip:04x}')
        return mu.reg_read(UC_X86_REG_AX), mu.reg_read(UC_X86_REG_DX)

    def check_runerror(s):
        # System.ExitCode / ErrorAddr: RunError jumps to 005d -> halt; detected via int21 4c
        pass
