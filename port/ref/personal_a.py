"""Personnel simulation, part A: the top-level personnel step P8_9c17 and its file helpers
(segment 8).  Faithful port, see ref/__init__.py and personal_a_NOTES.md."""
from bprt import *
from . import P

NU = 0xa551          # byte : number of companies
CUR_U = 0xa54f       # int  : current company (global loop counter)
PERIOD = 0xa552      # int  : current period
PATH = 0xa56b        # string: data directory
U_PTR = 0xa768       # ^Company per company

# employee file record (95 bytes) buffer G_52a3 (persdat\MU<u>_P<n>.DAT)
EMP = 0x52a3
EMP_FILE = 0x5302    # file of 95-byte records (employee file)
EMP_FILE2 = 0x5223   # second 95-byte file (copy target)
MA_FILE = 0x5144     # file of 840-byte records (MA_P<n>.DAT: labour market / cost parameters)
MA_REC = 0x4dfc      # 840-byte buffer of MA_P<n>.DAT


def P8_0b5f(m, sseg, soff, dseg, doff):
    """copy a file of 95-byte personnel records record by record (src -> dst); nothing if src is missing"""
    src = m.at((sseg, soff)).s[0][:80]
    dst = m.at((dseg, doff)).s[0][:80]
    G = m.G
    m.assign(EMP_FILE, src)
    m.reset(EMP_FILE, 95)
    if m.ioresult() != 0:
        return
    m.assign(EMP_FILE2, dst)
    m.rewrite(EMP_FILE2, 95)
    n = sx16(m.filesize(EMP_FILE))
    for k in range(1, n + 1):
        m.seek(EMP_FILE, k - 1)
        m.read_rec(EMP_FILE, G, EMP)
        m.seek(EMP_FILE2, k - 1)
        m.write_rec(EMP_FILE2, G, EMP)
    m.close(EMP_FILE2)
    m.close(EMP_FILE)


def P8_0cb1(m, sseg, soff, dseg, doff):
    """copy the single 840-byte record of MA_P<n>.DAT to the next period's file (halt if missing)"""
    src = m.at((sseg, soff)).s[0][:80]
    dst = m.at((dseg, doff)).s[0][:80]
    G = m.G
    m.assign(MA_FILE, src)
    m.reset(MA_FILE, 840)
    if m.ioresult() != 0:
        P.P8_01f0(m)
        raise RunError(0, 'Halt')
    f = m.local_file()
    m.assign(f, dst)
    m.rewrite(f, 840)
    m.read_rec(MA_FILE, G, MA_REC)
    m.write_rec(f, G, MA_REC)
    m.close(f)
    m.close(MA_FILE)


def P8_3016(m):
    """roll the personnel files forward to the next period: MA_P<n>.DAT, A_P<n>.DAT and every
    company's MU<u>_P<n>.DAT are copied to ..._P<n+1>.DAT"""
    G = m.G
    nxt = G.w[PERIOD] + 1
    cur = G.w[PERIOD]
    L = m.frame(0x250)
    try:
        def call(fn, a, b):
            L.setstr(-0xa2, 80, a); L.setstr(-0x51, 80, b)
            fn(m, m.ds_seg, L.bp - 0xa2, m.ds_seg, L.bp - 0x51)
        call(P8_0cb1, (G.s[PATH] + b'persdat\\MA_P' + StrL(cur) + b'.DAT')[:80],
             (G.s[PATH] + b'persdat\\MA_P' + StrL(nxt) + b'.DAT')[:80])
        call(P8_0b5f, (G.s[PATH] + b'persdat\\A_P' + StrL(cur) + b'.DAT')[:80],
             (G.s[PATH] + b'persdat\\A_P' + StrL(nxt) + b'.DAT')[:80])
        n = G.b[NU]
        for u in range(1, n + 1):
            G.w[CUR_U] = u
            base = (G.s[PATH] + b'persdat\\MU' + StrL(u) + b'_P')[:80]
            call(P8_0b5f, (base + StrL(cur) + b'.DAT')[:80], (base + StrL(nxt) + b'.DAT')[:80])
    finally:
        m.leave(L)


def P8_4de8(m):
    """report total personnel cost per company; reload MA_P<n>.DAT and copy its cost tables
    (qualification codes 0..10 folded to 0..5) into the environment record"""
    G = m.G
    n = G.b[NU]
    for u in range(1, n + 1):
        G.w[CUR_U] = u
        U = m.at(G.p[U_PTR + u * 4])
        _rep(m, b'  ')
        _rep(m, b'  ')
        _rep(m, (' ΦGesamte Personalkosten des UnternehmensΦ: '.encode('cp437') + StrR(U.r[0x9fa], 17, 2))[:80])
        _rep(m, b' ')
        _rep(m, b' ')
    name = (G.s[PATH] + b'persdat\\ma_p' + StrL(G.w[PERIOD]) + b'.dat')[:80]
    m.assign(MA_FILE, name)
    m.reset(MA_FILE, 840)
    if m.ioresult() != 0:
        P.P8_01f0(m)
        return
    m.read_rec(MA_FILE, G, MA_REC)
    m.close(MA_FILE)
    L = m.frame(0x148)
    try:
        for k in range(0, 11):
            L.b[-0x145] = k
            P.P8_11bc(m, m.ds_seg, L.bp - 0x145, m.ds_seg, L.bp - 0x146)
            q_ = L.b[-0x146]
            G.r[0x9e8d + q_ * 6] = G.r[0x4f1a + k * 6]
            G.r[0x9eb1 + q_ * 6] = G.r[0x4f5c + k * 6]
            G.r[0x9ed5 + q_ * 6] = G.r[0x4f9e + k * 6]
            G.r[0x9ef9 + q_ * 6] = K(135, 0, 0x4800)
            G.r[0x9f1d + q_ * 6] = G.r[0x4ff2 + k * 6]
            G.r[0x9f41 + q_ * 6] = K(129, 0, 0)
            G.r[0x9f65 + q_ * 6] = G.r[0x4dfc + k * 6]
            G.r[0x9f89 + q_ * 6] = G.r[0x4e3e + k * 6]
    finally:
        m.leave(L)


def _rep(m, s):
    """append a line (Python bytes) to the current company's report BER_<u>.TXT via P2_11f4"""
    L = m.frame(0x100)
    try:
        L.setstr(-0x100, 255, s)
        P.P2_11f4(m, m.ds_seg, L.bp - 0x100)
    finally:
        m.leave(L)


# ---------------------------------------------------------------- small helpers of the personnel step
def P8_0265(m, sseg, soff, dseg, doff):
    """dst := src padded with blanks to 16 characters (names in report tables)"""
    s = bytearray(m.at((sseg, soff)).s[0][:80])
    n = len(s)
    if not (n >= 15):
        for k in range(n, 16):
            s = bytearray((bytes(s) + b' ')[:80])
    m.at((dseg, doff)).setstr(0, 80, bytes(s))


def P8_02f4(m, sseg, soff):
    """append a line to the personnel list PBER_<u>.TXT of the current company"""
    G = m.G
    s = m.at((sseg, soff)).s[0][:80]
    name = (G.s[PATH] + b'PBER_' + StrL(G.w[CUR_U]) + b'.TXT')[:80]
    f = m.local_file()
    m.assign(f, name)
    m.append_text(f)
    if m.ioresult() != 0:
        m.rewrite_text(f)
    m.w_str(f, s)
    m.w_ln(f)
    m.close(f)


def P8_1006(m, seg, off):
    """raise a qualification code by one step (0->1->2->3->4, 5->6->...->10); 4 and 10 stay"""
    V = m.at((seg, off))
    v = V.b[0]
    nxt = {3: 4, 2: 3, 1: 2, 0: 1, 9: 10, 8: 9, 7: 8, 6: 7, 5: 6}
    if v in nxt:
        V.b[0] = nxt[v]


def P8_0db3(m, period):
    """append the employee record G_52a3 to persdat\\A_P<period>.DAT (behind its last record)"""
    G = m.G
    name = (G.s[PATH] + b'persdat\\A_P' + StrL(sx16(period)) + b'.DAT')[:80]
    m.assign(EMP_FILE2, name)
    m.reset(EMP_FILE2, 95)
    if m.ioresult() != 0:
        P.P8_01f0(m)
        return
    n = sx16(m.filesize(EMP_FILE2))
    m.seek(EMP_FILE2, n - 1)
    tmp = View(bytearray(95))
    m.read_rec(EMP_FILE2, tmp)
    m.write_rec(EMP_FILE2, G, EMP)
    m.close(EMP_FILE2)


