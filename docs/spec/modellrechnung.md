# Modellrechnung (SP2.EXE, menu 907): specification

The Modellrechnung is the player's what-if projection: for one decision alternative (or two, side by
side) it computes the main result figures of the own company for the coming period, using the
alternative's decisions, the state after the last period and a few estimates the player enters
(development factors). Nothing of the result enters the real game: LE1 never reads it. It is a
heavily simplified, single-company copy of LE1's period computation.

Port: `port/sp2ref/modell.py` (memory-faithful, exact Real48), test: `port/sp2modtest.py`
(status at the end of this document). Procedure names below are SP2 addresses (`P<seg>_<off>`).

Notation: `A.x` = field of the computed alternative's record (DS `G_457b + alt*3263`, company record
layout of LE1; offsets below are record offsets, i.e. `A.0xa02` = DS `0x4f7d + alt*3263`).
`R5.x` = record 5 (DS `G_8536`), the unchanged state after the last period (in LE1 terms: `UO`, the
previous-period record). `E.x` = environment of the current period (DS `G_93f5`, LE1 `G_9c91` - 0x89c),
`Eprev` = previous environment (DS `G_97d4`). `F` = the fin.dat record of the company (739 bytes, DS
`G_3c30`; LE1 `G_44cc` - 0x89c). p = product 1..3 (A, B, C), k = raw material 1..4, q = operating
material (Betriebsstoff, BS) 1..3, t = machine type 1..4, g = wage level 1..5 (a0..a4). n = number of
companies (`G_9cb5`), u = own company (`G_9cb3`), N = current period (`G_9cb6`).

---------------------------------------------------------------------------------------------------

## 1. How the player reaches it

