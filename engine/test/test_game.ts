// Game API smoke test: new game, decisions, periods, serialisation; the files must equal the plain drivers' output.
import { Game, packFS } from '../src/game.ts';
import { loadImage, loadTemplate } from '../node/image.ts';
import { saveDir } from '../node/period.ts';
const img = loadImage();
const g = Game.create(loadTemplate(), img, { companies: 3, size: 1, labourMarket: 0, cycle: 1, open: false });
console.log('period', g.period, 'companies', g.companies);
const c = g.company(1);
console.log('price', c.get('price', 1), c.get('price', 2), c.get('price', 3), 'maintenance', c.get('maintenanceRate'));
g.setDecision(1, 2, 'price', 99.5, 1);
g.setDecision(2, 1, 'maintenanceRate', 80);
g.chooseAlternative(1, 2);
try { g.setDecision(1, 1, 'maintenanceRate', 120); console.log('NO ERROR?'); } catch (e) { console.log('rejected:', (e as Error).message); }
const blob = g.serialize();
const g2 = Game.load(blob, img);
console.log('blob bytes', blob.length, 'roundtrip equal', Buffer.compare(Buffer.from(packFS(g2.fs)), Buffer.from(blob)) === 0);
for (let i = 0; i < 2; i++) console.log('computed period ->', g2.computePeriod());
console.log('company 1 price p1 now', g2.company(1).get('price', 1));
saveDir(g2.fs, process.argv[2] ?? '/tmp/tg_out');
