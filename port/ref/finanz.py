"""Finance step (kasse.pas, seg 10), period-0 finance initialisation, and the personnel
satisfaction subtree of seg 9 (P9_186d and helpers).  Faithful port, see ref/__init__.py."""
from bprt import *
from . import P

NU = 0xa551          # byte : number of companies
PERIOD = 0xa552      # int  : current period
CUR_U = 0xa54f       # int  : current company (report / fin.dat index)
U_PTR = 0xa768
UOLD_PTR = 0xa7b8
ALT_SEL = 0xa842


def _w(x):
    """Real -> (dx, bx, ax) words in push order"""
    b = to_bytes(x)
    ax, bx, dx = struct.unpack('<HHH', b)
    return dx, bx, ax


def _rw(*words):
    """3 words in push order (dx, bx, ax) -> Real"""
    dx, bx, ax = words
    return K(ax, bx, dx)


# =====================================================================================
#  seg 9: employee satisfaction ("Zufriedenheit") from the personnel file G_5302
# =====================================================================================
PERS_FILE = 0x5302   # typed file of 95-byte employee records, record buffer G_52a3
PERS_REC = 0x52a3


def P9_0002(m, *w):
    """near Real function f(x, cap, scale) = clamp(x*cap/scale, 0, cap) / 100.
    Pascal parameters (x, cap, scale) = (Rarg_10, Rarg_a, Rarg_4)."""
    x = _rw(*w[0:3]); cap = _rw(*w[3:6]); scale = _rw(*w[6:9])
    v = (cap * x) / scale
    if v > cap:
        v = cap
    if v < 0:
        v = R(0.0)
    return v / K(0x87, 0, 0x4800)      # 100


_W8 = (0x3fb3, 0x3fc9, 0x3fdf, 0x3ff5, 0x400b, 0x4021, 0x4037, 0x404d)
_C_04 = R(0.040000000000020464)
_C_10 = R(0.10000000000002274)
_C_26 = R(0.2600000000002183)
_C_20 = R(0.20000000000004547)


def _satisf(r):
    """weighted satisfaction index of the 7 ratios (r[0..6])"""
    return (((((((1 - r[0]) * _C_04 + (r[1] + 1) * _C_10) + (1 - r[2]) * _C_10)
              + (1 - r[3]) * _C_26) + (1 - r[4]) * _C_04) + (r[5] + 1) * _C_20) + (r[6] + 1) * _C_26)


def P9_00ca(m):
    """count employees per qualification level (0..10) from the open personnel file and the
    share of each attribute; G_3f59[level] = satisfaction index; G_4083 = mean ratio 52cd/52c5"""
    G = m.G
    G.b[0x52b7] = 0
    while True:
        i = G.sb[0x52b7]
        for a in _W8:
            G.w[a + i * 2] = 0
        if G.b[0x52b7] == 10: break
        G.b[0x52b7] = G.b[0x52b7] + 1
    G.r[0x4083] = R(0.0)
    n = m.filesize(PERS_FILE) & 0xffff
    n = sx16(n)
    if 1 <= n:
        G.w[0x5543] = 1
        while True:
            m.seek(PERS_FILE, G.w[0x5543] - 1)
            m.read_rec(PERS_FILE, G, PERS_REC)
            i = G.sb[0x52b7]
            G.w[0x3fb3 + i * 2] = G.w[0x3fb3 + i * 2] + 1
            if G.b[0x52dd] != 0:
                G.w[0x3fc9 + i * 2] = G.w[0x3fc9 + i * 2] + 1
            if G.b[0x52dc] != 0 and G.w[0x513c] == G.w[0x52a5]:
                G.w[0x3fdf + i * 2] = G.w[0x3fdf + i * 2] + 1
            if G.b[0x52dc] != 0 and G.w[0x513c] > G.w[0x52a5]:
                G.w[0x3ff5 + i * 2] = G.w[0x3ff5 + i * 2] + 1
            if G.b[0x52d6] != 0:
                G.w[0x400b + i * 2] = G.w[0x400b + i * 2] + 1
            if G.b[0x52da] != 0:
                G.w[0x4021 + i * 2] = G.w[0x4021 + i * 2] + 1
            if G.b[0x52e0] != 0:
                G.w[0x404d + i * 2] = G.w[0x404d + i * 2] + 1
            if G.b[0x52d9] != 0:
                G.w[0x4037 + i * 2] = G.w[0x4037 + i * 2] + 1
            if G.w[0x52c5] != 0:
                G.r[0x4083] = q(G.w[0x52cd]) / q(G.w[0x52c5]) + G.r[0x4083]
            else:
                G.r[0x4083] = R(0.0)      # (sic) resets the running sum
            if G.w[0x5543] == n: break
            G.w[0x5543] = G.w[0x5543] + 1
    fs = m.filesize(PERS_FILE)
    if fs != 0:
        G.r[0x4083] = G.r[0x4083] / q(fs)
    else:
        G.r[0x4083] = R(0.0)
    G.b[0x52b7] = 0
    while True:
        i = G.sb[0x52b7]
        n0 = G.w[0x3fb3 + i * 2]
        if n0 != 0:
            r = [q(G.w[a + i * 2]) / q(n0) for a in _W8[1:]]
        else:
            r = [R(0.0)] * 7
        G.r[0x3f59 + i * 6] = _satisf(r)
        if G.b[0x52b7] == 10: break
        G.b[0x52b7] = G.b[0x52b7] + 1


_W8B = (0x4063, 0x4067, 0x406b, 0x406f, 0x4073, 0x4077, 0x407b, 0x407f)


def P9_0a39(m):
    """aggregate the level counts into two groups (levels 0..4 -> 0, 5..10 -> 1) and compute
    the satisfaction index per group G_3f9b[0..1]"""
    G = m.G
    G.b[0x3f58] = 0
    while True:
        i = G.sb[0x3f58]
        for a in _W8B:
            G.w[a + i * 2] = 0
        if G.b[0x3f58] == 1: break
        G.b[0x3f58] = G.b[0x3f58] + 1
    for grp, (lo, hi) in enumerate(((0, 4), (5, 10))):
        G.b[0x52b7] = lo
        while True:
            i = G.sb[0x52b7]
            for a, b in zip(_W8B, _W8):
                G.w[a + grp * 2] = G.w[b + i * 2] + G.w[a + grp * 2]
            if G.b[0x52b7] == hi: break
            G.b[0x52b7] = G.b[0x52b7] + 1
    G.b[0x3f58] = 0
    while True:
        i = G.sb[0x3f58]
        n0 = G.w[0x4063 + i * 2]
        if n0 != 0:
            r = [q(G.w[a + i * 2]) / q(n0) for a in _W8B[1:]]
        else:
            r = [R(0.0)] * 7
        G.r[0x3f9b + i * 6] = _satisf(r)
        if G.b[0x3f58] == 1: break
        G.b[0x3f58] = G.b[0x3f58] + 1


