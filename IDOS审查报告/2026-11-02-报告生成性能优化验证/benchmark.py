"""Fixed real archived documents; no network or model calls, no record writes."""
import sys,json,time,copy,hashlib,cProfile,pstats,io,statistics
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
import document_library as library
from research_dossier import question_coverage
from research_claims import continuous_quote
from strategy_research import source_cards
report=json.loads((Path(json.loads((OUT/'environment.json').read_text())['temporary_directory'])/'base-report.json').read_text())
config=json.loads((ROOT/'idos_app/backend/data/popmart_strategy_2026.json').read_text())
documents=report['collection']['documents'];by_hash={d.get('content_hash'):d for d in documents}
items=[(by_hash[c['sources'][e['source_key']]['content_hash']],e['quote']) for c in [config] for e in c['evidence']]

def stages():
 working=copy.deepcopy(documents)
 output={'question_coverage':question_coverage({'documents':working}),
         'source_cards':source_cards(working),
         'citations':[(continuous_quote(quote,[doc]),library.locate(doc,quote)) for doc,quote in items]}
 return hashlib.sha256(json.dumps(output,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def run(mode):
 durations=[];reads=[];digests=[];profile=cProfile.Profile()
 for n in range(3):
  count=[0];original=Path.read_text
  def read(path,*a,**k):
   if str(path).endswith('.pages.json'):count[0]+=1
   return original(path,*a,**k)
  context=__import__('contextlib').nullcontext()
  with patch.object(Path,'read_text',read),context:
   begin=time.perf_counter();digest=stages();duration=time.perf_counter()-begin
  durations.append(duration);reads.append(count[0]);digests.append(digest)
 with profile:stages()
 text=io.StringIO();pstats.Stats(profile,stream=text).sort_stats('cumulative').print_stats(16)
 (OUT/'logs'/(mode+'-profile.txt')).write_text(text.getvalue())
 result={'seconds':durations,'median_seconds':statistics.median(durations),'page_archive_reads':reads,'output_hashes':digests,'document_count':len(documents),'quote_count':len(items),'ai_requests':0,'network_requests':0}
 (OUT/(mode+'-benchmark.json')).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
run(sys.argv[1])
