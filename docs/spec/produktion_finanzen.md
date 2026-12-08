# SP2.EXE: production and finance decisions and displays

Scope: menu items 801-807 (Produktion) and 601-606 (Finanzen) of the player program. Python port
of everything that computes: `port/sp2ref/prodfin.py`. Emulator comparison: `pf/verify_prodfin.py`
in the scratchpad (see section 9).

## 0. Common ground

### 0.1 Addresses

| Name | SP2 address | Meaning | LE1 equivalent |
|---|---|---|---|
| ALT | `G_457b + k*0xcbf`, k = `G_9fa6[G_9cb3]` | decision alternative being edited (company record layout, 0xcbf bytes) | company record `U` |
| REC5 | `G_8536` | company record as the leader computed it (state after the last period) | `G_a768[u]` after the period |
| ENV | `G_93f5` (991 bytes) | environment of the current period | `0x9c91`; LE1 address = SP2 address + 0x89c |
| FIN | `G_3c30` (739 bytes) | this company's `fin.dat` record (record u-1), loaded by `P11_3eba(hwnd, u)`; record (n+u-1) goes to `G_3f13` | `G_44cc`; LE1 address = SP2 address + 0x89c; record offset = address - 0x3c30 |
| NCOMP | byte `G_9cb5` | number of companies (`haupt.dta` +0x13) | `G_a551` |
| PERIOD | word `G_9cb6` | current period (`haupt.dta` +0x175) | `G_a552` |

All offsets "ALT+x" / "REC5+x" below are offsets in the company record; the field names come from
`port/ref/produktion_NOTES.md` and `finanz_NOTES.md`.

### 0.2 How the windows behave (OWL 1.0)

* Main-window dispatch (DMT at DS 0x00a2): 601 `P1_1fba`, 605 `P1_1fde`, 606 `P1_2002`, 602
  `P1_202e`, 603 `P1_20d0`, 604 `P1_2229`, 801 `P1_2382`, 802 `P1_241f`, 803 `P1_24bc`, 804
  `P1_2559`, 805 `P1_25f6`, 806 `P1_2693`. **807 (Planungsfunktion) has no handler**: it exists only
  in the unused development menu `ENTW`; the shipped menu (resource 100) has no 807 entry. The
  planning comparison itself is computed inside the personnel window (section 3).
* Every window has a window number and an "open" flag `G_4371[n]`: Bilanz 7, GuV 8, Selbstkosten 9,
  Zahlungsverhalten 10, Kredite 11, Finanzanlagen 12, Rohstoffe 14, Maschinen-Bestellung 15,
  Verschrottung 16, Betriebsstoffe 17, Produktionsmengen 18, Handelsware 19. Choosing an item whose
  window is open only brings it to the front (`PostMessage(-1, 0x14d, 5, n)`; each window answers
  wParam 5 with its own n by SetFocus). Windows are modeless; several can be open at once, all
  editing the same alternative.
* Message 0x14d (posted to all windows): wParam 4 = autosave (main window: `P18_3871`, writes the
  four alternatives and REC5 to `arbdat\u_<u>_temp.dat`; aborts with 'Lieber Spieler, Bang, you re
  dead ! ...' + Halt if the deadline (`P18_3de1`) has passed, refuses with a message if drive C: has
  less than 17000 bytes free); 5 = focus, 6 = window closed, 7/8 = help (`PPHELP.HLP`). Every OK
  below posts wParam 4 when Autospeichern is on (`G_9cce`).
* Help button (id 8) in every dialog: help context = window number.
* Dialog OK/Cancel for the transfer-buffer dialogs (801, 802, 804, 805, 806): the OK handler first
  transfers all controls into the buffer (always), then `CloseWindow` = CanClose -> destroy. The
  buffer is written into ALT **in the destructor**, i.e. on every close, also Cancel. Consequences:
  Cancel normally writes back the unchanged initial values, but after an OK that failed validation,
  Cancel stores the values transferred by that OK. Cancel also runs CanClose (the numeric checks
  look at the current edit text), so invalid text blocks Cancel too.

### 0.3 Numeric edit fields (TNumEdit, `P14_399d`, VMT 0x2742)