def P8_0ec3(m, idx, cseg, coff):
    """delete record idx (0-based) from the employee file G_5302: shift the following records down,
    truncate, and decrement the record count cnt^"""
    G = m.G
    fs = m.filesize(EMP_FILE)
    if idx < fs - 1:
        last = sx16(fs - 1)
        k = idx
        if idx + 1 <= last:
            for k in range(idx + 1, last + 1):
                m.seek(EMP_FILE, k)
                m.read_rec(EMP_FILE, G, EMP)
                m.seek(EMP_FILE, k - 1)
                m.write_rec(EMP_FILE, G, EMP)
        pos = k
    else:
        pos = idx
    m.seek(EMP_FILE, pos)
    m.truncate(EMP_FILE)
    C = m.at((cseg, coff))
    C.w[0] = C.w[0] - 1


def P8_2e99(m):
    """append every hired applicant of persdat\\BES_U<u>.DAT (records without the 'leaves' flag)
    to the next period's applicant/new-hire file A_P<n+1>.DAT"""
    G = m.G
    nxt = G.w[PERIOD] + 1
    n = G.b[NU]
    for u in range(1, n + 1):
        G.w[CUR_U] = u
        name = (G.s[PATH] + b'persdat\\BES_U' + StrL(u) + b'.DAT')[:80]
        m.assign(0x54c0, name)
        m.reset(0x54c0, 95)
        if m.ioresult() != 0:
            continue
        cnt = sx16(m.filesize(0x54c0))
        for k in range(1, cnt + 1):
            m.seek(0x54c0, k - 1)
            m.read_rec(0x54c0, G, EMP)
            if G.b[0x52d6] == 0:
                P8_0db3(m, nxt)
        m.close(0x54c0)


def P8_382f(m):
    """delete the employee files MU<u>_P<n-2>.DAT that are no longer needed (from period 2 on)"""
    G = m.G
    if not G.w[PERIOD] > 1:
        return
    n = G.b[NU]
    for u in range(1, n + 1):
        G.w[CUR_U] = u
        name = (G.s[PATH] + b'persdat\\MU' + StrL(u) + b'_P' + StrL(G.w[PERIOD] - 2) + b'.DAT')[:80]
        m.assign(EMP_FILE, name)
        m.reset(EMP_FILE, 95)
        if m.ioresult() != 0:
            continue
        m.close(EMP_FILE)
        m.erase(EMP_FILE)


# ---------------------------------------------------------------- P8_9c17: the personnel step
C_075 = K(0x80, 0, 0x4000)          # 0.75
C_1 = K(0x81, 0, 0)                 # 1.0
C_15 = K(0x81, 0, 0x4000)           # 1.5
C_2 = K(0x82, 0, 0)                 # 2.0
C_3 = K(0x82, 0, 0x4000)            # 3.0
C_100 = K(0x87, 0, 0x4800)          # 100.0
C_02 = K(0xcd7e, 0xcccc, 0x4ccc)    # 0.2
C_08 = K(0xcd80, 0xcccc, 0x4ccc)    # 0.8
C_11 = K(0xcd81, 0xcccc, 0x0ccc)    # 1.1
C_43 = K(0xab81, 0xaaaa, 0x2aaa)    # 4/3
C_199 = K(0x8581, 0x51eb, 0x7eb8)   # 1.99 (upper clamp of the satisfaction factor)
C_ZERO = K(0, 0, 0)

def _e(s):
    return s.encode('cp437')

def _s80(b):
    return bytes(b)[:80]

# frame offsets of P8_9c17 locals that are shared with the nested P8_54de or passed by address
LF_GRFILE = -0xebc     # file variable of PERSDAT\MUSTDAT\P_GR.DAT
LF_GRREC = -0xe3c      # P_GR.DAT record (0xe3a bytes), filled partly by P8_54de
LF_QUITS = -0xa4       # int[1..20] (inside the P_GR record): resignations per company
LF_SICK = -0xcc        # int[1..20] (inside the P_GR record): sick employees per company
LF_QUITP = -0xe0       # int[0..10] (inside the P_GR record): Round(G_5034[q]) resignation rate
LF_SICKP = -0xf6       # int[0..10] (inside the P_GR record): Round(G_5076[q]) sickness rate
LF_POTP = -0xfa        # int (inside the P_GR record): G_5140 labour potential production
LF_POTS = -0xf8        # int (inside the P_GR record): G_5142 labour potential sales
LF_FLAG = -0x10a9      # byte[u*11+q], u 1..20, q 0..10, set by P8_54de (P2_19cb)
LF_Q2 = -0x1242        # byte: folded qualification (P8_11bc output)
LF_Q1 = -0x1241        # byte: qualification temp for P8_1006
LF_CNT = -0x124f       # int: record count of the employee file (var parameter of P8_0ec3)
LF_S1 = -0x119d        # string[80] line buffer
LF_S2 = -0x11ee        # string[80] part buffer


def P8_9c17(m, hwnd):
    """Personnel step of 'Neue Periode': roll personnel files to the next period, run the personnel
    decisions (P8_54de), then per company: ageing/retirement, early retirement, qualification
    trials, inhouse training, short-time work, sickness, resignations/dismissals/retirements leaving
    (with severance costs), new resignations (fluctuation) and sickness draws, procurement costs,
    then the sub-steps for labour market and reports, and finally the personnel list PBER_<u>.TXT."""
    G = m.G
    L = m.frame(0x145a)
    try:
        _p9c17(m, G, L, hwnd)
    finally:
        m.leave(L)


def _name(m, L, q):
    """qualification name (P8_10ab) of q -> bytes"""
    P.P8_10ab(m, rng(q, 0, 10), m.ds_seg, L.bp + LF_S2)
    return L.s[LF_S2]

def _pname(m, L):
    """employee name padded to 16 (P8_0265 of G_52a7) -> bytes"""
    P8_0265(m, m.ds_seg, 0x52a7, m.ds_seg, L.bp + LF_S2)
    return L.s[LF_S2]

def _fold(m, L, qaddr):
    """P8_11bc: qualification code at DS:qaddr folded to 0..5 into loc_1242"""
    P.P8_11bc(m, m.ds_seg, qaddr, m.ds_seg, L.bp + LF_Q2)
    return L.b[LF_Q2]

def _pber(m, L, s):
    L.setstr(-0x1459, 255, s)
    P8_02f4(m, m.ds_seg, L.bp - 0x1459)


def _mu_open(m, G, L, u, period):
    name = _s80(G.s[PATH] + b'PERSDAT\\MU' + StrL(u) + b'_P')
    name = _s80(name + StrL(period) + b'.DAT')
    L.setstr(-0x10fb, 80, name)
    m.assign(EMP_FILE, name)
    m.reset(EMP_FILE, 95)
    if m.ioresult() != 0:
        P.P8_01f0(m, m.ds_seg, L.bp - 0x10fb)
        return False
    return True


def _seekw(m, G, k):
    m.seek(EMP_FILE, k - 1)
    m.write_rec(EMP_FILE, G, EMP)


