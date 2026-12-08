"""SP2.EXE (player program), personnel part 1: personnel window data (list line, stock table,
severance recomputation), recruiting (request list, request profile with cost, autopilot,
applicant selection and hiring), wage changes (single and percentage) and the alternative
switch of the personnel files.

Faithful port in the conventions of port/PORTING.md (memory-faithful DS at the original offsets,
Real48 arithmetic through bprt.R). UI calls (dialogs, list boxes, message boxes) are not ported;
where a procedure mixes UI and computation, the computational core is ported as a function whose
name says which part of the original it covers. Specification: spec/personal_1.md.
"""
import os
from bprt import *

# ---------------------------------------------------------------- SP2 globals (DS offsets)
COMPANY = 0x9cb3      # int  : company number of the logged-in player
PERIOD = 0x9cb6       # int  : current period
PATH = 0x9ccf         # string: data directory ('arbdat\')
ALT = 0x9fa6          # int[u]: alternative being edited (1..4), index u*2
RANDSEED = 0x31a2     # System.RandSeed in SP2 (System variables at 0x317e)

EMP = 0x4a07          # 95-byte personnel record buffer (MU<u>_P<n>.DAT), see personal_a_NOTES.md
F_EMP = 0x4a66        # file of 95-byte records: persdat\MU<u>_P<n>.DAT (kept open by the personnel window)
F_COPY = 0x4987       # second 95-byte file (copy target; BEN_U<u>.DAT in the request dialog)
F_MA = 0x48a8         # file of 840-byte records: persdat\MA_P<n>.DAT
MA = 0x4560           # MA_P record buffer (= LE1 G_4dfc); MA + x = LE1 0x4dfc + x
REQ = 0x4ae6          # request record buffer (count 0, age 2, q 0x14, wage 0x15, LG 0x1c, channel 0x52)
F_REQ = 0x4b45        # persdat\pbhelp<u>.tmp: working copy of the request list
BENBUF = 0x4928       # 95-byte buffer for BEN_U records
APP = 0x4bc5          # applicant record buffer (BES_U<u>.DAT)
F_BES = 0x4c24        # persdat\bes_u<u>.dat: applicants offered to this company
AUTO_CNT = 0x37c2     # int[1..11]: counts entered in the autopilot dialog (a0..a4, b0..b5)

# MA_P tables (Real[0..10] unless noted)
MA_QCOST = 0x4560     # qualification cost q -> q+1                 (LE1 4dfc)
MA_QDUR = 0x45a2      # duration of a qualification (periods)        (LE1 4e3e)
MA_NOTICE = 0x45e4    # int[0..10] notice period (periods)           (LE1 4e80)
MA_ITCOST = 0x45fa    # inhouse training cost per LG point           (LE1 4e96)
MA_CONSULT = 0x467e   # recruiting cost per person: consultant       (LE1 4f1a)
MA_ADVERT = 0x46c0    # recruiting cost per person: advertisement    (LE1 4f5c)
MA_BFA = 0x4702       # recruiting cost per person: labour office   (LE1 4f9e)
MA_TARIFF = 0x485e    # tariff wage (q<=4, DM/h) / minimum salary (q>=5, DM/period)  (LE1 50fa)
MA_RETIRE = 0x48a0    # int retirement age                           (LE1 513c)
MA_EARLY = 0x48a2     # int early-retirement age                     (LE1 513e)

# record field offsets (relative to the 95-byte record)
R_PNR, R_AGE, R_NAME, R_Q, R_WAGE, R_POS, R_LG, R_HOURS = 0x00, 0x02, 0x04, 0x14, 0x15, 0x1b, 0x1c, 0x22
R_SEV, R_KUE, R_GONE, R_QU, R_ME, R_KR, R_P, R_KA, R_KAH = 0x2c, 0x33, 0x34, 0x36, 0x37, 0x38, 0x39, 0x3a, 0x3b
R_IT, R_COST, R_ENTRY, R_CHAN, R_TLG = 0x3d, 0x4a, 0x50, 0x52, 0x59

C_15 = K(0x81, 0, 0x4000)            # 1.5
C_4 = K(0x83, 0, 0)                  # 4.0
C_11 = K(0xcd81, 0xcccc, 0x0ccc)     # 1.1
C_100 = K(0x87, 0, 0x4800)           # 100.0
C_1 = K(0x81, 0, 0)                  # 1.0
C_200 = K(0x88, 0, 0x4800)           # 200.0
C_999999 = K(0x94, 0xf000, 0x7423)   # 999999.0
C_M1 = K(0x81, 0, 0x8000)            # -1.0
C_10 = K(0x84, 0, 0x2000)            # 10.0
C_075 = K(0x80, 0, 0x4000)           # 0.75


def _r(n):
    """integer -> Real (exact, like the runtime's int-to-real conversion)"""
    return R(float(int(n)))


def random(m, n):
    """System.Random(n: word) on SP2's RandSeed (DS:31a2), same generator as bprt.Machine.random"""
    G = m.G
    seed = G.uw[RANDSEED] | (G.uw[RANDSEED + 2] << 16)
    seed = (seed * 0x08088405 + 1) & 0xffffffff
    G.uw[RANDSEED] = seed & 0xffff; G.uw[RANDSEED + 2] = seed >> 16
    return ((seed * (n & 0xffff)) >> 32) & 0xffff


def _filepos(m, addr):
    f = m.fv(addr)
    if m.inoutres or f.fh is None: return 0
    return f.fh.tell() // f.recsize


def _s(x, n=255):
    return bytes(x)[:n]


def _emp_name(m):
    G = m.G
    return _s(G.s[PATH] + b'persdat\\MU' + StrL(G.w[COMPANY]) + b'_P' + StrL(G.w[PERIOD]) + b'.dat', 80)


# ================================================================ personnel window (segment 10)

