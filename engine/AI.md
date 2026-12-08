# PLUS-P computer opponents (`src/ai.ts`)

Stand: 13 October 2026. Computer opponents for the solo mode. They play through the same game state and the
same player actions as a human team, and they use only what a team can see.

## 1. Interface

```ts
import { decide, PERSONALITIES, type Personality, type DecisionLog } from './src/ai.ts';

// before every advancePeriod(game), for every computer company u (any order):
const log: DecisionLog = decide(game, u, { personality: 'balanced', seed: 1234 });
```

- `Personality`: `'balanced' | 'priceFighter' | 'quality' | 'cautious' | 'expansive'` (`PERSONALITIES` lists them).
- `decide` writes every decision of company `u` for the coming period into decision alternative 1 and chooses
  alternative 1. It also acts on the company's personnel files (hiring, deployment, overtime, training,
  qualification, dismissal, wages, recruitment requests), buys the market research report when it wants one
  (`buyMarketResearch`, booked like a human purchase) and keeps a few notes in `_ai.json` in the game file
  system (a file the original never reads; it travels with `serialize()`).
- A bankrupt company is left alone (the log says so).
- Deterministic: the same game state, personality and seed give byte-identical results
  (`test/ai_determinism.ts`, both rule sets). The only random numbers come from a generator seeded with
  (seed, company, period); the recruitment autopilot gets its own seeded `hiring.Random`.
- `DecisionLog`: `entries` (area + one sentence each: what was decided and why, in decision order) and
  `summary` (prices, planned production and sales, marketing budgets, machine and raw-material orders, hires,
  dismissals, requests, new credit, new deposits, market research bought), plus `ms`. The entries are written
  for a debugging view; the summary is meant for a "what the competitors did" view.
- `opts.tune` (optional) overrides single profile parameters. Only for experiments (`test/ai_tune.ts`).
- Speed (Node 22): 25 ms per call on average for the median company, 75 ms for the 90 % quantile, slowest call
  seen 389 ms (large company with 500 staff and many overtime changes). Most of the time goes into the staff actions, each of which reads and
  writes the personnel file.

## 2. Information used

| Used | Not used |
|---|---|
| Own company records of all periods (`game.history(u)`), own decision alternative 1 (the last decisions) | Other companies' decision alternatives |
| Own result report `ber_u.txt` (only the line "geringeres Lohnniv." per level is parsed) | Other companies' company records and reports |
| Own personnel file, applicants and requests through the `staff` and `hiring` actions | Other companies' personnel files |
| Environment record (market, cost and labour-market parameters, business cycle, external effects, labour pool per level) | The demand curve constants of the model code |
| `fin.dat`: own key figures and unit costs; market shares and bankruptcy flags of all companies (public) | |
| Market research report (`greennam.u`, prices and quantities of the others) only in periods in which it buys one, remembered for 3 periods | |

The efficient splits of the three marketing budgets (section 4.3) are model knowledge. The help texts ask for
a spread "um eine effiziente Werbung zu gewährleisten" without numbers; a human team finds them through the
efficiency figures of the report. The opponents start with that knowledge.

## 3. One decision session

1. Observe: records, `fin.dat`, environment, notes from `_ai.json`. Detect financial stress (equity below 60 %
   of the subscribed capital, or credit head room below 15 % of equity): then no machine orders, no market
   research, marketing cut by 40 %.
2. Market research when due (every 2 to 4 periods by personality, and in the first period).
3. Prices and expected sales per product (4.1, 4.2).
4. Marketing budgets and splits (4.3).
5. Operating materials, first production plan (machines and raw materials), merchandise (4.2), machine orders (4.4).
6. The plan is saved, then the personnel session runs on it (4.6).
7. The final production plan with the staff minutes that are now in the alternative, maintenance rate,
   planned sales (4.2).
8. Raw-material orders and price offers (4.5).
9. Cash plan: payment terms, credits, deposits (4.7). Save, choose alternative 1, save notes.

## 4. Rules of thumb