def P9_13b7(m, hwnd):
    """overall satisfaction change G_3fa7 of the current company (G_a54f): weighted sum of capped
    attribute shares, wage-level term (fin.dat), Ukuwirkungsgrad factor (config.pp)"""
    G = m.G
    L = m.frame(0x23c)
    try:
        tot = [sx16(G.w[a] + G.w[a + 2]) for a in _W8B]
        n0 = tot[0]
        if n0 != 0:
            r = [q(t) / q(n0) for t in tot[1:]]
        else:
            r = [R(0.0)] * 7
        # r[0]=loc_18 r[1]=loc_1e r[2]=loc_24 r[3]=loc_2a r[4]=loc_30 r[5]=loc_36 r[6]=loc_3c
        P.P2_3abd(m, hwnd, G.w[CUR_U])
        u = G.w[CUR_U]
        P.P1_34c9(m, *L.ptr(-0x3e), u, G.w[ALT_SEL + u * 2])
        t0 = q(L.w[-0x3e]) * K(0x8d78, 0x6e97, 0x0312)       # 0.002
        k4 = K(0x83, 0, 0); k2 = K(0x82, 0, 0); k6 = K(0x83, 0, 0x4000); k8 = K(0x84, 0, 0)
        p10 = K(0xcd7d, 0xcccc, 0x4ccc); p05 = K(0xcd7c, 0xcccc, 0x4ccc); p03 = K(0x297b, 0x8f5c, 0x75c2)
        f = lambda x, cap, sc: P9_0002(m, *_w(x), *_w(cap), *_w(sc))
        r1 = f(G.r[0x4083], k4, p10)
        r2 = f(r[2], k2, p05)
        r3 = f(r[0], k6, p05)
        r4 = f(r[4], k6, p05)
        r5 = f(r[3], k4, p05)
        r6 = f(r[5], k8, p03)
        r7 = f(r[6], k6, p03)
        c002 = K(0x717b, 0x0a3d, 0x23d7)
        v = r7 + c002
        v = v + r6
        v = v - r5
        v = v - r4
        v = v - r3
        v = v - r2
        v = v - r1
        v = v - t0
        G.r[0x3fa7] = v
        if G.r[0x46cb] > 0:
            G.r[0x3fa7] = G.r[0x3fa7] + c002
        P.P1_374e(m, hwnd)
        G.r[0x3fa7] = G.r[0x3fa7] * G.r[0x408a]
        P.P6_3ea5(m, m.ds_seg, 0, 20)      # status line 'Ukuwirkung Faktor ...' (UI)
    finally:
        m.leave(L)


def P9_186d(m, hwnd):
    """open the personnel file (already assigned), compute the satisfaction change of the current
    company and add it to the satisfaction field (G_52f6) of every employee record"""
    G = m.G
    m.reset(PERS_FILE, 95)
    P9_00ca(m)
    P9_0a39(m)
    P9_13b7(m, hwnd)
    if m.filesize(PERS_FILE) == 0:
        pass    # message box 'Dieses U. hat noch keine Mitarbeiter !'
    else:
        n = sx16(m.filesize(PERS_FILE))
        if 1 <= n:
            G.w[0x5543] = 1
            while True:
                m.seek(PERS_FILE, G.w[0x5543] - 1)
                m.read_rec(PERS_FILE, G, PERS_REC)
                G.b[0x3f58] = 0 if G.b[0x52b7] <= 4 else 1
                G.r[0x52f6] = G.r[0x52f6] + G.r[0x3fa7]
                m.seek(PERS_FILE, G.w[0x5543] - 1)
                m.write_rec(PERS_FILE, G, PERS_REC)
                if G.w[0x5543] == n: break
                G.w[0x5543] = G.w[0x5543] + 1
    m.close(PERS_FILE)


# =====================================================================================
#  seg 10: finance step ("kasse.pas"): stocks, payables, receivables, cash, taxes,
#  credit limit, key figures, market shares, interest rate
# =====================================================================================
UCUR = 0x40a2        # int  : company loop counter of the finance step
KDIR = 0x41a4        # string: data path + company number (prefix of '<n>kasse.pas')
KPRE = 0x42a4        # string: line prefix written before every kasse.pas line
KFILE = 0x40a4       # text  : kasse.pas debug/cash-flow protocol
UMSATZ = 0x409c      # Real : turnover of the current company (sum over products)


def _U(m):
    return m.at(m.G.p[U_PTR + m.G.w[UCUR] * 4])


def _UO(m):
    return m.at(m.G.p[UOLD_PTR + m.G.w[UCUR] * 4])


def _cp(dst, doff, src, soff):
    """raw 6-byte Real copy (word moves in the original)"""
    dst.put_bytes(doff, src.bytes_at(soff, 6))


def _kopen(m):
    """AssignText(G_40a4, G_41a4+'kasse.pas'); Append"""
    G = m.G
    m.assign(KFILE, Concat(G.s[KDIR], b'kasse.pas'))
    m.append_text(KFILE)
    if m.inoutres:
        raise RunError(m.ioresult(), 'Append kasse.pas')


def _kline(m, text, x=None):
    """WriteStr(G_42a4); WriteStr(text); [WriteReal(x:12:2)]; WriteLn"""
    m.w_str(KFILE, m.G.s[KPRE])
    m.w_str(KFILE, text.encode('cp437'))
    if x is not None:
        m.w_real(KFILE, x, 12, 2)
    m.w_ln(KFILE)