def P10_1cd6(m, oseg, ooff):
    """personnel window: build the file names MU<u>_P<n>.dat (G_35fa) and MA_P<n>.dat (G_364b), open the
    employee file G_4a66 (stays open while the window exists), record count -> G_4cc7"""
    G = m.G
    O = m.at((oseg, ooff))
    O.setstr(0x84, 2, StrL(G.w[COMPANY]))
    O.setstr(0x87, 2, StrL(G.w[PERIOD]))
    G.setstr(0x35fa, 80, G.s[PATH] + b'persdat\\MU' + O.s[0x84] + b'_P' + O.s[0x87] + b'.dat')
    G.setstr(0x364b, 80, G.s[PATH] + b'persdat\\MA_P' + O.s[0x87] + b'.dat')
    m.assign(F_EMP, G.s[0x35fa])
    m.reset(F_EMP, 95)
    G.l[0x4cc7] = m.filesize(F_EMP)


def P10_1de3(m, oseg, ooff):
    """read MA_P<n>.DAT (all records, the last one stays) into the MA buffer G_4560"""
    G = m.G
    m.assign(F_MA, G.s[0x364b])
    m.reset(F_MA, 840)
    if m.ioresult() != 0:
        return
    while not m.eof(F_MA):
        m.read_rec(F_MA, G, MA)
    m.close(F_MA)


def P10_1e58_core(m):
    """filling of the personnel list (P10_1e58 without the list box): for every record of the open
    employee file, set the retirement flag 'P' when age = retirement age (written back), and build the
    list line (P14_010f). Returns the list lines."""
    G = m.G
    lines = []
    k = 0
    while k < G.l[0x4cc7]:
        m.seek(F_EMP, k)
        m.read_rec(F_EMP, G, EMP)
        if G.w[MA_RETIRE] == G.w[EMP + R_AGE]:
            G.b[EMP + R_P] = 1
            m.seek(F_EMP, k)
            m.write_rec(F_EMP, G, EMP)
        lines.append(list_line(m, 255))
        k += 1
    return lines


def P10_125c(m):
    """severance recomputation over the open employee file (run when the personnel window is opened and
    ABF<u>.DAT says it has not been run in this period for the current alternative):
      base = Int(1.5*wage*hours) (q<=4) or Int(1.5*salary) (q>=5); severance := max(severance, base);
      if the person has been employed >= 4 periods (period - entry period):
        severance := Int((years) * 1.1 * severance), years = (period - entry)/4 (Real)"""
    G = m.G
    n = m.filesize(F_EMP)
    if n < 1:
        return
    for k in range(1, n + 1):
        m.seek(F_EMP, k - 1)
        m.read_rec(F_EMP, G, EMP)
        if G.b[EMP + R_Q] in (0, 1, 2, 3, 4):
            c = Int((C_15 * G.r[EMP + R_WAGE]) * _r(G.w[EMP + R_HOURS]))
        else:
            c = Int(C_15 * G.r[EMP + R_WAGE])
        if c > G.r[EMP + R_SEV]:
            G.r[EMP + R_SEV] = c
        if ovf16(G.w[PERIOD] - G.w[EMP + R_ENTRY]) >= 4:
            yrs = _r(ovf16(G.w[PERIOD] - G.w[EMP + R_ENTRY])) / C_4
            G.r[EMP + R_SEV] = Int((yrs * C_11) * G.r[EMP + R_SEV])
        m.seek(F_EMP, k - 1)
        m.write_rec(F_EMP, G, EMP)


def P10_2d57_abf(m):
    """part of the window constructor P10_2d57: ABF<u>.DAT (one record of 4 ints = the period in which
    the severance recomputation last ran, per alternative). If the entry of the current alternative is
    not the current period, it is set, the 8-byte record is written at record position alt-1 (sic: the
    file is always read at position 0, so for alternatives 2..4 the guard never takes effect) and
    P10_125c runs. Returns True if P10_125c ran."""
    G = m.G
    f = m.local_file()
    m.assign(f, _s(G.s[PATH] + b'PERSDAT\\ABF' + StrL(G.w[COMPANY]) + b'.DAT'))
    m.reset(f, 8)
    if m.ioresult() != 0:
        return None
    rec = View(bytearray(8))
    m.read_rec(f, rec)
    alt = G.w[ALT + G.w[COMPANY] * 2]
    ran = False
    if rec.w[(alt - 1) * 2] != G.w[PERIOD]:
        rec.w[(alt - 1) * 2] = G.w[PERIOD]
        m.seek(f, alt - 1)
        m.write_rec(f, rec)
        P10_125c(m)
        ran = True
    m.close(f)
    return ran


def P10_28a7_core(m, pct, sel):
    """percentage wage change (button 923, dialog P_LOHNPROZENT_DLG) applied to the marked list entries
    sel (record numbers, at most 350): wage := (pct/100 + 1) * wage, then
      q<=4 : capped at 200 DM/h, then raised to the tariff wage MA_TARIFF[q];
      q 5..10: capped at 999999 DM/period, then raised to the minimum salary MA_TARIFF[q].
    pct is -100..100 (0 after Cancel - the loop still runs and clamps the wages)."""
    G = m.G
    i = 1
    while i <= len(sel) and i <= 350:
        m.seek(F_EMP, sel[i - 1])
        m.read_rec(F_EMP, G, EMP)
        G.r[EMP + R_WAGE] = ((_r(pct) / C_100) + C_1) * G.r[EMP + R_WAGE]
        q = G.b[EMP + R_Q]
        if q <= 4:
            if G.r[EMP + R_WAGE] > C_200:
                G.r[EMP + R_WAGE] = C_200
            if not (G.r[MA_TARIFF + q * 6] <= G.r[EMP + R_WAGE]):
                G.r[EMP + R_WAGE] = G.r[MA_TARIFF + q * 6]
        elif 5 <= q <= 10:
            if G.r[EMP + R_WAGE] > C_999999:
                G.r[EMP + R_WAGE] = C_999999
            if not (G.r[MA_TARIFF + q * 6] <= G.r[EMP + R_WAGE]):
                G.r[EMP + R_WAGE] = G.r[MA_TARIFF + q * 6]
        m.seek(F_EMP, sel[i - 1])
        m.write_rec(F_EMP, G, EMP)
        i += 1


# ================================================================ data views (segments 13, 14)

