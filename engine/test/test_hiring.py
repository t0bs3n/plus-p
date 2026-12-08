"""Differential test of the personnel procurement actions (engine/src/actions/hiring.ts).

Rule set 1997: every case runs the same dialog sessions (a) in the ORIGINAL SP2.EXE in the emulator, calling
the procedures and code fragments the dialog runs with the arguments the dialog passes (UI calls stubbed,
dialog texts through hooks on SetDlgItemText / GetDlgItemText), and (b) through the TypeScript actions
(hiring_driver.ts); then all files of both game directories are compared byte for byte.
Rule set 2026: checks that the corrections behave as decided (ENTSCHEIDUNGEN.md, SPIELER.md 5 no. 19-23).

usage: python3 -I test_hiring.py [-v] [-k]   (-v: every case, -k: keep the work directory)
"""
import sys, os, json, shutil, struct, subprocess, tempfile, filecmp, random as pyrand
HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.dirname(HERE)
S = os.path.dirname(ENGINE)
PORT = os.path.join(S, 'port')
sys.path.insert(0, PORT); sys.path.insert(0, os.path.join(S, 're'))
import sp2emu, r48
from le1emu import IMPORTS
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import *

VERBOSE = '-v' in sys.argv
WORK = tempfile.mkdtemp(prefix='_hiring_', dir=HERE)
FRAME = 0xE000          # fake frame (bp) in the stack area of DS
REC = 95
REQ, APP, ALT, SEED, AUTO_CNT = 0x4ae6, 0x4bc5, 0x9fa6, 0x31a2, 0x37c2


# ================================================================== game states
def run_py(script, *args):
    subprocess.run([sys.executable, '-I', os.path.join(PORT, script), *map(str, args)], check=True,
                   stdout=subprocess.DEVNULL, cwd=PORT)

def persdat(d):
    return os.path.join(d, 'ARBDAT', 'PERSDAT')

