"""Data loading/saving and small helpers (segments 18, 20, 9, 6, 2).  Faithful port, see ref/__init__.py."""
from bprt import *
from . import P

# DS globals used here
NU = 0xa551          # byte  : number of companies
PERIOD = 0xa552      # int   : current period
PATH = 0xa56b        # string[255]: data directory ('arbdat\')
U_PTR = 0xa768       # array[1..] of ^Company (current period)
UOLD_PTR = 0xa7b8    # array[1..] of ^Company (previous period)
ALT_SEL = 0xa842     # array[1..20] of int: chosen alternative per company
ENV = 0x9c91         # Environment record (991 bytes), current
ENV_OLD = 0xa070     # Environment record, previous
RS_COMPANY = 0xcbf
RS_ENV = 991

# ---------------------------------------------------------------- UI stubs (no state)
def P6_3ea5(m, ptr_seg, ptr_off, n):
    """send text to a dialog control (SendMessage) - UI only"""
    return 0

def P20_0002(m, *a):  # debug trace helper, disabled in this build
    return 0
def P20_002c(m, *a):
    return 0
def P20_0056(m, *a):
    return 0

def P18_3ece(m, dseg, doff, sseg, soff):
    """StrPCopy: Pascal string -> null-terminated"""
    src = m.at((sseg, soff)).s[0]
    m.at((dseg, doff)).put_bytes(0, src + b'\0')
    return (dseg, doff)

# ---------------------------------------------------------------- I/O error check
def P18_28c9(m, hwnd, show):
    """IOResult with optional message box; returns the error code"""
    code = m.ioresult()
    return code

def P9_3ec0(m, sseg, soff, warn, hwnd):
    """FileExists(name, warn, hwnd): True if the file can be opened and is not empty"""
    return file_exists(m, m.at((sseg, soff)).s[0], warn, hwnd)

def file_exists(m, name, warn=0, hwnd=0):
    name = bytes(name)[:130]
    f = m.local_file()
    m.assign(f, name)
    m.reset(f, 128)
    if m.ioresult() > 0:
        return 0
    if m.eof(f):
        return 0
    m.close(f)
    return 1

# ---------------------------------------------------------------- haupt.dta
def P18_20b5(m):
    G = m.G
    G.setstr(0xa554, 18, b'Planspielleiter')
    G.b[NU] = 20
    G.setstr(PATH, 255, b'arbdat\\')
    for k in range(1, 21): G.w[ALT_SEL + k * 2] = 1
    G.b[0xa567] = 1; G.b[0xa568] = 1
    G.w[PERIOD] = 1
    for k in range(1, 21): G.b[0x56cc + k * 21] = 0

def P18_2164(m, hwnd):
    G = m.G
    if not file_exists(m, b'haupt\\haupt.dta', 1, hwnd):
        P18_20b5(m); return
    m.assign(0x5885, b'haupt\\haupt.dta')
    m.reset(0x5885, 797)
    m.read_rec(0x5885, G, 0x5568)
    G.setstr(0xa554, 18, G.s[0x5568])
    G.w[PERIOD] = G.w[0x56dd]
    G.b[NU] = G.w[0x557b] & 0xff
    G.setstr(PATH, 255, G.s[0x557d])
    G.put_bytes(0xa80c, G.bytes_at(0x567d, 16))
    G.put_bytes(0xa81c, G.bytes_at(0x568d, 40))
    G.put_bytes(0xa844, G.bytes_at(0x56b5, 40))
    G.b[0xa567] = G.b[0x56df]
    G.b[0xa568] = G.b[0x56e0]
    m.close(0x5885)

def P18_1f27(m):
    G = m.G
    G.b[0x56e0] = G.b[0xa568]
    G.b[0x56df] = G.b[0xa567]
    G.setstr(0x5568, 18, G.s[0xa554])
    G.w[0x557b] = G.b[NU]
    G.setstr(0x557d, 255, G.s[PATH])
    G.put_bytes(0x567d, G.bytes_at(0xa80c, 16))
    G.put_bytes(0x568d, G.bytes_at(0xa81c, 40))
    G.put_bytes(0x56b5, G.bytes_at(0xa844, 40))
    G.w[0x56dd] = G.w[PERIOD]
    G.b[0x5905] = 0
    m.assign(0x5885, b'haupt\\haupt.dta')
    m.rewrite(0x5885, 797)
    m.write_rec(0x5885, G, 0x5568)
    m.close(0x5885)

_SCRATCH = 0xfe00   # unused DS area above the stack bottom, for string arguments built in Python
def _tmpstr(m, s):
    m.G.setstr(_SCRATCH, 255, s); return _SCRATCH

# ---------------------------------------------------------------- env.tmp
def _envfile(m):
    return m.G.s[PATH] + b'env.tmp'

def P20_0a31(m, hwnd):
    """write env.tmp (current + previous environment)"""
    G = m.G
    m.assign(0xa44f, _envfile(m))
    if P18_28c9(m, hwnd, 1): return
    m.rewrite(0xa44f, RS_ENV)
    if P18_28c9(m, hwnd, 1): return
    m.write_rec(0xa44f, G, ENV)
    if P18_28c9(m, hwnd, 1): m.close(0xa44f); return
    m.write_rec(0xa44f, G, ENV_OLD)
    if P18_28c9(m, hwnd, 1): m.close(0xa44f); return
    m.close(0xa44f)

