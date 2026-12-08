"""Differential tests of sp2ref/personal2.py against SP2.EXE in the emulator.
usage: python3 -I sp2ref/test_personal2.py [N]   (from $S/port; N = random cases per test, default 40)"""
import sys, os, shutil, tempfile, struct, random
HERE = os.path.dirname(os.path.abspath(__file__)); PORT = os.path.join(HERE, '..')
sys.path.insert(0, PORT); sys.path.insert(0, os.path.join(PORT, 're')); sys.path.insert(0, HERE)
from unicorn import UC_HOOK_CODE
import le1emu, sp2emu
from r48 import R, to_bytes, from_bytes
import personal2 as P

BASE = os.path.join(PORT, '..', 'run', 'base')
NCASES = int(sys.argv[1]) if len(sys.argv) > 1 else 40

# GDI imports used by the paint routines (name, argument bytes, return value)
le1emu.IMPORTS.update({
    ('GDI', 1): ('SetBkColor', 6, 0), ('GDI', 2): ('SetBkMode', 4, 0), ('GDI', 9): ('SetTextColor', 6, 0),
    ('GDI', 33): ('TextOut', 12, 1), ('GDI', 45): ('SelectObject', 4, 0), ('GDI', 56): ('CreateFont', 30, 1),
    ('GDI', 69): ('DeleteObject', 2, 1), ('GDI', 75): ('GetBkColor', 2, 0),
})
FAKE_VMT = 0xb000; FAKE_APP = 0xb080; STUB_OFF = 8


def fresh(u=1):
    d = tempfile.mkdtemp(); shutil.copytree(BASE, d + '/g')
    e = sp2emu.sp2(d + '/g', u)
    e.gd = d + '/g'
    # GDI capture
    e.gdi = []
    def hook(mu, addr, size, ud):
        off = addr - e.thunkseg * 16
        key = e.thunk_by_off.get(off)
        if key == ('GDI', 33):
            sp = mu.reg_read(le1emu.UC_X86_REG_SP); ss = mu.reg_read(le1emu.UC_X86_REG_SS)
            cnt, so, sg, y, x = (e.r16(ss, sp + k) for k in (4, 6, 8, 10, 12))
            e.gdi.append(('T', x, y, e.rbytes(sg, so, cnt)))
        elif key == ('GDI', 1):
            sp = mu.reg_read(le1emu.UC_X86_REG_SP); ss = mu.reg_read(le1emu.UC_X86_REG_SS)
            lo, hi = e.r16(ss, sp + 4), e.r16(ss, sp + 6)
            e.gdi.append(('C', lo | hi << 16))
    e.mu.hook_add(UC_HOOK_CODE, hook, begin=e.thunkseg * 16, end=e.thunkseg * 16 + 0xfff)
    # stubs: retf 4 / retf 8 in the stub segment, fake VMT (size check of seg22:048f) and app object
    e.mu.mem_write(e.stubseg * 16 + STUB_OFF, b'\xca\x04\x00\xca\x08\x00')
    vmt = bytearray(0x60); struct.pack_into('<HH', vmt, 0, 0x40, 0x10000 - 0x40)
    struct.pack_into('<HH', vmt, 0x38, STUB_OFF, e.stubseg)
    e.wbytes(e.ds, FAKE_VMT, vmt)
    vmt2 = bytearray(vmt); struct.pack_into('<HH', vmt2, 0x38, STUB_OFF + 3, e.stubseg)
    e.wbytes(e.ds, FAKE_VMT + 0x60, vmt2)
    e.wbytes(e.ds, FAKE_APP, struct.pack('<H', FAKE_VMT + 0x60))
    e.wbytes(e.ds, 0x2c3e, struct.pack('<HH', FAKE_APP, e.ds))          # Application^ -> fake
    e.mu.mem_write(e.segbase[10] * 16 + 0x3b7a, b'\xca\x10\x00')           # P10_3b7a (msg dialog) -> retf 16
    e.mu.mem_write(e.segbase[21] * 16 + 0x007a, b'\xca\x06\x00')           # P21_007a (Done) -> retf 6
    return e


