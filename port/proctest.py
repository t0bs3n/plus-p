"""Per-procedure differential test.

usage: python3 proctest.py P8_54de [--hit N] [--state DIR] [--keep] [--words]
Runs the original period computation in the emulator until procedure P<seg>_<off> is entered for the
N-th time (default 1), snapshots the complete machine state (DS incl. stack, heap, files, open file
variables), lets the original run until that call returns, then runs the Python port of the same
procedure from the identical snapshot with the identical arguments and compares everything:
DS (except the callee's own stack frame, System internals and file-variable records), heap blocks,
files, and the return value (AX/DX, or DX:BX:AX for Real functions).
"""
import sys, os, shutil, struct, tempfile, argparse, traceback, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 're'))
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import *
from le1emu import Emu
from steps import STEPS, ds_mask, TEXT_FILEVARS, TYPED_FILEVARS
from difftest import emu_step, compare as _compare, BASE
import bprt

LIFTED = os.path.join(HERE, 're', 'le1p')

def ret_info(seg, off):
    txt = open(os.path.join(LIFTED, f'seg{seg:02d}.pas.txt'), errors='replace').read()
    for cand in (off, off - 1):
        m = re.search(rf'^PROC P{seg}_{cand:04x}  \(ret (.*?), ends', txt, re.M)
        if m:
            r = m.group(1)
            if r.startswith("('near'"): return 'near', int(r.split(',')[1].strip(' )'))
            return 'far', int(r) if r != 'None' else 0
    raise SystemExit(f'P{seg}_{off:04x} not found in lifted listing')

class Paused(Exception): pass

def adopt_files(e, m, dirA, dirB, extra_addrs=()):
    """re-open in the port every file variable that is open in the emulator"""
    G = e.ds
    addrs = [(a, True) for a in TEXT_FILEVARS] + [(a, False) for a in TYPED_FILEVARS] + list(extra_addrs)
    for a, is_text in addrs:
        h = e.r16(G, a); mode = e.r16(G, a + 2)
        if mode not in (0xd7b1, 0xd7b2, 0xd7b3) or h not in e.files: continue
        hf = e.files[h]
        try: hf.flush()
        except Exception: pass
        path = hf.name; rel = os.path.relpath(path, dirA); pb = os.path.join(dirB, rel)
        pos = hf.tell()
        fv = m.fv(a)
        fv.name = e.rbytes(G, a + 0x30, 80).split(b'\0')[0]
        if is_text:
            fv.text = True
            bufpos = e.r16(G, a + 8); bufend = e.r16(G, a + 10)
            bseg, boff = e.far(G, a + 12)
            if mode == 0xd7b2:
                fv.fh = open(pb, 'r+b'); fv.fh.seek(pos); fv.mode = 'w'
                fv.fh.write(e.rbytes(bseg, boff, bufpos))
            else:
                fv.fh = open(pb, 'rb'); fv.fh.seek(pos - (bufend - bufpos)); fv.mode = 'r'
        else:
            fv.text = False; fv.recsize = e.r16(G, a + 4)
            fv.fh = open(pb, 'r+b'); fv.fh.seek(pos)

def flush_pending_text(e, dirA):
    """append unflushed TextRec buffers of open output text files to the host files (for comparison)"""
    for a in TEXT_FILEVARS:
        h = e.r16(e.ds, a); mode = e.r16(e.ds, a + 2)
        if mode != 0xd7b2 or h not in e.files: continue
        bufpos = e.r16(e.ds, a + 8)
        if not bufpos: continue
        bseg, boff = e.far(e.ds, a + 12)
        hf = e.files[h]
        with open(hf.name, 'ab') as fx: fx.write(e.rbytes(bseg, boff, bufpos))

