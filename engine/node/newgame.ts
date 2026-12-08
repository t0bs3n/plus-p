// Node driver: 'Neues Spiel' with the translated engine.  usage: node newgame.ts FRESHDIR OUTDIR N SIZE AM KONJ
import * as rt from '../rt/rt.ts';
import { P } from '../gen/index.ts';
import { neues_spiel } from '../gen/neuesspiel.ts';
import { loadDir, saveDir, machine } from './period.ts';

export function newGame(fs: rt.VFS, n: number, size: number, am: number, konj: number, leader = rt.encode('Planspielleiter', 'cp437')) {
  const m = machine(fs);
  P.P15_48d2(m); P.P18_2164(m, 0);
  const r = neues_spiel(m, n, leader, size, am, konj);
  for (const f of m.files.values()) f.close();
  return r;
}
if (process.argv[1]?.endsWith('newgame.ts')) {
  const [src, out, n, size, am, konj] = process.argv.slice(2);
  const fs = loadDir(src);
  console.log('result', newGame(fs, +n, +size, +am, +konj));
  saveDir(fs, out);
}
