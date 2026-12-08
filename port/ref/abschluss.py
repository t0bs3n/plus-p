"""Annual accounts, statistics and reports at the end of the period (segments 15, 1, 2, 3, 5, 18, 20).
Faithful port, see ref/__init__.py and abschluss_NOTES.md."""
from bprt import *
from . import P

NU = 0xa551
PERIOD = 0xa552
PATH = 0xa56b
U_PTR = 0xa768
UOLD_PTR = 0xa7b8
GREEN = 0x43c2       # ^greenname record (0x2a84 bytes)
GREEN_F = 0x4342     # file of greenname records
RS_GREEN = 0x2a84


def _cp(dst, doff, src, soff, n=6):
    dst.put_bytes(doff, src.bytes_at(soff, n))

def _zero(dst, doff, n=6):
    dst.put_bytes(doff, b'\0' * n)

def _green(m):
    """the greenname record buffer G_43c2^ (allocated by P15_48d2 at program start). The test harness
    never runs that allocation, so the original works through a nil pointer (linear address 0 in the
    emulator); the port then uses a private scratch block for segment 0, dropped again by
    _green_done() at the end of the procedure (every user reads a record into it before use)."""
    ptr = m.G.p[GREEN]
    if ptr[0] not in m.segs:
        m.segs[ptr[0]] = bytearray(0x10000)
    return m.at(ptr)

def _green_done(m):
    if m.G.p[GREEN][0] == 0:
        m.segs.pop(0, None)

def _U(m, u): return m.at(m.G.p[U_PTR + u * 4])
def _UO(m, u): return m.at(m.G.p[UOLD_PTR + u * 4])

def _writers(m, F):
    """Write(F, ...) helpers for the report text file F"""
    def ws(t, w=0):
        m.w_str(F, t.encode('cp437') if isinstance(t, str) else t, w)
    def wl():
        m.w_ln(F)
    def wc(c, w=0):
        m.w_char(F, c, w)
    def wr(x, w, d):
        m.w_real(F, x, w, d)
    def wlong(v, w=0):
        m.w_long(F, v, w)
    return ws, wl, wc, wr, wlong


# ====================================================================== seg15: greenname statistics file
def P15_27ce(m, *link):
    """near: zero the statistics entries of every company that went bankrupt in the previous period"""
    G = m.G
    Gr = _green(m)
    n = G.b[NU]
    if n < 1: return
    G.b[0x44ca] = 1
    while True:
        u = G.b[0x44ca]
        if _UO(m, u).b[0xcb2] == 1:
            for p in range(1, 4):
                b = u * 18 + p * 6
                for o in (-0x18, 0x150, 0x858):
                    _zero(Gr, b + o)
                _zero(Gr, u * 6 + 0x167a)
                Gr.b[u + 0x16f7] = 0
                for o in (0x9c0, 0xb28, 0xc90, 0xdf8, 0xf60, 0x10c8, 0x1230, 0x1398, 0x1500,
                          0x2b8, 0x420, 0x588, 0x6f0, 0x2364, 0x24cc):
                    _zero(Gr, b + o)
            for o in (0x2646, 0x26be, 0x2736, 0x27ae, 0x2826, 0x289e, 0x2916, 0x298e, 0x2a06):
                _zero(Gr, u * 6 + o)
            _zero(Gr, u * 36 + 0x16e8, 36)
            _zero(Gr, u * 6 + 0x19d6)
            G.b[0x44c9] = 1
            while True:
                _zero(Gr, u * 12 + G.b[0x44c9] * 4 + 0x1ea4, 4)
                if G.b[0x44c9] == 3: break
                G.b[0x44c9] = G.b[0x44c9] + 1
        if G.b[0x44ca] == n: break
        G.b[0x44ca] = G.b[0x44ca] + 1


def P15_30cc(m, hwnd):
    """append this period's market statistics record (prices, sales, stocks, P&L figures of all
    companies, raw material prices) to the file 'greenname'"""
    G = m.G
    name = G.s[PATH] + b'greenname'
    P.file_exists(m, name, 1, hwnd)
    m.assign(GREEN_F, name)
    m.reset(GREEN_F, RS_GREEN)
    while not m.eof(GREEN_F):
        m.read_rec(GREEN_F, _green(m))
    Gr = _green(m)
    n = G.b[NU]
    if n >= 1:
        G.b[0x44ca] = 1
        while True:
            u = G.b[0x44ca]
            _zero(Gr, u * 6 + 0x2a06)
            P.P2_3abd(m, hwnd, u)
            U = _U(m, u)
            G.b[0x44cb] = 1
            while True:
                p = G.b[0x44cb]
                b = u * 18 + p * 6
                _cp(Gr, b - 0x18, U, p * 6 + 0xa02)            # realised price
                Gr.r[b + 0x150] = R(U.l[p * 4 + 0x6ae])         # sales quantity
                _cp(Gr, b + 0x858, U, p * 6 + 0xa32)
                _cp(Gr, b + 0xf60, U, p * 6 + 0xa71)
                _cp(Gr, b + 0x2b8, U, p * 6 + 0xaad)
                Gr.r[u * 6 + 0x167a] = R(U.w[0xa75])
                Gr.b[u + 0x16f7] = U.b[0xa5c]
                Gr.r[b + 0x9c0] = (R(U.w[p * 2 + 0xa5b]) / 100) * Gr.r[b + 0x858]
                Gr.r[b + 0xb28] = (R(U.w[p * 2 + 0xa61]) / 100) * Gr.r[b + 0x858]
                Gr.r[b + 0xc90] = (R(U.w[p * 2 + 0xa67]) / 100) * Gr.r[b + 0x858]
                Gr.r[b + 0xdf8] = R(U.w[p * 2 + 0xa6d])
                Gr.r[b + 0x10c8] = (R(U.w[p * 2 + 0xa99]) / 100) * Gr.r[b + 0xf60]
                Gr.r[b + 0x1230] = (R(U.w[p * 2 + 0xa9f]) / 100) * Gr.r[b + 0xf60]
                Gr.r[b + 0x1398] = R(U.w[p * 2 + 0xaa5])
                Gr.r[b + 0x1500] = (R(U.w[p * 2 + 0xaab]) / 100) * Gr.r[b + 0xf60]
                Gr.r[b + 0x420] = (R(U.w[p * 2 + 0xad5]) / 100) * Gr.r[b + 0x2b8]
                Gr.r[b + 0x588] = (R(U.w[p * 2 + 0xadb]) / 100) * Gr.r[b + 0x2b8]
                Gr.r[b + 0x6f0] = (R(U.w[p * 2 + 0xae1]) / 100) * Gr.r[b + 0x2b8]
                Gr.r[u * 6 + 0x2a06] = Gr.r[u * 6 + 0x2a06] + (R(U.l[p * 4 + 0x6ae]) * U.r[p * 6 + 0xa02])
                _cp(Gr, u * 12 + p * 4 + 0x1ea4, U, p * 4 + 0x6e6, 4)
                _cp(Gr, b + 0x2364, G, p * 6 + 0x46e9)
                _cp(Gr, b + 0x24cc, G, p * 6 + 0x45ce)
                if p == 3: break
                G.b[0x44cb] = p + 1
            for k in range(6):
                Gr.r[u * 36 + 0x16e8 + k * 6] = R(U.w[0x8e6 + k * 2])
            _cp(Gr, u * 6 + 0x19d6, U, 0x9fa)
            for o, s in ((0x2646, 0x45e6), (0x26be, 0x45ec), (0x2736, 0x45f2), (0x27ae, 0x45f8),
                         (0x2826, 0x45fe), (0x289e, 0x460a)):
                _cp(Gr, u * 6 + o, G, s)
            Gr.r[u * 6 + 0x2916] = (G.r[0x465f] + G.r[0x46d7]) - G.r[0x4665]
            Gr.r[u * 6 + 0x298e] = U.r[0xbf7] - G.r[0x46d1]
            G.b[0x44c9] = 1
            while True:
                k = G.b[0x44c9]
                d = u * 56 + k * 14
                _cp(Gr, d + 0x1a0e, U, k * 26 + 0x5ec)
                _cp(Gr, d + 0x1a14, U, k * 26 + 0x5e8, 4)
                _cp(Gr, d + 0x1a18, U, k * 26 + 0x5d8, 4)
                _cp(Gr, u * 24 + k * 6 + 0x1f86, U, k * 6 + 0x878)
                _cp(Gr, u * 24 + k * 6 + 0x2166, U, k * 6 + 0x860)
                if k == 4: break
                G.b[0x44c9] = k + 1
            if u == n: break
            G.b[0x44ca] = u + 1
    for k in range(1, 5):
        G.b[0x44c9] = k
        _cp(Gr, k * 6 + 0x235e, G, 0x9d8d + k * 32)
    P15_27ce(m)
    m.write_rec(GREEN_F, _green(m))
    m.close(GREEN_F)
    _green_done(m)


