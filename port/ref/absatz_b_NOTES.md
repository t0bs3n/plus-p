# Sales market, part B (segment 4): model notes

Module: `ref/absatz_b.py`. Procedures: P4_c7af (step driver), P4_2bba, P4_2e45, P4_34f0, P4_0282 (+ nested
P4_002f), P4_78a4, P4_996b, P4_9b81, P4_a4ed, P4_b66e (report step), P4_25a9 (bankruptcy step), plus the
seg-2 helpers P2_3478 / P2_3549 (img.dat record read/write). Part A (`absatz_a.py`) supplies P5_0220,
P6_0216, P4_4c73, P4_6e77, P4_7267, P4_74d4.

Indices: u = company 1..nU, p = product 1..3 (A, B, C). Global loop counters G_399f (p, word) and
G_39a1 (u, byte) are real globals and are left at their last values.

## Order inside P4_c7af ("Absatz")

1. open `kontroll\abskontr.pas` (debug text, Rewrite), GetMem two 360-byte arrays
   `G_3997^[u,p]` (image sales) and `G_399b^[u,p]` (a second additive sales component, filled by part A).
2. P4_2bba init: zero G_34d7/G_35c7/G_36b7[u,p], both heap arrays, U+0x6ae[p]; zero per product the
   Reals G_39a3/G_39b5/G_39c7 (+p*6, i.e. arrays at 0x399d/0x39af/0x39c1), G_39d9 (mean price) and the
   Longint G_39eb (market potential); G_39a2 := 0.
3. P5_0220 (A): market potential G_39e7[p] etc.
4. P4_2e45 mean market price.
5. P6_0216 (A).
6. P4_34f0 sales force effect.
7. P4_4c73 (A).
8. P4_0282 image.
9. P4_6e77, P4_7267, P4_74d4 (A).
10. P4_78a4 price-rank allocation of the remaining potential.
11. P4_996b total = price sales + G_399b^ + G_3997^.
12. P4_9b81 restriction by sales staff and stock, cap by availability and plan.
13. P4_a4ed staff cost split into fin.dat.

## Formulas

**Mean price (P4_2e45)** per p: over companies with `dupr/2 <= price <= dupr` (dupr = G_3443[p]):
`avail[u,p] := oldU.L[0x676+p*8] + U.L[0x6e6+p*4] + U.L[0x692+p*4]` (stored G_3897[u,p], stock of the
previous period + production), `q := min(avail, planned U.L[0xa16+p*4])`,
`meanprice[p] = sum(price*q)/sum(q)`; if sum(q) <= 0: `meanprice := G_9fbd[p]` (word, env).
Note: avail is only written for companies inside the price band; for the others G_3897 keeps the old value.

**Sales force (P4_34f0)** per u,p:
* staff mix words U+0xa99/0xa9f/0xaab (+p*2) normalised to percent (Round(x/sum*100)).
* `vf = U.R[0xa71+p*6] / sum_u U.R[0xa71+p*6]` (share of sales expenditure).
* four quality factors (1.0 if the mix meets a threshold, else a penalty):
  - p=1: all three > 0 else 0.6; a>=40 else 0.1; b>=40 else 0.3; c>=10 else 0.3
  - p=2: all three > 0 else 0.6; a>=35 else 0.3; b>=35 else 0.3; c>=20 else 0.3
  - p=3: a,b > 0 else 0.6; a>=15 else 0.3; b>=15 else 0.2; c>=55 else 0.2
  - `fq = (f1+f2+f3+f4)/4`; U.W[0xaa5+p*2] = Round(fq*100), 100 is stored as 99.
* if price > 0: `t = vf * G_399d[p] * (100 - G_9fb7[p]) / 100 * mpot[p] * meanprice[p]`, then
  divided by the price (if price >= dupr) or by dupr/2 (if price < dupr and dupr <> 0):
  `G_35c7[u,p] = Round((t / price_or_halfdupr) * (f1+f2+f3+f4) / 4)` (left unchanged if price <= 0).
* sales effectiveness `U.R[0xa83+p*6] = G_35c7[u,p] * price / U.R[0xa71+p*6]` (0 if no expenditure).
  (G_9fb7+p*2 = env words 0x9fb9.., a percentage: share of the market that reacts on price; the
  complement (100 - x) % is used here for the sales force part, x % in P4_78a4.)

**Image (P4_0282)**
* "Cannes-Rolle" (an award): the first pass compares the mean advertising effectiveness
  (U.R[0xa4a]+0xa50+0xa56)/3 between companies, but its flag is overwritten with 0 afterwards (dead code).
  The award goes to the company with the largest strictly positive `U.W[0xa6f]+0xa71+0xa73` (words
  U+0xa6d+p*2); U+0xa5c := 1 for it, 0 for all others.
