# Porting guide: PLUS-P (LE1.EXE, Borland Pascal 7 / Win16) -> Python reference port

PLUS-P is a business/HR management simulation game from the 1990s (author: Prof. Christian Scholz).
Only the compiled program survives. We are recreating its period computation ("Neue Periode") as a
*faithful* Python port, verified byte-for-byte against the original, which runs in an emulator.
Root: the repository root (below: `$S`).

## What you have

| Path | What |
|---|---|
| `$S/re/le1p/segNN.pas.txt` | **Lifted pseudocode** of every procedure of segment NN (reading aid, see caveats). Procedures are named `P<seg>_<offset>`. |
| `$S/re/le1/segNN.asm` | Raw disassembly with addresses and relocation notes (`;R[1] seg24:1833` = call target). Linear sweep, so data shows up as garbage instructions in places. Use it whenever the pseudocode is unclear. |
| `$S/port/bprt.py` | Runtime for the port: memory views, Real48 type `R`, files, text output, Str/Val, Random, frames. **Read it first.** |
| `$S/port/r48.py`, `bpstr.py` | Exact Real48 arithmetic and real-to-text formatting (verified against the original runtime). |
| `$S/port/ref/` | The port package. `io.py` and `common.py` are finished examples: read them for style. Your module goes here. |
| `$S/port/proctest.py` | **Per-procedure differential test** (see below). |
| `$S/port/difftest.py` | Per-step test of a whole top-level step of the period sequence (`steps.py`). |
| `$S/port/le1emu.py` | The emulator running the original code (you normally do not need to touch it). |

## Testing (the only definition of "done")