_QCODE = [b'a0', b'a1', b'a2', b'a3', b'a4', b'b0', b'b1', b'b2', b'b3', b'b4', b'b5']
_POS = {0: b' Ma1 ', 1: b' Ma2 ', 2: b' Ma3 ', 3: b' Ma4 ', 4: b' Mark', 5: b' F&E ', 6: b' Vert', 7: b' Verw', 8: b' neu '}


def P14_010f(m, dseg, doff, maxlen):
    """list line of the personnel record in G_4a07 -> string at dseg:doff (max maxlen)"""
    m.at((dseg, doff)).setstr(0, maxlen, list_line(m, 255))


def list_line(m, maxlen=255):
    """P14_010f as a function: PNR(3) ' ' name(padded to 15) q-code '  ' LG(3,0) ' (' age(2) 'J)'
    position, then status texts; blank line of 73 spaces when PNR = 0"""
    G = m.G
    if G.w[EMP + R_PNR] == 0:
        return (b' ' * 73)[:maxlen]
    s = StrL(G.w[EMP + R_PNR], 3)
    t = G.s[EMP + R_NAME]
    if len(t) < 15 and len(t) + 1 <= 15:
        t = t + b' ' * (15 - len(t))
    s = _s(s + b' ' + t)
    q = G.b[EMP + R_Q]
    if q <= 10: t = _QCODE[q]           # P14_2e39 leaves the buffer unchanged for other values
    s = _s(s + t)
    t = StrR(G.r[EMP + R_LG], 3, 0)
    s = _s(s + b'  ' + t)
    t = StrL(G.w[EMP + R_AGE], 2)
    s = _s(s + b' (' + t + b'J)')
    t = _POS.get(G.b[EMP + R_POS], t)
    if q == 10: t = b' GF  '
    s = _s(s + t)
    if G.b[EMP + R_KR] != 0:
        s = _s(s + b' krank')
    else:
        if G.b[EMP + R_QU] != 0: s = _s(s + b' Qualifizierung')
        if G.b[EMP + R_IT] != 0: s = _s(s + b'Inhouse Train.')
    if G.b[EMP + R_KUE] != 0 and G.b[EMP + R_P] != 0: s = _s(s + b' Fr\xfchpensionierung')
    if G.b[EMP + R_KUE] != 0 and G.b[EMP + R_P] == 0: s = _s(s + b' Kuendigung')
    if G.b[EMP + R_P] != 0 and G.b[EMP + R_KUE] == 0: s = _s(s + b' ges. Pensionierung')
    if G.b[EMP + R_KA] != 0: s = _s(s + b' Kurzarbeit')
    if G.b[EMP + R_ME] != 0: s = _s(s + b' Mindereinsatz')
    return s[:maxlen]


def P13_32e8(m, oseg, ooff):
    """P_BESTAND_DIALOG data: counts per qualification and per status over the open employee file.
    Object fields (int): +0x26+2q head count q (q=0..10); +0x3c head count b0..b5;
    wage bands (not displayed): +0x3e w<=20, +0x42 20<w<=30, +0x46 30<w<=40, +0x4a w>40 (q<=4),
    +0x40 s<=3000, +0x44 3000<s<=7500, +0x48 7500<s<=12000, +0x4c s>12000 (q 5..10);
    per q: +0x4e+10q new hires (position 8), +0x50 KUE (resignation/dismissal), +0x52 sick,
    +0x54 qualification measure, +0x56 retirement flag."""
    G = m.G
    O = m.at((oseg, ooff))
    for i in range(1, 56):
        G.w[0x4ca7] = i
        O.w[i * 2 + 0x4c] = 0
    for i in range(1, 21):
        G.w[0x4ca7] = i
        O.w[i * 2 + 0x24] = 0
    k = 0
    q5 = 0
    m.reset(F_EMP, 95)
    last = ovf16(m.filesize(F_EMP) - 1)
    if 0 <= last:
        i = 0
        while True:
            G.w[0x4ca7] = i
            m.seek(F_EMP, k)
            m.read_rec(F_EMP, G, EMP)
            k += 1
            q = G.b[EMP + R_Q]
            if q <= 10:
                q5 = q * 5
                O.w[0x26 + q * 2] = O.w[0x26 + q * 2] + 1
            w = G.r[EMP + R_WAGE]
            if not (w > _r(20)) and q <= 4: O.w[0x3e] += 1
            if _r(20) < w and not (w > _r(30)) and q <= 4: O.w[0x42] += 1
            if _r(30) < w and not (w > _r(40)) and q <= 4: O.w[0x46] += 1
            if w > _r(40) and q <= 4: O.w[0x4a] += 1
            if w > _r(12000) and 5 <= q <= 10: O.w[0x4c] += 1
            if _r(7500) < w and not (w > _r(12000)) and 5 <= q <= 10: O.w[0x48] += 1
            if _r(3000) < w and not (w > _r(7500)) and 5 <= q <= 10: O.w[0x44] += 1
            if not (w > _r(3000)) and 5 <= q <= 10: O.w[0x40] += 1
            if G.b[EMP + R_POS] == 8: O.w[q5 * 2 + 0x4e] += 1
            if G.b[EMP + R_KUE] == 1: O.w[q5 * 2 + 0x50] += 1
            if G.b[EMP + R_KR] == 1: O.w[q5 * 2 + 0x52] += 1
            if G.b[EMP + R_QU] == 1: O.w[q5 * 2 + 0x54] += 1
            if G.b[EMP + R_P] == 1: O.w[q5 * 2 + 0x56] += 1
            if i == last: break
            i += 1
    O.w[0x3c] = O.w[0x30] + O.w[0x32] + O.w[0x34] + O.w[0x36] + O.w[0x38] + O.w[0x3a]


def bestand_table(m, oseg, ooff):
    """P13_39ca: the texts of the stock dialog (control id -> text); 0 is shown as blank"""
    O = m.at((oseg, ooff))
    out = {}
    for i in range(1, 12):
        v = StrL(O.w[i * 2 + 0x24])
        out[i + 100] = b' ' if v == b'0' else v
    for i in range(1, 12):
        for j in range(1, 6):
            v = StrL(O.w[i * 10 + j * 2 + 0x42])
            out[i + j * 11 + 100] = b' ' if v == b'0' else v
    return out