* Menu **Datei > Modellrechnung** and **Service > Modellrechnung** (command 907), handler `P1_2ae8`.
* Blocked silently while the personnel window (window #13, `G_437e`) is open (it keeps the personnel
  file open). If a Modellrechnung window (#24, `G_4389`) is already open it is brought to front.
* Step 1: modal dialog **B_MOD_EIN** "Modellrechnung" (object init `P2_288c`, SetupWindow `P2_3226`,
  radio handlers `P2_2f3d`, `P2_308a`, OK handler `P2_3597`). Cancel (id 2) ends everything.
* Step 2: MDI child window "modellwin" (620 x 290; constructor `P4_58e5`, SetupWindow `P4_54b4`,
  paint `P4_4bc7`, close `P4_5beb`). The computation runs in SetupWindow with a progress bar; the
  window then shows the results on 7 (one alternative) or 14 (two alternatives) pages (PgUp/PgDn).

## 2. Dialog B_MOD_EIN "Entwicklungsfaktoren für die Modellrechnung"

All edits accept digits only (TRangeValidator, `P19_3be4`); on OK an out-of-range value gives the
OWL message *"Value is not in the range %ld to %ld."* and the dialog stays open. Values are read with
Val as longint and stored as Real (integers only).

| Control | Label | Target (stored in **alternative 1**'s record) | Range | Max chars | Pre-filled with |
|---|---|---|---|---|---|
| 101..104 | ROHSTOFFMARKT, "Preisentw. für den Rohstoff" 1..4 | `A1.0x824 + k*6` raw material price factor % (DS `G_5a5e`) | 50..150 | 3 | Trunc(current value) |
| 105..108 | "Nachfrageentw. für den Rohstoff" 1..4 | `A1.0x83c + k*6` raw material demand factor % (`G_5a76`) | 50..150 | 3 | Trunc(current) |
| 131 / 132 (radio) | ABSATZBEREICH: "Marktwachstumsfaktor" / "eigene Absatzprognose" | dialog flag (`G_6735` = 1 / 2) | | | 131 |
| 110..112 | "für Produkt" A/B/C (growth mode) | `A1.0xa20 + p*6` market growth factor % (`G_5c5a`) | 50..150 | 3 | Trunc(current) |
| 133..135 | same position (forecast mode) | the forecast quantity, also stored in `A1.0xa20 + p*6` | 0..150000 | 6 | "0" |
| 113 | FINANZBEREICH "- Wertpapierverzinsung" | `A1.0x860` securities interest % p.a. (`G_5a9a`) | 0..100 | 3 | Trunc(current) |
| 114 | "- Forderungsausfall" | `A1.0x85a` bad-debt rate % (`G_5a94`) | 0..100 | 3 | Trunc(current) |
| 126 / 127 (radio) | "eine Alternative" / "zwei Alternativen vergleichen" | `G_6723` = 1 / 2 | | | 126 |
| 116..119 (radio) | first alternative "Alt. 1".."Alt. 4" | `G_6729` | | | Alt. 1 |
| 121..124 (radio) | second alternative (shown only in two-alternative mode) | `G_672f` | | | Alt. 2 (Alt. 1 if the first is not Alt. 1) |

* Switching 131/132 shows either 110..112 or 133..135; the hidden group is reset to "100" (growth)
  resp. "0" (forecast).
* If both alternatives chosen are the same, one alternative is computed (`G_6723` := 1).
* Defaults: after every LE1 period the fields are reset to 100 % (factors) and to environment
  rate * 100 (`0x860` = securities rate, `0x85a` = bad-debt rate, e.g. 4.5 and 0.5). Because the dialog
  shows and stores **Trunc** of the stored value, the defaults become 4 % and **0 %** (bad debts) as
  soon as the dialog is confirmed. The stored values persist for the rest of the period (they are
  saved with the alternatives in `u_<u>_temp.dat`; LE1 only resets them, never uses them).
* Constructor `P4_58e5` (before the computation): in forecast mode the three entered quantities are
  moved to `LG_31ef[p]` (Trunc) and `A1.0xa20[p]` := 100, flag `G_31f2` := 1. Then `P4_56eb` copies
  the factors of alternative 1 (`0x824[k]`, `0x83c[k]`, `0xa20[p]`, `0x860`, `0x85a`) into
  alternatives 2..4, and fin.dat is read (`P11_3eba`).

## 3. Running the computation (`P4_54b4`, `P4_51eb`)

1. The record(s) of the selected alternative(s) are saved to `<path><u>zwisch.mmm` (0xcbf bytes each);
   a 739-byte result buffer is allocated per alternative (`G_4272[alt]`).
2. For each selected alternative (slot 1, 2) `P4_51eb(slot, alt)`:
   1. `cur := G_9fa6[u]` (alternative being edited), `G_9fa6[u] := alt`, `P3_35ca(cur)`: the live
      personnel files (`persdat\MU<u>_P<N>.DAT`, `BES_U<u>.DAT`, `BEN_U<u>.DAT`) are saved as the
      working copies of `cur` (`persdat\TMP\MU<u>.T<cur>`, `TMP\BESCH\BES_U<u>.T<cur>`, `..BEN_U<u>.T<cur>`)
      and the copies of `alt` are loaded into the live files (a missing copy leaves the live file).
   2. `P9_042a` personnel costs (4.1), `P8_0eba` production (4.2), `P7_1d44` raw material markets
      (4.3), `P8_4c14` machines (4.4), `P4_4dc7` copy of the results into the decision fields (4.5),
      `P6_4749` sales (4.6), `P1_3622` finance (4.7; result fin record -> `G_4272[alt]^`).
   3. `G_9fa6[u] := cur`, `P3_35ca(alt)` (live files back to `cur`).
3. Closing the window (`P4_5beb`) reads the computed records back from `zwisch.mmm` and erases it: the
   decisions are unchanged afterwards. **Not undone**: the development factors (section 2) and the
   personnel files (see 5.3).

## 4. The model

### 4.1 Personnel costs (`P9_042a`, helpers `P9_00cb`, `P9_0002`)

Input: the alternative's personnel file (live file if alt = cur, else `TMP\MU<u>.T<alt>`; if it cannot
be opened the step ends) and `persdat\MA_P<N>.DAT` (840-byte parameter record -> `G_4560`; per level
index i (0..4 = a0..a4, 5 = all salaried levels b0..b5, last level wins): channel costs `G_95f1/9615/9639`,
qualification cost `G_96c9`, downtime `G_96ed`; `G_965d` := 100, `G_96a5` := 1).
Four passes over the file (95-byte records, see personal_a_NOTES.md):
1. `A.0x9e2` (training cost) := sum of record field 0x3e (Real).
2. Overtime premium per wage level fixed: a0 125 %, a1 130, a2 130, a3 135, a4 140 -> `A.0x96a + i*6`;
   `A.0x946 + i*6` := overtime hours (field 0x2a) of the **last** employee of that level.
3. Cost per employee (written back into the record, field 0x4a):
   * wage earners (q 0..4): hours * wage; plus, if neither sick (0x38) nor in qualification (0x36),
     overtime hours * wage * premium/100; on short-time work (0x3a): (hours - short-time hours) * wage.
   * salaried (q 5..10): salary.
   Per level: head count `A.0x8e6 + i*2`, mean wage `A.0x8fe + i*6`, mean LG/100 `A.0x922 + i*6`,
   `A.0x8f2 + i*2` := Round(count*100/meanLG); `A.0x91c` / `A.0x940` = mean over the six salaried levels
   of mean salary / mean LG; `A.0x9f4` production wages, `A.0xa00` salaries, `A.0x9ee` total,
   `A.0xa06` head count (records).
4. Leavers next period (leave period field 0x34 = N+1): qualification (QU) -> + qualification cost of
   the level (`MA` cost) into `A.0x9e2`, count `A.0x9b8`; dismissal/resignation (KÜ 0x33) -> severance
   (field 0x2c if > 0, else 1.5 * wage * hours, resp. 1.5 * salary) into `A.0x9e8`, count `A.0x9c4`;
   retirement (0x39) -> pension payment (factor 3 instead of 1.5) into `A.0x9e8`, count `A.0x9d0`;
   promotions (0x37) count `A.0x9ac`, inhouse training (0x3d) count `A.0x9b8`.
   `A.0x9fa` (total personnel cost) = `0x9e8 + 0x9e2 + 0x9ee`.
5. Recruiting: requests from **`persdat\BEN_U<u>.T<alt>`** (sic: the working copies are in
   `persdat\TMP\BESCH\`, so normally nothing is found and recruiting costs are 0): `A.0x9dc` += channel
   cost[q] * count, counts per channel `A.0x8c2/0x8ce/0x8da + i*2`; `A.0x9fa += A.0x9dc`.

Differences to LE1 (P8_54de etc.): no random events, no ageing, no hiring, no labour market; only the
cost bookkeeping of the employees as they are in the file.

### 4.2 Production (`P8_0eba`, `P8_0035`) — copy of LE1 `P7_02c5` on record 5

* Staff minutes per machine type t and level g (`P8_0035`, live personnel file): sum over employees with
  q <= 4, position 0..3 (= type t-1), not sick, not in qualification, of hours*60*LG/100 plus overtime
  minutes (minus short-time minutes on short-time work) -> `A.0x70e + t*30 + g*6`.
* Productive machines per type: machines of `R5`'s list whose total life <> remaining life (i.e. not
  bought in the last period).
* BS need[q] = sum_t productive[t] * `E.0xb1 + t*18 + q` (bytes); available = `R5.0x652[q]` +
  purchase `A.0x64e[q]`; ratio = min(1, avail/need) (0 if need = 0, which then stops production);
  consumption `A.0x656[q]` = min(avail, need).
* Limit = min(smallest BS ratio, maintenance rate `A.0x6b1`/100). Machine hours KMG[t] =
  `R5.0x6ba[t]` (capacity) * limit. Staff limit PMG[t] = min_g minutes[t,g] / `E.0x1bc + t*10 + g*2`
  (divisor 1 if 0). Usable hours M[t] = Int(min(KMG, PMG)).
* Raw materials available = `R5.0x5dc[k]` (stock) + `R5.0x5e8[k]` (last period's order, delivered now).
* Products in preference order (`A.0x6ae..0x6b0`, 'A'/'B'/other): realised `A.0x81a + c*4` =
  min(plan `A.0x67a + c*8`, max(0, Trunc(min(raw[k]/use_k, M[t]/time_t) + 0.01))) (a ratio with zero
  usage counts as the plan); raw materials and machine hours are then reduced.
* Results: utilisation `A.0x7e8 + t*6` = sum_p time*realised*100/capacity; maintenance cost `A.0x714` =
  sum over all `R5` machines of (price - book value) * 0.01 * maintenance rate/100; raw material
  consumption `A.0x800 + k*6`; BS consumption `A.0x6fe + q*4`.
* Writes the control file `kontroll\mod_<u>.mod` (Rewrite): sections I..VI (production quantities and
  restrictions, machines, staff minutes and limits, BS, raw materials, costs).

### 4.3 Raw material markets (`P7_1d44`, `P7_011b(k)`)

Reads record N of `greennam.<u>` (market statistics, 0x2a84 bytes) into the buffer `G_3b26^` (if the
file cannot be opened the original retries forever). For k = 1..4:
* Other companies c: quantity = Round(last order `0x1a18 + c*56 + k*14` * demand factor/100), price =
  last offered price `0x1a0e..` * price factor/100 * (1 - |demand factor-100|/2000 - |price factor-100|/2000)
  (>= 0). Own company: order `A.0x5d8[k]` and price `A.0x5ec[k]`.
* Total demand L = Round(sum quantities); volume V = `E.0xec + k*32`.
* V >= L: own expected delivery `A.0x7da + k*4` = own order.
* V < L: own price is penalised for fluctuation against the last period (`R5.0x5ec`, `R5.0x5d8`):
  PRS = min(3, Round(100*max/min)/100 - 1) for the price, BMS = min(5, same for the quantity; 5 if the
  smaller is 0); price *= (1 - PRS/20 - BMS/20) (>= 0). Then
  * with market research (`A.0x89c` <> 0): all companies are ranked by Round(price) (equal values share
    a rank); ranks are served in order, fully while the rest suffices, else proportionally
    (Round(order * rest/sum)).
  * without: delivery = Round(order * V/L * own price / (Eprev average price `0xfc + k*32` *
    price factor/100)) (10 if that price is 0), capped at the order.
* Appends "KONTROLLAUSGABE ROHSTOFFMARKT k" to the .mod file.

Differences to LE1 (`P7_5343`): no 80 % pro-rata share, other companies' data are last period's, no
market volume update.

### 4.4 Machines (`P8_4c14`) — simplified LE1 `P7_3e34`

Over `R5`'s machine list: depreciation `A.0xc69` = price/total life (0 for machines bought last period,
the whole book value for machines with remaining life 0); machines flagged for scrapping in the
alternative (machine record +18 = 1): scrap cost `E.0xbb + t*18` (longint) each -> `A.0x6f6`, their book
value -> `A.0x70e`; capacity of the others -> `A.0x7ca + t*4`. Machines at the end `A.0x6a5 + t` =
count + bought `A.0x6a9 + t` - scrapped, capped at 20 (the excess is cut from the purchase);
investment `A.0x6fc` = sum purchased * price `E.0xb5 + t*18`; machine assets `A.0x896` = book value
of the remaining machines + investment. Appends "MODELLRECHNUNG MASCHINELLE ANLAGEN" to the .mod file.

### 4.5 Copy (`P4_4dc7`)

`A.0x6e6[p]` := realised production, `A.0x5e2[k]` := raw material consumption, `A.0x5e8[k]` :=
expected delivery, `A.0x656[q]` := BS consumption (these are the fields LE1's finance reads).

### 4.6 Sales (`P6_4749`) — own model, not LE1's market

Creates `kontroll\mod<u>.kon` (Rewrite, then appended by each step).
1. Base demand per product (`P6_07c4`): demand curve with three linear segments, scaled with n and the
   market size (`E.0x00` byte 'k'/'m'/'g'), prohibitive price P = `E.0x32c + p*2`:
   `s1 = n*(-a)/(0.5*P)`, `s2 = n*(-b)/(2.5*P)`, `s3 = s1`; intercepts `n*a`, `n*c`, `n*d`, with
   (a, b, c, d) = A: k (70000, 50000, 47000, 140000), m (140000, 100000, 100000, 280000), g (210000,
   150000, 160000, 420000); B: k (30000, 20000, 18000, 60000), m (60000, 40000, 40000, 120000), g (90000,
   60000, 65000, 180000); C: k (13000, 9000, 6500, 26000), m (26000, 18000, 14000, 52000), g (39000,
   27000, 32000, 78000). Break points Gr1/Gr2 = Round of the segment intersections. The quantity at the
   own price `A.0xa02[p]` on the matching segment (>= 0), / n, * market price of the last period (file
   `arbdat\absatz`, LE1's MPreis) / own price, * growth factor `A.0xa20[p]`/100 (each step Round).
   (Unknown size byte: uninitialised locals in the original.)
2. Bonuses: advertising `Round(wwirk*adv/oldadv*adv/price)` with `adv = A.0xa32`, `oldadv = R5.0xa32`,
   `wwirk = R5.0xa44` (if oldadv = 0: `Round(wwirk*adv/price)`, and `Round(adv/price)` if that is 0);
   sales force the same with `0xa71`/`0xa83`; R&D `Round(R5.0xabf * R5.0xaad / price)` (last period's
   R&D budget only; fallback `Round(R5.0xaad/price)`); image `Round(R5.0xa75/1000 * R5.0x6ae[p])` (last
   sales). All 0 for price 0.
3. Planned sales `A.0x6ae[p]` = base + bonuses; **own forecast** mode: the forecast replaces it and is
   also written to the sales wish `A.0xa16[p]`.
4. Sales staff (position 6, from the alternative's personnel file): if total planned > 0 and
   staff/total < 0.00009 (one sales employee per 11 111 units), every product is scaled down to
   Round(plan*staff/total/0.00009). With no sales staff all sales become 0 (the intended 5 % fallback
   multiplies the already zeroed value).
5. Planned sales <= stock `R5.0x676[p]` + realised production + merchandise `A.0x692[p]`, and <= the
   sales wish `A.0xa16[p]` (the player's planned sales).

### 4.7 Finance (`P1_3622`, `P6_3be7`, `P5_0042` .. `P5_5b84`) — copy of LE1 kasse.pas (finanz.py)

`G_9ed0` := alternative, `G_9f20` := record 5, fin.dat record u -> `F` (`G_3c30`). Market research
costs `A.0xae9` := `E.0x358` if `A.0x89c`, `A.0xaef` := `E.0x35e` if `A.0x89d` (else 0). Then:
* `P6_3be7` salaries of marketing (position 4), R&D (5), sales (6), administration (7) from the
  personnel file; the first three are allocated to the products in proportion to the budgets
  (marketing by `0xa32`, R&D by `0xaad`, sales by `0xa71`; thirds if the budgets are 0) -> `F.0x2b9` / `F.0x2a7` / `F.0x295` `+ p*6`, administration -> `F.0x2d1`.
* `P5_0042` credits, `P5_0508` deposits/securities, `P5_0e06` raw materials, `P5_1354` BS (quantity
  discount 2/3.5/5 % from 500/1000/1500), `P5_1a73` unit costs, `P5_3297` products (sales capped by
  stock), `P5_3a9d` payables, `P5_3d2a` receivables, `P5_40c6` cash, `P5_44a1` profit and loss, tax,
  overdraft, `P5_5903` credit limit, `P5_5b84` balance sheet: as LE1 steps 1-4, 6-12, 14 of
  finanz_NOTES.md (same formulas, same order), with these differences:
  * no special payment (sonderz.dat), no rented storage step (`A.0x71a` keeps last period's value),
    no bankruptcy (the credit limit only sets `A.0xcb1`; `P5_4ed4` is empty), no key figures, market
    shares or interest rate update, no kasse.pas output;
  * securities interest = `A.0xb2b * A.0x860/400` per quarter (player's rate; outside 0..100 reset to
    `E.0x39d`*100); bad debts `A.0xca5` = turnover * `A.0x85a`/100 (if 0..100, else `E.0x3cd`);
  * unit distribution costs are divided by the planned sales `A.0x6ae[p]` (LE1: sales capped by stock);
  * balance check: if |assets - liabilities| >= 1 DM the difference is added to the overdraft and the
    message "Bilanzungleichgewicht Aktiv - Passiv war <x>" is written to `<path>moje<u>.pas`.
* The resulting fin record (739 bytes) is copied to `G_4272[alt]^`; fin.dat is read again.

## 5. Outputs

### 5.1 Result window (pages; one alternative: two panels per page, two alternatives: the same panel of
both side by side; values in DM, TDM = thousands with one decimal)

| Panel | Content (source) |
|---|---|
| 1 PRODUKTIONSDATEN | per product: opening stock `R5.0x676`, merchandise `A.0x692`, planned production `A.0x67a`, realised production `A.0x81a` |
| 2 MASCHINENBESTAND | per type: machines `R5.0x6a1` and capacity `R5.0x6ba` (before purchases/scrapping), maintenance rate `A.0x6b1`, utilisation `A.0x7e8[t]` % |
| 3 ROHSTOFFMARKT / ROHSTOFFDATEN | per k: offered price `A.0x5ec`, order `A.0x5d8`, expected delivery `A.0x7da`; deliveries in `R5.0x5e8`, consumption `A.0x800`, closing stock `R5.0x5dc + R5.0x5e8 - consumption` |
| 4 BETRIEBSSTOFFE | per q: opening stock `R5.0x652`, purchase `A.0x64e`, consumption `A.0x6fe`, closing stock |
| 5 Absatz | per product: forecast stock (stock+production+merchandise), planned sales `A.0xa16`, forecast sales `A.0x6ae`, price `A.0xa02` |
| 6 Absatz | advertising, sales and R&D budgets (TDM) |
| 7/8 AKTIVA / PASSIVA | balance sheet from the result fin record (machines, financial assets long/medium, raw materials, BS, products, receivables, cash incl. overnight, securities, cash; capital, reserves, loss carried forward or profit, bank debts, payables, overdraft if > 0) |
| 9/10 GEWINN- u. VERLUSTRECHNUNG | turnover (per product), stock change (per product), materials, personnel, depreciation, other costs, interest income/expense, ordinary result, extraordinary (bad debts), profit before tax, retained profit |
| 11-13 Kalkulation (A, B, C) | material cost + overhead, production cost + overhead, manufacturing cost, distribution, administration, full cost per unit |
| 14 Lagerraum | volumes * stocks; storage need and size and rent from fin.dat / the record (last period, not recomputed) |

### 5.2 Files

| File | Written by | Content |
|---|---|---|
| `arbdat\kontroll\mod_<u>.mod` | `P8_0eba` (Rewrite), `P7_011b`, `P8_4c14` (Append) | production / raw material market / machine control output of the last alternative computed |
| `arbdat\kontroll\mod<u>.kon` | `P6_4749` (Rewrite) and the sales/finance steps (Append) | sales and personnel-allocation control output |
| `arbdat\<u>zwisch.mmm` | `P4_54b4` / `P4_5beb` | temporary backup of the computed alternatives (erased on close) |
| `arbdat\moje<u>.pas` | `P5_5b84` | only on a balance-sheet imbalance |

### 5.3 Side effects that remain

* Development factors in all four alternatives (section 2).
* Personnel files: `TMP\MU<u>.T<cur>` (and BES/BEN copies) := live files; the live file gets the cost
  field 0x4a of every employee when the alternative being edited is computed.

## 6. Verification

`python3 -I port/sp2modtest.py full --cfg all` bootstraps SP2 in the emulator (`sp2emu.sp2`, plus the
start-up GetMem of the greenname buffer `P11_3e42` and the per-alternative personnel working copies that
LE1 writes at period end), applies the dialog result, then runs the original (window setup + `P4_51eb`
per alternative, progress bar patched out) and the port on identical snapshots and compares DS, heap
(result buffers) and all files byte for byte: **30/30 configurations identical** (both companies, period
2 and 3 states, one/two alternatives, factor extremes, own forecast incl. 0, market sizes k/m/g, prices
in all curve segments and 0, raw material shortage with and without market research, machine cap 20,
scrapping, mutated personnel files with all flags, recruiting requests, no sales staff, balance
imbalance). `proc <name> --hit N` tests each procedure separately (all OK, hits 1 and 2).
Not verified against the original: `P4_5beb` (restore on close, trivial file read) and the dialog/
constructor logic, which the test reproduces on the emulator memory (`dialog`, `emu_window_setup`) and
the port implements as `window_setup`.
