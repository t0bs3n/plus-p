"""Differential test of sp2ref/neuesspiel.py against the original LE1.EXE 'Neues Spiel' in the emulator.

usage: python3 -I sp2ref/test_neuesspiel.py [--n N] [--size 0|1|2] [--am 0|1|2] [--konj 0|1|2] [--all]
       [--prior base]   (start LE1 on the archived test game instead of an empty directory)
       [--keep DIR]     (keep the fresh state created by the original in DIR, for difftest --full)

Both sides use DOS 8.3 file name semantics (in DOS 'greenname' and 'greennam' are the same file;
the plain emulator and bprt treat them as two files, so P15_47a1 would not find the file).
The original sequence is the body of P2_2e55 after the dialog (see neuesspiel.neues_spiel)."""
import sys, os, shutil, tempfile, argparse, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); PORT = os.path.dirname(HERE)
sys.path.insert(0, PORT)
from le1emu import Emu as _Emu
import bprt
from difftest import snapshot, compare
S = os.path.dirname(PORT)
W = 0

def dos83(name):
    out = []
    for p in name.replace('\\', '/').split('/'):
        if p in ('', '.', '..') or ':' in p: out.append(p); continue
        b, dot, x = p.partition('.')
        out.append(b[:8] + (('.' + x[:3]) if dot else ''))
    return '/'.join(out)

class Emu(_Emu):
    def hostpath(s, name): return _Emu.hostpath(s, dos83(name))

class Machine(bprt.Machine):
    def hostpath(s, name):
        if isinstance(name, bytes): name = name.decode('cp437')
        return bprt.Machine.hostpath(s, dos83(name))

def make_fresh(dst, src=os.path.join(S, 'run', 'base')):
    """an empty game: programs and config of the test installation, the directory tree and the
    persdat\\mustdat templates; nothing else (no haupt.dta, no arbdat files)"""
    os.makedirs(dst)
    for f in os.listdir(src):
        p = os.path.join(src, f)
        if os.path.isfile(p): shutil.copy(p, dst)
    for d in ('HAUPT', 'ANALYSE', 'ARBDAT/B', 'ARBDAT/FIN', 'ARBDAT/KONTROLL', 'ARBDAT/MAIL',
              'ARBDAT/PERSDAT/SORT', 'ARBDAT/PERSDAT/TMP/BESCH'):
        os.makedirs(os.path.join(dst, d), exist_ok=True)
    shutil.copytree(os.path.join(src, 'ARBDAT/PERSDAT/MUSTDAT'), os.path.join(dst, 'ARBDAT/PERSDAT/MUSTDAT'))
    return dst

def setstr(e, a, s, maxlen):
    s = s[:maxlen]; e.wbytes(e.ds, a, bytes([len(s)]) + s)

def orig_neues_spiel(e, n, leader, size, am, konj):
    ds = e.ds
    e.mu.mem_write(ds * 16 + 0xa551, bytes([n]))
    setstr(e, 0xa554, leader, 18)
    setstr(e, 0xa56b, b'arbdat\\', 255)
    e.mu.mem_write(ds * 16 + 0xa568, b'\x01')
    e.call(18, 0x1f27, [])
    e.w16(ds, 0xa552, 0)
    e.call(18, 0x2b86, [ds, 0xa56b])
    e.call_near(2, 0x2bb8, [n, 0, ds, 0xa56b])
    e.w16(ds, 0xa552, 0)
    e.call(18, 0x1f27, [])
    e.call(20, 0x15a9, [W])
    e.call(21, 0x3551, [])
    e.mu.mem_write(ds * 16 + 0x9c91, bytes([{0: 107, 1: 109, 2: 103}[size]]))
    e.call(21, {0: 0x3532, 1: 0x3513, 2: 0x34f4}[size], [])
    e.call(20, 0x0fab, [W])
    e.call(20, 0x0d06, [W])
    e.call(21, 0x20fb, [])
    e.call(11, 0x04fb, [am + 1, konj + 1])
    e.call(15, 0x0024, [])
    e.call(15, 0x47a1, [])
    e.call(20, 0x069f, [W])
    e.call(20, 0x0762, [W])
    e.call(20, 0x093f, [W])
    e.call(2, 0x3643, [])
    e.call(9, 0x19dc, [W])
    e.call(5, 0x37ba, [])
    e.call(2, 0x3396, [n])
    for k in range(1, 21): e.w16(ds, 0xa81a + k * 2, 0)
    for k in range(1, 21): e.w16(ds, 0xa842 + k * 2, 1)
    e.call(18, 0x2b86, [ds, 0xa56b])
    e.call(2, 0x3d9d, [])
    e.mu.mem_write(ds * 16 + 0xab00, b'\0')
    e.call(18, 0x2d62, [W, ds, 0xa56b, n, ds, 0xab00])
    for f in list(e.files.values()):
        try: f.flush()
        except Exception: pass
    return e.r8(ds, 0xab00)

