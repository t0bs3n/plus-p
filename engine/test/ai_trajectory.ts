// Reference trajectories of the computer opponents: per period the mean price, sales, net income and equity
// of the AI companies, so that a human result can be compared period by period.
//   node test/ai_trajectory.ts [size] [companies] [games]
// All companies are AI (one personality each, rotating with the game); a human replaces one of them.
import { Game, advancePeriod } from '../src/index.ts';
import { decide, PERSONALITIES } from '../src/ai.ts';
import { loadImage, loadTemplate } from '../node/image.ts';
const size = Number(process.argv[2] ?? 1), n = Number(process.argv[3] ?? 4), games = Number(process.argv[4] ?? 4);
const img = loadImage(), tpl = loadTemplate();
const num = (v: any) => Number(v);
const P = 12;
const acc = Array.from({ length: P }, () => ({ price: [0, 0, 0], sales: [0, 0, 0], ni: 0, eq: 0, share: [0, 0, 0], k: 0 }));
for (let gi = 0; gi < games; gi++) {
  const rules = gi % 2 ? 1997 : 2026;
  const g = Game.create(tpl, img, { companies: n, size, labourMarket: 1, cycle: 1, rules });
  for (let k = 0; k < P; k++) {
    for (let u = 1; u <= n; u++) decide(g, u, { personality: PERSONALITIES[(u + gi) % PERSONALITIES.length], seed: 50 + gi });
    advancePeriod(g);
    for (let u = 1; u <= n; u++) {
      const c = g.company(u), f = g.fin(u), a = acc[k];
      if (num(c.get('bankrupt'))) continue;
      for (const p of [1, 2, 3]) { a.price[p - 1] += num(c.get('price', p)); a.sales[p - 1] += num(c.get('realisedSales', p)); a.share[p - 1] += num(f.get('marketShare', p)); }
      a.ni += num(c.get('netIncome'));
      a.eq += num(c.get('subscribedCapital')) + num(c.get('reserves')) + num(c.get('retainedProfit')) - num(c.get('lossCarriedForward'));
      a.k++;
    }
  }
}
console.log(`| period | price A | price B | price C | sales A | sales B | sales C | net income (TDM) | cumulative (TDM) | equity (TDM) |`);
console.log(`|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|`);
let cum = 0;
acc.forEach((a, k) => {
  const d = (x: number) => x / a.k;
  cum += d(a.ni);
  console.log(`| ${k + 1} | ${a.price.map(x => d(x).toFixed(2)).join(' | ')} | ${a.sales.map(x => Math.round(d(x)).toLocaleString('en-US')).join(' | ')} | ${Math.round(d(a.ni) / 1000).toLocaleString('en-US')} | ${Math.round(cum / 1000).toLocaleString('en-US')} | ${Math.round(d(a.eq) / 1000).toLocaleString('en-US')} |`);
});
