"""Real production UI with copied records, bounded source operations and no AI."""
import os,sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
TMP=Path(json.loads((OUT/'environment.json').read_text())['temporary_directory'])
os.environ.update(IDOS_PORT='8043',IDOS_RESEARCH_DB=str(TMP/'qa.sqlite3'),DB_PATH=str(TMP/'app.sqlite3'))
sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
import local_store,data_hub,candidate_manager
candidate_manager.ROOT=TMP/'candidates';data_hub.DB_PATH=str(TMP/'notes.sqlite3')
local_store.set_setting('inspection',{'enabled':False,'minutes':60})
import rolling_forecast
rolling_forecast.start_scheduler=lambda:{'running':False,'reason':'isolated QA'}
import ai_client
def blocked(*a,**k):raise RuntimeError('QA has zero AI allowance')
ai_client.OpenAI=blocked
import main,uvicorn
from starlette.responses import JSONResponse,Response
@main.app.middleware('http')
async def guard(request,call_next):
 if request.method not in ('GET','HEAD') and request.url.path not in ('/api/report-center/source-depth','/api/report-center/source-check'):
  return JSONResponse({'detail':'隔离验证仅允许原文补充和渠道检查'},status_code=403)
 result=await call_next(request)
 if 'text/html' in result.headers.get('content-type',''):
  body=b''.join([part async for part in result.body_iterator]);body=body.replace(b'<body',b'<body',1).replace(b'</header>',b'</header><aside style="padding:12px;background:#fff6df;border:1px solid #e8c26a">8043 isolated source-depth QA; copied research only; AI allowance 0; normal records untouched</aside>',1)
  headers=dict(result.headers);headers.pop('content-length',None);return Response(body,status_code=result.status_code,headers=headers)
 return result
uvicorn.run(main.app,host='127.0.0.1',port=8043,log_level='warning')
