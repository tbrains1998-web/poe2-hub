"""Builds monsters.js from the game files on this PC. hub.ps1 runs this every time the hub opens.

From the game: names, speed, damage, life, attack time, tags, skills, who can be a spectre, which bosses have a tamed form, spawn places.
From the sites (sites.json, only a backup; seed/ holds the copy a new user starts with): monsters placed by hand in a map (the tables do not list those) and extra places.
Spirit: the game's experience number put in the formula players tested for 1.0.0 (Path of Building pull request 3133).

A result is only kept when it looks right next to the last good list. Otherwise the old list stays and status.js tells the page why.
"""
import re,json,math,collections,sys,os,time,html,urllib.request,traceback,statistics
import gamefiles
from gamefiles import Index,Dat,Problem,HERE
HUB=os.path.dirname(HERE); SCHEMA_URL='https://github.com/poe-tool-dev/dat-schema/releases/download/latest/schema.min.json'
def read(name): return open(os.path.join(HERE,name),encoding='utf8').read()
def first_good(paths,parse):
    """The first file that can be read: the working copy, else the one in seed/."""
    for p in paths:
        try: return parse(open(p,encoding='utf8').read())
        except (OSError,ValueError,IndexError): print('could not read',p)
    raise Problem('files of the hub are missing. Download the hub again')
def good(p):
    try: return bool(json.loads(open(p,encoding='utf8').read().split('=',1)[1].rstrip(';\n')))
    except (OSError,ValueError,IndexError): return False
def write(path,text):
    """Swap the file in one go, so the page never sees half a file."""
    with open(path+'.new','w',encoding='utf8') as f: f.write(text)
    os.replace(path+'.new',path)
def fetch(url): return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read().decode('utf8')

def refresh_sites(X):
    """Once a day, until all three worked: read the wiki lists and the poe2db boss list again. A page that fails or looks wrong leaves the saved copy as it is."""
    if time.time()-X.get('checked',0)<86400: return
    ok=True
    text=lambda x:re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',x))).strip()
    def wiki(page):
        rows=[re.findall(r'(?s)<t[dh][^>]*>(.*?)</t[dh]>',r) for r in re.findall(r'(?s)<tr.*?</tr>',fetch('https://poe2spectrewiki.com/'+page+'/'))[1:]]
        return sorted({text(r[0]) for r in rows if r})
    def bosses():
        b=fetch('https://poe2db.tw/us/Beast'); b=b[b.index('id="UniqueBeastlist"'):]; b=b[:b.index('</table>')]; where={}; no=[]
        for tr in re.findall(r'(?s)<tr>(.*?)</tr>',b):
            td=re.findall(r'(?s)<td>(.*?)</td>',tr)
            if len(td)<4: continue
            n=text(td[1]); w=[re.sub(r'^(ACT \d+|MAPS?) | Level \d+.*','',text(x)).strip() for x in re.sub(r'<br ?/?>','|',td[0]).split('|')]
            where[n]=[x for x in w if x and not re.match(r'(ACT \d+|MAPS?|Level \d+.*)$',x) and x.lower()!=n.lower()]
            if 'untameable' in text(td[2]).lower(): no.append(n)
        return where,no
    for key,get in [('spectres',lambda:wiki('all-spectres-cost-type-and-locations')),('beasts',lambda:wiki('all-beasts-type-and-locations')),('bosses',bosses)]:
        try: new=get()
        except Exception as e: print('kept the saved',key,'-',e); ok=False; continue
        names=new[0] if key=='bosses' else new
        placed=lambda b:sum(map(bool,b.values()))
        if not names or len(set(names)&set(X[key]))<(.8 if key=='bosses' else .95)*len(X[key]) or key=='bosses' and (placed(names)<.8*placed(X[key]) or X['untameable'] and not new[1]): print('kept the saved',key,'- the page looks different'); ok=False; continue
        X[key]=names
        if key=='bosses': X['untameable']=new[1]
    if ok: X['checked']=int(time.time())
    if not(X['spectres'] and X['beasts']): raise Problem('the first start needs the Spectre Wiki, and it could not be read')
    write(os.path.join(HERE,'sites.json'),json.dumps(X,ensure_ascii=False,indent=0))

def boss_mark(mv,over):
    """The column that marks bosses has no public name yet and moves when columns are added. It is the other yes/no column
    that is set for nearly all monsters with a boss bar, for the tamed forms of bosses, and for almost nothing else."""
    bar=[r for r in mv if r['BossHealthBar']]; rest=[r for r in mv if not r['BossHealthBar']]
    forms=[mv[t] for m,t in over.items() if t is not None and mv[m]['BossHealthBar']]
    fit=[c for c in mv[0] if c!='BossHealthBar' and isinstance(mv[0][c],bool) and sum(r[c] for r in bar)>.9*len(bar)
         and sum(r[c] for r in forms)>.8*len(forms) and sum(r[c] for r in rest)<.1*len(rest)]
    if len(fit)!=1: raise ValueError(f'boss column: {fit}')
    return fit[0]

