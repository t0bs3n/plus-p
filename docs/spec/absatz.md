# SP2.EXE: sales area (Absatz)

Scope: the menu "Absatz" of the player program: Übersicht (507), Kommunikationspolitik (501),
Produktpolitik (503), Distributionspolitik (502), Preispolitik (504), Marktforschung (506).
Port: `port/sp2ref/absatz.py`. Differential tests: `port/sp2ref/test_absatz.py` (run
`python3 -I sp2ref/test_absatz.py` from `port/`).

Notation: `U` is the alternative being edited, `G_457b + k*3263` with `k = G_9fa6[company*2]`. `U5` is the
unchanged fifth record `G_8536` (the state after the last period). `p` = product 1..3 (A, B, C). Offsets
are record offsets as in the period port (`ref/`). Real = 6-byte Real48. DM = Deutsche Mark, TDM = 1000 DM.

## 0. Dispatch and common behaviour

Command ids are dispatched by the main window's dynamic method table (DS 0x00a2):

| id | menu | handler | opens |
|---|---|---|---|
| 507 | Absatz / Übersicht | P1_1311 | MDI window "Absatz - Übersicht" (P18_2ea2, VMT 0x2840), window id 1 |
| 501 | Kommunikationspolitik | P1_14f5 | pie-chart window (P18_1bbb, VMT 0x2574), window id 2 |
| 502 | Distributionspolitik | P1_1743 | pie-chart window, window id 4 |
| 503 | Produktpolitik | P1_199a | pie-chart window, window id 3 |
| 504 | Preispolitik | P1_1270 | modeless dialog `a_preispol_dlg_neu` / `_x` (P16_37d8 → P16_2ff3, VMT 0x26b4), window id 5 |
| 505 | xtest (only in the development menu "ENTW") | P1_2e37 | test window P10_3e48 (not part of the game) |
| 506 | Marktforschung | P1_1bb3 | MDI window "Marktforschungsbericht" (P17_398e, VMT 0x22e4), window id 6 |
| 508 | (internal) | P1_144a | sent by the overview: wParam 1/2/3 → executes command 501/502/503 |

* One instance per window: the flag `bG_4371[id]` is set while the window exists. Selecting the menu
  item again only activates it (P9_3f26: broadcast message 333 with wParam 5).
* `G_9ccd` chooses between the pie-chart windows and the classic dialogs `a_werbung_dlg`,
  `a_vertrieb_dlg`, `a_forschung_dlg` for 501/502/503. `G_9ccd` is set to 1 in the main window
  constructor (P1_0a09) and never cleared, so the **dialogs are unreachable** in practice. They are
  documented in §7 for completeness.
* **Entry lock** `G_9ccc` = haupt.dta byte +0x178, set by the game master in LE1's dialog
  "Absatzeingabe" (L_IO_ABSEIN, checkbox "Eingabe der Preise ermöglichen", default 1 in a new game).
  When it is 0, the pie windows ignore the mouse, although OK still writes back (see §2.6), and
  Preispolitik uses the `_x` template (see §3).
* **Autosave** `G_9cce` is the menu option 908 "Autospeichern". After an OK the windows broadcast
  message 333/4 (P9_3f05). The main window then rewrites `arbdat\u_<u>_temp.dat` (P18_3871: the
  4 alternatives and record 5). It first checks the deadline and stops with "Bang, you're dead"
  if the deadline has passed. It also checks the free space on C:, which must be at least 0x4268 bytes.

Unused resources: `A_WERBUNG_DLG_VIER`, `A_WERBUNG_DLG_X_VIER`, `A_VERTRIEB_DLG_X_VIER`,
`A_FORSCHUNG_DLG_ALT`, `A_FORSCHUNG_DLG_X_ALT`, `WERBUNG_DLG`, `PREISPOL_DLG` are never referenced
by name in the code. They are older designs: 4 media TV/Radio/Direct Mail/Geschenke;
Distribution/Verkaufsförd./Fachverkauf/Sponsoring; R&D Innovation/Verbesserung/Umweltschutz.

