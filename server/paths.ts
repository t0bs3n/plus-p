// The files a company may write during a period (shared by the server and the web client).
import type { Game } from '../engine/src/game.ts';

/** VFS paths company u may write in the current period (existing spelling kept, new files get this one):
 *  the four decision alternatives (u_<u>_temp.dat), the live personnel files (staff of the period,
 *  recruitment requests, hired applicants), their copies per alternative, the severance file, the
 *  dismissals of this period (KU<u>.DAT, rule set 2026) and the transfer counters per alternative. */
export function writablePaths(g: Game, u: number): string[] {
  const n = g.period, fs = g.fs, r = (p: string) => fs.resolve(p.split('/'));
  const out = [`ARBDAT/u_${u}_temp.dat`, `ARBDAT/PERSDAT/MU${u}_P${n}.DAT`, `ARBDAT/PERSDAT/BEN_U${u}.DAT`, `ARBDAT/PERSDAT/BES_U${u}.DAT`,
    `ARBDAT/PERSDAT/ABF${u}.DAT`, `ARBDAT/PERSDAT/KU${u}.DAT`];
  for (let k = 1; k <= 4; k++) out.push(`ARBDAT/PERSDAT/TMP/MU${u}.T${k}`, `ARBDAT/PERSDAT/TMP/BESCH/BEN_U${u}.T${k}`,
    `ARBDAT/PERSDAT/TMP/BESCH/BES_U${u}.T${k}`, `ARBDAT/FIN/ums${u}_${k}.idt`);
  return out.map(r);
}
