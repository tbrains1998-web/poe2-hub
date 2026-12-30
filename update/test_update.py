"""Pretends the game or a site changed and checks what the updater does. Works in a temporary copy: python -B -X utf8 test_update.py"""
import json,os,shutil,tempfile,time,unittest
from unittest import mock
import gamefiles,update
GOOD=update.read('schema.json')
def layout(change,table='MonsterVarieties'):
    s=json.loads(GOOD); t=next(t for t in s['tables'] if t['name']==table and t.get('validFor',3)&2); change(t['columns']); return json.dumps(s)
drop=lambda name:layout(lambda c:c.remove(next(x for x in c if x['name']==name)))
def renumber(c):
    """Two yes/no columns read as one number: every later unnamed column gets another name."""
    i=next(i for i in range(5,len(c)) if all(x['type']=='bool' and not x['array'] and not x['name'] for x in c[i:i+2])); c[i:i+2]=[dict(c[i],type='i16')]
class Auto(unittest.TestCase):
    def setUp(s):
        d=tempfile.TemporaryDirectory(); s.addCleanup(d.cleanup); s.hub=d.name; s.here=os.path.join(d.name,'update'); os.mkdir(s.here)
        for f in ('schema.json','sites.json'): shutil.copy(os.path.join(update.HERE,f),s.here)
        shutil.copytree(os.path.join(update.HERE,'seed'),os.path.join(s.here,'seed'))
        shutil.copy(os.path.join(update.HUB,'monsters.js'),s.hub); s.sites(checked=time.time())
        for k,v in (('HUB',s.hub),('HERE',s.here)): s.patch(update,k,v)
        s.fetch=s.patch(update,'fetch',side_effect=OSError('offline')); s.before=s.lists()
    def patch(s,o,n,*a,**k): p=mock.patch.object(o,n,*a,**k); s.addCleanup(p.stop); return p.start()
    def js(s,f): return json.loads(open(os.path.join(s.hub,f),encoding='utf8').read().split('=',1)[1].rstrip(';\n'))
    def lists(s): return s.js('monsters.js')
    def saved(s,text): open(os.path.join(s.here,'schema.json'),'w',encoding='utf8').write(text)
    def sites(s,**k): p=os.path.join(s.here,'sites.json'); X=json.load(open(p,encoding='utf8')); X.update(k); json.dump(X,open(p,'w',encoding='utf8')); return X
    def same(s): s.assertEqual([s.lists()[k] for k in('spectres','beasts')],[s.before[k] for k in('spectres','beasts')])
    def game_with(s,change):
        real=gamefiles.Dat.rows
        def rows(d,only=None): r=real(d,only); change(r) if d.name=='monstervarieties' else None; return r
        s.patch(gamefiles.Dat,'rows',rows)
    def test_nothing_new_leaves_the_list_alone(s):
        s.assertEqual(update.main(),''); s.assertEqual(s.lists(),s.before)
    def test_hotfix_values_and_new_monster_arrive(s):
        def change(R):
            for r in R:
                if r['Name']=='Hyena Demon': r['MovementSpeed']=77; r['DamageMultiplier']=123
                if r['Name']=='Vaal Enforcer': r['Name']='Brand New Monster'
        s.game_with(change); s.assertEqual(update.main(),''); L=s.lists()['spectres']
        s.assertTrue(all(77 in r['v'] and r['d']==123 for r in L if r['n']=='Hyena Demon')); s.assertIn('Brand New Monster',{r['n'] for r in L}); s.assertEqual(s.js('status.js')['made'],s.lists()['made'])
    def test_new_build_number_is_shown(s):
        folder,a=gamefiles.game(); s.patch(gamefiles,'game',return_value=(folder,dict(a,buildid='99'))); update.main(); s.assertEqual(s.lists()['build'],'99'); s.same()
    def test_new_layout_is_fetched_and_kept(s):
        s.saved(drop('DamageMultiplier')); s.fetch.side_effect=None; s.fetch.return_value=GOOD
        s.assertEqual(update.main(),''); s.same(); s.assertEqual(open(os.path.join(s.here,'schema.json'),encoding='utf8').read(),GOOD)
    def test_unknown_layout_keeps_the_old_list_and_says_so(s):
        s.saved(drop('DamageMultiplier')); s.fetch.side_effect=None; s.fetch.return_value=drop('DamageMultiplier')
        s.assertIn('layout',update.main()); s.assertEqual(s.lists(),s.before); s.assertIn('layout',s.js('status.js')['error'])
    def refused(s): s.assertIn('layout',update.main()); s.assertEqual(s.lists(),s.before); s.assertIn('layout',s.js('status.js')['error'])
    def test_new_column_in_any_table_without_a_layout_is_refused(s):
        s.saved(layout(lambda c:c.pop())); s.refused()
        s.saved(layout(lambda c:c.pop(0),'MonsterPackEntries')); s.refused()
    def test_layout_that_fits_but_mixes_up_columns_is_refused(s):
        def swap(c): i,j=[next(k for k,x in enumerate(c) if x['name']==n) for n in('LifeMultiplier','MovementSpeed')]; c[i]['name'],c[j]['name']=c[j]['name'],c[i]['name']
        s.saved(layout(swap)); s.refused()
    def test_damage_and_life_mixed_up_is_refused(s):
        def swap(c): i,j=[next(k for k,x in enumerate(c) if x['name']==n) for n in('LifeMultiplier','DamageMultiplier')]; c[i]['name'],c[j]['name']=c[j]['name'],c[i]['name']
        s.saved(layout(swap)); s.refused()
    def test_new_league_with_many_new_maps_arrives(s):
        real=gamefiles.Dat.rows
        def rows(d,only=None):
            r=real(d,only)
            if d.name=='worldareas': s.n=len(r); r+=[dict(r[-1],Name=f'New Map {i}',Bosses_MonsterVarietiesKeys=[],Monsters_MonsterVarietiesKeys=[]) if len(r[-1])>1 else dict(Name=f'New Map {i}') for i in range(40)]
            if d.name=='monsterpacks':
                for i,p in enumerate(r): p['WorldAreas']=p['WorldAreas']+[s.n+i%40]
            return r
        s.patch(gamefiles.Dat,'rows',rows); s.assertEqual(update.main(),''); old={r['k']:r['w'] for r in s.before['spectres']}; L=s.lists()['spectres']
        s.assertGreater(sum(r['w']!=old.get(r['k']) for r in L),.4*len(L)); s.assertTrue(any('New Map 7' in r['w'] for r in L))
    def test_boss_page_without_untameable_marks_is_refused(s):
        X=s.sites(checked=0); page='id="UniqueBeastlist"'+''.join(f'<tr><td>ACT 1<br>{(w or [""])[0]}</td><td>{n}</td><td>new words</td><td></td></tr>' for n,w in X['bosses'].items())+'</table>'
        s.fetch.side_effect=lambda u:page; update.main(); s.assertEqual(json.load(open(os.path.join(s.here,'sites.json'),encoding='utf8'))['untameable'],X['untameable'])
    def test_cut_off_wiki_page_is_refused(s):
        X=s.sites(checked=0); page='<tr></tr>'+''.join(f'<tr><td>{n}</td></tr>' for n in X['spectres'][:600])
        s.fetch.side_effect=lambda u:page; update.main(); s.assertEqual(json.load(open(os.path.join(s.here,'sites.json'),encoding='utf8'))['spectres'],X['spectres'])
    def test_damaged_layout_file_is_replaced(s):
        open(os.path.join(s.here,'schema.json'),'wb').write(b'\xff\xfe\x80'); s.fetch.side_effect=None; s.fetch.return_value=GOOD; s.assertEqual(update.main(),''); s.assertEqual(update.main(),''); s.same()
    def test_missing_monsters_are_refused(s):
        s.game_with(lambda R:[r.update(Name='') for r in R[::3]]); s.refused()
    def test_balance_change_for_every_monster_arrives(s):
        s.game_with(lambda R:[r.update({f:round(r[f]*1.1) for f in('LifeMultiplier','DamageMultiplier','MovementSpeed','AttackSpeed','ExperienceMultiplier')}) for r in R])
        s.assertEqual(update.main(),''); s.assertNotEqual(s.lists()['spectres'],s.before['spectres'])
    def test_corrected_layout_replaces_a_recent_wrong_one(s):
        def swap(c): i,j=[next(k for k,x in enumerate(c) if x['name']==n) for n in('NotSpectre','BossHealthBar')]; c[i]['type']=c[j]['type']; c[i+1]['description']='wrong'
        s.saved(layout(swap)); s.sites(checked=0,layout=time.time()-86400); s.fetch.side_effect=lambda u:GOOD if u==update.SCHEMA_URL else '<html></html>'
        s.assertEqual(update.main(),''); s.assertEqual(open(os.path.join(s.here,'schema.json'),encoding='utf8').read(),GOOD); s.same()
    def test_boss_column_with_a_public_name(s):
        def name(c):
            o=0
            for x in c:
                if o==716: x['name']='IsBoss'
                o+=gamefiles.width(x)
        s.saved(layout(name)); s.assertIn('IsBoss',open(os.path.join(s.here,'schema.json')).read()); s.assertEqual(update.main(),''); s.same()
    def test_missing_or_damaged_list_is_repaired(s):
        p=os.path.join(s.hub,'monsters.js')
        for damage in (lambda:os.remove(p),lambda:open(p,'w').write('window.MONSTERS={"spec')): damage(); s.assertEqual(update.main(),''); s.same()
    def test_first_start_of_a_new_user(s):
        for f in ('schema.json','sites.json'): os.remove(os.path.join(s.here,f))
        s.assertIn('Spectre Wiki',update.main()); s.same()
    def test_boss_column_is_found_again_after_it_moves(s):
        s.saved(layout(renumber)); s.assertEqual(update.main(),''); s.same()
    def test_steam_still_updating(s):
        folder,a=gamefiles.game(); s.patch(gamefiles,'game',return_value=(folder,dict(a,StateFlags='1026'))); s.assertIn('Steam',update.main()); s.assertEqual(s.lists(),s.before)
    def test_no_unpacker(s):
        s.patch(gamefiles,'_d',None); s.patch(gamefiles.glob,'glob',return_value=[]); s.assertIn('oo2core',update.main()); s.assertEqual(s.lists(),s.before)
    def test_site_down_or_changed_keeps_saved_names(s):
        for answer in (dict(side_effect=OSError('down')),dict(side_effect=None,return_value='<html>new look</html>'),dict(side_effect=None,return_value='<tr></tr>'+''.join(f'<tr><td>{i}</td><td>x</td></tr>' for i in range(800)))):
            X=s.sites(checked=0); s.fetch.configure_mock(**answer); s.assertEqual(update.main(),''); s.same()
            Y=json.load(open(os.path.join(s.here,'sites.json'),encoding='utf8')); s.assertEqual([X[k] for k in('spectres','beasts','bosses')],[Y[k] for k in('spectres','beasts','bosses')])
    def test_button_checks_the_sites_at_once(s):
        s.fetch.reset_mock(); update.main(); s.fetch.assert_not_called()
        s.patch(update.sys,'argv',['update.py','--now']); s.assertEqual(update.main(),''); s.assertGreaterEqual(s.fetch.call_count,3); s.same()
if __name__=='__main__': unittest.main(warnings='ignore')
