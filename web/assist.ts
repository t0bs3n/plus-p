// Helpers of the guided front end, computed from the game data only (no engine change):
//  - the situation of each area (key figures, warnings as traffic lights) for the current alternative;
//  - 'Abgleich auf Knopfdruck': production to the sales plan, raw materials to the production, personnel for the plan;
//  - 'Vorschlag': the balanced computer opponent (engine/src/ai.ts decide) run on a CLONE of the game for the
//    player's company, with its proposals per area and the reasons from its log;
//  - what changed in the last period and why, as far as the records show it.
import { Game, Record, cloneFS, field, decisionRange, settings, staff, hiring, buyMarketResearch } from '../engine/src/index.ts';
import { decide, type DecisionLog, type DecisionLogEntry } from '../engine/src/ai.ts';

export type Area = 'sales' | 'production' | 'personnel' | 'finance';
export const AREAS: Area[] = ['sales', 'production', 'personnel', 'finance'];
export type Level = 'ok' | 'warn' | 'bad';
export interface Warning { area: Area; level: Level; de: string; en: string; field?: string }

const P3 = [1, 2, 3], T4 = [1, 2, 3, 4], K4 = [1, 2, 3, 4], Q3 = [1, 2, 3], G5 = [1, 2, 3, 4, 5];
const PN = ['A', 'B', 'C'];
const sum = (a: number[]) => a.reduce((s, x) => s + x, 0);
const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x));
export const num = (r: Record, id: string, ...idx: number[]) => { const v = r.get(id, ...idx); return typeof v === 'number' ? v : Number(v); };
const MIN_PER_PERSON = 480 * 60;   // minutes of a person at LG 100 in a period (tariff hours)

/** decision fields per area (the fields the 'Vorschlag' copies and the detail tables show) */
export const AREA_FIELDS: { [a in Area]: string[] } = {
  sales: ['price', 'plannedSales', 'advertisingBudget', 'advertisingShare', 'salesPromotionShare', 'directMailShare',
    'distributionBudget', 'logisticsShare', 'warehouseShare', 'travellingSalesShare', 'productPolicyBudget', 'innovationShare', 'variationShare', 'serviceShare'],
  production: ['rawMaterialOrder', 'rawMaterialPriceOffer', 'bsPurchase', 'plannedProduction', 'merchandisePurchase', 'machinesOrdered', 'productionPreference', 'maintenanceRate'],
  personnel: [],
  finance: ['newOvernightDeposit', 'newMediumTermDeposit', 'newLongTermDeposit', 'newSecurities', 'debtorDiscountRate', 'newMediumTermCredit', 'newLongTermCredit', 'immediatePaymentShare'],
};

/** all index combinations of a field */
function indices(id: string): number[][] {
  const dims = field('company', id).dims ?? [];
  let out: number[][] = [[]];
  for (const d of dims) { const n: number[][] = []; for (const o of out) for (let i = d.from; i <= d.to; i++) n.push([...o, i]); out = n; }
  return out;
}
/** copy the fields of `ids` from one company record into another */
export function copyFields(from: Record, to: Record, ids: string[]) {
  for (const id of ids) for (const ix of indices(id)) to.set(id, from.get(id, ...ix) as number | string, ...ix);
}

// ------------------------------------------------------------------ context
export interface Ctx { g: Game; u: number; alt: number; A: Record; C: Record; env: Record; fin: Record; rules: number }
export function ctx(g: Game, u: number, alt: number): Ctx {
  return { g, u, alt, A: g.alternative(u, alt), C: g.company(u), env: g.environment(), fin: g.fin(u), rules: settings(g.fs).rules ?? 1997 };
}
const order = (A: Record) => [1, 2, 3].map(r => PN.indexOf(String(A.get('productionPreference', r))) + 1).filter(p => p >= 1);

/** the production rule of the period computation on planned quantities (as in ai.ts): produced quantities */
function produce(env: Record, plan: number[], ord: number[], H0: number[], raw0: number[]): number[] {
  const H = H0.slice(), R = raw0.slice(), out = [0, 0, 0];
  for (const p of ord.length === 3 ? ord : P3) {
    let x = Infinity;
    for (const k of K4) { const use = num(env, 'rawMaterialPerUnit', p, k); if (use > 0) x = Math.min(x, R[k - 1] / use); }
    for (const t of T4) { const tm = num(env, 'machineTimePerUnit', p, t); if (tm > 0) x = Math.min(x, H[t - 1] / tm); }
    const q = Math.max(0, Math.min(plan[p - 1], Math.trunc(x + 0.01)));
    out[p - 1] = q;
    for (const k of K4) R[k - 1] -= q * num(env, 'rawMaterialPerUnit', p, k);
    for (const t of T4) H[t - 1] -= q * num(env, 'machineTimePerUnit', p, t);
  }
  return out;
}

/** production facts of the alternative: machine KE needed and usable, staff limit, raw materials */
export function productionFacts(c: Ctx) {
  const { A, C, env } = c;
  const plan = P3.map(p => num(A, 'plannedProduction', p));
  const maint = num(A, 'maintenanceRate') || 100;
  const cap = T4.map(t => num(C, 'productiveCapacity', t));
  const usable = cap.map(x => Math.floor(x * maint / 100));
  const need = T4.map(t => sum(P3.map(p => num(env, 'machineTimePerUnit', p, t) * plan[p - 1])));
  const staffLimit = T4.map(t => {
    let lim = Infinity;
    for (const g of G5) { const wm = num(env, 'workerMinutesPerMachineMinute', t, g); if (wm > 0) lim = Math.min(lim, num(A, 'staffMinutes', t, g) / wm); }
    return lim === Infinity ? 0 : lim;
  });
  const rawAvail = K4.map(k => num(C, 'rawMaterialStock', k) + num(C, 'rawMaterialDelivered', k));
  const rawNeed = K4.map(k => sum(P3.map(p => plan[p - 1] * num(env, 'rawMaterialPerUnit', p, k))));
  const prodMachines = T4.map(t => machines(C, t).filter(m => m.rem !== m.total).length);
  const bsNeed = Q3.map(q => sum(T4.map(t => prodMachines[t - 1] * num(env, 'bsNeedPerMachine', t, q))));
  const bsAvail = Q3.map(q => num(C, 'bsStock', q) + num(A, 'bsPurchase', q));
  const feasible = produce(env, plan, order(A), T4.map(t => Math.min(usable[t - 1], staffLimit[t - 1])), rawAvail);
  return { plan, maint, cap, usable, need, staffLimit, rawAvail, rawNeed, bsNeed, bsAvail, feasible, prodMachines };
}
export function machines(C: Record, t: number) {
  const out: { slot: number; rem: number; total: number }[] = [];
  const n = num(C, 'machineCount', t);
  for (let s = 1; s <= Math.min(20, n); s++) out.push({ slot: s, rem: num(C, 'machineRemainingLife', t, s), total: num(C, 'machineTotalLife', t, s) });
  return out;
}

