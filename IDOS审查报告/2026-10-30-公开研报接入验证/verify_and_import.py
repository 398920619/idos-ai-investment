"""No AI calls: validate actual artifacts and retain the exact candidate locally."""
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
TMP = Path('/tmp/idos-public-research-20261030')
os.chmod(TMP, 0o700)
sys.path[:0] = [str(ROOT/'idos_app/backend'), str(ROOT/'idos_app')]
from strategy_research import source_cards
from research_claims import continuous_quote
import local_store as store

report = json.loads((TMP/'company-report.json').read_text())
assert report['company']['code'] == '09992'
assert report['quality_gate']['status'] == 'incomplete'
docs = report['collection']['documents']
cards = source_cards(docs)
by_id = {d['id']: d for d in docs}
checks = [{'id': c['id'], 'provider': c.get('provider'), 'page': c.get('page'),
           'characters': len(c['quote']), 'topics': c['retrieval_topics'],
           'original_quote_matches': continuous_quote(c['quote'], [by_id[c['document_id']]])}
          for c in cards]
assert checks and all(c['characters'] <= 700 and c['original_quote_matches'] for c in checks)
(OUT/'real-source-card-validation.json').write_text(json.dumps({
    'mode': '已冻结真实全文的离线检索与引文核对，没有AI调用，也未重写已保存报告',
    'cards': checks, 'all_passed': True,
    'remaining': '旧版本W和TOWS仍保留缺口；本次没有新增付费生成来验证新的策略输出。'},
    ensure_ascii=False, indent=2))

qa = sqlite3.connect(TMP/'research.sqlite3')
qa.row_factory = sqlite3.Row
ids = [report['research_pack_id'], report['ai']['research_run_id'], report['record_id']]
rows = [dict(qa.execute('SELECT * FROM records WHERE id=?', (rid,)).fetchone()) for rid in ids]
assert [r['kind'] for r in rows] == ['research_pack', 'research_run', 'report_candidate']
run = json.loads(rows[1]['payload'])
assert run['request_limit'] == run['requests_this_run'] == 8
assert sum(x['requests'] for x in run['request_log']) == 8
assert all(s['status'] == 'complete' for s in run['stages'].values())
assert json.loads(rows[0]['payload'])['stock']['code'] == '09992'
# Keep only raw public-data records explicitly referenced by these exact rows.
payloads = '\n'.join(r['payload'] for r in rows)
rows += [dict(r) for r in qa.execute("SELECT * FROM records WHERE kind='raw_evidence'") if r['id'] in payloads]

def row_hash(row):
    return hashlib.sha256(json.dumps(dict(row), sort_keys=True, ensure_ascii=False).encode()).hexdigest()

with store.connection() as normal:
    backup = sqlite3.connect(TMP/'normal-before-public-research-import.sqlite3')
    normal.backup(backup)
    backup.close()
    os.chmod(TMP/'normal-before-public-research-import.sqlite3', 0o600)
    normal.execute('BEGIN IMMEDIATE')
    before = {r['id']: row_hash(r) for r in normal.execute('SELECT * FROM records')}
    inserted = []
    for row in rows:
        existing = normal.execute('SELECT * FROM records WHERE id=?', (row['id'],)).fetchone()
        if existing:
            assert row_hash(existing) == row_hash(row), 'ID collision: do not overwrite'
            continue
        normal.execute('INSERT INTO records(id,kind,payload,created_at,updated_at) VALUES(?,?,?,?,?)',
                       tuple(row[k] for k in ('id', 'kind', 'payload', 'created_at', 'updated_at')))
        inserted.append({'id': row['id'], 'kind': row['kind']})
    after = {r['id']: row_hash(r) for r in normal.execute('SELECT * FROM records')}
    assert all(after.get(rid) == digest for rid, digest in before.items())
    audit = {'source': '同一本机隔离验证的真实公开资料与已授权单次AI生成',
             'version': report['version'], 'company': '09992', 'inserted': inserted,
             'quality': 'report_candidate / incomplete，未提升为已核验或完整报告',
             'ai_requests': 8, 'request_limit': 8, 'old_records_unchanged': len(before)}
    if inserted:
        normal.execute('INSERT INTO audit(action,target,payload,created_at) VALUES(?,?,?,?)',
                       ('retain_public_research_validation', report['record_id'],
                        json.dumps(audit, ensure_ascii=False), store.now()))
(OUT/'normal-import-audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2))
print(json.dumps({'cards_validated': len(checks), 'new_local_records': len(inserted),
                  'old_records_preserved': len(before), 'ai_calls_added': 0}, ensure_ascii=False))
