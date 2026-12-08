# PLUS-P engine (TypeScript)

The game model of the 1997 original, running in TypeScript (Node and browser), byte-identical to the original.

## How it is built

```
original LE1.EXE ──(reverse engineering, emulator tests)──> port/ref/*.py, port/sp2ref/neuesspiel.py   (Python reference port)
Python reference port ──(engine/py2ts.py, mechanical)──> engine/gen/*.ts                               (generated, do not edit)
engine/gen + engine/rt ──> engine/src/game.ts                                                          (game API)
```

- The **Python reference port stays the single source of truth** for the model. Every change to the model (including the
  corrections of the 2026 rule set) is made there, tested there against the original where applicable, and then the
  TypeScript is regenerated.
- `py2ts.py` translates the Python subset the port uses. Every Python operator becomes a runtime helper (`rt.add`,
  `rt.mul`, `rt.ga` for typed memory access, ...), so the semantics the port relies on are kept exactly: Real48
  arithmetic, Python integers and floor division, bytes, lists, dicts, truthiness, slicing.
- `rt/` is the hand-written runtime: `r48.ts` (exact Real48 arithmetic with BigInt), `bpstr.ts` (Turbo Pascal
  real-to-text), `bprt.ts` (the Pascal machine: data segment, heap, frames, virtual DOS file system), `py.ts` (Python
  builtins), `rt.ts` (namespace for the generated code).
- `image/` is the initial memory image of LE1.EXE (data segment and code segments, made by `port/mkimage.py`);
  `template/` is the installation template a new game is created from (directory tree, `CONFIG.PP`,
  `persdat/mustdat`).
- `data/fields.ts` is the data dictionary: 421 named fields of 17 record types (offset, type, dimensions, unit, role,
  German and English label, valid range, source). `data/validate_fields.ts` checks it.

## Rule sets

`Machine.rules` selects the rule set: **1997** reproduces the original exactly, **2026** applies the corrections
decided in `ENTSCHEIDUNGEN.md`. The setting is stored in the game as `_plusp.json` (a file the original never
reads); `Game.create` defaults to 2026. The corrections of the period computation live in the Python reference
(`port/ref/RULES2026.md` documents each one, marked `RULES2026 #n` in the code) and reach TypeScript through
the generator; the corrections of the player program are in the hand-written actions (below).

## Player actions (`src/actions/`)

The player program (SP2.EXE) is rebuilt as hand-written TypeScript on the same game state:
- `hiring.ts`: recruitment requests (add, edit, delete, autopilot, costs), applicant selection and hiring,
  and the personnel files per decision alternative (`switchAlternative`, `commitChosenAlternative`).
- `staff.ts`: the staff list and statistics, deployment and requirements, and the measures on persons
  (qualify, training, dismissal with severance, early retirement, lower deployment, wages, short-time work,
  transfers, undo).
Every action reproduces the original's effect on the files under rule set 1997 (tested against the original
program in the emulator) and applies the decided corrections under 2026.

## Entry point (`src/index.ts`)

