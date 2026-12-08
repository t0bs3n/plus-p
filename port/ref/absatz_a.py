"""Sales market, part A: market price / market potential (P5_0220), advertising effect (P6_0216) and
the seg-4 helpers P4_4c73, P4_6e77, P4_7267, P4_74d4 called by P4_c7af.  Faithful port, see ref/__init__.py.

Debug output goes to the text file variable at DS:39f8 (arbdat\\kontroll\\abskontr.pas), opened by P4_c7af.
"""
from bprt import *
from . import P

KF = 0x39f8          # text file ABSKONTR.PAS
NU = 0xa551          # byte: number of companies
U_PTR = 0xa768       # ^Company, current period
UOLD_PTR = 0xa7b8    # ^Company, previous period
GU = 0x39a1          # byte global loop counter (company)
GP = 0x399f          # word global loop counter (product)
ENV_SCEN = 0x9c91    # byte: market scenario code (107 / 109 / 103)
PROHIB = 0x9fbd      # int[1..3]: prohibitive price per product
KONIND = 0x9fab      # int[1..3]: business-cycle index (%)
EXTEFF = 0x9fb1      # int[1..3]: external effect (% lost potential)
MPREIS = 0x3443      # Real[1..3]: market price per product
MPOT = 0x39e7        # longint[1..3]: market potential per product
OFFER = 0x3897       # longint[u*3+p] (u*12+p*4): offered quantity of company u, product p
SH_W = 0x39af        # Real[1..3]: share advertising (wg)
SH_V = 0x399d        # Real[1..3]: share distribution (vg)
SH_F = 0x39c1        # Real[1..3]: share R&D/quality (fueg)

ZERO = R(0.0)


def _U(m, u):
    return m.at(m.G.p[U_PTR + u * 4])


def _Uold(m, u):
    return m.at(m.G.p[UOLD_PTR + u * 4])


def _l32(v):
    return sx32(v)


# coefficient table of the piecewise linear demand curve (per product and scenario):
# (a8, a1c, a14, a18, ae, a20): R8 = n*a8/(prohib*0.5), L1c = n*a1c, R14 = n*a14/(prohib*2.5), L18 = n*a18,
#                               Re = n*ae/(prohib*0.5), L20 = n*a20
_COEF = {
    1: {107: (-70000, 70000, -50000, 47000, -70000, 140000),
        109: (-140000, 140000, -100000, 100000, -140000, 280000),
        103: (-210000, 210000, -150000, 160000, -210000, 420000)},
    2: {107: (-30000, 30000, -20000, 18000, -30000, 60000),
        109: (-60000, 60000, -40000, 40000, -60000, 120000),
        103: (-90000, 90000, -60000, 65000, -90000, 180000)},
    3: {107: (-13000, 13000, -9000, 6500, -13000, 26000),
        109: (-26000, 26000, -18000, 14000, -26000, 52000),
        103: (-39000, 39000, -27000, 32000, -39000, 78000)},
}