def card_wage_limits(m):
    """Kartei mode 5 (single wage change, button 922): (min, max) as stored in the dialog object:
    q<=4: (Round(tariff), 200) in DM/h; q>=5: (Round(tariff/1000), 900) in thousand DM/period"""
    G = m.G
    q = G.b[EMP + R_Q]
    if q > 4:
        return Round(G.r[MA_TARIFF + q * 6] / _r(1000)), 900
    return Round(G.r[MA_TARIFF + q * 6]), 200


def P14_0663_core(m, text, maxl):
    """OK of the personnel card in mode 5: text of edit 141 -> wage of G_4a07.
    Invalid number or unchanged value: nothing. Else capped at maxl (q<=4: 200 DM/h) or maxl*1000
    (q>=5: 900000 DM/period), then raised to the tariff wage / minimum salary."""
    G = m.G
    v, code = ValR(text)
    if code != 0: return
    if v == G.r[EMP + R_WAGE]: return
    q = G.b[EMP + R_Q]
    if q <= 4:
        if not (_r(maxl) >= v): v = _r(maxl)
    else:
        if not (_r(maxl * 1000) >= v): v = _r(maxl * 1000)
    if not (G.r[MA_TARIFF + q * 6] <= v):
        v = G.r[MA_TARIFF + q * 6]
    G.r[EMP + R_WAGE] = v


def P14_28c4_core(m, text, pos, maxl, minl):
    """scroll bar 140 / edit 141 of the card in mode 5 (P14_28c4): if the edit holds a valid number that
    differs from the wage, the wage takes it and the new scroll position is returned; otherwise the wage
    is taken from the scroll position pos (q<=4: maxl - 2*pos DM/h; q>=5: (maxl - pos)*1000 DM).
    Then: below tariff -> tariff; <= minl+1 (minl = Round(tariff) resp. Round(tariff/1000)) -> tariff.
    Returns (new scroll position or None, edit text)."""
    G = m.G
    newpos = None
    v, code = ValR(text)
    q = G.b[EMP + R_Q]
    hourly = (maxl == 200)
    if code == 0 and v != G.r[EMP + R_WAGE]:
        G.r[EMP + R_WAGE] = v
        p = Round(_r(Round(v / _r(2)))) if hourly else Round(v / _r(1000))
        newpos = (idiv(maxl, 2) - p) if hourly else (maxl - p)
    else:
        if hourly:
            G.r[EMP + R_WAGE] = _r(maxl - pos * 2)
        else:
            G.r[EMP + R_WAGE] = _r(maxl * 1000) - _r(pos * 1000)
    if not (G.r[MA_TARIFF + q * 6] <= G.r[EMP + R_WAGE]):
        G.r[EMP + R_WAGE] = G.r[MA_TARIFF + q * 6]
    if not (_r(minl + 1) < G.r[EMP + R_WAGE]):
        G.r[EMP + R_WAGE] = G.r[MA_TARIFF + q * 6]
    return newpos, StrR(G.r[EMP + R_WAGE], 9, 2)


# ================================================================ recruiting (segment 11)

def P11_1670(m, lo, hi, link):
    """random Real in lo+1 .. hi-1: repeat x := Random(hi) until x > lo"""
    while True:
        x = _r(random(m, hi))
        if not (_r(lo) >= x):
            return x


def P11_16e8(m, lo, hi, link):
    """random integer in lo+1 .. hi-1: repeat x := Random(hi) until x > lo"""
    while True:
        x = random(m, hi)
        if not (x <= lo):
            return x


_AUTO_RAND = {0: ((10, 15), (16, 22)), 1: ((12, 20), (18, 22)), 2: ((17, 28), (20, 30)), 3: ((20, 35), (25, 40)),
              4: ((30, 50), (30, 50)), 5: ((0x7d0, 0xdac), (16, 22)), 6: ((0xfa0, 0x1770), (18, 25)),
              7: ((0x1770, 0x2328), (22, 35)), 8: ((0x1d4c, 0x2710), (26, 40)), 9: ((0x2710, 0x3a98), (35, 55))}
_AUTO_RAND_OTHER = ((0x3a98, 0x61a8), (45, 65))


def P11_1740(m, q, wseg, woff, aseg, aoff, link):
    """autopilot: average wage (Real) and average age (int div) of the current staff with qualification q
    (live MU<u>_P<n>.dat); if nobody has q: random wage/age from fixed ranges per q (P11_1670/16e8)"""
    G = m.G
    q &= 0xff
    f = m.local_file()
    m.assign(f, _s(G.s[PATH] + b'PERSDat\\mu' + StrL(G.w[COMPANY]) + b'_p' + StrL(G.w[PERIOD]) + b'.dat'))
    m.reset(f, 95)
    if m.ioresult() != 0:
        m.rewrite(f, 95)
        if m.ioresult() != 0:
            return            # message 'Für die Datei ... ist nicht genug Platz auf dem Laufwerk !!!'
    m.seek(f, 0)
    rec = View(bytearray(95))
    sw = R(0.0); sa = 0; n = 0
    while not m.eof(f):
        m.read_rec(f, rec)
        if rec.b[R_Q] == q:
            sw = sw + rec.r[R_WAGE]
            sa = ovf16(sa + rec.w[R_AGE])
            n = ovf16(n + 1)
    W = m.at((wseg, woff)); A = m.at((aseg, aoff))
    if n > 0:
        W.r[0] = sw / _r(n)
        A.w[0] = idiv(sa, n)
    else:
        (wl, wh), (al, ah) = _AUTO_RAND.get(q, _AUTO_RAND_OTHER)
        W.r[0] = P11_1670(m, wl, wh, link)
        A.w[0] = P11_16e8(m, al, ah, link)
    m.close(f)


