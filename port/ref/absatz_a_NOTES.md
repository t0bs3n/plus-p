# Sales market, part A (ref/absatz_a.py)

Procedures: P5_0220 (market price / potential), P6_0216 (advertising), P4_4c73 (R&D), P4_6e77 (policy
sales), P4_7267 (image sales off the potential), P4_74d4 (quantity restriction). All are called once per
period by P4_c7af, which opens `arbdat\kontroll\abskontr.pas` (text var DS:39f8) and allocates two 360-byte
heap arrays (G_3997^ image sales, G_399b^ policy sales, Real [u*18+p*6-0x18]).
Indices: u = company 1..n (n = G_a551), p = product 1..3. Global loop counters G_39a1 (byte, u) and
G_399f (word, p) are written as in the original.

## Globals / fields identified

| Address | Type | Meaning |
|---|---|---|
| DS 9c91 | byte | market scenario code (107 / 109 / 103 = small / medium / large market) |
| DS 9fbd+p*2 | int | prohibitive price of product p (200/250/350 in the test game) |
| DS 9fab+p*2 | int | business-cycle index "KonInd" (%) |
| DS 9fb1+p*2 | int | external effect "ExtEff" (% of potential lost) |
| DS 9fb7+p*2 | int | % of market potential that depends on company policy (rest = image part) |
| DS 9fc5/9fdb/9fe1+p*2 | int | % weights of advertising / distribution / R&D in the policy potential |
| DS 9fd5+p*2 | int | duration of the advertising effect (periods) |
| DS 3443+p*6 | Real | market price MPreis[p] (written to `arbdat\absatz`, 30-byte record from DS:3449) |
| DS 39e7+p*4 | longint | market potential M-Pot[p] (successively reduced in P4_6e77/P4_7267) |
| DS 3897+u*12+p*4 | longint | quantity available for sale (stock + production), "MengeRestrikt" |
| DS 39af/399d/39c1+p*6 | Real | shares wg / vg / fueg (advertising / distribution / R&D) of the policy potential |
| DS 39d3+p*6 | Real | factor used with the potential in advertising/R&D sales (set elsewhere) |
| DS 34d7/35c7/36b7+u*12+p*4 | longint | sales from advertising / distribution / R&D |
| DS 3155+u*36 | record | one advertising vintage: Real degr[1..3], Real remaining duration[1..3] |
| DS 316e | string[10] | 'wfile<u>' |
| U 0x692/0x6e6+p*4, Uold 0x676+p*8 | longint | quantities summed to the available quantity (production, ?, previous stock) |
| U 0xa02+p*6 | Real | sales price of company u |
| U 0xa16+p*4 | longint | planned / offered sales quantity |
| U 0xa32+p*6 | Real | advertising budget; U 0xa44+p*6: advertising effect per currency unit ("wwirk") |
| U 0xa5b/a61/a67+p*2 | int | split of the advertising budget over three media (normalised to %) |
| U 0xa6d+p*2 | int | advertising media-mix factor x100 ("Verteilung") |
| U 0xa71+p*6 | Real | distribution budget |
| U 0xaad+p*6 | Real | R&D budget; U 0xabf+p*6: R&D effect per currency unit |
| U 0xad5/adb/ae1+p*2 | int | split of the R&D budget (normalised to %) |
| U 0xaa5+p*2 | int | cumulative R&D mix factor (+ factor*100*100 each period; range-checked) |
| U 0x8f0 / 0x8fc | int | staff capacity: required / available (ratio used as a restriction) |
| U 0xcb2 | byte | company inactive flag (not counted for market size) |
| persdat\mu<u>_p<per>.dat | 95-byte records into DS:52a3 | employees; b[52be] = job code (4 marketing, 5 R&D), b[52d9]=0 active |

## What is computed

* **Demand curve (P5_0220).** Three linear segments q = a + b*price with n_active-scaled coefficients per
  scenario and product; slopes b1 = n*k1/(0.5*prohib), b2 = n*k2/(2.5*prohib), b3 = n*k3/(0.5*prohib).
  gr1 and gr2 are the kink quantities. Companies are ranked by price (equal price = equal rank). Going
  from the cheapest rank up, the offered quantities min(available, planned) are added and the
  willingness to pay at that cumulative quantity is read off the curve. While it exceeds the rank's price,
  that price becomes the market price and the cumulative quantity the potential. Otherwise the potential is
  the curve's quantity at the rank's price (not below the previously reached quantity). With nothing sold,
  the market price is the prohibitive price. Then potential = Round(pot*KonInd/100), then
  Round(pot*(1-ExtEff/100)).
* **Policy shares (P5_0220 tail).** wg/vg/fueg[p] = sum_u budget*(1+weight/100), normalised to sum 1.
* **Advertising (P6_0216).** Effective budget = nominal; if marketing staff/total budget < 3.6e-5 it is cut to
  staff/3.6e-5 proportionally; then times the staff capacity ratio U.8fc/U.8f0. The period instalment is
  degr = 2*A/(D*(D+1)) (sum-of-years digits), this period's effect = degr*D. Earlier vintages in
  `kontroll\wfile<u>` add degr*(remaining duration-1). Sales from advertising =
  share_u * wg[p] * (100-G_9fb7)/100 * M-Pot * G_39d3 / max(price, 0.5*MPreis), times the mean of four
  media-mix factors (0.6..1.0, product-specific thresholds on the % split).
* **R&D (P4_4c73).** It works like advertising but on the previous period's R&D budget, with job code 5 and a
  limit of 1.44e-5, five mix factors (one of them checks %share*budget >= 10000), and the divisor is
  price if price >= MPreis, else 0.5*MPreis.
* **P4_6e77** multiplies the potential by G_9fb7 % and stores werb+vert+fue sales per company in G_399b^.
  **P4_7267** subtracts the image sales (G_3997^) from the potential, floored at 0. **P4_74d4** recomputes the
  available quantity per company/product.

## Oddities in the original (ported faithfully)

* P6_0216, period > 0: when rewriting `wfile<u>`, all old records are written from index G_39a2 (the record
  count), not the loop index. Every carried-over vintage becomes a copy of the newest one, so the
  advertising carry-over is distorted from the second period on.
* P6_0216/P4_4c73: "FD" shows only the last vintage's carry-over.
* P4_4c73: the staff restriction result is immediately overwritten by nominal budget * capacity ratio,
  so the R&D staff limit has no effect. The print "Wirks.Foaufw" always shows company n's value, and
  "FuEPersonal" shows the last company's staff count (an uninitialised local in period 0; the port prints 0).
* P4_4c73: if price <= 0 the R&D sales keep the previous content of G_36b7 (same in P6_0216 for G_34d7).
* U.aa5 grows by up to 10000 per period with an Integer range check: it can raise runtime error 201
  after about 3 periods (rng() in the port).
* P5_0220: if the scenario code is not 103/107/109 the curve coefficients are uninitialised locals.
* I/O-error message boxes (disk full, persdat missing) are replaced by RunError(0) in the port.