def _p9c17(m, G, L, hwnd):
    nxt = ovf16(G.w[PERIOD] + 1)
    L.w[-0x1245] = nxt                  # read by the nested P8_54de
    for u in range(1, 21):
        for j in range(0, 11):
            L.b[LF_FLAG + u * 11 + j] = 0
    P8_3016(m)
    P.P8_54de(m, hwnd, L.bp)

    # ------------------------------------------------ part 1: per company, the employee file of period n+1
    nU = G.b[NU]
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        U = m.at(G.p[U_PTR + u * 4])
        G.w[0x3ef6 + u * 2] = 0
        f50 = C_ZERO; f56 = C_ZERO; f5c = C_ZERO
        f74 = f70 = f72 = f76 = f78 = f7a = f7c = f7e = f80 = 0
        if not _mu_open(m, G, L, u, nxt):
            return
        x = R(float(nxt)) / 4
        if x == Round(x):
            # a year is over: everybody ages; who reaches the retirement age is retired
            for t in (' ', ' 1 Jahr ist vorbei !  Das Alter der Mitarbeiter wurde erhöht !', ' ', ' ',
                      ' Es wurden pensioniert:             ', ' ', '  Q. │ PNR. │ Name                 ',
                      ' ────┼──────┼──────────────────────'):
                _rep(m, _e(t))
            G.w[0x3ef6 + u * 2] = 0
            n = sx16(m.filesize(EMP_FILE))
            for k in range(1, n + 1):
                m.seek(EMP_FILE, k - 1)
                m.read_rec(EMP_FILE, G, EMP)
                G.w[0x52a5] = G.w[0x52a5] + 1
                if G.w[0x52a5] >= G.w[0x513c]:
                    G.w[0x3ef6 + u * 2] = G.w[0x3ef6 + u * 2] + 1
                    G.b[0x52dc] = 1
                    G.w[0x52d7] = nxt
                    s = _s80(b'  ' + _name(m, L, G.sb[0x52b7]) + _e(' │ '))
                    s = _s80(s + StrL(G.w[EMP], 4) + _e(' │ '))
                    s = _s80(s + _pname(m, L))
                    _rep(m, s)
                _seekw(m, G, k)
        for t in (' ', ' ', ' Es wurden frühpensioniert:             ', ' ',
                  '  Q. │ PNR. │ Name                 ', ' ────┼──────┼──────────────────────'):
            _rep(m, _e(t))
        G.w[0x3ef6 + u * 2] = 0
        n = sx16(m.filesize(EMP_FILE))
        for k in range(1, n + 1):
            m.seek(EMP_FILE, k - 1)
            m.read_rec(EMP_FILE, G, EMP)
            if G.b[0x52dc] != 0 and G.b[0x52d6] != 0:
                G.w[0x52d7] = nxt
                s = _s80(b'  ' + _name(m, L, G.sb[0x52b7]) + _e(' │ '))
                s = _s80(s + StrL(G.w[EMP], 4) + _e(' │ '))
                s = _s80(s + _pname(m, L))
                s = _s80(s + b'   ' + StrR(G.r[0x52cf] * C_11, 10, 2))
                _rep(m, s)
            _seekw(m, G, k)

        # main pass over all employee records
        L.w[LF_CNT] = sx16(m.filesize(EMP_FILE))
        ebe = 1
        while ebe <= L.w[LF_CNT]:
            m.seek(EMP_FILE, ebe - 1)
            m.read_rec(EMP_FILE, G, EMP)
            if G.b[0x52dd] == 0 and G.w[0x52de] > 0:
                G.w[0x52de] = 0
                _seekw(m, G, ebe)
            if G.b[0x52e0] == 0 and G.b[0x52d9] == 0 and G.r[0x52fc] > 0:
                G.r[0x52fc] = C_ZERO
                _seekw(m, G, ebe)
            if G.b[0x52dd] != 0:                       # short-time work ends
                G.b[0x52dd] = 0
                f7e += 1
                _seekw(m, G, ebe)
            d7 = G.w[0x52d7]
            if G.b[0x52d9] != 0 and (nxt == d7 or d7 == 0 or d7 == 0x9c4):     # qualification
                d7 = G.w[0x52d7]
                if nxt == d7 or d7 == 0 or d7 == 0x9c4:
                    qq = G.sb[0x52b7]
                    G.r[0x52ed] = G.r[0x4dfc + qq * 6] + G.r[0x52ed]
                    f50 = G.r[0x4dfc + qq * 6] + f50
                r124d = 1
                qq = G.sb[0x52b7]
                if G.r[0x4ed8 + qq * 6] < C_100:
                    while True:
                        qq = G.sb[0x52b7]
                        if G.r[0x4ed8 + qq * 6] == 0:
                            r124d = 2
                        else:
                            qq = G.sb[0x52b7]
                            r124d = m.random((Trunc(C_100 / G.r[0x4ed8 + qq * 6]) + 1) & 0xffff)
                        if r124d > 0:
                            break
                if r124d == 1:                          # passed
                    P8_1006(m, m.ds_seg, 0x52b7)
                    G.b[0x52d9] = 0
                    G.r[0x52fc] = C_100
                    r1249 = m.random(20)
                    G.r[0x52bf] = G.r[0x52bf] - r1249
                    d7 = G.w[0x52d7]
                    if nxt == d7 or d7 == 0 or d7 == 0x9c4:
                        f72 += 1
                    q2 = _fold(m, L, 0x52b7)
                    U.w[q2 * 2 + 0x9b8] = U.w[q2 * 2 + 0x9b8] + 1
                else:                                   # failed
                    G.b[0x52d9] = 0
                    f74 += 1
                _seekw(m, G, ebe)
            if G.b[0x52da] != 0:                        # 'promotion' flag = Mindereinsatz (SP2)
                P8_1006(m, m.ds_seg, 0x52b7)
                G.b[0x52da] = 0
                m.seek(EMP_FILE, ebe - 1)
                if m.rules < 2026:
                    # RULES2026 #27: the end of a Mindereinsatz returns the person to the old level
                    # (q + 1 above) but is no promotion
                    f76 += 1
                    q2 = _fold(m, L, 0x52b7)
                    U.w[q2 * 2 + 0x9ac] = U.w[q2 * 2 + 0x9ac] + 1
                m.write_rec(EMP_FILE, G, EMP)
            if G.b[0x52db] != 0:                        # sickness ends
                G.b[0x52db] = 0
                f7c += 1
                _seekw(m, G, ebe)
                m.random(20)
            if G.b[0x52e0] != 0:                        # inhouse training
                G.r[0x52bf] = G.r[0x52fc]
                G.b[0x52e0] = 0
                _seekw(m, G, ebe)
                f80 += 1
                q2 = _fold(m, L, 0x52b7)
                U.w[q2 * 2 + 0x9b8] = U.w[q2 * 2 + 0x9b8] + 1
            gone = False      # RULES2026 #10: a deleted person ends the iteration (see below)
            if G.b[0x52d6] != 0 and nxt == G.w[0x52d7] and G.b[0x52dc] == 0:
                # resignation / dismissal takes effect: leaves for the labour market, severance
                G.r[0x52bf] = C_43 * G.r[0x52bf]
                P8_0db3(m, nxt)
                _severance(m, G, C_15)
                G.r[0x52ed] = G.r[0x52ed] + G.r[0x52cf]
                f56 = f56 + G.r[0x52cf]
                f70 += 1
                q2 = _fold(m, L, 0x52b7)
                U.w[q2 * 2 + 0x9c4] = U.w[q2 * 2 + 0x9c4] + 1
                P8_0ec3(m, ovf16(ebe - 1), m.ds_seg, L.bp + LF_CNT)
                ebe -= 1
                # after P8_0ec3 the buffer G_52a3 holds the last record of the file; in 1997 the
                # following checks look at it and can retire that person again and delete the
                # record at position ebe (someone else). 2026 skips them.
                gone = m.rules >= 2026 or m.guard != 0
            if not gone and G.b[0x52dc] != 0 and G.b[0x52d6] == 0 and nxt == G.w[0x52d7]:
                # retirement
                _severance(m, G, C_3)
                G.r[0x52ed] = G.r[0x52ed] + G.r[0x52cf]
                f5c = f5c + G.r[0x52cf]
                f78 += 1
                q2 = _fold(m, L, 0x52b7)
                U.w[q2 * 2 + 0x9d0] = U.w[q2 * 2 + 0x9d0] + 1
                P8_0ec3(m, ovf16(ebe - 1), m.ds_seg, L.bp + LF_CNT)
                ebe -= 1
                gone = m.rules >= 2026 or m.guard != 0
            if not gone and G.b[0x52dc] != 0 and G.b[0x52d6] != 0 and nxt == G.w[0x52d7]:
                # early retirement
                _severance(m, G, C_3)
                G.r[0x52cf] = G.r[0x52cf] * C_11
                G.r[0x52ed] = G.r[0x52ed] + G.r[0x52cf]
                f5c = f5c + G.r[0x52cf]
                if m.rules >= 2026:
                    f7a += 1                            # RULES2026 #10
                else:
                    f7a = f78 + 1                       # sic: counts f78+1, not f7a+1
                q2 = _fold(m, L, 0x52b7)
                U.w[q2 * 2 + 0x9d0] = U.w[q2 * 2 + 0x9d0] + 1
                P8_0ec3(m, ovf16(ebe - 1), m.ds_seg, L.bp + LF_CNT)
                ebe -= 1
            ebe += 1
        L.w[LF_SICK + u * 2] = f7c
        L.w[LF_QUITS + u * 2] = f70
        m.close(EMP_FILE)
        _rep(m, b' ')
        _rep(m, _e(' ΦQualifizierung,Inhouse Training, PensionierungΦ ... '))
        _rep(m, b' ')
        _rep(m, _s80(_e(' Qualifizierungskosten  : ') + StrR(f50, 12, 2)))
        _rep(m, _s80(_e(' Inhouse Training       : ') + StrR(U.r[0x9e2], 12, 2)))
        U.r[0x9e2] = U.r[0x9e2] + f50
        _rep(m, _s80(_e(' Kündigungskosten       : ') + StrR(f56, 12, 2)))
        _rep(m, _s80(_e(' Pensionierungskosten   : ') + StrR(f5c, 12, 2)))
        U.r[0x9e8] = f56 + f5c
        _rep(m, b' ')
        U.r[0x9fa] = (U.r[0x9e8] + U.r[0x9e2]) + U.r[0x9ee]
        for t, v in ((' Qualifizierung         bestanden     : ', f72),
                     ('                  nicht bestanden     : ', f74),
                     (' Inhouse Training                     : ', f80),
                     (' Es haben zu dieser Periode gekündigt : ', f70),
                     (' Es wurden pensioniert                : ', f78),
                     (' Es wurden frühpensioniert            : ', f7a),
                     (' In der letzten Periode waren krank   : ', f7c),
                     (' Kurzarbeit war angemeldet für        : ', f7e)):
            _rep(m, _s80(_e(t) + StrL(sx16(v), 12)))

    # ------------------------------------------------ part 2: fluctuation and sickness draws
    _rep(m, b' ')
    nU = G.b[NU]
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        if not _mu_open(m, G, L, u, nxt):
            return
        _rep(m, b' ')
        _rep(m, _e(' ΦFluktuationΦ: '))
        _rep(m, b' ')
        for j in range(0, 11):
            L.w[-0xf96 + j * 2] = 0
            L.w[-0xfac + j * 2] = 0
        _rep(m, b' ')
        _rep(m, _e('  Q. │ PNR. │ Name                │ kündigt für Periode '))
        _rep(m, _e(' ────┼──────┼─────────────────────┼─────────────────────'))
        G.w[0x3ef6 + u * 2] = 0
        G.w[0x2be4] = 0; G.w[0x2be6] = 0
        n = sx16(m.filesize(EMP_FILE))
        for k in range(1, n + 1):
            m.seek(EMP_FILE, k - 1)
            m.read_rec(EMP_FILE, G, EMP)
            while True:
                r1249 = m.random(100)
                r1249 = m.random(100)
                if r1249 > 0: break
            qq = G.sb[0x52b7]
            if G.r[0x5034 + qq * 6] == 0:
                r1249 = 0
            f = ((G.r[0x52f6] - C_1) * C_3) + C_1
            if L.b[LF_FLAG + rng(u, 1, 20) * 11 + rng(G.sb[0x52b7], 0, 10)] != 0:
                f = f - C_02
            if G.w[PERIOD] == 0:
                f = C_15
            if f < 0: f = C_ZERO
            if f > C_2: f = C_199
            qq = G.sb[0x52b7]
            lim = (((G.r[0x5034 + qq * 6] * C_08) / C_100) * (C_2 - f)) * C_100
            if r1249 < lim and G.b[0x52d6] == 0 and G.b[0x52d9] == 0 and G.b[0x52db] == 0 and \
               G.b[0x52dd] == 0 and G.b[0x52dc] == 0 and G.b[0x52da] == 0:
                G.w[0x3ef6 + u * 2] = G.w[0x3ef6 + u * 2] + 1
                G.r[0x52bf] = G.r[0x52bf] * C_075
                G.b[0x52d6] = 1
                G.r[0x52bf] = C_075 * G.r[0x52bf]
                qq = G.sb[0x52b7]
                G.w[0x52d7] = ovf16(nxt + Round(R(float(G.w[0x4e80 + qq * 2]))))
                _seekw(m, G, k)
                qq = G.sb[0x52b7]
                L.w[-0xf96 + qq * 2] = L.w[-0xf96 + qq * 2] + 1
                s = _s80(b'  ' + _name(m, L, G.sb[0x52b7]) + _e(' │ '))
                s = _s80(s + StrL(G.w[EMP], 4) + _e(' │ '))
                s = _s80(s + _pname(m, L) + _e('    │       '))
                s = _s80(s + StrL(G.w[0x52d7], 3))
                _rep(m, s)
        _rep(m, b' ')
        _rep(m, _e('  "kündigt für Periode 5" bedeutet, daß der Mitarbeiter zwar noch in'))
        _rep(m, _e('  Periode 4, jedoch nicht mehr in Periode 5 zur Verfügung steht.'))
        _rep(m, _e('  Zum Beginn der 5. Periode verläßt der Mitarbeiter das Unternehmen!'))
        _rep(m, b' ')
        _rep(m, b' ')
        t = _s80(_e('(d.h.: in der aktuellen Periode ') + StrL(ovf16(G.w[PERIOD] + 1)) + b')')
        _rep(m, (_e(' ΦKrankheitΦ in der nächsten Periode: ') + t)[:255])
        _rep(m, b' ')
        G.w[0x3ef6 + u * 2] = 0
        any_ = 0
        for j in range(0, 11):
            if G.r[0x5076 + j * 6] > 0: any_ = 1
        if any_:
            _rep(m, _e('  Q. │ PNR. │ Name                 '))
            _rep(m, _e(' ────┼──────┼──────────────────────'))
        else:
            _rep(m, _e(' In dieser Periode sind keine Mitarbeiter krank !!!'))
            _rep(m, b' ')
        G.w[0x2be4] = 0; G.w[0x2be6] = 0
        n = sx16(m.filesize(EMP_FILE))
        for k in range(1, n + 1):
            m.seek(EMP_FILE, k - 1)
            m.read_rec(EMP_FILE, G, EMP)
            while True:
                r1249 = m.random(100)
                if r1249 > 0: break
            qq = G.sb[0x52b7]
            if G.r[0x5076 + qq * 6] == 0:
                r1249 = 0
            f = ((G.r[0x52f6] - C_1) * C_3) + C_1
            if f < 0: f = C_ZERO
            if f > C_2: f = C_199
            qq = G.sb[0x52b7]
            lim = ((G.r[0x5076 + qq * 6] / C_100) * (C_2 - f)) * C_100
            if r1249 < lim and G.b[0x52db] == 0 and G.b[0x52d9] == 0 and G.b[0x52d6] == 0 and G.b[0x52dc] == 0:
                G.w[0x3ef6 + u * 2] = G.w[0x3ef6 + u * 2] + 1
                G.b[0x52db] = 1
                _seekw(m, G, k)
                qq = G.sb[0x52b7]
                L.w[-0xfac + qq * 2] = L.w[-0xfac + qq * 2] + 1
                s = _s80(b'  ' + _name(m, L, G.sb[0x52b7]) + _e(' │ '))
                s = _s80(s + StrL(G.w[EMP], 4) + _e(' │ '))
                s = _s80(s + _pname(m, L))
                _rep(m, s)
        m.close(EMP_FILE)

    _rep(m, b' ')
    P8_2e99(m)

    # ------------------------------------------------ part 3: procurement (recruiting) costs
    nU = G.b[NU]
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        U = m.at(G.p[U_PTR + u * 4])
        G.w[0x3ef6 + u * 2] = 1
        U.r[0x9dc] = C_ZERO
        for k in range(0, 6):
            U.w[k * 2 + 0x8c2] = 0
            U.w[k * 2 + 0x8ce] = 0
            U.w[k * 2 + 0x8da] = 0
        name = _s80(G.s[PATH] + b'PERSDAT\\BEN_U' + StrL(u) + b'.DAT')
        m.assign(0x54c0, name)
        m.reset(0x54c0, 95)
        if m.ioresult() == 0:
            n = sx16(m.filesize(0x54c0))
            for k in range(1, n + 1):
                m.seek(0x54c0, k - 1)
                m.read_rec(0x54c0, G, 0x5461)
                ch = G.b[0x54b3]
                qq = G.sb[0x5475]
                if ch == 0:
                    U.r[0x9dc] = U.r[0x9dc] + (G.r[0x4f1a + qq * 6] * G.w[0x5461])
                    q2 = _fold(m, L, 0x5475)
                    U.w[q2 * 2 + 0x8c2] = U.w[q2 * 2 + 0x8c2] + G.w[0x5461]
                elif ch == 1:
                    U.r[0x9dc] = U.r[0x9dc] + (G.r[0x4f5c + qq * 6] * G.w[0x5461])
                    q2 = _fold(m, L, 0x5475)
                    U.w[q2 * 2 + 0x8ce] = U.w[q2 * 2 + 0x8ce] + G.w[0x5461]
                elif ch == 2:
                    U.r[0x9dc] = U.r[0x9dc] + (G.r[0x4f9e + qq * 6] * G.w[0x5461])
                    q2 = _fold(m, L, 0x5475)
                    U.w[q2 * 2 + 0x8da] = U.w[q2 * 2 + 0x8da] + G.w[0x5461]
            m.close(0x54c0)
        _rep(m, b'  ')
        _rep(m, _e(' ΦBeschaffungΦ: '))
        _rep(m, b'  ')
        _rep(m, _s80(_e(' Beschaffungskosten  : ') + StrR(U.r[0x9dc], 12, 2)))
        U.r[0x9fa] = U.r[0x9fa] + U.r[0x9dc]

    P.P8_14ce(m)
    P.P8_2880(m)
    L.w[LF_POTP] = G.w[0x5140]
    L.w[LF_POTS] = G.w[0x5142]
    for j in range(0, 11):
        L.w[LF_QUITP + j * 2] = Round(G.r[0x5034 + j * 6])
        L.w[LF_SICKP + j * 2] = Round(G.r[0x5076 + j * 6])
    gf = (m.ds_seg, L.bp + LF_GRFILE)
    m.assign(gf, (G.s[PATH] + b'PERSDAT\\MUSTDAT\\P_GR.DAT')[:255])
    if G.w[PERIOD] == 0:
        m.rewrite(gf, 0xe3a)
        m.write_rec(gf, L, LF_GRREC)
        m.write_rec(gf, L, LF_GRREC)
        m.close(gf)
    else:
        m.reset(gf, 0xe3a)
        if m.ioresult() == 0:
            m.reset(gf, 0xe3a)
            m.seek(gf, m.filesize(gf))
            m.write_rec(gf, L, LF_GRREC)
            m.close(gf)
    P.P8_399b(m)
    P.P8_3383(m)
    P8_382f(m)
    P8_4de8(m)

    # ------------------------------------------------ part 4: environment data in the reports
    nU = G.b[NU]
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        _rep(m, _e(' ¥2. Umweltdaten¥ '))
        _rep(m, b' ')
        _rep(m, _e('                     ΦWeiterbildungskostenΦ '))
        _rep(m, _e(' ────────────────────────────────────┬─────────────────────────────'))
        for j in range(0, 11):
            s = _s80(_e(' von ') + _name(m, L, j) + _e(' nach '))
            L.b[LF_Q1] = j
            P8_1006(m, m.ds_seg, L.bp + LF_Q1)
            s = _s80(s + _name(m, L, L.sb[LF_Q1]) + _e(': [DM] '))
            s = _s80(s + StrR(G.r[0x4dfc + j * 6], 12, 2) + _e('   │   Ausfallzeit [Per.:] '))
            s = _s80(s + StrR(G.r[0x4e3e + j * 6], 4, 0))
            if j != 4 and j != 10:
                _rep(m, s)
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        _rep(m, b'    ')
        _rep(m, b'    ')
        _rep(m, _e(' Q. │ Inhouse Tr. K. ║ Personalberatungsk. │ Anzeigenwerbgsk. │ BFA-Kosten '))
        _rep(m, _e('────┼────────────────╫─────────────────────┼──────────────────┼────────────'))
        for j in range(0, 11):
            s = _s80(b' ' + _name(m, L, j) + _e(' │  '))
            s = _s80(s + StrR(G.r[0x4e96 + j * 6], 12, 2) + _e('  ║     '))
            s = _s80(s + StrR(G.r[0x4f1a + j * 6], 12, 2) + _e('    │    '))
            s = _s80(s + StrR(G.r[0x4f5c + j * 6], 12, 2) + _e('  │    '))
            s = _s80(s + StrR(G.r[0x4f9e + j * 6], 7, 2))
            _rep(m, s)
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        _rep(m, b'    ')
        _rep(m, b'    ')
        _rep(m, _e(' Q. │ ΦTarifarbeitsstundenΦ │    ΦTariflöhneΦ   │   ΦKündigungsfristΦ   '))
        _rep(m, _e('────┼─────────────────────┼─────────────────┼───────────────────'))
        for j in range(0, 5):
            s = _s80(b' ' + _name(m, L, j) + _e(' │        '))
            t = StrR(G.r[0x50b8 + j * 6], 5, 0)
            s = _s80(s + t + _e('        │ '))
            s = _s80(s + StrR(G.r[0x50fa + j * 6], 12, 2))
            s = _s80(s + _e('    │     ') + StrL(G.w[0x4e80 + j * 2], 5))
            _rep(m, s)
        _rep(m, b'    ')
        _rep(m, _e(' Q. │  ΦMindestgehaltΦ   │  ΦKündigungsfristΦ   '))
        _rep(m, _e('────┼──────────────────┼──────────────────   '))
        for j in range(5, 11):
            s = _s80(b' ' + _name(m, L, j) + _e(' │  '))
            s = _s80(s + StrR(G.r[0x50fa + j * 6], 12, 2))
            s = _s80(s + _e('    │   ') + StrL(G.w[0x4e80 + j * 2], 5))
            _rep(m, s)
        _rep(m, b' ')
        _rep(m, _e('  Eine Kündigungsfrist von 1 Periode bedeutet, daß der Mitarbeiter'))
        _rep(m, _e('  in der Periode, in welcher er kündigt bzw. gekündigt oder früh-'))
        _rep(m, _e('  pensioniert wird, noch (produktiv) zur Verfügung steht, in der'))
        _rep(m, _e('  darauffolgenden Periode jedoch nicht mehr.'))

    # ------------------------------------------------ part 5: retirement ages, labour potential, PBER list
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        _rep(m, b'    ')
        _rep(m, b'    ')
        _rep(m, _s80(_e(' Pensionierungsalter    : ') + StrL(G.w[0x513c], 2)))
        _rep(m, _s80(_e(' Frühpensionierungsalter: ') + StrL(G.w[0x513e], 2)))
        _rep(m, b' ')
        for t, a in ((' Entwicklung des Arbeitskräftepotentials (Produktion)    : ', 0x5140),
                     (' Entwicklung des Arbeitskräftepotentials (Vertrieb)      : ', 0x5142)):
            v = G.w[a]
            w = b'     gut' if v < 40 else b'sehr gut'
            if v < 25: w = b'  mittel'
            if v < 10: w = b'schlecht'
            _rep(m, _s80(_e(t) + w))
        _rep(m, b' ')
        _rep(m, b' ')
        _pber(m, L, _e(' ¥ P E R S O N A L L I S T E ¥ '))
        _pber(m, L, b' ')
        _pber(m, L, (_e(' in der vorherigen Periode (Periode ') + StrL(G.w[PERIOD]) + b') :')[:255])
        for t in (' FPXX= Frühpensionierung zu Periode XX           P= Pensionierung ',
                  ' KÜXX= Kündigung für Periode XX                 KA= Kurzarbeit',
                  ' IT= Inhouse Training     QU= Qualifizierung    KR= Krankheit',
                  '                                        │',
                  '                                        │',
                  '                                        V',
                  '      Name        │ Q. │  LG  │Stelle│      │   Löhne/Gehälter [DM] │ Kultur-',
                  '                  │    │      │      │      │ ohne  Kurzarbeit/Üstd.│ index  ',
                  ' ─────────────────┼────┼──────┼──────┼──────┼───────────────────────┼────────'):
            _pber(m, L, _e(t))
        if not _mu_open(m, G, L, u, G.w[PERIOD]):
            return
        n = sx16(m.filesize(EMP_FILE))
        for k in range(1, n + 1):
            m.seek(EMP_FILE, k - 1)
            m.read_rec(EMP_FILE, G, EMP)
            q = G.b[0x52b7]
            if q <= 4:
                _pber_line(m, G, L, 12, 4, b'\xb3 ', {0: b'Ma 1', 1: b'Ma 2', 2: b'Ma 3', 3: b'Ma 4', 8: b'*NEU'},
                           _e(' DM/Std.     │  '))
            q = G.b[0x52b7]
            if 5 <= q <= 10:
                _pber_line(m, G, L, 11, 5, _e(' │ '), {4: b'Mark', 5: b'F uE', 6: b'Vert', 7: b'Fin ', 8: b'*NEU'},
                           _e(' DM          │  '))
        m.close(EMP_FILE)
    P.P8_3d20(m)


