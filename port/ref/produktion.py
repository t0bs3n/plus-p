"""Production area (seg 7, produkt.pas): production per company (P7_02c5), machine ageing and
investment (P7_3e34), raw material market (P7_5343, k = 1..4), the production part of the result
report (P7_7d45) and the end-of-period reset of production decisions (P7_9877).
Faithful port, see ref/__init__.py and produktion_NOTES.md."""
from bprt import *
from . import P

NU = 0xa551          # byte : number of companies
U_PTR = 0xa768       # array[1..] of ^Company (current period)
UOLD_PTR = 0xa7b8    # array[1..] of ^Company (previous period)
PATH = 0xa56b        # string: data directory
F_SIM = 0x3af8       # Text: kontroll\pro_N.sim
F_EX = 0x3df8        # Text: ex_N.txt
S_NUM = 0x3bf8       # string[255] scratch (StrL result / file name stem)
S_NUM2 = 0x3cf8      # string[255] scratch

# environment record (DS 0x9c91): raw material markets, k = 1..4, 32-byte records
RM_VOL = 0x9d7d      # Real    market volume (supply) of raw material k
RM_NEWVOL = 0x9d83   # Longint market volume for the next period
RM_MINP = 0x9d87     # Real    minimum price
RM_AVGP = 0x9d8d     # Real    average (realised) price
RM_DEMAND = 0x9d99   # Longint total ordered quantity

# Real constants (exact Real48 words from the assembly)
C100 = K(0x87, 0, 0x4800)          # 100.0


def _U(m, u):
    return m.at(m.G.p[U_PTR + u * 4])


def _Uold(m, u):
    return m.at(m.G.p[UOLD_PTR + u * 4])


def _frame(m, size):
    """frame of a far procedure with the 'inc bp; push bp; mov bp,sp; push ds' prologue: bp lies 2 below the
    entry sp (so uninitialised locals read the same stack bytes as the original when called from the driver)"""
    bp = m.sp - 2
    v = View(m.segs[m.ds_seg], bp, m.ds_seg)
    v.bp = bp; v._saved_sp = m.sp
    m.sp = bp - 2 - size
    if m.sp < 0xaa6e: raise RunError(202, 'stack overflow')
    return v


# =====================================================================================
#  P7_9877: reset of the production decisions after the period
# =====================================================================================
def P7_9877(m):
    """End of period: the new raw material market volumes become current; per company the decision
    fields of the production area are reset to their defaults (prices offered 100, utilisation 100 %,
    no machine purchases, no merchandise purchases)."""
    G = m.G
    for k in range(1, 5):
        G.r[RM_VOL + k * 32] = R(G.l[RM_NEWVOL + k * 32])
    n = G.b[NU]
    for u in range(1, n + 1):
        U = _U(m, u)
        U.b[0x89c] = 0
        U.b[0x89d] = 0
        U.r[0x860] = G.r[0xa02e] * C100
        U.r[0x85a] = G.r[0xa05e] * C100
        for t in range(1, 5):
            U.r[t * 6 + 0x83c] = C100
            U.r[t * 6 + 0x824] = C100
            U.b[t + 0x6a9] = 0
        for p in range(1, 4):
            U.r[p * 6 + 0xa20] = C100
            U.l[p * 4 + 0x692] = 0


# =====================================================================================
#  P7_3e34: machine park - depreciation, scrapping, purchases, capacity
# =====================================================================================
# machine record (19 bytes) of type t (1..4), slot b (1..20) at U + t*380 + b*19 - 0x18d:
#   +0  Real    purchase price          (-0x18d)
#   +6  Real    residual book value     (-0x187)
#   +12 byte    total lifetime          (-0x181)
#   +13 byte    remaining lifetime      (-0x180)
#   +14 Longint capacity                (-0x17f)
#   +18 byte    flag 'scrapped / worn out' (-0x17b)
def _mo(t, b):
    return t * 380 + b * 19 - 0x18d


def P7_3e34(m):
    """Machine park update per company and machine type: depreciation (straight line, price/lifetime;
    none in the period of purchase), scrapping of machines whose life or book value is exhausted
    (their book value goes to U.r[0xc69]), compaction of the machine list, addition of the newly
    bought machines (max. 20 per type, data from the environment), investment sum, free slots and
    the productive capacity per type (machines bought this period do not count yet)."""
    G = m.G
    n = G.b[NU]
    for u in range(1, n + 1):
        P.P1_3ed8(m, u, 3, m.ds_seg, 0x090c)
        U = _U(m, u); O = _Uold(m, u)
        U.r[0xc69] = R(0.0)
        U.r[0x70e] = R(0.0)
        U.r[0x6f6] = R(0.0)
        U.r[0x6fc] = R(0.0)
        b16 = [0] * 5; b1a = [0] * 5; b1e = [0] * 5; b22 = [0] * 5
        for t in range(1, 5):
            b16[t] = 0
            b1a[t] = 0
            cnt = O.b[t + 0x6a1]
            for b in range(1, cnt + 1):
                o = _mo(t, b)
                if O.b[o + 13] == 0:
                    U.b[o + 18] = 1
                    U.r[0xc69] = U.r[0xc69] + O.r[o + 6]
                    U.r[o + 6] = R(0.0)
                else:
                    if O.b[o + 12] == O.b[o + 13]:
                        dep = R(0.0)
                    elif O.b[o + 12] != 0:
                        dep = O.r[o] / R(O.b[o + 12])
                    else:
                        dep = R(0.0)
                    U.r[o + 6] = O.r[o + 6] - dep
                    if not (U.r[o + 6] > 0):
                        dep = R(0.0)
                        U.b[o + 18] = 1
                    U.r[0xc69] = U.r[0xc69] + dep
                    U.b[o + 13] = (O.b[o + 13] - 1) & 0xff
                if U.b[o + 18] == 1:
                    b16[t] = (b16[t] + 1) & 0xff
                    U.r[0x6f6] = U.r[0x6f6] + R(G.l[0x9d4c + t * 18])
                    U.r[0x70e] = U.r[0x70e] + U.r[o + 6]
                else:
                    d = _mo(t, b - b16[t])
                    U.r[d] = O.r[o]
                    U.r[d + 6] = U.r[o + 6]
                    U.b[d + 12] = O.b[o + 12]
                    U.b[d + 13] = U.b[o + 13]
                    U.l[d + 14] = O.l[o + 14]
            b1e[t] = (O.b[t + 0x6a1] - b16[t]) & 0xff
            if b1e[t] + U.b[t + 0x6a9] <= 20:
                b22[t] = U.b[t + 0x6a9]
            else:
                b22[t] = (20 - b1e[t]) & 0xff
            last = b1e[t] + b22[t]
            for b in range(b1e[t] + 1, last + 1):
                o = _mo(t, b)
                U.r[o] = G.r[0x9d46 + t * 18]
                U.r[o + 6] = G.r[0x9d46 + t * 18]
                U.b[o + 12] = G.b[0x9d54 + t * 18]
                U.b[o + 13] = G.b[0x9d54 + t * 18]
                U.l[o + 14] = G.l[0x9d50 + t * 18]
            U.b[t + 0x6a1] = (b1e[t] + b22[t]) & 0xff
            cnt = U.b[t + 0x6a1]
            for b in range(1, cnt + 1):
                o = _mo(t, b)
                if U.b[o + 13] == 0:
                    U.b[o + 18] = 1
                    b1a[t] = (b1a[t] + 1) & 0xff
                else:
                    U.b[o + 18] = 0
            U.r[0x6fc] = U.r[0x6fc] + R(b22[t]) * G.r[0x9d46 + t * 18]
            U.b[t + 0x6cd] = (20 - U.b[t + 0x6a1] + b1a[t]) & 0xff
            U.l[t * 4 + 0x6ba] = 0
            cnt = U.b[t + 0x6a1]
            for b in range(1, cnt + 1):
                o = _mo(t, b)
                if U.b[o + 12] != U.b[o + 13]:
                    U.l[t * 4 + 0x6ba] = U.l[t * 4 + 0x6ba] + U.l[o + 14]