def startup(e):
    """LE1 program start as far as it matters here: greenname buffer, haupt.dta (or defaults),
    env.tmp if present (P1_03b9)"""
    e.call(15, 0x48d2, [])
    e.call(18, 0x2164, [W])
    import struct
    path = e.rbytes(e.ds, 0xa56c, e.r8(e.ds, 0xa56b)).decode('cp437')
    if os.path.exists(e.hostpath(path + 'env.tmp')) and os.path.getsize(e.hostpath(path + 'env.tmp')):
        e.call(20, 0x093f, [W])

IMG_FIELDS = None
def img_written_mask():
    """byte offsets of an img.dat record that P2_3169 initialises (turns out to be all 401 bytes)"""
    s = set()
    def z(o, n=6): s.update(range(o, o + n))
    for u in range(1, 5):
        for k in range(1, 4): z(u * 18 + k * 6 + 0x125)
        for k in range(1, 4): z(u * 18 + k * 6 + 0xdd)
        z(u * 6 + 0xd7); s.add(u - 1)
        for k in range(1, 4): z(u * 18 + k * 6 - 0x13); z(u * 18 + k * 6 + 0x35); z(u * 18 + k * 6 + 0x7d)
    s.add(4); z(0x18b); z(0x185)
    return s

def run(n=2, size=0, am=0, konj=0, leader=b'Planspielleiter', prior=None, keep=None, verbose=True):
    import importlib
    ns = importlib.import_module('sp2ref.neuesspiel')
    tmp = tempfile.mkdtemp(prefix='nst_')
    dirA = os.path.join(tmp, 'A'); dirB = os.path.join(tmp, 'B')
    if prior: shutil.copytree(prior, dirA)
    else: make_fresh(dirA)
    e = Emu(dirA)
    startup(e)
    snap = snapshot(e)
    shutil.copytree(dirA, dirB)
    ds, heap, hn = snap
    m = Machine(dirB, ds, e.ds, heap, hn)
    m.segs.update({k: bytearray(v) for k, v in e.code_segments().items()})
    m.codeseg = {k: e.segbase[k] for k in e.segbase}
    ra = orig_neues_spiel(e, n, leader, size, am, konj)
    err = None
    try:
        rb = ns.neues_spiel(m, n, leader, size, am, konj)
    except Exception:
        err = traceback.format_exc(); rb = None
    for fv in m.files.values(): fv.close()
    probs = compare(e, m, dirA, dirB)
    # img.dat: compare only the initialised bytes, report the garbage separately
    garbage = None
    pa = os.path.join(dirA, 'ARBDAT', 'img.dat'); pb = os.path.join(dirB, 'ARBDAT', 'img.dat')
    if os.path.exists(pa) and os.path.exists(pb):
        a = open(pa, 'rb').read(); b = open(pb, 'rb').read()
        mask = img_written_mask()
        bad = [i for i in range(max(len(a), len(b))) if (i % 401) in mask and (i >= len(a) or i >= len(b) or a[i] != b[i])]
        garbage = sum(1 for i in range(len(a)) if (i % 401) not in mask and a[i] != 0)
        probs = [p for p in probs if 'img.dat' not in p]
        if len(a) != len(b) or bad: probs.append(f'img.dat differs in initialised bytes: {bad[:10]}')
    if ra != rb: probs.append(f'result {ra} vs {rb}')
    ok = not probs and not err
    if verbose:
        print(f'== neues_spiel n={n} size={size} am={am} konj={konj} prior={"base" if prior else "empty"}: '
              + ('OK, identical' if ok else f'{len(probs)} problem(s)')
              + (f'  (img.dat: {garbage} non-zero uninitialised bytes in the original, not compared)' if garbage else ''))
        if err: print(err)
        for p in probs: print('  ' + p)
    if keep:
        if os.path.exists(keep): shutil.rmtree(keep)
        shutil.copytree(dirA, keep)
    shutil.rmtree(tmp, ignore_errors=True)
    return ok

