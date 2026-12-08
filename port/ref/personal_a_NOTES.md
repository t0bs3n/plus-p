# Personnel step, part A (P8_9c17 and its non-54de subtree)

Module: `ref/personal_a.py`. All procedures verified with `proctest.py` (see report) and the whole
step with `difftest.py P8_9c17` on the base state (period 2), rm1, rm2, r1/game, and a period-3 copy
of r1/game (year boundary, exercises the retirement branch).

## Files (all in `<path>\persdat\`, 95-byte personnel records unless noted)

| File | Content |
|---|---|
| `MU<u>_P<n>.DAT` | employees of company u in period n |
| `A_P<n>.DAT` | labour market pool (applicants) of period n |
| `MA_P<n>.DAT` | one 840-byte record: labour-market/cost parameters (loaded into G_4dfc) |
| `BEN_U<u>.DAT` | personnel requests of company u (count, qualification, channel) |
| `BES_U<u>.DAT` | persons hired by company u (filled by P8_14ce, consumed by P8_2e99) |
| `BEN_P/A/B.TMP` | requests collected per channel (consultant / advertisement / labour office) |
| `MUSTDAT\MUSTER.DAT` | applicant templates; `MUSTDAT\NAMEN.DAT` text file of names |
| `MUSTDAT\P_GR.DAT` | 0xe3a-byte statistics record appended every period (frame loc_e3c of P8_9c17) |
| `TMP\MU<u>.T1..T4`, `TMP\BESCH\BES_U<u>.T1..T4`, `TMP\BESCH\BEN_U<u>.T1..T4` | working copies for the 4 decision alternatives of the next period |
| `Persdat\sp_temp1` | scratch file of the sort (P8_07bd/P8_03e6) |
| `PBER_<u>.TXT` (text, in data dir) | personnel list per company (P8_02f4) |
| `BER_<u>.TXT` | company result report (P2_11f4) |

## Personnel record (buffer G_52a3; same layout in G_51c4 for the pool, 95 bytes)

| Off | DS | Type | Meaning |
|---|---|---|---|
| 0x00 | 52a3 | int | personnel number (PNR); in BEN records: number of persons requested |
| 0x02 | 52a5 | int | age (increased every 4th period) |
| 0x04 | 52a7 | string[15] | name |
| 0x14 | 52b7 | byte | qualification 0..10 (0..4 production/wage earners, 5..10 salaried) |
| 0x15 | 52b8 | Real | wage per hour (q<=4) or salary (q>=5) |
| 0x1b | 52be | byte | position: 0..3 'Ma 1..4', 4 Marketing, 5 F&E, 6 Vertrieb, 7 Finanz, 8 new |
| 0x1c | 52bf | Real | performance level (Leistungsgrad, LG) |
| 0x22 | 52c5 | int | hours (multiplier of the hourly wage for severance) |
| 0x2c | 52cf | Real | severance / pension payment (set before, computed here if <= 0) |
| 0x33 | 52d6 | byte | 'KÜ': resigned / dismissed (with 0x39: early retirement 'FP') |
| 0x34 | 52d7 | int | period in which the person is gone (2500 = 0x9c4 sentinel) |
| 0x36 | 52d9 | byte | 'QU': qualification measure in progress |
| 0x37 | 52da | byte | promotion (qualification +1) |
| 0x38 | 52db | byte | 'KR': sick |
| 0x39 | 52dc | byte | 'P': retirement |
| 0x3a | 52dd | byte | 'KA': short-time work |
| 0x3b | 52de | int | short-time amount (cleared if no KA); in requests: requesting company |
| 0x3d | 52e0 | byte | 'IT': inhouse training |
| 0x4a | 52ed | Real | cost accumulated this period; in pool/requests: wage*100/LG ('real wage') |
| 0x52 | 52f5 | byte | recruiting channel 0/1/2 (requests) |
| 0x53 | 52f6 | Real | culture/satisfaction index (list shows *100) |
| 0x59 | 52fc | Real | target LG after training (set to 100 when a qualification is passed) |

Pool buffer G_51c4: 51c6 age, 51c8 name, 51d8 q, 51d9 wage offered, 51f7 hired flag, 520e ratio.
Request buffer (BES/BEN, G_5461): 5461 count, 5475 q, 54b3 channel.

## MA_P record (G_4dfc, 840 bytes), Real arrays indexed by qualification 0..10

4dfc qualification cost (q -> q+1), 4e3e downtime of a qualification (periods), 4e80 int notice
period (Kündigungsfrist, periods), 4e96 inhouse training cost, 4ed8 qualification success rate %,
4f1a consultant cost, 4f5c advertisement cost, 4f9e labour office (BFA) cost, 4ff2 (copied to the
environment), 5034 resignation rate %, 5076 sickness rate %, 50b8 tariff hours (q 0..4), 50fa tariff
wage / minimum salary; ints 513c retirement age, 513e early retirement age, 5140 / 5142 labour
potential production / sales (percent).

## Company record fields written

