"""Differential test of src/actions/staff.ts (staff actions of the personnel window) against SP2.EXE.

For several game states (the test game run/base and new games made with port/pynew.py + port/pyrun.py), with
the staff files mutated so that every branch is reached, a random sequence of actions is performed
  (a) in the ORIGINAL: SP2.EXE in the emulator (port/sp2emu.py), calling the procedures the dialogs call with the
      arguments they pass (window opening: P10_1cd6, ABF guard + P10_125c, P10_1de3, retirement flag of
      P10_1e58; card: pre-check P14_0803/0a31/09c7/0970/0900, P14_0ad7 data part, P14_12b2 toggle, P14_0663 OK,
      P14_15ce close; P10_28a7 % change; Kurzarbeit P11_075d, P11_0bc8, P11_087f; Einsatz P7_3e91, P13_2407,
      P12_34e2, P7_3def), and
  (b) through the TypeScript actions (node/staff.ts),
then all files of the two game directories are compared byte for byte (rule set 1997), and one period is computed
on both (port/pyrun.py on the original's result, node/period.ts on the TypeScript result) and compared again.
The read model (pre-check codes, stock table, Einsatz counts, production requirement, administration requirement,
short-time savings) is compared with the original procedures as well. A last group checks the 2026 corrections.

usage: python3 -I test/test_staff.py [NSCEN] [--no-period]    (NSCEN random scenarios per state and company, default 6)
Glue that is not original code: the slider of the training card (the object's delta is set directly, as P14_2c3d
does), the click logic of the short-time dialog (P11_0d3e; its checks P11_0bc8 and the flags/hours are original),
reading/writing the record buffer G_4a07 at the list position (Seek/ReadRec/WriteRec of P10_1fc8), saving the
staff minutes of the alternative record to u_<u>_temp.dat (SP2 saves the alternatives on logout).
Not compared: persdat/sort/mit_<u>.tmp, the scratch list file of the Einsatz window (UI only)."""
import sys, os, shutil, tempfile, struct, random, json, subprocess, filecmp, glob
HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.dirname(HERE); S = os.path.dirname(ENGINE); PORT = os.path.join(S, 'port')
sys.path.insert(0, PORT); sys.path.insert(0, os.path.join(S, 're'))
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import *
import le1emu, sp2emu
from r48 import R, to_bytes, from_bytes
from bprt import StrR, StrL

NSCEN = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 6
PERIOD = '--no-period' not in sys.argv
TMP = tempfile.mkdtemp(prefix='tstaff_', dir=os.path.join(S, 'stt') if os.path.isdir(os.path.join(S, 'stt')) else None)

le1emu.IMPORTS.update({
    ('GDI', 1): ('SetBkColor', 6, 0), ('GDI', 2): ('SetBkMode', 4, 0), ('GDI', 9): ('SetTextColor', 6, 0),
    ('GDI', 33): ('TextOut', 12, 1), ('GDI', 45): ('SelectObject', 4, 0), ('GDI', 56): ('CreateFont', 30, 1),
    ('GDI', 69): ('DeleteObject', 2, 1), ('GDI', 75): ('GetBkColor', 2, 0),
})
FAKE_VMT = 0xb000; FAKE_APP = 0xb080; STUB_OFF = 8
FRAME = 0xE000                       # fake frame (bp) inside the stack area of DS
EMP = 0x4a07; PERIOD_W = 0x9cb6; ALT_BASE = 0x457b; ALT_SIZE = 3263
MIN_LO, MIN_HI = 0x732, 0x7aa        # staff minutes U[0x70e + t*30 + g*6], t 1..4, g 1..5
PRECHECK = {0: 0x0803, 1: 0x0a31, 2: 0x09c7, 3: 0x0970, 4: 0x0900}
NODE = ['node']


# ------------------------------------------------------------------------------------------- emulator
def boot(gd, u, alt):
    e = sp2emu.sp2(gd, u)
    e.gd = gd; e.u = u; e.alt = alt
    e.w16(e.ds, 0x9fa6 + u * 2, alt)
    e.gdi = []
    def hook(mu, addr, size, ud):
        key = e.thunk_by_off.get(addr - e.thunkseg * 16)
        if key == ('GDI', 33):
            sp = mu.reg_read(UC_X86_REG_SP); ss = mu.reg_read(UC_X86_REG_SS)
            cnt, so, sg, y, x = (e.r16(ss, sp + k) for k in (4, 6, 8, 10, 12))
            e.gdi.append(('T', x, y, e.rbytes(sg, so, cnt)))
        elif key == ('GDI', 1):
            sp = mu.reg_read(UC_X86_REG_SP); ss = mu.reg_read(UC_X86_REG_SS)
            e.gdi.append(('C', e.r16(ss, sp + 4) | e.r16(ss, sp + 6) << 16))
        elif key is not None and le1emu.IMPORTS.get(key, (None,))[0] == 'GetDlgItemText' and e.dlgtext is not None:
            sp = mu.reg_read(UC_X86_REG_SP); ss = mu.reg_read(UC_X86_REG_SS)
            mx, off, sg = e.r16(ss, sp + 4), e.r16(ss, sp + 6), e.r16(ss, sp + 8)
            e.wbytes(sg, off, e.dlgtext[:mx - 1] + b'\0'); e.mu.reg_write(UC_X86_REG_AX, len(e.dlgtext))
    e.dlgtext = None
    e.mu.hook_add(UC_HOOK_CODE, hook, begin=e.thunkseg * 16, end=e.thunkseg * 16 + 0xfff)
    # stubs as in port/sp2ref/test_personal2.py: fake VMT / application object, message dialog and Done
    e.mu.mem_write(e.stubseg * 16 + STUB_OFF, b'\xca\x04\x00\xca\x08\x00')
    vmt = bytearray(0x60); struct.pack_into('<HH', vmt, 0, 0x40, 0x10000 - 0x40)
    struct.pack_into('<HH', vmt, 0x38, STUB_OFF, e.stubseg)
    e.wbytes(e.ds, FAKE_VMT, vmt)
    vmt2 = bytearray(vmt); struct.pack_into('<HH', vmt2, 0x38, STUB_OFF + 3, e.stubseg)
    e.wbytes(e.ds, FAKE_VMT + 0x60, vmt2)
    e.wbytes(e.ds, FAKE_APP, struct.pack('<H', FAKE_VMT + 0x60))
    e.wbytes(e.ds, 0x2c3e, struct.pack('<HH', FAKE_APP, e.ds))
    e.mu.mem_write(e.segbase[10] * 16 + 0x3b7a, b'\xca\x10\x00')     # P10_3b7a message dialog -> retf 16
    e.mu.mem_write(e.segbase[21] * 16 + 0x007a, b'\xca\x06\x00')     # P21_007a Done -> retf 6
    e.mu.ctl_flush_tb()
    return e


