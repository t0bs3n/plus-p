"""Differential test: original procedure (in the emulator) vs. Python reference port.

usage:  python3 difftest.py STEP [--state DIR] [--all-after]
  runs the original sequence up to (not including) STEP in the emulator, snapshots memory + files,
  then runs STEP once in the emulator and once in the port from the identical snapshot, and
  compares DS globals, heap blocks and every file in the game directory byte-for-byte.
python3 difftest.py --full [--state DIR]   : run the whole period in both and compare at the end.
"""
import sys, os, shutil, struct, tempfile, filecmp, importlib, argparse, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from le1emu import Emu
from steps import STEPS, ds_mask, DS_COMPARE_END, W
import bprt

BASE = os.path.join(HERE, '..', 'run', 'base')

class EA:
    """step accessor over the emulator"""
    def __init__(s, e): s.e = e; s.ds = e.ds; s.skip = set()
    def b(s, a): return s.e.r8(s.e.ds, a)
    def w(s, a): v = s.e.r16(s.e.ds, a); return v - 0x10000 if v & 0x8000 else v
    def setw(s, a, v): s.e.w16(s.e.ds, a, v)
    def Uptr(s, u): return s.e.far(s.e.ds, 0xa768 + u * 4)
    def Uget(s, u, off, kind):
        sg, o = s.Uptr(u)
        return s.e.r8(sg, o + off) if kind == 'b' else s.e.r16(sg, o + off)
    def Uset(s, u, off, kind, v):
        sg, o = s.Uptr(u)
        if kind == 'b': s.e.mu.mem_write(sg * 16 + o + off, bytes([v & 0xff]))
        else: s.e.w16(sg, o + off, v)

class MA:
    """step accessor over the port Machine"""
    def __init__(s, m): s.m = m; s.ds = m.ds_seg; s.skip = set()
    def b(s, a): return s.m.G.b[a]
    def w(s, a): return s.m.G.w[a]
    def setw(s, a, v): s.m.G.w[a] = v
    def Uset(s, u, off, kind, v):
        U = s.m.at(s.m.G.p[0xa768 + u * 4])
        if kind == 'b': U.b[off] = v
        else: U.w[off] = v
    def Uget(s, u, off, kind):
        U = s.m.at(s.m.G.p[0xa768 + u * 4]); return U.b[off] if kind == 'b' else U.uw[off]

def emu_step(e, step):
    name, kind, seg, off, argf = step
    A = EA(e)
    if kind == 'py': argf(A); return
    if kind == 'bankrupt':
        for u in range(1, A.b(0xa551) + 1):
            if A.Uget(u, 0xcb2, 'b') != 0: e.call(seg, off, [W, u, e.ds, 0xa56b])
        return
    args = argf(A)
    if args is None: return
    if kind == 'near': e.call_near(seg, off, args)
    else: e.call(seg, off, args)

def port_step(m, step):
    import ref
    name, kind, seg, off, argf = step
    A = MA(m)
    if kind == 'py': argf(A); return
    fn = getattr(ref.P, f'P{seg}_{off:04x}')
    if kind == 'bankrupt':
        for u in range(1, A.b(0xa551) + 1):
            if A.Uget(u, 0xcb2, 'b') != 0: fn(m, W, u, m.ds_seg, 0xa56b)
        return
    args = argf(A)
    if args is None: return
    fn(m, *args)

def snapshot(e):
    ds = e.rbytes(e.ds, 0, 0x10000)
    heap = {sg: e.rbytes(sg, 0, n) for sg, n in e.allocs}
    return ds, heap, e.heap_next

def machine_from(snap, gamedir, e):
    ds, heap, hn = snap
    m = bprt.Machine(gamedir, ds, e.ds, heap, hn)
    m.segs.update({k: bytearray(v) for k, v in e.code_segments().items()})
    m.codeseg = {n: e.segbase[n] for n in e.segbase}
    return m

