from pathlib import Path
import json,shutil
from pypdf import PdfReader
from docx import Document
from bs4 import BeautifulSoup
out=Path(__file__).resolve().parent;export=out/'exports';results=[]
version=json.loads((out/'final-candidate.json').read_text())['version']
for row in json.loads((out/'downloads.json').read_text()):
 source=Path(row['path']);dest=export/source.name;shutil.copy2(source,dest);pages=None
 if dest.suffix=='.pdf':
  reader=PdfReader(dest);text='\n'.join(page.extract_text() for page in reader.pages);pages=len(reader.pages)
 elif dest.suffix=='.docx':
  doc=Document(dest);text='\n'.join(p.text for p in doc.paragraphs)+'\n'+'\n'.join(c.text for t in doc.tables for r in t.rows for c in r.cells)
 else:text=BeautifulSoup(dest.read_text(),'html.parser').get_text(' ',strip=True)
 (export/(dest.name+'.txt')).write_text(text)
 required=[version,'2026Q3','香港交易所公司披露','印刷页码','原文口径','人民币千元','DBS','500f0df472','WO','WT','123.54','135.1','45%','50%','371.20亿元','168.90亿元','38.1%','90.0%','56.2%','21.6%','18.3%','114.21亿元','85.22亿元','50.4%','32.4%','72.1%','66.8%','108.65亿元','40.77亿元']
 missing=[s for s in required if s not in text];assert not missing,(dest.name,missing)
 results.append({'file':str(dest.resolve()),'scope':row['scope'],'bytes':dest.stat().st_size,'pages':pages,'chars':len(text),'required_strings':required,'missing':missing})
(out/'export-checks.json').write_text(json.dumps(results,ensure_ascii=False,indent=2));(out/'export-full-checks.json').write_text(json.dumps(next(x for x in results if x['scope']=='full'),ensure_ascii=False,indent=2));print([(Path(x['file']).name,x['pages']) for x in results])