def P10_013d(m, hwnd):
    """start of kasse.pas: opening cash = old cash + new medium/long-term credits - repayments
    (G_451a, G_452c) - interest due (G_454a) - old bridging credit (G_4677) + special payment
    (sonderz.dat); updates credit balances c09/c03 and shifts the repayment and interest
    schedules one quarter/period ahead"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0ab2)
    G.setstr(KPRE, 16, b' ' * 16)
    U = _U(m); UO = _UO(m)
    m.assign(KFILE, Concat(G.s[KDIR], b'kasse.pas'))
    m.rewrite_text(KFILE)
    _kline(m, '                   ***   K a s s e n b e r i c h t  ***')
    m.w_ln(KFILE)
    _kline(m, '   alter Kassenbestand   : ', UO.r[0xbd9])
    m.w_str(KFILE, G.s[KPRE])
    m.w_str(KFILE, b' + Sonderzahlung         : ')
    m.w_real(KFILE, P.P5_3840(m, G.w[UCUR], hwnd), 12, 2)
    m.w_ln(KFILE)
    _kline(m, ' + aufgen. mittelfr.Kred.: ', U.r[0xc0f])
    _kline(m, ' + aufgen. langfr. Kred. : ', U.r[0xc15])
    _kline(m, ' - Tilgung mittelfr. "   : ', G.r[0x451a])
    _kline(m, ' - Tilgung langfr.   "   : ', G.r[0x452c])
    _kline(m, ' - Zinszahlung           : ', G.r[0x454a])
    _kline(m, ' - alt Überbr.           : ', G.r[0x4677])
    m.close(KFILE)
    sz = P.P5_3840(m, G.w[UCUR], hwnd)
    U.r[0xbd9] = ((((((UO.r[0xbd9] + U.r[0xc0f]) + U.r[0xc15]) - G.r[0x451a]) - G.r[0x452c])
                   - G.r[0x454a]) - G.r[0x4677]) + sz
    U.r[0xc1b] = R(0.0)
    U.r[0xc09] = (UO.r[0xc09] + U.r[0xc0f]) - G.r[0x451a]
    U.r[0xc03] = (UO.r[0xc03] + U.r[0xc15]) - G.r[0x452c]
    _cp(G, 0x451a, G, 0x4520)
    _cp(G, 0x4520, G, 0x4526)
    _cp(G, 0x4526, U, 0xc0f)
    _cp(G, 0x452c, G, 0x4532)
    _cp(G, 0x4532, G, 0x4538)
    _cp(G, 0x4538, G, 0x453e)
    half = R(0.5)
    G.r[0x453e] = (U.r[0xc15] * half) + G.r[0x4544]
    G.r[0x4544] = U.r[0xc15] * half
    _cp(U, 0xc81, G, 0x454a)
    four = K(0x83, 0, 0)
    G.r[0x454a] = (((U.r[0xc0f] * G.r[0xa007]) / four) + G.r[0x4550]) + ((U.r[0xc15] * G.r[0xa00d]) / four)
    G.r[0x4550] = (((U.r[0xc0f] * G.r[0xa007]) / four) + G.r[0x4556]) + ((U.r[0xc15] * G.r[0xa00d]) / four)
    G.r[0x4556] = (((U.r[0xc0f] * G.r[0xa007]) / four) + G.r[0x455c]) + ((U.r[0xc15] * G.r[0xa00d]) / four)
    G.r[0x455c] = ((U.r[0xc15] * G.r[0xa00d]) / four) + G.r[0x4562]
    G.r[0x4562] = ((U.r[0xc15] * half) * G.r[0xa00d]) / four


def P10_0b80(m):
    """investments (Anlagen: overnight b19, medium b1f, long b25 term deposits, securities b2b):
    pay them from cash, book interest income schedules (G_45b0.. per future period) and
    maturities (G_458c.., G_4568..), receive matured amounts and interest, shift schedules"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0ac4)
    U = _U(m); UO = _UO(m)
    four = K(0x83, 0, 0)
    if G.r[0xa02e] > 0:
        G.r[0x45b6] = (((((U.r[0xb19] * G.r[0xa01c]) / four) + G.r[0x45b6]) + ((U.r[0xb1f] * G.r[0xa022]) / four))
                       + ((U.r[0xb25] * G.r[0xa028]) / four)) + ((U.r[0xb2b] * G.r[0xa02e]) / four)
    else:
        G.r[0x45b6] = ((((U.r[0xb19] * G.r[0xa01c]) / four) + G.r[0x45b6]) + ((U.r[0xb1f] * G.r[0xa022]) / four)) \
            + ((U.r[0xb25] * G.r[0xa028]) / four)
        G.r[0x454a] = G.r[0x454a] - ((U.r[0xb2b] * G.r[0xa02e]) / four)
    G.r[0x45bc] = (((U.r[0xb1f] * G.r[0xa022]) / four) + G.r[0x45bc]) + ((U.r[0xb25] * G.r[0xa028]) / four)
    if G.r[0xa03a] > 2:
        G.r[0x45c2] = (((U.r[0xb1f] * G.r[0xa022]) / four) + G.r[0x45c2]) + ((U.r[0xb25] * G.r[0xa028]) / four)
        _cp(G, 0x459e, U, 0xb1f)
    else:
        G.r[0x45c2] = ((U.r[0xb25] * G.r[0xa028]) / four) + G.r[0x45c2]
        G.r[0x4598] = U.r[0xb1f] + G.r[0x4598]
    G.r[0x45c8] = ((U.r[0xb25] * G.r[0xa028]) / four) + G.r[0x45c8]
    if G.r[0xa040] > 4:
        G.r[0x45ce] = (U.r[0xb25] * G.r[0xa028]) / four
        _cp(G, 0x4586, U, 0xb25)
    else:
        G.r[0x4580] = U.r[0xb25] + G.r[0x4580]
    _kopen(m)
    _kline(m, ' - langfr. Anlagen       : ', U.r[0xb25])
    _kline(m, ' - mfr.    Anlagen       : ', U.r[0xb1f])
    _kline(m, ' - Anlagen ges.K.        : ', U.r[0xb19])
    _kline(m, ' - Wepa - Zukauf         : ', U.r[0xb2b])
    _kline(m, ' + Zinsertrag            : ', G.r[0x45b0])
    _kline(m, ' + Wertpapiere verkauft  : ', G.r[0x45a4])
    _kline(m, ' + Anlagerück ges.K.     : ', G.r[0x45aa])
    _kline(m, ' +     "      mittelfr.  : ', G.r[0x458c])
    _kline(m, ' +     "      langfr.    : ', G.r[0x4568])
    m.close(KFILE)
    U.r[0xbd9] = ((((((((U.r[0xbd9] - U.r[0xb19]) - U.r[0xb1f]) - U.r[0xb25]) - U.r[0xb2b]) + G.r[0x45b0])
                    + G.r[0x45a4]) + G.r[0x45aa]) + G.r[0x458c]) + G.r[0x4568]
    U.r[0xb07] = (UO.r[0xb07] + U.r[0xb1f]) - G.r[0x458c]
    U.r[0xb0d] = (UO.r[0xb0d] + U.r[0xb25]) - G.r[0x4568]
    _cp(U, 0xb01, U, 0xb19)
    _cp(U, 0xb13, U, 0xb2b)
    _cp(U, 0xc87, G, 0x45b0)
    _cp(G, 0x45a4, U, 0xb2b)
    _cp(G, 0x45aa, U, 0xb19)
    _cp(G, 0x458c, G, 0x4592)
    _cp(G, 0x4592, G, 0x4598)
    _cp(G, 0x4598, G, 0x459e)
    G.r[0x459e] = R(0.0)
    G.r[0x4586] = R(0.0)
    G.r[0x45ce] = R(0.0)
    for b in range(1, 6):
        _cp(G, 0x4562 + b * 6, G, 0x4568 + b * 6)
        _cp(G, 0x45aa + b * 6, G, 0x45b0 + b * 6)


def P10_197e(m):
    """raw materials (4 kinds): new stock = old stock + delivered (ordered last period) - used;
    moving average price G_44d8[k]; stock value b37, cost of materials used c2d[k]; c2d = total
    purchase cost of the delivered materials"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0ad6)
    U = _U(m); UO = _UO(m)
    old = [None] * 5
    for k in range(1, 5):
        old[k] = UO.r[k * 26 + 0x5dc]
        U.r[k * 26 + 0x5dc] = (q(UO.l[k * 26 + 0x5e8]) - U.r[k * 26 + 0x5e2]) + old[k]
        U.r[k * 6 + 0xc2d] = R(0.0)
        U.r[k * 6 + 0xb37] = R(0.0)
    tot = R(0.0)
    for k in range(1, 5):
        if (old[k] + q(UO.l[k * 26 + 0x5e8])) != 0:
            G.r[0x44d8 + k * 6] = ((G.r[0x44d8 + k * 6] * old[k]) + (UO.r[k * 26 + 0x5ec] * q(UO.l[k * 26 + 0x5e8]))) \
                / (old[k] + q(UO.l[k * 26 + 0x5e8]))
        else:
            G.r[0x44d8 + k * 6] = R(0.0)
        U.r[k * 6 + 0xb37] = U.r[k * 26 + 0x5dc] * G.r[0x44d8 + k * 6]
        U.r[k * 6 + 0xc2d] = U.r[k * 26 + 0x5e2] * G.r[0x44d8 + k * 6]
        tot = (q(UO.l[k * 26 + 0x5e8]) * UO.r[k * 26 + 0x5ec]) + tot
    U.r[0xc2d] = tot


def P10_2005(m):
    """operating supplies (Betriebsstoffe, 3 kinds): stock L 652 = old + bought (L 64e) - used
    (L 656); quantity discount on the list price G_a1f6[k] (2/3.5/5 % from 500/1000/1500 units);
    average price G_44f0[k]; cost of supplies used c4b[k], stock value b4f[k]; c4b = purchase cost"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0ae8)
    U = _U(m); UO = _UO(m)
    oldl = [None] * 4
    price = [None] * 4
    for k in range(1, 4):
        oldl[k] = UO.l[k * 12 + 0x652]
        U.l[k * 12 + 0x652] = oldl[k] + U.l[k * 12 + 0x64e] - U.l[k * 12 + 0x656]
        U.r[k * 6 + 0xc4b] = R(0.0)
        U.r[k * 6 + 0xb4f] = R(0.0)
    for k in range(1, 4):
        qty = U.l[k * 12 + 0x64e]
        if qty < 500:
            price[k] = G.r[0xa1f6 + k * 6]
        if qty >= 500:
            price[k] = G.r[0xa1f6 + k * 6] * R(0.9799999999995634)
        if qty >= 1000:
            price[k] = G.r[0xa1f6 + k * 6] * R(0.9650000000001455)
        if qty >= 0x5dc:
            price[k] = G.r[0xa1f6 + k * 6] * R(0.9499999999998181)
    tot = R(0.0)
    for k in range(1, 4):
        n = sx32(oldl[k] + U.l[k * 12 + 0x64e])
        if n != 0:
            G.r[0x44f0 + k * 6] = ((G.r[0x44f0 + k * 6] * q(oldl[k])) + (q(U.l[k * 12 + 0x64e]) * price[k])) / q(n)
        else:
            G.r[0x44f0 + k * 6] = R(0.0)
        U.r[k * 6 + 0xc4b] = q(U.l[k * 12 + 0x656]) * G.r[0x44f0 + k * 6]
        tot = (q(U.l[k * 12 + 0x64e]) * price[k]) + tot
        U.r[k * 6 + 0xb4f] = q(U.l[k * 12 + 0x652]) * G.r[0x44f0 + k * 6]
    U.r[0xc4b] = tot


