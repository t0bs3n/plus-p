# SP2 personnel, part 1: personnel window, data views, recruiting, wage changes

Scope: the player program's personnel area (menu `Personal`, command 701) except the per-person actions
(qualification, inhouse training, dismissal, retirement, under-deployment, short-time work, deployment),
which are part 2. Covered here: the personnel window and its list, the personnel card ("Personal-Kartei")
as a data view and in wage-change mode, the stock table (`P_BESTAND_DIALOG`), the percentage wage change
(`P_LOHNPROZENT_DLG`), the severance recomputation done when the window opens, recruiting
(`P_BESCH_ANFORD`, `P_BESCH_ANFORDMA`, `P_B_AUTOFKT`, `P_BESCH_AUSWAHL`, `P_BESCH_WARNUNG`), and how the
personnel files move between the four decision alternatives and the leader's period computation.

Code: segment 10 (personnel window, card loop, % wage change, severance), 13 (stock table, % dialog),
14 (list line, card), 11 (request list, request profile, autopilot; also short-time work = part 2),
12 (applicant selection, hiring), 3 (alternative copies of the personnel files), 9 (P9_042a: personnel
cost replica of the model calculation, not ported here). Port: `port/sp2ref/personal1.py`.

Notation: `q` = qualification 0..10 shown as a0..a4 (wage earners, production) and b0..b5 (salaried).
"Real" = Turbo Pascal 6-byte real. All texts are Windows ANSI (e.g. `ü` = 0xFC).

---------------------------------------------------------------------------------------------------

## 1. Files and the alternative model

### 1.1 Files (all in `<data>\persdat\`, 95-byte records unless noted)

| File | Meaning in SP2 |
|---|---|
| `MU<u>_P<n>.DAT` | employees of company u in the current period n: the **live** file of the alternative being edited. All personnel edits are written here immediately. |
| `BEN_U<u>.DAT` | the **requests** (personnel demand) of the alternative being edited; written only by OK of the request list. |
| `BES_U<u>.DAT` | the **applicants offered** to the company by the last period computation; hire flags are written here immediately, hiring moves records to `MU`. |
| `TMP\MU<u>.T<k>`, `TMP\BESCH\BES_U<u>.T<k>`, `TMP\BESCH\BEN_U<u>.T<k>` (k = 1..4) | parked copies of the three live files for alternative k |
| `MA_P<n>.DAT` | one 840-byte record of labour-market / cost tables (read only) |
| `ABF<u>.DAT` | one 8-byte record = 4 ints: period in which the severance recomputation last ran, per alternative (reset to -1 by the leader) |
| `pbhelp<u>.tmp` | working copy of the request list while `P_BESCH_ANFORD` is open (erased on close) |
| `ben2<u>.tmp` | scratch file of the request delete |
| `ueber<u>.pdt` | scratch file of the hiring; **relative path, created in the program's current directory** (not the data directory) and erased again |

### 1.2 Alternatives (P3_35ca, P3_33fa)

The four decision alternatives share **one set of live personnel files**. `G_9fa6[u]` is the alternative
being edited. `P3_35ca(a)`:

1. copy live `MU<u>_P<n>.DAT` -> `TMP\MU<u>.T<a>`, then `TMP\MU<u>.T<G_9fa6[u]>` -> live `MU`;
2. the same for `BES_U<u>.DAT` <-> `TMP\BESCH\BES_U<u>.T*`;
3. the same for `BEN_U<u>.DAT` <-> `TMP\BESCH\BEN_U<u>.T*`.

Each copy (P3_33fa) rewrites the target record by record; if the source cannot be opened nothing happens
(the target keeps its contents). Callers:

* **Alternative wechseln** (902): the dialog sets `G_9fa6[u]` to the new alternative, OK calls
  `P3_35ca(old)`: the live files are parked as `.T<old>`, the `.T<new>` copies become live. If `.T<new>`
  does not exist (e.g. the test game, where the TMP directory is empty) the live files simply stay, i.e.
  the new alternative inherits the personnel state of the old one.
* **Alternative kopieren** (903, P1_3b71): company record copied cur -> target, then `P3_35ca(cur)`
  (parks and reloads the current = no-op on content) and `P3_35ca(target)` (live -> `.T<target>`,
  `.T<cur>` -> live). Net effect: target's personnel files := current's.
* **Modellrechnung** (907, P4_51eb): per alternative k: `G_9fa6 := k`, `P3_35ca(old)`, personnel cost
  replica P9_042a and the other estimates, then `G_9fa6 := old`, `P3_35ca(k)` restores the live files.
  Silently refused while the personnel window is open (`G_437e`).
* Both alternative commands are refused with "Zuerst müssen alle Fenster geschlossen werden !" while any
  child window (e.g. the personnel window) is open.
