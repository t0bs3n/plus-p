"""Run the 'Neue Periode' sequence of LE1.EXE (P2_0c7f) step by step inside the emulator."""
import sys, os, shutil, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from le1emu import Emu

def pstr_ptr(e, seg, off): return [seg, off]

def run_period(gamedir, hook=None, randseed=(0x1234, 0x5678), cut=None):
    e = Emu(gamedir)
    W = 0  # HWindow
    def step(name, segn, off, args=(), near=False):
        t = time.time()
        if near: r = e.call_near(segn, off, args)
        else: r = e.call(segn, off, args)
        if hook: hook(e, name)
        return r
    # Randomize (patched in the Wine test binary) -> RandSeed
    e.w16(e.ds, 0x2be4, randseed[0]); e.w16(e.ds, 0x2be6, randseed[1])
    step('P18_2164 load haupt', 18, 0x2164, [W])
    step('startup P20_093f env', 20, 0x093f, [W])   # program start loads env.tmp
    nU = e.r8(e.ds, 0xa551); per = e.r16(e.ds, 0xa552)
    step('near_048c', 2, 0x048c, [nU, per, e.ds, 0xa56b], near=True)
    for nm, sg, off in [('P20_0a31', 20, 0x0a31), ('P20_093f', 20, 0x093f), ('P20_1357', 20, 0x1357), ('P20_008b', 20, 0x008b), ('P20_0259', 20, 0x0259)]:
        step(nm, sg, off, [W])
    if e.r16(e.ds, 0xa552) == 0:
        step('P10_adee', 10, 0xadee, [W])
    step('P8_9c17 Personal', 8, 0x9c17, [W])
    order = ['P7_02c5','P7_5343','P7_3e34','P4_c7af','P10_ae3e','P7_7d45','P4_b66e','P15_30cc','P15_47a1','P1_3115','near_0720','P4_25a9','P18_2c51','P3_7b94','near_0a5d','P5_3717','reset','P7_9877']
    skip = set(order[order.index(cut):]) if cut else set()
    _step = step
    def step(name, segn, off, args=(), near=False):
        if name.split('(')[0].split(' ')[0] in skip: return None
        return _step(name, segn, off, args, near)
    step('P7_02c5', 7, 0x02c5)
    for k in (1, 2, 3, 4): step(f'P7_5343({k})', 7, 0x5343, [k])
    step('P7_3e34', 7, 0x3e34)
    step('P4_c7af', 4, 0xc7af, [W])
    step('P10_ae3e', 10, 0xae3e, [W])
    step('P7_7d45', 7, 0x7d45)
    step('P4_b66e', 4, 0xb66e, [W])
    step('P15_30cc', 15, 0x30cc, [W])
    step('P15_47a1', 15, 0x47a1)
    step('P1_3115', 1, 0x3115)
    step('near_0720', 2, 0x0720, near=True)
    step('P4_25a9', 4, 0x25a9)
    nU = e.r8(e.ds, 0xa551)
    for u in range(1, nU + 1):
        if 'P18_2c51' in skip: break
        sg, off = e.far(e.ds, 0xa768 + u * 4)
        if e.r8(sg, off + 0xcb2) != 0:
            step(f'P18_2c51({u})', 18, 0x2c51, [W, u, e.ds, 0xa56b])
    step('P3_7b94', 3, 0x7b94, [W])
    step('near_0a5d', 2, 0x0a5d, near=True)
    step('P5_3717', 5, 0x3717)
    for u in range(1, nU + 1):
        if 'reset' in skip: break
        sg, off = e.far(e.ds, 0xa768 + u * 4)
        e.w16(sg, off + 0xae9, 0); e.w16(sg, off + 0xaeb, 0); e.w16(sg, off + 0xaed, 0); e.mu.mem_write(sg * 16 + off + 0x89c, b'\0')
    step('P7_9877', 7, 0x9877)
    step('P20_04dc', 20, 0x04dc, [W])
    step('P20_018b', 20, 0x018b)
    e.w16(e.ds, 0xa552, e.r16(e.ds, 0xa552) + 1)
    for k in range(1, 21): e.w16(e.ds, 0xa81a + k * 2, 0)
    for k in range(1, 21): e.w16(e.ds, 0xa842 + k * 2, 1)
    step('P18_1f27', 18, 0x1f27)
    step('P20_10fb', 20, 0x10fb, [W])
    step('P20_0a31', 20, 0x0a31, [W])
    step('P20_0b2b', 20, 0x0b2b, [W])
    step('P2_3d9d', 2, 0x3d9d)
    step('P1_359d', 1, 0x359d)
    for k in range(1, 21): e.w16(e.ds, 0xa81a + k * 2, 0)
    for k in range(1, 21): e.w16(e.ds, 0xa842 + k * 2, 1)
    return e

if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    cut = sys.argv[3] if len(sys.argv) > 3 else None
    shutil.rmtree(dst, ignore_errors=True); shutil.copytree(src, dst)
    t = time.time()
    run_period(dst, hook=lambda e, n: print("done", n, flush=True), cut=cut)
