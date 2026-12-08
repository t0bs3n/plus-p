"""Differential tests for the Modellrechnung port (sp2ref/modell.py) against SP2.EXE in the emulator.

usage:
  python3 -I sp2modtest.py full [--cfg NAME|all] [--keep]      whole Modellrechnung (window setup + near_51eb
                                                               per alternative) original vs port
  python3 -I sp2modtest.py proc P8_0eba [--hit N] [--cfg NAME] one procedure: run the original sequence until
                                                               the N-th entry, snapshot, finish the call in the
                                                               original, run the port on the snapshot, compare
Comparison: DS (minus System internals, open file-variable records and the stack), heap blocks
(alternative records live in DS; the 739-byte fin result buffers are heap blocks), every file.

A configuration describes what the player entered in the dialog B_MOD_EIN (factors in percent,
optional own sales forecast) and which alternatives are computed (one, or two to compare).
"""
import sys, os, shutil, struct, tempfile, argparse, traceback, re, filecmp
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 're'))
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import *
import le1emu, sp2emu, bprt
from r48 import R, to_bytes, from_bytes

S = os.path.abspath(os.path.join(HERE, '..'))
LIFTED = os.path.join(HERE, 're', 'sp2p')
# GDI imports used by the progress bar of the result window (near_4f8b): stubs with the right arg sizes
le1emu.IMPORTS.update({('GDI', 66): ('CreateSolidBrush', 4, 1), ('GDI', 45): ('SelectObject', 4, 1),
                       ('GDI', 27): ('Rectangle', 10, 1), ('GDI', 69): ('DeleteObject', 2, 1),
                       ('GDI', 33): ('TextOut', 12, 1), ('GDI', 61): ('CreatePen', 8, 1)})

TEXT_FILEVARS = [0x32f7, 0x33fa]
TYPED_FILEVARS = [0x4a66, 0x4987, 0x48a8, 0x41f6, 0x3272, 0x4c24, 0x4286, 0x3aa6]
SYSVAR = 0x317e
DS_END = 0xa1d2                      # end of SP2's globals (autodata minalloc); the stack lies above

def ds_mask():
    m = [(SYSVAR, SYSVAR + 0x24), (SYSVAR + 0x28, SYSVAR + 0x4e)]
    m += [(a, a + 256) for a in TEXT_FILEVARS] + [(a, a + 128) for a in TYPED_FILEVARS]
    return m

# ------------------------------------------------------------------ configurations
def C(u=1, alts=(1,), price=(100,) * 4, demand=(100,) * 4, growth=(100,) * 3, wpz=None, fa=None,
      forecast=None, state='base', ben_t=False, sets=(), gsets=(), pmut=None, nosales=False, ben_recs=None):
    """sets: extra decisions written into alternative records before the run, (alt, record offset, kind, value)
    with kind 'b' byte, 'w' int, 'l' longint, 'r' Real (record offsets as in LE1's company record)"""
    return dict(u=u, alts=tuple(alts), price=price, demand=demand, growth=growth, wpz=wpz, fa=fa,
                forecast=forecast, state=state, ben_t=ben_t, sets=tuple(sets), gsets=tuple(gsets), pmut=pmut,
                nosales=nosales, ben_recs=ben_recs)
def PRICES(alt, prices):
    return [(alt, 0xa02 + p * 6, 'r', v) for p, v in enumerate(prices, 1)]
def ORD(alt, qs, mafo=None, prices=None):
    out = [(alt, 0x5d8 + k * 26, 'l', q) for k, q in enumerate(qs, 1)]
    if prices: out += [(alt, 0x5ec + k * 26, 'r', pr) for k, pr in enumerate(prices, 1)]
    if mafo is not None: out.append((alt, 0x89c, 'b', mafo))
    return out
