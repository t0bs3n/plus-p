"""Rule set 2026 test: random games under rules 1997 and 2026 side by side (Python port only).

usage: python3 -I test_rules2026.py [GAMES_PER_BASE] [PERIODS]      (defaults 6 and 6)

For each base game (the test game run/base and the four-company game /tmp/g4) and seed, two copies
are made: A with {"rules": 1997} and B with {"rules": 2026} in _plusp.json. Each period both get the
same random decisions (fuzz.mutate_all with a Random seeded per game and period) and one period is
run with pyrun.run. Exceptions are counted. Afterwards it prints, per fix of ref/RULES2026.md,
evidence that the 2026 path is active, and the average shift of profit, sales and cash."""
import sys, os, json, shutil, struct, random, tempfile, traceback, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import r48, pyrun
from fuzz import mutate_all

S = os.path.dirname(HERE)
BASES = [os.path.join(S, 'run', 'base'), '/tmp/g4']
RS = 0xcbf


def ci(d, *parts):
    """case-insensitive path below d (DOS 8.3 names in the game directories)"""
    p = d
    for part in parts:
        if not os.path.isdir(p): return None
        names = {x.lower(): x for x in os.listdir(p)}
        if part.lower() not in names: return None
        p = os.path.join(p, names[part.lower()])
    return p


def ensure_g4():
    if os.path.isdir('/tmp/g4'): return
    import pynew
    pynew.new_game('/tmp/g4', 4, 1, 1, 1)
    pyrun.run('/tmp/g4')


def ncomp(d):
    n = 0
    while ci(d, 'ARBDAT', f'u_{n + 1}_temp.dat'): n += 1
    return n


def final_rec(d, u):
    """the unchanged copy of company u's final record (5th record of u_<u>_temp.dat)"""
    data = open(ci(d, 'ARBDAT', f'u_{u}_temp.dat'), 'rb').read()
    k = 4 if len(data) >= 5 * RS else 0
    return data[k * RS:(k + 1) * RS]


def rr(rec, off): return float(r48.from_bytes(rec[off:off + 6]))
def rl(rec, off): return struct.unpack_from('<i', rec, off)[0]
def rw(rec, off): return struct.unpack_from('<h', rec, off)[0]


def text(p):
    return open(p, 'rb').read().decode('cp437') if p and os.path.exists(p) else ''


def num_after(line):
    m = re.findall(r'-?\d+(?:\.\d+)?', line)
    return [float(x) for x in m]