def _stock_sales(m, U, UO):
    """per product: available units (old stock + produced + purchased) and sales capped by them;
    returns (rest, sold) lists [1..3] as Reals"""
    rest = [None] * 4; sold = [None] * 4
    for w in range(1, 4):
        rest[w] = q(sx32(U.l[w * 4 + 0x692] + UO.l[w * 8 + 0x676] + U.l[w * 4 + 0x6e6]))
        sold[w] = q(U.l[w * 4 + 0x6ae])
        if sold[w] > rest[w]:
            sold[w] = rest[w]
        rest[w] = rest[w] - sold[w]
    return rest, sold


def P10_287d(m):
    """rented storage (Mietlager): storage need G_47a9 = product stock x volume + supplies stock
    x volume + raw material stock x volume; capacity G_47a3 depends on the scenario
    (env byte 9c91: 'k' 5000, 'm' 10000, 'g' 15000); excess x rate 9e53 = rent costs 71a"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0afa)
    U = _U(m); UO = _UO(m)
    rest, sold = _stock_sales(m, U, UO)
    if G.b[0x9c91] == 107:
        G.r[0x47a3] = K(141, 0, 0x1c40)
    elif G.b[0x9c91] == 109:
        G.r[0x47a3] = K(142, 0, 0x1c40)
    elif G.b[0x9c91] == 103:
        G.r[0x47a3] = K(142, 0, 0x6a60)
    U.r[0x71a] = R(0.0)
    G.r[0x47a9] = R(0.0)
    for w in range(1, 4):
        G.r[0x47a9] = ((G.r[0x9c8c + w * 65] * rest[w]) + G.r[0x47a9]) + (G.r[0x9e29 + w * 6] * q(U.l[w * 12 + 0x652]))
    for w in range(1, 5):
        G.r[0x47a9] = (G.r[0x9d93 + w * 32] * U.r[w * 26 + 0x5dc]) + G.r[0x47a9]
    U.r[0x71a] = R(0.0)
    if G.r[0x47a9] > G.r[0x47a3]:
        U.r[0x71a] = (G.r[0x47a9] - G.r[0x47a3]) * G.r[0x9e53]


def P10_2d9a(m):
    """unit production costs (Herstellkosten) per product, full-cost style:
    material per unit C[p] (G_46fb), supplies per unit D[p] (G_470d, allocated by machine use),
    distribution per sold unit E[p] (G_471f); overhead rates for material (G_474f), production
    (G_4755), administration (G_475b), distribution (G_4761); A[p] = manufacturing cost (G_46d7),
    B[p] = cost price incl. administration and distribution (G_46e9)"""
    G = m.G
    U = _U(m); UO = _UO(m)
    rest, sold = _stock_sales(m, U, UO)
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0b0c)
    A, B, C, D, E = 0x46d7, 0x46e9, 0x46fb, 0x470d, 0x471f
    for w in range(1, 4):
        G.r[A + w * 6] = R(0.0)
    for w in range(1, 4):
        G.r[C + w * 6] = R(0.0)
        G.r[D + w * 6] = R(0.0)
        G.r[E + w * 6] = R(0.0)
    for a in (0x4737, 0x473d, 0x4749, 0x4743):
        G.r[a] = R(0.0)
    for w in range(1, 4):
        if U.l[w * 4 + 0x6e6] == 0:
            G.r[C + w * 6] = R(0.0)
        else:
            for k in range(1, 5):
                if U.r[k * 26 + 0x5e2] > 0:
                    G.r[C + w * 6] = G.r[C + w * 6] + ((G.r[0x9c6e + w * 65 + k * 6] * U.r[k * 6 + 0xc2d]) / U.r[k * 26 + 0x5e2])
    G.r[0x4737] = U.r[0x71a] + G.r[0x4737]
    _unused = (U.r[0xc51] + U.r[0xc57]) + U.r[0xc5d]
    use = {}
    for w in range(1, 4):
        for k in range(1, 5):
            use[w, k] = G.r[0x9c56 + w * 65 + k * 6] * q(U.l[w * 4 + 0x6e6])
    for k in range(1, 5):
        use[0, k] = R(0.0)
        for w in range(1, 4):
            use[0, k] = use[0, k] + use[w, k]
    cap = [None] * 4; supply = [None] * 4; share = [None] * 4
    for w in range(1, 4):
        cap[w] = R(0.0)
        for k in range(1, 5):
            cap[w] = cap[w] + q(ovf16(UO.b[k + 0x6a1] * G.b[0x9d42 + k * 18 + w]))
        supply[w] = q(sx32(UO.l[w * 12 + 0x652] + U.l[w * 12 + 0x64e]))
        if cap[w] == 0:
            share[w] = R(0.0)
        else:
            share[w] = supply[w] / cap[w]
            if share[w] > 1:
                share[w] = K(129, 0, 0)
    sup = [None] * 5
    for k in range(1, 5):
        sup[k] = R(0.0)
        for w in range(1, 4):
            sup[k] = sup[k] + ((G.r[0x44f0 + w * 6] * share[w]) * q(ovf16(UO.b[k + 0x6a1] * G.b[0x9d42 + k * 18 + w])))
    for w in range(1, 4):
        if U.l[w * 4 + 0x6e6] > 0:
            for k in range(1, 5):
                if use[0, k] != 0:
                    G.r[D + w * 6] = G.r[D + w * 6] + (((sup[k] / use[0, k]) * use[w, k]) / q(U.l[w * 4 + 0x6e6]))
    mc = [None] * 5
    for k in range(1, 5):
        mc[k] = R(0.0)
        for j in range(1, 6):
            mc[k] = mc[k] + (U.r[k * 30 + j * 6 + 0x70e] * U.r[j * 6 + 0x988])
    for w in range(1, 4):
        if U.l[w * 4 + 0x6e6] > 0:
            for k in range(1, 5):
                if use[0, k] != 0:
                    G.r[D + w * 6] = G.r[D + w * 6] + (((mc[k] / use[0, k]) * use[w, k]) / q(U.l[w * 4 + 0x6e6]))
    G.r[0x473d] = U.r[0xc69] + G.r[0x473d]
    G.r[0x473d] = U.r[0x6f6] + G.r[0x473d]
    G.r[0x473d] = U.r[0x714] + G.r[0x473d]
    for w in range(1, 4):
        if sold[w] != 0:
            G.r[E + w * 6] = G.r[E + w * 6] + ((((((U.r[w * 6 + 0xa32] + G.r[0x4785 + w * 6]) + U.r[w * 6 + 0xa71])
                                                  + G.r[0x4761 + w * 6]) + U.r[w * 6 + 0xaad]) + G.r[0x4773 + w * 6]) / sold[w])
    _cp(G, 0x479d, U, 0xa00)
    for w in range(1, 4):
        G.r[0x479d] = ((G.r[0x479d] - G.r[0x4785 + w * 6]) - G.r[0x4761 + w * 6]) - G.r[0x4773 + w * 6]
    G.r[0x4749] = (((U.r[0x9dc] + U.r[0x9e2]) + U.r[0x9e8]) + G.r[0x479d]) + U.r[0xc9f]
    L1, L2, L3 = q(U.l[0x6ea]), q(U.l[0x6ee]), q(U.l[0x6f2])
    den = ((L1 * G.r[D + 6]) + (L2 * G.r[D + 12])) + (L3 * G.r[D + 18])
    G.r[0x4755] = G.r[0x473d] / den if den != 0 else R(0.0)
    den = ((L1 * G.r[C + 6]) + (L2 * G.r[C + 12])) + (L3 * G.r[C + 18])
    G.r[0x474f] = G.r[0x4737] / den if den != 0 else R(0.0)
    for w in range(1, 4):
        G.r[A + w * 6] = G.r[C + w * 6] + (G.r[C + w * 6] * G.r[0x474f])
        G.r[A + w * 6] = (G.r[A + w * 6] + G.r[D + w * 6]) + (G.r[D + w * 6] * G.r[0x4755])
    den = ((L1 * G.r[A + 6]) + (L2 * G.r[A + 12])) + (L3 * G.r[A + 18])
    G.r[0x475b] = G.r[0x4749] / den if den != 0 else R(0.0)
    den = ((G.r[E + 6] * sold[1]) + (G.r[E + 12] * sold[2])) + (G.r[E + 18] * sold[3])
    G.r[0x4761] = G.r[0x4743] / den if den != 0 else R(0.0)
    for w in range(1, 4):
        G.r[B + w * 6] = ((G.r[A + w * 6] + G.r[E + w * 6]) + (G.r[E + w * 6] * G.r[0x4761])) + (G.r[A + w * 6] * G.r[0x475b])


def P10_4b67(m):
    """products: stock in units (L 676), mean unit cost of stock (G_44c6[p], weighted average of
    old stock, purchased and produced units), sales limited by stock (L 6ae), cost of goods sold
    (c69), production+purchase cost (b73), closing stock value (b61); turnover G_409c"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0b1e)
    U = _U(m); UO = _UO(m)
    for p in range(1, 4):
        U.l[p * 8 + 0x676] = U.l[p * 4 + 0x692] + UO.l[p * 8 + 0x676] + U.l[p * 4 + 0x6e6]
        if U.l[p * 8 + 0x676] == 0:
            G.r[0x44c6 + p * 6] = R(0.0)
        else:
            G.r[0x44c6 + p * 6] = (((G.r[0x44c6 + p * 6] * q(UO.l[p * 8 + 0x676]))
                                    + (G.r[0x46d7 + p * 6] * q(U.l[p * 4 + 0x6e6])))
                                   + (G.r[0x9e3b + p * 6] * q(U.l[p * 4 + 0x692]))) / q(U.l[p * 8 + 0x676])
        if U.l[p * 4 + 0x6ae] > U.l[p * 8 + 0x676]:
            U.l[p * 4 + 0x6ae] = U.l[p * 8 + 0x676]
        U.l[p * 4 + 0xb87] = U.l[p * 4 + 0x6ae]
        U.r[p * 6 + 0xc69] = q(U.l[p * 4 + 0x6ae]) * G.r[0x44c6 + p * 6]
        U.r[p * 6 + 0xb73] = (G.r[0x46d7 + p * 6] * q(U.l[p * 4 + 0x6e6])) + (G.r[0x9e3b + p * 6] * q(U.l[p * 4 + 0x692]))
        U.l[p * 8 + 0x676] = U.l[p * 8 + 0x676] - U.l[p * 4 + 0xb87]
        U.r[p * 6 + 0xb61] = q(U.l[p * 8 + 0x676]) * G.r[0x44c6 + p * 6]
        U.l[p * 4 + 0xb9f] = 0
        U.r[p * 6 + 0xba9] = R(0.0)
        U.l[p * 4 + 0xb93] = 0
        U.r[p * 6 + 0xbbb] = R(0.0)
        U.r[p * 6 + 0xbbb] = G.r[0x9e3b + p * 6] * q(U.l[p * 4 + 0x692])
        G.r[0x4502 + p * 6] = R(0.0)
    G.r[UMSATZ] = R(0.0)
    for p in range(1, 4):
        G.r[UMSATZ] = (q(U.l[p * 4 + 0x6ae]) * U.r[p * 6 + 0xa02]) + G.r[UMSATZ]