* Datei sichern / laden (904/905) do not touch the personnel files.

### 1.3 Life cycle with the leader (LE1)

| When | What (LE1 = `port/ref/personal_a.py`) |
|---|---|
| period computation, step 4 (P8_2e99) | every record of `BES_U<u>.DAT` with hire flag (0x33) = 0 is appended to the labour pool `A_P<n+1>`. After an SP2 hiring session `BES_U` only holds the rejected offers (flag 1), so they are **lost** for the pool; offers toggled to "ja" but never confirmed go back to the pool. |
| step 5 | recruiting cost `U[0x9dc] = Σ count · cost[channel][q]` over `BEN_U<u>.DAT` (consultant 4f1a / advertisement 4f5c / BfA 4f9e), added to `U[0x9fa]`; counts per channel into 0x8c2/0x8ce/0x8da. Cost is due for every requested person, whether or not an applicant is found. |
| step 6 (P8_14ce) | matching of `BEN_U` requests with the pool; the matched applicants are written to `BES_U<u>.DAT` with PNR 0, flag 0x33 = 1 ("nein"), wage := requested wage. |
| step 8 (P8_3383) | `MU<u>_P<n+1>` -> `TMP\MU<u>.T1..T4`, `BES_U<u>` -> `TMP\BESCH\BES_U<u>.T1..T4`, `BEN_U<u>.DAT` and `TMP\BESCH\BEN_U<u>.T1..T4` emptied (requests live one period). `ABF<u>.DAT` := (-1,-1,-1,-1). |
| next period computation | reads the **live** `MU<u>_P<n>`, `BEN_U<u>`, `BES_U<u>`. |

Observation: the leader appends the decision alternative `G_a842[u]` (default 1) of `u_<u>_temp.dat` to
the company history, but it never loads `TMP\MU<u>.T<k>`: the personnel decisions that count are those
of the alternative that was **active when SP2 was left**. A re-implementation should store personnel
state per alternative and take the chosen alternative's state.

---------------------------------------------------------------------------------------------------

## 2. Records and tables

### 2.1 Personnel record (95 bytes; SP2 buffer `G_4a07`, file var `G_4a66`)

Layout as in `port/ref/personal_a_NOTES.md`. Fields used here:

| Off | Type | SP2 meaning |
|---|---|---|
| 0x00 | int | personnel number PNR (0 = empty line in the list) |
| 0x02 | int | age |
| 0x04 | string[15] | name |
| 0x14 | byte | qualification q |
| 0x15 | Real | wage DM/h (q<=4) or salary DM/period (q>=5) |
| 0x1b | byte | position: 0..3 machine type 1..4, 4 Marketing, 5 R&D, 6 Sales, 7 Administration/Finance, 8 new (not deployed) |
| 0x1c | Real | performance level LG (%) |
| 0x22 | int | hours per period |
| 0x2c | Real | severance pay (recomputed by P10_125c, used by LE1 if > 0) |
| 0x33 | byte | KÜ: resignation/dismissal flag (in BES_U: hire flag, 0 = hire) |
| 0x34 | int | period of leaving (2500 = none) |
| 0x36 | byte | QU qualification measure; 0x37 ME under-deployment; 0x38 KR sick; 0x39 P retirement; 0x3a KA short-time work; 0x3d IT inhouse training |
| 0x50 | int | **entry period** (set to the hiring period by SP2; years of service = (period - entry)/4) |
| 0x52 | byte | channel (requests) |
| 0x59 | Real | target LG after inhouse training |

### 2.2 Request record (`BEN_U`, `pbhelp`; buffer `G_4ae6`)

| Off | Type | Meaning | Edited in |
|---|---|---|---|
| 0x00 | int | number of persons requested (0 = deleted) | profile edit 106 / autopilot |
| 0x02 | int | desired age | edit 105 |
| 0x04 | byte | name length - set to 0 when the list is saved | - |
| 0x14 | byte | qualification | combo 101 |
| 0x15 | Real | offered wage / salary | edit 104 |
| 0x1c | Real | required LG | edit 102 |
| 0x52 | byte | channel: 0 personnel consultant ("Persber"), 1 advertisement ("Anzwerbg"), 2 labour office ("BfA") | radios 110/109/108 |

All other bytes are whatever the buffer held before (the previous record read), and are written to the
file like that.

### 2.3 Applicant record (`BES_U`; buffer `G_4bc5`)

A pool record (layout 2.1) with PNR 0, wage = requested wage, flag 0x33 = hire flag (0 "ja", 1 "nein").

### 2.4 MA_P tables used (record buffer `G_4560` = LE1 `G_4dfc`; Real[0..10] by q)