`advancePeriod(game)` (2026: puts each company's chosen alternative in place, then computes the period),
`buyMarketResearch(game, u)`, `preview(game, image, u, alt)` (the coming period computed by the real engine on
a copy of the game; replaces the original's Modellrechnung), plus `Game`, `hiring`, `staff`, `FIELDS`.

## Game API (`src/game.ts`)

```ts
const g = Game.create(template, image, { companies: 4, size: SIZE.mittel, labourMarket: 0, cycle: 1 });
g.period;                                   // 1 (the opening period is computed like the leader does in the original)
g.company(1).get('price', 2);              // field by name and index, from the data dictionary
g.setDecision(1, 3, 'price', 89.5, 2);      // company 1, alternative 3, product B; range-checked
g.chooseAlternative(1, 3);
g.computePeriod();                          // 'Neue Periode'
const blob = g.serialize();                 // whole game state as one binary blob (store it anywhere)
const g2 = Game.load(blob, image);
```

The game state is the set of data files of the original in a virtual file system, so everything the original
writes (reports `ber_N.txt`, statistics, personnel files, control files) is available unchanged.

## Verification

| Test | Result |
|---|---|
| Real48 arithmetic and text conversion, 30,000 random operations (`test/test_r48.ts`) | identical to the Python reference |
| One period on the archived test game, trace of all 1,128 procedure exits (state hash) and all 124 files | identical |
| 30 random games × 6 periods on the archived game (`test/tsfuzz.py`) | identical |
| 20 random games × 8 periods on a fresh four-company game | identical |
| New game, all 27 combinations of size, labour market and cycle, 1 to 20 companies, each followed by 3 random periods (`test/newfuzz.py`) | identical |
| Game API: decisions, chosen alternative, two periods, against the Python reference doing the same edits | identical |
| Rule set 2026 in TypeScript vs Python: 10 games × 5 periods (2 companies), 8 games × 6 periods (4 companies); rule set 1997 rechecked: 10 games × 5 periods | identical |
| Hiring actions vs the original SP2.EXE in the emulator (`test/test_hiring.py`): 102 cases; 2026: 16 checks | identical; 16 of 16 |
| Staff actions vs the original (`test/test_staff.py`): 66 scenarios, 17 followed by a period; 2026: 16 checks | identical; 16 of 16 |
| Withdrawing a dismissal (`test/test_dismiss_undo.ts`): 2026 restores the staff file exactly, resignations and earlier dismissals stay final; 1997 blocked as in the original | 9 of 9 |

The Python reference itself is byte-identical to the original program (see `engine-reference/PORTING.md` and
`MODELL.md`). Not covered yet: a bankruptcy inside the TypeScript runs (the Python reference has been tested on one).

A period takes about 0.5 s in Node.

## Commands

```
node test/test_r48.ts                                   # Real48 vectors (regenerate: cd port && python3 -I ../engine/test/gen_r48_vectors.py)
node node/period.ts GAMEDIR OUTDIR [--trace FILE]       # one period on a game directory
node node/newgame.ts template OUTDIR N SIZE AM KONJ     # new game
python3 -I test/tsfuzz.py SEED0 NGAMES PERIODS [STATE]  # differential fuzzing Python <-> TypeScript
python3 -I test/newfuzz.py PERIODS
python3 -I py2ts.py gen $(ls ../port/ref/*.py | grep -v __init__) ../port/steps.py      # regenerate
python3 -I py2ts.py gen ../port/sp2ref/neuesspiel.py --noreg=neuesspiel.py
```

## Computer opponents (`src/ai.ts`, `AI.md`)

`decide(game, u, { personality, seed })` makes all decisions of a company for the coming period from the
information a team has. Five management styles (balanced, price fighter, quality, cautious, expansive).
In 104 simulated 12-period games: no crash, no bankruptcy, every AI company ahead of companies that only repeat
their decisions; an expert stand-in beats the AI average by about 18 %. Details and benchmarks in `AI.md`.

## Robustness

`Game.computePeriod` works on a copy of the state and only replaces it when the period finished. Under rule set
1997 the original's own staff-file bug (a person deleted twice, which the original turns into a crash) makes
the engine compute that period again with a guard for exactly that bug (`Machine.guard`, `game.lastGuarded`).

## Multiplayer server (`../server`, `SERVER.md`)

Node 22 server without dependencies for the modes Moderiert and Automatisch: games, join keys, team views that
contain only public files and the team's own files, validated submissions, game-master dashboard, scheduler
for deadlines, file storage behind an interface. Tests: end-to-end (byte-identical to a local run), security
(52 checks), automatic mode, restart, browser UI.

## Web front end (`web/`)

`web/ui.ts` is the front end for all three modes (Solo in the browser; Moderiert and Automatisch with the Node
server or the PHP store). A period is played as six guided steps (what happened, sales, production, personnel,
finance, submit), at three levels of detail, with helpers, an introduction and the page on the history of
PLUS-P. The illustrations are WebP files in `web/img/`, embedded by `web/mkassets.py`. `web/build.sh` bundles
engine, image, template and illustrations into one HTML file (about 3 MB): `plusp.html` (artifact, solo only),
`plusp_full.html`, and the all-inkl upload folder `../dist/allinkl/`. Live at https://plusp.esportslab.org.

Further screens: the machine park with scrapping (production step), the statistics (`web/stats.ts`: own company,
soft facts, comparison of all companies) and mail between the teams and the game master (`web/mail.ts`, stored by
the Node server and the PHP store in `mail.jsonl`).

## Next

1. The German/English glossary.
