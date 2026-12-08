"""SP2.EXE (player program): production and finance dialogs - computational parts, ported from the
original and verified in the emulator (see pf/verify_prodfin.py in the scratchpad).

All state is read from a snapshot of SP2's data segment (`Mem`): DS globals are addressed exactly
as in SP2 (environment G_93f5, fin.dat record G_3c30, decision alternatives G_457b + k*0xcbf, the
'state after the last period' record G_8536).  Arithmetic uses the exact Real48 semantics (r48.R).

Contents
  dialog_ranges(mem, dlg)        the (min, max, width, decimals) of every numeric edit of the
                                 dialogs 801/802/804/805/806/602 (TNumEdit, P14_399d)
  masch_besch_canclose(...)      802: the 'max. 20 machines per type' check (P10_04a5)
  prodmengen_pref_ok(s)          805: preference order check (P7_3893)
  zahlver_*                      602: init / scrollbar coupling / OK (P12_3548, 3752, 3a61, 3b96, 3d3c)
  kredit_*                       603: credit window - edit checks and the painted text (P15_3529,
                                 P15_36b6, P15_277f)
  anlagen_*                      604: investment window - edit handling and painted text (P15_16ac..
                                 187a, P15_053c)
  bilanz_paint(mem, kind)        601/605/606: balance sheet, P&L, unit costs (P16_0527/0b8d/1293)
  personal_minutes / prod_plan   'planning function': personnel minutes per machine type and
                                 qualification (P12_1f82, writes the decision field 0x70e+t*30+g*6)
                                 and the requirement-vs-stock comparison (P12_2473)
Painting functions return the list of TextOut calls [(x, y, bytes)] exactly as the original issues
them (character cells are 6 px wide / 12 px high; leading blanks of numbers are converted into a
7 px shift).

Verification (scratchpad pf/verify_prodfin.py, emulator of SP2.EXE): transfer buffers, edit ranges
and write-back of the five production dialogs (100 random states), TNumEdit validation, the 802
CanClose, the 805 preference check, the 603/604 edit handlers, the 803 list lines, F_ZAHLVER texts
and OK, the planning function (60 random personnel files) and the painted text of 601/605/606/603/604
(300 random states) are identical, with one documented exception: in the seg15 number helpers
(near_252a, 243c, 0226, 0314) the blank counter is only reset when the formatted number contains a
blank, so a number without blanks is shifted by a stale stack value (in the original even a
runtime error 215 when that value * 7 overflows).  The port draws such numbers unshifted (intended
layout); text, row and column cursor are identical.
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from r48 import R, from_bytes, to_bytes, from_words
from bprt import StrR as _StrR, ValL, Trunc, sx16, sx32

# ----------------------------------------------------------------------------------- memory model
ENV = 0x93f5        # environment of the current period (991 bytes); LE1 address = addr - 0x93f5 + 0x9c91
FIN = 0x3c30        # fin.dat record of this company (739 bytes, loaded by P11_3eba); LE1 = addr - 0x3c30 + 0x44cc
REC5 = 0x8536       # company record as computed by the leader (state after the last period)
ALT0 = 0x457b       # alternative k (1..4) at ALT0 + k*0xcbf
RECSZ = 0xcbf
NCOMP = 0x9cb5      # byte: number of companies (haupt.dta +0x13)
PERIOD = 0x9cb6     # word: current period (haupt.dta +0x175)


class Mem:
    """little view on a 64 KiB snapshot of SP2's DS (bytearray, writable)"""
    def __init__(s, ds):
        s.d = bytearray(ds)
    def r(s, a): return from_bytes(bytes(s.d[a:a + 6]))
    def setr(s, a, v): s.d[a:a + 6] = to_bytes(R(v))
    def l(s, a): return struct.unpack_from('<i', s.d, a)[0]
    def setl(s, a, v): struct.pack_into('<i', s.d, a, sx32(v))
    def w(s, a): return struct.unpack_from('<h', s.d, a)[0]
    def uw(s, a): return struct.unpack_from('<H', s.d, a)[0]
    def setw(s, a, v): struct.pack_into('<H', s.d, a, v & 0xffff)
    def b(s, a): return s.d[a]
    def setb(s, a, v): s.d[a] = v & 0xff
    def alt(s):
        """DS address of the alternative currently edited (G_9fa6[company])"""
        return s.uw(0x9fa6 + s.uw(0x9cb3) * 2) * RECSZ + ALT0


def StrR(x, w, d, maxlen=255):
    """Str(x:w:d, s) into a string[maxlen]: the field width is clamped to maxlen and the result
    truncated to maxlen characters"""
    return _StrR(R(x), min(w, maxlen), d)[:maxlen]

def StrL(n, w=0):
    return str(int(n)).rjust(w).encode()

# ================================================================================ numeric edits
# TNumEdit (VMT 0x2742) = P14_399d(parent, id, width, dec, min, max): CanClose (P14_3a60) accepts the
# text if Val succeeds and min <= x <= max; with dec = 0 also Frac(x) must be 0.  Error texts:
# 'Die Zahl soll ganzzahlig sein ' / 'Die Zahl soll zwischen <min> und <max> sein.' (StrR(.., width,
# dec), dec forced to 0 for a bound that is integral).  Transfer: dec = 0 -> Longint, else Real.

R_ORDER_FACTOR = [(5, from_words(0x9a80, 0x9999, 0x1999)),    # <= 5 companies: 0.6
                  (10, from_words(0xcd7f, 0xcccc, 0x4ccc)),   # 6..10: 0.4
                  (15, from_words(0x9a7f, 0x9999, 0x1999)),   # 11..15: 0.3
                  (999, from_words(0xcd7e, 0xcccc, 0x4ccc))]  # > 15: 0.2
SIZE_FACTOR = {107: R(1.0), 109: R(2.0), 103: R(4.0)}        # env byte 0: 'k' / 'm' / 'g'


def order_factor(ncomp):
    for lim, f in R_ORDER_FACTOR:
        if ncomp <= lim: return f


def rohst_order_max(mem, k):
    """801: maximum order quantity of raw material k (1..4): market volume * f(number of companies),
    at most 100000 * size factor of the scenario (size factor undefined in the original if the
    scenario byte is not k/m/g)"""
    f = order_factor(mem.b(NCOMP))
    size = SIZE_FACTOR.get(mem.b(ENV))
    v = mem.r(0x94e1 + k * 32) * f
    if size is not None and not ((R(100000) * size) >= v):
        v = size * R(100000)
    return v


