from pathlib import Path
import sys,json,sqlite3,hashlib,collections,urllib.request
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
import local_store,report_center,report_reader
out=Path(__file__).resolve().parent;tmp=Path(json.loads((out/'environment.json').read_text())['temporary_directory'])
before=sqlite3.connect(tmp/'normal-before.sqlite3');after=sqlite3.connect(local_store.DB)
a={r[0]:(r[1],r[2]) for r in before.execute('SELECT id,kind,payload FROM records')};b={r[0]:(r[1],r[2]) for r in after.execute('SELECT id,kind,payload FROM records')}
changed=[{'id':key,'kind':a[key][0]} for key in a.keys()&b.keys() if a[key]!=b[key]];new=[{'id':key,'kind':b[key][0]} for key in b.keys()-a.keys()];removed=list(a.keys()-b.keys())
assert not removed;assert all(row['kind']=='suggestion' for row in changed),collections.Counter(row['kind'] for row in changed)
assert len(new)==2 and all(row['kind']=='report_candidate' and row['id'].startswith('source-depth-') for row in new),new
v=json.loads((out/'final-candidate.json').read_text())['version'];base=report_center.selected('09992','500f0df472c6c57324bd659206fcda5e4ac113480f800b14c0ec95437a66f85b');r=report_center.selected('09992',v)
assert r['snapshot']==base['snapshot'];assert r['valuation']==base['valuation']
if 'swot_tows' in base:assert r['swot_tows']==base['swot_tows']
assert r['source_enrichment']['observations']==21 and not r['source_enrichment']['excluded'];assert not r['source_enrichment']['acquisition_failures'];assert not r['source_enrichment']['ai_called']
assert after.execute('SELECT count(*) FROM records WHERE id=?',('source-depth-'+v,)).fetchone()[0]==1
original=json.loads((out/'source-before.json').read_text());changes=[]
for name,digest in original.items():
 p=ROOT/name
 if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:changes.append(name)
view=report_reader.frozen_view(r);oldview=report_reader.frozen_view(base)
summary={'version':v,'base_version':base['version'],'before_records':len(a),'after_records':len(b),'changed_existing':changed,'new':new,'removed':removed,'snapshot_unchanged':True,'valuation_unchanged':True,'original_source_files_changed_this_round':changes,'chapters_before':{c['key']:len(c['items']) for c in oldview['chapters']},'chapters_after':{c['key']:len(c['items']) for c in view['chapters']},'source_observations':21,'source_gaps':r['source_enrichment']['excluded'],'ai_requests':0,'health':json.load(urllib.request.urlopen('http://127.0.0.1:8012/api/health',timeout=10))}
(out/'preservation-checks.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in summary.items() if k not in ('changed_existing','health')},ensure_ascii=False,indent=2));print('Changed suggestion records:',len(changed))
