"""Personnel, part B: wage/working-time aggregation of the personnel files (segment 8) and the
'Leistungsgrad von Absatz und Verwaltung' report (segment 2).  Faithful port, see ref/__init__.py.

P8_54de  main personnel accounting of 'Neue Periode' (nested in P8_9c17, uses its frame)
P8_4c50  per company: cost per product-minute and qualification (calls nested P8_3ffb)
P8_3ffb  nested in P8_4c50: cost components per qualification from ma_p / mu / bes_u files
P8_10ab  qualification code -> 'a0'..'a4', 'b0'..'b5'
P2_19cb  report: performance level (Leistungsgrad) of sales and administration staff
P2_12fa  nested in P2_19cb: target staffing (Soll-Bestand) per department and qualification
"""
from bprt import *
from . import P

NU = 0xa551
PERIOD = 0xa552
CUR = 0xa54f          # current company (global loop counter)
PATH = 0xa56b
U_PTR = 0xa768
REC = 0x52a3          # personnel record buffer (95 bytes) of file G_5302
F_MU = 0x5302         # file of the personnel records (persdat\MU<u>_P<n>.DAT, A_P<n>.DAT, MUSTER.DAT)
F_AP = 0x5223         # second personnel file variable (A_P<n>.DAT, labour market), buffer G_51c4
F_MA = 0x5144         # persdat\ma_p<n>.dat (840-byte record into G_4dfc)
F_BES = 0x54c0        # persdat\bes_u<u>.dat (95-byte records into G_5461)

def _U(m, u=None):
    G = m.G
    if u is None: u = G.w[CUR]
    return m.at(G.p[U_PTR + u * 4])

def _rep(m, L, off, s):
    """P2_11f4 with a literal: the literal is placed into a string temp of the own frame"""
    L.setstr(off, 255, s)
    P.P2_11f4(m, *L.ptr(off))

def _cp(s):
    return s.encode('cp437')

def _copy_r(dst, doff, src, soff):
    dst.put_bytes(doff, src.bytes_at(soff, 6))

# ====================================================================== seg 8
def P8_10ab(m, qual, seg, off):
    """qualification code -> short name: 0..4 -> 'a0'..'a4' (production), 5..10 -> 'b0'..'b5'"""
    qual &= 0xff
    names = {4: b'a4', 3: b'a3', 2: b'a2', 1: b'a1', 0: b'a0', 10: b'b5', 9: b'b4', 8: b'b3', 7: b'b2', 6: b'b1', 5: b'b0'}
    if qual in names:
        m.at((seg, off)).setstr(0, 80, names[qual])

K_001 = K(0x717a, 0x0a3d, 0x23d7)     # 0.01
K_11 = K(0xcd81, 0xcccc, 0x0ccc)      # 1.1

def P8_3ffb(m, link):
    """nested in P8_4c50: for the current company, sum per qualification (1..11 = code+1) the cost
    components of the personnel file into the parent's 11 records (43 bytes at bp-0x204+i*43):
    +1 wages, +7 overtime cost, +0xd paid hours, +0x13 training cost (ma_p table), +0x19 extra cost,
    +0x1f costs of hiring/firing (bes_u file), +0x25 severance/other.  Then cost per minute:
    company[0x988+q*6] = total cost / (hours*60) for q = 1..5 (production qualifications)."""
    G = m.G
    Lp = m.link(link)
    def rec(i): return Lp.sub(-0x204 + i * 43)
    for i in range(1, 12):
        r = rec(i)
        r.b[0] = (i - 1) & 0xff
        for f in range(1, 0x2a, 2): r.w[f] = 0
    w2 = 11
    m.assign(F_MA, Lp.s[-0x22a])
    m.reset(F_MA, 840)
    if m.ioresult() != 0:
        P.P6_3e11(m, 0, 0); return
    while not m.eof(F_MA):
        m.read_rec(F_MA, G, 0x4dfc)
    m.close(F_MA)
    m.assign(F_MU, Lp.s[-0x27b])
    m.reset(F_MU, 95)
    if m.ioresult() != 0:
        P.P6_3e11(m, 0, 0); return
    while not m.eof(F_MU):
        m.read_rec(F_MU, G, REC)
        b7 = G.b[0x52b7]
        if 0 <= b7 <= 10: Lp.b[-0x2d7] = b7 + 1
        idx = Lp.sb[-0x2d7]
        r = rec(idx)
        if 1 <= Lp.b[-0x2d7] <= 5:
            d = ovf16(G.w[0x52c5] - G.w[0x52de])
            r.r[1] = (q(d) * G.r[0x52b8]) + r.r[1]
            if G.b[0x52dd] != 0:
                r.r[0xd] = q(d) + r.r[0xd]
            else:
                r.r[0xd] = (q(G.w[0x52c5]) + r.r[0xd]) + G.w[0x52cd]
        else:
            r.r[1] = r.r[1] + G.r[0x52b8]
        r.r[7] = (((q(G.w[0x52cd]) * G.r[0x52b8]) * G.r[0x52c7]) * K_001) + r.r[7]
        if G.b[0x52d9] != 0:
            r.r[0x13] = G.r[0x4df6 + idx * 6] + r.r[0x13]
        if G.b[0x52d6] != 0:
            if ovf16(G.w[0x4e7e + idx * 2] + G.w[PERIOD]) == G.w[0x52d7]:
                r.r[0x25] = r.r[0x25] + G.r[0x52cf]
        if G.b[0x52dc] != 0 and G.w[0x52a5] == G.w[0x513c]:
            r.r[0x25] = r.r[0x25] + G.r[0x52cf]
        if G.b[0x52dc] == 1 and G.w[0x52a5] < G.w[0x513c]:
            r.r[0x25] = (G.r[0x52cf] * K_11) + r.r[0x25]
        if G.b[0x52e0] != 0:
            r.r[0x19] = r.r[0x19] + G.r[0x52e1]
    m.close(F_MU)
    m.assign(F_BES, Lp.s[-0x2cc])
    m.reset(F_BES, 95)
    if m.ioresult() == 0:
        while not m.eof(F_BES):
            m.read_rec(F_BES, G, 0x5461)
            b = G.b[0x5475]
            if 0 <= b <= 10: Lp.b[-0x2d7] = b + 1
            idx = Lp.sb[-0x2d7]
            r = rec(idx)
            k = G.b[0x54b3]
            if k == 0: r.r[0x1f] = G.r[0x4f14 + idx * 6] + r.r[0x1f]
            if k == 1: r.r[0x1f] = G.r[0x4f56 + idx * 6] + r.r[0x1f]
            if k == 2: r.r[0x1f] = G.r[0x4f98 + idx * 6] + r.r[0x1f]
        m.close(F_BES)
    else:
        # original bug: only the record of the (finished) loop counter, 11, is cleared
        Lp.w[-0x1e5 + w2 * 43] = 0; Lp.w[-0x1e3 + w2 * 43] = 0; Lp.w[-0x1e1 + w2 * 43] = 0
    Lp.r[-0x50f] = R(0.0)
    for i in range(1, 12):
        r = rec(i)
        Lp.r[-0x50f] = (((((Lp.r[-0x50f] + r.r[1]) + r.r[7]) + r.r[0x13]) + r.r[0x19]) + r.r[0x1f]) + r.r[0x25]
    U = _U(m)
    for i in range(1, 6):
        r = rec(i)
        if r.r[0xd] != 0:
            U.r[i * 6 + 0x988] = (((((r.r[1] + r.r[7]) + r.r[0x13]) + r.r[0x19]) + r.r[0x1f]) + r.r[0x25]) / (r.r[0xd] * 60)
        else:
            U.r[i * 6 + 0x988] = R(0.0)
        if r.r[0xd] != 0:
            Lp.r[-0x533 + i * 6] = (((((r.r[1] + r.r[7]) + r.r[0x13]) + r.r[0x19]) + r.r[0x1f]) + r.r[0x25]) / (r.r[0xd] * 60)
        else:
            Lp.r[-0x533 + i * 6] = R(0.0)

