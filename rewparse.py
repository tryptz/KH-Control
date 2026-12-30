import struct, sys
class P:
    def __init__(s,b):
        s.b=b; s.p=4; s.h=[]
    def u(s,f):
        n=struct.calcsize('>'+f); v=struct.unpack_from('>'+f,s.b,s.p); s.p+=n
        return v[0] if len(v)==1 else v
    def utf(s):
        n=s.u('H'); v=s.b[s.p:s.p+n].decode('utf-8','replace'); s.p+=n; return v
    def new(s,o): s.h.append(o); return len(s.h)-1
    def classdesc(s):
        t=s.u('B')
        if t==0x70: return None
        if t==0x71: return s.h[s.u('i')-0x7e0000]
        if t==0x72:
            d={'k':'class','name':s.utf()}; s.p+=8; s.new(d); d['flags']=s.u('B')
            f=[]
            for _ in range(s.u('H')):
                c=chr(s.u('B')); n=s.utf()
                if c in '[L': s.content()
                f.append((c,n))
            d['fields']=f; s.annot(); d['super']=s.classdesc(); return d
        if t==0x7d:
            d={'k':'proxy','name':'proxy','flags':2,'fields':[]}; s.new(d)
            for _ in range(s.u('i')): s.utf()
            s.annot(); d['super']=s.classdesc(); return d
        raise Exception('cd %x @%d'%(t,s.p))
    def annot(s):
        out=[]
        while True:
            if s.b[s.p]==0x78: s.p+=1; return out
            out.append(s.content())
    def val(s,c):
        m={'B':'b','C':'H','D':'d','F':'f','I':'i','J':'q','S':'h','Z':'?'}
        return s.u(m[c]) if c in m else s.content()
    def content(s):
        t=s.u('B')
        if t==0x70: return None
        if t==0x71: return s.h[s.u('i')-0x7e0000]
        if t==0x74: v=s.utf(); s.new(v); return v
        if t==0x7c:
            n=s.u('q'); v=s.b[s.p:s.p+n].decode('utf-8','replace'); s.p+=n; s.new(v); return v
        if t==0x77: n=s.u('B'); v=s.b[s.p:s.p+n]; s.p+=n; return ('blk',v)
        if t==0x7a: n=s.u('i'); v=s.b[s.p:s.p+n]; s.p+=n; return ('blk',v)
        if t in(0x72,0x7d): s.p-=1; return s.classdesc()
        if t==0x76: d=s.classdesc(); s.new(d); return d
        if t==0x79: s.h=[]; return 'RESET'
        if t==0x7e: d=s.classdesc(); i=s.new(None); v=s.content(); s.h[i]=v; return v
        if t==0x75:
            d=s.classdesc(); i=s.new(None); n=s.u('i'); c=d['name'][1]
            m={'B':'b','C':'H','D':'d','F':'f','I':'i','J':'q','S':'h','Z':'?'}
            if c in m:
                a=struct.unpack_from('>%d%s'%(n,m[c]),s.b,s.p); s.p+=struct.calcsize('>%d%s'%(n,m[c]))
                o={'k':'arr','t':c,'v':a}; s.h[i]=o
            else:
                o={'k':'arr','t':c,'v':[]}; s.h[i]=o
                for _ in range(n): o['v'].append(s.content())
            return o
        if t==0x73:
            d=s.classdesc(); o={'k':'obj','cls':d['name'],'f':{},'a':[]}; s.new(o)
            ch=[]; x=d
            while x: ch.append(x); x=x['super']
            for x in reversed(ch):
                if x['flags']&2:
                    for c,n in x['fields']: o['f'][n]=s.val(c)
                    if x['flags']&1: o['a']+=s.annot()
                elif x['flags']&4: o['a']+=s.annot()
            return o
        raise Exception('tc %x @%d'%(t,s.p))
def load(fn):
    p=P(open(fn,'rb').read()); out=[]
    while p.p<len(p.b):
        try: out.append(p.content())
        except Exception as e: out.append(('ERR',str(e),p.p,len(p.b))); break
    return out
