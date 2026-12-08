"""Modellrechnung (SP2.EXE menu 907, dialog B_MOD_EIN): faithful port of the player's what-if projection.

Memory-faithful translation of the SP2 procedures (same conventions as port/ref, see PORTING.md): globals
at their DS offsets, the four decision alternatives are DS records G_457b + k*3263 (k = 1..4), the
unchanged state after the last period ('record 5') lives at DS 0x8536.
Alternative fields are addressed through A = G.sub(alt*3263) with the ORIGINAL global numbers, e.g.
A.r[0x4f5d] is the Real at G_4f5d[alt*3263] (record offset 0x9e2).

Entry points
  modellrechnung(m)   whole computation as the result window does it (P4_58e5 setup + P4_54b4)
  P4_51eb(m, slot, alt, link)   the per-alternative driver (near procedure of the result window)
  P4_5beb(m)          closing the window: restore the computed alternatives from <u>zwisch.mmm
Every original procedure P<seg>_<off> is a function of the same name; arguments are the 16-bit words
in Pascal push order. The module is self-contained (no shared namespace with other sp2ref modules).
Test: port/sp2modtest.py (spec: spec/modellrechnung.md).
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..')); sys.path.insert(0, os.path.join(HERE, '..', 're'))
from bprt import R, Trunc, Round, Int, Frac, StrL, StrR, K, sx16, sx32, idiv, imod, RunError, ValL
from r48 import to_bytes, from_bytes

C0 = R(0.0); C1 = R(1.0); C100 = R(100.0)

# ---- globals (DS)
U_NR = 0x9cb3          # int  own company number u
NCOMP = 0x9cb5         # byte number of companies
PERIOD = 0x9cb6        # int  current period n
PATH = 0x9ccf          # string data path 'arbdat\'
ALTSEL = 0x9fa6        # int[u] alternative currently being edited
ALT0 = 0x457b          # alternative k record = DS 0x457b + k*3263 (company record layout of LE1)
REC5 = 0x8536          # record 5: state after the last period (unchanged)
EMP = 0x4a07           # 95-byte personnel record buffer
F_EMP = 0x4a66         # typed file (95) personnel
F_COPY = 0x4987        # typed file (95) copy target
F_MA = 0x48a8          # typed file (840) MA_P<n>.DAT
F_FIN = 0x41f6         # typed file (739) fin.dat
F_BEN = 0x4c24         # typed file (95) BEN requests
F_ZW = 0x4286          # typed file (0xcbf) <u>zwisch.mmm
T_KON = 0x32f7         # text file kontroll\mod<u>.kon
T_MOD = 0x33fa         # text file kontroll\mod_<u>.mod
FIN = 0x3c30           # fin.dat record of company u (current, 739 bytes); G_3f13 = previous period


def ALT(m):
    """view of the alternative currently selected (G_9fa6[u]) with original global numbering"""
    G = m.G
    return G.sub(G.w[ALTSEL + G.w[U_NR] * 2] * 3263)


def sstr(m, seg, off, maxlen=255):
    return m.at((seg, off)).s[0][:maxlen]


# ======================================================================== segment 3: alternative files
def P3_33fa(m, sseg, soff, dseg, doff):
    """copy a file of 95-byte personnel records src -> dst (nothing happens if src cannot be opened)"""
    G = m.G
    src = sstr(m, sseg, soff, 80); dst = sstr(m, dseg, doff, 80)
    m.assign(F_EMP, src)
    m.reset(F_EMP, 95)
    if m.ioresult() != 0:
        return
    m.assign(F_COPY, dst)
    m.rewrite(F_COPY, 95)
    n = sx16(m.filesize(F_EMP))
    for k in range(1, n + 1):
        m.seek(F_EMP, k - 1)
        m.read_rec(F_EMP, G, EMP)
        m.seek(F_COPY, k - 1)
        m.write_rec(F_COPY, G, EMP)
    m.close(F_COPY)
    m.close(F_EMP)


def P3_35ca(m, alt):
    """alternative switch: save the live personnel files of company u as the working copies of
    alternative `alt` (persdat\\TMP\\MU<u>.T<alt>, TMP\\BESCH\\BES_U<u>.T<alt>, BEN_U<u>.T<alt>) and load
    the copies of the alternative G_9fa6[u] into the live files"""
    G = m.G
    L = m.frame(0x1f5)
    try:
        u = StrL(G.w[U_NR])
        G.w[0x4ca5] = alt
        for live, tmp in ((b'PERSDAT\\MU' + u + b'_P' + StrL(G.w[PERIOD]) + b'.DAT', b'PERSDAT\\TMP\\MU' + u + b'.T'),
                          (b'PERSDAT\\BES_U' + u + b'.DAT', b'PERSDAT\\TMP\\BESCH\\BES_U' + u + b'.T'),
                          (b'PERSDAT\\BEN_U' + u + b'.DAT', b'PERSDAT\\TMP\\BESCH\\BEN_U' + u + b'.T')):
            L.setstr(-0xa4, 80, G.s[PATH] + live)
            L.setstr(-0xf5, 80, G.s[PATH] + tmp + StrL(G.w[0x4ca5]))
            P3_33fa(m, m.ds_seg, L.bp - 0xa4, m.ds_seg, L.bp - 0xf5)
            L.setstr(-0xf5, 80, G.s[PATH] + tmp + StrL(G.w[ALTSEL + G.w[U_NR] * 2]))
            P3_33fa(m, m.ds_seg, L.bp - 0xf5, m.ds_seg, L.bp - 0xa4)
    finally:
        m.leave(L)


# ======================================================================== segment 11: fin.dat
def P11_3eba(m, hwnd, u):
    """read fin.dat: record u-1 -> G_3c30 (current), record ncomp+u-1 -> G_3f13 (previous period)"""
    G = m.G
    m.assign(F_FIN, G.s[PATH] + b'fin.dat')
    m.reset(F_FIN, 739)
    if m.ioresult() != 0:
        return                                  # P15_3e59: message 'Nochmal versuchen'
    m.seek(F_FIN, u - 1)
    m.read_rec(F_FIN, G, FIN)
    m.seek(F_FIN, G.b[NCOMP] + u - 1)
    m.read_rec(F_FIN, G, 0x3f13)
    m.close(F_FIN)


# ======================================================================== segment 9: personnel costs
def qidx(q):
    """P9_0002: qualification 0..4 -> 0..4, 5..10 -> 5; other values: no change (None)"""
    if 0 <= q <= 4: return q
    if 5 <= q <= 10: return 5
    return None


def P9_0002(m, aseg, aoff, bseg, boff):
    """map qualification byte a^ (0..10) to the index b^ (a-levels 0..4 unchanged, b-levels 5..10 -> 5)"""
    q = m.at((aseg, aoff)).b[0]
    i = qidx(q)
    if i is not None: m.at((bseg, boff)).b[0] = i


def P9_00cb(m):
    """MA_P<n>.DAT (840 bytes) -> G_4560; per qualification index (0..4, 5 = all salaried levels, last
    one wins): channel costs G_95f1/9615/9639 (consultant / advertisement / labour office), G_965d = 100,
    G_9681, G_96a5 = 1, qualification cost G_96c9, downtime G_96ed"""
    G = m.G
    m.assign(F_MA, G.s[PATH] + b'PERSDAT\\MA_P' + StrL(G.w[PERIOD]) + b'.DAT')
    m.reset(F_MA, 840)
    if m.ioresult() != 0:
        return
    m.read_rec(F_MA, G, 0x4560)
    m.close(F_MA)
    for q in range(0, 11):
        i = qidx(q)
        # (bloc_14d is uninitialised only if q is outside 0..10, which cannot happen here)
        G.r[0x95f1 + i * 6] = G.r[0x467e + q * 6]
        G.r[0x9615 + i * 6] = G.r[0x46c0 + q * 6]
        G.r[0x9639 + i * 6] = G.r[0x4702 + q * 6]
        G.r[0x965d + i * 6] = C100
        G.r[0x9681 + i * 6] = G.r[0x4756 + q * 6]
        G.r[0x96a5 + i * 6] = C1
        G.r[0x96c9 + i * 6] = G.r[0x4560 + q * 6]
        G.r[0x96ed + i * 6] = G.r[0x45a2 + q * 6]


def _emp_file(m, alt, cur):
    G = m.G
    u = StrL(G.w[U_NR])
    if alt == cur:
        return G.s[PATH] + b'PERSDAT\\MU' + u + b'_P' + StrL(G.w[PERIOD]) + b'.DAT'
    return G.s[PATH] + b'PERSDAT\\TMP\\MU' + u + b'.T' + StrL(alt)


OVT_PREMIUM = {0: (135, 0, 0x7a00), 1: (136, 0, 0x0200), 2: (136, 0, 0x0200), 3: (136, 0, 0x0700), 4: (136, 0, 0x0c00)}


def P9_042a(m, aseg, aoff, oseg, ooff):
    """personnel costs of the alternative (a^ = alternative computed, o^ = alternative edited before):
    reads the employees of the alternative (live file if a = o, else TMP\\MU<u>.T<a>), computes each
    employee's cost of the period (stored back into the record, offset 0x4a), sums per qualification
    level and writes the personnel figures of the alternative record (wages, salaries, headcount,
    mean wage and LG per level, overtime premium/hours, severance and pension payments, qualification
    and recruiting costs)"""
    G = m.G
    alt = m.at((aseg, aoff)).w[0]; cur = m.at((oseg, ooff)).w[0]
    u = G.w[U_NR]
    A = ALT(m)
    nxt = G.w[PERIOD] + 1
    P9_00cb(m)
    e28 = C0
    A.r[0x4f5d] = C0
    # ---- pass 1: sum of field 0x3e (Real) over all employees -> A.4f5d
    m.assign(F_EMP, _emp_file(m, alt, cur))
    m.reset(F_EMP, 95)
    if m.ioresult() != 0:
        return
    n = sx16(m.filesize(F_EMP))
    for k in range(1, n + 1):
        m.seek(F_EMP, k - 1)
        m.read_rec(F_EMP, G, EMP)
        e28 = e28 + G.r[0x4a45]
    A.r[0x4f5d] = e28
    m.close(F_EMP)
    # ---- pass 2: overtime premium (fixed per level) and overtime hours of the last employee per level
    m.assign(F_EMP, _emp_file(m, alt, cur))
    m.reset(F_EMP, 95)
    if m.ioresult() != 0:
        return
    n = sx16(m.filesize(F_EMP))
    for k in range(1, n + 1):
        m.seek(F_EMP, k - 1)
        m.read_rec(F_EMP, G, EMP)
        q = G.b[0x4a1b]
        if q in OVT_PREMIUM:
            G.put_bytes(0x4a2b, struct.pack('<HHH', *OVT_PREMIUM[q]))
            i = q                                    # P9_0002 maps 0..4 to itself
            A.r[0x4ee5 + i * 6] = G.r[0x4a2b]
            A.r[0x4ec1 + i * 6] = R(G.w[0x4a31])
    m.close(F_EMP)
    # ---- pass 3: cost per employee, written back
    m.assign(F_EMP, _emp_file(m, alt, cur))
    m.reset(F_EMP, 95)
    if m.ioresult() != 0:
        return
    A.r[0x4f7b] = C0
    A.w[0x4f81] = m.filesize(F_EMP) & 0xffff     # headcount (records in the file)
    A.r[0x4f6f] = C0
    wsum = {q: C0 for q in range(11)}       # Rloc_dc2[q]   cost per level
    wage = {q: C0 for q in range(11)}       # Rloc_b48[u][q] sum of wages / salaries
    lg = {q: C0 for q in range(11)}         # Rloc_5de[u][q] sum of LG/100
    cnt = {q: 0 for q in range(11)}         # wloc_d12[u][q] headcount
    dc8 = C0; e2e = C0
    n = sx16(m.filesize(F_EMP))
    for k in range(1, n + 1):
        m.seek(F_EMP, k - 1)
        m.read_rec(F_EMP, G, EMP)
        q = G.b[0x4a1b]
        if q <= 4:
            if G.b[0x4a41] == 0:                     # no short-time work
                G.r[0x4a51] = G.w[0x4a29] * G.r[0x4a1c]
                if G.b[0x4a3f] == 0 and G.b[0x4a3d] == 0:   # not sick, not in qualification: overtime
                    ov = ((G.w[0x4a31] * G.r[0x4a1c]) * G.r[0x4a2b]) / 100
                    G.r[0x4a51] = ov + G.r[0x4a51]
                    ov = ((G.w[0x4a31] * G.r[0x4a1c]) * G.r[0x4a2b]) / 100
                    e2e = ov + e2e
            else:
                G.r[0x4a51] = sx16(G.w[0x4a29] + G.w[0x4a42] * -1) * G.r[0x4a1c]
            wsum[q] = wsum[q] + G.r[0x4a51]
            wage[q] = wage[q] + G.r[0x4a1c]
            lg[q] = lg[q] + G.r[0x4a23] / 100
            cnt[q] = cnt[q] + 1
            A.r[0x4f6f] = A.r[0x4f6f] + G.r[0x4a51]
            dc8 = dc8 + G.r[0x4a51]
        elif 5 <= q <= 10:
            G.r[0x4a51] = G.r[0x4a1c]
            wsum[q] = wsum[q] + G.r[0x4a51]
            wage[q] = wage[q] + G.r[0x4a1c]
            lg[q] = lg[q] + G.r[0x4a23] / 100
            dc8 = dc8 + G.r[0x4a51]
            cnt[q] = cnt[q] + 1
            A.r[0x4f7b] = A.r[0x4f7b] + G.r[0x4a51]
        m.seek(F_EMP, k - 1)
        m.write_rec(F_EMP, G, EMP)
    m.close(F_EMP)
    for q in range(0, 11):
        i = qidx(q)
        A.w[0x4e61 + i * 2] = cnt[q]
        if cnt[q] != 0:
            wage[q] = wage[q] / cnt[q]
            A.r[0x4e79 + i * 6] = wage[q]
            lg[q] = lg[q] / cnt[q]
            A.r[0x4e9d + i * 6] = lg[q]
            if lg[q] != C0:
                A.w[0x4e6d + i * 2] = Round((cnt[q] * 100) / lg[q]) & 0xffff
    A.r[0x4e97] = (((((wage[5] + wage[6]) + wage[7]) + wage[8]) + wage[9]) + wage[10]) / 6
    A.r[0x4ebb] = (((((lg[5] + lg[6]) + lg[7]) + lg[8]) + lg[9]) + lg[10]) / 6
    A.r[0x4f69] = dc8
    # ---- pass 4: qualification, severance and pension payments of people leaving next period
    e10 = C0; e16 = C0; e1c = C0
    m.assign(F_EMP, _emp_file(m, alt, cur))
    m.reset(F_EMP, 95)
    if m.ioresult() != 0:
        return
    k = 1
    n = sx16(m.filesize(F_EMP))
    while k <= n:
        m.seek(F_EMP, k - 1)
        m.read_rec(F_EMP, G, EMP)
        q = G.b[0x4a1b]
        if G.b[0x4a3d] != 0 and nxt == G.w[0x4a3b]:          # qualification measure
            G.r[0x4a51] = G.r[0x4560 + sxb(q) * 6] + G.r[0x4a51]
            e10 = G.r[0x4560 + sxb(q) * 6] + e10
            i = qidx(q)
            if i is not None: A.w[0x4f33 + i * 2] = A.w[0x4f33 + i * 2] + 1
            else: _bad_idx(m)
        if G.b[0x4a3e] != 0:
            i = qidx(q)
            if i is not None: A.w[0x4f27 + i * 2] = A.w[0x4f27 + i * 2] + 1
            else: _bad_idx(m)
        if G.b[0x4a3a] != 0 and nxt == G.w[0x4a3b]:          # resignation / dismissal: severance
            if not (G.r[0x4a33] > C0) and q <= 4:
                G.r[0x4a33] = R(Round((G.r[0x4a1c] * R(1.5)) * G.w[0x4a29]))
            if not (G.r[0x4a33] > C0) and 5 <= q <= 10:
                G.r[0x4a33] = R(Round(G.r[0x4a1c] * R(1.5)))
            if not (G.r[0x4a33] > C0):
                G.r[0x4a33] = C0
            G.r[0x4a51] = G.r[0x4a51] + G.r[0x4a33]
            e16 = e16 + G.r[0x4a33]
            i = qidx(q)
            if i is not None: A.w[0x4f3f + i * 2] = A.w[0x4f3f + i * 2] + 1
            else: _bad_idx(m)
        if G.b[0x4a44] != 0:                                   # inhouse training
            i = qidx(q)
            if i is not None: A.w[0x4f33 + i * 2] = A.w[0x4f33 + i * 2] + 1
            else: _bad_idx(m)
        if G.b[0x4a40] != 0 and nxt == G.w[0x4a3b]:          # retirement: pension payment
            if not (G.r[0x4a33] > C0) and q <= 4:
                G.r[0x4a33] = R(Round((G.r[0x4a1c] * R(3.0)) * G.w[0x4a29]))
            if not (G.r[0x4a33] > C0) and 5 <= q <= 10:
                G.r[0x4a33] = R(Round(G.r[0x4a1c] * R(3.0)))
            if not (G.r[0x4a33] > C0):
                G.r[0x4a33] = C0
            G.r[0x4a51] = G.r[0x4a51] + G.r[0x4a33]
            e1c = e1c + G.r[0x4a33]
            i = qidx(q)
            if i is not None: A.w[0x4f4b + i * 2] = A.w[0x4f4b + i * 2] + 1
            else: _bad_idx(m)
        k += 1
    m.close(F_EMP)
    A.r[0x4f5d] = A.r[0x4f5d] + e10
    A.r[0x4f63] = e16 + e1c
    A.r[0x4f75] = (A.r[0x4f63] + A.r[0x4f5d]) + A.r[0x4f69]
    A.r[0x4f57] = C0
    for i in range(0, 6):
        A.w[0x4e3d + i * 2] = 0
        A.w[0x4e49 + i * 2] = 0
        A.w[0x4e55 + i * 2] = 0
    # ---- recruiting requests (looked up as persdat\BEN_U<u>.T<alt>, which normally does not exist)
    m.assign(F_BEN, G.s[PATH] + b'PERSDAT\\BEN_U' + StrL(u) + b'.T' + StrL(alt))
    m.reset(F_BEN, 95)
    if m.ioresult() == 0:
        n = sx16(m.filesize(F_BEN))
        for k in range(1, n + 1):
            m.seek(F_BEN, k - 1)
            m.read_rec(F_BEN, G, 0x4bc5)
            ch = G.b[0x4c17]; q = G.b[0x4bd9]
            base = {0: (0x467e, 0x4e3d), 1: (0x46c0, 0x4e49), 2: (0x4702, 0x4e55)}.get(ch)
            if base is None: continue
            A.r[0x4f57] = A.r[0x4f57] + (G.r[base[0] + sxb(q) * 6] * G.w[0x4bc5])
            i = qidx(q)
            if i is not None: A.w[base[1] + i * 2] = A.w[base[1] + i * 2] + G.w[0x4bc5]
            else: _bad_idx(m)
        m.close(F_BEN)
    A.r[0x4f75] = A.r[0x4f75] + A.r[0x4f57]


def sxb(b): return b - 256 if b > 127 else b


def _bad_idx(m):
    raise NotImplementedError('qualification outside 0..10: P9_0002 leaves its output (a frame byte) unchanged')


# ======================================================================== segment 8: production
CENT = R(0.010000000000005116)     # Real48 0.01 as in the code


def P8_0035(m):
    """production minutes per machine type t (1..4) and wage level g (1..5 = a0..a4) of the alternative:
    A.4c89[t*30+g*6] = sum over employees at machine type t (not sick, not in qualification) of
    hours*60*LG/100 plus overtime minutes (or minus short-time minutes when on short-time work);
    reads the live personnel file MU<u>_P<n>.DAT (= the alternative after the switch)"""
    G = m.G
    A = ALT(m)
    for g0 in range(0, 5):
        for t0 in range(0, 4):
            A.r[0x4c89 + (t0 + 1) * 30 + (g0 + 1) * 6] = C0
    m.assign(F_EMP, G.s[PATH] + b'PERSDAT\\MU' + StrL(G.w[U_NR]) + b'_P' + StrL(G.w[PERIOD]) + b'.DAT')
    m.reset(F_EMP, 95)
    if m.ioresult() != 0:
        return
    n = sx16(m.filesize(F_EMP))
    if n >= 1:
        G.w[0x4ca7] = 1
        while True:
            k = G.w[0x4ca7]
            m.seek(F_EMP, k - 1)
            m.read_rec(F_EMP, G, EMP)
            q = G.b[0x4a1b]
            if q <= 4 and G.b[0x4a3d] == 0 and G.b[0x4a3f] == 0 and G.b[0x4a22] + 1 <= 4:
                a = 0x4c89 + (G.b[0x4a22] + 1) * 30 + (q + 1) * 6
                lg = G.r[0x4a23]
                if G.b[0x4a41] != 0:
                    A.r[a] = (A.r[a] + (sx16(G.w[0x4a29] * 60) * lg) / 100) - (sx16(G.w[0x4a42] * 60) * lg) / 100
                else:
                    A.r[a] = (A.r[a] + (sx16(G.w[0x4a29] * 60) * lg) / 100) + (sx16(G.w[0x4a31] * 60) * lg) / 100
            if k == n: break
            G.w[0x4ca7] = k + 1
    m.close(F_EMP)


def P8_0eba(m):
    """production of the alternative (simplified copy of LE1's P7_02c5, based on record 5 = state after the
    last period): operating materials (BS) and maintenance rate limit machine capacity, staff minutes per
    machine type and wage level limit it further; raw materials available = stock + delivery of the last
    period; products are made in the preference order, each limited by its plan, raw materials and
    machine hours. Stores realised quantities (A.4d95), BS consumption (A.4c79), utilisation (A.4d63),
    raw material consumption (A.4d7b), maintenance costs (A.4c8f). Writes kontroll\\mod_<u>.mod."""
    G = m.G
    A = ALT(m)
    P8_0035(m)
    f = T_MOD
    G.setstr(0x34fa, 255, StrL(G.w[U_NR]))
    G.setstr(0x34fa, 255, G.s[PATH] + b'kontroll\\mod_' + G.s[0x34fa])
    m.assign(f, (G.s[0x34fa] + b'.mod')[:255])
    m.rewrite_text(f)
    m.w_ln(f)
    m.w_str(f, b'          *** MODELLRECHNUNGSAUSGABE PRODUKTION ***')
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'UNTERNEHMEN : '); m.w_long(f, G.w[U_NR], 2)
    m.w_ln(f); m.w_ln(f); m.w_ln(f)
    # productive machines per type (record 5: machines not bought in the last period)
    prod = {}
    for t in range(1, 5):
        prod[t] = 0
        for b in range(1, G.b[0x8bd7 + t] + 1):
            if G.b[0x83b5 + t * 380 + b * 19] != G.b[0x83b6 + t * 380 + b * 19]:
                prod[t] = (prod[t] + 1) & 0xff
    need = {}; avail = {}; ratio = {}
    for q in range(1, 4):
        need[q] = 0
        for t in range(1, 5):
            need[q] = sx32(need[q] + sx16(prod[t] * G.b[0x94a6 + t * 18 + q]))
        avail[q] = sx32(G.l[0x8b88 + q * 12] + A.l[0x4bc9 + q * 12])
        if need[q] == 0:
            ratio[q] = C0
            A.l[0x4c79 + q * 4] = 0
        else:
            ratio[q] = R(avail[q]) / R(need[q])
            if not (ratio[q] <= 1):
                ratio[q] = C1
            A.l[0x4c79 + q * 4] = need[q] if avail[q] > need[q] else avail[q]
    bs = ratio[1]
    for q in (2, 3):
        if not (ratio[q] >= bs): bs = ratio[q]
    if R(A.b[0x4c2c]) / 100 >= bs:
        lim = bs
    else:
        lim = R(A.b[0x4c2c]) / 100
    kmg = {t: R(G.l[0x8bf0 + t * 4]) * lim for t in range(1, 5)}
    pq = {}
    for t in range(1, 5):
        for g in range(1, 6):
            d = G.w[0x95b1 + t * 10 + g * 2]
            pq[t, g] = A.r[0x4c89 + t * 30 + g * 6] / R(d if d != 0 else 1)
    pmg = {}
    for t in range(1, 5):
        pmg[t] = pq[t, 1]
        for g in range(2, 6):
            if not (pq[t, g] >= pmg[t]): pmg[t] = pq[t, g]
    mges = {}; mrest = {}
    for t in range(1, 5):
        mges[t] = Int(pmg[t]) if not (kmg[t] <= pmg[t]) else Int(kmg[t])
        mrest[t] = mges[t]
    rogr = {}; rorest = {}
    for b in range(1, 5):
        rogr[b] = G.r[0x8b12 + b * 26] + R(G.l[0x8b1e + b * 26])
        rorest[b] = rogr[b]
    order = {}
    for p in range(1, 4):
        c = A.b[0x4c28 + p]
        order[p] = 1 if c == 65 else (2 if c == 66 else 3)
    m.w_str(f, b'I. PRODUKTIONSMENGEN'); m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Geplante Produktionsmengen pro Produktart'); m.w_ln(f)
    m.w_str(f, b'Produkt A: '); m.w_long(f, A.l[0x4bfd], 6)
    m.w_str(f, b'      Produkt B: '); m.w_long(f, A.l[0x4c05], 6)
    m.w_str(f, b'      Produkt C: '); m.w_long(f, A.l[0x4c0d], 6)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, 'Produktionspräferenzordnung'.encode('cp437'))
    m.w_char(f, A.b[0x4c29]); m.w_str(f, b'  ')
    m.w_char(f, A.b[0x4c2a]); m.w_str(f, b'  ')
    m.w_char(f, A.b[0x4c2b])
    m.w_str(f, b'  ( '); m.w_long(f, order[1], 0)
    m.w_str(f, b'  '); m.w_long(f, order[2], 0)
    m.w_str(f, b'  '); m.w_long(f, order[3], 0)
    m.w_str(f, b' )'); m.w_ln(f)
    for p in range(1, 4):
        m.w_ln(f); m.w_ln(f)
        m.w_str(f, b'                           PRODUKT '); m.w_char(f, A.b[0x4c28 + p]); m.w_ln(f)
        m.w_str(f, '                          ──────────'.encode('cp437')); m.w_ln(f); m.w_ln(f)
        m.w_str(f, b'Produktionsrestriktionen durch die Rohstoffe'); m.w_ln(f)
        for b in range(1, 5):
            m.w_str(f, (b'RO_GR_' if b == 1 else b'    RO_GR_') + StrL(b) + b':')
            m.w_real(f, rorest[b], 8, 0)
        m.w_ln(f); m.w_ln(f)
        m.w_str(f, b'Produktionsrestriktionen durch die Maschinen'); m.w_ln(f)
        for t in range(1, 5):
            m.w_str(f, (b'M_GES_' if t == 1 else b'    M_GES_') + StrL(t) + b':')
            m.w_real(f, mrest[t], 8, 0)
        m.w_ln(f)
        c = order[p]
        zs = {}
        for b in range(1, 5):
            a = G.r[0x93d2 + c * 65 + b * 6]
            zs[b] = rorest[b] / a if a != C0 else R(A.l[0x4bf5 + c * 8])
        for t in range(1, 5):
            a = G.r[0x93ba + c * 65 + t * 6]
            zs[4 + t] = mrest[t] / a if a != C0 else R(A.l[0x4bf5 + c * 8])
        mn = zs[1]
        for i in range(2, 9):
            if not (zs[i] >= mn): mn = zs[i]
        lim15 = Trunc(mn + CENT)
        if lim15 < 0: lim15 = 0
        plan = A.l[0x4bf5 + c * 8]
        A.l[0x4d95 + c * 4] = plan if plan <= lim15 else lim15
        for b in range(1, 5):
            rorest[b] = rorest[b] - R(A.l[0x4d95 + c * 4]) * G.r[0x93d2 + c * 65 + b * 6]
        for t in range(1, 5):
            mrest[t] = mrest[t] - R(A.l[0x4d95 + c * 4]) * G.r[0x93ba + c * 65 + t * 6]
        m.w_ln(f)
        m.w_str(f, 'Variablen für Zwischenrechnungen'.encode('cp437')); m.w_ln(f)
        for i in range(1, 9):
            m.w_str(f, (b'ZS_' if i in (1, 5) else b'    ZS_') + StrL(i) + b':')
            m.w_real(f, zs[i], 10, 2)
            if i in (4, 8): m.w_ln(f)
        m.w_ln(f)
        m.w_str(f, b'Restriktion:'); m.w_long(f, A.l[0x4d95 + c * 4], 10)
        m.w_ln(f)
    pmv = {}
    for p in range(1, 4):
        for t in range(1, 5):
            pmv[p, t] = G.r[0x93ba + p * 65 + t * 6] * R(A.l[0x4d95 + p * 4])
    mav = {}
    for t in range(1, 5):
        mav[t] = C0
        for p in range(1, 4):
            mav[t] = mav[t] + pmv[p, t]
    for t in range(1, 5):
        if G.l[0x8bf0 + t * 4] != 0:
            A.r[0x4d63 + t * 6] = (mav[t] * 100) / R(G.l[0x8bf0 + t * 4])
        else:
            A.r[0x4d63 + t * 6] = C0
    A.r[0x4c8f] = C0
    ik = {}
    for t in range(1, 5):
        ik[t] = C0
        for b in range(1, G.b[0x8bd7 + t] + 1):
            ik[t] = ik[t] + (G.r[0x83a9 + t * 380 + b * 19] - G.r[0x83af + t * 380 + b * 19]) * CENT
        ik[t] = ik[t] * (R(A.b[0x4c2c]) / 100)
        A.r[0x4c8f] = A.r[0x4c8f] + ik[t]
    vrp = {}
    for p in range(1, 4):
        for b in range(1, 5):
            vrp[b, p] = R(A.l[0x4d95 + p * 4]) * G.r[0x93d2 + p * 65 + b * 6]
    for b in range(1, 5):
        A.r[0x4d7b + b * 6] = C0
        for p in range(1, 4):
            A.r[0x4d7b + b * 6] = A.r[0x4d7b + b * 6] + vrp[b, p]
    # ---- control output
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'II. MASCHINEN'); m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Maschinenbestand'); m.w_ln(f)
    for t in range(1, 5):
        m.w_str(f, (b'MBT_' if t == 1 else b'      MBT_') + StrL(t) + b':'); m.w_long(f, G.b[0x8bd7 + t], 3)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, 'Gesamtkapazität pro Maschinentyp'.encode('cp437')); m.w_ln(f)
    for t in range(1, 5):
        m.w_str(f, (b'GKMT_' if t == 1 else b'     GKMT_') + StrL(t) + b':'); m.w_long(f, G.l[0x8bf0 + t * 4], 8)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Betriebsstoffsatz/Inst.-satz --> Begrenzung'); m.w_ln(f)
    m.w_str(f, b'BS_SATZ:'); m.w_real(f, bs, 6, 3)
    m.w_str(f, b'    INST_SATZ:'); m.w_long(f, A.b[0x4c2c], 6)
    m.w_str(f, b'      BEGRENZUNG:'); m.w_real(f, lim, 6, 2)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, 'Nach der Begrenzung noch realisierbare Kapazitäten'.encode('cp437')); m.w_ln(f)
    for t in range(1, 5):
        m.w_str(f, (b'KMG_' if t == 1 else b'     KMG_') + StrL(t) + b': '); m.w_real(f, kmg[t], 8, 0)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, '-------> Realisierbare Maschinenkapazitäten (incl. Personal)'.encode('cp437')); m.w_ln(f)
    for t in range(1, 5):
        m.w_str(f, (b'M_GES_' if t == 1 else b'     M_GES_') + StrL(t) + b':'); m.w_real(f, mges[t], 7, 0)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Gesamtmaschinenverbrauch pro Maschinentyp'); m.w_ln(f)
    for t in range(1, 5):
        m.w_str(f, (b'Ma_V_' if t == 1 else b'     Ma_V_') + StrL(t) + b':'); m.w_real(f, mav[t], 8, 0)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Auslastungsgrad pro Maschinentyp'); m.w_ln(f)
    for t in range(1, 5):
        m.w_str(f, (b'AUSL_' if t == 1 else b'     AUSL_') + StrL(t) + b':'); m.w_real(f, A.r[0x4d63 + t * 6], 8, 2)
    m.w_ln(f); m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'III. PERSONALEINSATZ'); m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Personaleinsatz pro Maschinentyp und Qualifikationsstufe'); m.w_ln(f)
    for g in range(1, 6):
        for t in range(1, 5):
            m.w_str(f, (b'MP_' if t == 1 else b'   MP_') + StrL(t) + b'_'); m.w_long(f, g, 1); m.w_char(f, 58)
            m.w_real(f, A.r[0x4c89 + t * 30 + g * 6], 10, 0)
        m.w_ln(f)
    m.w_ln(f)
    m.w_str(f, b'Begrenzung pro Maschinentyp und Qualifikationsstufe'); m.w_ln(f)
    for g in range(1, 6):
        for t in range(1, 5):
            m.w_str(f, (b'PQ_' if t == 1 else b'   PQ_') + StrL(t) + b'_'); m.w_long(f, g, 1); m.w_char(f, 58)
            m.w_real(f, pq[t, g], 10, 2)
        m.w_ln(f)
    m.w_ln(f)
    m.w_str(f, 'Kapazitätsbegrenzung durch --> Personaleinsatz'.encode('cp437')); m.w_ln(f)
    for t in range(1, 5):
        m.w_str(f, (b'PMG_' if t == 1 else b'   PMG_') + StrL(t) + b': '); m.w_real(f, pmg[t], 10, 2)
    m.w_ln(f); m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'IV. BETRIEBSSTOFFE'); m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Betriebsstoffbestand'); m.w_ln(f)
    for q in range(1, 4):
        m.w_str(f, (b'BB_' if q == 1 else b'         BB_') + StrL(q) + b':'); m.w_long(f, G.l[0x8b88 + q * 12], 10)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Betriebsstoffbestellmenge'); m.w_ln(f)
    for q in range(1, 4):
        m.w_str(f, (b'BS_BM_' if q == 1 else b'         BS_BM_') + StrL(q) + b':'); m.w_long(f, A.l[0x4bc9 + q * 12], 7)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, 'Verfügbare Betriebsstoffe'.encode('cp437')); m.w_ln(f)
    for q in range(1, 4):
        m.w_str(f, (b'BS_V_' if q == 1 else b'         BS_V_') + StrL(q) + b':'); m.w_long(f, avail[q], 8)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Betriebsstoffbedarf'); m.w_ln(f)
    for q in range(1, 4):
        m.w_str(f, (b'BS_BED_' if q == 1 else b'         BS_BED_') + StrL(q) + b':'); m.w_long(f, need[q], 6)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Betriebsstoffverbrauch'); m.w_ln(f)
    for q in range(1, 4):
        m.w_str(f, (b'BS_VERB_' if q == 1 else b'         BS_VERB_') + StrL(q) + b':'); m.w_long(f, A.l[0x4c79 + q * 4], 5)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Betriebsstoffbegrenzung'); m.w_ln(f)
    for q in range(1, 4):
        m.w_str(f, (b'BS_BEGR_' if q == 1 else b'      BS_BEGR_') + StrL(q) + b':'); m.w_real(f, ratio[q], 6, 3)
    m.w_ln(f); m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'V. ROHSTOFFE'); m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Rohstoffbestand'); m.w_ln(f)
    for b in range(1, 5):
        m.w_str(f, (b'RO_BE_' if b == 1 else b'    RO_BE_') + StrL(b) + b':'); m.w_real(f, G.r[0x8b12 + b * 26], 8, 0)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Rohstoffliefermengen'); m.w_ln(f)
    for b in range(1, 5):
        m.w_str(f, (b'RO_LM_' if b == 1 else b'    RO_LM_') + StrL(b) + b':'); m.w_long(f, G.l[0x8b1e + b * 26], 8)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Produktionsrestriktionen durch die Rohstoffe'); m.w_ln(f)
    for b in range(1, 5):
        m.w_str(f, (b'RO_GR_' if b == 1 else b'    RO_GR_') + StrL(b) + b':'); m.w_real(f, rogr[b], 8, 0)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Rohstoffverbrauch'); m.w_ln(f)
    for b in range(1, 5):
        m.w_str(f, (b'RO_VB_' if b == 1 else b'    RO_VB_') + StrL(b) + b':'); m.w_real(f, A.r[0x4d7b + b * 6], 8, 0)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Rohstoffverbrauch pro Produktart und Rohstofftyp'); m.w_ln(f)
    for p in range(1, 4):
        for b in range(1, 5):
            m.w_str(f, (b'VRP_' if b == 1 else b'    VRP_') + StrL(b) + b'_'); m.w_long(f, p, 1); m.w_char(f, 58)
            m.w_real(f, vrp[b, p], 8, 0)
        m.w_ln(f)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'VI. KOSTEN'); m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Inst.kosten pro_mo Maschinentyp'); m.w_ln(f)
    for t in range(1, 5):
        m.w_str(f, (b'IKMT_' if t == 1 else b'    IKMT_') + StrL(t) + b':'); m.w_real(f, ik[t], 9, 2)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Kap.-Verbrauch pro Produkt und Maschinentyp'); m.w_ln(f)
    for p in range(1, 4):
        for t in range(1, 5):
            m.w_str(f, b'PMV_' if t == 1 else b'    PMV_'); m.w_long(f, p, 1); m.w_str(f, b'_' + StrL(t) + b':')
            m.w_real(f, pmv[p, t], 8, 0)
        m.w_ln(f)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Instandhaltungskosten:'); m.w_real(f, A.r[0x4c8f], 15, 2)
    m.w_ln(f)
    m.close(f)


# ======================================================================== segment 11: greenname
F_GREEN = 0x3aa6       # typed file (0x2a84) greennam.<u>


def P11_3d45(m, per, u, fseg, foff):
    """open greennam.<u> (market statistics copy of viewer u) and read record per+1 into the buffer
    G_3b26^ (file stays open); f^ := 1 if the file cannot be opened (message), else 0"""
    G = m.G
    m.at((fseg, foff)).b[0] = 0
    per = sx16(per + 1)
    m.assign(F_GREEN, G.s[PATH] + b'greennam.' + StrL(u)[:3])
    m.reset(F_GREEN, 0x2a84)
    if m.ioresult() != 0:
        m.at((fseg, foff)).b[0] = 1
        m.close(F_GREEN)            # (P9_3edc: message box first)
        m.ioresult()
        return
    m.seek(F_GREEN, per)
    m.read_rec(F_GREEN, m.at(G.p[0x3b26]), 0)


def P11_3e22(m):
    m.close(F_GREEN)


# ======================================================================== segment 7: raw material market
def P7_1d44(m):
    """raw material markets 1..4 for the own company, against last period's market statistics"""
    G = m.G
    L = m.frame(4)
    try:
        while True:
            L.b[-4] = 0
            P11_3d45(m, G.w[PERIOD] - 1, G.w[U_NR], m.ds_seg, L.bp - 4)
            if L.b[-4] == 0: break
            raise RuntimeError('greennam.<u> missing: the original retries forever')
        for k in range(1, 5):
            P7_011b(m, k)
        P11_3e22(m)
    finally:
        m.leave(L)


