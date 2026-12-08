// HTTP API (JSON and binary) and static hosting of the web app. Node standard library only.
import * as http from 'node:http';
import { gzipSync } from 'node:zlib';
import { promises as fsp } from 'node:fs';
import { GameService, ApiError, type Who } from './games.ts';

export interface HttpOptions { webFile?: string; cors?: boolean; maxBody?: number; createKey?: string; }

/** failed key attempts per client address (brute-force brake) */
class Brake {
  hits = new Map<string, { n: number; since: number }>();
  limit = 30; windowMs = 10 * 60_000;
  blocked(ip: string) { const h = this.hits.get(ip); return !!h && Date.now() - h.since < this.windowMs && h.n >= this.limit; }
  fail(ip: string) {
    const h = this.hits.get(ip);
    if (!h || Date.now() - h.since >= this.windowMs) this.hits.set(ip, { n: 1, since: Date.now() }); else h.n++;
  }
}

export function makeHandler(svc: GameService, opts: HttpOptions = {}) {
  const brake = new Brake();
  const maxBody = opts.maxBody ?? 8 * 1024 * 1024;

  async function body(req: http.IncomingMessage): Promise<any> {
    const chunks: Buffer[] = []; let n = 0;
    for await (const c of req) { n += c.length; if (n > maxBody) throw new ApiError(413, 'too_large', 'request body too large'); chunks.push(c as Buffer); }
    if (!n) return {};
    try { return JSON.parse(Buffer.concat(chunks).toString('utf8')); } catch { throw new ApiError(400, 'bad_json', 'body is not JSON'); }
  }
  function keyOf(req: http.IncomingMessage) {
    const a = req.headers.authorization;
    if (a && /^Bearer\s+/i.test(a)) return a.replace(/^Bearer\s+/i, '').trim();
    const x = req.headers['x-plusp-key'];
    return typeof x === 'string' ? x : null;
  }
  function send(req: http.IncomingMessage, res: http.ServerResponse, status: number, data: unknown, headers: http.OutgoingHttpHeaders = {}) {
    let buf: Buffer, type: string;
    if (data instanceof Uint8Array) { buf = Buffer.from(data.buffer, data.byteOffset, data.byteLength); type = 'application/octet-stream'; }
    else { buf = Buffer.from(JSON.stringify(data)); type = 'application/json; charset=utf-8'; }
    const h: http.OutgoingHttpHeaders = { 'content-type': type, 'cache-control': 'no-store', ...headers };
    if (buf.length > 1024 && /\bgzip\b/.test(String(req.headers['accept-encoding'] ?? ''))) { buf = gzipSync(buf); h['content-encoding'] = 'gzip'; h['vary'] = 'accept-encoding'; }
    h['content-length'] = buf.length;
    res.writeHead(status, h); res.end(buf);
  }

  return async function handle(req: http.IncomingMessage, res: http.ServerResponse) {
    const url = new URL(req.url ?? '/', 'http://x');
    const ip = req.socket.remoteAddress ?? '?';
    if (opts.cors) {
      res.setHeader('access-control-allow-origin', '*');
      res.setHeader('access-control-allow-headers', 'authorization, content-type, x-plusp-key');
      res.setHeader('access-control-allow-methods', 'GET, POST, OPTIONS');
      res.setHeader('access-control-expose-headers', 'x-plusp-period, x-plusp-company, x-plusp-rev, x-plusp-version');
      if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return; }
    }
    try {
      const p = url.pathname;
      // ---- static web app
      if (req.method === 'GET' && (p === '/' || p === '/index.html' || p === '/plusp.html')) {
        if (!opts.webFile) throw new ApiError(404, 'no_web', 'web app not configured');
        let html: Buffer;
        try { html = await fsp.readFile(opts.webFile); } catch { throw new ApiError(404, 'no_web', 'web app not built (run web/build.sh)'); }
        const gz = /\bgzip\b/.test(String(req.headers['accept-encoding'] ?? ''));
        const out = gz ? gzipSync(html) : html;
        res.writeHead(200, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-cache', ...(gz ? { 'content-encoding': 'gzip' } : {}), 'content-length': out.length });
        res.end(out); return;
      }
      if (p === '/api/health') { send(req, res, 200, { ok: true, time: new Date().toISOString() }); return; }
      if (p === '/api/games' && req.method === 'POST') {
        if (opts.createKey && keyOf(req) !== opts.createKey) { brake.fail(ip); throw new ApiError(403, 'bad_key', 'creating games needs the server\'s creation key'); }
        send(req, res, 201, await svc.create(await body(req))); return;
      }

      const m = /^\/api\/games\/([A-Za-z0-9]{4,16})(?:\/([a-z]+))?\/?$/.exec(p);
      if (!m) throw new ApiError(404, 'not_found', 'no such endpoint');
      const id = m[1].toUpperCase(), action = m[2] ?? '';
      if (brake.blocked(ip)) throw new ApiError(429, 'too_many', 'too many failed attempts, try again later');
      let meta, who: Who;
      try { meta = await svc.meta(id); who = svc.authenticate(meta, keyOf(req)); }
      catch (e) { if (e instanceof ApiError && (e.status === 403 || e.status === 404)) brake.fail(ip); throw e; }
      const isGet = req.method === 'GET', isPost = req.method === 'POST';

      if (action === '' && isGet) { send(req, res, 200, await svc.status(meta, who)); return; }
      if (action === 'state' && isGet) {
        let u: number;
        if (who.role === 'team') {
          const q = url.searchParams.get('company');
          if (q !== null && Number(q) !== who.u) throw new ApiError(403, 'forbidden', 'own company only');
          u = who.u;
        } else {
          u = Number(url.searchParams.get('company') ?? 0);
          if (!(Number.isInteger(u) && u >= 0 && u <= meta.companies)) throw new ApiError(400, 'bad_input', 'company');
        }
        const blob = await svc.teamBlob(meta, u);
        send(req, res, 200, blob, { 'x-plusp-period': String(meta.period), 'x-plusp-company': String(u), 'x-plusp-version': String(meta.version),
          'x-plusp-rev': String(u ? meta.teams[u].rev : 0) });
        return;
      }
      if (action === 'submit' && isPost) { send(req, res, 200, await svc.submit(id, who, await body(req))); return; }
      if (action === 'mail' && isGet) { send(req, res, 200, await svc.mail(id, who)); return; }
      if (action === 'mail' && isPost) { send(req, res, 200, await svc.sendMail(id, who, await body(req))); return; }
      if (action === 'name' && isPost) {
        const b = await body(req);
        if (who.role === 'team' && b.company !== undefined && b.company !== null && Number(b.company) !== who.u) throw new ApiError(403, 'forbidden', 'own company only');
        const u = who.role === 'team' ? who.u : Number(b.company);
        send(req, res, 200, await svc.setName(id, who, u, b.name)); return;
      }
      // ---- game master
      if (['lock', 'compute', 'schedule', 'payment', 'backup', 'log'].includes(action)) svc.requireMaster(who);
      if (action === 'lock' && isPost) { const b = await body(req); send(req, res, 200, await svc.setLocked(id, b.locked !== false)); return; }
      if (action === 'compute' && isPost) {
        const b = await body(req);
        send(req, res, 200, await svc.compute(id, 'master', b.period === undefined ? undefined : Number(b.period))); return;
      }
      if (action === 'schedule' && isPost) { send(req, res, 200, await svc.setSchedule(id, await body(req))); return; }
      if (action === 'payment' && isPost) { const b = await body(req); send(req, res, 200, await svc.specialPayment(id, Number(b.company), Number(b.amount))); return; }
      if (action === 'backup' && isGet) {
        const blob = await svc.teamBlob(meta, 0);
        send(req, res, 200, blob, { 'content-disposition': `attachment; filename="plusp-${id}-p${meta.period}.ppg"`, 'x-plusp-period': String(meta.period) });
        return;
      }
      if (action === 'log' && isGet) { send(req, res, 200, await svc.log(id, Number(url.searchParams.get('limit') ?? 500))); return; }
      throw new ApiError(404, 'not_found', 'no such endpoint');
    } catch (e) {
      if (e instanceof ApiError) { send(req, res, e.status, { error: e.code, message: e.message }); return; }
      console.error(e);
      send(req, res, 500, { error: 'internal', message: 'internal error' });
    }
  };
}