def dialog_ranges(mem, dlg):
    """[(id, width, dec, min, max)] of the numeric edits of a dialog, in creation order"""
    out = []
    if dlg == 'rohst':              # PR_ROHST_DLG
        for k in range(4):
            out.append((8109 + k, 7, 2, mem.r(0x950b + k * 32), R(1000.0)))
        for k in range(4):
            out.append((8121 + k, 6, 0, R(0), rohst_order_max(mem, k + 1)))
    elif dlg == 'masch':            # PR_MASCH_BESCH_DLG (range not enforced: CanClose overridden)
        for t in range(4):
            out.append((201 + t, 2, 0, R(0), R(20.0)))
    elif dlg == 'bs':               # PR_BETRIEBSSTOFF_DLG
        for q in range(3):
            out.append((107 + q, 5, 0, R(0), R(10000.0)))
    elif dlg == 'prod':             # PR_PRODMENGEN_DLG
        for p in range(3):
            out.append((107 + p, 6, 0, R(0), R(999999.0)))
        out.append((111, 3, 0, R(50.0), R(100.0)))
    elif dlg == 'hawa':             # PR_HANDELSWARE_DLG
        for p in range(3):
            out.append((107 + p, 5, 0, R(0), R(50000.0)))
    elif dlg == 'zahl':             # F_ZAHLVER
        init = zahlver_init(mem)
        out.append((102, 4, 0, R(0), R(init['max'])))
        out.append((104, 4, 0, R(0), R(100.0)))
    return out


def ValReal(text):
    """BP Val for Real as far as relevant here: like bprt.ValR, plus '3.' and '.5' are accepted"""
    from bprt import ValR
    import re
    if re.match(rb'^\s*[+-]?\d+\.$', text):
        return ValR(text[:-1])
    m = re.match(rb'^(\s*[+-]?)(\.\d+)$', text)
    if m:
        return ValR(m.group(1) + b'0' + m.group(2))
    return ValR(text)


def numedit_valid(text, width, dec, lo, hi):
    """P14_3a60: (ok, message).  Note: the decimals used for the bounds in the message are reset to
    0 when the lower bound is integral, and then stay 0 for the upper bound as well."""
    from bprt import Frac
    x, code = ValReal(text)
    ok = code == 0 and not (x < lo) and not (x > hi)
    if ok:
        if dec == 0 and Frac(x) != 0:
            return False, b'Die Zahl soll ganzzahlig sein '
        return True, None
    d1 = 0 if Trunc(lo) == lo else dec
    d2 = 0 if Trunc(hi) == hi else d1
    return False, b'Die Zahl soll zwischen ' + StrR(lo, width, d1) + b' und ' + StrR(hi, width, d2) + b' sein.'


# ================================================================================ 802 machines
def masch_besch_canclose(mem, orders):
    """P10_04a5: orders = transferred Longints of edits 201..204.  An order larger than the free
    slots (REC5 byte 0x6cd+t = 20 - machines + machines with remaining life 0) opens MB_WARNUNG with
    the list of types; the dialog then stays open.  Returns (ok, text of static 101)."""
    s = b'( Typ '
    any_ = False
    for t in range(1, 5):
        if orders[t - 1] > mem.b(REC5 + 0x6cd + t):       # signed Longint compare
            if any_: s += b', '
            s += StrL(t)
            any_ = True
    s += b' )'
    return (not any_), (s if any_ else None)


def prodmengen_pref_ok(pchar):
    """P7_3893 (after the numeric checks): the text must contain 'A', 'B' and 'C' (case-sensitive)
    and have length 3, else MessageBox 'Fehler in der Praeferenzordnung     (ABC, CAB, ...)'"""
    return b'A' in pchar and b'B' in pchar and b'C' in pchar and len(pchar) == 3


# ================================================================================ 602 payment
def zahlver_init(mem):
    """P12_3548: integer percentages shown in F_ZAHLVER"""
    a = mem.alt()
    return dict(max=Trunc(mem.r(0x97bc) * R(100)) & 0xffff,       # env 0x3c7 (LE1 a058) upper bound
                rate=Trunc(mem.r(a + 0xbe5) * R(100)) & 0xffff,   # cash discount granted to customers
                cred=Trunc(mem.r(0x97c8) * R(100)) & 0xffff,      # env 0x3d3 (LE1 a064) supplier discount
                share=Trunc(mem.r(a + 0xc99) * R(100)) & 0xffff)  # share of purchases paid with discount


def zahlver_texts(mem):
    """P12_3752 (SetupWindow): texts of the statics 107, 101, 103 and the edits 102, 104, and the
    scroll bar settings (range, position)"""
    i = zahlver_init(mem)
    t = {}
    t[107] = (b'Intervall : ' + StrR(mem.r(0x97b6) * R(100), 5, 2) + b' - '
              + StrR(mem.r(0x97b0) * R(100), 5, 2) + b' % ')
    t[101] = StrL(sx16(i['max']), 5)
    t[102] = StrL(sx16(i['rate']), 0)
    t[103] = StrL(sx16(i['cred']), 5)
    t[104] = StrL(sx16(i['share']), 0)
    sb = {105: (0, sx16(i['max']), sx16(i['max']) - sx16(i['rate'])),
          106: (0, 100, 100 - sx16(i['share']))}
    return t, sb


def zahlver_ok(mem, text102, text104):
    """P12_3d3c (OK): reads both edits with Val (a Val error in 102 shows MessageBox(text, 'nicht ok')
    and stores the partial value anyway); stores only if rate <= max and share <= 100 (no lower
    bound: negative numbers are stored).  Writes env 0x97bc / 0x97c8 back as Trunc(x*100)/100.
    The dialog's CanClose (range check 0..max / 0..100 of the edits) runs only afterwards."""
    i = zahlver_init(mem)
    rate, c1 = ValL(text102); rate = sx16(rate)
    share, c2 = ValL(text104); share = sx16(share)
    if rate <= sx16(i['max']) and share <= 100:
        a = mem.alt()
        mem.setr(0x97bc, R(sx16(i['max'])) / R(100))
        mem.setr(a + 0xbe5, R(rate) / R(100))
        mem.setr(0x97c8, R(sx16(i['cred'])) / R(100))
        mem.setr(a + 0xc99, R(share) / R(100))
        return True
    return False