def flush(e):
    for h in list(e.files):
        try: e.files[h].flush()
        except Exception: pass


def mu_path(e):
    u = e.r16(e.ds, P.COMPANY); n = e.r16(e.ds, P.PERIOD)
    return os.path.join(e.gd, 'ARBDAT', 'PERSDAT', 'MU%d_P%d.DAT' % (u, n))


def read_persons(e):
    flush(e)
    d = (flush(e), open(mu_path(e), 'rb').read())[1]
    return [bytearray(d[i:i + 95]) for i in range(0, len(d), 95)]


def write_persons(e, persons):
    with open(mu_path(e), 'wb') as f:
        for r in persons: f.write(bytes(r))


def open_mu(e):
    """P10_1cd6: assign + reset G_4a66 to persdat\\MU<u>_P<n>.DAT"""
    obj = e.alloc(0x100)
    e.call(10, 0x1cd6, [obj[0], obj[1]])


def ds(e):
    return bytearray(e.rbytes(e.ds, 0, 0x10000))


def setr(e, a, v): e.wbytes(e.ds, a, to_bytes(R(v)))
def setw(e, a, v): e.wbytes(e.ds, a, struct.pack('<H', v & 0xffff))
def setl(e, a, v): e.wbytes(e.ds, a, struct.pack('<i', v))


def rand_person(rnd, base):
    r = bytearray(base)
    def sr(o, v): r[o:o + 6] = to_bytes(R(v))
    q = rnd.randrange(11)
    r[0x14] = q
    sr(0x15, rnd.choice([15.25, 19.5, 20.0, 25.9, 30.0, 33.3, 40.0, 47.5]) if q <= 4 else
       rnd.choice([2500.0, 3000.0, 4100.0, 7500.0, 9000.5, 12000.0, 15000.0]))
    r[0x1b] = rnd.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 8])
    sr(0x1c, rnd.choice([60.0, 75.5, 88.25, 100.0, 103.632, 121.92, 129.9]))
    struct.pack_into('<h', r, 0x22, rnd.choice([480, 400, 520, 300]))
    struct.pack_into('<h', r, 0x2a, rnd.choice([0, 0, 5, 12, 25, 45, 60, 75, 90]))
    sr(0x2c, rnd.choice([0.0, 10980.0, 18648.0, 25000.5, 4000.0]))
    struct.pack_into('<h', r, 0x02, rnd.randrange(18, 66))
    for o, pr in ((0x33, .25), (0x36, .2), (0x37, .15), (0x38, .15), (0x39, .15), (0x3a, .2), (0x3d, .2)):
        r[o] = 1 if rnd.random() < pr else 0
    if r[0x37] and q == 10: r[0x14] = q = 9         # Mindereinsatz lowers q: 10 is impossible (RunError 201)
    struct.pack_into('<h', r, 0x34, rnd.choice([0, 0, 1, 2, 3, 4, 5, 2500]))
    struct.pack_into('<h', r, 0x3b, rnd.choice([0, 0, 40, 100, 192]))
    struct.pack_into('<h', r, 0x50, rnd.choice([0, 0, 1, 2, -3, -10]))
    sr(0x59, rnd.choice([0.0, 0.0, 100.0, 110.0]))
    sr(0x3e, rnd.choice([0.0, 500.0]))
    return r


def rand_staff(rnd, e, n=None):
    base = read_persons(e)
    n = n or rnd.randrange(1, 60)
    pers = [rand_person(rnd, rnd.choice(base)) for _ in range(n)]
    for i, r in enumerate(pers): struct.pack_into('<h', r, 0, i + 1)
    return pers


def report(name, ok, n):
    print('%-44s %s (%d cases)' % (name, 'OK, identical' if ok else 'DIFF', n))
    return ok


