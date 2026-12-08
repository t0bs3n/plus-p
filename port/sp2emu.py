"""Emulate the PLUS-P player program SP2.EXE: bootstrap the state after login for company u."""
import sys, os, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from le1emu import Emu
SP2_EXE = os.path.join(HERE, '..', 'run', 'SP2_test.EXE')
W = 0
def sp2(gamedir, u=1):
    e = Emu(gamedir, exe=SP2_EXE, sysseg=22, sysvar=0x317e)
    e.call(16, 0x3ca4, [W])                 # haupt.dta (game master settings, period, path)
    e.w16(e.ds, 0x9cb3, u)                  # company number (login)
    e.call(18, 0x3601, [W, u])              # u_<u>_temp.dat: alternatives 1..4 -> G_457b[k], record 5 -> G_8536
    e.mu.mem_write(e.ds * 16 + 0x9cce, bytes([e.r8(e.ds, 0x523a)]))
    e.call(18, 0x34ee, [W])                 # env.tmp -> G_93f5 / G_97d4
    e.call(18, 0x343e, [])
    e.call(1, 0x3fa3, [])
    return e
if __name__ == '__main__':
    import tempfile, struct
    sys.path.insert(0, os.path.join(HERE, 're'))
    import r48
    d = tempfile.mkdtemp(); shutil.copytree(os.path.join(HERE, '..', 'run', 'base'), d + '/g')
    e = sp2(d + '/g', 1)
    print('company', e.r16(e.ds, 0x9cb3), 'period?', e.r16(e.ds, 0x9cb5), 'path', e.rbytes(e.ds, 0x9ccf, 12))
    for k in (1, 2, 3, 4):
        base = 0x457b + k * 3263
        print('alt', k, 'price A', float(r48.from_bytes(e.rbytes(e.ds, base + 0xa08, 6))), 'cash', float(r48.from_bytes(e.rbytes(e.ds, base + 0xbd9, 6))))