def P15_47a1(m):
    """copy 'greennam' to 'greennam.<k>' for k = 0..number of companies (one copy per viewer)"""
    G = m.G
    n = G.b[NU]
    G.b[0x44ca] = 0
    while True:
        k = G.b[0x44ca]
        m.assign(GREEN_F, G.s[PATH] + b'greennam')
        f = m.local_file()
        m.assign(f, G.s[PATH] + b'greennam.' + StrL(k)[:2])
        m.reset(GREEN_F, RS_GREEN)
        m.rewrite(f, RS_GREEN)
        while not m.eof(GREEN_F):
            m.read_rec(GREEN_F, _green(m))
            m.write_rec(f, _green(m))
        m.close(f)
        m.close(GREEN_F)
        if k == n: break
        G.b[0x44ca] = k + 1
    _green_done(m)


# ====================================================================== seg01: personnel files of bankrupt companies, end_um.dat
def P1_2f51(m, sseg, soff):
    """'Network Error, Fortschreibung Abbruch' message (UI only)"""
    return 0


def P1_2fdb(m, per):
    """append the personnel record G_52a3 to PERSDAT\\A_P<per>.DAT (labour market pool)"""
    G = m.G
    name = (G.s[PATH] + b'PERSDAT\\A_P' + StrL(per)[:80] + b'.DAT')[:80]
    m.assign(0x5223, name)
    m.reset(0x5223, 95)
    if m.ioresult() != 0:
        P1_2f51(m, 0, 0)
        return
    n = sx16(m.filesize(0x5223))
    m.seek(0x5223, n - 1)
    buf = View(bytearray(95))
    m.read_rec(0x5223, buf)
    m.write_rec(0x5223, G, 0x52a3)
    m.close(0x5223)


def P1_3115(m):
    """bankrupt companies: the first 10 staff records of next period's PERSDAT\\MU<u>_P<t+1>.DAT
    become placeholder 'KONKURS' records, the others are released to the labour market (A_P file);
    the file is cut to 10 records"""
    G = m.G
    n = G.b[NU]
    if n < 1: return
    G.w[0xa54f] = 1
    while True:
        u = G.w[0xa54f]
        if _U(m, u).b[0xcb2] != 0:
            per = G.w[PERIOD] + 1
            name = (G.s[PATH] + b'PERSDAT\\MU' + StrL(u)[:80] + b'_P')[:80]
            name = (name + StrL(per)[:80] + b'.DAT')[:80]
            m.assign(0x5302, name)
            m.reset(0x5302, 95)
            if m.ioresult() == 0:
                cnt = sx16(m.filesize(0x5302))
                if cnt >= 1:
                    k = 1
                    while True:
                        m.seek(0x5302, k - 1)
                        m.read_rec(0x5302, G, 0x52a3)
                        if k <= 10:
                            G.setstr(0x52a7, 15, b'KONKURS')
                            G.w[0x52b8] = 142; G.w[0x52ba] = 0; G.w[0x52bc] = 0x1c40
                            G.w[0x52c5] = 0
                            G.b[0x52b7] = 0
                            m.seek(0x5302, k - 1)
                            m.write_rec(0x5302, G, 0x52a3)
                        else:
                            P1_2fdb(m, per)
                        if k == cnt: break
                        k += 1
                if m.filesize(0x5302) > 10:
                    m.seek(0x5302, 10)
                    m.truncate(0x5302)
                else:
                    m.seek(0x5302, m.filesize(0x5302))
                    m.truncate(0x5302)
                m.close(0x5302)
        if u == n: break
        G.w[0xa54f] = u + 1


def P1_359d(m):
    """write fin\\end_um.dat (each company's sales figure word for its chosen alternative) and
    delete the per-alternative files fin\\ums<u>_<k>.idt"""
    G = m.G
    L = m.frame(0x30a)
    try:
        f = m.local_file()
        m.assign(f, G.s[PATH] + b'fin\\end_um.dat')
        m.rewrite(f, 2)
        n = G.b[NU]
        for u in range(1, n + 1):
            P.P1_34c9(m, *L.ptr(-0x108), u, G.w[0xa842 + u * 2])
            m.write_rec(f, L, -0x108)
        m.close(f)
        for u in range(1, n + 1):
            for k in range(1, 5):
                g = m.local_file()
                m.assign(g, G.s[PATH] + b'fin\\ums' + StrL(u) + b'_' + StrL(k) + b'.idt')
                m.erase(g)
                m.ioresult()
    finally:
        m.leave(L)


# ====================================================================== seg02
def P2_0720(m, *link):
    """near: reset the decision fields (purchases, orders, production plan) of bankrupt companies"""
    G = m.G
    n = G.b[NU]
    for u in range(1, n + 1):
        U = _U(m, u)
        if U.b[0xcb2] == 0: continue
        for k in range(1, 5):
            _cp(U, k * 26 + 0x5ec, G, 0x9d87 + k * 32)
            _zero(U, k * 26 + 0x5d8, 4)
            U.b[k + 0x6a9] = 0
            U.b[k + 0x6a1] = 0
            _zero(U, k * 4 + 0x6ba, 4)
        for k in range(1, 4):
            _zero(U, k * 12 + 0x64e, 12)
            _zero(U, k * 8 + 0x676, 8)
            _zero(U, k * 4 + 0x692, 4)
        U.b[0x6b1] = 0


def P2_0a5d(m, *link):
    """near: append the personnel report PBER_<u>.TXT to the result report BER_<u>.TXT and delete it"""
    G = m.G
    n = G.b[NU]
    for u in range(1, n + 1):
        s = StrL(u)[:80]
        n1 = (G.s[PATH] + b'BER_' + s + b'.TXT')[:80]
        n2 = (G.s[PATH] + b'PBER_' + s + b'.TXT')[:80]
        fo = m.local_file(); fi = m.local_file()
        m.assign(fo, n1)
        m.assign(fi, n2)
        m.reset_text(fi)
        if m.ioresult() != 0:
            return
        m.append_text(fo)
        if m.ioresult() != 0:
            m.rewrite_text(fo)
        while not m.eof_text(fi):
            line = m.read_str(fi, 80)
            m.readln(fi)
            m.w_str(fo, line)
            m.w_ln(fo)
        m.close(fi)
        m.erase(fi)
        m.close(fo)


