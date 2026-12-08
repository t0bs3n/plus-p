"""Shared small helpers (UI stubs, fin.dat access, report append, config.pp). Faithful port."""
from bprt import *
from . import P

# ---------------------------------------------------------------- UI (dialog status lines, message boxes): no state
def P1_3ed8(m, u, line, sseg, soff):
    """status text in the 'Neue Periode' dialog"""
    return 0
def P1_3f28(m, k):
    return 0
def P6_3e11(m, sseg, soff):
    return 0
def P9_3dca(m, hwnd, sseg, soff):
    """message box with a text"""
    return 0
def P2_3a73(m, *a):   # debug trace, disabled
    return 0

def P8_01f0(m, *a):
    """'Netzwerk Fehler ... Fortschreibungs-Abbruch' message, then Halt"""
    raise RunError(0, 'Halt after network error message (P8_01f0)')

# ---------------------------------------------------------------- qualification mapping
def P8_11bc(m, sseg, soff, dseg, doff):
    """near helper: map a qualification code 0..10 to 0..5 (codes 5..10 -> 5)"""
    v = m.at((sseg, soff)).b[0]
    d = m.at((dseg, doff))
    if v in (0, 1, 2, 3, 4): d.b[0] = v
    elif 5 <= v <= 10: d.b[0] = 5
    return v

# ---------------------------------------------------------------- fin.dat (statistics, 739-byte records)
def P2_3abd(m, hwnd, k):
    """read fin.dat record k-1 into G_44cc and record nU+k-1 into G_47af"""
    G = m.G
    m.assign(0x4a92, G.s[0xa56b] + b'fin.dat')
    m.reset(0x4a92, 739)
    if m.ioresult() != 0:
        P9_3dca(m, hwnd, 0, 0); return
    m.seek(0x4a92, k - 1)
    m.read_rec(0x4a92, G, 0x44cc)
    m.seek(0x4a92, G.b[0xa551] + k - 1)
    m.read_rec(0x4a92, G, 0x47af)
    m.close(0x4a92)

def P2_3cdf(m, k):
    """write G_44cc to fin.dat record k-1"""
    G = m.G
    m.assign(0x4a92, G.s[0xa56b] + b'fin.dat')
    m.reset(0x4a92, 739)
    m.seek(0x4a92, k - 1)
    m.write_rec(0x4a92, G, 0x44cc)
    m.close(0x4a92)

# ---------------------------------------------------------------- fin\umsA_B.idt (one word per file)
def P1_33a8(m, link, a, b):
    """near: 'a_b' (result written into the caller's frame at bp-0x282, see P1_3427/P1_34c9)"""
    return StrL(a) + b'_' + StrL(b)
def _ums_name(m, a, b):
    return m.G.s[0xa56b] + b'fin\\ums' + StrL(a) + b'_' + StrL(b) + b'.idt'
def P1_3427(m, value, a, b):
    """create fin\\ums<a>_<b>.idt holding one word"""
    f = m.local_file()
    m.assign(f, _ums_name(m, a, b))
    m.rewrite(f, 2)
    tmp = View(bytearray(struct.pack('<H', value & 0xffff)))
    m.write_rec(f, tmp)
    m.close(f)
def P1_34c9(m, pseg, poff, a, b):
    """read the word of fin\\ums<a>_<b>.idt into p^ (create it with 0 if missing)"""
    f = m.local_file()
    m.assign(f, _ums_name(m, a, b))
    m.reset(f, 2)
    if m.ioresult() != 0:
        P1_3427(m, 0, a, b)
        m.at((pseg, poff)).w[0] = 0
        return
    m.read_rec(f, m.at((pseg, poff)))
    m.close(f)

# ---------------------------------------------------------------- sonderz.dat (special payments)
def P5_3840(m, n, hwnd):
    """Real number n (1-based) from sonderz.dat, 0 if the file is missing"""
    G = m.G
    name = G.s[0xa56b] + b'sonderz.dat'
    if not P.file_exists(m, name, 1, hwnd):
        return R(0.0)
    f = m.local_file()
    m.assign(f, name)
    m.reset(f, 6)
    k = 0; res = from_bytes(b'\0' * 6)
    buf = View(bytearray(6))
    while not m.eof(f):
        k += 1
        m.read_rec(f, buf)
        if n == k: res = buf.r[0]
    m.close(f)
    return res

# ---------------------------------------------------------------- append a line to the current company's report
def P2_11f4(m, sseg, soff):
    G = m.G
    text = m.at((sseg, soff)).s[0][:80]
    name = (G.s[0xa56b] + b'BER_' + StrL(G.w[0xa54f]) + b'.TXT')[:80]
    f = m.local_file()
    m.assign(f, name)
    m.append_text(f)
    if m.ioresult() != 0:
        m.rewrite_text(f)
    m.w_str(f, text); m.w_ln(f)
    m.close(f)

# ---------------------------------------------------------------- config.pp
def _cfg_value(line, key):
    s = bytearray(line)
    i = bytes(s).find(key) + 1
    del s[i - 1:i - 1 + len(key)]
    i = bytes(s).find(b'=') + 1
    del s[i - 1:i]
    i = bytes(s).find(b'(*') + 1
    if i: del s[i - 1:i - 1 + len(s)]
    while True:
        i = bytes(s).find(b' ') + 1
        if not i: break
        del s[i - 1:i]
    return bytes(s)

def P1_374e(m, hwnd):
    """read config.pp: FARBE, IMAGEWIRKUNGSGRAD (G_4090), UKUWIRKUNGSGRAD (G_408a), MAXLG (G_4096)"""
    G = m.G
    G.w[0x5a0a] = 1
    G.r[0x408a] = R(1.0); G.r[0x4090] = R(1.0); G.r[0x4096] = R(200.0)
    farbe = 1
    name = GetDir(m) + b'\\config.pp'
    if not P.file_exists(m, name, 1, hwnd):
        G.w[0x5a0a] = 1
        G.r[0x4090] = R(1.0); G.r[0x408a] = R(1.0); G.r[0x4096] = R(200.0)
        return
    f = m.local_file()
    m.assign(f, name)
    m.reset_text(f)
    while not m.eof_text(f):
        line = bytes(UpCase(c) for c in m.read_str(f, 255))
        m.readln(f)
        if line.find(b'FARBE') >= 0:
            v, code = ValL(_cfg_value(line, b'FARBE'))
            farbe = v
            if code != 0: farbe = 1
            G.w[0x5a0a] = farbe
        if line.find(b'IMAGEWIRKUNGSGRAD') >= 0:
            v, code = ValR(_cfg_value(line, b'IMAGEWIRKUNGSGRAD'))
            if code != 0: v = R(1.0)
            G.r[0x4090] = v
        if line.find(b'UKUWIRKUNGSGRAD') >= 0:
            v, code = ValR(_cfg_value(line, b'UKUWIRKUNGSGRAD'))
            if code != 0: v = R(1.0)
            G.r[0x408a] = v
        if line.find(b'MAXLG') >= 0:
            v, code = ValR(_cfg_value(line, b'MAXLG'))
            if code != 0: v = R(200.0)
            G.r[0x4096] = v
    m.close(f)
    if G.r[0x4090] < 0.5 or G.r[0x4090] > 3:
        G.r[0x4090] = R(1.0)
    if G.r[0x408a] < 0.2 or G.r[0x408a] > 3:
        G.r[0x408a] = R(1.0)