C3 = K(130, 0, 0x4000)      # 3.0
C5 = K(131, 0, 0x2000)      # 5.0
C10 = K(132, 0, 0x2000)     # 10.0
CBIG = K(145, 0, 0x4350)    # 99999.0 (start value of the ranking)


def P7_011b(m, k):
    """raw material k for the own company: expected delivery A.4d55[k] when the market is short.
    Other companies' order quantities and prices are last period's (greenname record), scaled by the
    demand factor A.4db7[k] (quantities) and the price factor A.4d9f[k] (prices, minus a penalty of
    |factor-100|/2000 each); the own company uses its decisions of the alternative. If the market volume
    (environment) covers the total demand, the order is delivered in full; otherwise, with market research
    (A.4e17 <> 0) the supply is allotted by a price ranking (higher price first, proportional within a
    rank), without market research by order * volume/demand * own price/expected average price
    (capped at the order). Appends a control section to kontroll\\mod_<u>.mod."""
    G = m.G
    A = ALT(m)
    u = G.w[U_NR]
    gp = G.p[0x3b26]
    GR = m.at(gp)
    n = G.b[NCOMP]
    f = T_MOD
    R84 = C0
    rank = {}
    for c in range(1, n + 1):
        G.b[0x3c2e] = c
        rank[c] = 0
    qf = A.r[0x4db7 + k * 6]; pf = A.r[0x4d9f + k * 6]
    order = {}
    for c in range(1, n + 1):
        G.b[0x3c2e] = c
        order[c] = Round(R(GR.l[c * 56 + k * 14 + 0x1a18]) * (A.r[0x4db7 + k * 6] / 100))
    price = {}
    for c in range(1, n + 1):
        G.b[0x3c2e] = c
        price[c] = (GR.r[c * 56 + k * 14 + 0x1a0e] * (A.r[0x4d9f + k * 6] / 100)) * \
            ((C1 - abs(A.r[0x4db7 + k * 6] - 100) / 2000) - abs(A.r[0x4d9f + k * 6] - 100) / 2000)
    for c in range(1, n + 1):
        G.b[0x3c2e] = c
        if not (price[c] >= 0): price[c] = C0
    order[u] = A.l[0x4b53 + k * 26]
    price[u] = A.r[0x4b67 + k * 26]
    for c in range(1, n + 1):
        G.b[0x3c2e] = c
        R84 = R(order[c]) + R84
    L6 = Round(R84)
    vol = G.r[0x94e1 + k * 32]
    deliv = {}
    rpr = {}
    R78 = R7e = R8a = R90 = R96 = None
    if vol >= R(L6):
        deliv[u] = order[u]
    else:
        R3e = vol
        old = G.r[0x8b22 + k * 26]; own = A.r[0x4b67 + k * 26]
        if old < own: R44, R4a = own, old
        else: R44, R4a = old, own
        R20 = R44 / R4a if R4a != C0 else C1
        La = Round(R20 * 100)
        R78 = R(La) / 100 - 1
        if not (R78 <= 3): R78 = C3
        oldq = G.l[0x8b0e + k * 26]; ownq = A.l[0x4b53 + k * 26]
        if oldq >= ownq: R44, R4a = R(oldq), R(ownq)
        else: R44, R4a = R(ownq), R(oldq)
        if R4a == C0:
            R7e = C5
        else:
            R20 = R44 / R4a if R4a != C0 else C1
            La = Round(R20 * 100)
            R7e = R(La) / 100 - 1
        if not (R7e <= 5): R7e = C5
        price[u] = price[u] * ((C1 - R78 / 20) - R7e / 20)
        if not (price[u] >= 0): price[u] = C0
        if A.b[0x4e17] != 0:
            for c in range(1, n + 1):
                G.b[0x3c2e] = c
                rpr[c] = Round(price[c])
            w10 = 0
            R32 = CBIG
            w12 = None
            for e in range(1, n + 1):
                R2c = C0
                for c in range(1, n + 1):
                    G.b[0x3c2e] = c
                    if rank[c] == 0 and not (R(rpr[c]) < R2c):
                        R2c = R(rpr[c]); w12 = c
                if not (R2c >= R32): w10 += 1
                rank[w12] = w10
                R32 = R2c
            for c in range(1, n + 1):
                G.b[0x3c2e] = c
                deliv[c] = 0
            for e in range(1, n + 1):
                R26 = C0
                if R3e > 0:
                    for c in range(1, n + 1):
                        if rank[c] == e: R26 = R(order[c]) + R26
                    if R26 > R3e:
                        R38 = R3e / R26
                        for c in range(1, n + 1):
                            if rank[c] == e:
                                deliv[c] = Round(R(order[c]) * R38)
                                R3e = R3e - R(deliv[c])
                    else:
                        for c in range(1, n + 1):
                            if rank[c] == e:
                                deliv[c] = order[c]
                                R3e = R3e - R(deliv[c])
        else:
            R96 = G.r[0x98d0 + k * 32] * (A.r[0x4d9f + k * 6] / 100)
            R8a = (vol / R(L6)) if L6 != 0 else C3
            R90 = price[u] / R96 if R96 != C0 else C10
            deliv[u] = Round((R(order[u]) * R8a) * R90)
            if deliv[u] > order[u]: deliv[u] = order[u]
    A.l[0x4d55 + k * 4] = deliv[u]
    m.assign(f, (G.s[0x34fa] + b'.mod')[:255])
    m.append_text(f)
    if m.ioresult() != 0:
        return
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'KONTROLLAUSGABE ROHSTOFFMARKT '); m.w_long(f, k, 1)
    m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Marktvolumen: '); m.w_real(f, vol, 10, 0)
    m.w_str(f, b'    Gesamtbestellsumme: '); m.w_long(f, L6, 10)
    m.w_ln(f)
    m.w_str(f, b'Preisfaktor: '); m.w_real(f, A.r[0x4d9f + k * 6], 4, 0); m.w_str(f, b' %')
    m.w_str(f, b'   Mengenfaktor: '); m.w_real(f, A.r[0x4db7 + k * 6], 4, 0); m.w_str(f, b' %')
    m.w_ln(f); m.w_ln(f)
    if vol >= R(L6):
        m.w_str(f, b'BM: '); m.w_long(f, order[u], 6)
        m.w_str(f, b'   LM: '); m.w_long(f, deliv[u], 6)
        m.w_str(f, b'   lmu: '); m.w_long(f, A.l[0x4d55 + k * 4], 6)
        m.w_str(f, b'   PA: '); m.w_real(f, A.r[0x4b67 + k * 26], 6, 2)
        m.w_ln(f); m.w_ln(f)
    if vol < R(L6) and A.b[0x4e17] == 1:
        m.w_str(f, b'U_Nr:'); m.w_long(f, u, 2)
        m.w_str(f, b'   PA:'); m.w_real(f, A.r[0x4b67 + k * 26], 6, 2)
        m.w_str(f, b'   BM: '); m.w_long(f, order[u], 6)
        m.w_str(f, b'   LM: '); m.w_long(f, A.l[0x4d55 + k * 4], 6)
        m.w_ln(f); m.w_ln(f)
        for c in range(1, n + 1):
            dif = sx32(order[c] - deliv[c])
            m.w_char(f, 85); m.w_long(f, c, 2)
            m.w_str(f, b'   PA: '); m.w_real(f, price[c], 6, 2)
            m.w_str(f, b'    R_pr:  '); m.w_long(f, rpr[c], 3)
            m.w_str(f, b'   BM: '); m.w_long(f, order[c], 6)
            m.w_str(f, b'   RF: '); m.w_long(f, rank[c], 2)
            m.w_str(f, b'   LM: '); m.w_long(f, deliv[c], 6)
            m.w_str(f, b'   Dif: '); m.w_long(f, dif, 6)
            m.w_ln(f)
        m.w_ln(f)
        m.w_str(f, b'PRS: '); m.w_real(f, R78, 5, 2)
        m.w_str(f, b'   BMS: '); m.w_real(f, R7e, 5, 2)
        m.w_ln(f); m.w_ln(f)
    if vol < R(L6) and A.b[0x4e17] == 0:
        m.w_str(f, b'U: '); m.w_long(f, u, 2)
        m.w_str(f, b'   PA: '); m.w_real(f, A.r[0x4b67 + k * 26], 7, 2)
        m.w_str(f, b'   BM: '); m.w_long(f, order[u], 10)
        m.w_str(f, b'   LM: '); m.w_long(f, A.l[0x4d55 + k * 4], 10)
        m.w_ln(f); m.w_ln(f)
        m.w_str(f, b'MV: '); m.w_real(f, vol, 10, 0)
        m.w_str(f, b'    BM: '); m.w_long(f, L6, 10)
        m.w_str(f, b'    ---> F1: '); m.w_real(f, R8a, 7, 2)
        m.w_ln(f); m.w_ln(f)
        m.w_str(f, b'PA: '); m.w_real(f, price[u], 10, 2)
        m.w_str(f, b'   DP: '); m.w_real(f, R96, 10, 2)
        m.w_str(f, b'    ---> F2: '); m.w_real(f, R90, 7, 2)
        m.w_ln(f)
    m.close(f)