def P10_56a3(m):
    """payables (Verbindlichkeiten): pay last period's payables from cash; new purchases
    (raw materials, supplies, purchased goods, machines, rented storage) are paid at rate c99
    (with discount a064 = Skonto, stored in c93), the rest becomes new payables bfd"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0b30)
    U = _U(m); UO = _UO(m)
    masch = U.r[0x6fc]
    hw = R(0.0)
    for p in range(1, 4):
        hw = (G.r[0x9e3b + p * 6] * q(U.l[p * 4 + 0x692])) + hw
    d = (((U.r[0xc2d] + hw) + U.r[0xc4b]) + masch) + U.r[0x71a]
    U.r[0xbd9] = U.r[0xbd9] - UO.r[0xbfd]
    _kopen(m)
    _kline(m, ' - alte Verb. aus L.u.L. : ', UO.r[0xbfd])
    U.r[0xbfd] = (1 - U.r[0xc99]) * d
    U.r[0xbd9] = U.r[0xbd9] - ((U.r[0xc99] * d) * (1 - G.r[0xa064]))
    m.w_ln(KFILE)
    _kline(m, ' - Hw    : ', hw)
    _kline(m, ' - Rohst.: ', U.r[0xc2d])
    _kline(m, ' - Betr. : ', U.r[0xc4b])
    _kline(m, ' - Masch.: ', masch)
    _kline(m, ' - MLager: ', U.r[0x71a])
    _kline(m, '            ------------')
    _kline(m, '           ', d)
    _kline(m, ' --»Verb.  ', U.r[0xbfd])
    m.w_ln(KFILE)
    _kline(m, ' bez.      ', U.r[0xc99] * d)
    U.r[0xc93] = (U.r[0xc99] * d) * G.r[0xa064]
    _kline(m, ' -Skonto : ', U.r[0xc93])
    _kline(m, '            ------------')
    _kline(m, ' -                         ', (U.r[0xc99] * d) * (1 - G.r[0xa064]))
    m.close(KFILE)


def P10_5fcb(m, hwnd):
    """receivables (Forderungen): collect last period's receivables; turnover + scrap proceeds
    minus bad-debt rate a05e become new receivables bd3; customers paying early (share from the
    firm's discount rate be5, interpolated between a052 and a04c) pay now minus discount c8d"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0b42)
    U = _U(m); UO = _UO(m)
    U.r[0xbd9] = U.r[0xbd9] + UO.r[0xbd3]
    _kopen(m)
    _kline(m, ' + alte Forderungen      : ', UO.r[0xbd3])
    m.w_ln(KFILE)
    _kline(m, ' + Umsatz    : ', G.r[UMSATZ])
    _kline(m, ' + Verschrott: ', U.r[0x70e])
    G.r[UMSATZ] = U.r[0x70e] + G.r[UMSATZ]
    _kline(m, '               -------------')
    _kline(m, ' Umsatzerlöse: ', G.r[UMSATZ])
    _kline(m, '-Ford.ausfall: ', G.r[UMSATZ] * G.r[0xa05e])
    _kline(m, '               ------------')
    U.r[0xbd3] = (1 - G.r[0xa05e]) * G.r[UMSATZ]
    _kline(m, '  FORDERUNGSAUSFALL : ', G.r[0xa05e])
    _kline(m, '               ', U.r[0xbd3])
    m.w_ln(KFILE)
    sz = P.P5_3840(m, G.w[UCUR], hwnd)
    U.r[0xca5] = (G.r[UMSATZ] * G.r[0xa05e]) - sz
    if G.r[0xa058] != 0:
        sk = (((G.r[0xa04c] - G.r[0xa052]) / G.r[0xa058]) * U.r[0xbe5]) + G.r[0xa052]
    else:
        sk = R(0.0)
    _kline(m, ' SKONTOINANSPRUCHNAHME : ', sk)
    _kline(m, ' SKONTOSATZ            : ', U.r[0xbe5])
    _kline(m, ' davon zahlen :', U.r[0xbd3] * sk)
    U.r[0xc8d] = (U.r[0xbd3] * sk) * U.r[0xbe5]
    _kline(m, ' - Skontoaufw :', U.r[0xc8d])
    _kline(m, '               ------------')
    _kline(m, ' +                         ', (U.r[0xbd3] * sk) * (1 - U.r[0xbe5]))
    m.close(KFILE)
    U.r[0xbd9] = U.r[0xbd9] + ((U.r[0xbd3] * sk) * (1 - U.r[0xbe5]))
    U.r[0xbd3] = U.r[0xbd3] * (1 - sk)


def P10_69cd(m):
    """cash: pay research, advertising, distribution per product, market research, personnel
    costs (procurement, development, release, administration), production wages, scrapping
    and maintenance costs, and c9f"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0b54)
    U = _U(m)
    _kopen(m)
    for p in range(1, 4):
        m.w_ln(KFILE)
        _kline(m, ' - Forschung             : ', U.r[p * 6 + 0xaad])
        _kline(m, ' - Werbung               : ', U.r[p * 6 + 0xa32])
        _kline(m, ' - Vertrieb              : ', U.r[p * 6 + 0xa71])
        U.r[0xbd9] = U.r[0xbd9] - U.r[p * 6 + 0xaad]
        U.r[0xbd9] = U.r[0xbd9] - U.r[p * 6 + 0xa32]
        U.r[0xbd9] = U.r[0xbd9] - U.r[p * 6 + 0xa71]
    U.r[0xbd9] = U.r[0xbd9] - U.r[0xae9]
    _kline(m, ' - Mafokosten            : ', U.r[0xae9])
    for a in (0xaef, 0x9dc, 0x9e2, 0x9e8, 0xa00):
        U.r[0xbd9] = U.r[0xbd9] - U.r[a]
    _kline(m, ' - P_kost beschaffung    : ', U.r[0x9dc])
    _kline(m, ' - P_kost entwicklung    : ', U.r[0x9e2])
    _kline(m, ' - P_kost freisetzung    : ', U.r[0x9e8])
    _kline(m, ' - P_kost Verwaltung     : ', U.r[0xa00])
    for a in (0x9f4, 0x6f6, 0x714):
        U.r[0xbd9] = U.r[0xbd9] - U.r[a]
    _kline(m, ' - Lohn Produktion       : ', U.r[0x9f4])
    _kline(m, ' - Verschrottungskosten  : ', U.r[0x6f6])
    _kline(m, ' - Instandhaltungskosten : ', U.r[0x714])
    m.close(KFILE)
    U.r[0xbd9] = U.r[0xbd9] - U.r[0xc9f]


def P10_758e(m):
    """profit and loss: profit before tax bf7 = turnover + production cost (stock change) +
    discount received - materials - personnel - cost of goods sold - other costs + c87 - c81 - ca5;
    profit above the loss carried forward (bdf) is taxed at rate 9ff5 (G_46d1); a negative cash
    balance is turned into an overdraft credit c1b with interest a013 per quarter (G_454a)"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0b66)
    U = _U(m); UO = _UO(m)
    s = R(0.0)
    for p in range(1, 4):
        s = (q(U.l[p * 4 + 0x6ae]) * U.r[p * 6 + 0xa02]) + s
    G.r[0x468f] = s
    s = R(0.0)
    for p in range(1, 4):
        s = (U.r[p * 6 + 0xb73] + s) - U.r[p * 6 + 0xc69]
    G.r[0x4695] = s
    _cp(G, 0x469b, U, 0xc93)
    s = R(0.0)
    for k in range(1, 5):
        s = U.r[k * 6 + 0xc2d] + s
    for k in range(1, 4):
        s = U.r[k * 6 + 0xc4b] + s
    for k in range(1, 4):
        s = U.r[k * 6 + 0xbbb] + s
    G.r[0x46a1] = s
    s = R(0.0)
    for a in (0x9dc, 0x9e2, 0x9e8, 0xa00, 0x9f4):
        s = U.r[a] + s
    G.r[0x46a7] = s
    _cp(G, 0x46ad, U, 0xc69)
    s = R(0.0)
    for a in (0x6f6, 0xae9, 0xc9f, 0xaef, 0x71a, 0x714):
        s = U.r[a] + s
    for p in range(1, 4):
        s = U.r[p * 6 + 0xa32] + s
        s = U.r[p * 6 + 0xaad] + s
        s = U.r[p * 6 + 0xa71] + s
    s = U.r[0xc8d] + s
    G.r[0x46b3] = s
    _cp(G, 0x46b9, U, 0xc87)
    _cp(G, 0x46bf, U, 0xc81)
    _cp(G, 0x46c5, U, 0xca5)
    _cp(G, 0x46cb, U, 0xbf7)
    U.r[0xbf7] = (((((((((G.r[0x468f] + G.r[0x4695]) + G.r[0x469b]) - G.r[0x46a1]) - G.r[0x46a7])
                     - G.r[0x46ad]) - G.r[0x46b3]) + U.r[0xc87]) - U.r[0xc81]) - U.r[0xca5])
    _cp(G, 0x46cb, U, 0xbf7)
    x = U.r[0xbf7]
    x = x - UO.r[0xbdf]
    if x > 0:
        G.r[0x46d1] = x * G.r[0x9ff5]
        U.r[0xbd9] = U.r[0xbd9] - G.r[0x46d1]
        U.r[0xbdf] = R(0.0)
        U.r[0xcb3] = x - G.r[0x46d1]
        _cp(G, 0x46d7, U, 0xcb3)
    else:
        U.r[0xcb3] = R(0.0)
        G.r[0x46d7] = R(0.0)
        G.r[0x46d1] = R(0.0)
        U.r[0xbdf] = UO.r[0xbdf] - U.r[0xbf7]
    if UO.r[0xcb3] > 0:
        U.r[0xbf1] = UO.r[0xbf1] + UO.r[0xcb3]
    _kopen(m)
    _kline(m, ' -  Steuern               ', G.r[0x46d1])
    _kline(m, '                          ------------')
    _kline(m, '  neuer Kassenbestand     ', U.r[0xbd9])
    _kline(m, '                          ============')
    m.close(KFILE)
    if U.r[0xbd9] < 0:
        U.r[0xc1b] = -U.r[0xbd9]
        G.r[0x454a] = ((U.r[0xc1b] * G.r[0xa013]) / K(0x83, 0, 0)) + G.r[0x454a]
        U.r[0xbd9] = R(0.0)


# Exp(Ln(0.975) * k), k = 1..6, exactly as the original runtime (seg24:1a09 = Ln, 1ab2 = Exp)
# computes them; values taken from the original System unit under emulation (rtlemu.py).
_DISC975 = {1: K(40064, 39321, 31129), 2: K(50816, 10485, 29532), 3: K(41600, 42991, 27974),
            4: K(3200, 5872, 26456), 5: K(42624, 31939, 24975), 6: K(63616, 58993, 23531)}
_C07 = R(0.6999999999998181)


def P10_84b4(m):
    """bankruptcy (Konkursverfahren): mark the company bankrupt (cb2) and liquidate: 70% of the
    stock/asset values, discounted securities (0.975^k), 95% of receivables go to cash; payables
    and all credits are paid off; a remaining deficit becomes a loss carried forward"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0b78)
    U = _U(m); UO = _UO(m)
    U.b[0xcb2] = 1
    s = R(0.0)
    for i in range(1, 5):
        for j in range(1, 21):
            o = i * 380 + j * 19 - 0x187
            if not U.b[i + 0x6a1] < j:
                s = U.r[o] + s
            U.r[o] = R(0.0)
    U.r[0xbd9] = U.r[0xbd9] + (s * _C07)
    for i in range(1, 5):
        U.r[0xbd9] = U.r[0xbd9] + (U.r[i * 6 + 0xb37] * _C07)
        U.r[i * 6 + 0xb37] = R(0.0)
        U.r[i * 26 + 0x5dc] = R(0.0)
    for i in range(1, 4):
        U.r[0xbd9] = U.r[0xbd9] + (((U.r[i * 6 + 0xb4f] + U.r[i * 6 + 0xba9]) + U.r[i * 6 + 0xb61]) * _C07)
        U.r[i * 6 + 0xb4f] = R(0.0)
        U.r[i * 6 + 0xba9] = R(0.0)
        U.r[i * 6 + 0xb61] = R(0.0)
        U.l[i * 12 + 0x652] = 0
        U.l[i * 4 + 0xb9f] = 0
        U.l[i * 8 + 0x676] = 0
    for i in range(1, 5):
        U.r[0xbd9] = U.r[0xbd9] + (G.r[0x4586 + i * 6] * _DISC975[i])
        G.r[0x4586 + i * 6] = R(0.0)
        U.r[i * 6 + 0xafb] = R(0.0)
    for i in range(1, 7):
        U.r[0xbd9] = U.r[0xbd9] + (G.r[0x4562 + i * 6] * _DISC975[i])
        G.r[0x4562 + i * 6] = R(0.0)
        G.r[0x45aa + i * 6] = R(0.0)
    U.r[0xbd9] = U.r[0xbd9] + ((G.r[0x45a4] + G.r[0x45aa]) * R(0.9750000000003638))
    G.r[0x45a4] = R(0.0)
    G.r[0x45aa] = R(0.0)
    U.r[0xb31] = R(0.0)
    U.r[0xbd9] = U.r[0xbd9] + (U.r[0xbd3] * R(0.9499999999998181))
    U.r[0xbd3] = R(0.0)
    U.r[0xbd9] = U.r[0xbd9] - U.r[0xbfd]
    U.r[0xbfd] = R(0.0)
    for i in range(1, 4):
        U.r[0xbd9] = U.r[0xbd9] - G.r[0x4514 + i * 6]
        G.r[0x4514 + i * 6] = R(0.0)
    U.r[0xc09] = R(0.0)
    for i in range(1, 6):
        U.r[0xbd9] = U.r[0xbd9] - G.r[0x4526 + i * 6]
        G.r[0x4526 + i * 6] = R(0.0)
        G.r[0x4544 + i * 6] = R(0.0)
    U.r[0xc03] = R(0.0)
    U.r[0xbd9] = U.r[0xbd9] - U.r[0xc1b]
    U.r[0xc1b] = R(0.0)
    U.r[0xc21] = R(0.0)
    U.r[0xc27] = R(0.0)
    U.r[0xbdf] = UO.r[0xbeb] - U.r[0xbd9]
    if U.r[0xbdf] < 0:
        U.r[0xbf1] = -U.r[0xbdf]
        U.r[0xbdf] = R(0.0)
    else:
        U.r[0xbf1] = R(0.0)


def P10_9359(m):
    """credit limit: total credits c27 = long-term c09 + medium c03 + overdraft c1b; securities
    b31; credit headroom cab = (equity) * a001 - credits; negative equity -> bankruptcy; credit
    limit exceeded two periods in a row -> bankruptcy (flag cb1)"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0b8a)
    U = _U(m); UO = _UO(m)
    U.r[0xc21] = U.r[0xc09] + U.r[0xc03]
    U.r[0xc27] = U.r[0xc21] + U.r[0xc1b]
    U.r[0xb31] = R(0.0)
    for i in range(1, 5):
        U.r[0xb31] = U.r[0xb31] + U.r[i * 6 + 0xafb]
    U.r[0xcab] = (((U.r[0xbeb] + U.r[0xbf1]) - U.r[0xbdf]) * G.r[0xa001]) - U.r[0xc27]
    if ((U.r[0xbeb] + U.r[0xbf1]) - U.r[0xbdf]) < 0:
        P10_84b4(m)
    elif U.r[0xcab] < 0:
        U.b[0xcb1] = 1
        if UO.b[0xcb1] != 0:
            P10_84b4(m)
    else:
        U.b[0xcb1] = 0


def P10_9759(m):
    """key figures (Kennzahlen) into fin.dat: return on total capital, return on sales, return on
    equity, liquidity ratio, profit share, turnover per employee, debt/equity ratio"""
    G = m.G
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0b9c)
    U = _U(m)
    ek = (U.r[0xbeb] + U.r[0xbf1]) - U.r[0xbdf]
    fk = ((U.r[0xbfd] + U.r[0xc09]) + U.r[0xc03]) + U.r[0xc1b]
    gk = ek + fk
    if gk != 0:
        G.r[0x45e6] = ((U.r[0xbf7] + U.r[0xc81]) * 100) / gk
    else:
        G.r[0x45e6] = R(0.0)
    if G.r[UMSATZ] != 0:
        G.r[0x45ec] = (U.r[0xbf7] / G.r[UMSATZ]) * 100
    else:
        G.r[0x45ec] = R(0.0)
    if ek > 0:
        G.r[0x45f2] = (U.r[0xbf7] / ek) * 100
    else:
        G.r[0x45f2] = R(0.0)
    if U.r[0xbfd] > 0:
        G.r[0x45f8] = (U.r[0xbd9] / U.r[0xbfd]) * 100
    else:
        G.r[0x45f8] = R(0.0)
    if gk != 0:
        G.r[0x45fe] = (U.r[0xbf7] / gk) * 100
    else:
        G.r[0x45fe] = R(0.0)
    if U.w[0xa06] != 0:
        G.r[0x4604] = (G.r[UMSATZ] - U.r[0xc8d]) / q(U.w[0xa06])
    else:
        G.r[0x4604] = R(0.0)
    G.r[0x460a] = fk / ek


