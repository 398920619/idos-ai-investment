"""Production UI and business API with isolated records and zero AI allowance."""
import os,sys,json,sqlite3
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
TMP=Path(json.loads((OUT/'environment.json').read_text())['temporary_directory'])
os.environ.update(IDOS_PORT='8042',IDOS_RESEARCH_DB=str(TMP/'qa.sqlite3'),DB_PATH=str(TMP/'app.sqlite3'))
sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
import local_store,data_hub,candidate_manager
candidate_manager.ROOT=TMP/'candidates';data_hub.DB_PATH=str(TMP/'notes.sqlite3')
local_store.set_setting('inspection',{'enabled':False,'minutes':60})
import rolling_forecast
rolling_forecast.start_scheduler=lambda:{'running':False,'reason':'isolated QA'}
import ai_client
def blocked(*a,**k):raise RuntimeError('QA has zero AI allowance')
ai_client.OpenAI=blocked
with sqlite3.connect(TMP/'normal-before.sqlite3') as db:
 for row in db.execute("SELECT kind,payload FROM records WHERE kind IN ('report','report_candidate')"):
  p=json.loads(row[1]);c=p.get('company',{}).get('code')
  if c in ('09992','601939','00700'):local_store.add_record(row[0],p)
fixture={'company':{'code':'UE_TEST','name':'隔离UE假设测试（非真实公司）','currency':'CNY','report_date':'2026-01-31'},
 'version':'ue-isolated-v1','created_at':datetime.now(timezone.utc).isoformat(),
 'snapshot':{'stock':{'financial_currency':'CNY'}},'valuation':{'currency':'CNY','models':[]},
 'sections':[{'title':'商业模式与价值链','evidence':[{'claim':'此报告仅用于隔离功能测试，所有手工参数均为测试假设，不是公司数据。','kind':'隔离测试材料','source':'隔离本地测试','supporting_quote':'非真实公司，不用于投资判断'}]}],
 'quality_gate':{'status':'incomplete'},'ai':{}}
if not any(r['payload'].get('version')=='ue-isolated-v1' for r in local_store.records('report')):local_store.add_record('report',fixture)
import main,uvicorn
from starlette.responses import JSONResponse,HTMLResponse,Response
ARM_FAILURE=False
@main.app.middleware('http')
async def guard(request,call_next):
 global ARM_FAILURE
 path=request.url.path
 if path=='/qa/save-failure-once' and request.method=='POST':
  from starlette.responses import RedirectResponse
  ARM_FAILURE=True
  return RedirectResponse('/analysis?tab=report&code=UE_TEST&version=ue-isolated-v1',status_code=303)
 if ARM_FAILURE and path=='/api/business/calculate' and request.method=='POST':
  payload=await request.json()
  if payload.get('save'):
   ARM_FAILURE=False
   return JSONResponse({'detail':'隔离模拟：本次保存失败，研究记录未写入'},status_code=503)
 if request.method not in ('GET','HEAD') and path!='/api/business/calculate':return JSONResponse({'detail':'隔离验证仅允许本地经营计算与保存，不允许AI/资料采集'},status_code=405)
 response=await call_next(request)
 if request.method=='POST' and path=='/api/business/calculate':
  body=b''.join([part async for part in response.body_iterator]);(TMP/'last-response.json').write_bytes(body)
  return Response(body,status_code=response.status_code,headers=dict(response.headers))
 if path=='/analysis' and response.status_code==200:
  body=b''.join([part async for part in response.body_iterator]).decode()
  return HTMLResponse(body.replace('<body>','<body><aside style="padding:14px;background:#fff4d9;color:#493600;border:2px solid #d8ad49">隔离UE功能验证 · 8042 · UE_TEST为假设测试，非真实公司；日常记录不受影响；AI请求上限0次<form method="post" action="/qa/save-failure-once"><button>隔离：下次保存模拟失败</button></form></aside>',1),headers={'Cache-Control':'no-store'})
 return response
uvicorn.run(main.app,host='127.0.0.1',port=8042,log_level='warning')