def P8_4c14(m):
    """machine park of the alternative (from record 5 = machine list after the last period): straight-line
    depreciation (price / total life; nothing for new machines; the full book value for machines whose
    remaining life is 0), scrapping as decided in the alternative (scrap costs from the environment,
    book value of the scrapped machines), capacity of the remaining machines (A.4d45[t]), machines at the
    end of the period capped at 20 per type (the excess is cut from the purchase), investment
    = purchased * machine price. Stores A.51e4 depreciation, A.4c71 scrap costs, A.4c89 book value of
    scrapped machines, A.4c77 investment, A.4e11 machine assets (remaining book value + investment).
    Appends the section 'MODELLRECHNUNG MASCHINELLE ANLAGEN' to kontroll\\mod_<u>.mod."""
    G = m.G
    A = ALT(m)
    depr = C0; scrapc = C0; scrapbv = C0; restbv = C0; invest = C0
    nscr = {}; nbuy = {}
    for t in range(1, 5):
        A.l[0x4d45 + t * 4] = 0
        nscr[t] = 0
        for b in range(1, G.b[0x8bd7 + t] + 1):
            o = t * 380 + b * 19
            if G.b[0x83b6 + o] <= 0:
                depr = G.r[0x83af + o] + depr
                bv = C0
            else:
                if G.b[0x83b5 + o] == G.b[0x83b6 + o]:
                    d = C0
                elif G.b[0x83b5 + o] != 0:
                    d = G.r[0x83a9 + o] / R(G.b[0x83b5 + o])
                else:
                    d = C0
                depr = depr + d
                bv = G.r[0x83af + o] - d
            if A.b[0x4400 + o] == 1:
                nscr[t] = (nscr[t] + 1) & 0xff
                scrapc = R(G.l[0x94b0 + t * 18]) + scrapc
                scrapbv = bv + scrapbv
            else:
                restbv = bv + restbv
                A.l[0x4d45 + t * 4] = sx32(A.l[0x4d45 + t * 4] + G.l[0x83b7 + o])
        A.b[0x4c20 + t] = (G.b[0x8bd7 + t] + A.b[0x4c24 + t] - nscr[t]) & 0xff
        if A.b[0x4c20 + t] > 20:
            w9 = A.b[0x4c20 + t] - 0x14
            A.b[0x4c20 + t] = 20
            nbuy[t] = (A.b[0x4c24 + t] - w9) & 0xff
        else:
            nbuy[t] = A.b[0x4c24 + t]
        invest = R(nbuy[t]) * G.r[0x94aa + t * 18] + invest
    A.r[0x4c77] = invest
    A.r[0x51e4] = depr
    A.r[0x4c71] = scrapc
    A.r[0x4c89] = scrapbv
    A.r[0x4e11] = restbv + invest
    f = T_MOD
    m.assign(f, (G.s[0x34fa] + b'.mod')[:255])
    m.append_text(f)
    if m.ioresult() != 0:
        return
    m.w_str(f, b'        MODELLRECHNUNG MASCHINELLE ANLAGEN ')
    m.w_ln(f); m.w_ln(f); m.w_ln(f)
    m.w_str(f, b'Maschinenbezogene Daten'); m.w_ln(f); m.w_ln(f)
    for t in range(1, 5):
        for lab, v in ((b'AB_', G.b[0x8bd7 + t]), (b'   VER_', nscr[t]), (b'   BM_', A.b[0x4c24 + t]),
                       (b'   LM_', nbuy[t]), (b'   EB_', A.b[0x4c20 + t])):
            m.w_str(f, lab); m.w_long(f, t, 1); m.w_str(f, b': '); m.w_long(f, v, 2)
        m.w_str(f, b'   GKM_'); m.w_long(f, t, 1); m.w_str(f, b': '); m.w_long(f, A.l[0x4d45 + t * 4], 6)
        m.w_ln(f)
    m.w_ln(f)
    for lab, v in (('gesamte Abschreibungskosten      : ', depr), ('gesamte Verschrottungskosten     : ', scrapc),
                   ('gesamte Verschrottungserlöse     : ', scrapbv), ('Restbuchwerte aller Maschinen    : ', restbv)):
        m.w_str(f, lab.encode('cp437')); m.w_real(f, v, 11, 2); m.w_ln(f); m.w_ln(f)
    m.w_str(f, 'Anschaffungskosten für Maschinen : '.encode('cp437')); m.w_real(f, invest, 11, 2)
    m.w_ln(f)
    m.close(f)