def _pber_line(m, G, L, dpos, dcnt, sep, posnames, unit):
    s = _s80(b' ' + StrL(G.w[EMP], 4) + b' ')
    t = _pname(m, L)
    t = t[:dpos - 1] + t[dpos - 1 + dcnt:]
    s = _s80(s + t + sep)
    s = _s80(s + _name(m, L, G.sb[0x52b7]) + _e(' │ '))
    t = StrR(G.r[0x52bf], 4, 0)
    s = _s80(s + t + _e(' │ '))
    be = G.b[0x52be]
    if be in posnames: t = posnames[be]
    if G.b[0x52d6] != 0 and ovf16(G.w[PERIOD] + 1) == G.w[0x52d7]:
        t = b'*WEG'
    s = _s80(s + t + _e(' │ '))
    t = b'    '
    if G.b[0x52dc] != 0: t = b' P  '
    if G.b[0x52db] != 0: t = b' KR '
    if G.b[0x52d6] != 0:
        t = StrL(G.w[0x52d7], 2)
        t = _s80((b'FP' if G.b[0x52dc] != 0 else _e('KÜ')) + t)
    if G.b[0x52e0] != 0: t = b' IT '
    if G.b[0x52d9] != 0: t = b' QU '
    if G.b[0x52dd] != 0: t = b' KA '
    s = _s80(s + t + _e(' │ '))
    s = _s80(s + StrR(G.r[0x52b8], 9, 2) + unit)
    s = _s80(s + StrR(G.r[0x52f6] * C_100, 3, 0))
    L.setstr(LF_S1, 80, s)
    P8_02f4(m, m.ds_seg, L.bp + LF_S1)


