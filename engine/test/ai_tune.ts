// Controlled experiment: company 1 with a tuned profile against AI companies; mean cumulative net income over seeds.
//   node test/ai_tune.ts N SIZE SEEDS '{"marketingRate":0.02}' [OTHERS_PERSONALITY] [COMPANY1_PERSONALITY]
import { Game, advancePeriod } from '../src/index.ts';
import { decide, type Personality } from '../src/ai.ts';
import { loadImage, loadTemplate } from '../node/image.ts';
const img = loadImage(), tpl = loadTemplate();
const n = Number(process.argv[2] ?? 4), size = Number(process.argv[3] ?? 1), seeds = Number(process.argv[4] ?? 2);
const tune = JSON.parse(process.argv[5] ?? '{}'); const base = (process.argv[6] ?? 'balanced') as Personality; const p1 = (process.argv[7] ?? base) as Personality;
const out: number[][] = [];
for (let sd = 0; sd < seeds; sd++) {
  const rules = sd % 2 ? 1997 : 2026;
  const g = Game.create(tpl, img, { companies: n, size, labourMarket: 1, cycle: 1, rules: rules as any });
  const cum = Array(n).fill(0);
  for (let k = 0; k < 12; k++) {
    for (let u = 1; u <= n; u++) decide(g, u, { personality: u === 1 ? p1 : base, seed: 100 + sd, tune: u === 1 ? tune : undefined });
    advancePeriod(g);
    for (let u = 1; u <= n; u++) cum[u - 1] += Number(g.company(u).get('netIncome'));
  }
  out.push(cum.map(x => Math.round(x / 1e5) / 10));
}
const mean = (i: number) => (out.reduce((s, r) => s + r[i], 0) / out.length).toFixed(1);
console.log(JSON.stringify(tune), p1, 'vs', base, '| firm1', mean(0), '| others', Array.from({ length: n - 1 }, (_, i) => mean(i + 1)).join(' '), '| runs', JSON.stringify(out));