# ======================================================================== segment 4: copy results
def P4_4dc7(m, alt, link=0):
    """copy the computed results of alternative `alt` into the decision/result fields read by the finance
    part: realised production A.4d95 -> A.4c61, raw material consumption A.4d7b -> A.4b5d, expected raw
    material delivery A.4d55 -> A.4b63, BS consumption A.4c79 -> A.4bd1"""
    A = m.G.sub(alt * 3263)
    for p in range(1, 4):
        A.l[0x4c61 + p * 4] = A.l[0x4d95 + p * 4]
    for k in range(1, 5):
        A.r[0x4b5d + k * 26] = A.r[0x4d7b + k * 6]
        A.l[0x4b63 + k * 26] = A.l[0x4d55 + k * 4]
    for q in range(1, 4):
        A.l[0x4bd1 + q * 12] = A.l[0x4c79 + q * 4]


# ======================================================================== segment 6: sales
def _kon(m):
    """append to kontroll\\mod<u>.kon (text variable G_32f7)"""
    G = m.G
    m.assign(T_KON, (G.s[PATH] + b'kontroll\\mod' + G.s[0x33f7] + b'.kon')[:255])
    m.append_text(T_KON)
    return T_KON


def _pl(m, p, v):
    m.G.l[p] = sx32(v)


def P6_00cf(m):
    """control output: the sales inputs per product (price, advertising, sales budget, production,
    merchandise, sales wish, effects and budgets of the last period, last sales, stock) and the image"""
    G = m.G
    A = ALT(m)
    f = _kon(m)
    G.w[0x32f4] = 1
    while True:
        p = G.w[0x32f4]
        m.w_str(f, b'Preisob '); m.w_long(f, G.w[0x9721 + p * 2], 0); m.w_ln(f)
        m.w_str(f, b'Produkt '); m.w_long(f, p, 0); m.w_ln(f); m.w_ln(f)
        for lab, v in ((b'Preis     ', A.r[0x4f7d + p * 6]), (b'Werb      ', A.r[0x4fad + p * 6]), (b'Vert      ', A.r[0x4fec + p * 6])):
            m.w_str(f, lab); m.w_real(f, v, 17, -1); m.w_ln(f)
        for lab, v in ((b'Rea       ', A.l[0x4d95 + p * 4]), (b'HW        ', A.l[0x4c0d + p * 4]), (b'AbsWunsch ', A.l[0x4f91 + p * 4])):
            m.w_str(f, lab); m.w_long(f, v, 0); m.w_ln(f)
        for lab, a in ((b'WWirk   ', 0x8f7a), (b'Altwerb ', 0x8f68), (b'VWirk   ', 0x8fb9), (b'Altvert ', 0x8fa7),
                       (b'FuEWirk ', 0x8ff5), (b'AltFo   ', 0x8fe3)):
            m.w_str(f, lab); m.w_real(f, G.r[a + p * 6], 17, -1); m.w_ln(f)
        m.w_str(f, b'AltUms  '); m.w_long(f, G.l[0x8be4 + p * 4], 0); m.w_ln(f)
        m.w_str(f, b'Best    '); m.w_long(f, G.l[0x8bac + p * 8], 0); m.w_ln(f)
        if p == 3: break
        G.w[0x32f4] = p + 1
    m.w_str(f, b'Image '); m.w_long(f, G.w[0x8fab], 0); m.w_ln(f)
    m.close(f)