def P2_3d9d(m):
    """archive the statistics file: copy fin.dat to fin\\fin<period>.dat"""
    G = m.G
    P.P2_3a73(m)
    m.assign(0x4a92, G.s[PATH] + b'fin.dat')
    f = m.local_file()
    m.assign(f, G.s[PATH] + b'fin\\fin' + StrL(G.w[PERIOD])[:4] + b'.dat')
    m.reset(0x4a92, 739)
    m.rewrite(f, 739)
    while not m.eof(0x4a92):
        m.read_rec(0x4a92, G, 0x44cc)
        m.write_rec(f, G, 0x44cc)
    m.close(0x4a92)
    m.close(f)


# ====================================================================== seg05
def P5_3717(m):
    """reset sonderz.dat (special payments) to 20 zero entries"""
    G = m.G
    f = m.local_file()
    m.assign(f, G.s[PATH] + b'sonderz.dat')
    m.rewrite(f, 6)
    z = View(bytearray(6))
    for k in range(1, 21):
        m.write_rec(f, z)
    m.close(f)


# ====================================================================== seg18
def P18_2c51(m, hwnd, u, pseg, poff):
    """bankruptcy: mark company u as status 3 (bankrupt) in working.dat (one byte per company)"""
    path = m.at((pseg, poff)).s[0]
    name = path + b'working.dat'
    if not P.file_exists(m, name, 1, hwnd):
        return
    f = m.local_file()
    buf = View(bytearray(20))
    m.assign(f, name)
    m.reset(f, 20)
    m.read_rec(f, buf)
    buf.b[(u & 0xff) - 1] = 3
    m.reset(f, 20)
    m.write_rec(f, buf)
    m.close(f)


# ====================================================================== seg20
def P20_018b(m):
    """free the company records (current and previous period)"""
    G = m.G
    n = G.b[NU]
    for u in range(1, n + 1):
        m.freemem(G.p[U_PTR + u * 4], 0xcbf)
    for u in range(1, n + 1):
        m.freemem(G.p[UOLD_PTR + u * 4], 0xcbf)


def P20_10fb(m, hwnd):
    """prepare next period's decision file u_<u>_temp.dat: 4 alternatives (copies of the final record
    with purchase/order fields cleared) followed by the unchanged record"""
    G = m.G
    P.P6_3ea5(m, m.ds_seg, 0x261c, 20)
    n = G.b[NU]
    for u in range(1, n + 1):
        G.setstr(0x9b91, 255, StrL(u))
        m.assign(0x9a91, G.s[PATH] + b'u_' + G.s[0x9b91] + b'.udt')
        m.reset(0x9a91, 0xcbf)
        m.seek(0x9a91, m.filesize(0x9a91) - 1)
        m.read_rec(0x9a91, G, 0x5ad6)
        m.close(0x9a91)
        m.assign(0x9a91, G.s[PATH] + b'u_' + G.s[0x9b91] + b'_temp.dat')
        m.rewrite(0x9a91, 0xcbf)
        G.put_bytes(0x6795, G.bytes_at(0x5ad6, 0xcbf))
        for k in range(1, 5): G.b[0x617f + k] = 0
        for k in range(1, 4): _zero(G, 0x6168 + k * 4, 4)
        for k in range(1, 5):
            m.write_rec(0x9a91, G, 0x5ad6)
        m.write_rec(0x9a91, G, 0x6795)
        m.close(0x9a91)


def P20_0b2b(m, hwnd):
    """archive the environment: append env.tmp's current record to env.edt, make it also the
    'previous' environment and rewrite env.tmp"""
    G = m.G
    m.assign(0xa44f, G.s[PATH] + b'env.tmp')
    if P.P18_28c9(m, hwnd, 1): return
    m.reset(0xa44f, 991)
    if P.P18_28c9(m, hwnd, 1): return
    m.read_rec(0xa44f, G, 0x9c91)
    if P.P18_28c9(m, hwnd, 1): m.close(0xa44f); return
    m.close(0xa44f)
    m.assign(0xa44f, G.s[PATH] + b'env.edt')
    if P.P18_28c9(m, hwnd, 1): return
    m.reset(0xa44f, 991)
    if P.P18_28c9(m, hwnd, 1): return
    m.seek(0xa44f, m.filesize(0xa44f))
    if P.P18_28c9(m, hwnd, 1): m.close(0xa44f); return
    m.write_rec(0xa44f, G, 0x9c91)
    if P.P18_28c9(m, hwnd, 1): m.close(0xa44f); return
    m.close(0xa44f)
    G.put_bytes(0xa070, G.bytes_at(0x9c91, 991))
    P.P20_0a31(m, hwnd)


# ====================================================================== seg03: Jahresabschluss report
def P3_1240(m, link):
    """near (nested in P3_7b94): annual accounts of company G_2dd7 into its report ber_<u>.txt:
    opening balance sheet (Aktiva/Passiva, current vs previous period), profit and loss account
    (Gesamtkostenverfahren), tax computation with loss carry-forward, and the unit cost sheet"""
    # frame at the original position (P3_7b94 -> P3_7b2b -> P3_1240: bp = parent bp - 0x311), so that
    # the uninitialised tax figure reads the same stale stack bytes as the original
    sp0 = m.sp
    m.sp = link - 0x311 + 4
    L = m.frame(0x517)
    try:
        _P3_1240(m, link, L)
    finally:
        m.leave(L); m.sp = sp0