`P14_399d(parent, id, width, decimals, min, max)`. Transfer (`P14_3d16`): decimals = 0 ->
Longint (`ValL`), else Real (`ValR`); text written with `Str(x:width:decimals)`.
Validation in CanClose (`P14_3a60`), only if the dialog's CanClose calls the inherited one:

1. `Val` of the text (max. 15 chars). BP Val accepts e.g. `3.` and `.5`; empty text is invalid.
2. Valid if no Val error and `min <= x <= max`; then, if decimals = 0 and `Frac(x) <> 0`:
   MessageBox 'Die Zahl soll ganzzahlig sein ' (caption 'Data error'), invalid.
3. Otherwise MessageBox 'Die Zahl soll zwischen <min> und <max> sein.' (caption 'Eingabefehler',
   MB_ICONEXCLAMATION), bounds with `Str(b:width:d)`; d = decimals, but if min is integral d = 0
   for **both** bounds (the flag is not reset for max).
4. After an error the text is selected and the field gets the focus; the window stays open.

### 0.4 Text output in the display windows

Character grid 6 x 12 px. Labels are drawn at `x = col*6`, numbers right-aligned: the number is
formatted with `Str(x:w:d)` into a `string[10]` (width clamped to 10 and result truncated to 10
characters; `string[20]` for the credit plan rows), leading blanks are removed and turned into a
7 px shift each. Amounts in "TDM" are `x/1000` with one decimal. Bug (seg 15 only): the blank
counter is reset only if the formatted number contains a blank, so a number that fills its whole
field is shifted by a stale stack value (could even raise runtime error 215 when value*7 overflows).
The port draws such numbers without shift.

## 1. Rohstoffe (801, PR_ROHST_DLG, `P10_11cd`, ctor `P10_0a6d`, init `P10_0e33`, store `P10_108f`)

Rows k = 1..4 (raw materials). Buffer at object+0x26.

| Ctrl | Column | Type | Source / target | Range |
|---|---|---|---|---|
| 8101-8104 | Marktvol. [Mio STK] | static Real (6,3) | ENV `0x94e1+32k` / 1e6 (LE1 0x9d7d market volume) | |
| 8105-8108 | Min.Preise [DM/STK] | static Real (7,2) | ENV `0x94eb+32k` (LE1 0x9d87 minimum price) | |
| 8109-8112 | Angebot [DM/STK] | **input** Real (7,2) | ALT+`0x5ec+26k` price offered | min = minimum price of k, max = 1000.0 |
| 8113-8116 | Zugänge in der Per. [STK] | static Longint (6) | REC5+`0x5e8+26k` delivered quantity | |
| 8117-8120 | Bestand [STK] | static Longint (8) | Trunc(REC5+`0x5dc+26k`) stock | |
| 8121-8124 | Bestellung [STK] | **input** Longint (6) | ALT+`0x5d8+26k` order quantity | 0 .. maxorder(k) |

`maxorder(k) = min(V_k * f, 100000 * s)` (Real), V_k = market volume, f = 0.6 for NCOMP <= 5,
0.4 for 6..10, 0.3 for 11..15, 0.2 above (Real48 constants 0.6000000000003638 etc.), s = 1 / 2 / 4
for environment scenario byte ENV+0 = 'k' (107) / 'm' (109) / 'g' (103) (undefined for other
values: uninitialised local). The help text states 400000 as the fixed limit (s = 4, 'g'). Test game:
volumes 40000/32000/28000/20000, 2 companies -> 24000/19200/16800/12000.

Side effects: none besides the stores. Consumed by LE1 `P7_5343` (market allocation; the price
offer and order also enter the price/quantity fluctuation scores) and `P10_197e` (stock value).

## 2. Maschinen-Bestellung (802, PR_MASCH_BESCH_DLG, `P10_0953`, ctor `P10_014f`, init `P10_063a`, store `P10_088f`)

Rows t = 1..4 (machine types). Buffer at object+0x28.

