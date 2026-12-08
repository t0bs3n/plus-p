// PLUS-P computer opponents for the solo mode.
//
// decide(game, u, opts) makes every decision of company u for the coming period in decision alternative 1 and
// chooses alternative 1. It works like a careful team of players: it reads only what such a team can see
//   - its own company records (u_N.udt: the current and earlier periods), its result report (ber_u.txt),
//     its personnel file, the applicants offered to it and its own decision alternative 1;
//   - the environment record (market and cost parameters the leader publishes);
//   - the key figures of fin.dat (market shares and bankruptcy flags of all companies are public);
//   - the market research report (greennam.u) in periods in which it buys one.
// It never looks at the decision alternatives of other companies.
//
// The design (rules of thumb per area, the personalities and the information used) is described in
// engine/AI.md together with the simulation results (test/sim_ai.ts).
//
// Everything is deterministic for a given seed: the only random numbers come from a seeded generator.
import * as rt from '../rt/rt.ts';
import { Game, Record, settings, decisionRange, field } from './game.ts';
import { buyMarketResearch } from './index.ts';
import * as hiring from './actions/hiring.ts';
import * as staff from './actions/staff.ts';

// =============================================================================================== types
export type Personality = 'balanced' | 'priceFighter' | 'quality' | 'cautious' | 'expansive';
export const PERSONALITIES: Personality[] = ['balanced', 'priceFighter', 'quality', 'cautious', 'expansive'];

export interface DecisionLogEntry { area: 'status' | 'sales' | 'marketing' | 'production' | 'machines' | 'materials' | 'personnel' | 'finance' | 'research'; text: string }
export interface DecisionLog {
  company: number;
  period: number;
  personality: Personality;
  /** short explanations, in the order the decisions were taken */
  entries: DecisionLogEntry[];
  /** the main decisions in numbers (for a 'what the competitors did' view) */
  summary: {
    price: number[]; plannedProduction: number[]; plannedSales: number[]; marketing: number[];
    machinesOrdered: number[]; rawOrders: number[]; hires: number; dismissals: number; requests: number;
    newCredit: number; newDeposit: number; marketResearch: boolean;
  };
  /** milliseconds used */
  ms: number;
}

// =============================================================================================== personalities
/** the management style: every number is a rule-of-thumb parameter used below */
export interface Profile {
  label: string;
  /** price step when the product sold out / when stock piled up (fraction per period) */
  stepUp: number; stepDown: number;
  /** target price relative to the competitors' average price (when known from market research) */
  position: number; positionWeight: number;
  /** minimum price as a multiple of the variable unit cost (as long as stocks are normal) */
  minMarkup: number;
  /** marketing budget (communication + distribution + product policy) as a share of the expected revenue */
  marketingRate: number;
  /** split of the marketing budget: weights for communication, distribution, product policy (R&D) */
  marketingTilt: [number, number, number];
  /** finished goods kept as safety stock (fraction of expected sales) */
  safetyStock: number;
  /** machine capacity planned relative to the expected sales two periods ahead */
  capacityGrowth: number;
  /** utilisation that triggers a machine order */
  investUtilisation: number;
  /** demand head room assumed when a product sold out */
  soldOutHeadroom: number;
  /** total credits allowed as a multiple of equity */
  maxDebtRatio: number;
  /** cash buffer as a share of the expected revenue of the period */
  cashBuffer: number;
  /** market research report every n periods */
  researchEvery: number;
  /** buy merchandise when the price exceeds the merchandise price by this factor */
  merchandiseMarkup: number;
  /** willingness to dismiss surplus workers (0 never, 1 readily) */
  dismissal: number;
  /** in-house training: 2 % + 2 % x this value of the staff each period */
  training: number;
  /** wage premium over the market level (fraction) */
  wagePremium: number;
  /** admin staffing kept above the requirement (fraction) */
  adminSlack: number;
  /** share of the staff sent to qualification courses each period */
  qualification: number;
}

const PROFILES: { [k in Personality]: Profile } = {
  balanced: {
    label: 'Balanced', stepUp: 0.06, stepDown: 0.05, position: 1.0, positionWeight: 0.35, minMarkup: 1.35,
    marketingRate: 0.03, marketingTilt: [1, 1, 1], safetyStock: 0.1, capacityGrowth: 1.05, investUtilisation: 0.92,
    soldOutHeadroom: 0.15, maxDebtRatio: 1.0, cashBuffer: 0.06, researchEvery: 3, merchandiseMarkup: 1.35,
    dismissal: 0.5, training: 0.5, wagePremium: 0.0, adminSlack: 0.08, qualification: 0.02,
  },
  priceFighter: {
    label: 'Price fighter', stepUp: 0.04, stepDown: 0.07, position: 0.93, positionWeight: 0.5, minMarkup: 1.25,
    marketingRate: 0.025, marketingTilt: [0.8, 1.4, 0.6], safetyStock: 0.05, capacityGrowth: 1.15, investUtilisation: 0.88,
    soldOutHeadroom: 0.2, maxDebtRatio: 1.3, cashBuffer: 0.04, researchEvery: 2, merchandiseMarkup: 1.25,
    dismissal: 0.8, training: 0.2, wagePremium: 0.0, adminSlack: 0.03, qualification: 0.01,
  },
  quality: {
    label: 'Quality leader', stepUp: 0.05, stepDown: 0.035, position: 1.01, positionWeight: 0.35, minMarkup: 1.5,
    marketingRate: 0.035, marketingTilt: [1.2, 0.8, 1.4], safetyStock: 0.12, capacityGrowth: 1.05, investUtilisation: 0.93,
    soldOutHeadroom: 0.12, maxDebtRatio: 0.9, cashBuffer: 0.07, researchEvery: 3, merchandiseMarkup: 1.5,
    dismissal: 0.2, training: 0.8, wagePremium: 0.04, adminSlack: 0.15, qualification: 0.03,
  },
  cautious: {
    label: 'Cautious', stepUp: 0.04, stepDown: 0.04, position: 1.0, positionWeight: 0.3, minMarkup: 1.4,
    marketingRate: 0.03, marketingTilt: [1, 1, 1], safetyStock: 0.08, capacityGrowth: 1.0, investUtilisation: 0.95,
    soldOutHeadroom: 0.1, maxDebtRatio: 0.5, cashBuffer: 0.12, researchEvery: 4, merchandiseMarkup: 1.6,
    dismissal: 0.4, training: 0.5, wagePremium: 0.0, adminSlack: 0.08, qualification: 0.02,
  },
  expansive: {
    label: 'Expansive', stepUp: 0.05, stepDown: 0.06, position: 0.97, positionWeight: 0.35, minMarkup: 1.3,
    marketingRate: 0.035, marketingTilt: [1.2, 1.1, 0.8], safetyStock: 0.1, capacityGrowth: 1.15, investUtilisation: 0.88,
    soldOutHeadroom: 0.18, maxDebtRatio: 1.6, cashBuffer: 0.05, researchEvery: 2, merchandiseMarkup: 1.3,
    dismissal: 0.3, training: 0.4, wagePremium: 0.02, adminSlack: 0.1, qualification: 0.015,
  },
};

/** efficient splits of the three marketing budgets per product (percent; the help text asks for a spread
 *  over the media / purposes; these splits meet the product-specific minimum shares of the model) */
const MIX = {
  communication: [[72, 21, 7], [56, 22, 22], [40, 30, 30]],     // advertising, sales promotion, direct mail
  distribution: [[44, 44, 12], [38, 38, 24], [20, 20, 60]],      // logistics, warehouse, sales representatives
  productPolicy: [[15, 72, 13], [22, 62, 16], [72, 6, 22]],      // innovation, variation, service
};

// =============================================================================================== small helpers
const P3 = [1, 2, 3], T4 = [1, 2, 3, 4], K4 = [1, 2, 3, 4], Q3 = [1, 2, 3], G5 = [1, 2, 3, 4, 5];
const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x));
const sum = (a: number[]) => a.reduce((s, x) => s + x, 0);
const fmt = (x: number) => Math.round(x).toLocaleString('en-US');
const pct = (x: number) => `${(x * 100).toFixed(0)} %`;
const PROD = ['A', 'B', 'C'];
function num(r: Record, id: string, ...idx: number[]): number { const v = r.get(id, ...idx); return typeof v === 'number' ? v : Number(v); }

