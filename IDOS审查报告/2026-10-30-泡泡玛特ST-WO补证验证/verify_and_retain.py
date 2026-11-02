"""Verify frozen finances, original quotations, strict results and local retention."""
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
TMP = Path('/tmp/idos-popmart-stwo-20261030')
sys.path[:0] = [str(ROOT/'idos_app/backend'), str(ROOT/'idos_app')]
import local_store as store
import research_quality
from research_claims import continuous_quote
from document_library import locate

base_version = json.loads((OUT/'base-report-summary.json').read_text())['version']
old = research_quality.get_version('09992', base_version)
new = json.loads((TMP/'final-report.json').read_text())
assert new['company']['code'] == '09992' and new['source_report_version'] == base_version
for key in ('snapshot', 'valuation', 'financial_quality', 'company', 'research_pack_id'):
    assert new[key] == old[key], key
old_sections = [s for s in old['sections'] if s['title'] != 'SWOT 与 TOWS']
new_sections = [s for s in new['sections'] if s['title'] != 'SWOT 与 TOWS']
assert old_sections == new_sections, 'Non-strategy research changed'
assert new['quality_gate']['status'] == 'incomplete'
assert set(new['quality_gate']['strategy_missing']) == {'WO'}
by_id = {d['id']: d for d in new['collection']['documents']}
rows = [e for s in new['sections'] if s['title'] == 'SWOT 与 TOWS' for e in s['evidence']]
quotes = []
for row in rows:
    if row.get('swot_type') != 'W':
        continue
    doc = by_id[row['evidence_ids'][0]]
    quote = row['supporting_quote']
    pages = locate(doc, quote)
    assert len(quote) <= 700 and continuous_quote(quote, [doc]) and pages
    assert row['page_anchors'][doc['id']] == pages
    quotes.append({'claim': row['claim'], 'provider': doc.get('provider'),
                   'published_at': doc.get('published_at'), 'source': doc['url'],
                   'pdf_pages': pages, 'characters': len(quote), 'exact_match': True})
assert len(quotes) == 3
requests = json.loads((OUT/'ai-request-audit.json').read_text())
assert len(requests) == 5 and all(r['status'] == 'returned' for r in requests)
assert new['ai']['ai_requests_this_run'] == len(requests) <= 8
assert new['strategy_coverage']['ST']['count']==1

qa = sqlite3.connect(TMP/'research.sqlite3')
qa.row_factory = sqlite3.Row
retained = [dict(qa.execute('SELECT * FROM records WHERE id=?', (rid,)).fetchone())
            for rid in (json.loads((TMP/'materials-response.json').read_text())['record_id'], new['ai']['research_run_id'], json.loads((TMP/'strategy-response.json').read_text())['report']['record_id'], new['record_id'])]
assert [r['kind'] for r in retained] == ['free_materials','research_run','report_candidate','report_candidate']
def digest(row):
    return hashlib.sha256(json.dumps(dict(row), sort_keys=True, ensure_ascii=False).encode()).hexdigest()
with store.connection() as normal:
    backup_path = TMP/'normal-before-retaining-candidate.sqlite3'
    backup = sqlite3.connect(backup_path)
    normal.backup(backup)
    backup.close()
    os.chmod(backup_path, 0o600)
    normal.execute('BEGIN IMMEDIATE')
    before = {r['id']: digest(r) for r in normal.execute('SELECT * FROM records')}
    added = []
    for row in retained:
        exists = normal.execute('SELECT * FROM records WHERE id=?', (row['id'],)).fetchone()
        if exists:
            assert digest(exists) == digest(row), 'Never replace an existing record'
            continue
        normal.execute('INSERT INTO records VALUES(?,?,?,?,?)',
                       tuple(row[k] for k in ('id', 'kind', 'payload', 'created_at', 'updated_at')))
        added.append({'id': row['id'], 'kind': row['kind']})
    after = {r['id']: digest(r) for r in normal.execute('SELECT * FROM records')}
    assert all(after.get(rid) == value for rid, value in before.items())
    if added:
        normal.execute('INSERT INTO audit(action,target,payload,created_at) VALUES(?,?,?,?)',
                       ('retain_strategy_validation', new['record_id'],
                        json.dumps({'base_version':base_version, 'new_version':new['version'],
                                    'requests':len(requests), 'authorized_limit':8, 'preserved_records':len(before)}, ensure_ascii=False), store.now()))

summary = {'source_version':base_version, 'new_version':new['version'], 'code':'09992',
           'frozen_snapshot_unchanged':True, 'valuation_unchanged':True,
           'financial_quality_unchanged':True, 'non_strategy_sections_unchanged':True,
           'old_records_preserved':len(before), 'new_records':added,
           'ai_requests':len(requests), 'authorized_limit':8,
           'requested_models':sorted(set(r['requested_model'] for r in requests)),
           'returned_model_identifiers':sorted(set(r['actual_model'] for r in requests)),
           'tokens':{'prompt':sum(r.get('tokens',{}).get('prompt_tokens',0) for r in requests),
                    'completion':sum(r.get('tokens',{}).get('completion_tokens',0) for r in requests)},
           'strategy_counts':{k:v['count'] for k,v in new['strategy_coverage'].items()},
           'remaining':new['quality_gate']['strategy_missing'],
           'diagnostics':new['strategy_diagnostics']['quadrants'], 'W_quote_checks':quotes,
           'note':'ST与既有SO/WT为条件性策略，执行及效果仍待独立核验；WO未通过，不能将行业复苏直接视作公司对应品类受益。新原文反映2025观察期；未按2026发布时间替换财务期间。'}
(OUT/'verified-result.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
print(json.dumps({k:summary[k] for k in ('new_version','ai_requests','strategy_counts','remaining','old_records_preserved','returned_model_identifiers')}, ensure_ascii=False))