/** free machine slots of type t for the order (SPIELER.md no. 8, corrected): 20 minus the machines of the state
 *  after the last period, plus those that leave at the end of this period (remaining life 0 or marked for
 *  scrapping in alternative A); the period computation caps the order at the same number (LE1 P7_3e34) */
export function freeSlots(C: Record, A: Record, t: number): number {
  const leave = machines(C, t).filter(m => num(A, 'machineRemainingLife', t, m.slot) === 0 || num(A, 'machineScrapFlag', t, m.slot) === 1).length;
  return Math.max(0, 20 - num(C, 'machineCount', t) + leave);
}

/** rough cash plan of the coming period (the formula the computer opponents use, ai.ts finance) */
export function cashPlan(c: Ctx) {
  const { A, C, env, fin } = c;
  const disc = num(A, 'debtorDiscountRate'), maxDisc = num(env, 'maxCashDiscount') || 0.04;
  const emin = num(env, 'earlyPayerShareMin'), emax = num(env, 'earlyPayerShareMax') || emin;
  const early = clamp(emin + (emax - emin) * (maxDisc > 0 ? disc / maxDisc : 0), 0, 1);
  const sales = P3.map(p => {
    const avail = num(C, 'productStock', p) + num(A, 'plannedProduction', p) + num(A, 'merchandisePurchase', p);
    return Math.max(0, Math.min(num(A, 'plannedSales', p), avail, Math.max(num(C, 'realisedSales', p), 1) * 1.1));
  });
  const revenue = sum(P3.map(p => sales[p - 1] * num(A, 'price', p)));
  const raw = sum(K4.map(k => num(A, 'rawMaterialOrder', k) * num(A, 'rawMaterialPriceOffer', k)));
  const bs = sum(Q3.map(q => num(A, 'bsPurchase', q) * num(env, 'bsPrice', q)));
  const merch = sum(P3.map(p => num(A, 'merchandisePurchase', p) * num(env, 'merchandisePrice', p)));
  const mach = sum(T4.map(t => num(A, 'machinesOrdered', t) * num(env, 'newMachinePrice', t)));
  const purchases = raw + bs + merch + mach + num(C, 'storageRent');
  const marketing = sum(P3.map(p => num(A, 'advertisingBudget', p) + num(A, 'distributionBudget', p) + num(A, 'productPolicyBudget', p)));
  const mr = num(A, 'marketResearchBought') ? (num(A, 'marketResearchCost') || num(env, 'marketResearchPrice')) : 0;
  const due = num(fin, 'interestDue', 1) + num(fin, 'mediumRepaymentDue', 1) + num(fin, 'longRepaymentDue', 1) + num(C, 'overdraft');
  const back = num(C, 'overnightDeposit') + num(C, 'securities') + num(fin, 'mediumDepositMaturity', 1) + num(fin, 'longDepositMaturity', 1) + num(fin, 'interestIncomeSchedule', 1);
  const share = clamp(num(A, 'immediatePaymentShare'), 0, 1);
  const credits = num(A, 'newMediumTermCredit') + num(A, 'newLongTermCredit');
  const deposits = num(A, 'newOvernightDeposit') + num(A, 'newMediumTermDeposit') + num(A, 'newLongTermDeposit') + num(A, 'newSecurities');
  const before = num(C, 'cash') + num(C, 'receivables') + back + revenue * early - num(C, 'tradePayables')
    - num(C, 'personnelCostTotal') - marketing - mr - num(C, 'maintenanceCost') - num(C, 'scrappingCost') - due - Math.max(0, num(fin, 'tax'))
    - share * purchases * (1 - num(env, 'supplierDiscount'));
  const end = before + credits - deposits;
  const buffer = Math.max(150000, 0.06 * revenue);
  const equity = num(C, 'subscribedCapital') + num(C, 'reserves') - num(C, 'lossCarriedForward');
  const debt = num(C, 'longTermCredits') + num(C, 'mediumTermCredits') + num(C, 'overdraft');
  const headroom = Math.max(0, equity * num(env, 'creditLimitFactor') - debt);
  return { revenue, purchases, marketing, end, before, buffer, headroom, credits, deposits };
}

// ------------------------------------------------------------------ personnel facts
export function personnelFacts(c: Ctx) {
  const so = { u: c.u, alt: c.alt };
  const list = staff.staffList(c.g, so);
  const dep = staff.deployment(c.g, so);
  const cov = G5.map(g => {
    const cells = dep.production.filter(x => x.qual === staff.QUAL_CODES[g - 1]);
    const req = sum(cells.map(x => x.required)), have = sum(cells.map(x => Math.min(x.available, x.required)));
    return { req, have, short: sum(cells.map(x => Math.max(0, x.required - x.available))) };
  });
  const reqAll = sum(cov.map(x => x.req)), haveAll = sum(cov.map(x => x.have));
  const adminReq = sum(dep.admin.map(x => x.required)), adminHave = sum(dep.admin.map(x => Math.min(x.persons, x.required)));
  const culture = list.length ? sum(list.map(p => p.culture)) / list.length : 1;
  const lg = list.length ? sum(list.map(p => p.lg)) / list.length : 100;
  const undeployed = list.filter(p => !p.deployed && !p.sick && !p.pending.some(m => m.kind === 'qualification'));
  const apps = safe(() => hiring.listApplicants(c.g, c.u).applicants, []);
  const reqs = safe(() => hiring.listRequests(c.g, c.u), []);
  const training = list.filter(p => p.pending.some(m => m.kind === 'training'));
  return { list, dep, cov, coverage: reqAll > 0 ? haveAll / reqAll : 1, adminCoverage: adminReq > 0 ? adminHave / adminReq : 1, culture, lg, undeployed, apps, reqs, training };
}
function safe<T>(f: () => T, d: T): T { try { return f(); } catch { return d; } }
/** requested persons per qualification a0..b5 */
export function requestCounts(g: Game, u: number): number[] {
  const out = Array(11).fill(0);
  for (const r of safe(() => hiring.listRequests(g, u), [])) if (r.qualification >= 0 && r.qualification <= 10) out[r.qualification] += r.count;
  return out;
}
/** set the requested number of persons of one qualification (keeps channel, wage etc. of an existing request) */
export function setRequestCount(g: Game, u: number, q: number, count: number) {
  count = Math.max(0, Math.min(99, Math.round(count)));
  const of = () => hiring.listRequests(g, u).filter(r => r.qualification === q);
  let rs = of();
  const have = sum(rs.map(r => r.count));
  if (have === count) return;
  if (count === 0) { while ((rs = of()).length) hiring.deleteRequest(g, u, rs[rs.length - 1].index); return; }
  if (!rs.length) { hiring.addRequest(g, u, { qualification: q, count }); return; }
  const last = rs[rs.length - 1], others = have - last.count;
  if (count - others >= 1) { hiring.editRequest(g, u, last.index, { count: count - others }); return; }
  while ((rs = of()).length) hiring.deleteRequest(g, u, rs[rs.length - 1].index);
  hiring.addRequest(g, u, { qualification: q, count });
}
/** in-house training: bring the number of persons in training to n (lowest performance first; 10 points) */
export function setTrainingCount(g: Game, u: number, alt: number, n: number): { changed: number; blocked: number } {
  const so = { u, alt };
  const list = staff.staffList(g, so);
  const inT = list.filter(p => p.pending.some(m => m.kind === 'training'));
  if (n > inT.length) {
    const cand = list.filter(p => p.checks.train === 0 && !p.pending.length && !p.sick && p.leavePeriod === null).sort((a, b) => a.lg - b.lg).slice(0, n - inT.length);
    const r = staff.train(g, so, cand.map(p => p.idx), 10);
    return { changed: r.persons.filter(x => x.changed).length, blocked: r.persons.filter(x => x.blocked).length };
  }
  if (n < inT.length) {
    const r = staff.train(g, so, inT.slice(n).map(p => p.idx), 0);
    return { changed: r.persons.filter(x => x.changed).length, blocked: r.persons.filter(x => x.blocked).length };
  }
  return { changed: 0, blocked: 0 };
}