| Ctrl | Column | Type | Source / target |
|---|---|---|---|
| 205-208 | Bestand [STK] | Longint (2) | REC5 byte `0x6a1+t` machines |
| 209-212 | Ges.-Kap. [KE] | Longint (7) | REC5 `0x6ba+4t` productive capacity |
| 213-216 | B.-Preis [Mio DM] | Real (6,3) | ENV `0x94aa+18t` / 1e6 (LE1 0x9d46 price of a new machine) |
| 217-220 | V.-Kost. [/STK] | Longint (6) | ENV `0x94b0+18t` (LE1 0x9d4c scrapping cost per machine) |
| 221-224 | Nutzungsd. [PER] | Longint (2) | ENV byte `0x94b8+18t` (LE1 0x9d54 useful life) |
| 225-228 | max. Kap. [KE/MA] | Longint (4) | ENV `0x94b4+18t` (LE1 0x9d50 capacity of a new machine) |
| 201-204 | Bestellmenge | **input** Longint (2), declared range 0..20 | ALT byte `0x6a9+t` machines bought |

CanClose (`P10_04a5`) is overridden **without** calling the inherited one, so the 0..20 range of the
edits is never checked. Instead, for every type with `order > REC5 byte 0x6cd+t` (free slots = 20 -
machines + machines whose remaining life is 0, i.e. those scrapped anyway; signed compare) the
modal dialog MB_WARNUNG ('Bitte beachten Sie, daß mit Ihrer Eingabe der maximal zulässige
Maschinenbestand von 20 Maschinen pro Typ überschritten wird. ... Sie können die Bestellmenge
reduzieren, die entsprechende Maschinenanzahl verschrotten ...') is shown with static 101 =
`'( Typ 1, 3 )'` (all offending types) and the window stays open. Early scrapping flags set in 803
are not taken into account.

Store: the Longint must be 0..255 (range check), else **runtime error 201** (program abort) when the
window closes. A negative order passes CanClose, so typing e.g. -1 crashes SP2 on OK; a value
blocked by the warning crashes it on a later Cancel only if > 255. (The leader `P7_3e34` caps the
purchase to 20 - remaining machines.)

## 3. Planning function (807 in the help; computed in the personnel window)

Help text: "Die Planungsfunktion liefert einen Vergleich über den Bestand und den Bedarf der
einzelnen Produktionsfaktoren in Abhängigkeit von der geplanten Produktionsmenge." In the shipped
program it is `P12_34e2` -> `P12_2473`, called by the personnel window's paint (`P13_0c7d`) for the
view 'Produktion'. Port: `personal_minutes`, `prod_plan`.

Step 1, `P12_1f82` (side effect on the decision record): the matrix
**ALT+`0x70e + t*30 + g*6`** (Real, t = machine type 1..4, g = qualification 1..5) is recomputed from
the personnel working file (`G_4a66`, `persdat\tmp\mu<u>.t<alt>` or `persdat\mu<u>_p<period>.dat`,
95-byte records): zeroed, then for every employee with qualification (rec+0x14) 0..4, not in a
qualification measure (+0x36 = 0), not sick (+0x38 = 0) and position (+0x1b) 0..3 (machine type
t = position+1, g = qualification+1):

    minutes[t,g] += hours*60*LG/100 - short*60*LG/100      if short-time work (+0x3a) is set
    minutes[t,g] += hours*60*LG/100 + extra*60*LG/100      otherwise

hours = int +0x22, LG = Real +0x1c (performance level %), short = int +0x3b, extra = int +0x2a.
`hours*60` is a checked 16-bit product: hours > 546 aborts SP2 (runtime error 215). This matrix is
what LE1 `P7_02c5` uses as "workers of qualification g at machine type t" (personnel limit P_t).
The same computation exists in seg 8 (`P8_0002` area, personnel module). If the personnel window is
never painted in the 'Produktion' view, the field keeps the value copied from the last period.

Step 2, `P12_2473` (plan = ALT `0x67a+8p`, p = 1..3):

| Result | Formula |
|---|---|
| machine need N_t | sum_p plan_p * ENV `0x93ba+65p+6t` (LE1 0x9c56 machine time) |
| machine diff | REC5 `0x6ba+4t` capacity * (ALT byte `0x6b1` / 100) - N_t |
| utilisation % | N_t / capacity * 100 (0 if capacity 0) |
| personnel need [min] | N_t * ENV int `0x95b1+10t+2g` (LE1 0x9e4d) |
| personnel diff | minutes[t,g] - need (**the only values displayed**: 4 x 5 cells 'Bedarf' (8,0) / 'Differenz in Minuten' (8,0), cell colour code 0 if diff < -5000, 100 if < 0, 200 if < 28000, else 0) |
| BS need q | sum_t productive machines_t * ENV byte `0x94a6+18t+q` (LE1 0x9d42); productive = REC5 machine records with total life <> remaining life |
| BS diff | (REC5 `0x652+12q` stock + ALT `0x64e+12q` purchase) - need |
| raw need k | sum_p plan_p * ENV `0x93d2+65p+6k` (LE1 0x9c6e) |
| raw diff | (REC5 `0x5dc+26k` stock + REC5 `0x5e8+26k` delivery) - need |

Machine, BS and raw material comparisons are computed but not displayed (dead results of the
removed menu item). The help's remark that planned quantities entered there are copied into
'Produktionsmengen' has no counterpart in the code.

## 4. Maschinen-Verschrottung (803, PR_MASCH_VERSCH_DLG, `P9_3e61`, ctor `P9_34ef`)

List box 101 (one line per machine of REC5, types 1..4, slots 1..count), line text `P9_35d4`
(port `versch_line`): type (5), number (5), purchase price/1e6 (6,3), book value/1e6 (6,3),
remaining life (2) '(' total life (2) ')', capacity (6) or '     0' if remaining = total life (new
machine, not yet productive), ' ja '/'nein'. Machine record at REC5 + t*380 + b*19 - 0x18d
(+0 price, +6 book value, +12 total life, +13 remaining life, +14 capacity, +18 flag).

* Init (`P9_3cbb`): flags[t,b] = ALT machine record byte +18 (for all 4 x 20 slots).
* Double click (`P9_39d6`, LBN_DBLCLK): toggles flag 0 <-> 1 unless the ALT machine's remaining
  life is 0; the line is redrawn. ('[ ändern mit Doppelclick ]')
* OK (`P9_3e2a`): writes the 80 flags back to ALT machine records +18, autosave, close. Cancel
  discards. CanClose always true.
* LE1 `P7_3e34`: a machine with flag = 1 is scrapped (book value booked as disposal value 0x70e,
  scrapping cost ENV 0x9d4c per machine into 0x6f6).

## 5. Betriebsstoffe (804, PR_BETRIEBSSTOFF_DLG, `P9_33d7`, ctor `P9_300c`, init `P9_31af`, store `P9_3316`)

Rows q = 1..3. Buffer object+0x28.

| Ctrl | Column | Source / target | Range |
|---|---|---|---|
| 101-103 | Verbrauch Vorper. | ALT `0x656+12q` consumption (copied from the last period) | |
| 104-106 | Bestand [Stck] | ALT `0x652+12q` stock | |
| 107-109 | Bestellmenge | **input** Longint (5): ALT `0x64e+12q` | 0..10000 |

No further checks. Delivered immediately (LE1 `P7_02c5` availability = stock + purchase; price
list with quantity discount 2 % / 3.5 % / 5 % from 500 / 1000 / 1500 in finance `P10_2005`).

## 6. Produktionsmengen (805, PR_PRODMENGEN_DLG, `P7_3ceb`, ctor `P7_36e5`, init `P7_39a4`, store `P7_3b75`)

Buffer object+0x28.

| Ctrl | Label | Source / target | Range |
|---|---|---|---|
| 101-103 | Vorperiode Prod. [Stck] | REC5 `0x6e6+4p` realised production | |
| 104-106 | Vorperiode Lager [Stck] | REC5 `0x676+8p` product stock | |
| 107-109 | geplante Prod. [Stck] | **input** Longint (6): ALT `0x67a+8p` | 0..999999 (help text: 99999) |
| 110 | Präferenzordnung: Prod. | **input** TEdit, 3 chars: ALT chars `0x6ae..0x6b0` | see below |
| 111 | Instandhaltungssatz [% max. Kap.] | **input** Longint (3): ALT byte `0x6b1` | 50..100 |

CanClose (`P7_3893`): inherited numeric checks, then the text of 110 must contain 'A', 'B' and 'C'
(case-sensitive) and have length 3, else MessageBox 'Fehler in der Präferenzordnung
(ABC, CAB, ...)' / 'Fehler'. After OK, if window 10 is open, `PostMessage(-1, 0x14d, 2, 0)` (no
receiver handles wParam 2: no effect). LE1 `P7_02c5` uses plan, preference order and maintenance
rate (usable share of capacity <= rate/100; maintenance cost).