def P6_05ec(m):
    """clear the sales components (G_31fc base demand, G_3208 advertising, G_3214 sales force, G_3220 R&D,
    G_322c image, G_3238/G_3244 curve break points) and the planned sales A.4c29[p]"""
    G = m.G
    A = ALT(m)
    for p in range(1, 4):
        G.w[0x32f4] = p
        for a in (0x31fc, 0x3208, 0x3214, 0x3220, 0x322c, 0x3238, 0x3244):
            G.l[a + p * 4] = 0
        A.l[0x4c29 + p * 4] = 0


# demand curve per market size (env byte G_93f5: 'k'lein 107, 'm'ittel 109, 'g'ross 103) and product:
# (a1, s1, b, s2, c, s3): segment 1 = n*a1 + price * n*(-a1)/(prohib*0.5), segment 2 = n*b + price * n*(-s2)/(prohib*2.5),
# segment 3 = n*c + price * n*(-a1)/(prohib*0.5)   (n = number of companies, prohib = G_9721[p])
CURVES = {
    (1, 107): (70000, 50000, 47000, 140000), (1, 109): (140000, 100000, 100000, 280000), (1, 103): (210000, 150000, 160000, 420000),
    (2, 107): (30000, 20000, 18000, 60000), (2, 109): (60000, 40000, 40000, 120000), (2, 103): (90000, 60000, 65000, 180000),
    (3, 107): (13000, 9000, 6500, 26000), (3, 109): (26000, 18000, 14000, 52000), (3, 103): (39000, 27000, 32000, 78000),
}
C05 = R(0.5); C25 = R(2.5)


def P6_07c4(m):
    """base demand of the own company per product (G_31fc[p]): the market demand curve (three linear
    segments, scaled with the number of companies and the market size) at the own price, divided by the
    number of companies, weighted with (market price of the last period, file 'absatz') / own price and
    multiplied by the market growth factor A.4f9b[p] / 100. Writes the steps to the .kon file."""
    G = m.G
    A = ALT(m)
    n = G.b[NCOMP]
    st = None          # the curve locals keep their value from the previous product (uninitialised for p=1)
    for p in range(1, 4):
        G.w[0x32f4] = p
        key = (p, G.b[0x93f5])
        if key in CURVES:
            a1, a2, b, c = CURVES[key]
            pr = G.w[0x9721 + p * 2]
            st = dict(R8=R(sx32(n * -a1)) / (pr * C05), L1c=sx32(n * a1),
                      R14=R(sx32(n * -a2)) / (pr * C25), L18=sx32(n * b),
                      Re=R(sx32(n * -a1)) / (pr * C05), L20=sx32(n * c))
        if st is None:
            raise NotImplementedError('market size byte G_93f5 not k/m/g: the original reads uninitialised locals')
        R8, L1c, R14, L18, Re, L20 = st['R8'], st['L1c'], st['R14'], st['L18'], st['Re'], st['L20']
        d = R14 - R8
        _pl(m, 0x3238 + p * 4, Round((R(L1c) * R14 - R(L18) * R8) / (d if d != C0 else C1)))
        d = Re - R14
        _pl(m, 0x3244 + p * 4, Round((R(L18) * Re - R(L20) * R14) / (d if d != C0 else C1)))
        f = _kon(m)
        m.w_str(f, b'Gr1 '); m.w_long(f, G.l[0x3238 + p * 4], 0); m.w_ln(f)
        m.w_str(f, b'Gr2 '); m.w_long(f, G.l[0x3244 + p * 4], 0); m.w_ln(f)
        m.close(f)
        G.l[0x31fc + p * 4] = 0
        price = A.r[0x4f7d + p * 6]
        x1 = R(sx32(G.l[0x3238 + p * 4] - L1c)) / R8
        x2 = R(sx32(G.l[0x3244 + p * 4] - L20)) / Re
        if price <= x1:
            _pl(m, 0x31fc + p * 4, Round(R(L1c) + price * R8))
        if price <= x2 and price > x1:
            _pl(m, 0x31fc + p * 4, Round(R(L18) + price * R14))
        if price > x2:
            _pl(m, 0x31fc + p * 4, Round(R(L20) + price * Re))
        f = _kon(m)
        m.w_str(f, b'Produkt '); m.w_long(f, p, 0); m.w_ln(f)
        m.w_str(f, b'Mengum vor < 0 : '); m.w_long(f, G.l[0x31fc + p * 4], 0); m.w_ln(f)
        m.w_str(f, b'Preis          : '); m.w_real(f, price, 17, -1); m.w_ln(f)
        if G.l[0x31fc + p * 4] < 0:
            G.l[0x31fc + p * 4] = 0
        m.w_str(f, b'Mengum vor Teilen : '); m.w_long(f, G.l[0x31fc + p * 4], 0); m.w_ln(f)
        m.close(f)
        if n != 0:
            _pl(m, 0x31fc + p * 4, Round(R(G.l[0x31fc + p * 4]) / R(n)))
        m.assign(0x3272, G.s[PATH] + b'absatz')
        m.reset(0x3272, 30)
        m.read_rec(0x3272, G, 0x3254)
        m.close(0x3272)
        if A.r[0x4f7d + p * 6] != C0:
            _pl(m, 0x31fc + p * 4, Round((R(G.l[0x31fc + p * 4]) * G.r[0x324e + p * 6]) / A.r[0x4f7d + p * 6]))
        f = _kon(m)
        m.w_str(f, b'Mengum nach MaPreisGew : '); m.w_long(f, G.l[0x31fc + p * 4], 0); m.w_ln(f)
        m.close(f)
        _pl(m, 0x31fc + p * 4, Round((R(G.l[0x31fc + p * 4]) / 100) * A.r[0x4f9b + p * 6]))
        f = _kon(m)
        m.w_str(f, b'Mengum nach Wachstumsfaktor : '); m.w_long(f, G.l[0x31fc + p * 4], 0); m.w_ln(f)
        m.close(f)


def _bonus(m, lab_eff, lab_bud, lab_old, eff, bud, old, dst):
    """P6_1dfa / P6_2512: extra sales from advertising resp. sales force:
    eff*bud/old*bud/price (old budget <> 0), eff*bud/price (no old budget; bud/price if that rounds to 0)"""
    G = m.G
    A = ALT(m)
    for p in range(1, 4):
        G.w[0x32f4] = p
        f = _kon(m)
        m.w_str(f, b'ProdNr : '); m.w_long(f, p, 0); m.w_ln(f); m.w_ln(f)
        m.w_str(f, lab_eff); m.w_real(f, G.r[eff + p * 6], 17, -1); m.w_ln(f)
        m.w_str(f, lab_bud); m.w_real(f, A.r[bud + p * 6], 17, -1); m.w_ln(f)
        m.w_str(f, lab_old); m.w_real(f, G.r[old + p * 6], 17, -1); m.w_ln(f)
        m.w_str(f, b'Preis      : '); m.w_real(f, A.r[0x4f7d + p * 6], 17, -1); m.w_ln(f)
        m.close(f)
        price = A.r[0x4f7d + p * 6]
        if G.r[old + p * 6] != C0 and price != C0:
            _pl(m, dst + p * 4, Round((((G.r[eff + p * 6] * A.r[bud + p * 6]) / G.r[old + p * 6]) * A.r[bud + p * 6]) / price))
        if price == C0:
            G.l[dst + p * 4] = 0
        if G.r[old + p * 6] == C0 and price != C0:
            _pl(m, dst + p * 4, Round((G.r[eff + p * 6] * A.r[bud + p * 6]) / price))
            if G.l[dst + p * 4] == 0:
                _pl(m, dst + p * 4, Round(A.r[bud + p * 6] / price))


def P6_1dfa(m):
    """advertising bonus G_3208[p] (effect rec5.8f7a, budget A.4fad, last budget rec5.8f68)"""
    _bonus(m, b'wwirk      : ', b'werbauf    : ', b'altwerbauf : ', 0x8f7a, 0x4fad, 0x8f68, 0x3208)


def P6_2512(m):
    """sales force bonus G_3214[p] (effect rec5.8fb9, budget A.4fec, last budget rec5.8fa7)"""
    _bonus(m, b'vwirk      : ', b'vertauf    : ', b'altvertauf : ', 0x8fb9, 0x4fec, 0x8fa7, 0x3214)


def P6_2c22(m):
    """R&D bonus G_3220[p] = effect * R&D budget of the LAST period / price (budget/price if 0)"""
    G = m.G
    A = ALT(m)
    for p in range(1, 4):
        G.w[0x32f4] = p
        f = _kon(m)
        m.w_str(f, b'ProdNr : '); m.w_long(f, p, 0); m.w_ln(f); m.w_ln(f)
        m.w_str(f, b'fuewirk      : '); m.w_real(f, G.r[0x8ff5 + p * 6], 17, -1); m.w_ln(f)
        m.w_str(f, b'altfoauf     : '); m.w_real(f, G.r[0x8fe3 + p * 6], 17, -1); m.w_ln(f)
        m.w_str(f, b'Preis        : '); m.w_real(f, A.r[0x4f7d + p * 6], 17, -1); m.w_ln(f)
        m.close(f)
        price = A.r[0x4f7d + p * 6]
        if price != C0:
            _pl(m, 0x3220 + p * 4, Round((G.r[0x8ff5 + p * 6] * G.r[0x8fe3 + p * 6]) / price))
            if G.l[0x3220 + p * 4] == 0:
                _pl(m, 0x3220 + p * 4, Round(G.r[0x8fe3 + p * 6] / price))
        if price == C0:
            G.l[0x3220 + p * 4] = 0


def P6_300d(m):
    """image bonus G_322c[p] = image (rec5 int 0x8fab) / 1000 * sales of the last period (rec5 0x8be4[p])"""
    G = m.G
    for p in range(1, 4):
        G.w[0x32f4] = p
        _pl(m, 0x322c + p * 4, Round((R(G.w[0x8fab]) / 1000) * R(G.l[0x8be4 + p * 4])))


def P6_30aa(m):
    """planned sales A.4c29[p] = base demand + advertising + sales force + R&D + image bonus;
    with an own sales forecast (G_31f2) the forecast LG_31ef[p] replaces it and is also the sales wish A.4f91"""
    G = m.G
    A = ALT(m)
    for p in range(1, 4):
        G.w[0x32f4] = p
        A.l[0x4c29 + p * 4] = sx32(G.l[0x322c + p * 4] + G.l[0x3220 + p * 4] + G.l[0x3214 + p * 4] + G.l[0x31fc + p * 4] + G.l[0x3208 + p * 4])
        if G.b[0x31f2] != 0:
            A.l[0x4c29 + p * 4] = G.l[0x31ef + p * 4]
            A.l[0x4f91 + p * 4] = G.l[0x31ef + p * 4]


CSALES = R(9.00000000000345e-05)
C005 = R(0.05000000000001137)


def _open_retry(m, name):
    """the original retries Reset forever (with a beep) while the file cannot be opened"""
    m.assign(F_EMP, name)
    m.reset(F_EMP, 95)
    if m.ioresult() != 0:
        raise RuntimeError(f'{name!r} cannot be opened: the original loops forever')


def P6_3300(m, alt, cur):
    """sales staff restriction: with fewer than 0.00009 sales employees (position 6) per planned unit,
    planned sales are scaled down to staff/0.00009 (5 % of the plan without any sales staff)"""
    G = m.G
    A = ALT(m)
    if alt == cur:
        name = G.s[PATH] + b'persdat\\mu' + StrL(G.w[U_NR])[:2] + b'_p' + StrL(G.w[PERIOD])[:2] + b'.dat'
    else:
        name = G.s[PATH] + b'persdat\\tmp\\mu' + StrL(G.w[U_NR])[:2] + b'.t' + StrL(alt)[:2]
    _open_retry(m, name[:60])
    na = 0
    while not m.eof(F_EMP):
        m.read_rec(F_EMP, G, EMP)
        if G.b[0x4a22] == 6: na += 1
    m.close(F_EMP)
    r8 = R(sx32(A.l[0x4c2d] + A.l[0x4c31] + A.l[0x4c35]))
    if r8 > 0 and (R(na) / r8) < CSALES:
        for p in range(1, 4):
            G.w[0x32f4] = p
            _pl(m, 0x4c29 + p * 4 + G.w[ALTSEL + G.w[U_NR] * 2] * 3263,
                Round((R(sx32(A.l[0x4c29 + p * 4] * na)) / r8) / CSALES))
            if na == 0:
                _pl(m, 0x4c29 + p * 4 + G.w[ALTSEL + G.w[U_NR] * 2] * 3263, Round(R(A.l[0x4c29 + p * 4]) * C005))
    f = _kon(m)
    for p in range(1, 4):
        G.w[0x32f4] = p
        m.w_str(f, b'Ums nach VertPersRestri : '); m.w_long(f, A.l[0x4c29 + p * 4], 0); m.w_ln(f)
    m.close(f)


