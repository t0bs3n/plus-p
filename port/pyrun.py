"""Run one 'Neue Periode' with the Python reference port alone (no emulator).
usage: python3 -I pyrun.py GAMEDIR [--trace FILE]   (GAMEDIR is modified in place)"""
import sys, os, json, time, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bprt
from steps import STEPS
from difftest import port_step
IMG = os.path.join(HERE, '..', 'engine', 'image')

def machine(gamedir, img=IMG):
    meta = json.load(open(os.path.join(img, 'image.json')))
    ds = open(os.path.join(img, 'ds.bin'), 'rb').read()
    m = bprt.Machine(gamedir, ds, meta['ds_seg'], {}, meta['heap_next'])
    for para in meta['code_segs']:
        m.segs[int(para, 16)] = bytearray(open(os.path.join(img, f'seg_{para}.bin'), 'rb').read())
    cfg = os.path.join(gamedir, '_plusp.json')     # settings of the new version (not a file of the original)
    if os.path.exists(cfg): m.rules = json.load(open(cfg)).get('rules', 1997)
    return m

def run(gamedir, trace=None):
    m = machine(gamedir)
    if trace: install_trace(m, trace)
    for st in STEPS:
        port_step(m, st)
    for fv in m.files.values(): fv.close()
    return m

def state_hash(m):
    h = zlib.crc32(bytes(m.segs[m.ds_seg][:0xaa6e]))
    for sg in sorted(m.segs):
        if sg >= 0x8dd1 and sg != m.ds_seg: h = zlib.crc32(bytes(m.segs[sg]), h)
    return h

def install_trace(m, path):
    """log every procedure exit (name, hash of DS below the stack + heap, bytes written so far)"""
    import ref
    out = open(path, 'w')
    for k in list(vars(ref.P)):
        fn = getattr(ref.P, k)
        if not (k.startswith('P') and callable(fn)): continue
        def wrap(fn=fn, k=k):
            def w(mm, *a):
                r = fn(mm, *a)
                out.write(f'{k} {state_hash(mm):08x}\n')
                return r
            return w
        setattr(ref.P, k, wrap())

if __name__ == '__main__':
    t = time.time()
    tr = sys.argv[sys.argv.index('--trace') + 1] if '--trace' in sys.argv else None
    run(sys.argv[1], tr)
    print(f'period done in {time.time() - t:.1f}s')