## 7. Handelsware (806, PR_HANDELSWARE_DLG, `P3_3f24`, ctor `P3_3b87`, init `P3_3d2a`, store `P3_3e63`)

| Ctrl | Column | Source / target | Range |
|---|---|---|---|
| 101-103 | Grundpreise [DM/Stck] | Real (8,2) ENV `0x959f+6p` (LE1 0x9e3b merchandise price) | |
| 104-106 | Bestellmenge Vorper. | REC5 `0x692+4p` | |
| 107-109 | Bestellmenge aktuell | **input** Longint (5): ALT `0x692+4p` | 0..50000 |

Immediately available for sale (LE1 finance `P10_4b67` stock, `P10_56a3` payables).

## 8. Finance

### 8.1 Bilanz / GuV / Selbstkosten (601 / 605 / 606, `P1_1da0(kind 1/2/3)`, window `P16_1c3f`, paint `P16_1a67`)

MDI child (not the BILANZ_DLG resource, which is unused), window numbers 7/8/9, placed at
(2,40) / (2,260) / (30,63), size 600 x 220 (Selbstkosten 600 x 270), buttons 934 and Help 8. Every paint reloads FIN (`P11_3eba`).
Display only (port `bilanz_paint`). Values in TDM (/1000, 1 decimal) except Selbstkosten (DM per
unit, 2 decimals). FIN offsets (record offset, LE1 address):