## 1. Übersicht (507), "Absatzübersicht"

* Read-only. The window shows three rows (y = 30..130, 130..230, 230..330). Each row has a bar chart
  per product A, B, C of the current split words of the alternative:
  1. "Kommunikationspolitik": `U.w[0xa5b+2p]` Werbung, `U.w[0xa61+2p]` Verk.förd., `U.w[0xa67+2p]` Dir.Mail
  2. "Distributionspolitik": `U.w[0xa99+2p]` Logistik, `U.w[0xa9f+2p]` Lager, `U.w[0xaab+2p]` Reisende
  3. "Produktpolitik": `U.w[0xad5+2p]` Prod.innovation, `U.w[0xadb+2p]` Prod.variation, `U.w[0xae1+2p]` Service
* A left click (P18_2f81) on a row with 30 < y < 130, 130 < y < 230 or 230 < y < 330 opens
  Kommunikations-, Distributions- or Produktpolitik (via message 508).
* Buttons: 934 closes the window, 8 opens help. Nothing is written.

## 2. Budget windows 501 / 502 / 503 (pie charts, P18_1bbb, VMT 0x2574)

One generic window class, parameterised by pointers into `U`:

| window | title / labels (s1, s2, s3) | budget Real (DM) | split words s1 / s2 / s3 |
|---|---|---|---|
| 501 Kommunikationspolitik | 'Komm.politik': Werbung, Verk.Förd., Direct Mail | `U.r[0xa32+6p]` | `U.w[0xa5b+2p]`, `U.w[0xa61+2p]`, `U.w[0xa67+2p]` |
| 502 Distributionspolitik | 'Distributionspolitik': Logistik, Lager, Reisende | `U.r[0xa71+6p]` | `U.w[0xa99+2p]`, `U.w[0xa9f+2p]`, `U.w[0xaab+2p]` |
| 503 Produktpolitik | 'Produktpolitik': Prod.innovation, Prod.variation, Service | `U.r[0xaad+6p]` | `U.w[0xad5+2p]`, `U.w[0xadb+2p]`, `U.w[0xae1+2p]` |

(The constructor receives the address of product A's field. The fields of B and C follow at +6 for the
budgets and +2 for the words.)

### 2.1 What is shown
Three pies (products A, B, C) in a 640×~360 client area. The pie *area* is proportional to the budget. The
pie is divided into three sectors s1, s2, s3 (percent). Each sector is labelled `Str(s:3:0)+' %'`.
Under each pie is `Str(budget:3:0)+'  TDM'` at (150p − 70, 100). There is a legend with the three
media names. Sectors are drawn counter-clockwise from 3 o'clock (angle 0) in the order s1, s2, s3. A
sector with value 0 is not drawn. Three handles per pie: handles 1 and 2 are at the end of sectors 1 and
2 (small squares, ±10 px). Handle 3 is an arrow at the end of sector 3, i.e. at 3 o'clock on the
circle, and is used for resizing.

Buttons (bitmap BWCC buttons): id 1 at (420,320) = OK (P18_236a), id 2 at (500,320) = cancel
(P18_252c, nothing written), id 8 at (350,320) = help. A right click only redraws.

### 2.2 Geometry ↔ budget (P18_1bbb, P18_006a, P18_00e9, P18_01a6)
All in Real48 with the constants exactly as used (`absatz.PieWindow`):

