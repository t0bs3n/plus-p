# PLUS-P multiplayer server

The server runs the modes **Moderiert** (a game master starts each period computation) and **Automatisch**
(periods are computed at fixed deadlines). Solo mode needs no server: it runs entirely in the browser.

Node 22, TypeScript run directly (`node server/main.ts`), no npm dependencies. The engine (`engine/`) is used
unchanged; the server never edits engine files.

| File | Content |
|---|---|
| `main.ts` | entry point: configuration from the environment, HTTP server, scheduler |
| `http.ts` | routes, JSON and binary responses, gzip, CORS, static hosting of the web app, brake on wrong keys |
| `games.ts` | game logic: create, authenticate, status, team state, submissions, game master actions, period computation, scheduler tick |
| `ownership.ts` | which file belongs to whom, team blob, validation and merge of submissions, company names, special payments |
| `paths.ts` | the files a company may write (shared with the web client) |
| `store.ts` | the `Store` interface and `FileStore` (file system) |
| `schedule.ts` | deadlines: weekly rules in a time zone, explicit lists |
| `keys.ts` | readable random codes, key hashing |
| `test/` | end-to-end, security, automatic mode, restart and browser tests (`sh server/test/run.sh`) |

The client side is `web/net.ts` (API client and team synchronisation, runs in browsers and in Node) plus the
multiplayer screens in `web/ui.ts` (start screen, game master dashboard, team mode).

## Run

```
sh web/build.sh                 # builds web/plusp_full.html, which the server hosts at /
node server/main.ts             # http://localhost:8080
```

| Variable | Default | Meaning |
|---|---|---|
| `PORT`, `HOST` | `8080`, `0.0.0.0` | listen address (`PORT=0`: any free port) |
| `PLUSP_DATA` | `server/data` | game directories |
| `PLUSP_WEB` | `web/plusp_full.html` | the single-file web app served at `/` |
| `PLUSP_TICK_MS` | `5000` | how often the scheduler looks for passed deadlines |
| `PLUSP_CORS` | off | `1`: allow API calls from other origins (the API uses bearer keys, no cookies) |
| `PLUSP_CREATE_KEY` | none | if set, creating a game needs this key as bearer token (stops strangers from filling the disk) |

A period takes about 0.25 to 0.5 s for 2 to 4 companies (more with 20). It runs on the main thread; during
that time other requests wait.

## Roles and keys

Creating a game returns a **game master key** (three groups of four characters, e.g. `2QS5-R8BC-W4XP`) and
one **join key** per company (two groups, e.g. `PZPE-QNCP`), like the passwords of the original but random.
The alphabet has no 0/O and 1/I/L. Keys are sent as `Authorization: Bearer <key>` (or `X-PlusP-Key`);
case, spaces and dashes are ignored. The game id is six characters. The game master key is stored only as
a SHA-256 hash; the join keys are stored in plain text because the dashboard shows them. More than 30 wrong
keys or unknown game ids from one address within 10 minutes give HTTP 429.

## API

All bodies are JSON; errors are `{ "error": code, "message": text }` with the HTTP status below.

