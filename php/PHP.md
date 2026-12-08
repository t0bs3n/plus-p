# PLUS-P on PHP webspace

The modes **Moderiert** and **Automatisch** on shared PHP hosting (all-inkl: PHP 8, no Node, no long-running
processes, cron jobs that call a URL, FTP upload). PHP is only an **authenticated store**. All game logic stays
in TypeScript and runs in the browsers:

* the team's browser works on its team blob as with the Node server (`web/net.ts` `TeamSync`);
* the game master's browser creates the game, validates and merges the submissions with the server's own code
  (`server/ownership.ts` `applySubmission`, imported into the client bundle), computes the period
  (`advancePeriod`), builds every team view (`teamFS`) and uploads the result;
* PHP checks keys, roles, periods, revisions, deadlines, sizes and paths, and stores files atomically.

The Node server (`server/`, `SERVER.md`) is unchanged and stays the option for fully automatic hosting. The
client has one network layer (`web/net.ts` `Api`) with two backends; the UI is the same for both.

| File | Content |
|---|---|
| `api.php` | the HTTP API (routing, auth, store operations) |
| `lib.php` | shared functions: configuration, storage, locks, keys, deadline check, writable paths, mail |
| `config.sample.php` | configuration template (copied to `config.php`) |
| `htaccess.root`, `htaccess.data` | become `.htaccess` in the upload folder and in `data/` |
| `INSTALL.md` | short German installation guide for Tobi (copied into the upload folder) |
| `test/` | tests against `php -S` and Apache (`sh php/test/run.sh`) |

`sh web/build.sh` writes the upload folder `dist/allinkl/`: `index.html` (the full app with all modes, with
`window.PLUSP_BACKEND = "php"`, so it calls `api.php?r=...` next to itself), `api.php`, `lib.php`,
`config.sample.php`, `.htaccess`, `data/.htaccess`, `data/index.html`, `INSTALL.md`.
Installation = upload the folder + create `config.php` with `create_key` (see `INSTALL.md`).

## Storage

```
data/.secret                     random secret (created on first use)
data/_brake/<hash>               wrong-key counters per client address
data/g_<HMAC(secret, id)>/       one directory per game (name not guessable from the id)
  meta.json                      settings, salted key hashes, period, version, lock, schedule, deadline, team states,
                                 company names, special payments, computation token
  full-<v>.blob                  the whole game at the start of the current period (gzip of Game.serialize())
  team-<u>-<v>.blob              the team view of company u (gzip of packFS(teamFS(...)))
  sub_<u>.json                   the pending submission of company u in this period (files as base64, chosen, live)
  periods/p<NNN>.blob            the whole game at the start of period NNN
  log.jsonl                      append-only log
  mail.jsonl                     messages between teams and the game master (append-only, written under the lock)
  stage-<token>/                 uploads of a running computation
  lock                           flock target
```

Every write goes to a temporary file and is renamed. All changes of a game run under `flock` on its `lock`
file. `meta.json` is the commit point: a commit renames the staged blobs to new versioned names first, then
replaces `meta.json`, then deletes blobs older than the previous version and the pending submissions.

## API

Routes: `api.php?r=/games/ID/...` (what the app uses; no rewrite needed) or `/api/games/ID/...` through the
`.htaccess` rewrite. Keys as `X-PlusP-Key: <key>` (the app sends it, because FastCGI often drops
`Authorization`) or `Authorization: Bearer <key>`. Bodies JSON, errors `{ error, message }` as on the Node server.