def P10_9c7e(m):
    """balance sheet into fin.dat: assets (stocks, machines, receivables, securities, cash) and
    liabilities (equity, payables, credits); writes oje<n>.pas if both sides differ by > 0.01"""
    G = m.G
    U = _U(m)
    s = R(0.0)
    for k in range(1, 4):
        s = U.r[k * 6 + 0xb4f] + s
    G.r[0x463b] = s
    s = R(0.0)
    for k in range(1, 4):
        s = U.r[k * 6 + 0xb61] + s
    G.r[0x4641] = s
    s = R(0.0)
    for k in range(1, 5):
        s = U.r[k * 6 + 0xb37] + s
    G.r[0x4635] = s
    s = R(0.0)
    for k in range(1, 5):
        G.r[0x460b + k * 6] = R(0.0)
        for j in range(1, 21):
            if U.b[k + 0x6a1] >= j:
                G.r[0x460b + k * 6] = G.r[0x460b + k * 6] + U.r[k * 380 + j * 19 - 0x187]
        s = G.r[0x460b + k * 6] + s
    G.r[0x4629] = s
    _cp(G, 0x4647, U, 0xbd3)
    G.r[0x462f] = U.r[0xb07] + U.r[0xb0d]
    G.r[0x464d] = (U.r[0xbd9] + U.r[0xb01]) + U.r[0xb13]
    G.r[0x4653] = (((((G.r[0x4641] + G.r[0x463b]) + G.r[0x4635]) + G.r[0x4629]) + G.r[0x4647])
                   + G.r[0x462f]) + G.r[0x464d]
    for d, o in ((0x4659, 0xbeb), (0x4689, 0xbfd), (0x4671, 0xc09), (0x466b, 0xc03), (0x4677, 0xc1b)):
        _cp(G, d, U, o)
    U.put_bytes(0xc0f, bytes(18))
    U.put_bytes(0xb19, bytes(24))
    G.r[0x467d] = ((G.r[0x4689] + G.r[0x4671]) + G.r[0x466b]) + G.r[0x4677]
    _cp(G, 0x465f, U, 0xbf1)
    _cp(G, 0x4665, U, 0xbdf)
    G.r[0x4683] = (((G.r[0x4659] + G.r[0x465f]) + U.r[0xcb3]) - G.r[0x4665]) + G.r[0x467d]
    eps = R(0.010000000000005116)
    if (G.r[0x4653] - G.r[0x4683]) > eps or (G.r[0x4653] - G.r[0x4683]) < -eps:
        f = m.local_file()
        m.assign(f, Concat(G.s[0xa56b], b'oje', StrL(G.w[UCUR]), b'.pas'))
        m.rewrite_text(f)
        m.w_ln(f)
        m.w_str(f, b'L  '); m.w_real(f, G.r[0x4653], 17, -1); m.w_ln(f)
        m.w_str(f, b'R  '); m.w_real(f, G.r[0x4683], 17, -1); m.w_ln(f)
        m.w_ln(f)
        m.close(f)
        _cp(G, 0x4653, G, 0x4683)
    G.b[0x4610] = U.b[0xcb2]


