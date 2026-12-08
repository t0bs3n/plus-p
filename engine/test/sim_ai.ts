// Simulation of the computer opponents (src/ai.ts).
//
//   node test/sim_ai.ts [--games N] [--seed0 S] [--periods P] [--out FILE] [--mode MODE] [--rules R] [--sizes 0,1,2] [--n 4,5,6]
//
// Every game gets a random configuration (4 to 6 companies, size, labour market, business cycle, rule set) and
// a random line-up. Modes:
//   mixed    (default) all personalities and some 'static' companies that only repeat their last decisions
//                      (the behaviour of the solo prototype before the AI)
//   ai       only AI companies (one of each personality, the rest balanced)
//   human    company 1 is the 'human proxy' (see humanProxy below), the others AI
//   expert   company 1 is the 'expert proxy' (see EXPERT below), the others AI
// Prints one JSON line per game (to --out if given) and a summary table at the end.
import { writeFileSync, appendFileSync } from 'node:fs';
import { Game, advancePeriod, preview } from '../src/index.ts';
import { decide, PERSONALITIES, type Personality } from '../src/ai.ts';
import { loadImage, loadTemplate } from '../node/image.ts';

const args = process.argv.slice(2);
const arg = (k: string, d: string) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d; };
const GAMES = Number(arg('games', '10')), SEED0 = Number(arg('seed0', '1')), PERIODS = Number(arg('periods', '12'));
const OUT = arg('out', ''), MODE = arg('mode', 'mixed');
const RULES = arg('rules', 'both'), SIZES = arg('sizes', '0,1,2').split(',').map(Number), NS = arg('n', '4,5,6').split(',').map(Number);