| Method and path | Who | Body / query | Result | Node server |
|---|---|---|---|---|
| `GET /health` | anyone | | `{ ok, time, backend: 'php', version, configured }` | same (without `backend`) |
| `POST /games` | creation key | as Node | `201 { id, masterKey, joinKeys, period: 0, mode, deadline, version, token }`; the game is "not ready" until the creator's commit | game ready at once |
| `GET /games/:id` | team, master | | status as Node, plus `backend`, `ready`; team: `team.rejected`; master: `teams[].joinKey = null` (the client derives it) | |
| `GET /games/:id/state` | team; master `?company=u` (0 = whole) | | the stored blob (gzip), headers `X-PlusP-Period/-Company/-Rev/-Version` | same headers, uncompressed |
| `GET /games/:id/submission` | team; master `?company=u` | | `{ period, company, rev, state, files, chosen, live, savedAt }` | new |
| `POST /games/:id/submit` | team | `{ period, rev, files, chosen?, live?, final? }` | `{ ok, period, rev, state, savedAt, files }` | same; PHP merges into `sub_<u>.json` instead of applying |
| `POST /games/:id/name` | team (own), master | `{ name, company? }` | `{ ok, name }` (stored in meta, written into the game at the next computation) | same |
| `GET /games/:id/mail` | team, master | | `{ messages }`: a team gets what it sent and what was sent to it, the game master every message (`n`, `t`, `period`, `from`, `to`, `text`; 0 = game master) | same |
| `POST /games/:id/mail` | team, master | `{ to: [0..n], text }` | `{ ok, message }`; own company and duplicates dropped, text 1 to 1,000 characters, 20 messages per sender within 10 minutes (429), at most 3,000 per game | same |
| `POST /games/:id/lock`, `/schedule`, `/payment` | master | as Node | as Node | same |
| `GET /games/:id/backup`, `/log` | master | | blob (gzip), log | same |
| `GET /games/:id/submissions` | master | | `{ period, version, subs: {u: pending}, revs, names, payments }` | new |
| `POST /games/:id/begin` | master | | `{ token, period, version }`; closes submissions (`closed_computing`); 409 `busy` if another computation is running | new |
| `POST /games/:id/upload?token=&slot=full\|team&company=u` | master | raw blob (gzip or `PPG1`) up to 16 MB | `{ ok }`; also keeps the computation alive | new |
| `POST /games/:id/commit` | master | `{ token, expectPeriod, expectVersion, period, deadline, names, rejected, used, ms, by }` | `{ ok, period, version, next }` | new |
| `POST /games/:id/abort` | master | `{ token, reason }` | reopens submissions | new |
| `POST /games/:id/compute` | | | 501 `client_compute` | computes on the server |

`web/net.ts` hides the differences: `Api.create`, `Api.state` (adds the pending submission), `Api.status`
(fills the join keys), `Api.backup` (gunzip) and `Api.compute` (Node: one call; PHP: `computeHere`) have the
same signatures for both backends. The backend is fixed by the build (`window.PLUSP_BACKEND`) or detected
through `/api/health` and `api.php?r=/health`.

### A period computation (game master's browser, `Api.computeHere`)

1. `begin`: PHP stores a computation token; submissions are closed from now on (also for the deadline).
2. Download the whole game (`state?company=0`) and `submissions`; refuse if the version moved.
3. `mergeSubmissions`: company names and special payments from meta, then per team `applySubmission` of
   `server/ownership.ts` on the whole game. A submission that fails validation is rejected as a whole, its
   reason goes to the commit (`rejected`), the team sees it in its status (`team.rejected`) and in the UI.
4. `advancePeriod`; build the team blobs with `teamFS(g, g, u)` (the start of the new period).
5. Upload the whole game and one blob per team (gzip, one request each, progress shown).
6. Next deadline from the schedule as the Node server computes it (`server/schedule.ts`, server time).
7. `commit` with optimistic locking: PHP accepts only if the token is still the current one, the period and the
   version are those of step 1 and no team revision changed. Teams are reset, payments cleared, pending
   submissions deleted. Any error before: `abort`.

Two game masters computing at once: the second `begin` gets 409 `busy`; if a browser dies, its token runs
out after 120 s without uploads. Racing commits are decided by the token and version check (tested).

### Mode Automatisch