def flush(e):
    for f in e.files.values():
        try: f.flush()
        except Exception: pass


def run_fragment(e, seg, start, stop, bp=FRAME):
    mu = e.mu
    mu.reg_write(UC_X86_REG_SS, e.ds); mu.reg_write(UC_X86_REG_SP, bp - 0x800)
    mu.reg_write(UC_X86_REG_DS, e.ds); mu.reg_write(UC_X86_REG_ES, e.ds); mu.reg_write(UC_X86_REG_BP, bp)
    mu.reg_write(UC_X86_REG_CS, e.segbase[seg])
    mu.emu_start(e.segbase[seg] * 16 + start, e.segbase[seg] * 16 + stop)
    assert mu.reg_read(UC_X86_REG_CS) == e.segbase[seg] and mu.reg_read(UC_X86_REG_IP) == stop


def setframe(e, obj):
    e.w16(e.ds, FRAME + 6, obj[1]); e.w16(e.ds, FRAME + 8, obj[0])


def ci(gd, rel):
    """case-insensitive path inside gd"""
    cur = gd
    for p in rel.split('/'):
        low = {x.lower(): x for x in os.listdir(cur)} if os.path.isdir(cur) else {}
        cur = os.path.join(cur, low.get(p.lower(), p))
    return cur


def mu_path(e):
    return ci(e.gd, 'ARBDAT/PERSDAT/MU%d_P%d.DAT' % (e.u, e.r16(e.ds, PERIOD_W)))


def read_staff(e):
    flush(e); d = open(mu_path(e), 'rb').read()
    return [d[i:i + 95] for i in range(0, len(d) - 94, 95)]


def write_rec(e, idx, rec):
    flush(e)
    with open(mu_path(e), 'r+b') as f: f.seek(idx * 95); f.write(rec)


def emu_open(e):
    """personnel window: P10_1cd6, ABF guard + P10_125c (seg10:2da8..2ef0), P10_1de3, retirement flags (P10_1e58)"""
    o = e.alloc(0x200); e.win = o
    e.call(10, 0x1cd6, [o[0], o[1]])
    setframe(e, o)
    run_fragment(e, 10, 0x2da8, 0x2ef0)
    e.call(10, 0x1de3, [o[0], o[1]])
    n = struct.unpack('<i', e.rbytes(e.ds, 0x4cc7, 4))[0]
    for k in range(n):
        e.w16(e.ds, FRAME - 0x299, k)
        run_fragment(e, 10, 0x1e86, 0x1eee)


def emu_card(e, idx, mode, toggle=False, delta=0, text=None, i=1, n=1):
    """one card of P10_1fc8 for list entry idx"""
    rec = read_staff(e)[idx]
    e.wbytes(e.ds, EMP, rec)
    code = 0
    if mode != 5:
        cs = e.alloc(2); e.wbytes(cs[0], cs[1], b'\x55')
        e.call(14, PRECHECK[mode], [cs[0], cs[1]]); code = e.r8(cs[0], cs[1])
    cm = 7 if code else mode
    so = e.alloc(0x180)
    e.wbytes(so[0], so[1], struct.pack('<H', FAKE_VMT))
    setframe(e, so)
    e.wbytes(e.ds, FRAME + 0x12, bytes([cm])); e.w16(e.ds, FRAME + 0x10, i); e.w16(e.ds, FRAME + 0xe, n)
    e.wbytes(e.ds, FRAME + 0xc, b'\0')
    run_fragment(e, 14, 0x0b44, 0x0c5e)                      # P14_0ad7: stale leaving period, LG shown
    if cm == 1: run_fragment(e, 14, 0x0f77, 0x1080)          # P14_0ad7: training card (undo planned training)
    if not code:
        if mode in (0, 2, 3, 4) and toggle:
            ms = e.alloc(4); e.call(14, 0x12b2, [ms[0], ms[1], so[0], so[1]])
        if mode == 1:
            e.wbytes(so[0], so[1] + 0x37, struct.pack('<h', delta))   # slider (P14_2c3d sets the delta)
        if mode == 5:
            q = e.r8(e.ds, EMP + 0x14)
            e.w16(so[0], so[1] + 0x3d, 900 if q > 4 else 200); e.w16(so[0], so[1] + 0x3f, 0)
            e.dlgtext = text
            setframe(e, so)
            run_fragment(e, 14, 0x067f, 0x07e5)              # P14_0663: OK of the wage card
            e.dlgtext = None
    e.call(14, 0x15ce, [0, so[0], so[1]])                    # P14_15ce: close
    write_rec(e, idx, e.rbytes(e.ds, EMP, 95))


def emu_cards(e, idxs, mode, **kw):
    take = sorted(set(idxs))[:100]                            # LB_GETSELITEMS, at most 100
    for k, idx in enumerate(take):
        emu_card(e, idx, mode, i=k + 1, n=len(take), **kw)


def emu_percent(e, idxs, pct):
    sel = sorted(set(idxs))[:350]
    e.w16(e.ds, FRAME - 0x3c8, len(sel)); e.w16(e.ds, FRAME - 0x3ca, pct)
    for i, k in enumerate(sel): e.w16(e.ds, FRAME - 0x3c4 + 2 * i, k)
    setframe(e, e.win)
    run_fragment(e, 10, 0x2954, 0x2b73)


