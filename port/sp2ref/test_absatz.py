"""Differential tests of sp2ref/absatz.py against SP2.EXE in the emulator.
usage: python3 -I sp2ref/test_absatz.py   (from $S/port)"""
import sys, os, shutil, tempfile, struct, random
HERE = os.path.dirname(os.path.abspath(__file__)); PORT = os.path.join(HERE, '..')
sys.path.insert(0, PORT); sys.path.insert(0, os.path.join(PORT, 're')); sys.path.insert(0, HERE)
import sp2emu, r48
from r48 import R, to_bytes, from_bytes
import absatz as A

BASE = os.path.join(PORT, '..', 'run', 'base')

def fresh(u=1):
    d = tempfile.mkdtemp(); shutil.copytree(BASE, d + '/g')
    return d + '/g', sp2emu.sp2(d + '/g', u)

def far(e, a):
    o, s = struct.unpack('<HH', e.rbytes(e.ds, a, 4)); return s, o

def mafo_case(gd, e, label, mutate=None):
    e.call(11, 0x3e42, [])                       # GetMem greennam buffer -> G_3b26
    e.call(17, 0x0044, [0, 0])                   # GetMem the three tables (self unused except msg)
    self_seg, self_off = e.alloc(0x80)
    period = e.r16(e.ds, 0x9cb6); n = e.r8(e.ds, 0x9cb5); u = e.r16(e.ds, 0x9cb3)
    if mutate: mutate(gd, e)
    n = e.r8(e.ds, 0x9cb5)
    t = [far(e, a) for a in (0x3a9a, 0x3a9e, 0x3aa2)]
    pre = [bytearray(e.rbytes(s, o, n_)) for (s, o), n_ in zip(t, (A.T1_SIZE, A.T2_SIZE, A.T3_SIZE))]
    e.call(17, 0x0e73, [0, self_seg, self_off])
    post = [e.rbytes(s, o, n_) for (s, o), n_ in zip(t, (A.T1_SIZE, A.T2_SIZE, A.T3_SIZE))]
    cannes_emu = e.r16(self_seg, self_off + 0x4d)
    rec = A.read_greennam(os.path.join(gd, 'ARBDAT'), u, period)
    vol = [from_bytes(e.rbytes(e.ds, 0x94e1 + 32 * k, 6)) for k in range(1, 5)]
    p1, p2, p3, cannes = A.mafo_tables(rec, n, vol, *pre)
    ok = True
    for name, a, b in (('T1', post[0], p1), ('T2', post[1], p2), ('T3', post[2], p3)):
        if bytes(a) != bytes(b):
            ok = False
            diffs = [i for i in range(len(a)) if a[i] != b[i]]
            print('  %s differs at %d bytes, first offsets %s' % (name, len(diffs), [hex(x) for x in diffs[:8]]))
    if cannes != cannes_emu: ok = False; print('  cannes', cannes, 'emu', cannes_emu)
    print('mafo %-28s %s (n=%d, period=%d, cannes=%d)' % (label, 'OK, identical' if ok else 'DIFF', n, period, cannes))
    return ok, A.mafo_report(rec, n, vol, max(u, 1))