const img = loadImage(), template = loadTemplate();
function rng(seed: number) { let a = seed >>> 0; return () => { a = (a + 0x6d2b79f5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const num = (v: any) => (typeof v === 'number' ? v : Number(v));

type Role = Personality | 'static' | 'human' | 'expert';
/** a team that knows the model well: little marketing (it mostly moves sales between the companies), prices
 *  a little below the competitors (the price ranking decides who sells), capacity for growth */
const EXPERT = { marketingRate: 0.02, position: 0.97, positionWeight: 0.5, capacityGrowth: 1.12, soldOutHeadroom: 0.25 };
interface Result {
  seed: number; companies: number; size: number; labourMarket: number; cycle: number; rules: number; mode: string;
  crashed: string | null;
  firms: { u: number; role: Role; cumNetIncome: number; equity: number; bankrupt: boolean; bankruptPeriod: number | null; cash: number; overdraft: number; credits: number;
           stock: number[]; rawStock: number[]; headcount: number; machines: number[]; prices: number[]; maxMs: number; avgMs: number; revenue: number }[];
}

if (OUT) writeFileSync(OUT, '');
const results: Result[] = [];
for (let gi = 0; gi < GAMES; gi++) {
  const seed = SEED0 + gi;
  const r = rng(seed * 7919);
  const companies = NS[Math.floor(r() * NS.length)];
  const size = SIZES[Math.floor(r() * SIZES.length)];
  const labourMarket = Math.floor(r() * 3), cycle = Math.floor(r() * 3);
  const rules = RULES === 'both' ? (r() < 0.5 ? 1997 : 2026) : Number(RULES);
  // line-up
  const roles: Role[] = [];
  const shuffled = [...PERSONALITIES].sort(() => r() - 0.5);
  for (let u = 1; u <= companies; u++) {
    if (MODE === 'human' && u === 1) { roles.push('human'); continue; }
    if (MODE === 'expert' && u === 1) { roles.push('expert'); continue; }
    if (MODE === 'mixed' && u <= 2) { roles.push(u === 1 ? 'static' : shuffled[(u + gi) % shuffled.length]); continue; }
    roles.push(shuffled[(u + gi) % shuffled.length]);
  }
  if (MODE === 'mixed') roles[Math.floor(r() * companies)] = 'static';
  const res: Result = { seed, companies, size, labourMarket, cycle, rules, mode: MODE, crashed: null, firms: [] };
  const ms: number[][] = roles.map(() => []);
  const cum: number[] = roles.map(() => 0);
  const bankruptAt: (number | null)[] = roles.map(() => null);
  let g: Game;
  try {
    g = Game.create(template, img, { companies, size, labourMarket, cycle, rules: rules as any });
    for (let k = 0; k < PERIODS; k++) {
      for (let u = 1; u <= companies; u++) {
        const role = roles[u - 1];
        if (role === 'static') continue;
        const t0 = Date.now();
        if (role === 'human') humanProxy(g, u, seed);
        else if (role === 'expert') decide(g, u, { personality: 'balanced', seed, tune: EXPERT });
        else decide(g, u, { personality: role, seed });
        ms[u - 1].push(Date.now() - t0);
      }
      advancePeriod(g);
      for (let u = 1; u <= companies; u++) {
        const c = g.company(u);
        if (bankruptAt[u - 1] === null) cum[u - 1] += num(c.get('netIncome'));
        if (num(c.get('bankrupt')) && bankruptAt[u - 1] === null) bankruptAt[u - 1] = g.period - 1;
      }
    }
  } catch (e) {
    res.crashed = String((e as Error).stack ?? e).slice(0, 400);
  }
  if (!res.crashed) {
    for (let u = 1; u <= companies; u++) {
      const c = g!.company(u), f = g!.fin(u);
      res.firms.push({
        u, role: roles[u - 1], cumNetIncome: Math.round(cum[u - 1]),
        equity: Math.round(num(c.get('subscribedCapital')) + num(c.get('reserves')) - num(c.get('lossCarriedForward')) + Math.max(0, num(c.get('retainedProfit')))),
        bankrupt: !!num(c.get('bankrupt')), bankruptPeriod: bankruptAt[u - 1],
        cash: Math.round(num(c.get('cash'))), overdraft: Math.round(num(c.get('overdraft'))), credits: Math.round(num(c.get('longTermCredits')) + num(c.get('mediumTermCredits'))),
        stock: [1, 2, 3].map(p => num(c.get('productStock', p))), rawStock: [1, 2, 3, 4].map(k => Math.round(num(c.get('rawMaterialStock', k)))),
        headcount: num(c.get('headCountTotal')), machines: [1, 2, 3, 4].map(t => num(c.get('machineCount', t))), prices: [1, 2, 3].map(p => num(c.get('price', p))),
        maxMs: ms[u - 1].length ? Math.max(...ms[u - 1]) : 0, avgMs: ms[u - 1].length ? Math.round(ms[u - 1].reduce((a, b) => a + b, 0) / ms[u - 1].length) : 0,
        revenue: Math.round(num(f.get('revenue'))),
      });
    }
  }
  results.push(res);
  const line = JSON.stringify(res);
  if (OUT) appendFileSync(OUT, line + '\n'); else console.log(line);
  process.stderr.write(`game ${gi + 1}/${GAMES} seed ${seed}: n=${companies} size=${size} rules=${rules} ${res.crashed ? 'CRASH ' + res.crashed.split('\n')[0] : res.firms.map(f => `${f.role}:${Math.round(f.cumNetIncome / 1e5) / 10}M${f.bankrupt ? '(B)' : ''}`).join(' ')}\n`);
}

// ------------------------------------------------------------------ the human proxy
// A stand-in for a sensible human team: it starts from the 'balanced' AI decisions and then uses the
// preview (the real period computation with the competitors' last decisions) to try a few price levels per
// product and keeps the best previewed net income. This is what a careful team can do with the preview tool.
function humanProxy(g: Game, u: number, seed: number) {
  decide(g, u, { personality: 'balanced', seed });
  const base = g.alternative(u, 1);
  for (const p of [1, 2, 3]) {
    const p0 = num(base.get('price', p));
    let best = p0, bestNI = -Infinity;
    for (const f of [0.9, 1.0, 1.1, 1.2]) {
      const price = Math.round(p0 * f * 2) / 2;
      g.setDecision(u, 2, 'price', price, p);
      copyDecisions(g, u, 1, 2, p, price);
      const pv = preview(g, img, u, 2);
      const ni = num(pv.company.get('netIncome'));
      if (ni > bestNI) { bestNI = ni; best = price; }
    }
    g.setDecision(u, 1, 'price', best, p);
  }
  g.chooseAlternative(u, 1);
}
/** alternative `to` := alternative `from` with one price changed */
function copyDecisions(g: Game, u: number, from: number, to: number, p: number, price: number) {
  const rec = g.alternative(u, from);
  rec.set('price', price, p);
  g.saveAlternative(u, to, rec);
}

// ------------------------------------------------------------------ summary table
{
  const by = new Map<string, { n: number; ni: number; eq: number; bankrupt: number; ms: number; maxMs: number }>();
  let crashed = 0;
  for (const r of results) {
    if (r.crashed) { crashed++; continue; }
    for (const f of r.firms) {
      const a = by.get(f.role) ?? { n: 0, ni: 0, eq: 0, bankrupt: 0, ms: 0, maxMs: 0 };
      a.n++; a.ni += f.cumNetIncome; a.eq += f.equity; a.bankrupt += f.bankrupt ? 1 : 0; a.ms += f.avgMs; a.maxMs = Math.max(a.maxMs, f.maxMs);
      by.set(f.role, a);
    }
  }
  const out = [`games ${results.length}, crashed ${crashed}`, 'role            firms  cum. net income (M)  equity (M)  bankrupt  avg ms  max ms'];
  for (const [role, a] of [...by].sort()) out.push(`${role.padEnd(16)}${String(a.n).padStart(5)}${(a.ni / a.n / 1e6).toFixed(1).padStart(21)}${(a.eq / a.n / 1e6).toFixed(1).padStart(12)}${(100 * a.bankrupt / a.n).toFixed(0).padStart(9)} %${String(Math.round(a.ms / a.n)).padStart(8)}${String(a.maxMs).padStart(8)}`);
  process.stderr.write(out.join('\n') + '\n');
}

