// PLUS-P multiplayer server: node server/main.ts
// Environment: PORT (8080), HOST (0.0.0.0), PLUSP_DATA (server/data), PLUSP_WEB (web/plusp_full.html),
// PLUSP_TICK_MS (scheduler interval, 5000), PLUSP_CORS (1 = allow cross-origin API calls),
// PLUSP_CREATE_KEY (if set, creating a game needs this key as bearer token).
import * as http from 'node:http';
import * as path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadImage, loadTemplate } from '../engine/node/image.ts';
import { cloneFS } from '../engine/src/index.ts';
import { FileStore } from './store.ts';
import { GameService } from './games.ts';
import { makeHandler } from './http.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const env = process.env;
const port = Number(env.PORT ?? 8080), host = env.HOST ?? '0.0.0.0';
const dataDir = path.resolve(env.PLUSP_DATA ?? path.join(here, 'data'));
const webFile = path.resolve(env.PLUSP_WEB ?? path.join(here, '..', 'web', 'plusp_full.html'));
const tickMs = Number(env.PLUSP_TICK_MS ?? 5000);

const img = loadImage();
const tpl = loadTemplate();
const svc = new GameService(new FileStore(dataDir), img, () => cloneFS(tpl));
const server = http.createServer(makeHandler(svc, { webFile, cors: env.PLUSP_CORS === '1', createKey: env.PLUSP_CREATE_KEY || undefined }));

let ticking = false;
async function tick() {
  if (ticking) return; ticking = true;
  try { const done = await svc.tick(); for (const id of done) console.log(new Date().toISOString(), 'computed period of', id); }
  catch (e) { console.error('scheduler', e); }
  finally { ticking = false; }
}
server.listen(port, host, () => {
  const a = server.address();
  console.log(`PLUS-P server on http://${host}:${typeof a === 'object' && a ? a.port : port} data=${dataDir}`);
  void tick();                                   // catch up deadlines that passed while the server was down
  setInterval(tick, tickMs).unref();
});
const stop = () => { server.close(); process.exit(0); };
process.on('SIGINT', stop); process.on('SIGTERM', stop);