```
B_p    = U.r[budget+6(p-1)] / 1000                        (TDM)
ref    = max_p B_p ; if ref < 40 then ref := 27 ; ref := ref * 1.5      (obj+0x1ed, no upper cap here)
scale  = Sqrt(ref*4/3.1415) / 150                         (P18_006a, obj+0x1fb)
d_p    = Trunc(Sqrt(B_p*4/3.1415) / scale)                (diameter px, P18_00e9; w = h = d_p)
budget(d) = ((d*scale)*(d*scale))*3.1415/4                (P18_01a6)
```
The pie with the largest budget is drawn with diameter 150/√1.5 ≈ 122 px. Pies sit at x = 50, 230,
410, y = 160 (left/top corner of the bounding square). Hit rectangle per pie: (x−30, y−30)..(x+180,
y+180), exclusive bounds. Centre = (x + w div 2, y + h div 2), radii w div 2, h div 2. Sector end
angle a_k = Σ_{i≤k} 2π·s_i/100, using π = 3.1415926535883045 here (not 3.1415). Handle k is at
(Round(cx + rx·Cos(e_k)), Round(cy − ry·Sin(e_k))), where e_k = ((s_k/100)·π)·2 + a_{k−1}.

**Every paint recomputes `budget := budget(d_p)` for all three pies (P18_033d → P18_01a6).** The
displayed and stored budget is therefore always the pixel-quantised value (see §2.6).

### 2.3 Interaction model (mouse; only if `G_9ccc` ≠ 0)
* **Button down (P18_1272)**: the first pie whose hit rectangle contains the point is selected (`obj+0x20a`). The
  handle is the *last* k in 1..3 with |x − hx_k| < 10 and |y − hy_k| < 10. For k = 3 the test uses
  x − 5. The cursor changes to 'groesse' for handle 3 and to 'fatpfeil' for the others. If no handle
  is hit, nothing happens while the mouse moves.
* **Move with the button down (P18_1463)**:
  * **Handle 3 = resize = budget.** `w := mouse_x − x` (16-bit, signed).
    * If w > 165 (150·1.1): w := 150 (the budget becomes `budget(150)` = the current reference).
    * Else if w > 150: area := (w·scale)²·3.1415/4, capped at **300 TDM** (obj+0x1f3). It becomes the
      new reference `ref` and this pie's budget. Then the scale is recomputed (P18_006a) and *all three*
      diameters are recomputed from their budgets (P18_00e9). The dragged pie is redrawn at ≈150 px
      and the others shrink. Growth therefore happens only while the mouse stays in the 15-px band just
      right of a full-size pie, by a factor of (w/150)² per mouse-move message, up to 300 TDM.
    * Else: w is kept as is. The budget becomes `budget(w)`, which can be 0. **Quirk:** if the mouse
      is left of the pie's left edge, w is negative, and the budget is (w·scale)²·π/4, i.e. positive and
      growing with the distance. The pie is then drawn mirrored.
    * h := w. The TDM caption is recomputed and the pie is redrawn.
  * **Handles 1 and 2 = split.** The handler searches j = 0..99 for the first percentage whose circle
    point (Round(cx + Cos(2πj/100)·rx), Round(cy − Sin(2πj/100)·ry)) lies within 9 px (|dx| < 10,
    |dy| < 10) of the mouse. Nothing happens if there is none.
    * Handle 1: if j ≤ s1+s2 then s2 := (s1+s2) − j and s1 := j (s3 unchanged).
    * Handle 2: **j := j + 5 (quirk)**. If j ≥ s1 then s3 := 100 − j and s2 := j − s1. The boundary
      therefore lands 5 % past the mouse. j can reach 104, giving s3 = −4.
    * Percentages move in whole-percent steps. The sum stays 100 if it was 100 before.
  * Button up (P18_140d): ends the drag and redraws.
* **No keyboard input and no numeric entry**: budgets can only be set by dragging. The maximum reachable
  budget is 300 TDM per product and area, unless a larger value is already in the record.

### 2.4 Constraints summary
| item | range | unit / step |
|---|---|---|
| budget | 0 .. 300 TDM (pixel-quantised; larger values survive only if already present) | stored in DM, Real, not rounded |
| s1 | 0 .. s1+s2 | 1 % |
| s2 | follows the handles | 1 % |
| s3 | 100 − s1 − s2; may become negative through the +5 quirk | 1 % |