# =====================================================================================
#  P7_5343: raw material market k (1..4)
# =====================================================================================
# company record, raw material k (26-byte records at U + k*26 + 0x5d8 ...):
#   0x5d8 Longint ordered quantity      0x5dc Real stock      0x5e2 Real consumption
#   0x5e8 Longint delivered quantity    0x5ec Real price offered per unit
# company record: 0x860 + k*6 Real deviation of the offered price from the market average [%]
#                 0x878 + k*6 Real market share in the delivered quantity [%]
C_BIG = K(0x8e, 0, 0x1c40)          # 10000.0 (initial 'previous score' of the ranking)
C_PRS_NODATA = K(0x83, 0, 0)        # 4.0  (price ratio if a price is 0)
C_PRS_CAP = K(0x82, 0, 0x4000)      # 3.0
C_BMS_CAP = K(0x83, 0, 0x2000)      # 5.0
C_RATIO_NOMIN = K(0x82, 0, 0x4000)  # 3.0  (avg/min price ratio if the minimum price is 0)


def P7_5343(m, k):
    """Raw material market k. If the market volume covers all orders, every company gets what it
    ordered. Otherwise 80 % of the volume is distributed in proportion to the orders, and the
    remaining 20 % is rationed by a ranking: score = offered price * (1 - price-change/20
    - order-change/20) (changes against last period, as ratio-1, capped), highest score first,
    equal scores share a rank; each rank gets its open orders in full or pro rata of what is left.
    Then: average price, next period's market volume (current volume times a factor that grows with
    the ratio average/minimum price, rounded to thousands, max. 10 million), price deviation and market
    share per company, and the control output appended to kontroll\\pro_N.sim."""
    G = m.G
    k &= 0xff
    L = _frame(m, 0x3dc)
    try:
        n = G.b[NU]
        a5d8 = k * 26 + 0x5d8; a5e8 = k * 26 + 0x5e8; a5ec = k * 26 + 0x5ec
        a860 = k * 6 + 0x860; a878 = k * 6 + 0x878
        vol = lambda: G.r[RM_VOL + k * 32]
        e_ = 0                       # Lloc_e
        demand = 0                   # Lloc_6
        r24 = R(0.0)                 # total expenditure
        la = 0                       # Lloc_a total delivered
        prs = [R(0.0)] * 21          # Rloc_102  price change score
        bms = [R(0.0)] * 21          # Rloc_17a  order change score
        rank = [0] * 21              # wloc_86
        share = [R(0.0)] * 21        # Rloc_292
        for u in range(1, n + 1):
            demand = sx32(_U(m, u).l[a5d8] + demand)
            P.P1_3ed8(m, u, 3, m.ds_seg, 0x091a)
        if demand > 0:
            for u in range(1, n + 1):
                share[u] = R(_U(m, u).l[a5d8]) / R(demand)
        base = [0] * 21              # Lloc_2e0  proportional allocation (80 % part)
        if vol() >= R(demand):
            for u in range(1, n + 1):
                U = _U(m, u)
                U.l[a5e8] = U.l[a5d8]
        else:
            for u in range(1, n + 1):
                base[u] = Trunc((vol() * R(0.8000000000001819)) * share[u])
            pool = R(Trunc(vol() * R(0.20000000000004547)))       # Rloc_48
            for u in range(1, n + 1):
                U = _U(m, u); O = _Uold(m, u)
                if O.r[a5ec] >= U.r[a5ec]:
                    hi, lo = O.r[a5ec], U.r[a5ec]
                else:
                    hi, lo = U.r[a5ec], O.r[a5ec]
                if lo == 0:
                    r2a = C_PRS_NODATA
                else:
                    r2a = hi / lo
                e_ = Round(r2a * C100)
                prs[u] = (R(e_) / C100) - R(1)
                if prs[u] > 3:
                    prs[u] = C_PRS_CAP
                prs[u] = prs[u] / R(2)
            for u in range(1, n + 1):
                U = _U(m, u); O = _Uold(m, u)
                if O.l[a5d8] >= U.l[a5d8]:
                    hi, lo = R(O.l[a5d8]), R(U.l[a5d8])
                else:
                    hi, lo = R(U.l[a5d8]), R(O.l[a5d8])
                if lo != 0:
                    r2a = hi / lo
                    e_ = Round(r2a * C100)
                    bms[u] = (R(e_) / C100) - R(1)
                else:
                    bms[u] = C_BMS_CAP
                if bms[u] > 5:
                    bms[u] = C_BMS_CAP
            score = [0] * 21         # Lloc_1c8
            for u in range(1, n + 1):
                U = _U(m, u)
                score[u] = Round(U.r[a5ec] * ((R(1) - (prs[u] / R(20))) - (bms[u] / R(20))))
                if score[u] < 0: score[u] = 0
            lev = 0; prev = C_BIG; best = 0
            for it in range(1, n + 1):
                cur = R(0.0)
                for u in range(1, n + 1):
                    if rank[u] == 0 and not (R(score[u]) < cur):
                        cur = R(score[u]); best = u
                if cur < prev:
                    lev += 1
                rank[best] = lev
                prev = cur
            for u in range(1, n + 1):
                _U(m, u).l[a5e8] = 0
            r42 = L.r[-0x42]
            for lv in range(1, n + 1):
                r30 = R(0.0)
                if pool > 0:
                    for u in range(1, n + 1):
                        if rank[u] == lv:
                            r30 = (R(_U(m, u).l[a5d8]) + r30) - R(base[u])
                    if r30 > pool:
                        if r30 != 0:
                            r42 = pool / r30
                        for u in range(1, n + 1):
                            if rank[u] == lv:
                                U = _U(m, u)
                                U.l[a5e8] = Round(R(sx32(U.l[a5d8] - base[u])) * r42)
                                pool = pool - R(U.l[a5e8])
                    else:
                        for u in range(1, n + 1):
                            if rank[u] == lv:
                                U = _U(m, u)
                                U.l[a5e8] = U.l[a5d8] - base[u]
                                pool = pool - R(U.l[a5e8])
            L.r[-0x42] = r42
        for u in range(1, n + 1):
            U = _U(m, u)
            U.l[a5e8] = U.l[a5e8] + base[u]
        for u in range(1, n + 1):
            U = _U(m, u)
            la = sx32(U.l[a5e8] + la)
            r24 = (R(U.l[a5e8]) * U.r[a5ec]) + r24
        if la != 0:
            l12 = Round((r24 * C100) / R(la))
            G.r[RM_AVGP + k * 32] = R(l12) / C100
        else:
            G.put_bytes(RM_AVGP + k * 32, G.bytes_at(RM_MINP + k * 32, 6))
        if G.r[RM_MINP + k * 32] != 0:
            r2a = G.r[RM_AVGP + k * 32] / G.r[RM_MINP + k * 32]
        else:
            r2a = C_RATIO_NOMIN
        if not (r2a <= R(2.5)):
            f = R(1.5)
        elif not (r2a < R(1.8999999999996362)):
            f = R(1.2999999999992724)
        elif not (r2a < R(1.6000000000003638)):
            f = R(1.2000000000007276)
        elif not (r2a < R(1.3999999999996362)):
            f = R(1)
        elif not (r2a < R(1.2000000000007276)):
            f = R(0.8999999999996362)
        else:
            f = R(0.8000000000001819)
        r5a = (vol() * f) / R(1000)
        l12 = Round(r5a)
        G.l[RM_NEWVOL + k * 32] = l12 * 1000
        if G.l[RM_NEWVOL + k * 32] > 10000000:
            G.l[RM_NEWVOL + k * 32] = 10000000
        G.l[RM_DEMAND + k * 32] = demand
        r5a = R(0.0)
        w14 = n
        for u in range(1, n + 1):
            P.P1_3ed8(m, u, 2, m.ds_seg, 0x0928)
        if n < 1:
            w14 = L.w[-0x14]
        U = _U(m, w14)
        U.r[a860] = R(0.0)
        U.r[a878] = R(0.0)
        for u in range(1, n + 1):
            U = _U(m, u)
            if G.r[RM_AVGP + k * 32] != 0:
                l218 = Round(((U.r[a5ec] / G.r[RM_AVGP + k * 32]) - R(1)) * R(10000))
            else:
                l218 = 2
            U.r[a860] = R(l218) / C100
            if U.b[0xcb2] != 0:
                U.r[a860] = R(0.0)
            if la != 0:
                l218 = Round((R(U.l[a5e8]) / R(la)) * R(10000))
                U.r[a878] = R(l218) / C100
                r5a = U.r[a878] + r5a
            else:
                U.r[a878] = C100 / R(n)
                r5a = C100
        if r5a != 100:
            L.b[-0x5b] = 0
        elif m.rules >= 2026:
            # RULES2026 #11: shares already sum to 100: no correction (flag was uninitialised)
            L.b[-0x5b] = 1
        u = 1
        while L.b[-0x5b] == 0:
            U = _U(m, u)
            if U.r[a878] != 0:
                L.b[-0x5b] = 1
                U.r[a878] = (U.r[a878] - r5a) + C100
            elif n == u:
                L.b[-0x5b] = 1
            else:
                u += 1
        # ---- control output
        f = F_SIM
        for u in range(1, n + 1):
            G.setstr(S_NUM, 255, StrL(u))
            G.setstr(S_NUM, 255, G.s[PATH] + b'kontroll\\pro_' + G.s[S_NUM])
            m.assign(f, (G.s[S_NUM] + b'.sim')[:255])
            m.append_text(f)
            if m.inoutres: raise RunError(m.ioresult(), 'Append pro_N.sim')
            m.w_ln(f); m.w_ln(f); m.w_ln(f)
            m.w_str(f, b'KONTROLLAUSGABE ROHSTOFFMARKT '); m.w_long(f, k, 1); m.w_ln(f); m.w_ln(f)
            m.w_str(f, b'Marktvolumen: '); m.w_real(f, vol(), 8, 0)
            m.w_str(f, b'   Gesamtbestellmenge: '); m.w_long(f, demand, 8); m.w_ln(f); m.w_ln(f)
            for v in range(1, n + 1):
                V = _U(m, v)
                m.w_char(f, 85); m.w_long(f, v, 2)
                m.w_str(f, b'    PA: '); m.w_real(f, V.r[a5ec], 5, 2)
                m.w_str(f, b'   BM: '); m.w_long(f, V.l[a5d8], 6)
                m.w_str(f, b'   RF: '); m.w_long(f, sx16(rank[v]), 2)
                m.w_str(f, b'   PrS:'); m.w_real(f, prs[v], 5, 2)
                m.w_str(f, b'   BMS:'); m.w_real(f, bms[v], 5, 2)
                m.w_str(f, b'   LM: '); m.w_long(f, V.l[a5e8], 6)
                m.w_ln(f)
            m.w_ln(f)
            m.w_str(f, b'Gesamtausgaben     :'); m.w_real(f, r24, 10, 0); m.w_ln(f)
            m.w_str(f, b'Gesamtliefermenge  :'); m.w_long(f, la, 10); m.w_ln(f)
            m.w_str(f, b'Durchschnittspreis :'); m.w_real(f, G.r[RM_AVGP + k * 32], 10, 2); m.w_ln(f)
            m.w_str(f, b'Mindestpreis       :'); m.w_real(f, G.r[RM_MINP + k * 32], 10, 2); m.w_ln(f)
            m.w_str(f, 'Faktor für neues MV:'.encode('cp437')); m.w_real(f, r2a, 10, 2); m.w_ln(f)
            m.w_str(f, b'Neues Marktvolumen :'); m.w_long(f, G.l[RM_NEWVOL + k * 32], 10); m.w_ln(f)
            m.w_ln(f)
            for v in range(1, n + 1):
                V = _U(m, v)
                m.w_char(f, 85); m.w_long(f, v, 2)
                m.w_str(f, b'   Abweichung DP: '); m.w_real(f, V.r[a860], 8, 2)
                m.w_str(f, b'   Marktanteil: '); m.w_real(f, V.r[a878], 8, 2)
                m.w_ln(f)
            m.close(f)
    finally:
        m.sp = L._saved_sp