def P5_0220(m, hwnd):
    """Market price and market potential per product ('mmPREIS').

    Builds a three-segment linear demand curve per product (scaled by the number of active companies and the
    prohibitive price), ranks the companies by their sales price, and walks up from the cheapest rank: the
    offered quantities (min(available, planned)) of the companies of a rank are added and the demand curve's
    willingness to pay at that quantity is compared with their price.  The market price is the price at which
    the curve is cut, the market potential the quantity there; it is then scaled by the business-cycle index
    and reduced by the external effect.  Writes the market prices to arbdat\\absatz, and finally the shares
    of advertising / distribution / R&D in the 'company policy potential'."""
    G = m.G
    f = KF
    m.w_str(f, b'mmPREIS.pas'); m.w_ln(f)
    m.w_ln(f)
    n = G.b[NU]
    # loc_4e (element 0 of the longint array loc_4e[p]): number of active companies
    cnt = n
    if 1 <= n:
        G.b[GU] = 1
        while True:
            if _U(m, G.b[GU]).b[0xcb2] != 0:
                cnt = _l32(cnt - 1)
            if G.b[GU] == n: break
            G.b[GU] = G.b[GU] + 1
    gr1 = [0, 0, 0, 0]       # loc_42[p]: quantity at the kink between segment 1 and 2
    gr2 = [0, 0, 0, 0]       # loc_4e[p]: quantity at the kink between segment 2 and 3
    rank = [ZERO] * 21       # loc_e9[u]
    mark = [ZERO] * 21       # loc_161[u]
    loc38 = [ZERO] * 4
    R8 = R14 = Re = ZERO     # uninitialised in the original if the scenario code is unknown
    L1c = L18 = L20 = 0
    loc59 = 0
    t6b = ZERO
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        sc = G.b[ENV_SCEN]
        if sc in _COEF[p]:
            a8, a1c, a14, a18, ae, a20 = _COEF[p][sc]
            pro = G.w[PROHIB + p * 2]
            R8 = R(_l32(cnt * a8)) / (R(pro) * R(0.5))
            L1c = _l32(cnt * a1c)
            R14 = R(_l32(cnt * a14)) / (R(pro) * R(2.5))
            L18 = _l32(cnt * a18)
            Re = R(_l32(cnt * ae)) / (R(pro) * R(0.5))
            L20 = _l32(cnt * a20)
        loc38[p] = ZERO
        G.l[MPOT + p * 4] = 0
        G.r[MPREIS + p * 6] = ZERO
        Q = 0          # loc_52
        Q56 = 0        # loc_56
        if (R14 - R8) != 0:
            gr1[p] = Round((((L1c * R14) - (L18 * R8)) / (R14 - R8)))
        else:
            gr1[p] = 0
        if (Re - R14) != 0:
            gr2[p] = Round((((L18 * Re) - (L20 * R14)) / (Re - R14)))
        else:
            gr2[p] = 0
        best = ZERO      # loc_65
        loc59 = 0
        worst = ZERO     # loc_5f
        t6b = ZERO
        Q = 0
        if 1 <= n:
            G.b[GU] = 1
            while True:
                rank[G.b[GU]] = R(G.b[GU])
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        # rank the companies by price (equal prices share a rank)
        if 1 <= n:
            G.b[GU] = 1
            while True:
                i = G.b[GU]
                lo = i + 1
                if n >= lo:
                    loc59 = n
                    while True:
                        pj = _U(m, loc59).r[0xa02 + p * 6]
                        pi = _U(m, i).r[0xa02 + p * 6]
                        if pj < pi and rank[loc59] > rank[i]:
                            t6b = rank[i]; rank[i] = rank[loc59]; rank[loc59] = t6b
                        pj = _U(m, loc59).r[0xa02 + p * 6]
                        pi = _U(m, i).r[0xa02 + p * 6]
                        if pj > pi and rank[loc59] < rank[i]:
                            t6b = rank[i]; rank[i] = rank[loc59]; rank[loc59] = t6b
                        if _U(m, loc59).r[0xa02 + p * 6] == _U(m, i).r[0xa02 + p * 6]:
                            rank[loc59] = rank[i]
                        if loc59 == lo: break
                        loc59 -= 1
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        worst = ZERO
        if 1 <= n:
            G.b[GU] = 1
            while True:
                if not (rank[G.b[GU]] <= worst):
                    worst = rank[G.b[GU]]
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        m.w_str(f, b'Produkt : '); m.w_long(f, p); m.w_ln(f)
        m.w_ln(f)
        if 1 <= n:
            G.b[GU] = 1
            while True:
                m.w_str(f, b'Unt '); m.w_long(f, G.b[GU]); m.w_str(f, b' hat Rang ')
                m.w_long(f, Trunc(rank[G.b[GU]])); m.w_ln(f)
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        m.w_str(f, b'Schlechtester Rang ist '); m.w_long(f, Trunc(worst)); m.w_ln(f)
        b57 = 0
        m.w_ln(f)
        m.w_str(f, b'REPEAT'); m.w_ln(f)
        m.w_ln(f)
        while True:
            if 1 <= n:
                G.b[GU] = 1
                while True:
                    mark[G.b[GU]] = ZERO
                    if G.b[GU] == n: break
                    G.b[GU] = G.b[GU] + 1
            # next better rank: the smallest rank above the last one
            t6b = R(20.0)
            if 1 <= n:
                G.b[GU] = 1
                while True:
                    u = G.b[GU]
                    if not (rank[u] > t6b) and not (rank[u] <= best):
                        t6b = rank[u]
                        loc59 = u
                    if u == n: break
                    G.b[GU] = G.b[GU] + 1
            best = rank[loc59]
            m.w_ln(f)
            m.w_str(f, b'Unt '); m.w_long(f, loc59); m.w_str(f, b' hat jetzt besten Rang ')
            m.w_long(f, Trunc(best)); m.w_ln(f)
            m.w_str(f, b'Schlechtester Rang ist '); m.w_long(f, Trunc(worst)); m.w_ln(f)
            if 1 <= n:
                G.b[GU] = 1
                while True:
                    u = G.b[GU]
                    if rank[u] == rank[loc59]:
                        mark[u] = rank[loc59]
                    if u == n: break
                    G.b[GU] = G.b[GU] + 1
            if 1 <= n:
                G.b[GU] = 1
                while True:
                    u = G.b[GU]
                    if mark[u] != 0:
                        U = _U(m, u)
                        s = U.l[0x6e6 + p * 4] + U.l[0x692 + p * 4]
                        s = ovf32(s)
                        s = ovf32(_Uold(m, u).l[0x676 + p * 8] + s)
                        G.l[OFFER + u * 12 + p * 4] = s
                        if G.l[OFFER + u * 12 + p * 4] < U.l[0xa16 + p * 4]:
                            Q = _l32(G.l[OFFER + u * 12 + p * 4] + Q)
                        else:
                            Q = _l32(U.l[0xa16 + p * 4] + Q)
                    if u == n: break
                    G.b[GU] = G.b[GU] + 1
            # willingness to pay at the cumulated quantity Q
            if gr2[p] >= Q and Re != 0:
                wtp = R(ovf32(Q - L20)) / Re
            elif gr1[p] >= Q and R14 != 0:
                wtp = R(ovf32(Q - L18)) / R14
            elif Q <= L1c and R8 != 0:
                wtp = R(ovf32(Q - L1c)) / R8
            else:
                wtp = ZERO
            price = _U(m, loc59).r[0xa02 + p * 6]
            m.w_ln(f)
            m.w_str(f, b'Angebotene Menge                       : '); m.w_long(f, Q); m.w_ln(f)
            m.w_str(f, b'Angebotspreis der pr.gleichen Anbieter : '); m.w_real(f, price, 7, 2); m.w_ln(f)
            m.w_str(f, 'Wertschätzung Nachfrage                : '.encode('cp437')); m.w_real(f, wtp, 7, 2); m.w_ln(f)
            if price < wtp:
                Q56 = Q
                b57 = 1
                G.r[MPREIS + p * 6] = price
                G.l[MPOT + p * 4] = Q
            else:
                if R8 != 0:
                    if price <= R(ovf32(gr1[p] - L1c)) / R8:
                        G.l[MPOT + p * 4] = Round(L1c + (price * R8))
                if Re != 0 and R8 != 0:
                    if price <= R(ovf32(gr2[p] - L20)) / Re:
                        if price > R(ovf32(gr1[p] - L1c)) / R8:
                            G.l[MPOT + p * 4] = Round(L18 + (price * R14))
                if Re != 0:
                    if price > R(ovf32(gr2[p] - L20)) / Re:
                        G.l[MPOT + p * 4] = Round(L20 + (price * Re))
                if G.l[MPOT + p * 4] < 0:
                    G.l[MPOT + p * 4] = 0
                if G.l[MPOT + p * 4] >= Q56:
                    G.r[MPREIS + p * 6] = price
                if G.l[MPOT + p * 4] < Q56:
                    G.l[MPOT + p * 4] = Q56
                if Q56 == 0 and G.l[MPOT + p * 4] == 0:
                    G.r[MPREIS + p * 6] = R(G.w[PROHIB + p * 2])
                b57 = 0
            if b57 == 0 or best == worst:
                break
        m.w_ln(f)
        m.w_str(f, b'M-Pot             : '); m.w_long(f, G.l[MPOT + p * 4]); m.w_ln(f)
        G.l[MPOT + p * 4] = Round(R(_l32(G.l[MPOT + p * 4] * G.w[KONIND + p * 2])) / R(100))
        m.w_str(f, b'M-Pot nach KonInd : '); m.w_long(f, G.l[MPOT + p * 4]); m.w_ln(f)
        G.l[MPOT + p * 4] = Round(R(G.l[MPOT + p * 4]) * (R(1) - (R(G.w[EXTEFF + p * 2]) / R(100))))
        m.w_str(f, b'M-Pot nach ExtGew : '); m.w_long(f, G.l[MPOT + p * 4]); m.w_ln(f)
        while True:
            ok = 1
            m.assign(0x3467, G.s[0xa56b] + b'absatz')
            m.rewrite(0x3467, 30)
            m.write_rec(0x3467, G, 0x3449)
            if m.ioresult() != 0:
                # message box 'Wahrsch zuwenig Platz auf dem Laufwerk', Halt on 'Abbrechen'
                raise RunError(0, 'P5_0220: cannot write arbdat\\absatz (message box, Halt)')
            if ok == 1: break
        m.close(0x3467)
        m.w_ln(f)
        m.w_str(f, b'gr1      : '); m.w_long(f, gr1[p]); m.w_ln(f)
        m.w_str(f, b'gr2      : '); m.w_long(f, gr2[p]); m.w_ln(f)
        m.w_str(f, b'MPreis   : '); m.w_real(f, G.r[MPREIS + p * 6], 7, 2); m.w_ln(f)
        m.w_str(f, b'Proh.pr. : '); m.w_long(f, G.w[PROHIB + p * 2], 7); m.w_ln(f)
        m.w_ln(f)
        m.w_ln(f)
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1

    # shares of advertising (wg), distribution (vg) and R&D (fueg) in the company policy potential
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        G.r[SH_W + p * 6] = ZERO
        G.r[SH_V + p * 6] = ZERO
        G.r[SH_F + p * 6] = ZERO
        if 1 <= n:
            G.b[GU] = 1
            while True:
                U = _U(m, G.b[GU])
                G.r[SH_W + p * 6] = G.r[SH_W + p * 6] + (U.r[0xa32 + p * 6] * ((R(G.w[0x9fc3 + p * 2]) / R(100)) + 1))
                G.r[SH_F + p * 6] = G.r[SH_F + p * 6] + (U.r[0xaad + p * 6] * ((R(G.w[0x9fe1 + p * 2]) / R(100)) + 1))
                G.r[SH_V + p * 6] = G.r[SH_V + p * 6] + (U.r[0xa71 + p * 6] * ((R(G.w[0x9fdb + p * 2]) / R(100)) + 1))
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        loc38[p] = (G.r[SH_W + p * 6] + G.r[SH_F + p * 6]) + G.r[SH_V + p * 6]
        if loc38[p] > 0:
            G.r[SH_W + p * 6] = G.r[SH_W + p * 6] / loc38[p]
            G.r[SH_V + p * 6] = G.r[SH_V + p * 6] / loc38[p]
            G.r[SH_F + p * 6] = G.r[SH_F + p * 6] / loc38[p]
        else:
            G.r[SH_W + p * 6] = ZERO
            G.r[SH_V + p * 6] = ZERO
            G.r[SH_F + p * 6] = ZERO
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1
    m.w_str(f, b'Anteile an U - Pol. Potential :'); m.w_ln(f)
    m.w_ln(f)
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        m.w_str(f, b'Produkt '); m.w_long(f, p); m.w_str(f, b' :'); m.w_ln(f)
        m.w_ln(f)
        m.w_str(f, b'wg          : '); m.w_real(f, G.r[SH_W + p * 6] * 100, 6, 2); m.w_ln(f)
        m.w_str(f, b'vg          : '); m.w_real(f, G.r[SH_V + p * 6] * 100, 6, 2); m.w_ln(f)
        m.w_str(f, b'fueg        : '); m.w_real(f, G.r[SH_F + p * 6] * 100, 6, 2); m.w_ln(f)
        m.w_str(f, b'KonInd      : '); m.w_long(f, G.w[KONIND + p * 2]); m.w_ln(f)
        m.w_str(f, b'ExtEff      : '); m.w_long(f, G.w[EXTEFF + p * 2]); m.w_ln(f)
        m.w_ln(f)
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        m.w_str(f, b'Erweitertes M-Pot, Pr.'); m.w_long(f, p); m.w_str(f, b' : ')
        m.w_long(f, G.l[MPOT + p * 4]); m.w_ln(f)
        if p == 3: break
        G.w[GP] = G.w[GP] + 1