def emu_shorttime(e, plan):
    o = e.alloc(0x100)
    e.call(11, 0x075d, [o[0], o[1]])
    flags = list(e.rbytes(o[0], o[1] + 0x4e, 5)); hours = list(struct.unpack('<5h', e.rbytes(o[0], o[1] + 0x53, 10)))
    for q, h in plan.items():
        def click():
            al, _ = e.call_near(11, 0x0bc8, [q])
            if al & 0xff: return False                       # P_KURZ_2
            if not flags[q] and hours[q] != 0: return False  # P_KURZ_1
            return True
        if flags[q]:
            if h == hours[q]: continue
            if not click(): continue
            hours[q] = 0; flags[q] = 0
        if h > 0:
            if not click(): continue
            hours[q] = h; flags[q] = 1
    e.wbytes(o[0], o[1] + 0x4e, bytes(flags)); e.wbytes(o[0], o[1] + 0x53, struct.pack('<5h', *hours))
    e.call_near(11, 0x087f, [o[0], o[1] + 0x4e, 4, o[0], o[1] + 0x53, 4])


def save_minutes(e):
    """SP2 saves the alternative record; only the staff minutes can have changed in this test"""
    U = ALT_BASE + e.alt * ALT_SIZE
    p = ci(e.gd, 'ARBDAT/u_%d_temp.dat' % e.u)
    with open(p, 'r+b') as f:
        f.seek((e.alt - 1) * ALT_SIZE + MIN_LO); f.write(e.rbytes(e.ds, U + MIN_LO, MIN_HI - MIN_LO))


def emu_paint_production(e):
    hs = e.alloc(4); cs = e.alloc(0x20)
    e.gdi.clear()
    e.call(12, 0x34e2, [hs[0], hs[1], 1, 1, cs[0], cs[1]])
    return list(e.rbytes(cs[0], cs[1], 20))


def emu_deploy(e, idx, row):
    u, alt = e.u, e.alt
    o = e.alloc(0x200); lst = e.alloc(0x10)
    e.wbytes(o[0], o[1], struct.pack('<H', FAKE_VMT))
    e.call(7, 0x3e91, [o[0], o[1] + 0x147, u, alt])          # Einsatz window: transfer counter
    emu_paint_production(e)
    rec = read_staff(e)[idx]
    lp = ci(e.gd, 'ARBDAT/PERSDAT/SORT') + '/MIT_%d.TMP' % u
    open(lp, 'wb').write(rec)
    e.wbytes(o[0], o[1] + 0x47, struct.pack('<HH', lst[1], lst[0]))
    e.wbytes(lst[0], lst[1] + 4, struct.pack('<H', 1))
    e.wbytes(o[0], o[1] + 0x70, bytes([rec[0x14], rec[0x1b]]))
    name = b'arbdat\\persdat\\sort\\mit_%d.tmp' % u
    e.wbytes(e.ds, 0xb100, bytes([len(name)]) + name)
    e.call(22, 0x0adc, [o[0], o[1] + 0x72, e.ds, 0xb100])
    e.call(22, 0x0b20, [o[0], o[1] + 0x72, 95])
    e.call(13, 0x2407, [row, o[0], o[1]])                    # the drop
    flush(e)
    emu_paint_production(e)                                  # repaint: staff minutes into the alternative
    tr = e.r16(o[0], o[1] + 0x147)
    e.call(7, 0x3def, [tr, u, alt])                          # close: counter file
    save_minutes(e)


def emu_action(e, fn, args):
    staff = read_staff(e)
    if fn in ('qualify', 'dismiss', 'earlyRetire', 'reduceDeployment'):
        idxs, on = args
        mode, off = {'qualify': (0, 0x36), 'dismiss': (2, 0x33), 'earlyRetire': (3, 0x39), 'reduceDeployment': (4, 0x37)}[fn]
        for k, idx in enumerate(sorted(set(idxs))[:100]):
            cur = read_staff(e)[idx][off]
            emu_card(e, idx, mode, toggle=(bool(cur) != on), i=k + 1, n=min(100, len(set(idxs))))
    elif fn == 'train':
        idxs, d = args
        emu_cards(e, idxs, 1, delta=d)
    elif fn == 'setWage':
        idxs, text = args
        emu_cards(e, idxs, 5, text=text.encode('latin-1'))
    elif fn == 'changeWagesPercent':
        idxs, pct = args[0], args[1]
        if len(args) > 2 and args[2].get('cancel'): pct = 0
        emu_percent(e, idxs, pct)
    elif fn == 'setShortTime':
        emu_shorttime(e, {int(k): v for k, v in args[0].items()})
    elif fn == 'deploy':
        emu_deploy(e, args[0], args[1])
    elif fn == 'updateStaffMinutes':
        emu_paint_production(e); save_minutes(e)
    else:
        raise ValueError(fn)
    flush(e)