# --------------------------------------------------------------------------------------- tests
def t_admin(seed):
    rnd = random.Random(seed); e = fresh()
    k = e.r16(e.ds, P.CUR_ALT + 2); U = P.ALT_BASE + k * P.ALT_SIZE
    if seed:
        for off in (P.U_BUDGET_MKT, P.U_BUDGET_FE, P.U_BUDGET_VT):
            for i in range(1, 4): setr(e, U + off + i * 6, rnd.choice([0, 10000, 25000.5, 59999, 140000, 333333.3]))
        setw(e, U + P.U_HEADCOUNT, rnd.choice([0, 19, 20, 99, 100, 101, 250, 500, 501, 900]))
    counts = [rnd.randrange(0, 6) for _ in range(27)] if seed else [1] * 27
    cs, co = e.alloc(0x40)
    e.wbytes(cs, co, struct.pack('<27H', *counts))
    hs, ho = e.alloc(4)
    e.gdi.clear()
    e.call(12, 0x1894, [hs, ho, cs, co, 26])
    # original: per cell SetBkColor then 4 blank TextOuts and the number
    emu = []; col = None
    for g in e.gdi:
        if g[0] == 'C': col = g[1]
        elif g[3].strip(): emu.append((g[3], col))
    port = [(t, (lambda c: c[0] | c[1] << 8)(P.colour_rgb(c))) for (_, _, t, c) in P.P12_1894(P.Buf(ds(e), U), counts)]
    return emu == port


def t_prod(seed):
    rnd = random.Random(seed); e = fresh()
    k = e.r16(e.ds, P.CUR_ALT + 2); U = P.ALT_BASE + k * P.ALT_SIZE
    if seed:
        write_persons(e, rand_staff(rnd, e))
        for p in range(1, 4): setl(e, U + P.U_PLAN + p * 8, rnd.choice([0, 100, 1500, 4000, 12000]))
        for t in range(1, 5):
            for g in range(1, 6): setw(e, P.ENV_STAFF + t * 10 + g * 2, rnd.choice([0, 1, 1, 2, 3]))
        setl(e, P.PREV + P.O_CAP + 4 * rnd.randrange(1, 5), rnd.choice([0, 50000]))
    open_mu(e)
    pers = read_persons(e)
    before = ds(e)
    hs, ho = e.alloc(4); cs, co = e.alloc(0x20)
    e.gdi.clear()
    e.call(12, 0x34e2, [hs, ho, 1, 1, cs, co])
    after = ds(e)
    res = P.P12_2473(before, k, pers)
    ok = before[U:U + P.ALT_SIZE] != None
    ok = bytes(after[U:U + P.ALT_SIZE]) == bytes(before[U:U + P.ALT_SIZE])      # port wrote into `before`
    cols = list(e.rbytes(cs, co, 20))
    ok = ok and cols == res['colours']
    txt = [g[3] for g in e.gdi if g[0] == 'T' and g[3].strip() and g[3] not in (b'Bedarf', b'Differenz', b'in Minuten')]
    ptxt = []
    for (_, _, b, d) in res['texts']: ptxt += [b, d]
    ok = ok and txt == ptxt
    if not ok:
        print('  prod seed', seed, cols, res['colours'], txt[:6], ptxt[:6])
    return ok


def t_einsatz_counts(seed):
    rnd = random.Random(seed); e = fresh()
    if seed: write_persons(e, rand_staff(rnd, e))
    open_mu(e)
    pers = read_persons(e)
    e.call_near(13, 0x0029, [])
    s1 = [e.rbytes(e.ds, 0x37c0 + k * 26 + 1, e.r8(e.ds, 0x37c0 + k * 26)) for k in range(1, 26)]
    ps, po = e.alloc(0x40)
    e.call_near(13, 0x0213, [ps, po, 26])
    s2 = [e.rbytes(e.ds, 0x37c0 + k * 26 + 1, e.r8(e.ds, 0x37c0 + k * 26)) for k in range(1, 28)]
    arr = list(struct.unpack('<27h', e.rbytes(ps, po, 54)))
    a1, _ = P.P13_0029(pers); a2, i2 = P.P13_0213(pers)
    return s1 == a1 and s2 == a2 and arr == i2