### 2.5 Defaults
The window always shows the current values of the alternative. After a period the leader copies the final
record into all four alternatives (P20_10fb), so the defaults are the previous period's decisions.

### 2.6 OK (P18_236a): write-back
```
U.r[budget+6(p-1)] := budget_p * 1000                 (DM, unrounded Real)
U.w[s1+2(p-1)]     := Round(s1_p)
U.w[s2+2(p-1)]     := Round(s2_p)
U.w[s3+2(p-1)]     := Round(100 - s1_p - s2_p)        (s3 itself is not read)
```
Then an autosave broadcast follows if Autospeichern is on, and the window closes. The OK button also
works when the mouse is locked (`G_9ccc` = 0).

**Side effect (bug):** opening a budget window and pressing OK without touching anything rewrites
all three budgets with their pixel-quantised values. Because the largest pie is 122 px instead of
122.47 px, each open+OK lowers the budgets. Example from the test game (advertising 70000 / 40000 /
25000 DM): 69458.67 / 39498.67 / 24868.67 after one OK, and 66814 / 37995 / 23922 after six.
Port: `absatz.budget_after_ok()`. OK also forces s3 = 100 − s1 − s2.

### 2.7 Consumers in the period computation
* Advertising `0xa32+6p` and its split `0xa5b/0xa61/0xa67`: P6_0216 normalises the split to % and
  applies the four media-mix factors (`U.w[0xa6d+2p]` = mix factor ×100). See `ref/absatz_a_NOTES.md`.
  The Cannes image award is also based on these fields (`ref/absatz_b_NOTES.md`).
* Distribution `0xa71+6p` and its split `0xa99/0xa9f/0xaab`: P4_34f0, sales force, with
  product-specific thresholds (`ref/absatz_b_NOTES.md`). The staff cost is split by the budget (P4_a4ed).
* R&D `0xaad+6p` and its split `0xad5/0xadb/0xae1`: P4_4c73 (uses the previous period's budget, five
  mix factors). The image (P4_0282) uses the 0xad5 and 0xae1 histories as "quality" and "environment".
* Cash outflow and P&L "sonstiger Aufwand": finanz (P10 kasse), greenname statistics (P15_30cc stores
  the budgets and budget × split/100).

## 3. Preispolitik (504): dialog `a_preispol_dlg_neu` (P16_2ff3, VMT 0x26b4)

Modeless dialog. It uses `a_preispol_dlg_neu_x` when `G_9ccc` = 0. Controls and transfer buffer
(object +0x26):

| id | label | control | source → target | format |
|---|---|---|---|---|
| 5101..5103 | VORPERIODE: Absatz [Stck] | static | `U5.L[0x6ae+4p]` realised sales | width 6, 0 dec |
| 5104..5106 | VORPERIODE: Lager [Stck] | static | `U5.L[0x676+8p]` finished-goods stock | 6, 0 |
| 5107..5109 | VORPERIODE: Preis [DM] | static | `U5.r[0xa02+6p]` previous price | 6, 2 |
| 5110..5112 | PLANUNG: Produktion [Stck] | static | `U.L[0x67a+8p]` planned production of this alternative (from Produktionsmengen) | 6, 0 |
| 5113..5115 | PLANUNG: Absatz [Stck] | edit, Longint | ↔ `U.L[0xa16+4p]` planned sales | 0 .. `U5.L[0x676+8p] + U.L[0x67a+8p]` |
| 5116..5118 | PLANUNG: Preis [DM] | edit, Real | ↔ `U.r[0xa02+6p]` price | 0 .. 9999, 2 decimals |

