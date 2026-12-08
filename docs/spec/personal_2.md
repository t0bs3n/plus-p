# SP2 personnel, part 2: Bedarf, Einsatz, Entwicklung, Freisetzung

Scope: the player program SP2.EXE, personnel window (menu 701 "Personal") and its sub-functions
except recruiting (Beschaffung) and the wage-level dialogs, which belong to part 1. Code: segments
10 (main window, Kartei driver, severance pre-computation), 11 (Kurzarbeit), 12 (requirement
planning), 13 (Personaleinsatz window, stock statistics), 14 (Kartei dialog, checks and actions),
plus `P7_3def`/`P7_3e91` (transfer counter file).

Python port: `port/sp2ref/personal2.py`. Differential test: `port/sp2ref/test_personal2.py`
(all 9 test groups identical against the original in the emulator, 200 random cases each; see §9).

Conventions: `rec+0xNN` is a field of the 95-byte personnel record. DS addresses are SP2 addresses.
The environment in SP2 is at DS 0x93f5, so SP2 address = LE1 address - 0x89c. `U` is the company
record of the decision alternative being edited (`G_457b + k*3263`, k = `G_9fa6[u]`). `O` is the
unchanged fifth record (`G_8536`, the state after the last period). `n` = `G_9cb6` is the current
period: the working file is `persdat\MU<u>_P<n>.DAT`. Real arithmetic is Borland Real48, and
`Round` rounds half away from zero.

---------------------------------------------------------------------------------------------------

## 0. Data

### 0.1 Personnel record fields used here (95 bytes, buffer `G_4a07` in SP2)

| Off | Type | Meaning | Set by SP2 (this area) | Consumed by LE1 |
|---|---|---|---|---|
| 0x00 | int | PNR | | |
| 0x02 | int | age | | aging and retirement (P8_9c17) |
| 0x04 | string[15] | name | | |
| 0x14 | shortint | qualification q: 0..4 = a0..a4, 5..10 = b0..b5 | Mindereinsatz: q-1 / q+1 | everywhere |
| 0x15 | Real | wage DM/h (a) or salary DM/period (b) | Lohn (part 1) | wage cost P8_54de |
| 0x1b | shortint | place: 0..3 machine type 1..4, 4 Marketing, 5 F&E, 6 Vertrieb, 7 Verwaltung, 8 not placed ("neu") | Einsatz | minutes (P8_54de), admin staffing (P2_19cb) |
| 0x1c | Real | Leistungsgrad LG % | Einsatz, Fortbildung, Entlassung | minutes, LG statistics |
| 0x22 | int | contractual hours per period (480 in the test game) | | minutes, wage |
| 0x24 | Real | overtime premium % | | wage |
| 0x2a | int | overtime hours | Einsatz (reset to 0), Kurzarbeit (reset to 0) | minutes, wage |
| 0x2c | Real | severance (Abfindung) | pre-computation §5.6 | severance when leaving (used if > 0) |
| 0x32 | byte | department code: 4 = production, 0..3 = Mkt/F&E/Vertr/Verw | Einsatz | never read (by LE1 or SP2) |
| 0x33 | byte | KÜ: dismissed / resigned (with 0x39: early retirement) | Entlassung, Frühpensionierung | leaving |
| 0x34 | int | period of leaving; 2500 (0x9c4) = "none" marker; with QU: end of the course | Entlassung, Qualifizieren, Fortbildung | leaving, end of QU |
| 0x36 | byte | QU: qualification measure | Qualifizieren | QU processing, no minutes |
| 0x37 | byte | ME: Mindereinsatz (q already lowered by one) | Mindereinsatz | read as "promotion": q+1, counted in U[0x9ac] |
| 0x38 | byte | KR: sick | | no minutes |
| 0x39 | byte | P: retirement (with KÜ: early retirement) | Frühpensionierung, automatic at retirement age | leaving |
| 0x3a | byte | KA: short-time work | Kurzarbeit | minutes, wage |
| 0x3b | int | short-time hours (kept for one period after KA ends) | Kurzarbeit | minutes, wage |
| 0x3d | byte | IT: in-house training (Fortbildung) | Fortbildung | LG := target |
| 0x3e | Real | cost of the in-house training | Fortbildung | U[0x9e2] training cost |
| 0x50 | int | period in which the person was hired | Beschaffung (part 1) | |
| 0x53 | Real | culture index | | fluctuation, sickness |
| 0x59 | Real | target LG after IT (100 after a passed QU); not 0 = "developed last period" | Fortbildung | IT, blocking rule |

### 0.2 MA_P table (persdat\MA_P<n>.DAT, 840 bytes, loaded to DS 0x4560 by P10_1de3)

Real arrays are indexed by q = 0..10 (stride 6), int arrays by q (stride 2):
0x4560 qualification cost, 0x45a2 duration of a qualification (periods), 0x45e4 int notice period,
0x45fa in-house training cost per LG point, 0x485e tariff wage / minimum salary,
0x48a0 int retirement age, 0x48a2 int early-retirement age. (LE1: same table at 0x4dfc.)

### 0.3 Files

