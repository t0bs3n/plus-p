# finanz.py: model notes (finance step "kasse.pas", seg 10; satisfaction subtree, seg 9)

Names below are inferred from the debug text the original writes to `<path><n>kasse.pas` and from the
data flow. U = company record, current period (G_a768[u]); UO = previous period (G_a7b8[u]).
R = Real48, L = longint, w = int, b = byte. fin.dat record (739 bytes) is loaded to G_44cc (this
period) / G_47af (previous) by P2_3abd and written back by P2_3bbb / P2_3cdf; many G_44xx..G_47xx
results below live inside that record and so become the statistics/report data.

## Call structure
P10_ae3e(hwnd) -> P10_ad03: for every company u (G_40a2) with U.cb2 = 0 (not bankrupt):
P2_3abd (load fin.dat) ; G_41a4 := path + StrL(u) ; 013d, 0b80, 197e, 2005, 287d, 2d9a, 4b67, 56a3,
5fcb(hwnd), 69cd, 758e, 9359 (may call 84b4), 9c7e, 9759 ; P2_3bbb(u) (save fin.dat).
Then a5fc (market shares, all companies) and, if period > 2, a91f (new interest rate).
P10_adee (period 0 only): per company P2_3abd, 9c7e (opening balance sheet), P2_3bbb.

## Cash flow (U.bd9 = cash, "Kassenbestand")
1. 013d: cash = UO.cash + new medium-term credit c0f + new long-term credit c15 - repayments due
   (G_451a medium, G_452c long) - interest due G_454a - old overdraft G_4677 + special payment
   (sonderz.dat via P5_3840). Credit balances: c09 = UO.c09 + c0f - G_451a, c03 = UO.c03 + c15 - G_452c;
   c1b (overdraft) := 0. Repayment schedules shift: medium credit repaid after 2 periods
   (G_451a <- G_4520 <- G_4526 <- c0f), long credit repaid in two halves (G_452c..G_4544 queue,
   c15*0.5 twice). Interest schedule (quarterly rates /4): G_454a, 4550, 4556, 455c, 4562 hold the
   interest due in the next periods: medium credits at a007, long credits at a00d (declining with the
   half repayment). c81 := interest paid this period (old G_454a). Writes the kasse.pas header (Rewrite).
2. 0b80 investments: b19 overnight deposit (rate a01c), b1f medium (a022), b25 long (a028),
   b2b securities (a02e). Interest income is booked forward into G_45b0.. (one Real per future
   period: G_45b6 next, 45bc, 45c2, 45c8, 45ce); maturity schedules G_458c.. (medium), G_4568..
   (long; 4562[1..6] queue) depending on the term parameters a03a / a040. If a02e <= 0 the securities
   "interest" reduces the interest due G_454a instead. Cash -= investments, += interest income G_45b0,
   securities sold G_45a4, overnight return G_45aa, matured medium G_458c and long G_4568.
   Balances: b07 (medium) = UO.b07 + b1f - G_458c, b0d (long) = UO.b0d + b25 - G_4568, b01 = b19,
   b13 = b2b; c87 := interest income. All the G_45xx queues shift by one period afterwards.
3. 197e raw materials k=1..4 (record stride 26 at 5dc): stock 5dc = UO.stock + UO.L5e8 (ordered last
   period, delivered now) - used 5e2; moving average price G_44d8[k] =
   (G_44d8*old stock + UO.price 5ec * UO.L5e8) / (old stock + UO.L5e8); b37[k] stock value,
   c2d[k] material cost of consumption; c2d (index 0) = purchase cost of the delivery (payable).
4. 2005 operating supplies p=1..3 (stride 12 at 64e): L652 stock = UO.L652 + bought L64e - used L656;
   unit price list G_a1f6[p] with quantity discount 2 % (>=500), 3.5 % (>=1000), 5 % (>=1500);
   average price G_44f0[p]; c4b[p] cost of supplies used, b4f[p] stock value, c4b = purchase cost.
5. 287d rented storage: need G_47a9 = sum(product stock * env 9c8c[p]) + sum(supply stock * 9e29[p])
   + sum(material stock * 9d93[k]); own capacity G_47a3 from env byte 9c91 ('k' 5000, 'm' 10000,
   'g' 15000); rent 71a = (need - capacity) * 9e53 if positive.
6. 2d9a unit costs (full costing, per product p): C=G_46fb material/unit, D=G_470d supplies and
   machine costs/unit (allocated by machine usage env 9c56 and capacity bytes env 9d42 x machines
   UO.b[6a1+k]), E=G_471f selling costs per sold unit (advertising a32, distribution a71, research
   aad, plus G_4785/4761/4773 per product), overhead rates: material G_474f = rent / sum(prod*C),
   production G_4755 = (cost of goods sold c69 + scrapping 6f6 + maintenance 714) / sum(prod*D),
   administration G_475b = personnel costs / sum(prod*A), distribution G_4761 = G_4743 / ... (G_4743 is
   zeroed just before, so G_4761 is always 0 unless the denominator is 0: apparent dead formula).
   A=G_46d7 manufacturing cost, B=G_46e9 total cost per unit. Rloc_18 = c51+c57+c5d is computed and unused.
7. 4b67 products: stock L676 = L692 (bought) + UO.L676 + L6e6 (produced); average unit cost
   G_44c6[p] = (G_44c6*old stock + A[p]*produced + G_9e3b[p]*bought) / stock; sales L6ae capped at
   stock; b87 = sold; c69 = cost of goods sold; b73 = production+purchase cost; b61 = closing stock
   value; G_409c = turnover = sum(sold * price a02).
8. 56a3 payables: cash -= UO.bfd; this period's purchases d = materials c2d + bought goods +
   supplies c4b + machines 6fc + rent 71a; share c99 paid now with cash discount a064 (c93 = discount
   received), the rest (1 - c99)*d becomes payables bfd.