The rules follow from how the period computation works (MODELL.md). The facts that matter most, all found in
the code and confirmed in simulations:

- **The market takes what is offered.** As long as buyers value the product above its price, the market
  potential is the quantity offered by all companies (min(stock + production, planned sales)), times the
  business-cycle index and (1 - external effects). Product A therefore sells at most 70 % of what is offered,
  B 88 %, C 100 %, before the staff factor below. Selling less than that means the demand curve or the price
  ranking binds. Stock left over is not by itself a sign of weak demand.
- **Inside the normal price range the demand curve is flat** (product A in the medium market: about
  100,000 - 200 x price per company between 33 and 150 DM). A general price cut adds little demand; a price
  below the competitors' moves the price-sensitive 60 % of the market to the cheaper company (price ranks).
- **Sales and administration staffing multiplies sales.** Realised sales are multiplied by
  (equivalent 100 % admin staff / admin head count), which is the mean performance level of the admin staff
  times the department coverage (staff / requirement per department and level). Below 1 it cuts sales, above
  1 it raises them (up to the planned quantity).
- **Culture drives performance.** Each period every person's performance level is multiplied by
  ((culture - 1)/3 + 1), up to 130 %. Culture rises with staff in in-house training (up to +0.06 at 3 % of the
  staff) and in qualification (up to +0.08 at 3 %) and after a profit, and falls with people leaving
  (resignations and dismissals, up to -0.04 at 5 %), short-time work, early retirement, overtime and transfers
  (-0.002 each). Above about 1.35 resignations and sickness almost stop.
- **Machines wear out fast.** The starting machines have 0 to 4 periods left; a company that orders nothing
  loses its whole park by period 6 and goes bankrupt in period 7 to 9. A machine ordered now is installed during
  the coming period and produces from the period after it on.
- **Raw materials** ordered now are delivered during the coming period and used in the period after it.
  Storage beyond the own warehouse costs 7.50 DM per m2 and period, i.e. 1.50 to 3 DM per unit of raw material.
- **Marketing mostly moves sales between the companies.** In controlled experiments (one company changes a
  parameter, three balanced companies, medium market, 2 seeds) the company with a marketing budget of 2 % of
  revenue earned 63 million DM in 12 periods, with 5.5 % 55, with 10 % 39 and with 15 % 30; with 0.5 % only 31
  (it loses its share of the 40 % of the market that is allocated by budgets).

### 4.1 Prices

Per product, from last period's sales S, end stock and price P0:

| Signal | Price | Expected sales D |
|---|---|---|
| sold out (end stock below 3 % of sales) or sales reached the planned quantity | + stepUp (half if the market share is below 85 % of a fair share) | max(S, 0.85 x last forecast) x (1 + head room), at most +35 % |
| sell-through S/(S+stock) at least 90 % of the normal sell-through | + stepUp / 2 | S x (1 + head room / 2) |
| sell-through 70 % to 90 % of normal | unchanged (+/- 1 % noise) | 0.6 S + 0.4 x last forecast |
| sell-through below 70 % of normal | - stepDown, but only 30 % of it unless the price is above the competitors' (market research) or the share is low | 0.6 S + 0.4 x min(last forecast, 1.2 S) |

Normal sell-through = business-cycle index x (1 - external effects) x admin staff factor (all visible in the
report), capped at 1. Then:

- With market research of the last 3 periods the price is blended towards the competitors' quantity-weighted
  average price times the personality's position (never against the signal above).
- Floor: variable unit cost (material and production wages per unit at a normal volume, remembered) times the
  personality's markup; 1.15 when the stock exceeds one period's sales. Deliberately not the full cost: when the
  volume falls, the fixed cost per unit rises, and a price that follows it drives the volume further down (this
  spiral bankrupted early versions in the small market).
- Ceiling: 75 % of the prohibitive price (where the demand curve turns steep).
- At most +9 % and -7 % per period (-12 % with a large stock): price changes above about 5 % cost image.
- The expected sales are adjusted by -1 % per 1 % price increase.