* `persdat\MU<u>_P<n>.DAT`: the working personnel file of the current alternative. Switching
  alternatives copies it to and from `persdat\TMP\MU<u>.T<k>` (seg 3/9, not part of this area).
  All edits of this area go directly into this file.
* `persdat\ABF<u>.DAT`: records of 8 bytes, 4 ints = the period in which the severance
  pre-computation last ran for alternatives 1..4 (§5.6).
* `fin\ums<u>_<k>.idt`: one int, the number of transfers ("Umsetzungen") in alternative k.
  It is read when the Einsatz window opens (P7_3e91; created with 0 if missing) and written when the
  window closes (P7_3def). LE1 (P1_359d) copies the chosen alternative's counter into
  `fin\end_um.dat` and deletes the .idt files. Effect: culture Δ - 0.002 per transfer (MODELL 3.4).
* `persdat\sort\mit_<u>.tmp`: scratch list of the Einsatz window.

---------------------------------------------------------------------------------------------------

## 1. Personnel window (menu 701, P10_2d57)

Opening the window:
1. Builds file names (P10_1cd6), assigns and resets the working file (`G_4a66`, record size 95),
   loads MA_P (P10_1de3).
2. Opens `persdat\ABF<u>.DAT` (record size 8). **If the file cannot be opened, the window is not
   set up** (constructor returns early). Reads record 0. If its slot k (alternative) differs from
   n: slot k := n, the record is written at **record index k-1**, and the severance pre-computation
   (§5.6) runs. Bug: for alternatives 2..4 the write goes to record k-1, but record 0 is read next
   time. So for these alternatives the pre-computation runs every time the window is opened,
   and the severance compounds (§5.6).
3. List box 101 (multi-select, header `"   Qual. LG Alter Ma  Q FB  FP  Kue KA ME EL Lohn/G"`)
   is filled in file order. The file is sorted by LE1 by qualification, then LG descending.
   While filling (P10_1e58), **a person whose age equals the retirement age exactly gets P := 1**
   (written back; no leaving period is set).

List line (P14_010f, ported as `P14_010f`, verified):
`StrL(PNR,3) + ' ' + name (padded with blanks to 15 characters if shorter) + q name ('a0'..'b5')
+ '  ' + StrR(LG,3,0) + ' (' + StrL(age,2) + 'J)' + place + flags`.
Place is one of ` Ma1 `..` Ma4 `, ` Mark`, ` F&E `, ` Vert`, ` Verw`, ` neu `, or ` GF  ` for any b5.
Flags are added in this order: ` krank`; otherwise ` Qualifizierung` if QU, then
`Inhouse Train.` if IT (no leading blank). Then ` Frühpensionierung` (KÜ and P), ` Kuendigung`
(KÜ, not P), ` ges. Pensionierung` (P, not KÜ), ` Kurzarbeit`, ` Mindereinsatz`.
A record with PNR 0 gives 73 blanks.

Buttons (command id → handler):

| id | function | section |
|---|---|---|
| 911 | Qualifizieren for all selected persons (Kartei mode 0) | §4.2 |
| 912 | Fortbildung (mode 1) | §4.3 |
| 913 | Entlassung (mode 2) | §5.2 |
| 914 | Frühpensionierung (mode 3) | §5.3 |
| 915 | Mindereinsatz (mode 4) | §5.4 |
| 922 | Lohn (mode 5, wage of one person; part 1) | §4.5 |
| 107 / double click in the list | Personalkartei (mode 6, card with all action buttons) | §4.1 |
| 920 | Kurzarbeit dialog | §5.1 |
| 923 | Lohnänderung in % for the selected persons (P_LOHNPROZENT_DLG; part 1) | |
| 921 | Bestand (stock statistics, P_BESTAND_DIALOG) | §6 |
| 924 | Personaleinsatz window | §2, §3 |
| 925 / 926 | Beschaffung: Anforderung / Auswahl (part 1) | |
| 934 | close the window (P10_173c) | |
| 8 | help (id 13) | |

---------------------------------------------------------------------------------------------------

## 2. BEDARF: requirement planning

There is no separate Bedarf dialog. The required staff is painted into the grid of the
Personaleinsatz window (§3) for the active view. The production target is not entered here, as
the old DOS help describes. SP2 uses the planned production quantities of the alternative
(`U[0x67a+p*8]`, Produktionsmengen dialog).

### 2.1 Administration (view "Absatz/Verw."), P12_1894 with nested P12_14f5 (`P12_14f5`, `P12_1894`)

Base per department, from the alternative record U:

| row i | department | base_i |
|---|---|---|
| 1 | Marketing | Round((Σ_{j=1..3} U.r[0xa32+6j]) / 1000 / 20) (advertising budgets 0xa38/0xa3e/0xa44) |
| 2 | F&E | Round((Σ U.r[0xaad+6j]) / 1000 / 20) (R&D budgets 0xab3/0xab9/0xabf) |
| 3 | Vertrieb | Round((Σ U.r[0xa71+6j]) / 1000 / 20) (sales budgets 0xa77/0xa7d/0xa83) |
| 4 | Verwaltung | U.w[0xa06] div 20 + 1 (head count) |