def P10_a5fc(m, hwnd):
    """market shares: per product the company's sales (L 6ae) over all companies' sales, x100,
    into fin.dat (G_45ce[p]); cb9 = turnover of product 3 (sic: overwritten per product)"""
    G = m.G
    tot = [None, R(0.0), R(0.0), R(0.0)]
    n = G.b[NU]
    if 1 <= n:
        G.w[UCUR] = 1
        while True:
            P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0bae)
            U = _U(m)
            for p in range(1, 4):
                tot[p] = tot[p] + q(U.l[p * 4 + 0x6ae])
            if G.w[UCUR] == n: break
            G.w[UCUR] = G.w[UCUR] + 1
    n = G.b[NU]
    if 1 <= n:
        G.w[UCUR] = 1
        while True:
            P.P2_3abd(m, hwnd, G.w[UCUR])
            U = _U(m)
            if m.rules >= 2026:
                # RULES2026 #7: total turnover over the three products
                U.r[0xcb9] = R(0.0)
            for p in range(1, 4):
                if m.rules >= 2026:
                    U.r[0xcb9] = U.r[0xcb9] + q(U.l[p * 4 + 0x6ae]) * U.r[p * 6 + 0xa02]
                else:
                    U.r[0xcb9] = q(U.l[p * 4 + 0x6ae]) * U.r[p * 6 + 0xa02]
                if tot[p] > 0:
                    G.r[0x45ce + p * 6] = (q(U.l[p * 4 + 0x6ae]) / tot[p]) * 100
                else:
                    G.r[0x45ce + p * 6] = R(0.0)
            P.P2_3cdf(m, G.w[UCUR])
            if G.w[UCUR] == n: break
            G.w[UCUR] = G.w[UCUR] + 1


