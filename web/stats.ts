// Statistik, Softfacts and Vergleich (SPIELER.md 3.5 to 3.7) as one view with three tabs.
// Data: the market statistics `greennam` (one record per computed period, all companies) and the personnel
// statistics `P_GR.DAT` (one record per period); record k holds the result of period k - 1, record 0 is the
// state before the first period and is not shown. Both files are public in the multiplayer state.
// Vergleich shows only key figures that the results of every company make public anyway (fin.dat); prices
// and budgets of the competitors stay behind the market research report.
import { Record, type Game } from '../engine/src/game.ts';
import { RECORD_SIZES } from '../engine/data/fields.ts';
import { num } from './assist.ts';

export interface Fmt {
  lang: 'de' | 'en'; L: (de: string, en: string) => string; fmt: (v: number, d?: number) => string;
  money: (v: number) => string; esc: (s: string) => string; name: (u: number) => string;
}
export type StatsTab = 'own' | 'soft' | 'compare';
type Unit = 'money' | 'pct' | 'count' | 'ratio' | 'dm';
interface Series { name: string; values: (number | null)[]; cls: string; dash?: boolean; label?: string }
interface Chart { labels: number[]; unit: Unit; series: Series[]; legend?: [string, string][] }

/** chart registry of the last render, read by the hover layer */
export const CHARTS: Chart[] = [];

function records(g: Game, path: string[], rec: 'greenname' | 'pgr'): Record[] {
  const d = g.fs.readFile(g.fs.resolve(path)); if (!d) return [];
  const size = RECORD_SIZES[rec], out: Record[] = [];
  for (let k = 1; k * size + size <= d.length; k++) out.push(new Record(rec, d.slice(k * size, (k + 1) * size)));
  return out;
}
const greenname = (g: Game) => records(g, ['ARBDAT', 'greennam'], 'greenname');
const pgr = (g: Game) => records(g, ['ARBDAT', 'PERSDAT', 'MUSTDAT', 'P_GR.DAT'], 'pgr');

function value(F: Fmt, unit: Unit, v: number) {
  return unit === 'money' ? F.money(v) : unit === 'pct' ? F.fmt(v, 1) + ' %' : unit === 'ratio' ? F.fmt(v, 2)
    : unit === 'dm' ? F.fmt(v, 2) + ' DM' : F.fmt(v);
}
function ticks(min: number, max: number): number[] {
  const span = max - min || Math.abs(max) || 1, raw = span / 3, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) ?? 10 * mag;
  const out: number[] = [];
  for (let v = Math.floor(min / step) * step; ; v += step) { out.push(+v.toFixed(10)); if (v >= max - step * 0.001) break; }
  return out;
}
function axisLabel(F: Fmt, unit: Unit, v: number) {
  if (unit === 'money') return Math.abs(v) >= 1e6 ? F.fmt(v / 1e6, Math.abs(v) >= 1e7 ? 0 : 1) + (F.lang === 'de' ? ' Mio.' : ' m') : F.fmt(v / 1000) + ' T';
  if (unit === 'pct') return F.fmt(v) + ' %';
  if (unit === 'ratio') return F.fmt(v, 1);
  return F.fmt(v);
}