| SP2 DS | MA_P off | Meaning |
|---|---|---|
| 4560 | 0x000 | qualification cost (card, part 2) |
| 45a2 | 0x042 | duration of a qualification (periods) |
| 45e4 | 0x084 | int[0..10] notice period |
| 45fa | 0x09a | inhouse training cost per LG point |
| 467e | 0x11e | recruiting cost per person, consultant |
| 46c0 | 0x160 | recruiting cost per person, advertisement |
| 4702 | 0x1a2 | recruiting cost per person, labour office |
| 485e | 0x2fe | **tariff wage (q<=4, DM/h) / minimum salary (q>=5, DM/period)** |
| 48a0 / 48a2 | 0x340 / 0x342 | int retirement age / early-retirement age |

Test game, period 2: tariff = 15.25, 18.20, 19, 23, 28 | 4800, 6600, 8400, 13500, 16800, 25500;
consultant 12000..25000 | 12000..30000; advertisement 4500..7000 | 4500..10000; BfA 1000..2000 | 1100..2000.

---------------------------------------------------------------------------------------------------

## 3. Personnel window (menu `Personal`, cmd 701)

Opened by P1_2e8a; only one instance (second call brings it to front). Constructor P10_2d57:

1. P10_1cd6 opens `MU<u>_P<n>.dat` as `G_4a66` (kept open while the window exists); record count ->
   `G_4cc7`.
2. **ABF guard / severance recomputation** (see 3.3).
3. Creates the list box (id 101, unsorted, extended multi-selection; heading text
   `"                  Qual. LG Alter Ma  Q FB  FP  Kue KA ME EL Lohn/G"`), the bitmap buttons and the
   bitmaps `pmg_kontr` (top bar, 7 clickable fields -> help topics 38, 39, 45, 43, 44, 48, 49 by column
   (x-20) div 71) and `pers_felder`.
4. SetupWindow (P10_2c79): reads `MA_P<n>.dat` into `G_4560` (P10_1de3); fills the list (P10_1e58): for
   every record, if age = retirement age (`MA_P 0x340`) the retirement flag 0x39 := 1 is written back
   to the file; the list line is P14_010f (3.2); the first entry is selected.

Closing (934 or system close, P10_173c) closes `G_4a66`. Help (8): topic 13.

### 3.1 Buttons and what they do

| id | Function | Handler |
|---|---|---|
| 107 "Personalkartei" / double click on the list | personnel card, view mode 6, for the marked persons | P10_1fc8(6) |
| 911 | card in mode 0: qualification (part 2) | P10_1fc8(0) |
| 912 | mode 1: inhouse training (part 2) | P10_1fc8(1) |
| 913 | mode 2: dismissal (part 2) | P10_1fc8(2) |
| 914 | mode 3: (early) retirement (part 2) | P10_1fc8(3) |
| 915 | mode 4: under-deployment (part 2) | P10_1fc8(4) |
| 922 | mode 5: **wage change of single persons** (4.3) | P10_1fc8(5) |
| 923 | **percentage wage change** of the marked persons (5) | P10_28a7 |
| 921 | stock table `P_BESTAND_DIALOG` (6) | P10_2b7b |
| 925 | request list `P_BESCH_ANFORD` (7) | P10_27a9 |
| 926 | applicant selection `P_BESCH_AUSWAHL` (8) | P10_27e6 |
| 920 | short-time work (part 2) | P10_2823 |
| 924 | deployment window "Personaleinsatz" (part 2) | P10_2bd7 |
| 934 / 8 | close / help | |

### 3.2 List line (P14_010f; port `list_line`, verified)

For PNR = 0: 73 blanks. Otherwise the concatenation of

* `StrL(PNR,3)`, `' '`, name padded with blanks to 15 characters (names of 15 characters stay as they are),
* the q code `a0..a4`, `b0..b5` (for q > 10 the padded name is repeated - bug),
* `'  '` + `StrR(LG,3,0)`, `' ('` + `StrL(age,2)` + `'J)'`,
* position: `' Ma1 '`..`' Ma4 '`, `' Mark'`, `' F&E '`, `' Vert'`, `' Verw'`, `' neu '`; if q = 10:
  `' GF  '` (managing director) regardless of position; an invalid position repeats the age text,
* status texts: `' krank'` if sick, otherwise `' Qualifizierung'` (QU) and `'Inhouse Train.'` (IT, no
  leading blank); then `' Frühpensionierung'` (KÜ and P), `' Kuendigung'` (KÜ, not P),
  `' ges. Pensionierung'` (P, not KÜ), `' Kurzarbeit'` (KA), `' Mindereinsatz'` (ME).

The wage is not part of the line although the heading has "Lohn/G".

