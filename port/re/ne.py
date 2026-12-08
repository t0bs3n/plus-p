import struct, sys
class NE:
    def __init__(s, path):
        d = s.d = open(path,'rb').read()
        ne = s.ne = struct.unpack_from('<H', d, 0x3c)[0]
        h = struct.unpack_from('<2sBBHHIHHHHHHHHHHHHHHHHIHHHHBB', d, ne)
        (s.magic,_,_,s.enttab,s.entlen,_,s.flags,s.autodata,s.heap,s.stack,s.ip,s.cs,s.sp,s.ss,
         s.nseg,s.nmod,s.nrnamesz,s.segtab,s.rsrctab,s.resnametab,s.modreftab,s.imptab,s.nrnametab,
         s.movent,s.align,s.nres,s.os,s.flag2) = h[:28]
        s.shift = s.align or 9
        s.segs=[]
        for i in range(s.nseg):
            off,ln,fl,mn = struct.unpack_from('<HHHH', d, ne+s.segtab+i*8)
            foff = off<<s.shift; ln = ln or 0x10000; mn = mn or 0x10000
            s.segs.append(dict(n=i+1,foff=foff,len=ln,flags=fl,minalloc=mn,data=d[foff:foff+ln] if off else b'',relocs=[]))
        s.mods=[]
        for i in range(s.nmod):
            o=struct.unpack_from('<H',d,ne+s.modreftab+i*2)[0]
            s.mods.append(s.pstr(ne+s.imptab+o))
        for sg in s.segs:
            if sg['flags'] & 0x100 and sg['foff']:
                p = sg['foff']+sg['len']
                n = struct.unpack_from('<H',d,p)[0]; p+=2
                for k in range(n):
                    atype,rtype,off,a,b = struct.unpack_from('<BBHHH',d,p+k*8)
                    sg['relocs'].append((atype,rtype,off,a,b))
    def entries(s):
        d=s.d; p=s.ne+s.enttab; end=p+s.entlen; ords={}; o=1
        while p<end:
            cnt=d[p]; ind=d[p+1]; p+=2
            if cnt==0: break
            for k in range(cnt):
                if ind==0: o+=1; continue
                if ind==0xff:
                    fl,_,seg,off=struct.unpack_from('<BHBH',d,p); p+=6
                else:
                    fl,off=struct.unpack_from('<BH',d,p); p+=3; seg=ind
                ords[o]=(seg,off); o+=1
        return ords
    def pstr(s,o):
        n=s.d[o]; return s.d[o+1:o+1+n].decode('latin1')
    def impname(s,mod,off):
        return s.pstr(s.ne+s.imptab+off)
    def reloc_targets(s, sg):
        """map offset->description, following additive chains"""
        out={}
        for atype,rtype,off,a,b in sg['relocs']:
            kind=rtype&3; additive=rtype&4
            if kind==0: tgt=('seg',a,b) if a!=0xff else ('movable',b)
            elif kind==1: tgt=('imp',s.mods[a-1],b)
            elif kind==2: tgt=('impn',s.mods[a-1],s.impname(a,b))
            else: tgt=('osfix',a,b)
            o=off; seen=0
            while True:
                out[o]=(atype,tgt)
                if additive: break
                nxt=struct.unpack_from('<H',sg['data'],o)[0] if o+2<=len(sg['data']) else 0xffff
                if nxt==0xffff or seen>5000: break
                o=nxt; seen+=1
        return out
if __name__=='__main__':
    n=NE(sys.argv[1])
    print('mods',n.mods,'entry cs:ip',n.cs,hex(n.ip),'autodata',n.autodata)
    for sg in n.segs:
        print(sg['n'],hex(sg['foff']),hex(sg['len']),hex(sg['flags']),'DATA' if sg['flags']&1 else 'CODE',len(sg['relocs']))
