"""New game (all size/labour-market/cycle combinations, varying company counts) in the Python port and in
the TypeScript engine, compared; then a few fuzzed periods from each new game.
usage: python3 -I newfuzz.py PERIODS"""
import sys, os, shutil, tempfile, subprocess, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
PORT = os.path.join(HERE, '..', '..', 'port'); sys.path.insert(0, PORT); sys.path.insert(0, HERE)
from chain import cmpdirs
import pynew, tsfuzz
from sp2ref.test_neuesspiel import make_fresh
per = int(sys.argv[1]) if len(sys.argv) > 1 else 3
tmp = tempfile.mkdtemp(prefix='nf_')
fresh = os.path.join(tmp, 'fresh'); make_fresh(fresh)
bad = 0
for i, (size, am, konj) in enumerate(itertools.product((0, 1, 2), repeat=3)):
    n = (1, 2, 4, 7, 12, 20)[i % 6]
    A = os.path.join(tmp, f'A{i}'); B = os.path.join(tmp, f'B{i}')
    pynew.new_game(A, n, size, am, konj)
    r = subprocess.run(['node', os.path.join(HERE, '..', 'node', 'newgame.ts'), fresh, B, str(n), str(size), str(am), str(konj)], capture_output=True, text=True)
    d = cmpdirs(A, B) if r.returncode == 0 else ['TS error: ' + r.stderr[-300:]]
    print(f'new game n={n} size={size} am={am} konj={konj}: ' + ('identical' if not d else f'DIFF {d[:5]}'), flush=True)
    bad += bool(d)
    if not d and per:
        bad += not tsfuzz.run_game(1000 + i, per, A)
print('problems:', bad)