### 3.3 Severance recomputation (P10_125c; ABF guard in P10_2d57; verified)

When the window opens, `ABF<u>.DAT` record 0 is read; if its entry for the current alternative a is not
the current period, the entry is set to the period, the 8-byte record is written **at record position
a-1** and P10_125c runs over the live employee file:

```
for every record:
  base := Int(1.5 * wage * hours)      (q <= 4)      { (1.5*wage)*hours, Real }
  base := Int(1.5 * salary)            (q >= 5)
  if base > severance then severance := base
  if period - entry >= 4 then
     severance := Int(((period - entry) / 4) * 1.1 * severance)
```

Consequences (all reproduced by the port):

* The factor `years * 1.1` is applied to the already stored severance, so the severance **compounds**
  every period (e.g. 8 periods of service: x2.2 per period).
* ABF bug: the file is always read at position 0 but written at position a-1. For alternative 1 the guard
  works (once per period); for alternatives 2..4 the guard never sees its own write, so the
  recomputation (and the compounding) runs **every time the personnel window is opened**; the file grows
  to 16/24/32 bytes (zero-filled gap). Verified in the emulator (alt 2: ABF = 2,-1,-1,-1,2,2,-1,-1).
* The severance is what LE1 charges when a person leaves (it computes its own value only if the stored
  one is <= 0), and what the card shows as "Abfindungskosten" (part 2).

Spec for a re-implementation: compute it once per period; decide whether the compounding is wanted
(probably intended: severance = max(1.5 monthly pay, ...) * years * 1.1).

---------------------------------------------------------------------------------------------------

## 4. Personnel card "Personal - Kartei" (P10_1fc8 loop, dialog P14_0ad7)

### 4.1 Loop over the marked persons (P10_1fc8)

* n := number of marked list entries (LB_GETSELCOUNT); **if n > 30 then n := 100** (bug: probably meant
  30); up to 100 indexes are fetched. Card i of n shows record `index[i]`.
* Template: view mode 6 -> `P_FREI_ALLES` (n > 1) / `P_FREI_ALLES_EINS` (n = 1); action modes
  0..5, 7 -> `P_FREISETZUNG` / `P_FREISETZUNG_EINS`. Buttons 930/931 (previous/next) exist only when
  n > 1 and i > 1 / i < n; with 31..99 marked persons "next" walks into uninitialised indexes.
* In view mode the buttons 811..815/822 switch the same person to modes 0..5 (card closes, reopens in
  that mode with an extra OK button id 1, then returns to view mode). A refusal check of the mode
  (part 2) opens the card in mode 7 with a message.
* After every card the record `G_4a07` is written back to its file position and the list line is
  replaced (always, also after Cancel/close - changes made in the card are kept).
* 934 ends the loop. Help topics by mode: 70..76, 7 -> 82.

### 4.2 Fields shown (SetupWindow P14_1934)

| Control | Content |
|---|---|
| 114 | `"<i>. von <n> markierten"` if n > 1, else blank |
| 101 | `"<PNR>  <name>"` |
| 102 | q code |
| 108 / 103 | `"Lohn   : "` + `StrR(wage,9,2)` + `" DM/Std."` (q<=4) or `"Gehalt : "` ... `" DM/Per."` |
| 104 | LG: `"<x> % ==> <y> %"`: x = Round(LG/0.75) if a dismissal is pending (KÜ and leaving period 0/2500) or a resignation is pending (leaving period set, no QU/IT), else Round(LG); y = LG*0.75 resp. LG/0.75 resp. LG (`StrR(...,3,0)`); with inhouse training x = 2t - target and y = target LG (part 2 detail) |
| 105 | `"<age> Jahre"` |
| 109 / 106 | `"Eingesetzt an : "` (q<=4) / `"Eingesetzt in : "` + position text: Maschine 1..4, Marketing, For.+ Entw., Vertrieb, Finanzen, n. einges.; q = 10: Gesch.führung |
| 111 | the status part (characters 38..) of the list line, blank if the line is shorter |
| 113 | `"(ist in Per. <p-1> weg)"` (QU) / `"(ist ab Per. <p> weg)"` (leaving period >= current and not 2500) / blank |
| 107, 110, 112 | mode-specific (part 2; mode 5 below) |

### 4.3 Mode 5: single wage change (button 922)

Limits stored in the card object (P14_0ad7):

| | min | max | unit of the scroll bar |
|---|---|---|---|
| q <= 4 | Round(tariff[q]) | 200 | 2 DM/h per step, range 0..(200-min) div 2, position = 100 - Round(wage/2) |
| q >= 5 | Round(tariff[q]/1000) | 900 | 1000 DM per step, range 0..900-min, position = 900 - Round(salary/1000) |