def P11_1b8c(m, idx, q, ch, link):
    """autopilot: write one request (count from the dialog, qualification q, channel ch, LG random
    81..149, wage/age from P11_1740) to pbhelp<u>.tmp; the other bytes of the buffer G_4ae6 keep the
    previous record's contents"""
    G = m.G
    L = m.link(link)
    m.at(L.p[6]).b[0x27] = 1
    G.w[REQ] = G.w[AUTO_CNT + idx * 2]
    G.b[REQ + R_Q] = q
    G.b[REQ + R_CHAN] = ch
    G.r[REQ + R_LG] = P11_1670(m, 80, 150, link)
    P11_1740(m, G.b[REQ + R_Q], m.ds_seg, link - 0x10, m.ds_seg, link - 0x12, link)
    G.w[REQ + R_AGE] = L.w[-0x12]
    G.r[REQ + R_WAGE] = L.r[-0x10]
    m.write_rec(F_REQ, G, REQ)


AUTO_TABLE = [(1, 0, 2), (2, 1, 2), (3, 2, 2), (4, 3, 1), (5, 4, 1), (6, 5, 2), (7, 6, 2), (8, 7, 1), (9, 8, 1),
              (10, 9, 0), (11, 10, 0)]     # (dialog field, qualification, channel 0 consultant/1 advert/2 BfA)


def P11_1c6a_fill(m, bp):
    """autopilot (button 103 'Autofunktion'), part after the P_B_AUTOFKT dialog (seg11:1ce8..1e0c):
    the request list pbhelp<u>.tmp is emptied and one request per qualification with a count > 0 is
    written. bp = frame of P11_1c6a ([bp+6] = dialog object)."""
    G = m.G
    m.close(F_REQ)
    m.rewrite(F_REQ, 95)
    if m.ioresult() != 0:
        return
    for idx, q, ch in AUTO_TABLE:
        if G.w[AUTO_CNT + idx * 2] > 0:
            P11_1b8c(m, idx, q, ch, bp)


def P11_1c6a(m, oseg, ooff, counts=None):
    """autopilot as a whole: the 11 counts are reset, the dialog P_B_AUTOFKT (edits 101..111 = a0..a4,
    b0..b5, all starting at 0, read with Val without checks) sets them on OK - `counts` (list of 11 ints)
    or None for Cancel; the dialog result is ignored, so Cancel empties the request list."""
    G = m.G
    for i in range(1, 12):
        G.w[AUTO_CNT + i * 2] = 0
    m.at((oseg, ooff)).b[0x27] = 0
    if counts is not None:
        for i, c in enumerate(counts, 1):
            G.w[AUTO_CNT + i * 2] = c
    L = m.frame(0x119)
    try:
        L.p[6] = (oseg, ooff)
        P11_1c6a_fill(m, L.bp)
    finally:
        m.leave(L)


def P11_23ec(m):
    """default record for 'Einfg' (insert): a0, age 20, wage 10.00, LG 100, channel 2 (BfA), count 1"""
    G = m.G
    G.b[REQ + R_Q] = 0
    G.w[REQ + R_AGE] = 20
    G.r[REQ + R_WAGE] = C_10
    G.r[REQ + R_LG] = C_100
    G.b[REQ + R_CHAN] = 2
    G.w[REQ] = 1


def P11_3128(m):
    """request profile: defaults after a change of the qualification (combo box 101): MA_P is re-read;
    age 20/30/40/50/58 by level, wage = tariff wage / minimum salary, LG 100, channel by q
    (a0,a1,a2,b0,b1 -> 2 BfA; a3,b2,b3,b4 -> 1 advertisement; a4,b5 -> 0 consultant), count 1"""
    G = m.G
    m.assign(F_MA, _s(G.s[PATH] + b'PERSDat\\ma_p' + StrL(G.w[PERIOD])[:2] + b'.dat'))
    m.reset(F_MA, 840)
    if m.ioresult() != 0:
        return          # message 'Fehler durch Datei persdat\ma_p...dat'
    m.read_rec(F_MA, G, MA)
    m.close(F_MA)
    q = G.b[REQ + R_Q]
    if q in (0, 5): G.w[REQ + R_AGE] = 20
    if q in (1, 6, 7): G.w[REQ + R_AGE] = 30
    if q in (2, 8): G.w[REQ + R_AGE] = 40
    if q in (3, 9): G.w[REQ + R_AGE] = 50
    if q in (4, 10): G.w[REQ + R_AGE] = 58
    G.r[REQ + R_WAGE] = G.r[MA_TARIFF + G.sb[REQ + R_Q] * 6]
    G.r[REQ + R_LG] = C_100
    if q in (0, 1, 2, 5, 6): G.b[REQ + R_CHAN] = 2
    if q in (3, 7, 8, 9): G.b[REQ + R_CHAN] = 1
    if q in (4, 10): G.b[REQ + R_CHAN] = 0
    G.w[REQ] = 1


def P11_32f5(m, q, ch):
    """recruiting cost per person for qualification q and channel ch from MA_P<n>:
    0 consultant, 1 advertisement, other: labour office (BfA); -1.0 if MA_P cannot be read"""
    G = m.G
    q &= 0xff
    if q > 0x7f: q -= 0x100            # cwde of the byte argument
    ch = ch & 0xff
    m.assign(F_MA, _s(G.s[PATH] + b'PERSDat\\ma_p' + StrL(G.w[PERIOD]) + b'.dat'))
    m.reset(F_MA, 840)
    if m.ioresult() != 0:
        return C_M1
    m.read_rec(F_MA, G, MA)
    m.close(F_MA)
    if ch == 0: return G.r[MA_CONSULT + q * 6]
    if ch == 1: return G.r[MA_ADVERT + q * 6]
    return G.r[MA_BFA + q * 6]


def request_cost_text(m):
    """P11_3456: text of the static 111 'Besch.kosten :' = per-person cost * count, StrR(12,2) without
    the leading blanks"""
    G = m.G
    c = P11_32f5(m, G.sb[REQ + R_Q] & 0xff, G.b[REQ + R_CHAN]) * _r(G.w[REQ])
    return StrR(c, 12, 2).lstrip(b' ')


