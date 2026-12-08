# abschluss: annual accounts, statistics and reports (end of period)

Module `ref/abschluss.py`. Every procedure is tested OK, identical with proctest and difftest
(see the final report). Field meanings below come from the report labels printed next to them,
so they are reliable where a label exists and marked (?) where they are inferred.

## Sequence (steps in the period run)

| step | what |
|---|---|
| P15_30cc | append one market statistics record to `greenname` (0x2a84 bytes) |
| P15_47a1 | copy `greennam` to `greennam.0` .. `greennam.<nU>` (one copy per viewer, index 0 = game master) |
| P1_3115 | bankrupt companies: staff file of next period `PERSDAT\MU<u>_P<t+1>.DAT` is cut to 10 placeholder records named `KONKURS`, the other staff are appended to the labour pool `PERSDAT\A_P<t+1>.DAT` (P1_2fdb) |
| P2_0720 | bankrupt companies: purchase/order/production decision fields are cleared, raw material price offers reset to the market price |
| P18_2c51 | (per bankrupt company) set its byte in `working.dat` to 3 |
| P3_7b94 | report `ber_<u>.txt`: annual accounts (P3_1240) + stock report (P3_53d2), or, if bankrupt, the bankruptcy report (P3_74ae) which **rewrites** the file; then appends the cash report `<u>kasse.pas` and deletes it (not for bankrupt companies: their kasse.pas stays) |
| P2_0a5d | append the personnel report `PBER_<u>.TXT` to `BER_<u>.TXT`, delete it (stops at the first missing PBER file) |
| P5_3717 | `sonderz.dat` reset to 20 zero Reals (special payments are used once) |
| P20_018b | FreeMem of the company records |
| P20_10fb | next period's decision file `u_<u>_temp.dat`: 4 alternatives (copies of the final record with bytes 0x6aa..0x6ad and longints 0x696/0x69a/0x69e cleared) + 1 unchanged copy |
| P20_0b2b | environment: env.tmp record 1 appended to `env.edt` (history), copied to the "previous" environment, env.tmp rewritten |
| P2_3d9d | `fin.dat` archived as `fin\fin<t>.dat` |
| P1_359d | `fin\end_um.dat`: per company the word of `fin\ums<u>_<alt>.idt` of the chosen alternative; all `ums*_*.idt` deleted |

## Annual accounts (P3_1240), text of ber_<u>.txt

Values come from the fin.dat statistics record (P2_3abd loads record u into G_44cc = current,
record nU+u into G_47af = previous; both 739 bytes, same layout, so `G_47af + d` is the previous
value of `G_44cc + d`) and from the company records (current U, previous UO).

Balance sheet "ERÖFFNUNGSBILANZ zum Anfang der t+1. Periode", columns 1.1.(t+1) and 1.1.t:

| item | current | previous |
|---|---|---|
| Maschinenbestand Typ 1..4 | G_4611 + 6k | G_48f4 + 6k |
| Sachanlagen | G_4629 | G_490c |
| langfristige / mittelfristige Finanzanlagen | U.0xb0d / U.0xb07 | UO |
| Finanzanlagen | G_462f | G_4912 |
| ANLAGEVERMÖGEN | G_4629 + G_462f | same, previous |
| Rohstoffe 1..4, Betriebsstoffe 1..3, Fertigerzeugnisse A..C, Handelsware 1..3 | U.0xb3d.., 0xb55.., 0xb67.., 0xbaf.. (6-byte steps) | UO |
| Vorratsvermögen | G_4635 + G_463b + G_4641 | G_4918.. |
| Ford. aus Lief. u. Leist. | G_4647 | G_492a |
| Guthaben, Wertpapiere, Kassenbestand | U.0xb01, U.0xb13, U.0xbd9 | UO |
| Flüssige Mittel | G_464d | G_4930 |
| UMLAUFVERMÖGEN | U.0xbd3 + Vorrat + G_464d | UO.0xbd3 + .. |
| Bilanzsumme | G_4653 | G_4936 |
| Gezeichnetes Kapital, Gewinnrücklagen | G_4659, G_465f | G_493c, G_4942 |
| Gewinn | U.0xcb3 | UO.0xcb3 |
| Verlustvortrag | G_4665 | G_4948 |
| Eigenkapital | U.0xbeb + U.0xbf1 + U.0xcb3 - G_4665 | UO.0xbeb + UO.0xbf1 + **U**.0xcb3 - G_4948 |
| lang-/mittelfristige Kredite, Überbrückungskredit | G_466b, G_4671, G_4677 | G_494e.. |
| Verbindl. aus L.u.L. | U.0xbfd | UO |
| Verbindlichkeiten, Bilanzsumme Passiva | G_467d, G_4683 | G_4960, G_4966 |