/** line chart: one y axis, period on x, direct labels at the line ends, hover via data-chart */
function chart(F: Fmt, title: string, c: Chart, note = ''): string {
  const id = CHARTS.push(c) - 1;
  const W = 400, H = 190, l = 64, r = 22, top = 10, bot = 22;
  const all = c.series.flatMap(s => s.values.filter((v): v is number => v !== null && Number.isFinite(v)));
  if (c.labels.length < 2 || !all.length)
    return `<section class="card chart"><h3>${F.esc(title)}</h3><p class="hint">${F.L('Der Verlauf erscheint ab der zweiten gerechneten Periode.', 'The history appears from the second computed period on.')}</p></section>`;
  let min = Math.min(...all), max = Math.max(...all);
  if (c.unit !== 'ratio' || min >= 0) min = Math.min(0, min);
  if (max === min) max = min + 1;
  const tk = ticks(min, max); min = Math.min(min, tk[0]); max = Math.max(max, tk[tk.length - 1]);
  const n = c.labels.length;
  const x = (i: number) => l + (i * (W - l - r)) / (n - 1), y = (v: number) => top + (1 - (v - min) / (max - min)) * (H - top - bot);
  const grid = tk.map(v => `<line x1="${l}" x2="${W - r}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" class="${v === 0 ? 'base' : 'gl'}"/>
    <text x="${l - 6}" y="${(y(v) + 3.5).toFixed(1)}" text-anchor="end">${F.esc(axisLabel(F, c.unit, v))}</text>`).join('');
  const every = Math.ceil(n / 10);
  const xl = c.labels.map((p, i) => (i % every === 0 || i === n - 1) ? `<text x="${x(i).toFixed(1)}" y="${H - 6}" text-anchor="middle">${p}</text>` : '').join('');
  const lines = c.series.map(s => {
    const pts: string[] = []; s.values.forEach((v, i) => { if (v !== null && Number.isFinite(v)) pts.push(`${x(i).toFixed(1)},${y(v).toFixed(1)}`); });
    const lastI = s.values.reduce<number>((a, v, i) => (v !== null ? i : a), -1);
    const end = lastI >= 0 && s.label ? `<text class="dl ${s.cls}" x="${(x(lastI) + 6).toFixed(1)}" y="${(y(s.values[lastI]!) + 4).toFixed(1)}">${F.esc(s.label)}</text>` : '';
    const dot = lastI >= 0 && !s.dash ? `<circle cx="${x(lastI).toFixed(1)}" cy="${y(s.values[lastI]!).toFixed(1)}" r="4" class="pt ${s.cls}"/>` : '';
    return `<polyline points="${pts.join(' ')}" class="ln ${s.cls} ${s.dash ? 'dash' : ''}"/>${dot}${end}`;
  }).join('');
  const shown = c.series.filter(s => !s.dash || s.name);
  const keys: [string, string][] = c.legend ?? shown.map(s => [`${s.cls} ${s.dash ? 'dash' : ''}`, s.name]);
  const legend = keys.length >= 2 ? `<p class="legend">${keys.map(([k, nm]) => `<span><i class="lk ${k}"></i>${F.esc(nm)}</span>`).join('')}</p>` : '';
  const table = `<details class="tbl"><summary>${F.L('Tabelle', 'Table')}</summary><div class="tablewrap"><table class="list"><tr><th>${F.L('Periode', 'Period')}</th>${c.series.map(s => `<th class="n">${F.esc(s.name)}</th>`).join('')}</tr>
    ${c.labels.map((p, i) => `<tr><th>${p}</th>${c.series.map(s => `<td class="n">${s.values[i] === null ? '' : F.esc(value(F, c.unit, s.values[i]!))}</td>`).join('')}</tr>`).join('')}</table></div></details>`;
  return `<section class="card chart"><h3>${F.esc(title)}</h3>${legend}
    <div class="cwrap"><svg viewBox="0 0 ${W} ${H}" class="lc" role="img" aria-label="${F.esc(title)}" data-chart="${id}" data-l="${l}" data-r="${r}" data-w="${W}">
      ${grid}${xl}${lines}<line class="xh" x1="0" x2="0" y1="${top}" y2="${H - bot}" visibility="hidden"/></svg><div class="tip" hidden></div></div>
    ${note ? `<p class="hint">${note}</p>` : ''}${table}</section>`;
}

