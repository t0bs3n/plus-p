// PLUS-P engine: public entry point for the web front end and for tools.
// Everything the front end needs: the Game, the player actions, the period cycle and the preview.
import * as rt from '../rt/rt.ts';
import { Game, Record, cloneFS, settings, makeMachine, type Image } from './game.ts';
import { commitAllChosenAlternatives } from './actions/hiring.ts';

export * from './game.ts';
export * as hiring from './actions/hiring.ts';
export * as staff from './actions/staff.ts';
export { FIELDS, RECORD_SIZES } from '../data/fields.ts';

/** The leader's 'Neue Periode' as the new version runs it: under rule set 2026 the personnel files of
 *  each company's CHOSEN alternative are put in place first (SPIELER.md 5 no. 23); then the period. */
export function advancePeriod(game: Game): number {
  if ((settings(game.fs).rules ?? 1997) >= 2026) commitAllChosenAlternatives(game);
  const n = game.computePeriod();
  // after a period every alternative starts from the same personnel state: the live files hold alternative 1
  // (fixes stale markers in _hiring.json, which made edits to alternative 1 get lost in the next period)
  const d = game.fs.readFile('_hiring.json');
  if (d) {
    const j = JSON.parse(new TextDecoder().decode(d));
    j.live = {};
    game.fs.writeFile('_hiring.json', new TextEncoder().encode(JSON.stringify(j)));
  }
  return n;
}

/** Market research report (menu 506). The original books the cost into all four alternatives the moment
 *  the menu is opened; the new version asks first (front end) and then does the same booking, so the
 *  report is bought once per company and period whichever alternative is chosen. */
export function buyMarketResearch(game: Game, u: number): { cost: number; already: boolean } {
  const price = game.environment().get('marketResearchPrice') as number;
  const already = (game.alternative(u, 1).get('marketResearchBought') as number) !== 0;
  for (let alt = 1; alt <= 4; alt++) {
    const rec = game.alternative(u, alt);
    rec.set('marketResearchBought', 1);
    rec.set('marketResearchCost', price);
    game.saveAlternative(u, alt, rec);
  }
  return { cost: already ? 0 : price, already };
}

export interface Preview { period: number; company: Record; previous: Record; report: string; }

/** Preview of the coming period for company u with its alternative alt, computed by the real period
 *  computation on a copy of the game (replaces the 'Modellrechnung' of the original, ENTSCHEIDUNGEN.md
 *  no. 30). The other companies are assumed to repeat their last period's decisions (the unchanged
 *  state copy, record 5 of u_N_temp.dat), so nothing of their current input leaks into the preview. */
export function preview(game: Game, img: Image, u: number, alt: number): Preview {
  const g = new Game(cloneFS(game.fs), img);
  for (let v = 1; v <= g.companies; v++) {
    if (v === u) { g.chooseAlternative(v, alt); continue; }
    const temp = g.fs.readFile(g.fs.resolve(['ARBDAT', `u_${v}_temp.dat`]))!;
    const unchanged = new Record('company', temp.slice(4 * 3263, 5 * 3263));
    g.saveAlternative(v, 1, unchanged);
    g.chooseAlternative(v, 1);
  }
  advancePeriod(g);
  const rep = g.fs.readFile(g.fs.resolve(['ARBDAT', `ber_${u}.txt`]));
  return {
    period: g.period, company: g.company(u), previous: g.company(u, 'previous'),
    report: rep ? rt.decode(rep, 'cp437') : '',
  };
}

export { makeMachine };