def compare(e, m, dirA, dirB, label=''):
    problems = []
    dsA = e.rbytes(e.ds, 0, DS_COMPARE_END); dsB = bytes(m.segs[m.ds_seg][:DS_COMPARE_END])
    mask = ds_mask()
    def masked(i): return any(a <= i < b for a, b in mask)
    diffs = [i for i in range(DS_COMPARE_END) if dsA[i] != dsB[i] and not masked(i)]
    if diffs:
        # group
        groups = []; start = prev = diffs[0]
        for i in diffs[1:]:
            if i > prev + 8: groups.append((start, prev)); start = i
            prev = i
        groups.append((start, prev))
        problems.append(f'DS differs in {len(diffs)} bytes: ' + ', '.join(f'{a:04x}-{b:04x}' for a, b in groups[:30]))
    for sg, n in e.allocs:
        A = e.rbytes(sg, 0, n); B = bytes(m.segs.get(sg, b''))[:n]
        if A != B:
            d = [i for i in range(n) if i >= len(B) or A[i] != B[i]]
            problems.append(f'heap seg {sg:x} (size {n:#x}) differs at {len(d)} bytes, first offsets ' + ' '.join(f'{x:x}' for x in d[:20]))
    codes = set(e.code_segments())
    extra = [sg for sg in m.segs if sg != m.ds_seg and sg not in dict(e.allocs) and sg not in codes]
    if extra: problems.append(f'port allocated extra segs {extra}')
    # files
    for root, dirs, files in os.walk(dirA):
        for f in files:
            pa = os.path.join(root, f); rel = os.path.relpath(pa, dirA); pb = os.path.join(dirB, rel)
            if rel.upper().endswith('WORKING.DAT') or rel.upper().endswith('.EXE'): continue
            if not os.path.exists(pb): problems.append(f'file missing in port: {rel}'); continue
            if not filecmp.cmp(pa, pb, shallow=False):
                a = open(pa, 'rb').read(); b = open(pb, 'rb').read()
                k = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
                problems.append(f'file differs: {rel} (sizes {len(a)}/{len(b)}, first diff at byte {k}: {a[max(0,k-20):k+20]!r} vs {b[max(0,k-20):k+20]!r})')
    for root, dirs, files in os.walk(dirB):
        for f in files:
            pb = os.path.join(root, f); rel = os.path.relpath(pb, dirB)
            if not os.path.exists(os.path.join(dirA, rel)): problems.append(f'file only in port: {rel}')
    return problems

def find_step(name):
    for i, st in enumerate(STEPS):
        if st[0] == name: return i
    raise SystemExit(f'unknown step {name}; steps: ' + ' '.join(s[0] for s in STEPS))

def run(stepname, state=BASE, keep=False, verbose=True):
    idx = find_step(stepname)
    tmp = tempfile.mkdtemp(prefix='pdt_')
    dirA = os.path.join(tmp, 'A'); dirB = os.path.join(tmp, 'B')
    shutil.copytree(state, dirA)
    e = Emu(dirA)
    for st in STEPS[:idx]: emu_step(e, st)
    snap = snapshot(e)
    for f in list(e.files.values()):
        try: f.flush()
        except Exception: pass
    shutil.copytree(dirA, dirB)
    m = machine_from(snap, dirB, e)
    emu_step(e, STEPS[idx])
    for f in list(e.files.values()):
        try: f.flush()
        except Exception: pass
    err = None
    try:
        port_step(m, STEPS[idx])
    except Exception:
        err = traceback.format_exc()
    for fv in m.files.values(): fv.close()
    probs = compare(e, m, dirA, dirB)
    if verbose:
        print(f'== {stepname}: ' + ('OK, identical' if not probs and not err else f'{len(probs)} problem(s)'))
        if err: print(err)
        for p in probs: print('  ' + p)
    if not keep: shutil.rmtree(tmp, ignore_errors=True)
    else: print('kept', tmp)
    return not probs and not err

def full(state=BASE):
    tmp = tempfile.mkdtemp(prefix='pdtf_')
    dirA = os.path.join(tmp, 'A'); dirB = os.path.join(tmp, 'B')
    shutil.copytree(state, dirA); shutil.copytree(state, dirB)
    e = Emu(dirA)
    snap = snapshot(e); m = machine_from(snap, dirB, e)
    for st in STEPS:
        emu_step(e, st); port_step(m, st)
    for fv in m.files.values(): fv.close()
    probs = compare(e, m, dirA, dirB)
    print('FULL PERIOD: ' + ('identical' if not probs else f'{len(probs)} problems'))
    for p in probs: print('  ' + p)
    shutil.rmtree(tmp, ignore_errors=True)
    return not probs

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('step', nargs='?')
    ap.add_argument('--state', default=BASE)
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--full', action='store_true')
    a = ap.parse_args()
    if a.full: sys.exit(0 if full(a.state) else 1)
    sys.exit(0 if run(a.step, a.state, a.keep) else 1)