CONFIGS = {
    'default':  C(),
    'alt2':     C(alts=(2,)),
    'cmp12':    C(alts=(1, 2)),
    'factors':  C(alts=(1,), price=(150, 50, 120, 80), demand=(50, 150, 70, 130), growth=(130, 60, 150), wpz=9, fa=3),
    'cmp34':    C(alts=(3, 4), price=(60, 140, 100, 90), demand=(150, 50, 100, 110), growth=(50, 150, 75), wpz=0, fa=100),
    'forecast': C(alts=(1,), forecast=(30000, 9000, 150000)),
    'fc_zero':  C(alts=(2, 1), forecast=(0, 0, 0), wpz=100, fa=0),
    'u2':       C(u=2, alts=(1,)),
    'u2cmp':    C(u=2, alts=(4, 2), price=(50, 50, 50, 50), demand=(150, 150, 150, 150), growth=(150, 150, 150)),
    'u2fc':     C(u=2, alts=(3,), forecast=(80000, 1, 20000), growth=(70, 80, 90)),
    'ben':      C(alts=(1, 2), ben_t=True),
    'r1':       C(state='r1/game', alts=(1, 2)),
    'short':    C(alts=(1, 2), demand=(150, 150, 150, 150), sets=ORD(1, (60000, 40000, 30000, 25000)) + ORD(2, (90000, 5000, 70000, 1), prices=(20, 3, 15, 0))),
    'shortmf':  C(alts=(1, 2), price=(130, 70, 100, 150), sets=ORD(1, (60000, 40000, 30000, 25000), mafo=1) + ORD(2, (90000, 5000, 70000, 30000), mafo=1, prices=(20, 3, 15, 0))),
    'machines': C(alts=(1, 3), sets=[(1, 0x6a9 + 1, 'b', 3), (1, 0x6a9 + 4, 'b', 19), (3, 0x6a9 + 2, 'b', 30),
                                    (1, 1 * 380 + 1 * 19 - 0x17b, 'b', 1), (1, 4 * 380 + 2 * 19 - 0x17b, 'b', 1),
                                    (3, 2 * 380 + 1 * 19 - 0x17b, 'b', 1), (3, 3 * 380 + 3 * 19 - 0x17b, 'b', 1)]),
    'pmut1':    C(alts=(1, 2), pmut=1, ben_recs=[[(2, 0, 0), (1, 7, 1), (3, 3, 2)], [(1, 10, 2), (5, 1, 0), (2, 2, 3)], [], []]),
    'pmut2':    C(u=2, alts=(3, 2), pmut=2, ben_recs=[[], [(4, 4, 1)], [(1, 5, 0), (2, 9, 1)], []], growth=(150, 150, 150)),
    'pmut3':    C(state='r1/game', alts=(4, 1), pmut=3, price=(70, 130, 90, 110)),
    'nosales':  C(alts=(1, 3), nosales=True, growth=(150, 150, 150), sets=PRICES(3, (55, 80, 100))),
    'nosalesfc': C(alts=(2,), nosales=True, forecast=(100000, 50000, 20000)),
    'pricelow': C(alts=(1, 2), sets=PRICES(1, (5, 8, 12)) + PRICES(2, (150, 220, 300))),
    'pricezero': C(alts=(1, 2), sets=PRICES(1, (0, 90, 0)) + PRICES(2, (199.99, 0, 349))),
    'klein':    C(alts=(1, 2), gsets=[(0x93f5, 'b', 107)], sets=PRICES(2, (30, 100, 200))),
    'mittel':   C(alts=(1, 4), gsets=[(0x93f5, 'b', 109)], sets=PRICES(4, (120, 260, 20))),
    'imbal':    C(alts=(1, 2), gsets=[(0x8536 + 0xbd9, 'r', 123456.75)], sets=ORD(2, (60000, 40000, 30000, 25000), mafo=1)),
    'gross':    C(alts=(3,), gsets=[(0x93f5, 'b', 103)], sets=PRICES(3, (100, 40, 340))),
    'u2short':  C(u=2, alts=(3, 4), demand=(120, 50, 150, 100), sets=ORD(3, (100000, 60000, 0, 40000), mafo=1, prices=(5, 50, 12, 20)) + ORD(4, (45000, 32000, 26000, 21000), mafo=2)),
    'r1u2':     C(state='r1/game', u=2, alts=(3,), price=(130, 70, 100, 100), growth=(120, 100, 80)),
    'rm1':      C(state='rm1', alts=(1,)),
    'rm2':      C(state='rm2', u=2, alts=(2, 1), forecast=(1000, 2000, 3000)),
}

def state_dir(name):
    return os.path.join(S, 'run', name)

