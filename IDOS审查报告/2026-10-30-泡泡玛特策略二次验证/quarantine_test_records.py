"""Reversibly isolate only this run's independently reproduced test fixtures."""
import collections
import hashlib
import json
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
TMP = Path('/tmp/idos-popmart-strategy-round2-20261030')
normal = sqlite3.connect(ROOT/'idos_app/upgrade/cache/research.sqlite3')
normal.row_factory = sqlite3.Row
test = sqlite3.connect(TMP/'regression-research.sqlite3')
test.row_factory = sqlite3.Row
old = sqlite3.connect('/tmp/idos-public-research-20261030/normal-before-public-research-import.sqlite3')
original_ids = {r[0] for r in old.execute('SELECT id FROM records')}
volatile = {'id','created_at','updated_at','retrieved_at','fetched_at','raw_reference','research_pack_id','snapshot_hash','observation_id','source_observation_id'}
def clean(value):
    if isinstance(value, dict):
        return {k:clean(v) for k,v in value.items() if k not in volatile}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value
def signature(row):
    return row['kind'], json.dumps(clean(json.loads(row['payload'])), sort_keys=True, ensure_ascii=False)
def digest(row):
    return hashlib.sha256(json.dumps(dict(row), sort_keys=True, ensure_ascii=False).encode()).hexdigest()
fixtures = collections.Counter(signature(r) for r in test.execute('SELECT * FROM records'))
matches = [dict(r) for r in normal.execute('SELECT * FROM records')
           if r['id'] not in original_ids and signature(r) in fixtures
           and '2026-10-30T04:28:37' <= r['created_at'] <= '2026-10-30T04:29:05']
assert collections.Counter(r['kind'] for r in matches) == {'raw_evidence':21,'research_pack':10}
ids = {r['id'] for r in matches}
for row in normal.execute("SELECT payload FROM records WHERE kind IN ('report','report_candidate','research_run')"):
    assert not any(rid in row['payload'] for rid in ids), 'A real research version references this record'
backup = sqlite3.connect(TMP/'normal-before-test-isolation.sqlite3')
normal.backup(backup)
backup.close()
os.chmod(TMP/'normal-before-test-isolation.sqlite3', 0o600)
archive = sqlite3.connect(TMP/'quarantined-test-records.sqlite3')
archive.execute('CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,kind TEXT,payload TEXT,created_at TEXT,updated_at TEXT)')
for row in matches:
    archive.execute('INSERT OR IGNORE INTO records VALUES(?,?,?,?,?)', tuple(row.values()))
archive.commit()
os.chmod(TMP/'quarantined-test-records.sqlite3', 0o600)
normal.execute('BEGIN IMMEDIATE')
before = {r['id']:digest(r) for r in normal.execute('SELECT * FROM records')}
for row in matches:
    current = normal.execute('SELECT * FROM records WHERE id=?',(row['id'],)).fetchone()
    assert current and digest(current) == digest(row)
    normal.execute('DELETE FROM records WHERE id=?',(row['id'],))
after = {r['id']:digest(r) for r in normal.execute('SELECT * FROM records')}
assert all(after.get(rid) == value for rid,value in before.items() if rid not in ids)
normal.commit()
audit = {'isolated_rows':31,'kinds':dict(collections.Counter(r['kind'] for r in matches)),
         'match_basis':'首次回归时间窗口、隔离环境独立重现的相同fixture内容、排除既有基线ID；确认真实报告和研究任务没有引用这些ID。',
         'all_other_records_unchanged':True,'remaining_records':len(after),
         'recoverable_archive':str(TMP/'quarantined-test-records.sqlite3'),
         'backup':str(TMP/'normal-before-test-isolation.sqlite3'),
         'ids':[{'id':r['id'],'kind':r['kind']} for r in matches],
         'future_test_environment':'IDOS_RESEARCH_DB与DB_PATH在启动测试进程前指向独立临时库；隔离重跑816项通过。'}
(OUT/'test-isolation-audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2))
print(json.dumps({k:audit[k] for k in ('isolated_rows','all_other_records_unchanged','remaining_records')}, ensure_ascii=False))
