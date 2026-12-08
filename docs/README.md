# PLUS-P documentation

The model documentation and the decisions are in German, the language of the original; the technical documentation is in English.

## Start here

| Document | What it covers | Language |
|---|---|---|
| [MODELL.md](MODELL.md) | What the game computes in one period: personnel, production, sales, finance, closing, and the errors of the original | German |
| [SPIELER.md](SPIELER.md) | The player program and "Neues Spiel": every decision with its range, the tools, 38 findings with a recommendation | German |
| [ENTSCHEIDUNGEN.md](ENTSCHEIDUNGEN.md) | What the new version keeps, corrects or builds anew, and why; rights and licence | German |
| [GLOSSAR.md](GLOSSAR.md) | German and English terms of the interface, checked against the ZBW thesaurus, IFRS and REFA | German, English |

## Technical documentation

| Document | What it covers |
|---|---|
| [../engine/ENGINE.md](../engine/ENGINE.md) | The TypeScript engine: how it is generated, rule sets, player actions, game API, verification |
| [../engine/AI.md](../engine/AI.md) | The computer opponents: five management styles, simulation results |
| [../server/SERVER.md](../server/SERVER.md) | The Node multiplayer server: API, file ownership, security model, storage, tests |
| [../php/PHP.md](../php/PHP.md) and [../php/INSTALL.md](../php/INSTALL.md) | The PHP store for ordinary webspace and how to install it |
| [../port/PORTING.md](../port/PORTING.md) and [../port/SP2_GUIDE.md](../port/SP2_GUIDE.md) | How the original was reverse-engineered and ported to Python |
| [../port/ref/RULES2026.md](../port/ref/RULES2026.md) | Every correction of rule set 2026 in the period computation, with evidence |
| `../port/ref/*_NOTES.md` | Notes per area of the period computation (sales, closing, finance, personnel, production) |
| [spec/](spec/) | Technical specifications per area of the player program, with record offsets and control ids |

## The original

| Folder | Contents |
|---|---|
| [original/screenshots/](original/screenshots/) | All screens of the original player program (32 images) |
| [original/texte/](original/texte/) | The decoded help texts of the original, an example results report and the debug log of the sales model |
| [original/PlusP_Leiter_laeuft.png](original/PlusP_Leiter_laeuft.png) | The original game master program running again |
| [../original/](../original/) | The original program archive |

## History of the project

| Document | What it covers |
|---|---|
| [PROJEKTLOG.md](PROJEKTLOG.md) | The project log of the reconstruction, October 2026 (German; paths refer to the working folder of that time) |
| [KONZEPT_2026-10-13.md](KONZEPT_2026-10-13.md) | The first modernisation concept (German; some points were decided differently later, see ENTSCHEIDUNGEN.md) |
| [img/](img/) | Screenshots of the new version |
