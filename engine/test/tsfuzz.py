"""Differential fuzzing: Python reference port vs translated TypeScript engine, several periods per game.
usage: python3 -I tsfuzz.py SEED0 NGAMES PERIODS [STATE]"""
import sys, os, random, shutil, tempfile, subprocess, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
PORT = os.path.join(HERE, '..', '..', 'port'); sys.path.insert(0, PORT)
from fuzz import mutate_all
from chain import cmpdirs
import pyrun
NODE_DRIVER = os.path.join(HERE, '..', 'node', 'period.ts')
BASE = os.path.join(PORT, '..', 'run', 'base')

def run_game(seed, periods, state):
    rnd = random.Random(seed)
    tmp = tempfile.mkdtemp(prefix=f'tf{seed}_')
    A = os.path.join(tmp, 'A'); B = os.path.join(tmp, 'B')
    shutil.copytree(state, A)
    for k in range(periods):
        mutate_all(A, rnd, 1.0)
        shutil.rmtree(B, ignore_errors=True); shutil.copytree(A, B)
        errA = errB = None
        try: pyrun.run(A)
        except Exception as ex: errA = traceback.format_exc().splitlines()[-1]
        r = subprocess.run(['node', NODE_DRIVER, B, B], capture_output=True, text=True)
        if r.returncode: errB = (r.stderr.strip().splitlines() or ['?'])[0]
        d = cmpdirs(A, B)
        status = 'identical' if not d else f'{len(d)} files differ {d[:6]}'
        if errA or errB: status += f' | errors: py={errA} ts={errB}'
        print(f'seed {seed} period {k + 1}: {status}', flush=True)
        if d or (bool(errA) != bool(errB)):
            print('  kept', tmp); return False
        if errA: break
    shutil.rmtree(tmp, ignore_errors=True)
    return True

if __name__ == '__main__':
    s0, n, per = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    state = sys.argv[4] if len(sys.argv) > 4 else BASE
    bad = sum(not run_game(s, per, state) for s in range(s0, s0 + n))
    print('games with differences:', bad, 'of', n)
