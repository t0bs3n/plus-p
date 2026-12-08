import re,glob,collections,sys
cur=None; calls=collections.defaultdict(set); size=collections.Counter()
for f in sorted(glob.glob('re/le1p/seg*.pas.txt')):
    for line in open(f,errors='replace'):
        m=re.match(r'PROC (P\d+_[0-9a-f]+)',line)
        if m: cur=m.group(1); continue
        if cur:
            size[cur]+=1
            for c in re.findall(r'\b(P\d+_[0-9a-f]{4})\(',line): calls[cur].add(c)
            for c in re.findall(r'\bnear_([0-9a-f]{4})\(',line): calls[cur].add(f"P{cur.split('_')[0][1:]}_{c}")
def norm(c):
    if c in size: return c
    s,o=c.split('_'); alt=f"{s}_{int(o,16)-1:04x}"
    return alt if alt in size else c
areas={
 'A1':['P8_9c17'],'A2':['P8_54de'],'A3':['P9_186d','P10_ae3e','P10_adee'],'A4':['P7_02c5','P7_5343','P7_3e34','P7_7d45','P7_9877'],
 'A5':['P5_0220','P6_0216','P4_4c73','P4_6e77','P4_7267','P4_74d4'],'A6':['P4_c7af','P4_78a4','P4_996b','P4_9b81','P4_a4ed','P4_b66e','P4_25a9'],
 'A7':['P3_7b94','P15_30cc','P15_47a1','P1_3115','P2_0720','P2_0a5d','P5_3717','P18_2c51','P20_018b','P20_10fb','P20_0b2b','P2_3d9d','P1_359d']}
done=set(['P18_2164','P20_093f','P2_048c','P20_0a31','P20_1357','P20_008b','P20_0259','P20_04dc','P18_1f27','P9_3ec0','P18_28c9','P18_20b5','P6_3ea5','P20_0002','P20_002c','P20_0056','P18_3ece'])
owner=collections.defaultdict(set)
def walk(p,a,seen):
    p=norm(p)
    if p in seen or p in done: return
    seen.add(p); owner[p].add(a)
    for c in calls[p]:
        if norm(c)=='P8_54de' and a!='A2': continue
        if norm(c)=='P9_186d' and a!='A3': continue
        if norm(c)=='P4_c7af' and a!='A6': continue
        if a=='A6' and norm(c) in [norm(x) for x in areas['A5']]: continue
        walk(c,a,seen)
for a,roots in areas.items():
    seen=set()
    for r in roots: walk(r,a,seen)
tot=collections.Counter()
for p,os_ in sorted(owner.items()):
    if len(os_)>1: print('SHARED',p,size[p],sorted(os_))
for p,os_ in owner.items():
    if len(os_)==1: tot[list(os_)[0]]+=size[p]
print(tot)
for a in areas:
    print(a, ' '.join(sorted(p for p,o in owner.items() if o=={a})))