def _severance(m, G, fac):
    """severance/retirement pay into G_52cf if not yet set: Round(wage*fac*hours) for q 0..4,
    Round(salary*fac) for q 5..10"""
    if not G.r[0x52cf] > 0 and G.b[0x52b7] <= 4:
        G.r[0x52cf] = R(float(Round((G.r[0x52b8] * fac) * R(float(G.w[0x52c5])))))
    if not G.r[0x52cf] > 0 and 5 <= G.b[0x52b7] <= 10:
        G.r[0x52cf] = R(float(Round(G.r[0x52b8] * fac)))
    if not G.r[0x52cf] > 0:
        G.r[0x52cf] = C_ZERO


def P8_3d20(m):
    """report: comparison data of the previous period (employees per company, unemployment rate)"""
    G = m.G
    nU = G.b[NU]
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        _rep(m, b' ')
        _rep(m, b' ')
        _rep(m, _e(' ΦVergleichs-Informationen der VorperiodeΦ: '))
        _rep(m, b' ')
        tot = 0
        unemp = 0
        for j in range(0, 6):
            unemp = ovf16(G.w[0x9e81 + j * 2] + unemp)
        for k in range(1, G.b[NU] + 1):
            V = m.at(G.p[U_PTR + k * 4])
            s = _s80(_e(' Mitarbeiteranzahl Unternehmen ') + StrL(k, 2) + b': ')
            s = _s80(s + StrL(V.w[0xa06], 6))
            _rep(m, s)
            tot = ovf16(V.w[0xa06] + tot)
        tot = ovf16(tot + unemp)
        _rep(m, b' ')
        s = _e(' ArbeitslosenquoteΦ               : ')
        if tot > 0:
            t = StrR((R(float(unemp)) / R(float(tot))) * 100, 4, 2)
        else:
            t = b'    0'
        _rep(m, _s80(s + t + b' %'))
        _rep(m, b'  ')