Validation (numeric edit class, P14_399d / CanClose P14_3a60): the text is parsed with Val. The value is
rejected if the parse fails, or if it is below the minimum or above the maximum. The message is
"Die Zahl soll zwischen <min> und <max> sein." (bounds printed without decimals if integral). For
integer fields a fractional value gives "Die Zahl soll ganzzahlig sein". The focus returns to the field
with its text selected. There is no keystroke filter. The text length is limited to width + decimals +
1 characters (planned sales 6 characters, price 8 characters).
* **Upper bound of planned sales** = stock of record 5 + planned production of the alternative,
  evaluated when the dialog opens (`absatz.planned_sales_max`). Merchandise `U.L[0x692+4p]` is **not**
  included, although the period computation includes it in the available quantity. If production is
  changed while the dialog is open, the bound is stale.
* `_x` variant (entry locked): the price fields 5116..5118 are static texts, but **planned sales
  5113..5115 stay editable** and are written back.
* Buttons: OK (id 1) = P16_3799. It first transfers the controls into the buffer. Then it triggers the
  autosave if that is on, and finally runs the standard Ok (validation, then close). Cancel (id 2),
  Help (id 8).
* Write-back happens in the destructor (P16_3274 → P16_3530) on **every** close, OK or cancel. It
  writes the transfer buffer into `U.L[0xa16+4p]` and `U.r[0xa02+6p]` (and the unchanged statics back
  into record 5). Consequences:
  * The autosave triggered by OK runs *before* the destructor writes the new values. The saved
    `u_<u>_temp.dat` therefore has the old prices and plan until the next save.
  * If OK fails validation, the buffer already holds the invalid input. Pressing Cancel afterwards then
    stores the invalid (out-of-range) value.
  * A plain Cancel writes back the values that were loaded, so nothing changes.
* Consumers: price `0xa02+6p` and plan `0xa16+4p`: market model P5_0220 (demand curve and ranking),
  P4_2e45 (mean price), P4_78a4 (price allocation), P4_9b81 (cap by plan). The image counts a price
  change of 30 % or more as negative. See `ref/absatz_a_NOTES.md` and `ref/absatz_b_NOTES.md`.

## 4. Marktforschung (506): "Marktforschungsbericht"

### 4.1 Cost and booking (P1_1bb3)
Each time the menu item is chosen, in **all four alternatives**:
`U.r[0xae9] := env Real at env+0x358` (`G_974d`) and `U.b[0x89c] := 1` (market research bought).
* The price is set by the game master in LE1 (edit 0..1000 TDM, stored ×1000). The default is
  100 TDM = 100000 DM. The test game uses 100000.
* There is no confirmation dialog. The cost is booked before the report is read, even if reading
  fails. Opening the report again in the same period costs nothing extra (the same value is written).
  Help text: "Die Kosten ... sind bereits erfasst. Sie können nun ohne weitere Kosten beliebig oft ...".
* Period: cash `U.r[0xbd9] −= U.r[0xae9]` (kasse line "Mafokosten"), P&L "sonstiger Aufwand", report
  line "Marktforschungskosten". At the end of the period LE1 zeroes `0xae9/0xaeb/0xaed` and `0x89c`
  for every company, so the report has to be bought again each period. The Modellrechnung (P1_3622)
  sets `0xae9` from the flag `0x89c`. A second purchasable item, flag `0x89d` with cost
  `0xaef` = env+0x35e (default 50 TDM), is handled the same way there. It belongs to the production
  or Modellrechnung area.

### 4.2 Data source (P17_0e73, P11_3d45)
`<arbdat>\greennam.<company>` (copy of `greenname`, written by the leader in P15_30cc, 0x2a84-byte
records, layout in `ref/abschluss_NOTES.md`). The program reads the record at index `G_9cb6`
(Seek 0-based), i.e. the newest record, which holds the results of the last computed period. The game
master (company 0) reads `greennam.0`. If the file cannot be opened, the message is "Der
Dateizugriff ist momentan nicht möglich. Bitte versuchen sie es später noch einmal." and the report
stays empty. A read beyond the end of the file is not checked.