def _P3_1240(m, link, L):
    """body of P3_1240. The tax figure loc_40a lives in the frame because the original can print it
    uninitialised (previous loss carry-forward > current one, current <= 0, profit <= previous loss)"""
    G = m.G
    F = 0x2eee
    u = G.b[0x2dd7]
    U = _U(m, u); UO = _UO(m, u)
    hwnd = m.link(link).w[6]
    ws, wl, wc, wr, wlong = _writers(m, F)
    s300 = '─'.encode('cp437') * 76
    s400 = '═'.encode('cp437') * 76
    s100 = StrL(G.w[PERIOD] + 1)
    if G.w[PERIOD] + 1 < 10: s100 = b'0' + s100
    s200 = StrL(G.w[PERIOD])
    if G.w[PERIOD] < 10: s200 = b'0' + s200
    s403 = StrL(u)[:2]
    if u < 10: s403 = (b'0' + s403)[:2]
    wl()
    wl()
    ws('   ╔════════════════════════════════╗')
    wl()
    ws('   ║ Jahresabschluß Spielperiode ')
    ws(s200)
    ws(' ║')
    wl()
    ws('   ╟────────────────────────────────╢')
    wl()
    ws('   ║         Unternehmen ')
    ws(s403)
    ws('         ║')
    wl()
    ws('   ╚════════════════════════════════╝')
    wl()
    for i in range(1, 5 + 1):
        wl()
    ws('ERÖFFNUNGSBILANZ zum Anfang der ')
    ws(s100)
    ws(' . Periode (in DM)')
    wl()
    for i in range(1, 3 + 1):
        wl()
    ws('Aktiva')
    ws('                                                     1.1.')
    ws(s100)
    ws('     1.1.')
    ws(s200)
    wl()
    ws(s300)
    wl()
    ws('               Maschinenbestand Typ 1      ')
    wr(G.r[0x4611], 10, 2)
    ws('             ')
    wr(G.r[0x48f4], 10, 2)
    wl()
    ws('               Maschinenbestand Typ 2      ')
    wr(G.r[0x4617], 10, 2)
    ws('             ')
    wr(G.r[0x48fa], 10, 2)
    wl()
    ws('               Maschinenbestand Typ 3      ')
    wr(G.r[0x461d], 10, 2)
    ws('             ')
    wr(G.r[0x4900], 10, 2)
    wl()
    ws('               Maschinenbestand Typ 4      ')
    wr(G.r[0x4623], 10, 2)
    ws('             ')
    wr(G.r[0x4906], 10, 2)
    wl()
    ws('Sachanlagen                  ')
    ws('                        ')
    wr(G.r[0x4629], 11, 2)
    wc(32)
    wr(G.r[0x490c], 11, 2)
    wl()
    ws(s300)
    wl()
    ws('               langfristige FA             ')
    wr(U.r[0xb0d], 10, 2)
    ws('             ')
    wr(UO.r[0xb0d], 10, 2)
    wl()
    ws('               mittelfristige FA           ')
    wr(U.r[0xb07], 10, 2)
    ws('             ')
    wr(UO.r[0xb07], 10, 2)
    wl()
    ws('Finanzanlagen                  ')
    ws('                      ')
    wr(G.r[0x462f], 11, 2)
    wc(32)
    wr(G.r[0x4912], 11, 2)
    wl()
    ws(s300)
    wl()
    ws('        ANLAGEVERMÖGEN         ')
    Rloc_411 = (G.r[0x4629] + G.r[0x462f])
    Rloc_417 = (G.r[0x490c] + G.r[0x4912])
    ws('                      ')
    wr(Rloc_411, 11, 2)
    wc(32)
    wr(Rloc_417, 11, 2)
    wl()
    ws(s300)
    wl()
    ws('               Rohstoffe Typ 1             ')
    wr(U.r[0xb3d], 10, 2)
    ws('             ')
    wr(UO.r[0xb3d], 10, 2)
    wl()
    ws('               Rohstoffe Typ 2             ')
    wr(U.r[0xb43], 10, 2)
    ws('             ')
    wr(UO.r[0xb43], 10, 2)
    wl()
    ws('               Rohstoffe Typ 3             ')
    wr(U.r[0xb49], 10, 2)
    ws('             ')
    wr(UO.r[0xb49], 10, 2)
    wl()
    ws('               Rohstoffe Typ 4             ')
    wr(U.r[0xb4f], 10, 2)
    ws('             ')
    wr(UO.r[0xb4f], 10, 2)
    wl()
    wl()
    ws('               Betriebsstoffe Typ 1        ')
    wr(U.r[0xb55], 10, 2)
    ws('             ')
    wr(UO.r[0xb55], 10, 2)
    wl()
    ws('               Betriebsstoffe Typ 2        ')
    wr(U.r[0xb5b], 10, 2)
    ws('             ')
    wr(UO.r[0xb5b], 10, 2)
    wl()
    ws('               Betriebsstoffe Typ 3        ')
    wr(U.r[0xb61], 10, 2)
    ws('             ')
    wr(UO.r[0xb61], 10, 2)
    wl()
    wl()
    ws('               Fertigerzeugnisse Typ A     ')
    wr(U.r[0xb67], 10, 2)
    ws('             ')
    wr(UO.r[0xb67], 10, 2)
    wl()
    ws('               Fertigerzeugnisse Typ B     ')
    wr(U.r[0xb6d], 10, 2)
    ws('             ')
    wr(UO.r[0xb6d], 10, 2)
    wl()
    ws('               Fertigerzeugnisse Typ C     ')
    wr(U.r[0xb73], 10, 2)
    ws('             ')
    wr(UO.r[0xb73], 10, 2)
    wl()
    wl()
    ws('               Handelsware Typ 1           ')
    wr(U.r[0xbaf], 10, 2)
    ws('             ')
    wr(UO.r[0xbaf], 10, 2)
    wl()
    ws('               Handelsware Typ 2           ')
    wr(U.r[0xbb5], 10, 2)
    ws('             ')
    wr(UO.r[0xbb5], 10, 2)
    wl()
    ws('               Handelsware Typ 3           ')
    wr(U.r[0xbbb], 10, 2)
    ws('             ')
    wr(UO.r[0xbbb], 10, 2)
    wl()
    ws('Vorratsvermögen                ')
    Rloc_411 = ((G.r[0x4635] + G.r[0x463b]) + G.r[0x4641])
    Rloc_417 = ((G.r[0x4918] + G.r[0x491e]) + G.r[0x4924])
    ws('                      ')
    wr(Rloc_411, 11, 2)
    wc(32)
    wr(Rloc_417, 11, 2)
    wl()
    ws(s300)
    wl()
    ws('Forderungen')
    ws('    Ford. aus Lief. u. Leist.             ')
    wr(G.r[0x4647], 11, 2)
    wc(32)
    wr(G.r[0x492a], 11, 2)
    wl()
    ws(s300)
    wl()
    ws('               Guthaben (ges. Kündigung)   ')
    wr(U.r[0xb01], 10, 2)
    ws('             ')
    wr(UO.r[0xb01], 10, 2)
    wl()
    ws('               Wertpapiere (einperiodig)   ')
    wr(U.r[0xb13], 10, 2)
    ws('             ')
    wr(UO.r[0xb13], 10, 2)
    wl()
    ws('               Kassenbestand               ')
    wr(U.r[0xbd9], 10, 2)
    ws('             ')
    wr(UO.r[0xbd9], 10, 2)
    wl()
    ws('Flüssige Mittel                ')
    ws('                      ')
    wr(G.r[0x464d], 11, 2)
    wc(32)
    wr(G.r[0x4930], 11, 2)
    wl()
    ws(s300)
    wl()
    ws('        UMLAUFVERMÖGEN         ')
    Rloc_411 = ((U.r[0xbd3] + Rloc_411) + G.r[0x464d])
    Rloc_417 = ((UO.r[0xbd3] + Rloc_417) + G.r[0x4930])
    ws('                      ')
    wr(Rloc_411, 11, 2)
    wc(32)
    wr(Rloc_417, 11, 2)
    wl()
    ws(s300)
    wl()
    ws('                                                     ')
    wr(G.r[0x4653], 11, 2)
    wc(32)
    wr(G.r[0x4936], 11, 2)
    wl()
    ws(s400)
    wl()
    for i in range(1, 5 + 1):
        wl()
    ws('Passiva')
    ws('                                                    1.1.')
    ws(s100)
    ws('     1.1.')
    ws(s200)
    wl()
    ws(s300)
    wl()
    ws('               Gezeichnetes Kapital       ')
    wr(G.r[0x4659], 11, 2)
    ws('            ')
    wr(G.r[0x493c], 11, 2)
    wl()
    ws('               Gewinnrücklagen             ')
    wr(G.r[0x465f], 10, 2)
    ws('             ')
    wr(G.r[0x4942], 10, 2)
    wl()
    ws('               Gewinn                      ')
    wr(U.r[0xcb3], 10, 2)
    ws('             ')
    wr(UO.r[0xcb3], 10, 2)
    wl()
    ws('               Verlustvortrag              ')
    wr(G.r[0x4665], 10, 2)
    ws('             ')
    wr(G.r[0x4948], 10, 2)
    wl()
    ws('Eigenkapital           ')
    Rloc_411 = (((U.r[0xbeb] + U.r[0xbf1]) + U.r[0xcb3]) - G.r[0x4665])
    if m.rules >= 2026:
        # RULES2026 #9: previous-year column uses the previous year's profit
        Rloc_417 = (((UO.r[0xbeb] + UO.r[0xbf1]) + UO.r[0xcb3]) - G.r[0x4948])
    else:
        Rloc_417 = (((UO.r[0xbeb] + UO.r[0xbf1]) + U.r[0xcb3]) - G.r[0x4948])
    ws('                              ')
    wr(Rloc_411, 11, 2)
    wc(32)
    wr(Rloc_417, 11, 2)
    wl()
    ws(s300)
    wl()
    ws('               langfristige Kredite        ')
    wr(G.r[0x466b], 10, 2)
    ws('             ')
    wr(G.r[0x494e], 10, 2)
    wl()
    ws('               mittelfristige Kredite      ')
    wr(G.r[0x4671], 10, 2)
    ws('             ')
    wr(G.r[0x4954], 10, 2)
    wl()
    ws('               Überbrückungskred.(einper.)')
    wr(G.r[0x4677], 11, 2)
    ws('            ')
    wr(G.r[0x495a], 11, 2)
    wl()
    wl()
    ws('               Verbindl.aus Lief.u.Leist. ')
    wr(U.r[0xbfd], 11, 2)
    ws('            ')
    wr(UO.r[0xbfd], 11, 2)
    wl()
    ws('Verbindlichkeiten      ')
    ws('                              ')
    wr(G.r[0x467d], 11, 2)
    wc(32)
    wr(G.r[0x4960], 11, 2)
    wl()
    ws(s300)
    wl()
    ws('                                                     ')
    wr(G.r[0x4683], 11, 2)
    wc(32)
    wr(G.r[0x4966], 11, 2)
    wl()
    ws(s400)
    wl()
    for i in range(1, 5 + 1):
        wl()
    ws('GEWINN- UND VERLUSTRECHNUNG')
    wl()
    ws('DER ')
    wlong(G.w[0xa552], 0)
    ws('. SPIELPERIODE (in DM)')
    wl()
    wl()
    ws(' - Gesamtkostenverfahren -')
    wl()
    for i in range(1, 3 + 1):
        wl()
    ws(s300)
    wl()
    ws('1. Umsatzerlöse           ')
    Rloc_411 = (R(U.l[0x6b2]) * U.r[0xa08])
    ws('Erlös aus Produkt A        ')
    wr(Rloc_411, 10, 2)
    wl()
    Rloc_411 = (R(U.l[0x6b6]) * U.r[0xa0e])
    ws('                          Erlös aus Produkt B        ')
    wr(Rloc_411, 10, 2)
    wl()
    Rloc_411 = (R(U.l[0x6ba]) * U.r[0xa14])
    ws('                          Erlös aus Produkt C        ')
    wr(Rloc_411, 10, 2)
    wl()
    ws('               Summe                                              ')
    wr(G.r[0x468f], 10, 2)
    wl()
    ws(s300)
    wl()
    ws('2. Lagerbestandsänderung  ')
    Rloc_411 = (U.r[0xb79] - U.r[0xc6f])
    ws('Fertigerzeugnis A          ')
    wr(Rloc_411, 10, 2)
    wl()
    ws('   an Fertigerzeugnissen  ')
    Rloc_411 = (U.r[0xb7f] - U.r[0xc75])
    ws('Fertigerzeugnis B          ')
    wr(Rloc_411, 10, 2)
    wl()
    Rloc_411 = (U.r[0xb85] - U.r[0xc7b])
    ws('                          Fertigerzeugnis C          ')
    wr(Rloc_411, 10, 2)
    wl()
    ws('               Summe                                              ')
    wr(G.r[0x4695], 10, 2)
    wl()
    ws(s300)
    wl()
    ws('3. sonst. betr. Erträge   ')
    ws('Skontoertrag                            ')
    wr(G.r[0x469b], 10, 2)
    wl()
    ws(s300)
    wl()
    ws('4. Materialaufwand        ')
    ws('Rohstoff 1                 ')
    wr(U.r[0xc33], 10, 2)
    wl()
    for i in range(2, 4 + 1):
        ws('                          Rohstoff ')
        wlong(i, 0)
        ws('                 ')
        wr(U.r[i*6 + 0xc2d], 10, 2)
        wl()
    wl()
    for i in range(1, 3 + 1):
        ws('                          Betriebsstoff ')
        wlong(i, 0)
        ws('            ')
        wr(U.r[i*6 + 0xc4b], 10, 2)
        wl()
    wl()
    for i in range(1, 3 + 1):
        ws('                          Handelsware ')
        wlong(i, 0)
        ws('              ')
        wr(U.r[i*6 + 0xbbb], 10, 2)
        wl()
    ws('               Summe                                              ')
    wr(G.r[0x46a1], 10, 2)
    wl()
    ws(s300)
    wl()
    ws('5. Personalaufwand        ')
    ws('Beschaffungskosten         ')
    wr(U.r[0x9dc], 10, 2)
    wl()
    ws('                          Entwicklungskosten         ')
    wr(U.r[0x9e2], 10, 2)
    wl()
    ws('                          Freisetzungskosten         ')
    wr(U.r[0x9e8], 10, 2)
    wl()
    ws('                          Verwaltungskosten          ')
    wr(U.r[0xa00], 10, 2)
    wl()
    wl()
    ws('                          Fert.kosten                ')
    wr(U.r[0x9f4], 10, 2)
    wl()
    ws('               Summe                                              ')
    wr(G.r[0x46a7], 10, 2)
    wl()
    ws(s300)
    wl()
    ws('6. Abschreibungen         ')
    ws('auf Maschinen                           ')
    wr(G.r[0x46ad], 10, 2)
    wl()
    ws(s300)
    wl()
    ws('7. sonst. betr. Aufwand   ')
    ws('Verschrottungskosten       ')
    wr(U.r[0x6f6], 10, 2)
    wl()
    ws('                          Lagerkosten                ')
    wr(U.r[0x71a], 10, 2)
    wl()
    ws('                          Instandhaltungskosten      ')
    wr(U.r[0x714], 10, 2)
    wl()
    ws('                          Marktforschungskosten      ')
    wr(U.r[0xae9], 10, 2)
    wl()
    for i in range(1, 3 + 1):
        wl()
        ws('                          Aufw. f. Komm.pol. Erz. ')
        wc((i + 0x40))
        ws('  ')
        wr(U.r[i*6 + 0xa32], 10, 2)
        wl()
        ws('                          Aufw. f. Prod.pol. Erz. ')
        wc((i + 0x40))
        ws('  ')
        wr(U.r[i*6 + 0xaad], 10, 2)
        wl()
        ws('                          Aufw. f. Distr.pol. Erz.')
        wc((i + 0x40))
        ws('  ')
        wr(U.r[i*6 + 0xa71], 10, 2)
        wl()
    wl()
    ws('                          Skontoaufwand              ')
    wr(U.r[0xc8d], 10, 2)
    wl()
    ws('               Summe                                              ')
    wr(G.r[0x46b3], 10, 2)
    wl()
    ws(s300)
    wl()
    ws('8. Zinserträge                ')
    ws('                                    ')
    wr(U.r[0xc87], 10, 2)
    wl()
    ws(s300)
    wl()
    ws('9. Zinsaufwendungen           ')
    ws('                                    ')
    wr(U.r[0xc81], 10, 2)
    wl()
    ws(s300)
    wl()
    ws('10. Ergebnis der gewöhnlichen ')
    ws('Geschäftstätigkeit                 ')
    wr((U.r[0xbf7] + U.r[0xca5]), 11, 2)
    wl()
    ws(s300)
    wl()
    ws('11. Außerord. Aufwand     ')
    ws('Forderungsausfall                      ')
    sz = P.P5_3840(m, u, hwnd)
    wr(U.r[0xca5] + sz, 11, 2)
    wl()
    sz = P.P5_3840(m, u, hwnd)
    if not (sz == 0):
        ws('    Außerord Ertrag       ')
        ws('Sonderzahlung                          ')
        sz = P.P5_3840(m, u, hwnd)
        wr(sz, 11, 2)
        wl()
    ws(s300)
    wl()
    ws('    Jahresüberschuß           ')
    ws('                                   ')
    wr(U.r[0xbf7], 11, 2)
    wl()
    ws(s400)
    wl()
    _cp(G, 0x2dc4, U, 0xbdf)            # loss carried forward (current)
    _cp(G, 0x2dca, UO, 0xbdf)           # loss carried forward (previous)
    if not (G.r[0x2dca] != G.r[0x2dc4]):
        if not (G.r[0x2dc4] != 0):
            L.r[-0x40a] = U.r[0xbf7] * G.r[0x9ff5]
        else:
            L.r[-0x40a] = R(0)
    if G.r[0x2dca] > G.r[0x2dc4]:
        if not (G.r[0x2dc4] <= 0):
            G.r[0x2dc4] = G.r[0x2dca] - G.r[0x2dc4]
            L.r[-0x40a] = R(0)
        else:
            _cp(G, 0x2dc4, G, 0x2dca)
            if not (U.r[0xbf7] <= G.r[0x2dca]):
                L.r[-0x40a] = (U.r[0xbf7] - G.r[0x2dca]) * G.r[0x9ff5]
            elif m.rules >= 2026:
                # RULES2026 #8: income does not exceed the carried-forward loss: no tax
                L.r[-0x40a] = R(0)
    if not (G.r[0x2dca] >= G.r[0x2dc4]):
        _zero(G, 0x2dc4)
        L.r[-0x40a] = R(0)
    ws('    Verlustvortrag            ')
    ws('                                   ')
    wr(G.r[0x2dc4], 11, 2)
    wl()
    ws(s300)
    wl()
    ws('    zu versteuerndes Einkommen')
    Rloc_411 = (U.r[0xbf7] - G.r[0x2dc4])
    ws('                                   ')
    wr(Rloc_411, 11, 2)
    wl()
    ws(s300)
    wl()
    ws('    Steuern                   ')
    ws('                                   ')
    wr(L.r[-0x40a], 11, 2)
    wl()
    ws(s300)
    wl()
    ws('    Bilanzgewinn              ')
    Rloc_411 = ((U.r[0xbf7] - G.r[0x2dc4]) - L.r[-0x40a])
    ws('                                   ')
    wr(Rloc_411, 11, 2)
    wl()
    ws(s400)
    wl()
    for i in range(1, 5 + 1):
        wl()
    if U.b[0xcb2] != 0: return
    if not ((G.r[0x46ef] + G.r[0x46f5]) + G.r[0x46fb] != 0): return
    ws('            ¥***  S e l b s t k o s t e n  in der letzten Periode ***¥')
    wl()
    wl()
    ws('                       Produkt A          Produkt B          Produkt C')
    wl()
    wl()
    ws('  Mat.EK          : ')
    for i in range(1, 3 + 1):
        wr(G.r[0x46fb + i*6], 10, 2)
        ws('         ')
    wl()
    ws('  Mat GK  ')
    wr(G.r[0x474f], 7, 2)
    ws(' : ')
    for i in range(1, 3 + 1):
        wr((G.r[0x46fb + i*6] * G.r[0x474f]), 10, 2)
        ws('         ')
    wl()
    ws('                   ')
    for i in range(1, 3 + 1):
        ws('    -------')
        wr((G.r[0x46fb + i*6] + (G.r[0x46fb + i*6] * G.r[0x474f])), 8, 2)
    wl()
    wl()
    ws('  Fert.EK         : ')
    for i in range(1, 3 + 1):
        wr(G.r[0x470d + i*6], 10, 2)
        ws('         ')
    wl()
    ws('  Fert GK ')
    wr(G.r[0x4755], 5, 2)
    ws('   : ')
    for i in range(1, 3 + 1):
        wr((G.r[0x470d + i*6] * G.r[0x4755]), 10, 2)
        ws('         ')
    wl()
    ws('                   ')
    for i in range(1, 3 + 1):
        ws('    -------')
        wr((G.r[0x470d + i*6] + (G.r[0x470d + i*6] * G.r[0x4755])), 8, 2)
    wl()
    ws('                               -------            -------            -------')
    wl()
    ws('  Herstellkosten  :')
    for i in range(1, 3 + 1):
        ws('         ')
        wr(G.r[0x46d7 + i*6], 10, 2)
    wl()
    wl()
    ws('  Vertrieb')
    for i in range(1, 3 + 1):
        ws('         ')
        wr((G.r[0x471f + i*6] + (G.r[0x471f + i*6] * G.r[0x4761])), 10, 2)
    wl()
    ws('  Verwaltung ')
    wr(G.r[0x475b], 5, 2)
    wc(58)
    for i in range(1, 3 + 1):
        ws('       ')
        wr((G.r[0x46d7 + i*6] * G.r[0x475b]), 10, 2)
    wl()
    ws('                               -------            -------            -------')
    wl()
    ws('  Selbstkosten   :')
    for i in range(1, 3 + 1):
        ws('         ')
        wr(G.r[0x46e9 + i*6], 10, 2)
    wl()
    ws('                               =======            =======            =======')
    wl()



