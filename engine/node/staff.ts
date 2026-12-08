// Node driver for the staff actions: load a game directory, run a list of actions, write the directory back.
// usage: node staff.ts GAMEDIR ACTIONS.json [RESULT.json]
//   ACTIONS.json: [{ "fn": "qualify", "opts": { "u": 1, "alt": 1, "rules": 1997 }, "args": [[0, 3], true] }, ...]
//   fn = any export of src/actions/staff.ts; the results (or { "error": message }) go to RESULT.json or stdout.
import { readFileSync, writeFileSync } from 'node:fs';
import { Game } from '../src/game.ts';
import * as staff from '../src/actions/staff.ts';
import { loadImage } from './image.ts';
import { loadDir, saveDir } from './period.ts';

const [gamedir, actionsFile, resultFile] = process.argv.slice(2);
const g = new Game(loadDir(gamedir), loadImage());
const results: any[] = [];
for (const a of JSON.parse(readFileSync(actionsFile, 'utf8'))) {
  const fn = (staff as any)[a.fn];
  if (typeof fn !== 'function') throw new Error('unknown action ' + a.fn);
  try { results.push(fn(g, a.opts, ...(a.args ?? []))); }
  catch (e) { results.push({ error: (e as Error).message, kind: (e as Error).constructor.name }); }
}
saveDir(g.fs, gamedir);
const out = JSON.stringify(results);
if (resultFile) writeFileSync(resultFile, out); else console.log(out);