def build(I,X):
    mv=Dat(I,'monstervarieties').rows(); tags=[t['Id'] for t in Dat(I,'tags').rows({'Id'})]
    stat=[r['Id'] for r in Dat(I,'stats').rows({'Id'})].index('stance_movement_speed_+%_final')
    md=Dat(I,'mods'); sc=[c[0] for c in md.cols if re.fullmatch(r'Stat\d',c[0])]
    stance={i:m[s+'Value'] for i,m in enumerate(md.rows(set(sc)|{s+'Value' for s in sc})) for s in sc if m[s]==stat}
    cats=[c['Name'] for c in Dat(I,'monstercategories').rows({'Name'})]
    beast=lambda r:r['MonsterCategory'] is not None and cats[r['MonsterCategory']]=='Beast'   # the type the game shows; the "beast" tag also covers undead animals
    effect=[r['ActiveSkill'] for r in Dat(I,'grantedeffects').rows({'ActiveSkill'})]; skill=Dat(I,'activeskills').rows({'Id','DisplayedName','ActiveSkillTypes'})
    shot=[r['Id'] for r in Dat(I,'activeskilltype').rows({'Id'})].index('Projectile'); items=[r['Name'] for r in Dat(I,'itemclasses').rows({'Name'})]
    def uses(r):
        """Weapons and named skills, and whether any skill besides the basic attack fires a projectile."""
        sk=[skill[effect[g]] for g in r['GrantedEffects'] if effect[g] is not None]
        hand=[items[r[h]].replace('staves','staff').replace('Staves','Staff').removesuffix('s') for h in('MainHand_ItemClass','OffHand_ItemClass') if r[h] is not None]
        x=[h for h in hand if h and h!='Quiver']+[a['DisplayedName'] for a in sk if a['DisplayedName'] not in('','???','Basic Attack','Table Charge')]
        return list(dict.fromkeys(x)),any(shot in a['ActiveSkillTypes'] for a in sk if a['Id']!='melee')
    over={o['Monster']:o['Spectre'] for o in Dat(I,'spectreoverrides').rows()}
    BAD=re.compile(r'DNT|UNUSED|Hideout|Ziggurat Refuge|\(Lite\)|^NULL$|^$',re.I); BADMON=re.compile(r'DNT|UNUSED|^$',re.I)
    area=[None if BAD.search(a['Name']) else a['Name'] for a in Dat(I,'worldareas').rows({'Name'})]
    packs=Dat(I,'monsterpacks').rows({'WorldAreas','AdditionalMonsters','BossMonsters'}); where=collections.defaultdict(list); spawns=set()
    def put(m,ws):
        if m is not None:
            for w in ws:
                if w is not None and area[w]: spawns.add(m); where[m].append(area[w])
    for e in Dat(I,'monsterpackentries').rows({'MonsterPacksKey','MonsterVarietiesKey'}): put(e['MonsterVarietiesKey'],packs[e['MonsterPacksKey']]['WorldAreas'])
    for p in packs:
        for m in p['AdditionalMonsters']+p['BossMonsters']: put(m,p['WorldAreas'])
    for i,a in enumerate(Dat(I,'worldareas').rows({'Bosses_MonsterVarietiesKeys','Monsters_MonsterVarietiesKeys'})):
        for m in a['Bosses_MonsterVarietiesKeys']+a['Monsters_MonsterVarietiesKeys']: put(m,[i])
    norm=lambda x:re.sub(r'[^a-z]','',x.lower().replace('scavanger','scavenger').replace('arbalist','arbalest'))
    names={norm(r['Name']) for r in mv}
    def look(L):
        out=set()
        for n in L:
            for p in (['Chameleon Drake','River Drake'] if n=='Chameleon/River Drake' else [n]):
                k=norm(p); c=[k] if k in names else [a for a in names if a and k.startswith(a)]
                if c: out.add(max(c,key=len))
        return out
    WS,WB=look(X['spectres']),look(X['beasts'])
    SUMMON=re.compile('PlayerSummoned|Player$|Clone|Totem|SummonedSpecific|Familiar')
    COPY=re.compile('Boss|Minion|Summon(?!er)|RARE|Rare|LANDMARK|Landmark|Quest|Companion|Unique|SIEGE|Ally|Conq|Strongbox')
    def spirit(x):
        cut=math.floor(35*min(1,max(0,(180-x)/80))+1e-9)
        return math.floor(50*(x/100)**.75*(1-cut/100)+1e-9)
    tame=lambda x:round(math.floor(math.sqrt(x/100)*100+1e-9)/100*30,2)
    def places(r):
        i=r['Id']; g=where[r['i']]+X['places'].get(i.strip(),X['places'].get(i,[]))+[re.sub(r' \((Act \d+|Map|Interlude.*?)\)$','',w) for w in X['places2'].get(i,[])]
        w=[x for x in dict.fromkeys(g) if not BAD.search(x) and x!='Found in Maps']
        return w+(['Found in Maps'] if 'Found in Maps' in g else [])
    def make(r,src=()):
        t=[tags[k] for k in r['Tags']]; b=r['MovementSpeed']
        v=sorted({b}|{round(b*(1+x/100)) for m in r['Mods2'] if m in stance for x in stance[m]})
        x,p=uses(r)
        return dict(x=x,p=int(p),n=r['Name'],k=r['Id'].split('/')[-1].strip().strip('_'),h=X['href'].get(r['Name'],'/us/'+r['Name'].replace(' ','_')),v=v,still='monster_barely_moves' in t,
          d=r['DamageMultiplier'],l=r['LifeMultiplier'],t=r['AttackSpeed']/1000,c=spirit(r['ExperienceMultiplier']),b=tame(r['ExperienceMultiplier']),
          s=[x for x in('melee','ranged','caster') if x in t],e=[x for x in('physical','fire','cold','lightning','chaos') if x+'_affinity' in t],
          w=list(dict.fromkeys(places(r)+[p for q in src for p in places(q)])),a=sorted({q['Name'] for q in src}-{r['Name']}))
    def merge(L):
        g={}
        for r in L:
            k=json.dumps([r.get(x) for x in('n','v','d','l','t','c','s','e','still','x','p','boss','note','wiki')])
            if k in g: m=g[k]; m['w']=list(dict.fromkeys(m['w']+r['w'])); m['a']=sorted({*m['a'],*r['a']})
            else: g[k]=r
        for r in g.values():
            if 'Found in Maps' in r['w']: r['w'].remove('Found in Maps'); r['w'].append('Found in Maps')
        return list(g.values())
    def plain(L):
        """Leave out helper, quest and summoned copies when the normal monster is there too."""
        good={r['n'] for r in L if not COPY.search(r['k'].replace('NoSummon',''))}
        return [r for r in L if r['n'] not in good or r['real'] or not COPY.search(r['k'].replace('NoSummon',''))]
    for i,r in enumerate(mv): r['i']=i
    mark=boss_mark(mv,over); boss=lambda r:r[mark] or r['BossHealthBar']
    bossnames={r['Name'] for r in mv if boss(r)}
    # Spectres
    src=collections.defaultdict(list)
    for r in mv:
        if r['NotSpectre'] or boss(r) or BADMON.search(r['Name']) or SUMMON.search(r['Id'].split('/')[-1]): continue
        t=over.get(r['i'],r['i'])
        if t is not None and not boss(mv[t]) and not mv[t]['NotSpectre'] and not BADMON.search(mv[t]['Name']): src[t].append(r)
    S=[]
    for t,L in src.items():
        m=mv[t]; on=any(norm(q['Name']) in WS|WB for q in L+[m]); real=any(q['i'] in spawns for q in L)
        if not(on or real): continue
        r=make(m,[q for q in L if q['i']!=t]); r['wiki']=on; r['real']=real; r['beast']=beast(m)
        if r['n'] in bossnames: r['note']='a stronger version with this name is a boss'
        S.append(r)
    S=plain(S)
    # Normal beasts need the same mark as spectres: patches 0.3.1 and 0.4.0 blocked Bloodthief Queen and Frozen Mandibles from both, and the game marks both.
    B=[dict(r,boss=0,w=list(r['w']),a=list(r['a'])) for r in S if r['beast']]
    form=collections.defaultdict(list)
    for m,t in over.items():
        if t is not None and boss(mv[m]) and beast(mv[t]): form[t].append(mv[m])
    cannot=set(X['untameable'])-{'The Vermin Lord'}   # tameable since 1.0.0, says the official patch note
    for t,L in form.items():
        q=make(mv[t],L); site=[n for n in {x['Name'] for x in L} if n in cannot]; q['w']+= [w for x in sorted({x['Name'] for x in L}|{mv[t]['Name']}) for w in X['bosses'].get(x,[]) if w not in q['w']]
        q.update(boss=1,wiki=True,real=True,beast=True,note='poe2db: '+', '.join(sorted(site))+" can't be tamed" if site else ''); B.append(q)
    S,B=merge(S),merge(B)
    assert not {r['n'] for r in S}&{r['n'] for r in B if r['boss']},'a boss is in the spectre list'
    for r in S+B: r.pop('real'); r.pop('beast'); r['wiki']=int(r['wiki'])
    return S,B