def test_pass(pws=(b'ichsp', b'unteins', b'untzwei', b'', b'A1b2C3d4e5f6', b'x' * 20)):
    """pass.dta writer P18_0fe7 and reader P18_0e61: original vs port"""
    import importlib
    ns = importlib.import_module('sp2ref.neuesspiel')
    tmp = tempfile.mkdtemp(prefix='nsp_')
    dirA = os.path.join(tmp, 'A'); dirB = os.path.join(tmp, 'B')
    make_fresh(dirA)
    e = Emu(dirA); startup(e)
    setstr(e, 0xa56b, b'arbdat\\', 255)
    for k in range(21): e.mu.mem_write(e.ds * 16 + 0x4c42 + k * 21, b'\0')
    for k, pw in enumerate(pws): setstr(e, 0x4c42 + k * 21, pw, 20)
    snap = snapshot(e); shutil.copytree(dirA, dirB)
    ds, heap, hn = snap
    m = Machine(dirB, ds, e.ds, heap, hn)
    n = len(pws) - 1
    e.call_near(18, 0x0fe7, [n, e.ds, 0xa56b])
    ns.P18_0fe7(m, n, m.ds_seg, 0xa56b)
    for fv in m.files.values(): fv.close()
    a = open(os.path.join(dirA, 'ARBDAT', 'pass.dta'), 'rb').read()
    b = open(os.path.join(dirB, 'ARBDAT', 'pass.dta'), 'rb').read()
    ok = a == b and ns.pass_decode(a)[:len(pws)] == [p[:20] for p in pws]
    # reader: scramble the table, read back in both
    for k in range(21): e.mu.mem_write(e.ds * 16 + 0x4c42 + k * 21, b'\x07')
    for k in range(21): m.G.b[0x4c42 + k * 21] = 7
    e.call_near(18, 0x0e61, [e.ds, 0xa56b])
    ns.P18_0e61(m, m.ds_seg, 0xa56b)
    ta = e.rbytes(e.ds, 0x4c42, 21 * 21); tb = m.G.bytes_at(0x4c42, 21 * 21)
    ok = ok and ta == tb
    print('== pass.dta writer/reader:', 'OK, identical' if ok else f'DIFFERENT (file {a == b}, table {ta == tb})')
    shutil.rmtree(tmp, ignore_errors=True)
    return ok

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=2); ap.add_argument('--size', type=int, default=0)
    ap.add_argument('--am', type=int, default=0); ap.add_argument('--konj', type=int, default=0)
    ap.add_argument('--all', action='store_true'); ap.add_argument('--prior')
    ap.add_argument('--keep')
    a = ap.parse_args()
    prior = os.path.join(S, 'run', 'base') if a.prior == 'base' else a.prior
    if a.all:
        res = []
        for n, size, am, konj in [(2, 0, 0, 0), (2, 1, 1, 1), (2, 2, 2, 2), (1, 2, 0, 1), (5, 1, 2, 0), (20, 2, 1, 2)]:
            res.append(run(n, size, am, konj, prior=prior))
        res.append(run(3, 1, 0, 2, prior=os.path.join(S, 'run', 'base')))
        res.append(test_pass())
        print('ALL OK' if all(res) else f'{res.count(False)} case(s) failed')
        sys.exit(0 if all(res) else 1)
    sys.exit(0 if run(a.n, a.size, a.am, a.konj, prior=prior, keep=a.keep) else 1)