# ------------------------------------------------------------------------------------------- read model
def emu_readmodel(e):
    """values of the original procedures for the read-model comparison"""
    out = {}
    staff = read_staff(e)
    codes = []
    for rec in staff:
        e.wbytes(e.ds, EMP, rec); row = []
        for mode in (0, 1, 2, 3, 4):
            cs = e.alloc(2); e.call(14, PRECHECK[mode], [cs[0], cs[1]]); row.append(e.r8(cs[0], cs[1]))
        codes.append((struct.unpack('<h', rec[:2])[0], row))
    out['checks'] = codes
    o2 = e.alloc(0x100)
    e.call(13, 0x32e8, [o2[0], o2[1]])
    w = lambda o: struct.unpack('<h', e.rbytes(o2[0], o2[1] + o, 2))[0]
    out['stock'] = dict(total=[w(0x26 + 2 * q) for q in range(11)],
                        rows=[[w(0x4e + 10 * q + 2 * j) for j in range(5)] for q in range(11)],
                        a=[w(0x3e), w(0x42), w(0x46), w(0x4a)], b=[w(0x40), w(0x44), w(0x48), w(0x4c)], btotal=w(0x3c))
    e.call_near(13, 0x0029, [])
    out['prodcount'] = [int(e.rbytes(e.ds, 0x37c0 + k * 26 + 1, e.r8(e.ds, 0x37c0 + k * 26))) for k in range(1, 26)]
    ps = e.alloc(0x40)
    e.call_near(13, 0x0213, [ps[0], ps[1], 26])
    counts = list(struct.unpack('<27h', e.rbytes(ps[0], ps[1], 54)))
    out['admincount'] = counts
    # production requirement (paint into a copy: restore the alternative afterwards)
    U = ALT_BASE + e.alt * ALT_SIZE; saved = e.rbytes(e.ds, U, ALT_SIZE)
    out['prodcolours'] = emu_paint_production(e)
    out['prodtexts'] = [g[3] for g in e.gdi if g[0] == 'T' and g[3].strip() and g[3] not in (b'Bedarf', b'Differenz', b'in Minuten')]
    e.wbytes(e.ds, U, saved)
    cs = e.alloc(0x40); e.wbytes(cs[0], cs[1], struct.pack('<27H', *[c & 0xffff for c in counts]))
    hs = e.alloc(4); e.gdi.clear()
    e.call(12, 0x1894, [hs[0], hs[1], cs[0], cs[1], 26])
    adm = []; col = None
    for g in e.gdi:
        if g[0] == 'C': col = g[1]
        elif g[3].strip(): adm.append((g[3], col))
    out['admin'] = adm
    # short-time savings
    e.call_near(11, 0x00d9, [])
    sav = []
    for q in range(5):
        e.call_near(11, 0x0675, [q, 40 + 10 * q])
        sav.append((from_bytes(e.rbytes(e.ds, 0x3736, 6)), from_bytes(e.rbytes(e.ds, 0x373c, 6))))
    out['savings'] = sav
    return out


def rgb(c):
    r, g = 200 - c, c
    while r < 200 and g < 200: r += 1; g += 1
    return (r & 0xff) | (g & 0xff) << 8


def compare_readmodel(emu, ts):
    probs = []
    st, cl, sl, dp, sv = ts
    tsc = [(p['pnr'], [p['checks'][k] for k in ('qualify', 'train', 'dismiss', 'earlyRetire', 'reduce')]) for p in cl]
    emc = [c for c in emu['checks'] if c[0] != 0]
    if tsc != emc: probs.append('checks')
    es = emu['stock']
    if st['total'] != es['total'] or [[r['new'], r['dismissed'], r['sick'], r['course'], r['retired']] for r in st['rows']] != es['rows'] \
       or st['aWageClasses'] != es['a'] or st['bWageClasses'] != es['b'] or st['bTotal'] != es['btotal']:
        probs.append('stock')
    pc = [x['persons'] for x in dp['production']]
    emp = emu['prodcount']                     # k = row*5 + q: rows 0..3 machines, 4 new
    if [emp[(t) * 5 + g] for t in range(4) for g in range(5)] != pc or emp[20:25] != dp['newProduction']: probs.append('production counts')
    if emu['prodcolours'] != [x['colour'] for x in dp['production']]: probs.append('production colours')
    txt = []
    for x in dp['production']: txt += [StrR(R(x['required']), 8, 0), StrR(R(x['difference']), 8, 0)]
    if txt != emu['prodtexts']: probs.append('production texts')
    ac = emu['admincount']
    if [ac[i * 5 + j] for i in range(4) for j in range(5)] != [x['persons'] for x in dp['admin']] or ac[25] != dp['management']['persons'] \
       or ac[26] != dp['management']['newPersons']: probs.append('admin counts')
    port = [(StrL(x['required'], 3), rgb(x['colour'])) for x in dp['admin']] + [(StrL(dp['management']['required'], 3), rgb(dp['management']['colour']))]
    if port != emu['admin']: probs.append('admin requirement')
    for q in range(5):
        if (sv[q]['totalPerPeriod'], sv[q]['averagePerPerson']) != (float(emu['savings'][q][0]), float(emu['savings'][q][1])): probs.append('savings a%d' % q)
    return probs


# ------------------------------------------------------------------------------------------- files
def all_files(d):
    out = {}
    for root, _, files in os.walk(d):
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), d).replace(os.sep, '/').lower()
            if rel.startswith('arbdat/persdat/sort/mit_'): continue        # UI scratch list of the Einsatz window
            out[rel] = os.path.join(root, f)
    return out


def files_diff(a, b):
    fa, fb = all_files(a), all_files(b)
    out = []
    for k in sorted(set(fa) | set(fb)):
        if k not in fa: out.append('only TS: ' + k); continue
        if k not in fb: out.append('only original: ' + k); continue
        if not filecmp.cmp(fa[k], fb[k], shallow=False):
            x, y = open(fa[k], 'rb').read(), open(fb[k], 'rb').read()
            i = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), min(len(x), len(y)))
            out.append(f'differs: {k} (sizes {len(x)}/{len(y)}, first at {i})')
    return out


def node_actions(gd, actions):
    af = os.path.join(TMP, 'actions.json'); rf = os.path.join(TMP, 'result.json')
    json.dump(actions, open(af, 'w'))
    subprocess.run(NODE + [os.path.join(ENGINE, 'node', 'staff.ts'), gd, af, rf], check=True, cwd=ENGINE)
    return json.load(open(rf))


def run_periods(a, b):
    subprocess.run([sys.executable, '-I', os.path.join(PORT, 'pyrun.py'), a], check=True, capture_output=True, cwd=PORT)
    subprocess.run(NODE + [os.path.join(ENGINE, 'node', 'period.ts'), b, b], check=True, capture_output=True, cwd=ENGINE)
    return files_diff(a, b)


# ------------------------------------------------------------------------------------------- states
def game_period(gd):
    return struct.unpack('<h', open(ci(gd, 'HAUPT/haupt.dta'), 'rb').read()[0x175:0x177])[0]


