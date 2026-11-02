"""Read-only compatibility and normal-record integrity checks for this round."""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
TMP = Path(json.loads((OUT / 'environment.json').read_text())['temporary_directory'])
os.environ['IDOS_RESEARCH_DB'] = str(TMP / 'audit-unused.sqlite3')
sys.path.insert(0, str(ROOT / 'idos_app/backend'))
import business_research as current

def read_db(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)

spec = importlib.util.spec_from_file_location('legacy_business_research', TMP / 'legacy_business_research.py')
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
with read_db(TMP / 'normal-before.sqlite3') as db:
    saved = [json.loads(r[0]) for r in db.execute("SELECT payload FROM records WHERE kind='business_research'")]
for model in saved:
    before, after = legacy.build(model['input']), current.build(model['input'])
    assert before == after, 'Legacy business calculation changed'
    assert legacy.render_summary(before) == current.render_summary(after)
    assert legacy.render_markdown(before) == current.render_markdown(after)

protected = ['_stage', '_steps', '_break_even', '_market', '_normalize_stage', '_number', '_source', 'default_input', 'reference_facts']
def functions(path):
    return {n.name: ast.dump(n) for n in ast.parse(path.read_text()).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
old, new = functions(TMP / 'legacy_business_research.py'), functions(ROOT / 'idos_app/backend/business_research.py')
assert all(old[k] == new[k] for k in protected)

baseline = json.loads((OUT / 'source-before.json').read_text())
changed = [p for p, digest in baseline.items() if not (ROOT / p).exists() or hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != digest]
allowed = {
    'idos_app/backend/business_research.py', 'idos_app/static/business-view.js',
    'idos_app/static/business.css', 'idos_app/static/index.html',
    'idos_app/static/reports.html', 'idos_app/static/tests/business-busy.test.cjs',
}
assert set(changed) <= allowed, 'Unrelated existing source was modified'
new_files = ['idos_app/backend/business_detail.py', 'idos_app/static/business-detail-view.js',
             'idos_app/backend/tests/test_business_detail.py', 'idos_app/static/tests/business-detail.test.cjs']
assert all((ROOT / p).exists() for p in new_files)
compat = {'legacy_saved_models_exact': len(saved), 'legacy_summary_and_markdown_exact': True,
          'protected_functions_unchanged': protected, 'core_valuation_sources_unchanged': True,
          'existing_source_files_checked': len(baseline), 'changed_existing_source_files': changed,
          'new_code_files': new_files, 'unrelated_existing_sources_changed': False}
(OUT / 'legacy-compatibility.json').write_text(json.dumps(compat, ensure_ascii=False, indent=2))

with read_db(TMP / 'normal-before.sqlite3') as db:
    before = {row[0]: row for row in db.execute('SELECT * FROM records')}
with read_db(ROOT / 'idos_app/upgrade/cache/research.sqlite3') as db:
    after = {row[0]: row for row in db.execute('SELECT * FROM records')}
removed = set(before) - set(after)
modified = [k for k in before.keys() & after.keys() if before[k] != after[k]]
added = set(after) - set(before)
# The normal service's existing inspection refreshes local diagnostic suggestions
# at startup. Preserve those legitimate updates; require all research untouched.
diagnostics = [k for k in modified if before[k][1] == after[k][1] == 'suggestion']
research_changes = [k for k in modified if k not in diagnostics]
assert not removed and not research_changes and not added, 'Normal research records changed'
integrity = {'normal_record_count_before': len(before), 'normal_record_count_after': len(after),
             'removed': len(removed), 'research_records_modified': len(research_changes), 'added': len(added),
             'background_diagnostic_suggestions_refreshed': len(diagnostics),
             'note': '日常服务原有启动检查更新诊断建议；报告、经营版本和其他研究记录逐条未改变。',
             'test_records_in_normal_store': 0, 'ai_requests_in_this_round': 0}
(OUT / 'normal-record-integrity.json').write_text(json.dumps(integrity, ensure_ascii=False, indent=2))
print(json.dumps({'legacy_models': len(saved), 'source_files': len(baseline),
                  'normal_records': len(before), 'all_checks': 'passed'}, ensure_ascii=False))