PHP compares the server time with the deadline on every request, so submissions close exactly at the deadline
without any process (423 `closed_deadline`). The period is computed by the game master's dashboard: when it is
open and its status shows a passed deadline (`net.computeDue`), it computes by itself (`by: 'auto'` in the log).
If no dashboard is open, the period is computed as soon as the game master opens it again. A link
`.../#game=ID` opens the dashboard of that game (the browser's session, or the join form with the id).

## Security model

* **Keys:** game master key (3 groups of 4) and per-company join keys (2 groups), alphabet without 0/O and
  1/I/L, created by PHP with `random_int`. Stored only as salted SHA-256 hashes (per-game salt). The join keys
  are an HMAC of the game master key (`join:<id>:<u>`), so the dashboard shows them by deriving them in the
  browser (`web/codec.ts`), and PHP never stores them. SHA-256 rather than `password_hash`, because every
  request checks up to 21 hashes; brute force is limited by the brake (30 wrong keys or unknown ids per address
  in 10 minutes give 429) and by the key length (join keys about 40 bits).
* **Creating games** needs `create_key` from `config.php` (none set: creating is off).
* **Teams** read only their own team blob and their own pending submission (`?company=` of another company:
  403; `submissions`, `backup`, `state?company=0`: 403). The team blob is built by `teamFS`, so it contains
  exactly what the Node server gives a team. Status responses to teams contain no keys, hashes, other teams'
  states or the log.
* **Writing:** a team can only submit. PHP accepts only the writable paths of that company and period (the
  list of `server/paths.ts`, compared case-insensitively against a fixed table, so `../` and other path tricks
  never reach the file system; files are stored inside the JSON of the submission, never under team-chosen
  names), checks base64 and the record structure (sizes as `applySubmission`), the period (409), the revision
  (409), lock, deadline and running computation (423) and the body size (413, 8 MB). The **content** (which
  bytes of a decision record may change, value ranges) is validated by the game master's browser with
  `applySubmission`, before anything of that submission enters the game.
* **Game ids** in routes must be 4..16 letters/digits; the directory name is an HMAC of the id with a random
  secret, so data files cannot be guessed even if the web server ignored `.htaccess`.
* **Files:** `data/.htaccess` denies everything (Apache 2.4 and 2.2 syntax); the root `.htaccess` denies
  `config.php`, `lib.php`, `*.md`, `.ht*` and directory listings. `api.php` creates `data/.htaccess` itself if
  it is missing.
* **Trust:** the game master's browser is trusted (it holds the master key and computes). A team that bypasses
  the client can at worst get its own submission rejected. As on the Node server, personnel files are checked
  for structure only.

## What differs from the Node server

| | Node server | PHP store |
|---|---|---|
| period computation | on the server | in the game master's browser; the page must stay open for a few seconds |
| mode Automatisch | scheduler computes at the deadline | PHP closes submissions at the deadline; computed when the dashboard is open (at once if open) |
| submissions | applied to the game at once | stored as the team's pending submission, merged at the computation |
| invalid submission | refused at once (400/403) | structure refused at once; content rejected at the computation, reason shown to the team |
| company names, special payments | written into the game at once | kept in meta, written into the game at the computation (same bytes) |
| backup | current game including saved team changes | the game at the start of the period (pending submissions are separate) |
| join keys | stored in plain text | only hashes; derived from the master key in the browser |
| creation | game ready at once | made in the creator's browser and uploaded |
| blobs on the wire | uncompressed (gzip transfer encoding) | stored and sent as gzip, unpacked by the client |
| storage | one process per data directory, in-process lock | `flock` per game, any number of PHP processes |

## Tests

`sh php/test/run.sh` builds the upload folder and runs (each prints `ok` / `FAIL` lines):

| Test | What | Result |
|---|---|---|
| `e2e.ts` | moderated game, 3 teams through `TeamSync` (fetch team blob + pending, change decisions and personnel, draft save, reload, submit), two periods computed by the game master code under Node; compared with the same actions on the engine locally | 33 checks; every file and the whole blob byte-identical after both periods |
| `security.ts` | reading other teams' blobs and submissions, full blob, backup, writing others' and shared files, history, path traversal (file names, game id, company), sizes (413), base64, record sizes, stale period and revision, lock, deadline, wrong and missing keys, team keys on master endpoints, hashes only in `meta.json`, data files not served, forged values rejected by the game master with the reason shown to the team, brake | 71 checks |
| `concurrency.ts` | two and three game masters computing at once (one wins, 409 for the others, never two periods), submissions during a computation (423), foreign token, stale version, missing uploads, abort, two devices of one team (one 409 `conflict`) | 19 checks |
| `automatic.ts` | deadline passes: PHP refuses the late submission, the dashboard logic computes, next deadline from the schedule, late team enters it in the next period; weekly deadlines of PHP = `server/schedule.ts` in four time zones | 21 checks |
| `flows.ts` | the same client flow (create, join, rename, draft, submit, payment, lock, deadline, master view, compute, stale, poll, backup, wrong key) against the Node server and the PHP store; the two computed games are byte-identical | 37 checks |
| `mail.ts` | mail on both backends: who reads what (team, other team, game master copy), status counters, recipients and text checked, wrong key, rate limit, numbering | 38 checks |
| `apache.ts` | the upload folder in a subfolder under Apache 2.4 with `.htaccess` and mod_php: app, API (query and rewrite), a period, `Authorization` header, 403 for `data/`, blobs, `.secret`, `config.php`, `lib.php`, `INSTALL.md`, `.htaccess` | 19 checks (skipped without apache2) |
| `ui_smoke.ts` | Playwright against php -S: create (error without the creation key, then with it), join, save, reload (pending shown), submit, compute with progress, forged submission rejected and shown to dashboard and team, master view, deadline, backup download, session restore, mail (team to game master and team, answer, new-mail dot, text shown as text), Automatisch with the open dashboard computing at the deadline, `#game=ID` link, English, solo, phone width; screenshots in `test/shots/` | 30 checks |

The Node server tests (`sh server/test/run.sh`) still pass with the extended client.

## Open points

1. Automatisch without an open dashboard computes only when the game master opens it.
   Fully automatic computation needs the Node server (or a PHP port of the engine, which is not planned).
2. Hosting limits not testable here: all-inkl's `post_max_size` (uploads are one blob per request, at most
   about 0.4 MB gzip for 20 companies) and `mail()` delivery (set `mail_from` to an address of the domain).
3. A dead game master browser keeps submissions closed for at most 120 s.
4. Backup restore into a new game is not implemented (as on the Node server).