Controls: edit 141 (`StrR(wage,9,2)`, at most 8 characters), scroll bar 140 (upwards = higher wage),
static 112 `"Mindestlohn :" + StrR(tariff,9,2)`.

**Scroll bar (P14_28c4; port `P14_28c4_core`, not emulator-verified)**: on every scroll message the edit
is read first: if it holds a valid number different from the wage, the wage := that number (no upper
limit!) and the scroll position follows; otherwise wage := 200 - 2*pos (hourly) or (900 - pos)*1000.
Then: wage < tariff -> tariff; wage <= min+1 -> tariff (snap to the tariff for the lowest step; for
salaries min is in thousands, so this practically never applies). The edit shows the result.

**OK (id 1, only present when the card was reached from the view card; P14_0663; verified)**: edit 141
via Val; invalid or unchanged -> nothing. Else cap at 200 DM/h (q<=4) or **900 000 DM/period** (q>=5),
then raise to tariff[q]. (A MessageBeep is issued.)

Opened directly with button 922 there is no OK button: only scroll-bar changes (which also take over a
typed value, uncapped) are kept; a typed value that was never followed by a scroll action is lost.

Rule for a re-implementation: wage in [tariff[q], 200] DM/h for wage earners, [tariff[q], 900000] DM per
period for salaried staff (the percentage dialog uses 999999, see 5).

---------------------------------------------------------------------------------------------------

## 5. Percentage wage change "Lohnänderung" (button 923, `P_LOHNPROZENT_DLG`)

* Applies to the marked list entries (LB_GETSELITEMS, at most 350). Nothing happens if nothing is marked.
* Dialog P13_2fdb: edit 101 (3 characters typed, range validator -100..100 with filter digits/+/-,
  error text "Value is not in the range -100 to 100."), scroll bar 102 (range -100..100, position 0,
  value = -position), texts "Prozentuale Lohnänderung für die markierten Mitarbeiter." /
  "Die Löhne werden innerhalb der möglichen Bereiche verändert.". OK reads edit 101 (ValL); Cancel -> 0.
  Help topic 81.
* Then for every marked record (P10_28a7; port `P10_28a7_core`, verified):

```
wage := (pct/100 + 1) * wage                    (Real)
q <= 4:     if wage > 200 then wage := 200;     if wage < tariff[q] then wage := tariff[q]
q 5..10:    if wage > 999999 then wage := 999999; if wage < tariff[q] then wage := tariff[q]
```

  written back immediately. Also after Cancel (pct 0) the loop runs and **clamps** all marked wages to
  the ranges. The list is not refreshed (no wage in the line anyway).

---------------------------------------------------------------------------------------------------

## 6. Stock table "Personal - Bestand" (button 921, `P_BESTAND_DIALOG`)

P13_32e8 (port, verified) counts over the live employee file, P13_39ca shows the numbers (0 shown as a
blank). Columns a0..a4, b0..b5 (q = 0..10); rows:

| Row | Controls | Counted when |
|---|---|---|
| Bestand | 101..111 | person has qualification q (all records, including leaving ones) |
| Zugänge | 112..122 | position = 8 (new / not deployed) |
| Kündigung | 123..133 | flag 0x33 = 1 |
| krank | 134..144 | flag 0x38 = 1 |
| Lehrgang | 145..155 | flag 0x36 = 1 (qualification measure) |
| Pensioniert | 156..166 | flag 0x39 = 1 |

Also computed, not shown: total of b0..b5 (object +0x3c) and wage bands: wage earners <=20, 20..30,
30..40, >40 DM/h; salaried <=3000, 3000..7500, 7500..12000, >12000 DM (upper bounds inclusive).
Records with q > 10 are counted in the status rows of the previous record's q. Help topic 80.
`P_BESTAND_DIALOG_ALT` (6 columns a0..a4, "Ver.") is not used.

---------------------------------------------------------------------------------------------------

## 7. Recruiting: request list "Personalbeschaffung" (button 925, `P_BESCH_ANFORD`)

### 7.1 Open / close

* Constructor (P11_2db5 -> P11_296a): opens/creates `pbhelp<u>.tmp` and `BEN_U<u>.DAT`, copies all
  `BEN_U` records into `pbhelp` (P11_273f, P11_28a4). The list shows `pbhelp` in file order.
* **OK** (id 1, P11_2fa6; verified): `BEN_U<u>.DAT` is rewritten with all `pbhelp` records whose count
  <> 0 (name length byte 4 := 0); `pbhelp` erased. Negative counts are kept.
* **Cancel** (id 2): `pbhelp` erased, `BEN_U` unchanged.
* Help: topic 46.

### 7.2 List line (P11_2be7; verified)