/** hover: nearest period, one readout with every series (values first) */
export function hover(ev: PointerEvent, F: Fmt) {
  const svg = (ev.target as Element).closest?.('svg[data-chart]') as SVGSVGElement | null;
  document.querySelectorAll('svg[data-chart] .xh').forEach(e => { if (!svg || !svg.contains(e)) e.setAttribute('visibility', 'hidden'); });
  document.querySelectorAll('.cwrap .tip').forEach(e => { if (!svg || e.parentElement !== svg.parentElement) (e as HTMLElement).hidden = true; });
  if (!svg) return;
  const c = CHARTS[Number(svg.dataset.chart)]; if (!c) return;
  const box = svg.getBoundingClientRect(), W = Number(svg.dataset.w), l = Number(svg.dataset.l), r = Number(svg.dataset.r);
  const px = ((ev.clientX - box.left) / box.width) * W, n = c.labels.length;
  const i = Math.max(0, Math.min(n - 1, Math.round(((px - l) / (W - l - r)) * (n - 1))));
  const xv = l + (i * (W - l - r)) / (n - 1);
  const xh = svg.querySelector('.xh')!; xh.setAttribute('x1', String(xv)); xh.setAttribute('x2', String(xv)); xh.setAttribute('visibility', 'visible');
  const tip = svg.parentElement!.querySelector('.tip') as HTMLElement;
  tip.textContent = '';
  const h = document.createElement('b'); h.textContent = `${F.L('Periode', 'Period')} ${c.labels[i]}`; tip.appendChild(h);
  for (const s of c.series) {
    const v = s.values[i]; if (v === null || v === undefined || (s.dash && s.values.length > n - 1 && i !== s.values.length - 1 && c.series.some(o => !o.dash && o.cls === s.cls))) continue;
    const row = document.createElement('div'), k = document.createElement('i'), val = document.createElement('strong'), nm = document.createElement('span');
    k.className = `lk ${s.cls} ${s.dash ? 'dash' : ''}`; val.textContent = value(F, c.unit, v); nm.textContent = s.name;
    row.append(k, val, nm); tip.appendChild(row);
  }
  tip.hidden = false;
  const left = (xv / W) * box.width, wrapW = svg.parentElement!.clientWidth;
  tip.style.left = `${Math.min(Math.max(0, left + 12), Math.max(0, wrapW - tip.offsetWidth))}px`;
  tip.style.top = '8px';
}

const P3 = [1, 2, 3], PN = ['A', 'B', 'C'], PC = ['s1', 's2', 's3'];
/** linear trend over the last up to four periods, one period ahead (ENTSCHEIDUNGEN.md no. 37) */
function trend(values: number[]): number | null {
  const ys = values.slice(-4), m = ys.length; if (m < 2) return null;
  const xs = ys.map((_, i) => i), mx = (m - 1) / 2, my = ys.reduce((a, b) => a + b, 0) / m;
  const b = xs.reduce((a, xi, i) => a + (xi - mx) * (ys[i] - my), 0) / xs.reduce((a, xi) => a + (xi - mx) ** 2, 0);
  return Math.max(0, my + b * (m - mx));
}