def ovf32(v):
    """{$Q+} overflow check for 32-bit results"""
    if not -0x80000000 <= v <= 0x7fffffff: raise RunError(215)
    return v


# ---------------------------------------------------------------------------------------------- advertising
WREC = 0x3155        # 36-byte record per company u at 0x3155 + u*36: Real degr[1..3] (0x314f+u*36+p*6),
                     #   Real dauer[1..3] (0x3161+u*36+p*6) = one advertising 'vintage' of kontroll\wfile<u>
WDAUER = 0x9fd5      # int[1..3]: advertising effect duration (periods) per product
WFILE = 0x30ee       # typed file variable for kontroll\wfile<u>
PFILE = 0x5302       # typed file variable for persdat\mu<u>_p<period>.dat (95-byte records into DS:52a3)
WERBABS = 0x34d7     # longint[u*12+p*4]: sales attributed to advertising, company u, product p
F_HALF = R(3.599999999998049e-05)

_FACT = {   # per product: (all three media used, media1 >= t1, media2 >= t2, media3 >= t3) factor if not
    1: ((0x3380, 0x3333, 0x3333), 70, (0xcd7d, 0xcccc, 0x4ccc), 20, (0xcd7f, 0xcccc, 0x4ccc), 5, (0xcd7f, 0xcccc, 0x4ccc)),
    2: ((0x9a80, 0x9999, 0x1999), 50, (0xcd7e, 0xcccc, 0x4ccc), 20, (0x9a7f, 0x9999, 0x1999), 20, (0x9a7f, 0x9999, 0x1999)),
}