def mut_random(seed, n_override=None):
    def f(gd, e):
        rnd = random.Random(seed)
        if n_override: e.mu.mem_write(e.ds * 16 + 0x9cb5, bytes([n_override]))
        n = e.r8(e.ds, 0x9cb5); period = e.r16(e.ds, 0x9cb6); u = e.r16(e.ds, 0x9cb3)
        path = [os.path.join(gd, 'ARBDAT', x) for x in os.listdir(os.path.join(gd, 'ARBDAT')) if x.lower() == 'greennam.%d' % u][0]
        data = bytearray(open(path, 'rb').read()); b = period * A.GREEN_RS
        G = A.Buf(data, b)
        for t in range(1, n + 1):
            for p in range(1, 4):
                o = t * 18 + p * 6
                G.setr(o - 0x18, R(rnd.choice([0, rnd.uniform(1, 400)])))
                G.setr(o + 0x150, R(float(rnd.randint(0, 90000))))
                for oo in (0x858, 0xf60, 0x2b8):
                    G.setr(o + oo, R(rnd.choice([0.0, rnd.uniform(0, 300000)])))
                struct.pack_into('<i', data, b + t * 12 + p * 4 + 0x1ea4, rnd.choice([0, rnd.randint(0, 100000)]))
            data[b + t + 0x16f7] = rnd.choice([0, 0, 1])
            for k in range(6): G.setr(t * 36 + 0x16e8 + 6 * k, R(float(rnd.randint(0, 40))))
            for oo in (0x2916, 0x298e, 0x2a06): G.setr(t * 6 + oo, R(rnd.uniform(-5e6, 5e6)))
            for k in range(1, 5): struct.pack_into('<i', data, b + t * 56 + k * 14 + 0x1a18, rnd.randint(0, 900000))
        open(path, 'wb').write(data)
        for k in range(1, 5): e.wbytes(e.ds, 0x94e1 + 32 * k, to_bytes(R(rnd.uniform(0, 3e6))))
    return f

if __name__ == '__main__':
    allok = True
    gd, e = fresh(1); ok, rep = mafo_case(gd, e, 'base game, company 1'); allok &= ok
    import json; print(json.dumps(rep, indent=None)[:1500])
    gd, e = fresh(2); ok, _ = mafo_case(gd, e, 'base game, company 2'); allok &= ok
    for s in range(1, 9):
        gd, e = fresh(1 + s % 2); ok, _ = mafo_case(gd, e, 'random greennam seed %d' % s, mut_random(s)); allok &= ok
    for s, nn in ((11, 9), (12, 15), (13, 20)):
        gd, e = fresh(1); ok, _ = mafo_case(gd, e, 'random, %d companies' % nn, mut_random(s, nn)); allok &= ok
    print('ALL OK' if allok else 'FAILURES')


# ============================================================================ pie-chart windows
import le1emu
le1emu.IMPORTS.update({('GDI', 33): ('TextOut', 12, 1), ('USER', 69): ('SetCursor', 2, 0),
                       ('GDI', 56): ('CreateFont', 30, 1), ('GDI', 45): ('SelectObject', 4, 1),
                       ('GDI', 69): ('DeleteObject', 2, 1)})

def obj_put(e, sg, o, W):
    def wr(off, v): e.wbytes(sg, o + off, to_bytes(v))
    def ww(off, v): e.w16(sg, o + off, v)
    ww(4, 1); ww(0x1e9, 10); ww(0x1eb, 150); wr(0x1ed, W.ref); wr(0x1f3, A.C_MAXREF); wr(0x1fb, W.scale)
    e.wbytes(sg, o + 0x207, bytes([W.down])); ww(0x208, W.handle); ww(0x20a, W.pie)
    for p in (1, 2, 3):
        P = W.pies[p]; r = o + p * 72 - 3
        for i, v in ((0, P.x), (2, P.y), (4, P.w), (6, P.h)): e.w16(sg, r + i, v)
        e.wbytes(sg, r + 8, struct.pack('<ii', P.cx, P.cy)); e.wbytes(sg, r + 0x10, to_bytes(P.rx)); e.wbytes(sg, r + 0x16, to_bytes(P.ry))
        for k in (1, 2, 3): e.w16(sg, r + 0x1a + 2 * k, P.hx[k]); e.w16(sg, r + 0x20 + 2 * k, P.hy[k])
        e.wbytes(sg, r + 0x28, to_bytes(P.budget))
        for k in (1, 2, 3): e.wbytes(sg, r + 0x28 + 6 * k, to_bytes(P.s[k]))
        for i, v in ((0x40, P.x - 30), (0x42, P.y - 30), (0x44, P.x + 180), (0x46, P.y + 180)): e.w16(sg, r + i, v)