def recs(path):
    if not os.path.exists(path): return []
    b = open(path, 'rb').read()
    return [bytearray(b[k * REC:(k + 1) * REC]) for k in range(len(b) // REC)]

def wrecs(path, rs):
    open(path, 'wb').write(b''.join(bytes(r) for r in rs))

def period_of(d):
    h = os.path.join(d, 'HAUPT', 'HAUPT.DTA')
    if not os.path.exists(h): h = os.path.join(d, 'HAUPT', 'haupt.dta')
    return struct.unpack_from('<h', open(h, 'rb').read(), 0x175)[0]

def tariffs(d, n):
    ma = open(os.path.join(persdat(d), f'MA_P{n}.DAT'), 'rb').read()
    return [float(r48.from_bytes(ma[0x2fe + 6 * q:0x2fe + 6 * q + 6])) for q in range(11)]

def request(q, count, wage, lg=100.0, age=30, ch=2, junk=None):
    r = bytearray(junk if junk else REC)
    struct.pack_into('<hh', r, 0, count, age)
    r[4] = 0; r[0x14] = q; r[0x15:0x1b] = r48.to_bytes(r48.R(wage)); r[0x1c:0x22] = r48.to_bytes(r48.R(lg)); r[0x52] = ch
    return r

def mutate_staff(d, u, seed):
    """vary the staff: short-time work on two a-levels, some wages and qualifications"""
    n = period_of(d); p = os.path.join(persdat(d), f'MU{u}_P{n}.DAT')
    rs = recs(p); rnd = pyrand.Random(seed)
    for r in rs:
        if rnd.random() < 0.15: r[0x15:0x1b] = r48.to_bytes(r48.R(rnd.choice([15.25, 21.75, 33.3, 4800.0, 7777.5])))
        if rnd.random() < 0.1: r[0x14] = rnd.choice([0, 3, 6, 10])
        r[0x3a] = 0
    ka = [r for r in rs if r[0x14] in (1, 3)]
    for r in ka[:3]: r[0x3a] = 1
    wrecs(p, rs)

def random_requests(d, u, seed, n):
    rnd = pyrand.Random(seed); t = tariffs(d, period_of(d)); out = []
    for i in range(n):
        q = rnd.randrange(11)
        junk = bytes(rnd.randrange(256) for _ in range(REC))
        out.append(request(q, rnd.choice([1, 2, 3, 5, -1, 0, 1]), rnd.choice([t[q], t[q] * 1.1, 10.0, t[q]]),
                           rnd.choice([100.0, 90.0, 120.0]), rnd.randrange(18, 60), rnd.randrange(3), junk))
    wrecs(os.path.join(persdat(d), f'BEN_U{u}.DAT'), out)

def offers_from_pool(d, u, seed, n):
    rnd = pyrand.Random(seed); pool = recs(os.path.join(persdat(d), f'A_P{period_of(d)}.DAT')); out = []
    for i in range(n):
        r = bytearray(rnd.choice(pool)); struct.pack_into('<h', r, 0, 0); r[0x33] = rnd.choice([0, 1, 1])
        out.append(r)
    wrecs(os.path.join(persdat(d), f'BES_U{u}.DAT'), out)

def alt_copies(d, u, seed):
    """different personnel copies for the alternatives 2..4 (alternative 1 = live)"""
    n = period_of(d); P = persdat(d); rnd = pyrand.Random(seed)
    os.makedirs(os.path.join(P, 'TMP', 'BESCH'), exist_ok=True)
    mu = recs(os.path.join(P, f'MU{u}_P{n}.DAT')); bes = recs(os.path.join(P, f'BES_U{u}.DAT')); ben = recs(os.path.join(P, f'BEN_U{u}.DAT'))
    for k in (1, 2, 3, 4):
        cut = rnd.randrange(1, len(mu)) if k > 1 else len(mu)
        wrecs(os.path.join(P, 'TMP', f'MU{u}.T{k}'), mu[:cut])
        wrecs(os.path.join(P, 'TMP', 'BESCH', f'BES_U{u}.T{k}'), bes[:rnd.randrange(len(bes) + 1)] if k > 1 else bes)
        if k != 3: wrecs(os.path.join(P, 'TMP', 'BESCH', f'BEN_U{u}.T{k}'), ben[:k])

def new_game(name, n, size, am, konj, requests=True):
    d = os.path.join(WORK, 'states', name)
    run_py('pynew.py', d, n, size, am, konj)
    run_py('pyrun.py', d)
    if requests:
        t = tariffs(d, period_of(d))
        for u in range(1, n + 1):
            wrecs(os.path.join(persdat(d), f'BEN_U{u}.DAT'),
                  [request(q, c, t[q] * f, 100.0, 30, ch) for q, c, f, ch in
                   ((0, 4, 1.0, 2), (1, 3, 1.1, 1), (3, 2, 1.2, 0), (5, 2, 1.0, 2), (7, 1, 1.3, 0), (u % 5, 2, 1.05, 1))])
        run_py('pyrun.py', d)
    return d

def make_states():
    base = os.path.join(S, 'run', 'base')
    st = {}
    st['base'] = os.path.join(WORK, 'states', 'base'); shutil.copytree(base, st['base'])
    d = st['mut'] = os.path.join(WORK, 'states', 'mut'); shutil.copytree(base, d)
    mutate_staff(d, 1, 1); random_requests(d, 1, 2, 9); offers_from_pool(d, 1, 3, 10); alt_copies(d, 1, 4)
    d = st['big'] = os.path.join(WORK, 'states', 'big'); shutil.copytree(base, d)
    mutate_staff(d, 1, 5); random_requests(d, 1, 6, 45); offers_from_pool(d, 1, 7, 70)
    d = st['missing'] = os.path.join(WORK, 'states', 'missing'); shutil.copytree(base, d)
    for f in ('BEN_U1.DAT', 'BES_U1.DAT', 'MU1_P2.DAT'): os.remove(os.path.join(persdat(d), f))
    st['new3'] = new_game('new3', 3, 1, 0, 1)
    st['new2'] = new_game('new2', 2, 0, 1, 0)
    d = st['new3ka'] = os.path.join(WORK, 'states', 'new3ka'); shutil.copytree(st['new3'], d)
    mutate_staff(d, 2, 8)
    return st


# ================================================================== the original in the emulator
class Original:
    """SP2.EXE after login of company u; one method per dialog session"""
    def __init__(self, gamedir, u):
        self.d, self.u = gamedir, u
        e = self.e = sp2emu.sp2(gamedir, u)
        self.shown, self.typed = {}, {}
        self.override('SetDlgItemText', self._set_text)
        self.override('GetDlgItemText', self._get_text)
        # P12_020e = warning dialog P_BESCH_WARNUNG: 'retf 4' (the warning has no effect on files)
        e.mu.mem_write(e.segbase[12] * 16 + 0x020e, b'\xca\x04\x00'); e.mu.ctl_flush_tb()
        self.dlg = self.alloc(0x200)
        e.w16(self.dlg[0], self.dlg[1] + 4, 0x1234)                       # HWindow
        for o in (0x26, 0x2e, 0x32, 0x36, 0x43, 0x44):                   # combo, radios, list boxes
            c = self.alloc(0x100); e.w16(c[0], c[1] + 4, 0x2000 + o)
            e.w16(self.dlg[0], self.dlg[1] + o, c[1]); e.w16(self.dlg[0], self.dlg[1] + o + 2, c[0])
        e.w16(e.ds, FRAME + 6, self.dlg[1]); e.w16(e.ds, FRAME + 8, self.dlg[0])

    def alloc(self, n):
        sg, of = self.e.alloc(n); self.e.allocs.append((sg, n)); return sg, of

    def override(self, name, fn):
        e = self.e
        for off, key in e.thunk_by_off.items():
            if IMPORTS.get(key, (None,))[0] == name:
                def h(uc, addr, size, ud, fn=fn):
                    fn(uc.reg_read(UC_X86_REG_SS), uc.reg_read(UC_X86_REG_SP))
                e.mu.hook_add(UC_HOOK_CODE, h, begin=e.thunkseg * 16 + off, end=e.thunkseg * 16 + off)
        e.mu.ctl_flush_tb()

    def _set_text(self, ss, sp):
        e = self.e
        off, sg, cid = e.r16(ss, sp + 4), e.r16(ss, sp + 6), e.r16(ss, sp + 8)
        s = bytearray()
        while len(s) < 300:
            c = e.r8(sg, off + len(s))
            if c == 0: break
            s.append(c)
        self.shown[cid] = bytes(s)

    def _get_text(self, ss, sp):
        e = self.e
        mx, off, sg, cid = e.r16(ss, sp + 4), e.r16(ss, sp + 6), e.r16(ss, sp + 8), e.r16(ss, sp + 10)
        t = self.typed.get(cid, self.shown.get(cid, b''))[:mx - 1]
        e.wbytes(sg, off, t + b'\0'); e.mu.reg_write(UC_X86_REG_AX, len(t))

    def frag(self, seg, start, stop):
        e, mu = self.e, self.e.mu
        mu.reg_write(UC_X86_REG_SS, e.ds); mu.reg_write(UC_X86_REG_SP, FRAME - 0x800)
        mu.reg_write(UC_X86_REG_DS, e.ds); mu.reg_write(UC_X86_REG_ES, e.ds); mu.reg_write(UC_X86_REG_BP, FRAME)
        mu.reg_write(UC_X86_REG_CS, e.segbase[seg])
        mu.emu_start(e.segbase[seg] * 16 + start, e.segbase[seg] * 16 + stop)
        assert (mu.reg_read(UC_X86_REG_CS), mu.reg_read(UC_X86_REG_IP)) == (e.segbase[seg], stop)

    def call_obj(self, seg, off):
        self.e.call(seg, off, [self.dlg[0], self.dlg[1]])

    # ---- request dialog (segment 11)
    def req_open(self):
        e = self.e
        e.wbytes(e.ds, REQ, bytes(REC))           # fresh record buffer (state at program start)
        e.call_near(11, 0x273f, [FRAME]); e.call_near(11, 0x28a4, [FRAME])
        e.w16(self.dlg[0], self.dlg[1] + 0x43, e.r16(self.dlg[0], self.dlg[1] + 0x43))
        self.call_obj(11, 0x2d22)                 # P11_2d22: list filling (reads every record into G_4ae6)

    def req_ok(self):
        self.e.call_near(11, 0x2fa6, [FRAME])

    def profile(self, inp):
        """P_BESCH_ANFORDMA: SetupWindow shows the record (P11_3836), a new combo selection resets the
        fields (P11_3746: q, P11_3128, P11_3836), OK reads the controls (P11_3bef from seg11:3c68)"""
        e = self.e
        self.shown = {}; self.call_obj(11, 0x3836)
        q = e.r8(e.ds, REQ + 0x14); q = q - 256 if q > 127 else q
        if 'qualification' in inp and inp['qualification'] != q:
            e.wbytes(e.ds, REQ + 0x14, bytes([inp['qualification'] & 0xff]))
            e.call_near(11, 0x3128); self.call_obj(11, 0x3836)
        sel = inp.get('qualification', q)
        if not 0 <= sel <= 10: raise RuntimeError('RunError 201 (combo selection)')
        ch = e.r8(e.ds, REQ + 0x52)
        radio = inp.get('channel', 2 if ch == 2 else 1 if ch == 1 else 0)
        e.wbytes(e.ds, 0x4afa, bytes([sel])); e.wbytes(e.ds, 0x4b38, bytes([radio]))
        self.typed = {}
        for key, cid, limit in (('performanceLevel', 102, 3), ('wage', 104, 9), ('age', 105, 2), ('count', 106, 2)):
            if key in inp: self.typed[cid] = inp[key].encode('cp437')[:limit]
        self.frag(11, 0x3c68, 0x3d28)

    def insert(self, inp):
        e = self.e
        self.req_open(); e.call_near(11, 0x23ec); self.profile(inp)
        self.frag(11, 0x2663, 0x26b1)            # P11_2647 after the dialog: append, sort, find
        pos = e.r16(e.ds, FRAME - 5)
        self.req_ok()
        return pos

    def edit(self, i, inp):
        e = self.e
        self.req_open(); e.w16(e.ds, FRAME - 4, i)
        self.frag(11, 0x2e73, 0x2e9f)            # P11_2e34: Seek, Read
        self.profile(inp)
        self.frag(11, 0x2ea9, 0x2ed5)            # Seek, Write
        self.req_ok()
        return i

    def delete(self, i):
        e = self.e
        self.req_open(); e.w16(e.ds, FRAME - 7, i)
        self.frag(11, 0x20a3, 0x2220)            # P11_206d after reading the selection
        self.req_ok()

    def clear(self):
        self.req_open(); self.frag(11, 0x1fb7, 0x2022)       # P11_1f87 after the Yes answer
        self.req_ok()

    def auto(self, counts, seed):
        e = self.e
        self.req_open()
        e.w16(e.ds, SEED, seed & 0xffff); e.w16(e.ds, SEED + 2, seed >> 16)
        for i, c in enumerate(counts or [0] * 11, 1): e.w16(e.ds, AUTO_CNT + i * 2, c)
        self.frag(11, 0x1ce8, 0x1e0c)            # P11_1c6a after the dialog
        self.req_ok()
        return e.r16(e.ds, SEED) | (e.r16(e.ds, SEED + 2) << 16)

    # ---- applicant dialog (segment 12)
    def bes(self):
        n = period_of(self.d)
        p = os.path.join(persdat(self.d), f'BES_U{self.u}.DAT')
        if not os.path.exists(p): p = os.path.join(persdat(self.d), f'bes_u{self.u}.dat')
        return recs(p)

    def app_open(self):
        self.frag(12, 0x05a4, 0x0810)            # P12_0538: open/create bes_u, blocked levels

    def app_close(self):
        self.call_obj(12, 0x0f19)

    def mark(self, i, hire):
        e = self.e
        self.app_open()
        b = self.bes()
        if b and (b[i][0x33] == 0) != hire:
            e.w16(self.dlg[0], self.dlg[1] + 0x2a, i)
            self.frag(12, 0x0cc7, 0x0d59)        # P12_0c6e: Seek, Read, blocked? toggle, Write
        self.app_close()

    def mark_all(self, hire):
        self.app_open()
        if hire: self.frag(12, 0x041a, 0x04e9)   # P12_040f 'alle einstellen'
        else: self.frag(12, 0x0366, 0x03f5)      # P12_035b 'keine(n) einstellen'
        self.app_close()

    def hire(self):
        self.app_open()
        if self.bes(): self.call_obj(12, 0x1101)   # OK + 'Speichern ?' Yes
        self.app_close()

    def switch(self, frm, to):
        self.e.w16(self.e.ds, ALT + self.u * 2, to)
        self.e.call(3, 0x35ca, [frm])


# ================================================================== running cases
def ts_ops(u, ops):
    out = []
    for op in ops:
        k, a = op[0], op[1:]
        if k == 'insert': out.append({'fn': 'addRequest', 'args': [u, a[0]]})
        elif k == 'edit': out.append({'fn': 'editRequest', 'args': [u, a[0], a[1]]})
        elif k == 'delete': out.append({'fn': 'deleteRequest', 'args': [u, a[0]]})
        elif k == 'clear': out.append({'fn': 'clearRequests', 'args': [u]})
        elif k == 'auto': out.append({'fn': 'autoRequests', 'args': [u, a[0]], 'seed': a[1]})
        elif k == 'mark': out.append({'fn': 'markApplicant', 'args': [u, a[0], a[1]]})
        elif k == 'markall': out.append({'fn': 'markAllApplicants', 'args': [u, a[0]]})
        elif k == 'hire': out.append({'fn': 'hireMarked', 'args': [u]})
        elif k == 'switch': out.append({'fn': 'switchAlternative', 'args': [u, a[0], a[1]]})
        else: raise ValueError(k)
    return out

def run_original(d, u, ops):
    o = Original(d, u); res = []
    for op in ops:
        k, a = op[0], op[1:]
        try:
            if k == 'insert': res.append(o.insert(a[0]))
            elif k == 'edit': res.append(o.edit(a[0], a[1]))
            elif k == 'delete': res.append(o.delete(a[0]))
            elif k == 'clear': res.append(o.clear())
            elif k == 'auto': res.append(o.auto(a[0], a[1]))
            elif k == 'mark': res.append(o.mark(a[0], a[1]))
            elif k == 'markall': res.append(o.mark_all(a[0]))
            elif k == 'hire': res.append(o.hire())
            elif k == 'switch': res.append(o.switch(a[0], a[1]))
        except Exception as ex:
            res.append(f'ERROR {ex}')
            break
    for f in o.e.files.values():
        try: f.close()
        except Exception: pass
    return res

def run_driver(cases):
    cf, rf = os.path.join(WORK, 'cases.json'), os.path.join(WORK, 'results.json')
    json.dump(cases, open(cf, 'w'))
    subprocess.run(['node', os.path.join(HERE, 'hiring_driver.ts'), cf, rf], check=True)
    return json.load(open(rf))

def tree(d):
    out = {}
    for root, dirs, files in os.walk(d):
        for f in files:
            p = os.path.join(root, f); rel = os.path.relpath(p, d)
            if f.lower().startswith('ueber') or rel == '_plusp.json': continue
            out[rel] = open(p, 'rb').read()
    for root, dirs, files in os.walk(d):          # empty directories count as well
        for x in dirs: out.setdefault(os.path.relpath(os.path.join(root, x), d) + '/', b'<dir>')
    return out

def diff(a, b):
    ta, tb = tree(a), tree(b); out = []
    for k in sorted(set(ta) | set(tb)):
        if k not in tb: out.append(f'only original: {k}')
        elif k not in ta: out.append(f'only TS: {k}')
        elif ta[k] != tb[k]:
            x, y = ta[k], tb[k]
            i = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), min(len(x), len(y)))
            out.append(f'{k}: sizes {len(x)}/{len(y)}, first difference at byte {i} (record {i // REC}, offset {i % REC:#x})')
    return out