// ------------------------------------------------------------------ warnings
const fmt = (v: number, lang: 'de' | 'en', d = 0) => new Intl.NumberFormat(lang === 'de' ? 'de-DE' : 'en-GB', { minimumFractionDigits: d, maximumFractionDigits: d }).format(v);
export function warnings(c: Ctx, areas: Area[] = AREAS): Warning[] {
  const out: Warning[] = [];
  const w = (area: Area, level: Level, de: string, en: string, f?: string) => out.push({ area, level, de, en, field: f });
  const F = (v: number) => fmt(v, 'de'), E = (v: number) => fmt(v, 'en');
  const { A, C } = c;
  if (areas.includes('sales')) {
    for (const p of P3) {
      const stock = num(C, 'productStock', p), avail = stock + num(A, 'plannedProduction', p) + num(A, 'merchandisePurchase', p);
      const ps = num(A, 'plannedSales', p), last = num(C, 'realisedSales', p);
      if (ps > avail + 0.5) w('sales', 'warn', `${PN[p - 1]}: Geplanter Absatz ${F(ps)} ist mehr als verfügbar (${F(avail)} aus Lager, Produktion und Handelsware).`, `${PN[p - 1]}: planned sales ${E(ps)} exceed what is available (${E(avail)} from stock, production and goods for resale).`, `plannedSales-${p}`);
      if (last > 0 && avail < 0.6 * last) w('sales', 'warn', `${PN[p - 1]}: Lager läuft leer. Verfügbar sind ${F(avail)}, verkauft wurden zuletzt ${F(last)}.`, `${PN[p - 1]}: stock running empty. ${E(avail)} available, ${E(last)} sold last period.`, `plannedProduction-${p}`);
      const endStock = avail - Math.min(ps, avail, Math.max(last, 1) * 1.1);
      if (endStock > Math.max(2000, 1.2 * Math.max(last, 1))) w('sales', 'warn', `${PN[p - 1]}: Lager läuft voll. Am Periodenende bleiben voraussichtlich etwa ${F(Math.round(endStock))} Stück liegen.`, `${PN[p - 1]}: stock filling up. About ${E(Math.round(endStock))} units are likely to be left at the end of the period.`, `plannedSales-${p}`);
      const price = num(A, 'price', p), proh = num(c.env, 'prohibitivePrice', p);
      if (proh > 0 && price >= proh) w('sales', 'bad', `${PN[p - 1]}: Der Preis liegt beim Höchstpreis des Marktes (${F(proh)} DM); dort kauft niemand mehr.`, `${PN[p - 1]}: the price is at the market's maximum price (${E(proh)} DM); nobody buys there.`, `price-${p}`);
      const p0 = num(C, 'price', p);
      if (p0 > 0 && Math.abs(price / p0 - 1) > 0.15) w('sales', 'warn', `${PN[p - 1]}: Preisänderung um ${F(Math.round((price / p0 - 1) * 100))} %. Große Sprünge kosten Image.`, `${PN[p - 1]}: price change of ${E(Math.round((price / p0 - 1) * 100))} %. Large jumps cost image.`, `price-${p}`);
    }
  }
  if (areas.includes('production')) {
    const f = productionFacts(c);
    for (const t of T4) {
      if (f.need[t - 1] > f.usable[t - 1] + 0.5) w('production', 'bad', `Maschinentyp ${t}: Der Plan braucht ${F(Math.round(f.need[t - 1]))} KE, nutzbar sind ${F(f.usable[t - 1])} KE (Instandhaltung ${f.maint} %).`, `Machine type ${t}: the plan needs ${E(Math.round(f.need[t - 1]))} KE, ${E(f.usable[t - 1])} KE are usable (maintenance ${f.maint} %).`, 'plannedProduction');
      else if (f.need[t - 1] > f.staffLimit[t - 1] * 1.005 && f.need[t - 1] > 0) w('production', 'bad', `Maschinentyp ${t}: Das Personal reicht nur für ${F(Math.floor(f.staffLimit[t - 1]))} von ${F(Math.round(f.need[t - 1]))} KE.`, `Machine type ${t}: the staff covers only ${E(Math.floor(f.staffLimit[t - 1]))} of ${E(Math.round(f.need[t - 1]))} KE.`, 'plannedProduction');
    }
    for (const k of K4) if (f.rawNeed[k - 1] > f.rawAvail[k - 1] + 0.5) w('production', 'bad', `Rohstoff ${k}: Der Plan braucht ${F(Math.round(f.rawNeed[k - 1]))}, vorhanden sind ${F(f.rawAvail[k - 1])}. Bestellungen kommen erst in der nächsten Periode.`, `Raw material ${k}: the plan needs ${E(Math.round(f.rawNeed[k - 1]))}, ${E(f.rawAvail[k - 1])} are on hand. Orders arrive only next period.`, `rawMaterialOrder-${k}`);
    for (const q of Q3) if (f.bsNeed[q - 1] > f.bsAvail[q - 1] + 0.5) w('production', 'warn', `Betriebsstoff ${q}: Bedarf ${F(Math.ceil(f.bsNeed[q - 1]))}, vorhanden mit Bestellung ${F(f.bsAvail[q - 1])}.`, `Operating supplies ${q}: need ${E(Math.ceil(f.bsNeed[q - 1]))}, on hand with the order ${E(f.bsAvail[q - 1])}.`, `bsPurchase-${q}`);
    const util = Math.max(...T4.map(t => (f.cap[t - 1] > 0 ? f.need[t - 1] / f.cap[t - 1] : 0)));
    if (util * 100 > f.maint + 0.5 && f.need.every((x, i) => x <= f.usable[i] + 0.5) === false) { /* reported per type above */ }
    const ending = sum(T4.map(t => machines(C, t).filter(m => m.rem <= 1).length));
    const ordered = sum(T4.map(t => num(A, 'machinesOrdered', t)));
    if (ending > 0 && ordered === 0) w('production', 'warn', `${F(ending)} Maschinen scheiden in den nächsten zwei Perioden aus, und es sind keine neuen bestellt.`, `${E(ending)} machines leave within the next two periods and no new ones are ordered.`, 'machinesOrdered');
  }
  if (areas.includes('personnel')) {
    const pf = personnelFacts(c);
    G5.forEach(g => {
      const x = pf.cov[g - 1];
      if (x.short > 5000) w('personnel', 'bad', `${staff.QUAL_CODES[g - 1]}: Für den Produktionsplan fehlen etwa ${F(Math.ceil(x.short / MIN_PER_PERSON))} Personen (${F(Math.round(x.short / 60))} Stunden).`, `${staff.QUAL_CODES[g - 1]}: the production plan lacks about ${E(Math.ceil(x.short / MIN_PER_PERSON))} persons (${E(Math.round(x.short / 60))} hours).`);
      else if (x.short > 0) w('personnel', 'warn', `${staff.QUAL_CODES[g - 1]}: Das Personal ist knapp (${F(Math.round(x.short / 60))} Stunden fehlen).`, `${staff.QUAL_CODES[g - 1]}: staff is tight (${E(Math.round(x.short / 60))} hours missing).`);
    });
    if (pf.adminCoverage < 0.9) w('personnel', 'warn', `Verwaltung und Vertrieb sind nur zu ${F(Math.round(pf.adminCoverage * 100))} % besetzt. Das senkt den Absatz.`, `Administration and sales are only ${E(Math.round(pf.adminCoverage * 100))} % staffed. This lowers sales.`);
    if (pf.undeployed.length) w('personnel', 'warn', `${F(pf.undeployed.length)} Personen sind noch nicht eingesetzt.`, `${E(pf.undeployed.length)} persons are not deployed yet.`);
    const open = pf.apps.filter(a => !a.hire && !a.hired && !a.blocked).length;
    if (open) w('personnel', 'ok', `${F(open)} Bewerber warten auf eine Entscheidung (ohne Einstellung gehen sie zurück an den Arbeitsmarkt).`, `${E(open)} applicants are waiting for a decision (without hiring they return to the labour market).`);
  }
  if (areas.includes('finance')) {
    const cp = cashPlan(c);
    if (cp.end < 0) w('finance', 'bad', `Die Kasse wird voraussichtlich negativ (etwa ${F(Math.round(cp.end / 1000))} TDM). Dann nimmt das Programm einen teuren Überbrückungskredit auf.`, `Cash is likely to go negative (about ${E(Math.round(cp.end / 1000))} TDM). The program then takes an expensive bridging loan.`, 'newMediumTermCredit');
    else if (cp.end < cp.buffer) w('finance', 'warn', `Die Kasse wird knapp (Schätzung etwa ${F(Math.round(cp.end / 1000))} TDM am Periodenende).`, `Cash is getting tight (estimate about ${E(Math.round(cp.end / 1000))} TDM at the end of the period).`, 'newMediumTermCredit');
    if (cp.credits > 0 && cp.credits >= cp.headroom) w('finance', 'bad', `Die neuen Kredite (${F(Math.round(cp.credits / 1000))} TDM) liegen nicht unter dem Kreditspielraum (${F(Math.round(cp.headroom / 1000))} TDM) und werden so nicht gewährt.`, `The new loans (${E(Math.round(cp.credits / 1000))} TDM) are not below the credit headroom (${E(Math.round(cp.headroom / 1000))} TDM) and will not be granted.`, 'newMediumTermCredit');
    if (num(C, 'overdraft') > 0) w('finance', 'warn', `Es läuft ein Überbrückungskredit von ${F(Math.round(num(C, 'overdraft') / 1000))} TDM.`, `A bridging loan of ${E(Math.round(num(C, 'overdraft') / 1000))} TDM is running.`);
  }
  return out;
}
export function light(ws: Warning[], area: Area): Level {
  const a = ws.filter(x => x.area === area);
  return a.some(x => x.level === 'bad') ? 'bad' : a.some(x => x.level === 'warn') ? 'warn' : 'ok';
}