def find_arbdat(gdir):
    for x in os.listdir(gdir):
        if x.lower() == 'arbdat': return os.path.join(gdir, x)
    raise SystemExit('no ARBDAT in ' + gdir)

def prepare(cfg, tmp):
    """copy the game state; create the per-alternative personnel working copies that LE1 writes at the
    end of a period (persdat\\TMP\\MU<u>.T1..4, TMP\\BESCH\\BES_U<u>.T1..4 / BEN_U<u>.T1..4)"""
    g = os.path.join(tmp, 'g'); shutil.copytree(state_dir(cfg['state']), g, symlinks=True)
    ad = find_arbdat(g)
    pdir = [os.path.join(ad, x) for x in os.listdir(ad) if x.lower() == 'persdat'][0]
    names = {x.lower(): x for x in os.listdir(pdir)}
    tdir = os.path.join(pdir, [x for x in os.listdir(pdir) if x.lower() == 'tmp'][0])
    bdir = os.path.join(tdir, [x for x in os.listdir(tdir) if x.lower() == 'besch'][0])
    per = max(int(m.group(1)) for x in names for m in [re.match(r'mu1_p(\d+)\.dat$', x)] if m)
    for uu in (1, 2):
        for k in (1, 2, 3, 4):
            src = os.path.join(pdir, names[f'mu{uu}_p{per}.dat'])
            if not os.path.exists(os.path.join(tdir, f'MU{uu}.T{k}')): shutil.copy(src, os.path.join(tdir, f'MU{uu}.T{k}'))
            for b in ('BES', 'BEN'):
                if f'{b.lower()}_u{uu}.dat' in names and not os.path.exists(os.path.join(bdir, f'{b}_U{uu}.T{k}')):
                    shutil.copy(os.path.join(pdir, names[f'{b.lower()}_u{uu}.dat']), os.path.join(bdir, f'{b}_U{uu}.T{k}'))
            if cfg['ben_recs'] is not None and uu == cfg['u']:
                with open(os.path.join(pdir, f'BEN_U{uu}.T{k}'), 'wb') as fb:
                    for cnt, q, ch in cfg['ben_recs'][k - 1]:
                        r = bytearray(95); struct.pack_into('<h', r, 0, cnt); r[0x14] = q; r[0x52] = ch
                        fb.write(bytes(r))
            if cfg['ben_t'] and f'ben_u{uu}.dat' in names:
                # the Modellrechnung looks for recruiting requests in persdat\BEN_U<u>.T<alt> (sic, not in TMP\BESCH)
                shutil.copy(os.path.join(pdir, names[f'ben_u{uu}.dat']), os.path.join(pdir, f'BEN_U{uu}.T{k}'))
    if cfg['pmut'] is not None or cfg['nosales']:
        import random
        u = cfg['u']
        files = [os.path.join(pdir, names[f'mu{u}_p{per}.dat'])] + [os.path.join(tdir, f'MU{u}.T{k}') for k in (1, 2, 3, 4)]
        for i, fn in enumerate(files):
            d = bytearray(open(fn, 'rb').read())
            rnd = random.Random((cfg['pmut'] or 0) * 10 + i)
            for j in range(len(d) // 95):
                r = memoryview(d)[j * 95:(j + 1) * 95]
                if cfg['nosales'] and r[0x1b] == 6: r[0x1b] = 7
                if cfg['pmut'] is None: continue
                x = rnd.random()
                if x < 0.08: r[0x33] = 1; struct.pack_into('<h', r, 0x34, per + 1 if rnd.random() < 0.8 else per + 2)
                elif x < 0.14: r[0x36] = 1; struct.pack_into('<h', r, 0x34, per + 1 if rnd.random() < 0.7 else 2500)
                elif x < 0.18: r[0x39] = 1; struct.pack_into('<h', r, 0x34, per + 1)
                elif x < 0.24: r[0x3a] = 1; struct.pack_into('<h', r, 0x3b, rnd.choice([10, 40, 100, 300]))
                elif x < 0.28: r[0x3d] = 1
                elif x < 0.32: r[0x37] = 1
                elif x < 0.38: r[0x38] = 1
                if rnd.random() < 0.3: struct.pack_into('<h', r, 0x2a, rnd.choice([0, 20, 50, 120]))
                if rnd.random() < 0.15: r[0x2c:0x32] = to_bytes(R(float(rnd.choice([0, 1500, 23456.5]))))
                if rnd.random() < 0.1: r[0x1b] = rnd.choice([0, 1, 2, 3, 4, 5, 6, 7, 8])
                if rnd.random() < 0.05: r[0x14] = rnd.randrange(0, 11)
            open(fn, 'wb').write(bytes(d))
    return g

def put_real(e, a, v): e.wbytes(e.ds, a, to_bytes(R(float(v))))

def dialog(e, cfg):
    """what the dialog B_MOD_EIN (P2_3597) and the result window constructor (P4_58e5) store, done in
    the emulator on the original memory: factors into alternative 1 (G_523a = G_457b+3263), dialog result
    G_6723 (number of alternatives) / G_6729, G_672f (alternatives) / G_6735 (2 = own sales forecast)"""
    A1 = 0x457b + 3263
    cur = lambda off: from_bytes(e.rbytes(e.ds, A1 + off, 6))
    for k in range(1, 5):
        put_real(e, A1 + 0x824 + k * 6, cfg['price'][k - 1])
        put_real(e, A1 + 0x83c + k * 6, cfg['demand'][k - 1])
    for p in range(1, 4):
        put_real(e, A1 + 0xa20 + p * 6, cfg['forecast'][p - 1] if cfg['forecast'] else cfg['growth'][p - 1])
    # Wertpapierverzinsung / Forderungsausfall: the dialog shows Trunc(field) and stores the integer back
    put_real(e, A1 + 0x860, cfg['wpz'] if cfg['wpz'] is not None else bprt.Trunc(cur(0x860)))
    put_real(e, A1 + 0x85a, cfg['fa'] if cfg['fa'] is not None else bprt.Trunc(cur(0x85a)))
    for a, off, kind, v in cfg['sets']:
        base = 0x457b + a * 3263 + off
        if kind == 'b': e.wbytes(e.ds, base, bytes([v & 0xff]))
        elif kind == 'w': e.wbytes(e.ds, base, struct.pack('<h', v))
        elif kind == 'l': e.wbytes(e.ds, base, struct.pack('<i', v))
        else: put_real(e, base, v)
    for a, kind, v in cfg['gsets']:
        if kind == 'b': e.wbytes(e.ds, a, bytes([v & 0xff]))
        elif kind == 'w': e.wbytes(e.ds, a, struct.pack('<h', v))
        elif kind == 'l': e.wbytes(e.ds, a, struct.pack('<i', v))
        else: put_real(e, a, v)
    alts = cfg['alts']
    put_real(e, 0x6723, len(alts)); put_real(e, 0x6729, alts[0]); put_real(e, 0x672f, alts[-1])
    if alts[0] == alts[-1]: put_real(e, 0x6723, 1)
    put_real(e, 0x6735, 2 if cfg['forecast'] else 1)

def emu_window_setup(e):
    """P4_58e5 (constructor of the result window), computational part, executed on the emulator memory
    exactly as the original does: own forecast -> LG_31ef, growth factors := 100; near_56eb; P11_3eba."""
    G = e.ds
    nalt = bprt.Trunc(from_bytes(e.rbytes(G, 0x6723, 6)))
    alts = [bprt.Trunc(from_bytes(e.rbytes(G, 0x6723 + k * 6, 6))) for k in (1, 2)]
    own = from_bytes(e.rbytes(G, 0x6735, 6)) == R(2.0)
    e.wbytes(G, 0x31f2, bytes([1 if own else 0]))
    if own:
        for p in (1, 2, 3):
            v = bprt.Trunc(from_bytes(e.rbytes(G, 0x5c5a + p * 6, 6)))
            e.wbytes(G, 0x31ef + p * 4, struct.pack('<i', v))
            e.wbytes(G, 0x5c5a + p * 6, struct.pack('<HHH', 135, 0, 0x4800))
    e.call_near(4, 0x56eb, [])
    e.call(11, 0x3eba, [0, e.r16(G, 0x9cb3)])
    return nalt, alts

def emu_object(e):
    """fake window object + parent frame for near_51eb (it reads [link+6] -> object, object[0x49] =
    number of alternatives, only used for the progress bar)"""
    seg, off = e.alloc(0x60)
    e.wbytes(seg, off + 0x49, struct.pack('<hhh', 1, 1, 1))
    link = 0xFF00
    # the progress bar near_4f8b (GDI drawing only) is patched to an immediate 'ret 4'
    e.wbytes(e.segbase[4], 0x4f8b, b'\xc2\x04\x00')
    e.wbytes(e.ds, link + 6, struct.pack('<HH', off, seg))
    e.wbytes(e.ds, link + 0x0e, struct.pack('<H', 1))
    e.stack_top = 0xFE00
    e.link = link
    return link

def emu_run(e, nalt, alts):
    """P4_54b4 (SetupWindow) computational part: zwisch.mmm backup, fin buffers, near_51eb per alternative"""
    G = e.ds
    link = e.link
    sel = [alts[0]] + ([alts[1]] if nalt == 2 else [])
    for a in sel:
        seg, off = e.alloc(739); e.allocs.append((seg, 739))
        e.w16(G, 0x4272 + a * 4, off); e.w16(G, 0x4274 + a * 4, seg)
    u = e.r16(G, 0x9cb3)
    name = e.rbytes(G, 0x9ccf + 1, e.r8(G, 0x9ccf)).decode('cp437') + f'{u}zwisch.mmm'
    with open(e.hostpath(name), 'wb') as f:
        for a in sel: f.write(e.rbytes(G, 0x457b + a * 3263, 0xcbf))
    for slot, a in enumerate(sel, 1):
        e.call_near(4, 0x51eb, [slot, a, link])

def snapshot(e, dirA, dirB):
    for f in e.files.values():
        try: f.flush()
        except Exception: pass
    if os.path.exists(dirB): shutil.rmtree(dirB)
    shutil.copytree(dirA, dirB, symlinks=True)
    heap = {sg: e.rbytes(sg, 0, n) for sg, n in e.allocs}
    m = bprt.Machine(dirB, e.rbytes(e.ds, 0, 0x10000), e.ds, heap, e.heap_next)
    m.segs.update({k: bytearray(v) for k, v in e.code_segments().items()})
    m.codeseg = {n: e.segbase[n] for n in e.segbase}
    return m

def compare(e, m, dirA, dirB, stack_hi, extra_mask=()):
    probs = []
    dsA = e.rbytes(e.ds, 0, 0x10000); dsB = bytes(m.segs[m.ds_seg])
    mask = ds_mask() + [(DS_END, stack_hi)] + list(extra_mask)
    diffs = [i for i in range(0x10000) if dsA[i] != dsB[i] and not any(a <= i < b for a, b in mask)]
    if diffs:
        groups = []; st = pv = diffs[0]
        for i in diffs[1:]:
            if i > pv + 8: groups.append((st, pv)); st = i
            pv = i
        groups.append((st, pv))
        probs.append(f'DS differs in {len(diffs)} bytes: ' + ', '.join(f'{a:04x}-{b:04x}' + alt_note(a) for a, b in groups[:30]))
    for sg, n in e.allocs:
        A = e.rbytes(sg, 0, n); B = bytes(m.segs.get(sg, b''))[:n]
        if A != B:
            d = [i for i in range(n) if i >= len(B) or A[i] != B[i]]
            probs.append(f'heap seg {sg:x} differs at {len(d)} bytes, offsets ' + ' '.join(f'{x:x}' for x in d[:24]))
    probs += compare_files(dirA, dirB)
    return probs

def alt_note(a):
    k = (a - 0x457b) // 3263
    if 0 <= k <= 5 and a >= 0x457b: return f'(alt{k}+{(a - 0x457b) % 3263:x})'
    return ''

def compare_files(dirA, dirB):
    out = []
    for root, dirs, files in os.walk(dirA):
        for f in files:
            pa = os.path.join(root, f); rel = os.path.relpath(pa, dirA); pb = os.path.join(dirB, rel)
            if not os.path.exists(pb): out.append(f'file missing in port: {rel}'); continue
            if not filecmp.cmp(pa, pb, shallow=False):
                a = open(pa, 'rb').read(); b = open(pb, 'rb').read()
                k = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
                out.append(f'file differs: {rel} (sizes {len(a)}/{len(b)}, first diff at {k}: {a[max(0,k-40):k+30]!r} vs {b[max(0,k-40):k+30]!r})')
    for root, dirs, files in os.walk(dirB):
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), dirB)
            if not os.path.exists(os.path.join(dirA, rel)): out.append(f'file only in port: {rel}')
    return out