# ================================================================================ text painting
class _Painter:
    """the near helpers of the paint procedures: column/row cursor, TextOut(x=col*6+shift, y=row*12)"""
    def __init__(s):
        s.col = 0; s.row = 0; s.out = []
    def at(s, col, row):
        s.col = col & 0xffff if col >= 0 else col; s.row = row
    def _tx(s, x, y, txt):
        s.out.append((x & 0xffff, y & 0xffff, txt + b' '))
    # seg15 near_011d / near_2333 : text, leading blanks become 6 px, col += original length
    def text(s, t):
        n = 0
        while len(t) and t[0] == 0x20:
            n += 1; t = t[1:]
        s._tx(s.col * 6 + n * 6, s.row * 12, t)
        s.col = s.col + len(t) + n
    # seg15 near_0314 / near_252a : StrR(x, w, d), blanks -> 7 px, col += w + d + 1
    def num(s, x, w, d):
        t = StrR(x, w, d, 10); n = 0
        while t[0] == 0x20:
            n += 1; t = t[1:]
        s._tx(s.col * 6 + n * 7, s.row * 12, t)
        s.col = s.col + w + d + 1
    # seg15 near_0226 (9,1) / near_243c (7,1): value in TDM, no cursor advance
    def tdm(s, x, w, maxlen=None):
        if maxlen is None: maxlen = 20 if w == 7 else 10     # near_243c: string[20], near_0226: [10]
        t = StrR(R(x) / R(1000), w, 1, maxlen); n = 0
        while t[0] == 0x20:
            n += 1; t = t[1:]
        s._tx(s.col * 6 + n * 7, s.row * 12, t)
    # seg16 near_015f: text drawn as is, col += length
    def text16(s, t):
        s._tx(s.col * 6, s.row * 12, t)
        s.col = s.col + len(t)
    # seg16 near_0219: StrR(x/1000, 7, 1) trimmed, no advance
    def tdm16(s, x):
        s.tdm(x, 7, 10)
    # seg16 near_02cf: StrR(x, w, d) trimmed, col += w
    def num16(s, x, w, d):
        t = StrR(x, w, d, 10); n = 0
        while t[0] == 0x20:
            n += 1; t = t[1:]
        s._tx(s.col * 6 + n * 7, s.row * 12, t)
        s.col = s.col + w
    def raw(s, x, y, t):
        s.out.append((x, y, t))


# ================================================================================ 603 credits
def kredit_headroom(mem, L_long, L_med):
    """max. credits = (subscribed capital + reserves - loss carried forward) * env credit factor
    (LE1 a001); headroom for the long-term (medium) field = max - planned total of the other kind
    (other planned + existing - repayment due).  Returns (max, headroom_long, headroom_med)"""
    mx = ((mem.r(0x3dbd) + mem.r(0x3dc3)) - mem.r(0x3dc9)) * mem.r(0x9765)
    long_tot = (R(L_long) + mem.r(0x3dcf)) - mem.r(0x3c90)
    med_tot = (R(L_med) + mem.r(0x3dd5)) - mem.r(0x3c7e)
    return mx, mx - med_tot, mx - long_tot


def kredit_edit(mem, which, text, L_long, L_med):
    """P15_3529 (which=101, long-term) / P15_36b6 (102, medium-term), run on every notification of
    the edit: Val; empty text = 0; accepted (stored) only if Val succeeds and value < headroom
    (strict); otherwise MessageBeep and the text of edit 101 (!) is written back into the edit.
    Returns (accepted, new L_long, new L_med)."""
    v, code = ValL(text)
    if text == b'':
        v, code = 0, 0
    mx, h_long, h_med = kredit_headroom(mem, L_long, L_med)
    if code == 0:
        if which == 101 and h_long > R(v):
            return True, sx32(v), L_med
        if which == 102 and h_med > R(v):
            return True, L_long, sx32(v)
    return False, L_long, L_med


def kredit_paint(mem, L_long, L_med):
    """P15_277f: the text of the 'Kredite' window (mode 1)"""
    P = _Painter()
    c1, c2, c3 = 20, 40, 60
    P.at(1, 1); P.text(b'  ***  K r e d i t e  ***')
    P.at(c1 + 5, 2); P.text(b'langfr.')
    P.at(c2 + 5, 2); P.text(b'mittelfr.')
    P.at(c3 + 5, 2); P.text(b'Ueberbr.')
    P.at(1, 3); P.text(b'Laufzeit/Zins p.a.   ')
    for col, term, rate in ((c1, 0x977e, 0x9771), (c2, 0x977d, 0x976b), (c3, 0x977f, 0x9777)):
        P.at(col, 3)
        P.num(R(mem.b(term)), 3, 0)
        P.text(b' /')
        P.col -= 2
        P.num(mem.r(rate) * R(100), 5, 2)
        P.text(b'%   ')
    P.at(1, 6); P.text(b'  bestehende Kred.')
    P.at(c1, 6); P.num(mem.r(0x3dcf), 10, 0)
    P.at(c2, 6); P.num(mem.r(0x3dd5), 10, 0)
    P.at(c3, 6); P.num(mem.r(0x3ddb), 10, 0)
    P.raw(11, 90, b'  Kreditaufnahme')
    P.raw(410, 90, b'???')
    P.at(1, 9); P.text(b'  Tilgung')
    P.at(c1, 9); P.num(mem.r(0x3c90), 10, 0)
    P.at(c2, 9); P.num(mem.r(0x3c7e), 10, 0)
    P.at(c3, 9); P.num(mem.r(0x3ddb), 10, 0)
    for c in (c1, c2, c3):
        P.at(c + 3, 10); P.text(b'-----------')
    P.at(1, 11); P.text(b'  geplante   Kred.')
    P.at(62, 12); P.text(b'max. m\xf6gl.]  max.Kredite')
    P.at(1, 14)
    for i in range(85): P.text(b'-')
    P.at(1, 15); P.text(b'  Tilg.plan [TDM] :')
    A = 13
    for i in range(1, 7):
        P.at(A * i + 3, 16); P.text(b'Per. ')
        P.num(R(mem.uw(PERIOD) + i - 1), 2, 0)
    P.at(1, 17); P.text(b'  Ueberbr       ')
    P.at(A, 17); P.tdm(mem.r(0x3ddb), 7)
    P.at(1, 18); P.text(b'  mittelfr.  ')
    for i in range(1, 4):
        P.at(A * i, 18); P.tdm(mem.r(0x3c78 + i * 6), 7)
    P.at(1, 19); P.text(b'  langfr.    ')
    for i in range(1, 6):
        P.at(A * i, 19); P.tdm(mem.r(0x3c8a + i * 6), 7)
    P.at(1, 20); P.text(b'  Zinszahlung')
    for i in range(1, 6):
        P.at(A * i, 20); P.tdm(mem.r(0x3ca8 + i * 6), 7)
    for i in range(1, 7):
        P.at(A * i + 2, 21); P.text(b'-------')
    P.at(1, 22); P.text(b'Belastung: ')
    P.at(A, 22); P.tdm(((mem.r(0x3ddb) + mem.r(0x3cae)) + mem.r(0x3c7e)) + mem.r(0x3c90), 7)
    for i in (2, 3):
        P.at(A * i, 22); P.tdm((mem.r(0x3ca8 + i * 6) + mem.r(0x3c78 + i * 6)) + mem.r(0x3c8a + i * 6), 7)
    for i in (4, 5):
        P.at(A * i, 22); P.tdm(mem.r(0x3ca8 + i * 6) + mem.r(0x3c8a + i * 6), 7)
    P.at(1, 23); P.text(b'     +       ')
    P.at(c1, 11); P.num((R(L_long) + mem.r(0x3dcf)) - mem.r(0x3c90), 10, 0)
    P.at(c2, 11); P.num(R(L_med) + mem.r(0x3dd5), 10, 0)
    mx = ((mem.r(0x3dbd) + mem.r(0x3dc3)) - mem.r(0x3dc9)) * mem.r(0x9765)
    P.at(c3 + 15, 11); P.num(mx, 12, 0)
    plus = kredit_plan_add(mem, L_long, L_med)
    for i in range(2, 7):
        P.at(A * i, 23); P.tdm(plus[i], 7)
    P.at(c3, 11); P.text(b'[')
    P.num(((mx - ((R(L_long) + mem.r(0x3dcf)) - mem.r(0x3c90))) - ((R(L_med) + mem.r(0x3dd5)) - mem.r(0x3c7e))), 10, 0)
    return P.out


