"""Run N consecutive periods independently in the emulator (original) and the port; compare files after each."""
import sys, os, shutil, tempfile, filecmp
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from le1emu import Emu
from steps import STEPS
from difftest import emu_step, port_step, BASE
import bprt

def port_machine(gamedir):
    e = Emu(gamedir)            # only used for the memory layout / initial data segment
    m = bprt.Machine(gamedir, e.rbytes(e.ds, 0, 0x10000), e.ds, {}, e.heap_next)
    m.segs.update({k: bytearray(v) for k, v in e.code_segments().items()})
    return m

def cmpdirs(a, b):
    out = []
    for root, _, files in os.walk(a):
        for f in files:
            pa = os.path.join(root, f); rel = os.path.relpath(pa, a); pb = os.path.join(b, rel)
            if rel.upper().endswith(('WORKING.DAT', '.EXE')): continue
            if not os.path.exists(pb) or not filecmp.cmp(pa, pb, shallow=False): out.append(rel)
    for root, _, files in os.walk(b):
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), b)
            if not os.path.exists(os.path.join(a, rel)): out.append('only port: ' + rel)
    return out

def chain(n, state=BASE, mutate=None):
    tmp = tempfile.mkdtemp(prefix='chain_')
    A = os.path.join(tmp, 'A'); B = os.path.join(tmp, 'B')
    shutil.copytree(state, A); shutil.copytree(state, B)
    ok = True
    for k in range(n):
        if mutate: mutate(A, k); mutate(B, k)
        e = Emu(A)
        for st in STEPS: emu_step(e, st)
        for f in e.files.values(): f.close()
        m = port_machine(B)
        for st in STEPS: port_step(m, st)
        for fv in m.files.values(): fv.close()
        d = cmpdirs(A, B)
        print(f'period run {k + 1}: ' + ('identical' if not d else f'{len(d)} files differ: {d[:8]}'), flush=True)
        if d: ok = False; break
    print('kept', tmp)
    return ok, tmp

if __name__ == '__main__':
    chain(int(sys.argv[1]) if len(sys.argv) > 1 else 5, sys.argv[2] if len(sys.argv) > 2 else BASE)