`'  ' + qcode + '      ' + StrR(wage,9,2) + '           ' + channel + '        ' + StrL(count,4)` with
channel `'Persber '`, `'Anzwerbg'`, `'BfA     '`. Headings: Qual. / Std.Lohn / Gehalt /
Beschaffungsweg / Anzahl.

### 7.3 Buttons

| id | Label | Effect |
|---|---|---|
| 106 "Einfg" | insert | default record (P11_23ec: a0, age 20, wage 10.00, LG 100, BfA, count 1), request profile dialog (7.4), record appended (also if the profile was closed without OK), list sorted (P11_243a), the new entry selected (first record equal in q, wage, channel; P11_2589) |
| double click | edit | the record is read, edited in the profile dialog and written back **at the same position without re-sorting** |
| 105 "Entf" | delete | count of the selected record := 0, then all count-0 records are dropped (copy to `ben2<u>.tmp`, erase `pbhelp`, rename); selection kept (or last entry) |
| 104 "alle loeschen" | delete all | MessageBox "Wollen sie alle Anforderungen löschen ?" / "alle löschen" (Yes/No); Yes empties `pbhelp` |
| 103 "Autofunktion" | autopilot | 7.5 |
| 8 | help | |

Sort order (P11_22b3): ascending by q, then wage, then channel (exchange sort over the file, verified).
Requests are not merged; several lines with the same q are allowed.

### 7.4 Request profile "Anforderungsprofil" (`P_BESCH_ANFORDMA`, P11_352a)

| Control | Field | Shown as | Input limit | Check on OK |
|---|---|---|---|---|
| combo 101 "Qual.:" | q (0x14) | a0..b5 | list | - |
| edit 102 "LG :" | LG (0x1c) | `StrR(LG,3,0)` | 3 characters | none (ValR, value stored even on a syntax error) |
| static 103 | `"Lohn : "` / `"Gehalt : "` by q | | | |
| edit 104 | wage (0x15) | `StrR(wage,8,2)` | 9 characters | none |
| edit 105 "Alter:" | age (0x02) | `StrL(age,3)` | 2 characters | none (ValL) |
| edit 106 "Anzahl" | count (0x00) | `StrL(count,3)` | 2 characters | none; "-9".."99" possible |
| radios 108 "BfA" / 109 "Anzeigenwerbung" / 110 "Personalberatung" | channel 2 / 1 / 0 | | | none checked -> 0 |
| static 111 "Besch.kosten :" | cost (below) | | | |

There are **no range checks at all**; only the edit lengths limit the input. On OK (P11_3bef) all fields
are taken over. There is only an OK button; closing the dialog otherwise keeps the record as it was.

**Change of the qualification** (P11_3746 -> P11_3128; verified): when the combo selection differs from
the record's q, MA_P is re-read and **all fields are reset** to the defaults of the new q:

| q | age | wage | LG | channel |
|---|---|---|---|---|
| a0, b0 | 20 | tariff[q] | 100 | 2 BfA (a0, b0) |
| a1, b1, b2 | 30 | tariff[q] | 100 | 2 BfA (a1, b1), 1 advertisement (b2) |
| a2, b3 | 40 | tariff[q] | 100 | 2 BfA (a2), 1 advertisement (b3) |
| a3, b4 | 50 | tariff[q] | 100 | 1 advertisement |
| a4, b5 | 58 | tariff[q] | 100 | 0 consultant |

and count := 1. (MA_P file name uses the period truncated to 2 digits.)

**Cost display** (P11_3456 / P11_32f5; verified): `cost = costPerPerson[channel][q] * count` with
costPerPerson from MA_P (consultant 0x11e, advertisement 0x160, BfA 0x1a2); -1.0 per person if MA_P
cannot be read. Shown as `StrR(cost,12,2)` without leading blanks (no unit). Recomputed when the count
edit changes (P11_36e2, takes the value only if Val succeeds) and when a radio button is clicked
(channel taken over immediately). This is exactly the amount LE1 books as recruiting cost for the request
(1.3) - also when no applicant is found, and negative for negative counts (exploit).

### 7.5 Autopilot "Autofunktion" (button 103, `P_B_AUTOFKT`, P11_1c6a; verified)

1. Counts `G_37c4[1..11]` := 0; dialog with edits 101..105 (a0..a4) and 106..111 (b0..b5), all
   starting with 0, read with Val without checks on OK. **The dialog result is ignored**: after Cancel
   all counts are 0.
2. `pbhelp` is emptied (also after Cancel - Cancel deletes the whole working list).
3. For every qualification with count > 0, in the order a0..a4, b0..b5, one request is written:
   count, q, channel (a0,a1,a2,b0,b1 -> BfA; a3,a4,b2,b3 -> advertisement; b4,b5 -> consultant - note:
   differs from the profile defaults), LG := random 81..149, wage/age := P11_1740.