def flush_text(e):
    for a in TEXT_FILEVARS:
        h = e.r16(e.ds, a); mode = e.r16(e.ds, a + 2)
        if mode != 0xd7b2 or h not in e.files: continue
        bufpos = e.r16(e.ds, a + 8)
        if not bufpos: continue
        bseg, boff = e.far(e.ds, a + 12)
        hf = e.files[h]; hf.flush()
        with open(hf.name, 'ab') as fx: fx.write(e.rbytes(bseg, boff, bufpos))

def boot(cfg, tmp):
    g = prepare(cfg, tmp)
    e = sp2emu.sp2(g, cfg['u'])
    e.call(11, 0x3e42, [])          # program start: GetMem for the greenname record buffer G_3b26
    dialog(e, cfg)
    emu_object(e)
    return g, e

# ------------------------------------------------------------------ full run
def full(cfgname, keep=False):
    cfg = CONFIGS[cfgname]
    tmp = tempfile.mkdtemp(prefix='mod_')
    g, e = boot(cfg, tmp)
    dirB = os.path.join(tmp, 'B')
    m = snapshot(e, g, dirB)
    # original
    nalt, alts = emu_window_setup(e)
    emu_run(e, nalt, alts)
    for f in e.files.values():
        try: f.flush()
        except Exception: pass
    # port
    from sp2ref import modell as MOD
    err = None
    try:
        MOD.modellrechnung(m)
    except Exception:
        err = traceback.format_exc()
    for fv in m.files.values(): fv.close()
    probs = compare(e, m, g, dirB, 0x10000)
    ok = not probs and not err
    print(f'== full {cfgname}: ' + ('OK, identical' if ok else f'{len(probs)} problem(s)'))
    if err: print(err)
    for p in probs: print('  ' + p)
    if keep or not ok: print('  kept', tmp)
    else: shutil.rmtree(tmp, ignore_errors=True)
    return ok