def _copy95(m, src, dst):
    L = m.frame(0xa4)
    try:
        L.setstr(-0xa2, 80, src); L.setstr(-0x51, 80, dst)
        P8_0b5f(m, m.ds_seg, L.bp - 0xa2, m.ds_seg, L.bp - 0x51)
    finally:
        m.leave(L)


def P8_3383(m):
    """prepare the decision alternatives of the next period: copy MU<u>_P<n+1>.DAT to
    TMP\\MU<u>.T1..T4 and BES_U<u>.DAT to TMP\\BESCH\\BES_U<u>.T1..T4, and empty
    TMP\\BESCH\\BEN_U<u>.T1..T4 and BEN_U<u>.DAT"""
    G = m.G
    nxt = ovf16(G.w[PERIOD] + 1)
    path = G.s[PATH]
    nU = G.b[NU]
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        a = _s80(_s80(path + b'persdat\\MU' + StrL(u) + b'_P') + StrL(nxt) + b'.DAT')
        for k in range(1, 5):
            b = _s80(_s80(path + b'persdat\\TMP\\MU' + StrL(u) + b'.T') + StrL(k))
            _copy95(m, a, b)
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        a = _s80(path + b'persdat\\BES_U' + StrL(u) + b'.DAT')
        for k in range(1, 5):
            b = _s80(_s80(path + b'persdat\\TMP\\BESCH\\BES_U' + StrL(u) + b'.T') + StrL(k))
            _copy95(m, a, b)
    for u in range(1, nU + 1):
        G.w[CUR_U] = u
        for k in range(1, 5):
            a = _s80(path + b'persdat\\BEN_U' + StrL(u))
            b = _s80(path + b'persdat\\TMP\\BESCH\\BEN_U' + StrL(u))
            a = _s80(a + b'.DAT')
            b = _s80(b + b'.T' + StrL(k))
            m.assign(0x53e1, b)
            m.rewrite(0x53e1, 95)
            m.close(0x53e1)
        m.assign(0x53e1, a)
        m.rewrite(0x53e1, 95)
        m.close(0x53e1)


C_005 = K(0xcd7c, 0xcccc, 0x4ccc)   # 0.05


def P8_002c(m, w_dx, w_bx, w_ax, dseg, doff):
    """random name from persdat\\MUSTDAT\\NAMEN.DAT (the Real parameter is unused); RNG is reseeded
    by Randomize, so in the patched test build the name is deterministic"""
    G = m.G
    name = (G.s[PATH] + b'persdat\\MUSTDAT\\NAMEN.DAT')[:255]
    f = m.local_file()
    m.assign(f, name)
    m.reset_text(f)
    cnt = 0
    while not m.eof_text(f):
        cnt += 1
        m.read_str(f, 15)
        m.readln(f)
    m.close(f)
    if m.rules < 2026:
        # RULES2026 #12: no reseeding before each name (all names of a period were equal)
        m.randomize()
    hi = cnt - 1
    if m.rules < 2026:
        m.randomize()
    while True:
        r = m.random(cnt & 0xffff)
        if r <= 1: continue
        if r >= hi: continue
        break
    m.assign(f, name)
    m.reset_text(f)
    s = b''
    for k in range(1, r + 1):
        s = m.read_str(f, 15)
        m.readln(f)
    m.close(f)
    m.at((dseg, doff)).setstr(0, 80, s)


def P8_2880(m):
    """labour market: new applicants for period n+1. Count the pool A_P<n+1>.DAT per qualification,
    then for every template in MUSTDAT\\MUSTER.DAT append Round(count*potential/100)+1 new
    applicants (wage and performance varied by up to +-5 %, random age) to A_P<n+1>.DAT"""
    G = m.G
    nxt = ovf16(G.w[PERIOD] + 1)
    L = m.frame(0x280)
    try:
        cnt = [0] * 11
        name = _s80(G.s[PATH] + b'persdat\\A_P' + StrL(nxt) + b'.DAT')
        L.setstr(-0x55, 80, name)
        m.assign(EMP_FILE2, name)
        m.reset(EMP_FILE2, 95)
        if m.ioresult() != 0:
            P.P8_01f0(m, m.ds_seg, L.bp - 0x55)
            raise RunError(0, 'Halt')
        n = sx16(m.filesize(EMP_FILE2))
        for k in range(1, n + 1):
            m.seek(EMP_FILE2, k - 1)
            m.read_rec(EMP_FILE2, G, 0x51c4)
            q = rng(G.sb[0x51d8], 0, 10)
            cnt[q] = (cnt[q] + 1) & 0xffff
        m.seek(EMP_FILE2, m.filesize(EMP_FILE2))
        new = [0] * 11
        for j in range(0, 5):
            new[j] = ovf16(Round(R(float(sx16(cnt[j]))) * (R(float(G.w[0x5140])) / C_100)) + 1)
        for j in range(5, 11):
            new[j] = ovf16(Round(R(float(sx16(cnt[j]))) * (R(float(G.w[0x5142])) / C_100)) + 1)
        name = _s80(G.s[PATH] + b'persdat\\MUSTDAT\\MUSTER.DAT')
        L.setstr(-0xa6, 80, name)
        m.assign(EMP_FILE, name)
        m.reset(EMP_FILE, 95)
        if m.ioresult() != 0:
            P.P8_01f0(m, m.ds_seg, L.bp - 0xa6)
            raise RunError(0, 'Halt')
        n = sx16(m.filesize(EMP_FILE))
        for k in range(1, n + 1):
            m.seek(EMP_FILE, k - 1)
            m.read_rec(EMP_FILE, G, EMP)
            cn = new[rng(G.sb[0x52b7], 0, 10)]
            for i in range(1, cn + 1):
                d = m.random(Round(G.r[0x52b8] * C_005) & 0xffff)
                if m.random(4) == 1:
                    d = ovf16(-d)
                G.r[0x52b8] = R(float(d)) + G.r[0x52b8]
                d = m.random(Round(G.r[0x52bf] * C_005) & 0xffff)
                if m.random(4) == 1:
                    d = ovf16(-d)
                G.r[0x52bf] = R(float(d)) + G.r[0x52bf]
                lim = 19
                while True:
                    d = m.random(65)
                    if G.sb[0x52b7] >= 9:
                        lim = 40
                    if d > lim: break
                # (dead branch in the original: q=0 and q=5 at the same time)
                G.w[0x52a5] = d
                G.b[0x52be] = 8
                G.w[0x52c7] = 0; G.w[0x52c9] = 0; G.w[0x52cb] = 0; G.w[0x52cd] = 0
                G.w[0x52f3] = 0
                G.w[EMP] = 1
                G.r[0x52f6] = C_ZERO
                G.r[0x52e1] = C_ZERO
                P8_002c(m, 0x2000, 0, 0x84, m.ds_seg, L.bp - 0x154)     # Real 10.0 (unused)
                G.setstr(0x52a7, 15, L.s[-0x154])
                G.r[0x52ed] = C_ZERO
                m.seek(EMP_FILE2, m.filesize(EMP_FILE2))
                m.write_rec(EMP_FILE2, G, EMP)
        m.close(EMP_FILE)
        m.close(EMP_FILE2)
    finally:
        m.leave(L)