In words: one person per 20,000 DM of budget, and one administrator per 20 employees plus one.
Target per qualification: `target[i][b_j] = Round(base_i / 8 * w_j)`, w = (1, 1, 3, 2, 1) for
b0..b4 (Real division; the sums are accumulated as `budget + acc`). This is the same formula as
LE1 P2_12fa (personal_b), which the period computation uses for the admin LG; here it is computed
on the alternative being planned.

Display: each department × b0..b4 cell shows `StrL(target, 3)` on a background colour value
c (P12_1ec7 turns c into RGB: r = 200 - c, g = c, both raised together until one reaches 200, blue 0;
so 0 = red, 100 = yellow, 200 = green). The value depends on the actual number of persons a in the cell
(P13_0213, §3.2): `a >= target` → 200, `a <> 0` → 100, else 0.
An empty cell with target 0 is therefore green.

Management cell (column 6, row 4): the target number of b5 depends on the head count h = U.w[0xa06].
h ≤ 100 → 1, h ≤ 500 → 2, else 3. The colour depends on a = number of placed b5 (not "neu"):

| h | a = 0 | a = 1 | a = 2 | a = 3 | 4 ≤ a ≤ 5 | a = 6 | a = 7 | larger |
|---|---|---|---|---|---|---|---|---|
| ≤ 100 (target 1) | red | green | yellow | yellow | yellow | red | red | red |
| 101..500 (target 2) | red | yellow | green | yellow | yellow | yellow | red | red |
| > 500 (target 3) | red | red | yellow | green | yellow | yellow | yellow | red |

(Too many management staff becomes red again above the band.)

### 2.2 Production (view "Produktion"), P12_34e2 → P12_2473, P12_1f82 (`P12_2473`, `P12_1f82`)

1. **Available minutes** (P12_1f82) are recomputed from the working file and **written into the
   alternative record** `U[0x70e + t*30 + g*6]` (t = machine type 1..4, g = 1..5 for a0..a4). This
   is the same formula as LE1 P8_54de step 1. Persons count if q is 0..4, pos is 0..3, not QU and
   not KR. They add `hours*60*LG/100`, plus `overtime*60*LG/100`, or minus
   `KA-hours*60*LG/100` when on short-time work. (Persons who are leaving, in IT, or on
   Mindereinsatz count normally; a Mindereinsatz person counts at its lowered q.)
   The loop counter `G_4ca7` keeps the record count.
2. **Machine minutes needed** per type: `need_t = Σ_p ENV.r[0x93ba + p*65 + t*6] * U.l[0x67a + p*8]`
   (machine time per unit of product p times planned quantity; LE1 0x9c56).
3. **Bedarf** per cell: `Bedarf[t,g] = need_t * ENV.w[0x95b1 + t*10 + g*2]` (int factor: minutes of
   a(g-1) per machine minute, LE1 0x9e4d; LE1 production uses the same factor as a divisor).
4. **Differenz** `= U.r[0x70e + t*30 + g*6] - Bedarf[t,g]`.
5. Cell status (byte written to the caller's array, index (t-1)*5 + g-1, also used as the background
   of the count): Diff < -5000 → 0 (red), Diff < 0 → 100 (yellow), Diff < 28000 → 200
   (green), Diff ≥ 28000 → 0 (red, overstaffed).
6. Texts per cell: `StrR(Bedarf, 8, 0)` at the top, `StrR(Diff, 8, 0)` 30 px lower; the last cell
   also has the legend 'Bedarf' / 'Differenz' / 'in Minuten'.

Computed but never shown (dead results, kept in the port as `slack`, `util`, `bs_balance`,
`raw_balance`): capacity slack `O.l[0x6ba+4t] * (U.b[0x6b1]/100) - need_t`, utilisation
`need_t / capacity * 100`, operating-material balance per c = 1..3
(`O.l[0x652+12c] + U.l[0x64e+12c] - Σ_t productive_machines_t * ENV.b[0x94a6+18t+c]`, where productive
machines are those of O whose total life ≠ remaining life), and raw-material balance per b = 1..4
(`O.r[0x5dc+26b] + O.l[0x5e8+26b] - Σ_p plan_p * ENV.r[0x93d2+65p+6b]`).

---------------------------------------------------------------------------------------------------

## 3. EINSATZ: Personaleinsatz window (button 924, P13_20c3)

### 3.1 Layout and interaction

* Radio buttons 111 'Produktion' / 112 'Absatz/Verw.' (group 120, P13_1ba1) switch the view.
  Switching resets the selection to (column 1, row 1) and the list filter to (q = 0, pos = 0)
  or (q = 5, pos = 4).
* The grid starts at x = 60, y = 140, with cells of 50 × 50. Columns are a0..a4 or b0..b4,
  plus column 6 = b5 in the admin view. Rows 1..4 are MA 1..4 or Mark/F+E/Vertr/Verw, and row 5 is "neu"
  (not yet placed). The count is drawn in the cell centre (string array `G_37c0 + k*26`). Row 5
  only shows a count if it is not '0'. Backgrounds: production count cells take the status colour
  of §2.2, admin count cells are grey 150, and row 5 is grey 250.