### 4.3 Computation (ported: `absatz.mafo_tables`, verified)
Three heap tables are filled (GetMem 0x960 / 0xbd0 / 0xc30):

**T1, bar charts (pages 1..4)**: for each company u and product p, the product's share of the
company's own total:
* page 1 "Verteilung der Produktion (in %)": production `L[u*12+p*4+0x1ea4]` (= `U.L[0x6e6+4p]`)
* page 2 "Ausgaben für Produktpolitik (in %)": R&D budget `R[u*18+p*6+0x2b8]`
* page 3 "Ausgaben für Distributionspolitik (in %)": `R[u*18+p*6+0xf60]`
* page 4 "Ausgaben für Komm.pol.": advertising `R[u*18+p*6+0x858]`

Formula: `v_p := (v_p / Σ_p v_p) * 100`, summed as ((0+v1)+v2)+v3, with a 999 end marker after the
3 values. If the sum is 0, all values become 0. Displayed as one small 3-bar chart per company
("Unt. n"), 5 per row.

**T2, tables (pages 5..10)**, cell [company u][slot 1..4]:
| page | button | title | slot 1..3 (products) | slot 4 |
|---|---|---|---|---|
| 5 | Preise | "Preis der Produkte je U." | price `R[u*18+p*6−0x18]`, 2 decimals | 0 |
| 6 | Marktanteile | "Marktanteil nach Produkten" | market share % (fin.dat G_45ce: own sales / all sales × 100) | 0 |
| 7 | Absatzmengen | "Absatz in Stück je Produkt" | sales quantity `R[u*18+p*6+0x150]` | 0 |
| 8 | Umsatz | "Umsatz in TDM/Produkt u. Gesamtumsatz in DM" | `Round(price*qty/1000)` | "Ges.Ums." = sum of the three rounded TDM values (**TDM**, despite the title) |
| 9 | Personal | "Mitarbeiterstruktur" | slot 1 = 0; slot 2 "Qualifikation A" = Σ of the first five head counts `U.w[0x8e6..0x8ee]`; slot 3 "B" = `U.w[0x8f0]` | 0 |
| 10 | GuV | "Gewinn und Verlust" | slot 1 "Summe aller Per." = green[0x2916+6u]/1000; slot 2 "lfd. Periode" = (net income − G_46d1)/1000; slot 3 "Gesamtumsatz" = revenue/1000 (TDM) | 0 |

Cells are printed with `Str(v:7:d)` (d = 2 for prices, 0 otherwise). **Cells whose value is 0 are
left blank.** Layout: 7 companies per column block (row = (u−1) mod 7 + 1, block = (u−1) div 7 + 1).

**T3, own company (pages 11, 12)**, record of 156 bytes per company:
* page 11 "Rohstoffinfo Unt. n", raw material types 1..4: "Marktvolumen (1000 Stück)" = env
  raw-material market volume (`G_94e1+32k` = env+0xec+32k)/1000; "bestellt (1000 Stück)" = own order
  `L[u*56+k*14+0x1a18]`/1000 (both `Str(:9:0)`); "Kennziffern Rohstoffbeschaffung":
  "Abweichung Einkaufspreis von durchschnittl. Preis (%)" = `U.r[0x860+6k]` and "Anteil am
  Gesamtvolumen (%)" = `U.r[0x878+6k]` (`Str(:4:1)`). The env raw material prices (green 0x235e) are
  copied but not shown.
* page 12 "Kennzahlen Unt. n": GK-Rentabilität, Umsatzrentabilität, EK-Rentabilität, Liquidität,
  ROI, Verschuldungsgrad = fin.dat G_45e6, G_45ec, G_45f2, G_45f8, G_45fe, G_460a (`Str(:4:1)`).
* Players see only their own company here. The game master gets an edit field (id 130) to enter a
  company number 1..n (P17_387c; invalid input is ignored).

