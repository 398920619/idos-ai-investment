"""Compare exact prompts for the same real archive; AI failures are isolated stubs."""
import copy,hashlib,json,sys,tempfile,types
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
import strategy_research,research_claims,ai_client,local_store,research_pack
meta=json.loads((OUT/'environment.json').read_text());base=json.loads((Path(meta['temporary_directory'])/'base-report.json').read_text())
original=types.ModuleType('original_strategy');original.__file__=str(ROOT/'idos_app/backend/strategy_research.py');exec(compile((OUT/'original-strategy_research.py').read_text(),original.__file__,'exec'),original.__dict__)
results={}
with tempfile.TemporaryDirectory(prefix='idos-prompt-replay-') as directory:
 for mode,cards in [('before',original.source_cards),('after',strategy_research.source_cards)]:
  calls=[]
  def isolated(system,user,validator,**options):
   calls.append({'system':system,'user':user,'options':options});return {'output':None,'reason':'Isolated AI-disabled verification','requests':0}
  with patch.object(local_store,'DB',Path(directory)/(mode+'.sqlite3')),patch.object(ai_client,'structured_chat',side_effect=isolated),patch.object(strategy_research,'source_cards',side_effect=cards):
   pack=research_pack.build(copy.deepcopy(base['snapshot']['stock']));rows,ai=research_claims.draft(pack,copy.deepcopy(base['collection']))
  results[mode]={'prompt_count':len(calls),'prompt_hashes':[hashlib.sha256(json.dumps(c,sort_keys=True,ensure_ascii=False).encode()).hexdigest() for c in calls],'accepted_rows':len(rows),'requests':ai['ai_requests_total']}
assert results['before']==results['after'],results
(OUT/'prompt-replay.json').write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2))
