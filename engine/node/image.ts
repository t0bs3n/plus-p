// Load the LE1 memory image and the installation template from disk (Node).
import { readFileSync } from 'node:fs';
import type { Image } from '../src/game.ts';
import { loadDir } from './period.ts';
const IMG = new URL('../image/', import.meta.url).pathname;
export function loadImage(): Image {
  const meta = JSON.parse(readFileSync(IMG + 'image.json', 'utf8'));
  const codeSegs = new Map<number, Uint8Array>();
  for (const para of Object.keys(meta.code_segs)) codeSegs.set(parseInt(para, 16), new Uint8Array(readFileSync(IMG + `seg_${para}.bin`)));
  return { ds: new Uint8Array(readFileSync(IMG + 'ds.bin')), dsSeg: meta.ds_seg, heapNext: meta.heap_next, codeSegs };
}
export function loadTemplate() { return loadDir(new URL('../template/', import.meta.url).pathname); }