/** mulberry32: small deterministic generator */
function rng(seed: number) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6d2b79f5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
function hash(...xs: number[]) { let h = 2166136261; for (const x of xs) { h ^= x >>> 0; h = Math.imul(h, 16777619); h ^= h >>> 13; } return h >>> 0; }

// =============================================================================================== memory
/** what the team writes down between periods (stored in the game as _ai.json, a file the original never reads) */
interface Memory {
  /** last market research: period and the competitors' average and lowest price per product */
  research?: { period: number; avgPrice: number[]; minPrice: number[]; maxPrice: number[] };
  /** unit costs per product at a normal volume (full and variable) */
  cost?: { full: number[]; variable: number[] };
  /** expected sales per product of the last decision */
  demand?: number[];
  /** highest production per product so far (slowly forgotten): the volume at which costs count as normal */
  peak?: number[];
}
const MEMORY_FILE = '_ai.json';
function loadMemory(game: Game, u: number): Memory {
  try { const d = game.fs.readFile(MEMORY_FILE); return d ? (JSON.parse(new TextDecoder().decode(d))[u] ?? {}) : {}; } catch { return {}; }
}
function saveMemory(game: Game, u: number, m: Memory) {
  let all: any = {};
  try { const d = game.fs.readFile(MEMORY_FILE); if (d) all = JSON.parse(new TextDecoder().decode(d)); } catch { all = {}; }
  all[u] = m;
  game.fs.writeFile(MEMORY_FILE, new TextEncoder().encode(JSON.stringify(all)));
}

// =============================================================================================== observation
/** everything the team knows at the start of its decision session */
interface Obs {
  u: number; period: number; rules: number; companies: number; active: number;
  cur: Record; prev: Record | null; env: Record; fin: Record;
  equity: number; debt: number; creditLimit: number;
  /** per product (index 0..2) */
  price: number[]; planSales: number[]; sales: number[]; stock: number[]; production: number[];
  share: number[]; fullCost: number[]; varCost: number[];
  /** market size code (1 small, 2 medium, 4 large) for the raw-material order limit */
  sizeFactor: number;
}

function observe(game: Game, u: number): Obs {
  const hist = game.history(u);
  const cur = hist[hist.length - 1], prev = hist.length >= 2 ? hist[hist.length - 2] : null;
  const env = game.environment(), fin = game.fin(u);
  let active = 0;
  for (let v = 1; v <= game.companies; v++) if (!num(game.fin(v), 'bankruptFlag') && !num(game.company(v), 'bankrupt')) active++;
  const equity = num(cur, 'subscribedCapital') + num(cur, 'reserves') - num(cur, 'lossCarriedForward');
  const debt = num(cur, 'longTermCredits') + num(cur, 'mediumTermCredits') + num(cur, 'overdraft');
  const scen = String(env.get('scenarioCode'));
  const o: Obs = {
    u, period: game.period, rules: settings(game.fs).rules ?? 1997, companies: game.companies, active: Math.max(1, active),
    cur, prev, env, fin, equity, debt, creditLimit: equity * num(env, 'creditLimitFactor') - debt,
    price: [], planSales: [], sales: [], stock: [], production: [], share: [], fullCost: [], varCost: [],
    sizeFactor: scen === 'k' ? 1 : scen === 'g' ? 4 : 2,
  };
  for (const p of P3) {
    o.price.push(num(cur, 'price', p));
    o.planSales.push(num(cur, 'plannedSales', p));
    o.sales.push(num(cur, 'realisedSales', p));
    o.stock.push(num(cur, 'productStock', p));
    o.production.push(num(cur, 'realisedProduction', p));
    o.share.push(num(fin, 'marketShare', p) / 100);
    const full = num(fin, 'fullCostPerUnit', p), mat = num(fin, 'materialDirectCostPerUnit', p), lab = num(fin, 'productionDirectCostPerUnit', p);
    o.fullCost.push(full > 0 ? full : o.price[p - 1] * 0.75);
    o.varCost.push(mat + lab > 0 ? mat + lab : o.price[p - 1] * 0.35);
  }
  return o;
}

// =============================================================================================== production model
/** the machine park of the current state: per type the machines with remaining and total life */
interface Machine { slot: number; rem: number; total: number; cap: number; price: number; book: number }
function machines(cur: Record, t: number): Machine[] {
  const out: Machine[] = [];
  const n = num(cur, 'machineCount', t);
  for (let s = 1; s <= Math.min(20, n); s++)
    out.push({ slot: s, rem: num(cur, 'machineRemainingLife', t, s), total: num(cur, 'machineTotalLife', t, s), cap: num(cur, 'machineCapacity', t, s),
      price: num(cur, 'machinePurchasePrice', t, s), book: num(cur, 'machineBookValue', t, s) });
  return out;
}

/** the production step of the period computation (MODELL.md 4, P7_02c5) on planned quantities: returns the
 *  quantities that would be produced. minutes[t][g] = staff minutes, H = usable machine KE per type. */