def _sp_temp(m):
    return (m.G.s[PATH] + b'Persdat\\sp_temp1')[:255]


def P8_03e6(m):
    """heap sort of the 95-byte records in Persdat\\sp_temp1 (in place in the file). Key: the
    record with higher qualification (offset 0x14), at equal qualification the one with lower
    value at offset 0x1c (performance/LG), counts as 'greater'; the heap is 0-based with children
    2i and 2i+1 (as in the original)."""
    F = EMP_FILE2
    m.assign(F, _sp_temp(m))
    m.reset(F, 95)
    N = m.filesize(F)
    right = N - 1
    left = idiv(right, 2) + 1
    a = View(bytearray(95)); b = View(bytearray(95))
    x = View(bytearray(95)); y = View(bytearray(95)); z = View(bytearray(95))

    def greater(p, q):       # p 'greater than' q  (p replaces q in the heap order test)
        return p.b[0x14] > q.b[0x14] or (p.b[0x14] == q.b[0x14] and p.r[0x1c] < q.r[0x1c])

    while right > 0:
        if left > 0:
            left -= 1
            i = left
        else:
            m.seek(F, 0); m.read_rec(F, a)
            m.seek(F, right); m.read_rec(F, b)
            m.seek(F, right); m.write_rec(F, a)
            m.seek(F, 0); m.write_rec(F, b)
            right -= 1
            i = 0
        m.seek(F, i); m.read_rec(F, x)
        done = False
        while i * 2 <= right and not done:
            j = i * 2
            m.seek(F, j); m.read_rec(F, y)
            if j < right:
                m.seek(F, j + 1); m.read_rec(F, z)
                if y.b[0x14] < z.b[0x14] or (y.b[0x14] == z.b[0x14] and y.r[0x1c] > z.r[0x1c]):
                    j += 1
                    y.put_bytes(0, z.bytes_at(0, 95))
            if x.b[0x14] < y.b[0x14] or (x.b[0x14] == y.b[0x14] and x.r[0x1c] > y.r[0x1c]):
                m.seek(F, i); m.write_rec(F, y)
                i = j
            else:
                done = True
        m.seek(F, i); m.write_rec(F, x)
    m.close(F)


def P8_07bd(m, sseg, soff):
    """sort a personnel file (95-byte records) via Persdat\\sp_temp1 (P8_03e6) and write it back,
    clearing the fields at 0x2b (Real), 0x3f (Real) and 0x2a (word) of every record"""
    G = m.G
    name = m.at((sseg, soff)).s[0][:80]
    L = m.frame(0x200)
    try:
        L.setstr(-0x51, 80, name)
        m.assign(EMP_FILE2, _sp_temp(m))
        m.rewrite(EMP_FILE2, 95)
        m.close(EMP_FILE2)
        m.assign(EMP_FILE, name)
        m.reset(EMP_FILE, 95)
        if m.ioresult() == 0:
            n = sx16(m.filesize(EMP_FILE))
            for k in range(1, n + 1):
                m.seek(EMP_FILE, k - 1)
                m.read_rec(EMP_FILE, G, EMP)
                m.assign(EMP_FILE2, _s80(_sp_temp(m)))
                m.reset(EMP_FILE2, 95)
                m.seek(EMP_FILE2, m.filesize(EMP_FILE2))
                m.write_rec(EMP_FILE2, G, EMP)
                m.close(EMP_FILE2)
            m.close(EMP_FILE)
            m.erase(EMP_FILE)
        else:
            P.P8_01f0(m, m.ds_seg, L.bp - 0x51)
        P8_03e6(m)
        m.assign(EMP_FILE, name)
        m.rewrite(EMP_FILE, 95)
        m.close(EMP_FILE)
        m.assign(EMP_FILE2, _s80(_sp_temp(m)))
        m.reset(EMP_FILE2, 95)
        n = sx16(m.filesize(EMP_FILE2))
        for k in range(1, n + 1):
            m.seek(EMP_FILE2, k - 1)
            m.read_rec(EMP_FILE2, G, 0x51c4)
            G.r[0x520e] = C_ZERO
            G.r[0x5202] = C_ZERO
            G.w[0x51ee] = 0
            m.assign(EMP_FILE, name)
            m.reset(EMP_FILE, 95)
            m.seek(EMP_FILE, m.filesize(EMP_FILE))
            m.write_rec(EMP_FILE, G, 0x51c4)
            m.filesize(EMP_FILE)
            m.close(EMP_FILE)
        m.close(EMP_FILE2)
        m.erase(EMP_FILE2)
    finally:
        m.leave(L)


def P8_399b(m):
    """sort the applicant files BES_U<u>.DAT, the employee files MU<u>_P<n+1>.DAT and the labour
    pool A_P<n+1>.DAT (P8_07bd); renumber the pool records 1..N and clear their field 0x4a"""
    G = m.G
    nxt = ovf16(G.w[PERIOD] + 1)
    L = m.frame(0xa4)
    try:
        def sort(name):
            L.setstr(-0xa2, 80, name)
            P8_07bd(m, m.ds_seg, L.bp - 0xa2)
        nU = G.b[NU]
        for u in range(1, nU + 1):
            G.w[CUR_U] = u
            sort(_s80(G.s[PATH] + b'persdat\\BES_U' + StrL(u) + b'.DAT'))
        nU = G.b[NU]
        for u in range(1, nU + 1):
            G.w[CUR_U] = u
            sort(_s80(_s80(G.s[PATH] + b'persdat\\MU' + StrL(u) + b'_P') + StrL(nxt) + b'.DAT'))
        name = _s80(G.s[PATH] + b'persdat\\A_P' + StrL(nxt) + b'.DAT')
        sort(name)
        m.assign(EMP_FILE, name)
        m.reset(EMP_FILE, 95)
        G.w[CUR_U] = 0
        n = sx16(m.filesize(EMP_FILE))
        for k in range(1, n + 1):
            m.seek(EMP_FILE, k - 1)
            m.read_rec(EMP_FILE, G, EMP)
            G.r[0x52ed] = C_ZERO
            G.w[EMP] = k
            m.seek(EMP_FILE, k - 1)
            m.write_rec(EMP_FILE, G, EMP)
        m.close(EMP_FILE)
    finally:
        m.leave(L)


C_M1 = K(129, 0, 0x8000)            # -1.0
C_1E5 = K(145, 0, 0x4350)           # 100000.0
C_80 = K(135, 0, 0x2000)            # 80.0


def _del_rec(m, f, idx):
    """remove record idx (0-based) from typed file f by shifting the following ones down (G_52a3
    is used as buffer) and truncating; inline copy of the logic of P8_0ec3"""
    G = m.G
    fs = m.filesize(f)
    if idx < fs - 1:
        last = sx16(fs - 1)
        k = idx
        if idx + 1 <= last:
            for k in range(idx + 1, last + 1):
                m.seek(f, k); m.read_rec(f, G, EMP)
                m.seek(f, k - 1); m.write_rec(f, G, EMP)
        pos = k
    else:
        pos = idx
    m.seek(f, pos)
    m.truncate(f)