### 4.2 Stock and production plan

- Stock target = D x (1 / normal sell-through - 1 + safety stock): since the market takes only part of what is
  offered, a stock of that size is needed to sell D.
- Wanted production = D + target - stock; an excess stock is run down by half the excess per period, and the
  production is never cut below 70 % of the last period at once (staff and machines are there anyway).
- Production order (preference): highest margin (price - variable cost) per machine KE first.
- The plan is then computed with the period computation's own production rule (`produce`, a copy of
  P7_02c5): usable machine KE (productive capacity), staff limit per machine type (minimum over the a-levels of
  staff minutes / minutes per KE) and raw materials on hand, product by product in preference order.
- Maintenance rate: highest utilisation needed + 4 points, at least 60 % (help text: above the highest
  utilisation).
- Operating materials: the need of every productive machine (they are delivered at once), rounded up to a
  discount step (500/1000/1500) when close.
- Merchandise: when a product sold out, the price is at least 1.25 to 1.6 x the merchandise price
  (personality) and production plus stock fall short of D by more than 500 units, 80 % of the shortfall is bought.
- Planned sales = stock + production + merchandise (everything is offered: the price-sensitive share of the
  market is allocated by planned quantity).

### 4.3 Marketing

- Total budget per product = marketing rate (2.5 % to 3.5 % by personality) x price x expected sales, at most
  -25 % / +30 % against last period, 15,000 to 900,000 DM.
- Split over communication / distribution / product policy by the environment's weights (+20 each) times the
  personality's tilt.
- Splits that meet all product-specific minimum shares of the model (each missed minimum costs 10 % to 90 % of
  the effect):

| Product | Communication (advertising / sales promotion / direct mail) | Distribution (logistics / warehouse / sales representatives) | Product policy (innovation / variation / service) |
|---|---|---|---|
| A | 72 / 21 / 7 | 44 / 44 / 12 | 15 / 72 / 13 |
| B | 56 / 22 / 22 | 38 / 38 / 24 | 22 / 62 / 16 |
| C | 40 / 30 / 30 | 20 / 20 / 60 | 72 / 6 / 22 |

### 4.4 Machines

- Target volume two periods ahead = D x capacity growth (personality). KE needed per type from the machine
  times per unit.
- Scaled down to what the staff can run: per a-level, staff minutes / minutes needed, times 1.15 (hiring and
  overtime can add about 15 % a period). Without this rule a fast-growing company bought machines it could not
  staff.
- Capacity then: machines with at least 2 periods of remaining life, times the personality's target
  utilisation.
- Orders one machine at a time for the type with the lowest coverage (capacity / need), while the gap exceeds
  30 % of a new machine, a product made on that type earns more than 15 % over its variable cost, the budget
  allows and the type has free slots; at most 6 per type and period. Every product needs several types, so the
  types are bought in step (an earlier version spent the budget on types 1 and 2 and lost type 4).
- Budget: cash + credit up to the personality's debt limit (at least a quarter of the equity, so that worn-out
  machines can be replaced), at most half the credit head room.
- No early scrapping: machines leave at the end of their life; scrapping early costs 30,000 to 50,000 DM
  against a small saving in maintenance and operating materials.

### 4.5 Raw materials

- Production in the period after the coming one: D (plus half the safety stock), limited by the machines still
  there and by today's staff limit + 10 %.
- Order = need x 1.12 - stock left after the coming period's production; cut gradually (at most 30 % of the gap
  to the last order per period: the rationing score punishes jumps in quantity); within the order limit of SP2
  (market volume x 0.6/0.4/0.3/0.2 by number of companies, 100,000 x size factor).
- Price offer: kept; +5 % after a rationed delivery; -2 % while above 1.6 x the minimum price; never below
  1.45 x the minimum price (a market whose average price falls below 1.4 x the minimum shrinks by 10 % to 20 %).

### 4.6 Personnel

Order of the session:

1. Open the personnel window (`openPersonnel`) under rule set 2026 only. Under 1997 the severance
   pre-computation multiplies the stored severance by years x 1.1 at every opening, and the period computation
   pays that amount to everybody who leaves (SPIELER.md 5 no. 14). A team that knows this keeps the window
   closed in 1997 games; an early version that opened it every period lost up to 130 million DM.
2. Hire the applicants of last period's requests while the a-level is short (this period's or next period's
   requirement) or the admin level is below its requirement; best performance level first; nobody aged 60
   or more (56 or more under rule set 1997, see section 7).
3. Production staff, per a-level: new people go to the machine type with the largest gap; transfers only while
   the weakest coverage (minutes / requirement) of the level rises by at least 4 points (each transfer costs
   3 performance points and culture); remaining gaps get overtime (rule set 2026: blocks of 40 to 90 hours on as
   few people as possible); overtime is removed where a type has a surplus.
4. Requests for the period after the coming one: per a-level the gap between the requirement then and the
   staff that stays; per admin level the cells below requirement x (1 + slack) plus the people leaving; b5 by
   head count (1 up to 100, 2 up to 500, else 3). Capped by the labour pool of the level (environment) divided
   by the number of companies: every request is paid, also when nobody is found. Issued with the recruitment
   autopilot (`autoRequests`).
5. Administration: new b-level people go to the department cell furthest below its requirement; at most two
   transfers per level from cells at least two above requirement.
6. Dismissal of surplus production workers only when the surplus (against this period's and next period's
   requirement) exceeds 3 persons or 8 % of the level, from cells that keep 1.5 times the person's minutes in
   reserve, lowest performance first, at most 5 % of the level per period, scaled by the personality.
7. Culture: in-house training (10 points) for 2 % to 3.6 % of the staff every period, lowest performance level
   first; qualification courses for 1 % to 3 % of the staff while the culture index is below 1.3 (levels with a
   surplus and b0 to b3, at most two per level).
8. Wages: a level marked "geringeres Lohnniv." in the report gets +3 % (+ the personality's premium) if people
   of that level are being recruited, at most every third period per level. No short-time work (it costs up
   to 0.06 culture per period).
9. `updateStaffMinutes` so that the alternative holds the staff minutes of the final deployment (rule set 1997
   updates them only through the Einsatz window).

### 4.7 Finance

- Cash plan for the coming period: cash + receivables collected + deposits and interest coming back + early
  payers' share of the expected revenue - payables - personnel cost (last period, adjusted for the decided
  changes) - marketing - market research - maintenance and scrapping - interest and repayments due - overdraft -
  tax of last period.
- Buffer: cash buffer rate (4 % to 12 % by personality) x expected revenue, at least 150,000 DM.
- Suppliers are paid at once (3 % discount, about 12 % a year) when the cash stays above 1.5 x the buffer
  (or half of the purchases); otherwise next period.
- Below the buffer: long-term credit for the machines bought, medium-term credit for the rest, at most 80 % of
  the credit head room minus 100,000 DM (two periods above the credit limit mean bankruptcy).
- Above 2.5 x the buffer: call deposit (one period); a company without credits and with a surplus above 4 x the
  buffer also puts 40 % of it into a long-term deposit when its rate is higher.
- Customer cash discount only in an emergency (cash plan negative and no credit left).

### 4.8 Market research

Bought every 2 to 4 periods (personality), in the first period, and never under financial stress or when it
costs more than 3 % of last period's revenue. Used for the competitors' average price (quantity-weighted) per
product.

## 5. Personalities

All five share the rules above and differ in the parameters:

| Parameter | balanced | priceFighter | quality | cautious | expansive |
|---|---:|---:|---:|---:|---:|
| price step up / down | 6 % / 5 % | 4 % / 7 % | 5 % / 3.5 % | 4 % / 4 % | 5 % / 6 % |
| target price vs competitors (weight) | 1.00 (0.35) | 0.93 (0.50) | 1.01 (0.35) | 1.00 (0.30) | 0.97 (0.35) |
| price floor x variable cost | 1.35 | 1.25 | 1.50 | 1.40 | 1.30 |
| marketing / revenue | 3.0 % | 2.5 % | 3.5 % | 3.0 % | 3.5 % |
| tilt communication / distribution / product policy | 1 / 1 / 1 | 0.8 / 1.4 / 0.6 | 1.2 / 0.8 / 1.4 | 1 / 1 / 1 | 1.2 / 1.1 / 0.8 |
| safety stock | 10 % | 5 % | 12 % | 8 % | 10 % |
| capacity growth / target utilisation | 1.05 / 92 % | 1.15 / 88 % | 1.05 / 93 % | 1.00 / 95 % | 1.15 / 88 % |
| demand head room when sold out | 15 % | 20 % | 12 % | 10 % | 18 % |
| debt limit x equity | 1.0 | 1.3 | 0.9 | 0.5 | 1.6 |
| cash buffer / revenue | 6 % | 4 % | 7 % | 12 % | 5 % |
| market research every | 3 | 2 | 3 | 4 | 2 |
| merchandise when price >= x merchandise price | 1.35 | 1.25 | 1.50 | 1.60 | 1.30 |
| dismissal willingness | 0.5 | 0.8 | 0.2 | 0.4 | 0.3 |
| in-house training (share of staff) | 3.0 % | 2.4 % | 3.6 % | 3.0 % | 2.8 % |
| qualification courses (share of staff) | 2 % | 1 % | 3 % | 2 % | 1.5 % |
| wage premium | 0 | 0 | 4 % | 0 | 2 % |
| admin staffing above requirement | 8 % | 3 % | 15 % | 8 % | 10 % |

What they look like in a game (AI-only games, end of period 12, means): the price fighter has the largest
company (263 staff, 44 machines) and the lowest prices; cautious the smallest (155 staff, 24 machines) and the
most cash; expansive builds capacity and stock on credit; quality spends most on marketing and people and keeps
prices slightly above the others.

## 6. Simulation results

`test/sim_ai.ts`: random configurations with 4 to 6 companies, size small / medium / large, labour market and
business cycle 0 to 2, rule set 1997 or 2026, 12 periods. "Cumulative net income" is the sum of the 12 annual
net incomes before tax (Jahresüberschuss), "equity" the equity after period 12 (subscribed capital + reserves +
profit - loss carried forward). Starting equity: 6.9 (small), 15.6 (medium) and 26.6 (large) million DM.

### 6.1 AI against static companies (mixed line-up, 40 games, 194 companies)

Every game has one to two "static" companies, which repeat their previous decisions (the solo prototype before
the AI), and AI companies of the five personalities.

| Company | Firms | Cum. net income (M DM) | Median | Equity (M DM) | Bankrupt |
|---|---:|---:|---:|---:|---:|
| balanced | 25 | 48.5 | 52.2 | 37.8 | 0 % |
| priceFighter | 27 | 44.6 | 52.7 | 35.5 | 0 % |
| quality | 23 | 47.8 | 48.2 | 37.1 | 0 % |
| cautious | 24 | 44.3 | 48.6 | 34.3 | 0 % |
| expansive | 27 | 42.5 | 50.5 | 34.0 | 0 % |
| static | 68 | -17.8 | -18.2 | -4.9 | 100 % |

By market size: AI 11.1 / 52.2 / 81.6 against static -7.5 / -18.2 / -29.9 million DM (small / medium / large).
In every single game the AI companies' mean beat the static companies' mean, by 15.0 million DM at least
(62.6 on average) in cumulative net income and by 10.7 million DM at least (40.3 on average) in equity. The
static companies lose their machines and go bankrupt in period 7 (29 of 68) or 9 (39 of 68).

### 6.2 AI against AI (40 games, 198 companies, no static companies)