* Double click on a cell (P13_2ca5) selects it: column 1..6, row 1..5. Columns 1..5 accept
  row 5 only if its count is not '0'. Column 6 (admin view only) accepts row 4 always and row 5
  only if the count of new b5 is not '0'. The list box
  101 then shows the persons of that cell (P13_1c74): not QU, not KR, q = column's q, pos = row's
  place (row 5 → 8). In the b5 column every b5 that is not new is listed. List line:
  `StrL(PNR,3) ' ' name`, padded to 19, then (production view, a-levels) the hours worked
  (`hours - KA hours` if KA, else `hours + overtime`) + ' Std', padded to 24, then
  `'LG: ' StrL(Round(LG),3) '%'`.
* Title text: 'Produktionsmitarbeiter' or 'Absatz u. Verwaltungsmitarbeiter'; selection text
  '<col> an <row>' / '<col> neu' / 'Gefue. b5' / 'b5 neu'; 'Umsetzungen : <count>' at (400,380).
* **Assignment = drag and drop**: press the mouse on a list entry (sets the drag flag) and move
  the mouse into a cell of the **same column** (rows 1..4 only) → P13_2407 for the list's current
  person. There is no keyboard path, no auto-assignment ("auto-einsatz" of the DOS help does not
  exist in SP2) and no overtime input (see 3.3).
* Rules enforced by the grid: the a-levels appear only in the production view and the b-levels
  only in the admin view, and a drop is accepted only in the person's own column, so a person can
  only be placed within its own area. b5 can be dropped on rows 1..4 of column 6. Any place other
  than 8 makes it "Gesch.führung", whatever the department. A placed person cannot be moved back
  to row 5 ("neu").
* Closing (934) writes the transfer counter to `fin\ums<u>_<k>.idt`; help 8 (help ids 41/42).

### 3.2 Cell counts (P13_0029 production, P13_0213 admin; ported, verified)

Persons in QU or sick are not counted. Production: k = row*5 + q + 1 for q 0..4, row 0..3 =
pos 0..3, row 4 = pos 8; a-levels at pos 4..7 are ignored. Admin: k = row*5 + (q-5) + 1 for
b0..b4 with row 0..3 = pos 4..7, row 4 = pos 8; k = 26 is placed b5 (any pos ≠ 8) and k = 27 is
new b5. The admin counts (k = 1..27) are also handed to P12_1894 as an int array.

### 3.3 Assigning a person (P13_2407, ported as `P13_2407`, verified)

Input: the list's current person and the target row r (1..4).
* New place: a-level → pos = r-1 (machine type r). b-level → pos = r+3 (Mkt/F&E/Vertr/Verw).
* **Transfer**: if the old pos ≠ 8 and the new pos ≠ old pos, the window's transfer counter
  increases by 1 and the LG penalty d increases by 3.
* a-levels only: an overtime change old → new adds `ot_lg_delta(new, old)` to d (table below).
  Then **LG := LG - d if d < LG** (a negative d raises LG), overtime := new, rec+0x32 := 4.
  b-levels: LG unchanged, rec+0x32 := r-1.
* **The new overtime is hard-coded 0** in the shipped program, because the input was removed. So
  every assignment of an a-level resets its overtime to 0. The checks 'Bei Kurzarbeit sind
  Überstunden unzulässig.' (KA and new > 0) and 'Mehr als 90 Überstunden sind unzulässig.' (new >
  90 without KA; message only, no clamp) are unreachable. The overtime range 0..90 of the help is
  therefore not enforced anywhere in SP2.
* The record is found again in the working file by PNR (first match) and rewritten. The counts and
  the list file are rebuilt; the list uses the plain filter, without the b5 special case.

`ot_lg_delta(new, old)` (LG points subtracted; negative = gain):

| new \ old | < 10 | 10..19 | 20..39 | 40..59 | 60 | > 60 |
|---|---|---|---|---|---|---|
| new < old, new < 10 | 0 | -3 | -4 (sic) | -3 | -4 | -4 |
| new < old, 10..19 | | 0 | -1 | -2 | -4 | -4 |
| new < old, 20..39 | | | 0 | -1 | -3 | -3 |
| new < old, 40..59 | | | | 0 | -2 | -2 |
| new < old, ≥ 60 | | | | | 0 | 0 |
| new > old, 10..19 | 3 | 0 | | | | |
| new > old, 20..39 | 4 | 1 | 0 | | | |
| new > old, 40..59 | 5 | 2 | 1 | 0 | | |
| new > old, ≥ 60 | 7 | 4 | 3 | 2 | 0 | 0 |

The 20..39 → < 10 entry is -4 where the pattern suggests -2. That is probably a typo in the
original. Since new = 0, the reachable effect is: reducing existing overtime to 0 raises LG by 3 or
4 points if the old overtime was ≥ 10 (-3 for 10..19 and 40..59, -4 for 20..39 and ≥ 60). A
transfer between machines costs 3 points. Both combine; for example, a transfer with 25 old
overtime hours gives d = -1.

---------------------------------------------------------------------------------------------------

