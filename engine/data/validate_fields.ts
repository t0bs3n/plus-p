// Validates fields.ts: unique ids per record, bounds, overlaps, dash characters; prints counts and
// decodes a sample of fields from the archived test game. Run: node validate_fields.ts [gameDir]
import { FIELDS, RECORD_SIZES } from './fields.ts';
import type { Field } from './fields.ts';
import { readFileSync, existsSync } from 'node:fs';

const size = (f: Field): number => {
  switch (f.type) {
    case 'byte': case 'sbyte': case 'char': return 1;
    case 'int16': case 'uint16': return 2;
    case 'int32': return 4;
    case 'real': return 6;
    case 'string': return (f.len ?? 255) + 1;
    case 'bytes': return f.len ?? 0;
  }
};

function* offsets(f: Field): Generator<[number, number[]]> {
  const dims = f.dims ?? [];
  const idx = dims.map(d => d.from);
  while (true) {
    let o = f.off;
    dims.forEach((d, i) => { o += (idx[i] - d.from) * d.stride; });
    yield [o, idx.slice()];
    let i = dims.length - 1;
    while (i >= 0) { idx[i]++; if (idx[i] <= dims[i].to) break; idx[i] = dims[i].from; i--; }
    if (i < 0) return;
  }
}

let errors = 0;
const err = (m: string) => { errors++; console.log('ERROR ' + m); };

// ids, bounds, overlaps
const ids = new Map<string, Set<string>>();
const owner = new Map<string, (string | null)[]>();
for (const r of Object.keys(RECORD_SIZES)) owner.set(r, new Array(RECORD_SIZES[r as keyof typeof RECORD_SIZES]).fill(null));
for (const f of FIELDS) {
  const s = ids.get(f.rec) ?? new Set();
  if (s.has(f.id)) err(`duplicate id ${f.rec}.${f.id}`);
  s.add(f.id); ids.set(f.rec, s);
  const rs = RECORD_SIZES[f.rec];
  if (rs === undefined) { err(`unknown record ${f.rec}`); continue; }
  if (!/^[a-z][A-Za-z0-9]*$/.test(f.id)) err(`id not camelCase: ${f.id}`);
  for (const d of f.dims ?? []) if (d.to < d.from || d.stride <= 0) err(`bad dim ${f.rec}.${f.id}.${d.name}`);
  if ((f.type === 'string' || f.type === 'bytes') && f.len === undefined) err(`missing len ${f.rec}.${f.id}`);
  const n = size(f);
  const map = owner.get(f.rec)!;
  for (const [o, idx] of offsets(f)) {
    if (o < 0 || o + n > rs) { err(`out of bounds ${f.rec}.${f.id}[${idx}] at 0x${o.toString(16)}+${n} > ${rs}`); continue; }
    for (let b = o; b < o + n; b++) {
      if (map[b] !== null && map[b] !== f.id) { err(`overlap ${f.rec} byte 0x${b.toString(16)}: ${map[b]} / ${f.id}`); break; }
      if (map[b] === f.id) { err(`self-overlap ${f.rec}.${f.id} at 0x${b.toString(16)}`); break; }
      map[b] = f.id;
    }
  }
  if (f.range && f.range[0] > f.range[1]) err(`bad range ${f.rec}.${f.id}`);
}

// em / en dashes anywhere in the module source
const src = readFileSync(new URL('./fields.ts', import.meta.url), 'utf8');
if (/[–—]/.test(src)) err('en or em dash found in fields.ts');

// counts
const roles = ['decision', 'state', 'result', 'parameter', 'internal'] as const;
console.log('record'.padEnd(12) + 'fields  ' + roles.map(r => r.padEnd(10)).join('') + 'bytes covered');
let total = 0;
for (const r of Object.keys(RECORD_SIZES)) {
  const fs = FIELDS.filter(f => f.rec === r);
  total += fs.length;
  const cov = owner.get(r)!.filter(x => x !== null).length;
  console.log(r.padEnd(12) + String(fs.length).padEnd(8) + roles.map(ro => String(fs.filter(f => f.role === ro).length).padEnd(10)).join('') + `${cov}/${RECORD_SIZES[r as keyof typeof RECORD_SIZES]}`);
}
console.log('total'.padEnd(12) + total + '   ' + roles.map(ro => `${ro} ${FIELDS.filter(f => f.role === ro).length}`).join(', '));

