# Production area (seg 7): model notes

Module `ref/produktion.py`. Order in the period run: P7_02c5 (production), P7_5343(k) for k = 1..4
(raw material markets), P7_3e34 (machine park), later P7_7d45 (report section), and P7_9877 (reset)
after the period.

Notation: U = current company record (G_a768[u]), O = previous period record (G_a7b8[u]),
t = machine type 1..4, b = raw material 1..4, q = operating material ("Betriebsstoff", BS) 1..3,
p = product 1..3 (A, B, C), g = worker qualification 1..5, k = raw material market 1..4.

## Record fields identified

Company record (0xcbf bytes):

| Offset | Type | Meaning |
|---|---|---|
| 0x5d8 + k*26 | Longint | ordered quantity of raw material k (decision) |
| 0x5dc + k*26 | Real | raw material stock |
| 0x5e2 + k*26 | Real | raw material consumption of the period (written by P7_02c5) |
| 0x5e8 + k*26 | Longint | delivered quantity (written by P7_5343) |
| 0x5ec + k*26 | Real | price offered per unit (decision) |
| 0x64e + q*12 | Longint | BS purchases (decision) |
| 0x652 + q*12 | Longint | BS stock |
| 0x656 + q*12 | Longint | BS consumption (P7_02c5) |
| 0x676 + p*8 | Longint | product stock (opening stock in the report, from O) |
| 0x67a + p*8 | Longint | planned production quantity (decision) |
| 0x692 + p*4 | Longint | merchandise purchases ("Zugänge an Handelsware"), reset by P7_9877 |
| 0x6a1 + t | byte | number of machines of type t |
| 0x6a9 + t | byte | machines of type t bought this period (decision, reset by P7_9877) |
| 0x6ae..0x6b0 | char | production preference order ('A','B','C') |
| 0x6b1 | byte | maintenance rate [%] |
| 0x6ba + t*4 | Longint | productive capacity of machine type t (sum over machines not bought in the last period) |
| 0x6cc + t*6 | Real | machine utilisation [%] |
| 0x6cd + t | byte | free machine slots (20 - count + worn-out machines) |
| 0x6e6 + p*4 | Longint | realised production quantity |
| 0x6f6 | Real | scrapping/disposal cost: sum of G_9d4c[t] per scrapped machine |
| 0x6fc | Real | investment: machines bought * price |
| 0x70e | Real | sum of the book values of the machines removed this period (0 for life-expired ones, <= 0 for those whose book value ran out) |
| 0x70e + t*30 + g*6 | Real | workers of qualification g assigned to machine type t |
| 0x714 | Real | maintenance cost |
| 0x002 .. 0x5d7 | | machine records (4 types x 20 slots x 19 bytes), see below |
| 0x824 / 0x83c + t*6 | Real | reset to 100 by P7_9877 (other areas' decisions) |
| 0x85a, 0x860 | Real | set to G_a05e*100 and G_a02e*100 by P7_9877 |
| 0x860 + k*6 | Real | deviation of the offered price from the market average price [%] |
| 0x878 + k*6 | Real | market share in the delivered quantity [%] |
| 0x89c, 0x89d | byte | flags reset by P7_9877 |
| 0x988 + g*6 | Real | wage per worker of qualification g (used in the unit cost calculation) |
| 0xa20 + p*6 | Real | reset to 100 by P7_9877 |
| 0xc69 | Real | depreciation of the period (incl. residual value of scrapped machines) |
| 0xcb2 | byte | company bankrupt (price deviation forced to 0) |

Machine record, 19 bytes, type t, slot b (1..20), at U + t*380 + b*19 - 0x18d:
`+0 Real purchase price, +6 Real book value, +12 byte total life, +13 byte remaining life,
+14 Longint capacity, +18 byte flag 'worn out / scrapped'`.

Environment (DS):

| Address | Type | Meaning |
|---|---|---|
| 0x9c56 + p*65 + t*6 | Real | machine time of type t per unit of product p |
| 0x9c6e + p*65 + b*6 | Real | raw material b per unit of product p |
| 0x9d42 + t*18 + q | byte | BS q needed per productive machine of type t |
| 0x9d46 + t*18 | Real | price of a new machine of type t |
| 0x9d4c + t*18 | Longint | cost of scrapping one machine of type t |
| 0x9d50 + t*18 | Longint | capacity of a new machine |
| 0x9d54 + t*18 | byte | lifetime of a new machine (periods) |
| 0x9d7d + k*32 | Real | raw material market volume (supply) |
| 0x9d83 + k*32 | Longint | market volume for the next period |
| 0x9d87 + k*32 | Real | minimum price |
| 0x9d8d + k*32 | Real | average price |
| 0x9d99 + k*32 | Longint | total ordered quantity |
| 0x9e4d + t*10 + g*2 | int | workers of qualification g required per unit of machine type t |

## P7_02c5: production

1. Productive machines per type n_t = machines in O whose total life differs from the remaining life
   (machines bought last period do not produce yet).
2. BS q: need_q = sum_t n_t * BSneed[t,q]; available_q = O.stock_q + U.purchases_q;
   ratio_q = min(1, available/need) (0 if need = 0, which then blocks production);
   consumption_q = min(need, available).
3. Usable share f = min(ratio_1..3, maintenance rate/100). Machine hours M_t = O.capacity_t * f.
4. Personnel limit per type: P_t = min_g (workers[t,g] / required[t,g]) (divisor 1 if required = 0).
   Hours available H_t = Int(min(M_t, P_t)).
5. Raw material available R_b = O.stock_b + O.delivered_b (deliveries of the previous period; this
   period's market runs after production).
6. In preference order, each product p: x = Trunc(min over b of R_b/use[p,b], over t of
   H_t/time[p,t]) + 0.01), not negative, production = min(planned, x); R_b and H_t are reduced by
   the use of this product (constraints with use 0 count as 'planned').
7. Utilisation_t = 100 * (machine hours used) / O.capacity_t; raw material consumption_b =
   sum_p production_p * use[p,b]; maintenance cost = sum over O's machines of
   (price - book value) * 0.01 * rate/100.
8. A full unit cost calculation (personnel cost via U.r[0x988] wages, BS cost with hard-coded BS
   prices 12 / 15 / 18.9, raw material cost with hard-coded prices 10.5 / 9 / 12 / 16.5,
   depreciation price/life, maintenance, cost structure percentages) is computed into locals and
   never used: dead code (probably a removed cost report section; the status text 'Prod.-kosten'
   still appears).
9. Files: `kontroll\pro_N.sim` is rewritten (header, production plan, per product the remaining raw
   material and machine restrictions RO_GR_1..4 / M_GES_1..4, the eight quotients ZS_1..8 and the
   resulting 'Restriktion'); `ex_N.txt` gets the production plan appended (created if missing).
   Side effect: G_3bf8 holds `path+'kontroll\pro_'+N`, G_3cf8 holds N afterwards.

## P7_5343(k): raw material market

- Demand D = sum of orders. If supply V >= D everybody gets the order.
- Otherwise: base allocation Trunc(0.8 V * order/D); a pool of Trunc(0.2 V) is rationed by a score
  Round(price * (1 - PrS/20 - BMS/20)) (not below 0), where PrS = (max/min of this and last period's
  offered price, rounded to 0.01, minus 1, capped 3) / 2 and BMS = the same for the ordered quantity
  (capped 5, 5 if one of them is 0). Ranking: highest score first, equal scores share a rank. Each rank
  gets its open orders (order - base) in full if the pool suffices, otherwise pro rata
  Round(open * pool/open_total); later ranks get nothing once the pool is used up.
- Average price = Round(100 * expenditure / delivered)/100 (minimum price if nothing delivered).
- New market volume = Round(V * factor / 1000) * 1000, max. 10,000,000, factor from the ratio
  average/minimum price: > 2.5: 1.5, >= 1.9: 1.3, >= 1.6: 1.2, >= 1.4: 1.0, >= 1.2: 0.9, else 0.8
  (ratio 3 if the minimum price is 0). It becomes the current volume in P7_9877.
- Per company: price deviation from the average [%] and market share [%] (rounded to 0.01; equal
  shares 100/n if nothing was delivered); a rounding correction puts (100 - sum) on the first
  company with a non-zero share.
- Appends 'KONTROLLAUSGABE ROHSTOFFMARKT k' to every company's pro_N.sim (I/O checked Append).

Oddities: after the status loop only the last company's 0x860/0x878 slots are zeroed (all are
overwritten afterwards anyway). The correction flag (byte at bp-0x5b) is not initialised when the
shares already sum to exactly 100, so whether the (no-op up to rounding) correction runs depends on
stack garbage; the port reads the same stack byte (frame placed like the original), so proctest
matches, but in difftest the port's frame is at a different address.

## P7_3e34: machine park

Per type: machines with remaining life 0 are scrapped (book value to depreciation 0xc69, book value
0); the others are depreciated by price/total life (not in their first period), and scrapped if the
book value drops to 0 or below; remaining life - 1. Scrapped machines cost G_9d4c[t] each (0x6f6)
and are removed (list compacted). New machines (decision 0x6a9+t, capped to 20 per type) are added
with the environment data; investment 0x6fc. Flags, free slots and capacity are recomputed.
The worn-out flag is left from the record copy when a machine keeps a positive book value
(read from U, as in the original).

## P7_7d45 and P7_9877

P7_7d45 appends the 'PRODUKTIONSBEREICH' section to ber_N.txt (skips the company if Append fails).
Quirk: for a type with several machines the separator line after its last machine is printed if
machine type 4 (byte 0x6a5) has machines, not the next type.
P7_9877 copies the new market volumes to the current ones and resets the production-related
decisions of every company to defaults.