def P6_0216(m, hwnd):
    """Advertising effect ('WERBUNG').

    Normalises the media split of each company's advertising to percent, limits the effective advertising by
    the marketing staff available (persdat: employees with job code 4, at most one per 1/3.6e-5 = 27,778
    currency units) and by staff capacity (U.8fc/U.8f0), spreads each period's budget over the effect duration
    with linearly falling instalments (sum-of-years digits: 2*A/(D*(D+1)) per period), keeps the open
    instalments of earlier periods in kontroll\\wfile<u>, sums the effective advertising, and attributes to
    each company its share of the market potential's advertising part (shares from P5_0220) converted into
    units at its price; finally a media-mix factor (0.7..1.0) is applied."""
    G = m.G
    f = KF
    n = G.b[NU]
    w2ea = {}; w452 = {}; w5ba = {}; w88a = {}; w9f2 = {}; w722 = {}; w182 = {}
    a5e = [ZERO] * 4
    fac = {}   # (array, p) -> Real : loc_9f2[p], loc_a04[p], loc_a16[p], loc_a28[p]

    m.w_ln(f)
    m.w_str(f, b'WERBUNG'); m.w_ln(f)
    m.w_ln(f)
    if 1 <= n:
        G.b[GU] = 1
        while True:
            u = G.b[GU]
            U = _U(m, u)
            G.w[GP] = 1
            while True:
                p = G.w[GP]
                w2ea[u, p] = ZERO; w452[u, p] = ZERO; w5ba[u, p] = ZERO; w88a[u, p] = ZERO; w9f2[u, p] = ZERO
                a5e[p] = ZERO
                w182[u, p] = R(ovf16(ovf16(U.w[0xa67 + p * 2] + U.w[0xa5b + p * 2]) + U.w[0xa61 + p * 2]))
                if w182[u, p] != 0:
                    U.w[0xa5b + p * 2] = Round((R(U.w[0xa5b + p * 2]) / w182[u, p]) * 100)
                    U.w[0xa61 + p * 2] = Round((R(U.w[0xa61 + p * 2]) / w182[u, p]) * 100)
                    U.w[0xa67 + p * 2] = Round((R(U.w[0xa67 + p * 2]) / w182[u, p]) * 100)
                if G.w[GP] == 3: break
                G.w[GP] = G.w[GP] + 1
            if G.b[GU] == n: break
            G.b[GU] = G.b[GU] + 1

    if 1 <= n:
        G.b[GU] = 1
        while True:
            u = G.b[GU]
            U = _U(m, u)
            staff = 0
            name = (G.s[0xa56b] + b'persdat\\mu' + StrL(u)[:2] + b'_p' + StrL(G.w[0xa552])[:2] + b'.dat')[:60]
            m.assign(PFILE, name)
            m.reset(PFILE, 95)
            if m.ioresult() != 0:
                raise RunError(0, 'P6_0216: cannot open ' + name.decode('cp437') + ' (message box, Halt)')
            while not m.eof(PFILE):
                m.read_rec(PFILE, G, 0x52a3)
                if G.b[0x52d9] == 0 and G.b[0x52be] == 4:
                    staff = ovf16(staff + 1)
            m.close(PFILE)
            tot = (U.r[0xa38] + U.r[0xa3e]) + U.r[0xa44]
            m.w_ln(f)
            m.w_str(f, b'Unternehmen '); m.w_long(f, u); m.w_ln(f)
            m.w_ln(f)
            m.w_str(f, b'Ges. WerbeAufw : '); m.w_long(f, Trunc(tot)); m.w_ln(f)
            m.w_str(f, b'PersBest       : '); m.w_long(f, staff); m.w_ln(f)
            m.w_ln(f)
            m.w_str(f, b'wausg nach 1. Pers.Restri :'); m.w_ln(f)
            if tot > 0:
                if R(staff) / tot < F_HALF:
                    G.w[GP] = 1
                    while True:
                        p = G.w[GP]
                        w2ea[u, p] = ((U.r[0xa32 + p * 6] * staff) / tot) / F_HALF
                        m.w_str(f, b'Prod '); m.w_char(f, p + 0x40); m.w_str(f, b': ')
                        m.w_long(f, Trunc(w2ea[u, p])); m.w_ln(f)
                        if G.w[GP] == 3: break
                        G.w[GP] = G.w[GP] + 1
                else:
                    G.w[GP] = 1
                    while True:
                        p = G.w[GP]
                        w2ea[u, p] = U.r[0xa32 + p * 6]
                        m.w_str(f, b'Prod. '); m.w_char(f, p + 0x40); m.w_str(f, b': ')
                        m.w_long(f, Trunc(w2ea[u, p])); m.w_ln(f)
                        if G.w[GP] == 3: break
                        G.w[GP] = G.w[GP] + 1
            m.w_ln(f)
            G.w[GP] = 1
            while True:
                p = G.w[GP]
                if U.w[0x8f0] > 0:
                    w2ea[u, p] = w2ea[u, p] * (R(U.w[0x8fc]) / R(U.w[0x8f0]))
                else:
                    w2ea[u, p] = ZERO
                m.w_str(f, b'Wausg nach 2. PersRestri : '); m.w_long(f, Trunc(w2ea[u, p])); m.w_ln(f)
                if G.w[GP] == 3: break
                G.w[GP] = G.w[GP] + 1
            if G.b[GU] == n: break
            G.b[GU] = G.b[GU] + 1

    # instalment of this period's advertising (sum-of-years digits over the effect duration)
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                d = G.w[WDAUER + p * 2]
                G.r[0x314f + u * 36 + p * 6] = (w2ea[u, p] * 2) / R(ovf16(d * ovf16(d + 1)))
                G.r[0x3161 + u * 36 + p * 6] = R(G.w[WDAUER + p * 2])
                w722[u, p] = G.r[0x314f + u * 36 + p * 6] * G.r[0x3161 + u * 36 + p * 6]
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        m.w_ln(f)
        m.w_str(f, b'prod '); m.w_long(f, p); m.w_ln(f)
        m.w_ln(f)
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                m.w_str(f, b'Unt '); m.w_long(f, u); m.w_ln(f)
                m.w_ln(f)
                m.w_str(f, b'wausg           : '); m.w_long(f, Trunc(w2ea[u, p])); m.w_ln(f)
                m.w_str(f, b'Nom. WAufw.     : '); m.w_long(f, Trunc(_U(m, u).r[0xa32 + p * 6])); m.w_ln(f)
                m.w_str(f, b'Degressionszahl : '); m.w_long(f, Trunc(G.r[0x314f + u * 36 + p * 6])); m.w_ln(f)
                m.w_str(f, b'Werbewirkdauer  : '); m.w_long(f, Trunc(G.r[0x3161 + u * 36 + p * 6])); m.w_ln(f)
                m.w_str(f, b'Wirksamer Aufw. : '); m.w_long(f, Trunc(w722[u, p])); m.w_ln(f)
                m.w_ln(f)
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1

    def _wname():
        return G.s[0xa56b] + b'kontroll\\' + G.s[0x316e]

    if G.w[0xa552] == 0:
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                G.setstr(0x316e, 10, StrL(u))
                G.setstr(0x316e, 10, b'wfile' + G.s[0x316e])
                m.assign(WFILE, _wname())
                m.rewrite(WFILE, 36)
                m.write_rec(WFILE, G, WREC + u * 36)
                if m.ioresult() != 0:
                    raise RunError(0, 'P6_0216: cannot write wfile (message box, Halt)')
                m.close(WFILE)
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
    else:
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                G.b[0x39a2] = 0
                G.setstr(0x316e, 10, StrL(u))
                G.setstr(0x316e, 10, b'wfile' + G.s[0x316e])
                m.assign(WFILE, _wname())
                m.reset(WFILE, 36)
                if m.ioresult() != 0:
                    raise RunError(0, 'P6_0216: cannot open wfile (message box, Halt)')
                while not m.eof(WFILE):
                    m.read_rec(WFILE, G, WREC + u * 36)
                    G.b[0x39a2] = G.b[0x39a2] + 1
                    k = G.b[0x39a2]
                    G.w[GP] = 1
                    while True:
                        p = G.w[GP]
                        w452[k, p] = G.r[0x314f + u * 36 + p * 6]
                        w5ba[k, p] = G.r[0x3161 + u * 36 + p * 6] - 1
                        if not (w5ba[k, p] >= 0):
                            w5ba[k, p] = ZERO
                        w9f2[u, p] = w452[k, p] * w5ba[k, p]
                        w88a[u, p] = w88a[u, p] + w9f2[u, p]
                        if G.w[GP] == 3: break
                        G.w[GP] = G.w[GP] + 1
                m.close(WFILE)
                m.assign(WFILE, _wname())
                m.rewrite(WFILE, 36)
                kn = G.b[0x39a2]
                if 1 <= kn:
                    k = 1
                    while True:
                        if m.rules >= 2026:
                            # RULES2026 #1: carry every vintage with its own instalment and remaining
                            # duration; drop vintages whose effect has run out
                            live = False
                            G.w[GP] = 1
                            while True:
                                p = G.w[GP]
                                G.r[0x314f + u * 36 + p * 6] = _get(w452, k, p)
                                G.r[0x3161 + u * 36 + p * 6] = _get(w5ba, k, p)
                                if _get(w5ba, k, p) > 0:
                                    live = True
                                if G.w[GP] == 3: break
                                G.w[GP] = G.w[GP] + 1
                            if live:
                                m.write_rec(WFILE, G, WREC + u * 36)
                        else:
                            G.w[GP] = 1
                            while True:
                                p = G.w[GP]
                                # NB: the original indexes with the record count G_39a2, not with the loop
                                # variable: every rewritten record is a copy of the last (newest) vintage
                                G.r[0x314f + u * 36 + p * 6] = _get(w452, G.b[0x39a2], p)
                                G.r[0x3161 + u * 36 + p * 6] = _get(w5ba, G.b[0x39a2], p)
                                if G.w[GP] == 3: break
                                G.w[GP] = G.w[GP] + 1
                            m.write_rec(WFILE, G, WREC + u * 36)
                        if k == kn: break
                        k += 1
                G.w[GP] = 1
                while True:
                    p = G.w[GP]
                    d = G.w[WDAUER + p * 2]
                    G.r[0x314f + u * 36 + p * 6] = (_U(m, u).r[0xa32 + p * 6] * 2) / R(ovf16(d * ovf16(d + 1)))
                    G.r[0x3161 + u * 36 + p * 6] = R(G.w[WDAUER + p * 2])
                    if G.w[GP] == 3: break
                    G.w[GP] = G.w[GP] + 1
                m.write_rec(WFILE, G, WREC + u * 36)
                if m.ioresult() != 0:
                    raise RunError(0, 'P6_0216: cannot write wfile (message box, Halt)')
                m.close(WFILE)
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1

    # effective advertising = this period's instalment + open instalments of earlier periods
    if 1 <= n:
        G.b[GU] = 1
        while True:
            u = G.b[GU]
            G.w[GP] = 1
            while True:
                p = G.w[GP]
                w88a[u, p] = w722[u, p] + w88a[u, p]
                if G.w[GP] == 3: break
                G.w[GP] = G.w[GP] + 1
            if G.b[GU] == n: break
            G.b[GU] = G.b[GU] + 1
    if 1 <= n:
        G.b[GU] = 1
        while True:
            u = G.b[GU]
            G.w[GP] = 1
            while True:
                p = G.w[GP]
                a5e[p] = a5e[p] + w88a[u, p]
                if G.w[GP] == 3: break
                G.w[GP] = G.w[GP] + 1
            if G.b[GU] == n: break
            G.b[GU] = G.b[GU] + 1

    G.w[GP] = 1
    while True:
        p = G.w[GP]
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                U = _U(m, u)
                ia = WERBABS + u * 12 + p * 4
                if a5e[p] > 0:
                    w2ea[u, p] = w88a[u, p] / a5e[p]
                    price = U.r[0xa02 + p * 6]
                    if price > 0:
                        x = ((((w2ea[u, p] * G.r[SH_W + p * 6]) * R(ovf16(100 - G.w[0x9fb7 + p * 2]))) / 100)
                             * R(G.l[MPOT + p * 4])) * G.r[0x39d3 + p * 6]
                        if U.r[0xa02 + p * 6] >= G.r[MPREIS + p * 6] * R(0.5):
                            G.l[ia] = Round(x / U.r[0xa02 + p * 6])
                        else:
                            G.l[ia] = Round(x / (G.r[MPREIS + p * 6] * R(0.5)))
                else:
                    G.l[ia] = 0
                m.w_ln(f)
                m.w_str(f, b'WerbeAbs vor Proz,  P '); m.w_long(f, p); m.w_str(f, b', U'); m.w_long(f, u)
                m.w_str(f, b' : '); m.w_long(f, G.l[ia]); m.w_ln(f)
                if p in (1, 2):
                    c_all, t1, c1, t2, c2, t3, c3 = _FACT[p]
                    if U.w[0xa5b + p * 2] > 0 and U.w[0xa61 + p * 2] > 0 and U.w[0xa67 + p * 2] > 0:
                        fac[0, p] = R(1.0)
                    else:
                        fac[0, p] = K(*c_all)
                    fac[1, p] = R(1.0) if not (U.w[0xa5b + p * 2] < t1) else K(*c1)
                    fac[2, p] = R(1.0) if not (U.w[0xa61 + p * 2] < t2) else K(*c2)
                    fac[3, p] = R(1.0) if not (U.w[0xa67 + p * 2] < t3) else K(*c3)
                if p == 3:
                    fac[0, p] = R(1.0) if U.w[0xa67 + p * 2] > 0 else K(128, 0, 0)
                    fac[1, p] = R(1.0) if not (U.w[0xa5b + p * 2] < 35) else K(0x9a7f, 0x9999, 0x1999)
                    fac[2, p] = R(1.0) if not (U.w[0xa61 + p * 2] < 25) else K(0xcd7d, 0xcccc, 0x4ccc)
                    fac[3, p] = R(1.0) if not (U.w[0xa67 + p * 2] < 25) else K(0xcd7d, 0xcccc, 0x4ccc)
                s = ((fac[0, p] + fac[1, p]) + fac[2, p]) + fac[3, p]
                G.l[ia] = Round((R(G.l[ia]) * s) / 4)
                s = ((fac[0, p] + fac[1, p]) + fac[2, p]) + fac[3, p]
                U.w[0xa6d + p * 2] = Round((s / 4) * 100)
                if w88a[u, p] > 0:
                    U.r[0xa44 + p * 6] = (R(G.l[ia]) * U.r[0xa02 + p * 6]) / w88a[u, p]
                else:
                    U.r[0xa44 + p * 6] = ZERO
                m.w_str(f, b'WerbeAbs nach Proz, P '); m.w_long(f, p); m.w_str(f, b', U'); m.w_long(f, u)
                m.w_str(f, b' : '); m.w_long(f, G.l[ia]); m.w_ln(f)
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1

    G.w[GP] = 1
    while True:
        p = G.w[GP]
        m.w_ln(f)
        m.w_str(f, b'prod '); m.w_long(f, p); m.w_ln(f)
        m.w_ln(f)
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                U = _U(m, u)
                m.w_str(f, b'Unt '); m.w_long(f, u); m.w_ln(f)
                m.w_str(f, b'wausgpr  : '); m.w_long(f, Trunc(w722[u, p])); m.w_ln(f)
                m.w_str(f, b'FD       : '); m.w_long(f, Trunc(w9f2[u, p])); m.w_ln(f)
                m.w_str(f, b'= gesw   : '); m.w_long(f, Trunc(w88a[u, p])); m.w_ln(f)
                m.w_str(f, b'WerbAbs  : '); m.w_long(f, G.l[WERBABS + u * 12 + p * 4]); m.w_ln(f)
                m.w_str(f, b'Verteilung:'); m.w_long(f, U.w[0xa6d + p * 2]); m.w_ln(f)
                m.w_str(f, b'wwirk    : '); m.w_real(f, U.r[0xa44 + p * 6], 5, 0); m.w_ln(f)
                m.w_ln(f)
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1