P11_1740: average wage (Real sum / count) and average age (integer sum div count) of the **current
staff with this q** (live `MU` file; the file is created empty if missing). If nobody has q:

| q | wage: Random(hi) until > lo | age: Random(hi) until > lo |
|---|---|---|
| a0 | 11..14 | 17..21 |
| a1 | 13..19 | 19..21 |
| a2 | 18..27 | 21..29 |
| a3 | 21..34 | 26..39 |
| a4 | 31..49 | 31..49 |
| b0 | 2001..3499 | 17..21 |
| b1 | 4001..5999 | 19..24 |
| b2 | 6001..8999 | 23..34 |
| b3 | 7501..9999 | 27..39 |
| b4 | 10001..14999 | 36..54 |
| b5 | 15001..24999 | 46..64 |

(integers; draw order: LG first, then wage, then age; System.RandSeed of SP2 at DS:31a2.) The other
bytes of each written record are the leftovers of the buffer.

---------------------------------------------------------------------------------------------------

## 8. Applicant selection "Personalbeschaffung - Auswahl" (button 926, `P_BESCH_AUSWAHL`)

* Constructor P12_0538: opens/creates `bes_u<u>.dat`; reads the live `MU` file: **blocked[q] := 1 for
  every a0..a4 that has an employee on short-time work** (flag 0x3a) (verified).
* List (P12_09e5; verified): `StrL(PNR,3) + '   ' + name + (14-len) blanks + ' ' + qcode + '     ' +
  StrR(LG,3,0) + ' ' + StrR(wage,8,2) + '       ' + StrL(age,2) + ('      ja ' | '     nein')`;
  empty file: "Keine Angebote vorhanden!". Headings PNR, Name, Qual, LG, Std.Lohn / Gehalt, Alter,
  einstellen ja/nein.
* Double click: toggles the hire flag of the entry and **writes it to BES_U at once**; for a blocked q
  the warning `P_BESCH_WARNUNG` instead ("Sie haben die Qualifikation(en) <' AO A1 ...'> für die nächste
  Periode zur Kurzarbeit vorgesehen. Deshalb können sie keinen Mitarbeiter dieser Qual. einstellen."
  - sic "AO").
* 103 "alle einstellen": flag := 0 for all entries not blocked (one warning if any blocked one exists).
  104 "keine(n) einstellen": flag := 1 for all. Both written immediately (verified).
* **OK** (P12_13a3): if there are offers, MessageBox "Mit dem Speichern der markierten Mitarbeiter
  stellen sie diese unwiderruflich ein. Diese Entscheidung kann nicht rückgängig gemacht werden.
  Speichern ?" / "Achtung !!!" (Yes/No). No: the dialog stays open. Yes: hiring (P12_1101; verified):
  1. `BES_U` := its records with PNR = 0 (via `ueber<u>.pdt`);
  2. max := highest PNR in the live `MU` file;
  3. every offer with flag 0 gets PNR := ++max, the others PNR := 0 (written back);
  4. the flag-0 offers are appended to `MU<u>_P<n>.DAT` with position := 8 ("neu") and entry period
     (0x50) := current period; age, name, q, LG, wage (= offered wage) as offered;
  5. `BES_U` := records with PNR = 0, i.e. the hired ones are removed, the rejected ones stay (flag 1).
* Cancel: closes; toggled flags stay in `BES_U` (see 1.3 for their fate). Help topic 47.
* Hiring is per alternative (BES_U is parked per alternative): the same applicant can be hired in
  several alternatives.

New employees appear in the list as `' neu '`; the period computation treats position 8 as not deployed.

---------------------------------------------------------------------------------------------------

## 9. Costs visible to the player

* Request cost in the profile (7.4): booked by LE1 step 5 as given.
* Severance (3.3): shown in the dismissal/retirement card ("Abfindungskosten", x1.1 for retirement);
  charged by LE1 when the person leaves.
* Qualification cost / inhouse-training cost in the card (part 2).
* Wage changes act through the wage field (LE1 P8_54de: wage cost = hours*wage (+ overtime) or salary;
  wages below the tariff are raised by LE1 anyway, step 4 of part B).
* The model calculation (P9_042a, not ported here) recomputes for an alternative: production wage cost
  (0x9f4 sum hours*wage, short-time work (hours - KA hours)*wage, plus overtime with premium 125/130/130/
  135/140 %), salaries (0xa00), average wage/LG per q, qualification cost of measures ending next period,
  severance (Round(1.5*wage*hours) / Round(1.5*salary) if not preset; retirement factor 3), and the
  recruiting cost from the alternative's `BEN_U` copy (as LE1 step 5) - the "Personalkosten" lines of
  GuV/Selbstkosten for the alternative.

