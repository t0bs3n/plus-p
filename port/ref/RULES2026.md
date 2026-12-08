# Rule set 2026: corrections in the period computation

The machine attribute `m.rules` selects the rule set (`bprt.Machine.rules`, default 1997; `pyrun.machine()`
reads `{"rules": 2026}` from `GAMEDIR/_plusp.json`). Every correction below is guarded by
`if m.rules >= 2026:` (or `m.rules < 2026` around the original code), so rule set 1997 stays
byte-identical with LE1.EXE. Item numbers follow MODELL.md section 8 (#1 to #12) and SPIELER.md section 5
(#27). Decisions: ENTSCHEIDUNGEN.md sections 2 and 3. In the code each change is marked `RULES2026 #n`.

## Verification

* 1997 unchanged: `python3 -I difftest.py --full` -> `FULL PERIOD: identical`; `python3 -I fuzz.py 1 3 4`
  -> 0 of 3 games differ; the same fuzz with personnel mutations as well (`fuzz.mutate_all`, which also
  sets dismissals, early retirements and Mindereinsatz flags) -> 0 of 3 games differ.
* 2026: `python3 -I test_rules2026.py 15 6` runs 30 games (15 seeds each of `run/base`, 2 companies,
  and `/tmp/g4`, 4 companies), 6 periods each, under both rule sets with identical random decisions.
  No exceptions under either rule set. The evidence table it prints is quoted below for each fix.

## The fixes

### #1 Advertising carry-over (Werbe-Übertrag)
* **Wrong:** when `kontroll\wfile<u>` is rewritten, every record is taken from index G_39a2 (the record
  count) instead of the loop index, so every older advertising vintage becomes a copy of the newest one.
* **2026:** each vintage is written back with its own instalment and its own remaining duration; vintages
  whose remaining duration has reached 0 are dropped, so the file no longer grows each period.
* **Where:** `absatz_a.py`, `P6_0216`, rewrite loop of the wfile.
* **Evidence:** in files with more than two vintages the older records were all identical in 420 of 420
  cases (1997), in 0 cases (2026); 2026 keeps 1,020 live records against 2,250 (all 1,020 distinct).

### #3 R&D mix counter (F&E-Mixzähler)
* **Wrong (as reported):** `U.aa5 + Round(mix*100)*100` is stored with a range check (runtime error 201).
* **2026:** the sum saturates at -32768..32767 instead of raising the error.
* **Where:** `absatz_a.py`, `P4_4c73`.
* **Finding:** the crash cannot happen in LE1. `P4_34f0` (sales force step, called just before) overwrites
  U.aa5 every period with the sales-mix quality (at most 99), so the value is at most 99 + 10,000. Largest
  value seen in the 30 games: 10,083 under both rule sets. The guard is therefore a pure safety net. What
  remains odd is that U.aa5 (copied to the statistics record at greenname +0x1398) mixes two quantities,
  sales-mix percent plus 100 x R&D-mix percent. MODELL.md 8.3 should be corrected; the value was left unchanged.

### #4 Anticyclic flag (Antizyklik-Kennzeichen)
* **Wrong:** byte 4 of the company's img.dat record is set when a price moves against the business cycle,
  never reset, and saved. Once set, every product gets +2/3 image delta in every later period. It also
  carries over from one product to the next within a period.
* **2026:** the flag is cleared before each product is evaluated, so a product gets +2/3 only if its own
  price moved against the cycle in this period, otherwise -2/3.
* **Where:** `absatz_b.py`, `_img_company` (part of `P4_0282`), anticyclic loop.
* **Evidence:** delta_antikon was +2 (the permanent bonus) in 540 of 540 company-periods (1997). In 2026 it was
  never +2, because the business-cycle index of these games does not change. A separate check, with the index
  of product A lowered by 5 points, gave mixed values of -0.67 for companies that raised the price of A.

### #5 Price change of 30 % or more
* **Wrong:** for a price change of 30 % or more the accumulator `delta_preis` is set to 0. That wipes the
  contributions of the products evaluated before it, and the large change itself costs nothing.
* **2026:** a change of 30 % or more contributes the formula value at 30 %, (15 - 0.8*30 - 11)/3 = -20/3.
  That is the same pattern as the quantity term, which takes its boundary value beyond its limits. A change of
  29 % now no longer costs more image than one of 60 %.
* **Where:** `absatz_b.py`, `_img_company`, price-change loop.
* **Evidence:** in the 387 company-periods with such a change the mean delta_preis is -13.97 (2026), against
  -1.50 (1997).
* **Open for Tobi:** the alternative reading is "a change of 30 % or more contributes 0 for that product".
  It is milder but leaves a jump that can be exploited at 30 %.

### #7 Key figure U.cb9 ("Umsatz Produkt 3")
* **Wrong:** in the product loop of `P10_a5fc`, `cb9 := sales[p] * price[p]` is overwritten each time, so
  only product C's turnover remains.
* **2026:** cb9 = sum over A, B, C of sales x price, the company's total turnover. In a loop over the three
  products, the sum is what a single Real can sensibly hold.
* **Where:** `finanz.py`, `P10_a5fc`.
* **Evidence:** cb9 equals the total turnover in 474 of 474 non-bankrupt company-periods (2026), and equals
  the turnover of C in 475 of 475 (1997).
* **Note:** neither LE1 nor the player program (SP2) reads U.cb9 anywhere, so the fix has no effect on play.

### #8 Tax item in the report (Steuerposten)
* **Wrong:** if the previous loss carry-forward exceeds the current one, the current one is <= 0 and the
  net income does not exceed the previous loss carry-forward, the printed tax is an uninitialised local
  (the value of the previous company).
* **2026:** the tax is 0 in that case (no taxable income).
* **Where:** `abschluss.py`, `_P3_1240` (tax block).
* **Evidence:** random games never reached this path, so the test script also forces it for company 2.
  The printed tax was -87,163.23 (1997, the stale value of company 1) and 0.00 (2026).

### #9 Equity, column "Vorjahr"
* **Wrong:** the previous-year equity adds the current profit U.cb3 instead of the previous U_old.cb3.
* **2026:** uses U_old.cb3.
* **Where:** `abschluss.py`, `_P3_1240` (balance sheet, Eigenkapital).
* **Evidence:** the previous-year column equals the current column of the previous report in 414 of 414
  cases (2026), against 344 of 415 (1997).

### #10 Early-retirement counter (Frühpensionierungen)
* **Wrong:** `f7a := f78 + 1` (retirements + 1) instead of `f7a + 1`.
* **2026:** `f7a += 1`.
* **Extension, needed to count correctly:** after a person is deleted (`P8_0ec3`), the record buffer G_52a3
  holds the last record of the file, and the remaining checks of the same loop iteration run on it. If that
  last person is a retiree or early retiree, 1997 retires them again. It books their pension cost again,
  counts them again, and deletes the record at the current position, which is a different employee. With
  the counter fixed, this showed up directly: one report counted 11 early retirements for a list of one.
  In 2026 a deleted person ends the loop iteration (`gone`).
* **Where:** `personal_a.py`, `_p9c17`, main pass over the employee file.
* **Evidence:** the counter equals the rows of the early-retirement list in 474 of 474 reports (2026),
  against 457 of 475 (1997).

### #11 Rationing on the raw-material market (rounding-correction flag)
* **Wrong:** the flag at bp-0x5b is set to 0 only when the market shares do not sum to 100. Otherwise it is
  uninitialised, so whether the (no-op) correction runs depends on stack garbage.
* **2026:** if the shares already sum to 100 the flag is set to 1 (no correction).
* **Where:** `produktion.py`, `P7_5343`.
* **Evidence:** checked by reading the code only. The effect is at most a rounding difference in the displayed
  market shares, and the test cannot observe it.

### #12 New applicants with identical names
* **Wrong:** `P8_002c` calls Randomize twice before drawing each name. In the original the clock rarely
  changes in between, and in the test build Randomize is a constant seed, so all new applicants of a period
  get the same name. The same reseeding also makes the following wage, performance and age draws repeat.
* **2026:** no Randomize in `P8_002c`; names, wages, performance and ages come from the running generator.
* **Where:** `personal_a.py`, `P8_002c`.
* **Evidence:** the most frequent name in the newest applicant pool occurs 298 times (1997) and 14 times
  (2026). The names file is short and the pool accumulates over periods, so some repeats remain. The decided
  new name lists are data and are not part of this change.

### SPIELER #27 Mindereinsatz counted as a promotion
* **Wrong:** SP2 marks Mindereinsatz with record byte 0x37 and lowers the qualification by one. LE1 reads
  the byte as "promotion": it raises the level again (correct, this is the return to the old level), and
  it counts a promotion (`f76`, U.9ac per level).
* **2026:** the level still goes back up and the flag is cleared, but nothing is counted as a promotion.
* **Where:** `personal_a.py`, `_p9c17`, main pass.
* **Evidence:** promotions counted (sum of U.9ac) were 2,567 (1997) and 0 (2026).
* **Finding on the culture index:** in LE1 the flag does not improve culture. In `P9_00ca`/`P9_13b7`
  (`finanz.py`) the share of employees with byte 0x37 enters the culture change with a negative sign (term
  r4, cap 6, scale 0.05), like dismissals. SPIELER.md 5.27 and personal_2.md 5.4 ("positive for the culture")
  are wrong on this point. The negative term was left as it is: it is not a promotion effect, and no decision
  covers it.

## Not changed (with reason)
* MODELL #2 (R&D staff limit) and #6 (sales overhead rate): stay as they are, as decided. Dead code stays.
* SPIELER #14 (severance compounding): the compounding happens only in the player program
  (`P10_125c`, SP2), when the personnel window opens. LE1 only uses a preset value, or its own base
  x 1.5 / x 3, and adds x 1.1 for early retirement. Nothing to fix in LE1. When SP2 is corrected, check
  whether the 1.1 of "base x years x 1.1" and LE1's early-retirement 1.1 are meant to stack.
* Other SPIELER items whose cause lies in LE1 code (reported only, not fixed):
  * #21: the recruiting cost per requested person is booked by LE1 (`_p9c17` step 5, count x channel cost
    from BEN_U). Kept as a model rule, as decided. Also, a negative count (#19) gives negative cost in
    LE1 because there is no lower bound there.
  * #22: rejected applicants are lost because LE1's `P8_2e99` returns only BES_U records with flag 0 to
    the pool. Offers the team never opened keep the default flag 1 and are lost as well. The fix needs a
    joint SP2/LE1 design (decide the fate of each offer).
  * #23: LE1 reads the live MU file (the alternative last active in SP2) but the transfer counter of the
    chosen alternative (`P1_34c9` in `P9_13b7`). The fix needs per-alternative staff files from SP2.
  * #24: LE1 still pays overtime from the record (0x2a). It is consistent once SP2 offers the input again.
* Noticed, not in any list: with no loss carry-forward (current = previous = 0) the report prints
  tax = net income x rate, which is negative for a loss (-87,163.23 in the forced test). The figure is
  printed only, never booked.

## Balance effect (test_rules2026.py, 30 games x 6 periods, mean per company after period 6)

| | 1997 | 2026 | shift |
|---|---:|---:|---:|
| net income (bf7) | -3,614,980 | -3,673,693 | -1.6 % |
| units sold | 19,744 | 19,616 | -0.6 % |
| turnover | 1,623,481 | 1,602,413 | -1.3 % |
| cash (bd9) | -1,698,400 | -1,728,895 | -1.8 % |
| image index (a75) | +25 | -7 | -32 points |

The shift comes almost entirely from the image index. #4 removes a permanent +2 per period, and #5 charges
-20/3 per product for every price change of 30 % or more. The fuzzer changes prices randomly by up to
+-60 % every period, which is far more often than real play, so the image effect is an upper bound. The
other fixes do not touch the money flows (#7, #8, #9, #10 counter, #11, #27 are display or counters), or
only slightly (#1 advertising carry-over, #10 phantom retirements, #12 applicant variety).