# =====================================================================================
#  P7_02c5: production per company
# =====================================================================================
# environment: 0x9c56 + p*65 + t*6  Real  machine time of machine type t per unit of product p
#              0x9c6e + p*65 + b*6  Real  raw material b per unit of product p
#              0x9d42 + t*18 + q    byte  operating material ('Betriebsstoff') q needed per machine of type t
#              0x9e4d + t*10 + f*2  int   divisor for the BS-stock f of machine type t (see notes)
# company:     0x6b1 byte maintenance rate [%] (also caps the machine utilisation)
#              0x6ae..0x6b0 char  production preference order ('A','B','C')
#              0x67a + p*8 Longint planned quantity of product p
#              0x6e6 + p*4 Longint realised production of product p
#              0x6cc + t*6 Real    utilisation of machine type t [%]
#              0x714       Real    maintenance cost
#              0x5e2 + b*26 Real   raw material consumption
#              0x64e/0x652/0x656 + q*12 Longint BS: purchases / stock / consumption
def P7_02c5(m):
    """Production per company: available operating materials ('Betriebsstoffe') and maintenance rate
    limit the usable machine capacity; raw material stocks and machine hours limit the quantity of each
    product (in the company's preference order, each product uses up what is left); the realised
    quantities, BS consumption, raw material consumption, machine utilisation and maintenance costs are
    stored. Unit cost components are computed as well but only used in the (disabled) cost report.
    Writes kontroll\\pro_N.sim (control output) and appends the production plan to ex_N.txt."""
    G = m.G
    L = _frame(m, 0x578)
    try:
        P.P1_3f28(m, G.w[0x0002])
        n = G.b[NU]
        for d in range(1, n + 1):
            P.P1_3ed8(m, d, 3, m.ds_seg, 0x08c6)
            U = _U(m, d); O = _Uold(m, d)
            f = F_SIM
            G.setstr(S_NUM, 255, StrL(d))
            G.setstr(S_NUM, 255, G.s[PATH] + b'kontroll\\pro_' + G.s[S_NUM])
            m.assign(f, (G.s[S_NUM] + b'.sim')[:255])
            m.rewrite_text(f)
            m.w_ln(f)
            m.w_str(f, '            *** KONTROLLAUSGABE FÜR DEN PRODUKTIONSBEREICH ***'.encode('cp437'))
            m.w_ln(f); m.w_ln(f)
            m.w_str(f, b'                             UNTERNEHMEN: '); m.w_long(f, d, 3)
            m.w_ln(f); m.w_ln(f)
            # constants: labour(?) cost rates per BS type (loc_b4[1..3]) and raw material prices (loc_29e[1..4])
            L.r[-0xae] = K(132, 0, 0x4000)
            L.r[-0xa8] = K(132, 0, 0x7000)
            L.r[-0xa2] = K(0x3385, 0x3333, 0x1733)
            L.r[-0x298] = K(132, 0, 0x2800)
            L.r[-0x292] = K(132, 0, 0x1000)
            L.r[-0x28c] = K(132, 0, 0x4000)
            L.r[-0x286] = K(133, 0, 0x0400)
            # number of productive machines per type (not bought in the last period)
            for t in range(1, 5):
                L.b[-0x1c1 + t] = 0
                for b in range(1, O.b[t + 0x6a1] + 1):
                    o = _mo(t, b)
                    if O.b[o + 12] != O.b[o + 13]:
                        L.b[-0x1c1 + t] = L.b[-0x1c1 + t] + 1
            # operating materials q = 1..3: need, availability, ratio
            for q in range(1, 4):
                L.l[-0x82 + q * 4] = 0
                for t in range(1, 5):
                    L.l[-0x82 + q * 4] = L.l[-0x82 + q * 4] + sx16(L.b[-0x1c1 + t] * G.b[0x9d42 + t * 18 + q])
                L.l[-0x8e + q * 4] = O.l[q * 12 + 0x652] + U.l[q * 12 + 0x64e]
                if L.l[-0x82 + q * 4] == 0:
                    L.r[-0xa2 + q * 6] = R(0.0)
                    U.l[q * 12 + 0x656] = 0
                else:
                    L.r[-0xa2 + q * 6] = R(L.l[-0x8e + q * 4]) / R(L.l[-0x82 + q * 4])
                    if not (L.r[-0xa2 + q * 6] <= 1):
                        L.r[-0xa2 + q * 6] = K(129, 0, 0)
                    if L.l[-0x8e + q * 4] > L.l[-0x82 + q * 4]:
                        U.l[q * 12 + 0x656] = L.l[-0x82 + q * 4]
                    else:
                        U.l[q * 12 + 0x656] = L.l[-0x8e + q * 4]
            L.r[-0x1b] = L.r[-0x9c]
            for q in range(2, 4):
                if not (L.r[-0xa2 + q * 6] >= L.r[-0x1b]):
                    L.r[-0x1b] = L.r[-0xa2 + q * 6]
            x = R(U.b[0x6b1]) / C100
            if not (x >= L.r[-0x1b]):
                L.r[-0x21] = R(U.b[0x6b1]) / C100
            else:
                L.r[-0x21] = L.r[-0x1b]
            P.P1_3ed8(m, d, 3, m.ds_seg, 0x08d4)
            for t in range(1, 5):
                L.r[-0x1f6 + t * 6] = R(O.l[t * 4 + 0x6ba]) * L.r[-0x21]
            for t in range(1, 5):
                for g in range(1, 6):
                    dv = G.w[0x9e4d + t * 10 + g * 2]
                    if dv != 0:
                        L.r[-0x49c + t * 30 + g * 6] = U.r[t * 30 + g * 6 + 0x70e] / R(dv)
                    else:
                        L.r[-0x49c + t * 30 + g * 6] = U.r[t * 30 + g * 6 + 0x70e] / R(1)
            for t in range(1, 5):
                L.r[-0x1de + t * 6] = L.r[-0x496 + t * 30]
                for g in range(2, 6):
                    if not (L.r[-0x49c + t * 30 + g * 6] >= L.r[-0x1de + t * 6]):
                        L.r[-0x1de + t * 6] = L.r[-0x49c + t * 30 + g * 6]
            P.P1_3ed8(m, d, 3, m.ds_seg, 0x08e2)
            # usable machine hours per type
            for t in range(1, 5):
                if not (L.r[-0x1f6 + t * 6] <= L.r[-0x1de + t * 6]):
                    L.r[-0x20e + t * 6] = Int(L.r[-0x1de + t * 6])
                else:
                    L.r[-0x20e + t * 6] = Int(L.r[-0x1f6 + t * 6])
                L.r[-0x226 + t * 6] = L.r[-0x20e + t * 6]
            # raw material available (stock + last delivery)
            for b in range(1, 5):
                L.r[-0x23e + b * 6] = O.r[b * 26 + 0x5dc] + R(O.l[b * 26 + 0x5e8])
                L.r[-0x256 + b * 6] = L.r[-0x23e + b * 6]
            for q in range(1, 4):
                c = U.b[q + 0x6ad]
                L.b[-0x73 + q] = 1 if c == 65 else (2 if c == 66 else 3)
            P.P1_3ed8(m, d, 3, m.ds_seg, 0x08ef)
            for f in (F_SIM, None):
                if f is None:
                    f = F_EX
                    G.setstr(S_NUM2, 255, StrL(d))
                    m.assign(f, (G.s[PATH] + b'ex_' + G.s[S_NUM2] + b'.txt')[:255])
                    m.append_text(f)
                    if m.ioresult() != 0:
                        m.rewrite_text(f)
                m.w_str(f, b'I. PRODUKTIONSMENGEN'); m.w_ln(f); m.w_ln(f)
                m.w_str(f, b'Geplante Produktionsmengen pro Produktart'); m.w_ln(f)
                m.w_str(f, b'Produkt A: '); m.w_long(f, U.l[0x682], 6)
                m.w_str(f, b'      Produkt B: '); m.w_long(f, U.l[0x68a], 6)
                m.w_str(f, b'      Produkt C: '); m.w_long(f, U.l[0x692], 6)
                m.w_ln(f); m.w_ln(f)
                m.w_str(f, 'Produktionspräferenzordnung:  '.encode('cp437'))
                m.w_char(f, U.b[0x6ae]); m.w_str(f, b'  ')
                m.w_char(f, U.b[0x6af]); m.w_str(f, b'  ')
                m.w_char(f, U.b[0x6b0])
                m.w_str(f, b'   ( '); m.w_long(f, L.b[-0x72], 0)
                m.w_str(f, b'  '); m.w_long(f, L.b[-0x71], 0)
                m.w_str(f, b'  '); m.w_long(f, L.b[-0x70], 0)
                m.w_str(f, b' )'); m.w_ln(f)
            m.close(F_EX)
            f = F_SIM
            for p in range(1, 4):
                m.w_ln(f); m.w_ln(f)
                m.w_str(f, b'                           PRODUKT '); m.w_char(f, U.b[p + 0x6ad]); m.w_ln(f)
                m.w_str(f, '                          ─────────── '.encode('cp437')); m.w_ln(f); m.w_ln(f)
                m.w_str(f, b'Produktionsrestriktionen durch die Rohstoffe'); m.w_ln(f)
                for i in range(1, 5):
                    m.w_str(f, (b'RO_GR_' if i == 1 else b'    RO_GR_') + StrL(i) + b':')
                    m.w_real(f, L.r[-0x256 + i * 6], 8, 0)
                m.w_ln(f); m.w_ln(f)
                m.w_str(f, b'Produktionsrestriktionen durch die Maschinen'); m.w_ln(f)
                for i in range(1, 5):
                    m.w_str(f, (b'M_GES_' if i == 1 else b'    M_GES_') + StrL(i) + b':')
                    m.w_real(f, L.r[-0x226 + i * 6], 8, 0)
                m.w_ln(f)
                c = L.b[-0x73 + p]
                for b in range(1, 5):
                    a = G.r[0x9c6e + c * 65 + b * 6]
                    if a != 0:
                        L.r[-0x32e + b * 6] = L.r[-0x256 + b * 6] / a
                    else:
                        L.r[-0x32e + b * 6] = R(U.l[c * 8 + 0x67a])
                for t in range(1, 5):
                    a = G.r[0x9c56 + c * 65 + t * 6]
                    if a != 0:
                        L.r[-0x316 + t * 6] = L.r[-0x226 + t * 6] / a
                    else:
                        L.r[-0x316 + t * 6] = R(U.l[c * 8 + 0x67a])
                L.r[-0x27] = L.r[-0x328]
                for i in range(2, 9):
                    if not (L.r[-0x32e + i * 6] >= L.r[-0x27]):
                        L.r[-0x27] = L.r[-0x32e + i * 6]
                L.l[-0x15] = Trunc(L.r[-0x27] + R(0.010000000000005116))
                if L.l[-0x15] < 0:
                    L.l[-0x15] = 0
                if U.l[c * 8 + 0x67a] <= L.l[-0x15]:
                    U.l[c * 4 + 0x6e6] = U.l[c * 8 + 0x67a]
                else:
                    U.l[c * 4 + 0x6e6] = L.l[-0x15]
                for b in range(1, 5):
                    L.r[-0x256 + b * 6] = L.r[-0x256 + b * 6] - (R(U.l[c * 4 + 0x6e6]) * G.r[0x9c6e + c * 65 + b * 6])
                for t in range(1, 5):
                    L.r[-0x226 + t * 6] = L.r[-0x226 + t * 6] - (R(U.l[c * 4 + 0x6e6]) * G.r[0x9c56 + c * 65 + t * 6])
                m.w_ln(f)
                m.w_str(f, 'Variablen für Zwischenrechnungen'.encode('cp437')); m.w_ln(f)
                for i in range(1, 9):
                    m.w_str(f, (b'ZS_' if i in (1, 5) else b'    ZS_') + StrL(i) + b':')
                    m.w_real(f, L.r[-0x32e + i * 6], 10, 2)
                    if i in (4, 8): m.w_ln(f)
                m.w_ln(f)
                m.w_str(f, b'Restriktion:'); m.w_long(f, U.l[c * 4 + 0x6e6], 10)
                m.w_ln(f); m.w_ln(f)
            P.P1_3ed8(m, d, 3, m.ds_seg, 0x08fd)
            # ---- costs
            L.r[-0x3f] = R(0.0)
            for t in range(1, 5):
                L.r[-0x26e + t * 6] = R(0.0)
                for g in range(1, 6):
                    L.r[-0x26e + t * 6] = L.r[-0x26e + t * 6] + (U.r[t * 30 + g * 6 + 0x70e] * U.r[g * 6 + 0x988])
                L.r[-0x3f] = L.r[-0x26e + t * 6] + L.r[-0x3f]
            L.r[-0x39] = R(0.0)
            for t in range(1, 5):
                L.r[-0x2b6 + t * 6] = R(0.0)
                for q in range(1, 4):
                    L.r[-0x2b6 + t * 6] = L.r[-0x2b6 + t * 6] + ((L.r[-0xb4 + q * 6] * L.r[-0xa2 + q * 6])
                                                                 * R(sx16(L.b[-0x1c1 + t] * G.b[0x9d42 + t * 18 + q])))
                L.r[-0x39] = L.r[-0x2b6 + t * 6] + L.r[-0x39]
            L.r[-0x45] = R(0.0)
            for t in range(1, 5):
                for b in range(1, O.b[t + 0x6a1] + 1):
                    o = _mo(t, b)
                    if O.b[o + 12] != O.b[o + 13] and O.b[o + 12] != 0:
                        L.r[-0x45] = (O.r[o] / R(O.b[o + 12])) + L.r[-0x45]
            for t in range(1, 5):
                L.r[-0x286 + t * 6] = L.r[-0x26e + t * 6] + L.r[-0x2b6 + t * 6]
            for p in range(1, 4):
                for t in range(1, 5):
                    L.r[-0x38e + p * 24 + t * 6] = G.r[0x9c56 + p * 65 + t * 6] * R(U.l[p * 4 + 0x6e6])
            for t in range(1, 5):
                L.r[-0x2e6 + t * 6] = R(0.0)
                for p in range(1, 4):
                    L.r[-0x2e6 + t * 6] = L.r[-0x2e6 + t * 6] + L.r[-0x38e + p * 24 + t * 6]
            for t in range(1, 5):
                if L.r[-0x2e6 + t * 6] != 0:
                    L.r[-0x2ce + t * 6] = L.r[-0x286 + t * 6] / L.r[-0x2e6 + t * 6]
                else:
                    L.r[-0x2ce + t * 6] = R(0.0)
            for p in range(1, 4):
                for t in range(1, 5):
                    L.r[-0x3d6 + p * 24 + t * 6] = L.r[-0x38e + p * 24 + t * 6] * L.r[-0x2ce + t * 6]
            for p in range(1, 4):
                L.r[-0xfc + p * 6] = R(0.0)
                for t in range(1, 5):
                    L.r[-0xfc + p * 6] = L.r[-0xfc + p * 6] + L.r[-0x3d6 + p * 24 + t * 6]
                if U.l[p * 4 + 0x6e6] == 0:
                    L.r[-0x120 + p * 6] = R(0.0)
                else:
                    L.r[-0x120 + p * 6] = L.r[-0xfc + p * 6] / R(U.l[p * 4 + 0x6e6])
            for p in range(1, 4):
                for b in range(1, 5):
                    L.r[-0x418 + b * 18 + p * 6] = R(U.l[p * 4 + 0x6e6]) * G.r[0x9c6e + p * 65 + b * 6]
            L.r[-0x2d] = R(0.0)
            for p in range(1, 4):
                L.r[-0xea + p * 6] = R(0.0)
                for b in range(1, 5):
                    L.r[-0xea + p * 6] = L.r[-0xea + p * 6] + (L.r[-0x418 + b * 18 + p * 6] * L.r[-0x29e + b * 6])
                L.r[-0x2d] = L.r[-0xea + p * 6] + L.r[-0x2d]
                if U.l[p * 4 + 0x6e6] == 0:
                    L.r[-0x10e + p * 6] = R(0.0)
                else:
                    L.r[-0x10e + p * 6] = L.r[-0xea + p * 6] / R(U.l[p * 4 + 0x6e6])
                L.r[-0x132 + p * 6] = L.r[-0x10e + p * 6] + L.r[-0x120 + p * 6]
            for p in range(1, 4):
                L.r[-0xc6 + p * 6] = L.r[-0xfc + p * 6] + L.r[-0xea + p * 6]
            L.r[-0x33] = (L.r[-0x2d] + L.r[-0x39]) + L.r[-0x3f]
            for t in range(1, 5):
                if O.l[t * 4 + 0x6ba] != 0:
                    U.r[t * 6 + 0x6cc] = (L.r[-0x2e6 + t * 6] * C100) / R(O.l[t * 4 + 0x6ba])
                else:
                    U.r[t * 6 + 0x6cc] = R(0.0)
            U.r[0x714] = R(0.0)
            for t in range(1, 5):
                L.r[-0x2fe + t * 6] = R(0.0)
                for b in range(1, O.b[t + 0x6a1] + 1):
                    o = _mo(t, b)
                    L.r[-0x2fe + t * 6] = L.r[-0x2fe + t * 6] + ((O.r[o] - O.r[o + 6]) * R(0.010000000000005116))
                L.r[-0x2fe + t * 6] = L.r[-0x2fe + t * 6] * (R(U.b[0x6b1]) / C100)
                U.r[0x714] = U.r[0x714] + L.r[-0x2fe + t * 6]
            L.r[-0x4b] = (L.r[-0x33] + L.r[-0x45]) + U.r[0x714]
            for p in range(1, 4):
                if L.r[-0xc6 + p * 6] == 0 or L.r[-0x33] == 0:
                    L.r[-0x144 + p * 6] = R(0.0)
                else:
                    L.r[-0x144 + p * 6] = L.r[-0xc6 + p * 6] / L.r[-0x33]
            for p in range(1, 4):
                if U.l[p * 4 + 0x6e6] != 0:
                    L.r[-0xd8 + p * 6] = L.r[-0xc6 + p * 6] / R(U.l[p * 4 + 0x6e6])
                else:
                    L.r[-0xd8 + p * 6] = R(0.0)
            for p in range(1, 4):
                if U.l[p * 4 + 0x6e6] == 0:
                    L.r[-0x156 + p * 6] = R(0.0)
                    L.r[-0x168 + p * 6] = R(0.0)
                else:
                    L.r[-0x156 + p * 6] = (L.r[-0x144 + p * 6] * U.r[0x714]) / R(U.l[p * 4 + 0x6e6])
                    L.r[-0x168 + p * 6] = (L.r[-0x144 + p * 6] * L.r[-0x45]) / R(U.l[p * 4 + 0x6e6])
                L.r[-0x17a + p * 6] = (L.r[-0x132 + p * 6] + L.r[-0x156 + p * 6]) + L.r[-0x168 + p * 6]
            for b in range(1, 5):
                U.r[b * 26 + 0x5e2] = R(0.0)
                for p in range(1, 4):
                    U.r[b * 26 + 0x5e2] = U.r[b * 26 + 0x5e2] + L.r[-0x418 + b * 18 + p * 6]
            if L.r[-0x4b] != 0:
                L.r[-0x57] = (L.r[-0x2d] / L.r[-0x4b]) * C100
                L.r[-0x5d] = (L.r[-0x39] / L.r[-0x4b]) * C100
                L.r[-0x63] = (L.r[-0x3f] / L.r[-0x4b]) * C100
                L.r[-0x69] = (U.r[0x714] / L.r[-0x4b]) * C100
                L.r[-0x6f] = (L.r[-0x45] / L.r[-0x4b]) * C100
            else:
                for a in (-0x57, -0x5d, -0x63, -0x69, -0x6f): L.r[a] = R(0.0)
            for p in range(1, 4):
                if L.r[-0x17a + p * 6] == 0:
                    for a in (-0x18c, -0x19e, -0x1b0, -0x1c2): L.r[a + p * 6] = R(0.0)
                else:
                    L.r[-0x18c + p * 6] = (L.r[-0x10e + p * 6] / L.r[-0x17a + p * 6]) * C100
                    L.r[-0x19e + p * 6] = (L.r[-0x120 + p * 6] / L.r[-0x17a + p * 6]) * C100
                    L.r[-0x1b0 + p * 6] = (L.r[-0x156 + p * 6] / L.r[-0x17a + p * 6]) * C100
                    L.r[-0x1c2 + p * 6] = (L.r[-0x168 + p * 6] / L.r[-0x17a + p * 6]) * C100
            m.close(F_SIM)
    finally:
        m.sp = L._saved_sp


