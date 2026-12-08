import re,sys,glob,collections
procs={}; cur=None; body=collections.defaultdict(list)
for f in sorted(glob.glob('re/le1p/seg*.pas.txt')):
    seg=int(re.search(r'seg(\d+)',f).group(1))
    for line in open(f,errors='replace'):
        m=re.match(r'PROC (P\d+_[0-9a-f]+)',line)
        if m: cur=m.group(1); procs[cur]=0; continue
        if cur:
            procs[cur]+=1
            for c in re.findall(r'\b(P\d+_[0-9a-f]{4})\(',line): body[cur].append(c)
            for c in re.findall(r'\bnear_([0-9a-f]{4})\(',line): body[cur].append(f"P{cur.split('_')[0][1:]}_{c}")
root=sys.argv[1]; seen={}; order=[]
def walk(p,d):
    if p in seen: return
    seen[p]=d; order.append((d,p))
    for c in dict.fromkeys(body.get(p,[])):
        # handle inc-bp alias
        if c not in procs:
            s,o=c.split('_'); alt=f"{s}_{int(o,16)-1:04x}"
            if alt in procs: c=alt
        walk(c,d+1)
walk(root,0)
tot=0
for d,p in order:
    n=procs.get(p,0); tot+=n
    if len(sys.argv)<3: print('  '*d+p, n)
print('TOTAL lines',tot,'procs',len(order))