// ------------------------------------------------------------------ Abgleich auf Knopfdruck
export interface Change { de: string; en: string }
const ch = (de: string, en: string): Change => ({ de, en });

/** Absatz: offer everything that is available (stock + planned production + merchandise) */
export function balanceSales(c: Ctx): Change[] {
  const out: Change[] = [];
  for (const p of P3) {
    const avail = num(c.C, 'productStock', p) + num(c.A, 'plannedProduction', p) + num(c.A, 'merchandisePurchase', p);
    const old = num(c.A, 'plannedSales', p);
    if (old !== avail) { c.A.set('plannedSales', avail, p); out.push(ch(`${PN[p - 1]}: geplanter Absatz ${fmt(old, 'de')} → ${fmt(avail, 'de')}`, `${PN[p - 1]}: planned sales ${fmt(old, 'en')} → ${fmt(avail, 'en')}`)); }
  }
  c.g.saveAlternative(c.u, c.alt, c.A);
  return out;
}

/** Produktion: the production plan to the sales plan (within machines, staff and raw materials), maintenance
 *  rate above the highest utilisation, operating materials for the productive machines, raw-material orders for
 *  the same volume next period */
export function balanceProduction(c: Ctx): Change[] {
  const { A, C, env } = c, out: Change[] = [];
  const want = P3.map(p => Math.max(0, num(A, 'plannedSales', p) - num(C, 'productStock', p) - num(A, 'merchandisePurchase', p)));
  const f0 = productionFacts(c);
  const H = T4.map(t => Math.min(f0.cap[t - 1], f0.staffLimit[t - 1]));
  const plan = produce(env, want, order(A), H, f0.rawAvail);
  for (const p of P3) {
    const old = num(A, 'plannedProduction', p);
    if (old !== plan[p - 1]) { A.set('plannedProduction', plan[p - 1], p); out.push(ch(`${PN[p - 1]}: Produktion ${fmt(old, 'de')} → ${fmt(plan[p - 1], 'de')}`, `${PN[p - 1]}: production ${fmt(old, 'en')} → ${fmt(plan[p - 1], 'en')}`)); }
    if (plan[p - 1] < want[p - 1] - 0.5) out.push(ch(`${PN[p - 1]}: ${fmt(want[p - 1] - plan[p - 1], 'de')} Stück des Absatzplans sind mit Maschinen, Personal und Rohstoffen nicht herstellbar.`, `${PN[p - 1]}: ${fmt(want[p - 1] - plan[p - 1], 'en')} units of the sales plan cannot be made with the machines, staff and raw materials.`));
  }
  const need = T4.map(t => sum(P3.map(p => num(env, 'machineTimePerUnit', p, t) * plan[p - 1])));
  const util = Math.max(0, ...T4.map(t => (f0.cap[t - 1] > 0 ? need[t - 1] / f0.cap[t - 1] : 0)));
  const rate = clamp(Math.ceil(util * 100) + 4, 60, 100), oldRate = num(A, 'maintenanceRate');
  if (rate !== oldRate) { A.set('maintenanceRate', rate); out.push(ch(`Instandhaltungssatz ${oldRate} % → ${rate} %`, `Maintenance rate ${oldRate} % → ${rate} %`)); }
  for (const q of Q3) {
    let buy = Math.max(0, Math.ceil(f0.bsNeed[q - 1] * 1.02) - num(C, 'bsStock', q));
    for (const step of [500, 1000, 1500]) if (buy > 0 && buy < step && buy >= step * 0.85) buy = step;
    buy = Math.min(10000, buy);
    const old = num(A, 'bsPurchase', q);
    if (old !== buy) { A.set('bsPurchase', buy, q); out.push(ch(`Betriebsstoff ${q}: Bestellung ${fmt(old, 'de')} → ${fmt(buy, 'de')}`, `Operating supplies ${q}: order ${fmt(old, 'en')} → ${fmt(buy, 'en')}`)); }
  }
  // raw materials ordered now arrive during the coming period and are used in the one after it: order what the
  // same volume needs then, minus what is left after this period's production
  const companies = c.g.companies, nFac = companies <= 5 ? 0.6 : companies <= 10 ? 0.4 : companies <= 15 ? 0.3 : 0.2;
  const scen = String(env.get('scenarioCode')), sizeF = scen === 'k' ? 1 : scen === 'g' ? 4 : 2;
  for (const k of K4) {
    const use = sum(P3.map(p => plan[p - 1] * num(env, 'rawMaterialPerUnit', p, k)));
    const left = f0.rawAvail[k - 1] - use;
    const maxOrder = Math.floor(Math.min(num(env, 'rawMarketVolume', k) * nFac, 100000 * sizeF));
    const old = num(A, 'rawMaterialOrder', k);
    let qty = Math.max(0, Math.round((use * 1.1 - left) / 100) * 100);
    if (qty < old) qty = Math.round((qty * 0.7 + old * 0.3) / 100) * 100;     // steady orders: jumps cost price and quantity index
    qty = clamp(qty, 0, maxOrder);
    if (old !== qty) { A.set('rawMaterialOrder', qty, k); out.push(ch(`Rohstoff ${k}: Bestellung ${fmt(old, 'de')} → ${fmt(qty, 'de')}`, `Raw material ${k}: order ${fmt(old, 'en')} → ${fmt(qty, 'en')}`)); }
    const minP = num(env, 'rawMinimumPrice', k), offer = num(A, 'rawMaterialPriceOffer', k);
    if (qty > 0 && offer <= minP) { const o = Math.round(minP * 1.45 * 100) / 100; A.set('rawMaterialPriceOffer', o, k); out.push(ch(`Rohstoff ${k}: Preisgebot auf ${fmt(o, 'de', 2)} DM (über dem Mindestpreis)`, `Raw material ${k}: price offer ${fmt(o, 'en', 2)} DM (above the minimum price)`)); }
  }
  c.g.saveAlternative(c.u, c.alt, A);
  return out;
}