```
cd $S/port
python3 -I proctest.py P8_54de            # first call of the procedure in the period run
python3 -I proctest.py P8_54de --hit 2    # second call (e.g. company 2, product 2, ...)
python3 -I difftest.py P8_9c17            # a whole top-level step (see steps.py for step names)
```
`proctest` runs the original until the procedure is entered for the N-th time, snapshots everything (globals, the
stack with the caller's locals, heap records, files incl. open file variables), lets the original finish that call,
runs your port of the same procedure on the identical snapshot with identical arguments, and compares globals,
heap blocks, every file and the return value. Output `OK, identical` is the goal. Otherwise it lists differing DS
ranges (offsets = global addresses, e.g. `a768`), heap blocks (company records: offsets inside the record) and
the first differing bytes of files. `--keep` keeps the temp dirs (A = original, B = port) for inspection.
Test several hits for procedures that are called per company/product/qualification (two companies in the test
game). Callees you call must exist in the port (yours, or `ref.P.<name>` from others); a procedure whose callees
are not ported yet cannot be tested yet, so **port bottom-up** (leaves first).

Debugging tip: you can run the emulator yourself and inspect memory at any instruction, e.g. hook an address
(`e.mu.hook_add(UC_HOOK_CODE, fn, begin=e.segbase[seg]*16+off, end=...)`, then `e.mu.ctl_flush_tb()`), as
proctest.py does. Locals of the original live at `ss:bp-x`.

## Port conventions

* One function per original procedure, same name `P<seg>_<off>` (use the name as listed in the lifted file; for
  far procedures with an `inc bp` prologue the listing shows the address of `push bp`, either name works for tests).
  Signature `def P8_54de(m, *words)` with the 16-bit arguments **in Pascal push order** (first parameter first;
  a far pointer is two words `seg, off`; a byte parameter is a word; a Real value parameter is three words
  pushed as `push dx; push bx; push ax`, so your function receives `w_dx, w_bx, w_ax`; rebuild it with
  `K(w_ax, w_bx, w_dx)`). Nested (local) procedures receive the parent's `bp` as last word (static link) and
  access the parent's locals through `L = m.link(bp)`.
  Return values: return an int for ordinal functions, an `R` for Real functions.
* Call other procedures through the namespace: `from . import P` ... `P.P1_3ed8(m, ...)`.
* Globals: `G = m.G`, then `G.b[a]` byte, `G.w[a]` int16, `G.uw[a]`, `G.l[a]` int32, `G.r[a]` Real48,
  `G.s[a]` string (bytes), `G.setstr(a, maxlen, value)`, `G.p[a]` far pointer `(seg, off)`.
  Keep the original offsets (`G.r[0x3443 + p*6]`). Named constants for offsets are welcome.
* Company records: `U = m.at(G.p[0xa768 + u*4])` (current period), `G.p[0xa7b8 + u*4]` (previous period);
  the record is 0xcbf bytes, `U.r[0xa38]` etc. Environment record: DS 0x9c91 (current), 0xa070 (previous), 991 bytes.
* Locals: plain Python variables are fine **unless** the original takes their address (var parameters, `@loc_x`
  passed to a procedure), a nested procedure accesses them, or they are arrays/records -> then allocate the frame
  like the original: `L = m.frame(size)` ... `finally: m.leave(L)`, and use `L.r[-0x2ea + i*6]`, `L.ptr(-0x2ea)` for
  `@loc_2ea`, `L.bp` as static link. Uninitialised locals in the original contain garbage; if a difference
  traces back to reading an uninitialised local, report it.
* Integer semantics: Pascal `div`/`mod` truncate toward zero -> `idiv`, `imod` (Python `//` floors!). Stores into
  byte/word memory wrap automatically; Python locals do not, so wrap where the original variable is a byte/word
  and can over/underflow. `{$Q+}` overflow checks (calls to seg24:03c5) and `{$R+}` range checks (seg24:039d, 03bf)
  raise runtime errors in the original; you only need `ovf16`/`rng` where they can actually trigger.
* Reals: always `R` values. `R + int`, `int * R` etc. work and follow BP exactly (ints are converted exactly).
  Real constants: the lifted listing prints the exact Real48 value (`repr`), e.g. `3.599999999998049e-05`; use
  `R(3.599999999998049e-05)` or, from the assembly immediates, `K(ax, bx, dx)`. Never retype a "nice" decimal.
  `Trunc`, `Round` (half away from zero), `Int`, `Frac` from bprt. Comparisons: plain `<`, `>` on R values.
* Text output (KONTROLL debug files, reports): file variable = its DS address (e.g. `0x39f8`). The original pushes
  the file variable once and then calls Write* routines: `m.w_str(f, b'text', width)`, `m.w_long(f, n, width)`,
  `m.w_real(f, x, width, dec)` (`WriteReal(x, w, d)`; listing shows the 3 words then width, dec), `m.w_char`,
  `m.w_ln(f)`. Text is cp437 bytes; listing shows it decoded: re-encode with `'...'.encode('cp437')`.
  Typed files: `m.assign/reset/rewrite/seek/filesize/read_rec/write_rec/close/eof`, `m.ioresult()`. A file
  variable that lives in a procedure frame: `f = m.local_file()`.
* Strings: Pascal strings as `bytes`. `StrL(n, width)`, `StrR(x, w, d)`, `ValL`, `ValR`, `Copy`, `Pos`, `Concat`.
* Random: `m.random(n)` (BP LCG on the RandSeed at DS:2be4), `m.randomize()`.
* UI calls (`USER.*`, status/progress helpers like `P1_3ed8`, `P6_3e11`, `P6_3ea5`, message boxes) are no-ops.
  `Halt` -> `raise RunError(0)`.
* Already ported (use, do not redefine): everything in `ref/io.py` and `ref/common.py` (P1_3ed8, P1_3f28, P6_3e11,
  P9_3dca, P2_3a73, P8_01f0, P8_11bc, P2_3abd, P2_3cdf, P1_33a8, P1_3427, P1_34c9, P5_3840, P2_11f4, P1_374e,
  P6_3ea5, P9_3ec0 (+ `P.file_exists(m, name, warn, hwnd)`), P18_28c9, P18_3ece, P18_2164, P18_20b5, P18_1f27,
  P20_0002/002c/0056, P20_0a31, P20_093f, P20_1357, P20_008b, P20_0259, P20_04dc, P2_048c).

## Lifted pseudocode: how to read it, and its traps

* `wG_399f` word global at DS:399f; `bloc_ba9` byte local at bp-0xba9; `Rarg_6` Real parameter at bp+6;
  `RG_a768[bG_39a1*4]^[0xa38]` = Real at offset 0xa38 of the record pointed to by the far pointer G_a768[u]
  (i.e. company u). `wloc_2ea[u*18 + p*6]` = word at bp-0x2ea + u*18 + p*6 (array element).
  A Real is three words: `wloc_2ea, wloc_2e8, wloc_2e6` written in sequence = one Real store at loc_2ea.
* Pascal for-loops appear as `x := start; goto test; ... x := x+1; ... if x <> end goto ...`. **Global** loop
  counters (e.g. `G_39a1`, `G_399f`) are real globals: keep writing them, they are compared.
* Register values after labels may show as `ax?` (unknown merge) or stale; 32-bit compares appear as a hi-word
  compare plus `flags(jl)`/`flags(jg)` plus an unsigned lo-word compare. When in doubt, read the asm.
* String temporaries: `StrLoad(@a); StrConcat(@b); StrStore(@dst, @tmp, max)` builds `a+b` into dst;
  the destination of a concatenation is often the next consumer (e.g. `Assign(@f, @tmp)`).
* `lodsb/stosb/rep movsb` at a procedure start = copying a value string parameter into a local (with max length).
* Integer arithmetic with `{$Q+}` shows `(x + 1)`; overflow checks themselves are hidden.
* Calls with stack arguments are reconstructed heuristically; check the asm for argument order when a call looks odd.
* `WriteStr(@'..', 0)` etc. omit the file variable that was pushed before (shown as `; stack: ds, G_39f8` at the
  end of a block sometimes). The file is the text variable last used in that procedure (`G_39f8` ABSKONTR.PAS,
  `G_3af8` PRO_n.SIM, ...).
* Real48 helpers: `Int(x)` (seg24:18a7), `Frac`, `Trunc`, `Round`; `RFloat` conversions are implicit.

## Deliverables
1. `ref/<your_module>.py`: all assigned procedures, each with a short docstring saying in plain words what it does.
2. `ref/<your_module>_NOTES.md`: the model knowledge you gained, for the later design document: what is computed
   (formulas in readable form with variable meanings), names for globals / record fields you identified
   (offset -> meaning, type), anything odd (apparent bugs in the original, dead code, debug files).
3. Final report: per procedure the proctest result (hits tested), the difftest result for your step(s), open issues.

Do not edit other areas' modules. Extend `bprt.py` only for genuine runtime gaps (small, additive, verified) and
say so in your report.
