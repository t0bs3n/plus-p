// Storage of multiplayer games behind a small interface, so the game logic (games.ts) does not know whether
// it runs on a local file system or on a hosted database / object store.
//
// FileStore layout, one directory per game:
//   <root>/<id>/meta.json            game metadata (GameMeta), the commit point of every change
//   <root>/<id>/state-<version>.blob the current game blob (Game.serialize()); older versions are removed
//   <root>/<id>/periods/p<NNN>.blob  the game right after the computation that opened period NNN (start states)
//   <root>/<id>/log.jsonl            append-only log of submissions, leader actions and period computations
// A change writes the new blob (and snapshot) under new names first and then replaces meta.json by an atomic
// rename; a crash in between leaves an orphan blob, never a meta.json that points to a missing or half-written blob.
import { promises as fsp } from 'node:fs';
import * as path from 'node:path';

export type Mode = 'moderated' | 'automatic';
export type Schedule =
  | { kind: 'none' }
  | { kind: 'weekly'; days: number[]; time: string; tz: string }          // ISO weekdays 1 (Mon) .. 7 (Sun), 'HH:MM'
  | { kind: 'list'; deadlines: string[] };                                // ISO timestamps
export interface TeamMeta { state: 'none' | 'draft' | 'submitted'; lastChange: string | null; saves: number; rev: number; }
export interface GameMeta {
  id: string; name: string; created: string; mode: Mode;
  companies: number; size: number; labourMarket: number; cycle: number; rules: 1997 | 2026;
  masterKeyHash: string; joinKeys: string[];              // joinKeys[u-1]
  period: number; version: number; locked: boolean;
  schedule: Schedule; deadline: string | null;            // next deadline (ISO) or none
  lockAtDeadline: boolean;                                 // moderated: refuse submissions after the deadline
  teams: { [u: string]: TeamMeta };
  lastComputed: string | null;
  blob: string;                                            // file name of the current blob (state-<version>.blob)
}
export interface LogEntry { t: string; type: string; [k: string]: unknown; }
/** a message (SPIELER.md 3.8): from 0 = game master */
export interface MailMsg { n: number; t: string; period: number; from: number; to: number[]; text: string; }

export interface Store {
  /** ids of all games */
  list(): Promise<string[]>;
  readMeta(id: string): Promise<GameMeta | null>;
  /** the current game blob of a game (as referenced by its meta) */
  readBlob(id: string, meta: GameMeta): Promise<Uint8Array>;
  /** the game as it was when period `period` opened (null if not kept) */
  readSnapshot(id: string, period: number): Promise<Uint8Array | null>;
  /** create a new game; fails if the id exists */
  create(id: string, meta: GameMeta, blob: Uint8Array, snapshot: { period: number; blob: Uint8Array }): Promise<void>;
  /** commit a change: optional new blob, optional period snapshot, then the new meta (the commit point) */
  commit(id: string, meta: GameMeta, change?: { blob?: Uint8Array; snapshot?: { period: number; blob: Uint8Array } }): Promise<void>;
  appendLog(id: string, entry: LogEntry): Promise<void>;
  readLog(id: string, limit?: number): Promise<LogEntry[]>;
  appendMail(id: string, msg: MailMsg): Promise<void>;
  readMail(id: string): Promise<MailMsg[]>;
  /** run fn exclusively for this game (submissions and period computations never interleave) */
  withLock<T>(id: string, fn: () => Promise<T>): Promise<T>;
}

const ID_RE = /^[A-Z0-9]{4,16}$/;

export class FileStore implements Store {
  root: string;
  private locks = new Map<string, Promise<unknown>>();
  constructor(root: string) { this.root = root; }
  private dir(id: string) { if (!ID_RE.test(id)) throw new Error('bad game id'); return path.join(this.root, id); }

  async list() {
    try { return (await fsp.readdir(this.root)).filter(n => ID_RE.test(n)); } catch { return []; }
  }
  async readMeta(id: string) {
    if (!ID_RE.test(id)) return null;
    try { return JSON.parse(await fsp.readFile(path.join(this.dir(id), 'meta.json'), 'utf8')) as GameMeta; }
    catch (e: any) { if (e.code === 'ENOENT') return null; throw e; }
  }
  async readBlob(id: string, meta: GameMeta) { return new Uint8Array(await fsp.readFile(path.join(this.dir(id), meta.blob))); }
  async readSnapshot(id: string, period: number) {
    try { return new Uint8Array(await fsp.readFile(path.join(this.dir(id), 'periods', snapName(period)))); }
    catch (e: any) { if (e.code === 'ENOENT') return null; throw e; }
  }
  async create(id: string, meta: GameMeta, blob: Uint8Array, snapshot: { period: number; blob: Uint8Array }) {
    await fsp.mkdir(this.root, { recursive: true });
    await fsp.mkdir(this.dir(id));                       // throws EEXIST for a taken id
    await fsp.mkdir(path.join(this.dir(id), 'periods'));
    await this.commit(id, meta, { blob, snapshot });
  }
  async commit(id: string, meta: GameMeta, change: { blob?: Uint8Array; snapshot?: { period: number; blob: Uint8Array } } = {}) {
    const d = this.dir(id);
    const old = await this.readMeta(id);
    if (change.snapshot) await atomicWrite(path.join(d, 'periods', snapName(change.snapshot.period)), change.snapshot.blob);
    if (change.blob) { meta.blob = `state-${meta.version}.blob`; await atomicWrite(path.join(d, meta.blob), change.blob); }
    await atomicWrite(path.join(d, 'meta.json'), Buffer.from(JSON.stringify(meta, null, 1)));
    if (old && old.blob !== meta.blob) await fsp.rm(path.join(d, old.blob), { force: true });
  }
  async appendLog(id: string, entry: LogEntry) {
    await fsp.appendFile(path.join(this.dir(id), 'log.jsonl'), JSON.stringify(entry) + '\n');
  }
  async readLog(id: string, limit = 200) {
    try {
      const lines = (await fsp.readFile(path.join(this.dir(id), 'log.jsonl'), 'utf8')).split('\n').filter(Boolean);
      return lines.slice(-limit).map(l => JSON.parse(l) as LogEntry);
    } catch { return []; }
  }
  async appendMail(id: string, msg: MailMsg) {
    await fsp.appendFile(path.join(this.dir(id), 'mail.jsonl'), JSON.stringify(msg) + '\n');
  }
  async readMail(id: string) {
    try { return (await fsp.readFile(path.join(this.dir(id), 'mail.jsonl'), 'utf8')).split('\n').filter(Boolean).map(l => JSON.parse(l) as MailMsg); }
    catch { return []; }
  }
  withLock<T>(id: string, fn: () => Promise<T>): Promise<T> {
    const prev = this.locks.get(id) ?? Promise.resolve();
    const run = prev.then(fn, fn);
    const tail = run.catch(() => undefined);
    this.locks.set(id, tail);
    tail.then(() => { if (this.locks.get(id) === tail) this.locks.delete(id); });
    return run;
  }
}

function snapName(period: number) { return `p${String(period).padStart(3, '0')}.blob`; }

/** write to a temporary file in the same directory, fsync, then rename over the target */
export async function atomicWrite(file: string, data: Uint8Array) {
  const tmp = `${file}.${process.pid}.${Math.random().toString(36).slice(2)}.tmp`;
  const fh = await fsp.open(tmp, 'w');
  try { await fh.writeFile(data); await fh.sync(); } finally { await fh.close(); }
  await fsp.rename(tmp, file);
}
