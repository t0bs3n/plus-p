"""SP2.EXE personnel area, part 2: Bedarf (requirement planning), Einsatz (assignment), Entwicklung
(qualification / in-house training), Freisetzung (short-time work, dismissal, early retirement,
Mindereinsatz), severance pre-computation and the stock statistics.

Spec: $S/spec/personal_2.md.  Verified against the original in the emulator by
sp2ref/test_personal2.py (python3 -I sp2ref/test_personal2.py from $S/port).

Conventions
  * A personnel record is a 95-byte bytearray (layout: PersRec below, same as LE1's G_52a3 and SP2's
    buffer G_4a07).  "persons" = list of such records in file order (persdat\\MU<u>_P<n>.DAT, the
    working copy of the alternative being edited).
  * `ds` is a bytearray copy of SP2's 64 KiB data segment (or anything indexable with the same
    addresses); the procedures read the alternative record, the previous-period record, the
    environment and the MA_P table at their original DS addresses (constants below).
  * All Real arithmetic is Real48-exact (r48.R); Round = round half away from zero (BP Round).
  * Function names carry the original procedure name.
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from r48 import R, q, to_bytes, from_bytes, rint
from bprt import Round, Trunc, StrL, StrR, RunError

# ----------------------------------------------------------------------------- DS addresses (SP2)
ALT_BASE = 0x457b            # + k*3263: decision alternative k = 1..4 (company record, LE1 layout)
ALT_SIZE = 3263
PREV = 0x8536                # unchanged fifth company record (state after the last period)
ENV = 0x93f5                 # environment record of the current period (991 bytes)
COMPANY = 0x9cb3             # int  company number u
NCOMP = 0x9cb5               # byte number of companies
PERIOD = 0x9cb6              # int  current period n (persdat\MU<u>_P<n>.DAT is the working file)
CUR_ALT = 0x9fa6             # int[u] alternative being edited
# MA_P table (persdat\MA_P<n>.DAT, 840 bytes) loaded to DS 0x4560 (LE1: 0x4dfc), q = 0..10
MA_QCOST = 0x4560            # Real[q] qualification cost q -> q+1
MA_QDOWN = 0x45a2            # Real[q] duration of a qualification (periods)
MA_NOTICE = 0x45e4           # int[q]  notice period (periods)
MA_ITCOST = 0x45fa           # Real[q] in-house training cost per LG percent point
MA_MINWAGE = 0x485e          # Real[q] tariff wage (DM/h, q<=4) / minimum salary (DM/period, q>=5)
MA_RETAGE = 0x48a0           # int     retirement age
MA_EARLYAGE = 0x48a2         # int     earliest early-retirement age
# environment (SP2 DS = LE1 DS - 0x89c)
ENV_MIN = 0x93ba             # Real  [p*65 + t*6] machine minutes of type t per unit of product p
ENV_RAW = 0x93d2             # Real  [p*65 + b*6] raw material b per unit of product p
ENV_BSNEED = 0x94a6          # byte  [t*18 + c]   operating material c per productive machine of type t
ENV_STAFF = 0x95b1           # int   [t*10 + g*2] minutes of qualification a(g-1) per machine minute of type t

# company record offsets (relative to the record)
U_PLAN = 0x67a               # Longint [p*8] planned production quantity
U_MAINT = 0x6b1              # byte maintenance rate %
U_BSBUY = 0x64e              # Longint [c*12] operating-material purchases
U_MIN = 0x70e                # Real [t*30 + g*6] production minutes of a(g-1) on machine t
U_HEADCOUNT = 0xa06          # int head count
U_BUDGET_MKT = 0xa32         # Real [i*6], i = 1..3  (advertising budgets)
U_BUDGET_FE = 0xaad          # Real [i*6]            (R&D budgets)
U_BUDGET_VT = 0xa71          # Real [i*6]            (sales budgets)
O_MACH = 0x6a1               # byte [t] machines of type t
O_CAP = 0x6ba                # Longint [t*4] productive capacity
O_BSSTOCK = 0x652            # Longint [c*12]
O_RAWSTOCK = 0x5dc           # Real [b*26]
O_RAWDELIV = 0x5e8           # Longint [b*26]

C0 = R(0.0)
C100 = R(100.0)
C1000 = R(1000.0)
C20 = R(20.0)
C15 = R(1.5)
C11 = from_bytes(bytes([0x81, 0xcd, 0xcc, 0xcc, 0xcc, 0x0c]))   # Real48 1.1 (= 1.1000000000003638)
C075 = R(0.75)
C60 = 60
SENT = 0x9c4                 # 2500: 'no leaving period' sentinel in rec+0x34


def s16(v):
    v &= 0xffff
    return v - 0x10000 if v & 0x8000 else v


class Buf:
    """typed view on a bytearray"""
    def __init__(s, data, base=0): s.d = data; s.base = base
    def r(s, o): o += s.base; return from_bytes(bytes(s.d[o:o + 6]))
    def setr(s, o, v): o += s.base; s.d[o:o + 6] = to_bytes(q(v))
    def l(s, o): o += s.base; return struct.unpack_from('<i', s.d, o)[0]
    def w(s, o): o += s.base; return struct.unpack_from('<h', s.d, o)[0]
    def setw(s, o, v): o += s.base; struct.pack_into('<H', s.d, o, v & 0xffff)
    def b(s, o): return s.d[o + s.base]
    def sb(s, o): v = s.d[o + s.base]; return v - 256 if v >= 128 else v
    def setb(s, o, v): s.d[o + s.base] = v & 0xff


class PersRec(Buf):
    """95-byte personnel record (persdat\\MU<u>_P<n>.DAT, A_P<n>.DAT, BES_U<u>.DAT)"""
    def __init__(s, data): Buf.__init__(s, data if isinstance(data, bytearray) else bytearray(data), 0)
    pnr = property(lambda s: s.w(0x00))
    age = property(lambda s: s.w(0x02))
    name = property(lambda s: bytes(s.d[0x05:0x05 + s.d[0x04]]))
    q = property(lambda s: s.sb(0x14))              # qualification 0..10 (a0..a4, b0..b5)
    wage = property(lambda s: s.r(0x15))            # DM/h (a) or DM/period (b)
    pos = property(lambda s: s.sb(0x1b))            # 0..3 machine type, 4 Mkt, 5 F&E, 6 Vertr, 7 Verw, 8 new
    lg = property(lambda s: s.r(0x1c))              # Leistungsgrad %
    hours = property(lambda s: s.w(0x22))           # contractual hours per period
    ot_premium = property(lambda s: s.r(0x24))      # overtime premium %
    overtime = property(lambda s: s.w(0x2a))        # overtime hours per period
    severance = property(lambda s: s.r(0x2c))      # Abfindung (preset by SP2, used by LE1)
    dept = property(lambda s: s.b(0x32))            # written by the Einsatz window only, never read
    ku = property(lambda s: s.b(0x33))              # 'KÜ' dismissed / resigned (with P: early retirement)
    leave = property(lambda s: s.w(0x34))           # period of leaving (2500 = none / training marker)
    qu = property(lambda s: s.b(0x36))              # qualification measure
    me = property(lambda s: s.b(0x37))              # Mindereinsatz (q already lowered by one)
    kr = property(lambda s: s.b(0x38))              # sick
    p = property(lambda s: s.b(0x39))               # retirement ('P'); with KÜ = early retirement
    ka = property(lambda s: s.b(0x3a))              # short-time work
    ka_hours = property(lambda s: s.w(0x3b))        # short-time hours (kept one period after KA)
    it = property(lambda s: s.b(0x3d))              # in-house training (Fortbildung)
    it_cost = property(lambda s: s.r(0x3e))         # cost of the in-house training
    cost = property(lambda s: s.r(0x4a))
    hired = property(lambda s: s.w(0x50))           # period of hiring (set by SP2 Beschaffung)
    culture = property(lambda s: s.r(0x53))
    target_lg = property(lambda s: s.r(0x59))       # LG after the in-house training / 100 after a passed QU


# =============================================================================== 1. BEDARF
ADMIN_WEIGHTS = (1, 1, 3, 2, 1)       # b0 : b1 : b2 : b3 : b4


def P12_14f5(U):
    """Target staffing of the administration (Soll-Bestand), nested in the paint routine P12_1894.
    U = alternative company record (Buf).  Returns (base[1..4], target[1..4][1..5]) where row
    1 = Marketing (sum of the three advertising budgets / 20000), 2 = F&E (R&D budgets / 20000),
    3 = Vertrieb (sales budgets / 20000), 4 = Verwaltung (head count div 20 + 1); target[i][j] =
    Round(base_i / 8 * w_j) with the weights 1:1:3:2:1 for b0..b4."""
    tot = sum(ADMIN_WEIGHTS)
    sums = []
    for off in (U_BUDGET_MKT, U_BUDGET_FE, U_BUDGET_VT):
        acc = C0
        for i in range(1, 4):
            acc = U.r(off + i * 6) + acc
        sums.append(acc)
    base = [None] + [s16(Round((x / C1000) / C20)) for x in sums]
    base.append(s16(int(U.w(U_HEADCOUNT) / 20) + 1))      # div truncates toward zero
    target = [None]
    for i in range(1, 5):
        target.append([None] + [s16(Round((R(base[i]) / R(tot)) * R(w))) for w in ADMIN_WEIGHTS])
    return base, target


def b5_target(headcount, b5_count):
    """P12_1894, management cell: target number of b5 (Geschäftsführung) by head count and the cell
    colour value (0 red, 100 yellow, 200 green) for the actual number of assigned b5."""
    if headcount <= 100:
        t = 1
        col = {1: 200, 0: 0}.get(b5_count, 100 if 2 <= b5_count <= 5 else 0)
    elif headcount <= 500:
        t = 2
        col = {1: 100, 0: 0, 2: 200}.get(b5_count, 100 if 3 <= b5_count <= 6 else 0)
    else:
        t = 3
        col = 0 if 0 <= b5_count <= 1 else {2: 100, 3: 200}.get(b5_count, 100 if 4 <= b5_count <= 7 else 0)
    return t, col


def P12_1894(U, counts):
    """Administration requirement grid: counts = the 27 cell counts of P13_0213 (index 0..24 =
    department rows Mkt/F&E/Vertr/Verw/new x b0..b4, 25 = assigned b5, 26 = new b5).  Returns the
    list of painted cells (row, col, text, colour) in paint order; colour value 200 green (actual >=
    target), 100 yellow (some but too few), 0 red (none and target > 0).  Text = StrL(target, 3)."""
    base, target = P12_14f5(U)
    out = []
    k = 0
    for i in range(1, 5):
        for j in range(1, 6):
            k += 1
            a = counts[k - 1]
            if a >= target[i][j]: col = 200
            elif a != 0: col = 100
            else: col = 0
            out.append((i, j, StrL(target[i][j], 3), col))
    t, col = b5_target(U.w(U_HEADCOUNT), counts[25])
    out.append((4, 6, StrL(t, 3), col))
    return out


def colour_rgb(v):
    """P12_1ec7: colour value 0..200 -> RGB (r = 200 - v, g = v, both raised together until one
    reaches 200, b = 0): 0 -> red (200,0,0), 100 -> yellow (200,200,0), 200 -> green (0,200,0)."""
    r = Trunc(R(200) - q(v)) & 0xffff; g = Trunc(q(v)) & 0xffff
    r = s16(r); g = s16(g)
    while r < 200 and g < 200:
        r += 1; g += 1
    return (r & 0xff, g & 0xff, 0)


def P12_1f82(U, persons):
    """Available production minutes per machine type t (1..4) and qualification a0..a4 (g = 1..5),
    written into the alternative record U[0x70e + t*30 + g*6] (same formula as LE1 P8_54de step 1):
    persons with q 0..4, assigned to a machine (pos 0..3), not in qualification (QU) and not sick
    (KR) contribute hours*60*LG/100, plus overtime*60*LG/100, or minus KA-hours*60*LG/100 when on
    short-time work.  Returns the number of records read (the original leaves it in G_4ca7)."""
    for g in range(1, 6):
        for t in range(1, 5):
            U.setr(U_MIN + t * 30 + g * 6, C0)
    for rec in persons:
        p = PersRec(rec)
        if not (0 <= p.q <= 4): continue
        if p.qu or p.kr: continue
        if p.pos + 1 > 4: continue
        o = U_MIN + (p.pos + 1) * 30 + (p.q + 1) * 6
        a = U.r(o) + ((R(s16(p.hours * 60)) * p.lg) / C100)
        if p.ka:
            U.setr(o, a - ((R(s16(p.ka_hours * 60)) * p.lg) / C100))
        else:
            U.setr(o, a + ((R(s16(p.overtime * 60)) * p.lg) / C100))
    return len(persons)


def P12_2473(ds, k, persons):
    """Production requirement (Bedarf) and difference grid of the Personaleinsatz window.
    ds = DS image, k = alternative.  Recomputes the available minutes (P12_1f82, written into the
    alternative record), then for machine type t and qualification g:
        need_t      = sum_p ENV_MIN[p][t] * planned_p            (machine minutes of type t)
        Bedarf[t,g] = need_t * ENV_STAFF[t][g]                   (minutes of a(g-1) required)
        Diff[t,g]   = available[t,g] - Bedarf[t,g]
        colour      = 0 if Diff < -5000, 100 if Diff < 0, 200 if Diff < 28000, else 0
    Returns dict with need, bedarf, diff, colours (20 bytes, index (t-1)*5 + g-1, as written to the
    caller's array), the painted texts (StrR(x, 8, 0)) and the side results the original computes but
    never shows (capacity slack, utilisation %, operating-material and raw-material balance)."""
    G = Buf(ds)
    U = Buf(ds, ALT_BASE + k * ALT_SIZE)
    O = Buf(ds, PREV)
    P12_1f82(U, persons)
    m78 = {}
    for p in range(1, 4):
        for t in range(1, 5):
            m78[p, t] = G.r(ENV_MIN + p * 65 + t * 6) * R(U.l(U_PLAN + p * 8))
    need = {}
    for t in range(1, 5):
        acc = C0
        for p in range(1, 4):
            acc = acc + m78[p, t]
        need[t] = acc
    slack = {t: (R(O.l(O_CAP + t * 4)) * (R(U.b(U_MAINT)) / C100)) - need[t] for t in range(1, 5)}
    util = {t: ((need[t] / R(O.l(O_CAP + t * 4))) * C100) if O.l(O_CAP + t * 4) != 0 else C0 for t in range(1, 5)}
    bedarf = {}; diff = {}
    for t in range(1, 5):
        for g in range(1, 6):
            bedarf[t, g] = need[t] * R(G.w(ENV_STAFF + t * 10 + g * 2))
    for t in range(1, 5):
        for g in range(1, 6):
            diff[t, g] = U.r(U_MIN + t * 30 + g * 6) - bedarf[t, g]
    # unused side computations (operating material, raw material)
    nprod = {}
    for t in range(1, 5):
        c = 0
        for b in range(1, O.b(O_MACH + t) + 1):
            o = t * 380 + b * 19 - 0x181             # machine record +12 (total life) / +13 (remaining)
            if O.b(o) != O.b(o + 1): c += 1
        nprod[t] = c
    bs = {}
    for c in range(1, 4):
        acc = C0
        for t in range(1, 5):
            acc = acc + R(s16(nprod[t] * G.b(ENV_BSNEED + t * 18 + c)))
        bs[c] = R(O.l(O_BSSTOCK + c * 12) + U.l(U_BSBUY + c * 12)) - acc
    raw = {}
    for b in range(1, 5):
        acc = C0
        for p in range(1, 4):
            acc = acc + R(U.l(U_PLAN + p * 8)) * G.r(ENV_RAW + p * 65 + b * 6)
        raw[b] = (O.r(O_RAWSTOCK + b * 26) + R(O.l(O_RAWDELIV + b * 26))) - acc
    colours = []
    texts = []
    for t in range(1, 5):
        for g in range(1, 6):
            d = diff[t, g]
            if d < -5000: c = 0
            elif d < 0: c = 100
            elif d < 28000: c = 200
            else: c = 0
            colours.append(c)
            texts.append((t, g, StrR(bedarf[t, g], 8, 0), StrR(d, 8, 0)))
    return dict(need=need, bedarf=bedarf, diff=diff, colours=colours, texts=texts,
                slack=slack, util=util, bs_balance=bs, raw_balance=raw, productive_machines=nprod)


# =============================================================================== 2. EINSATZ
def P13_0029(persons):
    """Production grid counts: 25 strings (StrL(n)) for cell k = row*5 + g + 1, row 0..3 = machine
    type, row 4 = new (pos 8), g = a0..a4; persons in qualification or sick are not counted."""
    cnt = [0] * 26
    rowof = {0: 0, 1: 1, 2: 2, 3: 3, 8: 4}
    for rec in persons:
        p = PersRec(rec)
        if p.qu or p.kr: continue
        if 0 <= p.q <= 4 and p.pos in rowof:
            cnt[rowof[p.pos] * 5 + p.q + 1] += 1
    return [StrL(cnt[k]) for k in range(1, 26)], cnt[1:]


def P13_0213(persons):
    """Administration grid counts: 27 values, k = row*5 + (q-5) + 1 for b0..b4 with row 0..3 =
    Marketing/F&E/Vertrieb/Verwaltung (pos 4..7), row 4 = new (pos 8); k = 26: b5 assigned (any pos
    except 8), k = 27: b5 new.  Returns (strings[27], ints[27]); the int array is what P12_1894 gets."""
    cnt = [0] * 28
    for rec in persons:
        p = PersRec(rec)
        if p.qu or p.kr: continue
        if 5 <= p.q <= 9:
            row = {4: 0, 5: 1, 6: 2, 7: 3, 8: 4}.get(p.pos)
            if row is not None: cnt[row * 5 + (p.q - 5) + 1] += 1
        elif p.q == 10:
            cnt[27 if p.pos == 8 else 26] += 1
    return [StrL(cnt[k]) for k in range(1, 28)], cnt[1:]


def ot_lg_delta(new, old):
    """P13_2407: LG change table for an overtime change old -> new (hours); the returned d is
    subtracted from LG (negative = LG rises).  In the shipped SP2 `new` is always 0 (the overtime
    input was removed), so only the `new < old` column with new < 10 is reachable."""
    d = 0
    if new == old: d = 0
    if new < old:
        if new >= 60: d = 0
        if 40 <= new < 60: d = -2 if old >= 60 else 0
        if 20 <= new < 40:
            d = -3 if old >= 60 else (-1 if old >= 40 else 0)
        if 10 <= new < 20:
            d = -4 if old >= 60 else (-2 if old >= 40 else (-1 if old >= 20 else 0))
        if new < 10:
            d = -4 if old >= 60 else (-3 if old >= 40 else (-4 if old >= 20 else (-3 if old >= 10 else 0)))
    if new > old:
        if new < 10: d = 0
        if 10 <= new < 20: d = 3 if old < 10 else 0
        if 20 <= new < 40: d = 4 if old < 10 else (1 if old < 20 else 0)
        if 40 <= new < 60: d = 5 if old < 10 else (2 if old < 20 else (1 if old < 40 else 0))
        if new >= 60:
            if old < 10: d = 7
            elif old < 20: d = 4
            elif old < 40: d = 3
            elif old < 60: d = 2
            if old > 60: d = 0
    return d


def P13_2407(rec, row, transfers, new_overtime=0):
    """Assign the person `rec` (dragged from the list) to row 1..4 of its grid column.
    a-levels: row = machine type (pos row-1); b-levels: row 1..4 = Marketing, F&E, Vertrieb,
    Verwaltung (pos 3+row).  Returns the new transfer counter ('Umsetzungen', fin\\ums<u>_<k>.idt).
    Rules: a person already placed (pos != 8) who changes place counts as a transfer and loses 3 LG
    points; a-levels additionally get the overtime adjustment ot_lg_delta(new, old) and overtime :=
    new (always 0 in the shipped program).  LG is only changed if the delta is below the LG."""
    p = PersRec(rec)
    if 0 <= p.q <= 4:
        target = row                               # 1..4
        a = new_overtime
        d = ot_lg_delta(a, p.overtime)
        if p.ka and a > 0:
            a = 0; p.setw(0x2a, 0)                 # 'Bei Kurzarbeit sind Überstunden unzulässig.' (dead)
        # a > 90 and not KA: message 'Mehr als 90 Überstunden sind unzulässig.' (dead, no clamp)
    else:
        target = None; d = 0
    if 5 <= p.q <= 10:
        target = row + 4
    if target is None:
        return transfers
    if p.pos != 8 and target - 1 != p.pos:
        transfers += 1
        d += 3
    p.setb(0x1b, target - 1)
    if 1 <= target <= 4:
        if not (R(d) >= p.lg):
            p.setr(0x1c, p.lg - R(d))
        p.setw(0x2a, a)
        p.setb(0x32, 4)
    if 5 <= target <= 8:
        p.setb(0x32, target - 5)
    return transfers


def list_filter(persons, qsel, possel, b5_all=True):
    """P13_1c74: persons shown in the Einsatz list for the selected cell (q, pos): not QU, not KR,
    q = qsel and pos = possel; for the b5 column (qsel = 10) with possel != 8 all b5 not new.
    b5_all=False: the simpler filter used when P13_2407 rewrites the list after a drop."""
    out = []
    for rec in persons:
        p = PersRec(rec)
        if p.qu or p.kr: continue
        if p.q == qsel and p.pos == possel: out.append(rec)
        elif b5_all and qsel == 10 and p.q == 10 and p.pos != 8 and possel != 8: out.append(rec)
    return out


def einsatz_list_line(rec, production):
    """P13_1c74: list line 'PNR Name  [hh Std]  LG: nnn%' (hours = hours - KA hours, or hours +
    overtime, shown for a-levels in the production view only)."""
    p = PersRec(rec)
    s = StrL(p.pnr, 3) + b' ' + p.name
    while len(s) < 19: s += b' '
    if production:
        h = b''
        if 0 <= p.q <= 4:
            h = StrL(p.hours - p.ka_hours, 3) if p.ka else StrL(p.hours + p.overtime, 3)
        s += h + b' Std'
    while len(s) < 24: s += b' '
    return s + b'LG: ' + StrL(Round(p.lg), 3) + b'%'


# ======================================================================= 3. KARTEI: checks and actions
MSG = {
    1: 'Da dieser Arbeiter das Mindestalter für eine Frühpensionierung noch nicht erreicht hat, ist diese Eingabe nicht möglich !',
    2: 'Da dieser Arbeiter der niedrigsten Qualifikationsstufe in der Verwaltung/Produktion angehört, ist eine Minderqualifikation nicht mehr möglich !',
    3: 'Da diese Kündigung schon angelaufen ist, kann sie nicht mehr zurückgenommen werden ! Der Arbeiter verläßt nach der Kündigungsfrist das Unternehmen.',
    4: 'Da dieser Arbeiter, bediingt durch Kündigung oder Pensionierung in der nächsten Periode das Unternehmen verläßt, ist die Maßnahme nicht durchführbar.',
    5: 'Da dieser Arbeiter in der nächsten Periode weitergebildet wird und damit nicht einsetzbar ist, ist der Mindereinsatz nicht sinnvoll.',
    6: 'Da dieser Arbeiter für die nächste Periode pensioniert ist und das Unternehmen verläßt, kann er nicht mehr gekündigt werden.',
    7: 'Da dieser Mitaarbeiter das gesetzliche Pensionsalter erreicht hat, ist eine Rücknahme der Pensionierung nicht mehr möglich.',
    8: 'Da diesem Miitarbeiter schon die Kündigung ausgesprochen wurde, kann er deshalb nicht gleichzeitig frühpensioniert werden.',
    9: 'Da dieser Mitarbeiter fortgebildet bzw. qualifiziert  wird, ist eine Kündigung zu diesem Zeitpunkt  nicht sinnvoll.',
    10: 'Da dieser Mitarbeiiter bereits frühpensioniert wird, ist eine Kündigung nicht möglich.',
    12: 'FRÜHPENSIONIERUNG / Dieser Mitarbeiter kann nicht entwickelt werden.',
    13: 'K R A N K H E I T / Dieser Mitarbeiter kann nicht entwickelt werden.',
    14: 'K Ü N D I G U N G / Dieser Mitarbeiter kann nicht entwickelt werden.',
    15: 'Dieser Mitarbeiter ist in dieser Periode gesperrt, da er letzte Periode schon entwickelt wurde.',
    16: 'Dieser Mitarbeiter kann nicht mehr weiter qualifiziert werden! ==> höchste Qualifikationsstufe!',
    17: 'Dieser Mitarbeiter befindet sich gerade auf einem Qualifizierungslehrgang.',
    18: 'Dieser Mitarbeiter ist aufgrund der letzten Entwicklungsmaßnahme noch gesperrt.',
    19: 'Dieser Mitarbeiter ist schon für ein Inhouse Training vorgesehen.',
}


def qual_end(ds, q_):
    """Trunc(period + duration[q]) as int16 (rec+0x34 of a person put into qualification)"""
    G = Buf(ds)
    return Trunc(R(G.w(PERIOD)) + G.r(MA_QDOWN + q_ * 6))


def P14_0803(ds, rec):
    """Pre-check 'Qualifizieren' (later rules override earlier ones): 16 highest level (a4, b5);
    17 on a course started earlier (QU and leave != Trunc(period + duration[q])); 18 blocked by the
    last development (no QU, no IT, target LG <> 0); 12/13/14 early retirement / sick / dismissal;
    19 in-house training already planned.  0 = allowed."""
    p = PersRec(rec)
    c = 0
    if p.q in (4, 10): c = 16
    if p.qu and p.leave != qual_end(ds, p.q): c = 17
    if not p.qu and not p.it and p.target_lg != 0: c = 18
    if p.ku == 1 or p.kr:
        c = 12
        if p.p: c = 12
        elif p.kr: c = 13
        else: c = 14
    if p.it: c = 19
    return c


def P14_0a31(ds, rec):
    """Pre-check 'Fortbildung' (in-house training): 12/13/14 as above; 15 blocked (developed last
    period: no QU, no IT, target LG <> 0); 17 qualification running.  0 = allowed."""
    p = PersRec(rec)
    c = 0
    if p.ku == 1 or p.kr:
        if p.p: c = 12
        elif p.kr: c = 13
        else: c = 14
    if not p.qu and not p.it and p.target_lg != 0: c = 15
    if p.qu: c = 17
    return c


def P14_09c7(ds, rec):
    """Pre-check 'Entlassung': not dismissed: 6 retired (P without KÜ), 9 in QU or IT;
    dismissed: 10 early retirement, 3 notice already running (leave <> 0).  0 = allowed."""
    p = PersRec(rec)
    c = 0
    if p.ku == 0:
        if p.p == 1: c = 6
        elif p.qu == 1 or p.it == 1: c = 9
    elif p.ku == 1:
        if p.p: c = 10
        elif p.leave != 0: c = 3
    return c


def P14_0970(ds, rec):
    """Pre-check 'Frühpensionierung': not P: 1 younger than the early-retirement age, 8 dismissed;
    P set: 7 legal retirement age reached (cannot be withdrawn).  0 = allowed."""
    G = Buf(ds); p = PersRec(rec)
    c = 0
    if p.p == 0:
        if p.age < G.w(MA_EARLYAGE): c = 1
        elif p.ku == 1: c = 8
    elif p.p == 1:
        if p.age >= G.w(MA_RETAGE): c = 7
    return c


def P14_0900(ds, rec):
    """Pre-check 'Mindereinsatz' (only when not yet set): 2 lowest level (a0, b0); 4 retiring
    (P) or dismissed with leave = period - 1 (sic, see spec); 5 in qualification.  0 = allowed."""
    G = Buf(ds); p = PersRec(rec)
    c = 0
    if p.me == 0:
        if p.q in (0, 5): c = 2
        elif p.p == 1 or (p.ku == 1 and s16(G.w(PERIOD) - 1) == p.leave): c = 4
        elif p.qu == 1: c = 5
    return c


def P14_12b2(ds, rec, mode):
    """Button 110 of the Kartei (toggle the measure of `mode`; mode 7 = show the pre-check message,
    not modelled here).  Returns the message code shown (0 = none); rec is changed in place.
      0 Qualifizieren: QU off -> QU := 0, leave := 0 if leave <= 1000; QU on -> QU := 1,
        leave := Trunc(period + duration[q]).
      2 Entlassung: KÜ toggled (LG and leave period are applied when the card is closed, P14_15ce).
      3 Frühpensionierung: off->on needs age >= early age (msg 1) and no KÜ (msg 8), sets P and KÜ;
        on->off refused at the legal age (msg 7), clears P (and KÜ).
      4 Mindereinsatz: on: q := q-1, ME := 1 (refused: msg 2/4/5); off: q := q+1, ME := 0."""
    G = Buf(ds); p = PersRec(rec)
    msg = 0
    if mode == 2:
        if p.ku == 0: p.setb(0x33, 1)
        elif p.ku == 1: p.setb(0x33, 0)
    if mode == 3:
        if p.p == 0:
            if p.age < G.w(MA_EARLYAGE): msg = 1
            elif p.ku == 1: msg = 8
            else: p.setb(0x39, 1); p.setb(0x33, 1)
        elif p.p == 1:
            if p.age >= G.w(MA_RETAGE): msg = 7
            elif p.ku: p.setb(0x39, 0); p.setb(0x33, 0)
            else: p.setb(0x39, 0)
    if mode == 0:
        if p.qu:
            p.setb(0x36, 0)
            if not p.leave > 1000: p.setw(0x34, 0)
        else:
            p.setb(0x36, 1)
            p.setw(0x34, qual_end(ds, p.q) & 0xffff)
    if mode == 4:
        if p.me == 0:
            if p.q in (0, 5): p.setb(0x37, 0); msg = 2
            elif p.p == 1 or (p.ku == 1 and s16(G.w(PERIOD) - 1) == p.leave): p.setb(0x37, 0); msg = 4
            elif p.qu == 1: p.setb(0x37, 0); msg = 5
            else: p.setb(0x37, 1)
        elif p.me == 1:
            p.setb(0x37, 0)
            if not 0 <= p.q + 1 <= 10: raise RunError(201)     # {$R+} range check (unreachable in play)
            p.setb(0x14, p.q + 1)
        if p.me:
            if not 0 <= p.q - 1 <= 10: raise RunError(201)
            p.setb(0x14, p.q - 1); p.setb(0x37, 1)
    return msg


def kartei_init(ds, rec, mode):
    """P14_0ad7 (data part): clears a stale leave period (0 < leave < period -> 0) and returns the
    card state: 'lg0' = the LG shown as 'current' (Round(LG/0.75) while a dismissal is pending,
    i.e. KÜ set, or leave pending without KÜ/QU/IT; else Round(LG)), and for mode 1 the training
    state base/target/delta (an already planned in-house training is undone in the buffer:
    LG := base = LG + (target - LG) div 2)."""
    G = Buf(ds); p = PersRec(rec)
    period = G.w(PERIOD)
    if p.leave != 0 and p.leave < period: p.setw(0x34, 0)
    if p.ku != 0:
        lg0 = s16(Round(p.lg / C075))
    elif p.leave != 0 and not p.it and not p.qu and p.leave != SENT:
        lg0 = s16(Round(p.lg / C075))
    else:
        lg0 = s16(Round(p.lg))
    st = dict(lg0=lg0, delta=0)
    if mode == 1:
        if p.it:
            rl = Round(p.lg); rt = Round(p.target_lg)
            base = s16(rl + int((rt - rl) / 2))
            p.setr(0x1c, R(base))
        else:
            base = s16(Round(p.lg))
        tgt = s16(Round(p.target_lg))
        delta = s16(Round(R(tgt - base))) if p.it else 0
        st.update(base=base, target=tgt, delta=delta)
    if mode == 5:
        a = p.q <= 4
        mn = G.r(MA_MINWAGE + p.q * 6)
        st.update(wage_min=Round(mn) if a else Round(mn / C1000), wage_max=200 if a else 900)
    return st


def fortbildung_preview(ds, rec, base, delta):
    """P14_2c3d (scrollbar 120, delta = 15 - position, 0..15): target LG := base + delta is written
    to rec+0x59 immediately; texts: LG '<base - delta> % ==> <base + delta> %' and
    'Kosten : <delta * ITcost[q]> DM ' (StrR width 5, 0 decimals)."""
    G = Buf(ds); p = PersRec(rec)
    tgt = s16(delta + base)
    p.setr(0x59, R(tgt))
    t1 = StrL(s16(base * 2 - tgt)) + b' %' + b' ==> ' + StrL(tgt, 2) + b' %'
    t2 = b'Kosten : ' + StrR(R(delta) * G.r(MA_ITCOST + p.q * 6), 5, 0) + b' DM '
    return t1, t2


def P14_15ce(ds, rec, mode, delta=0):
    """Closing the Kartei (destructor) applies:
      mode 1 (Fortbildung): 0 < delta <= 15 -> IT := 1, target LG := LG + delta, LG := LG - delta
        (the training period itself runs at reduced LG), cost rec+0x3e := delta * ITcost[q],
        leave := 2500 unless QU; otherwise IT, target and cost cleared, leave := 0 unless QU.
      mode 2 (Entlassung): KÜ set and leave in (0, 2500): leave := period + notice[q], LG *= 0.75;
        KÜ cleared and leave - period = notice[q]: leave := 0, LG /= 0.75."""
    G = Buf(ds); p = PersRec(rec)
    period = G.w(PERIOD)
    if mode == 1:
        if 0 < delta <= 15:
            p.setb(0x3d, 1)
            p.setr(0x59, R(delta) + p.lg)
            p.setr(0x1c, p.lg - R(delta))
            p.setr(0x3e, R(delta) * G.r(MA_ITCOST + p.q * 6))
            if not p.qu: p.setw(0x34, SENT)
        else:
            p.setr(0x59, C0); p.setr(0x3e, C0); p.setb(0x3d, 0)
            if not p.qu: p.setw(0x34, 0)
    if mode == 2:
        notice = G.w(MA_NOTICE + p.q * 2)
        if p.ku == 1 and (p.leave == 0 or p.leave == SENT):
            p.setw(0x34, notice + period)
            p.setr(0x1c, p.lg * C075)
        elif p.ku == 0 and s16(p.leave - period) == notice:
            p.setw(0x34, 0)
            p.setr(0x1c, p.lg / C075)


def kartei_costs(ds, rec, mode):
    """P14_1934 cost lines: mode 0 'Entstehende Kosten:' StrR(QCOST[q], 5, 2); mode 1 'Kosten : '
    StrR(delta*ITcost) (see fortbildung_preview); modes 2/3 'Abfindungskosten : ' StrR(sev, 10, 2)
    (mode 3: sev * 1.1) + ' DM'."""
    G = Buf(ds); p = PersRec(rec)
    if mode == 0:
        return b'Entstehende Kosten:' + StrR(G.r(MA_QCOST + p.q * 6), 5, 2)
    if mode == 2:
        return b'Abfindungskosten : ' + StrR(p.severance, 10, 2) + b' DM'
    if mode == 3:
        return b'Abfindungskosten : ' + StrR(p.severance * C11, 10, 2) + b' DM'
    return b''


def P10_125c(ds, persons):
    """Severance pre-computation, run when the personnel window opens and persdat\\ABF<u>.DAT
    records that it has not yet run for this alternative in this period.  Per person:
        base = Int(1.5 * wage * hours) (q 0..4)  or  Int(1.5 * salary) (q >= 5)
        severance := max(severance, base)
        if period - hired >= 4: severance := Int((period - hired)/4 * 1.1 * severance)
    (compounds from period to period because the stored value is the starting point)."""
    G = Buf(ds)
    period = G.w(PERIOD)
    for rec in persons:
        p = PersRec(rec)
        if p.q in (0, 1, 2, 3, 4):
            x = rint((C15 * p.wage) * R(p.hours))
        else:
            x = rint(C15 * p.wage)
        if not (x <= p.severance):
            p.setr(0x2c, x)
        dd = s16(period - p.hired)
        if not dd < 4:
            p.setr(0x2c, rint(((R(dd) / R(4)) * C11) * p.severance))


def P10_1e58_retire(ds, persons):
    """List fill of the personnel window: a person whose age equals the retirement age exactly is
    flagged P (rec+0x39 := 1) and the record written back."""
    G = Buf(ds)
    for rec in persons:
        p = PersRec(rec)
        if G.w(MA_RETAGE) == p.age: p.setb(0x39, 1)


QNAME = [b'a0', b'a1', b'a2', b'a3', b'a4', b'b0', b'b1', b'b2', b'b3', b'b4', b'b5']


def P14_010f(rec):
    """Personnel list line (main window list, Kartei field 111):
    'PNR(3) Name(padded to 15) q  LG(3) (age J) place flags' (text bytes in cp1252)."""
    p = PersRec(rec)
    if p.pnr == 0: return b' ' * 73
    s = StrL(p.pnr, 3)
    nm = p.name
    if len(nm) < 15 and len(nm) + 1 <= 15: nm = nm + b' ' * (15 - len(nm))
    s += b' ' + nm
    s += QNAME[p.q] if 0 <= p.q <= 10 else b''
    s += b'  ' + StrR(p.lg, 3, 0)
    s += b' (' + StrL(p.age, 2) + b'J)'
    pl = {0: b' Ma1 ', 1: b' Ma2 ', 2: b' Ma3 ', 3: b' Ma4 ', 4: b' Mark', 5: b' F&E ', 6: b' Vert',
          7: b' Verw', 8: b' neu '}.get(p.pos, b'')
    if p.q == 10: pl = b' GF  '
    s += pl
    if p.kr:
        s += b' krank'
    else:
        if p.qu: s += b' Qualifizierung'
        if p.it: s += b'Inhouse Train.'
    if p.ku and p.p: s += b' Fr\xfchpensionierung'
    if p.ku and not p.p: s += b' Kuendigung'
    if p.p and not p.ku: s += b' ges. Pensionierung'
    if p.ka: s += b' Kurzarbeit'
    if p.me: s += b' Mindereinsatz'
    return s[:255]


# ======================================================================= 4. KURZARBEIT
KA_MAX = {0: 192, 1: 192, 2: 192, 3: 168, 4: 144}


def P11_00d9(persons):
    """Per qualification q 0..10: count, sum of wages (q <= 4 only) and sum of hours*wage (q <= 4)
    or of salaries (q >= 5).  A person on Mindereinsatz is counted at q+1 (its real qualification);
    such a person with q = 4 is not counted at all.  Returns (count[11], wagesum[11], paysum[11])."""
    cnt = [0] * 11; ws = [C0] * 11; ps = [C0] * 11
    for rec in persons:
        p = PersRec(rec)
        q_ = p.q
        if p.me == 1:
            if q_ in (0, 1, 2, 3):
                i = q_ + 1
                cnt[i] += 1; ws[i] = ws[i] + p.wage; ps[i] = (R(p.hours) * p.wage) + ps[i]
            elif q_ in (5, 6, 7, 8, 9):
                i = q_ + 1
                cnt[i] += 1
                j = i if q_ != 5 else 5          # sic: b0 on Mindereinsatz adds its salary to index 5
                ps[j] = ps[j] + p.wage
            continue
        cnt[q_] += 1
        if 0 <= q_ <= 4:
            ws[q_] = ws[q_] + p.wage
            ps[q_] = ps[q_] + (R(p.hours) * p.wage)
        else:
            ps[q_] = ps[q_] + p.wage
    return cnt, ws, ps


def P11_0675(q_, hours, sums):
    """Short-time savings shown in P_KURZ_3: total = hours * sum of hourly wages of q (DM per period),
    average = total / count (0 if nobody has q).  Returns (total, average, text101, text102)."""
    cnt, ws, ps = sums
    tot = R(hours) * ws[q_]
    avg = tot / R(cnt[q_]) if cnt[q_] != 0 else C0
    return tot, avg, StrR(tot, 8, 2), StrR(avg, 8, 2)


def P11_075d(persons):
    """Kurzarbeit dialog: initial check-box states and hours per a-level from the records (the last
    record of each q wins for the hours, KA set by any record of q)."""
    flags = [0] * 5; hours = [0] * 5
    for rec in persons:
        p = PersRec(rec)
        if 0 <= p.q <= 4:
            if p.ka: flags[p.q] = 1
            hours[p.q] = p.ka_hours
    return flags, hours


def P11_0bc8(persons_period_file, q_, period):
    """True if a person of qualification q was hired in this period (rec+0x50 = period) ->
    short-time work for q refused with P_KURZ_2."""
    return any(PersRec(r).q == q_ and PersRec(r).hired == period for r in persons_period_file)


def kurz_click(q_, flags, hours, persons, period, input_hours=None):
    """P11_0d3e: click on check box a<q>.  Returns (dialog, flags, hours, savings):
    'p_kurz_2' if applicants of q were hired this period; 'p_kurz_1' if KA is off but the records
    still carry KA hours from the last period (no short-time work in two consecutive periods);
    KA on -> off; KA off -> P_KURZ_A asks hours 0..max (192 a0-a2, 168 a3, 144 a4), then
    'p_kurz_3' with the savings or the message 'Da diese Qual.stufe bei ihnen nicht besetzt ist, ...'."""
    if P11_0bc8(persons, q_, period): return 'p_kurz_2', flags, hours, None
    if not flags[q_] and hours[q_] != 0: return 'p_kurz_1', flags, hours, None
    mx = KA_MAX.get(q_, 100)
    if flags[q_]:
        hours[q_] = 0
    else:
        h = input_hours if input_hours is not None else 0
        if not (0 <= h <= mx): raise ValueError('Die Zahl soll zwischen 0 und %d sein.' % mx)
        hours[q_] = h; flags[q_] = 1
        if 0 < h <= 192:
            sums = P11_00d9(persons)
            if sums[0][q_] == 0:
                res = ('message', 'Da diese Qual.stufe bei ihnen nicht besetzt ist, hatdie angeordnete Kurzarbeit keine Auswirkungen')
            else:
                res = ('p_kurz_3',) + P11_0675(q_, h, sums)
        else:
            res = None
        if hours[q_] == 0: flags[q_] = 0
        return 'p_kurz_a', flags, hours, res
    if hours[q_] == 0: flags[q_] = 0
    return None, flags, hours, None


def P11_087f(persons, flags, hours):
    """OK of the Kurzarbeit dialog: every a-level record: KA := flag[q], KA hours := hours[q];
    KA on also clears the overtime."""
    for rec in persons:
        p = PersRec(rec)
        if not (0 <= p.q <= 4): continue
        if flags[p.q]:
            p.setb(0x3a, 1); p.setw(0x3b, hours[p.q]); p.setw(0x2a, 0)
        else:
            p.setb(0x3a, 0); p.setw(0x3b, hours[p.q])


# ======================================================================= 5. STATISTICS (P_BESTAND_DIALOG)
def P13_32e8(persons):
    """Stock statistics: per q 0..10 Bestand, Zugänge (pos 8), Kündigung (KÜ = 1), krank,
    Lehrgang (QU = 1), Pensioniert (P = 1); plus wage-class counts (a: <=20, 20-30, 30-40, >40 DM/h;
    b: <=3000, 3000-7500, 7500-12000, >12000 DM) and the b total.  Returns a dict."""
    best = [0] * 11; rows = [[0] * 5 for _ in range(11)]
    acls = [0] * 4; bcls = [0] * 4
    for rec in persons:
        p = PersRec(rec)
        q_ = p.q
        if 0 <= q_ <= 10: best[q_] += 1
        w = p.wage
        if q_ <= 4 and not (w > 20): acls[0] += 1
        if q_ <= 4 and (20 < w) and not (w > 30): acls[1] += 1
        if q_ <= 4 and (30 < w) and not (w > 40): acls[2] += 1
        if q_ <= 4 and w > 40: acls[3] += 1
        if 5 <= q_ <= 10 and w > 12000: bcls[3] += 1
        if 5 <= q_ <= 10 and (7500 < w) and not (w > 12000): bcls[2] += 1
        if 5 <= q_ <= 10 and (3000 < w) and not (w > 7500): bcls[1] += 1
        if 5 <= q_ <= 10 and not (w > 3000): bcls[0] += 1
        if 0 <= q_ <= 10:
            r = rows[q_]
            if p.pos == 8: r[0] += 1
            if p.ku == 1: r[1] += 1
            if p.kr == 1: r[2] += 1
            if p.qu == 1: r[3] += 1
            if p.p == 1: r[4] += 1
    return dict(bestand=best, rows=rows, a_wage_classes=acls, b_wage_classes=bcls,
                b_total=sum(best[5:11]))