def mutate(gd, u, seed, frac=0.4, extra=0):
    """vary the staff of company u so that every branch is reached (consistent enough for the period computation);
    extra > 0 appends copies of persons (new numbers) to get large staff files"""
    rnd = random.Random(seed)
    n = game_period(gd)
    p = ci(gd, 'ARBDAT/PERSDAT/MU%d_P%d.DAT' % (u, n))
    ma = open(ci(gd, 'ARBDAT/PERSDAT/MA_P%d.DAT' % n), 'rb').read()
    retage, early = struct.unpack_from('<hh', ma, 0x340)
    d = bytearray(open(p, 'rb').read())
    recs = [bytearray(d[i:i + 95]) for i in range(0, len(d) - 94, 95)]
    mx = max(struct.unpack_from('<h', r, 0)[0] for r in recs)
    for k in range(extra):
        r = bytearray(rnd.choice(recs)); mx += 1; struct.pack_into('<h', r, 0, mx); recs.append(r)
    sr = lambda r, o, v: r.__setitem__(slice(o, o + 6), to_bytes(R(v)))
    gr = lambda r, o: float(from_bytes(bytes(r[o:o + 6])))
    for r in recs:
        if rnd.random() > frac: continue
        q = r[0x14]
        c = rnd.random()
        if c < 0.10 and q not in (4, 10):
            r[0x36] = 1; struct.pack_into('<h', r, 0x34, n + rnd.choice([0, 1, 1, 2]))
        elif c < 0.18:
            dlt = rnd.randrange(1, 16); lg = gr(r, 0x1c)
            r[0x3d] = 1; sr(r, 0x59, lg + dlt); sr(r, 0x1c, lg - dlt); struct.pack_into('<h', r, 0x34, 2500); sr(r, 0x3e, dlt * 100.0)
        elif c < 0.26:
            r[0x33] = 1; struct.pack_into('<h', r, 0x34, rnd.choice([0, n - 1, n, n + 1, n + 2]))
        elif c < 0.31:
            r[0x39] = 1; r[0x33] = rnd.choice([0, 1])
        elif c < 0.37 and q not in (0, 5, 10):
            r[0x37] = 1; r[0x14] = q - 1
        elif c < 0.44:
            r[0x38] = 1
        elif c < 0.52:
            sr(r, 0x59, 100.0)                                   # developed last period
        if rnd.random() < 0.15: struct.pack_into('<h', r, 0x02, rnd.choice([early - 1, early, early + 2, retage - 1, retage]))
        if rnd.random() < 0.2 and r[0x14] <= 4: struct.pack_into('<h', r, 0x2a, rnd.choice([0, 5, 12, 25, 45, 60, 75, 90]))
        if rnd.random() < 0.15: struct.pack_into('<h', r, 0x50, rnd.choice([n, n - 1, n - 4, n - 9, -10]))
        if rnd.random() < 0.08: r[0x1b] = 8
        if rnd.random() < 0.1:
            w = gr(r, 0x15); sr(r, 0x15, w * rnd.choice([0.5, 1.37, 3.0]))
    # short-time work: one level on KA now, one level with last period's hours
    lv = rnd.sample(range(5), 2)
    for r in recs:
        if r[0x14] == lv[0] and rnd.random() < 0.5: r[0x3a] = 1; struct.pack_into('<h', r, 0x3b, 40); struct.pack_into('<h', r, 0x2a, 0)
        if r[0x14] == lv[1]: struct.pack_into('<h', r, 0x3b, 24)
    if rnd.random() < 0.5:                                       # someone hired this period
        r = rnd.choice(recs); struct.pack_into('<h', r, 0x50, n)
    open(p, 'wb').write(b''.join(bytes(r) for r in recs))


def make_states():
    states = [('base', os.path.join(S, 'run', 'base'), [(1, 1), (2, 2), (1, 3)])]
    for (N, size, am, konj, per) in ((3, 1, 0, 1, 1), (2, 2, 1, 0, 2), (4, 0, 2, 2, 1)):
        d = os.path.join(TMP, f'new_{N}_{size}_{am}_{konj}')
        subprocess.run([sys.executable, '-I', os.path.join(PORT, 'pynew.py'), d, str(N), str(size), str(am), str(konj)], check=True, capture_output=True, cwd=PORT)
        for _ in range(per):
            subprocess.run([sys.executable, '-I', os.path.join(PORT, 'pyrun.py'), d], check=True, capture_output=True, cwd=PORT)
        for f in ('ARBDAT/PERSDAT/TMP/BESCH', 'ARBDAT/PERSDAT/SORT'): os.makedirs(ci(d, f), exist_ok=True)
        states.append((os.path.basename(d), d, [(1, 1), (N, 2)]))
    return states


# ------------------------------------------------------------------------------------------- scenarios
def staff_of(gd, u):
    n = game_period(gd)
    d = open(ci(gd, 'ARBDAT/PERSDAT/MU%d_P%d.DAT' % (u, n)), 'rb').read()
    return [d[i:i + 95] for i in range(0, len(d) - 94, 95)]


def gen_actions(rnd, staff):
    N = len(staff)
    pick = lambda k: rnd.sample(range(N), min(k, N))
    acts = []
    # deployments first (persons not in a course and not sick at that time)
    cand = [i for i, r in enumerate(staff) if not r[0x36] and not r[0x38] and r[0x14] <= 10]
    for idx in rnd.sample(cand, min(len(cand), rnd.randrange(1, 5))):
        acts.append(('deploy', [idx, rnd.randrange(1, 5)]))
    kinds = ['qualify', 'train', 'dismiss', 'earlyRetire', 'reduceDeployment', 'setWage', 'changeWagesPercent', 'setShortTime', 'undo']
    for kind in rnd.sample(kinds, rnd.randrange(4, len(kinds) + 1)):
        if kind in ('qualify', 'dismiss', 'earlyRetire', 'reduceDeployment'):
            acts.append((kind, [pick(rnd.choice([1, 3, 12, 40])), rnd.random() < 0.8]))
        elif kind == 'undo':
            acts.append((rnd.choice(['qualify', 'dismiss', 'earlyRetire', 'reduceDeployment']), [pick(rnd.choice([5, 30])), False]))
        elif kind == 'train':
            acts.append(('train', [pick(rnd.choice([1, 4, 20])), rnd.choice([0, 1, 7, 15])]))
        elif kind == 'setWage':
            acts.append(('setWage', [pick(rnd.choice([1, 3])), rnd.choice(['25.5', '17', '3.3', '199.99', '250', '3000', '7777.77', '950000', 'abc', '', '1e3'])]))
        elif kind == 'changeWagesPercent':
            args = [pick(rnd.choice([1, 10, 60])), rnd.choice([-100, -37, -5, 0, 3, 10, 55, 100])]
            if rnd.random() < 0.2: args.append({'cancel': True})
            acts.append(('changeWagesPercent', args))
        elif kind == 'setShortTime':
            plan = {str(q): rnd.choice([0, 0, 8, 40, 144]) for q in rnd.sample(range(5), rnd.randrange(1, 4))}
            acts.append(('setShortTime', [plan]))
    return acts


