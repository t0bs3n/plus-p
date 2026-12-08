// Smoke test of the public entry point: new game (2026), market research, preview, advance.
import { Game, advancePeriod, buyMarketResearch, preview, staff, hiring } from '../src/index.ts';
import { loadImage, loadTemplate } from '../node/image.ts';
const img = loadImage();
const g = Game.create(loadTemplate(), img, { companies: 4, size: 1, labourMarket: 1, cycle: 1 });
console.log('period', g.period, 'rules', JSON.parse(new TextDecoder().decode(g.fs.readFile('_plusp.json')!)).rules);
console.log('market research', buyMarketResearch(g, 1), buyMarketResearch(g, 1));
g.setDecision(1, 2, 'price', 75, 1);
const t0 = Date.now();
const pv = preview(g, img, 1, 2);
console.log('preview period', pv.period, 'price', pv.company.get('price', 1), `(${Date.now() - t0} ms)`, 'report lines', pv.report.split('\n').length);
console.log('game unchanged by preview:', g.period, g.alternative(1, 2).get('price', 1));
console.log('staff of company 1:', staff.staffList(g, { u: 1 }).length, 'requests:', hiring.listRequests(g, 1).length);
g.chooseAlternative(1, 2);
console.log('advance ->', advancePeriod(g), 'price now', g.company(1).get('price', 1));
console.log(pv.report.split('\n').slice(0, 40).join('\n'));