def odd(new,old):
    """Compare with the last good list. In a shifted column the values have nothing to do with the old ones. After a balance
    patch they are different, but a strong monster is still a strong monster, so numbers are compared by how well they follow the old ones."""
    for name,n,o in zip(('spectres','beasts'),new,old):
        if not .8*len(o)<=len(n)<=2*len(o): return f'{name}: {len(o)} before, {len(n)} now'
        have={(r['k'],r['n']):r for r in n}; same=[(r,have[r['k'],r['n']]) for r in o if (r['k'],r['n']) in have]
        if len(same)<.7*len(o): return f'{name}: only {len(same)} of {len(o)} are still there'
        num={f:[[max(r[f]) if f=='v' else r[f] for r in side] for side in zip(*same)] for f in 'vdltc'}
        def follows(f,g):
            try: return statistics.correlation(num[f][0],num[g][1])
            except statistics.StatisticsError: return 0
        for f in num:
            k=follows(f,f); size=statistics.median(num[f][1])/statistics.median(num[f][0])
            if k<.6 or not 1/3<size<3: return f'{name}: "{f}" does not follow the old values ({k:.2f}, size x{size:.2f})'
            for g in num:
                if follows(g,f)>k+.02: return f'{name}: "{f}" looks like the old "{g}"'
        for f in 'sexp':
            k=sum(a[f]==b[f] for a,b in same)
            if k<.85*len(same): return f'{name}: "{f}" changed for {len(same)-k} of {len(same)}'
        k=sum(not a['w'] or bool({*a['w']}&{*b['w']}) for a,b in same)   # a new league adds places, so one shared place is enough
        if k<.6*len(same): return f'{name}: {len(same)-k} of {len(same)} lost all their places'

