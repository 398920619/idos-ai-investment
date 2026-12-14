"""Integrated discovery routes and deterministic industry valuation context."""
import sys
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))
from service_config import local_origins
from upgrade.data_bridge import load_stock, stock_list, supplement, resolve
from upgrade.engine import evaluate, radar
from sample_data import SAMPLE_STOCKS

router = APIRouter()


@router.get('/api/research/competition')
def competition_at(code: str, as_of: str):
    """Valuation snapshots use only evidence available on the selected date."""
    import re
    from datetime import date
    from competition_analysis import build
    try:
        if not re.fullmatch(r'[A-Za-z0-9.-]{1,24}', code):
            raise ValueError('公司代码格式不正确')
        cutoff = date.fromisoformat(as_of)
        if cutoff.isoformat() != as_of:
            raise ValueError('请输入 YYYY-MM-DD 格式的研究日期')
        return build(code.upper(), as_of)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc))

@router.get('/data', include_in_schema=False)
def research_data_page():
    return FileResponse(APP_DIR/'static/research-data.html')


@router.get('/api/research-data')
def research_data_query(q: str = '', as_of: str = None, series: str = None):
    from research_data import search
    if len(q) > 100 or len(series or '') > 60:
        raise HTTPException(400, detail='搜索词过长')
    try:
        return {'observations': search(q, as_of, series)}
    except ValueError:
        raise HTTPException(400, detail='请输入有效的历史日期')


@router.get('/api/research-data/{identity}')
def research_data_detail(identity: str, as_of: str = None):
    from research_data import detail
    try:
        return detail(identity, as_of)
    except ValueError:
        raise HTTPException(400, detail='请输入有效的历史日期')
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc))


@router.get('/policy')
def policy_page():
    return FileResponse(APP_DIR/'static/policy.html')

@router.get('/api/policy')
def policy_latest():
    from global_policy import latest
    return latest()


@router.get('/api/policy/debt')
def policy_debt():
    from policy_debt import snapshot
    return snapshot()


@router.post('/api/policy/debt/maturity/refresh')
async def refresh_policy_maturity(request: Request):
    require_local_origin(request)
    import requests
    from policy_maturity import refresh
    try:
        return await run_in_threadpool(refresh)
    except (ValueError, KeyError, TypeError, OSError, requests.RequestException):
        raise HTTPException(502, detail='财政部逐券数据暂未更新，保留上次已核对结果。')


@router.get('/api/policy/ai')
def policy_ai():
    from policy_ai import briefing
    return briefing()

@router.get('/api/policy/history')
def policy_history(country:str='',category:str=''):
    from global_policy import history
    return history(country=country,category=category)

@router.get('/api/policy/analysis/{rid}')
def saved_policy_analysis(rid:str):
    from global_policy import get_analysis
    try:return get_analysis(rid)
    except (ValueError,LookupError) as exc:raise HTTPException(404,detail=str(exc))

@router.post('/api/policy/refresh')
async def policy_refresh(request:Request):
    require_local_origin(request)
    from global_policy import refresh
    return await run_in_threadpool(refresh)

@router.post('/api/policy/analyze')
async def policy_analyze(request:Request):
    require_local_origin(request)
    import json
    if len(raw:=await request.body())>7000:raise HTTPException(413,detail='请求过大')
    try:
        p=json.loads(raw)
        if not isinstance(p,dict):raise ValueError('请求须为对象')
        from global_policy import analyze
        return await run_in_threadpool(analyze,p.get('id'),p.get('question',''),previous_id=p.get('previous_id'))
    except ValueError as exc:raise HTTPException(400,detail=str(exc))

@router.get('/api/research/document/{digest}/page/{page}')
def document_page(digest:str,page:int):
    from document_library import load
    try:document=load(digest)
    except ValueError:raise HTTPException(400,detail='文档指纹无效')
    if not document or page<1 or page>document['pages_total']:raise HTTPException(404,detail='此页未建立索引')
    return {**document['pages'][page-1],'pages_total':document['pages_total'],'note':document['note']}

@router.post('/api/research/free-materials')
async def free_materials(request:Request):
    require_local_origin(request)
    import re
    from company_research import collect
    from free_research import coverage
    import local_store
    raw=await request.body()
    if len(raw)>1024:raise HTTPException(413,detail='资料检查请求过大')
    import json
    try:p=json.loads(raw)
    except ValueError:raise HTTPException(400,detail='请求格式不正确')
    if not isinstance(p,dict):raise HTTPException(400,detail='请求须为股票代码对象')
    code=str(p.get('code','')).strip().upper()
    if not re.fullmatch(r'(?:\d{5,6}|[A-Z][A-Z0-9.-]{0,9})',code):raise HTTPException(400,detail='请输入五位港股、六位A股或美股证券代码')
    collection=await run_in_threadpool(collect,{'code':code,'name':code})
    result={'code':code,'source_coverage':coverage(collection),'collected_at':collection['collected_at'],'ai_called':False}
    result['record_id']=local_store.add_record('free_materials',{'code':code,'collection':collection})
    return result