def P3_53d2(m, link):
    """near (nested in P3_7b94): stock report of company G_2dd7: production, warehouse space and
    rented storage, raw material, operating material and finished goods stock movements and prices"""
    G = m.G
    F = 0x2eee
    u = G.b[0x2dd7]
    U = _U(m, u); UO = _UO(m, u)
    ws, wl, wc, wr, wlong = _writers(m, F)
    if U.b[0xcb2] != 0: return


    wl()
    wl()
    ws('                      Produkt A      Produkt B       Produkt C')
    wl()
    ws('                    -------------------------------------------')
    wl()
    ws('  Produktion  (Stck)')
    for _k in range(1, 3 + 1):
        G.b[0x2dd6] = _k
        wlong(U.l[G.b[0x2dd6]*4 + 0x6e6], 12)
    wl()
    wl()
    wl()
    wl()
    wl()
    ws('                      ¥***  L a g e r r a u m   ***¥')
    wl()
    wl()
    ws('                  m²/ME       ME       Lagerbedarf        Summe')
    wl()
    ws('  ─────────────────────────────────────────────────────────────')
    wl()
    for _k in range(1, 3 + 1):
        G.b[0x2dd6] = _k
        wl()
        ws('   Produkt ')
        if G.b[0x2dd6] == 1: wc(65)
        elif G.b[0x2dd6] == 2: wc(66)
        elif G.b[0x2dd6] == 3: wc(67)
        ws('      : ')
        wr(G.r[0x9c8c + G.b[0x2dd6]*65], 4, 2)
        ws(' * ')
        wlong(U.l[G.b[0x2dd6]*8 + 0x676], 10)
        ws('   ')
        wr((G.r[0x9c8c + G.b[0x2dd6]*65] * R(U.l[G.b[0x2dd6]*8 + 0x676])), 10, 0)
    ws('      ')
    wr((((R(U.l[0x67e]) * G.r[0x9ccd]) + (R(U.l[0x686]) * G.r[0x9d0e])) + (R(U.l[0x68e]) * G.r[0x9d4f])), 10, 0)
    wl()
    Rloc_6 = R(sx32(U.l[0x65e] + U.l[0x66a] + U.l[0x676]))
    ws('   Betriebstoffe  : ')
    wr(G.r[0x9e29 + G.b[0x2dd6]*6], 4, 2)
    ws(' * ')
    wr(Rloc_6, 10, 0)
    ws('   ')
    wr((G.r[0x9e29 + G.b[0x2dd6]*6] * Rloc_6), 10, 0)
    wl()
    for _k in range(1, 4 + 1):
        G.b[0x2dd6] = _k
        wl()
        ws('   Rohstoff ')
        wlong(G.b[0x2dd6], 0)
        ws('     : ')
        wr(G.r[0x9d93 + G.b[0x2dd6]*32], 4, 2)
        ws(' * ')
        wr(U.r[G.b[0x2dd6]*26 + 0x5dc], 10, 0)
    Rloc_6 = (((U.r[0x5f6] * G.r[0x9db3]) + (U.r[0x610] * G.r[0x9dd3])) + (U.r[0x62a] * G.r[0x9df3]))
    ws('      ')
    wr(Rloc_6, 10, 0)
    wl()
    wl()
    ws('            Lagerbedarf :             ')
    wr(G.r[0x47a9], 12, 0)
    wl()
    ws('            Lagergröße  :             ')
    wr(G.r[0x47a3], 12, 0)
    wl()
    wl()
    if U.r[0x71a] > 0:
        ws('    Da die Größe der eigenen Lager für die Bestände nicht ausreichte,')
        wl()
        ws('    mußten ')
        wr((G.r[0x47a9] - G.r[0x47a3]), 12, 0)
        ws(' m²Lagerraum angemietet werden.')
        wl()
        wl()
        ws('    Mietlagerkosten : ')
        wr(G.r[0x9e53], 4, 2)
        ws(' pro qm')
        wl()
    wl()
    ws('    ---» Lagerkosten ')
    wr(U.r[0x71a], 12, 2)
    wl()
    wl()
    wl()
    ws('                          ¥***  Rohstofflager  ***¥')
    wl()
    wl()
    for _k in range(1, 4 + 1):
        G.b[0x2dd6] = _k
        wl()
        ws('  Rohstoff ')
        wlong(G.b[0x2dd6], 0)
        wl()
        ws('  alter Bestand   ')
        wr(UO.r[G.b[0x2dd6]*26 + 0x5dc], 8, 0)
        ws(' Stck      ')
        ws('                  ')
        wr(UO.r[G.b[0x2dd6]*6 + 0xb37], 12, 2)
        wl()
        ws('  Liefermenge   + ')
        wlong(UO.l[G.b[0x2dd6]*26 + 0x5e8], 8)
        ws(' Stck      ')
        ws('                + ')
        wr((R(UO.l[G.b[0x2dd6]*26 + 0x5e8]) * UO.r[G.b[0x2dd6]*26 + 0x5ec]), 12, 2)
        wl()
        ws('  Verbrauch     - ')
        wr(U.r[G.b[0x2dd6]*26 + 0x5e2], 8, 0)
        ws(' Stck      ')
        ws('                - ')
        wr(U.r[G.b[0x2dd6]*6 + 0xc2d], 12, 2)
        wl()
        ws('  ----------------------------            --------------------------')
        wl()
        ws('  Bestand       = ')
        wr(U.r[G.b[0x2dd6]*26 + 0x5dc], 8, 0)
        ws(' Stck      ')
        ws('                  ')
        wr(U.r[G.b[0x2dd6]*6 + 0xb37], 12, 2)
        wl()
        wl()
        ws('  Das alte Preisangebot = ')
        wr(UO.r[G.b[0x2dd6]*26 + 0x5ec], 6, 2)
        ws(' DM/Stck')
        wl()
        ws('  ist der für die Zugänge bezahlte Preis.')
        wl()
        wl()
        wl()
        ws('  Bestellung         = ')
        wlong(U.l[G.b[0x2dd6]*26 + 0x5d8], 8)
        ws(' Stck')
        wl()
        ws('  neues Preisangebot = ')
        wr(U.r[G.b[0x2dd6]*26 + 0x5ec], 6, 2)
        ws(' DM/Stck')
        wl()
        wl()
    wl()
    ws('  Wertmäßiger Zugang an Rohstoffen = ')
    wr(U.r[0xc2d], 12, 2)
    wl()
    wl()
    wl()
    ws('                        ¥***  Betriebsstofflager  ***¥')
    wl()
    wl()
    wl()
    for _k in range(1, 3 + 1):
        G.b[0x2dd6] = _k
        ws('Betriebsstoff ')
        wlong(G.b[0x2dd6], 0)
        wl()
        wl()
        ws('  alter Bestand    ')
        wlong(UO.l[G.b[0x2dd6]*12 + 0x652], 8)
        ws('                             ')
        wr(UO.r[G.b[0x2dd6]*6 + 0xb4f], 12, 2)
        wl()
        ws('  Bestellmenge   + ')
        wlong(U.l[G.b[0x2dd6]*12 + 0x64e], 8)
        ws('                           + ')
        wr((R(U.l[G.b[0x2dd6]*12 + 0x64e]) * G.r[0x9e17 + G.b[0x2dd6]*6]), 12, 2)
        wl()
        ws('  Verbrauch      - ')
        wlong(U.l[G.b[0x2dd6]*12 + 0x656], 8)
        ws('                           - ')
        wr(U.r[G.b[0x2dd6]*6 + 0xc4b], 12, 2)
        wl()
        ws('  --------------------------         ----------------------------')
        wl()
        ws('  Bestand        = ')
        wlong(U.l[G.b[0x2dd6]*12 + 0x652], 8)
        ws('                           = ')
        wr(U.r[G.b[0x2dd6]*6 + 0xb4f], 12, 2)
        wl()
        wl()
        ws('  Preis  = ')
        wr(G.r[0x9e17 + G.b[0x2dd6]*6], 3, 2)
        ws(' DM/Stck')
        wl()
        ws('  Preismittel = ')
        wr(G.r[0x44f0 + G.b[0x2dd6]*6], 3, 2)
        wl()
        wl()
    wl()
    ws('  Wertmäßiger Zugang an Betriebsstoffen = ')
    wr(U.r[0xc4b], 12, 2)
    wl()
    wl()
    wl()
    ws('                        ¥***  Fertigprodukt - Lager  ***¥')
    wl()
    wl()
    for _k in range(1, 3 + 1):
        G.b[0x2dd6] = _k
        ws('  Produkt ')
        wc((G.b[0x2dd6] + 0x40))
        wl()
        wl()
        ws('  alter Bestand            ')
        wlong(UO.l[G.b[0x2dd6]*8 + 0x676], 8)
        ws(' Stck     ')
        ws('    =  ')
        wr(UO.r[G.b[0x2dd6]*6 + 0xb61], 12, 2)
        wl()
        ws('  Produktion             + ')
        wlong(U.l[G.b[0x2dd6]*4 + 0x6e6], 8)
        ws(' Stck     ')
        ws('    =  ')
        wr(U.r[G.b[0x2dd6]*6 + 0xb73], 12, 2)
        wl()
        ws('  Hw.-Bestellmenge       + ')
        wlong(U.l[G.b[0x2dd6]*4 + 0x692], 8)
        ws(' Stck     ')
        ws('       ')
        wr((G.r[0x9e3b + G.b[0x2dd6]*6] * R(U.l[G.b[0x2dd6]*4 + 0x692])), 12, 2)
        wl()
        ws('  Abgänge                - ')
        wlong(U.l[G.b[0x2dd6]*4 + 0xb87], 8)
        ws(' Stck     ')
        ws('    =  ')
        wr(U.r[G.b[0x2dd6]*6 + 0xc69], 12, 2)
        wl()
        ws('  --------------------------------------------------------------')
        wl()
        ws('  Bestand            = ')
        wlong(U.l[G.b[0x2dd6]*8 + 0x676], 8)
        ws(' Stck  ')
        ws('           =  ')
        wr(U.r[G.b[0x2dd6]*6 + 0xb61], 12, 2)
        wl()
        wl()
        ws('  geplante Produktion  = ')
        wlong(U.l[G.b[0x2dd6]*8 + 0x67a], 0)
        ws(' Stck')
        wl()
        ws('  Durchschnittspreis        = ')
        wr(G.r[0x44c6 + G.b[0x2dd6]*6], 10, 2)
        ws(' DM/Stck')
        wl()
        wl()
        ws('  Herstellkosten            = ')
        wr(G.r[0x46d7 + G.b[0x2dd6]*6], 10, 2)
        ws(' DM/Stck')
        wl()
        ws('  Preis für die Handelsware = ')
        wr(G.r[0x9e3b + G.b[0x2dd6]*6], 10, 2)
        ws(' DM/Stck')
        wl()
        ws('  realisierter Preis        = ')
        wr(U.r[G.b[0x2dd6]*6 + 0xa02], 10, 2)
        ws(' DM/Stck')
        wl()
        ws('  Gewünschte Absatzmenge = ')
        wlong(U.l[G.b[0x2dd6]*4 + 0xa16], 8)
        wl()
        ws('  Umsatz                 = ')
        wlong(U.l[G.b[0x2dd6]*4 + 0x6ae], 8)
        wl()
        ws('  ---» Menge * Verkaufspreis  = ')
        wr((U.r[G.b[0x2dd6]*6 + 0xa02] * R(U.l[G.b[0x2dd6]*4 + 0xb87])), 10, 2)
        wl()
        wl()
    for _k in range(1, 5 + 1):
        G.b[0x2dd6] = _k
        wl()