def _get(d, k, p):
    """element of a local Real array that may never have been written (zero-initialised here; the original
    frame holds garbage there)"""
    return d.get((k, p), ZERO)


# ---------------------------------------------------------------------------------------------- research
FUEABS = 0x36b7      # longint[u*12+p*4]: sales attributed to R&D, company u, product p

_FFACT = {  # per product: (all three used: else c_all), (ad5 >= t1 else c1), (adb >= t2 else c2), (ae1 >= t3 else c3),
            #              (ae1 * budget >= 10000 else c4)
    1: ((0x9a80, 0x9999, 0x1999), 0, (0x9a7f, 0x9999, 0x1999), 70, (0xcd7e, 0xcccc, 0x4ccc),
        10, (0x9a7f, 0x9999, 0x1999), (0xcd7f, 0xcccc, 0x4ccc)),
    2: ((0x9a80, 0x9999, 0x1999), 15, (0xcd7f, 0xcccc, 0x4ccc), 60, (0xcd7e, 0xcccc, 0x4ccc),
        8, (0xcd7f, 0xcccc, 0x4ccc), (0x9a80, 0x9999, 0x1999)),
    3: ((0x9a80, 0x9999, 0x1999), 70, (0x9a7f, 0x9999, 0x1999), 0, (0xcd7e, 0xcccc, 0x4ccc),
        20, (0xcd7e, 0xcccc, 0x4ccc), (0xcd7f, 0xcccc, 0x4ccc)),
}