* **Bilanz** (kind 1): title 'Bilanz  zum Abschluß der <PERIOD-1>. Per. (TDM)', or, if the bankruptcy
  flag FIN 0x144 (LE1 0x4610) is set, 'Konkursbilanz ...' plus 'Da die Summe aller benötigten
  Kredite das Limit erneut überschritten hat, ...' (if capital + reserves - loss >= 0) or 'Aufgrund
  des negativen Eigenkapitalbestandes ...' and 'Das Planspiel ist damit für dieses Unternehmen
  beendet.' (these three texts are OEM-coded in the EXE and so show wrong umlauts under Windows).
  Assets: 1. Maschinen 0x15d (4629), 2. Finanzanlagen 0x163 (462f), 3. Rohstoffe 0x169 (4635),
  4. Betriebsstoffe 0x16f (463b), 5. Fertigerzeugnisse und Waren 0x175 (4641), 6. Forderungen 0x17b
  (4647), 7. Flüssige Mittel 0x181 (464d), sum 0x187 (4653). Liabilities: 1. Gez. Kapital 0x18d
  (4659), 2. Gewinnrücklagen 0x193 (465f), 3. Gewinn = Bilanzgewinn 0x20b (46d7) if > 0, else
  3. Verlustvortrag 0x199 (4665); 4. Verbindlichkeiten gg. Kreditinstituten = 0x19f + 0x1a5 + 0x1ab
  (466b long + 4671 medium + 4677 overdraft), 5. Verbindlichkeiten aus L.u.L. 0x1bd (4689),
  '(Überbrückungskredit)' 0x1ab if > 0, sum 0x1b7 (4683). Bug: if profit > 0 and loss carried
  forward > 0, the label '3. Verlustvortrag' is drawn in row 1 and its value over the profit.
* **GuV** (kind 2): 1. Umsatzerlöse 0x1c3 (468f), 2. Lagerbestandsänderung 0x1c9 (4695), 3. Aufwand
  für RB-Stoffe und Handelsware 0x1d5 (46a1), 4. Personalaufwand 0x1db (46a7), 5. Abschreibungen
  0x1e1 (46ad), 6. sonstiger betriebl. Aufwand 0x1e7 (46b3), 7. Zinsertrag 0x1ed (46b9),
  8. Zinsaufwand 0x1f3 (46bf), 9. Ergebnis der gew. Geschäftstätigkeit = 0x1ff + 0x1f9 (computed),
  10. Außerord. Aufw. 0x1f9 (46c5), Jahresüberschuss 0x1ff (46cb), Steuern 0x205 (46d1),
  Bilanzgewinn 0x20b (46d7).