@router.post('/api/economy/report')
async def generate_macro_report(request:Request):
    require_local_origin(request)
    from macro_report import build
    try:return await run_in_threadpool(build)
    except Exception as exc:raise HTTPException(502,detail='宏观报告未完成：'+type(exc).__name__)

@router.get('/api/economy/report/latest')
def latest_macro_report():
    import local_store
    row=local_store.latest_record('macro_report')
    if not row:raise HTTPException(404,detail='尚无已保存的宏观报告')
    return row['payload']


def legacy_valuation(data, override=None, industry_overrides=None):
    """Compatibility entry; all current estimates use the shared calculator."""
    from unified_valuation import simulate
    options=industry_overrides or {}
    assumptions=dict(options.get('assumptions',{}))
    runs=1000
    if override:
        selected=override.get('_force_growth')
        keys=[selected] if selected in ('dcf','ddm') else ['dcf','ddm']
        mapping={'stage1_years':'years','base_growth_mean':'growth','wacc_mean':'wacc','cost_equity_mean':'cost_equity'}
        for key in keys:
            params=override.get(key,{})
            assumptions.update({new:params[old] for old,new in mapping.items() if old in params})
            runs=params.get('mc_runs',runs)
            if 'terminal_growth_low' in params or 'terminal_growth_high' in params:
                lo=params.get('terminal_growth_low',params.get('terminal_growth_high'))
                hi=params.get('terminal_growth_high',lo)
                if lo!=hi:raise ValueError('统一模型请在工作台分别设置永续增长与情景，不使用旧版随机上下界')
                assumptions['terminal_growth']=lo
    return simulate(data,assumptions,options.get('channel',{}),runs=runs)


def parse_industry_params(raw):
    """Shared bounded form parser for analysis and snapshot-bound stress runs."""
    if not raw:
        return None
    if len(raw) > 65536:
        raise ValueError("行业参数过长")
    import json
    options = json.loads(raw)
    if not isinstance(options, dict) or any(not isinstance(options.get(key, {}), dict) for key in ("assumptions", "channel")):
        raise ValueError("行业参数格式错误")
    return options


def require_local_origin(request: Request):
    """Allow the local UI and existing CLI clients without an Origin header."""
    origin = request.headers.get("origin")
    # Browser image/navigation requests may omit Origin despite crossing sites.
    # Fetch metadata distinguishes those from existing headerless CLI clients.
    cross_site_without_origin = origin is None and request.headers.get('sec-fetch-site') == 'cross-site'
    if (origin is not None and origin not in local_origins()) or cross_site_without_origin:
        raise HTTPException(403, detail="研究请求必须来自本地 IDOS 页面")


@router.post("/api/position/kelly")
async def calculate_kelly(request: Request):
    from position_sizing import kelly_scenario
    try:
        raw = await request.body()
        if len(raw) > 8192:
            raise HTTPException(413, detail="凯利请求不能超过 8KB")
        import json
        return kelly_scenario(json.loads(raw))
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(400, detail=str(exc)) from exc


def industry_valuation(data, overrides=None):
    prepared = supplement(data)
    params = dict(prepared["default_assumptions"])
    channel = {}
    if overrides:
        if not isinstance(overrides, dict) or any(not isinstance(overrides.get(key, {}), dict) for key in ("assumptions", "channel")):
            raise ValueError("行业估值参数格式错误")
        params.update(overrides.get("assumptions", {}))
        channel = overrides.get("channel", {})
    result = evaluate(prepared, params, channel)
    result["input_channel"] = channel
    result["provenance"] = {key: prepared.get(key) for key in (
        "data_source", "report_date", "as_of", "bank_model_report_date", "bank_model_source", "bank_model_note")}
    result["provenance"]["assumption_basis"] = "工作台假设，按本次财报重新计算" if overrides else "行业默认研究假设"
    return result


@router.get("/api/radar")
def get_radar():
    import local_store
    rows=local_store.records('radar_scan')
    return rows[0]['payload'] if rows else {'items':[],'requested':0,'success':0,'scope':'尚未扫描真实自选池'}


@router.get("/api/stocks")
def get_stocks():
    return stock_list()