def P4_4c73(m, hwnd):
    """R&D effect ('FORSCHUNG').

    The effective R&D budget of the previous period (U_old.aad+p*6) is limited by the R&D staff of the
    previous period (persdat: job code 5, one per 1/1.44e-5 = 69,444 units) - but that result is then
    overwritten by nominal budget * staff capacity ratio (U_old.8fc/U_old.8f0).  Media/area split of the R&D
    budget (U.ad5/adb/ae1) is normalised to percent.  Each company gets its share of total effective R&D
    times the R&D part (G_39c1) of the market potential, converted to units at its price, times a mix factor
    (mean of five 0.6..1.0 factors); the factor (x100, x100) is added to U.aa5 and the R&D effect per currency
    unit is stored in U.abf+p*6."""
    G = m.G
    f = KF
    n = G.b[NU]
    w3b1 = {}; w180 = {}
    s180 = [ZERO] * 4
    w192 = [ZERO] * 4
    fac = {}
    staff = 0      # loc_1ee: uninitialised in the original when the period is 0
    m.w_ln(f)
    m.w_str(f, b'FORSCHUNG'); m.w_ln(f)
    m.w_ln(f)
    if G.w[0xa552] > 0:
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                Uo = _Uold(m, u)
                staff = 0
                per = G.w[0xa552] - 1 if G.w[0xa552] > 0 else G.w[0xa552]
                name = (G.s[0xa56b] + b'persdat\\mu' + StrL(u)[:2] + b'_p' + StrL(per)[:2] + b'.dat')[:60]
                m.assign(PFILE, name)
                m.reset(PFILE, 95)
                if m.ioresult() != 0:
                    raise RunError(0, 'P4_4c73: cannot open ' + name.decode('cp437') + ' (message box, Halt)')
                while not m.eof(PFILE):
                    m.read_rec(PFILE, G, 0x52a3)
                    if G.b[0x52d9] == 0 and G.b[0x52be] == 5:
                        staff = ovf16(staff + 1)
                m.close(PFILE)
                tot = (Uo.r[0xab3] + Uo.r[0xab9]) + Uo.r[0xabf]
                if tot > 0:
                    if R(staff) / tot < R(1.4399999999997748e-05):
                        G.w[GP] = 1
                        while True:
                            p = G.w[GP]
                            w3b1[u, p] = ((Uo.r[0xaad + p * 6] * staff) / tot) / R(1.4399999999997748e-05)
                            if G.w[GP] == 3: break
                            G.w[GP] = G.w[GP] + 1
                    else:
                        G.w[GP] = 1
                        while True:
                            p = G.w[GP]
                            w3b1[u, p] = Uo.r[0xaad + p * 6]
                            if G.w[GP] == 3: break
                            G.w[GP] = G.w[GP] + 1
                G.w[GP] = 1
                while True:
                    p = G.w[GP]
                    if Uo.w[0x8f0] > 0:
                        w3b1[u, p] = Uo.r[0xaad + p * 6] * (R(Uo.w[0x8fc]) / R(Uo.w[0x8f0]))
                    else:
                        w3b1[u, p] = ZERO
                    if G.w[GP] == 3: break
                    G.w[GP] = G.w[GP] + 1
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
    else:
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                G.w[GP] = 1
                while True:
                    p = G.w[GP]
                    w3b1[u, p] = _Uold(m, u).r[0xaad + p * 6]
                    if G.w[GP] == 3: break
                    G.w[GP] = G.w[GP] + 1
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
    if 1 <= n:
        G.b[GU] = 1
        while True:
            u = G.b[GU]
            m.w_ln(f)
            m.w_str(f, b'Unt '); m.w_long(f, u); m.w_ln(f)
            m.w_str(f, b'FuEPersonal (VorPer) : '); m.w_long(f, sx16(staff)); m.w_ln(f)
            G.w[GP] = 1
            while True:
                p = G.w[GP]
                # NB: the original prints the value of the last company (index G_a551), not of u
                m.w_str(f, b'Wirks.Foaufw  : '); m.w_long(f, Trunc(_get(w3b1, n, p))); m.w_ln(f)
                if p == 3: break
                G.w[GP] = G.w[GP] + 1
            if G.b[GU] == n: break
            G.b[GU] = G.b[GU] + 1
    # normalise the split of the R&D budget to percent
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        if 1 <= n:
            G.b[GU] = 1
            while True:
                U = _U(m, G.b[GU])
                s180[p] = R(ovf16(ovf16(U.w[0xae1 + p * 2] + U.w[0xad5 + p * 2]) + U.w[0xadb + p * 2]))
                if s180[p] != 0:
                    U.w[0xad5 + p * 2] = Round((R(U.w[0xad5 + p * 2]) / s180[p]) * 100)
                    U.w[0xadb + p * 2] = Round((R(U.w[0xadb + p * 2]) / s180[p]) * 100)
                    U.w[0xae1 + p * 2] = Round((R(U.w[0xae1 + p * 2]) / s180[p]) * 100)
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        if 1 <= n:
            G.b[GU] = 1
            while True:
                w180[G.b[GU], p] = ZERO
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if p == 3: break
        G.w[GP] = G.w[GP] + 1
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        w192[p] = ZERO
        if 1 <= n:
            G.b[GU] = 1
            while True:
                w192[p] = w192[p] + _get(w3b1, G.b[GU], p)
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                U = _U(m, u)
                if w192[p] > 0:
                    w180[u, p] = _get(w3b1, u, p) / w192[p]
                else:
                    w192[p] = ZERO
                c_all, t1, c1, t2, c2, t3, c3, c4 = _FFACT[p]
                if U.w[0xad5 + p * 2] > 0 and U.w[0xadb + p * 2] > 0 and U.w[0xae1 + p * 2] > 0:
                    fac[0, p] = R(1.0)
                else:
                    fac[0, p] = K(*c_all)
                fac[1, p] = R(1.0) if not (U.w[0xad5 + p * 2] < t1) else K(*c1)
                fac[2, p] = R(1.0) if not (U.w[0xadb + p * 2] < t2) else K(*c2)
                fac[3, p] = R(1.0) if not (U.w[0xae1 + p * 2] < t3) else K(*c3)
                fac[4, p] = R(1.0) if not ((R(U.w[0xae1 + p * 2]) * U.r[0xaad + p * 6]) < 10000) else K(*c4)
                price = U.r[0xa02 + p * 6]
                ia = FUEABS + u * 12 + p * 4
                if price > 0:
                    base = ((((w180[u, p] * G.r[SH_F + p * 6]) * R(ovf16(100 - G.w[0x9fb7 + p * 2]))) / 100)
                            * R(G.l[MPOT + p * 4])) * G.r[0x39d3 + p * 6]
                    sm = (((fac[0, p] + fac[1, p]) + fac[2, p]) + fac[3, p]) + fac[4, p]
                    if U.r[0xa02 + p * 6] >= G.r[MPREIS + p * 6]:
                        G.l[ia] = Round(((base / U.r[0xa02 + p * 6]) * sm) / 5)
                    elif G.r[MPREIS + p * 6] != 0:
                        G.l[ia] = Round(((base / (G.r[MPREIS + p * 6] * R(0.5))) * sm) / 5)
                sm = (((fac[0, p] + fac[1, p]) + fac[2, p]) + fac[3, p]) + fac[4, p]
                v = _l32(Round((sm / 5) * 100) * 100)
                if m.rules >= 2026:
                    # RULES2026 #3: saturate instead of runtime error 201
                    t = ovf32(U.w[0xaa5 + p * 2] + v)
                    if t > 32767:
                        t = 32767
                    if t < -32768:
                        t = -32768
                    U.w[0xaa5 + p * 2] = t
                else:
                    U.w[0xaa5 + p * 2] = rng(ovf32(U.w[0xaa5 + p * 2] + v), -32768, 32767)
                Uo = _Uold(m, u)
                if Uo.r[0xaad + p * 6] > 0:
                    U.r[0xabf + p * 6] = (R(G.l[ia]) * U.r[0xa02 + p * 6]) / Uo.r[0xaad + p * 6]
                else:
                    U.r[0xabf + p * 6] = ZERO
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1
    m.w_ln(f)
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        m.w_str(f, b'prod '); m.w_long(f, p); m.w_ln(f)
        m.w_ln(f)
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                m.w_str(f, b'Unt '); m.w_long(f, u); m.w_ln(f)
                m.w_str(f, b'fuefakt : '); m.w_real(f, w180[u, p], 6, 2); m.w_ln(f)
                m.w_str(f, b'FueAbs  : '); m.w_long(f, G.l[FUEABS + u * 12 + p * 4]); m.w_ln(f)
                m.w_ln(f)
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1