def snapshot(d):
    """everything the evidence needs, read after a period"""
    n = ncomp(d)
    snap = {'n': n, 'rec': {}, 'ber': {}, 'wfile': {}, 'img4': {}}
    for u in range(1, n + 1):
        snap['rec'][u] = final_rec(d, u)
        snap['ber'][u] = text(ci(d, 'ARBDAT', f'ber_{u}.txt'))
        wf = ci(d, 'ARBDAT', 'KONTROLL', f'wfile{u}')
        snap['wfile'][u] = open(wf, 'rb').read() if wf else b''
    img = ci(d, 'ARBDAT', 'img.dat')
    data = open(img, 'rb').read() if img else b''
    for u in range(1, n + 1):
        snap['img4'][u] = data[(u - 1) * 401 + 4] if len(data) >= u * 401 else 0
    snap['abs'] = text(ci(d, 'ARBDAT', 'KONTROLL', 'abskontr.pas'))
    # newest applicant pool
    pd = ci(d, 'ARBDAT', 'PERSDAT')
    best = -1; names = []
    for x in os.listdir(pd):
        mm = re.match(r'A_P(\d+)\.DAT$', x.upper())
        if mm and int(mm.group(1)) > best:
            best = int(mm.group(1)); fp = os.path.join(pd, x)
    if best >= 0:
        data = open(fp, 'rb').read()
        for i in range(len(data) // 95):
            r = data[i * 95:(i + 1) * 95]
            names.append(bytes(r[5:5 + r[4]]))
    snap['pool_names'] = names
    return snap


def run_pair(base, seed, periods, stats):
    tmp = tempfile.mkdtemp(prefix=f'r26_{seed}_')
    dirs = {}
    for rules in (1997, 2026):
        d = os.path.join(tmp, str(rules))
        shutil.copytree(base, d)
        json.dump({'rules': rules}, open(os.path.join(d, '_plusp.json'), 'w'))
        dirs[rules] = d
    prev = {rules: snapshot(dirs[rules]) for rules in dirs}
    hist = {1997: [], 2026: []}
    ok = True
    for k in range(periods):
        for rules, d in dirs.items():
            mutate_all(d, random.Random(seed * 1000 + k))
            try:
                pyrun.run(d)
            except Exception:
                stats['exc'][rules] += 1
                stats['exc_msg'].append(f'{os.path.basename(base)} seed {seed} period {k + 1} rules {rules}: '
                                        + traceback.format_exc().splitlines()[-1])
                ok = False
        if not ok: break
        for rules, d in dirs.items():
            cur = snapshot(d)
            collect(stats[rules], prev[rules], cur)
            hist[rules].append(cur)
            prev[rules] = cur
        stats['periods'] += 1
    if ok:
        for rules in dirs:
            last = hist[rules][-1]
            for u in range(1, last['n'] + 1):
                rec = last['rec'][u]
                stats[rules]['end'].append((rr(rec, 0xbf7), sum(rl(rec, 0x6ae + 4 * p) for p in (1, 2, 3)),
                                            sum(rl(rec, 0x6ae + 4 * p) * rr(rec, 0xa02 + 6 * p) for p in (1, 2, 3)),
                                            rr(rec, 0xbd9), rw(rec, 0xa75), rr(rec, 0xcb3)))
        stats['games'] += 1
    shutil.rmtree(tmp, ignore_errors=True)
    return ok


def new_stats():
    return {'rules': 0, 'wf_recs': 0, 'wf_distinct': 0, 'wf_files_multi': 0, 'wf_files_alldup': 0,
            'aa5_max': -99999, 'img4_set': 0, 'img4_n': 0, 'img4_set_unearned': 0,
            'big_change': 0, 'dpreis_big': [], 'cb9_eq_sum': 0, 'cb9_eq_p3': 0, 'cb9_n': 0,
            'tax_path': 0, 'tax_path_nonzero': 0, 'ek_n': 0, 'ek_match': 0,
            'fp_n': 0, 'fp_match': 0, 'fp_cases': 0, 'promo': 0, 'pool_n': 0, 'pool_distinct': 0,
            'pool_dup_max': 0, 'antikon': [], 'end': []}


def section(ber, start, stop=None):
    i = ber.rfind(start)
    if i < 0: return ''
    j = ber.find(stop, i + len(start)) if stop else -1
    return ber[i:j if j > 0 else None]


def collect(st, prev, cur):
    for u in range(1, cur['n'] + 1):
        rec = cur['rec'][u]; old = prev['rec'].get(u)
        # 1: advertising vintages
        wf = cur['wfile'][u]
        recs = [wf[i:i + 36] for i in range(0, len(wf) - len(wf) % 36, 36)]
        st['wf_recs'] += len(recs); st['wf_distinct'] += len(set(recs))
        if len(recs) > 2:
            st['wf_files_multi'] += 1
            if len(set(recs[:-1])) == 1: st['wf_files_alldup'] += 1
        # 3: R&D mix counter
        for p in (1, 2, 3):
            st['aa5_max'] = max(st['aa5_max'], rw(rec, 0xaa5 + 2 * p))
        # 4: anticyclic flag, and whether it was earned this period (price vs business-cycle direction)
        st['img4_n'] += 1
        if cur['img4'][u]:
            st['img4_set'] += 1
        blk = section(cur['abs'], f'Unternehmen : {u}\r', 'delta4')
        mm = re.search(r'delta_antikon\s*:\s*(-?[\d.]+)', blk)
        if mm:
            st['antikon'].append(float(mm.group(1)))
        # 7: key figure cb9
        if old is not None:
            tot = sum(rl(rec, 0x6ae + 4 * p) * rr(rec, 0xa02 + 6 * p) for p in (1, 2, 3))
            p3 = rl(rec, 0x6ae + 12) * rr(rec, 0xa02 + 18)
            c = rr(rec, 0xcb9)
            if rec[0xcb2] == 0:     # bankrupt: P4_25a9 clears prices and sales after the key figures
                st['cb9_n'] += 1
                if abs(c - tot) <= 0.5: st['cb9_eq_sum'] += 1
                if abs(c - p3) <= 0.5: st['cb9_eq_p3'] += 1
        # 5: price changes of 30 % or more (delta_preis from the control file of this company)
        if old is not None:
            big = False
            for p in (1, 2, 3):
                po = rr(old, 0xa02 + 6 * p); pn = rr(rec, 0xa02 + 6 * p)
                if po != 0 and abs(pn / po - 1) * 100 >= 30: big = True
            if big:
                st['big_change'] += 1
                blk = section(cur['abs'], f'Unternehmen : {u}\r', 'delta4')
                mm = re.search(r'delta_preis\s*:\s*(-?[\d.]+)', blk)
                if mm: st['dpreis_big'].append(float(mm.group(1)))
        # 8: tax path (previous loss > current loss, current loss <= 0, net income <= previous loss)
        if old is not None:
            V0 = rr(old, 0xbdf); V = rr(rec, 0xbdf); J = rr(rec, 0xbf7)
            if V0 > V and V <= 0 and J <= V0:
                st['tax_path'] += 1
                for line in cur['ber'][u].splitlines():
                    if line.strip().startswith('Steuern') and 'Steuern  ' in line and '-' not in line[:6]:
                        v = num_after(line)
                        if v and v[-1] != 0: st['tax_path_nonzero'] += 1
                        break
        # 9: equity, previous-year column = last period's current column
        if old is not None:
            def ek(ber):
                for line in ber.splitlines():
                    if line.startswith('Eigenkapital'):
                        return num_after(line)
                return None
            a = ek(cur['ber'][u]); b = ek(prev['ber'][u])
            if a and b and len(a) >= 2:
                st['ek_n'] += 1
                if abs(a[1] - b[0]) < 0.02: st['ek_match'] += 1
        # 10: early retirement counter vs the list of early retirements
        ber = cur['ber'][u]
        lst = section(ber, 'Es wurden frühpensioniert:', 'Qualifizierung,Inhouse')
        rows = 0
        for line in lst.splitlines()[3:]:
            if '│' in line and 'PNR' not in line: rows += 1
            elif rows and line.strip() == '': break
        mm = re.search(r'Es wurden frühpensioniert\s+:\s+(\d+)', ber)
        if mm:
            st['fp_n'] += 1
            if rows: st['fp_cases'] += 1
            if int(mm.group(1)) == rows: st['fp_match'] += 1
            elif os.environ.get('R26_DEBUG') == str(st['rules']):
                print('    #10 mismatch: company', u, 'counter', mm.group(1), 'list rows', rows)
                print(lst[:1500]); print(ber[ber.find('Es wurden pensioniert  '):][:200])
        # 27: promotion counters
        st['promo'] += sum(rw(rec, 0x9ac + 2 * j) for j in range(6))
    # 12: applicant names
    nm = cur['pool_names']
    st['pool_n'] += len(nm); st['pool_distinct'] += len(set(nm))
    if nm:
        st['pool_dup_max'] = max(st['pool_dup_max'], max(nm.count(x) for x in set(nm)))


def forced_tax_check():
    """#8 needs previous loss carry-forward > 0, current <= 0 and net income <= previous loss, which
    random games practically never reach. Force it for company 2 of the test game just before the
    report step (company 1 gets no carry-forward, so its tax figure is what the stale local holds)."""
    import ref
    from bprt import R
    out = {}
    orig = ref.P.P3_7b94
    def forced(m, *a):
        G = m.G
        U1 = m.at(G.p[0xa768 + 4]); O1 = m.at(G.p[0xa7b8 + 4])
        U2 = m.at(G.p[0xa768 + 8]); O2 = m.at(G.p[0xa7b8 + 8])
        U1.r[0xbdf] = R(0.0); O1.r[0xbdf] = R(0.0)
        U2.r[0xbdf] = R(0.0); O2.r[0xbdf] = R(1e9)
        return orig(m, *a)
    ref.P.P3_7b94 = forced
    try:
        for rules in (1997, 2026):
            tmp = tempfile.mkdtemp(prefix='r26tax_')
            d = os.path.join(tmp, 'g'); shutil.copytree(BASES[0], d)
            json.dump({'rules': rules}, open(os.path.join(d, '_plusp.json'), 'w'))
            pyrun.run(d)
            vals = []
            for u in (1, 2):
                for line in text(ci(d, 'ARBDAT', f'ber_{u}.txt')).splitlines():
                    if line.startswith('    Steuern'):
                        vals.append(num_after(line)[-1]); break
            out[rules] = vals
            shutil.rmtree(tmp, ignore_errors=True)
    finally:
        ref.P.P3_7b94 = orig
    return out


def avg(v): return sum(v) / len(v) if v else 0.0


def report(stats):
    A, B = stats[1997], stats[2026]
    print(f"games completed: {stats['games']}  (periods run per rule set: {stats['periods']})")
    print(f"exceptions: 1997 = {stats['exc'][1997]}, 2026 = {stats['exc'][2026]}")
    for msg in stats['exc_msg'][:10]: print('   ', msg)
    print()
    print('Evidence per fix                                        1997            2026')
    def row(label, a, b): print(f'  {label:<52}{str(a):<16}{b}')
    row('#1 wfile records / distinct', f"{A['wf_recs']}/{A['wf_distinct']}", f"{B['wf_recs']}/{B['wf_distinct']}")
    row('#1 wfiles with >2 vintages: older all identical', f"{A['wf_files_alldup']}/{A['wf_files_multi']}",
        f"{B['wf_files_alldup']}/{B['wf_files_multi']}")
    row('#3 max U.aa5 seen (limit 32767)', A['aa5_max'], B['aa5_max'])
    row('#4 img.dat antikon flag set (company-periods)', f"{A['img4_set']}/{A['img4_n']}", f"{B['img4_set']}/{B['img4_n']}")
    row('#4 delta_antikon = +2 (all products bonus) / n', f"{sum(1 for x in A['antikon'] if x > 1.5)}/{len(A['antikon'])}",
        f"{sum(1 for x in B['antikon'] if x > 1.5)}/{len(B['antikon'])}")
    row('#4   mean delta_antikon', f"{avg(A['antikon']):.2f}", f"{avg(B['antikon']):.2f}")
    row('#5 periods with a >=30 % price change', A['big_change'], B['big_change'])
    row('#5   mean delta_preis in those periods', f"{avg(A['dpreis_big']):.2f}", f"{avg(B['dpreis_big']):.2f}")
    row('#7 cb9 = total turnover / = turnover of C only', f"{A['cb9_eq_sum']}/{A['cb9_eq_p3']} of {A['cb9_n']}",
        f"{B['cb9_eq_sum']}/{B['cb9_eq_p3']} of {B['cb9_n']}")
    row('#8 uninitialised-tax path hit / printed tax <> 0', f"{A['tax_path']}/{A['tax_path_nonzero']}",
        f"{B['tax_path']}/{B['tax_path_nonzero']}")
    row('#9 equity "Vorjahr" = last report\'s current column', f"{A['ek_match']}/{A['ek_n']}", f"{B['ek_match']}/{B['ek_n']}")
    row('#10 early-retirement counter = list rows', f"{A['fp_match']}/{A['fp_n']}", f"{B['fp_match']}/{B['fp_n']}")
    row('#10   reports with early retirements', A['fp_cases'], B['fp_cases'])
    row('#12 applicants in newest pool / distinct names', f"{A['pool_n']}/{A['pool_distinct']}", f"{B['pool_n']}/{B['pool_distinct']}")
    row('#12 most frequent name occurs', A['pool_dup_max'], B['pool_dup_max'])
    row('#27 promotions counted (sum U.9ac, all periods)', A['promo'], B['promo'])
    print()
    ea, eb = A['end'], B['end']
    print(f'Balance after the last period (mean per company, {len(ea)} companies)   1997 -> 2026   shift')
    for i, lab in enumerate(['net income (bf7)', 'units sold', 'turnover', 'cash (bd9)', 'image index (a75)',
                             'profit (cb3)']):
        a = avg([x[i] for x in ea]); b = avg([x[i] for x in eb])
        rel = f'{(b - a) / abs(a) * 100:+.1f} %' if a else 'n/a'
        print(f'  {lab:<22}{a:>16,.0f} {b:>16,.0f}   {rel}')


def main():
    games = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    periods = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    ensure_g4()
    stats = {1997: dict(new_stats(), rules=1997), 2026: dict(new_stats(), rules=2026), 'exc': {1997: 0, 2026: 0}, 'exc_msg': [], 'games': 0, 'periods': 0}
    for base in BASES:
        for seed in range(1, games + 1):
            run_pair(base, seed, periods, stats)
            print(f'  {base}: seed {seed} done', flush=True)
    report(stats)
    t = forced_tax_check()
    print()
    print('#8 forced tax path (company 2; company 1 is computed first):')
    for rules in (1997, 2026):
        print(f'  {rules}: Steuern company 1 = {t[rules][0]:,.2f}, company 2 (forced path) = {t[rules][1]:,.2f}')
    return 0 if stats['exc'][2026] == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
