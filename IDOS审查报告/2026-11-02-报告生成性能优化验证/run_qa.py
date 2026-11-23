"""Isolated real UI + archived real inputs. No external AI, no daily writes."""
import os,sys,json,copy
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
import ai_client,company_research
ai_client._providers=lambda *a,**k:[]
def blocked(*a,**k):raise RuntimeError('QA has zero AI allowance')
ai_client.OpenAI=blocked
base=json.loads((TMP/'base-report.json').read_text())
def archived_collect(stock):
 if stock['code']!='09992':raise ValueError('隔离生成仅使用09992真实归档资料')
 result=copy.deepcopy(base['collection']);result['note']='隔离验证：真实归档资料，未联网刷新；AI禁用。'+result.get('note','');return result
company_research.collect=archived_collect
seed=copy.deepcopy(base);seed.update(version='qa-speed-retry',created_at=local_store.now(),collection_status='needs_materials',ai={'reason':'隔离故障模拟：仅验证重新生成流程；真实数据和公式未改，AI禁用。','generation_status':'needs_materials','can_resume':False})
seed.pop('strategy_synthesis',None);seed.pop('record_id',None)
local_store.add_record('report_candidate',seed,rid='qa-speed-retry')
import main,uvicorn
from starlette.responses import JSONResponse,Response
@main.app.middleware('http')
async def guard(request,call_next):
 if request.method not in ('GET','HEAD') and request.url.path not in ('/api/research/company-report',):return JSONResponse({'detail':'隔离验证仅允许公司报告生成；不修改日常记录'},status_code=403)
 result=await call_next(request)
 if 'text/html' in result.headers.get('content-type',''):
  body=b''.join([part async for part in result.body_iterator]);body=body.replace(b'</header>',b'</header><aside style="padding:12px;background:#fff6df;border:1px solid #e8c26a">8043 ISOLATED QA: real archived financials/documents; simulated missing-material entry; AI disabled; daily records untouched</aside>',1);headers=dict(result.headers);headers.pop('content-length',None);return Response(body,status_code=result.status_code,headers=headers)
 return result
uvicorn.run(main.app,host='127.0.0.1',port=8043,log_level='warning')