* **Selbstkosten** (kind 3, per product): Mat.EK 0x22f+6p (46fb, material per unit), Mat GK rate
  0x283 (474f) and amount EK*rate, material cost EK + EK*rate; Fert.EK 0x241+6p (470d), Fert GK rate
  0x289 (4755), amount and sum likewise; Herstellkosten 0x20b+6p (46d7); Vertrieb = E + E*rate with
  E = 0x253+6p (471f), rate 0x295 (4761); Verwaltung rate 0x28f (475b), amount Herstellkosten*rate;
  Selbstkosten 0x21d+6p (46e9).

### 8.2 Zahlungsverhalten (602, F_ZAHLVER, `P12_3ee7`, ctor `P12_3548`, SetupWindow `P12_3752`)

Integer percentages (Trunc(x*100)):

| Ctrl | Content |
|---|---|
| 107 | 'Intervall : <ENV 0x97b6*100 (5,2)> - <ENV 0x97b0*100 (5,2)> % ' (LE1 a052 / a04c: range of the share of customers paying early) |
| 101 | upper bound of the cash discount `max` = Trunc(ENV 0x97bc*100) (LE1 a058) |
| 102 + scroll bar 105 | **input** Debitorenskontosatz `rate` = Trunc(ALT 0xbe5*100); TNumEdit (4,0) 0..max; scroll bar range 0..max, position max - rate |
| 103 | Kreditorenskontosatz Trunc(ENV 0x97c8*100) (LE1 a064, discount offered by suppliers) |
| 104 + scroll bar 106 | **input** Skontoinanspruchnahme `share` = Trunc(ALT 0xc99*100) %; TNumEdit (4,0) 0..100; scroll bar 0..100, position 100 - share |

Scroll bar notification (`P12_3a61` / `P12_3b96`): if the edit holds a valid number different
from the stored one, the scroll bar is moved to it; otherwise the value is taken from the scroll
bar (max - pos / 100 - pos); the edit is then rewritten with the value.
OK (`P12_3d3c`): rate = Val(102) (on a Val error MessageBox(<text>, 'nicht ok') and value 0),
share = Val(104); **if rate <= max and share <= 100** (no lower bound): ENV 0x97bc := max/100,
ALT 0xbe5 := rate/100, ENV 0x97c8 := Trunc(.)/100, ALT 0xc99 := share/100; otherwise nothing is
stored, silently. Then autosave and the normal OK (CanClose with the TNumEdit checks 0..max /
0..100, which then show the error and keep the window open, after a negative value was already
stored). So only whole percentages can be entered. LE1: `P10_5fcb` (customers' early-payer share
`((a04c - a052)/a058)*be5 + a052`, discount granted), `P10_56a3` (share c99 of purchases paid at
once with discount a064).

### 8.3 Kreditaufnahme (603, window 'Kredite', `P15_3a42`, paint `P15_34bb` -> `P15_277f`)

MDI child 600 x 380, font Arial. Inputs (TEdit 8 chars, range validator 0..9,000,000 = digits only,
range check on focus loss except when focus goes to OK/Cancel):

| Ctrl | Field | Initial / OK target |
|---|---|---|
| 101 (x 140) | planned long-term credit L | Trunc(ALT 0xc15) / ALT 0xc15 := L |
| 102 (x 260) | planned medium-term credit M | Trunc(ALT 0xc0f) / ALT 0xc0f := M |