def kredit_plan_add(mem, L_long, L_med):
    """the '+' row: additional payments caused by the planned credits, index i = 1..6 for the
    periods P .. P+5 (P = current period).  Uses the full annual rates (the period computation
    charges rate/4 per period): long: interest P+1..P+4, half repayment + half interest P+5 and
    half repayment P+4; medium: interest P+1..P+3, repayment P+3."""
    a = [None] + [R(0)] * 6
    rl = mem.r(0x9771); rm = mem.r(0x976b)
    for i in range(2, 6):
        a[i] = a[i] + R(L_long) * rl
    a[5] = R(L_long) / R(2) + a[5]
    a[6] = R(L_long) * ((rl / R(2)) + R(0.5)) + a[6]
    for i in range(2, 5):
        a[i] = a[i] + R(L_med) * rm
    a[4] = R(L_med) + a[4]
    return a


# ================================================================================ 604 investments
def anlagen_edit(which, text, vals):
    """P15_16ac..P15_187a: vals = dict(long=, med=, call=, sec=, pct=) (fields 0x79/0x7d/0x81/0x85/
    0x89 of the window).  A field is taken over only if Val succeeds (no range check here; the
    edits' range validators 0..9,000,000 / -100..100 filter keys and check on focus loss).
    The price-change percentage (105) is clamped to -100..100 (and the clamped value written back
    into the edit).  Returns the new dict and the text written back (or None)."""
    key = {101: 'long', 102: 'med', 103: 'call', 104: 'sec', 105: 'pct'}[which]
    v, code = ValL(text)
    vals = dict(vals); back = None
    if code == 0:
        vals[key] = sx16(v) if key == 'pct' else sx32(v)
    if key == 'pct':
        if vals['pct'] > 100:
            vals['pct'] = 100; back = StrL(100)
        if vals['pct'] < -100:
            vals['pct'] = -100; back = StrL(-100)
    return vals, back


def anlagen_plan_add(mem, v):
    """the ' + gepl.' row of the repayment plan, index 1..6 = periods P..P+5 (full annual rates,
    fixed maturities: overnight and securities back in P+1, medium in P+2, long in P+4; the
    securities with the assumed price change pct %)"""
    L79, L7d, L81, L85, w89 = v['long'], v['med'], v['call'], v['sec'], v['pct']
    r1, r2, r3 = mem.r(0x9780), mem.r(0x9786), mem.r(0x978c)
    a = [None] * 7
    a[1] = R(sx32(-L81 - L7d - L79 - L85))
    a[2] = (((((R(L81) * r1) + (R(L7d) * r2)) + (R(L79) * r3)) + (R(sx32(w89 * L85)) / R(100))) + R(L81)) + R(L85)
    a[3] = ((R(L7d) * r2) + (R(L79) * r3)) + R(L7d)
    a[4] = R(L79) * r3
    a[5] = (R(L79) * r3) + R(L79)
    a[6] = R(0)
    return a