def obj_get(e, sg, o):
    rr = lambda off: from_bytes(e.rbytes(sg, o + off, 6))
    out = {'ref': rr(0x1ed), 'scale': rr(0x1fb), 'handle': e.r16(sg, o + 0x208), 'pie': e.r16(sg, o + 0x20a)}
    for p in (1, 2, 3):
        r = p * 72 - 3
        out[p] = (e.r16(sg, o + r + 4), e.r16(sg, o + r + 6), rr(r + 0x28), rr(r + 0x2e), rr(r + 0x34), rr(r + 0x3a))
    return out

def port_get(W):
    out = {'ref': W.ref, 'scale': W.scale, 'handle': W.handle, 'pie': W.pie}
    for p in (1, 2, 3):
        P = W.pies[p]; out[p] = (P.w & 0xffff, P.h & 0xffff, P.budget, P.s[1], P.s[2], P.s[3])
    return out

def same(a, b):
    def norm(x):
        if isinstance(x, tuple): return tuple(norm(y) for y in x)
        if isinstance(x, float): return to_bytes(x)
        return x
    return {k: norm(v) for k, v in a.items()} == {k: norm(v) for k, v in b.items()}

def rnd_window(rnd):
    b = [rnd.choice([0.0, rnd.uniform(0, 30000), rnd.uniform(0, 400000), float(rnd.randint(0, 300) * 1000)]) for _ in range(3)]
    sp = []
    for _ in range(3):
        a = rnd.randint(0, 100); c = rnd.randint(0, 100 - a); sp.append((a, c, 100 - a - c))
    return A.PieWindow(b, sp), b, sp

def pie_tests(n=300):
    gd, e = fresh(1)
    sg, o = e.alloc(0x240); ms, mo = e.alloc(16); hs, ho = e.alloc(4)
    e.wbytes(e.segbase[18], 0x22f5, b'\xca\x06\x00')      # P18_22f5 (close window) -> retf 6
    rnd = random.Random(7); bad = {}
    def chk(name, Wp):
        if not same(obj_get(e, sg, o), port_get(Wp)):
            bad[name] = bad.get(name, 0) + 1
            if bad[name] <= 2: print('  DIFF', name, obj_get(e, sg, o), port_get(Wp))
    cnt = {}
    for it in range(n):
        W, b, sp = rnd_window(rnd); W.paint()
        # 1. constructor arithmetic + P18_006a + P18_00e9 + P18_01a6 (paint labels)
        obj_put(e, sg, o, W); e.call(18, 0x006a, [sg, o]); e.call(18, 0x00e9, [sg, o])
        for p in (1, 2, 3): e.call(18, 0x01a6, [hs, ho, p, sg, o])
        W2 = A.PieWindow(b, sp); W2.paint(); W2.update_scale(); W2.update_diameters()
        for p in (1, 2, 3): W2.label(p)
        chk('scale/diameter/label', W2); cnt['scale/diameter/label'] = cnt.get('scale/diameter/label', 0) + 1
        # 2. button down (hit test)
        W, b, sp = rnd_window(rnd); W.paint()
        p = rnd.randint(1, 3); k = rnd.randint(1, 3); P = W.pies[p]
        mx = A._sw(P.hx[k]) + (5 if k == 3 else 0) + rnd.randint(-12, 12); my = A._sw(P.hy[k]) + rnd.randint(-12, 12)
        obj_put(e, sg, o, W); e.w16(ms, mo + 6, mx); e.w16(ms, mo + 8, my)
        e.call(18, 0x1271, [ms, mo, sg, o]); W.button_down(mx, my)
        chk('button down', W); cnt['button down'] = cnt.get('button down', 0) + 1
        # 3. drag: resize or split
        W, b, sp = rnd_window(rnd); W.paint()
        W.down = 1; W.pie = rnd.randint(1, 3); W.handle = rnd.choice([1, 2, 3, 3])
        P = W.pies[W.pie]
        if W.handle == 3:
            mx = P.x + rnd.choice([rnd.randint(-20, 200), rnd.randint(148, 168)]); my = P.y
        else:
            ang = rnd.uniform(0, 2 * 3.14159); mx = int(P.cx + float(P.rx) * __import__('math').cos(ang)) + rnd.randint(-9, 9)
            my = int(P.cy - float(P.ry) * __import__('math').sin(ang)) + rnd.randint(-9, 9)
        obj_put(e, sg, o, W); e.w16(ms, mo + 6, mx & 0xffff); e.w16(ms, mo + 8, my & 0xffff)
        e.call(18, 0x1462, [ms, mo, sg, o]); W.mouse_move(mx & 0xffff, my & 0xffff)
        nm = 'drag resize' if W.handle == 3 else 'drag split'
        chk(nm, W); cnt[nm] = cnt.get(nm, 0) + 1
        # 4. OK write-back into a fake company record area
        W, b, sp = rnd_window(rnd); W.paint()
        us, uo = e.alloc(128)
        obj_put(e, sg, o, W)
        for i, off in enumerate((0x20c, 0x210, 0x214, 0x218)): e.wbytes(sg, o + off, struct.pack('<HH', uo + i * 24, us))
        e.call(18, 0x2369, [ms, mo, sg, o])
        budgets, splits = W.ok()
        got_b = [from_bytes(e.rbytes(us, uo + 6 * i, 6)) for i in range(3)]
        got_s = [tuple(struct.unpack('<h', e.rbytes(us, uo + 24 * (k + 1) + 2 * i, 2))[0] for k in range(3)) for i in range(3)]
        cnt['OK write-back'] = cnt.get('OK write-back', 0) + 1
        if [to_bytes(x) for x in got_b] != [to_bytes(x) for x in budgets] or got_s != [tuple(s) for s in splits]:
            bad['OK write-back'] = bad.get('OK write-back', 0) + 1
            if bad['OK write-back'] <= 2: print('  DIFF ok', got_b, budgets, got_s, splits)
    for k in cnt: print('pie %-22s %4d cases  %s' % (k, cnt[k], 'OK, identical' if k not in bad else '%d DIFF' % bad[k]))
    return not bad