def t_stats(seed):
    rnd = random.Random(seed); e = fresh()
    if seed: write_persons(e, rand_staff(rnd, e))
    open_mu(e)
    pers = read_persons(e)
    os_, oo = e.alloc(0x100)
    e.call(13, 0x32e8, [os_, oo])
    w = lambda o: struct.unpack('<h', e.rbytes(os_, oo + o, 2))[0]
    r = P.P13_32e8(pers)
    ok = [w(0x26 + 2 * q) for q in range(11)] == r['bestand']
    ok = ok and all([w(0x4e + 10 * q + 2 * j) for j in range(5)] == r['rows'][q] for q in range(11))
    ok = ok and [w(0x3e), w(0x42), w(0x46), w(0x4a)] == r['a_wage_classes']
    ok = ok and [w(0x40), w(0x44), w(0x48), w(0x4c)] == r['b_wage_classes'] and w(0x3c) == r['b_total']
    return ok


def t_severance(seed):
    rnd = random.Random(seed); e = fresh()
    pers = rand_staff(rnd, e) if seed else read_persons(e)
    if seed: setw(e, P.PERIOD, rnd.choice([2, 4, 9, 13]))
    write_persons(e, pers)                       # MU<u>_P<n> with the (possibly changed) period n
    open_mu(e)
    e.call_near(10, 0x125c, [])
    out = (flush(e), open(mu_path(e), 'rb').read())[1]
    P.P10_125c(ds(e), pers)
    return out == b''.join(bytes(r) for r in pers)


def t_kurz(seed):
    rnd = random.Random(seed); e = fresh()
    if seed: write_persons(e, rand_staff(rnd, e))
    open_mu(e)
    pers = read_persons(e)
    e.call_near(11, 0x00d9, [])
    cnt, ws, ps = P.P11_00d9(pers)
    ok = list(struct.unpack('<11h', e.rbytes(e.ds, 0x369c, 22))) == cnt
    ok = ok and [from_bytes(e.rbytes(e.ds, 0x36b2 + 6 * i, 6)) for i in range(11)] == ps
    ok = ok and [from_bytes(e.rbytes(e.ds, 0x36f4 + 6 * i, 6)) for i in range(11)] == ws
    for q in range(5):
        h = rnd.choice([1, 8, 40, 100, 144, 168, 192])
        e.call_near(11, 0x0675, [q, h])
        tot, avg, _, _ = P.P11_0675(q, h, (cnt, ws, ps))
        ok = ok and from_bytes(e.rbytes(e.ds, 0x3736, 6)) == tot and from_bytes(e.rbytes(e.ds, 0x373c, 6)) == avg
        n = e.r16(e.ds, P.PERIOD)
        al, _ = e.call_near(11, 0x0bc8, [q])
        ok = ok and bool(al & 0xff) == P.P11_0bc8(pers, q, n)
    # load / apply
    os_, oo = e.alloc(0x100)
    e.call(11, 0x075d, [os_, oo])
    fl, hr = P.P11_075d(pers)
    ok = ok and list(e.rbytes(os_, oo + 0x4e, 5)) == fl and list(struct.unpack('<5h', e.rbytes(os_, oo + 0x53, 10))) == hr
    flags = [rnd.randrange(2) for _ in range(5)]; hours = [rnd.choice([0, 30, 192]) for _ in range(5)]
    e.wbytes(os_, oo + 0x4e, bytes(flags)); e.wbytes(os_, oo + 0x53, struct.pack('<5h', *hours))
    e.call_near(11, 0x087f, [os_, oo + 0x4e, 4, os_, oo + 0x53, 4])
    P.P11_087f(pers, flags, hours)
    ok = ok and (flush(e), open(mu_path(e), 'rb').read())[1] == b''.join(bytes(r) for r in pers)
    return ok