def P8_4c50(m):
    """for every company: build the file names (mu<u>_p<n>, ma_p<n>, bes_u<u>) and let P8_3ffb compute
    the personnel cost per working minute and production qualification (company 0x98e..)"""
    G = m.G
    L = m.frame(0x632)
    try:
        L.b[-0x508] = 0; L.b[-0x509] = 0
        n = G.b[NU]
        for u in range(1, n + 1):
            G.w[CUR] = u
            L.setstr(-0x2d4, 3, StrL(G.w[PERIOD]))
            L.setstr(-0x2d0, 3, StrL(u))
            per = L.s[-0x2d4]; us = L.s[-0x2d0]
            L.setstr(-0x27b, 80, G.s[PATH] + b'persdat\\mu' + us + b'_p' + per + b'.dat')
            L.setstr(-0x22a, 80, G.s[PATH] + b'persdat\\ma_p' + per + b'.dat')
            L.setstr(-0x2cc, 80, G.s[PATH] + b'persdat\\bes_u' + us + b'.dat')
            P8_3ffb(m, L.bp)
    finally:
        m.leave(L)

# parent (P8_9c17) frame offsets used by P8_54de
PF_PGR = -0xebc       # file variable P_GR.DAT
PF_PGRREC = -0xe3c    # its record (0xe3a bytes)
PF_SUMLG = -0x10a4    # Real: sum of performance levels of the company
PF_DEPT = -0x124b     # word
PF_QUAL = -0xec0      # word
PF_NEXT = -0x1245     # word: period + 1
PF_TMP = -0x119d      # string[80]
PF_FN = -0x10fb       # string[80] file name
PF_TMP2 = -0x11ee     # string[80]
PF_COSTQ = -0xf02     # Real[0..10]: wage costs per qualification (current company)
PF_WAGE = -0xc10      # Real[u*11 + q]: average wage
PF_LG = -0x6a6        # Real[u*11 + q]: average performance level (u = 0: labour market)
PF_CNT = -0xe52       # word[u*11 + q]: head count
PF_TOT = -0xf08       # Real: total wage costs
PF_AVGLG = -0x80      # Real[u]: average performance level
PF_EXTRA = -0xf68     # Real: sum of field 0x52e1
PF_TRAIN = -0xc62     # Real[u]: average of field 0x52f6
PF_MWAGE = -0x13c     # Real[q]: labour market average wage
PF_MCNT = -0xbe4      # word[q]: labour market count
PF_MRATIO = -0xf4a    # Real[q]: market performance level*100 / wage
PF_NREC = -0xc86      # word[u]: number of personnel records
PF_OVT = -0xf6e       # Real: overtime cost
PF_LOWER = -0x10a9    # byte[u*11 + q]: wage level below the labour market
PF_LGAV = -0x10aa     # Real: result of P2_19cb

def _mu_name(m, Lp, u, period):
    G = m.G
    Lp.setstr(PF_TMP, 80, StrL(u))
    Lp.setstr(PF_FN, 80, G.s[PATH] + b'PERSDAT\\MU' + Lp.s[PF_TMP] + b'_P')
    Lp.setstr(PF_TMP, 80, StrL(period))
    Lp.setstr(PF_FN, 80, Lp.s[PF_FN] + Lp.s[PF_TMP] + b'.DAT')