| Personality | Firms | Cum. net income (M DM) | Median | Equity (M DM) | Bankrupt |
|---|---:|---:|---:|---:|---:|
| priceFighter | 40 | 47.0 | 58.8 | 34.4 | 0 % |
| expansive | 39 | 44.5 | 49.8 | 32.9 | 0 % |
| cautious | 42 | 40.9 | 49.6 | 31.5 | 0 % |
| quality | 41 | 38.6 | 44.5 | 31.1 | 0 % |
| balanced | 36 | 37.9 | 45.2 | 30.2 | 0 % |

Mean cumulative net income (M DM) by size and rule set:

| Size | Rules | balanced | cautious | expansive | priceFighter | quality |
|---|---|---:|---:|---:|---:|---:|
| small | 1997 | 9.0 | 10.0 | 15.2 | 19.2 | 9.7 |
| small | 2026 | 9.8 | 9.7 | 15.7 | 22.8 | 9.5 |
| medium | 1997 | 60.8 | 61.3 | 65.2 | 61.1 | 49.6 |
| medium | 2026 | 47.2 | 53.6 | 59.3 | 63.2 | 47.0 |
| large | 1997 | 77.2 | 93.1 | 93.9 | 85.2 | 83.6 |
| large | 2026 | 80.8 | 87.6 | 90.9 | 81.5 | 80.8 |

The best personality earns 24 % more than the weakest over all games. The price fighter is strongest in the
small market (being the cheapest matters most where the market is tight), cautious and expansive in the large
one; no personality collapses (lowest single company result in all 399 AI company-games: +1.0 million DM).

### 6.3 Plausibility of the state (all AI companies, end of period 12)

| Quantity | Min | 10 % | Median | 90 % | Max |
|---|---:|---:|---:|---:|---:|
| cash (DM) | 0 | 529,936 | 1,372,101 | 3,238,434 | 6,758,895 |
| overdraft (DM) | 0 | 0 | 0 | 0 | 0 |
| credits (DM) | 0 | 0 | 0 | 600,000 | 3,300,000 |
| finished goods A+B+C (units) | 0 | 4,820 | 19,967 | 61,619 | 132,690 |
| raw materials 1..4 (units) | 2,074 | 7,903 | 24,219 | 65,515 | 129,424 |
| head count | 67 | 81 | 184 | 384 | 559 |
| machines | 7 | 11 | 29 | 64 | 79 |
| equity (DM) | 6.5 M | 11.0 M | 37.1 M | 64.7 M | 72.9 M |

No crash of the engine in the 104 games of this section and the experiments, no bankruptcy of an AI company.
The culture index of the AI companies rises to 1.8 to 2.5 by period 12 and the mean performance level to 116 %
(price fighter) to 130 % (cautious); a static company stays at 1.0 and 104 %.

### 6.4 Can a human beat them?

Three stand-ins for a human team, each playing company 1 against AI companies:

| Stand-in | Games | Result |
|---|---:|---|
| static (does nothing) | 40 | -17.8 M DM cumulative net income, always bankrupt |
| myopic preview optimiser: the balanced AI, then for each product the price (x 0.9 / 1.0 / 1.1 / 1.2) with the best previewed net income of the coming period | 4 | 68.7 vs 80.7, -6.5 vs 18.4, 66.2 vs 76.6, 66.3 vs 87.4 M DM (own vs mean of the AI companies): always last |
| expert: the balanced AI with what the experiments taught (marketing 2 % of revenue, price 3 % below the competitors with weight 0.5, capacity growth 1.12, more head room when sold out) | 20 | 60.7 M DM against an AI mean of 51.6 in the same games (+18 %; per game on average +27 %, small markets weigh more there); first in 11 of 20 games, ranks 1,1,1,4,1,1,1,1,2,2,1,1,2,1,2,3,2,3,2,1 |

So the opponents are clearly beatable by a team that understands the market (price ranking, the flat demand
curve, low marketing returns) and runs production, staff and machines cleanly, but not by simply copying their
style plus a greedy one-period optimisation with the preview, and the best AI company is often close.

