// RULES2026 #30: a dismissal given in this period can be withdrawn until the period is computed (1997: blocked).
import { Game, staff, advancePeriod } from '../src/index.ts';
import { loadImage, loadTemplate } from '../node/image.ts';
const img = loadImage();
let fails = 0;
const check = (ok: boolean, what: string) => { console.log(`  ${ok ? 'ok  ' : 'FAIL'} ${what}`); if (!ok) fails++; };
for (const rules of [2026, 1997] as const) {
  const g = Game.create(loadTemplate(), img, { companies: 2, size: 1, labourMarket: 0, cycle: 1, open: false, rules });
  advancePeriod(g);
  const o = { u: 1, alt: 1 };
  staff.openPersonnel(g, o);
  const list0 = staff.staffList(g, o), idx = list0.findIndex(p => p.pending.length === 0);
  const path = g.fs.resolve(['ARBDAT', 'PERSDAT', `MU1_P${g.period}.DAT`]);
  const before = g.fs.readFile(path)!.slice();
  const r1 = staff.dismiss(g, o, [idx]);
  const p1 = staff.staffList(g, o)[idx];
  check(r1.persons[0].changed && p1.pending.some(m => m.kind === 'dismissal'), `[${rules}] dismissed`);
  const r2 = staff.undoMeasure(g, o, [idx], 'dismissal');
  const p2 = staff.staffList(g, o)[idx];
  if (rules === 2026) {
    check(!r2.persons[0].blocked && p2.pending.length === 0, '[2026] dismissal withdrawn');
    const after = g.fs.readFile(path)!;
    const diff = [...after].map((b, i) => (b !== before[i] ? i : -1)).filter(i => i >= 0);
    const lgDiff = Math.abs(p2.lg - list0[idx].lg);
    check(diff.every(i => i >= idx * 95 && i < (idx + 1) * 95) && lgDiff < 1e-9, `[2026] staff file restored (bytes changed: ${diff.length}, LG difference ${lgDiff})`);
    // the next period keeps the person
    const n = staff.staffList(g, o).length; advancePeriod(g); staff.openPersonnel(g, o);
    check(staff.staffList(g, o).some(p => p.pnr === p1.pnr), '[2026] the person is still employed after the period');
    // a resignation by the employee (set by the period computation) and a dismissal of an earlier period stay final
    const res = staff.staffList(g, o).findIndex(p => p.pending.some(m => m.kind === 'dismissal'));
    check(res >= 0, '[2026] the period computation produced resignations');
    const r3 = staff.undoMeasure(g, o, [res], 'dismissal');
    check(r3.persons[0].blocked === 3, '[2026] a resignation cannot be withdrawn (code 3)');
    const j = staff.staffList(g, o).findIndex(p => p.pending.length === 0 && p.qual === 'b5');
    staff.dismiss(g, o, [j]); const pj = staff.staffList(g, o)[j].pnr; advancePeriod(g); staff.openPersonnel(g, o);
    const k = staff.staffList(g, o).findIndex(p => p.pnr === pj);
    if (k >= 0 && staff.staffList(g, o)[k].pending.some(m => m.kind === 'dismissal')) check(staff.undoMeasure(g, o, [k], 'dismissal').persons[0].blocked === 3, '[2026] a dismissal of an earlier period cannot be withdrawn (code 3)');
    else check(true, '[2026] (the person of the earlier dismissal has already left)');
    void n;
  } else {
    check(r2.persons[0].blocked === 3 && p2.pending.some(m => m.kind === 'dismissal'), '[1997] withdrawal blocked as in the original (code 3)');
  }
}
console.log(`dismiss undo: ${fails ? fails + ' failed' : 'all passed'}`); if (fails) process.exitCode = 1;
