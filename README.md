# PLUS-P

**A business and HR management simulation from the 1990s, reconstructed and playable again.**

Play it in the browser: **https://plusp.esportslab.org**

PLUS-P was developed by **Prof. Dr. Christian Scholz** and **Maria Scholz** at Saarland University (Universität des Saarlandes) in Saarbrücken. Teams run a manufacturing company with three products, period by period: prices and marketing, production and machines, raw materials, loans and investments, and above all personnel, from recruitment and training to dismissals, short-time work and corporate culture. At a time when most business games treated personnel as a cost line, PLUS-P made it a full part of the model.

The game was presented at the conference of the German Operations Research society in 1991 and used in university teaching. The Windows 3.x version was published by PRISMA Prof. Scholz GmbH between 1993 and 1997. Its source code was lost. In 2026 Tobias M. Scholz reconstructed the game together with Claude, an AI by Anthropic, from the surviving compiled program. The rights are with the Scholz family, and the game is free for everyone, in memory of Christian Scholz.

![PLUS-P in 1996 and in 2026](docs/img/PLUS-P_1996_2026.png)

## What is in this repository

| Folder | Contents |
|---|---|
| `engine/` | The game engine in TypeScript (runs in the browser and in Node): the period computation, new game, player actions, preview, computer opponents and the data dictionary of 421 named fields. See [`engine/ENGINE.md`](engine/ENGINE.md) and [`engine/AI.md`](engine/AI.md) |
| `web/` | The web front end (one HTML file with everything embedded) and its build script |
| `php/` | The multiplayer back end for ordinary PHP webspace: stores games, checks keys, carries mail; the period is computed in the game master's browser. See [`php/PHP.md`](php/PHP.md) and [`php/INSTALL.md`](php/INSTALL.md) |
| `server/` | An alternative multiplayer server for Node 22, which computes on the server and runs the deadlines itself. See [`server/SERVER.md`](server/SERVER.md) |
| `port/` | The Python reference port: the period computation and the player program rebuilt from the machine code, the emulator of the original and the tools of the reconstruction. See [`port/PORTING.md`](port/PORTING.md) |
| `run/base/` | The archived game state used by the tests |
| `docs/` | Documentation: the model, the player program, the decisions taken for the new version, the glossary, specifications, the original's screens and help texts. Start at [`docs/README.md`](docs/README.md) |
| `original/` | The original program archive, unchanged. See [`original/README.md`](original/README.md) for the rights |

## How the reconstruction works

```
original LE1.EXE and SP2.EXE (Borland Pascal 7, Windows 3.x)
   │  disassembly, lifting to pseudocode (port/re), emulator of the original (port/le1emu.py)
   ▼
Python reference port (port/ref, port/sp2ref)       verified byte for byte against the original
   │  mechanical translation (engine/py2ts.py)
   ▼
TypeScript engine (engine/gen + engine/rt + engine/src)   verified byte for byte against the Python port
   │
   ▼
web front end, PHP store, Node server
```

The Python port is the single source of truth for the model. Every procedure of the period computation was checked against the original program running in an emulator, with exact Turbo Pascal Real48 arithmetic. The TypeScript engine is generated from it, so both compute the same bytes.

### Two rule sets

* **1997** computes exactly like the original, bugs included. It can be played as a historical mode and is the yardstick of the tests.
* **2026** is the default. It corrects errors that came to light during the reconstruction, for example an image bonus that once earned never expired, an advertising carry-over that copied the newest outlay over all older ones, or the personnel of the wrong alternative being computed. The yardstick for every correction was the help of the original: where program and help disagree, the help counts. Each correction is documented in [`port/ref/RULES2026.md`](port/ref/RULES2026.md) and [`docs/ENTSCHEIDUNGEN.md`](docs/ENTSCHEIDUNGEN.md).

## Playing

* **Solo:** in the browser, against computer opponents with five management styles. Nothing is installed, the game is saved in the browser.
* **Moderated:** a game master creates a game, teams join with their keys, the game master computes each period.
* **Automatic:** like moderated, with deadlines; the period is computed when the deadline has passed.

The interface is German and English. Amounts are in DM, as in the original.

## Building

Requirements: Node 22.6 or newer, Python 3 with Pillow (`pip install pillow`), PHP 8.1 or newer for the PHP back end and its tests.

```
npm install                 # esbuild and Playwright (Playwright only for the UI tests)
npm run build               # web/plusp_full.html, web/plusp.html (solo only) and dist/allinkl/
```

`dist/allinkl/` is the complete upload folder for PHP webspace (`index.html`, `api.php`, `lib.php`, `config.sample.php`, `.htaccess` files, `data/`). Copy `config.sample.php` to `config.php` and set `create_key`. The steps are in [`php/INSTALL.md`](php/INSTALL.md). The Node server starts with `npm run server` (see [`server/SERVER.md`](server/SERVER.md) for the environment variables).

## Tests

```
npm run test:engine         # game API, entry point, withdrawing a dismissal, data dictionary
npm run test:server         # Node server: end to end, security, automatic mode, restart, browser UI
npm run test:php            # PHP store: end to end, security, concurrency, automatic mode, flows, mail, Apache, browser UI
python3 -I engine/test/tsfuzz.py 1 3 3          # Python port and TypeScript engine on random games, rule set 1997
sh engine/test/tsfuzz26.sh run/base 1 3 3       # the same under rule set 2026
python3 -I port/test_r48.py                     # Real48 arithmetic against the original runtime
```

The browser tests use Playwright with Chromium (`npx playwright install chromium`). The Apache test is skipped when `apache2` is not installed. The emulator tests in `port/` that compare against the original program step by step (`difftest.py`, `proctest.py`, the `sp2ref/test_*.py` files) expect deterministic test builds of the original executables under `run/LE1_test.EXE` and `run/SP2_test.EXE`; those builds are not part of this repository.

## Licence

* The code of the new version (engine, web front end, servers, tools) is under the [MIT licence](LICENSE).
* Texts and graphics of the new version are under [CC BY 4.0](LICENSE-CC-BY-4.0.txt). The illustrations were created with ChatGPT.
* The original program in `original/` and `run/base/` (LE1.EXE, SP2.EXE, help files and data, © 1993 to 1996 PRISMA Prof. Scholz GmbH) is not covered by these licences. The rights are with the Scholz family; it is included to document the reconstruction. See [`original/README.md`](original/README.md).

## Credits

PLUS-P was created by Prof. Dr. Christian Scholz (1952 to 2019) and Maria Scholz at the Chair of Organisation, Personnel and Information Management, Saarland University, and published by PRISMA Prof. Scholz GmbH. Reconstruction and new version 2026: Tobias M. Scholz with Claude (Anthropic). The history of the game, with sources, is on the history page of the game itself.

---

**Kurz auf Deutsch:** PLUS-P ist das Unternehmens- und Personalplanspiel von Prof. Dr. Christian Scholz und Maria Scholz (Universität des Saarlandes, 1990er Jahre). Der Quellcode war verloren; 2026 wurde das Spiel aus dem erhaltenen Programm rekonstruiert und ist unter https://plusp.esportslab.org wieder spielbar, frei für alle, in Erinnerung an Christian Scholz. Die ausführliche Dokumentation des Modells und der Entscheidungen ist auf Deutsch, siehe [`docs/`](docs/README.md).