def make_lists(old):
    """Use the saved table layout. When it does not fit the new game files, get the newest one. A layout from the last two weeks
    is checked against the newest one each day first, because the first version after a new league can still have mistakes."""
    saved=os.path.join(HERE,'schema.json'); X=first_good([os.path.join(HERE,'sites.json'),os.path.join(HERE,'seed','sites.json')],json.loads); X['checked']=0 if '--now' in sys.argv else X.get('checked',0); due=time.time()-X.get('checked',0)>=86400
    refresh_sites(X); I=Index(); order=['saved','newest']
    if due and os.path.exists(saved) and time.time()-X.get('layout',0)<14*86400: order.reverse()
    try: have=read('schema.json')
    except (OSError,ValueError): have=''
    for source in order:
        try:
            text=have if source=='saved' else fetch(SCHEMA_URL)
            gamefiles.use_schema(text); lists=build(I,X); bad=odd(lists,old)
            if gamefiles.misfits: bad=f'other row width in {sorted(gamefiles.misfits)}'
            if bad: raise ValueError(bad)
        except Exception as e: print(f'{source} layout: {type(e).__name__}: {e}'); continue
        if text!=have:
            X['layout']=int(time.time()); write(saved,text); write(os.path.join(HERE,'sites.json'),json.dumps(X,ensure_ascii=False,indent=0))
        return lists
    raise Problem('the new game files have a layout that is not known yet. The hub tries again every time you open it. If this lasts longer than two weeks, the hub itself needs a fix')

def main():
    out=os.path.join(HUB,'monsters.js'); old={}; error=''
    try:
        old=first_good([out,os.path.join(HERE,'seed','monsters.js')],lambda t:json.loads(t.split('=',1)[1].rstrip(';\n')))
        if not os.path.exists(out): write(out,'window.MONSTERS='+json.dumps(old,ensure_ascii=False,separators=(',',':'))+';\n')
        folder,steam=gamefiles.game()
        if steam['StateFlags']!='4': raise Problem('Steam has an update for the game that is not finished')
        S,B=make_lists((old['spectres'],old['beasts']))
        if (S,B)!=(old['spectres'],old['beasts']) or old.get('build')!=steam['buildid'] or not good(out):
            old=dict(build=steam['buildid'],date=time.strftime('%Y-%m-%d %H:%M',time.localtime(int(steam['LastUpdated']))),made=time.strftime('%Y-%m-%d %H:%M:%S'),spectres=S,beasts=B)
            write(out,'window.MONSTERS='+json.dumps(old,ensure_ascii=False,separators=(',',':'))+';\n')
        print('spectres',len(S),'beasts',len(B),'bosses',sum(r['boss'] for r in B))
    except Problem as e: error=str(e)
    except Exception: error='something went wrong, see update/log.txt'; traceback.print_exc(file=sys.stdout)
    if error: print('NOT UPDATED:',error)
    write(os.path.join(HUB,'status.js'),'window.STATUS='+json.dumps(dict(made=old.get('made',''),error=error))+';\n')
    return error
if __name__=='__main__': sys.exit(1 if main() else 0)
