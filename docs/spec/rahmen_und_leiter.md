# PLUS-P: game frame (player program SP2) and the leader's setup functions (LE1)

Specification for a modern re-implementation. Reconstructed from the lifted code of SP2.EXE and LE1.EXE
(`re/sp2p`, `re/le1p`, checked against the assembly where the listing was unclear), the resources
(`re/sp2_res.json`, `re/le1_res.json`) and the decoded leader help (`decoded/HILFE_SP.txt`).
'Neues Spiel' is ported faithfully (`port/sp2ref/neuesspiel.py`) and verified byte-for-byte against
the original in the emulator (section D).

Conventions. `U+0xNNN` = offset in the company record (3263 = 0xcbf bytes, same layout in LE1 and SP2).
`env+0xNNN` = offset in the environment record (991 bytes; DS 0x9c91 in LE1, DS 0x93f5 in SP2).
`MA+0xNNN` = offset in the personnel parameter record `persdat\MA_P<n>.DAT` (840 bytes; DS 0x4dfc in LE1).
q = qualification 0..10 (a0..a4 production, b0..b5 administration/sales), p = product 1..3, k = raw
material 1..4, t = machine type 1..4, u = company 1..n, n = number of companies (2..20).
Real = Turbo Pascal 6-byte real. "DS 0x..." = global of the respective program.
All paths are relative to the program directory; `<D>` = data directory from haupt.dta (always `arbdat\`).

---------------------------------------------------------------------------------------------------

## A. Player program SP2.EXE

### A.1 Program start and login (P1_0a09 → P1_0917, dialog PASSWORT, class P13_3bbd/P13_3cd8)

Sequence:

1. Read `haupt\haupt.dta` (P16_3ca4; layout C.1). If it is missing or empty, defaults: leader
   'Planspielleiter', n = 20, path `arbdat\`, all chosen alternatives = 1, both flags = 1, period 1.
2. Login dialog **PASSWORT** ('Willkommen zu PLUS-P'):

   | id | control | content | validation |
   |---|---|---|---|
   | 101 | EDIT 'Unternehmen Nr.' | company number, max. 3 characters typed (buffer 10) | range validator 1..n (P19_3be4(1, n)); OWL refuses OK otherwise |
   | 102 | EDIT 'Passwort' | password, max. 11 characters (GetDlgItemText 12) | none at input |
   | 1 | OK | | |

   On OK (P13_3cd8):
   * read the status byte of company u from `<D>working.dat` (P18_3de1, C.2).
     * status 2 'gesperrt': message box "Die Spieleroberfläche wurde noch nicht freigegeben." → **program
       ends** (Halt).
     * status 1 'working' or 3 'pleite': message "  ist working" / "  ist pleite" → program ends.
     * status 0 'frei': continue.
   * `<D>pass.dta` must exist (else "Passwortdatei fehlt" → Halt).
   * password check (P16_3a5b): decode pass.dta (C.3); accepted if the input equals the password of
     company u **or the leader's password (slot 0)** (case sensitive, exact string compare).
     Wrong: beep + "Das eingegebene Passwort ist falsch." → Halt. There is no retry.
3. Read haupt.dta again (P16_3ca4).
4. If `<D>working.dat` exists: set status of u to 1 'working' (P18_3cfc: read 20 bytes, set byte u,
   Rewrite, write). Note: the check in step 2 and this write are not atomic; two simultaneous logins
   to the same company can both succeed.
5. Read the decision data `<D>u_<u>_temp.dat` (P18_3601): records 1..4 → the four alternatives
   (DS G_457b + k·3263, k = 1..4), record 5 → the unchanged state of the last period (G_8536).
   Missing file: message 'liesutemp hier raus' → Halt.
6. Autosave flag := byte U+0x000 of alternative 1 (DS 0x9cce := 0x523a).
7. Read `<D>env.tmp` (P18_34ee): record 1 → current environment (G_93f5), record 2 → previous (G_97d4).
8. The status panel (P1_3041) shows: 'Periode <period>', 'Unternehmen <u>', '(von <n>)',
   'Alternative <current>', 'Planspielleiter: <name>', 'Lic.Nr.', and 'Deadline' with the deadline
   from haupt.dta as weekday/date and hh:mm (A.4). A mail icon is highlighted when
   `<D>mail\news<u>.dat` exists (P1_0b55).

### A.2 Company status (`working.dat`)

One byte per company slot 1..20 (C.2): 0 frei, 1 working, 2 gesperrt, 3 pleite.

| who | when | change |
|---|---|---|
| LE1 Neues Spiel | creation | all 0, then 'alle sperren' (0 → 2) |
| LE1 'alle sperren' (Kontrolle 502, also at the start of every 'Neue Periode') | | refused if any company 1..n has 1; else every 0 becomes 2 |
| LE1 'freigeben' (503) | | every 2 becomes 0 |
| LE1 'rescue' (504) | company number 1..n | byte := 0 unconditionally |
| LE1 period computation | bankruptcy | byte := 3 |
| SP2 login | | 0 → 1 |
| SP2 logout (P1_0bfc) | | byte := 0 (P18_3ea0; unconditionally, also if the leader changed it) |
| SP2 abnormal end (P1_09d3) | only if haupt flag 0x177 ≠ 0 and the window got its end message | byte := 0 |

### A.3 Passwords (`pass.dta`)

Format and coding in C.3. Slot 0 is the leader, slot u company u. The leader's password opens every
company in SP2 (A.1) and is also the LE1 login password (dialog L_PASSWORT, checked against slot 0,
only if pass.dta exists).

### A.4 Deadline

The leader enters a date/time (B.6) which is stored in haupt.dta and **only displayed** in SP2's status
panel. No code in SP2 or LE1 compares the clock with the deadline (the DOS date/time calls are used
only for mail time stamps). The deadline becomes effective only through the leader's actions:
'alle sperren' / 'Neue Periode' set every 'frei' company to 'gesperrt'.

'Bang, you're dead' (P18_3871): whenever SP2 saves the decisions (explicit save, autosave, logout) it
first reads its status byte; if it is 2 'gesperrt', it shows
"Lieber Spieler, Bang, you re dead ! Sie haben die Deadline überschritten die zuletzt gespeicherte Datei
wurde zur Periodenfortschreibung herangezogen." and **ends the program without saving and without
updating haupt.dta**. This can only happen when the leader first used 'rescue' (working → frei) on a
company whose player is still logged in and then locked (a 'working' company cannot be locked).
Consequence for the period: the last saved u_<u>_temp.dat and the alternative recorded at the last
regular logout (or 1) are used.

Also in P18_3871: if the free disk space is below 17,000 bytes (0x4268), the message "Der freie
Speicherplatz auf dem Laufwerk ist nicht ausreichend groß. ..." appears and nothing is saved.

### A.5 Decision alternatives

**Data model.** The player edits four complete company records ('Alternativen' 1..4) in memory; record
5 (unchanged state after the last period) is kept for reference (Modellrechnung etc.). DS 0x9fa6[u]
is the alternative currently edited (initially 1, from haupt.dta). All decision dialogs read and write
the record of the current alternative. Per alternative there is in addition:

* a personnel working set (A.5.3),
* `<D>fin\ums<u>_<k>.idt`: one int16 (count of internal transfers 'Umsetzungen' made in the personnel
  dialog of alternative k; written by the personnel area, read by the culture formula of the period
  computation). Missing file → created with 0 on first read (P7_3e91).

**A.5.1 'Alternative wechseln'** (menu 902; P1_27a2, dialog BI_ALTWECHSELN, class P2_3a9f)
* Only possible when no decision window is open (else "Zuerst müssen alle Fenster geschlossen werden !").
* The three radio buttons 101..103 list the other alternatives in ascending order
  ('Alternative j', j ≠ current); choosing one performs the switch (handlers P2_3d14 / 3d71 / 3dce for
  the three buttons; button 2 cancels).
* Effect (P2_3d14/3d71/3dce → P2_3cc0): current := selected; then P3_35ca(old): save the personnel
  working set into slot T<old> and load slot T<new> (A.5.3); the main window is notified (message 333)
  and refreshes. Company records are not copied.

**A.5.2 'Alternative kopieren'** (menu 903; P1_27ff, dialog BI_ALTKOPIEREN, class P1_38f6)
* Same window precondition. Static 105 shows 'Alternative <current>', radio buttons 101..103 the
  three possible targets.
* Effect (P1_3b71) for target d ≠ current s:
  1. company record d := copy of record s (all 3263 bytes);
  2. `fin\ums<u>_<d>.idt` := value of `fin\ums<u>_<s>.idt`;
  3. P3_35ca(s) then P3_35ca(d): the working set (= personnel of s) is saved into T<s> and into T<d>,
     the working set stays that of s. Result: d becomes a full copy of s including personnel.
  4. The current alternative stays s.

**A.5.3 Personnel files per alternative** (P3_35ca(k), all names under `<D>persdat\`)

| working file (current alternative) | slot of alternative k |
|---|---|
| `MU<u>_P<period>.DAT` (staff, 95-byte records) | `TMP\MU<u>.T<k>` |
| `BES_U<u>.DAT` (hired applicants) | `TMP\BESCH\BES_U<u>.T<k>` |
| `BEN_U<u>.DAT` (recruitment requests) | `TMP\BESCH\BEN_U<u>.T<k>` |

P3_35ca(k) copies each working file to its slot T<k>, then copies the slot of the current alternative
back to the working file. The leader creates all slots at 'Neues Spiel' (B.1) and at every period end.
Note: the directories `persdat\TMP` and `persdat\TMP\BESCH` must exist (the installer creates them;
the programs never create directories).

**A.5.4 Which alternative counts.** At logout the current alternative is recorded in haupt.dta
(A.7); the period computation (LE1 P20_1357) appends record ALT_SEL[u] of u_<u>_temp.dat to
u_<u>.udt. The personnel used is the working file MU<u>_P<period>.DAT, i.e. the personnel of the
alternative that was current when the player last left the program. If a player never logs out
regularly in a period, ALT_SEL[u] keeps its reset value 1 (set at every new period) while the
personnel working file is that of whatever alternative was current at the last switch.

### A.6 Save, load, autosave

| menu | procedure | effect |
|---|---|---|
| 904 Datei sichern | P1_285c → P18_3871 | write `<D>u_<u>_temp.dat`: the 4 alternatives (from memory) and record 5; shows 'Datei sichern' for 0.5 s. Status check and disk check as in A.4 |
| 905 Datei laden | P1_28d1 → P18_3601 | re-read all 5 records from u_<u>_temp.dat (discards unsaved changes of all four alternatives; the personnel files are not touched because they are edited directly on disk); shows 'Datei laden' |
| 908 Autospeichern | dialog B_AUTOSP | check box 101 'Fenster beim Schließen speichern.' = autosave flag DS 0x9cce (pre-set from U+0x000 of alternative 1) |

With autosave on, closing a decision window saves (P1_0210, child notification 4 → P18_3871), and
logout saves without asking. With autosave off, logout asks "Sollen die Entscheidungsdaten gespeichert
werden ?" (Yes → save). The flag is persisted as byte U+0x000 of alternative 1 (written into the record
before the final save; LE1 initialises it to 1 = on and copies it into the next period's alternatives).

There are no other save files (no zwisch.mmm use in the frame: `zwisch.mmm` belongs to the
Modellrechnung, seg04).

### A.7 Logout (dialog L_ENDE, P1_0d09; shutdown P1_0c9f → P1_0bfc)

* Dialog 'PLUS-P verlassen': "Alternative <current> benutzen ?" (static 101 = current alternative).
  OK (1) closes the program; the other buttons return to the program (the player can switch the
  alternative first).
* On close (P1_0bfc): alternative 1 byte 0 := autosave flag; save (autosave on) or ask (off);
  status := 0 'frei' (if working.dat exists); then P16_3b13: re-read haupt.dta, set
  ALT_SEL[u] := current alternative and the per-company word (offset 0x125 table) := the value read
  at login, rewrite the whole 797-byte record. Two players logging out at the same moment can
  overwrite each other's entry (read-modify-write of one shared file).

### A.8 Mail (menu 950/951, dialog M_MAILDIALOG with buttons 101 'Senden' / 102 'Empfangen')

Mailboxes are text files `<D>mail\u<k>e.txt`, k = 0 leader, 1..n companies; they are created empty by
Neues Spiel and only appended to (never truncated by the programs). `<D>mail\news<k>.dat` (one int16
= 1) is the 'new mail' flag of k.

**Senden** (dialog SENDEN_DLG, P2_0a5a): check boxes 101..120 = companies 1..20 (only 1..n shown),
130 'Spielleiter', 131 'alle' (all companies 1..n). The message text is the edit window (multi-line).
For every selected recipient r ≠ sender (r = 1..n):

```
Nachricht von Unternehmen <u>      <d>.<m>.<yyyy>     <h>.<mm> Uhr
<blank line>
<message lines>
##############################
```
appended to `mail\u<r>e.txt`, then `mail\news<r>.dat` := 1. (The leader as sender writes
"Nachricht vom Spielleiter       <date>       <time> Uhr".) In addition every message of a company is
copied to the leader's box `mail\u0e.txt` with the extra lines "an ANDERES UNTERNEHMEN !!!" and
"an alle" or "insbes. an Spielleiter, 1, 3, ..."; the leader's flag is written as `<D>news0.dat`
(**not** in `mail\`; apparent bug, LE1 does the same). Minutes are written as two digits
(div 10, mod 10). If a mailbox cannot be opened (file locked by another program) the original shows a
message and retries.

**Empfangen** (P2_16be): shows the whole file `mail\u<u>e.txt` (header '*** EMPFANGSDATEI ***');
empty file: "**  Es sind keine Nachrichten vorhanden !". Afterwards `mail\news<u>.dat` is erased.

### A.9 Statistik, Softfacts, Vergleich (menus 915, 103, 104)

All three read the player's own copy of the market statistics, `<D>greennam.<u>` (one 0x2a84-byte
'greenname' record per computed period, record i = state after period i; written by LE1 P15_30cc /
P15_47a1 as copies of `greennam` for k = 0..n; the leader uses copy 1). Field offsets below are
offsets in that record (G = greenname record, u = viewing company). The values are plotted as line or
bar charts over the periods 1..period-1 (Statistik, Softfacts) or as a company comparison for the last
period (Vergleich). Display only, no inputs.

**Statistik** (chart window, menu 99, P3_0ace; series code in brackets). Values are `Round`ed:

| menu id | label | data (own company u, each period) |
|---|---|---|
| 101 | Kumulierter Jahresüberschuß | G+0x2916+6u and G+0x298e+6u (two series) |
| 103 | Gesamtumsatz | G+0x2a06+6u |
| 104 | Forschungs- u. Entw.ausgaben | G+0x2b8+18u+6p, p = 1..3 |
| 105 | Werbungsausgaben | G+0x858+18u+6p |
| 106 | Vertriebsausgaben | G+0xf60+18u+6p |
| 107 | Personalbestand | Σ of the six Reals G+0x16e8+36u .. +0x1706 |
| 108 | Personalkosten | G+0x19d6+6u |
| 109..114 | ROI, Liquidität 1. Grades, EK-Rentabilität, Umsatzrentabilität, GK-Rentabilität, Verschuldungsgrad | G+6u + 0x2826, 0x27ae, 0x2736, 0x26be, 0x2646, 0x289e·100 |
| 115 | Produktpreise | G-0x18+18u+6p (price) and G+0x2364+18u+6p (unit cost), 6 series |
| 116 | Absatzmengen (realisiert) | G+0x150+18u+6p |
| 117 | Selbstkosten | G+0x2364+18u+6p |

(The menu-to-code order 101..108 → codes 1,3,4,7,10,13,14 is certain; 109..117 → 24..29, 15, 18, 21
is inferred from the handler order and the data; confirm on screen.)

**Softfacts** (P2_19e1; five series 'Unternehmensimage', 'Unternehmenskultur', 'Fluktuation',
'Leistungsgrad', 'Krankenstand', last ≤ 30 periods, scrolled in steps of 5 when more than 11):

| series | source | initial axis min/max/step (auto-extended) |
|---|---|---|
| Unternehmensimage | greennam.<u>: Round(G+0x167a+6u) (image index U+0xa75) | -50 / 50 / 10 |
| Unternehmenskultur | `persdat\mustdat\p_gr.dat` record per period: Round(Real at 0x1da+6u · 100) | 60 / 140 / 10 |
| Fluktuation | p_gr.dat: int at 0xd98+2u (resignations), from the 2nd record | 0 / 20 / 2 |
| Leistungsgrad | p_gr.dat: Round(Real at 0xdbc+6u) | 70 / 120 / 10 |
| Krankenstand | p_gr.dat: int at 0xd70+2u (sick employees), from the 2nd record | 0 / 20 / 2 |

**Vergleich** (P17_0e73 / P17_01a5 / P17_0a4d): reads record period-1 of greennam.<u> and shows for all
companies 1..n: market share G+0x24cc+18c+6p, sales quantity G+0x150+18c+6p, turnover
Round(price·quantity/1000), price G-0x18+18c+6p, personnel (sum of G+0x16e8..+0x1700+36c, and
G+0x1706+36c separately), G+0x2916/0x298e/0x2a06 +6c divided by 1000, the six ratios
G+0x2646..0x289e +6c, R&D / sales / advertising budgets (0x2b8/0xf60/0x858 +18c+6p) and
for the raw material markets per k: supply (env 0x10c+32k)/1000, delivered quantity
G+0x1a18+56c+14k /1000, average price G+0x235e+6k, price deviation G+0x2166+24c+6k, share
G+0x1f86+24c+6k. Companies with G+0x16f7+c ≠ 0 (bankrupt) are marked. If the file cannot be opened:
"Der Dateizugriff ist momentan nicht möglich. Bitte versuchen sie es später noch einmal."

### A.10 Ergebnisbericht viewer (menu 906; P1_298b → P7_32f0)

Reads `arbdat\ber_<u>.txt` (path hard-coded, not taken from haupt.dta), at most 1200 lines; the
formatting characters 'Φ' and '¥' are removed; shown in 'Courier New' with line scrolling
('zurück'/'vor', PgUp/PgDn). Dialog B_ERG_SPRUNG ('Sprung im Ergebnisbericht') jumps to the sections
Umweltdaten, Personalliste (PERSONAL); Produktion, Maschinen, Rohstoffe (PRODUKTION); Produktdaten,
Kennzahlen (ABSATZ); Bilanz, GuV, Lagerbericht, Kassenbericht (FINANZEN).

### A.11 Price input switch

haupt.dta byte 0x178 (LE1 I/O-Optionen 605 'Absatzeingabe', check box 'Eingabe der Preise
ermöglichen'; default 1). In SP2 it selects between two template sets of the marketing dialogs
(e.g. A_WERBUNG_DLG vs A_WERBUNG_DLG_X, A_PREISPOL_DLG_NEU vs _NEU_X); with 0 the variants without
price input are used (details belong to the marketing area).

---------------------------------------------------------------------------------------------------

## B. Leader program LE1.EXE (functions outside the period computation)

Main menu (resource 100): Absatz (Produkt A/B/C, Mafokosten), Finanzen (Zahlungsverhalten,
Kreditkonditionen, Anlagebedingungen, Besteuerung), Personal (Qualifizierung, Inhouse Training,
Kurzarb./Kündigung, Beschaffung, Tarife, Fluktuation, Krankheit, Pensionierung, Konjunkturdaten,
Arbeitsmarkt, Unternehmen), Produktion (Maschinelle Anlagen, Rohstoffe, Betriebsstoffe, Handelsware),
Kontrolle (Status, alle sperren, freigeben, rescue), I/O-Optionen (Mailing senden/empfangen,
Ergebnisbericht, Bilanz (kurz), Softfacts, Absatzeingabe), Statistik (Gewinngrafik, Statistik,
Unt.Statistik, Marktforschung), Modell (Neue Periode, Neues Spiel, Deadline, Passwortverwaltung,
Namen Edit, Sonderzahlung, Speicherplatz), Hilfe.

**Program start** (P1_03b9): read haupt.dta (defaults as in A.1 if missing; note LE1's default
period is 1); if `<D>pass.dta` exists, leader login dialog L_PASSWORT (password field 102, checked
against slot 0 of pass.dta); if `<D>env.tmp` exists, read it (current + previous environment).
**Program end** (P1_0611): rewrite the two flags in haupt.dta (P18_2004); ask
"Environment - Daten speichern ?"; Yes → write `<D>env.tmp` (current + previous environment).
Environment edits made in a session are also used by a 'Neue Periode' run in the same session
(its first step writes env.tmp from memory).

### B.1 Neues Spiel (Modell 802; dialog L_M_NEUESSPIEL, OK handler P2_2e55) — ported

**Dialog**

| id | control | meaning | values / validation |
|---|---|---|---|
| 101 | EDIT 'Planspielleiter :' | leader name | up to 20 typed, stored as string[18] |
| 102 | EDIT 'Anzahl der Unternehmen' | n | numeric field, 3 digits, validator 2..20 (P2_26c9: P18_1a6f(102, width 3, 0 dec, min 2, max 20)) |
| 104 | COMBOBOX 'Größe des Unternehmens' | initial company | klein / mittel / groß (index 0..2) |
| 105 | COMBOBOX 'Arbeitsmarkt' | applicant pool | '110' / '220' / '350' (number of applicants) |
| 106 | COMBOBOX 'Konjunktur auf dem Arbeitsmarkt' | labour market parameters | schlecht / mittelmäßig / gut |

**Effect** (P2_2e55 after reading the dialog; port `neues_spiel(m, n, leader, size, labour_market, cycle)`):

1. n, leader name, data path `arbdat\`, haupt flag 0x178 := 1; write `haupt\haupt.dta` (period field
   still the old value), then period := 0.
2. `<D>working.dat` := 20 × 0.
3. `<D>ber_1..20.txt` deleted, `ber_1..n.txt` started with the header box
   'Ergebnisbericht Spielperiode  0 / Unternehmen u' (same as P2_048c).
4. period := 0, haupt.dta written again.
5. Delete files of an earlier game (P20_15a9; only files that exist and are not empty):
   `<D>u_1..20.udt`, `<D>u_1..20_temp.dat`, `ANA_VGL.000..020`, `ANA_UNT.000..020`,
   `analyse\ANA_VGL.XL`, `analyse\ANA_UNT.XL`, `ANA_VGL.ANA`, `ANA_UNT.ANA`,
   `analyse\BER_0..20_K.TXT`. Not deleted: personnel files of later periods (`MU<u>_P1..`, `A_P1..`,
   `MA_P1..`), `fin\fin1..`, `greennam.k` for k > n, `env.edt` history, `kontroll\*`, `B<u>.DAT`,
   `EX_<u>.TXT` (they are overwritten later or stay as stale files).
6. Environment defaults (P21_3551 = P21_0020 + P18_3056 + P21_22fb; appendix 1).
7. Scenario code env+0x000 := 107 'k' / 109 'm' / 103 'g' and the size procedure
   (klein P21_3532 = P21_1aa8 + P21_2f50 + P18_313f + P21_349d; mittel P21_3513 = P21_11a0 + P21_29f3
   + P18_3348 + P21_349d; groß P21_34f4 = P21_0469 + P21_2496 + P18_3551 + P21_349d) fill the company
   template (DS 0x5ad6 = one company record) — appendix 2 and 3:
   * machine park U+0x002 + 380·(t-1) + 19·(i-1), i = 1..20 per type t: Real purchase price,
     Real book value, byte useful life (periods), byte age, longint capacity, byte flag (values in
     the appendix; the balance procedures sum the book values of the first 3/3/3/2 (klein),
     6/6/6/4 (mittel), 10/11/10/8 (groß) slots of types 1..4);
   * products: prices U+0xa02+6p 60/90/130 (groß 60/90/120), planned quantities U+0xa16+4p
     (klein 40000/15000/4000, mittel 90000/35000/11000, groß 150000/50000/30000), advertising, sales and
     R&D budgets U+0xa32/0xa71/0xaad+6p, media / channel / R&D mix 34/33/33 %;
   * opening balance helpers (P21_2f50/29f3/2496): stocks cleared, stock values
     U+0xb37+6k := raw material stock U+0x5dc+26k · env price (env+0x0fc+32k),
     U+0xb4f+6p := quantity · env Betriebsstoff price, U+0xb61+6p := quantity · Handelsware price,
     cash U+0xbd9 := 10000 / 20000 / 30000 DM (klein / mittel / groß), and the sum U+0xbeb := cash
     + those stock values + Σ book values of the machines;
   * U+0x000 := 1 (autosave on), U+0x001 := 0, U+0xc9f..0xca4 := 0, U+0x6e6+4p := 0.
8. `<D>u_<u>.udt` := the template as the only record (P20_0fab), `<D>u_<u>_temp.dat` := that record
   5 times (P20_0d06).
9. Raw material markets (P21_20fb), per k = 1..4 at env+0x0ec+32k:
   supply = n · (20000, 16000, 14000, 10000)[k] · f, f = 1 / 2.5 / 4.5 (klein / mittel / groß);
   env+0x0f6+32k := 7 / 6 / 8 / 11 (minimum price, editable 5..100 DM),
   env+0x0fc+32k := 10.5 / 9 / 12 / 16.5 (price), env+0x102+32k := 0.2 / 0.2 / 0.2 / 0.4.
10. Personnel files (P11_04fb), all in `<D>persdat\`:
    * `MU0_P0.DAT` and `MU<u>_P1.DAT` := copy of `MUSTDAT\U_KLEIN|U_MITT|U_GROSS.DAT` (by scenario code;
      100 / 200 / 360 employees) with the Real at record offset 0x4a cleared;
    * every name (string[15] at record offset 4) of MU<u>_P1 gets ' X.' appended, X running through
      'SBGZOJWDXQNIRVFAHYUPMCKELT' from position u (company 1 starts with 'S'), cyclic;
    * `MU<u>_P0.DAT` := copy of MU<u>_P1 (same offset 0x4a clearing);
    * `A_P0.DAT` := `MUSTDAT\A_KLEIN|A_MITT|A_GROSS.DAT` (combo 105: 110 / 220 / 350 applicants) with
      initials from position 23 ('K', 'E', 'L', 'T', 'S', ...);
    * `TMP\MU<u>.T1..T4` := copies of MU<u>_P0; empty `TMP\BESCH\BEN_U<u>.T1..4`,
      `TMP\BESCH\BEN_S<u>.T1..4`, `BEN_U<u>.DAT`, `BES_U<u>.DAT`;
    * `MA_P0.DAT` := record 1 of `MUSTDAT\M_SCHL|M_MITT|M_GUT.DAT` (combo 106), written once per record
      of the template file (the templates have one record).
    The original stops at the first file that cannot be copied (IOResult checks); later copies into
    TMP are not checked.
11. Statistics file (P15_0024): one 'greenname' record (0x2a84 bytes) per company u: product prices,
    sales quantities, budgets and their parts (weights from env), image index, market shares 100/n %,
    1.0 in all index fields, start capital etc.; written to `<D>greenname` (DOS: `GREENNAM`), then
    copied to `greennam.0 .. greennam.n` (P15_47a1).
12. `<D>env.edt` := current environment (1 record); reloaded; `<D>env.tmp` := it twice (current and
    previous); read back.
13. `persdat\ABF<u>.DAT` := one record of four int16 −1.
14. Empty mail boxes `mail\u0e.txt .. u<n>e.txt`.
15. `<D>sonderz.dat` := 20 × Real 0; `<D>fin.dat` := 2n+1 identical records (739 bytes): everything 0
    except the Betriebsstoff/Handelsware prices (env+0x186+6p, env+0x1aa+6p) and the raw material
    prices (env+0x0fc+32k).
16. `arbdat\img.dat` (relative to the **current directory**, not to the data path) := n records of 401
    bytes: all 0 except byte 4 = 1 and the Real at 0x185 = 0.8.
17. In memory: per-company words (haupt 0x125) := 0, ALT_SEL := 1; `working.dat` := 20 × 0 again;
    `<D>fin\fin0.dat` := copy of fin.dat.
18. 'alle sperren' (P18_2d62): all companies 1..n 'gesperrt'. Message L_M_DELAYNACH/help 26 explains
    that the environment can now be edited before 'Neue Periode' computes period 0.

Next step for the leader (help text): Passwortverwaltung, optionally edit the environment,
'Neue Periode' (computes period 0 → 1; the period-0 path P10_adee is in the ref port), 'freigeben'.

**Preconditions / environment for a re-implementation**
* Required directories: `haupt`, `arbdat`, `arbdat\persdat\mustdat` (templates U_*, A_*, M_*, NAMEN,
  MUSTER, P_GR), `arbdat\persdat\TMP\BESCH`, `arbdat\mail`, `arbdat\fin`, `arbdat\kontroll`,
  `analyse`. The programs never create directories.
* DOS 8.3 names: `greenname` and `greennam` are the same file.
* Values not initialised by Neues Spiel (inherited from the memory of the running LE1, i.e. 0 after a
  fresh program start, otherwise values of the game loaded/computed before): about 2,100–2,300 bytes
  of the company record (all result fields, which is harmless), environment bytes env+0x1f0..0x31b and
  4 bytes in every raw material record (+0x06, +0x1c), the bytes after the product names. Notably the
  stock values and the balance sum in step 7 use the raw material **prices of the previous
  environment** (step 9 sets the new prices only afterwards): after a fresh start they are 0. A
  re-implementation should set the prices first (or define the fresh-start behaviour as the
  reference).

### B.2 Environment and parameter editors

Common behaviour of the numeric fields (class P18_1a6f, validator P18_17c8 / P19_377f): each field
has a width, a number of decimals, min and max. On OK every field is checked (P18_1bb0); out of range
→ "Die Zahl soll zwischen <min> und <max> sein." (or "Die Realzahl ist nicht im Bereich von .. bis
.."), integer fields with a fraction → "Die Zahl soll ganzzahlig sein"; the dialog stays open. The
range text in the table is also printed next to the fields. Environment editors change the
in-memory environment (saved to env.tmp as described above); the personnel editors read record 1 of
`<D>persdat\MA_P<period>.DAT` when opened (P5_3d1e) and write it back on OK (P5_3e2d).

**Absatz**

| dialog (menu) | field | target | values |
|---|---|---|---|
| L_A_PRODUKT / _B / _C (101/102/103), P18_00f3 | 101 Konjunktur | env+0x31a+2p int | boomt 150, heftig 130, gut 110, mittel 100, kraftlos 90, schlaff 80, schwach 70 |
| | 109 ext. Effekte | env+0x320+2p | dauernd 50, viel 45, häufig 40, mittel 30, selten 20, wenig 10, keine 0 |
| | 102 Preispolitik Gewichtung | env+0x326+2p | 80 … 10 % in steps of 10 |
| | 103 Höchstpreis (DM) | env+0x32c+2p | 1200, 600, 350, 250, 200, 150, 100 |
| | 104 Werbung Gewichtung | env+0x332+2p | 80 … 10 % |
| | 105 Wirkungsdauer | env+0x344+2p | 7 … 1 periods |
| | 106 max. Ausgaben | env+0x336+4p (longint) | 600, 500, 400, 300, 250, 150, 100 (thousand DM) |
| | 107 Vertrieb Gewichtung | env+0x34a+2p | 80 … 10 % |
| | 108 Forschung Gewichtung | env+0x350+2p | 80 … 10 % |
| L_A_MAFOKO (104), P17_39af | 101 Kosten Marktforschungsbericht (TDM) | env+0x358 Real = 1000·input | integer 0..1000 TDM (default 100) |

Defaults (P18_3056) A/B/C: Konjunktur 100/110/130, ext. Effekte 30/20/10, Preis-Gewichtung 60/60/60,
Höchstpreis 200/250/350, Werbung 60/50/40, max. Ausgaben 300/300/300, Wirkungsdauer 2/2/2,
Vertrieb 60/40/30, Forschung 40/60/70; Mafo cost 100000, env+0x35e = 50000.

**Finanzen** (all fields Real, 2 decimals; stored value = input/100 unless noted)

| dialog (menu) | field | target | range |
|---|---|---|---|
| L_F_ZAHLVER Zahlungsverhalten (201), P17_356b | 101..105 | env+0x3bb, 0x3c1, 0x3c7, 0x3cd, 0x3d3 | 20–100, 0–90, 0–5, 0–10, 0–10 % (defaults 90, 20, 4, 0.5, 3) |
| L_F_KREDIT Kreditkonditionen (202), P17_3030 | 101..103 | env+0x376, 0x37c, 0x382 | 5–25 % each |
| | 104, 105 | env+0x36a, 0x370 (stored as entered, in %) | 1–10 % (defaults 3, 5) |
| L_F_ANLAGEN Anlagebedingungen (203), P17_2b21 | 101..103 | env+0x38b, 0x391, 0x397 | 0.5–20 % |
| | 104 | env+0x39d | −20 … 20 % |
| L_F_STEUER Besteuerung (204), P12_3d17 | 101 | env+0x364 | 1–99 % (default 56) |

**Produktion**

| dialog (menu) | field | target | range |
|---|---|---|---|
| L_PR_MASCH (401), P12_3444, t = 1..4 | 0x64+t price | env+0x0b5+18t Real = 10^6·input | 0.500–5 Mio DM, 3 dec. (defaults 0.9/0.5/0.6/0.5 Mio) |
| | 0x68+t | env+0x0bb+18t longint | 10000–200000 DM (scrapping cost; defaults 50000/40000/50000/30000) |
| | 0x6c+t capacity | env+0x0bf+18t longint | 3000–9000 KE (defaults 6500/4100/5000/4400) |
| | 0x70+t useful life | env+0x0c3+18t byte | 5–20 periods (defaults 6/5/6/5) |
| L_PR_ROHST (402), P9_346e, k = 1..4 | 0x64+k minimum price | env+0x0f6+32k Real | 5–100 DM, 2 dec. |
| | 0x68+k supply | env+0x0ec+32k Real = 10^6·input | 0.010–10 Mio, 3 dec. |
| L_PR_BETRIEB (403), P6_3716 | 101..103 | env+0x186+6p Real (previous period shown from the old environment) | 1–100 DM, 2 dec. (defaults 12, 15, 18.9) |
| L_PR_HANDEL (404), P6_3716 | 101..103 | env+0x1aa+6p Real | 1–10000 DM, 2 dec. (defaults 60, 90, 130) |

(The machine type records start at env+0x0b5+18t; besides the edited fields they hold three bytes of
minutes per product, which are not editable.)

**Personal** (`MA_P<period>.DAT`; q = 0..10 unless noted)

| dialog (menu) | field | target | range / note |
|---|---|---|---|
| L_P_QUALI Qualifizierung (301), P17_23d5 | 0x64+j costs per transition j | MA+0x000+6·idx[j] Real | 0–50000 DM |
| | 0x6e+j duration | MA+0x042+6·idx[j] | 0–3 periods |
| | 0x78+j success rate | MA+0x0dc+6·idx[j] | 0–100 % |
| L_P_FB Inhouse Training (302), P16_3c89 | 0x65+q | MA+0x09a+6q | 10–1000 DM per 1 % Leistungsgrad |
| L_P_KUE Kurzarbeit/Kündigung (303), P17_1edc | 0x65+q Kündigungsfrist | MA+0x084+2q int | 1–3 periods |
| | 0x79+q max. Kürzungsrate | MA+0x1f6+6q Real | 0–50 % |
| L_P_BESCH Beschaffung (304), P17_1920 | 0x65+q Personalberatung | MA+0x11e+6q | 1001–50000 DM |
| | 0x70+q Anzeige | MA+0x160+6q | 1–20000 DM |
| | 0x7b+q Arbeitsamt | MA+0x1a2+6q | 1–2000 DM |
| L_P_TARI Tarife (305), P17_1183 | 0x65+q Tariflohn (a0..a4, 2 dec.) / Tarifgehalt (b0..b5, integer) | MA+0x2fe+6q | **±10 % of the current value** |
| | 0x79+q Tarifstunden | MA+0x2bc+6q | **±40 % of the current value**, integer |
| L_P_FLUK Fluktuation (306), P11_3abe | 0x65+q | MA+0x238+6q | 0–50 % (help: about 5 %, not above 15 %) |
| L_P_KRANK Krankheit (307), P11_3abe | 0x65+q | MA+0x27a+6q | 0–50 % |
| L_P_PENS Pensionierung (308), P9_3a6f | Pensionierungsalter, Frühpensionierungsalter | MA+0x340, 0x342 int | 51–99 years (help: retirement age at least 60) |
| L_P_KONJ Konjunkturdaten (309), P9_3a6f | production, administration | MA+0x344, 0x346 int | 0–50 % growth of the labour supply per period (help: keep at 0) |

The Tarife ranges are relative to the value stored before the dialog was opened, so large changes need
several steps. Menu 310 'Arbeitsmarkt' and 311 'Unternehmen' (dialogs P_ARBMARKT, P_ARBMA_EDIT,
P_U_PERSONAL, L_P_WELCHESU) are list editors of `A_P<period>.DAT` and `MU<u>_P<period>.DAT`
(help 190–194: name up to 15 letters, qualification a0..a4/b0..b5, wage (hourly for a, monthly
salary for b), Leistungsgrad (100 % standard), age 15 < x < 65, hours (standard 480 per period),
department, overtime, overtime rate; INS adds a person with an automatic name, DEL deletes; F9
statistics; 'Unternehmen' can be changed only up to period 1). Not decoded in detail here.

### B.3 Passwortverwaltung (Modell 804; dialog L_M_PASSWOERTER, class P18_120a)

* On opening: if `<D>pass.dta` exists it is decoded (P18_0e61) into 21 strings, else all empty.
* Edits 100..120: slot 0 (leader) and companies 1..n (only n+1 fields shown, labels 'Unt. u');
  up to 11 characters (GetDlgItemText 12), stored as string[20].
* OK (P18_1604): all 21 fields are read, then P18_0fe7 writes slots 0..n to pass.dta (C.3).
  Ported and verified: `P18_0fe7`, `P18_0e61`, `pass_encode`, `pass_decode` in neuesspiel.py.

### B.4 Sonderzahlung (Modell 806; dialog L_M_SONDERZ, class P1_1fa2)

| id | field | range |
|---|---|---|
| 101 'für Unternehmen' | company | integer 1..n |
| 102 'Sonderzahlung : … DM' | amount | 0 … 10,000,000 DM, integer (Real) |

Before the dialog, `<D>sonderz.dat` is created with 20 zero records if missing. OK: record u
(6-byte Real) := amount (overwrites an earlier amount for the same company in the same period;
negative payments are not possible). The next period computation adds it to the company's cash
(P5_3840) and then resets the file to zeros (P5_3717).

### B.5 Namen Edit (Modell 805; dialog L_M_NAMEN, class P1_2398)

Edits 111..130 (shown for 1..n): company names, up to 20 characters, stored in haupt.dta at
0x179 + 21·(u-1) (string[20]); read and written with P18_2250 / P18_228d (whole haupt.dta record).

### B.6 Deadline (Modell 803; dialog L_M_DEADLINE, class P1_2856)

| id | field | range |
|---|---|---|
| 101 | day | 1–31 |
| 102 | month | 1–12 |
| 103 | year | 1967–2005 |
| 104 | hour | 0–23 |
| 105 | minute | 0–59 |

OK: stored in haupt.dta 0x115.. as int16 year, month, day, weekday, hour, minute (+2 unused words);
the weekday (0 = Sonntag .. 6 = Samstag) is computed by counting days from 1 Jan 1967 (P18_3cd8,
leap year rule 'divisible by 4 and not 2000', which is wrong for 2000). The day is not checked
against the month length. Display format: '<Wochentag>, <dd>. <Monat> <yyyy>' and 'hh:mm'. No
enforcement (A.4).

### B.7 Kontrolle (menu 501–504)

| item | dialog | effect |
|---|---|---|
| Status | L_K_STATUS | for each company 'u  frei/working/gesperrt/pleite' |
| alle sperren | P18_2d62 → L_K_SPERROK / L_K_SPERRGEHTNICHT | see A.2; refused with "Sperren ist momentan nicht möglich, denn es wird noch gearbeitet." |
| freigeben | P18_2f07 → L_K_FREIOK "Jetzt sind alle entsperrt." | 2 → 0 for 1..n |
| rescue | L_K_RESCUE (101: company 1..n) → L_K_RESCUOK | status of u := 0 'frei' |

### B.8 I/O-Optionen, Statistik, Speicherplatz

* Mailing senden / empfangen (601/608): as A.8 with sender 0 'Spielleiter'.
* Ergebnisbericht (602, L_IO_ERG), Bilanz kurz (603, L_IO_BILGUVSK), Softfacts (604, L_IO_SOFT): ask
  for a company number (1..n), then the same viewers as SP2 for that company.
* Absatzeingabe (605, L_IO_ABSEIN): check box 'Eingabe der Preise ermöglichen' → haupt.dta 0x178.
* Statistik: Gewinngrafik (701), Statistik (702), Unt.Statistik (703, L_ST_UNTSTAT), Marktforschung
  (704): charts and the market research report over all companies (not decoded in detail).
* Speicherplatz (807): free disk space.

### B.9 Neue Periode (Modell 801) — preconditions only

P2_0c7f: 'alle sperren'; if refused (a company is 'working') the run is not started (message in the
dialog). Then a free-space check: below 2,000,000 bytes → "Platz auf Laufwerk unter 2 MB gesunken,
schaffen sie mehr Platz" and no run. The computation itself is specified in MODELL.md.

---------------------------------------------------------------------------------------------------

## C. File formats

### C.1 `haupt\haupt.dta` (one record, 797 bytes)

| offset | type | content |
|---|---|---|
| 0x000 | string[18] | leader name |
| 0x013 | int16 | number of companies n |
| 0x015 | string[255] | data path ('arbdat\') |
| 0x115 | 8 × int16 | deadline: year, month, day, weekday, hour, minute, 2 unused |
| 0x125 | 20 × int16 | per-company word (company u at 0x125+2(u-1)); reset to 0 at every new period, written back unchanged by SP2; purpose unknown |
| 0x14d | 20 × int16 | chosen alternative ALT_SEL[u] (reset to 1 at every new period, set by SP2 at logout) |
| 0x175 | int16 | current period |
| 0x177 | byte | flag 'reset status on abnormal end' (default 1; no LE1 dialog) |
| 0x178 | byte | price input allowed (A.11) |
| 0x179 | 20 × string[20] | company names |

### C.2 `<D>working.dat`

20 bytes, byte u-1 = status of company u: 0 frei, 1 working, 2 gesperrt, 3 pleite.

### C.3 `<D>pass.dta`

File of int16. A byte counter c runs over the whole file, starting at 1, incremented after every word
and skipping the value 67 (… 66, 68, …; it wraps at 256 as a byte). Passwords are written in slot
order 0 (leader), 1..n; for each character ch:
`w = ((ch · (c − 67)) − 37) · 2 − 13`, after each password one terminator word `w = 26c − 1829`
(= the same formula for ch = 13). Decoding: `ch = (((w + 13) div 2) + 37) div (c − 67)` (div truncates
toward zero); ch = 13 ends a password. Example: the test game's file decodes to 'ichsp' (leader),
'unteins', 'untzwei'. An all-empty file for n companies is n+1 terminator words.

### C.4 Other files written by the frame

| file | content |
|---|---|
| `<D>u_<u>_temp.dat` | 5 company records: alternatives 1..4, record 5 = unchanged state |
| `<D>u_<u>.udt` | one company record per period (record 1 = period 0 template) |
| `<D>sonderz.dat` | 20 × Real (6 bytes): special payment per company for the next period |
| `<D>mail\u<k>e.txt`, `mail\news<k>.dat`, `<D>news0.dat` | A.8 |
| `<D>fin\ums<u>_<k>.idt` | int16 per company and alternative (A.5) |
| `persdat\ABF<u>.DAT` | 8 bytes, initially 4 × −1 |
| `arbdat\img.dat` | 401 bytes per company (image history), relative to the current directory |
| `<D>env.edt` | environment history, one record per period (record 1 = Neues Spiel) |
| `<D>env.tmp` | current and previous environment |

---------------------------------------------------------------------------------------------------

## D. Port and verification

`port/sp2ref/neuesspiel.py`: faithful port (same conventions as `ref/`) of P2_2e55's body
(`neues_spiel`) and of all callees not yet ported: P21_0020, P21_0469, P21_11a0, P21_1aa8, P21_22fb,
P21_2496, P21_29f3, P21_2f50, P21_349d, P21_34f4, P21_3513, P21_3532, P21_3551, P21_20fb, P18_3056,
P18_313f, P18_3348, P18_3551, P11_000a, P11_01b1, P11_04fb, P20_15a9, P20_0fab, P20_0d06, P20_069f,
P20_0762, P15_0024, P2_3643, P9_19dc, P5_2e78, P5_37ba, P2_3169, P2_3396, P18_2b86, P18_2d62,
P18_2f07, plus the pass.dta procedures P18_0fe7 / P18_0e61 and the helpers `pass_encode` /
`pass_decode`. Used from `ref/`: P18_1f27, P2_048c (identical to the near copy P2_2bb8), P15_47a1,
P20_093f, P5_3717, P2_3d9d. The constant tables of the nine pure-store procedures were generated
from the lifted listing (`w_rl/gen_const.py`).

`port/sp2ref/test_neuesspiel.py`: creates an empty game directory (programs, config, directory tree,
mustdat templates), runs LE1's start-up (P15_48d2, P18_2164) and then the original sequence in the
emulator and the port on identical snapshots, and compares DS (up to 0xaa6e), heap blocks and every
file. Both sides use DOS 8.3 file names (subclassed Emu / Machine).

Results (`python3 -I sp2ref/test_neuesspiel.py --all`): identical for n=2 klein/110/schlecht,
n=2 mittel/220/mittel, n=2 groß/350/gut, n=1 groß/110/mittel (below the dialog's minimum, port and original still agree), n=5 mittel/350/schlecht,
n=20 groß/220/gut, n=3 mittel/110/gut starting from the archived game (so the deletion of an old game
is covered), and the pass.dta writer/reader.

Period 0 from the fresh state (`difftest.py --full --state <fresh dir>`, with `greennam` copied to
`greenname` because difftest's emulator and Machine have no 8.3 aliasing): identical except two files,
both caused by uninitialised memory in the original's period-0 path (known in the ref port):
`kontroll\abskontr.pas` prints 'FuEPersonal (VorPer) : 19384' (uninitialised local, port prints 0) and
`persdat\mustdat\p_gr.dat` contains stack residue (e.g. 'arbdat\ber_20.txt') in the unfilled part of
its record. Checked for klein/n=2, mittel/n=2, groß/n=3.

---------------------------------------------------------------------------------------------------

## E. Observations, quirks, open questions

1. Opening balance uses old raw material prices (B.1 step 7 vs 9). After a fresh LE1 start these
   prices are 0, so the raw material stock values and their share of U+0xbeb are 0; after another
   game they carry that game's prices (verified: 17 bytes of every company record differ between the
   two starting states).
2. Environment bytes env+0x1f0..0x31b and parts of the raw material records are not set by Neues
   Spiel (previous game's values or 0).
3. `greenname` (P15_0024, P15_30cc) and `greennam` (P15_47a1, SP2) are the same file under DOS. The
   plain emulator (`le1emu.py`) and `bprt` treat them as different files; in the archived test game
   both exist and the `greennam.k` copies made by the emulator come from the stale `GREENNAM`. The new
   tests subclass both with 8.3 semantics; the period difftest still uses the plain versions.
4. `persdat\TMP` and `TMP\BESCH` must exist; they are missing from `PP2_New` in the archive (the
   installer INST_PP.EXE contains them). The emulator silently creates one missing directory level,
   DOS does not (then the slot files and, because of the sticky I/O error, later files of P11_04fb
   would not be written).
5. `persdat\mustdat\p_gr.dat` is not a template: period 0 rewrites it (two records) and every period
   appends a record; SP2's Softfacts read it.
6. Leader news flag written to `<D>news0.dat` instead of `<D>mail\news0.dat`.
7. Login status check and status write are not atomic; haupt.dta is updated by read-modify-write from
   several programs (A.1, A.7).
8. The deadline is informational only; 'Bang, you're dead' needs a prior 'rescue'.
9. Statistik menu codes 109..117: mapping inferred (A.9).
10. Not decoded in detail: LE1 personnel list editors (Arbeitsmarkt / Unternehmen), LE1 statistics
    windows, the purpose of the haupt.dta per-company word table at 0x125.

---------------------------------------------------------------------------------------------------

## Appendix: initial values written by Neues Spiel

Generated from the port's tables (`w_rl/gen_md.py`). Three consecutive words that form a plausible
Real are shown as one Real; other words as int16 (two int16 at a and a+2 form a longint:
value = lo + 65536·hi, lo taken unsigned).

### Appendix 1: environment defaults (P21_0020, P21_22fb, P18_3056; all sizes)



**P21_0020** (env)

| offset | type | value |
|---|---|---|
| env+0x001 | string | Produkt A |
| env+0x00c | Real | 0.3 |
| env+0x012 | Real | 0.2 |
| env+0x018 | Real | 0.1 |
| env+0x01e | Real | 0 |
| env+0x024 | Real | 0.3 |
| env+0x02a | Real | 0.2 |
| env+0x030 | Real | 0.1 |
| env+0x036 | Real | 0 |
| env+0x03c | Real | 0.06 |
| env+0x042 | string | Produkt B |
| env+0x04d | Real | 0.3 |
| env+0x053 | Real | 0 |
| env+0x059 | Real | 0.3 |
| env+0x05f | Real | 0.2 |
| env+0x065 | Real | 0.1 |
| env+0x06b | Real | 0 |
| env+0x071 | Real | 0.3 |
| env+0x077 | Real | 0.3 |
| env+0x07d | Real | 0.08 |
| env+0x083 | string | Produkt C |
| env+0x08e | Real | 0 |
| env+0x094 | Real | 0.2 |
| env+0x09a | Real | 0.3 |
| env+0x0a0 | Real | 0.4 |
| env+0x0a6 | Real | 0 |
| env+0x0ac | Real | 0.5 |
| env+0x0b2 | Real | 0.2 |
| env+0x0b8 | Real | 0.4 |
| env+0x0be | Real | 0.2 |
| env+0x0c4 | byte | 30 |
| env+0x0c5 | byte | 20 |
| env+0x0c6 | byte | 10 |
| env+0x0c7 | Real | 900000 |
| env+0x0cd | int | -15536 |
| env+0x0cf | int | 0 |
| env+0x0d1 | int | 6500 |
| env+0x0d3 | int | 0 |
| env+0x0d5 | byte | 6 |
| env+0x0d6 | byte | 10 |
| env+0x0d7 | byte | 40 |
| env+0x0d8 | byte | 70 |
| env+0x0d9 | Real | 500000 |
| env+0x0df | int | -25536 |
| env+0x0e1 | int | 0 |
| env+0x0e3 | int | 4100 |
| env+0x0e5 | int | 0 |
| env+0x0e7 | byte | 5 |
| env+0x0e8 | byte | 40 |
| env+0x0e9 | byte | 40 |
| env+0x0ea | byte | 20 |
| env+0x0eb | Real | 600000 |
| env+0x0f1 | int | -15536 |
| env+0x0f3 | int | 0 |
| env+0x0f5 | int | 5000 |
| env+0x0f7 | int | 0 |
| env+0x0f9 | byte | 6 |
| env+0x0fa | byte | 90 |
| env+0x0fb | byte | 20 |
| env+0x0fc | byte | 50 |
| env+0x0fd | Real | 500000 |
| env+0x103 | int | 30000 |
| env+0x105 | int | 0 |
| env+0x107 | int | 4400 |
| env+0x109 | int | 0 |
| env+0x10b | byte | 5 |
| env+0x18c | Real | 12 |
| env+0x192 | Real | 15 |
| env+0x198 | Real | 18.9 |
| env+0x19e | Real | 0.2 |
| env+0x1a4 | Real | 0.2 |
| env+0x1aa | Real | 0.2 |
| env+0x1b0 | Real | 60 |
| env+0x1b6 | Real | 90 |
| env+0x1bc | Real | 130 |
| env+0x1c2 | Real | 7.5 |
| env+0x1c8 | int | 12 |
| env+0x1ca | int | 11 |
| env+0x1cc | int | 6 |
| env+0x1ce | int | 3 |
| env+0x1d0 | int | 1 |
| env+0x1d2 | int | 10 |
| env+0x1d4 | int | 10 |
| env+0x1d6 | int | 11 |
| env+0x1d8 | int | 10 |
| env+0x1da | int | 4 |
| env+0x1dc | int | 7 |
| env+0x1de | int | 7 |
| env+0x1e0 | int | 12 |
| env+0x1e2 | int | 10 |
| env+0x1e4 | int | 10 |
| env+0x1e6 | int | 3 |
| env+0x1e8 | int | 6 |
| env+0x1ea | int | 6 |
| env+0x1ec | int | 10 |
| env+0x1ee | int | 13 |


**P21_22fb** (env)

| offset | type | value |
|---|---|---|
| env+0x364 | Real | 0.56 |
| env+0x36a | Real | 3 |
| env+0x370 | Real | 5 |
| env+0x376 | Real | 0.155 |
| env+0x37c | Real | 0.125 |
| env+0x382 | Real | 0.25 |
| env+0x388 | byte | 3 |
| env+0x389 | byte | 5 |
| env+0x38a | byte | 1 |
| env+0x38b | Real | 0.03 |
| env+0x391 | Real | 0.05 |
| env+0x397 | Real | 0.09 |
| env+0x39d | Real | 0.045 |
| env+0x3a3 | Real | 1 |
| env+0x3a9 | Real | 2 |
| env+0x3af | Real | 4 |
| env+0x3b5 | Real | 1 |
| env+0x3bb | Real | 0.9 |
| env+0x3c1 | Real | 0.2 |
| env+0x3c7 | Real | 0.04 |
| env+0x3cd | Real | 0.005 |
| env+0x3d3 | Real | 0.03 |
| env+0x3d9 | Real | 5000 |


**P18_3056** (env)

| offset | type | value |
|---|---|---|
| env+0x31c | int | 100 |
| env+0x322 | int | 30 |
| env+0x328 | int | 60 |
| env+0x32e | int | 200 |
| env+0x334 | int | 60 |
| env+0x33a | int | 300 |
| env+0x33c | int | 0 |
| env+0x346 | int | 2 |
| env+0x34c | int | 60 |
| env+0x352 | int | 40 |
| env+0x31e | int | 110 |
| env+0x324 | int | 20 |
| env+0x32a | int | 60 |
| env+0x330 | int | 250 |
| env+0x336 | int | 50 |
| env+0x33e | int | 300 |
| env+0x340 | int | 0 |
| env+0x348 | int | 2 |
| env+0x34e | int | 40 |
| env+0x354 | int | 60 |
| env+0x320 | int | 130 |
| env+0x326 | int | 10 |
| env+0x32c | int | 60 |
| env+0x332 | int | 350 |
| env+0x338 | int | 40 |
| env+0x342 | int | 300 |
| env+0x344 | int | 0 |
| env+0x34a | int | 2 |
| env+0x350 | int | 30 |
| env+0x356 | int | 70 |
| env+0x358 | Real | 100000 |
| env+0x35e | Real | 50000 |

Additionally P21_20fb sets the raw material records (B.1 step 9) and env+0x000 is the scenario code.

### Appendix 2: company template by size (P21_1aa8 klein, P21_11a0 mittel, P21_0469 groß)

| U offset | type | klein | mittel | groß |
|---|---|---|---|---|
| 0x002 | Real | 750000 | 750000 | 750000 |
| 0x008 | Real | 450000 | 450000 | 450000 |
| 0x00e | byte | 5 | 5 | 5 |
| 0x00f | byte | 2 | 2 | 2 |
| 0x010 | int | 6000 | 6000 | 6000 |
| 0x012 | int | 0 | 0 | 0 |
| 0x014 | byte | 0 | 0 | 0 |
| 0x015 | Real | 750000 | 750000 | 750000 |
| 0x01b | Real | 600000 | 450000 | 450000 |
| 0x021 | byte | 5 | 5 | 5 |
| 0x022 | byte | 3 | 2 | 2 |
| 0x023 | int | 6500 | 6500 | 6500 |
| 0x025 | int | 0 | 0 | 0 |
| 0x027 | byte | 0 | 0 | 0 |
| 0x028 | Real | 900000 | 750000 | 750000 |
| 0x02e | Real | 750000 | 600000 | 600000 |
| 0x034 | byte | 6 | 5 | 5 |
| 0x035 | byte | 4 | 3 | 3 |
| 0x036 | int | 6500 | 6500 | 6500 |
| 0x038 | int | 0 | 0 | 0 |
| 0x03a | byte | 0 | 0 | 0 |
| 0x03b | Real | - | 900000 | 750000 |
| 0x041 | Real | - | 750000 | 600000 |
| 0x047 | byte | - | 6 | 5 |
| 0x048 | byte | - | 4 | 3 |
| 0x049 | int | - | 6500 | 6500 |
| 0x04b | int | - | 0 | 0 |
| 0x04d | byte | - | 0 | 0 |
| 0x04e | Real | - | 900000 | 900000 |
| 0x054 | Real | - | 750000 | 600000 |
| 0x05a | byte | - | 6 | 6 |
| 0x05b | byte | - | 4 | 3 |
| 0x05c | int | - | 6500 | 6500 |
| 0x05e | int | - | 0 | 0 |
| 0x060 | byte | - | 0 | 0 |
| 0x061 | Real | - | 900000 | 900000 |
| 0x067 | Real | - | 900000 | 750000 |
| 0x06d | byte | - | 6 | 6 |
| 0x06e | byte | - | 5 | 4 |
| 0x06f | int | - | 6500 | 6500 |
| 0x071 | int | - | 0 | 0 |
| 0x073 | byte | - | 0 | 0 |
| 0x074 | Real | - | - | 900000 |
| 0x07a | Real | - | - | 750000 |
| 0x080 | byte | - | - | 6 |
| 0x081 | byte | - | - | 4 |
| 0x082 | int | - | - | 6500 |
| 0x084 | int | - | - | 0 |
| 0x086 | byte | - | - | 0 |
| 0x087 | Real | - | - | 900000 |
| 0x08d | Real | - | - | 750000 |
| 0x093 | byte | - | - | 6 |
| 0x094 | byte | - | - | 4 |
| 0x095 | int | - | - | 6500 |
| 0x097 | int | - | - | 0 |
| 0x099 | byte | - | - | 0 |
| 0x09a | Real | - | - | 900000 |
| 0x0a0 | Real | - | - | 900000 |
| 0x0a6 | byte | - | - | 6 |
| 0x0a7 | byte | - | - | 5 |
| 0x0a8 | int | - | - | 6500 |
| 0x0aa | int | - | - | 0 |
| 0x0ac | byte | - | - | 0 |
| 0x0ad | Real | - | - | 900000 |
| 0x0b3 | Real | - | - | 900000 |
| 0x0b9 | byte | - | - | 6 |
| 0x0ba | byte | - | - | 5 |
| 0x0bb | int | - | - | 6500 |
| 0x0bd | int | - | - | 0 |
| 0x0bf | byte | - | - | 0 |
| 0x17e | Real | 400000 | 400000 | 400000 |
| 0x184 | Real | 240000 | 240000 | 160000 |
| 0x18a | byte | 5 | 5 | 5 |
| 0x18b | byte | 2 | 2 | 1 |
| 0x18c | int | 3500 | 3500 | 3500 |
| 0x18e | int | 0 | 0 | 0 |
| 0x190 | byte | 0 | 0 | 0 |
| 0x191 | Real | 400000 | 400000 | 400000 |
| 0x197 | Real | 320000 | 320000 | 240000 |
| 0x19d | byte | 5 | 5 | 5 |
| 0x19e | byte | 3 | 3 | 2 |
| 0x19f | int | 3700 | 3700 | 3500 |
| 0x1a1 | int | 0 | 0 | 0 |
| 0x1a3 | byte | 0 | 0 | 0 |
| 0x1a4 | Real | 500000 | 450000 | 400000 |
| 0x1aa | Real | 500000 | 360000 | 240000 |
| 0x1b0 | byte | 5 | 5 | 5 |
| 0x1b1 | byte | 4 | 3 | 2 |
| 0x1b2 | int | 4100 | 4100 | 3500 |
| 0x1b4 | int | 0 | 0 | 0 |
| 0x1b6 | byte | 0 | 0 | 0 |
| 0x1b7 | Real | - | 450000 | 400000 |
| 0x1bd | Real | - | 450000 | 240000 |
| 0x1c3 | byte | - | 5 | 5 |
| 0x1c4 | byte | - | 4 | 2 |
| 0x1c5 | int | - | 4100 | 3700 |
| 0x1c7 | int | - | 0 | 0 |
| 0x1c9 | byte | - | 0 | 0 |
| 0x1ca | Real | - | 500000 | 400000 |
| 0x1d0 | Real | - | 500000 | 320000 |
| 0x1d6 | byte | - | 5 | 5 |
| 0x1d7 | byte | - | 4 | 3 |
| 0x1d8 | int | - | 4100 | 3700 |
| 0x1da | int | - | 0 | 0 |
| 0x1dc | byte | - | 0 | 0 |
| 0x1dd | Real | - | 500000 | 450000 |
| 0x1e3 | Real | - | 500000 | 360000 |
| 0x1e9 | byte | - | 5 | 5 |
| 0x1ea | byte | - | 4 | 3 |
| 0x1eb | int | - | 4100 | 4100 |
| 0x1ed | int | - | 0 | 0 |
| 0x1ef | byte | - | 0 | 0 |
| 0x1f0 | Real | - | - | 450000 |
| 0x1f6 | Real | - | - | 360000 |
| 0x1fc | byte | - | - | 5 |
| 0x1fd | byte | - | - | 3 |
| 0x1fe | int | - | - | 4100 |
| 0x200 | int | - | - | 0 |
| 0x202 | byte | - | - | 0 |
| 0x203 | Real | - | - | 450000 |
| 0x209 | Real | - | - | 360000 |
| 0x20f | byte | - | - | 5 |
| 0x210 | byte | - | - | 3 |
| 0x211 | int | - | - | 4100 |
| 0x213 | int | - | - | 0 |
| 0x215 | byte | - | - | 0 |
| 0x216 | Real | - | - | 500000 |
| 0x21c | Real | - | - | 500000 |
| 0x222 | byte | - | - | 5 |
| 0x223 | byte | - | - | 4 |
| 0x224 | int | - | - | 4100 |
| 0x226 | int | - | - | 0 |
| 0x228 | byte | - | - | 0 |
| 0x229 | Real | - | - | 500000 |
| 0x22f | Real | - | - | 500000 |
| 0x235 | byte | - | - | 5 |
| 0x236 | byte | - | - | 4 |
| 0x237 | int | - | - | 4100 |
| 0x239 | int | - | - | 0 |
| 0x23b | byte | - | - | 0 |
| 0x23c | Real | - | - | 500000 |
| 0x242 | Real | - | - | 500000 |
| 0x248 | byte | - | - | 5 |
| 0x249 | byte | - | - | 4 |
| 0x24a | int | - | - | 4100 |
| 0x24c | int | - | - | 0 |
| 0x24e | byte | - | - | 0 |
| 0x2fa | Real | 500000 | 500000 | 500000 |
| 0x300 | Real | 400000 | 300000 | 200000 |
| 0x306 | byte | 5 | 5 | 5 |
| 0x307 | byte | 3 | 2 | 1 |
| 0x308 | int | 4500 | 4500 | 4500 |
| 0x30a | int | 0 | 0 | 0 |
| 0x30c | byte | 0 | 0 | 0 |
| 0x30d | Real | 600000 | 500000 | 500000 |
| 0x313 | Real | 500000 | 400000 | 300000 |
| 0x319 | byte | 6 | 5 | 5 |
| 0x31a | byte | 4 | 3 | 2 |
| 0x31b | int | 5000 | 5000 | 4500 |
| 0x31d | int | 0 | 0 | 0 |
| 0x31f | byte | 0 | 0 | 0 |
| 0x320 | Real | 600000 | 600000 | 500000 |
| 0x326 | Real | 600000 | 400000 | 300000 |
| 0x32c | byte | 6 | 6 | 5 |
| 0x32d | byte | 5 | 3 | 2 |
| 0x32e | int | 5000 | 5000 | 5000 |
| 0x330 | int | 0 | 0 | 0 |
| 0x332 | byte | 0 | 0 | 0 |
| 0x333 | Real | - | 600000 | 600000 |
| 0x339 | Real | - | 500000 | 400000 |
| 0x33f | byte | - | 6 | 6 |
| 0x340 | byte | - | 4 | 3 |
| 0x341 | int | - | 5000 | 5000 |
| 0x343 | int | - | 0 | 0 |
| 0x345 | byte | - | 0 | 0 |
| 0x346 | Real | - | 600000 | 600000 |
| 0x34c | Real | - | 500000 | 400000 |
| 0x352 | byte | - | 6 | 6 |
| 0x353 | byte | - | 4 | 3 |
| 0x354 | int | - | 5000 | 5000 |
| 0x356 | int | - | 0 | 0 |
| 0x358 | byte | - | 0 | 0 |
| 0x359 | Real | - | 600000 | 600000 |
| 0x35f | Real | - | 600000 | 400000 |
| 0x365 | byte | - | 6 | 6 |
| 0x366 | byte | - | 5 | 3 |
| 0x367 | int | - | 5000 | 5000 |
| 0x369 | int | - | 0 | 0 |
| 0x36b | byte | - | 0 | 0 |
| 0x36c | Real | - | - | 600000 |
| 0x372 | Real | - | - | 500000 |
| 0x378 | byte | - | - | 6 |
| 0x379 | byte | - | - | 4 |
| 0x37a | int | - | - | 5000 |
| 0x37c | int | - | - | 0 |
| 0x37e | byte | - | - | 0 |
| 0x37f | Real | - | - | 600000 |
| 0x385 | Real | - | - | 500000 |
| 0x38b | byte | - | - | 6 |
| 0x38c | byte | - | - | 4 |
| 0x38d | int | - | - | 5000 |
| 0x38f | int | - | - | 0 |
| 0x391 | byte | - | - | 0 |
| 0x392 | Real | - | - | 600000 |
| 0x398 | Real | - | - | 500000 |
| 0x39e | byte | - | - | 6 |
| 0x39f | byte | - | - | 4 |
| 0x3a0 | int | - | - | 5000 |
| 0x3a2 | int | - | - | 0 |
| 0x3a4 | byte | - | - | 0 |
| 0x3a5 | Real | - | - | 600000 |
| 0x3ab | Real | - | - | 600000 |
| 0x3b1 | byte | - | - | 6 |
| 0x3b2 | byte | - | - | 5 |
| 0x3b3 | int | - | - | 5000 |
| 0x3b5 | int | - | - | 0 |
| 0x3b7 | byte | - | - | 0 |
| 0x476 | Real | 450000 | 450000 | 450000 |
| 0x47c | Real | 360000 | 360000 | 270000 |
| 0x482 | byte | 5 | 5 | 5 |
| 0x483 | byte | 3 | 3 | 2 |
| 0x484 | int | 4400 | 4000 | 4000 |
| 0x486 | int | 0 | 0 | 0 |
| 0x488 | byte | 0 | 0 | 0 |
| 0x489 | Real | 400000 | 450000 | 450000 |
| 0x48f | Real | 400000 | 360000 | 270000 |
| 0x495 | byte | 5 | 5 | 5 |
| 0x496 | byte | 4 | 3 | 2 |
| 0x497 | int | 4400 | 4400 | 4000 |
| 0x499 | int | 0 | 0 | 0 |
| 0x49b | byte | 0 | 0 | 0 |
| 0x49c | Real | - | 400000 | 450000 |
| 0x4a2 | Real | - | 400000 | 360000 |
| 0x4a8 | byte | - | 5 | 5 |
| 0x4a9 | byte | - | 4 | 3 |
| 0x4aa | int | - | 4400 | 4400 |
| 0x4ac | int | - | 0 | 0 |
| 0x4ae | byte | - | 0 | 0 |
| 0x4af | Real | - | 400000 | 400000 |
| 0x4b5 | Real | - | 400000 | 320000 |
| 0x4bb | byte | - | 5 | 5 |
| 0x4bc | byte | - | 4 | 3 |
| 0x4bd | int | - | 4400 | 4400 |
| 0x4bf | int | - | 0 | 0 |
| 0x4c1 | byte | - | 0 | 0 |
| 0x4c2 | Real | - | - | 400000 |
| 0x4c8 | Real | - | - | 320000 |
| 0x4ce | byte | - | - | 5 |
| 0x4cf | byte | - | - | 3 |
| 0x4d0 | int | - | - | 4400 |
| 0x4d2 | int | - | - | 0 |
| 0x4d4 | byte | - | - | 0 |
| 0x4d5 | Real | - | - | 400000 |
| 0x4db | Real | - | - | 400000 |
| 0x4e1 | byte | - | - | 5 |
| 0x4e2 | byte | - | - | 4 |
| 0x4e3 | int | - | - | 4400 |
| 0x4e5 | int | - | - | 0 |
| 0x4e7 | byte | - | - | 0 |
| 0x4e8 | Real | - | - | 400000 |
| 0x4ee | Real | - | - | 400000 |
| 0x4f4 | byte | - | - | 5 |
| 0x4f5 | byte | - | - | 4 |
| 0x4f6 | int | - | - | 4400 |
| 0x4f8 | int | - | - | 0 |
| 0x4fa | byte | - | - | 0 |
| 0x4fb | Real | - | - | 400000 |
| 0x501 | Real | - | - | 400000 |
| 0x507 | byte | - | - | 5 |
| 0x508 | byte | - | - | 4 |
| 0x509 | int | - | - | 4400 |
| 0x50b | int | - | - | 0 |
| 0x50d | byte | - | - | 0 |
| 0x5f2 | Real | 0.502182 | - | 2.15699e+09 |
| 0x5f2 | int | - | -25536 | - |
| 0x5f4 | int | - | 0 | - |
| 0x5f6 | Real | - | 55000 | - |
| 0x5f8 | int | 0 | - | 0 |
| 0x5fa | int | 9232 | - | 6732 |
| 0x5fc | Real | 15300 | 37200 | 61000 |
| 0x602 | Real | 0.502014 | - | 2.15613e+09 |
| 0x602 | int | - | -25536 | - |
| 0x604 | int | - | 0 | - |
| 0x606 | Real | - | 10.5 | - |
| 0x608 | int | 0 | - | 0 |
| 0x60a | int | 10240 | - | 10240 |
| 0x60c | Real | - | - | 0 |
| 0x60c | int | 12000 | 30000 | - |
| 0x60e | int | 0 | 0 | - |
| 0x610 | Real | 14000 | 32000 | - |
| 0x612 | int | - | - | 0 |
| 0x614 | int | - | - | 28232 |
| 0x616 | Real | 11500 | 25900 | 51000 |
| 0x61c | Real | - | - | 0 |
| 0x61c | int | 12000 | 30000 | - |
| 0x61e | int | 0 | 0 | - |
| 0x620 | Real | 9 | 9 | - |
| 0x622 | int | - | - | 0 |
| 0x624 | int | - | - | 4096 |
| 0x626 | int | 11000 | 30000 | -15536 |
| 0x628 | int | 0 | 0 | 0 |
| 0x62a | Real | 12700 | 29000 | 52000 |
| 0x630 | Real | 10900 | 25900 | 45000 |
| 0x636 | int | 11000 | 30000 | -15536 |
| 0x638 | int | 0 | 0 | 0 |
| 0x63a | Real | 12 | 12 | 12 |
| 0x640 | Real | - | - | 128.563 |
| 0x640 | int | 8000 | 20000 | - |
| 0x642 | int | 0 | 0 | - |
| 0x644 | Real | 10500 | 21000 | - |
| 0x646 | int | - | - | 0 |
| 0x648 | int | - | - | 6232 |
| 0x64a | Real | 7400 | 17200 | 33000 |
| 0x650 | Real | - | - | 128.52 |
| 0x650 | int | 8000 | 20000 | - |
| 0x652 | int | 0 | 0 | - |
| 0x654 | Real | 16.5 | 16.5 | - |
| 0x656 | int | - | - | 0 |
| 0x658 | int | - | - | 1024 |
| 0x65a | Real | - | - | 3.62472e+10 |
| 0x65a | int | 500 | 1000 | - |
| 0x65c | int | 0 | 0 | - |
| 0x65e | int | 700 | 950 | - |
| 0x660 | int | 0 | 0 | 0 |
| 0x662 | Real | 3.46743e+10 | - | - |
| 0x662 | int | - | 840 | 1530 |
| 0x664 | int | - | 0 | 0 |
| 0x666 | int | - | 800 | 1500 |
| 0x668 | int | 0 | 0 | 0 |
| 0x66a | Real | 33108 | - | - |
| 0x66a | int | - | 780 | 1300 |
| 0x66c | int | - | 0 | 0 |
| 0x66e | Real | - | 563177586690 | - |
| 0x66e | int | - | - | 1200 |
| 0x670 | int | 0 | - | 0 |
| 0x672 | int | 500 | - | 1500 |
| 0x674 | int | 0 | 0 | 0 |
| 0x676 | Real | - | 8.59341e+06 | 3.59011e+10 |
| 0x676 | int | 500 | - | - |
| 0x678 | int | 0 | - | - |
| 0x67a | Real | 49768 | - | - |
| 0x67c | int | - | 0 | 0 |
| 0x67e | int | - | -22536 | 19464 |
| 0x680 | int | 0 | 0 | 1 |
| 0x682 | Real | - | 0 | - |
| 0x682 | int | -20536 | - | 28928 |
| 0x684 | int | 0 | - | 2 |
| 0x686 | int | 4820 | - | 21000 |
| 0x688 | int | 0 | 0 | 0 |
| 0x68a | Real | - | 2.60624e+09 | - |
| 0x68a | int | 18000 | - | -10536 |
| 0x68c | int | 0 | - | 0 |
| 0x68e | int | 1780 | - | 11000 |
| 0x690 | int | 0 | 0 | 0 |
| 0x692 | int | 5000 | 11500 | 30000 |
| 0x694 | int | 0 | 0 | 0 |
| 0x696 | Real | 0 | 0 | 0 |
| 0x69c | Real | 0 | 0 | 0 |
| 0x6a2 | byte | 3 | 6 | 10 |
| 0x6a3 | byte | 3 | 6 | 11 |
| 0x6a4 | byte | 3 | 6 | 10 |
| 0x6a5 | byte | 2 | 4 | 8 |
| 0x6aa | byte | 0 | 0 | 0 |
| 0x6ab | byte | 0 | 0 | 0 |
| 0x6ac | byte | 0 | 0 | 0 |
| 0x6ad | byte | 0 | 0 | 0 |
| 0x6ae | byte | 65 | 65 | 65 |
| 0x6af | byte | 66 | 66 | 66 |
| 0x6b0 | byte | 67 | 67 | 67 |
| 0x6b1 | byte | 100 | 100 | 100 |
| 0x6b2 | Real | - | 0 | - |
| 0x6b2 | int | -20536 | - | 28928 |
| 0x6b4 | int | 0 | - | 2 |
| 0x6b6 | int | 18000 | - | -10536 |
| 0x6b8 | int | 0 | 0 | 0 |
| 0x6ba | int | 5000 | 11500 | 30000 |
| 0x6bc | int | 0 | 0 | 0 |
| 0x6be | Real | - | 3.20415e-09 | - |
| 0x6be | int | 19000 | - | -1036 |
| 0x6c0 | int | 0 | - | 0 |
| 0x6c2 | int | 11300 | - | -23036 |
| 0x6c4 | int | 0 | 0 | 0 |
| 0x6c6 | Real | 4.35872e+10 | - | -3.12866e-08 |
| 0x6c6 | int | - | 29500 | - |
| 0x6c8 | int | - | 0 | - |
| 0x6ca | int | - | 17200 | - |
| 0x6cc | int | 0 | 0 | 0 |
| 0x6ce | byte | 17 | 14 | 10 |
| 0x6cf | byte | 17 | 14 | 9 |
| 0x6d0 | byte | 17 | 14 | 10 |
| 0x6d1 | byte | 18 | 16 | 12 |
| 0x6ea | Real | - | 0 | - |
| 0x6ea | int | -20536 | - | 28928 |
| 0x6ec | int | 0 | - | 2 |
| 0x6ee | int | 18000 | - | -10536 |
| 0x6f0 | int | 0 | 0 | 0 |
| 0x6f2 | int | 5000 | 11500 | 30000 |
| 0x6f4 | int | 0 | 0 | 0 |
| 0x82a | Real | 100 | 100 | 100 |
| 0x830 | Real | 100 | 100 | 100 |
| 0x836 | Real | 100 | 100 | 100 |
| 0x83c | Real | 100 | 100 | 100 |
| 0x842 | Real | 100 | 100 | 100 |
| 0x848 | Real | 100 | 100 | 100 |
| 0x84e | Real | 100 | 100 | 100 |
| 0x854 | Real | 100 | 100 | 100 |
| 0xa26 | Real | 100 | 100 | 100 |
| 0xa2c | Real | 100 | 100 | 100 |
| 0xa32 | Real | 100 | 100 | 100 |


### Appendix 3: company template by size, second block (P18_313f, P18_3348, P18_3551)

| U offset | type | klein | mittel | groß |
|---|---|---|---|---|
| 0x89c | byte | 0 | 0 | 0 |
| 0x89d | byte | 0 | 0 | 0 |
| 0xa08 | Real | 60 | 60 | 60 |
| 0xa0e | Real | 90 | 90 | 90 |
| 0xa14 | Real | 130 | 130 | 120 |
| 0xa1a | int | -25536 | 24464 | 18928 |
| 0xa1c | int | 0 | 1 | 2 |
| 0xa1e | int | 15000 | -30536 | -15536 |
| 0xa20 | int | 0 | 0 | 0 |
| 0xa22 | int | 4000 | 11000 | 30000 |
| 0xa24 | int | 0 | 0 | 0 |
| 0xa38 | Real | 70000 | 90000 | 200000 |
| 0xa3e | Real | 40000 | 80000 | 120000 |
| 0xa44 | Real | 25000 | 40000 | 130000 |
| 0xa5c | byte | 0 | 0 | 0 |
| 0xa5d | int | 34 | 34 | 34 |
| 0xa5f | int | 34 | 34 | 34 |
| 0xa61 | int | 34 | 34 | 34 |
| 0xa63 | int | 33 | 33 | 33 |
| 0xa65 | int | 33 | 33 | 33 |
| 0xa67 | int | 33 | 33 | 33 |
| 0xa69 | int | 33 | 33 | 33 |
| 0xa6b | int | 33 | 33 | 33 |
| 0xa6d | int | 33 | 33 | 33 |
| 0xa6f | int | 0 | 0 | 0 |
| 0xa71 | int | 0 | 0 | 0 |
| 0xa73 | int | 0 | 0 | 0 |
| 0xa75 | int | 0 | 0 | 0 |
| 0xa77 | Real | 40000 | 80000 | 120000 |
| 0xa7d | Real | 30000 | 60000 | 90000 |
| 0xa83 | Real | 20000 | 30000 | 110000 |
| 0xa9b | int | 34 | 34 | 34 |
| 0xa9d | int | 34 | 34 | 34 |
| 0xa9f | int | 34 | 34 | 34 |
| 0xaa1 | int | 33 | 33 | 33 |
| 0xaa3 | int | 33 | 33 | 33 |
| 0xaa5 | int | 33 | 33 | 33 |
| 0xaa7 | int | 0 | 0 | 0 |
| 0xaa9 | int | 0 | 0 | 0 |
| 0xaab | int | 0 | 0 | 0 |
| 0xaad | int | 33 | 33 | 33 |
| 0xaaf | int | 33 | 33 | 33 |
| 0xab1 | int | 33 | 33 | 33 |
| 0xab3 | Real | 70000 | 70000 | 200000 |
| 0xab9 | Real | 40000 | 90000 | 120000 |
| 0xabf | Real | 25000 | 50000 | 130000 |
| 0xad7 | int | 20 | 20 | 20 |
| 0xad9 | int | 30 | 30 | 30 |
| 0xadb | int | 40 | 40 | 40 |
| 0xadd | int | 40 | 40 | 40 |
| 0xadf | int | 30 | 30 | 30 |
| 0xae1 | int | 20 | 20 | 20 |
| 0xae3 | int | 40 | 40 | 40 |
| 0xae5 | int | 40 | 40 | 40 |
| 0xae7 | int | 40 | 40 | 40 |
| 0xae9 | Real | 0 | 0 | 0 |
| 0xaef | Real | 0 | 0 | 0 |

Appendices 2 and 3 cover the stores only; the balance procedures (B.1 step 7) and P21_349d add the computed fields.
