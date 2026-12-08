// Decision logs of one company in an all-AI game (debugging): node test/ai_log.ts N SIZE RULES PERIODS U ROLES
import { Game, advancePeriod } from '../src/index.ts';
import { decide, type Personality } from '../src/ai.ts';
import { loadImage, loadTemplate } from '../node/image.ts';
const n = Number(process.argv[2]), size = Number(process.argv[3]), rules = Number(process.argv[4]) as any, P = Number(process.argv[5]), U = Number(process.argv[6]);
const roles = process.argv[7].split(',');
const g = Game.create(loadTemplate(), loadImage(), { companies: n, size, labourMarket: 1, cycle: 1, rules });
for (let i = 0; i < P; i++) {
  for (let u = 1; u <= n; u++) if (roles[u - 1] !== 'static') { const l = decide(g, u, { personality: roles[u - 1] as Personality, seed: 3 }); if (u === U) { console.log(`--- P${g.period} ${l.ms} ms`); for (const e of l.entries) console.log('  ', e.area, e.text); } }
  advancePeriod(g);
}