def P3_74ae(m, link):
    """near (nested in P3_7b94): bankruptcy report (Konkursbericht) of company G_2dd7"""
    G = m.G
    F = 0x2eee
    u = G.b[0x2dd7]
    U = _U(m, u); UO = _UO(m, u)
    ws, wl, wc, wr, wlong = _writers(m, F)
    s100 = StrL(G.w[PERIOD] + 1)
    if G.w[PERIOD] + 1 < 10: s100 = b'0' + s100
    s200 = StrL(G.w[PERIOD])
    if G.w[PERIOD] < 10: s200 = b'0' + s200
    s300 = StrL(u)
    if u < 10: s300 = b'0' + s300
    if U.b[0xcb2] != 0:
        wl()
        wl()
        ws('                 █ ▄▀  ▄▀▀▄  █▄  █  █ ▄▀  █  █  █▀▀█  █▀▀▀')
        wl()
        ws('                 █▀▄   █  █  █ ▀▄█  █▀▄   █  █  █▀█▀  ▀▀▀█')
        wl()
        ws('                 ▀  ▀   ▀▀   ▀   ▀  ▀  ▀   ▀▀   ▀  ▀  ▀▀▀▀')
        wl()
        wl()
    wl()
    wl()
    ws('   ╔════════════════════════════════╗')
    wl()
    ws('   ║ Konkursbericht Spielperiode ')
    ws(s200)
    ws(' ║')
    wl()
    ws('   ╟────────────────────────────────╢')
    wl()
    ws('   ║         Unternehmen ')
    ws(s300)
    ws('         ║')
    wl()
    ws('   ╚════════════════════════════════╝')
    wl()
    for _k in range(1, 5 + 1):
        wl()
    if UO.b[0xcb1] != 0 and U.b[0xcb1] != 0:
        ws('Da die Summe der aufgenommenen Kredite in zwei Perioden hintereinander')
        wl()
        ws('die absolute Kreditlinie überschritten hat, war das Unternehmen aufgrund')
        wl()
        ws('von Illiquidität gezwungen, den Konkurs zu beantragen.')
        wl()
    else:
        ws('Das Unternehmen ist in eine so ernste wirtschaftliche Lage geraten, so')
        wl()
        ws('daß das Eigenkapital von den Verlusten aufgezehrt wurde. Ein Konkurs-   ')
        wl()
        ws('verfahren war leider unumgänglich.')
        wl()
    wl()
    ws('Der Maschinenbestand des Unternehmens konnte mit 70% des bilanzierten')
    wl()
    ws('Restbuchwertes liquidiert werden. Roh- und Betriebsstoffe sowie der ')
    wl()
    ws('Lagerbestand an Fertigerzeugnissen und bezogener Handelsware wurden auf')
    wl()
    ws('dem Markt mit ebenfalls 30% bilanziellem Verlust verkauft.             ')
    wl()
    ws('Der Bestand an Forderungen konnte nur mit einer Gewährung von 5% Skonto')
    wl()
    ws('von den Schuldnern eingezogen werden.                                  ')
    wl()
    ws('Sämtliche Finanzanlagen wurden von unserer Hausbank übernommen. Die    ')
    wl()
    ws('Rückzahlungsbeträge der kommenden Perioden wurden mit je 10% pro Periode')
    wl()
    ws('diskontiert.                                                            ')
    wl()
    wl()
    ws('Die Verbindlichkeiten unseren Lieferanten gegenüber wurden erfüllt.     ')
    wl()
    ws('Die noch ausstehenden Tilgungszahlungen auf laufende Kredite wurden     ')
    wl()
    ws('bereits jetzt getätigt.                                                 ')
    wl()
    wl()
    if U.r[0xbd9] < 0:
        ws('Trotz Liquidierung aller Aktiva entstand durch die Bereinigung der aus-')
        wl()
        ws('stehenden Verbindlichkeiten ein finanzielles Minus von ')
        wr(U.r[0xbd9], 4, 2)
        ws(' DM. ')
        wl()
        ws('Unsere ehemalige Hausbank hat bereits Antrag auf Pfändung des ')
        wl()
        ws('unserer Gesellschafter gestellt. ')
        wl()
    else:
        ws('Der Liquidationserlös unseres Unternehmens war ausreichend, so daß wir ')
        wl()
        ws('unsere fälligen finanziellen Verplichtungen noch erfüllen konnten. Der ')
        wl()
        ws('Restbetrag von ')
        wr(U.r[0xbd9], 4, 2)
        ws(' DM wird zu gleichen Teilen auf die Gesellschafter')
        wl()
        ws('verteilt.')
        wl()