def run(name, hit=1, state=BASE, keep=False, quiet=False):
    mm = re.match(r'P(\d+)_([0-9a-f]{4})$', name)
    seg, off = int(mm.group(1)), int(mm.group(2), 16)
    kind, nbytes = ret_info(seg, off)
    tmp = tempfile.mkdtemp(prefix='ppt_')
    dirA = os.path.join(tmp, 'A'); dirB = os.path.join(tmp, 'B')
    shutil.copytree(state, dirA)
    e = Emu(dirA)
    mu = e.mu
    entry = e.segbase[seg] * 16 + off
    cnt = {'n': 0}
    def on_entry(uc, addr, size, ud):
        cnt['n'] += 1
        if cnt['n'] == hit: uc.emu_stop()
    h = mu.hook_add(UC_HOOK_CODE, on_entry, begin=entry, end=entry)
    mu.ctl_flush_tb()
    paused = False
    for st in STEPS:
        try:
            emu_step(e, st)
        except RuntimeError as ex:
            if cnt['n'] >= hit and 'stopped at' in str(ex): paused = True; break
            raise
    mu.hook_del(h)
    if not paused:
        print(f'{name}: entry not reached (hit {hit}, reached {cnt["n"]} times)'); return None
    # ---- state at entry
    ss = mu.reg_read(UC_X86_REG_SS); sp = mu.reg_read(UC_X86_REG_SP)
    cs = mu.reg_read(UC_X86_REG_CS)
    if kind == 'far':
        rip, rcs = e.r16(ss, sp), e.r16(ss, sp + 2); argbase = sp + 4
    else:
        rip, rcs = e.r16(ss, sp), cs; argbase = sp + 2
    words_lo_first = [e.r16(ss, argbase + 2 * k) for k in range(nbytes // 2)]
    args = list(reversed(words_lo_first))
    for f in e.files.values():
        try: f.flush()
        except Exception: pass
    shutil.copytree(dirA, dirB)
    ds_pre = e.rbytes(e.ds, 0, 0x10000)
    heap = {sg: e.rbytes(sg, 0, n) for sg, n in e.allocs}
    m = bprt.Machine(dirB, ds_pre, e.ds, heap, e.heap_next)
    m.segs.update({k: bytearray(v) for k, v in e.code_segments().items()})
    m.codeseg = {n: e.segbase[n] for n in e.segbase}
    m.sp = sp  # frames of the port are placed below the caller's frame, like the original
    adopt_files(e, m, dirA, dirB)
    # ---- let the original return
    ret_lin = rcs * 16 + rip
    done = {'ok': False}
    def on_ret(uc, addr, size, ud):
        if os.environ.get('PT_DEBUG'): print('ret hook sp', hex(uc.reg_read(UC_X86_REG_SP)), 'want', hex(argbase + nbytes))
        if uc.reg_read(UC_X86_REG_SP) == argbase + nbytes:
            done['ok'] = True; uc.emu_stop()
    h2 = mu.hook_add(UC_HOOK_CODE, on_ret, begin=ret_lin, end=ret_lin)
    mu.ctl_flush_tb()
    ip = mu.reg_read(UC_X86_REG_IP)
    if os.environ.get('PT_DEBUG'): print('resume at', hex(cs), hex(ip), 'ret', hex(rcs), hex(rip), 'sp', hex(sp))
    try:
        mu.emu_start(cs * 16 + ip, 0)
    except Exception as ex:
        print('resume error', ex, hex(mu.reg_read(UC_X86_REG_CS)), hex(mu.reg_read(UC_X86_REG_IP)))
    mu.hook_del(h2)
    if not done['ok']:
        print('original did not return'); return None
    ax, bx, dx = (mu.reg_read(r) for r in (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_DX))
    for f in e.files.values():
        try: f.flush()
        except Exception: pass
    flush_pending_text(e, dirA)
    # ---- port
    import ref
    fn = getattr(ref.P, name, None) or getattr(ref.P, f'P{seg}_{off - 1:04x}', None)
    err = None; res = None
    if fn is None:
        err = f'port has no function {name}'
    else:
        try: res = fn(m, *args)
        except Exception: err = traceback.format_exc()
    for fv in m.files.values(): fv.close()
    # ---- compare
    probs = []
    dsA = e.rbytes(e.ds, 0, 0x10000); dsB = bytes(m.segs[m.ds_seg])
    mask = ds_mask() + [(0xaa6e, argbase + nbytes)]   # callee frame + scratch below it
    diffs = [i for i in range(0x10000) if dsA[i] != dsB[i] and not any(a <= i < b for a, b in mask)]
    if diffs:
        groups = []; st = pv = diffs[0]
        for i in diffs[1:]:
            if i > pv + 8: groups.append((st, pv)); st = i
            pv = i
        groups.append((st, pv))
        probs.append(f'DS differs in {len(diffs)} bytes: ' + ', '.join(f'{a:04x}-{b:04x}' for a, b in groups[:30]))
    for sg, n in e.allocs:
        A = e.rbytes(sg, 0, n); B = bytes(m.segs.get(sg, b''))[:n]
        if A != B:
            d = [i for i in range(n) if i >= len(B) or A[i] != B[i]]
            probs.append(f'heap seg {sg:x} differs at {len(d)} bytes, offsets ' + ' '.join(f'{x:x}' for x in d[:24]))
    probs += [p for p in _compare_files(dirA, dirB)]
    if res is not None and err is None:
        exp = {'ax': ax, 'dx': dx, 'bx': bx}
        got = res
        if isinstance(got, bprt.R) or isinstance(got, float):
            b = bprt.to_bytes(got); w = struct.unpack('<HHH', b)
            if w != (ax, bx, dx): probs.append(f'return Real differs: port {float(got)!r} vs original {float(bprt.from_bytes(struct.pack("<HHH", ax, bx, dx)))!r}')
        elif isinstance(got, bool) or isinstance(got, int):
            g = int(got)
            if (g & 0xffff) != ax and (g & 0xff) != (ax & 0xff):
                probs.append(f'return value differs: port {g} vs original ax={ax} dx={dx}')
    if not quiet:
        print(f'== {name} (hit {hit}, args {args}): ' + ('OK, identical' if not probs and not err else f'{len(probs)} problem(s)'))
        if err: print(err)
        for p in probs: print('  ' + p)
    if keep: print('kept', tmp)
    else: shutil.rmtree(tmp, ignore_errors=True)
    return not probs and not err

def _compare_files(dirA, dirB):
    import filecmp
    out = []
    for root, dirs, files in os.walk(dirA):
        for f in files:
            pa = os.path.join(root, f); rel = os.path.relpath(pa, dirA); pb = os.path.join(dirB, rel)
            if rel.upper().endswith('WORKING.DAT'): continue
            if not os.path.exists(pb): out.append(f'file missing in port: {rel}'); continue
            if not filecmp.cmp(pa, pb, shallow=False):
                a = open(pa, 'rb').read(); b = open(pb, 'rb').read()
                k = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
                out.append(f'file differs: {rel} (sizes {len(a)}/{len(b)}, first diff at {k}: {a[max(0,k-30):k+30]!r} vs {b[max(0,k-30):k+30]!r})')
    for root, dirs, files in os.walk(dirB):
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), dirB)
            if not os.path.exists(os.path.join(dirA, rel)): out.append(f'file only in port: {rel}')
    return out

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('proc'); ap.add_argument('--hit', type=int, default=1)
    ap.add_argument('--state', default=BASE); ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()
    r = run(a.proc, a.hit, a.state, a.keep)
    sys.exit(0 if r else 1)