| Method and path | Who | Body / query | Result |
|---|---|---|---|
| `POST /api/games` | anyone (or `PLUSP_CREATE_KEY`) | `name`, `companies` 2..20, `size` 0..2, `labourMarket` 0..2, `cycle` 0..2, `rules` 1997/2026, `mode` `moderated`/`automatic`, `schedule`, `deadline`, `lockAtDeadline` | `201 { id, masterKey, joinKeys: [{company, key}], period, mode, deadline }` |
| `GET /api/games/:id` | team, master | | status: period, mode, deadline, schedule, locked, open, closedReason, computing, company names, `mail` (count, number of the last message, of the last one from others); team: own `company` and `team` (state, lastChange, rev); master: `teams` (join key, state, last change, special payment) and the last 40 log entries |
| `GET /api/games/:id/state` | team; master with `?company=u` (0 = whole game) | | binary game blob (`PPG1`, `Game.load`), headers `X-PlusP-Period`, `X-PlusP-Company`, `X-PlusP-Rev`, `X-PlusP-Version`; gzip if accepted |
| `POST /api/games/:id/submit` | team | `{ period, rev, files: {path: base64}, chosen?, live?, final? }` | `{ ok, period, rev, state, savedAt, files }` |
| `POST /api/games/:id/name` | team (own), master (`company`) | `{ name, company? }` | `{ ok, name }` (up to 20 characters, code page 437) |
| `GET /api/games/:id/mail` | team, master | | `{ messages }`: a team gets what it sent and what was sent to it, the game master every message (`n`, `t`, `period`, `from`, `to`, `text`; 0 = game master) |
| `POST /api/games/:id/mail` | team, master | `{ to: [0..n], text }` | `{ ok, message }`; own company and duplicates dropped, text 1 to 1,000 characters, 20 messages per sender within 10 minutes (429), at most 3,000 per game |
| `POST /api/games/:id/lock` | master | `{ locked }` | lock or unlock submissions |
| `POST /api/games/:id/compute` | master | `{ period }` (the period to close; guards against double clicks) | `{ ok, period, ms, next }` ('Neue Periode') |
| `POST /api/games/:id/schedule` | master | `{ schedule?, deadline?, lockAtDeadline?, mode? }` | set or move the deadline, change the schedule or the mode |
| `POST /api/games/:id/payment` | master | `{ company, amount }` 0..10,000,000 DM | special payment (Sonderzahlung) into the cash of the next period |
| `GET /api/games/:id/backup` | master | | the whole game blob (download `plusp-<id>-p<n>.ppg`) |
| `GET /api/games/:id/log` | master | `?limit=` | the log (JSON lines) |
| `GET /api/health` | anyone | | `{ ok, time }` |
| `GET /` | anyone | | the web app |

Schedules: `{ "kind": "weekly", "days": [1], "time": "10:00", "tz": "Europe/Berlin" }` (ISO weekdays, 1 =
Monday, wall-clock time in that zone, daylight saving handled), `{ "kind": "list", "deadlines": [ISO, ...] }`,
or `{ "kind": "none" }`. `deadline` sets the next deadline directly (moving it); `null` removes it.

Status codes: 400 invalid input or value out of range, 401 no key, 403 wrong key, not allowed or not a
writable file, 404 no game, 409 stale period or outdated revision, 413 body over 8 MB, 423 submissions closed
(locked, deadline passed, computing), 429 too many wrong keys.

## Periods, submissions and deadlines

* A team's changes are saved continuously: the client sends the changed files a moment after each change
  (`final` absent). 'Entscheidungen abgeben' sends `final: true`; the dashboard then shows the team as
  *abgegeben*. Both count: the period computation always uses the last saved state, as in the original,
  where there was no explicit submission either. A change after 'abgeben' keeps the team marked as
  submitted (the button shows the save state).
* `chosen` is the alternative that will be computed (haupt.dta); `live` is the alternative whose personnel
  state the live personnel files hold (`_hiring.json`, rule set 2026). Both are merged into the shared files
  for this company only.
* `rev` is the team's revision: two devices of one team cannot overwrite each other's files unnoticed
  (409 `conflict`, the client offers to reload).
* **Moderiert**: the game master computes when ready. A deadline is optional; with `lockAtDeadline` (default
  on) submissions are refused once it has passed, until the game master computes or moves it. Lock/unlock
  works at any time.
* **Automatisch**: the scheduler computes the period as soon as the deadline has passed. A submission that
  arrives after the deadline is refused with 423 (`closed_deadline`), or with 409 if the period has already
  been computed; the team then loads the new period and enters its decisions for it there (they go into the
  next period). Unsent local changes of the old period are dropped. After the computation the next deadline
  comes from the schedule; a list that runs out leaves the game waiting (the game master can add deadlines).
* After a restart the scheduler runs at once: a deadline that passed while the server was down is computed
  then (one computation; further deadlines of a list that also passed are skipped and logged).
* Under rule set 2026 the computation is `advancePeriod` (the chosen alternative's personnel files are put
  in place first); under 1997 the original's behaviour.
* After each computation submissions are open again, all teams are reset to *noch nichts*, and the game as
  it is then is kept as `periods/p<n>.blob` (start state of period n).

