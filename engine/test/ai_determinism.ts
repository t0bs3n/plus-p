// decide() must be deterministic for a given seed: two identical runs give byte-identical games
import { Game, advancePeriod, packFS } from '../src/index.ts';
import { decide, PERSONALITIES } from '../src/ai.ts';
import { loadImage, loadTemplate } from '../node/image.ts';
import { createHash } from 'node:crypto';
const img = loadImage(), tpl = loadTemplate();
function run(seed: number, rules: 1997 | 2026) {
  const g = Game.create(tpl, img, { companies: 5, size: 1, labourMarket: 2, cycle: 0, rules });
  for (let k = 0; k < 4; k++) { for (let u = 1; u <= 5; u++) decide(g, u, { personality: PERSONALITIES[u - 1], seed }); advancePeriod(g); }
  return createHash('sha256').update(packFS(g.fs)).digest('hex').slice(0, 16);
}
for (const rules of [1997, 2026] as const) {
  const a = run(11, rules), b = run(11, rules), c = run(12, rules);
  console.log(rules, 'same seed:', a === b ? 'identical' : 'DIFFERENT', a, b, '| other seed:', c === a ? 'identical' : 'different', c);
}