## 4. ENTWICKLUNG and the Personalkartei

### 4.1 Kartei driver (P10_1fc8) and dialog (P14_0ad7, P14_1934, P14_12b2, P14_15ce)

* The selected list entries are fetched with LB_GETSELCOUNT / LB_GETSELITEMS (max 100). Quirk:
  if more than 30 are selected, the count is set to **100** (not 30), so navigation can run into
  unused array slots. The persons are processed one at a time in a loop:
  read the record, run the pre-check of the chosen mode, open the card (mode, or mode 7 = "blocked"
  with the check's message code), then **write the record back** to the working file and update its
  list line. A blocked person (code ≠ 0) gets the card in mode 7: no measure texts, button 110
  'Info' shows the message (P_MSG_DIALOG), and field 112 says 'darf nicht'.
  Buttons 931 'runter' / 930 'hoch' go to the next or previous selected person.
  934 ends the loop. In the card with all buttons (P_FREI_ALLES, mode 6), 811..815 and 822 switch
  to mode 0..5 for the same person. Dialog templates: P_FREI_ALLES(_EINS) for mode 6 and
  P_FREISETZUNG(_EINS) otherwise; the `_EINS` variants (no navigation) are used if only one person
  is selected. Help ids 70..76 (modes 0..6), 82 (mode 7).
* Card fields: 101 'PNR  Name', 102 q, 103 wage `StrR(w,9,2)` + ' DM/Std.' / ' DM/Per.'
  (label 108 'Lohn   : ' / 'Gehalt : '), 104 LG 'x % ==> y %', 105 age ' Jahre',
  109/106 'Eingesetzt an/in : ' + place ('Maschine 1..4', 'Marketing', 'For.+ Entw.', 'Vertrieb',
  'Finanzen' (pos 7!), 'n. einges.', 'Gesch.führung' for b5), 111 the list line,
  114 'i. von m markierten', 107/112/113 mode texts, button 110 = action toggle. The caption of 110
  is the mode name ('Qualifizierung', 'Entlassung', 'Mindereinsatz', 'Frühpensionierung'),
  'rückgängig' when the measure is set, and 'Info' when blocked. 113: '(ist ab Per. <leave> weg)', or
  '(ist in Per. <leave-1> weg)' if QU. It is shown if n ≤ leave ≠ 2500.
* Card start (P14_0ad7, `kartei_init`): a stale leave period 0 < leave < n is cleared. Shown
  "current" LG x = Round(LG/0.75) if KÜ is set, or if a leave period is pending without KÜ, QU and IT
  (a dismissal reduces LG by 25 %, see §5.2). Otherwise x = Round(LG).
  The arrow value y is LG*0.75 (KÜ set, leave 0 or 2500: dismissal decided but not applied yet),
  LG/0.75 (KÜ cleared, leave pending, not QU, leave ≠ 2500), else LG; for IT: Round(target).
* Message codes (string table, code c → strings 3(c-1)..3c-1, P_MSG_DIALOG):
  1 early-retirement age not reached; 2 lowest qualification, no Minderqualifikation;
  3 dismissal already running, cannot be withdrawn; 4 leaves next period (dismissal/retirement);
  5 qualification next period, Mindereinsatz pointless; 6 retires next period, cannot be dismissed;
  7 legal retirement age reached, retirement cannot be withdrawn; 8 already dismissed, no early
  retirement; 9 in training/qualification, dismissal pointless; 10 already early-retired, no
  dismissal; 12 'FRÜHPENSIONIERUNG', 13 'K R A N K H E I T', 14 'K Ü N D I G U N G' (each "Dieser
  Mitarbeiter kann nicht entwickelt werden."); 15 blocked this period, developed last period; 16
  highest qualification; 17 on a qualification course; 18 blocked by the last development measure;
  19 in-house training already planned.

### 4.2 Qualifizieren (mode 0)

Pre-check P14_0803 (`P14_0803`, verified). Later rules override earlier ones:
16 if q = 4 or q = 10; 17 if QU and leave ≠ Trunc(n + duration[q]) (course started in an earlier
period); 18 if not QU, not IT and target LG ≠ 0; 12/13/14 if KÜ or KR (12 if P, else 13 if KR,
else 14); 19 if IT.

**"Only every second period"**: after a passed qualification, LE1 sets target LG := 100. After an
in-house training the target stays set for one more period, until LE1 clears it at the start of
the next run if neither QU nor IT is set. So rule 18/15 blocks any development measure in the
period right after one.

**The 90 % rule of the help does not exist.** Neither SP2 nor LE1 tests the LG: the success chance
is the MA_P rate of the qualification level only (LE1 P8_9c17).

Toggle (button 110, P14_12b2): QU on → QU := 1, leave := Trunc(n + duration[q]) (int). QU off →
QU := 0, and leave := 0 unless leave > 1000 (so the 2500 marker of an IT survives).
Card texts: 'Ausbildung von <q> nach <q+1>', 'Entstehende Kosten:' StrR(QCOST[q],5,2),
'Qualifizieren : ja/nein'. The cost is not booked by SP2. LE1 books MA_P qualification cost[q]
when the course ends.
LE1 effect: QU persons give no minutes. At leave = next period (or 0/2500) the course ends:
success with the MA_P rate gives q+1, target LG = 100 and LG - Random(20).

### 4.3 Fortbildung = in-house training (mode 1)

Pre-check P14_0a31 (`P14_0a31`, verified): 12/13/14 (KÜ or KR); 15 if not QU, not IT and target ≠ 0;
17 if QU.

Card: scrollbar 120 with range 0..15 (position = 15 - delta). On opening: base = Round(LG). If an
IT is already planned, it is undone in the buffer: base = Round(LG) + (Round(target) - Round(LG)) div 2,
LG := base, delta = target - base. Moving the bar (P14_2c3d, `fortbildung_preview`) sets
delta = 15 - pos and writes target LG := base + delta into the record buffer at once. The display
is '<base-delta> % ==> <base+delta> %' and 'Kosten : ' StrR(delta * ITcost[q], 5, 0) ' DM ';
texts 'Erhoehen Sie die ' / 'Fortbildungsaufwendungen:'.
Closing the card (destructor P14_15ce, `P14_15ce`, verified):
* 0 < delta ≤ 15: IT := 1, target := LG + delta, **LG := LG - delta** (the training period runs at
  reduced LG), cost rec+0x3e := delta * ITcost[q], leave := 2500 unless QU.
* otherwise: IT := 0, target := 0, cost := 0, leave := 0 unless QU.
LE1: rec+0x3e is added to training cost U[0x9e2] (P8_54de), and afterwards LG := target. Net effect
after the period: LG + delta. The target is not capped by MAXLG.

### 4.4 Kulturindex

No dialog of the SP2 personnel area shows or computes a culture index. The culture value
rec+0x53 is not displayed in the list, card or Einsatz window. The only display of culture in SP2
is the "Soft Facts" statistics window (menu 103, seg 2, chart of the history), which is outside
this area. The DOS-era windows "Kulturindex" and "Freisetzungskosten" of the help (H.TXT) are not
implemented. The index itself is computed by LE1 (MODELL 3.4). Influences from this area:
Umsetzungen (-0.002 each), short-time work, dismissals, Mindereinsatz (counted as promotion,
positive), qualification, training.

### 4.5 Lohn (mode 5; wage, belongs to part 1)

Edit 141 + scrollbar 140. Range: a-levels [min wage, 200 DM/h]; b-levels [min salary, 900,000]
(scroll in thousands). OK (P14_0663): value capped at the maximum, then raised to the MA_P minimum
wage. Scroll (P14_28c4) quirk: after the floor, `if Round(min)+1 >= wage then wage := min`. For
b-levels this compares thousands with DM and never triggers. Text 'Mindestlohn :' StrR(min,9,2).

---------------------------------------------------------------------------------------------------

## 5. FREISETZUNG

### 5.1 Kurzarbeit (button 920, dialog P_KURZARB, P11_0a02 ff., ported)

Per a-level q = 0..4: check box 101+q, text 111+q (`StrL(hours,3)` + ' Std.' or blank).
* Initial state (P11_075d): flag[q] = 1 if any record of q has KA. hours[q] = rec+0x3b of the
  **last** record of q in file order.
* Click on box q (P11_0d3e, `kurz_click`):
  1. **P_KURZ_2** 'Es wurden in dieser Periode schon Bewerber dieser Qualifikationsstufe
     eingestellt …': if any record of q in the working file has `rec+0x50 = n` (hired this period).
  2. **P_KURZ_1** 'Für diese Qualifikationsstufe ist in der letzten Periode schon Kurzarbeit
     beantragt worden …': if flag[q] = 0 but hours[q] ≠ 0. LE1 clears KA after a period but keeps
     the hours for one more period, so **short-time work is never allowed in two consecutive
     periods**.
  3. Flag set → cleared: hours[q] := 0, flag := 0.
  4. Flag clear → **P_KURZ_A** asks 'Um wieviele Stunden soll die Arbeitszeit verkürzt werden?'
     (edit 101 + scrollbar 102, integer 0..max, max = 192 for a0..a2, 168 for a3, 144 for a4,
     message 'Die Zahl soll zwischen 0 und max sein.'). hours := input, flag := 1. If
     0 < hours ≤ 192: if nobody has q, the message box 'Lohnersparnis' says 'Da diese Qual.stufe bei ihnen nicht besetzt
     ist, hat die angeordnete Kurzarbeit keine Auswirkungen'. Otherwise **P_KURZ_3** opens
     ('Lohnersparnis'). If hours = 0, flag := 0.
* **P_KURZ_3 savings** (P11_00d9 + P11_0675, `P11_00d9`, `P11_0675`, verified):
  `total = hours × Σ_{persons of q} hourly wage` (field 101, StrR(·,8,2)) and
  `average = total / number of persons of q` (field 102). The labels are "insgesamt …
  DM / Periode und Person" and "durchschnittlich … DM / Periode und Person": the units in the
  resource are mis-assigned; total is DM per period, average is DM per period and person.
  All persons of q count, including sick, QU or leaving ones. A person on Mindereinsatz is counted
  at q+1 (its real level). Quirks: a Mindereinsatz record with q = 4 is not counted at all, and for
  b0 on Mindereinsatz the salary is added to slot 5 although the count goes to slot 6. Both only
  affect the never-displayed b sums.
* OK (P11_087f): every record with q 0..4: if flag[q]: KA := 1, KA hours := hours[q],
  **overtime := 0**; else KA := 0, KA hours := hours[q] (keeps last period's hours, which is what
  makes rule 2 work next period). Cancel: nothing written. Box 'Hilfe' = help 50.
* LE1: minutes and wage use (hours - KA hours) (P8_54de); KA lowers culture; KA ends after the period.
  (The dialog handler for an edit 106 (P11_0b64 → G_4ae6) refers to a control that the
  template does not have.)

### 5.2 Entlassung (mode 2)

Pre-check P14_09c7 (`P14_09c7`, verified): not KÜ: 6 if P (retires), 9 if QU or IT. KÜ: 10 if P
(early retirement), 3 if leave ≠ 0 (dismissal or resignation already running).
Toggle 110: KÜ := 1 - KÜ ('Entlassung : ja/nein'). Field 112 shows 'Abfindungskosten : '
StrR(rec+0x2c, 10, 2) ' DM'.
Applied when the card closes (P14_15ce):
* KÜ = 1 and leave ∈ {0, 2500}: **leave := n + notice[q]** (MA_P), **LG := LG × 0.75**.
* KÜ = 0 and leave - n = notice[q] (undone in the same card session): leave := 0, LG := LG / 0.75.
Consequence: once the card is closed, the dismissal can no longer be withdrawn (code 3 on the
next opening). LE1: the person leaves when its next period equals leave; LG × 4/3 back to the
labour market. The preset severance rec+0x2c is used if > 0 (else 1.5 × wage × hours or
1.5 × salary).

### 5.3 Frühpensionierung (mode 3)

Pre-check P14_0970 (`P14_0970`, verified): P = 0: 1 if age < early-retirement age, 8 if KÜ;
P = 1: 7 if age ≥ retirement age.
Toggle 110 (P14_12b2): P = 0 → (same checks, message if failing) P := 1, KÜ := 1. P = 1 →
refused at the legal age (7), else P := 0 and KÜ := 0. No leave period is set: LE1 sets
leave := next period for every P+KÜ record and pays severance × 1.1 (if rec+0x2c is preset,
otherwise 3 × base × 1.1). Card: 'Frühpensionierung : ja/nein' (KÜ set) or 'Pensionierung     :
ja/nein', and 'Abfindungskosten : ' StrR(rec+0x2c × 1.1, 10, 2) ' DM'.
Automatic retirement: the list fill sets P at age = retirement age. LE1 sets P and leave at the
yearly aging.

### 5.4 Mindereinsatz (mode 4): one level lower for one period

Pre-check P14_0900 (`P14_0900`, verified), only when ME = 0: 2 if q ∈ {0, 5} (a0/b0); 4 if P or
(KÜ and leave = **n - 1**); 5 if QU.
Bug: the leave test compares with n - 1 instead of n + 1, so a dismissed person who leaves next
period is not blocked.
Toggle 110: ME = 0 → ME := 1 and **q := q - 1 at once** (the person now counts as the lower level
everywhere in SP2: Einsatz grid, Bedarf, list). ME = 1 → ME := 0, q := q + 1. The wage stays
unchanged, as the help says ("das zu zahlende Gehalt bleibt jedoch konstant"). q is range-checked
0..10 (RunError 201 outside, unreachable in play).
LE1 treats rec+0x37 as "promotion": q := q + 1, counted in U[0x9ac] (promotions) and therefore
**positive in the culture index**.

### 5.5 Statistics (button 921, P_BESTAND_DIALOG, P13_32e8/P13_39ca, `P13_32e8`, verified)

Per q = a0..b5 (columns): Bestand (all records), Zugänge (pos 8), Kündigung (KÜ = 1), krank
(KR = 1), Lehrgang (QU = 1), Pensioniert (P = 1). Zeros are shown as blank. Control id =
100 + (q+1) + row*11 (row 0 = Bestand). Also computed but not shown: the b total and wage classes
(a: ≤ 20, ≤ 30, ≤ 40, > 40 DM/h; b: ≤ 3000, ≤ 7500, ≤ 12000, > 12000 DM).
The "Freisetzungskosten" window of the DOS help does not exist. The only cost previews are the
card texts (§4.2, 4.3, 5.2, 5.3) and P_KURZ_3.

### 5.6 Severance pre-computation (P10_125c, `P10_125c`, verified)

Runs when the personnel window opens (§1, step 2). For every record:
```
base = Int(1.5 * wage * hours)   (q = 0..4)      base = Int(1.5 * salary)   (otherwise)
if base > rec+0x2c: rec+0x2c := base
if n - rec+0x50 >= 4: rec+0x2c := Int((n - hired)/4 * 1.1 * rec+0x2c)
```
The stored value is the starting point next time, so for persons hired at least 4 periods ago the
severance **compounds**: once per period, and in alternatives 2..4 on every opening of the window
(ABF bug, §1). With rec+0x2c preset, LE1's own factors are never used (3 × for retirement; 1.5 ×
for dismissal). Only the 1.1 for early retirement is applied on top.

---------------------------------------------------------------------------------------------------

## 6. Unused resources

`P_AENDERUNGEN` ('im Personalbereich vorgenommene Änderungen', list box 101), `PERS_WARNUNG`
(6 text lines, buttons 800/1) and `FORTBILDUNG_DLG` ('Erhöhen Sie den Leistungsgrad ?', edit 106 +
scrollbar 105, 'LEISTUNGSGRAD:') are in the resource file, but no code creates them: their names
do not occur in the data segment. A re-implementation may use them as intended (a change log, a
warning, a separate training dialog) but the original has no logic for them.

## 7. Cross-reference to the period computation

| SP2 action | record fields | LE1 consumer (port/ref) |
|---|---|---|
| Einsatz | 0x1b, 0x1c, 0x2a, 0x32; transfer counter file | P8_54de minutes, P2_19cb admin LG; culture (end_um.dat) |
| Qualifizieren | 0x36, 0x34 | P8_9c17 (cost 4dfc[q], success 4ed8[q]), P8_54de (no minutes, training cost) |
| Fortbildung | 0x3d, 0x59, 0x1c, 0x3e, 0x34 | P8_54de (0x3e → U[0x9e2]), P8_9c17 (LG := target) |
| Kurzarbeit | 0x3a, 0x3b, 0x2a | P8_54de minutes and wages, culture, P8_9c17 clears |
| Entlassung | 0x33, 0x34, 0x1c | P8_9c17 leaving, severance |
| Frühpensionierung | 0x39, 0x33 | P8_9c17 (leave := next, severance × 1.1) |
| Mindereinsatz | 0x37, 0x14 | P8_9c17 'promotion' (q+1, U[0x9ac]) |
| severance pre-computation | 0x2c | P8_9c17 `_severance` (used if > 0) |
| Bedarf (production) | U[0x70e..] of the alternative | same field later written by LE1 P8_54de |

## 8. Oddities (summary)

1. The overtime input is removed (new overtime = 0 hard-coded): assignment always resets
   overtime, and the 0..90 and KA checks are dead.
2. ABF<u>.DAT is written at record k-1 but always read at record 0, so for alternatives 2..4
   the severance is recomputed and compounds on every opening. A missing ABF file prevents the
   personnel window from opening.
3. The severance multiplier (service/4 × 1.1) compounds from period to period.
4. Mindereinsatz check compares the leave period with n - 1; LE1 counts Mindereinsatz as a
   promotion (statistics and culture).
5. More than 30 selected persons → count 100.
6. ot_lg_delta table entry (20..39 → 0) = -4 instead of the pattern's -2.
7. P_KURZ_3 unit labels are swapped; the savings ignore sickness, leaving and QU.
8. The Kartei shows pos 7 as 'Finanzen' (Verwaltung elsewhere).
9. In P11_00d9 a b0 person on Mindereinsatz adds its salary to slot 5 but counts in slot 6, and
   an a4/b5-lowered record (q = 4 or 10 with ME) is not counted (never displayed).
10. The help's 90 % qualification warning, auto-assignment, culture and severance-cost windows do
    not exist in SP2.

## 9. Verification

`python3 -I sp2ref/test_personal2.py 200` (from $S/port), against SP2_test.EXE in the emulator,
random personnel files, budgets, plans, environment factors, MA_P values and periods:

| test | original procedures | result |
|---|---|---|
| admin Bedarf | P12_1894 + nested P12_14f5 (TextOut texts and SetBkColor colours captured) | identical, 200 cases |
| production Bedarf | P12_34e2 → P12_2473, P12_1f82 (alternative record, status bytes, texts) | identical, 200 |
| Einsatz counts | P13_0029, P13_0213 | identical, 200 |
| statistics | P13_32e8 | identical, 200 |
| severance | P10_125c (file) | identical, 200 |
| Kurzarbeit | P11_00d9, P11_0675, P11_0bc8, P11_075d, P11_087f | identical, 200 |
| Kartei checks + list line | P14_0803, P14_0a31, P14_09c7, P14_0970, P14_0900, P14_010f | identical, 20 × 30 records |
| Kartei toggle / close | P14_12b2 (modes 0, 2, 3, 4, incl. message paths with a stubbed dialog), P14_15ce (modes 1, 2) | identical, 20 × 40 |
| transfer | P13_2407 (working file, list file, transfer counter) | identical, 200 |

Not verified in the emulator (they are ported from the listing): `kartei_init` (P14_0ad7 data part),
`fortbildung_preview` (P14_2c3d), `kartei_costs` (P14_1934 texts), `kurz_click` (flow of
P11_0d3e; its parts are verified), `einsatz_list_line` (P13_1c74), `P10_1e58_retire`. The test adds
GDI import thunks and stub patches (dialog constructor P10_3b7a, P21_007a, a fake application
object) at runtime only. `le1emu.py` is not modified.