def _floor_cap(m):
    """wage floor (G_50fa[q]) and working-hours cap (G_50b8[q]); returns (wage changed, hours changed)"""
    G = m.G
    b7 = G.sb[0x52b7]
    rng(b7, 0, 10)
    a = b = False
    if G.r[0x50fa + b7 * 6] > G.r[0x52b8]:
        G.put_bytes(0x52b8, G.bytes_at(0x50fa + b7 * 6, 6)); a = True
    if G.w[0x52c5] > G.r[0x50b8 + b7 * 6]:
        G.w[0x52c5] = Trunc(G.r[0x50b8 + b7 * 6]); b = True
    return a, b

def P8_54de(m, hwnd, link):
    """nested in P8_9c17: personnel accounting of the period.
    1. per company: working minutes per product line and production qualification (company 0x732..),
       admin cost sums, average performance level;  2. P8_4c50 (cost per minute);
    3. new-period files MU<u>_P<n+1>: training raises the performance level (capped by MAXLG),
       extra cost (company 0x9e2);  4. wage floor and hours cap of the labour market applied to
       MU<u>_P<n+1>, A_P<n+1>, MUSTER.DAT;  5. labour market averages from A_P<n>;
    6. per company: wage costs per qualification, report table 'Lohn-/Gehaltskosten',
       averages into the company record;  7. per company: P2_19cb (performance report)."""
    G = m.G
    Lp = m.link(link)
    L = m.frame(0x108)
    try:
        _p8_54de(m, G, Lp, L, hwnd)
    finally:
        m.leave(L)

