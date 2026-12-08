"""Extract Win16 NE resources: dialogs (with controls), menus, string tables."""
import sys, os, struct, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ne import NE
CLS = {0x80: 'BUTTON', 0x81: 'EDIT', 0x82: 'STATIC', 0x83: 'LISTBOX', 0x84: 'SCROLLBAR', 0x85: 'COMBOBOX'}

def resources(n):
    d = n.d; p = n.ne + n.rsrctab
    shift = struct.unpack_from('<H', d, p)[0]; p += 2
    out = []
    while True:
        tid = struct.unpack_from('<H', d, p)[0]
        if tid == 0: break
        cnt = struct.unpack_from('<H', d, p + 2)[0]; p += 8
        for i in range(cnt):
            off, ln, fl, rid = struct.unpack_from('<HHHH', d, p); p += 12
            name = rid & 0x7fff if rid & 0x8000 else n.pstr(n.ne + n.rsrctab + rid)
            tname = tid & 0x7fff if tid & 0x8000 else n.pstr(n.ne + n.rsrctab + tid)
            out.append((tname, name, d[off << shift:(off << shift) + (ln << shift)]))
    return out

def cstr(b, o):
    e = b.index(b'\0', o); return b[o:e].decode('cp1252'), e + 1

def nameord(b, o):
    if b[o] == 0xff: return struct.unpack_from('<H', b, o + 1)[0], o + 3
    return cstr(b, o)

def dialog(b):
    style, cnt, x, y, cx, cy = struct.unpack_from('<IBHHHH', b, 0); o = 13
    menu, o = nameord(b, o); cls, o = cstr(b, o); cap, o = cstr(b, o)
    font = None
    if style & 0x40:
        pt = struct.unpack_from('<H', b, o)[0]; face, o = cstr(b, o + 2); font = (pt, face)
    items = []
    for i in range(cnt):
        ix, iy, icx, icy, iid, ist = struct.unpack_from('<hhhhHI', b, o); o += 14
        if b[o] & 0x80: c = CLS.get(b[o], hex(b[o])); o += 1
        else: c, o = cstr(b, o)
        if b[o] == 0xff: txt = f'#{struct.unpack_from("<H", b, o + 1)[0]}'; o += 3
        else: txt, o = cstr(b, o)
        extra = b[o]; o += 1 + extra
        items.append(dict(id=iid, cls=c, text=txt, x=ix, y=iy, w=icx, h=icy, style=hex(ist)))
    return dict(caption=cap, cls=cls, menu=menu, x=x, y=y, w=cx, h=cy, font=font, items=items)

def menu(b):
    def rd(o, guard=0):
        res = []
        while o < len(b) and guard < 2000:
            guard += 1
            fl = struct.unpack_from('<H', b, o)[0]; o += 2
            if fl & 0x10:
                txt, o = cstr(b, o); sub, o = rd(o); res.append({'text': txt, 'sub': sub})
            else:
                mid = struct.unpack_from('<H', b, o)[0]; txt, o = cstr(b, o + 2); res.append({'text': txt, 'id': mid})
            if fl & 0x80: break
        return res, o
    return rd(4)[0]

def strings(name, b):
    out = {}; o = 0; base = (name - 1) * 16
    for i in range(16):
        if o >= len(b): break
        ln = b[o]; out[base + i] = b[o + 1:o + 1 + ln].decode('cp1252'); o += 1 + ln
    return {k: v for k, v in out.items() if v}

if __name__ == '__main__':
    n = NE(sys.argv[1]); res = resources(n)
    out = {'dialogs': {}, 'menus': {}, 'strings': {}, 'other': []}
    for t, name, b in res:
        try:
            if t == 5: out['dialogs'][str(name)] = dialog(b)
            elif t == 4: out['menus'][str(name)] = menu(b)
            elif t == 6: out['strings'].update(strings(name, b))
            else: out['other'].append([str(t), str(name), len(b)])
        except Exception as ex:
            out['other'].append([str(t), str(name), len(b), 'ERR ' + str(ex)])
    json.dump(out, open(sys.argv[2], 'w'), indent=1, ensure_ascii=False)
    print(len(out['dialogs']), 'dialogs', len(out['menus']), 'menus', len(out['strings']), 'strings', len(out['other']), 'other')