OK (`P15_3d26`) destroys the window and stores both (Real), autosave; Cancel stores nothing.
Change handler (`P15_3529` / `P15_36b6`, every edit notification): value = Val(text) (empty = 0);
accepted only if Val succeeds and **value < headroom** (strict):
`maxcredit = (capital FIN 0x18d + reserves 0x193 - loss 0x199) * ENV 0x9765 (LE1 a001)`,
headroom(L) = maxcredit - (M + FIN 0x1a5 - FIN 0x4e (medium repayment due)),
headroom(M) = maxcredit - (L + FIN 0x19f - FIN 0x60 (long repayment due)).
Rejected: MessageBeep, and the text of edit 101 (saved copy) is written back into the edit. Bugs:
for edit 102 the long-term text is restored into the medium field (and that triggers the handler
again without re-entrancy guard); the saved copy is a Pascal string without #0, so stale characters
can appear. Accepted values repaint the window.

Painted (port `kredit_paint`), columns long / medium / overdraft:
* 'Laufzeit/Zins p.a.': ENV bytes 0x977e / 0x977d / 0x977f (LE1 a01a/a019/a01b) and rates
  ENV 0x9771 / 0x976b / 0x9777 *100 (LE1 a00d / a007 / a013).
* 'bestehende Kred.' FIN 0x19f / 0x1a5 / 0x1ab; 'Tilgung' (due now) FIN 0x60 / 0x4e / 0x1ab.
* 'geplante Kred.': L + existing long - long repayment; M + existing medium (no repayment
  subtracted); 'max.Kredite' maxcredit (12,0 clamped to 10); '[' remaining headroom 'max. mögl.]'
  = maxcredit - (L + 0x19f - 0x60) - (M + 0x1a5 - 0x4e).
* 'Tilg.plan [TDM]' for periods PERIOD .. PERIOD+5: Ueberbr FIN 0x1ab (col 1); mittelfr. FIN
  0x48+6i (i=1..3, LE1 451a..4526); langfr. FIN 0x5a+6i (i=1..5, 452c..4544); Zinszahlung FIN
  0x78+6i (i=1..5, 454a..4562); 'Belastung' col 1 = overdraft + interest1 + medium1 + long1,
  cols 2-3 interest+medium+long, cols 4-5 interest+long.
* '+' row (planned credits, i = 2..6): long L*r_long in i = 2..5, L/2 in i = 5,
  L*(r_long/2 + 0.5) in i = 6; medium M*r_med in i = 2..4, M in i = 4. **It uses the full
  annual rates, whereas the period computation (`P10_013d`) charges rate/4 per period**, i.e. the
  plan shows 4 times the interest actually booked. Schedule otherwise matches LE1 (medium repaid
  after 3 periods, long in halves after 4 and 5).

### 8.4 Finanzanlagen (604, window 'Finanzanlagen', `P15_1bfd`, paint `P15_163e` -> `P15_053c`)

MDI child 585 x 400. Inputs (TEdit, range validator 0..9,000,000 for 101-104, -100..100 for 105):

| Ctrl | Investment | Initial / OK target |
|---|---|---|
| 101 | langfristig (long-term deposit) | Trunc(ALT 0xb25) / ALT 0xb25 |
| 102 | mittelfristig (medium-term deposit) | Trunc(ALT 0xb1f) / ALT 0xb1f |
| 103 | ges. Kündigungsfrist (overnight / call money) | Trunc(ALT 0xb19) / ALT 0xb19 |
| 104 | Wertpapiere (securities) | Trunc(ALT 0xb2b) / ALT 0xb2b |
| 105 | assumed price change of the securities [%], planning only, not stored, initial 0 | clamped to -100..100 by the handler (the clamped value is written back) |

Change handlers (`P15_16ac`..`P15_187a`): take the value if Val succeeds (no range check). OK
(`P15_20cb`) destroys the window and stores the four Reals, autosave; Cancel stores nothing.
LE1 consumer: `P10_0b80`.

