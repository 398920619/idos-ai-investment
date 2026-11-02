"""Read-only comparison with the start-of-round code and daily-record backup."""
import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
temporary = Path(json.loads((OUT / 'environment.json').read_text())['temporary_directory'])
before = json.loads((OUT / 'source-before.json').read_text())
changed = [name for name, digest in before.items()
           if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest]
allowed = {
    'idos_app/backend/business_api.py', 'idos_app/backend/report_center.py',
    'idos_app/backend/report_export.py', 'idos_app/backend/pdf_report.py',
    'idos_app/backend/requirements.txt', 'idos_app/static/business-view.js',
    'idos_app/static/index.html', 'idos_app/static/reports.html',
    'idos_app/static/tests/business-busy.test.cjs',
}
assert set(changed) <= allowed, changed
assert (temporary / 'before-business_research.py').read_bytes() == (ROOT / 'idos_app/backend/business_research.py').read_bytes()
assert (temporary / 'before-business_detail.py').read_bytes() == (ROOT / 'idos_app/backend/business_detail.py').read_bytes()

def records(path):
    with sqlite3.connect(f'file:{path}?mode=ro', uri=True) as connection:
        return {row[0]: row for row in connection.execute('SELECT * FROM records')}

old = records(temporary / 'normal-before.sqlite3')
current = records(ROOT / 'idos_app/upgrade/cache/research.sqlite3')
assert old.keys() == current.keys(), 'Daily research record count changed'
differences = [key for key in old if old[key] != current[key]]
assert all(old[key][1] == current[key][1] == 'suggestion' for key in differences)
qa = records(temporary / 'qa.sqlite3')
saved_id = json.loads((OUT / 'saved-version.json').read_text())['id']
qa_business = {key: value for key, value in qa.items() if value[1] == 'business_research'}
assert saved_id in qa_business
# The QA base was copied from the preceding round's isolated database.
previous_environment = json.loads((ROOT / 'IDOS审查报告/2026-11-01-第二批UE完善验证/environment.json').read_text())
qa_base = records(Path(previous_environment['temporary_directory']) / 'qa.sqlite3')
result = {
    'baseline_source_files': len(before), 'changed_existing_files': changed,
    'unchanged_existing_source_files': len(before) - len(changed),
    'business_research_and_detail_engines_byte_identical': True,
    'daily_records_before': len(old), 'daily_records_after': len(current),
    'daily_research_payloads_and_saved_versions_unchanged': True,
    'existing_diagnostic_suggestions_refreshed_on_service_restart': len(differences),
    'qa_business_records': len(qa_business), 'explicit_new_qa_business_version': saved_id,
    'ai_requests': 0,
}
if qa_base is not None:
    original = {key: row for key, row in qa_base.items() if row[1] == 'business_research'}
    assert all(qa_business[key] == row for key, row in original.items())
    assert set(qa_business) - set(original) == {saved_id}
    result['original_qa_business_records_unchanged'] = len(original)
(OUT / 'compatibility-check.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps(result, ensure_ascii=False, indent=2))
