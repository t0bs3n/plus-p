// Short, readable random codes (game ids, join keys, game master keys) and their comparison.
import { randomInt, createHash, timingSafeEqual } from 'node:crypto';

/** no 0/O, 1/I/L: codes are read aloud and typed from a projector */
export const ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
export function code(n: number): string { let s = ''; for (let i = 0; i < n; i++) s += ALPHABET[randomInt(ALPHABET.length)]; return s; }
/** a key in groups of four, e.g. K7QM-X3PA */
export function groupedKey(groups: number): string { return Array.from({ length: groups }, () => code(4)).join('-'); }
/** canonical form of a typed key: upper case, separators removed */
export function normKey(k: string): string { return String(k ?? '').toUpperCase().replace(/[\s\-_.]/g, ''); }
export function hashKey(k: string): string { return createHash('sha256').update('plusp:' + normKey(k)).digest('hex'); }
export function sameKey(a: string, b: string): boolean {
  const x = Buffer.from(hashKey(a), 'hex'), y = Buffer.from(hashKey(b), 'hex');
  return timingSafeEqual(x, y);
}
export function sameHash(key: string, hash: string): boolean {
  const x = Buffer.from(hashKey(key), 'hex'), y = Buffer.from(hash, 'hex');
  return x.length === y.length && timingSafeEqual(x, y);
}