def P11_3bef_core(m, q, ch_radio, lg, wage, age, count):
    """OK of the request profile: combo index -> q; radio buttons 108/109/110 -> channel 2/1/0 (none
    checked -> 0); edits 102 (LG), 104 (wage), 105 (age), 106 (count) read with Val, no range check
    (the result of Val is stored even on a syntax error)"""
    G = m.G
    G.b[REQ + R_Q] = q
    G.b[REQ + R_CHAN] = {108: 2, 109: 1}.get(ch_radio, 0)
    G.r[REQ + R_LG] = ValR(lg)[0]
    G.r[REQ + R_WAGE] = ValR(wage)[0]
    G.w[REQ + R_AGE] = ValL(age)[0]
    G.w[REQ] = ValL(count)[0]


def P11_22b3(m, aseg, aoff, bseg, boff):
    """sort order of requests: a before b if (q, wage, channel) of a is smaller"""
    A = m.at((aseg, aoff)); B = m.at((bseg, boff))
    if A.b[R_Q] < B.b[R_Q]: return 1
    if A.b[R_Q] > B.b[R_Q]: return 0
    if A.r[R_WAGE] < B.r[R_WAGE]: return 1
    if A.r[R_WAGE] > B.r[R_WAGE]: return 0
    if A.b[R_CHAN] < B.b[R_CHAN]: return 1
    return 0


def P11_237c(m, aseg, aoff, bseg, boff):
    """requests equal in (q, wage, channel)"""
    A = m.at((aseg, aoff)); B = m.at((bseg, boff))
    return int(A.b[R_Q] == B.b[R_Q] and A.r[R_WAGE] == B.r[R_WAGE] and A.b[R_CHAN] == B.b[R_CHAN])


def P11_243a(m):
    """sort pbhelp<u>.tmp in place (exchange sort, ascending by q, wage, channel)"""
    G = m.G
    L = m.frame(0xc8)
    try:
        m.reset(F_REQ, 95)
        n = m.filesize(F_REQ)
        last = n - 2
        if not 0 <= last: return
        for c0 in range(0, last + 1):
            m.seek(F_REQ, c0)
            m.read_rec(F_REQ, L, -0xbe)
            c8 = n - 1
            if c0 <= c8:
                for c2 in range(c0, c8 + 1):
                    m.seek(F_REQ, c2)
                    m.read_rec(F_REQ, L, -0x5f)
                    if P11_22b3(m, m.ds_seg, L.bp - 0x5f, m.ds_seg, L.bp - 0xbe):
                        m.seek(F_REQ, c2)
                        m.write_rec(F_REQ, L, -0xbe)
                        m.seek(F_REQ, c0)
                        m.write_rec(F_REQ, L, -0x5f)
                        L.put_bytes(-0xbe, L.bytes_at(-0x5f, 95))
    finally:
        m.leave(L)


def P11_2589(m, seg, off):
    """index of the first request equal (q, wage, channel) to the record at seg:off, else -1"""
    L = m.frame(0xc2)
    try:
        L.put_bytes(-0x61, m.at((seg, off)).bytes_at(0, 95))
        m.reset(F_REQ, 95)
        if m.eof(F_REQ): return 0xffff
        c = 0
        m.read_rec(F_REQ, L, -0xc0)
        while not m.eof(F_REQ) and not P11_237c(m, m.ds_seg, L.bp - 0xc0, m.ds_seg, L.bp - 0x61):
            c += 1
            m.read_rec(F_REQ, L, -0xc0)
        return c if P11_237c(m, m.ds_seg, L.bp - 0xc0, m.ds_seg, L.bp - 0x61) else 0xffff
    finally:
        m.leave(L)


def P11_2647_core(m):
    """'Einfg' (insert, cm259) after the profile dialog: the record G_4ae6 (defaults P11_23ec, edited
    in P_BESCH_ANFORDMA) is appended, the list sorted and the new position returned"""
    G = m.G
    m.reset(F_REQ, 95)
    tmp = View(bytearray(95))
    while not m.eof(F_REQ):
        m.read_rec(F_REQ, tmp)
    m.write_rec(F_REQ, G, REQ)
    P11_243a(m)
    return P11_2589(m, m.ds_seg, REQ)


def P11_206d_core(m, sel, obj=None):
    """'Entf' (delete, cm258): count of the selected request := 0, then all count-0 records are dropped
    (copy to ben2<u>.tmp, erase pbhelp, rename ben2 -> pbhelp). Returns the new selection
    (obj = dialog object, field +0x2a = selection)."""
    G = m.G
    if obj is not None: m.at(obj).w[0x2a] = sel
    m.seek(F_REQ, sel)
    m.read_rec(F_REQ, G, REQ)
    G.w[REQ] = 0
    m.seek(F_REQ, sel)
    m.write_rec(F_REQ, G, REQ)
    f = m.local_file()
    tmpname = _s(G.s[PATH] + b'PERSDat\\ben2' + StrL(G.w[COMPANY]) + b'.tmp')
    m.assign(f, tmpname)
    m.reset(F_REQ, 95)
    m.rewrite(f, 95)
    while not m.eof(F_REQ):
        m.read_rec(F_REQ, G, REQ)
        if G.w[REQ] != 0:
            m.write_rec(f, G, REQ)
    m.close(F_REQ)
    m.erase(F_REQ)
    m.close(f)
    newname = _s(G.s[PATH] + b'PERSDat\\pbhelp' + StrL(G.w[COMPANY]) + b'.tmp')
    os.rename(m.hostpath(tmpname), m.hostpath(newname))
    m.fv(f).name = newname
    m.reset(F_REQ, 95)
    n = m.filesize(F_REQ)
    sel = sel if n - 1 >= sel else n - 1
    if obj is not None: m.at(obj).w[0x2a] = sel
    return sel