/** Personal: hire applicants of levels that are short, deploy everybody who is not deployed where the gap is
 *  largest, request the persons still missing for this plan */
export function balancePersonnel(c: Ctx): Change[] {
  const out: Change[] = [], so = { u: c.u, alt: c.alt }, g = c.g, u = c.u;
  let pf = personnelFacts(c);
  // hire applicants of short levels (production a0..a4 by missing minutes, administration b0..b4 by missing persons)
  const shortA = pf.cov.map(x => x.short);
  const adminShort = [0, 1, 2, 3, 4].map(j => sum(pf.dep.admin.filter(x => x.qual === staff.QUAL_CODES[5 + j]).map(x => Math.max(0, x.required - x.persons))));
  let hires = 0;
  for (const a of [...pf.apps].sort((x, y) => y.performanceLevel - x.performanceLevel)) {
    if (a.blocked || a.hired || a.hire || a.age >= 60) continue;
    let take = false;
    if (a.qualification <= 4 && shortA[a.qualification] > 0.25 * MIN_PER_PERSON) { take = true; shortA[a.qualification] -= MIN_PER_PERSON * a.performanceLevel / 100; }
    else if (a.qualification >= 5 && a.qualification <= 9 && adminShort[a.qualification - 5] > 0) { take = true; adminShort[a.qualification - 5]--; }
    if (take && hiring.markApplicant(g, u, a.index, true).changed) hires++;
  }
  if (hires) { hiring.hireMarked(g, u); out.push(ch(`${hires} Bewerber eingestellt`, `${hires} applicants hired`)); }
  // deploy everybody who is not deployed yet
  pf = personnelFacts(ctx(g, u, c.alt));
  let deployed = 0;
  const gap = new Map<string, number>();
  for (const x of pf.dep.production) gap.set(`${x.machine}:${x.qual}`, x.required - x.available);
  const adminGap = new Map<string, number>();
  for (const x of pf.dep.admin) adminGap.set(`${x.department}:${x.qual}`, x.required - x.persons);
  const depts = ['Marketing', 'Forschung und Entwicklung', 'Vertrieb', 'Verwaltung'];
  for (const p of pf.undeployed) {
    try {
      if (p.q <= 4) {
        const t = 1 + argmax(T4.map(tt => gap.get(`${tt}:${p.qual}`) ?? 0));
        staff.deploy(g, so, p.idx, t); gap.set(`${t}:${p.qual}`, (gap.get(`${t}:${p.qual}`) ?? 0) - p.hours * 60 * p.lg / 100); deployed++;
      } else if (p.q <= 9) {
        const d = argmax(depts.map(dd => adminGap.get(`${dd}:${p.qual}`) ?? 0));
        staff.deploy(g, so, p.idx, d + 1); adminGap.set(`${depts[d]}:${p.qual}`, (adminGap.get(`${depts[d]}:${p.qual}`) ?? 0) - 1); deployed++;
      } else { staff.deploy(g, so, p.idx, 4); deployed++; }
    } catch { /* the Einsatz window refuses this person: skip */ }
  }
  if (deployed) out.push(ch(`${deployed} Personen eingesetzt`, `${deployed} persons deployed`));
  if (c.rules < 2026) staff.updateStaffMinutes(g, so);
  // requests for what is still missing (they are hired next period and work in the period after it)
  pf = personnelFacts(ctx(g, u, c.alt));
  const counts = requestCounts(g, u);
  const want = counts.slice();
  G5.forEach(gg => { want[gg - 1] = pf.cov[gg - 1].short > 0.25 * MIN_PER_PERSON ? Math.min(30, Math.ceil(pf.cov[gg - 1].short / MIN_PER_PERSON)) : 0; });
  [0, 1, 2, 3, 4].forEach(j => { want[5 + j] = Math.min(15, sum(pf.dep.admin.filter(x => x.qual === staff.QUAL_CODES[5 + j]).map(x => Math.max(0, x.required - x.persons)))); });
  const b5 = pf.list.filter(p => p.q === 10).length, hc = pf.list.length;
  want[10] = Math.max(0, (hc <= 100 ? 1 : hc <= 500 ? 2 : 3) - b5);
  want.forEach((n, q) => {
    if (n !== counts[q]) {
      try { setRequestCount(g, u, q, n); out.push(ch(`Anforderung ${staff.QUAL_CODES[q]}: ${counts[q]} → ${n}`, `Request ${staff.QUAL_CODES[q]}: ${counts[q]} → ${n}`)); } catch { /* keep the request as it is */ }
    }
  });
  return out;
}
function argmax(a: number[]) { let k = 0; for (let i = 1; i < a.length; i++) if (a[i] > a[k]) k = i; return k; }

