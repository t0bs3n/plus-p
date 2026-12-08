# The original program

`PlusP_original.zip` is the surviving archive of PLUS-P for Windows 3.x, unchanged. The folders next to it are the same archive unpacked, so that the tools in `port/` can read the executables:

| Folder | Contents |
|---|---|
| `pp1_vorinstall/` | The installation before a game is set up |
| `pp3_imspiel/` | An installation in the middle of a game, with the game master program `LE1.EXE` and the player program `SP2.EXE` |
| `PP2_New/` | A further installation |

The program was written in Borland Pascal 7 and is © 1993 to 1996 PRISMA Prof. Scholz GmbH ("All Rights Reserved", as its about box says). PRISMA has been dissolved; the rights are with the Scholz family. The program is included here to document and preserve the game and to make the reconstruction verifiable. It is **not** covered by the MIT or CC BY licences of this repository.

Running it today needs Windows 3.x or a compatible environment (for example Wine or an emulator); the reconstruction ran it in a purpose-built emulator (`port/le1emu.py`). To simply play PLUS-P, use the new version at https://plusp.esportslab.org.
