"""SP2.EXE sales area (Absatz): Python port of the computational parts.

Spec: $S/spec/absatz.md.  Verified against the original in the emulator by sp2ref/test_absatz.py.

Contents
  1. Market research report (Marktforschungsbericht, menu 506): the data preparation done when the
     report window opens (P17_0e73 with its nested P17_01a5 / P17_0a4d).  Input is one record of
     `arbdat\\greennam.<u>` (0x2a84 bytes, written by the leader in P15_30cc, layout in
     ref/abschluss_NOTES.md) plus the raw-material market volumes of the environment record.
     Output are the three heap tables the paint routine P17_18d5 displays, in their original byte
     layout (so they can be compared byte for byte), plus the "Cannes" winner.
  2. Pie-chart budget windows (Kommunikations-, Distributions-, Produktpolitik; menu 501/502/503):
     the geometry <-> budget conversion (P18_006a, P18_00e9, P18_01a6), the constructor's initial
     scaling (P18_1bbb), the drag handlers (P18_1463: resize = budget, the two boundary handles =
     media split) and the OK write-back (P18_236a).  Opening such a window and pressing OK
     re-quantises every budget to the pixel grid; budget_after_ok() gives the resulting DM value.
  3. Preispolitik dialog (menu 504): the upper bound of the planned-sales edit (P16_2ff3).

All Real arithmetic is exact Real48 (r48.R).  Sqrt, Sin and Cos are bit-exact ports of the System
unit routines (sqrt48, sin48, cos48; bprt.Sqrt is NOT exact).  radd_bp() reproduces the System
RAdd cut-off that r48.radd lacks (operands whose exponents differ by >= 41).
"""
import os, sys, struct, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from r48 import R, q, to_bytes, from_bytes
from bprt import Round, Trunc, K

GREEN_RS = 0x2a84
C999 = K(138, 0, 0x79c0)          # 999.0, end marker of the product rows in the bar-chart table
C1000 = R(1000.0)
C100 = R(100.0)

# ------------------------------------------------------------------------------------- helpers
class Buf:
    """little typed view on a bytearray (offsets may be negative relative to a base)"""
    def __init__(s, data, base=0): s.d = data; s.base = base
    def r(s, o): o += s.base; return from_bytes(bytes(s.d[o:o + 6]))
    def setr(s, o, v): o += s.base; s.d[o:o + 6] = to_bytes(q(v))
    def l(s, o): o += s.base; return struct.unpack_from('<i', s.d, o)[0]
    def w(s, o): o += s.base; return struct.unpack_from('<h', s.d, o)[0]
    def b(s, o): return s.d[o + s.base]
    def cp(s, o, src, so, n=6): o += s.base; so += src.base; s.d[o:o + n] = src.d[so:so + n]
    def zero(s, o, n=6): o += s.base; s.d[o:o + n] = bytes(n)


def read_greennam(gamedir_arbdat, company, period):
    """P11_3d45: record number `period` (0-based Seek) of `<path>greennam.<company>`; the game master
    (company 0) reads greennam.0.  Returns the 0x2a84-byte record or None if the file cannot be opened
    (original: message 'Der Dateizugriff ist momentan nicht moeglich ...' and no report)."""
    name = None
    for f in os.listdir(gamedir_arbdat):
        if f.lower() == ('greennam.%d' % company): name = os.path.join(gamedir_arbdat, f)
    if name is None: return None
    with open(name, 'rb') as fh:
        fh.seek(period * GREEN_RS)
        rec = fh.read(GREEN_RS)
    if len(rec) != GREEN_RS:
        raise EOFError('runtime error 100 (read beyond end of greennam)')
    return rec


# ===================================================================== 1. market research report
# Heap tables (sizes as allocated by P17_0044):
#   T1 = G_3a9a^ (0x960): bar charts, [page 1..4][company 1..20][slot 0..4] of Real,
#        offset page*600 + u*30 + slot*6 - 0x276; slots 0..2 = products A..C, slot 3 = 999 marker.
#        page 1 production, 2 product policy (R&D), 3 distribution, 4 communication expenses,
#        each converted to the percentage of the company's own total over its three products.
#   T2 = G_3a9e^ (0xbd0): tables, [page 1..6][row 1..7][col 1..3][slot 1..4] of Real,
#        offset page*504 + row*72 + col*24 + slot*6 - 0x25e, company u -> row (u-1) mod 7 + 1,
#        col (u-1) div 7 + 1.  page 1 price, 2 market share (%), 3 sales (units),
#        4 revenue TDM (slot 4 = sum), 5 staff (slot 2 qualification group "A" = sum of five
#        head counts, slot 3 group "B"), 6 profit (slot 1 cumulative, 2 current period, 3 revenue TDM).
#   T3 = G_3aa2^ (0xc30): [company 1..20] of 156-byte record: raw material info and key figures.

