"""Dump the initial machine image of LE1.EXE (DS + code segments) for standalone runs of the port."""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from le1emu import Emu
out = sys.argv[2]; os.makedirs(out, exist_ok=True)
e = Emu(sys.argv[1])
open(os.path.join(out, 'ds.bin'), 'wb').write(e.rbytes(e.ds, 0, 0x10000))
segs = {}
for para, data in e.code_segments().items():
    open(os.path.join(out, f'seg_{para:04x}.bin'), 'wb').write(data); segs[f'{para:04x}'] = len(data)
json.dump({'ds_seg': e.ds, 'heap_next': e.heap_next, 'code_segs': segs, 'segbase': {str(k): v for k, v in e.segbase.items()}}, open(os.path.join(out, 'image.json'), 'w'), indent=1)
print('ds', hex(e.ds), 'heap_next', hex(e.heap_next), len(segs), 'code segs')
