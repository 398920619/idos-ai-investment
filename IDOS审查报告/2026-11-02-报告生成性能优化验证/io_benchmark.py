"""Isolated fixed-latency source simulation, not a live-network speed claim."""
import sys,json,time,copy,statistics,hashlib
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
import company_research as company,public_research,research_dossier,free_research,hk_disclosures
from upgrade import documents_worker as worker

def source(label):
 time.sleep(.06)
 return {'title':label,'kind':'Isolated timing fixture','text':'Isolated source','url':'https://example.test/'+label}
def collection():
 with patch.object(company,'news',side_effect=lambda s:[source('news')]),patch.object(research_dossier,'collect_comparisons',side_effect=lambda s:{'documents':[source('peer')]}),patch.object(public_research,'collect',side_effect=lambda s:{'documents':[source('public')]}),patch.object(company,'filings',side_effect=lambda s:{'documents':[source('filing')]}),patch.object(company.web,'info',return_value={'configured':False}),patch.object(company.store,'now',return_value='2026-11-02T00:00:00Z'):return company.collect({'code':'09992'})
def pdfs():
 docs=[{'title':str(n),'kind':'Isolated timing fixture','url':'https://example.test/'+str(n)} for n in range(6)]
 with patch.dict(hk_disclosures.DOCUMENTS,{'TEST':docs},clear=True),patch.object(free_research,'directory',return_value=[]),patch.object(worker,'extract_document',side_effect=lambda d:{**source(d['title']),'text':'Original test text'}):return worker.run('TEST')
results={}
for key,func,module,attr,limits in [('sources',collection,company,'SOURCE_WORKERS',(2,4)),('pdfs',pdfs,worker,'DOCUMENT_WORKERS',(1,2))]:
 results[key]={}
 for label,limit in zip(('before','after'),limits):
  times=[];hashes=[]
  for _ in range(3):
   with patch.object(module,attr,limit):
    started=time.perf_counter();data=func();times.append(time.perf_counter()-started);hashes.append(hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest())
  results[key][label]={'median_seconds':statistics.median(times),'seconds':times,'output_hashes':hashes,'workers':limit}
 assert len(set(results[key]['before']['output_hashes']+results[key]['after']['output_hashes']))==1
(OUT/'io-benchmark.json').write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2))