## File ownership

Paths are VFS paths as the engine writes them (`u` = company, `n` = current period, `k` = alternative 1..4).
"Others" is what a team sees of another company.

| Path | Owner | Team u reads | Team u writes | Others see |
|---|---|---|---|---|
| `ARBDAT/u_<u>_temp.dat` (alternatives 1..4 + record 5 = previous period) | u, input | yes | records 1..4: decision fields only (see validation) | start-of-period version with records 1..4 replaced by record 5 |
| `ARBDAT/PERSDAT/MU<u>_P<n>.DAT` (staff of the current period) | u, input | yes | whole records of 95 bytes | start-of-period version |
| `ARBDAT/PERSDAT/BEN_U<u>.DAT`, `BES_U<u>.DAT` (requests, offered/hired applicants) | u, input | yes | yes | start-of-period version |
| `ARBDAT/PERSDAT/TMP/MU<u>.T<k>`, `TMP/BESCH/BEN_U<u>.T<k>`, `TMP/BESCH/BES_U<u>.T<k>` (copies per alternative) | u, input | yes | yes | start-of-period version |
| `ARBDAT/PERSDAT/ABF<u>.DAT` (severance) | u, input | yes | yes (8 bytes) | start-of-period version |
| `ARBDAT/PERSDAT/KU<u>.DAT` (dismissals of this period, rule set 2026, not read by the period computation) | u, input | yes | yes (6-byte records of this period, alternatives 1..4) | start-of-period version |
| `ARBDAT/FIN/ums<u>_<k>.idt` (transfer counters) | u, input | yes | yes (2 bytes) | no |
| `ARBDAT/PERSDAT/TMP/BESCH/BEN_S<u>.T<k>` | u, private | yes | no | no |
| `ARBDAT/u_<u>.udt` (one record per computed period) | u, history | yes | no | yes (past results, also in the original's comparison) |
| `ARBDAT/PERSDAT/MU<u>_P<m>.DAT`, m < n | u, history | yes | no | only m = n-1 (read by the sales computation) |
| `ARBDAT/KONTROLL/wfile<u>` | u, carried state | yes | no | start-of-period version (read by the next computation) |
| `ARBDAT/ber_<u>.txt` (results report), `ex_<u>.txt`, `oje<u>.pas`, `KONTROLL/pro_<u>.sim`, `greennam.<u>` (statistics), `MAIL/u<u>e.txt`, `MAIL/news<u>.dat`, `B<u>.DAT`, `ANALYSE/BER_<u>_K.TXT` | u, private | yes | no | no |
| `HAUPT/haupt.dta` | shared | yes, others' chosen alternative reset to 1 | only via `chosen` and `name` | |
| `_hiring.json` | shared | own entry only | only via `live` | |
| `ARBDAT/sonderz.dat` | shared (game master) | own amount only | no | |
| `ARBDAT/working.dat` | shared | yes | no | |
| `ARBDAT/KONTROLL/abskontr.pas` (sales debug log, all companies), `MAIL/u0e.txt`, `news0.dat`, `greennam.0` | game master | no | no | |
| `CONFIG.PP`, `_plusp.json`, `ARBDAT/env.edt`, `env.tmp`, `fin.dat`, `FIN/fin<m>.dat`, `FIN/end_um.dat`, `greennam`, `img.dat`, `absatz`, `PERSDAT/A_P<m>.DAT` (labour pool), `MA_P<m>.DAT`, `MUSTDAT/*`, `MU0_P<m>.DAT`, `BEN_[PAB].TMP` | public | yes | no | |
| anything else | game master (deny by default) | no | no | |

The team blob therefore contains the public files, everything of the own company, and of the other
companies only what the preview (`preview()`, the real period computation on a copy) needs, as it was at
the start of the period. Tested: the preview computed on a team blob is byte-identical to the preview on the
full game, and the team blob never contains another company's current alternatives, current personnel
files, reports, statistics or mail.

## Security model

* Authentication by key per game; the role (game master or company u) follows from the key.
* Reading: a team gets only its team blob (above); `?company=` other than its own is 403. Status responses
  to teams contain no keys, no other team's save state and no log.
* Writing: a team can only submit; the server accepts only the writable paths of that company in the
  current period (matched case-insensitively against `paths.ts`, so path tricks cannot reach other files)
  and validates before writing anything:
  * period number must equal the game's period (409), revision must match (409), submissions open (423);
  * `u_<u>_temp.dat`: exactly 5 records of 3,263 bytes; record 5 unchanged; in records 1..4 every changed byte
    must belong to a field with role `decision` in `engine/data/fields.ts` (or `staffMinutes`, which the
    staff actions write); each changed value must lie in `decisionRange` of the rule set (data dictionary
    ranges, with the 2026 ranges of `game.ts`); fields without a range get sanity limits (non-negative);
    `productionPreference` must be A, B or C; the market research cost must be 0 or the current price;
  * personnel, request and applicant files: whole 95-byte records, at most 3,000; `ABF` 8 bytes; `KU` 6-byte records of the current period; transfer
    counters 2 bytes;
  * `chosen` and `live` 1..4; company names up to 20 characters representable in code page 437.
* All changes of a game run under a per-game lock (`Store.withLock`), so submissions and the period
  computation never interleave; a submission that waited for a computation is then stale (409).
* Every submission and action is logged (`log.jsonl`) with the changed files and fields.

What the validation does **not** catch: the personnel files are checked for structure only. A team that
writes its own staff file by hand (bypassing the client) could, for example, raise performance levels or
invent people. A full defence would be to send the actions instead of the files and replay them on the
server with the engine (the actions are deterministic except the autopilot, which takes a random source).

## Storage

`store.ts` defines the interface the game logic uses:

```ts
interface Store {
  list(): Promise<string[]>;
  readMeta(id): Promise<GameMeta | null>;
  readBlob(id, meta): Promise<Uint8Array>;                 // current game blob
  readSnapshot(id, period): Promise<Uint8Array | null>;    // start state of a period
  create(id, meta, blob, snapshot): Promise<void>;
  commit(id, meta, { blob?, snapshot? }): Promise<void>;   // meta is the commit point
  appendLog(id, entry): Promise<void>;
  readLog(id, limit?): Promise<LogEntry[]>;
  appendMail(id, msg): Promise<void>;                      // messages (SPIELER.md 3.8)
  readMail(id): Promise<MailMsg[]>;
  withLock<T>(id, fn): Promise<T>;                         // exclusive per game
}
```

`FileStore` keeps one directory per game:

```
data/<ID>/meta.json             GameMeta: settings, key hash, join keys, period, version, lock, schedule, deadline, team states
data/<ID>/state-<version>.blob  current game (Game.serialize(), about 1 MB, plus 20 to 40 KB per period)
data/<ID>/periods/p<NNN>.blob   game at the start of period NNN
data/<ID>/log.jsonl             append-only log
data/<ID>/mail.jsonl            messages between teams and the game master (append-only)
```

Every write goes to a temporary file, is fsynced and renamed. A change writes the new blob under a new name,
then replaces `meta.json` (the commit point), then deletes the old blob; a crash leaves at worst an orphan
blob. The lock is a promise chain inside the process: **run one server process per data directory**.

### Moving to a hosted database

The game logic only needs the nine methods above. A port needs:

* **Supabase**: a `games` table (id, meta as JSONB, version), a `game_log` table, the blobs in Supabase
  Storage (or a `bytea` column; blobs are 1 to 2 MB). `commit` = upload the blob under a new name, then
  `update games set meta = ..., version = version + 1 where id = $1 and version = $old` (optimistic
  concurrency replaces the in-process lock, or use `pg_advisory_xact_lock(hashtext(id))` in an RPC).
  `withLock` across several server instances needs one of those two.
* **Cloudflare**: D1 for meta and log, R2 for blobs (R2 objects up to 5 GB, D1 rows up to 1 MB, so blobs
  belong in R2). The period computation takes 0.3 to 3 s of CPU and needs the engine image (about 1 MB) in
  memory: on Workers this needs the paid plan's CPU limits, or run the computation in a Durable Object per
  game, which also gives the per-game lock for free (one object = one game, requests serialised). The
  scheduler becomes a Cron Trigger or a Durable Object alarm at the deadline.
* In both cases the HTTP layer (`http.ts`) uses `node:http` and `node:zlib`; on Workers it is a `fetch`
  handler instead (Request/Response, `CompressionStream`). `games.ts` and `ownership.ts` use `Buffer` only
  for base64 and `node:crypto` for keys (Workers have `crypto.subtle` and `nodejs_compat`).

## Deployment on a plain Node host or VPS

* Node 22.6 or newer (type stripping; 22.18+ runs `.ts` without a flag). Copy `engine/` (with `image/` and
  `template/`), `server/`, `web/plusp_full.html`.
* Run as a service, e.g. systemd: `ExecStart=/usr/bin/node /srv/plusp/server/main.ts`,
  `Environment=PLUSP_DATA=/var/lib/plusp PLUSP_CREATE_KEY=...`, `Restart=always`.
* Put a TLS reverse proxy in front (Caddy or nginx), e.g. `plusp.example.org { reverse_proxy 127.0.0.1:8080 }`.
  Keys travel in headers, so HTTPS is required outside a lab network.
* Back up `PLUSP_DATA` (the game master can also download the game blob). Memory: about 100 MB plus a few
  MB per active game.
* Shared PHP webspace without Node: see `php/PHP.md` (PHP only stores, the game master's browser computes).

## Tests

`sh server/test/run.sh` runs all; each prints `ok` / `FAIL` lines.

| Test | What |
|---|---|
| `e2e.ts` | moderated game with 3 teams: each fetches, changes decisions and personnel through the engine on its team blob, submits; two periods computed by the game master; the server's game is byte-identical (every file and the whole blob) to the same actions applied locally to the full game |
| `security.ts` | reading other companies (403, no leaks in the blob), writing others' or shared files, history, path traversal, out-of-range values, result fields, record 5, sizes, stale revision and period, locks, wrong and missing keys, team keys on master endpoints, special payment booked, brake (429) |
| `automatic.ts` | deadlines 5 and 11 s ahead: computation by the scheduler, a submission after the deadline refused and entered in the next period, next deadline, weekly schedule |
| `restart.ts` | hard kill and restart: game, submission state and keys survive; a deadline that passed while down is caught up; storage layout |
| `ui_smoke.ts` | Playwright: create a game in the dashboard, join as a team, edit, see 'gespeichert', submit, preview, compute, team picks up the new period, master views a company, deadline, session restore after reload, English, solo still works, phone width; screenshots in `test/shots/` |

## Open questions

1. **Engine: stale live alternative after a period.** After `advancePeriod`, `_hiring.json` still names the
   alternative chosen in the previous period while all personnel copies are equal and the front end starts
   on alternative 1. If a team then edits personnel without switching and keeps alternative 1, the 2026
   commit before the next computation switches the edited live files away and the edits are lost
   (reproduced: 10 dismissals lost). Solo avoids it in its close handler; the team client calls
   `normaliseLive` (in `web/net.ts`) when it loads a period. A fix in the engine (reset the live entries at
   the end of the period computation) would be cleaner.
2. Competitors' data in the team blob: last period's company records of all companies (`u_<v>.udt`, which
   include their last prices and budgets, the content of the paid market research report) and their staff
   files at the start of the period are needed for the local preview. Acceptable, or should the preview run
   on the server (no competitor data on the client, about 0.3 s of server CPU per preview)?
3. Personnel files are validated structurally only (see Security model). Replay of actions on the server?
4. Missed deadlines after a long outage: one catch-up computation and skip the rest (now), or one computation
   per missed deadline?
5. Mail between teams and to the game master (original 3.8) and the game master's environment editors
   (original 4.2) are not part of this server yet.
6. Team unsent changes when a period closes are dropped; carrying decision values over into the new period
   would be possible (decision fields only).
7. Join keys are stored in plain text (the dashboard shows them); one key per company, no individual
   accounts, as the concept proposes.
8. Restore of a downloaded backup into a new game (upload endpoint) is not implemented.
