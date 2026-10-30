"""QA-only server. Isolated DBs and explicit failure controls; production sources unchanged."""
import os,sys,asyncio,json
from pathlib import Path
root=Path(__file__).resolve().parents[2];tmp=Path('/tmp/idos-five-fixes-20261030');tmp.mkdir(exist_ok=True)
sys.path[:0]=[str(root/'idos_app/backend'),str(root/'idos_app')]
os.environ.update(IDOS_PORT='8030',DB_PATH=str(tmp/'app.sqlite3'),IDOS_RESEARCH_DB=str(tmp/'research.sqlite3'))
import data_hub,local_store as store,candidate_manager as cm
data_hub.DB_PATH=str(tmp/'notes.db');cm.ROOT=tmp/'candidates'
store.set_setting('inspection',{'enabled':False,'minutes':60})
if not store.records('forecast'):
 store.add_record('forecast',{'thesis':'QA到期结算夹具（非真实预测）','target_period':'QA count','metric':'QA count','due_at':'2000-01-01T00:00:00+00:00','prediction':5,'source':'QA fixture','model_version':'QA','evaluation':'isolated test','data_snapshot':'QA only'})
import main,uvicorn
from starlette.responses import HTMLResponse,JSONResponse
@main.app.middleware('http')
async def qa_controls(request,call_next):
 path=request.url.path
 if request.method=='POST':
  flag={'/api/studio/position':'delay-risk','/api/studio/report':'delay-report','/api/stock':'delay-stock'}.get(path)
  if flag and (tmp/flag).exists():await asyncio.sleep(2)
 if request.method=='GET' and path=='/api/stock' and (tmp/'delay-stock').exists():await asyncio.sleep(2)
 if request.method=='GET' and path=='/api/studio/records/forecast' and (tmp/'fail-forecast-list').exists():return JSONResponse({'detail':'QA隔离：列表请求失败'},status_code=503)
 response=await call_next(request)
 if request.method=='POST' and path=='/api/studio/records/forecast' and (tmp/'lose-freeze-response').exists() and response.status_code==200:
  body=b''.join([chunk async for chunk in response.body_iterator]);(tmp/'first-freeze-success-response.json').write_bytes(body)
  return JSONResponse({'detail':'QA隔离：保存已到服务端但成功响应丢失模拟'},status_code=502)
 if request.method=='GET' and path=='/studio':
  body=b''.join([chunk async for chunk in response.body_iterator]).decode()
  # These visible controls and storage fault shim exist only in this launcher.
  qa='''<aside id="qaControls" style="padding:10px;background:#fff4cf"><strong>QA隔离验证 · 故障模拟，不是真实财务研究</strong><button type="button" id="qaQuota">QA模拟风险草稿写入失败</button><button type="button" id="qaPageShow">QA触发返回恢复事件</button><span id="qaStorageState">模拟故障关闭</span></aside><script>
  (()=>{let deny=false;const original=Storage.prototype.setItem;Storage.prototype.setItem=function(key,value){if(deny&&this===sessionStorage&&key==='idos-portfolio-risk-draft-v1')throw new DOMException('QA quota simulation','QuotaExceededError');return original.call(this,key,value);};document.getElementById('qaQuota').onclick=()=>{deny=!deny;document.getElementById('qaStorageState').textContent=deny?'风险草稿写入失败模拟：开启':'模拟故障关闭';};document.getElementById('qaPageShow').onclick=()=>window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}));})();
  </script>'''
  return HTMLResponse(body.replace('<body>','<body>'+qa),headers={'Cache-Control':'no-store'})
 return response
uvicorn.run(main.app,host='127.0.0.1',port=8030)