# ---------------------------------------------------------------------------------------------- seg 4 helpers
VERTABS = 0x35c7     # longint[u*12+p*4]: sales attributed to distribution (computed elsewhere)
UPOL_PTR = 0x399b    # ^array of Real (360 bytes, heap): company-policy sales [u*18+p*6-0x18]
IMG_PTR = 0x3997     # ^array of Real (360 bytes, heap): image sales [u*18+p*6-0x18]


def P4_6e77(m):
    """Company-policy sales: reduce the market potential to its policy-dependent part (x G_9fb7[p] %) and
    store per company/product the sum of advertising + distribution + R&D sales in the heap array G_399b^."""
    G = m.G
    f = KF
    n = G.b[NU]
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        G.l[MPOT + p * 4] = Round(R(G.l[MPOT + p * 4]) * (R(G.w[0x9fb7 + p * 2]) / R(100)))
        if p == 3: break
        G.w[GP] = G.w[GP] + 1
    A = m.at(G.p[UPOL_PTR])
    if 1 <= n:
        G.b[GU] = 1
        while True:
            u = G.b[GU]
            G.w[GP] = 1
            while True:
                p = G.w[GP]
                i = u * 12 + p * 4
                s = ovf32(G.l[WERBABS + i] + G.l[VERTABS + i])
                s = ovf32(G.l[FUEABS + i] + s)
                A.r[u * 18 + p * 6 - 0x18] = R(s)
                if G.w[GP] == 3: break
                G.w[GP] = G.w[GP] + 1
            if G.b[GU] == n: break
            G.b[GU] = G.b[GU] + 1
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        m.w_str(f, b'prod '); m.w_long(f, p); m.w_ln(f)
        m.w_ln(f)
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                i = u * 12 + p * 4
                m.w_str(f, b'UpolAbs : '); m.w_long(f, Trunc(A.r[u * 18 + p * 6 - 0x18])); m.w_ln(f)
                m.w_str(f, b'werbabs : '); m.w_long(f, G.l[WERBABS + i]); m.w_ln(f)
                m.w_str(f, b'vertabs : '); m.w_long(f, G.l[VERTABS + i]); m.w_ln(f)
                m.w_str(f, b'fueabs  : '); m.w_long(f, G.l[FUEABS + i]); m.w_ln(f)
                m.w_ln(f)
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1