/** Finanzen: credits to keep a buffer in the cash plan, a call deposit for a large surplus */
export function balanceFinance(c: Ctx): Change[] {
  const { A } = c, out: Change[] = [];
  const oldM = num(A, 'newMediumTermCredit'), oldD = num(A, 'newOvernightDeposit');
  A.set('newMediumTermCredit', 0); A.set('newOvernightDeposit', 0);
  c.g.saveAlternative(c.u, c.alt, A);
  const cp = cashPlan(ctx(c.g, c.u, c.alt));
  const base = cp.end;
  let credit = 0, deposit = 0;
  const room = Math.max(0, Math.floor((cp.headroom * 0.8 - 100000 - num(A, 'newLongTermCredit')) / 100000) * 100000);
  if (base < cp.buffer) credit = Math.min(9000000, room, Math.ceil((cp.buffer - base) / 100000) * 100000);
  else if (base > cp.buffer * 2.5) deposit = Math.min(9000000, Math.floor((base - cp.buffer * 1.8) / 100000) * 100000);
  A.set('newMediumTermCredit', credit); A.set('newOvernightDeposit', deposit);
  c.g.saveAlternative(c.u, c.alt, A);
  out.push(ch(`Mittelfristiger Kredit ${fmt(oldM, 'de')} → ${fmt(credit, 'de')} DM`, `Medium-term loan ${fmt(oldM, 'en')} → ${fmt(credit, 'en')} DM`));
  out.push(ch(`Tagesgeld ${fmt(oldD, 'de')} → ${fmt(deposit, 'de')} DM`, `Call deposit ${fmt(oldD, 'en')} → ${fmt(deposit, 'en')} DM`));
  if (base + credit < 0) out.push(ch('Der Kreditspielraum reicht nicht, um die Lücke ganz zu schließen.', 'The credit headroom is not enough to close the gap completely.'));
  return out;
}

// ------------------------------------------------------------------ Vorschlag (computer opponent on a clone)
export interface Proposal { period: number; alt: number; g2: Game; log: DecisionLog; rec: Record; mafo: boolean }
const AREA_OF: { [k in DecisionLogEntry['area']]: Area | 'all' } = { status: 'all', sales: 'sales', marketing: 'sales', research: 'sales', production: 'production', machines: 'production', materials: 'production', personnel: 'personnel', finance: 'finance' };
export function propose(g: Game, u: number, alt: number): Proposal {
  const g2 = new Game(cloneFS(g.fs), g.img);
  if (alt !== 1) g2.saveAlternative(u, 1, g2.alternative(u, alt));
  // the live personnel files hold the state of the alternative being edited: in the clone that is alternative 1
  const d = g2.fs.readFile('_hiring.json');
  if (d || (settings(g2.fs).rules ?? 1997) >= 2026) {
    let j: any = {}; try { j = d ? JSON.parse(new TextDecoder().decode(d)) : {}; } catch { j = {}; }
    j.live = { ...(j.live ?? {}), [u]: 1 };
    g2.fs.writeFile('_hiring.json', new TextEncoder().encode(JSON.stringify(j)));
  }
  const mafo0 = num(g.alternative(u, alt), 'marketResearchBought') !== 0;
  const log = decide(g2, u, { personality: 'balanced', seed: g.period * 101 + u * 7 });
  return { period: g.period, alt, g2, log, rec: g2.alternative(u, 1), mafo: log.summary.marketResearch && !mafo0 };
}
export function reasons(pr: Proposal, area: Area): string[] {
  return pr.log.entries.filter(e => AREA_OF[e.area] === area || (AREA_OF[e.area] === 'all' && area === 'sales')).map(e => e.text).filter(t => !t.startsWith('[debug]'));
}
/** take over the proposal of one area into alternative `alt` of the real game */
export function applyProposal(g: Game, u: number, alt: number, pr: Proposal, area: Area) {
  if (area === 'personnel') {
    const n = g.period;
    const paths = [`ARBDAT/PERSDAT/MU${u}_P${n}.DAT`, `ARBDAT/PERSDAT/BES_U${u}.DAT`, `ARBDAT/PERSDAT/BEN_U${u}.DAT`, `ARBDAT/PERSDAT/ABF${u}.DAT`];
    for (const p of paths) {
      const src = pr.g2.fs.readFile(pr.g2.fs.resolve(p.split('/')));
      if (src) g.fs.writeFile(g.fs.resolve(p.split('/')), Uint8Array.from(src));
    }
    const ums = pr.g2.fs.readFile(pr.g2.fs.resolve(['ARBDAT', 'FIN', `ums${u}_1.idt`]));
    if (ums) g.fs.writeFile(g.fs.resolve(['ARBDAT', 'FIN', `ums${u}_${alt}.idt`]), Uint8Array.from(ums));
    staff.updateStaffMinutes(g, { u, alt });
    return;
  }
  const A = g.alternative(u, alt);
  copyFields(pr.rec, A, AREA_FIELDS[area]);
  g.saveAlternative(u, alt, A);
  if (area === 'sales' && pr.mafo) buyMarketResearch(g, u);
}
/** personnel comparison (current vs proposal) */
export function personnelSummary(g: Game, u: number, alt: number, pr: Proposal) {
  const a = staff.staffList(g, { u, alt }), b = staff.staffList(pr.g2, { u, alt: 1 });
  const cnt = (l: staff.PersonView[], k: string) => l.filter(p => p.pending.some(m => m.kind === k)).length;
  const sumReq = (gg: Game) => sum(requestCounts(gg, u));
  return [
    { key: 'staff', now: a.length, then: b.length },
    { key: 'requests', now: sumReq(g), then: sumReq(pr.g2) },
    { key: 'training', now: cnt(a, 'training'), then: cnt(b, 'training') },
    { key: 'qualification', now: cnt(a, 'qualification'), then: cnt(b, 'qualification') },
    { key: 'dismissal', now: cnt(a, 'dismissal'), then: cnt(b, 'dismissal') },
    { key: 'overtime', now: a.filter(p => p.overtime > 0).length, then: b.filter(p => p.overtime > 0).length },
  ];
}