function ownView(g: Game, u: number, F: Fmt): string {
  const R = greenname(g), labels = R.map((_, k) => k);
  if (R.length < 2) return '';
  const one = (id: string, unit: Unit, title: string, note = '') => chart(F, title, { labels, unit, series: [{ name: title, values: R.map(r => num(r, id, u)), cls: 's1' }] }, note);
  const perProduct = (id: string, unit: Unit, title: string) => chart(F, title, { labels, unit,
    series: P3.map(p => ({ name: `${F.L('Produkt', 'Product')} ${PN[p - 1]}`, label: PN[p - 1], values: R.map(r => num(r, id, u, p)), cls: PC[p - 1] })) });
  // sales with trend
  const salesSeries: Series[] = [];
  const tl = [...labels, labels.length];
  for (const p of P3) {
    const vals = R.map(r => num(r, 'salesQuantity', u, p)), tr = trend(vals);
    salesSeries.push({ name: `${F.L('Produkt', 'Product')} ${PN[p - 1]}`, label: tr === null ? PN[p - 1] : undefined, values: [...vals, null], cls: PC[p - 1] });
    if (tr !== null) salesSeries.push({ name: `${F.L('Trend', 'Trend')} ${PN[p - 1]}`, label: PN[p - 1], values: [...vals.map((v, i) => (i === vals.length - 1 ? v : null)), tr], cls: PC[p - 1], dash: true });
  }
  const priceCost = P3.map(p => chart(F, `${F.L('Preis und Selbstkosten', 'Price and full cost')} ${PN[p - 1]}`, { labels, unit: 'dm', series: [
    { name: F.L('Preis', 'Price'), values: R.map(r => num(r, 'price', u, p)), cls: PC[p - 1] },
    { name: F.L('Selbstkosten je Stück', 'Full cost per unit'), values: R.map(r => num(r, 'fullCostPerUnit', u, p)), cls: 'mut', dash: true }] })).join('');
  const heads = R.map(r => [0, 1, 2, 3, 4, 5].reduce((a, q) => a + num(r, 'headCount', u, q), 0));
  const sec = (h: string, inner: string) => `<h2 class="mt">${h}</h2><div class="charts">${inner}</div>`;
  return sec(F.L('Erfolg', 'Results'), one('cumulativeProfit', 'money', F.L('Kumulierter Jahresüberschuss', 'Cumulative profit')) + one('revenue', 'money', F.L('Gesamtumsatz', 'Total revenue')))
    + sec(F.L('Absatz', 'Sales'), chart(F, F.L('Absatzmenge je Produkt', 'Units sold per product'), { labels: tl, unit: 'count', series: salesSeries },
        F.L('Gestrichelt: Trend der letzten bis zu vier Perioden, eine Periode weitergeführt. Eine einfache Fortschreibung, keine Prognose.', 'Dashed: trend of the last up to four periods, carried one period ahead. A simple extrapolation, not a forecast.'))
      + perProduct('marketShare', 'pct', F.L('Marktanteil je Produkt', 'Market share per product')) + priceCost)
    + sec(F.L('Marketing', 'Marketing'), perProduct('productPolicyBudget', 'money', F.L('Ausgaben Produktpolitik (F&E)', 'Product policy spending (R&D)'))
      + perProduct('advertisingBudget', 'money', F.L('Ausgaben Kommunikation (Werbung)', 'Communication spending (advertising)'))
      + perProduct('distributionBudget', 'money', F.L('Ausgaben Distribution (Vertrieb)', 'Distribution spending (sales)')))
    + sec(F.L('Personal', 'Personnel'), chart(F, F.L('Personalbestand', 'Head count'), { labels, unit: 'count', series: [{ name: F.L('Personalbestand', 'Head count'), values: heads, cls: 's1' }] })
      + one('personnelCost', 'money', F.L('Personalkosten', 'Personnel cost')))
    + sec(F.L('Kennzahlen', 'Ratios'), one('roi', 'pct', 'ROI') + one('returnOnEquity', 'pct', F.L('EK-Rentabilität', 'Return on equity'))
      + one('returnOnSales', 'pct', F.L('Umsatzrentabilität', 'Return on sales')) + one('returnOnTotalCapital', 'pct', F.L('GK-Rentabilität', 'Return on total capital'))
      + one('liquidity', 'pct', F.L('Liquidität 1. Grades', 'Cash ratio')) + one('debtEquityRatio', 'ratio', F.L('Verschuldungsgrad', 'Gearing (debt to equity)')));
}

function softView(g: Game, u: number, F: Fmt): string {
  const R = greenname(g), Q = pgr(g), labels = R.map((_, k) => k), ql = Q.map((_, k) => k);
  const one = (title: string, unit: Unit, lab: number[], values: number[], note = '') =>
    chart(F, title, { labels: lab, unit, series: [{ name: title, values, cls: 's1' }] }, note);
  return `<div class="charts">${one(F.L('Unternehmensimage', 'Corporate image'), 'count', labels, R.map(r => num(r, 'image', u)))}
    ${one(F.L('Unternehmenskultur', 'Corporate culture'), 'count', ql, Q.map(r => Math.round(num(r, 'culture', u) * 100)), F.L('Index, 100 ist der Ausgangswert.', 'Index, 100 is the starting value.'))}
    ${one(F.L('Fluktuation (Kündigungen)', 'Staff turnover (resignations)'), 'count', ql, Q.map(r => num(r, 'resignations', u)))}
    ${one(F.L('Leistungsgrad', 'Performance level'), 'pct', ql, Q.map(r => num(r, 'performanceLevel', u)))}
    ${one(F.L('Krankenstand (Personen)', 'Sickness absence (persons)'), 'count', ql, Q.map(r => num(r, 'sickCount', u)))}</div>`;
}