def cases_1997(st):
    C = []
    def add(group, state, u, ops):
        C.append((group, state, u, ops))
    # requests: insert with defaults, every qualification, typed texts, invalid texts, count limits
    for s in ('base', 'mut', 'new3', 'missing'):
        add('insert defaults', s, 1, [('insert', {})])
    for q in range(11):
        add('insert every qualification', 'base', 1, [('insert', {'qualification': q, 'count': '3'})])
        add('insert every qualification', 'mut', 1, [('insert', {'qualification': q})])
    add('insert typed fields', 'mut', 1, [('insert', {'qualification': 2, 'performanceLevel': '95', 'wage': '21.5', 'age': '33', 'count': '5', 'channel': 1})])
    add('insert typed fields', 'new2', 2, [('insert', {'qualification': 9, 'performanceLevel': '120', 'wage': '15000', 'age': '45', 'count': '99', 'channel': 0})])
    add('insert invalid texts', 'mut', 1, [('insert', {'wage': 'abc', 'performanceLevel': '1x', 'age': 'x', 'count': '-9'})])
    add('insert invalid texts', 'base', 1, [('insert', {'qualification': 4, 'wage': '', 'count': '0'})])
    add('insert long texts', 'new3', 1, [('insert', {'qualification': 6, 'wage': '1234567.891', 'performanceLevel': '1000', 'age': '123', 'count': '777'})])
    add('insert sequence', 'new3', 2, [('insert', {'qualification': 3}), ('insert', {'qualification': 0, 'wage': '30'}), ('insert', {'qualification': 3, 'channel': 2}), ('delete', 1), ('insert', {})])
    # edit
    add('edit', 'mut', 1, [('edit', 0, {})])
    add('edit', 'mut', 1, [('edit', 4, {'wage': '99.5', 'count': '7'})])
    add('edit', 'mut', 1, [('edit', 8, {'qualification': 10})])
    add('edit', 'big', 1, [('edit', 44, {'channel': 0, 'age': '61'}), ('edit', 3, {'qualification': 1, 'performanceLevel': '80'})])
    add('edit', 'new2', 1, [('insert', {'qualification': 5}), ('edit', 0, {'qualification': 5, 'count': '2'})])
    # delete / clear
    for i in (0, 4, 8): add('delete', 'mut', 1, [('delete', i)])
    add('delete', 'big', 1, [('delete', 44), ('delete', 0), ('delete', 20)])
    add('delete', 'new3', 3, [('insert', {}), ('delete', 0)])
    for s in ('mut', 'base', 'big', 'missing'): add('clear', s, 1, [('clear',)])
    # autopilot (random branch for levels nobody holds, staff averages otherwise, Cancel = None)
    for s, counts, seed in (('mut', [1, 2, 0, 3, 1, 1, 0, 2, 1, 1, 4], 0x1234567), ('mut', None, 5),
                            ('base', [0] * 11, 7), ('new3', [5, 0, 2, 0, 0, 0, 7, 0, 0, 2, 1], 99),
                            ('missing', [1] * 11, 0xdeadbeef), ('big', [9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9], 0x31415926),
                            ('new2', [-1, 3, 0, 0, 2, 0, 0, 0, 1, 0, 0], 4242)):
        add('autopilot', s, 1, [('auto', counts, seed)])
    add('autopilot', 'new3ka', 2, [('auto', [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2], 17)])
    # applicants
    for s, u in (('mut', 1), ('new3', 1), ('new3', 2), ('new2', 1), ('new3ka', 2), ('big', 1)):
        b = recs(os.path.join(persdat(st[s]), f'BES_U{u}.DAT'))
        if not b: continue
        n = len(b)
        add('mark applicant', s, u, [('mark', 0, True), ('mark', n - 1, True), ('mark', n // 2, False)])
        add('mark all / none', s, u, [('markall', True)])
        add('mark all / none', s, u, [('markall', False)])
        add('hire', s, u, [('hire',)])
        add('hire', s, u, [('markall', True), ('hire',)])
        add('hire', s, u, [('mark', 0, True), ('mark', n - 1, True), ('hire',), ('mark', 0, True), ('hire',)])
    # short-time work blocks the levels with someone on short-time work (marking in both directions)
    for s, u in (('mut', 1), ('new3ka', 2), ('big', 1)):
        P = persdat(st[s]); n = period_of(st[s])
        ka = {r[0x14] for r in recs(os.path.join(P, f'MU{u}_P{n}.DAT')) if r[0x3a] and r[0x14] <= 4}
        b = recs(os.path.join(P, f'BES_U{u}.DAT'))
        for flag, hire in ((1, True), (0, False)):
            blk = [i for i, r in enumerate(b) if r[0x14] in ka and r[0x33] == flag]
            if blk: add('blocked (short-time work)', s, u, [('mark', blk[0], hire), ('markall', True), ('hire',)])
    for s in ('base', 'missing'):
        add('applicants, no offers', s, 1, [('mark', 0, True), ('markall', True), ('hire',)])
    # alternatives (P3_35ca)
    add('switch alternative', 'base', 1, [('switch', 1, 3)])                        # no copies: live stays
    add('switch alternative', 'mut', 1, [('switch', 1, 3)])                         # BEN copy 3 missing
    add('switch alternative', 'mut', 1, [('switch', 1, 2), ('switch', 2, 4), ('switch', 4, 1)])
    add('switch alternative', 'mut', 1, [('switch', 2, 2)])
    add('switch alternative', 'new3', 3, [('insert', {}), ('hire',), ('switch', 1, 2), ('insert', {'qualification': 8}), ('switch', 2, 1)])
    add('switch alternative', 'missing', 1, [('switch', 1, 2)])
    return C


def test_1997(st):
    cases = cases_1997(st)
    jobs = []
    for n, (group, s, u, ops) in enumerate(cases):
        a, b, c = (os.path.join(WORK, f'c{n}', x) for x in ('orig', 'in', 'ts'))
        shutil.copytree(st[s], a); shutil.copytree(st[s], b)
        jobs.append({'dir': b, 'out': c, 'ops': ts_ops(u, ops)})
    results = run_driver(jobs)
    table = {}
    for n, (group, s, u, ops) in enumerate(cases):
        a, c = jobs[n]['dir'].replace('/in', '/orig'), jobs[n]['out']
        ores = run_original(a, u, ops)
        tres = results[n]
        probs = diff(a, c)
        # return values that the original exposes: insert position, autopilot seed, runtime errors
        for k, (op, ov) in enumerate(zip(ops, ores)):
            tv = tres[k]
            if isinstance(ov, str) and ov.startswith('ERROR'):
                if 'error' not in tv: probs.append(f'op {k}: original {ov}, TS ok')
                break
            if 'error' in tv: probs.append(f'op {k}: TS {tv["error"]}'); break
            if op[0] == 'insert' and ov != tv['value'] & 0xffff: probs.append(f'op {k}: position {ov} vs {tv["value"]}')
            if op[0] == 'auto' and ov != tv['seed']: probs.append(f'op {k}: RandSeed {ov:#x} vs {tv["seed"]:#x}')
        t = table.setdefault(group, [0, 0, []]); t[0] += 1
        if probs: t[2].append((s, u, ops, probs))
        else: t[1] += 1
        if VERBOSE or probs:
            print(f'{group} [{s} u{u}] {ops}:', 'identical' if not probs else '; '.join(probs[:4]))
    print('\nRule set 1997: original (emulator) vs TypeScript, all files byte for byte')
    print(f'{"case group":32} {"cases":>5} {"identical":>9}')
    for g, (n, ok, bad) in table.items(): print(f'{g:32} {n:5} {ok:9}')
    total = sum(v[0] for v in table.values()); ok = sum(v[1] for v in table.values())
    print(f'{"total":32} {total:5} {ok:9}')
    return ok == total


# ================================================================== rule set 2026
def test_2026(st):
    d = os.path.join(WORK, 'g26'); shutil.copytree(st['new3'], d)
    json.dump({'rules': 2026}, open(os.path.join(d, '_plusp.json'), 'w'))
    P = persdat(d); n = period_of(d)
    mu = recs(os.path.join(P, f'MU2_P{n}.DAT'))         # short-time work on a1 (flag only)
    next(r for r in mu if r[0x14] == 1)[0x3a] = 1
    wrecs(os.path.join(P, f'MU2_P{n}.DAT'), mu)
    t = tariffs(d, n)
    bes2 = recs(os.path.join(P, 'BES_U2.DAT'))
    blk = [i for i, r in enumerate(bes2) if r[0x14] == 1]
    free = [i for i, r in enumerate(bes2) if r[0x14] != 1]
    checks = []
    def check(name, ok, detail=''):
        checks.append((name, ok)); print(f'  {"OK  " if ok else "FAIL"} {name}' + (f'   ({detail})' if detail and not ok else ''))

    out1 = os.path.join(WORK, 'g26_1')
    ops = [
        {'fn': 'addRequest', 'args': [1, {'qualification': 0, 'count': -1}]},
        {'fn': 'addRequest', 'args': [1, {'qualification': 0, 'count': 0}]},
        {'fn': 'addRequest', 'args': [1, {'qualification': 0, 'age': 70}]},
        {'fn': 'addRequest', 'args': [1, {'qualification': 0, 'performanceLevel': 10}]},
        {'fn': 'addRequest', 'args': [1, {'qualification': 1, 'wage': t[1] - 0.01}]},
        {'fn': 'addRequest', 'args': [1, {'qualification': 6, 'wage': 1000000}]},
        {'fn': 'addRequest', 'args': [1, {'qualification': 11}]},
        {'fn': 'clearRequests', 'args': [1]},
        {'fn': 'addRequest', 'args': [1, {'qualification': 4, 'count': '3', 'wage': '50'}]},       # -> 0
        {'fn': 'addRequest', 'args': [1, {'qualification': 0}]},                                    # -> 0
        {'fn': 'addRequest', 'args': [1, {'qualification': 9, 'count': 2}]},                        # -> 2
        {'fn': 'editRequest', 'args': [1, 0, {'qualification': 10}]},                               # re-sorted to the end
        {'fn': 'listRequests', 'args': [1]},
        {'fn': 'autoRequests', 'args': [1, None], 'seed': 1},                                       # Cancel: unchanged
        {'fn': 'listRequests', 'args': [1]},
        {'fn': 'autoRequests', 'args': [1, [1] * 11], 'seed': 1},
        {'fn': 'autoRequests', 'args': [1, [100] + [0] * 10], 'seed': 1},
    ]
    r = run_driver([{'dir': d, 'out': out1, 'ops': ops}])[0]
    errs = [x.get('error', '') for x in r[:7]]
    check('#19 count -1, count 0, age 70, LG 10, wage below tariff, salary 1000000, level 11 rejected',
          all(e.startswith('ValidationError') for e in errs), errs)
    lst = r[12]['value']
    check('#20 edit re-sorts the list', [x['qualification'] for x in lst] == [4, 9, 10] and r[11]['value'] == 2, lst)
    check('#20 autopilot Cancel leaves the list unchanged', r[14]['value'] == lst)
    auto = r[15]['value']
    check('#20 autopilot channels = profile defaults', [x['channel'] for x in auto] == [2, 2, 2, 1, 0, 2, 2, 1, 1, 1, 0], [x['channel'] for x in auto])
    check('#19 autopilot requests pass the profile checks', all(x['wage'] >= t[x['qualification']] and 16 <= x['age'] <= 64 for x in auto))
    check('#19 autopilot count above 99 rejected', r[16].get('error', '').startswith('ValidationError'))

    # applicants: hire in alternative 1, switch to 2, the same offers are blocked there; commit; period
    out2 = os.path.join(WORK, 'g26_2')
    h = free[:2]
    ops = [
        {'fn': 'markApplicant', 'args': [2, blk[0], True]} if blk else {'fn': 'listApplicants', 'args': [2]},
        {'fn': 'markApplicant', 'args': [2, h[0], True]},
        {'fn': 'markApplicant', 'args': [2, h[1], True]},
        {'fn': 'hireMarked', 'args': [2]},
        {'fn': 'listApplicants', 'args': [2]},
        {'fn': 'switchAlternative', 'args': [2, 1, 2]},
        {'fn': 'listApplicants', 'args': [2]},
        {'fn': 'markApplicant', 'args': [2, h[0], True]},
        {'fn': 'markAllApplicants', 'args': [2, True]},
        {'fn': 'hireMarked', 'args': [2]},
        {'fn': 'switchAlternative', 'args': [2, 2, 1]},
    ]
    r = run_driver([{'dir': d, 'out': out2, 'ops': ops}])[0]
    if blk: check('short-time work still blocks hiring', r[0]['value'] == {'changed': False, 'refused': 'shortTimeWork'}, r[0])
    hired1 = r[3]['value']
    l1 = r[4]['value']['applicants']
    check('#22 hired offers stay in BES_U, flagged hired', [a['index'] for a in l1 if a['hired']] == h and len(l1) == len(bes2))
    l2 = r[6]['value']['applicants']
    check('#22 alternative 2 sees them as hired in another alternative',
          all(l2[i]['blocked'] == 'hiredInOtherAlternative' for i in h), [l2[i]['blocked'] for i in h])
    check('#22 marking them in alternative 2 is refused', r[7]['value'] == {'changed': False, 'refused': 'hiredInOtherAlternative'}, r[7])
    hired2 = r[9]['value']
    check('#22 alternative 2 hires only the others', not set(x['index'] for x in hired2) & set(h) and len(hired2) > 0, hired2)
    mu1 = recs(os.path.join(persdat(out2), f'MU2_P{n}.DAT'))
    check('switching back restores alternative 1 staff', sum(1 for x in mu1 if x[0x50] == n and x[0x1b] == 8) >= len(hired1))

    # commit (#23) and return of the offers to the pool (#22): alternative 1 chosen, alternative 2 live
    out3 = os.path.join(WORK, 'g26_3')
    ops = [{'fn': 'switchAlternative', 'args': [2, 1, 2]}, {'fn': 'commitChosenAlternative', 'args': [2]}]
    r = run_driver([{'dir': out2, 'out': out3, 'ops': ops}])[0]
    P3 = persdat(out3)
    live_mu = open(os.path.join(P3, f'MU2_P{n}.DAT'), 'rb').read()
    t1 = open(os.path.join(P3, 'TMP', 'MU2.T1'), 'rb').read()
    check('#23 commit loads the chosen alternative (1) into the live files', r[1]['value'] == {'chosen': 1, 'switched': True} and live_mu == t1)
    bes = recs(os.path.join(P3, 'BES_U2.DAT'))
    check('#22 commit: every offer not hired goes back to the pool (flag 0), hired stay flagged',
          [i for i, x in enumerate(bes) if x[0x33] == 2] == h and all(x[0x33] in (0, 2) for x in bes))
    # period computation (Python reference, rules 2026): pool with returned offers vs the 1997 behaviour
    lost = os.path.join(WORK, 'g26_lost'); shutil.copytree(out3, lost)
    wrecs(os.path.join(persdat(lost), 'BES_U2.DAT'), [bytearray(x[:0x33]) + bytes([1 if x[0x33] == 0 else 2]) + x[0x34:] for x in bes])
    for g in (out3, lost):
        for u in (1, 2, 3): wrecs(os.path.join(persdat(g), f'BEN_U{u}.DAT'), [])
        run_py('pyrun.py', g)
    key = lambda r: bytes(r[4:0x1b]) + bytes(r[0x1c:0x22])        # name, level, wage, LG
    rejected = [key(x) for x in bes if x[0x33] != 2]
    def found(g):
        pool = {key(x) for x in recs(os.path.join(persdat(g), f'A_P{n + 1}.DAT'))}
        return sum(1 for k in rejected if k in pool)
    fa, fb = found(out3), found(lost)
    check('#22 after the period the offers that were not hired are in the labour pool (1997: lost)',
          fa == len(rejected) and fb == 0, f'2026 {fa}, 1997 behaviour {fb}, of {len(rejected)}')
    staff = recs(os.path.join(persdat(out3), f'MU2_P{n + 1}.DAT'))
    names = {bytes(bes2[i][4:20]) for i in h}
    check('#23 the next period has the hires of the chosen alternative', sum(1 for x in staff if bytes(x[4:20]) in names) >= len(h))
    ok = all(c[1] for c in checks)
    print(f'Rule set 2026: {sum(c[1] for c in checks)} of {len(checks)} checks passed')
    return ok


if __name__ == '__main__':
    try:
        st = make_states()
        ok1 = test_1997(st)
        print('\nRule set 2026 checks')
        ok2 = test_2026(st)
        print('\nRESULT:', 'PASS' if ok1 and ok2 else 'FAIL')
    finally:
        if '-k' not in sys.argv: shutil.rmtree(WORK, ignore_errors=True)
        else: print('kept', WORK)
