"""Read-only reader for Path of Exile 2's packed game files (Bundles2). Never writes to the game folder.

Unpacking needs an Oodle file (oo2core_*_win64.dll). It is looked for in this folder and in the installed Steam games.
schema.json (column names) is from github.com/poe-tool-dev/dat-schema (MIT licence), release "latest", file schema.min.json."""
import ctypes,struct,os,json,glob,re,winreg
HERE=os.path.dirname(os.path.abspath(__file__))
class Problem(Exception):
    """Something the user has to know, in plain words."""
def libraries():
    try: root=winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam'),'SteamPath')[0]
    except OSError: raise Problem('Steam was not found on this PC')
    f=os.path.join(root,'steamapps','libraryfolders.vdf')
    more=re.findall(r'"path"\s+"([^"]+)"',open(f,encoding='utf8').read()) if os.path.exists(f) else []
    return list(dict.fromkeys(os.path.normpath(p.replace('\\\\','\\')) for p in [root]+more))
def game():
    """The game folder and what Steam says about it."""
    for l in libraries():
        f=os.path.join(l,'steamapps','appmanifest_2694490.acf')
        if os.path.exists(f):
            a=dict(re.findall(r'"(\w+)"\s+"([^"]*)"',open(f,encoding='utf8').read()))
            return os.path.join(l,'steamapps','common',a['installdir']),a
    raise Problem('Path of Exile 2 was not found in Steam')
_d=None
def oodle():
    global _d
    if _d: return
    for where in [HERE]+[os.path.join(l,'steamapps','common',*['*']*n) for n in range(1,5) for l in libraries()]:
        for f in glob.glob(os.path.join(where,'oo2core_*_win64.dll')):
            try: _d=ctypes.WinDLL(f).OodleLZ_Decompress
            except (OSError,AttributeError): continue
            _d.restype=ctypes.c_int64; _d.argtypes=[ctypes.c_char_p,ctypes.c_int64,ctypes.c_void_p,ctypes.c_int64]+[ctypes.c_int]*3+[ctypes.c_void_p,ctypes.c_int64]+[ctypes.c_void_p]*3+[ctypes.c_int64,ctypes.c_int]
            return
    raise Problem('no installed game has the file that unpacks the game data (oo2core_*_win64.dll; For Honor has one)')
def unpack(b,start=0,end=None):
    oodle(); n,g=struct.unpack_from('<II',b,36); total=struct.unpack_from('<Q',b,20)[0]
    sz=struct.unpack_from(f'<{n}I',b,60); pos=60+4*n; end=total if end is None else end; out=[]
    for i,s in enumerate(sz):
        if (i+1)*g>start and i*g<end:
            want=min(g,total-i*g); buf=ctypes.create_string_buffer(want+64)
            r=_d(b[pos:pos+s],s,buf,want,1,0,0,None,0,None,None,None,0,3)
            if r!=want: raise ValueError(f'block {i}: {r} of {want}')
            out.append(buf.raw[:want])
        pos+=s
    first=start//g*g; return b''.join(out)[start-first:end-first]
def mm(k,seed=0x1337b33f):
    M=0xc6a4a7935bd1e995;A=(1<<64)-1;h=seed^(len(k)*M&A)
    for i in range(0,len(k)//8*8,8):
        x=int.from_bytes(k[i:i+8],'little')*M&A; x^=x>>47; h=((h^(x*M&A))*M)&A
    t=k[len(k)//8*8:]
    if t: h=((h^int.from_bytes(t,'little'))*M)&A
    h^=h>>47; h=h*M&A; return h^(h>>47)
class Index:
    def __init__(s,folder=None):
        s.G=os.path.join(folder or game()[0],'Bundles2'); d=unpack(open(os.path.join(s.G,'_.index.bin'),'rb').read()); p=4; s.b=[]
        for _ in range(struct.unpack_from('<I',d)[0]):
            l=struct.unpack_from('<I',d,p)[0]; s.b.append(d[p+4:p+4+l].decode()); p+=8+l
        n=struct.unpack_from('<I',d,p)[0]; p+=4
        s.f={h:(b,o,z) for h,b,o,z in struct.iter_unpack('<QIII',d[p:p+20*n])}; p+=20*n
        n=struct.unpack_from('<I',d,p)[0]; p+=4; s.reps=list(struct.iter_unpack('<QIII',d[p:p+20*n])); s.pr=unpack(d[p+20*n:])
    def paths(s):
        for h,o,z,r in s.reps:
            d=s.pr[o:o+z];p=0;base=False;B=[]
            while p+4<=len(d):
                i=struct.unpack_from('<I',d,p)[0];p+=4
                if i==0:
                    base=not base
                    if base:B=[]
                    continue
                e=d.index(b'\0',p);t=d[p:e];p=e+1
                if i<=len(B): t=B[i-1]+t
                if base:B.append(t)
                else: yield t.decode('utf8','replace')
    def read(s,path):
        b,o,z=s.f[mm(path.lower().encode())]
        return unpack(open(os.path.join(s.G,s.b[b].replace('/','\\')+'.bundle.bin'),'rb').read(),o,o+z)
T={}; misfits=set()   # misfits: tables whose real row width differs from the schema
def use_schema(text):
    T.clear(); misfits.clear(); T.update({t['name'].lower():t for t in json.loads(text)['tables'] if t.get('validFor',3)&2})
SZ=dict(bool=1,string=8,i16=2,u16=2,i32=4,u32=4,f32=4,enumrow=4,row=8,foreignrow=16)
def width(c): return 16 if c['array'] else SZ[c['type']]*(2 if c.get('interval') else 1)
class Dat:
    def __init__(s,I,name):
        s.name=name; s.raw=I.read(f'data/balance/{name}.datc64'); s.n=struct.unpack_from('<I',s.raw)[0]
        m=s.raw.index(b'\xbb'*8,4); 
        while s.n and (m-4)%s.n: m=s.raw.index(b'\xbb'*8,m+1)
        s.w=(m-4)//s.n if s.n else 0; s.v=s.raw[m:]; t=T.get(name); s.cols=[];o=0
        for i,c in enumerate(t['columns'] if t else []): s.cols.append((c['name'] or f'_{i}@{o}',c,o)); o+=width(c)
        s.sw=o
        if s.n and s.w!=s.sw: misfits.add(name)
    def st(s,o):
        e=s.v.find(b'\0\0\0\0',o)
        while (e-o)%2: e=s.v.find(b'\0\0\0\0',e+1)
        return s.v[o:e].decode('utf-16le','replace')
    def one(s,b,o,t):
        if t=='string': return s.st(struct.unpack_from('<Q',b,o)[0])
        if t in('row','foreignrow'): x=struct.unpack_from('<Q',b,o)[0]; return None if x==0xfefefefefefefefe else x
        return struct.unpack_from({'bool':'<?','i16':'<h','u16':'<H','i32':'<i','u32':'<I','f32':'<f','enumrow':'<i'}[t],b,o)[0]
    def get(s,i,c,o):
        b=s.raw;o+=4+i*s.w;t=c['type']
        if c['array']:
            n,p=struct.unpack_from('<QQ',b,o)
            return [s.one(s.v,p+k*SZ[t],t) for k in range(n)] if t in SZ and n<5000 else []
        if c.get('interval'): return [s.one(b,o,t),s.one(b,o+SZ[t],t)]
        return s.one(b,o,t)
    def rows(s,only=None):
        cs=[(n,c,o) for n,c,o in s.cols if o+width(c)<=s.w and (not only or n in only)]
        return [{n:s.get(i,c,o) for n,c,o in cs} for i in range(s.n)]
