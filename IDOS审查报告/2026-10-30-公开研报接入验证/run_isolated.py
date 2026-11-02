"""Real public sources/models, isolated records, one explicitly authorized AI run."""
import json,os,sys,asyncio
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
TMP=Path('/tmp/idos-public-research-20261030');TMP.mkdir(exist_ok=True)
sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
os.environ.update(IDOS_PORT='8035',DB_PATH=str(TMP/'app.sqlite3'),IDOS_RESEARCH_DB=str(TMP/'research.sqlite3'))
import data_hub,local_store as store,candidate_manager as cm
data_hub.DB_PATH=str(TMP/'notes.sqlite3');cm.ROOT=TMP/'candidates'
store.set_setting('inspection',{'enabled':False,'minutes':60})
import rolling_forecast
rolling_forecast.start_scheduler=lambda:{'running':False,'reason':'QA background disabled'}
from research_stages import Run
original_init=Run.__init__
def capped_init(self,*args,**kwargs):
    original_init(self,*args,**kwargs)
    self.data['request_limit']=8
    self.save()
Run.__init__=capped_init
import main,uvicorn
from starlette.responses import HTMLResponse,JSONResponse,Response
ai_started=False
@main.app.middleware('http')
async def qa_scope(request,call_next):
    global ai_started
    path=request.url.path
    if request.method=='POST' and path=='/api/research/company-report':
        # Do not consume the body in Starlette 0.27 BaseHTTPMiddleware: its
        # downstream Request would wait for an already-consumed stream.
        if ai_started:return JSONResponse({'detail':'本轮仅授权一次有上限报告验证，未再次调用'},status_code=409)
        ai_started=True
    if request.method=='POST' and path=='/api/research/company-report/resume':
        return JSONResponse({'detail':'本轮不追加AI请求；保留当前结果与缺口'},status_code=409)
    response=await call_next(request)
    if request.method=='POST' and path in ('/api/research/company-report','/api/research/free-materials'):
        body=b''.join([x async for x in response.body_iterator]);(TMP/(path.rsplit('/',1)[-1]+'.json')).write_bytes(body)
        return Response(body,status_code=response.status_code,headers=dict(response.headers))
    if request.method=='GET' and path in ('/','/analysis','/reports'):
        body=b''.join([x async for x in response.body_iterator]).decode()
        panel='<aside style="padding:12px;background:#fff3cf;border:2px solid #d99a22;color:#342600"><strong>公开研报验证 · 8035隔离记录 · 真实公开来源 · 单次报告最多8次模型请求</strong></aside>'
        return HTMLResponse(body.replace('<body>','<body>'+panel,1),headers={'Cache-Control':'no-store'})
    return response
uvicorn.run(main.app,host='127.0.0.1',port=8035)
