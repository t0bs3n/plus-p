"""Random decision fuzzing over several periods: original (emulator) vs port, independently."""
import sys, os, struct, random, shutil, tempfile, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import r48
from le1emu import Emu
from steps import STEPS
from difftest import emu_step, port_step, BASE
from chain import port_machine, cmpdirs
RS = 0xcbf

def mutate_dir(d, rnd, intensity=1.0):
    ar = os.path.join(d, 'ARBDAT')
    names = {x.lower(): x for x in os.listdir(ar)}
    u = 1
    while f'u_{u}_temp.dat' in names:
        p = os.path.join(ar, names[f'u_{u}_temp.dat'])
        data = bytearray(open(p, 'rb').read())
        rec = bytearray(data[:RS])
        def R(off, lo, hi):
            if rnd.random() < intensity: rec[off:off + 6] = r48.to_bytes(r48.q(round(rnd.uniform(lo, hi), 2)))
        def L(off, lo, hi):
            if rnd.random() < intensity: struct.pack_into('<i', rec, off, rnd.randint(lo, hi))
        def Wd(off, lo, hi):
            if rnd.random() < intensity: struct.pack_into('<h', rec, off, rnd.randint(lo, hi))
        def B(off, lo, hi):
            if rnd.random() < intensity: rec[off] = rnd.randint(lo, hi)
        base_price = {1: 60, 2: 90, 3: 130}
        for pp in (1, 2, 3):
            R(0xa02 + 6 * pp, base_price[pp] * 0.6, base_price[pp] * 1.6)       # price
            L(0xa16 + 4 * pp, 0, 60000 // pp)                                   # planned sales
            L(0x67a + 8 * pp, 0, 60000 // pp)                                   # planned production
            L(0x692 + 4 * pp, 0, 3000 if rnd.random() < 0.3 else 0)             # trade goods
            R(0xa32 + 6 * pp, 0, 150000)                                        # advertising
            R(0xa71 + 6 * pp, 0, 100000)                                        # distribution
            R(0xaad + 6 * pp, 0, 100000)                                        # R&D
            for o in (0xa5b, 0xa61, 0xa67, 0xa99, 0xa9f, 0xaab, 0xad5, 0xadb, 0xae1):
                Wd(o + 2 * pp, 0, 100)
        for k in (1, 2, 3, 4):
            L(0x5d8 + 26 * k, 0, 30000)                                         # raw material order
            R(0x5ec + 26 * k, 5, 25)                                            # price offer
        for q in (1, 2, 3):
            L(0x64e + 12 * q, 0, 2000)                                          # operating supplies
        for t in (1, 2, 3, 4):
            if rnd.random() < 0.15 * intensity: rec[0x6a9 + t] = rnd.randint(0, 3)   # new machines
        B(0x6b1, 50, 100)                                                       # maintenance rate
        if rnd.random() < 0.3 * intensity:
            order = rnd.sample(b'ABC', 3); rec[0x6ae:0x6b1] = bytes(order)
        if rnd.random() < 0.3 * intensity: R(0xc0f, 0, 2000000)                  # medium-term credit
        if rnd.random() < 0.3 * intensity: R(0xc15, 0, 2000000)                  # long-term credit
        for o in (0xb19, 0xb1f, 0xb25, 0xb2b):
            if rnd.random() < 0.15 * intensity: R(o, 0, 500000)                  # investments
        if rnd.random() < 0.3 * intensity: R(0xae9, 0, 30000)                    # market research
        data[:RS] = rec
        open(p, 'wb').write(data)
        u += 1

def run_game(seed, periods=5, intensity=1.0, state=BASE, verbose=True, allow=()):
    rnd = random.Random(seed)
    tmp = tempfile.mkdtemp(prefix=f'fz{seed}_')
    A = os.path.join(tmp, 'A'); B = os.path.join(tmp, 'B')
    shutil.copytree(state, A)
    for k in range(periods):
        mutate_dir(A, rnd, intensity)
        shutil.rmtree(B, ignore_errors=True); shutil.copytree(A, B)
        errA = errB = None
        try:
            e = Emu(A)
            for st in STEPS: emu_step(e, st)
        except Exception as ex:
            errA = str(ex).splitlines()[-1]
        finally:
            for f in e.files.values():
                try: f.close()
                except Exception: pass
        try:
            m = port_machine(B)
            for st in STEPS: port_step(m, st)
        except Exception as ex:
            errB = traceback.format_exc().splitlines()[-1]
        finally:
            for fv in m.files.values(): fv.close()
        d = cmpdirs(A, B)
        tolerated = [x for x in d if any(x.lower().endswith(a.lower()) for a in allow)]
        d = [x for x in d if x not in tolerated]
        status = ('identical' if not d else f'{len(d)} files differ {d[:6]}') + (f' (tolerated: {tolerated})' if tolerated else '')
        if errA or errB: status += f' | errors: orig={errA} port={errB}'
        if verbose: print(f'seed {seed} period {k + 1}: {status}', flush=True)
        if d or (bool(errA) != bool(errB)):
            print('  kept', tmp); return False, tmp
        if errA: break
    shutil.rmtree(tmp, ignore_errors=True)
    return True, None

if __name__ == '__main__':
    s0 = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    per = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    bad = 0
    for s in range(s0, s0 + n):
        ok, _ = run_game(s, per)
        bad += not ok
    print('games with differences:', bad, 'of', n)

def mutate_personnel(d, rnd, intensity=1.0):
    pd = os.path.join(d, 'ARBDAT', 'PERSDAT')
    names = {x.upper(): x for x in os.listdir(pd)}
    u = 1
    while f'MU{u}_P0.DAT' in names or any(k.startswith(f'MU{u}_P') for k in names):
        ps = sorted(int(k.split('_P')[1].split('.')[0]) for k in names if k.startswith(f'MU{u}_P') and k.endswith('.DAT'))
        if not ps: break
        n = ps[-1]
        p = os.path.join(pd, names[f'MU{u}_P{n}.DAT'])
        data = bytearray(open(p, 'rb').read())
        nrec = len(data) // 95
        for i in range(nrec):
            if rnd.random() > 0.12 * intensity: continue
            o = i * 95
            q = data[o + 0x14]
            if q > 10: continue
            act = rnd.choice(['kue', 'qu', 'prom', 'ka', 'it', 'wage', 'pos', 'ot', 'fp'])
            if act == 'kue': data[o + 0x33] = 1; struct.pack_into('<h', data, o + 0x34, n + 1)
            elif act == 'qu' and q not in (4, 10): data[o + 0x36] = 1
            elif act == 'prom' and q not in (4, 10): data[o + 0x37] = 1
            elif act == 'ka' and q <= 4: data[o + 0x3a] = 1; struct.pack_into('<h', data, o + 0x3b, rnd.randint(10, 120))
            elif act == 'it': data[o + 0x3d] = 1; data[o + 0x59:o + 0x5f] = r48.to_bytes(r48.q(rnd.randint(100, 115)))
            elif act == 'wage':
                w = r48.from_bytes(bytes(data[o + 0x15:o + 0x1b]))
                data[o + 0x15:o + 0x1b] = r48.to_bytes(r48.q(round(float(w) * rnd.uniform(0.95, 1.25), 2)))
            elif act == 'pos' and q <= 4: data[o + 0x1b] = rnd.randint(0, 3)
            elif act == 'pos' and q >= 5: data[o + 0x1b] = rnd.randint(4, 7)
            elif act == 'ot' and q <= 4: struct.pack_into('<h', data, o + 0x2a, rnd.randint(0, 90))
            elif act == 'fp': data[o + 0x39] = 1; struct.pack_into('<h', data, o + 0x34, n + 1)
        open(p, 'wb').write(data)
        # personnel requests
        if rnd.random() < 0.7 * intensity:
            recs = bytearray()
            for _ in range(rnd.randint(1, 4)):
                r = bytearray(95)
                struct.pack_into('<h', r, 0, rnd.randint(1, 4))
                q = rnd.randint(0, 10); r[0x14] = q
                r[0x52] = rnd.randint(0, 2)
                struct.pack_into('<h', r, 2, rnd.randint(20, 55))
                wage = rnd.uniform(15, 30) if q <= 4 else rnd.uniform(5000, 30000)
                r[0x15:0x1b] = r48.to_bytes(r48.q(round(wage, 2)))
                r[0x1c:0x22] = r48.to_bytes(r48.q(rnd.randint(85, 115)))
                r[0x4a:0x50] = r48.to_bytes(r48.q(round(wage * 100 / 100.0, 2)))
                r[0x1b] = 8
                struct.pack_into('<h', r, 0x3b, u)
                recs += r
            bn = names.get(f'BEN_U{u}.DAT', f'BEN_U{u}.DAT')
            open(os.path.join(pd, bn), 'wb').write(recs)
        u += 1

_mut_dec = mutate_dir
def mutate_all(d, rnd, intensity=1.0):
    _mut_dec(d, rnd, intensity)
    mutate_personnel(d, rnd, intensity)
