import asyncio
import json
from fastapi import APIRouter,Request,HTTPException
from fastapi.responses import FileResponse
from fastapi.responses import HTMLResponse
from fastapi.concurrency import run_in_threadpool
import local_store as store
import research_ops as ops

router=APIRouter(prefix='/api/studio')

async def body(request):
    from discovery_api import require_local_origin
    require_local_origin(request)
    if request.headers.get('content-type','').split(';')[0]!='application/json':raise HTTPException(415,detail='需要 JSON')
    raw=await request.body()
    if len(raw)>262144:raise HTTPException(413,detail='记录不能超过256KB')
    try:
        p=json.loads(raw)
        if not isinstance(p,dict):raise ValueError()
        return p
    except Exception:raise HTTPException(400,detail='JSON对象格式错误')

def call(fn,*args,**kwargs):
    try:return fn(*args,**kwargs)
    except (ValueError,TypeError,KeyError,OverflowError) as e:raise HTTPException(400,detail=str(e)) from e

@router.get('/sessions')
def sessions():return store.sessions()

@router.post('/sessions')
async def create(request:Request):
    p=await body(request);return store.create_session(str(p.get('title') or '新对话'))

@router.get('/sessions/{sid}')
def session(sid:str):return call(store.session,sid)

@router.post('/sessions/{sid}')
async def change(sid:str,request:Request):
    p=await body(request);call(store.change_session,sid,title=p.get('title'),delete=p.get('delete') is True);return {'ok':True}

@router.post('/sessions/{sid}/turns')
async def turn(sid:str,request:Request):return call(store.save_turn,sid,await body(request))

@router.get('/records/{kind}')
def records(kind:str):
    if kind not in ('memory','forecast','feedback','report'):raise HTTPException(404)
    return store.records(kind)

@router.post('/records/{kind}')
async def record(kind:str,request:Request):
    p=await body(request)
    if kind=='forecast':return {'id':call(ops.freeze,p)}
    if kind not in ('memory','feedback'):raise HTTPException(404)
    if not isinstance(p.get('text'),str) or not 1<=len(p['text'])<=8000:raise HTTPException(400,detail='内容需为1–8000字')
    if kind=='memory' and p.get('confirmed') is not True:raise HTTPException(400,detail='长期记忆必须由用户明确确认')
    return {'id':store.add_record(kind,p)}

@router.post('/report-forecast')
async def report_forecast(request:Request):
    p=await body(request)
    try:return {'id':await run_in_threadpool(ops.freeze_report,p)}
    except (ValueError,LookupError,TypeError,KeyError) as exc:raise HTTPException(400,detail=str(exc))

@router.post('/records/{kind}/{rid}')
async def update(kind:str,rid:str,request:Request):
    p=await body(request)
    if kind=='forecast':return call(ops.settle,rid,p)
    if kind not in ('memory','feedback'):raise HTTPException(404)
    rows=store.records(kind)
    if not any(r['id']==rid for r in rows):raise HTTPException(404)
    if p.get('delete') is True:
        with store.connection() as c:c.execute('DELETE FROM records WHERE id=?',(rid,))
    else:
        if not isinstance(p.get('text'),str) or not 1<=len(p['text'])<=8000:raise HTTPException(400,detail='内容无效')
        if kind=='memory' and p.get('confirmed') is not True:raise HTTPException(400,detail='修改记忆需用户确认')
        store.update_record(rid,p)
    return {'ok':True}

@router.get('/upgrades')
def upgrades():return ops.status()

@router.post('/inspect')
async def inspect(request:Request):
    await body(request);return await run_in_threadpool(ops.inspect)

@router.post('/inspection-settings')
async def settings(request:Request):
    p=await body(request)
    if not isinstance(p.get('enabled'),bool) or type(p.get('minutes')) is not int or not 5<=p['minutes']<=10080:raise HTTPException(400,detail='周期为5–10080分钟，启用为布尔值')
    store.set_setting('inspection',{'enabled':p['enabled'],'minutes':p['minutes']});return ops.status()

@router.get('/tasks/{rid}')
def task(rid:str):return call(ops.task_package,rid)

@router.post('/candidate-settings')
async def candidate_settings(request:Request):
    p=await body(request)
    if not isinstance(p.get('auto_prepare'),bool):raise HTTPException(400,detail='请明确是否自动准备受限候选')
    if p['auto_prepare']:raise HTTPException(409,detail='当前采用建议优先模式，不再自动准备候选；请使用手动工程工具。已有验收与回滚记录保留。')
    store.set_setting('candidate_settings',{'auto_prepare':p['auto_prepare'],'max_per_run':2})
    return ops.status()

@router.post('/candidates/prepare')
async def prepare_candidate(request:Request):
    import candidate_manager
    p=await body(request)
    return await run_in_threadpool(call,candidate_manager.prepare,p.get('recipe'))

@router.get('/candidates/{rid}/preview')
def preview_candidate(rid:str):
    import candidate_manager
    return HTMLResponse(call(candidate_manager.preview,rid),headers={'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'self'",'Cache-Control':'no-store'})

@router.post('/candidates/{rid}/decision')
async def candidate_decision(rid:str,request:Request):
    import candidate_manager
    p=await body(request)
    return await run_in_threadpool(call,candidate_manager.decision,rid,p)

@router.post('/candidates/{rid}/rollback')
async def candidate_rollback(rid:str,request:Request):
    import candidate_manager
    p=await body(request)
    return await run_in_threadpool(call,candidate_manager.rollback,rid,p)

@router.post('/suggestions/{rid}')
async def decision(rid:str,request:Request):
    p=await body(request)
    if p.get('decision') not in ('安排开发','继续修改','暂缓','拒绝','确认已解决'):raise HTTPException(409,detail='建议不等于可发布版本；候选版本需在专门验收入口决定是否启用。')
    return await run_in_threadpool(call,ops.suggestion_decision,rid,p)

@router.post('/position')
async def position(request:Request):
    from portfolio_risk import calculate
    return call(calculate,await body(request))

@router.post('/report')
async def report(request:Request):
    from research_report import build
    p=await body(request);r=call(build,p);rid=store.add_record('report',r);return {**r,'id':rid}