**Cannes award**: `obj+0x4d` = the last company u with green byte `[u+0x16f7]` ≠ 0 (U.b[0xa5c], the
advertising award). On page 4 a bitmap button (id 935, game master 936) and the company number are
shown.

Pages are selected with 12 buttons, ids 661..672: Produktion, Prod.pol., Distribution, Komm.pol.,
Preise, Marktanteile, Absatzmengen, Umsatz, Personal, GuV, Rohstoffe, Kennzahlen. They map to pages
1..12 (`obj+0x44`) and trigger a redraw. Other controls: id 2 closes, id 8 opens help. Pages 1..4
are visible to all players (all companies are shown), so the report is a competitor report.

### 4.4 Absatzprognose (trend / correlation)
Not present in SP2.EXE. The DOS help (HILFE.txt *1017..*1023) describes an "Absatzprognose" with trend
and dependency (correlation) analysis. No code or strings for it exist in the Windows player program.
The only remnant is the Modellrechnung input dialog B_MOD_EIN: radio buttons 131 "Marktwachstumsfaktor"
and 132 "eigene Absatzprognose", and per-product edits 133..135 (Modellrechnung area).

## 5. Verification status

| item | method | result |
|---|---|---|
| Mafo tables T1/T2/T3 + Cannes (P17_0e73 + P17_01a5 + P17_0a4d) | original vs port on base game (companies 1, 2), 8 random greennam records, 9/15/20 companies | byte-identical |
| pie scale / diameter / caption budget (P18_006a, P18_00e9, P18_01a6) | 300 random windows | identical |
| hit test (P18_1272) | 300 random clicks near handles | identical |
| drag resize / drag split (P18_1463) | 146 / 154 random cases (incl. negative w, 150..165 band, +5 quirk) | identical |
| paint geometry: handles, centre, radii, re-quantised budget (P18_033d) | 150 windows | identical |
| OK write-back (P18_236a) | 300 cases | identical |
| System Sqrt / Sin / Cos | bit-exact ports vs RTL emulation, 3000 values each | identical |
| Preispolitik transfer buffer (P16_32ca / P16_3530) | emulator | mapping as specified |

Not executed in the emulator: the window constructors, which need the OWL instance thunks
(GlobalAlloc), so the constructor arithmetic is tested through its parts. The edit-control validator
dialogs and the leader's Mafo view (company 0) were not executed either.

## 6. Runtime notes
* `bprt.Sqrt` uses the host sqrt and is not bit-exact. `absatz.sqrt48` is the exact Newton port of
  System Sqrt (SP2 seg22:1936 = LE1 seg24:190c).
* `r48.radd` lacks the System RAdd cut-off: if the exponents differ by 41 or more, BP returns the
  larger operand unchanged. r48 instead rounds, e.g. 1.0 + (−8.37e−13) → 0.99999999999909 instead of
  1.0. `absatz.radd_bp` works around this in Sin. Suggest fixing r48.radd (`if d >= 0x29: return
  larger`).

## 7. Unreachable classic dialogs (`G_9ccd` = 0 only)
`a_werbung_dlg` (P16_26f0, ids 5201..5212), `a_vertrieb_dlg` (P16_1e5c, ids 5301..5312) and
`a_forschung_dlg` (P14_3170, ids 5301..5312) have the same structure:
* budget edits 5x01..5x03: 0..9999 TDM, integer, loaded as `Trunc(U.r[budget]) div 1000`, stored ×1000.
  **Truncation:** the budget is cut to whole TDM even on cancel, because the destructor always writes back.
* percentage edits for the three media/purposes × products: 0..100, integer.
* CanClose: "Fehler ! die Summe der prozentualen Anteile für Produkt X muß 100 % ergeben." (the
  inherited range check result is ignored). `_x` variants show statics only.
Fields as in §2. Werbung: 0xa5b/0xa61/0xa67. Vertrieb: 0xa99/0xa9f/0xaab. Forschung: 0xad5/0xadb/0xae1.