# =====================================================================================
#  P7_7d45: production section of the result report ber_N.txt
# =====================================================================================
SEP_MA = ' ───────┼──────┼───────────┼────────────┼────────────┼─────────┼───────────'.encode('cp437')


def P7_7d45(m):
    """Append the production section to every company's result report ber_N.txt: production data
    (opening stock, merchandise purchases, planned and realised production per product), production
    order, machine park (price, book value, remaining/total life, capacity), maintenance rate,
    machine utilisation, raw material market and raw material stocks, operating material stocks."""
    G = m.G
    n = G.b[NU]
    e = lambda s: s.encode('cp437')
    for u in range(1, n + 1):
        U = _U(m, u); O = _Uold(m, u)
        name = (G.s[PATH] + b'ber_' + StrL(u)[:2] + b'.txt')[:80]
        f = m.local_file()
        m.assign(f, name)
        m.append_text(f)
        if m.ioresult() != 0:
            continue
        sp = lambda: (m.w_char(f, 32), m.w_ln(f))
        sp(); sp()
        m.w_str(f, e(' ¥PRODUKTIONSBEREICH¥ ')); m.w_ln(f)
        sp()
        m.w_str(f, e(' Φ1. ProduktionsdatenΦ ')); m.w_ln(f)
        sp()
        m.w_str(f, e('            │ Anfangsbestand │  Zugänge an  │   geplante   │ realisierte  ')); m.w_ln(f)
        m.w_str(f, e('            │     [STK]      │ Handelsware  │  Produktion  │  Produktion  ')); m.w_ln(f)
        m.w_str(f, e(' ───────────┼────────────────┼──────────────┼──────────────┼──────────────')); m.w_ln(f)
        for p, ch in ((1, 'A'), (2, 'B'), (3, 'C')):
            m.w_str(f, e(f'  Produkt {ch} │  ')); m.w_long(f, O.l[0x676 + p * 8], 10)
            m.w_str(f, e('    │    ')); m.w_long(f, U.l[0x692 + p * 4], 6)
            m.w_str(f, e('    │    ')); m.w_long(f, U.l[0x67a + p * 8], 6)
            m.w_str(f, e('    │    ')); m.w_long(f, U.l[0x6e6 + p * 4], 6)
            m.w_ln(f)
        sp(); sp()
        m.w_str(f, b' Produktionsreihenfolge:  Prod.  '); m.w_char(f, U.b[0x6ae])
        m.w_str(f, b'   '); m.w_char(f, U.b[0x6af])
        m.w_str(f, b'   '); m.w_char(f, U.b[0x6b0]); m.w_ln(f)
        sp(); sp()
        anym = 0
        for t in range(1, 5):
            if U.b[t + 0x6a1] > 0:
                anym = 1
        if anym:
            m.w_str(f, e(' Φ2. MaschinenbestandΦ (zu Beginn der aktuellen Periode)')); m.w_ln(f)
            sp()
            m.w_str(f, e('        │Ma.Nr.│ Kaufpreis │Restbuchwert│Restlaufzeit│Kapazität│ Gesamtkap.')); m.w_ln(f)
            m.w_str(f, e('        │      │  [Mio DM] │  [Mio DM]  │ [PERIODEN] │  [KE]   │    [KE]   ')); m.w_ln(f)
            m.w_str(f, SEP_MA); m.w_ln(f)
            for t in range(1, 5):
                cnt = U.b[t + 0x6a1]
                for b in range(1, cnt + 1):
                    o = _mo(t, b)
                    r162 = U.r[o] / R(1000000)
                    r168 = U.r[o + 6] / R(1000000)
                    if b == 1:
                        m.w_str(f, b'  Typ '); m.w_long(f, t, 1); m.w_str(f, e(' │  '))
                    else:
                        m.w_str(f, e('        │  '))
                    m.w_long(f, b, 2); m.w_str(f, e('  │  '))
                    m.w_real(f, r162, 6, 2); m.w_str(f, e('   │   '))
                    m.w_real(f, r168, 6, 3); m.w_str(f, e('   │  '))
                    m.w_long(f, U.b[o + 13], 2); m.w_str(f, b'  (')
                    m.w_long(f, U.b[o + 12], 2)
                    cap = 0 if U.b[o + 13] == U.b[o + 12] else U.l[o + 14]
                    m.w_str(f, e(')  │  ')); m.w_long(f, cap, 5); m.w_str(f, e('  │'))
                    if b == 1:
                        m.w_long(f, U.l[t * 4 + 0x6ba], 8); m.w_ln(f)
                        if U.b[t + 0x6a1] == 1 and t != 4 and U.b[t + 0x6a2] > 0:
                            m.w_str(f, SEP_MA); m.w_ln(f)
                    else:
                        m.w_ln(f)
                        if U.b[t + 0x6a1] == b and t != 4 and U.b[0x6a5] > 0:
                            m.w_str(f, SEP_MA); m.w_ln(f)
        else:
            m.w_str(f, e(' Φ2. MaschinenbestandΦ ')); m.w_ln(f)
            sp()
            m.w_str(f, b' Es sind keine Maschinen vorhanden !!!'); m.w_ln(f)
        sp(); sp()
        m.w_str(f, b' Instandhaltungssatz   :  '); m.w_long(f, U.b[0x6b1], 3); m.w_str(f, b' % '); m.w_ln(f)
        sp()
        m.w_str(f, b' Auslastungsgrad       :  Ma.-Typ  1: '); m.w_real(f, U.r[0x6d2], 6, 2)
        m.w_str(f, b' %       2: '); m.w_real(f, U.r[0x6d8], 6, 2); m.w_str(f, b' % '); m.w_ln(f)
        m.w_str(f, b'                                   3: '); m.w_real(f, U.r[0x6de], 6, 2)
        m.w_str(f, b' %       4: '); m.w_real(f, U.r[0x6e4], 6, 2); m.w_str(f, b' % '); m.w_ln(f)
        sp(); sp()
        m.w_str(f, e(' Φ3. RohstoffeΦ ')); m.w_ln(f)
        sp()
        m.w_str(f, e(' Φ3.1. RohstoffmarktΦ ')); m.w_ln(f)
        sp()
        m.w_str(f, e('         │ Marktvol.│Min.preise│  Preis-  │φ - Preise│ Bestell- │ Liefer-  ')); m.w_ln(f)
        m.w_str(f, e('         │[Mio. STK]│ [DM/STK] │ angebote │ [DM/STK] │  menge   │  menge   ')); m.w_ln(f)
        m.w_str(f, e(' ────────┼──────────┼──────────┼──────────┼──────────┼──────────┼──────────')); m.w_ln(f)
        m.w_str(f, e('  RO:    │          │          │          │          │          │          ')); m.w_ln(f)
        for k in range(1, 5):
            r162 = G.r[RM_VOL + k * 32] / R(1000000)
            m.w_str(f, b'   Typ '); m.w_long(f, k, 1); m.w_str(f, e(' │  '))
            m.w_real(f, r162, 6, 3); m.w_str(f, e('  │ '))
            m.w_real(f, G.r[RM_MINP + k * 32], 6, 2); m.w_str(f, e('   │'))
            m.w_real(f, U.r[k * 26 + 0x5ec], 7, 2); m.w_str(f, e('   │'))
            m.w_real(f, G.r[RM_AVGP + k * 32], 7, 2); m.w_str(f, e('   │  '))
            m.w_long(f, U.l[k * 26 + 0x5d8], 6); m.w_str(f, e('  │  '))
            m.w_long(f, U.l[k * 26 + 0x5e8], 6); m.w_ln(f)
        sp(); sp()
        m.w_str(f, e(' Φ3.2. RohstoffdatenΦ')); m.w_ln(f)
        sp()
        m.w_str(f, e('          │Anfangsbest.│ Zugänge in │Ro-Verbrauch│ Endbestand │Einsatzmögl.')); m.w_ln(f)
        m.w_str(f, e('          │   [STK]    │ dieser Per.│   [STK]    │   [STK]    │nächste Per.')); m.w_ln(f)
        m.w_str(f, e(' ─────────┼────────────┼────────────┼────────────┼────────────┼────────────')); m.w_ln(f)
        m.w_str(f, e('  RO:     │            │            │            │            │            ')); m.w_ln(f)
        for k in range(1, 5):
            r162 = U.r[k * 26 + 0x5dc] + R(U.l[k * 26 + 0x5e8])
            m.w_str(f, b'   Typ '); m.w_long(f, k, 1); m.w_str(f, e('  │'))
            m.w_real(f, O.r[k * 26 + 0x5dc], 9, 0); m.w_str(f, e('   │  '))
            m.w_long(f, O.l[k * 26 + 0x5e8], 7); m.w_str(f, e('   │  '))
            m.w_real(f, U.r[k * 26 + 0x5e2], 7, 0); m.w_str(f, e('   │'))
            m.w_real(f, U.r[k * 26 + 0x5dc], 9, 0); m.w_str(f, e('   │'))
            m.w_real(f, r162, 9, 0); m.w_ln(f)
        sp(); sp()
        m.w_str(f, e(' Φ4. BetriebsstoffeΦ')); m.w_ln(f)
        sp()
        m.w_str(f, e('          │Anfangsbest.│ Zugänge in │Bs-Verbrauch│ Endbestand ')); m.w_ln(f)
        m.w_str(f, e('          │   [STK]    │ dieser Per.│   [STK]    │   [STK]    ')); m.w_ln(f)
        m.w_str(f, e(' ─────────┼────────────┼────────────┼────────────┼────────────')); m.w_ln(f)
        m.w_str(f, e('  BS:     │            │            │            │            ')); m.w_ln(f)
        for q in range(1, 4):
            m.w_str(f, b'   Typ '); m.w_long(f, q, 1); m.w_str(f, e('  │ '))
            m.w_long(f, O.l[q * 12 + 0x652], 7); m.w_str(f, e('    │   '))
            m.w_long(f, U.l[q * 12 + 0x64e], 5); m.w_str(f, e('    │ '))
            m.w_long(f, U.l[q * 12 + 0x656], 7); m.w_str(f, e('    │ '))
            m.w_long(f, U.l[q * 12 + 0x652], 7); m.w_ln(f)
        sp(); sp()
        m.close(f)
