// Graphics of the web front end: the +P mark, the illustrations (embedded WebP, applied as CSS backgrounds the
// first time they are used, so nothing is decoded before it is shown), donut charts in the original's pie
// colours, a few line icons.
import { IMAGES } from './images.ts';

// ------------------------------------------------------------------ logo
/** the original's mark: a bold plus before a large P (fixed colours, readable on light and dark pages) */
export function logo(size = 34, title = 'PLUS-P') {
  return `<svg class="logo" width="${size}" height="${size}" viewBox="0 0 64 64" role="img" aria-label="${title}">
    <rect width="64" height="64" rx="13" fill="#1B2422"/>
    <path d="M7 28.5h7.5V21h7v7.5H29v7h-7.5V43h-7v-7.5H7z" fill="#E0442A"/>
    <path fill="#F3F4F1" fill-rule="evenodd" d="M33 11h13.5C55.4 11 61 16.2 61 24.2S55.4 37.5 46.5 37.5H41.5V53H33zM41.5 18.5v11.6h4.6c4 0 6.4-2.2 6.4-5.8s-2.4-5.8-6.4-5.8z"/>
  </svg>`;
}
export function faviconHref() {
  const svg = logo(64).replace(/\s+/g, ' ').replace('class="logo" ', 'xmlns="http://www.w3.org/2000/svg" ');
  return 'data:image/svg+xml,' + encodeURIComponent(svg);
}

// ------------------------------------------------------------------ illustrations
let sheet: HTMLStyleElement | null = null;
const applied = new Set<string>();
function ensure(name: string) {
  if (applied.has(name) || !IMAGES[name] || typeof document === 'undefined') return;
  applied.add(name);
  if (!sheet) { sheet = document.createElement('style'); sheet.id = 'ill-sheet'; document.head.appendChild(sheet); }
  sheet.appendChild(document.createTextNode(`.ill-${name}{background-image:url("data:image/webp;base64,${IMAGES[name].b64}")}`));
}
export function hasImage(name: string) { return !!IMAGES[name]; }
/** an illustration as a block with the image's aspect ratio (width/height set by the CSS class `cls`) */
export function ill(name: string, cls = '', alt = '') {
  const im = IMAGES[name];
  if (!im) return '';
  ensure(name);
  return `<div class="ill ill-${name} ${cls}" style="aspect-ratio:${im.w}/${im.h};--ar:${(im.w / im.h).toFixed(4)}" ${alt ? `role="img" aria-label="${alt.replace(/"/g, '&quot;')}"` : 'aria-hidden="true"'}></div>`;
}

// ------------------------------------------------------------------ donut charts
/** the pie colours of the original's budget windows (sector 1 red, 2 orange, 3 yellow) */
export const PIE = ['var(--pie1)', 'var(--pie2)', 'var(--pie3)'];
/** donut of shares (any scale); r scales with `scale` (0..1) like the original's pies grow with the budget */
export function donut(values: number[], opts: { size?: number; scale?: number; label?: string; colours?: string[]; center?: string } = {}) {
  const size = opts.size ?? 76, cols = opts.colours ?? PIE;
  const total = values.reduce((a, v) => a + Math.max(0, v), 0);
  const s = Math.max(0.55, Math.min(1, opts.scale ?? 1));
  const R = (size / 2 - 2) * s, r = R * 0.56, c = size / 2;
  let out = '';
  if (total <= 0) out = `<circle cx="${c}" cy="${c}" r="${(R + r) / 2}" fill="none" stroke="var(--line)" stroke-width="${R - r}"/>`;
  else {
    let a0 = -Math.PI / 2;
    values.forEach((v, i) => {
      if (!(v > 0)) return;
      const a1 = a0 + (v / total) * Math.PI * 2;
      if (v >= total - 1e-9) {
        out += `<circle cx="${c}" cy="${c}" r="${(R + r) / 2}" fill="none" stroke="${cols[i % cols.length]}" stroke-width="${R - r}"/>`;
      } else {
        const p = (rad: number, a: number) => `${(c + rad * Math.cos(a)).toFixed(2)} ${(c + rad * Math.sin(a)).toFixed(2)}`;
        const large = a1 - a0 > Math.PI ? 1 : 0;
        out += `<path d="M${p(R, a0)}A${R} ${R} 0 ${large} 1 ${p(R, a1)}L${p(r, a1)}A${r} ${r} 0 ${large} 0 ${p(r, a0)}Z" fill="${cols[i % cols.length]}" stroke="#1B2422" stroke-width="1"/>`;
      }
      a0 = a1;
    });
  }
  const center = opts.center ? `<text x="${c}" y="${c + 4}" text-anchor="middle" class="dc">${opts.center}</text>` : '';
  return `<svg class="donut" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" role="img" aria-label="${(opts.label ?? '').replace(/"/g, '&quot;')}">${out}${center}</svg>`;
}

// ------------------------------------------------------------------ icons (stroke = currentColor)
const I = (d: string, extra = '') => `<svg class="ico" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"${extra}>${d}</svg>`;
export const ICON = {
  info: I('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>'),
  gear: I('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>'),
  scale: I('<path d="M12 3v18M5 7h14M5 7l-3 7a4 4 0 0 0 6 0zM19 7l-3 7a4 4 0 0 0 6 0z"/>'),
  mail: I('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>'),
  chart: I('<path d="M4 20V4M4 20h16"/><path d="M7 15l4-5 3 3 5-7"/>'),
  spark: I('<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>'),
  undo: I('<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>'),
  lock: I('<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>'),
  check: I('<path d="M20 6L9 17l-5-5"/>'),
  arrowR: I('<path d="M5 12h14M13 6l6 6-6 6"/>'),
  arrowL: I('<path d="M19 12H5M11 6l-6 6 6 6"/>'),
  book: I('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/>'),
};