def P11_273f(m, link):
    """open the request working file pbhelp<u>.tmp (G_4b45) and BEN_U<u>.DAT (G_4987), creating them"""
    G = m.G
    u = StrL(G.w[COMPANY])
    m.assign(F_REQ, _s(G.s[PATH] + b'PERSDat\\pbhelp' + u + b'.tmp'))
    m.reset(F_REQ, 95)
    if m.ioresult() != 0:
        m.rewrite(F_REQ, 95)
        if m.ioresult() != 0:
            return
    m.assign(F_COPY, _s(G.s[PATH] + b'PERSDat\\ben_u' + u + b'.dat'))
    m.reset(F_COPY, 95)
    if m.ioresult() != 0:
        m.rewrite(F_COPY, 95)
        m.ioresult()


def P11_28a4(m, link):
    """working copy := BEN_U<u>.DAT"""
    G = m.G
    m.rewrite(F_REQ, 95)
    if m.ioresult() != 0:
        return
    m.seek(F_COPY, 0)
    while not m.eof(F_COPY):
        m.read_rec(F_COPY, G, BENBUF)
        m.write_rec(F_REQ, G, BENBUF)


def P11_2fa6(m, link):
    """OK of the request list: BEN_U<u>.DAT := all working records with count <> 0, with the name
    cleared (byte 4 := 0); pbhelp<u>.tmp is erased"""
    G = m.G
    m.rewrite(F_COPY, 95)
    if m.ioresult() != 0:
        return
    m.seek(F_REQ, 0)
    while not m.eof(F_REQ):
        m.read_rec(F_REQ, G, REQ)
        G.b[REQ + 4] = 0
        if G.w[REQ] != 0:
            G.put_bytes(BENBUF, G.bytes_at(REQ, 95))
            m.write_rec(F_COPY, G, BENBUF)
    m.close(F_COPY)
    m.close(F_REQ)
    m.erase(F_REQ)


def request_line(m):
    """P11_2be7: list line of a request: '  ' q-code '      ' wage(9,2) '           ' channel
    '        ' count(4)"""
    G = m.G
    q = G.b[REQ + R_Q]
    qc = (b'a' if q < 5 else b'b') + ({0: b'0', 5: b'0', 1: b'1', 6: b'1', 2: b'2', 7: b'2', 3: b'3', 8: b'3',
                                         4: b'4', 9: b'4', 10: b'5'}.get(q, b''))
    s = b'  ' + qc
    s = s + b'      ' + StrR(G.r[REQ + R_WAGE], 9, 2)
    s = s + b'           ' + {0: b'Persber ', 1: b'Anzwerbg', 2: b'BfA     '}.get(G.b[REQ + R_CHAN], b'')
    s = s + b'        ' + StrL(G.w[REQ], 4)
    return s


# ================================================================ applicant selection (segment 12)

def P12_0538_blocked(m):
    """qualifications a0..a4 that cannot be hired: some current employee of that q is on short-time
    work (KA flag). Returns list of 11 flags (index q)."""
    G = m.G
    bl = [0] * 11
    f = m.local_file()
    m.assign(f, _s(G.s[PATH] + b'PERSDAT\\MU' + StrL(G.w[COMPANY]) + b'_P' + StrL(G.w[PERIOD]) + b'.DAT'))
    m.reset(f, 95)
    if m.ioresult() != 0:
        return bl
    rec = View(bytearray(95))
    n = m.filesize(f)
    for k in range(1, n + 1):
        m.seek(f, k - 1)
        m.read_rec(f, rec)
        if rec.b[R_Q] <= 4 and rec.b[R_KA] != 0:
            bl[rec.b[R_Q]] = 1
    m.close(f)
    return bl


def applicant_line(m):
    """P12_09e5: PNR(3) '   ' name, padded with 14-len blanks, ' ' q-code '     ' LG(3,0) ' ' wage(8,2)
    '       ' age(2) then '      ja ' (flag 0x33 = 0) or '     nein'"""
    G = m.G
    s = StrL(G.w[APP + R_PNR], 3)
    s = s + b'   ' + G.s[APP + R_NAME]
    s = s + b' ' * max(0, 14 - G.b[APP + R_NAME])
    q = G.b[APP + R_Q]
    qc = (b'a' if q < 5 else b'b') + ({0: b'0', 5: b'0', 1: b'1', 6: b'1', 2: b'2', 7: b'2', 3: b'3', 8: b'3',
                                         4: b'4', 9: b'4', 10: b'5'}.get(q, b''))
    s = s + b' ' + qc
    s = s + b'     ' + StrR(G.r[APP + R_LG], 3, 0)
    s = s + b' ' + StrR(G.r[APP + R_WAGE], 8, 2)
    s = s + b'       ' + StrL(G.w[APP + R_AGE], 2)
    s = s + (b'      ja ' if G.b[APP + R_KUE] == 0 else b'     nein')
    return s


def P12_0c6e_core(m, sel, blocked):
    """double click on an applicant: hire flag toggled (0 'ja' <-> 1 'nein') and written back at once,
    unless his qualification is blocked (warning P_BESCH_WARNUNG). Returns True if toggled."""
    G = m.G
    if m.filesize(F_BES) <= 0: return False
    m.seek(F_BES, sel)
    m.read_rec(F_BES, G, APP)
    if blocked[G.b[APP + R_Q]] if G.b[APP + R_Q] < len(blocked) else 0:
        return False
    G.b[APP + R_KUE] = 1 if G.b[APP + R_KUE] == 0 else 0
    m.seek(F_BES, sel)
    m.write_rec(F_BES, G, APP)
    return True


def P12_035b_core(m):
    """'keine(n) einstellen': all flags := 1 (nein), written back"""
    G = m.G
    m.seek(F_BES, 0)
    while not m.eof(F_BES):
        m.read_rec(F_BES, G, APP)
        if G.b[APP + R_KUE] == 0:
            G.b[APP + R_KUE] = 1
            m.seek(F_BES, _filepos(m, F_BES) - 1)
            m.write_rec(F_BES, G, APP)


def P12_040f_core(m, blocked):
    """'alle einstellen': all flags := 0 (ja) except blocked qualifications (one warning)"""
    G = m.G
    warned = 0
    m.seek(F_BES, 0)
    while not m.eof(F_BES):
        m.read_rec(F_BES, G, APP)
        if blocked[G.b[APP + R_Q]]:
            warned = 1
        elif G.b[APP + R_KUE] != 0:
            G.b[APP + R_KUE] = 0
            m.seek(F_BES, _filepos(m, F_BES) - 1)
            m.write_rec(F_BES, G, APP)
    return warned