Profit and loss account (Gesamtkostenverfahren), period t:
1. Umsatzerlöse: sales quantity U.L[0x6ae+4p] * realised price U.r[0xa02+6p]; sum G_468f.
2. Bestandsänderung Fertigerzeugnisse: U.0xb79+6p - U.0xc6f+6p (value new - value old?); sum G_4695.
3. Skontoertrag G_469b.
4. Materialaufwand: raw materials U.0xc2d+6k (k=1..4), operating materials U.0xc4b+6k, trade goods U.0xbbb+6k; sum G_46a1.
5. Personalaufwand: recruiting U.0x9dc, training U.0x9e2, dismissal U.0x9e8, administration U.0xa00, production staff U.0x9f4; sum G_46a7.
6. Abschreibungen G_46ad.
7. sonstiger Aufwand: scrapping U.0x6f6, storage U.0x71a, maintenance U.0x714, market research U.0xae9, per product communication U.0xa32+6p, product policy U.0xaad+6p, distribution U.0xa71+6p, cash discount U.0xc8d; sum G_46b3.
8./9. interest income U.0xc87, interest expense U.0xc81.
10. Ergebnis der gewöhnlichen Geschäftstätigkeit = U.0xbf7 + U.0xca5.
11. außerordentlicher Aufwand (bad debts) = U.0xca5 + Sonderzahlung(u) (sonderz.dat entry u); Sonderzahlung printed separately when non-zero.
Jahresüberschuss U.0xbf7.