def P4_7267(m):
    """Market potential after image sales: subtract every company's image sales (heap array G_3997^)
    from the market potential of each product, not below 0."""
    G = m.G
    f = KF
    n = G.b[NU]
    A = m.at(G.p[IMG_PTR])
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        m.w_ln(f)
        m.w_str(f, b'Produkt '); m.w_long(f, p); m.w_ln(f)
        m.w_ln(f)
        m.w_str(f, b'Marktpot vor ImageAbsatz  : '); m.w_long(f, G.l[MPOT + p * 4]); m.w_ln(f)
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                if A.r[u * 18 + p * 6 - 0x18] > 0:
                    G.l[MPOT + p * 4] = Round(R(G.l[MPOT + p * 4]) - A.r[u * 18 + p * 6 - 0x18])
                if G.l[MPOT + p * 4] < 0:
                    G.l[MPOT + p * 4] = 0
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        m.w_str(f, b'Marktpot nach ImageAbsatz : '); m.w_long(f, G.l[MPOT + p * 4]); m.w_ln(f)
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1


def P4_74d4(m):
    """Quantity restriction ('PRODRESTRIKTION'): per company and product the quantity available for sale =
    previous stock (U_old.676+p*8) + U.6e6+p*4 + U.692+p*4, stored in G_3897[u,p]."""
    G = m.G
    f = KF
    n = G.b[NU]
    m.w_ln(f)
    m.w_str(f, b'PRODRESTRIKTION'); m.w_ln(f)
    m.w_ln(f)
    G.w[GP] = 1
    while True:
        p = G.w[GP]
        if 1 <= n:
            G.b[GU] = 1
            while True:
                u = G.b[GU]
                U = _U(m, u)
                s = ovf32(U.l[0x6e6 + p * 4] + U.l[0x692 + p * 4])
                s = ovf32(_Uold(m, u).l[0x676 + p * 8] + s)
                G.l[OFFER + u * 12 + p * 4] = s
                if G.b[GU] == n: break
                G.b[GU] = G.b[GU] + 1
        if G.w[GP] == 3: break
        G.w[GP] = G.w[GP] + 1
    if 1 <= n:
        G.b[GU] = 1
        while True:
            u = G.b[GU]
            m.w_str(f, b'Unternehmen '); m.w_long(f, u); m.w_ln(f)
            m.w_ln(f)
            G.w[GP] = 1
            while True:
                p = G.w[GP]
                m.w_str(f, b'MengeRestrikt, Prod '); m.w_long(f, p); m.w_str(f, b' : ')
                m.w_long(f, G.l[OFFER + u * 12 + p * 4]); m.w_ln(f)
                if p == 3: break
                G.w[GP] = G.w[GP] + 1
            if G.b[GU] == n: break
            G.b[GU] = G.b[GU] + 1