COV = {}
def tally(acts, res):
    """coverage: blocking codes, changed records, refusals, transfers reached by the actions"""
    for (fn, args), r in zip(acts, res):
        if not isinstance(r, dict) or 'error' in r: continue
        c = COV.setdefault(fn, {})
        for p in r.get('persons', []):
            k = ('blocked %d' % p['blocked']) if p['blocked'] else ('changed' if p['changed'] else 'unchanged')
            c[k] = c.get(k, 0) + 1
            if p.get('message') and not p['blocked']: c['toggle message'] = c.get('toggle message', 0) + 1
        for lv in r.get('levels', []):
            k = 'refused: ' + ('hired' if 'eingestellt' in lv.get('refused', '') else 'consecutive') if lv.get('refused') else 'level changed'
            c[k] = c.get(k, 0) + 1
        if fn == 'deploy':
            k = 'transfer' if r['transfer'] else 'no transfer'
            c[k] = c.get(k, 0) + 1


def scenario(label, src, u, alt, seed, period=False, extra=0, acts=None):
    d = tempfile.mkdtemp(dir=TMP)
    A, B = d + '/A', d + '/B'
    shutil.copytree(src, A)
    mutate(A, u, seed, extra=extra)
    rnd = random.Random(seed * 7 + u)
    if acts is None: acts = gen_actions(rnd, staff_of(A, u))
    elif callable(acts): acts = acts(staff_of(A, u))
    e = boot(A, u, alt)
    flush(e)
    shutil.copytree(A, B)
    opts = {'u': u, 'alt': alt, 'rules': 1997}
    # original
    emu_open(e)
    for fn, args in acts: emu_action(e, fn, args)
    em = emu_readmodel(e)
    flush(e)
    # TypeScript
    res = node_actions(B, [{'fn': 'openPersonnel', 'opts': opts}] + [{'fn': fn, 'opts': opts, 'args': args} for fn, args in acts]
                       + [{'fn': f, 'opts': opts} for f in ('stock', 'staffList', 'shortTimeState', 'deployment')]
                       + [{'fn': 'shortTimeSavings', 'opts': opts, 'args': [q, 40 + 10 * q]} for q in range(5)])
    errs = [(acts[i - 1][0] if i else 'openPersonnel', r['error']) for i, r in enumerate(res) if isinstance(r, dict) and 'error' in r]
    tally(acts, res[1:len(acts) + 1])
    probs = files_diff(A, B)
    nact = len(acts) + 1
    probs += compare_readmodel(em, (res[nact], res[nact + 1], res[nact + 2], res[nact + 3], res[nact + 4:nact + 9]))
    if errs: probs.append('TS errors: %s' % errs)
    pdiff = None
    if period and not probs:
        pdiff = run_periods(A, B)
    ok = not probs and not pdiff
    kinds = ', '.join(sorted({fn for fn, _ in acts}))
    print(f'{label:34s} {"OK" if ok else "DIFF"}  {len(acts):2d} actions ({kinds})'
          + (f'; period: {"identical" if pdiff == [] else pdiff[:4]}' if pdiff is not None else ''))
    if probs: print('   ', probs[:8]); print('    actions', acts)
    if ok: shutil.rmtree(d, ignore_errors=True)
    return ok


def directed(states):
    """hand-picked edge cases on the base game"""
    base = states[0][1]
    ok = True
    st = staff_of(base, 1)
    allidx = list(range(len(st)))
    a4 = [i for i, r in enumerate(st) if r[0x14] == 4][:3]; b5 = [i for i, r in enumerate(st) if r[0x14] == 10]
    ok &= scenario('every qualification: qualify all', base, 1, 1, 101, acts=[('qualify', [allidx, True])], period=PERIOD)
    ok &= scenario('qualify, then undo the same', base, 1, 1, 102, acts=[('qualify', [allidx[:50], True]), ('qualify', [allidx[:50], False])])
    ok &= scenario('train all 15, then retrain 3', base, 1, 1, 103, acts=[('train', [allidx, 15]), ('train', [allidx[:40], 3]), ('train', [allidx[40:60], 0])], period=PERIOD)
    ok &= scenario('dismiss all, undo all', base, 1, 1, 104, acts=[('dismiss', [allidx, True]), ('dismiss', [allidx, False])], period=PERIOD)
    ok &= scenario('early retirement all, undo half', base, 1, 1, 105, acts=[('earlyRetire', [allidx, True]), ('earlyRetire', [allidx[::2], False])], period=PERIOD)
    ok &= scenario('Mindereinsatz all, undo some', base, 1, 1, 106, acts=[('reduceDeployment', [allidx, True]), ('reduceDeployment', [allidx[::3], False])], period=PERIOD)
    ok &= scenario('wages: every input kind', base, 1, 1, 107, acts=[('setWage', [allidx[:20], '25.5']), ('setWage', [a4 + b5, '950000']),
                                                                   ('setWage', [allidx[60:70], 'x']), ('setWage', [allidx[80:], '2'])])
    ok &= scenario('% change -100/+100/cancel', base, 1, 1, 108, acts=[('changeWagesPercent', [allidx, 100]), ('changeWagesPercent', [allidx[::2], -100]),
                                                                     ('changeWagesPercent', [allidx, 7, {'cancel': True}])], period=PERIOD)
    ok &= scenario('short time: on, change, off', base, 1, 1, 109, acts=[('setShortTime', [{'0': 40, '1': 192, '2': 8, '3': 168, '4': 144}]),
                                                                       ('setShortTime', [{'0': 10, '1': 0}]), ('setShortTime', [{'4': 0}])], period=PERIOD)
    ok &= scenario('deploy every row, all a/b levels', base, 1, 2, 110, acts=lambda st: [('deploy', [i, 1 + i % 4]) for i in range(0, len(st), 2) if not st[i][0x36] and not st[i][0x38]], period=PERIOD)
    ok &= scenario('130 persons marked (card loop max 100)', base, 1, 1, 111, extra=40,
                   acts=[('qualify', [list(range(130)), True]), ('changeWagesPercent', [list(range(130)), 12])])
    ok &= scenario('alt 4: ABF guard written at record 3', base, 1, 4, 112, acts=[('updateStaffMinutes', [])])
    return ok


