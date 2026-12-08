# Personnel, part B: notes (P8_54de, P8_4c50, P8_3ffb, P8_10ab, P2_19cb, P2_12fa)

## Personnel record (95 bytes; buffer G_52a3, files persdat\MU<u>_P<n>.DAT, A_P<n>.DAT, MUSTDAT\MUSTER.DAT)
Offsets as DS address (record offset = addr - 0x52a3):

| DS | rec | type | meaning (inferred) |
|---|---|---|---|
| 52a5 | 02 | word | id / period number compared with G_513c (severance rule in P8_3ffb) |
| 52b7 | 14 | shortint | qualification: 0..4 = a0..a4 (production), 5..10 = b0..b5 (sales/admin) |
| 52b8 | 15 | Real | hourly wage (production) or salary (admin) |
| 52be | 1b | shortint | department: 0..3 = product line (production); 4..7 = Marketing, FuE, Vertrieb, Verwaltung; 8 = labour market |
| 52bf | 1c | Real | Leistungsgrad (performance level, %) |
| 52c5 | 22 | word | contractual hours per period |
| 52c7 | 24 | Real | overtime pay in % of the wage (fixed 125..140 for a0..a4 in P8_54de step 4) |
| 52cd | 2a | word | overtime hours |
| 52cf | 2c | Real | severance / leaving cost |
| 52d6 | 33 | byte | leaving flag, 52d7 word = period of leaving (compared with G_4e7e[q]+period) |
| 52d9 | 36 | byte | in training (no production minutes, training cost from ma_p table) |
| 52da | 37 | byte | excluded from labour-market floor/cap |
| 52db | 38 | byte | not productive (no minutes, no overtime) |
| 52dc | 39 | byte | dismissal flag (1 = with premium 1.1) |
| 52dd | 3a | byte | Kurzarbeit (short-time work); 52de word = hours lost |
| 52e0 | 3d | byte | extra cost flag; 52e1 Real = extra cost |
| 52ed | 4a | Real | wage cost of this period (computed) |
| 52f6 | 53 | Real | training factor; LG := ((f6-1)/3+1)*LG, capped at MAXLG (G_4096, config.pp) |

## What is computed
* **Step 1 (per company)**: production working minutes per product line d (0..3) and qualification a0..a4:
  `U[0x70e + (d+1)*30 + (q+1)*6] += (hours*60*LG/100) - (shorthours*60*LG/100)` (Kurzarbeit) or
  `+ (hours*60*LG/100) + (overtime*60*LG/100)`; only persons not in training and productive.
  Admin persons: salary sums per qualification. `ff80[u]` = mean LG. `U[0x7aa] := 0`. `G_3f1e[u]` = head count.
* **P8_4c50 / P8_3ffb**: for each qualification code c (index c+1) sum wages (production: (hours-shorthours)*wage),
  paid hours, overtime cost `overtime*wage*premium*0.01`, training cost (ma_p table G_4df6[c]),
  extra cost, hiring/firing cost from bes_u (G_4f14/4f56/4f98 by kind 0/1/2), severance (G_52cf, x1.1 for kind 1 before
  G_513c). `U[0x988 + q*6]` (q = 1..5, a0..a4) = total personnel cost per paid minute.
* **Step 3**: in MU<u>_P<n+1>: extra cost summed into `U[0x9e2]` and reset; training raises LG
  (factor `(f6-1)/3+1`, f6 <= 0 counts as 0), LG capped at MAXLG; averages of f6 and LG (parent frame).
  Calls P9_186d (finance) when period > 0, and re-reads config.pp (P1_374e) per company.
* **Step 4**: for a0..a4 the overtime premium (52c7) is fixed to 125 / 130 / 130 / 135 / 140 %, stored in
  `U[0x96a + q*6]`, overtime hours in `U[0x946 + q*6]`. In MU<u>_P<n+1>, A_P<n+1>, MUSTER.DAT the wage is raised
  to the labour-market floor G_50fa[q] and the hours capped at G_50b8[q].
* **Step 5**: labour market (A_P<n>): average wage (initialised to 1e-6) and average LG (initialised to 1e-5) per qualification,
  `G_9e81[0..5]` = counts per mapped qualification (b0..b5 pooled to 5), ratio `LG*100/wage` per qualification.
* **Step 6 (per company)**: wage cost per person = hours*wage + overtime*wage*premium/100 (Kurzarbeit: (hours-short)*wage);
  admin: salary. Company fields: `0x9f4` production wage costs, `0xa00` admin salaries, `0x9ee` total,
  `0xa06` head count, `0x8e6+q*2` head count per mapped qualification, `0x8fe+q*6` average wage,
  `0x922+q*6` average LG (LG 0 replaced by 1e-4 afterwards for the comparison), `0x8f2+q*2` = Round(count*100/avgLG) , `0x91c`/`0x940` = mean over b0..b5 of average
  salary / average LG. Byte flag `ef57[u*11+q]` = wage level lower than market (market LG*100/wage > own wage/LG).
  Report table "Lohn-/Gehaltskosten pro Qualifikationsstufe" into BER_u.TXT.
* **P2_19cb (per company)**: target staffing per department (P2_12fa: marketing/R&D/sales budgets
  sum(U[0xa38..]), sum(U[0xab3..]), sum(U[0xa77..]) / 20000, administration = headcount div 20 + 1, distributed over
  b0..b4 with weights 1,1,3,2,1 of 8) vs actual head count; LG per department = mean of actual/target (empty target
  counts 1, total at least 1); fifth value = mean LG of all admin staff; overall = mean of the five.
  `U[0x8fc]` = Round(sum(LG/100 of admin staff) * overall) = equivalent number of 100 % admin staff.

## Oddities
* P8_3ffb: if bes_u<u>.dat cannot be opened, only record 11 (the stale loop counter) gets its cost field cleared.
* P8_3ffb: the qualification index byte (parent bp-0x2d7) keeps its previous value for codes outside 0..10.
* P8_54de step 6: `if count <> 0 then if count = 0 then count := -1` is dead code.
* P8_54de step 4: the MUSTER.DAT branch builds an unused string (period+1) first.
* Section 1 overflows ({$Q+}, runtime error 215) when hours*60 > 32767 (hours > 546).
* The P_GR.DAT file variable lives in P8_9c17's frame; the port writes its FileRec mode/recsize/name like the RTL,
  but the DOS handle word cannot be reproduced (emulator handle counter).