function compareView(g: Game, u: number, F: Fmt, bankrupt: (v: number) => boolean): string {
  const R = greenname(g), labels = R.map((_, k) => k), last = R[R.length - 1], nU = g.companies;
  if (!last) return '';
  const us = Array.from({ length: nU }, (_, i) => i + 1);
  const cols: [string, (v: number) => string][] = [
    [F.L('Umsatz', 'Revenue'), v => F.money(num(last, 'revenue', v))],
    [F.L('Gewinn der Periode', 'Profit of the period'), v => F.money(num(last, 'profitAfterTax', v))],
    [F.L('Kumuliert', 'Cumulative'), v => F.money(num(last, 'cumulativeProfit', v))],
    ...P3.map(p => [`${F.L('Anteil', 'Share')} ${PN[p - 1]}`, (v: number) => F.fmt(num(last, 'marketShare', v, p), 1) + ' %'] as [string, (v: number) => string]),
    ['ROI', v => F.fmt(num(last, 'roi', v), 1) + ' %'],
    [F.L('EK-Rendite', 'ROE'), v => F.fmt(num(last, 'returnOnEquity', v), 1) + ' %'],
    [F.L('Liquidität', 'Cash ratio'), v => F.fmt(num(last, 'liquidity', v), 1) + ' %'],
    [F.L('Verschuldung', 'Gearing'), v => F.fmt(num(last, 'debtEquityRatio', v), 2)],
    [F.L('Personal', 'Staff'), v => F.fmt([0, 1, 2, 3, 4, 5].reduce((a, q) => a + num(last, 'headCount', v, q), 0))],
  ];
  const rows = us.map(v => `<tr class="${v === u ? 'me' : ''}"><th>${F.esc(F.name(v))}${bankrupt(v) ? ` <span class="badge bad">${F.L('insolvent', 'bankrupt')}</span>` : ''}</th>${cols.map(([, f]) => `<td class="n">${f(v)}</td>`).join('')}</tr>`).join('');
  const all = (id: string, unit: Unit, title: string) => chart(F, title, { labels, unit,
    series: [...us.filter(v => v !== u), u].map(v => ({ name: F.name(v), label: String(v), values: R.map(r => num(r, id, v)), cls: v === u ? 's1 me' : 'mut' })),
    legend: [['s1', `${F.name(u)} (${F.L('Sie', 'you')})`], ['', F.L('die anderen, Nummer am Linienende', 'the others, number at the line end')]] });
  return `<section class="card"><h2>${F.L('Stand nach Periode', 'Position after period')} ${R.length - 1}</h2>
      <div class="tablewrap"><table class="list"><tr><th></th>${cols.map(([h]) => `<th class="n">${h}</th>`).join('')}</tr>${rows}</table></div>
      <p class="hint">${F.L('Die Zahlen, die die Ergebnisse jedes Unternehmens ohnehin zeigen. Preise und Budgets der anderen stehen im Marktforschungsbericht.', 'The figures that every company\'s results show anyway. Prices and budgets of the others are in the market research report.')}</p></section>
    <div class="charts">${all('cumulativeProfit', 'money', F.L('Kumulierter Jahresüberschuss', 'Cumulative profit'))}${all('revenue', 'money', F.L('Gesamtumsatz', 'Total revenue'))}</div>`;
}

export function statsView(g: Game, u: number, tab: StatsTab, F: Fmt, bankrupt: (v: number) => boolean): string {
  CHARTS.length = 0;
  const tabs: [StatsTab, string][] = [['own', F.L('Mein Unternehmen', 'My company')], ['soft', 'Softfacts'], ['compare', F.L('Vergleich', 'Comparison')]];
  const R = greenname(g);
  const body = R.length < 2 ? `<p class="hint">${F.L('Die Statistik erscheint, sobald die erste Periode gerechnet ist.', 'The statistics appear once the first period has been computed.')}</p>`
    : tab === 'own' ? ownView(g, u, F) : tab === 'soft' ? softView(g, u, F) : compareView(g, u, F, bankrupt);
  return `<section class="card statshead"><h1>${F.L('Statistik', 'Statistics')}</h1>
      <div class="seg" role="tablist">${tabs.map(([k, l]) => `<button role="tab" data-stab="${k}" aria-selected="${k === tab}" class="${k === tab ? 'on' : ''}">${l}</button>`).join('')}</div>
      <p class="hint">${F.L('Periode 0 ist die Eröffnungsperiode. Fahren Sie über ein Diagramm oder tippen Sie darauf, um die Werte einer Periode zu sehen.', 'Period 0 is the opening period. Hover over or tap a chart to see the values of a period.')}</p></section>${body}`;
}