# ------------------------------------------------------------------------------------------- rule set 2026
def check2026(base):
    """the corrections of this area, on the TypeScript side (expected values computed here)"""
    print('\nrule set 2026')
    allok = True
    def run(d, acts):
        return node_actions(d, [{'fn': fn, 'opts': dict(o, rules=2026), 'args': a} for fn, o, a in acts])
    def check(name, cond, info=''):
        nonlocal allok
        allok &= bool(cond)
        print(f'  {name:70s} {"OK" if cond else "FAIL"} {info}')

    d = tempfile.mkdtemp(dir=TMP); shutil.copytree(base, d + '/g'); g = d + '/g'
    o1 = {'u': 1, 'alt': 2}
    n = game_period(g)
    # 14/15: severance once per period, base x years x 1.1, no compounding; ABF read and written at record 0
    st0 = staff_of(g, 1)
    r = run(g, [('openPersonnel', o1, []), ('openPersonnel', o1, [])])
    st1 = staff_of(g, 1)
    exp_ok = True
    for a, b in zip(st0, st1):
        q = a[0x14]; wage = from_bytes(a[0x15:0x1b]); hours = struct.unpack_from('<h', a, 0x22)[0]
        base_ = (R(1.5) * wage) * R(hours) if q <= 4 else R(1.5) * wage
        base_ = R(float(int(float(base_))))
        dd = n - struct.unpack_from('<h', a, 0x50)[0]
        C11 = from_bytes(bytes([0x81, 0xcd, 0xcc, 0xcc, 0xcc, 0x0c]))
        exp = R(float(int(float(((R(dd) / R(4)) * C11) * base_)))) if dd >= 4 else base_
        if from_bytes(b[0x2c:0x32]) != exp: exp_ok = False
    abf = struct.unpack('<4h', open(ci(g, 'ARBDAT/PERSDAT/ABF1.DAT'), 'rb').read()[:8])
    check('#14/#15 severance = base*years*1.1, computed once for alt 2', exp_ok and r[0]['severanceComputed'] and not r[1]['severanceComputed'] and abf[1] == n, str(abf))
    # 1997 for comparison: alt 2 recomputes at every opening
    d97 = tempfile.mkdtemp(dir=TMP); shutil.copytree(base, d97 + '/g')
    r97 = node_actions(d97 + '/g', [{'fn': 'openPersonnel', 'opts': {'u': 1, 'alt': 2, 'rules': 1997}}] * 2)
    check('   (1997: alt 2 recomputes at every opening)', r97[0]['severanceComputed'] and r97[1]['severanceComputed'])
    # 15: missing ABF file
    os.remove(ci(g, 'ARBDAT/PERSDAT/ABF2.DAT'))
    r = run(g, [('openPersonnel', {'u': 2, 'alt': 1}, [])])
    check('#15 missing ABF file is created', r[0]['opened'] and os.path.exists(ci(g, 'ARBDAT/PERSDAT/ABF2.DAT')))
    # 16: more than 100 marked persons
    d2 = tempfile.mkdtemp(dir=TMP); shutil.copytree(base, d2 + '/g'); g2 = d2 + '/g'
    mutate(g2, 1, 5, frac=0, extra=40)
    r = run(g2, [('changeWagesPercent', o1, [list(range(140)), 10]), ('train', o1, [list(range(140)), 2])])
    check('#16 all 140 marked persons processed', len(r[1]['persons']) == 140 and r[1]['notProcessed'] == [])
    r97 = node_actions(g2, [{'fn': 'train', 'opts': {'u': 1, 'rules': 1997}, 'args': [list(range(140)), 2]}])
    check('   (1997: 100 processed, 40 not reached)', len(r97[0]['persons']) == 100 and len(r97[0]['notProcessed']) == 40)
    # 17: one wage range, validated
    r = run(g, [('setWage', o1, [[0], 250]), ('setWage', o1, [[0], 3]), ('setWage', o1, [[0], 30]), ('wageLimits', o1, [0])])
    st = staff_of(g, 1)
    check('#17 wage outside [tariff, 200] rejected, inside accepted', 'error' in r[0] and 'error' in r[1] and float(from_bytes(st[0][0x15:0x1b])) == 30.0, f"{r[3]}")
    bidx = [i for i, x in enumerate(st) if x[0x14] >= 5][0]
    r = run(g, [('setWage', o1, [[bidx], 950000]), ('changeWagesPercent', o1, [[bidx], 100]), ('changeWagesPercent', o1, [[bidx], 100])])
    check('#17 salary limit 900,000 for both dialogs', 'error' in r[0] and float(from_bytes(staff_of(g, 1)[bidx][0x15:0x1b])) <= 900000)
    # 18: cancel of the % dialog changes nothing
    before = open(ci(g, 'ARBDAT/PERSDAT/MU1_P%d.DAT' % n), 'rb').read()
    run(g, [('changeWagesPercent', o1, [list(range(50)), 30, {'cancel': True}])])
    check('#18 cancel of the % dialog changes nothing', open(ci(g, 'ARBDAT/PERSDAT/MU1_P%d.DAT' % n), 'rb').read() == before)
    # 24/25: overtime input
    st = staff_of(g, 1)
    ai = [i for i, x in enumerate(st) if x[0x14] <= 4 and not x[0x36] and not x[0x38] and not x[0x3a]]
    i1, i2 = ai[0], ai[1]
    pos1 = st[i1][0x1b]
    r = run(g, [('deploy', o1, [i1, pos1 + 1, 25]), ('deploy', o1, [i1, pos1 + 1, 0]), ('deploy', o1, [i2, 1, 95])])
    lg0 = float(from_bytes(st[i1][0x1c:0x22]))
    check('#24 overtime 25 h: LG -4 (from 0 h), then back to 0 h: LG +2 (#25: -2 not -4)',
          abs(r[0]['lg'] - (lg0 - 4)) < 1e-6 and abs(r[1]['lg'] - (lg0 - 2)) < 1e-6 and r[0]['overtime'] == 25 and r[1]['overtime'] == 0, f"{lg0} {r[0]['lg']} {r[1]['lg']}")
    check('#24 more than 90 hours rejected', 'error' in r[2])
    run(g, [('setShortTime', o1, [{str(st[i2][0x14]): 8}])])
    st = staff_of(g, 1)
    r = run(g, [('deploy', o1, [i2, 1, 10])])
    check('#24 no overtime during short-time work', 'error' in r[0] if st[i2][0x3a] else True, r[0].get('error', ''))
    # 26: qualification hint below 90 %
    st = staff_of(g, 1)
    low = [i for i, x in enumerate(st) if float(from_bytes(x[0x1c:0x22])) < 90 and x[0x14] not in (4, 10)]
    r = run(g, [('qualify', o1, [low[:3], True])]) if low else [{'persons': [{'warning': 'x', 'blocked': 0}]}]
    check('#26 LG < 90 %: warning, not blocked', all(p.get('warning') or p['blocked'] for p in r[0]['persons']) and any(not p['blocked'] for p in r[0]['persons']))
    # 27: Mindereinsatz check compares with n+1
    st = bytearray(open(ci(g, 'ARBDAT/PERSDAT/MU1_P%d.DAT' % n), 'rb').read())
    k = [i for i in range(len(st) // 95) if st[i * 95 + 0x14] not in (0, 5, 10) and not st[i * 95 + 0x37]][0]
    st[k * 95 + 0x33] = 1; st[k * 95 + 0x39] = 0; st[k * 95 + 0x36] = 0; struct.pack_into('<h', st, k * 95 + 0x34, n + 1)
    open(ci(g, 'ARBDAT/PERSDAT/MU1_P%d.DAT' % n), 'wb').write(bytes(st))
    r = run(g, [('staffList', o1, [])])
    r97 = node_actions(g, [{'fn': 'staffList', 'opts': {'u': 1, 'rules': 1997}}])
    c26 = [p for p in r[0] if p['idx'] == k][0]['checks']['reduce']; c97 = [p for p in r97[0] if p['idx'] == k][0]['checks']['reduce']
    check('#27 Mindereinsatz blocked for a person leaving next period', c26 == 4 and c97 == 0, f'2026 {c26}, 1997 {c97}')
    # 28: savings without sick, leaving and course persons
    r = run(g, [('shortTimeSavings', o1, [q, 40]) for q in range(5)])
    r97 = node_actions(g, [{'fn': 'shortTimeSavings', 'opts': {'u': 1, 'rules': 1997}, 'args': [q, 40]} for q in range(5)])
    st = staff_of(g, 1)
    exp = [sum(1 for x in st if x[0x14] == q and not (x[0x38] or x[0x36] or x[0x33] or x[0x39])) for q in range(5)]
    check('#28 savings count only working persons', [x['persons'] for x in r] == exp, f"{[x['persons'] for x in r]} vs 1997 {[x['persons'] for x in r97]}")
    # 10: staff minutes follow every change of the staff
    u0 = open(ci(g, 'ARBDAT/u_1_temp.dat'), 'rb').read()
    q0 = [i for i, x in enumerate(st) if x[0x14] <= 3 and x[0x1b] <= 3 and not x[0x36] and not x[0x38] and not x[0x3d] and not x[0x33]]
    r = run(g, [('qualify', o1, [q0[:5], True])])
    u1 = open(ci(g, 'ARBDAT/u_1_temp.dat'), 'rb').read()
    check('#10 staff minutes of the alternative updated after a qualification', u0[ALT_SIZE + MIN_LO:ALT_SIZE + MIN_HI] != u1[ALT_SIZE + MIN_LO:ALT_SIZE + MIN_HI]
          and u0[:ALT_SIZE] == u1[:ALT_SIZE])
    # a 2026 period on the result
    open(os.path.join(g, '_plusp.json'), 'w').write('{"rules": 2026}')
    p = subprocess.run(NODE + [os.path.join(ENGINE, 'node', 'period.ts'), g, g], capture_output=True, cwd=ENGINE)
    check('period computation (2026) on the result runs', p.returncode == 0, p.stderr.decode()[-200:])
    return allok


if __name__ == '__main__':
    states = make_states()
    allok = True
    print('rule set 1997: original (emulator) vs TypeScript, all files byte for byte, then one period on both\n')
    allok &= directed(states)
    print()
    for name, src, comps in states:
        for (u, alt) in comps:
            for s in range(NSCEN):
                allok &= scenario(f'{name} u{u} alt{alt} seed {s}', src, u, alt, 1000 + s, period=PERIOD and s == 0)
    print('\ncoverage (TypeScript results of the 1997 runs):')
    for fn in sorted(COV): print('  %-20s %s' % (fn, ', '.join('%s: %d' % kv for kv in sorted(COV[fn].items()))))
    allok &= check2026(states[0][1])
    print('\nALL OK' if allok else '\nSOME DIFFERENCES')
    if allok: shutil.rmtree(TMP, ignore_errors=True)