def anlagen_paint(mem, v):
    """P15_053c: the text of the 'Finanzanlagen' window (mode 1); v as in anlagen_edit"""
    v = dict(v)
    U = mem.alt()
    P = _Painter()
    cols = [k * 20 + 20 for k in range(4)]          # long, medium, overnight, securities
    row = 1
    P.at(1, 1); P.text(b'  ***  F i n a n z a n l a g e n ***')
    row += 2
    P.at(cols[0], row); P.text(b' langfr.')
    P.at(cols[1], row); P.text(b' mittelfr.')
    P.at(cols[2], row); P.text(b' ges.K\xfcnd.')
    P.at(cols[3], row); P.text(b'  Wepa')
    row += 1
    P.at(1, row); P.text(b'Laufzeit')
    for i in (3, 2, 1):                              # i=3 long, 2 medium, 1 overnight
        P.at(cols[3 - i] + 2, row); P.num(mem.r(0x9792 + i * 6), 2, 0)
    P.at(81, row); P.num(mem.r(0x97aa), 2, 0)
    row += 1
    P.at(1, row); P.text(b'Zinssatz')
    for i in (3, 2, 1):
        P.at(cols[3 - i], row); P.num(mem.r(0x977a + i * 6) * R(100), 5, 2); P.text(b'% ')
    P.at(88, row); P.text(b'%')
    cols = [c - 4 for c in cols]
    row += 2
    P.at(1, row); P.text(b'Bestand')
    for c, off in zip(cols, (0xb0d, 0xb07, 0xb01, 0xb13)):
        P.at(c, row); P.num(mem.r(U + off), 10, 0)
    row += 1
    P.raw(6, row * 12 + 6, b'neue')
    row += 2
    P.at(1, row); P.text(b'ablaufend')
    for c, a in zip(cols, (0x3ccc, 0x3cf0, 0x3d0e, 0x3d08)):
        P.at(c, row); P.num(mem.r(a), 10, 0)
    row += 1
    for c in cols:
        P.at(c + 5, row); P.text(b'---------')
    row += 1
    for c, key, off, a in zip(cols, ('long', 'med', 'call', 'sec'), (0xb0d, 0xb07, 0xb01, 0xb13),
                              (0x3ccc, 0x3cf0, 0x3d0e, 0x3d08)):
        P.at(c, row); P.num((R(v[key]) + mem.r(U + off)) - mem.r(a), 10, 0)
    if v['pct'] > 100: v['pct'] = 100
    if v['pct'] < -100: v['pct'] = -100
    plus = anlagen_plan_add(mem, v)
    pc = [k * 12 + 17 for k in range(6)]
    row += 2
    P.at(1, row); P.text(b'R\xfcckzahlungsplan  [TDM] :')
    row += 2
    for i in range(1, 7):
        P.at(pc[i - 1] + 2, row)
        P.text(b'Per. ' + StrL(mem.uw(PERIOD) + i - 1, 2))
    row += 2
    P.at(1, row); P.text(b'R\xfcckz. einp.')
    P.at(pc[0], row); P.tdm(mem.r(0x3d0e), 9)
    row += 1
    P.at(1, row); P.text(b'R\xfcckz. Wepa.  ')
    P.at(pc[0], row); P.tdm(mem.r(0x3d08), 9)
    row += 1
    P.at(1, row); P.text(b'R\xfcckz. mitt')
    for i in range(1, 5):
        P.at(pc[i - 1], row); P.tdm(mem.r(0x3cea + i * 6), 9)
    row += 1
    P.at(1, row); P.text(b'R\xfcckz. lang')
    for i in range(1, 7):
        P.at(pc[i - 1], row); P.tdm(mem.r(0x3cc6 + i * 6), 9)
    row += 1
    P.at(1, row); P.text(b'Zinsen')
    for i in range(1, 7):
        P.at(pc[i - 1], row); P.tdm(mem.r(0x3d0e + i * 6), 9)
    row += 1
    for i in range(1, 7):
        P.at(pc[i - 1] + 4, row); P.text(b'-------')
    row += 1
    P.at(1, row); P.text(b'R\xfcckflu\xdf :')
    r = mem.r
    P.at(pc[0], row); P.tdm(((((r(0x3d0e) + r(0x3d08)) + r(0x3cf0)) + r(0x3ccc)) + r(0x3d14)), 9)
    P.at(pc[1], row); P.tdm((r(0x3cf6) + r(0x3cd2)) + r(0x3d1a), 9)
    P.at(pc[2], row); P.tdm((r(0x3cfc) + r(0x3cd8)) + r(0x3d20), 9)
    P.at(pc[3], row); P.tdm((r(0x3cfc) + r(0x3cd8)) + r(0x3d26), 9)   # sic: period 3 maturities again
    row += 1
    P.at(1, row); P.text(b' + gepl. ')
    for i in range(1, 7):
        P.at(pc[i - 1], row); P.tdm(plus[i], 9)
    return P.out


