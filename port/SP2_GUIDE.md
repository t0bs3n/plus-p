# Guide: decoding the PLUS-P player program (SP2.EXE) and the leader's non-period functions

Context: PLUS-P is a 1990s business/HR management simulation (Prof. Christian Scholz). The leader program
LE1.EXE computes the periods; that computation is already reverse-engineered and ported (see
`$S/port/PORTING.md`, `$S/port/ref/*_NOTES.md`, and the consolidated German model description
`/mnt/user-data/outputs/plusp/MODELL.md`). Now we decode the **player program SP2.EXE** (what players can
decide, with which limits and side effects, and the player tools), plus the leader's **"Neues Spiel"** and
editors. The goal is a precise specification for a modern re-implementation (a web game), and faithful
Python ports of the computational parts (verified against the original in the emulator where feasible).
`$S` = the repository root.

## Material

| Path | What |
|---|---|
| `$S/re/sp2p/segNN.pas.txt` | lifted pseudocode of SP2.EXE (System unit = segment 22; segments 20/21 are the OWL/BWCC class library) |
| `$S/re/sp2/segNN.asm` | raw disassembly of SP2.EXE |
| `$S/re/sp2_res.json` | **resources of SP2**: all dialog templates (caption, controls with id, class, text, position), menus (command ids: e.g. 501 Kommunikationspolitik, 502 Distribution, 503 Produktpolitik, 504 Preispolitik, 506 Marktforschung, 507 Übersicht, 601..606 Finanzen, 701 Personal, 801..806 Produktion, 902..909 Datei, 906 Ergebnisbericht, 907 Modellrechnung, 915/103/104 Statistik/Softfacts/Vergleich, 950/951 Mail), string table |
| `$S/re/le1p`, `$S/re/le1`, `$S/re/le1_res.json` | the same for LE1.EXE (leader program) |
| `$S/port/ref/*.py`, `*_NOTES.md` | the verified port of the period computation, with record layouts (company record 0xcbf bytes, personnel record 95 bytes, environment 991 bytes, fin.dat 739 bytes) |
| `$S/port/le1emu.py`, `$S/port/sp2emu.py` | emulators. `sp2emu.sp2(gamedir, u)` returns an emulator of SP2 in the state after company u logged in (haupt.dta, alternatives, environment loaded) |
| `$S/port/bprt.py`, `r48.py`, `bpstr.py` | runtime for Python ports (exact Real48 arithmetic, text formatting) |
| `$S/run/base` | the test game (2 companies, period 2). Always work on copies. |
| `$S/plusp/pp3_imspiel/*.STR`, `$S/decoded/*.txt` | decoded help texts (player help, leader help); they state many input ranges |

SP2 specifics found so far: DS globals G_9cb3 = company number, G_9ccf = data path ('arbdat\'),
G_457b + k*3263 (k = 1..4) = the four decision alternatives (company records, same layout as in LE1),
G_8536 = the unchanged fifth record (state after the last period), G_9fa6[u*2] = the alternative currently
being edited, G_93f5 / G_97d4 = environment (current / previous). Personnel files are edited directly
(`persdat\MU<u>_P<n>.DAT`, `BEN_U`, `BES_U`, `TMP\MU<u>.T<alt>` etc.). The emulator's call convention:
`e.call(seg, off, [words in Pascal push order])`, near procedures `e.call_near`. Lifter names:
seg22 System routines are mapped to the same names as in LE1 (RAdd, StrConcat, ...). Note: in the lifted
listings `Ln` / `Exp` were previously mislabelled `Sqrt` / `Ln` (fixed now).

How dialogs work in this code (Borland OWL 1.0): a dialog object's methods read controls with
`USER.93` GetDlgItemText(hDlg, id, buf, max) or via OWL transfer buffers, convert with ValL/ValR, check a
range (look for helpers that show 'Die Zahl soll zwischen ... und ... sein' / 'Die Realzahl ist nicht im
Bereich von ... bis ...') and store into the alternative record (G_457b + k*3263 + field). Control ids are
in `sp2_res.json`. Find a dialog's code via its resource name string (e.g. 'PR_ROHST_DLG' appears as a
Pascal or C string in the code/data segment) or via its command id in the main window's message dispatch.

## Do not

* Do not run Wine / X (the display is shared; the lead does screenshots).
* Do not modify `ref/*.py` of the period port, `le1emu.py`, `bprt.py` (create your own files instead;
  if you need a runtime fix, say so in your report).

## Deliverables (per area, file names given in your task)

1. `$S/spec/<area>.md`: precise specification, in English, structured per dialog / function:
   * purpose and how the player reaches it (menu), what is shown (which data/fields/files),
   * every input: control id + label, target field (record offset / file + record field), type, unit,
     valid range and the exact validation behaviour, default / pre-filled value, rounding,
   * side effects (files written, other fields changed, derived values, costs booked, warnings and
     blocking rules such as 'max. 20 machines per type', 'short-time work not allowed if ...'),
   * cross-references to the period computation (which `ref/` code consumes the field).
2. Python ports of computational procedures (where the task says so) in `$S/port/sp2ref/<area>.py`,
   verified in the emulator (call the original procedure on a bootstrapped state and the port on the
   same state, compare DS/heap/files; you can adapt the approach of `$S/port/proctest.py`).
3. A final report: what is covered, what is verified, open questions, anything surprising.