def P6_37d0(m):
    """planned sales <= stock (rec5 0x8bac[p]) + realised production + merchandise, and <= sales wish A.4f91"""
    G = m.G
    A = ALT(m)
    for p in range(1, 4):
        G.w[0x32f4] = p
        l12 = Round(R(sx32(G.l[0x8bac + p * 8] + A.l[0x4d95 + p * 4] + A.l[0x4c0d + p * 4])))
        if l12 < A.l[0x4c29 + p * 4]:
            A.l[0x4c29 + p * 4] = l12
        if A.l[0x4c29 + p * 4] > A.l[0x4f91 + p * 4]:
            A.l[0x4c29 + p * 4] = A.l[0x4f91 + p * 4]
    f = _kon(m)
    for p in range(1, 4):
        G.w[0x32f4] = p
        m.w_str(f, b'Ums nach ProdRestri : '); m.w_long(f, A.l[0x4c29 + p * 4], 0); m.w_ln(f)
    m.close(f)


def P6_4749(m, alt, cur):
    """sales of the alternative (Modellrechnung): new kontroll\\mod<u>.kon, demand model, restrictions,
    summary per product"""
    G = m.G
    A = ALT(m)
    G.setstr(0x33f7, 2, StrL(G.w[U_NR])[:2])
    f = T_KON
    m.assign(f, (G.s[PATH] + b'kontroll\\mod' + G.s[0x33f7] + b'.kon')[:255])
    m.rewrite_text(f)
    m.close(f)
    P6_00cf(m)
    P6_05ec(m)
    P6_07c4(m)
    P6_1dfa(m)
    P6_2512(m)
    P6_2c22(m)
    P6_300d(m)
    P6_30aa(m)
    P6_3300(m, alt, cur)
    P6_37d0(m)
    f = _kon(m)
    for p in range(1, 4):
        G.w[0x32f4] = p
        m.w_str(f, b'Produkt '); m.w_long(f, p, 0); m.w_str(f, b' :'); m.w_ln(f); m.w_ln(f)
        for lab, a in ((b'mengum   : ', 0x31fc), (b'wbonus   : ', 0x3208), (b'vbonus   : ', 0x3214),
                       (b'fuebonus : ', 0x3220), (b'ibonus   : ', 0x322c)):
            m.w_str(f, lab); m.w_long(f, G.l[a + p * 4], 0); m.w_ln(f)
        m.w_str(f, b'PlanUms  : '); m.w_long(f, A.l[0x4c29 + p * 4], 0); m.w_ln(f)
        m.w_str(f, b'MaFo     : '); m.w_str(f, b'TRUE' if G.b[0x4e17 + alt * 3263] != 0 else b'FALSE'); m.w_ln(f); m.w_ln(f)
    m.close(f)


# ======================================================================== segment 5 + P6_3be7: finance
# A copy of LE1's finance step (ref/finanz.py, kasse.pas) for one company: U = the alternative
# (G_9ed0^), UO = record 5 (G_9f20^, state after the last period); the finance globals are the fin.dat
# record G_3c30 (= LE1 G_44cc - 0x89c) and the environment G_93f5 (= LE1 G_9c91 - 0x89c).
C05R = R(0.5)


def _UU(m):
    return m.at(m.G.p[0x9ed0]), m.at(m.G.p[0x9f20])


def _cp(D, d, S, s):
    D.put_bytes(d, S.bytes_at(s, 6))


def P6_3be7(m, alt, cur):
    """personnel costs by department: salaries of marketing (position 4), R&D (5), sales (6) and
    administration (7) staff from the personnel file of the alternative; marketing, sales and R&D
    salaries are allocated to the products in proportion to the product budgets (equal thirds if the
    budgets are 0) -> fin G_3ee9 / G_3ec5 / G_3ed7 [p]; administration salaries -> G_3f01"""
    G = m.G
    A = ALT(m)
    f = _kon(m)
    m.w_ln(f); m.w_str(f, b'PERSONALLOHN'); m.w_ln(f); m.w_ln(f)
    m.close(f)
    mk = C0; fe = C0; vt = C0; vw = C0
    if alt == cur:
        name = G.s[PATH] + b'persdat\\mu' + StrL(G.w[U_NR])[:2] + b'_p' + StrL(G.w[PERIOD])[:2] + b'.dat'
    else:
        name = G.s[PATH] + b'persdat\\tmp\\mu' + StrL(G.w[U_NR])[:2] + b'.t' + StrL(alt)[:2]
    _open_retry(m, name[:60])
    while not m.eof(F_EMP):
        m.read_rec(F_EMP, G, EMP)
        pos = G.b[0x4a22]
        if pos == 4: mk = mk + G.r[0x4a1c]
        elif pos == 5: fe = fe + G.r[0x4a1c]
        elif pos == 6: vt = vt + G.r[0x4a1c]
        elif pos == 7: vw = vw + G.r[0x4a1c]
    m.close(F_EMP)
    werb = {}; vert = {}; fue = {}
    for src, sal, out in ((0x4fad, mk, werb), (0x4fec, vt, vert), (0x5028, fe, fue)):
        tot = (A.r[src + 6] + A.r[src + 12]) + A.r[src + 18]
        for p in range(1, 4):
            G.w[0x32f4] = p
            if tot > 0:
                out[p] = (A.r[src + p * 6] / tot) * sal
            else:
                out[p] = sal / 3
    for p in range(1, 4):
        G.w[0x32f4] = p
        G.r[0x3ec5 + p * 6] = vert[p]
        G.r[0x3ed7 + p * 6] = fue[p]
        G.r[0x3ee9 + p * 6] = werb[p]
        G.r[0x3f01] = vw
    f = _kon(m)
    m.w_str(f, b'Finpers : '); m.w_real(f, vw, 17, -1); m.w_ln(f)
    for p in range(1, 4):
        G.w[0x32f4] = p
        m.w_str(f, b'prod '); m.w_long(f, p, 0); m.w_ln(f); m.w_ln(f)
        m.w_str(f, b'Unt '); m.w_long(f, G.w[U_NR], 0); m.w_ln(f); m.w_ln(f)
        m.w_str(f, b'Werbpers    : '); m.w_real(f, werb[p], 17, -1); m.w_ln(f)
        m.w_str(f, b'Vertpers    : '); m.w_real(f, vert[p], 17, -1); m.w_ln(f)
        m.w_str(f, b'Fuepers     : '); m.w_real(f, fue[p], 17, -1); m.w_ln(f)
        m.w_ln(f)
    m.close(f)


def P5_0042(m):
    """Kreditpositionen: cash = old cash + new medium/long-term credits - repayments - interest
    - old overdraft; credit balances; repayment and interest schedules shifted (LE1 P10_013d without
    the special payment)"""
    G = m.G
    U, UO = _UU(m)
    U.r[0xbd9] = (((((UO.r[0xbd9] + U.r[0xc0f]) + U.r[0xc15]) - G.r[0x3c7e]) - G.r[0x3c90]) - G.r[0x3cae]) - G.r[0x3ddb]
    U.r[0xc1b] = C0
    U.r[0xc09] = (UO.r[0xc09] + U.r[0xc0f]) - G.r[0x3c7e]
    U.r[0xc03] = (UO.r[0xc03] + U.r[0xc15]) - G.r[0x3c90]
    _cp(G, 0x3c7e, G, 0x3c84); _cp(G, 0x3c84, G, 0x3c8a); _cp(G, 0x3c8a, U, 0xc0f)
    _cp(G, 0x3c90, G, 0x3c96); _cp(G, 0x3c96, G, 0x3c9c); _cp(G, 0x3c9c, G, 0x3ca2)
    G.r[0x3ca2] = (U.r[0xc15] * C05R) + G.r[0x3ca8]
    G.r[0x3ca8] = U.r[0xc15] * C05R
    _cp(U, 0xc81, G, 0x3cae)
    G.r[0x3cae] = (((U.r[0xc0f] * G.r[0x976b]) / 4) + G.r[0x3cb4]) + ((U.r[0xc15] * G.r[0x9771]) / 4)
    G.r[0x3cb4] = (((U.r[0xc0f] * G.r[0x976b]) / 4) + G.r[0x3cba]) + ((U.r[0xc15] * G.r[0x9771]) / 4)
    G.r[0x3cba] = (((U.r[0xc0f] * G.r[0x976b]) / 4) + G.r[0x3cc0]) + ((U.r[0xc15] * G.r[0x9771]) / 4)
    G.r[0x3cc0] = ((U.r[0xc15] * G.r[0x9771]) / 4) + G.r[0x3cc6]
    G.r[0x3cc6] = ((U.r[0xc15] * C05R) * G.r[0x9771]) / 4


def P5_0508(m):
    """Anlagepositionen: deposits and securities; the securities interest rate is the player's
    'Wertpapierverzinsung' U.860 (% p.a.; outside 0..100 it is reset to the environment rate*100);
    interest and maturity schedules, cash"""
    G = m.G
    U, UO = _UU(m)
    if U.r[0x860] < 0 or not (U.r[0x860] <= 100):
        U.r[0x860] = G.r[0x9792] * 100
    if U.r[0x860] > 0:
        G.r[0x3d1a] = (((((U.r[0xb19] * G.r[0x9780]) / 4) + G.r[0x3d1a]) + ((U.r[0xb1f] * G.r[0x9786]) / 4))
                       + ((U.r[0xb25] * G.r[0x978c]) / 4)) + ((U.r[0xb2b] * U.r[0x860]) / 400)
    else:
        G.r[0x3d1a] = ((((U.r[0xb19] * G.r[0x9780]) / 4) + G.r[0x3d1a]) + ((U.r[0xb1f] * G.r[0x9786]) / 4)) \
            + ((U.r[0xb25] * G.r[0x978c]) / 4)
        G.r[0x3cae] = G.r[0x3cae] - ((U.r[0xb2b] * U.r[0x860]) / 400)
    G.r[0x3d20] = (((U.r[0xb1f] * G.r[0x9786]) / 4) + G.r[0x3d20]) + ((U.r[0xb25] * G.r[0x978c]) / 4)
    if G.r[0x979e] > 2:
        G.r[0x3d26] = (((U.r[0xb1f] * G.r[0x9786]) / 4) + G.r[0x3d26]) + ((U.r[0xb25] * G.r[0x978c]) / 4)
        _cp(G, 0x3d02, U, 0xb1f)
    else:
        G.r[0x3d26] = ((U.r[0xb25] * G.r[0x978c]) / 4) + G.r[0x3d26]
        G.r[0x3cfc] = G.r[0x3cfc] + U.r[0xb1f]
    G.r[0x3d2c] = ((U.r[0xb25] * G.r[0x978c]) / 4) + G.r[0x3d2c]
    if G.r[0x97a4] <= 4:
        G.r[0x3ce4] = G.r[0x3ce4] + U.r[0xb25]
    else:
        G.r[0x3d32] = (U.r[0xb25] * G.r[0x978c]) / 4
        _cp(G, 0x3cea, U, 0xb25)
    U.r[0xbd9] = ((((((((U.r[0xbd9] - U.r[0xb19]) - U.r[0xb1f]) - U.r[0xb25]) - U.r[0xb2b]) + G.r[0x3d14])
                    + G.r[0x3d08]) + G.r[0x3d0e]) + G.r[0x3cf0]) + G.r[0x3ccc]
    U.r[0xb07] = (UO.r[0xb07] + U.r[0xb1f]) - G.r[0x3cf0]
    U.r[0xb0d] = (UO.r[0xb0d] + U.r[0xb25]) - G.r[0x3ccc]
    _cp(U, 0xb01, U, 0xb19)
    _cp(U, 0xb13, U, 0xb2b)
    _cp(U, 0xc87, G, 0x3d14)
    _cp(G, 0x3d08, U, 0xb2b)
    _cp(G, 0x3d0e, U, 0xb19)
    _cp(G, 0x3cf0, G, 0x3cf6); _cp(G, 0x3cf6, G, 0x3cfc); _cp(G, 0x3cfc, G, 0x3d02)
    G.r[0x3d02] = C0
    for b in range(1, 6):
        _cp(G, 0x3cc6 + b * 6, G, 0x3ccc + b * 6)
        _cp(G, 0x3d0e + b * 6, G, 0x3d14 + b * 6)
    G.r[0x3cea] = C0
    G.r[0x3d32] = C0


def P5_0e06(m):
    """raw materials: stock = old stock + last period's delivery - consumption; moving average price
    G_3c3c[k]; stock value b37[k], material cost c2d[k]; c2d = purchase cost of the delivery"""
    G = m.G
    U, UO = _UU(m)
    old = {}
    for k in range(1, 5):
        old[k] = UO.r[k * 26 + 0x5dc]
        U.r[k * 26 + 0x5dc] = (R(UO.l[k * 26 + 0x5e8]) - U.r[k * 26 + 0x5e2]) + old[k]
        U.r[k * 6 + 0xc2d] = C0
        U.r[k * 6 + 0xb37] = C0
    tot = C0
    for k in range(1, 5):
        dl = R(UO.l[k * 26 + 0x5e8])
        if (old[k] + dl) != C0:
            G.r[0x3c3c + k * 6] = ((G.r[0x3c3c + k * 6] * old[k]) + (UO.r[k * 26 + 0x5ec] * dl)) / (old[k] + dl)
        else:
            G.r[0x3c3c + k * 6] = C0
        U.r[k * 6 + 0xb37] = U.r[k * 26 + 0x5dc] * G.r[0x3c3c + k * 6]
        U.r[k * 6 + 0xc2d] = U.r[k * 26 + 0x5e2] * G.r[0x3c3c + k * 6]
        tot = (dl * UO.r[k * 26 + 0x5ec]) + tot
    U.r[0xc2d] = tot


BS_DISC = (R(0.9799999999995634), R(0.9650000000001455), R(0.9499999999998181))