---------------------------------------------------------------------------------------------------

## 10. Oddities (all faithful in the port)

1. Severance compounds (`years * 1.1 * stored severance`) every time P10_125c runs (3.3).
2. ABF guard written at record a-1 but read at 0: for alternatives 2..4 the severance recomputation runs
   at every opening of the personnel window (verified).
3. Card loop: more than 30 marked persons -> n := 100 (4.1).
4. Single wage change: OK caps salaries at 900000 although the percentage change allows 999999; a value
   typed into edit 141 and taken over by the scroll handler is not capped above (4.3).
5. Percentage dialog: Cancel still runs the clamping loop with 0 % (5).
6. Request profile: no range checks; negative counts survive into `BEN_U` and produce negative recruiting
   cost in LE1 (7.4).
7. Autopilot: Cancel empties the request list; its channel mapping differs from the profile defaults (7.5).
8. Insert appends even when the profile is not confirmed; edit does not re-sort (7.3).
9. List line: q > 10 or invalid positions repeat previous text fragments (3.2).
10. Hiring scratch file `ueber<u>.pdt` in the current directory, not the data directory (8).
11. Warning text lists " AO" (letter O) for a0 (8).
12. The leader uses the live personnel files, not those of its chosen decision alternative (1.3).
13. Stock table: q > 10 records are booked to the previous q (6).

---------------------------------------------------------------------------------------------------

## 11. Port (`port/sp2ref/personal1.py`) and verification

Test harness: `wp1/harness.py` (emulator snapshot -> bprt.Machine, compares DS outside the stack, heap,
all files of the game directory); tests `wp1/t_basic.py`, `t_req.py`, `t_sel.py`, `t_text.py`,
`t_abf.py` (scratchpad). Data are mutated copies of the test game (random wages, flags, entry periods,
severances, requests, applicants).

| Function | Original | How verified | Result |
|---|---|---|---|
| P10_1cd6, P10_1de3 | open MU, read MA_P | used as setup in all tests | - |
| P10_1e58_core | list filling + retirement flag | code reading (list box) | - |
| P10_125c | severance recomputation | call_near, 5 mutated data sets | identical |
| P10_2d57_abf | ABF guard (part of the window ctor) | fragment seg10:2da8..2ef0, alt 1/2/4, repeated | identical |
| P10_28a7_core | % wage change loop | fragment seg10:2954..2b73, pct -100/0/10/37/100, up to 100 records | identical |
| P14_010f / list_line | list line | far call on 300 records | identical |
| P13_32e8, bestand_table | stock table counts | far call, 5 data sets | identical |
| P14_0663_core, card_wage_limits | card OK in mode 5 | fragment seg14:067f..07e5 with GetDlgItemText hook, 22 inputs (q 0..10, invalid, negative, empty, above caps) | identical |
| P14_28c4_core | card scroll bar | code reading only (needs OWL scroll bar object) | not verified |
| P11_1670, P11_16e8, P11_1740, P11_1b8c, P11_1c6a_fill | autopilot | fragment seg11:1ce8..1e0c, 3 count sets incl. random branch | identical |
| P11_1c6a | autopilot incl. dialog semantics | composition of the above | - |
| P11_23ec, P11_3128 | defaults | call_near, all q | identical |
| P11_32f5, request_cost_text | cost per person / cost text | call_near / far call P11_3456 with SetDlgItemText hook | identical |
| P11_22b3, P11_237c, P11_243a, P11_2589 | sort / find | call_near, n = 0, 1, 5, 12 | identical |
| P11_206d_core | delete | fragment seg11:20a3..2220 | identical |
| P11_273f, P11_28a4, P11_2fa6 | open / load / commit | call_near | identical |
| P11_2647_core | insert (append, sort, find) | composition of verified parts | - |
| P11_3bef_core | profile OK | code reading | - |
| request_line | P11_2be7 | call_near, 19 records | identical |
| P12_0538_blocked | blocked qualifications | fragment seg12:05a4..0810 | identical |
| P12_0c6e_core, P12_035b_core, P12_040f_core | toggles | fragments seg12:0366..03f5, 041a..04e9 (040f without blocked q: the warning dialog cannot run in the emulator) | identical |
| P12_0f5a, P12_1101 | hiring | far call, 4 data sets incl. KA-blocked | identical |
| applicant_line | P12_09e5 | call_near, 21 records | identical |
| P3_33fa, P3_35ca | alternative switch of the personnel files | far call: with and without `.T` copies, same and different alternative | identical |

Not ported (UI only): dialog construction, list-box handling, message boxes, help.