def P12_0f5a(m, link):
    """keep only the BES_U records with PNR = 0 (via the scratch file ueber<u>.pdt in the current
    directory); BES_U is reopened afterwards"""
    L = m.link(link)
    f = m.local_file()
    m.assign(f, _s(b'ueber' + L.s[-0x2e3] + b'.pdt', 79))
    m.rewrite(f, 95)
    m.seek(F_BES, 0)
    while not m.eof(F_BES):
        m.read_rec(F_BES, L, -0xe1)
        if L.w[-0xe1] == 0:
            m.write_rec(f, L, -0xe1)
    m.close(F_BES)
    m.close(f)
    m.reset(f, 95)
    m.rewrite(F_BES, 95)
    while not m.eof(f):
        m.read_rec(f, L, -0xe1)
        m.write_rec(F_BES, L, -0xe1)
    m.close(f)
    m.erase(f)
    m.close(F_BES)
    m.reset(F_BES, 95)


def P12_1101(m, oseg, ooff):
    """hiring (OK of P_BESCH_AUSWAHL after 'Speichern ?' = Yes): applicants flagged 'ja' get the next
    personnel numbers (after the highest PNR of the live MU file), are appended to MU<u>_P<n>.DAT with
    position 8 ('neu') and entry period := current period, and are removed from BES_U<u>.DAT; the
    others stay there with PNR 0"""
    G = m.G
    L = m.frame(0x3e3)
    try:
        L.setstr(-0x2e3, 255, StrL(G.w[COMPANY]))
        L.setstr(-0x1e3, 255, StrL(G.w[PERIOD]))
        name = _s(G.s[PATH] + b'persdat\\mu' + L.s[-0x2e3] + b'_p' + L.s[-0x1e3] + b'.dat')
        L.setstr(-0x3e3, 255, name)
        f = m.local_file()
        m.assign(f, name[:79])
        m.reset(f, 95)
        if m.ioresult() != 0:
            m.rewrite(f, 95)
            if m.ioresult() != 0:
                return
        P12_0f5a(m, L.bp)
        mx = 0
        m.seek(f, 0)
        while not m.eof(f):
            m.read_rec(f, L, -0xe1)
            if L.w[-0xe1] > mx:
                mx = L.w[-0xe1]
        m.seek(F_BES, 0)
        while not m.eof(F_BES):
            m.read_rec(F_BES, G, APP)
            if G.b[APP + R_KUE] == 0:
                mx = ovf16(mx + 1)
                G.w[APP + R_PNR] = mx
            else:
                G.w[APP + R_PNR] = 0
            m.seek(F_BES, _filepos(m, F_BES) - 1)
            m.write_rec(F_BES, G, APP)
        m.seek(F_BES, 0)
        m.seek(f, m.filesize(f))
        while not m.eof(F_BES):
            m.read_rec(F_BES, G, APP)
            if G.b[APP + R_KUE] == 0:
                G.b[APP + R_POS] = 8
                G.w[APP + R_ENTRY] = G.w[PERIOD]
                m.write_rec(f, G, APP)
        m.close(f)
        P12_0f5a(m, L.bp)
    finally:
        m.leave(L)


# ================================================================ alternatives (segment 3)

def P3_33fa(m, sseg, soff, dseg, doff):
    """copy a file of 95-byte records (src -> dst) through G_4a66/G_4987; nothing if src is missing"""
    G = m.G
    src = m.at((sseg, soff)).s[0][:80]
    dst = m.at((dseg, doff)).s[0][:80]
    m.assign(F_EMP, src)
    m.reset(F_EMP, 95)
    if m.ioresult() != 0:
        return
    m.assign(F_COPY, dst)
    m.rewrite(F_COPY, 95)
    n = m.filesize(F_EMP) & 0xffff
    n = sx16(n)
    for k in range(1, n + 1):
        m.seek(F_EMP, k - 1)
        m.read_rec(F_EMP, G, EMP)
        m.seek(F_COPY, k - 1)
        m.write_rec(F_COPY, G, EMP)
    m.close(F_COPY)
    m.close(F_EMP)


def P3_35ca(m, alt):
    """personnel files on an alternative switch/copy: the live files of company u (MU<u>_P<n>.DAT,
    BES_U<u>.DAT, BEN_U<u>.DAT) are saved as TMP\\MU<u>.T<alt>, TMP\\BESCH\\BES_U<u>.T<alt>,
    TMP\\BESCH\\BEN_U<u>.T<alt>, then the copies of the current alternative G_9fa6[u] are loaded
    into the live files (a missing copy leaves the live file unchanged)"""
    G = m.G
    L = m.frame(0x1f5)
    try:
        u = StrL(G.w[COMPANY])
        G.w[0x4ca5] = alt
        cur = StrL(G.w[ALT + G.w[COMPANY] * 2])
        for live, tmp in ((b'persdat\\MU' + u + b'_P' + StrL(G.w[PERIOD]) + b'.DAT', b'PERSDAT\\TMP\\MU' + u + b'.T'),
                          (b'PERSDAT\\BES_U' + u + b'.DAT', b'PERSDAT\\TMP\\BESCH\\BES_U' + u + b'.T'),
                          (b'PERSDAT\\BEN_U' + u + b'.DAT', b'PERSDAT\\TMP\\BESCH\\BEN_U' + u + b'.T')):
            L.setstr(-0xa4, 80, G.s[PATH] + live)
            L.setstr(-0xf5, 80, G.s[PATH] + tmp + StrL(G.w[0x4ca5]))
            P3_33fa(m, m.ds_seg, L.bp - 0xa4, m.ds_seg, L.bp - 0xf5)
            L.setstr(-0xf5, 80, G.s[PATH] + tmp + cur)
            P3_33fa(m, m.ds_seg, L.bp - 0xf5, m.ds_seg, L.bp - 0xa4)
    finally:
        m.leave(L)