def P8_14ce(m):
    """recruiting: the personnel requests of all companies (BEN_U<u>.DAT, by channel 0/1/2 =
    personnel consultant / advertisement / labour office) are collected in BEN_P/A/B.TMP; then, per
    channel and qualification, the request with the highest wage-per-performance ratio is served
    first with the pool applicant (A_P<n+1>.DAT, same qualification) whose own ratio is closest to
    it (ties: closest age); the hired applicant goes to the company's BES_U<u>.DAT and leaves the pool"""
    G = m.G
    nxt = ovf16(G.w[PERIOD] + 1)
    L = m.frame(0x50d)
    try:
        apname = _s80(G.s[PATH] + b'persdat\\A_P' + StrL(nxt) + b'.DAT')
        L.setstr(-0x5b, 80, apname)
        m.assign(EMP_FILE, apname)
        m.reset(EMP_FILE, 95)
        if m.ioresult() != 0:
            P.P8_01f0(m, m.ds_seg, L.bp - 0x5b)
            raise RunError(0, 'Halt')
        n = sx16(m.filesize(EMP_FILE))
        for k in range(1, n + 1):
            m.seek(EMP_FILE, k - 1)
            m.read_rec(EMP_FILE, G, EMP)
            G.r[0x52ed] = (G.r[0x52b8] * C_100) / G.r[0x52bf]
            m.seek(EMP_FILE, k - 1)
            m.write_rec(EMP_FILE, G, EMP)
        m.close(EMP_FILE)
        nU = G.b[NU]
        for u in range(1, nU + 1):
            G.w[CUR_U] = u
            m.assign(0x54c0, _s80(G.s[PATH] + b'persdat\\BES_U' + StrL(u) + b'.DAT'))
            m.rewrite(0x54c0, 95)
            m.close(0x54c0)
        names = [_s80(G.s[PATH] + b'persdat\\BEN_P.TMP'), _s80(G.s[PATH] + b'persdat\\BEN_A.TMP'),
                 _s80(G.s[PATH] + b'persdat\\BEN_B.TMP')]
        fvs = [m.local_file(), m.local_file(), m.local_file()]
        for f, nm in zip(fvs, names):
            m.assign(f, nm)
            m.rewrite(f, 95)
            m.close(f)
        L.w[-0x248] = 100
        nU = G.b[NU]
        for u in range(1, nU + 1):
            G.w[CUR_U] = u
            U = m.at(G.p[U_PTR + u * 4])
            G.w[0x3ef6 + u * 2] = 0
            m.assign(EMP_FILE, _s80(G.s[PATH] + b'persdat\\BEN_U' + StrL(u) + b'.DAT'))
            m.reset(EMP_FILE, 95)
            if m.ioresult() != 0:
                continue
            if m.filesize(EMP_FILE) > 0:
                for t in (' ', ' ΦMitarbeiter, die sich bewerben Φ:', ' ',
                          ' Bem.: Reallohnabweichung = Lohnabweichung des sich bewerbenden Mitar-',
                          '                            beiters vom gebotenen Gehalt bereinigt um ',
                          '                            den Leistungsgrad. ',
                          '                            (jeweils Lohn/Leistungsgrad*100) ', ' ',
                          '  Q. │  Name                │    Reallohnabweichung      ',
                          ' ────┼──────────────────────┼────────────────────────────'):
                    _rep(m, _e(t))
            else:
                _rep(m, b' ')
                _rep(m, _e(' Es wurden für diese Periode keine Mitarbeiter angefordert !!!'))
                _rep(m, b' ')
            for k in range(0, 6):
                U.w[k * 2 + 0x89e] = 0
                U.w[k * 2 + 0x8aa] = 0
                U.w[k * 2 + 0x8b6] = 0
            n = sx16(m.filesize(EMP_FILE))
            for k in range(1, n + 1):
                m.seek(EMP_FILE, k - 1)
                m.read_rec(EMP_FILE, G, EMP)
                cnt = G.w[EMP]
                for i in range(1, cnt + 1):
                    G.r[0x52ed] = (G.r[0x52b8] * C_100) / G.r[0x52bf]
                    G.w[0x52de] = u
                    ch = G.b[0x52f5]
                    if ch in (0, 1, 2):
                        f = fvs[ch]
                        m.assign(f, names[ch])
                        m.reset(f, 95)
                        if m.ioresult() != 0:
                            m.rewrite(f, 95)
                        m.seek(f, m.filesize(f))
                        m.write_rec(f, G, EMP)
                        P.P8_11bc(m, m.ds_seg, 0x52b7, m.ds_seg, L.bp - 0x243)
                        q2 = L.b[-0x243]
                        off = (0x89e, 0x8aa, 0x8b6)[ch]
                        U.w[q2 * 2 + off] = U.w[q2 * 2 + off] + 1
                        m.close(f)
            m.close(EMP_FILE)

        f = fvs[0]
        for ch in (1, 2, 3):
            m.assign(f, names[ch - 1])
            m.reset(f, 95)
            if m.ioresult() != 0:
                continue
            L.b[-0x242] = 0
            while m.filesize(f) > 0:
                q = L.b[-0x242]
                notfound = 1
                best = 0
                bestv = C_M1
                n = sx16(m.filesize(f))
                for k in range(1, n + 1):
                    m.seek(f, k - 1)
                    m.read_rec(f, G, EMP)
                    if G.b[0x52b7] == L.b[-0x242] and G.r[0x52ed] > bestv:
                        notfound = 0
                        best = ovf16(k - 1)
                        bestv = G.r[0x52ed]
                if bestv >= 0:
                    m.seek(f, best)
                    m.read_rec(f, G, EMP)
                    m.assign(EMP_FILE2, apname)
                    m.reset(EMP_FILE2, 95)
                    pick = 0
                    dmin = C_1E5
                    lst = [0] * 21
                    c6 = 1
                    n = sx16(m.filesize(EMP_FILE2))
                    for k in range(1, n + 1):
                        m.seek(EMP_FILE2, k - 1)
                        m.read_rec(EMP_FILE2, G, 0x51c4)
                        if G.b[0x51d8] != G.b[0x52b7]:
                            continue
                        if abs(G.r[0x520e] - G.r[0x52ed]) < dmin:
                            pick = ovf16(k - 1)
                            c6 = 1
                            lst[c6] = pick
                            dmin = abs(G.r[0x520e] - G.r[0x52ed])
                        if abs(G.r[0x520e] - G.r[0x52ed]) == dmin:
                            c6 += 1
                            if not c6 < 21: c6 = 20
                            lst[c6] = ovf16(k - 1)
                            dmin = abs(G.r[0x520e] - G.r[0x52ed])
                    amin = C_80
                    if c6 > 1:
                        for k in range(1, c6 + 1):
                            m.seek(EMP_FILE2, lst[k])
                            m.read_rec(EMP_FILE2, G, 0x51c4)
                            ad = abs(ovf16(G.w[0x51c6] - G.w[0x52a5]))
                            if ad < amin:
                                pick = lst[k]
                                amin = R(float(ad))
                    m.close(EMP_FILE2)
                    if dmin == C_1E5:
                        _del_rec(m, f, best)
                    if dmin < C_1E5:
                        m.assign(EMP_FILE, apname)
                        m.reset(EMP_FILE, 95)
                        m.seek(EMP_FILE, pick)
                        m.read_rec(EMP_FILE, G, 0x51c4)
                        G.w[0x51c4] = 0
                        G.b[0x51f7] = 1
                        G.r[0x51d9] = G.r[0x52b8]
                        G.w[CUR_U] = Round(R(float(G.w[0x52de])))
                        P.P8_10ab(m, rng(G.sb[0x51d8], 0, 10), m.ds_seg, L.bp - 0x14e)
                        s = _s80(b'  ' + L.s[-0x14e] + _e(' │ '))
                        P8_0265(m, m.ds_seg, 0x51c8, m.ds_seg, L.bp - 0x14e)
                        s = _s80(s + L.s[-0x14e] + _e('     │          '))
                        s = _s80(s + StrR(dmin, 10, 2))
                        _rep(m, s)
                        m.assign(0x54c0, _s80(G.s[PATH] + b'persdat\\BES_U' + StrL(G.w[0x52de]) + b'.DAT'))
                        m.reset(0x54c0, 95)
                        m.seek(0x54c0, m.filesize(0x54c0))
                        m.write_rec(0x54c0, G, 0x51c4)
                        m.close(0x54c0)
                        P8_0ec3(m, pick, m.ds_seg, L.bp - 0x248)
                        m.close(EMP_FILE)
                        _del_rec(m, f, best)
                if notfound != 0:
                    if L.b[-0x242] != 4:
                        P8_1006(m, m.ds_seg, L.bp - 0x242)
                    else:
                        L.b[-0x242] = 5
            m.close(f)
    finally:
        m.leave(L)