Painted (port `anlagen_paint`): terms ENV 0x97a4 / 0x979e / 0x9798 / 0x97aa (LE1 a040, a03a, a034,
a046), rates ENV 0x978c / 0x9786 / 0x9780 (a028, a022, a01c; securities: no rate shown); 'Bestand'
ALT 0xb0d / 0xb07 / 0xb01 / 0xb13; 'ablaufend' (maturing now) FIN 0x9c / 0xc0 / 0xde / 0xd8 (LE1
4568 long, 458c medium, 45aa overnight, 45a4 securities); new balance = input + Bestand -
ablaufend; 'Rückzahlungsplan [TDM]' periods PERIOD..PERIOD+5: 'Rückz. einp.' FIN 0xde, 'Rückz.
Wepa.' 0xd8, 'Rückz. mitt' FIN 0xba+6i (i=1..4), 'Rückz. lang' FIN 0x96+6i (i=1..6), 'Zinsen'
FIN 0xde+6i (i=1..6, LE1 45b0..45ce); 'Rückfluß' col 1 = overnight + securities + medium1 + long1 +
interest1, cols 2-3 medium + long + interest of that period, col 4 repeats the period-3 maturities
(bug, should be period 4); ' + gepl.' (port `anlagen_plan_add`): i=1 -(sum of the four inputs);
i=2 call*r_call + med*r_med + long*r_long + pct*sec/100 + call + sec; i=3 med*r_med + long*r_long +
med; i=4 long*r_long; i=5 long*r_long + long; i=6 0. Again full annual rates and fixed maturities
(LE1: rate/4 per period, medium maturity depends on a03a, long on a040).

## 9. Port and verification

`port/sp2ref/prodfin.py` works on a 64 KiB snapshot of SP2's DS (`Mem`). Functions:
`dialog_ranges`, `rohst_order_max`, `numedit_valid` (+ `ValReal`), `TRANSFER` / `transfer_init` /
`transfer_store`, `masch_besch_canclose`, `prodmengen_pref_ok`, `versch_line`, `versch_toggle`,
`zahlver_init` / `zahlver_texts` / `zahlver_ok`, `kredit_headroom` / `kredit_edit` /
`kredit_plan_add` / `kredit_paint`, `anlagen_edit` / `anlagen_plan_add` / `anlagen_paint`,
`bilanz_paint`, `personal_minutes`, `prod_plan`.

Emulator comparison (`pf/verify_prodfin.py`, harness `pf/harness.py` adds GDI stubs, TextOut /
SetDlgItemText / MessageBox capture and stubs OWL's MakeObjectInstance):

| Test | Calls of the original | Result |
|---|---|---|
| vdlg (100 random states) | constructors (ranges via hook on `P14_399d`), init and store procedures of 801/802/804/805/806, F_ZAHLVER ctor | identical |
| vmisc | `P14_3a60` (300 cases), `P10_04a5` (100), `P7_3893`, `P15_3529`/`36b6` (200), `P15_16ac..187a` (200), `P9_35d4` (80 lines), `P12_3752` + `P12_3d3c` (60) | identical |
| vpaint (300 random FIN/ENV/inputs) | `P15_34bb`, `P15_163e`, `P16_1a67` kinds 1-3 | identical text, rows and columns; x differs only for the stale-shift bug (section 0.4); 7 random states crash the original with runtime error 215 from that bug |
| vplan (60 random personnel files / plans) | `P12_34e2` with the personnel file opened via `P6_3300` | matrix 0x70e.., all needs/differences and colour codes identical |

Not verified: the scroll bar positions of F_ZAHLVER, `versch_toggle` (trivial), the OK stores of
603/604 (read from the assembly).

## 10. Oddities summary

1. 807 Planungsfunktion is not reachable; its computation lives in the personnel window and only
   the personnel part is shown; it silently rewrites the decision matrix ALT 0x70e+t*30+g*6.
2. 801/802/804/805/806 write their buffers back on Cancel too (values of a failed OK survive).
3. 802: range 0..20 not enforced; negative order -> runtime error 201 on closing; the warning
   ignores early scrapping.
4. 602: no lower bound (negative rates stored before the range check complains); whole percent only;
   rewrites two environment values with Trunc(x*100)/100.
5. 603: medium field restored with the long field's text; display interest at the annual instead of
   the quarterly rate; headroom check strict '<'.
6. 604: 'Rückfluß' column 4 repeats period 3; plan uses annual rates and fixed maturities.
7. Balance sheet label/value overlap when profit and loss carried forward are both positive; three
   OEM-coded texts.
8. Number helpers in seg 15: stale blank counter (shift, possible runtime error 215).
9. Help texts disagree with the code: planned production max 99999 (code 999999).