if __name__ == '__main__':
    print('ALL PIE OK' if pie_tests() else 'PIE FAILURES')


# ============================================================================ paint geometry, Sqrt/Sin/Cos
le1emu.IMPORTS.update({('GDI', 19): ('LineTo', 6, 1), ('GDI', 20): ('MoveTo', 6, 0), ('GDI', 23): ('Arc', 18, 1),
    ('GDI', 26): ('Pie', 18, 1), ('GDI', 27): ('Rectangle', 10, 1), ('GDI', 36): ('Polygon', 8, 1), ('GDI', 61): ('CreatePen', 8, 1),
    ('GDI', 66): ('CreateSolidBrush', 4, 1), ('GDI', 83): ('GetPixel', 6, 0), ('GDI', 372): ('ExtFloodFill', 12, 1),
    ('GDI', 360): ('CreatePalette', 4, 1), ('USER', 282): ('SelectPalette', 6, 1), ('USER', 283): ('RealizePalette', 2, 0)})

def paint_test(N=150):
    gd, e = fresh(1); sg, o = e.alloc(0x240)
    rnd = random.Random(11); bad = 0
    for it in range(N):
        W, b, sp = rnd_window(rnd)
        obj_put(e, sg, o, W); e.call(18, 0x033d, [1, sg, o]); W.paint()
        for p in (1, 2, 3):
            r = o + p * 72 - 3; P = W.pies[p]
            emu = ([e.r16(sg, r + 0x1a + 2 * k) for k in (1, 2, 3)], [e.r16(sg, r + 0x20 + 2 * k) for k in (1, 2, 3)],
                   struct.unpack('<ii', e.rbytes(sg, r + 8, 8)), e.rbytes(sg, r + 0x10, 12), e.rbytes(sg, r + 0x28, 6))
            mine = (P.hx[1:], P.hy[1:], (P.cx, P.cy), to_bytes(P.rx) + to_bytes(P.ry), to_bytes(P.budget))
            if emu != mine:
                bad += 1
                if bad < 4: print('  DIFF', p, emu, mine)
    print('pie paint geometry (P18_033d) %d windows: %s' % (N, 'OK, identical' if not bad else '%d DIFF' % bad))
    return not bad