0x89e/0x8aa/0x8b6 int[0..5] persons requested per channel (folded qualification, P8_11bc);
0x8c2/0x8ce/0x8da int[0..5] persons hired per channel; 0x9ac promotions; 0x9b8 qualifications passed
+ inhouse trainings; 0x9c4 resignations/dismissals leaving; 0x9d0 retirements + early retirements;
0x9dc Real recruiting cost; 0x9e2 Real training cost (+ qualification cost); 0x9e8 Real severance +
pension cost; 0x9fa Real total personnel cost = 0x9e8 + 0x9e2 + 0x9ee (+ 0x9dc); 0xa06 head count
(read by P8_3d20). G_3ef6[u]: per-company counters for the progress display.
P8_4de8 copies cost tables into the environment record: 9e8d/9eb1/9ed5 (recruiting costs per
channel), 9ef9 := 100, 9f1d, 9f41 := 1.0, 9f65 qualification cost, 9f89 downtime, folded to q 0..5
(last of q 5..10 wins, i.e. q = 10).

## The step (P8_9c17), in order

1. P8_3016: copy MA_P, A_P, MU<u>_P from n to n+1. P8_54de (part B): wages, performance, statistics.
2. Per company on MU<u>_P<n+1>:
   * every 4th period (when (n+1)/4 is integral) all employees age by one; age >= retirement age ->
     flagged 'P', leaving in n+1; list of the retired and early-retired.
   * qualification (QU) of a person leaving now or not leaving: cost 4dfc[q] booked; passes with
     probability 4ed8[q]% (draw Random(Trunc(100/rate)+1) = 1; rate >= 100 always, 0 never). On
     success q +1, target LG := 100, LG -= Random(20). Promotions raise q, inhouse training sets
     LG := target LG. Sickness and short-time work flags expire.
   * persons leaving in n+1: resignation/dismissal -> LG *= 4/3, back to the pool A_P<n+1>,
     severance = Round(1.5 * wage * hours) (q<=4) or Round(1.5 * salary) (q>=5) unless preset;
     retirement: factor 3; early retirement: factor 3 * 1.1. The record is deleted (P8_0ec3).
   * report: training/qualification/severance/pension cost and counts.
3. Per company, fluctuation draw with RandSeed reset to 0: f = (culture - 1) * 3 + 1 (minus 0.2
   if the wage is below the market, flag from P8_54de; = 1.5 in period 0; clamped 0..1.99); resigns
   if Random(100) < rate5034[q] * 0.8 / 100 * (2 - f) * 100 and no other flag; LG *= 0.75 twice
   (i.e. 0.5625), leaves in n+1+notice[q]. Then the sickness draw (again seed 0):
   Random(100) < rate5076[q]/100 * (2 - f) * 100.
4. P8_2e99: the hired persons in BES_U<u> become part of A_P<n+1> (as hires of the next period).
5. Recruiting cost per company from BEN_U<u> (count * channel cost[q]) into 0x9dc and 0x9fa.
6. P8_14ce: matching of requests and pool (see docstring); P8_2880: new applicants for the pool
   (count per q = Round(pool count * potential/100) + 1 per template, wage and LG +-5 %, age 20..64
   (q >= 9: 41..64), name from NAMEN.DAT).
7. P_GR.DAT statistics record (sick and resignations per company, rates, potentials).
8. P8_399b sorts BES_U, MU<u>_P<n+1>, A_P<n+1> by qualification then LG (descending), renumbers
   the pool; P8_3383 prepares alternative copies; P8_382f deletes MU<u>_P<n-2>; P8_4de8 total
   personnel cost lines and environment tables.
9. Report pages: environment data (training cost, recruiting costs, tariff hours/wages, notice
   periods, retirement ages, labour potential), the personnel list PBER_<u>.TXT, and P8_3d20
   (head counts and unemployment rate of the previous period).

## Oddities (faithfully reproduced)

* Early-retirement counter: `f7a := f78 + 1` instead of `f7a + 1`.
* Fluctuation draw calls Random(100) twice (first value discarded); sickness end draws Random(20)
  and discards it. RandSeed is reset to 0 before the fluctuation and sickness draws of every company.
* After a record is deleted with P8_0ec3, G_52a3 holds the last shifted record, but the remaining
  checks of the same loop iteration still look at it (could process a second person).
* P8_2880 contains a dead branch (`q = 0 and q = 5`). P8_002c calls Randomize (time-based in the
  real game, patched to a constant in the test build), so all new applicants get the same name.
* P8_14ce: the tie list of equally good candidates always contains the best one twice; ties are
  broken by the closest age (only if < 80). If a request never matches (q > 10 or ratio <= -1) and
  its q is 10, the loop would not terminate (P8_1006 leaves 10 unchanged).
* P8_03e6 heap sort is 0-based with children 2i, 2i+1 (root is its own child).
* P8_0265 pads names to 16 characters only when they are shorter than 15.
* P8_9c17 shares its frame with the nested P8_54de: loc_1245 (n+1), loc_10a9 (wage-below-market
  flags), the P_GR record loc_e3c and its file variable loc_ebc must be real frame memory.
