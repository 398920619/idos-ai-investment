from pathlib import Path
import json,re,base64,shutil,hashlib,io
from pypdf import PdfReader
from PIL import Image
from docx import Document

OUT=Path(__file__).resolve().parent;dest=OUT/'exports';dest.mkdir(exist_ok=True)
saved=json.loads((OUT/'saved-version.json').read_text())['id'];checks=[];pixels=None
for item in json.loads((OUT/'download-paths.json').read_text()):
    path=dest/(item['scope']+'.'+item['format']);shutil.copy2(item['path'],path)
    if item['format']=='html':
        raw=path.read_text();pictures=[base64.b64decode(v) for v in re.findall('src="data:image/png;base64,([^"]+)"',raw)]
        assert len(pictures)==4;text=re.sub('<[^>]+>',' ',raw)
        pixels=[Image.open(io.BytesIO(b)).convert('RGB').tobytes() for b in pictures]
        for i,b in enumerate(pictures):(dest/(item['scope']+'-chart-'+str(i+1)+'.png')).write_bytes(b)
    elif item['format']=='docx':
        doc=Document(path);assert len(doc.inline_shapes)==4
        text='\n'.join(p.text for p in doc.paragraphs)+'\n'+'\n'.join(c.text for t in doc.tables for row in t.rows for c in row.cells)
        assert all(saved in shape._inline.docPr.get('descr','') for shape in doc.inline_shapes)
        image_parts = [doc.part.related_parts[shape._inline.graphic.graphicData.pic.blipFill.blip.embed].blob for shape in doc.inline_shapes]
        assert [Image.open(io.BytesIO(blob)).convert('RGB').tobytes() for blob in image_parts] == pixels
    else:
        pdf=PdfReader(path);text='\n'.join(p.extract_text() for p in pdf.pages)
        fonts=[f.get_object() for p in pdf.pages for f in p['/Resources']['/Font'].values()]
        assert any(f.get('/FontDescriptor') and '/FontFile2' in f['/FontDescriptor'].get_object() for f in fonts)
        pictures=[im for page in pdf.pages for im in page.images]
        # PDF resource dictionaries need not follow page painting order.
        assert len(pictures)==4 and sorted(hashlib.sha256(im.image.convert('RGB').tobytes()).hexdigest() for im in pictures)==sorted(hashlib.sha256(p).hexdigest() for p in pixels)
        assert '#### ' not in text
        (dest/(item['scope']+'-pdf-text.txt')).write_text(text)
    plain=re.sub(r'[,\s]','',text)
    assert all(s in plain for s in [saved,'ue-isolated-v1','UE_TEST','累计项目现金','900','1100','研究假设'])
    if item['scope']=='full':assert '原料履约' in text and '2026-02' in text
    checks.append({'scope':item['scope'],'format':item['format'],'charts':4,'company_and_versions_match':True,
       'sources_and_frozen_values_present':True,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size})
(OUT/'export-checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
print('Six exports passed; four charts each; Word and PDF chart pixels exactly match HTML; font embedded.')