def _p8_54de(m, G, Lp, L, hwnd):
    fpgr = (m.ds_seg, Lp.bp + PF_PGR)
    if G.w[PERIOD] > 0:
        m.assign(fpgr, (G.s[PATH] + b'PERSDAT\\MUSTDAT\\P_GR.DAT')[:255])
        m.reset(fpgr, 0xe3a)
        n = sx16(m.filesize(fpgr))
        m.seek(fpgr, n - 1)
        m.read_rec(fpgr, Lp, PF_PGRREC)
        m.close(fpgr)
        # the file variable lives in the parent's frame (compared memory): mirror the FileRec fields
        # the BP runtime leaves there (Mode = fmClosed, RecSize, Name at +0x30). The DOS handle (+0)
        # is not reproducible (emulator handle counter) and is left untouched.
        fr = Lp.sub(PF_PGR)
        fr.w[2] = 0xd7b0; fr.w[4] = 0xe3a
        nm = (G.s[PATH] + b'PERSDAT\\MUSTDAT\\P_GR.DAT')[:79]
        fr.put_bytes(0x30, nm + b'\0')
    # ---------------------------------------------------------------- 1.
    n7 = G.b[NU]
    for u in range(1, n7 + 1):
        G.w[CUR] = u
        U = _U(m)
        Lp.r[PF_SUMLG] = R(0.0)
        for b1 in range(0, 5):
            for b3 in range(0, 4):
                Lp.w[PF_DEPT] = b3 + 1
                Lp.w[PF_QUAL] = b1 + 1
                U.r[Lp.w[PF_DEPT] * 30 + Lp.w[PF_QUAL] * 6 + 0x70e] = R(0.0)
        P.P1_3ed8(m, u, 3, m.ds_seg, 0x09d0)
        _mu_name(m, Lp, u, G.w[PERIOD])
        m.assign(F_MU, Lp.s[PF_FN])
        m.reset(F_MU, 95)
        if m.ioresult() != 0:
            P.P8_01f0(m, *Lp.ptr(PF_FN)); return
        G.w[0x3f1e + u * 2] = m.filesize(F_MU)
        n9 = sx16(m.filesize(F_MU))
        for k in range(1, n9 + 1):
            m.seek(F_MU, k - 1)
            m.read_rec(F_MU, G, REC)
            b7 = G.sb[0x52b7]
            lg = G.r[0x52bf]
            if 0 <= b7 <= 4:
                if G.b[0x52d9] == 0 and G.b[0x52db] == 0 and ovf16(G.sb[0x52be] + 1) <= 4:
                    Lp.w[PF_DEPT] = G.sb[0x52be] + 1
                    Lp.w[PF_QUAL] = b7 + 1
                    off = Lp.w[PF_DEPT] * 30 + Lp.w[PF_QUAL] * 6 + 0x70e
                    if G.b[0x52dd] != 0:
                        if (R(100.0) - ((q(ovf16(G.w[0x52de] * 60)) * lg) / 100)) != 0:
                            U.r[off] = (U.r[off] + ((q(ovf16(G.w[0x52c5] * 60)) * lg) / 100)) - ((q(ovf16(G.w[0x52de] * 60)) * lg) / 100)
                        else:
                            U.r[off] = R(0.0)
                    else:
                        if (((q(ovf16(G.w[0x52cd] * 60)) * lg) / 100) + 100) != 0:
                            U.r[off] = (U.r[off] + ((q(ovf16(G.w[0x52c5] * 60)) * lg) / 100)) + ((q(ovf16(G.w[0x52cd] * 60)) * lg) / 100)
                        else:
                            U.r[off] = R(0.0)
            elif 5 <= b7 <= 10:
                _copy_r(G, 0x52ed, G, 0x52b8)
                Lp.r[PF_COSTQ + b7 * 6] = Lp.r[PF_COSTQ + b7 * 6] + G.r[0x52ed]
                o = u * 66 + b7 * 6
                Lp.r[PF_WAGE + o] = Lp.r[PF_WAGE + o] + G.r[0x52b8]
                Lp.r[PF_LG + o] = Lp.r[PF_LG + o] + (G.r[0x52bf] / 100)
                Lp.r[PF_TOT] = Lp.r[PF_TOT] + G.r[0x52ed]
                Lp.w[PF_CNT + u * 22 + b7 * 2] = Lp.w[PF_CNT + u * 22 + b7 * 2] + 1
            Lp.r[PF_SUMLG] = Lp.r[PF_SUMLG] + G.r[0x52bf]
        if G.w[0x3f1e + u * 2] != 0:
            Lp.r[PF_AVGLG + u * 6] = Lp.r[PF_SUMLG] / G.w[0x3f1e + u * 2]
        U.r[0x7aa] = R(0.0)
        m.close(F_MU)
    # ---------------------------------------------------------------- 2.
    P.P8_4c50(m)
    # ---------------------------------------------------------------- 3.
    n7 = G.b[NU]
    if n7 >= 1: G.w[CUR] = 1
    while n7 >= 1:
        u = G.w[CUR]
        U = _U(m)
        Lp.r[PF_EXTRA] = R(0.0)
        P.P1_3ed8(m, u, 1, m.ds_seg, 0x09da)
        U.r[0x9e2] = R(0.0)
        _mu_name(m, Lp, u, Lp.w[PF_NEXT])
        m.assign(F_MU, Lp.s[PF_FN])
        m.reset(F_MU, 95)
        if m.ioresult() != 0:
            P.P8_01f0(m, *Lp.ptr(PF_FN)); return
        P.P1_3ed8(m, u, 3, m.ds_seg, 0x09e5)
        Lp.r[PF_TRAIN + u * 6] = R(0.0)
        if G.w[PERIOD] > 0:
            P.P9_186d(m, hwnd)
        m.reset(F_MU, 95)
        u = G.w[CUR]; U = _U(m)
        Lp.r[PF_TRAIN + u * 6] = R(0.0)
        Lp.r[PF_AVGLG + u * 6] = R(0.0)
        P.P1_374e(m, hwnd)
        u = G.w[CUR]; U = _U(m)
        n9 = sx16(m.filesize(F_MU))
        for k in range(1, n9 + 1):
            m.seek(F_MU, k - 1)
            m.read_rec(F_MU, G, REC)
            Lp.r[PF_EXTRA] = Lp.r[PF_EXTRA] + G.r[0x52e1]
            G.r[0x52e1] = R(0.0)
            if not (G.r[0x52f6] > 0):
                G.r[0x52f6] = R(0.0)
            Lp.r[PF_TRAIN + u * 6] = Lp.r[PF_TRAIN + u * 6] + G.r[0x52f6]
            G.r[0x52bf] = ((((G.r[0x52f6] - 1) / 3) + 1) * G.r[0x52bf])
            if G.r[0x52bf] > G.r[0x4096]:
                _copy_r(G, 0x52bf, G, 0x4096)
            Lp.r[PF_AVGLG + u * 6] = Lp.r[PF_AVGLG + u * 6] + G.r[0x52bf]
            m.seek(F_MU, k - 1)
            m.write_rec(F_MU, G, REC)
        fs = m.filesize(F_MU)
        if fs != 0:
            Lp.r[PF_TRAIN + u * 6] = Lp.r[PF_TRAIN + u * 6] / fs
        fs = m.filesize(F_MU)
        if fs != 0:
            Lp.r[PF_AVGLG + u * 6] = Lp.r[PF_AVGLG + u * 6] / fs
        _copy_r(U, 0x9e2, Lp, PF_EXTRA)
        m.close(F_MU)
        if G.w[CUR] == n7: break
        G.w[CUR] = G.w[CUR] + 1
    # ---------------------------------------------------------------- 4.
    n7 = G.b[NU]
    for u in range(1, n7 + 1):
        G.w[CUR] = u
        U = _U(m)
        _mu_name(m, Lp, u, Lp.w[PF_NEXT])
        m.assign(F_MU, Lp.s[PF_FN])
        m.reset(F_MU, 95)
        if m.ioresult() != 0:
            P.P8_01f0(m, *Lp.ptr(PF_FN)); return
        P.P1_3ed8(m, u, 3, m.ds_seg, 0x09f2)
        n9 = sx16(m.filesize(F_MU))
        for k in range(1, n9 + 1):
            m.seek(F_MU, k - 1)
            m.read_rec(F_MU, G, REC)
            b7 = G.b[0x52b7]
            if b7 > 9 or G.b[0x52dd] != 0 or G.b[0x52da] != 0:
                continue
            cst = {0: (135, 0, 0x7a00), 1: (136, 0, 512), 2: (136, 0, 512), 3: (136, 0, 0x700), 4: (136, 0, 0xc00)}
            if b7 in cst:
                w = cst[b7]
                G.w[0x52c7] = w[0]; G.w[0x52c9] = w[1]; G.w[0x52cb] = w[2]
                P.P8_11bc(m, m.ds_seg, 0x52b7, *L.ptr(-2))
                b2 = L.sb[-2]
                _copy_r(U, b2 * 6 + 0x96a, G, 0x52c7)
                U.r[b2 * 6 + 0x946] = q(G.w[0x52cd])
            _floor_cap(m)
            m.seek(F_MU, k - 1)
            m.write_rec(F_MU, G, REC)
        m.close(F_MU)
    # A_P<n+1>.DAT and MUSTER.DAT
    for which in (0, 1):
        if which == 0:
            Lp.setstr(PF_TMP, 80, StrL(Lp.w[PF_NEXT]))
            Lp.setstr(PF_FN, 80, G.s[PATH] + b'PERSDAT\\A_P' + Lp.s[PF_TMP] + b'.DAT')
        else:
            Lp.setstr(PF_TMP, 80, StrL(Lp.w[PF_NEXT]))
            Lp.setstr(PF_FN, 80, G.s[PATH] + b'PERSDAT\\MUSTDAT\\MUSTER.DAT')
        m.assign(F_MU, Lp.s[PF_FN])
        m.reset(F_MU, 95)
        if m.ioresult() != 0:
            P.P8_01f0(m, *Lp.ptr(PF_FN)); return
        n7 = sx16(m.filesize(F_MU))
        for k in range(1, n7 + 1):
            m.seek(F_MU, k - 1)
            m.read_rec(F_MU, G, REC)
            b7 = G.b[0x52b7]
            if b7 > 9 or G.b[0x52dd] != 0 or G.b[0x52da] != 0:
                continue
            b7 = G.sb[0x52b7]
            if G.r[0x50fa + b7 * 6] > G.r[0x52b8]:
                _copy_r(G, 0x52b8, G, 0x50fa + b7 * 6)
                m.seek(F_MU, k - 1); m.write_rec(F_MU, G, REC)
            if G.w[0x52c5] > G.r[0x50b8 + b7 * 6]:
                G.w[0x52c5] = Trunc(G.r[0x50b8 + b7 * 6])
                m.seek(F_MU, k - 1); m.write_rec(F_MU, G, REC)
        m.close(F_MU)
    # ---------------------------------------------------------------- 5. labour market (A_P<n>.DAT)
    for b1 in range(0, 11):
        Lp.w[PF_MWAGE + b1 * 6] = 0xaf6d; Lp.w[PF_MWAGE + b1 * 6 + 2] = 0xbd05; Lp.w[PF_MWAGE + b1 * 6 + 4] = 0x637
        Lp.w[PF_LG + b1 * 6] = 0x1b70; Lp.w[PF_LG + b1 * 6 + 2] = 0xac47; Lp.w[PF_LG + b1 * 6 + 4] = 0x27c5
        Lp.w[PF_MCNT + b1 * 2] = 0
    Lp.setstr(PF_TMP, 80, StrL(G.w[PERIOD]))
    Lp.setstr(PF_FN, 80, G.s[PATH] + b'PERSDAT\\A_P' + Lp.s[PF_TMP] + b'.DAT')
    m.assign(F_AP, Lp.s[PF_FN])
    m.reset(F_AP, 95)
    if m.ioresult() != 0:
        P.P8_01f0(m, *Lp.ptr(PF_FN)); return
    G.w[CUR] = 0
    P.P1_3ed8(m, 0, 3, m.ds_seg, 0x09fd)
    n7 = sx16(m.filesize(F_AP))
    for k in range(1, n7 + 1):
        m.seek(F_AP, k - 1)
        m.read_rec(F_AP, G, 0x51c4)
        i = G.sb[0x51d8]
        Lp.r[PF_MWAGE + i * 6] = Lp.r[PF_MWAGE + i * 6] + G.r[0x51e0]
        Lp.r[PF_LG + i * 6] = Lp.r[PF_LG + i * 6] + G.r[0x51d9]
        Lp.w[PF_MCNT + i * 2] = Lp.w[PF_MCNT + i * 2] + 1
    m.close(F_AP)
    for b2 in range(0, 6):
        G.w[0x9e81 + b2 * 2] = 0
    for b1 in range(0, 11):
        L.b[-1] = b1
        P.P8_11bc(m, *L.ptr(-1), *L.ptr(-2))
        b2 = L.sb[-2]
        c = Lp.w[PF_MCNT + b1 * 2]
        G.w[0x9e81 + b2 * 2] = ovf16(G.w[0x9e81 + b2 * 2] + c)
        if c != 0:
            Lp.r[PF_LG + b1 * 6] = Lp.r[PF_LG + b1 * 6] / c
            Lp.r[PF_MWAGE + b1 * 6] = Lp.r[PF_MWAGE + b1 * 6] / c
        if Lp.r[PF_MWAGE + b1 * 6] != 0:
            Lp.r[PF_MRATIO + b1 * 6] = (Lp.r[PF_LG + b1 * 6] * 100) / Lp.r[PF_MWAGE + b1 * 6]
    L.b[-2] = 5
    G.w[0x9e81 + 5 * 2] = 0
    for b1 in range(5, 11):
        L.b[-1] = b1
        G.w[0x9e81 + 5 * 2] = ovf16(G.w[0x9e81 + 5 * 2] + Lp.w[PF_MCNT + b1 * 2])
    # ---------------------------------------------------------------- 6. wage costs per company
    n7 = G.b[NU]
    for u in range(1, n7 + 1):
        G.w[CUR] = u
        U = _U(m)
        P.P1_3ed8(m, u, 3, m.ds_seg, 0x0a09)
        _mu_name(m, Lp, u, G.w[PERIOD])
        m.assign(F_MU, Lp.s[PF_FN])
        m.reset(F_MU, 95)
        if m.ioresult() != 0:
            P.P8_01f0(m, *Lp.ptr(PF_FN)); return
        Lp.w[PF_NREC + u * 2] = m.filesize(F_MU)
        U.r[0xa00] = R(0.0)
        U.w[0xa06] = m.filesize(F_MU)
        U.r[0x9f4] = R(0.0)
        for b1 in range(0, 11):
            Lp.r[PF_COSTQ + b1 * 6] = R(0.0)
            Lp.r[PF_WAGE + u * 66 + b1 * 6] = R(0.0)
            Lp.r[PF_LG + u * 66 + b1 * 6] = R(0.0)
            Lp.w[PF_CNT + u * 22 + b1 * 2] = 0
        Lp.r[PF_TOT] = R(0.0)
        Lp.r[PF_OVT] = R(0.0)
        P.P1_3ed8(m, u, 3, m.ds_seg, 0x0a09)
        n9 = sx16(m.filesize(F_MU))
        for k in range(1, n9 + 1):
            m.seek(F_MU, k - 1)
            m.read_rec(F_MU, G, REC)
            b7 = G.sb[0x52b7]
            o = u * 66 + b7 * 6
            if 0 <= b7 <= 4:
                if G.b[0x52dd] == 0:
                    G.r[0x52ed] = q(G.w[0x52c5]) * G.r[0x52b8]
                    if G.b[0x52db] == 0 and G.b[0x52d9] == 0:
                        G.r[0x52ed] = (((q(G.w[0x52cd]) * G.r[0x52b8]) * G.r[0x52c7]) / 100) + G.r[0x52ed]
                        Lp.r[PF_OVT] = (((q(G.w[0x52cd]) * G.r[0x52b8]) * G.r[0x52c7]) / 100) + Lp.r[PF_OVT]
                else:
                    G.r[0x52ed] = q(ovf16(G.w[0x52c5] - G.w[0x52de])) * G.r[0x52b8]
                Lp.r[PF_COSTQ + b7 * 6] = Lp.r[PF_COSTQ + b7 * 6] + G.r[0x52ed]
                Lp.r[PF_WAGE + o] = Lp.r[PF_WAGE + o] + G.r[0x52b8]
                Lp.r[PF_LG + o] = Lp.r[PF_LG + o] + (G.r[0x52bf] / 100)
                Lp.w[PF_CNT + u * 22 + b7 * 2] = Lp.w[PF_CNT + u * 22 + b7 * 2] + 1
                U.r[0x9f4] = U.r[0x9f4] + G.r[0x52ed]
                Lp.r[PF_TOT] = Lp.r[PF_TOT] + G.r[0x52ed]
            elif 5 <= b7 <= 10:
                _copy_r(G, 0x52ed, G, 0x52b8)
                Lp.r[PF_COSTQ + b7 * 6] = Lp.r[PF_COSTQ + b7 * 6] + G.r[0x52ed]
                Lp.r[PF_WAGE + o] = Lp.r[PF_WAGE + o] + G.r[0x52b8]
                Lp.r[PF_LG + o] = Lp.r[PF_LG + o] + (G.r[0x52bf] / 100)
                Lp.r[PF_TOT] = Lp.r[PF_TOT] + G.r[0x52ed]
                Lp.w[PF_CNT + u * 22 + b7 * 2] = Lp.w[PF_CNT + u * 22 + b7 * 2] + 1
                U.r[0xa00] = U.r[0xa00] + G.r[0x52ed]
            m.seek(F_MU, k - 1)
            m.write_rec(F_MU, G, REC)
        m.close(F_MU)
        G.w[0x3ef6 + u * 2] = 1
        P.P1_3ed8(m, u, 2, m.ds_seg, 0x0a14)
        Lp.setstr(PF_TMP, 80, _cp(' ¥PERSONALBEREICH¥ '))
        P.P2_11f4(m, *Lp.ptr(PF_TMP))
        Lp.setstr(PF_TMP, 80, b' ')
        P.P2_11f4(m, *Lp.ptr(PF_TMP))
        for s in ('  ', ' ¥1. Entscheidungsdaten des Unternehmens¥ ', ' ',
                  ' ΦLohn-/Gehaltskosten pro Qualifikationsstufe (inkl. Kurzarb./ÜStd.)Φ: ', ' ',
                  '  Q. │ Anz. │ Lohn-/Gehaltskosten │ L.grad │ Vergleich zum Arbeitsmarkt ',
                  ' ────┼──────┼─────────────────────┼────────┼───────────────────────────'):
            _rep(m, L, -0x107, _cp(s))
        P.P1_3ed8(m, u, 3, m.ds_seg, 0x0a09)
        for b2 in range(0, 6):
            U.w[b2 * 2 + 0x8e6] = 0
        for b1 in range(0, 11):
            L.b[-1] = b1
            P.P8_11bc(m, *L.ptr(-1), *L.ptr(-2))
            b2 = L.sb[-2]
            co = PF_CNT + u * 22 + b1 * 2
            o = u * 66 + b1 * 6
            U.w[b2 * 2 + 0x8e6] = ovf16(U.w[b2 * 2 + 0x8e6] + Lp.w[co])
            if Lp.w[co] != 0:
                if Lp.w[co] == 0:
                    Lp.w[co] = -1
                Lp.r[PF_WAGE + o] = Lp.r[PF_WAGE + o] / Lp.w[co]
                _copy_r(U, b2 * 6 + 0x8fe, Lp, PF_WAGE + o)
                Lp.r[PF_LG + o] = Lp.r[PF_LG + o] / Lp.w[co]
                _copy_r(U, b2 * 6 + 0x922, Lp, PF_LG + o)
                if Lp.r[PF_LG + o] != 0:
                    U.w[b2 * 2 + 0x8f2] = Round(q(ovf16(Lp.w[co] * 100)) / Lp.r[PF_LG + o])
                if Lp.r[PF_LG + o] == 0:
                    Lp.w[PF_LG + o] = 0xe273; Lp.w[PF_LG + o + 2] = 0x1758; Lp.w[PF_LG + o + 4] = 0x51b7
                if Lp.r[PF_MRATIO + b1 * 6] > (Lp.r[PF_WAGE + o] / Lp.r[PF_LG + o]):
                    Lp.b[PF_LOWER + u * 11 + b1] = 1
            P8_10ab(m, b1, *Lp.ptr(PF_TMP2))
            Lp.setstr(PF_TMP, 80, b'  ' + Lp.s[PF_TMP2] + _cp(' │ '))
            Lp.setstr(PF_TMP2, 80, StrL(Lp.w[co], 4))
            Lp.setstr(PF_TMP, 80, Lp.s[PF_TMP] + Lp.s[PF_TMP2] + _cp(' │ '))
            Lp.setstr(PF_TMP2, 80, StrR(Lp.r[PF_COSTQ + b1 * 6], 12, 2))
            Lp.setstr(PF_TMP, 80, Lp.s[PF_TMP] + Lp.s[PF_TMP2] + _cp(' [DM]   │ '))
            Lp.setstr(PF_TMP2, 80, StrR(Lp.r[PF_LG + o] * 100, 6, 2))
            Lp.setstr(PF_TMP, 80, Lp.s[PF_TMP] + Lp.s[PF_TMP2] + _cp(' │ '))
            if Lp.b[PF_LOWER + u * 11 + b1] == 0:
                Lp.setstr(PF_TMP2, 80, b'gleiches/besseres Lohnniv.')
            else:
                Lp.setstr(PF_TMP2, 80, b'       geringeres Lohnniv.')
            Lp.setstr(PF_TMP, 80, Lp.s[PF_TMP] + Lp.s[PF_TMP2])
            P.P2_11f4(m, *Lp.ptr(PF_TMP))
        for s in ('  ', '"Gleiches/besseres Lohnniveau" im Vergleich zum Arbeitsmarkt bewirkt,',
                  'daß sich die Arbeitssuchenden dieser Qualifikationsstufe eher bei diesem',
                  'als bei einem Unternehmen mit "geringerem Lohnniveau" bewerben.'):
            _rep(m, L, -0x107, _cp(s))
        w = PF_WAGE + u * 66
        U.r[0x91c] = (((((Lp.r[w + 30] + Lp.r[w + 36]) + Lp.r[w + 42]) + Lp.r[w + 48]) + Lp.r[w + 54]) + Lp.r[w + 60]) / 6
        w = PF_LG + u * 66
        U.r[0x940] = (((((Lp.r[w + 30] + Lp.r[w + 36]) + Lp.r[w + 42]) + Lp.r[w + 48]) + Lp.r[w + 54]) + Lp.r[w + 60]) / 6
        _copy_r(U, 0x9ee, Lp, PF_TOT)
        P.P1_3ed8(m, u, 2, m.ds_seg, 0x0a14)
        _rep(m, L, -0x107, b'  ')
        Lp.setstr(PF_TMP, 80, _cp('    ΦLohnkosten insgesamtΦ            : '))
        Lp.setstr(PF_TMP2, 80, StrR(Lp.r[PF_TOT], 16, 2))
        Lp.setstr(PF_TMP, 80, Lp.s[PF_TMP] + Lp.s[PF_TMP2])
        P.P2_11f4(m, *Lp.ptr(PF_TMP))
        Lp.setstr(PF_TMP, 80, _cp('            davon Überstundenkosten : '))
        Lp.setstr(PF_TMP2, 80, StrR(Lp.r[PF_OVT], 16, 2))
        Lp.setstr(PF_TMP, 80, Lp.s[PF_TMP] + Lp.s[PF_TMP2])
        P.P2_11f4(m, *Lp.ptr(PF_TMP))
        _rep(m, L, -0x107, b' ')
    # ---------------------------------------------------------------- 7. performance report
    n7 = G.b[NU]
    for u in range(1, n7 + 1):
        G.w[CUR] = u
        P.P1_3ed8(m, u, 3, m.ds_seg, 0x0a1e)
        _mu_name(m, Lp, u, G.w[PERIOD])
        m.assign(F_MU, Lp.s[PF_FN])
        m.reset(F_MU, 95)
        if m.ioresult() != 0:
            P.P8_01f0(m, *Lp.ptr(-0x10fb)); return
        Lp.r[PF_LGAV] = R(0.0)
        P.P2_19cb(m, *Lp.ptr(PF_LGAV))
        m.close(F_MU)

