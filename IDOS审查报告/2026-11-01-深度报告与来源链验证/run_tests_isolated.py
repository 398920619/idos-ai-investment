"""Reproducible test entry; never let default test writes reach daily records."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix='idos-regression-') as folder:
    env = {**os.environ, 'IDOS_RESEARCH_DB':str(Path(folder)/'research.sqlite3'),
           'DB_PATH':str(Path(folder)/'app.sqlite3'),
           'PYTHONPATH':os.pathsep.join(str(ROOT/p) for p in ('idos_app/backend','idos_app','idos_app/upgrade'))}
    commands = [('backend-tests-isolated.log',[sys.executable,'-m','unittest','discover','-s','idos_app/backend/tests']),
                ('frontend-tests.log',['node','--test',*[str(p.relative_to(ROOT)) for p in (ROOT/'idos_app/static/tests').glob('*.test.cjs')]]),
                ('upgrade-tests.log',[sys.executable,'-m','unittest','discover','-s','idos_app/upgrade','-p','test_*.py'])]
    for name, command in commands:
        with (OUT/'logs'/name).open('w') as log:
            result = subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        if result.returncode:
            raise SystemExit(f'Test failed; see logs/{name}')
print('All regression suites passed with isolated local databases.')