T1_SIZE, T2_SIZE, T3_SIZE = 0x960, 0xbd0, 0xc30


def t1_off(page, u, slot): return page * 600 + u * 30 + slot * 6 - 0x276
def t2_off(page, u, slot):
    row = (u - 1) % 7 + 1; col = (u - 1) // 7 + 1
    return page * 504 + row * 72 + col * 24 + slot * 6 - 0x25e


def mafo_tables(green, n_companies, rm_volume, t1=None, t2=None, t3=None):
    """Port of P17_0e73 (after the record has been read) incl. near P17_01a5 and P17_0a4d.

    green       : greennam record (bytes, 0x2a84)
    n_companies : G_9cb5 (number of companies)
    rm_volume   : the four Reals G_94e1+32k (env +0xec+32k: raw material market volume, k=1..4)
    t1, t2, t3  : optional bytearrays with the previous heap contents (the original only writes
                  the cells listed below; untouched cells keep their old contents)
    returns (t1, t2, t3, cannes_winner)
    """
    Gr = Buf(bytearray(green))
    T1 = Buf(t1 if t1 is not None else bytearray(T1_SIZE))
    T2 = Buf(t2 if t2 is not None else bytearray(T2_SIZE))
    T3 = Buf(t3 if t3 is not None else bytearray(T3_SIZE))
    n = n_companies
    # --- bar-chart table: raw values per company and product, then a 999 end marker
    for u in range(1, n + 1):
        for p in range(1, 4):
            b = u * 30 + p * 6
            T1.setr(b - 0x24, R(Gr.l(u * 12 + p * 4 + 0x1ea4)))   # production (longint -> Real)
            T1.cp(b + 0x234, Gr, u * 18 + p * 6 + 0x2b8)          # product policy (R&D) expense
            T1.cp(b + 0x48c, Gr, u * 18 + p * 6 + 0xf60)          # distribution expense
            T1.cp(b + 0x6e4, Gr, u * 18 + p * 6 + 0x858)          # communication expense
        for k in range(1, 5):
            T1.setr(k * 600 + u * 30 - 0x264, C999)
    # --- normalise each company's row to percent of its own total
    for k in range(1, 5):
        for u in range(1, n + 1):
            j = 0; s = R(0.0)
            while True:
                v = T1.r(k * 600 + u * 30 + j * 6 - 0x276)
                if v != C999: s = v + s
                j += 1
                if T1.r(k * 600 + u * 30 + j * 6 - 0x27c) == C999 or j == 100: break
            j = 0
            while True:
                o = k * 600 + u * 30 + j * 6 - 0x276
                v = T1.r(o)
                if v == C999: break
                if s != 0: T1.setr(o, (v / s) * C100)
                else: T1.zero(o)
                j += 1
    # --- Cannes award: last company whose flag byte is set
    cannes = 0
    for u in range(1, n + 1):
        if Gr.b(u + 0x16f7) != 0: cannes = u
    # --- P17_01a5: tables
    for t in range(1, n + 1):
        c = ((t - 1) // 7) + 1; r = ((t - 1) % 7) + 1
        base = r * 72 + c * 24
        T2.zero(base + 0x59a)
        for p in range(1, 4):
            T2.cp(base + p * 6 + 0x192, Gr, t * 18 + p * 6 + 0x24cc)     # market share % (fin.dat 45ce)
            T2.cp(base + p * 6 + 0x38a, Gr, t * 18 + p * 6 + 0x150)      # sales quantity
            price = Gr.r(t * 18 + p * 6 - 0x18); qty = Gr.r(t * 18 + p * 6 + 0x150)
            T2.setr(base + p * 6 + 0x582, R(Round((price * qty) / C1000)))   # revenue TDM
            T2.setr(base + 0x59a, T2.r(base + 0x59a) + T2.r(base + p * 6 + 0x582))
            T2.cp(base + p * 6 - 0x66, Gr, t * 18 + p * 6 - 0x18)       # price
        T2.zero(base + 0x780)
        h = t * 36 + 0x16e8
        T2.setr(base + 0x786, (((Gr.r(h) + Gr.r(h + 6)) + Gr.r(h + 12)) + Gr.r(h + 18)) + Gr.r(h + 24))
        T2.cp(base + 0x78c, Gr, t * 36 + 0x1706)
        T2.zero(base + 0x792)
        T2.setr(base + 0x978, Gr.r(t * 6 + 0x2916) / C1000)
        T2.setr(base + 0x97e, Gr.r(t * 6 + 0x298e) / C1000)
        T2.setr(base + 0x984, Gr.r(t * 6 + 0x2a06) / C1000)
        for o in (0x98a, 0x1aa, 0x3a2, -0x4e):
            T2.zero(base + o)
    # --- P17_0a4d: raw material info and key figures per company
    for u in range(1, n + 1):
        e = (u - 1) * 156
        for k in range(1, 5):
            T3.setr(e + k * 6 - 6, q(rm_volume[k - 1]) / C1000)
            T3.setr(e + k * 6 + 0x12, R(Gr.l(u * 56 + k * 14 + 0x1a18)) / C1000)
            T3.cp(e + k * 6 + 0x2a, Gr, k * 6 + 0x235e)
            T3.cp(e + k * 6 + 0x42, Gr, u * 24 + k * 6 + 0x2166)
            T3.cp(e + k * 6 + 0x5a, Gr, u * 24 + k * 6 + 0x1f86)
        for i, o in enumerate((0x2646, 0x26be, 0x2736, 0x27ae, 0x2826, 0x289e)):
            T3.cp(e + 0x78 + i * 6, Gr, u * 6 + o)
    return T1.d, T2.d, T3.d, cannes


def mafo_report(green, n_companies, rm_volume, company):
    """Readable form of the report (what each page shows).  `company` = viewer for pages 11/12
    (the game master picks one in the combo box)."""
    t1, t2, t3, cannes = mafo_tables(green, n_companies, rm_volume)
    T1, T2, T3 = Buf(t1), Buf(t2), Buf(t3)
    rep = {'cannes_winner': cannes}
    for k, name in ((1, 'production_mix_pct'), (2, 'product_policy_mix_pct'),
                    (3, 'distribution_mix_pct'), (4, 'communication_mix_pct')):
        rep[name] = {u: [float(T1.r(t1_off(k, u, s))) for s in range(3)] for u in range(1, n_companies + 1)}
    for k, name in ((1, 'price'), (2, 'market_share_pct'), (3, 'sales_units'), (4, 'revenue_tdm'),
                    (5, 'staff'), (6, 'profit_tdm')):
        rep[name] = {u: [float(T2.r(t2_off(k, u, s))) for s in range(1, 5)] for u in range(1, n_companies + 1)}
    e = (company - 1) * 156
    rep['raw_material'] = {
        'market_volume_1000': [float(T3.r(e + k * 6 - 6)) for k in range(1, 5)],
        'ordered_1000': [float(T3.r(e + k * 6 + 0x12)) for k in range(1, 5)],
        'price_deviation_pct': [float(T3.r(e + k * 6 + 0x42)) for k in range(1, 5)],
        'share_of_volume_pct': [float(T3.r(e + k * 6 + 0x5a)) for k in range(1, 5)],
    }
    rep['key_figures'] = dict(zip(('GK-Rentabilitaet', 'Umsatzrentabilitaet', 'EK-Rentabilitaet',
                                   'Liquiditaet', 'ROI', 'Verschuldungsgrad'),
                                  [float(T3.r(e + 0x78 + i * 6)) for i in range(6)]))
    return rep


# ===================================================================== 2. pie-chart budget windows
# Object fields of the window (VMT 0x2574, created by P18_1bbb):
#   obj+0x1e9 int handle tolerance 10 px, +0x1eb int max diameter 150 px, +0x1ed Real reference budget
#   (TDM, the budget drawn with diameter 150), +0x1f3 Real cap 300.0, +0x1fb Real scale,
#   +0x205 cursor, +0x207 byte button down, +0x208 int handle (1, 2 split boundaries, 3 resize arrow),
#   +0x20a int pie (1..3), +0x20c/0x210/0x214/0x218 far pointers to the budget Real (product A, the
#   others at +6/+12) and to the three split words (product A, the others at +2/+4).
#   Pie record p (obj + p*72 - 3, 72 bytes): +0 x, +2 y, +4 w, +6 h (diameter, int), +8 Longint centre x,
#   +0xc Longint centre y, +0x10 Real rx, +0x16 Real ry, +0x1c/+0x1e/+0x20 handle x (k=1..3, at +0x1a+2k),
#   +0x22.. handle y (+0x20+2k), +0x28 Real budget TDM, +0x2e/+0x34/+0x3a Real split % s1/s2/s3,
#   +0x40..+0x46 hit rectangle (x-30, y-30, x+180, y+180).  Pies at x = 50, 230, 410, y = 160.
C_PI_1 = R(3.1415000000015425)          # pi as used for area <-> diameter ("3.1415")
C_PI_2 = R(3.1415926535883045)          # pi as used for the angles
C_150, C_TOL = 150, 10                   # obj+0x1eb max diameter (px), obj+0x1e9 handle tolerance (px)
C_MAXREF = K(137, 0, 0x1600)             # 300.0 TDM: cap of the reference budget (obj+0x1f3)
C_MINREF = K(133, 0, 0x5800)             # 27.0 TDM: reference used when all budgets are < 40 TDM
C_1_5 = R(1.5)
C_1_1 = R(1.1000000000003638)
PIE_X = (50, 230, 410); PIE_Y = 160


def sqrt48(a):
    """System Sqrt (SP2 seg22:1936 = LE1 seg24:190c), bit-exact: Newton iteration in Real48.
    x0 = a with its exponent halved; x' = (a/x + x)/2 (halving = exponent byte - 1) until the
    exponent of (x' - x) drops below exp(x0) - 20; result x'."""
    a = q(a)
    if a == 0: return R(0.0)
    if a < 0: raise ValueError('runtime error 207')
    ba = bytearray(to_bytes(a))
    cl = (ba[0] + 0x80) & 0xff
    cl = ((cl - 0x100 if cl & 0x80 else cl) >> 1) & 0xff
    cl = (cl + 0x80) & 0xff
    target = (cl - 0x14) & 0xff
    bx = bytearray(ba); bx[0] = cl
    x = from_bytes(bytes(bx))
    while True:
        t = (a / x) + x
        bt = bytearray(to_bytes(t))
        bt[0] = (bt[0] - 1) & 0xff
        t = from_bytes(bytes(bt)) if bt[0] else R(0.0)
        d = t - x
        de = to_bytes(d)[0]
        x = t
        if not (de >= target): break
    return x
_SIN_C = None
def _expb(x): return to_bytes(q(x))[0]
def radd_bp(a, b):
    """RAdd as the System unit does it (seg22:154c): if the exponents differ by 41 or more the operand
    with the larger exponent is returned unchanged.  r48.radd lacks this cut-off (it then rounds the
    shifted-out operand into the result); this matters for 1.0 + tiny in the Sin polynomial."""
    a = q(a); b = q(b)
    ea, eb = _expb(a), _expb(b)
    if ea and eb and abs(ea - eb) >= 0x29: return a if ea > eb else b
    return a + b
def sin48(x):
    """System Sin (SP2 seg22:19a8 = LE1 seg24:197e), bit-exact: reduction to [0, pi/2] in Real48,
    then x*(1 + y*(c6 + y*(c5 + ... y*(c0*y)...))) with y = x*x and the 7 coefficients of the RTL."""
    global _SIN_C
    if _SIN_C is None:
        _SIN_C = [K(*struct.unpack('<HHH', bytes.fromhex(h))) for h in (
            '58 9d 39 9f 3f d7', '60 43 9d 30 92 30', '67 aa 3f 28 32 d7', '6e b6 2a 1d ef 38',
            '74 0d d0 00 0d d0', '7a 88 88 88 88 08', '7e ab aa aa aa aa')]
    x = q(x)
    if _expb(x) < 0x6c: return x
    two_pi = K(0x2183, 0xdaa2, 0x490f); pi = K(0x2182, 0xdaa2, 0x490f); half_pi = K(0x2181, 0xdaa2, 0x490f)
    if not (abs(x) < two_pi):
        from bprt import Frac
        x = Frac(x / two_pi) * two_pi
    if x < 0: x = x + two_pi
    below_pi = x < pi
    if not below_pi: x = x - pi
    if not (x < half_pi): x = (-x) + pi
    if _expb(x) >= 0x6c:
        y = x * x
        acc = _SIN_C[0] * y
        for c in _SIN_C[1:]: acc = radd_bp(acc, c) * y
        acc = radd_bp(acc, R(1.0))
        x = acc * x
    if not below_pi and x != 0: x = -x
    return x
def cos48(x):
    """System Cos (SP2 seg22:1995): Sin(pi/2 - x), computed as -(x + (-pi/2))"""
    t = q(x) + K(0x2181, 0xdaa2, 0xc90f)
    if t != 0: t = -t
    return sin48(t)
def _sw(v): v &= 0xffff; return v - 0x10000 if v & 0x8000 else v


class Pie:
    def __init__(s, x, y):
        s.x, s.y, s.w, s.h = x, y, 0, 0
        s.cx = s.cy = 0; s.rx = s.ry = R(0.0)
        s.hx = [0, 0, 0, 0]; s.hy = [0, 0, 0, 0]
        s.budget = R(0.0); s.s = [None, R(0.0), R(0.0), R(0.0)]


class PieWindow:
    """numerical state of one budget window; budgets_dm = the three U.r fields, splits = 3x3 words"""
    def __init__(s, budgets_dm, splits):
        s.pies = [None] + [Pie(PIE_X[i], PIE_Y) for i in range(3)]
        for p in (1, 2, 3):
            s.pies[p].budget = q(budgets_dm[p - 1]) / C1000
            for k in (1, 2, 3): s.pies[p].s[k] = R(splits[p - 1][k - 1])
        ref = R(0.0)
        for p in (1, 2, 3):
            if s.pies[p].budget > ref: ref = s.pies[p].budget
        if ref < 40: ref = C_MINREF
        s.ref = ref * C_1_5
        s.update_scale()
        for p in (1, 2, 3):
            s.pies[p].w = s.pies[p].h = pie_diameter(s.pies[p].budget, s.scale)
        s.down = 0; s.handle = 0; s.pie = 0

    def update_scale(s):                      # P18_006a
        s.scale = pie_scale(s.ref)

    def update_diameters(s):                  # P18_00e9
        for p in (1, 2, 3):
            s.pies[p].w = s.pies[p].h = pie_diameter(s.pies[p].budget, s.scale)

    def label(s, p):                          # P18_01a6 (also the TDM caption)
        s.pies[p].budget = pie_budget(s.pies[p].w, s.scale)

    def paint(s):                             # P18_033d, numeric part only
        for p in (1, 2, 3):
            P = s.pies[p]
            s.label(p)
            P.rx = R(idiv_(_sw(P.w), 2)); P.ry = R(idiv_(_sw(P.h), 2))
            P.cx = idiv_(_sw(P.w), 2) + _sw(P.x); P.cy = idiv_(_sw(P.h), 2) + _sw(P.y)
            a0 = R(0.0)
            for k in (1, 2, 3):
                e = (((P.s[k] / 100) * C_PI_2) * 2) + a0          # end angle of segment k (handle)
                a0 = (((P.s[k] / 100) * 2) * C_PI_2) + a0         # start of the next segment
                P.hx[k] = Round(P.cx + ((P.rx * 1) * cos48(e))) & 0xffff
                P.hy[k] = Round(P.cy - ((P.ry * 1) * sin48(e))) & 0xffff

    def button_down(s, mx, my):               # P18_1272
        s.down = 1; s.pie = 0
        p = 0
        while s.pie == 0 and p < 3:
            p += 1
            P = s.pies[p]
            if mx > _sw(P.x - 30) and my > _sw(P.y - 30) and mx < _sw(P.x + 180) and my < _sw(P.y + 180):
                s.pie = p
        s.handle = 0
        if s.pie:
            P = s.pies[s.pie]
            for k in (1, 2, 3):
                xx = mx - 5 if k == 3 else mx
                if _sw(P.hx[k]) - C_TOL < xx < _sw(P.hx[k]) + C_TOL and _sw(P.hy[k]) - C_TOL < my < _sw(P.hy[k]) + C_TOL:
                    s.handle = k

    def mouse_move(s, mx, my):                # P18_1463 (mx, my unsigned words of lParam)
        if not s.down or not s.pie: return
        P = s.pies[s.pie]
        if s.handle == 3:
            if mx == (_sw(P.x) + _sw(P.w)) & 0xffff: return
            P.w = (mx - _sw(P.x)) & 0xffff
            if _sw(P.w) > C_150 * C_1_1:
                P.w = C_150
            elif _sw(P.w) > C_150:
                a = (((_sw(P.w) * s.scale) * (_sw(P.w) * s.scale)) * C_PI_1) / 4
                if a > C_MAXREF: a = C_MAXREF
                s.ref = a
                P.budget = s.ref
                s.update_scale(); s.update_diameters()
            P.h = P.w
            s.label(s.pie)
            return
        if s.handle == 0: return
        j = 0; found = False
        while not found and j < 100:
            ang = ((R(j) / 100) * C_PI_2) * 2
            x = Round(P.cx + cos48(ang) * (P.rx * 1))
            y = Round(P.cy - sin48(ang) * (P.ry * 1))
            if abs(mx - _sw(x)) < 10 and abs(my - _sw(y)) < 10:
                found = True
                if s.handle == 2: j += 5
            else:
                j += 1
        if not found: return
        P.s[1], P.s[2], P.s[3] = drag_split(s.handle, j, P.s[1], P.s[2], P.s[3])

    def ok(s):                                # P18_236a
        budgets = [s.pies[p].budget * C1000 for p in (1, 2, 3)]
        splits = [split_after_ok(*s.pies[p].s[1:]) for p in (1, 2, 3)]
        return budgets, splits


def idiv_(a, b):
    from bprt import idiv
    return idiv(a, b)


def pie_scale(ref):
    """P18_006a: obj+0x1fb := Sqrt(ref*4/3.1415) / 150"""
    return sqrt48((q(ref) * 4) / C_PI_1) / C_150


def pie_diameter(budget_tdm, scale):
    """P18_00e9 / constructor: diameter in pixels = Trunc(Sqrt(budget*4/3.1415) / scale)"""
    return Trunc(sqrt48((q(budget_tdm) * 4) / C_PI_1) / scale) & 0xffff


def pie_budget(diam, scale):
    """P18_01a6: budget (TDM) of a pie of diameter `diam` (signed word): (d*scale)^2*3.1415/4"""
    d = _sw(diam)
    return (((d * scale) * (d * scale)) * C_PI_1) / 4


def budget_after_ok(budgets_dm, splits=((0, 0, 0),) * 3):
    """open the window, let it paint once, press OK: the three DM values P18_236a writes"""
    w = PieWindow(budgets_dm, splits); w.paint()
    return w.ok()[0]


def split_after_ok(s1, s2, s3):
    """P18_236a: stored words Round(s1), Round(s2), Round(100 - s1 - s2) (s3 itself is not read)"""
    return Round(q(s1)), Round(q(s2)), Round((C100 - q(s1)) - q(s2))


def drag_split(handle, j, s1, s2, s3):
    """P18_1463 split part: handle 1 moves the s1|s2 boundary to j %, handle 2 the s2|s3 boundary
    (j already includes the +5 quirk)."""
    if handle == 1:
        if not (j > s1 + s2):
            s2 = (s1 + s2) - j
            s1 = R(j)
    elif handle == 2:
        if not (j < s1):
            s3 = R(-j + 0x64)
            s2 = j - s1
    return s1, s2, s3


# ===================================================================== 3. Preispolitik
def planned_sales_max(prev_stock, planned_production):
    """P16_2ff3: upper bound of the planned-sales edit 5113+p = stock of the unchanged record 5
    (U5.L[0x676+8p]) + planned production of the edited alternative (U.L[0x67a+8p]); computed when the
    dialog is opened.  Merchandise (U.L[0x692+4p]) is not included."""
    return (prev_stock + planned_production) & 0xffffffff
