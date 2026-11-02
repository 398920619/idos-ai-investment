"""Check files actually downloaded through the browser, not API surrogates."""
from pathlib import Path
import hashlib
import json
import re
import shutil
from docx import Document
from pypdf import PdfReader

OUT = Path(__file__).resolve().parent
dest = OUT / 'exports'
dest.mkdir(exist_ok=True)
results = []
for download in json.loads((OUT / 'download-paths.json').read_text()):
    path = Path(download['path'])
    final = dest / ('IDOS_UE_TEST_经营研究_f3a2cede.' + download['format'])
    shutil.copy2(path, final)
    structural = {}
    if path.suffix == '.html':
        raw = path.read_text()
        text = re.sub('<[^>]+>', ' ', raw)
        tables = [t for t in re.findall(r'<table>.*?</table>', raw, re.S) if '<th>月份</th>' in t]
        assert len(tables) == 1 and tables[0].count('<tr>') == 4
        structural['monthly_table_rows_with_header'] = 4
    elif path.suffix == '.docx':
        doc = Document(path)
        text = '\n'.join(p.text for p in doc.paragraphs) + '\n' + '\n'.join(c.text for t in doc.tables for row in t.rows for c in row.cells)
        tables = [t for t in doc.tables if t.cell(0, 0).text == '月份']
        assert len(tables) == 1 and len(tables[0].rows) == 4
        structural['monthly_table_rows_with_header'] = 4
    else:
        pdf = PdfReader(path)
        pages = [p.extract_text() for p in pdf.pages]
        text = '\n'.join(pages)
        assert '|---|' not in text[text.index('可选经营明细与动态现金路径'):]
        (dest / 'pdf-extracted.txt').write_text(text)
        page_info = [{'page': i + 1, 'opening': s[:80], 'contains_cash': '逐月现金路径' in s,
                      'contains_cost': '成本与经营驱动' in s} for i, s in enumerate(pages)]
        (dest / 'pdf-pages.json').write_text(json.dumps(page_info, ensure_ascii=False, indent=2))
        structural['pdf_pages'] = len(pages)
    checks = {s: s in text for s in ['UE_TEST', 'f3a2cede', 'ue-isolated-v1', '2026-01', '2026-02', '2026-03',
              '原料履约', '租金人工', '1500', '1100', '900', '融资不计入项目回本', '研究假设', '期末累计项目现金']}
    assert all(checks.values()), (download['format'], checks)
    extension = text[text.index('可选经营明细与动态现金路径'):]
    assert '&#x27;' not in extension and 'ending_cash' not in extension and '#### ' not in extension
    results.append({'format': download['format'], 'file': str(final.relative_to(OUT)), 'bytes': final.stat().st_size,
                    'sha256': hashlib.sha256(final.read_bytes()).hexdigest(), 'checks': checks,
                    'structure': structural})
(OUT / 'export-checks.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
print(json.dumps([{'format': r['format'], 'checks': len(r['checks']), **r['structure']} for r in results], ensure_ascii=False))