def t_checks(seed):
    rnd = random.Random(seed); e = fresh()
    base = read_persons(e)
    ok = True
    for i in range(30):
        setw(e, P.PERIOD, rnd.choice([1, 2, 3, 5]))
        for q in range(11): setr(e, P.MA_QDOWN + q * 6, rnd.choice([1, 2, 1.5]))
        setw(e, P.MA_EARLYAGE, rnd.choice([55, 58])); setw(e, P.MA_RETAGE, rnd.choice([63, 65]))
        rec = rand_person(rnd, rnd.choice(base))
        if rnd.random() < .3: struct.pack_into('<h', rec, 0x34, P.qual_end(ds(e), rec[0x14]))
        e.wbytes(e.ds, 0x4a07, rec)
        cs, co = e.alloc(2)
        for off, fn in ((0x0803, P.P14_0803), (0x0a31, P.P14_0a31), (0x09c7, P.P14_09c7),
                        (0x0970, P.P14_0970), (0x0900, P.P14_0900)):
            e.wbytes(cs, co, b'\x55')
            e.call(14, off, [cs, co])
            if e.r8(cs, co) != fn(ds(e), rec):
                ok = False; print('  check', hex(off), e.r8(cs, co), fn(ds(e), rec), rec[0x14], rec[0x33:0x3e].hex())
        # list line
        ss, so = e.alloc(0x100)
        e.call(14, 0x010f, [ss, so, 255])
        line = e.rbytes(ss, so + 1, e.r8(ss, so))
        if line != P.P14_010f(rec):
            ok = False; print('  line', line, P.P14_010f(rec))
    return ok


def t_toggle(seed):
    rnd = random.Random(seed); e = fresh()
    base = read_persons(e)
    ok = True
    for i in range(40):
        setw(e, P.PERIOD, rnd.choice([1, 2, 3, 5]))
        setw(e, P.MA_EARLYAGE, rnd.choice([55, 58])); setw(e, P.MA_RETAGE, rnd.choice([63, 65]))
        rec = rand_person(rnd, rnd.choice(base))
        mode = rnd.choice([0, 2, 3, 4])
        e.wbytes(e.ds, 0x4a07, rec)
        so = e.alloc(0x180)
        e.wbytes(so[0], so[1], struct.pack('<H', FAKE_VMT))
        e.wbytes(so[0], so[1] + 0x47, bytes([mode])); e.wbytes(so[0], so[1] + 0x148, b'\0')
        ms = e.alloc(4)
        e.call(14, 0x12b2, [ms[0], ms[1], so[0], so[1]])
        port = bytearray(rec); P.P14_12b2(ds(e), port, mode)
        if e.rbytes(e.ds, 0x4a07, 95) != bytes(port):
            ok = False; print('  toggle mode', mode, rec[0x14], rec[0x33:0x3e].hex(), e.rbytes(e.ds, 0x4a07, 95)[0x14], port[0x14])
        # Done (P14_15ce): modes 1 and 2
        rec = rand_person(rnd, rnd.choice(base))
        for q in range(11):
            setw(e, P.MA_NOTICE + 2 * q, rnd.choice([1, 2, 3])); setr(e, P.MA_ITCOST + 6 * q, rnd.choice([100, 250.5]))
        mode = rnd.choice([1, 2]); delta = rnd.choice([0, 1, 7, 15, 16, -1])
        if mode == 2 and rnd.random() < .5:
            struct.pack_into('<h', rec, 0x34, e.r16(e.ds, P.PERIOD) + e.r16(e.ds, P.MA_NOTICE + 2 * rec[0x14]))
        e.wbytes(e.ds, 0x4a07, rec)
        e.wbytes(so[0], so[1] + 0x47, bytes([mode])); e.wbytes(so[0], so[1] + 0x37, struct.pack('<h', delta))
        e.call(14, 0x15ce, [0, so[0], so[1]])
        port = bytearray(rec); P.P14_15ce(ds(e), port, mode, delta)
        if e.rbytes(e.ds, 0x4a07, 95) != bytes(port):
            ok = False; print('  done mode', mode, delta, rec[0x33:0x3e].hex())
    return ok


