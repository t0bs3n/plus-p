"""Run Borland Pascal 7 System-unit routines (seg24 of LE1.EXE) in Unicorn, as ground truth."""
import sys, os, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 're'))
from ne import NE
from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UcError
from unicorn.x86_const import *
EXE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'original', 'pp3_imspiel', 'LE1.EXE')
CS, DS, SS, STUB = 0x1000, 0x2000, 0x3000, 0x4000
class RTL:
    def __init__(s):
        n = NE(EXE); code = n.segs[23]['data']
        s.mu = Uc(UC_ARCH_X86, UC_MODE_16)
        s.mu.mem_map(0, 0x100000)
        s.mu.mem_write(CS * 16, code)
        s.mu.mem_write(STUB * 16, b'\xf4')  # hlt
    def call(s, off, regs, stack=()):
        mu = s.mu
        mu.reg_write(UC_X86_REG_CS, CS); mu.reg_write(UC_X86_REG_DS, DS); mu.reg_write(UC_X86_REG_SS, SS); mu.reg_write(UC_X86_REG_ES, DS)
        sp = 0xfff0
        for w in stack:
            sp -= 2; mu.mem_write(SS * 16 + sp, struct.pack('<H', w))
        sp -= 2; mu.mem_write(SS * 16 + sp, struct.pack('<H', STUB))
        sp -= 2; mu.mem_write(SS * 16 + sp, struct.pack('<H', 0))
        mu.reg_write(UC_X86_REG_SP, sp)
        for k, v in regs.items(): mu.reg_write(getattr(sys.modules['unicorn.x86_const'], 'UC_X86_REG_' + k.upper()), v)
        try:
            mu.emu_start(CS * 16 + off, STUB * 16, count=200000)
        except UcError as e:
            return None
        ip = mu.reg_read(UC_X86_REG_IP); cs = mu.reg_read(UC_X86_REG_CS)
        if cs != STUB: return ('error', cs, ip)
        r = {k: mu.reg_read(getattr(sys.modules['unicorn.x86_const'], 'UC_X86_REG_' + k.upper())) for k in ('ax', 'bx', 'cx', 'dx', 'si', 'di', 'flags')}
        return r
    def rop(s, off, a, b):
        r = s.call(off, dict(ax=a[0], bx=a[1], dx=a[2], cx=b[0], si=b[1], di=b[2]))
        if r is None or isinstance(r, tuple): return None
        return (r['ax'], r['bx'], r['dx'])
