"""One explicitly authorized strategy validation; hard maximum 8 SDK requests."""
import json
import os
import sys
import threading
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
TMP = Path('/tmp/idos-popmart-stwo-20261030')
TMP.mkdir(mode=0o700, exist_ok=True)
os.chmod(TMP, 0o700)
sys.path[:0] = [str(ROOT/'idos_app/backend'), str(ROOT/'idos_app')]
os.environ.update(IDOS_PORT='8037', DB_PATH=str(TMP/'app.sqlite3'),
                  IDOS_RESEARCH_DB=str(TMP/'research.sqlite3'))
import local_store as store
import data_hub
import candidate_manager
data_hub.DB_PATH = str(TMP/'notes.sqlite3')
candidate_manager.ROOT = TMP/'candidates'
store.set_setting('inspection', {'enabled': False, 'minutes': 60})
import rolling_forecast
rolling_forecast.start_scheduler = lambda: {'running': False, 'reason': 'isolated verification'}

import ai_client
SDK = ai_client.OpenAI
counter_file = TMP/'sdk-requests.json'
lock = threading.Lock()
calls = json.loads(counter_file.read_text()) if counter_file.exists() else []
def save_counter():
    raw = json.dumps(calls, ensure_ascii=False, indent=2)
    counter_file.write_text(raw)
    (OUT/'ai-request-audit.json').write_text(raw)

def guarded_client(*args, **kwargs):
    # structured_chat already disables SDK retries. Guard actual SDK calls as
    # well, across stages, fallbacks, reconnects and launcher restarts.
    kwargs['max_retries'] = 0
    client = SDK(*args, **kwargs)
    original = client.chat.completions.create
    def create(*args, **kwargs):
        with lock:
            if len(calls) >= 8:
                raise RuntimeError('本轮授权的8次实际AI请求已用尽，不追加调用')
            entry = {'number': len(calls)+1, 'requested_model': kwargs.get('model'),
                     'at': datetime.now(timezone.utc).isoformat(), 'status': 'started'}
            calls.append(entry)
            save_counter()
        try:
            response = original(*args, **kwargs)
            entry.update(status='returned', actual_model=response.model,
                         finish_reason=response.choices[0].finish_reason)
            if response.usage:
                entry['tokens'] = response.usage.model_dump()
            return response
        except Exception as exc:
            entry.update(status='failed', error_type=type(exc).__name__)
            raise
        finally:
            with lock:
                save_counter()
    client.chat.completions.create = create
    return client
ai_client.OpenAI = guarded_client

from research_stages import Run
original_call = Run.call
def authorized_call(self, *args, **kwargs):
    # Test-layer allowance only. Product defaults and all validators are intact.
    self.data['request_limit'] = 8
    return original_call(self, *args, **kwargs)
Run.call = authorized_call

import strategy_research
original_repair = strategy_research.repair_strategy_report
BASE = 'e9c3fbcfd2f3268bb0991bbe57a9fb6cd1d0166c5c678ab4d2d405c71d50ec5c'
def bound_repair(code, version, *args, **kwargs):
    if code != '09992' or version != BASE or kwargs.get('resume_run_id'):
        raise ValueError('本轮仅允许泡泡玛特指定版本的一次新策略验证')
    return original_repair(code, version, *args, **kwargs)
strategy_research.repair_strategy_report = bound_repair

import main
import uvicorn
from starlette.responses import HTMLResponse, JSONResponse, Response
@main.app.middleware('http')
async def verification_scope(request, call_next):
    path = request.url.path
    if request.method == 'POST' and path == '/api/report-center/strategy-repair':
        try:
            fd = os.open(TMP/'one-run.lock', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        except FileExistsError:
            return JSONResponse({'detail': '本轮只执行一次策略验证，不重复生成'}, status_code=409)
    elif request.method == 'POST' and path in ('/api/research/company-report', '/api/research/company-report/resume'):
        return JSONResponse({'detail': '本轮仅验证策略，不生成其他AI报告'}, status_code=409)
    response = await call_next(request)
    if request.method == 'POST' and path in ('/api/report-center/strategy-repair','/api/research/free-materials'):
        body = b''.join([part async for part in response.body_iterator])
        (TMP/('strategy-response.json' if path.endswith('strategy-repair') else 'materials-response.json')).write_bytes(body)
        return Response(body, status_code=response.status_code, headers=dict(response.headers))
    if request.method == 'GET' and path == '/analysis' and response.status_code == 200:
        body = b''.join([part async for part in response.body_iterator]).decode()
        banner = '<aside style="padding:12px;background:#fff3cf;border:2px solid #d99a22;color:#342600"><strong>泡泡玛特ST-WO先补证验证 · 8037隔离记录 · 本轮授权最多8次实际AI请求 · 财务快照与核验规则保持不变</strong></aside>'
        return HTMLResponse(body.replace('<body>', '<body>'+banner, 1), headers={'Cache-Control': 'no-store'})
    return response

uvicorn.run(main.app, host='127.0.0.1', port=8037)