# ====================================================================== seg 2
def P2_12fa(m, cseg, coff, link):
    """nested in P2_19cb: target staffing (Soll-Bestand) of the four departments (marketing, R&D,
    sales, administration) per admin qualification b1..b5 (weights 1,1,3,2,1 of 8).
    Base per department: marketing = sum of company 0xa38.. /20000, R&D = 0xab3.. /20000,
    sales = 0xa77.. /20000 (budgets in DM), administration = (company 0xa06 div 20) + 1 (head count / 20)."""
    Lp = m.link(link)
    U = m.at((cseg, coff))
    Lp.w[-0x3b6] = 1; Lp.w[-0x3b4] = 1; Lp.w[-0x3b2] = 3; Lp.w[-0x3b0] = 2; Lp.w[-0x3ae] = 1
    Lp.w[-0x3b8] = Lp.w[-0x3b6] + Lp.w[-0x3b4] + Lp.w[-0x3b2] + Lp.w[-0x3b0] + Lp.w[-0x3ae]
    for i in range(1, 5):
        for j in range(1, 6):
            Lp.w[-0x406 + i * 10 + j * 2] = 0
    for i in range(1, 4):
        Lp.r[-0x3d0 + i * 6] = R(0.0)
    for i in range(1, 4):
        Lp.r[-0x3ca] = U.r[i * 6 + 0xa32] + Lp.r[-0x3ca]
    for i in range(1, 4):
        Lp.r[-0x3c4] = U.r[i * 6 + 0xaad] + Lp.r[-0x3c4]
    for i in range(1, 4):
        Lp.r[-0x3be] = U.r[i * 6 + 0xa71] + Lp.r[-0x3be]
    for i in range(1, 4):
        Lp.w[-0x3d4 + i * 2] = Round((Lp.r[-0x3d0 + i * 6] / 1000) / 20)
    Lp.w[-0x3cc] = idiv(U.w[0xa06], 20) + 1
    for i in range(1, 5):
        for j in range(1, 6):
            Lp.w[-0x406 + i * 10 + j * 2] = Round((q(Lp.w[-0x3d4 + i * 2]) / Lp.w[-0x3b8]) * Lp.w[-0x3b8 + j * 2])