def t_transfer(seed):
    """P13_2407: drop the list's current person (index 0 of the list file) on row 1..4 of its column"""
    rnd = random.Random(seed); e = fresh()
    pers = rand_staff(rnd, e, rnd.randrange(3, 25))
    for r in pers:
        if r[0x37] and r[0x14] == 10: r[0x14] = 9
    write_persons(e, pers); open_mu(e)
    sel = rnd.randrange(len(pers)); rec = pers[sel]
    gd = e.gd
    lp = os.path.join(gd, 'ARBDAT', 'PERSDAT', 'SORT', 'MIT_1.TMP')
    os.makedirs(os.path.dirname(lp), exist_ok=True)
    open(lp, 'wb').write(bytes(rec))
    o = e.alloc(0x200); lst = e.alloc(0x10)
    e.wbytes(o[0], o[1], struct.pack('<H', FAKE_VMT))
    e.wbytes(o[0], o[1] + 0x47, struct.pack('<HH', lst[1], lst[0]))
    e.wbytes(lst[0], lst[1] + 4, struct.pack('<H', 1))
    fq, fp = rnd.randrange(11), rnd.choice([0, 1, 2, 3, 4, 5, 6, 7, 8])
    e.wbytes(o[0], o[1] + 0x70, bytes([fq, fp]))
    tr0 = rnd.randrange(5); e.wbytes(o[0], o[1] + 0x147, struct.pack('<h', tr0))
    name = b'arbdat\\persdat\\sort\\mit_1.tmp'
    e.wbytes(e.ds, 0xb100, bytes([len(name)]) + name)
    e.call(22, 0x0adc, [o[0], o[1] + 0x72, e.ds, 0xb100])
    e.call(22, 0x0b20, [o[0], o[1] + 0x72, 95])
    row = rnd.randrange(1, 5)
    e.call(13, 0x2407, [row, o[0], o[1]])
    tr = struct.unpack('<h', e.rbytes(o[0], o[1] + 0x147, 2))[0]
    port = [bytearray(r) for r in pers]
    idx = [i for i, r in enumerate(port) if r[0:2] == rec[0:2]][0]
    if 0 <= rec[0x14] <= 10:
        trp = P.P13_2407(port[idx], row, tr0)
    else:
        trp = tr0
    ok = (flush(e), open(mu_path(e), 'rb').read())[1] == b''.join(bytes(r) for r in port) and tr == trp
    lst_out = open(lp, 'rb').read()
    ok = ok and lst_out == b''.join(bytes(r) for r in P.list_filter(port, fq, fp, b5_all=False))
    if not ok:
        print('  transfer seed', seed, 'q', rec[0x14], 'pos', rec[0x1b], 'row', row, 'tr', tr, trp)
    return ok


if __name__ == '__main__':
    allok = True
    for name, fn, n in (('Bedarf Verwaltung  P12_1894/P12_14f5', t_admin, NCASES),
                        ('Bedarf Produktion  P12_34e2/2473/1f82', t_prod, NCASES),
                        ('Einsatz counts     P13_0029/P13_0213', t_einsatz_counts, NCASES),
                        ('Statistik          P13_32e8', t_stats, NCASES),
                        ('Abfindung          P10_125c', t_severance, NCASES),
                        ('Kurzarbeit P11_00d9/0675/0bc8/075d/087f', t_kurz, NCASES),
                        ('Kartei checks P14_0803/0a31/09c7/0970/0900 + list line P14_010f', t_checks, max(3, NCASES // 10)),
                        ('Kartei toggle P14_12b2 / Done P14_15ce', t_toggle, max(3, NCASES // 10)),
                        ('Einsatz transfer   P13_2407', t_transfer, NCASES)):
        ok = all(fn(s) for s in range(n))
        allok &= report(name, ok, n)
    print('ALL OK' if allok else 'SOME DIFFERENCES')
