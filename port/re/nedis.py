import sys, struct, capstone
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ne import NE
n=NE(sys.argv[1]); outdir=sys.argv[2]
import os; os.makedirs(outdir,exist_ok=True)
md=capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
ENT=n.entries()
def tdesc(t):
    if t[0]=='movable':
        e=ENT.get(t[1]); return f'seg{e[0]}:{e[1]:04x}' if e else str(t)
    if t[0]=='seg': return f"seg{t[1]}:{t[2]:04x}"
    if t[0]=='imp': return f"{t[1]}.#{t[2]}"
    if t[0]=='impn': return f"{t[1]}.{t[2]}"
    return str(t)
for sg in n.segs:
    if sg['flags']&1 or not sg['data']: continue
    rel=n.reloc_targets(sg)
    data=sg['data']; lines=[]
    off=0
    while off<len(data):
        ins=None
        for i in md.disasm(data[off:off+16], off):
            ins=i; break
        if ins is None:
            lines.append(f"{off:04x}: db {data[off]:02x}"); off+=1; continue
        ann=''
        for o in range(ins.address, ins.address+ins.size):
            if o in rel: ann+=f"  ;R[{o-ins.address}] {tdesc(rel[o][1])} t{rel[o][0]}"
        lines.append(f"{ins.address:04x}: {ins.bytes.hex():<14} {ins.mnemonic} {ins.op_str}{ann}")
        off+=ins.size
    open(f"{outdir}/seg{sg['n']:02d}.asm",'w').write('\n'.join(lines))
print('ok')