def P10_a91f(m):
    """market interest rate for the next period: base rate a01c scaled by the change of the
    market's debt/securities ratio, rounded down to 0.25 %-points, clamped to 0.5 % .. 5.5 %;
    derived rates a022 (+2 %), a028 (+4 %), a007 (+12.5 %), a00d (+9.5 %), a013 (+24.5 %)"""
    G = m.G
    kred = R(0.0); wp = R(0.0); kred0 = R(0.0); wp0 = R(0.0)
    P.P1_3ed8(m, G.w[UCUR], 3, m.ds_seg, 0x0bc0)
    n = G.b[NU]
    if 1 <= n:
        G.w[UCUR] = 1
        while True:
            U = _U(m)
            kred = U.r[0xc27] + kred
            wp = U.r[0xb31] + wp
            if G.w[UCUR] == n: break
            G.w[UCUR] = G.w[UCUR] + 1
    n = G.b[NU]
    if 1 <= n:
        G.w[UCUR] = 1
        while True:
            UO = _UO(m)
            kred0 = UO.r[0xc27] + kred0
            wp0 = UO.r[0xb31] + wp0
            if G.w[UCUR] == n: break
            G.w[UCUR] = G.w[UCUR] + 1
    z1 = wp == 0
    z2 = wp0 == 0
    rmax = K(0x7b7c, 0xae14, 0x6147)       # 0.055
    if z1 or z2 or kred0 == 0:
        z = rmax
    else:
        z = (((((kred / wp) / (kred0 / wp0)) - 1) / 2) + 1) * G.r[0xa01c]
    z = ((Int((Int((z * 10000)) / 25)) * 25) / 10000)
    if z > R(0.05500000000000682):
        z = rmax
    if z < R(0.005000000000002558):
        z = K(0x7179, 0x0a3d, 0x23d7)       # 0.005
    G.r[0xa01c] = z
    G.r[0xa022] = z + R(0.020000000000010232)
    G.r[0xa028] = z + R(0.040000000000020464)
    G.r[0xa007] = z + R(0.125)
    G.r[0xa00d] = z + R(0.09500000000002728)
    G.r[0xa013] = z + R(0.24499999999989086)


def P10_ad03(m, hwnd):
    """finance step for every company that is not bankrupt, then market shares and (from
    period 3 on) the new interest rate"""
    G = m.G
    L = m.frame(0x102)
    try:
        n = G.b[NU]
        if 1 <= n:
            G.w[UCUR] = 1
            while True:
                U = _U(m)
                if U.b[0xcb2] == 0:
                    u = G.w[UCUR]
                    P.P2_3abd(m, hwnd, u)
                    G.setstr(KDIR, 255, StrL(u))
                    G.setstr(KDIR, 255, Concat(G.s[0xa56b], G.s[KDIR]))
                    P.P10_013d(m, hwnd)
                    P.P10_0b80(m)
                    P.P10_197e(m)
                    P.P10_2005(m)
                    P.P10_287d(m)
                    P.P10_2d9a(m)
                    P10_4b67(m)
                    P10_56a3(m)
                    P10_5fcb(m, hwnd)
                    P10_69cd(m)
                    P10_758e(m)
                    P10_9359(m)
                    P10_9c7e(m)
                    P10_9759(m)
                    P.P2_3bbb(m, G.w[UCUR])
                if G.w[UCUR] == n: break
                G.w[UCUR] = G.w[UCUR] + 1
        P10_a5fc(m, hwnd)
        if G.w[PERIOD] > 2:
            P10_a91f(m)
    finally:
        m.leave(L)


def P10_adee(m, hwnd):
    """period 0 only: opening balance sheet of every company into fin.dat (untested: the test
    game does not run period 0)"""
    G = m.G
    n = G.b[NU]
    if not 1 > n:
        G.w[UCUR] = 1
        while True:
            P.P2_3abd(m, hwnd, G.w[UCUR])
            P10_9c7e(m)
            P.P2_3bbb(m, G.w[UCUR])
            if G.w[UCUR] == n: break
            G.w[UCUR] = G.w[UCUR] + 1


def P10_ae3e(m, hwnd):
    """top-level finance step ('Finanzen')"""
    P.P1_3f28(m, 4)
    P10_ad03(m, hwnd)


# =====================================================================================
#  seg 2: fin.dat
# =====================================================================================
def P2_3bbb(m, k):
    """fin.dat: copy record k-1 (this period) to record nU+k-1 (previous period slot), then
    write G_44cc (the new figures) to record k-1"""
    G = m.G
    m.assign(0x4a92, Concat(G.s[0xa56b], b'fin.dat'))
    m.reset(0x4a92, 739)
    m.seek(0x4a92, k - 1)
    m.read_rec(0x4a92, G, 0x47af)
    m.seek(0x4a92, G.b[NU] + k - 1)
    m.write_rec(0x4a92, G, 0x47af)
    m.seek(0x4a92, k - 1)
    m.write_rec(0x4a92, G, 0x44cc)
    m.close(0x4a92)