* per company the 401-byte record u of `arbdat\img.dat` is loaded, the history arrays are shifted one
  period back, the current values are added and the record is written back (twice: before and after the
  computation). The image index changes by `delta4 = sum of`:
  - cannes: +10 if won now and not last period, +6 if won both, -6 if won last period only;
  - antikon (anticyclical pricing), per product +2/3 if a sticky flag (record byte 4) is set, else -2/3;
    the flag is set when price rose while the economic index fell (old G_a38a[p] > new G_9fab[p]) or
    price fell while it rose. It is never reset (stays 1 forever, saved to img.dat) - apparent bug;
  - price change x = |price/oldprice - 1|*100: if x < 30: `+((15 - 0.8x) - 11)/3`, else the accumulator
    is reset to 0 (bug-like: one big change wipes the other products' contributions);
  - quantity change y (planned quantity vs previous, percent): y < -25: -10/3; -25 < y <= 0:
    `((y+25)*15/25 - 10)/3`; 0 < y < 50: `(5 - y*15/50)/3`; y > 50: -10/3 (y = -25 or 50 exactly: 0);
  - research (record history value r): r < 30000: `(6r/30000 - 6)/3`; 30000..60000: `((r-30000)*3/30000)/3`;
    > 60000: +1;
  - quality (U.W[0xad5+p*2] history): q < 0: `((q+100)*4/100 - 4)/3`, else `(3q/100)/3`;
  - environment (U.W[0xae1+p*2] history): e < 0: `((e+100)*4/100 - 4)/3 - 3` (the -3 is per product),
    else `(3e/100)/3`;
  - staff: value s from the last record of `arbdat\persdat\mustdat\p_gr.dat` (Real at 0x1da+u*6,
    read by nested P4_002f): `3s - 3` (written as (s/2)*6-3);
  - own level: `x = iw_prev + delta_so_far`, clamped to [-100,100]; x < 0: `(x+100)*6/100 - 6`, else
    `3x/100`.
  - delta4 is capped at +15 (no lower cap); new image `iw = 0.61*delta4 + iw_prev`, clamped to
    [-100, 100]; U.W[0xa75] := Round(iw).
* image sales per product (from the lagged realised sales a1..a3 of the three previous periods and the
  image values iw1..iw3): `Round(0.1*(iw3+100)/1000*a3 + 0.1*(iw2+100)/1000/2*a2 + 0.1*(iw1+100)/1000/4*a1)`
  -> G_3997^[u,p] (summed as ((t1+t2)+t3)).

**Price-rank allocation (P4_78a4)** per product:
* sales wish `w = Round(plan * G_9fb7[p]/100)`; if `avail - G_399b^ - G_3997^ < w` then
  `w = Round(avail * G_9fb7[p]/100)`; negative -> 0.
* ranks by price (cheaper = better, equal prices share a rank; pairwise swap pass, not a true sort).
* REPEAT: take the next rank group (smallest rank > last one, rank <= 20); tolerance factor by the price
  of that group's leader: <=30: 1.25, <=60: 1.10, <=90: 1.09, <=120: 1.07, <=170: 1.05, <=220: 1.045,
  <=270: 1.04, <=330: 1.035, <=380: 1.03, <=450: 1.025, else 1.02; worse-ranked companies with
  `price <= leader price * factor` join the group.
  If the remaining potential covers the group's wishes: each gets its wish (0 if price > dupr) and the
  potential is reduced. Otherwise the potential is split:
  `sales = Round(mpot/sum_wish * wish * meanprice_group / price)` (mean price of members with
  price <= dupr, divided by the number of all members) and the potential is set to 0.
  Loop while potential <> 0, not at the worst rank and the group's wish sum <> 0.
* result U.L[0x6ae+p*4], copied to G_37a7[u,p].

**Total (P4_996b)**: `U.L[0x6ae] = Round(price_sales + G_399b^[u,p] + G_3997^[u,p])`.

**Staff restriction (P4_9b81)**: n6 = number of records in `persdat\mu<u>_p<period>.dat` (95 bytes,
read into G_52a3) with byte G_52be (type) = 6 (sales staff) and G_52d9 = 0. If total realised
sales S = U.L[0x6b2]+0x6b6+0x6ba > 0 and n6/S < 5.4e-5 (one sales person per ~18500 units):
`sales = Round(sales*n6/S/5.4e-5)`, and if n6 = 0: `sales = Round(sales*0.05)`. Then
`sales = Round(sales * U.W[0x8fc] / U.W[0x8f0])` (0 if U.W[0x8f0] <= 0), capped by avail G_3897 and by
the planned quantity. Longint overflow in these products raises runtime error 215 (as in the original).

**Staff cost split (P4_a4ed)**: per company sums of the Real G_52b8 by type (4 advertising, 5 R&D,
6 sales, 7 finance) from the same personnel file; advertising staff cost split by U.R[0xa32+p*6] /
total advertising, sales staff by U.R[0xa71+p*6], R&D staff by U.R[0xaad+p*6] (thirds if the total is
0). Written to fin.dat (P2_3abd / P2_3cdf): G_4761+p*6 sales staff, G_4773+p*6 R&D staff,
G_4785+p*6 advertising staff, G_479d finance staff.

**Report (P4_b66e)**: appends the "ABSATZBEREICH" table to `ber_<u>.txt` (or "KONKURS in der n.
Periode." if the previous record has U+0xcb2 set). Sales cost per unit = (advertising + sales
expenditure)/realised quantity.

**Bankruptcy (P4_25a9)**: re-opens abskontr.pas (Append); for companies with U+0xcb2 <> 0 writes
"KONKURS für Unternehmen u" and zeroes per product price, plan, sales, advertising/sales/R&D
expenditure and effectiveness, staff mix words, U+0xae9..0xaf3; image U+0xa75 := 100, Cannes flag := 0.

## Globals / fields identified

| Address | Type | Meaning |
|---|---|---|
| G_3443+p*6 | Real | reference price "dupr" (upper price limit for sales; dupr/2 lower band) |
| G_3897+u*12+p*4 | Longint | available quantity (old stock + production) |
| G_34d7/G_36b7 +u*12+p*4 | Longint | cleared in init (used by part A) |
| G_35c7+u*12+p*4 | Longint | sales generated by the sales force |
| G_37a7+u*12+p*4 | Longint | copy of price-allocated sales |
| G_3997 / G_399b | ^array[1..20,1..3] of Real | image sales / second additive component (element [u,p] at u*18+p*6-0x18) |
| G_399d+p*6, G_39af+p*6, G_39c1+p*6 | Real | market arrays (part A; G_399d used as sales-force market factor) |
| G_39d3+p*6 | Real | mean market price |
| G_39e7+p*4 | Longint | remaining market potential |
| G_39f8 | Text | kontroll\abskontr.pas |
| G_5302 / G_52a3 | file / 95-byte record | personnel file; G_52be type byte, G_52b8 cost Real, G_52d9 flag |
| G_42b6 | file (401) | arbdat\img.dat |
| env G_9fab+p*2 / G_a38a+p*2 | int | economic index current / previous (report "Konjunkturindex") |
| env G_9fb1+p*2 | int | "Externe Effekte" (report) |
| env G_9fb7+p*2 | int | percent of the market reacting on price (P4_78a4), 100-x for sales force |
| env G_9fbd+p*2 | int | default mean price |
| U+0xa02+p*6 | Real | price |
| U+0xa16+p*4 | Longint | planned sales quantity |
| U+0x6ae+p*4 | Longint | realised sales quantity |
| U+0x676+p*8 (old rec), 0x692+p*4, 0x6e6+p*4 | Longint | stock / production components of availability |
| U+0xa32+p*6 / 0xa44+p*6 | Real | advertising expenditure / effectiveness |
| U+0xa71+p*6 / 0xa83+p*6 | Real | sales expenditure / effectiveness |
| U+0xaad+p*6 / 0xabf+p*6 | Real | R&D expenditure / effectiveness |
| U+0xa6d+p*2 | int | Cannes criterion points |
| U+0xa5c | byte | Cannes award flag |
| U+0xa75 | int | image index (-100..100; 100 after bankruptcy) |
| U+0xa99/0xa9f/0xaab +p*2 | int | sales staff mix (three categories, percent after P4_34f0) |
| U+0xaa5+p*2 | int | staff-mix quality percent (max 99) |
| U+0xad5+p*2 / 0xae1+p*2 | int | quality / environment indices (image inputs) |
| U+0x8f0 / 0x8fc | int | 'p_Best' / 'p_mod_bestand' (stock ratio in P4_9b81) |
| U+0xcb2 | byte | bankrupt |

img.dat record (401 bytes, record u-1, local frame offset + 0x1d5): bytes 0..3 Cannes history, byte 4
sticky antikon flag, then Reals at offsets 5+6k: image history iw[1..4] at 0xd7+k*6, sales history
a[k][p], R&D / quality / environment histories (see the shift loops in `_img_company`).

## Oddities

* P4_0282 writes an **uninitialised local** (bp-0x50, the constant 0.1 assigned only later in the loop)
  to abskontr.pas after "iw[1]" for the first company. In the test run it holds 1.10 (stack garbage left
  by an earlier procedure); the port reproduces it because frames use the original stack layout
  (`_frame`, `_near`, `_far`), but this depends on the other ports leaving the same bytes there.
* Antikon flag never reset; price-change accumulator reset by any change >= 30 %; Cannes equality test
  computed and discarded; the per-product -3 in the environment term.
* P4_78a4: if no rank group is found the index of the previous group (or 0) is reused.
* P4_2e45: availability G_3897 only refreshed for companies inside the price band.
* Error paths: a missing personnel file shows a message box and retries / Halts in the original; the port
  raises RunError. P4_b66e skips a company whose report cannot be opened (message box only).