For judging a human game: mean of the AI companies per period in all-AI games (4 companies, rotating
personalities, 6 games of the medium market and 4 of the small one, both rule sets):

Medium market:

| Period | Price A | Price B | Price C | Sales A | Sales B | Sales C | Net income (TDM) | Cumulative (TDM) | Equity (TDM) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 59.08 | 92.23 | 133.08 | 85,350 | 38,554 | 15,328 | 1,709 | 1,709 | 16,380 |
| 2 | 59.13 | 92.27 | 134.54 | 89,393 | 41,752 | 16,388 | 2,438 | 4,147 | 17,394 |
| 3 | 60.10 | 94.00 | 133.83 | 79,574 | 41,662 | 18,391 | 3,652 | 7,799 | 19,060 |
| 4 | 61.00 | 95.25 | 134.08 | 73,594 | 35,846 | 19,821 | 3,415 | 11,215 | 20,563 |
| 5 | 61.88 | 96.69 | 133.58 | 90,353 | 41,918 | 22,525 | 5,007 | 16,222 | 22,766 |
| 6 | 62.79 | 97.77 | 134.44 | 100,565 | 45,085 | 18,666 | 5,490 | 21,712 | 25,181 |
| 7 | 63.71 | 97.88 | 132.38 | 101,160 | 50,958 | 20,962 | 5,715 | 27,427 | 27,696 |
| 8 | 63.92 | 98.42 | 131.98 | 106,964 | 50,842 | 19,922 | 5,526 | 32,953 | 30,128 |
| 9 | 64.46 | 98.27 | 131.60 | 109,580 | 50,155 | 20,118 | 5,143 | 38,096 | 32,391 |
| 10 | 64.94 | 98.19 | 130.79 | 106,209 | 50,586 | 20,392 | 4,928 | 43,025 | 34,559 |
| 11 | 65.00 | 97.79 | 130.71 | 112,837 | 53,223 | 21,324 | 4,992 | 48,017 | 36,755 |
| 12 | 65.08 | 98.10 | 130.90 | 107,972 | 51,516 | 21,209 | 5,316 | 53,333 | 39,094 |

Small market:

| Period | Price A | Price B | Price C | Sales A | Sales B | Sales C | Net income (TDM) | Cumulative (TDM) | Equity (TDM) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 59.41 | 89.19 | 127.97 | 29,357 | 12,970 | 5,519 | -301 | -301 | 6,623 |
| 2 | 59.09 | 88.81 | 131.88 | 40,214 | 16,699 | 5,933 | -86 | -387 | 6,467 |
| 3 | 59.44 | 89.28 | 132.66 | 36,087 | 18,114 | 6,711 | 612 | 225 | 6,881 |
| 4 | 60.41 | 90.41 | 133.00 | 30,912 | 15,655 | 7,293 | 1,137 | 1,361 | 7,515 |
| 5 | 61.31 | 91.88 | 133.84 | 33,591 | 17,135 | 8,111 | 1,372 | 2,733 | 8,127 |
| 6 | 62.19 | 93.38 | 133.19 | 37,786 | 17,304 | 8,267 | 1,631 | 4,364 | 8,844 |
| 7 | 63.22 | 94.41 | 132.91 | 41,683 | 19,329 | 7,848 | 1,812 | 6,176 | 9,642 |
| 8 | 64.03 | 94.28 | 132.09 | 37,516 | 19,318 | 8,363 | 1,613 | 7,789 | 10,350 |
| 9 | 64.13 | 94.47 | 131.72 | 42,962 | 19,154 | 8,168 | 1,590 | 9,379 | 11,051 |
| 10 | 64.44 | 94.69 | 131.34 | 42,283 | 19,937 | 8,297 | 1,529 | 10,908 | 11,724 |
| 11 | 64.50 | 95.34 | 130.88 | 44,437 | 18,909 | 8,042 | 1,380 | 12,288 | 12,316 |
| 12 | 64.69 | 94.91 | 129.63 | 43,372 | 18,163 | 8,689 | 1,552 | 13,840 | 13,008 |