9. 5fcb receivables: cash += UO.bd3; turnover += scrap proceeds 70e; bad debts a05e: receivables
   bd3 = (1 - a05e)*turnover; ca5 = bad-debt loss - special payment. Early payers share
   s = ((a04c - a052)/a058) * discount rate be5 + a052 (0 if a058 = 0) pay now minus discount
   (c8d = discount granted); bd3 *= (1 - s).
10. 69cd: cash -= research aad[p], advertising a32[p], distribution a71[p], market research ae9, aef,
    personnel costs 9dc (hiring), 9e2 (training), 9e8 (release), a00 (admin), wages 9f4, scrapping
    6f6, maintenance 714, c9f.
11. 758e profit: bf7 = turnover + (production cost - COGS) + discount received - materials (c2d[k],
    c4b[p], bbb[p]) - personnel - COGS c69 - other costs - discount granted + interest income c87 -
    interest paid c81 - bad debts ca5 (components kept in G_468f..G_46c5 for the report).
    Profit after offsetting the loss carried forward UO.bdf: if > 0 it is taxed at 9ff5 (G_46d1, paid
    from cash), retained profit cb3, bdf := 0; else bdf = UO.bdf - bf7. Last period's retained profit
    is added to reserves bf1. Negative cash -> overdraft c1b = -cash, interest at a013/4 added to the
    interest due G_454a, cash := 0.
12. 9359 credit limit: c21 = c09 + c03, c27 = c21 + c1b total debt, b31 = securities sum afb[1..4];
    equity = beb (capital) + bf1 (reserves) - bdf (loss); headroom cab = equity * a001 - c27.
    Equity < 0 -> bankruptcy (84b4). Headroom < 0 sets cb1; two periods in a row -> bankruptcy.
13. 84b4 bankruptcy: cb2 := 1; liquidation at 70 % of stocks/machines (U.r[i*380+j*19-0x187]
    machine values, b37, b4f, ba9, b61), securities/deposits discounted with 0.975^k
    (Exp(Ln(0.975)*k)), 95 % of receivables; payables, credits, repayments paid; remaining deficit
    -> loss bdf, a surplus -> reserves bf1.
14. 9c7e balance sheet into fin.dat: assets G_4653 = supplies stock b4f + product stock b61 +
    materials b37 + machines (G_460b[i]) + receivables + deposits (b07+b0d) + cash+b01+b13;
    liabilities G_4683 = capital + reserves + retained profit cb3 - loss + debts (bfd+c09+c03+c1b).
    If they differ by > 0.01 it writes `<path>oje<n>.pas` (L/R values) and forces L := R.
    Clears new-credit (c0f..c1f) and investment (b19..b2f) decision fields. G_4610 := cb2.
15. 9759 key figures: G_45e6 return on total capital (profit + interest paid)/(equity+debt)*100,
    G_45ec return on sales, G_45f2 return on equity, G_45f8 cash/payables*100, G_45fe profit/total
    capital, G_4604 (turnover - discount)/employees (w a06), G_460a debt/equity (division by zero ->
    runtime error 200 in the original if equity = 0; same in the port).
16. a5fc market share per product G_45ce[p] = sold/all companies' sold*100 into each fin.dat;
    U.cb9 = turnover of product 3 only (loop overwrites it, apparent bug).
17. a91f (period > 2) new base rate: a01c = ((K/W)/(K0/W0) - 1)/2 + 1) * a01c, where K = sum of
    credits c27 and W = sum of securities b31 of all companies (0 = previous period); 5.5 % if any
    of W, W0, K0 is 0; rounded down to 0.25 %-steps, clamped to [0.5 %, 5.5 %]. Derived rates:
    a022 = +2 %, a028 = +4 % (deposits), a00d = +9.5 %, a007 = +12.5 % (credits), a013 = +24.5 %
    (overdraft).

## Satisfaction subtree (seg 9, used by personnel P8_54de)
Personnel file G_5302 (95-byte records in G_52a3, assigned by the caller). Per qualification level
(byte 52b7, 0..10) counts of employees and of 7 attributes (flags 52dd, 52dc with 52a5 = 513c or
< 513c, 52d6, 52da, 52d9, 52e0); G_4083 = mean of 52cd/52c5 (the running sum is reset to 0 by any
employee with 52c5 = 0: apparent bug). Satisfaction index per level G_3f59[l] and per group
(levels 0-4 / 5-10) G_3f9b[g] = .04(1-r1) + .1(1+r2) + .1(1-r3) + .26(1-r4) + .04(1-r5) + .2(1+r6)
+ .26(1+r7) (unused by the change itself). P9_13b7: change G_3fa7 = .02 + capped shares
(P9_0002(x, cap, scale) = min(x*cap/scale, cap)/100, >= 0) with signs + r7, + r6, - r5, - r4,
- r3, - r2, - mean ratio term, - 0.002 * (fin\ums<u>_<alt>.idt word), + .02 if last period's profit
G_46cb > 0, times UKUWIRKUNGSGRAD (config.pp, G_408a). P9_186d adds G_3fa7 to the satisfaction
field 52f6 of every employee record.

## Odd things
* The lifter labels seg24:1a09 as Sqrt and 1ab2 as Ln; under emulation they are Ln and Exp. Only
  used in 84b4 as Exp(Ln(0.975)*k), k = 1..6. The port uses the six exact Real48 results of the
  original runtime as constants (_DISC975).
* kasse.pas is a debug cash protocol written for every company and period (Rewrite in 013d,
  Append in the others); line prefix G_42a4 = 16 spaces.
* 9759: G_460a = debt/equity without a zero check.
