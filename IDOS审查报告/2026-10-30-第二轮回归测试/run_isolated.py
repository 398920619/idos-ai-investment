"""Second-round QA launcher: original sources, isolated records, transport faults only."""
import os,sys,asyncio,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];TMP=Path('/tmp/idos-regression2-20261030');TMP.mkdir(exist_ok=True)
sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
os.environ.update(IDOS_PORT='8031',DB_PATH=str(TMP/'app.sqlite3'),IDOS_RESEARCH_DB=str(TMP/'research.sqlite3'))
import data_hub,local_store as store,candidate_manager as cm
# Records and user-generated artifacts are confined to the disposable QA environment.
data_hub.DB_PATH=str(TMP/'notes.sqlite3');cm.ROOT=TMP/'candidates'
store.set_setting('inspection',{'enabled':False,'minutes':60})
import rolling_forecast
rolling_forecast.start_scheduler=lambda:{'running':False,'reason':'QA background collection disabled'}
store.add_record('forecast',{'thesis':'QA到期复盘夹具：计数验证，非真实预测','target_period':'QA-count','metric':'QA count','due_at':'2000-01-01T00:00:00+00:00','prediction':5,'source':'QA fixture','model_version':'QA','evaluation':'isolated only','data_snapshot':'QA only'})
import main,uvicorn
from starlette.responses import HTMLResponse,JSONResponse,Response
async def gate(name):
 flag=TMP/name
 if not flag.exists():return
 began=time.monotonic()
 while flag.exists() and time.monotonic()-began<50:await asyncio.sleep(.05)
@main.app.middleware('http')
async def qa_faults(request,call_next):
 path=request.url.path;method=request.method
 mapping={'/api/studio/position':'hold-risk','/api/studio/report':'hold-report','/api/stock/recompute':'hold-recompute','/api/stock/stress':'hold-stress','/api/data/note':'hold-note','/api/data/metric':'hold-metric','/api/studio/records/feedback':'hold-feedback','/api/studio/records/memory':'hold-memory'}
 if method=='POST' and path in mapping:await gate(mapping[path])
 if method=='GET' and path=='/api/stock':await gate('hold-stock')
 if method=='GET' and path=='/api/studio/records/forecast' and (TMP/'fail-list').exists():return JSONResponse({'detail':'QA隔离：列表读取失败模拟'},status_code=503)
 hold_old=method=='GET' and path=='/api/studio/records/forecast' and (TMP/'hold-next-list').exists()
 if hold_old:(TMP/'hold-next-list').unlink()
 response=await call_next(request)
 if hold_old:
  body=b''.join([x async for x in response.body_iterator]);(TMP/'old-list-captured').write_text('yes');await gate('release-old-list');return Response(body,status_code=response.status_code,headers=dict(response.headers))
 if method=='POST' and path.startswith('/api/studio/records/'):
  kind=path.removeprefix('/api/studio/records/')
  if kind in ('forecast','feedback','memory') and (TMP/('lose-'+kind)).exists() and response.status_code==200:
   body=b''.join([x async for x in response.body_iterator]);(TMP/('lost-'+kind+'-ack.json')).write_bytes(body)
   return JSONResponse({'detail':'QA隔离：服务端已保存，但成功响应丢失模拟'},status_code=502)
 if method=='GET' and path in ('/studio','/analysis','/'):
  body=b''.join([x async for x in response.body_iterator]).decode()
  boot='''<script>if(new URLSearchParams(location.search).get('qa_storage')==='deny'){const orig=Storage.prototype.getItem;Storage.prototype.getItem=function(k){if(this===localStorage&&k==='idos_token')throw new DOMException('QA isolated storage denied','SecurityError');return orig.call(this,k);};}</script>'''
  panel='''<aside id="qaControls" style="padding:12px;background:#fff3cf;border:2px solid #d99a22;color:#342600;position:relative;z-index:10000"><strong>QA隔离回归 · 8031端口 · 财务原值不改 · 故障模拟与真实操作分别记录</strong><button id="qaRiskQuota" type="button">切换风险草稿写入失败模拟</button><button id="qaPageShow" type="button">触发QA pageshow恢复事件</button><span id="qaFaultStatus">故障模拟未开启</span></aside><script>(()=>{let deny=false;const orig=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(deny&&this===sessionStorage&&k==='idos-portfolio-risk-draft-v1')throw new DOMException('QA isolated quota fault','QuotaExceededError');return orig.call(this,k,v);};document.getElementById('qaRiskQuota').onclick=()=>{deny=!deny;document.getElementById('qaFaultStatus').textContent=deny?'风险草稿写入失败模拟已开启':'故障模拟未开启';};document.getElementById('qaPageShow').onclick=()=>window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}));})();</script>'''
  return HTMLResponse(body.replace('<head>','<head>'+boot,1).replace('<body>','<body>'+panel,1),headers={'Cache-Control':'no-store'})
 return response
uvicorn.run(main.app,host='127.0.0.1',port=8031)