Tax with loss carry-forward (V = U.0xbdf current, V' = UO.0xbdf previous, J = U.0xbf7, s = tax rate G_9ff5 in the environment):
```
if V' = V: tax = (V = 0) ? J*s : 0
if V' > V:
    if V > 0: V := V' - V; tax = 0
    else:     V := V'; if J > V': tax = (J - V')*s      (else tax stays UNINITIALISED)
if V' < V: V := 0; tax = 0
printed: Verlustvortrag V, zu versteuerndes Einkommen J - V, Steuern tax, Bilanzgewinn J - V - tax
```
V is kept in the global G_2dc4 (G_2dca = V'); the tax is only printed, never stored.

Unit cost sheet (only if the sum of the unit costs G_46ef+G_46f5+G_46fb is non-zero): material
direct cost G_46fb+6p, material overhead rate G_474f, production direct cost G_470d+6p, production
overhead rate G_4755, Herstellkosten G_46d7+6p, distribution (G_471f+6p)*(1+G_4761), administration
rate G_475b applied to Herstellkosten, Selbstkosten G_46e9+6p.

## Stock report (P3_53d2)
Production U.L[0x6e6+4p]; storage space: m² per unit of product p env 0x9c8c+65p times stock
U.L[0x676+8p]; operating materials env 0x9e29+6k times the total stock (sum of U.L[0x65e/0x66a/0x676]);
raw materials env 0x9d93+32k times U.r[0x5dc+26k]; demand G_47a9, own warehouse G_47a3; rented space
G_47a9-G_47a3 at env 0x9e53 per m² when storage cost U.0x71a > 0. Raw material k: old stock, delivery
UO.L[0x5e8+26k] at old offer price UO.r[0x5ec+26k], consumption U.r[0x5e2+26k], value U.r[0xc2d+6k],
new order U.L[0x5d8+26k], new offer price U.r[0x5ec+26k]. Operating material k: order U.L[0x64e+12k]
at price env 0x9e17+6k, consumption U.L[0x656+12k], stock U.L[0x652+12k], value U.r[0xb4f+6k], average
price G_44f0+6k. Finished goods p: stock U.L[0x676+8p], value U.r[0xb61+6p], production value U.r[0xb73+6p],
trade goods ordered U.L[0x692+4p] at env 0x9e3b+6p, outflow U.L[0xb87+4p] value U.r[0xc69+6p], planned
production U.L[0x67a+8p], average price G_44c6+6p, realised price U.r[0xa02+6p], desired sales
U.L[0xa16+4p], sales U.L[0x6ae+4p].

## Company record fields used (offset, type: meaning)
0xcb1 b: credit line exceeded (two periods in a row -> illiquidity bankruptcy text);
0xcb2 b: bankrupt; 0xbd9 R: cash; 0xbdf R: loss carry-forward; 0xbf7 R: annual net income;
0xca5 R: extraordinary expense (bad debts); 0xcb3 R: profit; 0xbeb/0xbf1 R: equity components;
0xbfd R: trade payables; 0xb01 R: deposits; 0xb07/0xb0d R: medium/long-term financial assets;
0xb13 R: one-period securities; 0xbd3 R: (?) receivables; 0x6ae+4p L: sales quantity;
0xa02+6p R: realised price; 0xa32/0xa71/0xaad+6p R: marketing expenses (communication /
distribution / product policy); 0xa5b.. w: marketing percentages (copied to greenname as % of the
expense); 0x8e6..0x8f0 w: six integer indicators (?) copied to greenname; 0x9fa R: (?).
Raw material block k=1..4 at 0x5d8+26k: L order, R stock, R consumption, L delivery, R price offer.

## Globals
G_2dd7 b: company loop counter of the report; G_2dd6 b: product loop counter in P3_53d2;
G_2dee string: company number; G_2fee string: report file name; G_2eee: report text file;
G_44ca/G_44cb/G_44c9 b: loop counters company/product/k of the greenname code;
G_43c2 ^: greenname record buffer (0x2a84 bytes); G_4342: greenname file;
G_52a3: personnel record (95 bytes; +4 name string[15], +0x14 b, +0x15 R, +0x22 w);
G_5223 / G_5302: A_P / MU files; G_a54f w: company loop counter of P1_3115;
G_5ad6/G_6795: company record buffers of P20_10fb; G_9b91: company number string.
greenname record (per company u, product p): -0x18+18u+6p realised price, 0x150 sales quantity,
0x858/0xf60/0x2b8 marketing expenses (communication/distribution/product policy) with derived shares
at 0x9c0/0xb28/0xc90/0xdf8, 0x10c8/0x1230/0x1398/0x1500, 0x420/0x588/0x6f0; 0x2a06+6u revenue;
0x1ea4+12u+4p production; 0x2364/0x24cc fin.dat values 0x46e9+6p (Selbstkosten), 0x45ce+6p;
0x2646..0x289e fin.dat totals; 0x2916 reserves + Herstellkosten(1) - loss carry-forward (as coded);
0x298e net income - G_46d1; 0x1a0e+56u+14k raw material price/delivery/order; 0x1f86/0x2166 U.0x878/0x860
blocks; 0x235e+6k environment raw material prices.

## Oddities
* **Uninitialised tax** in P3_1240: when the previous loss carry-forward exceeds the current one,
  the current one is <= 0 and J <= V', the report prints the local `Steuern` without setting it
  (stale stack contents: in practice the value of an earlier call). The port keeps that local in a
  frame at the original stack position (bp = P3_7b94's bp - 0x311), and reproduces the original
  byte for byte in the direct test and in the step test (verified by forcing the path).
* Eigenkapital "previous" column adds the *current* profit U.0xcb3 instead of UO.0xcb3.
* P3_53d2 "Betriebstoffe" line uses the product loop counter left at 3 (env 0x9e29+18).
* P15_30cc writes `greenname`, P15_47a1 copies `greennam`: identical under DOS 8.3 truncation, two
  files in the test emulator (the base game dir contains both).
* G_43c2 (greenname buffer) is allocated by P15_48d2 at program start (called from seg01:0143), which
  the period harness never runs: in the emulator the pointer is nil and the record buffer lands at
  linear address 0, i.e. it overwrites seg01 code 0x0000..0x1a83 (unused later in the period). The
  port uses a scratch segment 0 for the duration of the procedure.
* P2_0a5d returns completely at the first company without PBER file.
* Bankrupt companies keep their `<u>kasse.pas`; their ber file is rewritten (old content lost).