// sample decode against the archived test game
const real48 = (b: Buffer, o: number): number => {
  const e = b[o]; if (e === 0) return 0;
  const sign = b[o + 5] & 0x80 ? -1 : 1;
  let m = (b[o + 5] & 0x7f) | 0x80;
  for (let i = 4; i >= 1; i--) m = m * 256 + b[o + i];
  return sign * m / 2 ** 39 * 2 ** (e - 129);
};
const read = (f: Field, b: Buffer, base: number, o: number): string | number => {
  const a = base + o;
  switch (f.type) {
    case 'byte': return b.readUInt8(a);
    case 'sbyte': return b.readInt8(a);
    case 'char': return String.fromCharCode(b[a]);
    case 'int16': return b.readInt16LE(a);
    case 'uint16': return b.readUInt16LE(a);
    case 'int32': return b.readInt32LE(a);
    case 'real': return Math.round(real48(b, a) * 1000) / 1000;
    case 'string': return b.subarray(a + 1, a + 1 + b[a]).toString('latin1');
    case 'bytes': return b.subarray(a, a + (f.len ?? 0)).toString('hex');
  }
};
const game = process.argv[2] ?? new URL('../../absatz_a_states/v1/', import.meta.url).pathname;
const files: Record<string, [string, number]> = {
  company: ['ARBDAT/u_1.udt', -1], environment: ['ARBDAT/env.tmp', 0], fin: ['ARBDAT/FIN.DAT', 0],
  img: ['ARBDAT/IMG.DAT', 0], haupt: ['HAUPT/HAUPT.DTA', 0], personnel: ['ARBDAT/PERSDAT/MU1_P2.DAT', 0],
};
const sample: Record<string, string[]> = {
  company: ['price', 'plannedSales', 'realisedSales', 'advertisingBudget', 'advertisingShare', 'salesPromotionShare', 'directMailShare', 'productPolicyBudget', 'image', 'plannedProduction', 'productStock', 'realisedProduction', 'productionPreference', 'maintenanceRate', 'machineCount', 'productiveCapacity', 'rawMaterialOrder', 'rawMaterialStock', 'rawMaterialPriceOffer', 'bsStock', 'cash', 'subscribedCapital', 'headCountTotal', 'headCount', 'debtorDiscountRate', 'immediatePaymentShare', 'machinePurchasePrice'],
  environment: ['scenarioCode', 'productName', 'prohibitivePrice', 'businessCycleIndex', 'advertisingWeight', 'rawMarketVolume', 'rawMinimumPrice', 'rawAveragePrice', 'newMachinePrice', 'newMachineCapacity', 'bsPrice', 'merchandisePrice', 'taxRate', 'overnightRate', 'mediumCreditRate', 'creditLimitFactor', 'earlyPayerShareMax'],
  fin: ['avgRawPrice', 'marketShare', 'totalAssets', 'totalEquityAndLiabilities', 'subscribedCapital', 'revenue', 'netIncome', 'fullCostPerUnit', 'ownWarehouse'],
  img: ['cannesHistory', 'anticyclicalFlag', 'imageHistory', 'scratchConstant'],
  haupt: ['leaderName', 'companyCount', 'dataPath', 'period', 'priceInputAllowed', 'chosenAlternative'],
  personnel: ['personnelNumber', 'age', 'name', 'qualification', 'wage', 'position', 'performanceLevel', 'hours', 'cultureIndex'],
};
for (const [rec, [file, recNo]] of Object.entries(files)) {
  const path = game + file;
  if (!existsSync(path)) { console.log(`(no ${path})`); continue; }
  const buf = readFileSync(path);
  const rs = RECORD_SIZES[rec as keyof typeof RECORD_SIZES];
  const n = Math.floor(buf.length / rs);
  const base = (recNo < 0 ? n + recNo : recNo) * rs;
  console.log(`\n${rec}: ${file} (${buf.length} bytes, ${n} records, showing record ${base / rs + 1})`);
  for (const id of sample[rec]) {
    const f = FIELDS.find(x => x.rec === rec && x.id === id)!;
    const vals: (string | number)[] = [];
    let k = 0;
    for (const [o] of offsets(f)) { if (k++ >= 6) { vals.push('...'); break; } vals.push(read(f, buf, base, o)); }
    console.log(`  ${id.padEnd(26)} 0x${f.off.toString(16).padStart(3, '0')} ${JSON.stringify(vals)}`);
  }
}
console.log(errors ? `\n${errors} problem(s)` : '\nOK: no problems');
process.exitCode = errors ? 1 : 0;