@router.post('/api/research/market-scan')
async def market_scan(request:Request):
    require_local_origin(request)
    try:body=await request.json()
    except ValueError:raise HTTPException(400,detail='请求必须是JSON对象')
    if not isinstance(body,dict):raise HTTPException(400,detail='请求必须是对象')
    limit=body.get('limit',20)
    if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=30:raise HTTPException(400,detail='深查数量需为1至30')
    def run():
        import subprocess,json
        from research_pack import scan
        result=subprocess.run([sys.executable,str(APP_DIR/'upgrade/market_pool_worker.py'),str(limit)],capture_output=True,text=True,encoding='utf-8',timeout=70)
        pool=json.loads(result.stdout)
        if result.returncode or not pool.get('codes'):raise ValueError(pool.get('error') or '市场初筛没有候选')
        report=scan(pool['codes']);report.update(pool)
        import local_store
        local_store.add_record('radar_scan',report)
        return report
    try:return await run_in_threadpool(run)
    except Exception as exc:raise HTTPException(502,detail=str(exc) if isinstance(exc,ValueError) else '市场扫描未完成；请稍后重试或使用自选监测')


@router.get("/api/stock")
def get_stock(query: str = "601939", mode: str = "live", refresh: bool = False):
    try:
        from research_pack import build
        stock=load_stock(query, mode, refresh)
        pack=build(stock)
        return {**stock,'research_pack_id':pack['id'],'research_data_status':{'available':pack['available_fields'],'missing':pack['missing_fields']}}
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc

@router.get('/api/financial-updates/discover')
def discover_financial_updates(code:str,refresh:bool=False,period:str=""):
    from filing_updates import discover
    try:
        from filing_updates import discovery_freshness
        import local_store
        scan=discover(code,refresh)
        scan_id=local_store.add_record('disclosure_scan',scan)
        return {**scan,'scan_id':scan_id,'freshness':discovery_freshness({'report_date':period},scan)}
    except ValueError as exc:raise HTTPException(400,detail=str(exc)) from exc


async def financial_update_body(request):
    import json
    raw=await request.body()
    if len(raw)>65536:raise HTTPException(413,detail='更新参数不能超过64KB')
    try:
        body=json.loads(raw)
        if not isinstance(body,dict):raise ValueError('需要更新参数对象')
        return body
    except (ValueError,TypeError):raise HTTPException(400,detail='更新参数必须为有效JSON对象') from None


@router.post('/api/financial-updates/preview')
async def preview_financial_update(request:Request):
    require_local_origin(request)
    from filing_updates import preview
    body=await financial_update_body(request)
    if not isinstance(body,dict) or not isinstance(body.get('base_pack_id'),str):raise HTTPException(400,detail='请选择当前财报快照')
    if not all(isinstance(body.get(k),dict) for k in ('assumptions','channel')):raise HTTPException(400,detail='请传入当前估值假设和渠道参数后预览')
    try:return await run_in_threadpool(preview,body['base_pack_id'],body.get('assumptions'),body.get('channel'))
    except ValueError as exc:raise HTTPException(400,detail=str(exc)) from exc


@router.post('/api/financial-updates/confirm')
async def confirm_financial_update(request:Request):
    require_local_origin(request)
    from filing_updates import confirm
    body=await financial_update_body(request)
    if not isinstance(body,dict) or not all(isinstance(body.get(k),str) for k in ('id','base_pack_id')):raise HTTPException(400,detail='缺少更新预览及原快照')
    if not all(isinstance(body.get(k),dict) for k in ('assumptions','channel')):raise HTTPException(400,detail='请按当前参数重新预览后确认')
    try:return await run_in_threadpool(confirm,body['id'],body['base_pack_id'],body.get('assumptions'),body.get('channel'))
    except ValueError as exc:raise HTTPException(409,detail=str(exc)) from exc
    except (OSError,sqlite3.Error):raise HTTPException(503,detail='更新保存未完成，当前页面数据保留，请稍后重新核对') from None


@router.get('/api/research/packs/{rid}')
def research_pack(rid:str):
    from research_pack import get
    try:return get(rid)
    except ValueError as exc:raise HTTPException(404,detail=str(exc))

@router.get('/api/research/raw/{rid}')
def raw_evidence(rid:str):
    from raw_evidence import get
    try:return get(rid)
    except ValueError as exc:raise HTTPException(404,detail=str(exc))

@router.post('/api/research/scan')
async def research_scan(request:Request):
    require_local_origin(request)
    from research_pack import scan
    raw=await request.body()
    if len(raw)>8192:raise HTTPException(413)
    try:
        import json
        p=json.loads(raw)
        return await run_in_threadpool(scan,p.get('codes'))
    except (ValueError,TypeError,AttributeError) as exc:raise HTTPException(400,detail=str(exc))

@router.post('/api/research/company-report')
async def company_report(request:Request):
    require_local_origin(request)
    raw=await request.body()
    if len(raw)>65536:raise HTTPException(413)
    try:
        import json
        from company_research import company_report
        return await run_in_threadpool(company_report,json.loads(raw))
    except (ValueError,TypeError,KeyError) as exc:raise HTTPException(400,detail=str(exc))