# ================================================================================ 601/605/606
def bilanz_paint(mem, kind):
    """P16_1a67 -> P16_0b8d (kind 1, balance sheet), P16_0527 (2, P&L), P16_1293 (3, unit costs);
    data: the fin.dat record of the company (G_3c30), all amounts shown in TDM with 1 decimal"""
    P = _Painter(); r = mem.r
    per = StrL(mem.uw(PERIOD) - 1)
    if kind == 2:
        P.at(17, 2); P.text16(b'GEWINN- u. VERLUSTRECHNUNG der ' + per + b'. Periode (TDM)')
        rows = [(3, 4, b'1. Umsatzerl\xf6se', 0x3df3), (3, 5, b'2. Lagerbestands\xe4nderung', 0x3df9),
                (3, 6, b'    an Fertigerzeugnissen', None), (3, 7, b'3. Aufwand f\xfcr RB-Stoffe', 0x3e05),
                (3, 8, b'    und Handelsware', None), (3, 9, b'4. Personalaufwand', 0x3e0b),
                (3, 10, b'5. Abschreibungen', 0x3e11), (3, 11, b'6. sonstiger betriebl.', 0x3e17),
                (3, 12, b'    Aufwand (konsolid.)', None), (41, 6, b' 7. Zinsertrag', 0x3e1d),
                (41, 7, b' 8. Zinsaufwand', 0x3e23), (41, 8, b' 9. Ergebnis der gew.', 'E'),
                (41, 9, b'     Gesch\xe4ftst\xe4tigkeit', None), (41, 10, b'10. Au\xdferord. Aufw.  ', 0x3e29)]
        for col, row, t, a in rows:
            P.at(col, row); P.text16(t)
            if a is not None:
                P.at(30 if col == 3 else 68, row)
                P.tdm16(r(0x3e2f) + r(0x3e29) if a == 'E' else r(a))
        P.at(70, 11); P.text16(b'---------')
        for row, t, a in ((12, b'JAHRES\xdcBERSCHUSS', 0x3e2f), (13, b'         Steuern', 0x3e35),
                          (14, b'  Bilanzgewinn  ', 0x3e3b)):
            P.at(45, row); P.text16(t); P.at(68, row); P.tdm16(r(a))
        return P.out
    if kind == 1:
        if mem.b(0x3d74) != 0:
            if ((r(0x3dbd) + r(0x3dc3)) - r(0x3dc9)) >= 0:
                P.at(13, 4); P.text16(b'Da die Summe aller ben\x94tigten Kredite das Limit erneut')
                P.at(6, 6); P.text16(b'\x81berschritten hat, ist ein Konkursverfahren unumg\x84nglich geworden.')
            else:
                P.at(13, 4); P.text16(b'Aufgrund des negativen Eigenkapitalbestandes mu\xe1te in')
                P.at(11, 6); P.text16(b'dieser Periode noch ein Konkursverfahren durchgef\x81hrt werden.')
            P.at(13, 8); P.text16(b'Das Planspiel ist damit f\x81r dieses Unternehmen beendet.')
            P.at(22, 2); P.text16(b'Konkursbilanz zum Abschlu\xdf der ' + per + b' . Per. (TDM)')
        else:
            P.at(25, 1); P.text16(b'Bilanz  zum Abschlu\xdf der ' + per + b'. Per. (TDM)')
        P.at(4, 3); P.text16(b'AKTIVA'); P.at(68, 3); P.text16(b'PASSIVA')
        for row, t, a in ((5, b'1. Maschinen', 0x3d8d), (6, b'2. Finanzanlagen', 0x3d93), (7, b'3. Rohstoffe', 0x3d99),
                          (8, b'4. Betriebsstoffe', 0x3d9f), (9, b'5. Fertigerzeugnisse', 0x3da5),
                          (10, b'    und Waren', None), (11, b'6. Forderungen', 0x3dab),
                          (12, b'7. Fl\xfcssige Mittel', 0x3db1)):
            P.at(5, row); P.text16(t)
            if a: P.at(30, row); P.tdm16(r(a))
        P.at(40, 5); P.text16(b'1. Gez. Kapital'); P.at(68, 5); P.tdm16(r(0x3dbd))
        P.at(40, 6); P.text16(b'2. Gewinnr\xfccklagen'); P.at(68, 6); P.tdm16(r(0x3dc3))
        if r(0x3e3b) > 0:
            P.at(40, 7); P.text16(b'3. Gewinn'); P.at(68, 7); P.tdm16(r(0x3e3b))
        else:
            P.at(40, 7); P.text16(b'3. Verlustvortrag'); P.at(68, 7); P.tdm16(r(0x3dc9))
        if r(0x3e3b) > 0 and r(0x3dc9) > 0:          # sic: label at row 1, value over the profit
            P.at(40, 1); P.text16(b'3. Verlustvortrag'); P.at(68, 7); P.tdm16(r(0x3dc9))
        P.at(40, 8); P.text16(b'4. Verbindlichkeiten')
        P.at(68, 9); P.tdm16((r(0x3dcf) + r(0x3dd5)) + r(0x3ddb))
        P.at(40, 9); P.text16(b'    gg. Kreditinstituten')
        P.at(40, 10); P.text16(b'5. Verbindlichkeiten aus')
        P.at(68, 11); P.tdm16(r(0x3ded))
        P.at(40, 11); P.text16(b'    Lief. u. Leistungen')
        if r(0x3ddb) > 0:
            P.at(40, 12); P.text16(b'(\xdcberbr\xfcckungskredit)'); P.at(68, 12); P.tdm16(r(0x3ddb))
        P.at(68, 14); P.tdm16(r(0x3de7))
        P.at(30, 14); P.tdm16(r(0x3db7))
        return P.out
    # kind 3: unit costs per product (DM per unit)
    W = 19
    P.at(20, 1); P.text16(b'***  Selbstkosten  in der letzten Periode  ***')
    P.at(20, 3); P.text16(b'Produkt A'); P.at(39, 3); P.text16(b'Produkt B'); P.at(58, 3); P.text16(b'Produkt C')
    P.at(1, 5); P.text16(b'  Mat.EK')
    for p in (1, 2, 3):
        P.at(p * W - 4, 5); P.num16(r(0x3e5f + p * 6), 10, 2)
    P.at(1, 6); P.text16(b'  Mat GK'); P.at(12, 6); P.num16(r(0x3eb3), 5, 2)
    for p in (1, 2, 3):
        P.at(W * p - 4, 6); P.num16(r(0x3e5f + p * 6) * r(0x3eb3), 10, 2)
    for p in (1, 2, 3):
        P.at(W * p + 2, 7); P.text16(b'-------')
        P.at(W * p + 4, 7); P.num16(r(0x3e5f + p * 6) + (r(0x3e5f + p * 6) * r(0x3eb3)), 11, 2)
    P.at(1, 9); P.text16(b'  Fert.EK')
    for p in (1, 2, 3):
        P.at(p * W - 4, 9); P.num16(r(0x3e71 + p * 6), 10, 2)
    P.at(1, 10); P.text16(b'  Fert GK '); P.at(12, 10); P.num16(r(0x3eb9), 5, 2)
    for p in (1, 2, 3):
        P.at(p * W - 4, 10); P.num16(r(0x3e71 + p * 6) * r(0x3eb9), 10, 2)
    for p in (1, 2, 3):
        P.at(p * W + 2, 11); P.text16(b'-------')
        P.at(p * W + 4, 11); P.num16(r(0x3e71 + p * 6) + (r(0x3e71 + p * 6) * r(0x3eb9)), 11, 2)
    P.at(1, 13); P.text16(b'  Herstellkosten')
    for p in (1, 2, 3):
        P.at((p - 1) * W + 0x17, 13); P.num16(r(0x3e3b + p * 6), 11, 2)
    P.at(1, 15); P.text16(b'  Vertrieb')
    for p in (1, 2, 3):
        P.at((p - 1) * W + 0x17, 15); P.num16(r(0x3e83 + p * 6) + (r(0x3e83 + p * 6) * r(0x3ec5)), 11, 2)
    P.at(1, 16); P.text16(b'  Verwaltung '); P.at(15, 16); P.num16(r(0x3ebf), 5, 2)
    for p in (1, 2, 3):
        P.at((p - 1) * W + 0x17, 16); P.num16(r(0x3e3b + p * 6) * r(0x3ebf), 11, 2)
    for p in (1, 2, 3):
        P.at((p - 1) * W + 0x1c, 17); P.text16(b'-------')
    P.at(1, 18); P.text16(b'  Selbstkosten')
    for p in (1, 2, 3):
        P.at((p - 1) * W + 0x17, 18); P.num16(r(0x3e4d + p * 6), 11, 2)
    for p in (1, 2, 3):
        P.at((p - 1) * W + 0x1c, 19); P.text16(b'======')
    return P.out


# ================================================================================ planning function
PERS_REC = 95

def personal_minutes(mem, persrecs):
    """P12_1f82: available personnel minutes per machine type t (1..4) and wage-earner
    qualification g (1..5), written into the edited alternative at 0x70e + t*30 + g*6 (the field
    the period computation uses as 'workers of qualification g at machine type t').
    persrecs: the 95-byte records of the company's personnel file (in file order).
    An employee counts if qualification (byte 0x14) is 0..4, not in a qualification measure (0x36),
    not sick (0x38) and assigned to a machine (position 0x1b = 0..3):
      minutes += hours*60*LG/100 - short_time*60*LG/100   if short-time work (0x3a) is set
      minutes += hours*60*LG/100 + extra*60*LG/100         otherwise
    with hours = int 0x22, LG = Real 0x1c (performance level %), short_time = int 0x3b,
    extra = int 0x2a.  Integer products hours*60 are 16-bit."""
    U = mem.alt()
    for t in range(1, 5):
        for g in range(1, 6):
            mem.setr(U + 0x70e + t * 30 + g * 6, R(0))
    for rec in persrecs:
        q = rec[0x14]
        if q > 4: continue                                # byte compared signed >= 0 and <= 4
        if rec[0x36] != 0 or rec[0x38] != 0: continue
        pos = rec[0x1b]
        if pos >= 0x80: pos -= 0x100
        if pos + 1 > 4: continue
        t, g = pos + 1, q + 1
        lg = from_bytes(rec[0x1c:0x22])
        hrs = struct.unpack_from('<h', rec, 0x22)[0]
        a = U + 0x70e + t * 30 + g * 6
        base = (R(sx16(hrs * 60)) * lg) / R(100)
        if rec[0x3a] != 0:
            kz = struct.unpack_from('<h', rec, 0x3b)[0]
            mem.setr(a, (mem.r(a) + base) - ((R(sx16(kz * 60)) * lg) / R(100)))
        else:
            ex = struct.unpack_from('<h', rec, 0x2a)[0]
            mem.setr(a, (mem.r(a) + base) + ((R(sx16(ex * 60)) * lg) / R(100)))