function produce(env: Record, plan: number[], order: number[], H0: number[], raw0: number[]): number[] {
  const H = H0.slice(), R = raw0.slice(), out = [0, 0, 0];
  for (const p of order) {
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

/** capacity per type (KE) of the machines that will still be in the park after `k` more period computations
 *  (a machine with remaining life r is scrapped at the end of the period in which r is 0) */
function capacityAt(env: Record, park: Machine[][], k: number): number[] {
  return T4.map(t => sum(park[t - 1].filter(m => m.rem >= k).map(m => (m.cap > 0 ? m.cap : num(env, 'newMachineCapacity', t)))));
}

/** machine KE needed per type for production x */
function machineNeed(env: Record, x: number[]): number[] {
  return T4.map(t => sum(P3.map(p => num(env, 'machineTimePerUnit', p, t) * x[p - 1])));
}

// =============================================================================================== decide
/** All decisions of company u for the coming period, written into decision alternative 1, which is then
 *  chosen. Call it for every computer company before advancePeriod (the order of the companies does not
 *  matter: nobody sees the others' new decisions). It changes the company's alternative 1, its personnel
 *  files (staff measures, hires, requests), books market research when it buys a report, and keeps a few
 *  notes in _ai.json. Deterministic for a given seed. `tune` overrides single profile parameters (for
 *  experiments, see test/ai_tune.ts); the front end does not need it. */
export function decide(game: Game, u: number, opts: { personality: Personality; seed: number; tune?: Partial<Profile> }): DecisionLog {
  const t0 = Date.now();
  const pers = opts.personality, pf: Profile = { ...(PROFILES[pers] ?? PROFILES.balanced), ...(opts.tune ?? {}) };
  const log: DecisionLog = {
    company: u, period: game.period, personality: pers, entries: [],
    summary: { price: [], plannedProduction: [], plannedSales: [], marketing: [], machinesOrdered: [0, 0, 0, 0], rawOrders: [0, 0, 0, 0],
      hires: 0, dismissals: 0, requests: 0, newCredit: 0, newDeposit: 0, marketResearch: false },
    ms: 0,
  };
  const say = (area: DecisionLogEntry['area'], text: string) => log.entries.push({ area, text });
  const rand = rng(hash(opts.seed, u, game.period));

  const o = observe(game, u);
  if (num(o.cur, 'bankrupt') || num(o.fin, 'bankruptFlag')) {
    say('status', 'The company is bankrupt; no decisions.');
    log.ms = Date.now() - t0;
    return log;
  }
  const mem = loadMemory(game, u);
  const env = o.env;
  const rules = o.rules;

  // decisions are collected in alternative 1 (a copy of the last period's state with its decisions)
  const alt = game.alternative(u, 1);
  const set = (id: string, value: number | string, ...idx: number[]) => {
    if (typeof value === 'number') {
      const r = decisionRange(field('company', id), rules);
      if (r) value = clamp(value, r[0], r[1]);
      if (!Number.isFinite(value)) value = 0;
    }
    alt.set(id, value, ...idx);
  };

  // ------------------------------------------------------------------ financial situation
  const revenueLast = num(o.fin, 'revenue');
  const stressed = o.equity < 0.6 * num(o.cur, 'subscribedCapital') || o.creditLimit < 0.15 * o.equity;
  if (stressed) say('status', `Financial stress (equity ${fmt(o.equity)}, credit head room ${fmt(o.creditLimit)}): investments and marketing are cut.`);

  // ------------------------------------------------------------------ market research
  const mrPrice = num(env, 'marketResearchPrice');
  const mrDue = (o.period + u) % pf.researchEvery === 0 || !mem.research;
  if (mrDue && !stressed && mrPrice <= 0.03 * Math.max(revenueLast, 1)) {
    buyMarketResearch(game, u);
    log.summary.marketResearch = true;
    const r = readResearch(game, u);
    if (r) {
      mem.research = { period: o.period, ...r };
      say('research', `Market research bought (${fmt(mrPrice)}): competitors' average prices ${r.avgPrice.map(x => x.toFixed(2)).join(' / ')}.`);
    }
  }
  const research = mem.research && o.period - mem.research.period <= 3 ? mem.research : null;
  // re-read: buying market research books its cost into the alternatives
  const alt2 = game.alternative(u, 1);
  alt.buf.set(alt2.buf.subarray(alt2.base, alt2.base + 3263), alt.base);

  // ------------------------------------------------------------------ prices and demand forecast
  // unit costs at a normal volume (remembered: in a period with little production the full cost per unit
  // of the cost accounting is inflated by the fixed costs and is no yardstick for the price)
  mem.cost = mem.cost ?? { full: o.fullCost.slice(), variable: o.varCost.slice() };
  mem.demand = mem.demand ?? o.sales.map(s => s);
  mem.peak = (mem.peak ?? o.production.slice()).map((x, i) => Math.max(x * 0.97, o.production[i]));
  for (const i of [0, 1, 2]) {
    if (o.production[i] > 0 && o.production[i] >= 0.8 * mem.peak[i]) {
      mem.cost.full[i] = 0.5 * mem.cost.full[i] + 0.5 * o.fullCost[i];
      mem.cost.variable[i] = 0.5 * mem.cost.variable[i] + 0.5 * o.varCost[i];
    }
  }
  // Normal sell-through: when buyers are not scarce, the market takes the quantity offered, scaled by the
  // business-cycle index and the external effects (both printed in the report) and by the staffing of sales
  // and administration (the 'Leistungsgrad Abs./Verw.' of the report). Selling less than that means the
  // demand (or the price ranking) binds; selling about that much means the market would take more.
  const adminRatio = clamp(num(o.cur, 'adminEquivalent') / Math.max(1, num(o.cur, 'headCount', 5)), 0.5, 1.6);
  const normal = P3.map(p => clamp(num(env, 'businessCycleIndex', p) / 100 * (1 - num(env, 'externalEffects', p) / 100) * adminRatio * 0.97, 0.45, 1));
  const newPrice: number[] = [], demand: number[] = [], stockTarget: number[] = [];
  for (const p of P3) {
    const i = p - 1;
    const S = o.sales[i], stock = o.stock[i], P0 = o.price[i] > 0 ? o.price[i] : num(env, 'merchandisePrice', p);
    const avail = S + stock;
    const planBound = o.planSales[i] > 0 && S >= 0.98 * o.planSales[i] && o.planSales[i] < avail;
    const soldOut = stock <= Math.max(0.03 * S, 150) || planBound;
    const r = avail > 0 ? S / avail : 1;
    const fairShare = 1 / o.active;
    const lowShare = o.share[i] < 0.85 * fairShare;
    const dear = research ? P0 > 1.04 * research.avgPrice[i] : lowShare;
    let m = 1, why = '', D: number;
    if (soldOut && avail > 0) {
      // the market took everything: raise the price, more so when the market share is already high
      m = 1 + pf.stepUp * (lowShare ? 0.5 : 1) * (0.85 + 0.3 * rand());
      D = Math.max(S, 0.85 * mem.demand[i]) * (1 + pf.soldOutHeadroom);
      D = Math.min(D, 1.35 * Math.max(S, mem.demand[i]));
      why = 'sold out';
    } else if (avail <= 0) {
      D = Math.max(mem.demand[i], 1000);
      why = 'nothing to sell';
    } else if (r >= 0.9 * normal[i]) {
      // sales as high as the market allows for the quantity offered: buyers are not scarce
      m = 1 + 0.5 * pf.stepUp * (lowShare ? 0.5 : 1) * (0.85 + 0.3 * rand());
      D = S * (1 + pf.soldOutHeadroom / 2);
      why = `sold ${pct(r)} of the quantity offered`;
    } else if (r >= 0.7 * normal[i]) {
      m = 1 + 0.01 * (rand() - 0.4);
      D = 0.6 * S + 0.4 * mem.demand[i];
      why = `sold ${pct(r)}, in balance`;
    } else {
      // buyers are scarce: mainly the production is cut; the price only falls clearly when it is above the
      // competitors' (a general price cut hardly adds demand, it only moves sales between the companies)
      m = 1 - pf.stepDown * (dear ? 1 : 0.3) * clamp((0.7 * normal[i] - r) / 0.3 + 0.4, 0.4, 1);
      D = 0.6 * S + 0.4 * Math.min(mem.demand[i], 1.2 * S);
      why = `sold only ${pct(r)} of the quantity offered`;
    }
    let P = P0 * m;
    // position against the competitors (market research), without contradicting the sales signal
    if (research) {
      const target = research.avgPrice[i] * pf.position;
      let blended = P * (1 - pf.positionWeight) + target * pf.positionWeight;
      if (m > 1) blended = Math.max(blended, P0);
      if (m < 1) blended = Math.min(blended, P0);
      P = blended;
    }
    // floor: the variable unit cost (material and production wages at a normal volume) with the personality's
    // markup, less when the stock is large. Not the full cost: when the volume falls the fixed costs per unit
    // rise, and a price that follows them drives the volume further down.
    const cover = S > 0 ? stock / S : 5;
    const floor = mem.cost.variable[i] * (cover > 1.0 ? 1.15 : pf.minMarkup);
    const ceiling = num(env, 'prohibitivePrice', p) * 0.75;
    P = clamp(P, Math.min(floor, ceiling), ceiling);
    P = clamp(P, P0 * (cover > 1 ? 0.88 : 0.93), P0 * 1.09);      // big jumps cost image
    P = Math.round(P * 2) / 2;
    newPrice.push(P);
    // expected sales at the new price (a higher price loses some buyers to the competitors)
    D *= clamp(1 - 1.0 * (P / P0 - 1), 0.6, 1.3);
    D = Math.round(D);
    demand.push(D);
    mem.demand[i] = D;
    // finished goods kept so that the market sees enough supply: the market takes about 'normal' of the offer
    stockTarget.push(D * (1 / normal[i] - 1 + pf.safetyStock));
    set('price', P, p);
    say('sales', `${PROD[i]}: price ${P0.toFixed(2)} -> ${P.toFixed(2)} (${why}; share ${pct(o.share[i])}); expected sales ${fmt(D)}.`);
  }
  log.summary.price = newPrice;

  // ------------------------------------------------------------------ marketing budgets
  const budgets: number[][] = [[], [], []];      // [communication, distribution, product policy][p]
  const marketing: number[] = [];
  {
    // budget = a share of the expected revenue, changed by at most -25 % / +30 % a period; split over the three
    // instruments by the weights the environment gives them (plus the personality's tilt)
    for (const p of P3) {
      const i = p - 1;
      const oldTotal = num(o.cur, 'advertisingBudget', p) + num(o.cur, 'distributionBudget', p) + num(o.cur, 'productPolicyBudget', p);
      const expRevenue = newPrice[i] * Math.min(demand[i], o.stock[i] + demand[i]);
      let total = pf.marketingRate * expRevenue * (stressed ? 0.6 : 1);
      total = clamp(total, oldTotal * 0.75, oldTotal * 1.3 + 20000);
      total = clamp(total, 15000, 900000);
      marketing.push(total);
      const ew = [num(env, 'advertisingWeight', p), num(env, 'distributionWeight', p), num(env, 'researchWeight', p)];
      const raw = ew.map((x, k) => (x + 20) * pf.marketingTilt[k]);
      const s = sum(raw);
      const parts = raw.map(x => Math.round(total * x / s / 100) * 100);
      budgets[0].push(parts[0]); budgets[1].push(parts[1]); budgets[2].push(parts[2]);
    }
  }
  const writeBudgets = () => {
    for (const p of P3) {
      const i = p - 1;
      set('advertisingBudget', budgets[0][i], p); set('distributionBudget', budgets[1][i], p); set('productPolicyBudget', budgets[2][i], p);
      const c = MIX.communication[i], d = MIX.distribution[i], r = MIX.productPolicy[i];
      set('advertisingShare', c[0], p); set('salesPromotionShare', c[1], p); set('directMailShare', c[2], p);
      set('logisticsShare', d[0], p); set('warehouseShare', d[1], p); set('travellingSalesShare', d[2], p);
      set('innovationShare', r[0], p); set('variationShare', r[1], p); set('serviceShare', r[2], p);
    }
  };
  writeBudgets();
  say('marketing', `Budgets (communication / distribution / product policy): ${P3.map(p => `${PROD[p - 1]} ${fmt(budgets[0][p - 1] / 1000)}/${fmt(budgets[1][p - 1] / 1000)}/${fmt(budgets[2][p - 1] / 1000)} TDM`).join(', ')}; efficient media mix.`);

  // ------------------------------------------------------------------ machines: capacity of the coming period
  const park = T4.map(t => machines(o.cur, t));
  const capNow = T4.map(t => num(o.cur, 'productiveCapacity', t));
  const prodMachines = T4.map(t => park[t - 1].filter(m => m.rem !== m.total).length);

  // operating materials: enough for every productive machine (they are delivered at once)
  const bsBuy = [0, 0, 0];
  for (const q of Q3) {
    const need = sum(T4.map(t => prodMachines[t - 1] * num(env, 'bsNeedPerMachine', t, q)));
    let buy = Math.max(0, Math.ceil(need * 1.02) - num(o.cur, 'bsStock', q));
    for (const step of [500, 1000, 1500]) if (buy > 0 && buy < step && buy >= step * 0.85) buy = step;   // quantity discount
    bsBuy[q - 1] = Math.min(10000, buy);
    set('bsPurchase', bsBuy[q - 1], q);
  }

  // usable machine KE (maintenance 100 % until the rate is set below) and raw materials of the coming period
  const rawAvail = K4.map(k => num(o.cur, 'rawMaterialStock', k) + num(o.cur, 'rawMaterialDelivered', k));
  const margin = P3.map(p => newPrice[p - 1] - mem.cost!.variable[p - 1]);
  // production order: best margin per machine KE first
  const order = [...P3].sort((a, b) => margin[b - 1] / sum(T4.map(t => num(env, 'machineTimePerUnit', b, t))) - margin[a - 1] / sum(T4.map(t => num(env, 'machineTimePerUnit', a, t))));
  // desired production: expected sales plus the stock target minus the stock on hand
  // (an excess stock is run down over a few periods so that the staff stays busy)
  const want = P3.map(p => {
    const i = p - 1, target = stockTarget[i];
    let x = o.stock[i] <= target ? demand[i] + target - o.stock[i] : demand[i] - 0.5 * (o.stock[i] - target);
    // no abrupt cuts: the staff and the machines are there anyway
    const last = o.production[i];
    if (last > 0) x = Math.max(x, Math.min(last * 0.7, demand[i] + target - o.stock[i] * 0.5));
    return Math.max(0, Math.round(x));
  });
  // what machines and raw materials allow (staff is checked after the personnel decisions)
  let plan = produce(env, want, order, capNow, rawAvail);

  // merchandise: cover a shortfall of a sold-out product when the price leaves a margin
  const merch = [0, 0, 0];
  for (const p of P3) {
    const i = p - 1, mp = num(env, 'merchandisePrice', p);
    const shortfall = demand[i] - (o.stock[i] + plan[i]);
    if (!stressed && shortfall > 500 && newPrice[i] >= mp * pf.merchandiseMarkup) {
      merch[i] = Math.min(50000, Math.round(shortfall * 0.8 / 100) * 100);
      say('production', `${PROD[i]}: ${fmt(merch[i])} units of merchandise bought at ${mp.toFixed(2)} to cover a shortfall.`);
    }
    set('merchandisePurchase', merch[i], p);
  }

  // ------------------------------------------------------------------ machine orders for the period after next
  // An order now is installed during the coming period and produces from the period after it on.
  const ordered = [0, 0, 0, 0];
  {
    const target2 = P3.map(p => demand[p - 1] * pf.capacityGrowth);
    const need2raw = machineNeed(env, target2);
    // machines are only useful with people to run them: the staff of each a-level (all machine types) must
    // cover the minutes the new volume needs; with hiring and overtime the staff can grow about 15 % a period
    const staffMin = G5.map(g => sum(T4.map(t => num(alt, 'staffMinutes', t, g))));
    const needMin = G5.map(g => sum(T4.map(t => need2raw[t - 1] * num(env, 'workerMinutesPerMachineMinute', t, g))));
    const staffCover = Math.min(...G5.map(g => (needMin[g - 1] > 0 ? staffMin[g - 1] / needMin[g - 1] : Infinity)));
    const staffFactor = Math.min(1, staffCover * 1.15);
    const need2 = need2raw.map(x => x * staffFactor);
    if (staffFactor < 0.98) say('machines', `The staff covers only ${pct(staffCover)} of the volume planned two periods ahead; machine orders are scaled down.`);
    // investment budget: cash plus credit within the personality's debt limit (at least a quarter of the
    // equity, so that the machines that wear out can be replaced), never more than half the credit head room
    const credits = num(o.cur, 'longTermCredits') + num(o.cur, 'mediumTermCredits');
    let budget = stressed ? 0 : Math.max(0, Math.min(o.creditLimit * 0.5, Math.max(pf.maxDebtRatio * o.equity - credits, 0.25 * o.equity))) + Math.max(0, num(o.cur, 'cash'));
    const proj = capacityAt(env, park, 2);
    const usable = proj.map(x => x * pf.investUtilisation);
    // every product needs several machine types, so the types are bought in step: one machine at a time for
    // the type whose coverage (usable capacity / need) is lowest, while the gap is worth a machine
    const survivors = park.map(pk => pk.filter(m => m.rem >= 1).length);
    for (let k = 0; k < 24; k++) {
      const cover = T4.map(t => (need2[t - 1] > 0 ? (usable[t - 1] + ordered[t - 1] * num(env, 'newMachineCapacity', t) * pf.investUtilisation) / need2[t - 1] : Infinity));
      const t = 1 + argmin(cover), i = t - 1;
      const newCap = num(env, 'newMachineCapacity', t), price = num(env, 'newMachinePrice', t);
      const gap = need2[i] - usable[i] - ordered[i] * newCap * pf.investUtilisation;
      // products made on this type must earn clearly more than their variable cost
      const profitable = P3.some(p => num(env, 'machineTimePerUnit', p, t) > 0 && margin[p - 1] > 0.15 * newPrice[p - 1]);
      if ((globalThis as any).process?.env?.AI_DEBUG) say('machines', `[debug] type ${t}: need ${fmt(need2[i])} usable ${fmt(usable[i])} ordered ${ordered[i]} gap ${fmt(gap)} budget ${fmt(budget)}`);
      if (!(gap > 0.3 * newCap) || !profitable || budget < price || survivors[i] + ordered[i] >= 20 || ordered[i] >= 6) break;
      ordered[i]++; budget -= price;
    }
    for (const t of T4) {
      set('machinesOrdered', ordered[t - 1], t);
      // scrapping: none (the machines leave the park at the end of their life; scrapping early costs more
      // than the small saving in maintenance and operating materials)
      for (const m of park[t - 1]) set('machineScrapFlag', 0, t, m.slot);
    }
    log.summary.machinesOrdered = ordered;
    if (sum(ordered) > 0) say('machines', `Ordered machines ${ordered.join('/')} (types 1..4) for the expected volume ${target2.map(fmt).join('/')} two periods ahead.`);
    else say('machines', 'No machine order: the projected capacity covers the expected volume.');
  }

  // ------------------------------------------------------------------ write the plan so far, then personnel
  P3.forEach(p => set('plannedProduction', plan[p - 1], p));
  set('productionPreference', PROD[order[0] - 1], 1); set('productionPreference', PROD[order[1] - 1], 2); set('productionPreference', PROD[order[2] - 1], 3);
  set('maintenanceRate', 100);
  game.saveAlternative(u, 1, alt);

  const pers1 = personnel(game, o, pf, plan, demand, ordered, rand, say, log);

  // ------------------------------------------------------------------ final production plan with the real staff minutes
  const alt3 = game.alternative(u, 1);
  alt.buf.set(alt3.buf.subarray(alt3.base, alt3.base + 3263), alt.base);       // staff minutes written by the actions
  let staffLimit: number[];
  {
    staffLimit = T4.map(t => {
      let lim = Infinity;
      for (const g of G5) { const wm = num(env, 'workerMinutesPerMachineMinute', t, g); if (wm > 0) lim = Math.min(lim, num(alt, 'staffMinutes', t, g) / wm); }
      return lim === Infinity ? 0 : lim;
    });
    const H = T4.map(t => Math.floor(Math.min(capNow[t - 1], staffLimit[t - 1])));
    const feasible = produce(env, want, order, H, rawAvail);
    if ((globalThis as any).process?.env?.AI_DEBUG) say('production', `[debug] cap ${capNow.map(fmt).join('/')} staff ${staffLimit.map(fmt).join('/')} raw ${rawAvail.map(fmt).join('/')} bs ${Q3.map(q => num(o.cur, 'bsStock', q) + bsBuy[q - 1]).join('/')} prodMachines ${prodMachines.join('/')}`);
    plan = feasible;
    // maintenance rate: a little above the highest utilisation needed (help text), at least 60 %
    const need = machineNeed(env, plan);
    const util = Math.max(...T4.map(t => (capNow[t - 1] > 0 ? need[t - 1] / capNow[t - 1] : 0)));
    const rate = clamp(Math.ceil(util * 100) + 4, 60, 100);
    set('maintenanceRate', rate);
    const limiting = T4.filter(t => staffLimit[t - 1] < capNow[t - 1] && need[t - 1] >= staffLimit[t - 1] * 0.98);
    say('production', `Production ${plan.map(fmt).join(' / ')} (wanted ${want.map(fmt).join(' / ')}), order ${order.map(p => PROD[p - 1]).join('')}, maintenance ${rate} %` +
      (limiting.length ? `; staff limits machine type ${limiting.join(', ')}.` : '.'));
  }
  P3.forEach(p => {
    const i = p - 1;
    set('plannedProduction', plan[i], p);
    const sales = o.stock[i] + plan[i] + merch[i];
    set('plannedSales', sales, p);
  });
  log.summary.plannedProduction = plan;
  log.summary.plannedSales = P3.map(p => o.stock[p - 1] + plan[p - 1] + merch[p - 1]);
  log.summary.marketing = marketing;

  // ------------------------------------------------------------------ raw materials for the period after the coming one
  {
    const consumption = K4.map(k => sum(P3.map(p => plan[p - 1] * num(env, 'rawMaterialPerUnit', p, k))));
    const after = K4.map(k => rawAvail[k - 1] - consumption[k - 1]);
    // An order now is delivered during the coming period and used in the period after it. Production then: the
    // expected sales, limited by the machines still there (remaining life of at least one period) and by the
    // staff (today's staff limit plus about 10 % from hiring and overtime).
    const cap1 = capacityAt(env, park, 1).map((c, i) => Math.min(c, staffLimit[i] * 1.1));
    const x2 = produce(env, P3.map(p => demand[p - 1] * (1 + pf.safetyStock / 2)), order, cap1, [1e12, 1e12, 1e12, 1e12]);
    const nFac = o.companies <= 5 ? 0.6 : o.companies <= 10 ? 0.4 : o.companies <= 15 ? 0.3 : 0.2;
    for (const k of K4) {
      const i = k - 1;
      const need2 = sum(P3.map(p => x2[p - 1] * num(env, 'rawMaterialPerUnit', p, k)));
      const maxOrder = Math.floor(Math.min(num(env, 'rawMarketVolume', k) * nFac, 100000 * o.sizeFactor));
      let qty = Math.max(0, Math.round((need2 * 1.12 - after[i]) / 100) * 100);
      // keep orders steady (the rationing score punishes jumps): cut them gradually
      const last = num(o.cur, 'rawMaterialOrder', k);
      if (qty < last) qty = Math.round((qty * 0.7 + last * 0.3) / 100) * 100;
      qty = clamp(qty, 0, maxOrder);
      // price offer: hold it, raise it after a rationed delivery, never below ~1.45 x the minimum price
      // (a market whose average price falls below 1.4 x the minimum shrinks)
      const minP = num(env, 'rawMinimumPrice', k);
      let offer = num(o.cur, 'rawMaterialPriceOffer', k) || minP * 1.5;
      const delivered = num(o.cur, 'rawMaterialDelivered', k), lastOrder = o.prev ? num(o.prev, 'rawMaterialOrder', k) : last;
      if (lastOrder > 0 && delivered < 0.95 * lastOrder) offer *= 1.05;
      else if (offer > minP * 1.6) offer *= 0.98;
      offer = clamp(Math.round(offer * 100) / 100, minP * 1.45, Math.min(1000, minP * 3));
      set('rawMaterialOrder', qty, k); set('rawMaterialPriceOffer', offer, k);
      log.summary.rawOrders[i] = qty;
    }
    say('materials', `Raw material orders ${log.summary.rawOrders.map(fmt).join(' / ')} (stock after this period about ${after.map(fmt).join(' / ')}); operating materials ${bsBuy.map(fmt).join(' / ')}.`);
  }

  // ------------------------------------------------------------------ finance
  finance(game, o, pf, alt, { plan, merch, ordered, bsBuy, budgets, newPrice, demand, mrBought: log.summary.marketResearch, personnelDelta: pers1.costDelta }, say, log);

  game.saveAlternative(u, 1, alt);
  game.chooseAlternative(u, 1);
  saveMemory(game, u, mem);
  log.ms = Date.now() - t0;
  return log;
}

// =============================================================================================== market research
/** prices of the other active companies from the market statistics of the last period (greennam.u) */
function readResearch(game: Game, u: number): { avgPrice: number[]; minPrice: number[]; maxPrice: number[] } | null {
  const d = game.fs.readFile(game.fs.resolve(['ARBDAT', `greennam.${u}`]));
  const REC = 0x2a84;
  if (!d || d.length < REC) return null;
  const v = new rt.View(d, (Math.floor(d.length / REC) - 1) * REC);
  const avg = [0, 0, 0], mn = [Infinity, Infinity, Infinity], mx = [0, 0, 0], wsum = [0, 0, 0];
  for (let w = 1; w <= game.companies; w++) {
    if (w === u || num(game.fin(w), 'bankruptFlag')) continue;
    for (const p of P3) {
      const price = v.get('r', -0x18 + 18 * w + 6 * p).v, qty = v.get('r', 0x150 + 18 * w + 6 * p).v;
      if (!(price > 0)) continue;
      const wt = Math.max(qty, 1);
      avg[p - 1] += price * wt; wsum[p - 1] += wt;
      mn[p - 1] = Math.min(mn[p - 1], price); mx[p - 1] = Math.max(mx[p - 1], price);
    }
  }
  if (wsum.some(x => x === 0)) return null;
  return { avgPrice: avg.map((a, i) => a / wsum[i]), minPrice: mn, maxPrice: mx };
}

// =============================================================================================== personnel
// Rules of thumb (MODELL.md 3): the corporate culture changes every period by +0.02 (+0.02 after a profit),
// plus the shares of staff in qualification (up to +0.08 at 3 %) and in in-house training (up to +0.06 at
// 3 %), minus the shares on short-time work, leaving (resignations and dismissals, up to -0.04 at 5 %) and
// in early retirement, minus 0.002 per transfer, times 1.2. Every person's performance level (LG) is then
// multiplied by (culture - 1)/3 + 1 (up to 130 %), and a good culture lowers resignations and sickness.
// So the team trains a few people every period, transfers and dismisses only when it must, and avoids
// short-time work. Production staff must cover every machine type x a-level cell: the staff limit of a
// type is the minimum over its cells.
interface PersonnelResult { costDelta: number }
const MINUTES = 480 * 60;          // minutes of a person at LG 100 (tariff hours)

function personnel(game: Game, o: Obs, pf: Profile, plan: number[], demand: number[], ordered: number[], rand: () => number,
                   say: (a: DecisionLogEntry['area'], t: string) => void, log: DecisionLog): PersonnelResult {
  const u = o.u, env = o.env, so = { u, alt: 1 }, n = o.period;
  let costDelta = 0;
  // Opening the personnel window runs the severance pre-computation. Under rule set 1997 it multiplies the
  // stored severance by years x 1.1 at every opening (SPIELER.md 5 no. 14), and the period computation then
  // pays that value to everybody who leaves; a team that knows this keeps the window closed in 1997 games
  // (the actions below work without it; retirements are flagged by the period computation).
  if (o.rules >= 2026) staff.openPersonnel(game, so);

  // ---- requirements per production cell (machine type x a-level): the coming period, and the period after it
  // (staff requested now is hired next period and works then, on the machines still there)
  const need1 = machineNeed(env, plan);
  const park = T4.map(t => machines(o.cur, t));
  const cap1 = capacityAt(env, park, 1);
  const need2 = machineNeed(env, demand.map(d => d * pf.capacityGrowth)).map((x, i) => Math.min(x, cap1[i]));
  const req = (need: number[], t: number, g: number) => need[t - 1] * num(env, 'workerMinutesPerMachineMinute', t, g);
  const base = (p: staff.PersonView) => (p.sick || p.pending.some(m => m.kind === 'qualification') ? 0 : p.hours * 60 * p.lg / 100);
  const leavingNext = (p: staff.PersonView) => (p.leavePeriod !== null && p.leavePeriod <= n + 1) || p.pending.some(m => m.kind === 'retirement' || m.kind === 'earlyRetirement');
  const leavingSoon = (p: staff.PersonView) => p.leavePeriod !== null || p.pending.some(m => m.kind === 'retirement' || m.kind === 'earlyRetirement' || m.kind === 'dismissal');

  // ---- hire the applicants found for last period's requests, as far as they are still needed
  let list = staff.staffList(game, so);
  const app = hiring.listApplicants(game, u);
  let hires = 0;
  if (app.applicants.length) {
    const gapA = G5.map(g => Math.max(sum(T4.map(t => req(need1, t, g))), sum(T4.map(t => req(need2, t, g)))) * 1.03
      - sum(list.filter(p => p.q === g - 1 && !leavingNext(p)).map(p => p.hours * 60 * p.lg / 100)));
    const adminShort = adminTargets(game, so).short;
    for (const a of [...app.applicants].sort((x, y) => y.performanceLevel - x.performanceLevel)) {
      if (a.blocked || a.hired) continue;
      // nobody close to retirement: they leave soon, and under rule set 1997 a retiree at the end of the staff
      // file (where new people are appended) can make the period computation delete a record twice
      // (personal_a: the checks after a deletion look at the last record) and stop with a runtime error
      if (a.age >= (o.rules >= 2026 ? 60 : 56)) continue;
      let take = false;
      if (a.qualification <= 4) {
        const g = a.qualification + 1;
        if (gapA[g - 1] > 0.25 * MINUTES) { take = true; gapA[g - 1] -= 480 * 60 * a.performanceLevel / 100; }
      } else if (a.qualification <= 10) {
        const j = a.qualification - 5;
        if (adminShort[j] > 0) { take = true; adminShort[j]--; }
      }
      if (take) { hiring.markApplicant(game, u, a.index, true); hires++; }
    }
    if (hires) hiring.hireMarked(game, u);
    say('personnel', `${hires} of ${app.applicants.length} applicants hired.`);
  }
  log.summary.hires = hires;

  // ---- production staff: deploy new people, rebalance each a-level over the machine types, overtime
  list = staff.staffList(game, so);
  const overtimeAllowed = o.rules >= 2026;
  const deficits: number[] = [0, 0, 0, 0, 0];        // minutes still missing per a-level (coming period)
  const cellSurplus: number[][] = [];                // per level and type: minutes above the larger requirement
  let moves = 0, overtimePeople = 0;
  for (const g of G5) {
    const q = g - 1;
    const people = list.filter(p => p.q === q && deployable(p));
    const R = T4.map(t => req(need1, t, g));
    const have = T4.map(t => sum(people.filter(p => p.deployed && p.position === t - 1).map(base)));
    const move = (p: staff.PersonView, t: number) => {
      if (p.deployed && p.position <= 3) { have[p.position] -= base(p); moves++; p.lg -= 3; }
      staff.deploy(game, so, p.idx, t, overtimeAllowed ? 0 : undefined);
      have[t - 1] += base(p);
      p.position = t - 1; p.deployed = true; p.overtime = 0;
    };
    // new (not deployed) people go where the gap is largest
    for (const p of people.filter(p => !p.deployed)) move(p, 1 + argmax(T4.map(t => R[t - 1] - have[t - 1])));
    // transfers (each costs 3 LG points and culture) only while the weakest coverage (minutes /
    // requirement) of the level improves clearly: the type with the weakest coverage limits its production
    const cov = (t: number, h: number) => (R[t] > 0 ? h / R[t] : Infinity);
    for (let iter = 0; iter < 30; iter++) {
      const c = T4.map(t => cov(t - 1, have[t - 1]));
      const dt = argmin(c);
      if (c[dt] >= 0.98) break;
      let best: staff.PersonView | null = null, bestScore = c[dt] + 0.04;
      for (const p of people) {
        if (!p.deployed || p.position > 3 || p.position === dt || p.shortTime || leavingNext(p)) continue;
        const m = base(p), s0 = p.position;
        const score = Math.min(cov(dt, have[dt] + m * (p.lg - 3) / p.lg), cov(s0, have[s0] - m));
        if (score > bestScore) { bestScore = score; best = p; }
      }
      if (!best) break;
      move(best, dt + 1);
    }
    // overtime for the people of a type that is still short (rule set 2026: 0..90 hours per person)
    const def = T4.map(t => R[t - 1] - have[t - 1]);
    for (const t of T4) {
      const cell = people.filter(p => p.position === t - 1 && p.deployed && !p.shortTime);
      let missing = def[t - 1];
      if (missing > 0 && overtimeAllowed && cell.length) {
        // as few people as possible (each change of a person's overtime is one entry in the Einsatz window):
        // blocks of 40 hours, raised up to 90 hours when the cell needs more
        const avgLg = sum(cell.map(p => p.lg)) / cell.length / 100;
        const hoursEach = clamp(Math.ceil(missing / cell.length / 60 / avgLg / 0.9 / 10) * 10, 40, 90);
        for (const p of [...cell].sort((a, b) => b.overtime - a.overtime || b.lg - a.lg)) {
          if (missing <= 0) break;
          if (p.overtime < hoursEach) {
            staff.deploy(game, so, p.idx, t, hoursEach);
            missing -= (hoursEach - p.overtime) * 60 * p.lg / 100 * 0.9;
            overtimePeople++;
          } else missing -= p.overtime * 60 * p.lg / 100;
        }
      } else if (missing < -0.3 * MINUTES && overtimeAllowed) {
        for (const p of cell.filter(p => p.overtime > 0)) staff.deploy(game, so, p.idx, t, 0);   // no overtime without need
      }
      if (missing > 0) deficits[g - 1] += missing;
    }
    cellSurplus.push(T4.map(t => have[t - 1] - Math.max(R[t - 1], req(need2, t, g)) * 1.05));
  }
  say('personnel', `Production staff: ${moves} transfers, overtime for ${overtimePeople} persons` + (deficits.some(d => d > 0) ? `; still short (minutes) ${deficits.map(fmt).join('/')} for a0..a4.` : '.'));

  // ---- requests (hired next period, working in the period after the coming one): production levels short then, admin cells short
  list = staff.staffList(game, so);
  const counts = Array(11).fill(0);
  for (const g of G5) {
    const R2 = Math.max(sum(T4.map(t => req(need2, t, g))), sum(T4.map(t => req(need1, t, g))));
    const stay = sum(list.filter(p => p.q === g - 1 && !leavingNext(p)).map(p => p.hours * 60 * Math.max(p.lg, 80) / 100));
    const gap = R2 * 1.04 - stay;
    if (gap > 0.3 * MINUTES) counts[g - 1] = Math.min(30, Math.ceil(gap / (MINUTES * 1.05)));
  }
  // no more requests than the labour market can supply (applicants per level in the environment, shared by
  // the companies): every request is paid, also when nobody is found
  const pool = (q: number) => num(env, 'labourPoolCount', Math.min(q, 5));
  for (let q = 0; q <= 4; q++) counts[q] = Math.min(counts[q], Math.ceil(pool(q) / o.active) + 1);

  // ---- administration: every department cell at its requirement (budgets / 20,000 DM per department,
  // administration by head count, spread 1:1:3:2:1 over b0..b4); the requirement plus the personality's slack
  const adm = adminCells(game, so);
  const desired = (required: number) => Math.round(required * (1 + pf.adminSlack));
  let adminMoves = 0, adminTransfers = 0;
  for (let j = 0; j < 5; j++) {
    for (const p of adm.people.filter(p => p.q === 5 + j && !p.deployed && deployable(p))) {
      const cells = adm.cells.filter(c => c.j === j).sort((a, b) => (a.persons - desired(a.required)) - (b.persons - desired(b.required)));
      staff.deploy(game, so, p.idx, cells[0].dept + 1); cells[0].persons++; adminMoves++;
    }
    // transfers from a department clearly above its requirement to one below it (at most two per level)
    for (let iter = 0; iter < 2; iter++) {
      const cells = adm.cells.filter(c => c.j === j);
      const short = cells.filter(c => c.persons < c.required).sort((a, b) => (a.persons - a.required) - (b.persons - b.required))[0];
      const over = cells.filter(c => c.persons >= c.required + 2 || (c.persons > desired(c.required) && c.persons >= c.required + 1 && short && short.persons === 0))
        .sort((a, b) => (b.persons - b.required) - (a.persons - a.required))[0];
      if (!short || !over) break;
      const who = adm.people.find(p => p.q === 5 + j && p.deployed && p.position === 4 + over.dept && !leavingNext(p) && deployable(p));
      if (!who) break;
      staff.deploy(game, so, who.idx, short.dept + 1);
      who.position = 4 + short.dept; over.persons--; short.persons++; adminMoves++; adminTransfers++;
    }
    const missing = sum(adm.cells.filter(c => c.j === j).map(c => Math.max(0, desired(c.required) - c.persons)));
    const leaving = adm.people.filter(p => p.q === 5 + j && leavingNext(p)).length;
    counts[5 + j] = Math.min(15, missing + leaving);
  }
  // management (b5) by head count
  const b5 = adm.people.filter(p => p.q === 10 && !leavingNext(p)).length;
  const headcount = list.length;
  const b5Target = headcount <= 100 ? 1 : headcount <= 500 ? 2 : 3;
  for (const p of adm.people.filter(p => p.q === 10 && !p.deployed && deployable(p))) { staff.deploy(game, so, p.idx, 4); adminMoves++; }
  if (b5 < b5Target) counts[10] = b5Target - b5;
  { const bPool = Math.ceil(num(env, 'labourPoolCount', 5) / o.active) + 1, bTotal = sum(counts.slice(5));
    if (bTotal > bPool) for (let q = 5; q <= 10; q++) counts[q] = Math.floor(counts[q] * bPool / bTotal); }
  if (adminMoves) say('personnel', `Administration: ${adminMoves} assignments (${adminTransfers} transfers) to keep the departments at their requirement.`);

  // ---- surplus production workers: dismissal only when the surplus is large and lasts (two periods ahead)
  list = staff.staffList(game, so);
  let dismissed = 0;
  for (const g of G5) {
    const sur = cellSurplus[g - 1].slice();
    const totalSurplus = sum(sur.map(x => Math.max(0, x)));
    const levelSize = list.filter(p => p.q === g - 1).length;
    if (totalSurplus <= MINUTES * Math.max(3, 0.08 * levelSize)) continue;
    const people = list.filter(p => p.q === g - 1 && p.deployed && p.position <= 3 && !leavingSoon(p) && !p.pending.length && !p.sick && p.checks.dismiss === 0);
    const nDis = Math.min(Math.floor((totalSurplus / MINUTES - 2) * pf.dismissal), Math.ceil(levelSize * 0.05));
    const disIdx: number[] = [];
    for (const p of people.sort((a, b) => (a.lg - b.lg) || (a.severance - b.severance))) {
      if (disIdx.length >= nDis) break;
      const m = base(p);
      if (sur[p.position] > m * 1.5) { sur[p.position] -= m; disIdx.push(p.idx); costDelta += p.severance - p.wage * p.hours; }
    }
    if (disIdx.length) { staff.dismiss(game, so, disIdx); dismissed += disIdx.length; }
  }
  log.summary.dismissals = dismissed;

  // ---- culture: in-house training for about 3 % of the staff every period (lowest LG first), and
  // qualification courses for people of levels with spare capacity
  list = staff.staffList(game, so);
  const trainQuota = Math.ceil(list.length * (0.02 + 0.02 * pf.training));
  const culture = list.length ? sum(list.map(p => p.culture)) / list.length : 1;
  const trainIdx = list.filter(p => p.checks.train === 0 && !leavingSoon(p) && !p.pending.length && !p.sick && p.lg <= 135)
    .sort((a, b) => a.lg - b.lg).slice(0, trainQuota).map(p => p.idx);
  let trained = 0, qualified = 0;
  if (trainIdx.length) { const r = staff.train(game, so, trainIdx, 10); trained = r.persons.filter(x => x.changed).length; costDelta += trained * 10 * 450; }
  list = staff.staffList(game, so);
  // (above a culture index of about 1.35 resignations and sickness are already near zero and the LG grows to
  // its maximum, so the courses, which cost money and a period of work, are only used below that)
  const qualQuota = culture < 1.3 ? Math.floor(list.length * pf.qualification) : 0;
  if (qualQuota > 0) {
    // candidates: a-levels with a surplus after this period's needs, b0..b3 (cheap courses), LG not above 105
    const surplusLevels = G5.filter(g => sum(cellSurplus[g - 1].map(x => Math.max(0, x))) > 1.2 * MINUTES).map(g => g - 1);
    const cand = list.filter(p => p.checks.qualify === 0 && !leavingSoon(p) && !p.pending.length && !p.sick && p.lg <= 105 &&
      ((p.q <= 3 && surplusLevels.includes(p.q)) || (p.q >= 5 && p.q <= 8)))
      .sort((a, b) => a.q - b.q || a.lg - b.lg);
    const take: number[] = [];
    const perLevel: { [q: number]: number } = {};
    for (const p of cand) {
      if (take.length >= qualQuota) break;
      if ((perLevel[p.q] ?? 0) >= 2) continue;
      if (p.q <= 3) {
        const s = cellSurplus[p.q];
        if (s[p.position] < base(p)) continue;
        s[p.position] -= base(p);
      }
      perLevel[p.q] = (perLevel[p.q] ?? 0) + 1;
      take.push(p.idx);
    }
    if (take.length) { const r = staff.qualify(game, so, take, true); qualified = r.persons.filter(x => x.changed).length; }
  }
  say('personnel', `Culture index ${culture.toFixed(2)}: ${trained} in in-house training, ${qualified} in qualification courses` + (dismissed ? `; ${dismissed} surplus workers dismissed.` : '.'));

  // ---- wages: bring levels that pay below the market (result report, 'geringeres Lohnniv.') up to it where
  // people are needed (applicants prefer employers at the market level)
  const below = belowMarketLevels(game, u);
  if (below.length) {
    list = staff.staffList(game, so);
    const raised: string[] = [];
    for (const q of below) {
      if (!((counts[q] > 0 || pf.wagePremium > 0) && (n + q) % 3 === 0)) continue;      // at most every third period
      const idxs = list.filter(p => p.q === q).map(p => p.idx);
      if (!idxs.length) continue;
      const step = Math.round(3 + pf.wagePremium * 100);
      staff.changeWagesPercent(game, so, idxs, step);
      raised.push(`${staff.QUAL_CODES[q]} +${step} %`);
      costDelta += sum(list.filter(p => p.q === q).map(p => (p.q <= 4 ? p.wage * p.hours : p.wage) * step / 100));
    }
    if (raised.length) say('personnel', `Wages raised to the market level: ${raised.join(', ')}.`);
  }

  // ---- requests (autopilot of the recruitment dialog, with the team's own random generator)
  const totalReq = sum(counts);
  if (totalReq > 0) {
    hiring.autoRequests(game, u, counts.map(c => Math.max(0, Math.min(99, Math.round(c)))), { random: new hiring.Random(hash(Math.floor(rand() * 1e9), u, n)) });
    say('personnel', `Recruitment requests: ${counts.map((c, q) => (c ? `${staff.QUAL_CODES[q]} ${c}` : '')).filter(Boolean).join(', ')}.`);
  } else hiring.clearRequests(game, u);
  log.summary.requests = totalReq;

  staff.updateStaffMinutes(game, so);
  return { costDelta };
}

/** the Einsatz window refuses persons who are sick or in a qualification course */
function deployable(p: staff.PersonView) { return !p.sick && !p.pending.some(m => m.kind === 'qualification'); }

function argmax(a: number[]) { let k = 0; for (let i = 1; i < a.length; i++) if (a[i] > a[k]) k = i; return k; }
function argmin(a: number[]) { let k = 0; for (let i = 1; i < a.length; i++) if (a[i] < a[k]) k = i; return k; }

/** department cells (Marketing, R&D, Sales, Administration x b0..b4) with persons and requirement */
function adminCells(game: Game, so: { u: number; alt: number }) {
  const d = staff.deployment(game, so);
  const depts = ['Marketing', 'Forschung und Entwicklung', 'Vertrieb', 'Verwaltung'];
  const cells = d.admin.map(c => ({ dept: depts.indexOf(c.department), j: staff.QUAL_CODES.indexOf(c.qual) - 5, persons: c.persons, required: c.required }));
  const people = staff.staffList(game, so).filter(p => p.q >= 5);
  return { cells, people };
}
/** missing admin persons per b-level (for hiring applicants) */
function adminTargets(game: Game, so: { u: number; alt: number }) {
  const { cells, people } = adminCells(game, so);
  const short = [0, 0, 0, 0, 0, 0];
  for (let j = 0; j < 5; j++) {
    const need = sum(cells.filter(c => c.j === j).map(c => c.required));
    const have = people.filter(p => p.q === 5 + j && p.leavePeriod === null).length;
    short[j] = Math.max(0, need - have);
  }
  const hc = staff.staffList(game, so).length;
  short[5] = Math.max(0, (hc <= 100 ? 1 : hc <= 500 ? 2 : 3) - people.filter(p => p.q === 10).length);
  return { short };
}

/** levels (0..10) whose wage level the result report marks as below the labour market */
function belowMarketLevels(game: Game, u: number): number[] {
  const rep = game.report(u);
  const out: number[] = [];
  for (const line of rep.split('\n')) {
    const m = line.match(/^\s*([ab][0-5])\s*│.*geringeres Lohnniv/);
    if (m) out.push(staff.QUAL_CODES.indexOf(m[1]));
  }
  return out;
}

// =============================================================================================== finance
interface FinanceInput {
  plan: number[]; merch: number[]; ordered: number[]; bsBuy: number[]; budgets: number[][]; newPrice: number[]; demand: number[];
  mrBought: boolean; personnelDelta: number;
}

/** cash plan of the coming period, credits, deposits and payment terms */
function finance(game: Game, o: Obs, pf: Profile, alt: Record, x: FinanceInput, say: (a: DecisionLogEntry['area'], t: string) => void, log: DecisionLog) {
  const cur = o.cur, env = o.env, fin = o.fin;
  // expected revenue: planned sales at the new prices (sales limited by demand)
  const sales = P3.map(p => Math.min(x.demand[p - 1], o.stock[p - 1] + x.plan[p - 1] + x.merch[p - 1]));
  const revenue = sum(P3.map(p => sales[p - 1] * x.newPrice[p - 1]));
  const early = num(env, 'earlyPayerShareMin');
  // purchases of the period (paid now with discount or next period as payables)
  const raw = sum(K4.map(k => num(alt, 'rawMaterialOrder', k) * num(alt, 'rawMaterialPriceOffer', k)));
  const bs = sum(Q3.map(q => x.bsBuy[q - 1] * num(env, 'bsPrice', q)));
  const merch = sum(P3.map(p => x.merch[p - 1] * num(env, 'merchandisePrice', p)));
  const machinesCost = sum(T4.map(t => x.ordered[t - 1] * num(env, 'newMachinePrice', t)));
  const rent = num(cur, 'storageRent');
  const purchases = raw + bs + merch + machinesCost + rent;
  // cash out
  const personnel = num(cur, 'personnelCostTotal') + x.personnelDelta;
  const marketing = sum(x.budgets.map(b => sum(b)));
  const mr = x.mrBought ? num(env, 'marketResearchPrice') : 0;
  const other = num(cur, 'maintenanceCost') + num(cur, 'scrappingCost');
  const due = num(fin, 'interestDue', 1) + num(fin, 'mediumRepaymentDue', 1) + num(fin, 'longRepaymentDue', 1) + num(cur, 'overdraft');
  const tax = Math.max(0, num(fin, 'tax'));
  const back = num(cur, 'overnightDeposit') + num(cur, 'securities') + num(fin, 'mediumDepositMaturity', 1) + num(fin, 'longDepositMaturity', 1) + num(fin, 'interestIncomeSchedule', 1);
  const base = num(cur, 'cash') + num(cur, 'receivables') + back + revenue * early - num(cur, 'tradePayables')
             - personnel - marketing - mr - other - due - tax;
  const buffer = Math.max(150000, pf.cashBuffer * revenue);

  // pay suppliers at once (supplier discount) when the cash allows it
  let share = 0;
  const afterNoPay = base;
  if (afterNoPay - purchases * (1 - num(env, 'supplierDiscount')) > buffer * 1.5) share = 1;
  else if (afterNoPay - purchases * 0.5 > buffer * 1.5) share = 0.5;
  alt.set('immediatePaymentShare', share);
  let cash = base - share * purchases * (1 - num(env, 'supplierDiscount'));

  // credits when the cash would fall below the buffer: long term for machines, medium term otherwise
  let newLong = 0, newMedium = 0, deposit = 0;
  // the credit limit (equity x factor - debt) must never be exceeded: two periods above it mean bankruptcy
  const headroom = Math.max(0, o.creditLimit * 0.8 - 100000);
  if (cash < buffer) {
    // long-term credit for the machines bought, medium-term credit for the rest of the gap
    const needed = Math.min(Math.ceil((buffer - cash) / 100000) * 100000, Math.floor(headroom / 100000) * 100000, 18000000);
    newLong = Math.min(9000000, needed, Math.ceil(machinesCost / 100000) * 100000);
    newMedium = Math.min(9000000, needed - newLong);
    cash += newLong + newMedium;
  }
  let longDeposit = 0;
  if (cash > buffer * 2.5) {
    // surplus: a call deposit for one period (it comes back with interest next period); a company without
    // credits that has kept a large surplus for a while also ties part of it up for four periods at a better rate
    const surplus = Math.floor((cash - buffer * 1.8) / 100000) * 100000;
    const noDebt = num(cur, 'longTermCredits') + num(cur, 'mediumTermCredits') === 0;
    if (noDebt && surplus > buffer * 4 && num(env, 'longDepositRate') > num(env, 'overnightRate'))
      longDeposit = Math.min(9000000, Math.floor(surplus * 0.4 / 100000) * 100000);
    deposit = Math.min(9000000, surplus - longDeposit);
  }
  alt.set('newLongTermCredit', newLong); alt.set('newMediumTermCredit', newMedium);
  alt.set('newOvernightDeposit', deposit); alt.set('newMediumTermDeposit', 0); alt.set('newLongTermDeposit', longDeposit); alt.set('newSecurities', 0);
  // customer cash discount only when the cash is short and no credit is left
  const disc = cash < 0 && headroom < buffer ? num(env, 'maxCashDiscount') : 0;
  alt.set('debtorDiscountRate', disc);
  log.summary.newCredit = newLong + newMedium; log.summary.newDeposit = deposit + longDeposit;
  say('finance', `Cash plan: about ${fmt(cash - deposit - longDeposit)} at the end of the period (buffer ${fmt(buffer)}); ` +
    (newLong + newMedium ? `new credits ${fmt(newLong)} long / ${fmt(newMedium)} medium term` : deposit ? `call deposit ${fmt(deposit)}` + (longDeposit ? `, long-term deposit ${fmt(longDeposit)}` : '') : 'no new credit') +
    `; suppliers paid at once: ${pct(share)}` + (disc ? `; customer cash discount ${pct(disc)}.` : '.'));
}