def P5_1354(m):
    """operating materials (BS): stock, quantity discount on the list price (2 / 3.5 / 5 % from
    500 / 1000 / 1500 units), average price G_3c54[q], cost c4b[q], stock value b4f[q]"""
    G = m.G
    U, UO = _UU(m)
    oldl = {}; price = {}
    for q in range(1, 4):
        oldl[q] = UO.l[q * 12 + 0x652]
        U.l[q * 12 + 0x652] = sx32(oldl[q] + U.l[q * 12 + 0x64e] - U.l[q * 12 + 0x656])
        U.r[q * 6 + 0xc4b] = C0
        U.r[q * 6 + 0xb4f] = C0
    for q in range(1, 4):
        qty = U.l[q * 12 + 0x64e]
        if qty < 500: price[q] = G.r[0x995a + q * 6]
        if qty >= 500: price[q] = G.r[0x995a + q * 6] * BS_DISC[0]
        if qty >= 1000: price[q] = G.r[0x995a + q * 6] * BS_DISC[1]
        if qty >= 0x5dc: price[q] = G.r[0x995a + q * 6] * BS_DISC[2]
    tot = C0
    for q in range(1, 4):
        n = sx32(oldl[q] + U.l[q * 12 + 0x64e])
        if n != 0:
            G.r[0x3c54 + q * 6] = ((G.r[0x3c54 + q * 6] * R(oldl[q])) + (R(U.l[q * 12 + 0x64e]) * price[q])) / R(n)
        else:
            G.r[0x3c54 + q * 6] = C0
        U.r[q * 6 + 0xc4b] = R(U.l[q * 12 + 0x656]) * G.r[0x3c54 + q * 6]
        tot = (R(U.l[q * 12 + 0x64e]) * price[q]) + tot
        U.r[q * 6 + 0xb4f] = R(U.l[q * 12 + 0x652]) * G.r[0x3c54 + q * 6]
    U.r[0xc4b] = tot


def P5_1a73(m):
    """unit production costs (Herstellkosten) as LE1 P10_2d9a, except that the distribution costs per
    unit are divided by the PLANNED sales U.6ae[p] (LE1: sales limited by stock):
    C = material per unit (G_3e5f), D = operating materials + machine wages per unit (G_3e71),
    E = marketing/sales/R&D costs incl. their staff per unit (G_3e83); overhead rates
    G_3eb3 (material), G_3eb9 (production), G_3ebf (administration), G_3ec5 (distribution);
    A = manufacturing cost per unit (G_3e3b), B = full cost per unit (G_3e4d)"""
    G = m.G
    U, UO = _UU(m)
    A_, B_, C_, D_, E_ = 0x3e3b, 0x3e4d, 0x3e5f, 0x3e71, 0x3e83
    for p in range(1, 4):
        G.r[A_ + p * 6] = C0
    for p in range(1, 4):
        G.r[C_ + p * 6] = C0; G.r[D_ + p * 6] = C0; G.r[E_ + p * 6] = C0
    for a in (0x3e9b, 0x3ea1, 0x3ead, 0x3ea7):
        G.r[a] = C0
    for p in range(1, 4):
        if U.l[p * 4 + 0x6e6] == 0:
            G.r[C_ + p * 6] = C0
        else:
            for k in range(1, 5):
                if U.r[k * 26 + 0x5e2] > 0:
                    G.r[C_ + p * 6] = G.r[C_ + p * 6] + ((G.r[0x93d2 + p * 65 + k * 6] * U.r[k * 6 + 0xc2d]) / U.r[k * 26 + 0x5e2])
    G.r[0x3e9b] = G.r[0x3e9b] + U.r[0x71a]
    use = {}
    for p in range(1, 4):
        for t in range(1, 5):
            use[p, t] = G.r[0x93ba + p * 65 + t * 6] * R(U.l[p * 4 + 0x6e6])
    for t in range(1, 5):
        use[0, t] = C0
        for p in range(1, 4):
            use[0, t] = use[0, t] + use[p, t]
    share = {}
    for q in range(1, 4):
        cap = C0
        for t in range(1, 5):
            cap = cap + R(sx16(UO.b[t + 0x6a1] * G.b[0x94a6 + t * 18 + q]))
        sup = R(sx32(UO.l[q * 12 + 0x652] + U.l[q * 12 + 0x64e]))
        if cap == C0:
            share[q] = C0
        else:
            share[q] = sup / cap
            if not (share[q] <= 1): share[q] = C1
    supc = {}
    for t in range(1, 5):
        supc[t] = C0
        for q in range(1, 4):
            supc[t] = supc[t] + ((G.r[0x3c54 + q * 6] * share[q]) * R(sx16(UO.b[t + 0x6a1] * G.b[0x94a6 + t * 18 + q])))
    for p in range(1, 4):
        if U.l[p * 4 + 0x6e6] > 0:
            for t in range(1, 5):
                if use[0, t] != C0:
                    G.r[D_ + p * 6] = G.r[D_ + p * 6] + (((supc[t] / use[0, t]) * use[p, t]) / R(U.l[p * 4 + 0x6e6]))
    mc = {}
    for t in range(1, 5):
        mc[t] = C0
        for g in range(1, 6):
            mc[t] = mc[t] + (U.r[t * 30 + g * 6 + 0x70e] * U.r[g * 6 + 0x988])
    for p in range(1, 4):
        if U.l[p * 4 + 0x6e6] > 0:
            for t in range(1, 5):
                if use[0, t] != C0:
                    G.r[D_ + p * 6] = G.r[D_ + p * 6] + (((mc[t] / use[0, t]) * use[p, t]) / R(U.l[p * 4 + 0x6e6]))
    G.r[0x3ea1] = G.r[0x3ea1] + U.r[0xc69]
    G.r[0x3ea1] = G.r[0x3ea1] + U.r[0x6f6]
    G.r[0x3ea1] = G.r[0x3ea1] + U.r[0x714]
    for p in range(1, 4):
        if U.l[p * 4 + 0x6ae] != 0:
            G.r[E_ + p * 6] = G.r[E_ + p * 6] + ((((((U.r[p * 6 + 0xa32] + G.r[0x3ee9 + p * 6]) + U.r[p * 6 + 0xa71])
                                                  + G.r[0x3ec5 + p * 6]) + U.r[p * 6 + 0xaad]) + G.r[0x3ed7 + p * 6])
                                                / R(U.l[p * 4 + 0x6ae]))
    _cp(G, 0x3f01, U, 0xa00)
    for p in range(1, 4):
        G.r[0x3f01] = ((G.r[0x3f01] - G.r[0x3ee9 + p * 6]) - G.r[0x3ec5 + p * 6]) - G.r[0x3ed7 + p * 6]
    G.r[0x3ead] = (((U.r[0x9dc] + U.r[0x9e2]) + U.r[0x9e8]) + G.r[0x3f01]) + U.r[0xc9f]
    L1, L2, L3 = R(U.l[0x6ea]), R(U.l[0x6ee]), R(U.l[0x6f2])
    den = ((L1 * G.r[D_ + 6]) + (L2 * G.r[D_ + 12])) + (L3 * G.r[D_ + 18])
    G.r[0x3eb9] = G.r[0x3ea1] / den if den != C0 else C0
    den = ((L1 * G.r[C_ + 6]) + (L2 * G.r[C_ + 12])) + (L3 * G.r[C_ + 18])
    G.r[0x3eb3] = G.r[0x3e9b] / den if den != C0 else C0
    for p in range(1, 4):
        G.r[A_ + p * 6] = G.r[C_ + p * 6] + (G.r[C_ + p * 6] * G.r[0x3eb3])
        G.r[A_ + p * 6] = (G.r[A_ + p * 6] + G.r[D_ + p * 6]) + (G.r[D_ + p * 6] * G.r[0x3eb9])
    den = ((L1 * G.r[A_ + 6]) + (L2 * G.r[A_ + 12])) + (L3 * G.r[A_ + 18])
    G.r[0x3ebf] = G.r[0x3ead] / den if den != C0 else C0
    S1, S2, S3 = R(U.l[0x6b2]), R(U.l[0x6b6]), R(U.l[0x6ba])
    den = ((S1 * G.r[E_ + 6]) + (S2 * G.r[E_ + 12])) + (S3 * G.r[E_ + 18])
    G.r[0x3ec5] = G.r[0x3ea7] / den if den != C0 else C0
    for p in range(1, 4):
        G.r[B_ + p * 6] = ((G.r[A_ + p * 6] + G.r[E_ + p * 6]) + (G.r[E_ + p * 6] * G.r[0x3ec5])) + (G.r[A_ + p * 6] * G.r[0x3ebf])


def P5_3297(m):
    """products: stock = merchandise + old stock + production; average unit cost of the stock
    G_3c2a[p] (fin record); sales = planned sales capped by the stock (U.6ae, b87); cost of goods
    sold c69[p], production + purchase cost b73[p], closing stock and its value b61[p];
    turnover G_31ea = sum sales * price"""
    G = m.G
    U, UO = _UU(m)
    for p in range(1, 4):
        U.l[p * 8 + 0x676] = sx32(U.l[p * 4 + 0x692] + UO.l[p * 8 + 0x676] + U.l[p * 4 + 0x6e6])
        if U.l[p * 8 + 0x676] == 0:
            G.r[0x3c2a + p * 6] = C0
        else:
            G.r[0x3c2a + p * 6] = (((G.r[0x3c2a + p * 6] * R(UO.l[p * 8 + 0x676])) + (G.r[0x3e3b + p * 6] * R(U.l[p * 4 + 0x6e6])))
                                   + (G.r[0x959f + p * 6] * R(U.l[p * 4 + 0x692]))) / R(U.l[p * 8 + 0x676])
        if U.l[p * 4 + 0x6ae] > U.l[p * 8 + 0x676]:
            U.l[p * 4 + 0x6ae] = U.l[p * 8 + 0x676]
        U.l[p * 4 + 0xb87] = U.l[p * 4 + 0x6ae]
        U.r[p * 6 + 0xc69] = R(U.l[p * 4 + 0x6ae]) * G.r[0x3c2a + p * 6]
        U.r[p * 6 + 0xb73] = (G.r[0x3e3b + p * 6] * R(U.l[p * 4 + 0x6e6])) + (G.r[0x959f + p * 6] * R(U.l[p * 4 + 0x692]))
        U.l[p * 8 + 0x676] = sx32(U.l[p * 8 + 0x676] - U.l[p * 4 + 0xb87])
        U.r[p * 6 + 0xb61] = R(U.l[p * 8 + 0x676]) * G.r[0x3c2a + p * 6]
        U.l[p * 4 + 0xb9f] = 0
        U.r[p * 6 + 0xba9] = C0
        U.l[p * 4 + 0xb93] = 0
        U.r[p * 6 + 0xbbb] = C0
        U.r[p * 6 + 0xbbb] = G.r[0x959f + p * 6] * R(U.l[p * 4 + 0x692])
        G.r[0x3c66 + p * 6] = C0
    G.r[0x31ea] = C0
    for p in range(1, 4):
        G.r[0x31ea] = (R(U.l[p * 4 + 0x6ae]) * U.r[p * 6 + 0xa02]) + G.r[0x31ea]


def P5_3a9d(m):
    """payables: pay last period's payables; purchases (merchandise, raw materials, operating materials,
    machines, rent) are paid at the cash rate c99 less discount G_97c8 (-> c93), the rest is new payables"""
    G = m.G
    U, UO = _UU(m)
    masch = U.r[0x6fc]
    hw = C0
    for p in range(1, 4):
        hw = (G.r[0x959f + p * 6] * R(U.l[p * 4 + 0x692])) + hw
    d = (((hw + U.r[0xc2d]) + U.r[0xc4b]) + masch) + U.r[0x71a]
    U.r[0xbd9] = U.r[0xbd9] - UO.r[0xbfd]
    U.r[0xbfd] = (1 - U.r[0xc99]) * d
    U.r[0xbd9] = U.r[0xbd9] - ((d * U.r[0xc99]) * (1 - G.r[0x97c8]))
    U.r[0xc93] = (d * U.r[0xc99]) * G.r[0x97c8]


def P5_3d2a(m):
    """receivables: collect last period's receivables; turnover + scrap proceeds; the player's
    'Forderungsausfall' U.85a (% , if within 0..100, else the environment rate G_97c2) is lost (ca5);
    early payers (share interpolated from the discount rate be5) pay now minus discount (c8d)"""
    G = m.G
    U, UO = _UU(m)
    U.r[0xbd9] = U.r[0xbd9] + UO.r[0xbd3]
    G.r[0x31ea] = G.r[0x31ea] + U.r[0x70e]
    fa = U.r[0x85a] / 100
    if fa >= 0 and (U.r[0x85a] / 100) <= 1:
        U.r[0xbd3] = (1 - (U.r[0x85a] / 100)) * G.r[0x31ea]
        U.r[0xca5] = (U.r[0x85a] / 100) * G.r[0x31ea]
    else:
        U.r[0xbd3] = (1 - G.r[0x97c2]) * G.r[0x31ea]
        U.r[0xca5] = G.r[0x31ea] * G.r[0x97c2]
    if G.r[0x97bc] != C0:
        sk = (((G.r[0x97b0] - G.r[0x97b6]) / G.r[0x97bc]) * U.r[0xbe5]) + G.r[0x97b6]
    else:
        sk = C0
    U.r[0xc8d] = (U.r[0xbd3] * sk) * U.r[0xbe5]
    U.r[0xbd9] = ((U.r[0xbd3] * sk) * (1 - U.r[0xbe5])) + U.r[0xbd9]
    U.r[0xbd3] = (1 - sk) * U.r[0xbd3]


def P5_40c6(m):
    """cash: pay R&D, advertising and sales budgets per product, market research (ae9), aef,
    personnel costs (9dc, 9e2, 9e8, a00, 9f4), scrapping (6f6), maintenance (714) and c9f"""
    U, UO = _UU(m)
    for p in range(1, 4):
        U.r[0xbd9] = U.r[0xbd9] - U.r[p * 6 + 0xaad]
        U.r[0xbd9] = U.r[0xbd9] - U.r[p * 6 + 0xa32]
        U.r[0xbd9] = U.r[0xbd9] - U.r[p * 6 + 0xa71]
    for a in (0xae9, 0xaef, 0x9dc, 0x9e2, 0x9e8, 0xa00, 0x9f4, 0x6f6, 0x714, 0xc9f):
        U.r[0xbd9] = U.r[0xbd9] - U.r[a]