_DEPT_SHORT = {1: b'Mark. ', 2: b'FuE   ', 3: b'Vertr.', 4: b'Verw. '}
_DEPT_LONG = {1: b'Marketing  ', 2: b'FuE        ', 3: b'Vertrieb   ', 4: b'Verwaltung '}

def P2_19cb(m, aseg, aoff):
    """report (BER_u.TXT) of the performance level (Leistungsgrad) of the admin staff: target vs actual
    head count per department and qualification, LG per department = mean over b-qualifications of
    actual/target (>= 1), mean LG of all admin staff from the personnel file; result^ = mean of the five
    values; company[0x8fc] = Round(sum of admin LG/100 * result) = 'equivalent 100 % admin staff'."""
    G = m.G
    L = m.frame(0x52c)
    try:
        _p2_19cb(m, G, L, aseg, aoff)
    finally:
        m.leave(L)

def _p2_19cb(m, G, L, aseg, aoff):
    u = G.w[CUR]
    rng(u, 1, 20)
    P2_12fa(m, *G.p[U_PTR + u * 4], L.bp)
    for i in range(1, 5):
        G.w[0x5543] = i
        for k in range(1, 6):
            L.w[-0x434 + i * 10 + k * 2] = 0
    n_b5 = 0
    rep = lambda s: _rep(m, L, -0x52c, s)
    rep(b' ')
    rep(b' Leistungsgrad von Absatz und Verwaltung (der letzten Per.):')
    rep(b' ')
    Rc = R(0.0); R12 = R(0.0); w4 = 0; w6 = 0
    n = sx16(m.filesize(F_MU))
    for i in range(1, n + 1):
        G.w[0x5543] = i
        m.seek(F_MU, i - 1)
        m.read_rec(F_MU, G, REC)
        b7 = G.b[0x52b7]; be = G.b[0x52be]
        if 5 <= b7 <= 9 and 4 <= be <= 7:
            o = -0x434 + (be - 3) * 10 + (b7 - 4) * 2
            L.w[o] = L.w[o] + 1
        if b7 == 10:
            n_b5 += 1
        if b7 <= 4:
            R12 = ((R(1.0) * G.r[0x52bf]) / 100) + R12
            w4 += 1
        if 5 <= b7 <= 10:
            Rc = ((R(1.0) * G.r[0x52bf]) / 100) + Rc
            w6 += 1
    rep(b'       Soll - Bestand       Ist - Bestand')
    rep(b'       b0 b1 b2 b3 b4 b5    b0 b1 b2 b3 b4 b5')
    for i in range(1, 5):
        G.w[0x5543] = i
        s = _DEPT_SHORT[i]
        for k in range(1, 6):
            s = (s + StrL(L.w[-0x406 + i * 10 + k * 2], 3))[:255]
        s = s + b'      '
        for k in range(1, 6):
            s = (s + StrL(L.w[-0x434 + i * 10 + k * 2], 3))[:255]
        if i == 4:
            s = s + StrL(n_b5, 3)
        rep(s)
        rep(b' ')
    lgd = {}
    for i in range(1, 5):
        G.w[0x5543] = i
        r = R(0.0)
        for k in range(1, 6):
            soll = L.w[-0x406 + i * 10 + k * 2]
            if soll > 0:
                r = (q(L.w[-0x434 + i * 10 + k * 2]) / soll) + r
            else:
                r = r + 1
        if r < 1:
            r = R(1.0)
        r = r / 5
        lgd[i] = r
        s = StrL(i, 2) + b'.  ' + _DEPT_LONG[i] + b'                            -->  LG: ' + StrR(r * 100, 8, 2)
        rep(s)
    s25b = b' 5.  Mittlerer Leistungsgrad aller Verw.mit.--> '
    Rb6 = R(0.0); c14 = 0
    n = sx16(m.filesize(F_MU))
    for i in range(1, n + 1):
        G.w[0x5543] = i
        m.seek(F_MU, i - 1)
        m.read_rec(F_MU, G, REC)
        b7 = G.sb[0x52b7]
        if 5 <= b7 <= 10:
            c14 += 1
            Rb6 = (G.r[0x52bf] / 100) + Rb6
    if c14 != 0:
        Rb6 = Rb6 / c14
    else:
        Rb6 = R(0.0)
    s2ac = StrR(Rb6 * 100, 8, 2)[:80]
    s25b = (s25b + b' LG: ' + s2ac)[:80]
    rep(s25b)
    rep(_cp(' ────────────────────────────────────────────────────────────'))
    A = m.at((aseg, aoff))
    A.r[0] = (((((lgd[1] * 100) + (lgd[2] * 100)) + (lgd[3] * 100)) + (lgd[4] * 100)) + (Rb6 * 100)) / 500
    s2ac = StrR(A.r[0] * 100, 8, 2)[:80]
    rep((b' Leistungsgrad Abs./Verw. insgesamt         --> ' + b' LG: ' + s2ac)[:80])
    rep(b' ')
    rep(b' Zum Vergleich: ')
    rep(b'  ')
    rep((b' Tats. Mitarbeiteranzahl in der Verwaltung : ' + StrL(w6, 8))[:80])
    R92 = Rc * A.r[0]
    rep((b'                 --> 100% Verwaltungsmitarbeiter:  ' + StrR(R92, 8, 2))[:80])
    rep(b'  ')
    rep((b' Tats. Mitarbeiteranzahl in der Produktion : ' + StrL(w4, 8))[:80])
    rep((b'                 --> 100% Produktionsmitarbeiter:  ' + StrR(R12, 8, 2))[:80])
    rep(b' ')
    rep(b'Die Anzahl und die verschiedenen Leistungsgrade der Mitarbeiter')
    rep(b'werden in eine hypothetische Anzahl von Mitarbeitern mit')
    rep(b'Leistungsgrad 100 % umgerechnet.')
    _U(m, G.w[CUR]).w[0x8fc] = Round(R92)