def prod_plan(mem, persrecs):
    """P12_2473 (computational part): requirement vs. availability for the planned production of
    the edited alternative.  Returns a dict with
      mach_need[t]       machine capacity needed = sum_p planned_p * machine time (env 0x9c56)
      mach_diff[t]       capacity * maintenance%/100 - need   (capacity = REC5 0x6ba+4t)
      mach_util[t]       need / capacity * 100 (0 if no capacity)
      pers_need[t][g]    mach_need[t] * required minutes per unit (env 0x9e4d, int)
      pers_diff[t][g]    available minutes (personal_minutes) - pers_need
      bs_need[q]         sum_t productive machines (REC5 records, total life <> remaining life) *
                         BS per machine (env 0x9d42 byte)
      bs_diff[q]         (REC5 stock 0x652 + this alternative's purchase 0x64e) - bs_need
      raw_need[k]        sum_p planned_p * raw material per unit (env 0x9c6e)
      raw_diff[k]        (REC5 stock 0x5dc + REC5 delivery 0x5e8) - raw_need
      colour[t][g]       background colour index of the personnel cells (see below)
    Only pers_need / pers_diff are displayed (personnel window, view 'Produktion', 4 x 5 cells
    'Bedarf' / 'Differenz in Minuten'); the other comparisons are computed and not shown."""
    personal_minutes(mem, persrecs)
    U = mem.alt()
    r = mem.r
    plan = [None] + [mem.l(U + 0x67a + p * 8) for p in (1, 2, 3)]
    use = {}
    for p in (1, 2, 3):
        for t in range(1, 5):
            use[p, t] = r(0x93ba + p * 65 + t * 6) * R(plan[p])
    need = [None] * 5
    for t in range(1, 5):
        need[t] = R(0)
        for p in (1, 2, 3):
            need[t] = need[t] + use[p, t]
    diff = {}
    for t in range(1, 5):
        diff[t] = (R(mem.l(REC5 + 0x6ba + t * 4)) * (R(mem.b(U + 0x6b1)) / R(100))) - need[t]
    util = [None] * 5
    for t in range(1, 5):
        cap = mem.l(REC5 + 0x6ba + t * 4)
        util[t] = (need[t] / R(cap)) * R(100) if cap != 0 else R(0)
    pneed = {}
    for t in range(1, 5):
        for g in range(1, 6):
            pneed[t, g] = need[t] * R(mem.w(0x95b1 + t * 10 + g * 2))
    a = 5
    for t in range(1, 5):
        for g in range(1, 6):
            diff[a] = r(U + 0x70e + t * 30 + g * 6) - pneed[t, g]
            a += 1
    nprod = [None] * 5
    for t in range(1, 5):
        nprod[t] = 0
        for b in range(1, mem.b(REC5 + 0x6a1 + t) + 1):
            mo = REC5 + t * 380 + b * 19 - 0x18d
            if mem.b(mo + 12) != mem.b(mo + 13):
                nprod[t] += 1
    bsn = [None] * 4
    for q in (1, 2, 3):
        bsn[q] = R(0)
        for t in range(1, 5):
            bsn[q] = bsn[q] + R(sx16(nprod[t] * mem.b(0x94a6 + t * 18 + q)))
        stock = sx32(mem.l(REC5 + 0x64e + q * 12 + 4) + mem.l(U + 0x64e + q * 12))
        diff[a] = R(stock) - bsn[q]
        a += 1
    rawu = {}
    for p in (1, 2, 3):
        for k in range(1, 5):
            rawu[k, p] = R(plan[p]) * r(0x93d2 + p * 65 + k * 6)
    rn = [None] * 5
    for k in range(1, 5):
        rn[k] = R(0)
        for p in (1, 2, 3):
            rn[k] = rn[k] + rawu[k, p]
    a = 28
    for k in range(1, 5):
        avail = r(REC5 + 0x5dc + k * 26) + R(mem.l(REC5 + 0x5e8 + k * 26))
        diff[a] = avail - rn[k]
        a += 1
    colour = {}
    for t in range(1, 5):
        for g in range(1, 6):
            d = diff[5 * t + g - 1]
            if d < R(-5000): c = 0        # colour codes (Real 0 / 100 / 200 -> byte)
            elif d < R(0): c = 100
            elif d < R(28000): c = 200
            else: c = 0
            colour[t, g] = c
    return dict(mach_need=need, mach_diff=[None] + [diff[t] for t in range(1, 5)], mach_util=util,
                pers_need=pneed, pers_diff={(t, g): diff[5 * t + g - 1] for t in range(1, 5) for g in range(1, 6)},
                bs_need=bsn, bs_diff=[None] + [diff[24 + q] for q in (1, 2, 3)],
                raw_need=rn, raw_diff=[None] + [diff[27 + k] for k in range(1, 5)], colour=colour)


