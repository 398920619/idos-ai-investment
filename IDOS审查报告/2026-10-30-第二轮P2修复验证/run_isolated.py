"""Disposable QA instance using original models and transport-only fault controls."""
import asyncio,json,os,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
TMP=Path('/tmp/idos-p2-round2-20261030');TMP.mkdir(exist_ok=True)
sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
os.environ.update(IDOS_PORT='8034',DB_PATH=str(TMP/'app.sqlite3'),IDOS_RESEARCH_DB=str(TMP/'research.sqlite3'))
import data_hub,local_store as store,candidate_manager as cm
data_hub.DB_PATH=str(TMP/'notes.sqlite3');cm.ROOT=TMP/'candidates'
store.set_setting('inspection',{'enabled':False,'minutes':60})
import rolling_forecast
rolling_forecast.start_scheduler=lambda:{'running':False,'reason':'QA background collection disabled'}
import main,uvicorn
from starlette.responses import HTMLResponse,JSONResponse,Response
async def gate(name):
    flag=TMP/name;began=time.monotonic()
    while flag.exists() and time.monotonic()-began<50:await asyncio.sleep(.05)
@main.app.middleware('http')
async def qa_transport(request,call_next):
    path=request.url.path;method=request.method
    if method=='POST':
        for endpoint,name in [('/api/studio/records/feedback','feedback'),('/api/studio/records/memory','memory'),('/api/stock/stress','stress'),('/api/stock/recompute','recompute')]:
            if path==endpoint:
                await gate('hold-'+name)
                if (TMP/('fail-'+name)).exists():return JSONResponse({'detail':'QA隔离：请求前失败模拟，未提交成功'},status_code=503)
    if method=='GET':
        for kind in ['forecast','memory']:
            if path=='/api/studio/records/'+kind and (TMP/('fail-'+kind+'-list')).exists():return JSONResponse({'detail':'QA隔离：'+kind+'列表读取失败模拟'},status_code=503)
    hold=None
    for kind in ['forecast','memory']:
        flag=TMP/('hold-next-'+kind+'-list')
        if method=='GET' and path=='/api/studio/records/'+kind and flag.exists():flag.unlink();hold=kind
    response=await call_next(request)
    if hold:
        body=b''.join([x async for x in response.body_iterator]);(TMP/('old-'+hold+'-list-captured')).write_text('yes')
        await gate('release-old-'+hold+'-list')
        return Response(body,status_code=response.status_code,headers=dict(response.headers))
    if method=='POST' and path=='/api/stock/stress':
        body=b''.join([x async for x in response.body_iterator])
        with (TMP/'stress-responses.jsonl').open('a') as f:f.write(json.dumps({'status':response.status_code,'body':json.loads(body)})+'\n')
        return Response(body,status_code=response.status_code,headers=dict(response.headers))
    if method=='GET' and path in ('/studio','/analysis','/'):
        body=b''.join([x async for x in response.body_iterator]).decode()
        panel='<aside style="padding:12px;background:#fff3cf;border:2px solid #d99a22;color:#342600"><strong>QA隔离验证 · 8034 · 测试记录与传输故障模拟，财务数据与公式不改</strong></aside>'
        return HTMLResponse(body.replace('<body>','<body>'+panel,1),headers={'Cache-Control':'no-store'})
    return response
uvicorn.run(main.app,host='127.0.0.1',port=8034)