def P5_44a1(m):
    """profit and loss account (fin G_3df3 turnover, 3df9 stock change, 3dff discount received,
    3e05 material, 3e0b personnel, 3e11 depreciation, 3e17 other costs); profit before tax bf7;
    tax (rate G_9759) on the profit above the loss carried forward; a negative cash balance becomes
    an overdraft c1b with interest G_9777 per quarter (G_3cae)"""
    G = m.G
    U, UO = _UU(m)
    s = C0
    for p in range(1, 4):
        s = (R(U.l[p * 4 + 0x6ae]) * U.r[p * 6 + 0xa02]) + s
    G.r[0x3df3] = s
    s = C0
    for p in range(1, 4):
        s = (U.r[p * 6 + 0xb73] + s) - U.r[p * 6 + 0xc69]
    G.r[0x3df9] = s
    _cp(G, 0x3dff, U, 0xc93)
    s = C0
    for k in range(1, 5): s = U.r[k * 6 + 0xc2d] + s
    for k in range(1, 4): s = U.r[k * 6 + 0xc4b] + s
    for k in range(1, 4): s = U.r[k * 6 + 0xbbb] + s
    G.r[0x3e05] = s
    s = C0
    for a in (0x9dc, 0x9e2, 0x9e8, 0xa00, 0x9f4): s = s + U.r[a]
    G.r[0x3e0b] = s
    _cp(G, 0x3e11, U, 0xc69)
    s = C0
    for a in (0x6f6, 0xae9, 0xc9f, 0xaef, 0x71a, 0x714): s = s + U.r[a]
    for p in range(1, 4):
        s = U.r[p * 6 + 0xa32] + s
        s = U.r[p * 6 + 0xaad] + s
        s = U.r[p * 6 + 0xa71] + s
    s = s + U.r[0xc8d]
    G.r[0x3e17] = s
    _cp(G, 0x3e1d, U, 0xc87)
    _cp(G, 0x3e23, U, 0xc81)
    _cp(G, 0x3e29, U, 0xca5)
    _cp(G, 0x3e2f, U, 0xbf7)
    U.r[0xbf7] = (((((((((G.r[0x3df3] + G.r[0x3df9]) + G.r[0x3dff]) - G.r[0x3e05]) - G.r[0x3e0b])
                     - G.r[0x3e11]) - G.r[0x3e17]) + U.r[0xc87]) - U.r[0xc81]) - U.r[0xca5])
    _cp(G, 0x3e2f, U, 0xbf7)
    x = U.r[0xbf7] - UO.r[0xbdf]
    if x > 0:
        G.r[0x3e35] = x * G.r[0x9759]
        U.r[0xbd9] = U.r[0xbd9] - G.r[0x3e35]
        U.r[0xbdf] = C0
        U.r[0xcb3] = x - G.r[0x3e35]
        _cp(G, 0x3e3b, U, 0xcb3)
    else:
        U.r[0xcb3] = C0
        G.r[0x3e3b] = C0
        G.r[0x3e35] = C0
        U.r[0xbdf] = UO.r[0xbdf] - U.r[0xbf7]
    if UO.r[0xcb3] > 0:
        U.r[0xbf1] = UO.r[0xbf1] + UO.r[0xcb3]
    if U.r[0xbd9] < 0:
        U.r[0xc1b] = -U.r[0xbd9]
        G.r[0x3cae] = ((U.r[0xc1b] * G.r[0x9777]) / 4) + G.r[0x3cae]
        U.r[0xbd9] = C0


def P5_5903(m):
    """Kreditlimit: total credits c27, investments b31, credit limit cab = (equity) * G_9765 - credits;
    cb1 := 1 if the limit is exceeded (the follow-up procedure P5_4ed4 is empty)"""
    G = m.G
    U, UO = _UU(m)
    U.r[0xc21] = U.r[0xc09] + U.r[0xc03]
    U.r[0xc27] = U.r[0xc21] + U.r[0xc1b]
    U.r[0xb31] = C0
    for k in range(1, 5):
        U.r[0xb31] = U.r[k * 6 + 0xafb] + U.r[0xb31]
    U.r[0xcab] = (((U.r[0xbeb] + U.r[0xbf1]) - U.r[0xbdf]) * G.r[0x9765]) - U.r[0xc27]
    if ((U.r[0xbeb] + U.r[0xbf1]) - U.r[0xbdf]) >= 0:
        if U.r[0xcab] >= 0:
            U.b[0xcb1] = 0
        else:
            U.b[0xcb1] = 1


def P5_5b84(m):
    """balance sheet into the fin record (assets: BS stock, product stock, raw material stock, 896,
    receivables, deposits, cash+short deposits+securities; liabilities: equity bf1, bdf, cb3, payables,
    credits). If assets - liabilities differ by 1 DM or more, the difference is booked onto the
    overdraft c1b and written to <path>moje<u>.pas"""
    G = m.G
    U, UO = _UU(m)
    s = C0
    for q in range(1, 4): s = U.r[q * 6 + 0xb4f] + s
    G.r[0x3d9f] = s
    s = C0
    for p in range(1, 4): s = U.r[p * 6 + 0xb61] + s
    G.r[0x3da5] = s
    s = C0
    for k in range(1, 5): s = U.r[k * 6 + 0xb37] + s
    G.r[0x3d99] = s
    _cp(G, 0x3d8d, U, 0x896)
    _cp(G, 0x3dab, U, 0xbd3)
    G.r[0x3d93] = U.r[0xb07] + U.r[0xb0d]
    G.r[0x3db1] = (U.r[0xbd9] + U.r[0xb01]) + U.r[0xb13]
    G.r[0x3db7] = (((((G.r[0x3da5] + G.r[0x3d9f]) + G.r[0x3d99]) + G.r[0x3d8d]) + G.r[0x3dab]) + G.r[0x3d93]) + G.r[0x3db1]
    _cp(G, 0x3dbd, U, 0xbeb)
    _cp(G, 0x3ded, U, 0xbfd)
    _cp(G, 0x3dd5, U, 0xc09)
    _cp(G, 0x3dcf, U, 0xc03)
    _cp(G, 0x3ddb, U, 0xc1b)
    for a in (0xc0f, 0xc15, 0xc1b, 0xb19, 0xb1f, 0xb25, 0xb2b):
        U.r[a] = C0
    G.r[0x3de1] = ((G.r[0x3ded] + G.r[0x3dd5]) + G.r[0x3dcf]) + G.r[0x3ddb]
    _cp(G, 0x3dc3, U, 0xbf1)
    _cp(G, 0x3dc9, U, 0xbdf)
    G.r[0x3de7] = (((G.r[0x3dbd] + G.r[0x3dc3]) + U.r[0xcb3]) - G.r[0x3dc9]) + G.r[0x3de1]
    d = G.r[0x3db7] - G.r[0x3de7]
    d17 = d
    if not (d >= 0):
        d = d * -1
    if d >= 1:
        f = m.local_file()
        m.assign(f, (G.s[PATH] + b'moje' + StrL(G.w[U_NR]) + b'.pas')[:255])
        m.rewrite_text(f)
        m.w_ln(f)
        m.w_str(f, b'Bilanzungleichgewicht Aktiv - Passiv war '); m.w_real(f, d17, 17, -1)
        m.w_ln(f)
        m.close(f)
        U.r[0xc1b] = U.r[0xc1b] + d17
        _cp(G, 0x3ddb, U, 0xc1b)
        G.r[0x3de1] = G.r[0x3de1] + d17
        G.r[0x3de7] = G.r[0x3de7] + d17
    G.b[0x3d74] = U.b[0xcb2]


def P1_3622(m, slot, alt, cur):
    """finance of the alternative (Modellrechnung): fin.dat of company u -> G_3c30, market research
    costs (U.ae9, if U.89c) and aef (if U.89d) from the environment, departmental salaries, the copied
    LE1 finance steps; the resulting fin record (739 bytes) goes to the result buffer G_4272[alt]^;
    fin.dat is read again afterwards (G_3c30 restored)"""
    G = m.G
    G.p[0x9ed0] = (m.ds_seg, 0x457b + alt * 3263)
    G.p[0x9f20] = (m.ds_seg, REC5)
    P11_3eba(m, 0x14, G.w[U_NR])
    U = m.at(G.p[0x9ed0])
    if U.b[0x89c] != 0:
        _cp(U, 0xae9, G, 0x974d)
    else:
        U.r[0xae9] = C0
    if U.b[0x89d] != 0:
        _cp(U, 0xaef, G, 0x9753)
    else:
        U.r[0xaef] = C0
    P6_3be7(m, alt, cur)
    P5_0042(m)
    P5_0508(m)
    P5_0e06(m)
    P5_1354(m)
    P5_1a73(m)
    P5_3297(m)
    P5_3a9d(m)
    P5_3d2a(m)
    P5_40c6(m)
    P5_44a1(m)
    P5_5903(m)
    P5_5b84(m)
    m.at(G.p[0x4272 + alt * 4]).put_bytes(0, G.bytes_at(FIN, 739))
    P11_3eba(m, 0x14, G.w[U_NR])


# ======================================================================== segment 4: result window
def P4_56eb(m):
    """copy the dialog's development factors from alternative 1 to alternatives 2..4: raw material
    price factors (4d9f[k]), raw material demand factors (4db7[k]), market growth factors (4f9b[p]),
    securities rate (4ddb) and bad-debt rate (4dd5)"""
    G = m.G
    for a in range(2, 5):
        A = G.sub(a * 3263)
        for k in range(1, 5):
            A.r[0x4d9f + k * 6] = G.r[0x5a5e + k * 6]
            A.r[0x4db7 + k * 6] = G.r[0x5a76 + k * 6]
        for p in range(1, 4):
            A.r[0x4f9b + p * 6] = G.r[0x5c5a + p * 6]
        A.r[0x4ddb] = G.r[0x5a9a]
        A.r[0x4dd5] = G.r[0x5a94]


def window_setup(m):
    """computational part of the result window's constructor P4_58e5: the dialog result G_6723
    (number of alternatives), G_6729 / G_672f (alternatives), G_6735 (2 = own sales forecast);
    with an own forecast the values entered (stored in the growth factor fields of alternative 1) go
    to LG_31ef[p] and the growth factors become 100; factors are copied to all alternatives;
    fin.dat is read. Returns (number of alternatives, [alt1, alt2])."""
    G = m.G
    nalt = Trunc(G.r[0x6723])
    alts = [Trunc(G.r[0x6723 + k * 6]) for k in (1, 2)]
    own = G.r[0x6735] == R(2.0)
    G.b[0x31f2] = 1 if own else 0
    if own:
        for p in (1, 2, 3):
            G.l[0x31ef + p * 4] = Trunc(G.r[0x5c5a + p * 6])
            G.r[0x5c5a + p * 6] = C100
    P4_56eb(m)
    P11_3eba(m, 0, G.w[U_NR])
    return nalt, alts


def P4_51eb(m, slot, alt, link=0):
    """Modellrechnung of one alternative (near procedure of the result window; slot 1 or 2):
    switch the personnel working files to the alternative, personnel costs (P9_042a), production
    (P8_0eba), raw material markets (P7_1d44), machines (P8_4c14), copy results (P4_4dc7), sales
    (P6_4749), finance (P1_3622, result fin record -> G_4272[alt]^), switch back.
    (The original also draws a progress bar between the steps.)"""
    G = m.G
    L = m.frame(6)
    try:
        u = G.w[U_NR]
        L.w[-2] = G.w[ALTSEL + u * 2]
        cur = L.w[-2]
        G.w[ALTSEL + u * 2] = alt
        P3_35ca(m, cur)
        L.w[6] = alt                      # the parameter alt lives at bp+6 (P9_042a gets its address)
        P9_042a(m, m.ds_seg, L.bp + 6, m.ds_seg, L.bp - 2)
        P8_0eba(m)
        P7_1d44(m)
        P8_4c14(m)
        P4_4dc7(m, alt)
        P6_4749(m, alt, cur)
        P1_3622(m, slot, alt, cur)
        G.w[ALTSEL + u * 2] = cur
        P3_35ca(m, alt)
    finally:
        m.leave(L)


def modellrechnung(m):
    """the whole Modellrechnung as the result window runs it (P4_58e5 constructor + P4_54b4 setup):
    returns {alt: fin record bytes (739)}; the alternative records G_457b+alt*3263 hold the computed
    figures until the window is closed (P4_5beb restores them from <path><u>zwisch.mmm)"""
    G = m.G
    nalt, alts = window_setup(m)
    sel = [alts[0]] + ([alts[1]] if nalt == 2 else [])
    for a in sel:
        G.p[0x4272 + a * 4] = m.getmem(739)
    m.assign(F_ZW, G.s[PATH] + StrL(G.w[U_NR]) + b'zwisch.mmm')
    m.rewrite(F_ZW, 0xcbf)
    for a in sel:
        m.write_rec(F_ZW, G, ALT0 + a * 3263)
    m.close(F_ZW)
    for slot, a in enumerate(sel, 1):
        P4_51eb(m, slot, a)
    return {a: m.at(G.p[0x4272 + a * 4]).bytes_at(0, 739) for a in sel}


def P4_5beb(m):
    """closing the result window: the alternatives computed are restored from <path><u>zwisch.mmm
    (file erased) and the result buffers freed, i.e. the Modellrechnung leaves no trace in the decisions"""
    G = m.G
    nalt = Trunc(G.r[0x6723])
    alts = [Trunc(G.r[0x6723 + k * 6]) for k in (1, 2)]
    sel = [alts[0]] + ([alts[1]] if nalt == 2 else [])
    m.assign(F_ZW, G.s[PATH] + StrL(G.w[U_NR]) + b'zwisch.mmm')
    m.reset(F_ZW, 0xcbf)
    for a in sel:
        m.read_rec(F_ZW, G, ALT0 + a * 3263)
    m.close(F_ZW)
    m.erase(F_ZW)
