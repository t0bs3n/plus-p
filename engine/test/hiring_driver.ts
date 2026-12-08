// Driver for test_hiring.py: runs hiring actions on game directories.
// usage: node hiring_driver.ts CASES.json RESULTS.json
// CASES.json: [{ dir, out, ops: [{ fn, args, seed? }] }]; every case loads `dir`, runs the ops in order and
// writes the game to `out`. RESULTS.json: per case the ops' return values (or { error }).
import { readFileSync, writeFileSync } from 'node:fs';
import { Game } from '../src/game.ts';
import { loadDir, saveDir } from '../node/period.ts';
import * as H from '../src/actions/hiring.ts';

const cases = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const results: any[] = [];
for (const c of cases) {
  const game = new Game(loadDir(c.dir), null as any);
  const res: any[] = [];
  for (const op of c.ops) {
    try {
      const fn = (H as any)[op.fn];
      if (typeof fn !== 'function') throw new Error('unknown action ' + op.fn);
      const args = [...op.args];
      if (op.fn === 'autoRequests') {
        const rnd = new H.Random(op.seed ?? 0);
        args[2] = { ...(args[2] ?? {}), random: rnd };     // autoRequests(game, u, counts, opts)
        res.push({ value: fn(game, ...args), seed: rnd.seed });
      } else res.push({ value: fn(game, ...args) ?? null });
    } catch (e) {
      res.push({ error: `${(e as Error).constructor.name}: ${(e as Error).message}` });
    }
  }
  saveDir(game.fs, c.out);
  results.push(res);
}
writeFileSync(process.argv[3], JSON.stringify(results));