def P3_7b2b(m, link):
    """near (nested in P3_7b94): bankruptcy report, or annual accounts + stock report"""
    G = m.G
    if _U(m, G.b[0x2dd7]).b[0xcb2] != 0:
        P3_74ae(m, link)
    else:
        P3_1240(m, link)
        P3_53d2(m, link)


def P3_7b94(m, hwnd):
    """for every company: append the annual accounts (or the bankruptcy report, which replaces the
    whole report) to ber_<u>.txt, followed by the cash report <u>kasse.pas, which is then deleted"""
    G = m.G
    sp0 = m.sp
    m.sp -= 4                           # bp = sp - 8 like the original called with one word argument
    L = m.frame(0x303)
    try:
        L.w[6] = hwnd                       # parameter slot read by the nested procedures
        m.assign(0x4a92, G.s[PATH] + b'fin.dat')
        n = G.b[NU]
        if n < 1: return
        G.b[0x2dd7] = 1
        while True:
            u = G.b[0x2dd7]
            G.setstr(0x2dee, 255, StrL(u))
            G.setstr(0x2fee, 255, G.s[PATH] + b'ber_' + G.s[0x2dee] + b'.txt')
            m.assign(0x2eee, G.s[0x2fee])
            if _U(m, u).b[0xcb2] != 0:
                m.rewrite_text(0x2eee)
            else:
                m.append_text(0x2eee)
            P.P2_3abd(m, hwnd, u)
            P3_7b2b(m, L.bp)
            if _U(m, u).b[0xcb2] == 0:
                f = m.local_file()
                m.assign(f, G.s[PATH] + G.s[0x2dee] + b'kasse.pas')
                m.reset_text(f)
                while not m.eof_text(f):
                    line = m.read_str(f, 255)
                    m.readln(f)
                    m.w_str(0x2eee, line)
                    m.w_ln(0x2eee)
                m.close(f)
                m.erase(f)
            m.close(0x2eee)
            if u == n: break
            G.b[0x2dd7] = u + 1
    finally:
        m.leave(L); m.sp = sp0