def rtl_test(N=3000):
    import rtlemu, math
    rt = rtlemu.RTL(); rnd = random.Random(3); bad = 0
    for i in range(N):
        x = r48.q(rnd.choice([rnd.uniform(-7, 7), rnd.uniform(-100, 100), rnd.uniform(0, 1e12), rnd.uniform(0, 1e-3), float(rnd.randint(-10, 10)) * math.pi / 2]))
        w = struct.unpack('<HHH', to_bytes(x))
        for off, f in ((0x197e, A.sin48), (0x196b, A.cos48), (0x190c, A.sqrt48)):
            if off == 0x190c and x < 0: continue
            r = rt.call(off, dict(ax=w[0], bx=w[1], dx=w[2]))
            if struct.pack('<HHH', r['ax'], r['bx'], r['dx']) != to_bytes(f(x)): bad += 1
    print('RTL Sin/Cos/Sqrt %d values each: %s' % (N, 'OK, identical' if not bad else '%d DIFF' % bad))
    return not bad

if __name__ == '__main__':
    print('ALL PAINT/RTL OK' if paint_test() & rtl_test() else 'PAINT/RTL FAILURES')


# ============================================================================ Preispolitik transfer buffer
def preis_test():
    gd, e = fresh(1)
    k = e.r16(e.ds, 0x9fa6 + 2); U = 0x457b + k * 3263; U5 = 0x8536
    sg, o = e.alloc(0x100)
    e.call(16, 0x32ca, [sg, o])                       # load transfer buffer from the records
    L = lambda b: struct.unpack('<i', e.rbytes(*b, 4))[0]
    ok = True
    for p in (1, 2, 3):
        exp = (struct.unpack('<i', e.rbytes(e.ds, U5 + 0x6ae + 4 * p, 4))[0], struct.unpack('<i', e.rbytes(e.ds, U5 + 0x676 + 8 * p, 4))[0],
               e.rbytes(e.ds, U5 + 0xa02 + 6 * p, 6), struct.unpack('<i', e.rbytes(e.ds, U + 0x67a + 8 * p, 4))[0],
               struct.unpack('<i', e.rbytes(e.ds, U + 0xa16 + 4 * p, 4))[0], e.rbytes(e.ds, U + 0xa02 + 6 * p, 6))
        got = (L((sg, o + 0x22 + 4 * p)), L((sg, o + 0x2e + 4 * p)), e.rbytes(sg, o + 0x38 + 6 * p, 6), L((sg, o + 0x4c + 4 * p)),
               L((sg, o + 0x58 + 4 * p)), e.rbytes(sg, o + 0x62 + 6 * p, 6))
        ok &= exp == got
    # write back: new plan / price into the edited alternative only
    for p in (1, 2, 3):
        e.wbytes(sg, o + 0x58 + 4 * p, struct.pack('<i', 1000 * p + 7)); e.wbytes(sg, o + 0x62 + 6 * p, to_bytes(R(12.5 * p)))
    before5 = e.rbytes(e.ds, U5, 3263)
    e.call(16, 0x3530, [sg, o])
    for p in (1, 2, 3):
        ok &= struct.unpack('<i', e.rbytes(e.ds, U + 0xa16 + 4 * p, 4))[0] == 1000 * p + 7
        ok &= from_bytes(e.rbytes(e.ds, U + 0xa02 + 6 * p, 6)) == 12.5 * p
    ok &= e.rbytes(e.ds, U5, 3263) == before5
    print('Preispolitik transfer buffer (P16_32ca / P16_3530):', 'OK, as specified' if ok else 'DIFF')
    return ok

if __name__ == '__main__':
    print('ALL PREIS OK' if preis_test() else 'PREIS FAILURES')
