import hashlib, json, shutil, sys, zipfile
from pathlib import Path
from xml.etree import ElementTree
from bs4 import BeautifulSoup
from pypdf import PdfReader
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
from research_claims import continuous_quote
from document_library import locate
r=json.loads(Path('/tmp/idos-popmart-stwo-20261030/final-report.json').read_text())
rows=next(s for s in r['sections'] if s['title']=='SWOT 与 TOWS')['evidence']
by_ref={e.get('strategy_ref'):e for e in rows if e.get('strategy_ref')}
st=next(e for e in rows if e.get('tows_type')=='ST')
by_doc={d['id']:d for d in r['collection']['documents']}
checks=[]
for ref in st['strategy_refs']:
 premise=by_ref[ref]
 docs=[by_doc[k] for k in premise['evidence_ids']]
 quote=st['premise_quotes'][ref]
 assert continuous_quote(quote,docs) and len(quote)<=700
 checks.append({'reference':ref,'exact_continuous_quote':True,'characters':len(quote),'sources':[{'url':d['url'],'publication':d.get('published_at'),'observation_period':d.get('observation_period'),'pages':locate(d,quote)} for d in docs]})
(OUT/'ST-reference-audit.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
(OUT/'exports').mkdir(exist_ok=True)
result=[]
for item in json.loads((OUT/'download-paths.json').read_text()):
 src=Path(item['path']);dest=OUT/'exports'/src.name;shutil.copy2(src,dest)
 if src.suffix=='.html':
  soup=BeautifulSoup(src.read_text(),'html.parser');text=soup.get_text(' ',strip=True)
  anchors={a['id'] for a in soup.find_all(id=True)}
  broken=[a.get('href') for a in soup.find_all('a',href=True) if a['href'].startswith('#') and a['href'][1:] not in anchors]
  assert not broken,broken
 elif src.suffix=='.docx':
  with zipfile.ZipFile(src) as z:
   z.testzip();root=ElementTree.fromstring(z.read('word/document.xml'))
   text=' '.join(root.itertext())
 else:
  pdf=PdfReader(src);text='\n'.join(p.extract_text() for p in pdf.pages)
 checks={k:k in text for k in ['09992','泡泡玛特','b46c1b4a2a','ST','WO','Circana','2507-0062','173']}
 assert all(checks.values()),(item['format'],checks)
 result.append({'format':item['format'],'file':str(dest.relative_to(OUT)),'bytes':dest.stat().st_size,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'checks':checks,'pdf_pages':len(pdf.pages) if src.suffix=='.pdf' else None,'html_internal_links_valid':not broken if src.suffix=='.html' else None})
(OUT/'export-checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps(result,ensure_ascii=False,indent=2))