# ================================================================================ transfer buffers
# OWL transfer buffers of the production dialogs, in control creation order.  Each entry:
# (buffer offset in the dialog object, type, control ids, source).  Types: 'L' Longint, 'R' Real,
# 'LB' Longint loaded from / stored to a byte field, 'PC4' 4-byte PChar (3 chars + #0).
# Sources: ('alt', off, stride) = edited alternative + off + i*stride (i = 1..n),
#          ('rec5', off, stride) = state after the last period, ('env', addr, stride, divisor).
TRANSFER = {
    'rohst': dict(buf=0x26, init='P10_0e33', store='P10_108f', inputs={0x56, 0x8e}, fields=[
        (0x26, 'R', range(8101, 8105), ('env', 0x94e1, 32, 1000000)),   # market volume [Mio]
        (0x3e, 'R', range(8105, 8109), ('env', 0x94eb, 32, None)),      # minimum price
        (0x56, 'R', range(8109, 8113), ('alt', 0x5ec, 26)),             # price offer (input)
        (0x6e, 'L', range(8113, 8117), ('rec5', 0x5e8, 26)),            # delivered last period
        (0x7e, 'LT', range(8117, 8121), ('rec5', 0x5dc, 26)),           # stock: Trunc(Real)
        (0x8e, 'L', range(8121, 8125), ('alt', 0x5d8, 26))]),           # order quantity (input)
    'masch': dict(buf=0x28, init='P10_063a', store='P10_088f', inputs={0x90}, fields=[
        (0x28, 'LB', range(205, 209), ('rec5', 0x6a1, 1)),              # machines in stock
        (0x38, 'L', range(209, 213), ('rec5', 0x6ba, 4)),               # total capacity
        (0x48, 'R', range(213, 217), ('env', 0x94aa, 18, 1000000)),     # price [Mio DM]
        (0x60, 'L', range(217, 221), ('env', 0x94b0, 18, None)),        # scrapping cost per machine
        (0x70, 'LB', range(221, 225), ('env', 0x94b8, 18, None)),       # useful life [periods]
        (0x80, 'L', range(225, 229), ('env', 0x94b4, 18, None)),        # capacity per machine
        (0x90, 'LB', range(201, 205), ('alt', 0x6a9, 1))]),             # order (input)
    'bs': dict(buf=0x28, init='P9_31af', store='P9_3316', inputs={0x40}, fields=[
        (0x28, 'L', range(101, 104), ('alt', 0x656, 12)),               # consumption (last period)
        (0x34, 'L', range(104, 107), ('alt', 0x652, 12)),               # stock
        (0x40, 'L', range(107, 110), ('alt', 0x64e, 12))]),             # purchase (input)
    'prod': dict(buf=0x28, init='P7_39a4', store='P7_3b75', inputs={0x40, 0x4c, 0x50}, fields=[
        (0x28, 'L', range(101, 104), ('rec5', 0x6e6, 4)),               # production last period
        (0x34, 'L', range(104, 107), ('rec5', 0x676, 8)),               # product stock
        (0x40, 'L', range(107, 110), ('alt', 0x67a, 8)),                # planned production (input)
        (0x4c, 'PC4', [110], ('alt', 0x6ad, 1)),                        # preference order (input)
        (0x50, 'LB', [111], ('alt', 0x6b0, 1))]),                       # maintenance rate (input)
    'hawa': dict(buf=0x28, init='P3_3d2a', store='P3_3e63', inputs={0x46}, fields=[
        (0x28, 'R', range(101, 104), ('env', 0x959f, 6, None)),         # base price of merchandise
        (0x3a, 'L', range(104, 107), ('rec5', 0x692, 4)),               # purchases last period
        (0x46, 'L', range(107, 110), ('alt', 0x692, 4))]),              # purchase (input)
}


def transfer_init(mem, dlg):
    """{buffer offset: bytes} as the dialog's init procedure fills the buffer"""
    T = TRANSFER[dlg]; U = mem.alt(); out = {}
    for off, typ, ids, src in T['fields']:
        for i, cid in enumerate(ids, start=1):
            if src[0] == 'env':
                a = src[1] + i * src[2]
            else:
                a = (U if src[0] == 'alt' else REC5) + src[1] + i * src[2]
            if typ == 'PC4':
                out[off] = bytes(mem.d[a:a + 3]) + b'\0'; continue
            sz = 6 if typ == 'R' else 4
            o = off + (i - 1) * sz
            if typ == 'R':
                if src[0] == 'env' and src[3]:
                    out[o] = to_bytes(mem.r(a) / R(src[3]))
                else:
                    out[o] = bytes(mem.d[a:a + 6])          # raw copy of the three words
            elif typ == 'L':
                out[o] = struct.pack('<i', mem.l(a))
            elif typ == 'LT':
                out[o] = struct.pack('<i', sx32(Trunc(mem.r(a))))
            elif typ == 'LB':
                out[o] = struct.pack('<i', mem.b(a))
    return out


def transfer_store(mem, dlg, buf):
    """write the input fields of the buffer (dict offset -> bytes, as transfer_init returns) back
    into the edited alternative (the original does this in the destructor (Done) of every one of
    these dialogs, i.e. also on Cancel); byte fields: the Longint must be 0..255, otherwise the
    original stops with runtime error 201 (range check)"""
    T = TRANSFER[dlg]; U = mem.alt()
    for off, typ, ids, src in T['fields']:
        if off not in T['inputs']: continue
        for i, cid in enumerate(ids, start=1):
            a = U + src[1] + i * src[2]
            if typ == 'PC4':
                mem.d[a:a + 3] = buf[off][:3]; continue
            sz = 6 if typ == 'R' else 4
            b = buf[off + (i - 1) * sz]
            if typ == 'R': mem.d[a:a + 6] = b
            elif typ == 'L': mem.d[a:a + 4] = b
            elif typ == 'LB': mem.d[a] = b[0]


# ================================================================================ 803 scrapping
def versch_line(mem, t, b, flag):
    """P9_35d4: list box line of machine b of type t (data of the state after the last period);
    flag = the scrapping flag currently in the dialog"""
    mo = REC5 + t * 380 + b * 19 - 0x18d
    s = b'    ' + StrL(t, 5) + b'      '
    s += StrL(b, 5) + b'         '
    s += b'        ' + StrR(mem.r(mo) / R(1000000), 6, 3)
    s += b'          ' + StrR(mem.r(mo + 6) / R(1000000), 6, 3)
    s += b'             ' + StrL(mem.b(mo + 13), 2) + b' (' + StrL(mem.b(mo + 12), 2) + b')'
    cap = b'     0' if mem.b(mo + 13) == mem.b(mo + 12) else StrL(mem.l(mo + 14), 6)
    s += b'             ' + cap
    s += b'            ' + (b' ja ' if flag else b'nein')
    return s[:255]


def versch_toggle(mem, t, b, flags):
    """P9_39d6 (double click): toggles flags[t, b] (0 <-> 1) unless the machine's remaining life in
    the edited alternative is 0 (it is scrapped anyway)"""
    U = mem.alt()
    if mem.b(U + t * 380 + b * 19 - 0x18d + 13) != 0:
        flags[t, b] = 0 if flags[t, b] else 1
    return flags