Benchmarks for a 12-period game (cumulative net income of the AI companies in the mixed and AI-only games):

| Market | Median AI company | 90 % quantile | Best AI company of the game (mean) |
|---|---:|---:|---:|
| small | 11.3 M DM | 19.6 M DM | 17.8 M DM |
| medium | 53.8 M DM | 64.4 M DM | 61.6 M DM |
| large | 81.9 M DM | 95.4 M DM | 89.9 M DM |

## 7. Findings about the engine (not changed here)

- **Rule set 1997 can stop with a runtime error in the personnel step.** A game with 4 companies (small market,
  rule set 1997, an earlier version of the AI) stopped in period 11 with `RangeError: offset is out of bounds`
  in `VFile.write`, called from P8_0ec3 (delete a staff record) in `_p9c17`. In that period one company had
  five people leaving and, as the last record of its staff file, a 65-year-old who had been hired at 64 (new
  people are appended at the end of the file) and was due to retire. This matches the 1997 quirk of `_p9c17`
  (MODELL.md 8, RULES2026 #10): after a deletion the record buffer holds the last record of the file, and the
  following checks of the same iteration can retire that person again and delete a second record; the later
  shifting then runs past the end of the file. Rule set 2026 ends the iteration after a deletion and is not
  affected. With the AI's age limit for new hires (nobody aged 56 or more under 1997) the same game runs
  through, but a human player can still trigger it; the 1997 driver may want a guard.
- Rule set 1997: opening the personnel window every period compounds the severance (see 4.6, step 1). This is
  the original's behaviour, but it is a trap for every 1997 player.
- The static companies of the prototype go bankrupt in period 7 or 9 in every configuration because their
  machines wear out; the solo mode needs the AI (or at least machine replacement) for any opponent to survive.

## 8. Known weaknesses

- The forecast is a set of rules on last period's sell-through, not a model of the competitors; sales of B and
  C can swing between "sold out" and "only 60 % sold" when the price ranks flip, and production follows with a
  lag.
- Price moves are small and the personalities converge to similar prices (A about 65, B 98, C 131 in the
  medium market after 12 periods); a human who undercuts by a few percent takes volume from all of them
  (the expert stand-in does exactly that).
- The opponents keep the admin staffing only slightly above the requirement. The model rewards overstaffed
  departments with more sales (the admin factor is not capped); a human who finds this out has an edge.
- Machines are never scrapped early, securities and medium-term deposits are not used, short-time work is
  never used, qualifications only serve the culture (not the level mix).
- The efficient marketing splits are built in (section 2).
- Market research is only used for the competitors' prices.
- Cost per call grows with the staff (each staff action re-reads the personnel file); 389 ms was the slowest
  call seen. A batch API for deployment and overtime in `actions/staff.ts` would make it a few times faster.
- Tuned on the default environment (prices, volumes, rates of a new game). A leader who changes the
  environment strongly (Moderiert mode) may need other parameters.

## 9. Files and commands

| File | Purpose |
|---|---|
| `src/ai.ts` | the opponents |
| `test/sim_ai.ts` | simulations: `node test/sim_ai.ts --games 20 --seed0 1000 --mode mixed\|ai\|expert\|human [--rules 1997\|2026] [--sizes 0,1,2] [--n 4,5,6] [--out FILE]`; JSON line per game, summary table on stderr |
| `test/ai_tune.ts` | one company with changed profile parameters against AI companies |
| `test/ai_trajectory.ts` | per-period reference table of the AI companies (section 6.4) |
| `test/ai_log.ts` | decision logs of one company, period by period |
| `test/ai_determinism.ts` | same seed, same game (both rule sets) |

The numbers in section 6 come from `sim_ai.ts` with seeds 1000-1019 and 1100-1119 (mixed), 2000-2019 and
2100-2119 (AI only), 3000-3009 and 3100-3109 (expert), 4000-4001 and 4100-4101 (preview optimiser).