def P20_093f(m, hwnd):
    """read env.tmp"""
    G = m.G
    m.assign(0xa44f, _envfile(m))
    if P18_28c9(m, hwnd, 1): return
    m.reset(0xa44f, RS_ENV)
    if P18_28c9(m, hwnd, 1): return
    m.read_rec(0xa44f, G, ENV)
    if P18_28c9(m, hwnd, 1): m.close(0xa44f); return
    m.read_rec(0xa44f, G, ENV_OLD)
    if P18_28c9(m, hwnd, 1): m.close(0xa44f); return
    m.close(0xa44f)

# ---------------------------------------------------------------- company data
def P20_1357(m, hwnd):
    """append each company's chosen decision alternative (u_N_temp.dat) to u_N.udt"""
    G = m.G
    P6_3ea5(m, m.ds_seg, 0x2626, 20)
    for u in range(1, G.b[NU] + 1):
        G.setstr(0x9b91, 255, StrL(u))
        m.assign(0x9a91, G.s[PATH] + b'u_' + G.s[0x9b91] + b'_temp.dat')
        m.reset(0x9a91, RS_COMPANY)
        k = 0
        while True:
            m.read_rec(0x9a91, G, 0x5ad6)
            k += 1
            if G.w[ALT_SEL + u * 2] == k: break
        m.close(0x9a91)
        m.assign(0x9a91, G.s[PATH] + b'u_' + G.s[0x9b91] + b'.udt')
        m.reset(0x9a91, RS_COMPANY)
        m.seek(0x9a91, m.filesize(0x9a91))
        m.write_rec(0x9a91, G, 0x5ad6)
        m.close(0x9a91)

def P20_008b(m, hwnd):
    """allocate the company records (current and previous period)"""
    G = m.G
    n = G.b[NU]
    for u in range(1, n + 1):
        G.p[U_PTR + u * 4] = m.getmem(RS_COMPANY)
    for u in range(1, n + 1):
        G.p[UOLD_PTR + u * 4] = m.getmem(RS_COMPANY)

def P20_0259(m, hwnd):
    """read the last (current) and second-last (previous) company record of every u_N.udt"""
    G = m.G
    P6_3ea5(m, m.ds_seg, 0x25ec, 20)
    for u in range(1, G.b[NU] + 1):
        s = StrL(u)
        m.assign(0x9a91, G.s[PATH] + b'u_' + s + b'.udt')
        if P18_28c9(m, hwnd, 1): return
        m.reset(0x9a91, RS_COMPANY)
        if P18_28c9(m, hwnd, 1): return
        if G.w[PERIOD] > 0:
            m.seek(0x9a91, m.filesize(0x9a91) - 2)
            if P18_28c9(m, hwnd, 1): m.close(0x9a91); return
            m.read_rec(0x9a91, m.at(G.p[UOLD_PTR + u * 4]))
            if P18_28c9(m, hwnd, 1): m.close(0x9a91); return
        m.read_rec(0x9a91, m.at(G.p[U_PTR + u * 4]))
        if P18_28c9(m, hwnd, 1): m.close(0x9a91); return
        m.close(0x9a91)
        if G.w[PERIOD] == 0:
            m.at(G.p[UOLD_PTR + u * 4]).put_bytes(0, m.at(G.p[U_PTR + u * 4]).bytes_at(0, RS_COMPANY))

def P20_04dc(m, hwnd):
    """overwrite the last record of every u_N.udt with the computed company record"""
    G = m.G
    for u in range(1, G.b[NU] + 1):
        s = StrL(u)
        m.assign(0x9a91, G.s[PATH] + b'u_' + s + b'.udt')
        if P18_28c9(m, hwnd, 1): return
        m.reset(0x9a91, RS_COMPANY)
        if P18_28c9(m, hwnd, 1): return
        m.seek(0x9a91, m.filesize(0x9a91) - 1)
        if P18_28c9(m, hwnd, 1): m.close(0x9a91); return
        m.write_rec(0x9a91, m.at(G.p[U_PTR + u * 4]))
        if P18_28c9(m, hwnd, 1): m.close(0x9a91); return
        m.close(0x9a91)

# ---------------------------------------------------------------- report files
def P2_048c(m, nU, period, pseg, poff):
    """delete old ber_N.txt (N=1..20) and start a fresh result report per company"""
    path = m.at((pseg, poff)).s[0]
    for k in range(1, 21):
        name = path + b'ber_' + StrL(k) + b'.txt'
        if file_exists(m, name, 0, 0):
            f = m.local_file(); m.assign(f, name); m.erase(f)
    for k in range(1, nU + 1):
        name = path + b'ber_' + StrL(k) + b'.txt'
        f = m.local_file(); m.assign(f, name); m.rewrite_text(f)
        L = [b'',
             '   ¥╔═════════════════════════════════╗¥'.encode('cp437'),
             '   ¥║ Ergebnisbericht Spielperiode '.encode('cp437') + StrL(period, 2) + ' ║¥'.encode('cp437'),
             '   ¥╟─────────────────────────────────╢¥'.encode('cp437'),
             '   ¥║         ΦUnternehmen '.encode('cp437') + StrL(k, 2) + 'Φ          ║¥'.encode('cp437'),
             '   ¥╚═════════════════════════════════╝¥'.encode('cp437'), b'', b'', b'', b'']
        for line in L:
            m.w_str(f, line); m.w_ln(f)
        m.close(f)

def P15_48d2(m):
    """program start: allocate the 'greenname' statistics record buffer G_43c2 (0x2a84 bytes)"""
    m.G.p[0x43c2] = m.getmem(0x2a84)