@router.get('/api/research/company-report/latest')
def latest_company_report(code:str,mode:str='latest_attempt'):
    from research_quality import latest
    if mode not in ('latest_attempt','latest_reviewable'):
        raise HTTPException(400,detail='请选择最新尝试或最近可复核版本')
    report=latest(resolve(code),mode=mode)
    if report:return report
    raise HTTPException(404,detail='没有符合该条件的已保存报告；可查看其他历史版本')

@router.get('/api/research/company-report/versions')
def company_report_versions(code:str):
    from research_quality import history
    return {'code':resolve(code),'versions':history(resolve(code))}

@router.get('/api/research/company-report/version')
def company_report_version(code:str,version:str):
    import re
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',version):
        raise HTTPException(400,detail='研究版本标识无效')
    from research_quality import get_version
    report=get_version(resolve(code),version)
    if not report:raise HTTPException(404,detail='未找到这家公司对应的研究版本')
    return report

@router.post('/api/research/company-report/resume')
async def resume_company_report(request:Request):
    require_local_origin(request)
    import json,re
    raw=await request.body()
    if len(raw)>2048:raise HTTPException(413,detail='恢复请求过大')
    try:
        p=json.loads(raw)
        if not isinstance(p,dict) or not isinstance(p.get('code'),str) or not isinstance(p.get('run_id'),str):
            raise ValueError('需要公司代码和已保存的研究任务')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',p['run_id']):raise ValueError('研究任务标识无效')
        from company_research import resume_report
        return await run_in_threadpool(resume_report,p['run_id'],resolve(p['code']))
    except (ValueError,TypeError,KeyError) as exc:
        raise HTTPException(400,detail=str(exc))


@router.post("/api/valuation")
async def calculate(request: Request):
    raw = await request.body()
    if len(raw) > 65536:
        raise HTTPException(413, detail="估值请求不能超过 64KB")
    try:
        import json
        body = json.loads(raw)
        if not isinstance(body, dict) or not isinstance(body.get("stock"), dict):
            raise ValueError("需要 stock 对象")
        if any(key in body and not isinstance(body[key], dict) for key in ("assumptions", "channel")):
            raise ValueError("assumptions 和 channel 必须是对象")
        from financial_derivation import derive
        body['stock']=derive(body['stock'])
        result=await run_in_threadpool(evaluate, body["stock"], body.get("assumptions"), body.get("channel"))
        result['calculations']=body['stock'].get('calculations',{})
        from research_pack import build
        result['research_pack_id']=(await run_in_threadpool(build,body['stock']))['id']
        return result
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(400, detail=str(exc)) from exc


@router.get("/workbench/app.js", include_in_schema=False)
def workbench_js():
    return FileResponse(APP_DIR / "upgrade" / "app.js", media_type="text/javascript",headers={'Cache-Control':'no-store'})


@router.get("/workbench/style.css", include_in_schema=False)
def workbench_css():
    return FileResponse(APP_DIR / "upgrade" / "style.css", media_type="text/css")


@router.get("/analysis", include_in_schema=False)
def analysis_page():
    return FileResponse(APP_DIR / "static" / "index.html")


@router.post("/api/research/chat")
async def research_chat(request: Request):
    require_local_origin(request)
    import json
    from chat_agent import validate_request, stream_reply
    raw = await request.body()
    if len(raw) > 262144:
        raise HTTPException(413, detail="聊天请求不能超过256KB")
    try:
        body = json.loads(raw)
        if isinstance(body, dict) and body.get("use_ai") is False:
            # Backward-compatible explicit local screening, never an AI fallback.
            from research_chat import converse
            return await run_in_threadpool(converse, body)
        validated = validate_request(body)
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    if body.get("stream", False):
        async def events():
            async for event in stream_reply(validated):
                yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
        return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    reply, info, results = "", {}, []
    async for event in stream_reply(validated):
        if event["type"] == "delta": reply += event["text"]
        elif event["type"] == "meta": info = event
        elif event["type"] == "tool_result": results.append(event)
        elif event["type"] == "error": raise HTTPException(503, detail=event["message"])
    return {"reply": reply, "status": "ai", "provider": info.get("provider"), "model": info.get("model"), "tools": results}


@router.get("/api/research/chat/info")
def chat_info():
    from ai_client import _providers
    providers = _providers()
    return {"ready": bool(providers), "provider": providers[0]["name"] if providers else None, "model": providers[0]["model"] if providers else None, "web_search": __import__("web_research").info()}


@router.post("/api/research/peers")
async def peer_reference(request: Request):
    require_local_origin(request)
    import json
    from peer_reference import reference
    raw = await request.body()
    if len(raw)>4096: raise HTTPException(413, detail="可比公司请求不能超过4KB")
    try:
        return await run_in_threadpool(reference, json.loads(raw))
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(400, detail=str(exc)) from exc