# ------------------------------------------------------------------ per procedure
def ret_info(seg, off):
    txt = open(os.path.join(LIFTED, f'seg{seg:02d}.pas.txt'), errors='replace').read()
    for cand in (off, off - 1):
        mm = re.search(rf'^PROC P{seg}_{cand:04x}  \(ret (.*?), ends', txt, re.M)
        if mm:
            r = mm.group(1)
            if r.startswith("('near'"): return 'near', int(r.split(',')[1].strip(' )'))
            return 'far', int(r) if r != 'None' else 0
    raise SystemExit(f'P{seg}_{off:04x} not found')

def proc(name, hit=1, cfgname='default', keep=False):
    mm = re.match(r'P(\d+)_([0-9a-f]{4})$', name)
    seg, off = int(mm.group(1)), int(mm.group(2), 16)
    kind, nbytes = ret_info(seg, off)
    cfg = CONFIGS[cfgname]
    tmp = tempfile.mkdtemp(prefix='modp_')
    g, e = boot(cfg, tmp)
    mu = e.mu
    entry = e.segbase[seg] * 16 + off
    cnt = {'n': 0}
    def on_entry(uc, addr, size, ud):
        cnt['n'] += 1
        if cnt['n'] == hit: uc.emu_stop()
    h = mu.hook_add(UC_HOOK_CODE, on_entry, begin=entry, end=entry)
    mu.ctl_flush_tb()
    paused = False
    try:
        nalt, alts = emu_window_setup(e)
        emu_run(e, nalt, alts)
    except RuntimeError as ex:
        if cnt['n'] >= hit and 'stopped at' in str(ex): paused = True
        else: raise
    mu.hook_del(h)
    if not paused:
        print(f'{name}: entry not reached (hit {hit}, reached {cnt["n"]} times)'); return None
    ss = mu.reg_read(UC_X86_REG_SS); sp = mu.reg_read(UC_X86_REG_SP); cs = mu.reg_read(UC_X86_REG_CS)
    if kind == 'far': rip, rcs = e.r16(ss, sp), e.r16(ss, sp + 2); argbase = sp + 4
    else: rip, rcs = e.r16(ss, sp), cs; argbase = sp + 2
    args = list(reversed([e.r16(ss, argbase + 2 * k) for k in range(nbytes // 2)]))
    flush_text(e)
    dirB = os.path.join(tmp, 'B')
    # text files open for output: their pending buffer was flushed to the host file above; reset bufpos
    for a in TEXT_FILEVARS:
        if e.r16(e.ds, a + 2) == 0xd7b2: e.w16(e.ds, a + 8, 0)
    m = snapshot(e, g, dirB)
    m.sp = sp
    adopt_files(e, m, g, dirB)
    ret_lin = rcs * 16 + rip
    done = {'ok': False}
    def on_ret(uc, addr, size, ud):
        if uc.reg_read(UC_X86_REG_SP) == argbase + nbytes: done['ok'] = True; uc.emu_stop()
    h2 = mu.hook_add(UC_HOOK_CODE, on_ret, begin=ret_lin, end=ret_lin)
    mu.ctl_flush_tb()
    try: mu.emu_start(cs * 16 + mu.reg_read(UC_X86_REG_IP), 0)
    except Exception as ex: print('resume error', ex)
    mu.hook_del(h2)
    if not done['ok']: print('original did not return'); return None
    ax, bx, dx = (mu.reg_read(r) for r in (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_DX))
    flush_text(e)
    for f in e.files.values():
        try: f.flush()
        except Exception: pass
    from sp2ref import modell as MOD
    fn = getattr(MOD, name, None) or getattr(MOD, f'P{seg}_{off - 1:04x}', None)
    err = None
    if fn is None: err = f'port has no function {name}'
    else:
        try: fn(m, *args)
        except Exception: err = traceback.format_exc()
    for fv in m.files.values(): fv.close()
    probs = compare(e, m, g, dirB, argbase + nbytes)
    ok = not probs and not err
    print(f'== {name} (hit {hit}, cfg {cfgname}, args {args}): ' + ('OK, identical' if ok else f'{len(probs)} problem(s)'))
    if err: print(err)
    for p in probs: print('  ' + p)
    if keep or not ok: print('  kept', tmp)
    else: shutil.rmtree(tmp, ignore_errors=True)
    return ok

def adopt_files(e, m, dirA, dirB):
    G = e.ds
    for a, is_text in [(a, True) for a in TEXT_FILEVARS] + [(a, False) for a in TYPED_FILEVARS]:
        h = e.r16(G, a); mode = e.r16(G, a + 2)
        if mode not in (0xd7b1, 0xd7b2, 0xd7b3) or h not in e.files: continue
        hf = e.files[h]
        try: hf.flush()
        except Exception: pass
        rel = os.path.relpath(hf.name, dirA); pb = os.path.join(dirB, rel)
        fv = m.fv(a)
        fv.name = e.rbytes(G, a + 0x30, 80).split(b'\0')[0]
        if is_text:
            fv.text = True
            if mode == 0xd7b2:
                fv.fh = open(pb, 'r+b'); fv.fh.seek(0, 2); fv.mode = 'w'
            else:
                bufpos = e.r16(G, a + 8); bufend = e.r16(G, a + 10)
                fv.fh = open(pb, 'rb'); fv.fh.seek(hf.tell() - (bufend - bufpos)); fv.mode = 'r'
        else:
            fv.text = False; fv.recsize = e.r16(G, a + 4)
            fv.fh = open(pb, 'r+b'); fv.fh.seek(hf.tell())

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['full', 'proc'])
    ap.add_argument('name', nargs='?')
    ap.add_argument('--hit', type=int, default=1)
    ap.add_argument('--cfg', default='default')
    ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()
    if a.mode == 'full':
        names = list(CONFIGS) if a.cfg == 'all' else a.cfg.split(',')
        res = [full(n, a.keep) for n in names]
        print(f'{sum(1 for r in res if r)}/{len(res)} configurations identical')
        sys.exit(0 if all(res) else 1)
    else:
        names = list(CONFIGS) if a.cfg == 'all' else a.cfg.split(',')
        res = [proc(a.name, a.hit, n, a.keep) for n in names]
        sys.exit(0 if all(res) else 1)