/** the AI log sentences in German (the log is written in English for debugging, ai.ts) */
export function logDe(s: string): string {
  const N = (x: string) => x.replace(/\d{1,3}(?:,\d{3})+|\d+\.\d+/g, m => m.includes(',') ? m.replace(/,/g, '.') : m.replace('.', ','));
  const rules: [RegExp, string | ((...m: string[]) => string)][] = [
    [/^The company is bankrupt; no decisions\.$/, 'Das Unternehmen ist in Konkurs; keine Entscheidungen.'],
    [/^Financial stress \(equity (.+), credit head room (.+)\): investments and marketing are cut\.$/, 'Finanzielle Anspannung (Eigenkapital $1, Kreditspielraum $2): Investitionen und Marketing werden gekürzt.'],
    [/^Market research bought \((.+)\): competitors' average prices (.+)\.$/, 'Marktforschung gekauft ($1): Durchschnittspreise der Konkurrenz $2.'],
    [/^([ABC]): price (\S+) -> (\S+) \((.+); share (.+)\); expected sales (.+)\.$/, (_, p, a, b, why, sh, d) => `${p}: Preis ${a} → ${b} (${whyDe(why)}; Marktanteil ${sh}); erwarteter Absatz ${d}.`],
    [/^Budgets \(communication \/ distribution \/ product policy\): (.+); efficient media mix\.$/, 'Budgets (Kommunikation / Distribution / Produktpolitik): $1; effizienter Mediamix.'],
    [/^The staff covers only (.+) of the volume planned two periods ahead; machine orders are scaled down\.$/, 'Das Personal deckt nur $1 der in zwei Perioden geplanten Menge; die Maschinenbestellung wird verkleinert.'],
    [/^Ordered machines (.+) \(types 1\.\.4\) for the expected volume (.+) two periods ahead\.$/, 'Maschinen bestellt $1 (Typ 1 bis 4) für die erwartete Menge $2 in zwei Perioden.'],
    [/^No machine order: the projected capacity covers the expected volume\.$/, 'Keine Maschinenbestellung: Die künftige Kapazität deckt die erwartete Menge.'],
    [/^([ABC]): (.+) units of merchandise bought at (.+) to cover a shortfall\.$/, '$1: $2 Stück Handelsware zu $3 gekauft, um eine Lücke zu decken.'],
    [/^Production (.+) \(wanted (.+)\), order (\w+), maintenance (.+?)(; staff limits machine type (.+))?\.$/, (_, a, b, o, m, _x, t) => `Produktion ${a} (gewünscht ${b}), Reihenfolge ${o}, Instandhaltung ${m}${t ? `; das Personal begrenzt Maschinentyp ${t}` : ''}.`],
    [/^Raw material orders (.+) \(stock after this period about (.+)\); operating materials (.+)\.$/, 'Rohstoffbestellung $1 (Bestand nach dieser Periode etwa $2); Betriebsstoffe $3.'],
    [/^(\d+) of (\d+) applicants hired\.$/, '$1 von $2 Bewerbern eingestellt.'],
    [/^Production staff: (\d+) transfers, overtime for (\d+) persons(; still short \(minutes\) (.+) for a0\.\.a4)?\.$/, (_, t, o, _x, s) => `Produktionspersonal: ${t} Umsetzungen, Überstunden für ${o} Personen${s ? `; es fehlen noch (Minuten) ${s} für a0 bis a4` : ''}.`],
    [/^Administration: (\d+) assignments \((\d+) transfers\) to keep the departments at their requirement\.$/, 'Verwaltung: $1 Zuordnungen ($2 Umsetzungen), damit die Abteilungen ihren Bedarf decken.'],
    [/^Culture index (.+): (\d+) in in-house training, (\d+) in qualification courses(; (\d+) surplus workers dismissed)?\.$/, (_, c, a, b, _x, d) => `Kulturindex ${c}: ${a} im Inhouse-Training, ${b} in Qualifizierung${d ? `; ${d} überzählige Arbeiter entlassen` : ''}.`],
    [/^Wages raised to the market level: (.+)\.$/, 'Löhne auf Marktniveau angehoben: $1.'],
    [/^Recruitment requests: (.+)\.$/, 'Personalanforderungen: $1.'],
    [/^Cash plan: about (.+) at the end of the period \(buffer (.+)\); (.+); suppliers paid at once: (.+?)(; customer cash discount (.+))?\.$/, (_, a, b, mid, s, _x, d) => `Finanzplan: etwa ${a} am Periodenende (Puffer ${b}); ${midDe(mid)}; Lieferanten sofort bezahlt: ${s}${d ? `; Kundenskonto ${d}` : ''}.`],
  ];
  function whyDe(w: string) {
    return w === 'sold out' ? 'ausverkauft' : w === 'nothing to sell' ? 'nichts zu verkaufen'
      : w.replace(/^sold only (.+) of the quantity offered$/, 'nur $1 der angebotenen Menge verkauft').replace(/^sold (.+) of the quantity offered$/, '$1 der angebotenen Menge verkauft').replace(/^sold (.+), in balance$/, '$1 verkauft, ausgeglichen');
  }
  function midDe(m: string) {
    return m.replace(/^new credits (.+) long \/ (.+) medium term$/, 'neue Kredite $1 lang- / $2 mittelfristig').replace(/^call deposit (.+?)(, long-term deposit (.+))?$/, (_x, a, _y, b) => `Tagesgeld ${a}${b ? `, langfristige Anlage ${b}` : ''}`).replace(/^no new credit$/, 'kein neuer Kredit');
  }
  for (const [re, rep] of rules) if (re.test(s)) return N(typeof rep === 'string' ? s.replace(re, rep) : s.replace(re, rep as any));
  return s;
}

// ------------------------------------------------------------------ what happened (last period)
export interface Story { de: string; en: string; tone: 'good' | 'bad' | 'neutral' }
export function story(g: Game, u: number): Story[] {
  const out: Story[] = [];
  const C = g.company(u);
  let P: Record | null = null; try { P = g.company(u, 'previous'); } catch { P = null; }
  const F = g.fin(u);
  let FP: Record | null = null; try { FP = g.fin(u, 'previous'); } catch { FP = null; }
  const de = (v: number, d = 0) => fmt(v, 'de', d), en = (v: number, d = 0) => fmt(v, 'en', d);
  const pct = (a: number, b: number) => (b > 0 ? Math.round((a / b - 1) * 100) : 0);
  for (const p of P3) {
    const s = num(C, 'realisedSales', p), stock = num(C, 'productStock', p), plan = num(C, 'plannedSales', p);
    const s0 = P ? num(P, 'realisedSales', p) : 0;
    const pr = num(C, 'price', p), pr0 = P ? num(P, 'price', p) : pr;
    const prodPlan = num(C, 'plannedProduction', p), prod = num(C, 'realisedProduction', p);
    const sh = num(F, 'marketShare', p), sh0 = FP ? num(FP, 'marketShare', p) : sh;
    let d = `Produkt ${PN[p - 1]}: ${de(s)} verkauft`, e = `Product ${PN[p - 1]}: ${en(s)} sold`;
    if (P && s0 > 0) { d += ` (${pct(s, s0) >= 0 ? '+' : ''}${de(pct(s, s0))} %)`; e += ` (${pct(s, s0) >= 0 ? '+' : ''}${en(pct(s, s0))} %)`; }
    if (Math.abs(pr - pr0) >= 0.01) { d += `, Preis ${de(pr0, 2)} → ${de(pr, 2)} DM`; e += `, price ${en(pr0, 2)} → ${en(pr, 2)} DM`; }
    d += `, Marktanteil ${de(sh, 1)} %`; e += `, market share ${en(sh, 1)} %`;
    let tone: Story['tone'] = 'neutral';
    if (s > 0 && stock <= Math.max(0.03 * s, 150)) { d += '. Ausverkauft: Mit mehr Ware wäre mehr verkauft worden.'; e += '. Sold out: more goods would have sold more.'; }
    else if (plan > 0 && s >= 0.98 * plan && stock > 0.03 * s) { d += '. Der geplante Absatz hat die Verkäufe begrenzt.'; e += '. The planned sales capped what was sold.'; }
    else if (s + stock > 0 && s / (s + stock) < 0.6) { d += `. Nur ${de(Math.round(s / (s + stock) * 100))} % des Angebots verkauft, ${de(stock)} Stück auf Lager.`; e += `. Only ${en(Math.round(s / (s + stock) * 100))} % of the offer sold, ${en(stock)} units in stock.`; }
    else { d += '.'; e += '.'; }
    if (prodPlan > 0 && prod < 0.97 * prodPlan) {
      const rawShort = K4.some(k => num(g.environment(), 'rawMaterialPerUnit', p, k) > 0 && num(C, 'rawMaterialStock', k) < 1);
      d += ` Produziert wurden nur ${de(prod)} von ${de(prodPlan)}${rawShort ? ' (Rohstoffe waren aufgebraucht)' : ' (Engpass bei Maschinen, Personal oder Rohstoffen)'}.`;
      e += ` Only ${en(prod)} of ${en(prodPlan)} were produced${rawShort ? ' (raw materials ran out)' : ' (bottleneck in machines, staff or raw materials)'}.`;
      tone = 'bad';
    }
    if (FP && sh < sh0 - 2) tone = tone === 'neutral' ? 'bad' : tone;
    if (FP && sh > sh0 + 2 && tone === 'neutral') tone = 'good';
    out.push({ de: d, en: e, tone });
  }
  const od = num(C, 'overdraft');
  if (od > 0) out.push({ de: `Die Kasse reichte nicht: Das Programm hat einen Überbrückungskredit von ${de(Math.round(od / 1000))} TDM aufgenommen (hoher Zins).`, en: `Cash was not enough: the program took a bridging loan of ${en(Math.round(od / 1000))} TDM (high interest).`, tone: 'bad' });
  if (P) {
    const im = num(C, 'image'), im0 = num(P, 'image');
    if (im !== im0) out.push({ de: `Image ${de(im0)} → ${de(im)}.`, en: `Image ${en(im0)} → ${en(im)}.`, tone: im > im0 ? 'good' : 'bad' });
    const h = num(C, 'headCountTotal'), h0 = num(P, 'headCountTotal');
    if (h !== h0) out.push({ de: `Belegschaft ${de(h0)} → ${de(h)} Personen.`, en: `Staff ${en(h0)} → ${en(h)} persons.`, tone: 'neutral' });
    const ni = num(C, 'netIncome'), ni0 = num(P, 'netIncome');
    const mk = sum(P3.map(p => num(C, 'advertisingBudget', p) + num(C, 'distributionBudget', p) + num(C, 'productPolicyBudget', p)));
    const mk0 = sum(P3.map(p => num(P!, 'advertisingBudget', p) + num(P!, 'distributionBudget', p) + num(P!, 'productPolicyBudget', p)));
    if (Math.abs(mk - mk0) > 0.15 * Math.max(mk0, 1)) out.push({ de: `Marketingausgaben ${de(Math.round(mk0 / 1000))} → ${de(Math.round(mk / 1000))} TDM.`, en: `Marketing spending ${en(Math.round(mk0 / 1000))} → ${en(Math.round(mk / 1000))} TDM.`, tone: 'neutral' });
    void ni; void ni0;
  }
  const nm = sum(T4.map(t => num(C, 'machinesOrdered', t)));
  if (nm > 0) out.push({ de: `${de(nm)} neue Maschinen bestellt; sie produzieren ab der übernächsten Periode.`, en: `${en(nm)} new machines ordered; they produce from the period after next.`, tone: 'neutral' });
  return out;
}
export function bankrupt(g: Game, u: number) { try { return !!num(g.company(u), 'bankrupt') || !!num(g.fin(u), 'bankruptFlag'); } catch { return false; } }
export { decisionRange };
