"""IDOS 投资决策助手 - FastAPI 主程序"""
import os
import io
import json
import logging
from fastapi import FastAPI, Request, Form, File, UploadFile, HTTPException
from pathlib import Path
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, Response

import config
import data_provider
import valuation
import prefailure as pf
import enhancements as enh
import learning_loop as ll
import industry as ind
import stress as st
import auth
import payment
import sample_data
import pdf_report
import discovery_api
from service_config import local_origins

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("idos.main")

MODULE_LABELS = {'data_audit': '数据核验', 'dupont': '盈利与现金', 'mfi': '模型敏感性',
                 'decision_map': '决策地图', 'survival_timeline': '压力生存',
                 'learning': '学习决策', 'industry': '行业认知', 'industry_quiz': '行业练习',
                 'prefailure': '风险预演', 'research_report': '公司研究报告'}


def optional_module(result, name, compute):
    """Keep independent results when one secondary module fails; never hide failure."""
    try:
        result[name] = compute()
    except Exception:
        logger.exception('analysis module failed: %s', name)
        result.setdefault('module_errors', {})[name] = {
            'label': MODULE_LABELS.get(name, name), 'status': 'failed',
            'message': '本模块暂未完成，可重试；其他已完成结果保留。'}


def local_modules(result, data, val):
    from overview_metrics import build as overview_metrics
    for name, compute in (
        ('overview_metrics', lambda: overview_metrics(data)),
        ('data_audit', lambda: enh.data_audit(data)),
        ('dupont', lambda: enh.dupont_and_cash(data)),
        ('mfi', lambda: enh.model_fragility(data, val)),
        ('decision_map', lambda: enh.decision_map(val, data)),
        ('survival_timeline', lambda: enh.survival_timeline(data, val)),
        ('industry', lambda: ind.industry_card(data, val)),
        ('industry_quiz', lambda: ind.get_quiz(data.get('sector'))),
    ):
        optional_module(result, name, compute)

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "..", "static")

app = FastAPI(title="IDOS 投资决策助手", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=local_origins(), allow_methods=["*"], allow_headers=["*"])
app.include_router(discovery_api.router)
import studio_api
app.include_router(studio_api.router)
import report_center
app.include_router(report_center.router)
import business_api
app.include_router(business_api.router)
import macro_outlook
app.include_router(macro_outlook.router)

APP_BUILD='20261029-draft-flow-40'

@app.get('/api/app-version')
def app_version():
    import hashlib
    root=Path(__file__).resolve().parents[1];h=hashlib.sha256()
    for name in ('static/index.html','static/app.js','static/expert-view.js','static/macro-view.js','static/macro-dashboard.js','static/economy.html','static/economy-page.js','static/economy.css','static/styles.css','static/business-view.js','static/business.css','static/report-charts.js','static/report-charts.css','static/macro-charts.css','static/report-workspace.js','static/report-workspace.css','static/report-route.js','static/company-macro.js','static/chat-context.js','static/site-shell.js','static/site-shell.css','static/valuation-editor.js','static/valuation-progress.js','static/valuation-progress.css','static/research-review.js','static/filing-updates.js','static/integration.js','static/research-review.css','static/valuation-editor.css','static/display-format.js','static/historical-view.js','static/analysis-experience.css','static/reports.html','static/reports.js','static/policy.html','static/policy.js','static/studio.html','static/studio.js','upgrade/index.html','upgrade/app.js'):
        file=root/name
        if file.is_file():h.update(name.encode());h.update(file.read_bytes())
    return JSONResponse({'build':APP_BUILD,'revision':h.hexdigest(),'label':'图形化公司研究与中美经济趋势'},headers={'Cache-Control':'no-store'})

@app.middleware('http')
async def fresh_pages(request,call_next):
    response=await call_next(request)
    if request.url.path in ('/','/analysis','/studio','/reports','/policy','/economy'):
        response.headers['Cache-Control']='no-store'
    elif request.url.path.startswith(('/static/', '/workbench/')) and request.url.path.endswith(('.js', '.css')):
        response.headers['Cache-Control']='no-cache'
    return response

@app.middleware('http')
async def local_record_boundary(request, call_next):
    # Some GET routes also fetch remote data or persist research snapshots.
    # Check before parsing any body, calling providers, or writing local records.
    if request.url.path.startswith('/api/') and request.method != 'OPTIONS':
        try: discovery_api.require_local_origin(request)
        except HTTPException as exc: return JSONResponse({'detail':exc.detail},status_code=exc.status_code)
    return await call_next(request)


@app.get('/studio')
def research_studio_page():
    return FileResponse(os.path.join(STATIC, 'studio.html'))


@app.get('/economy')
def economy_page():
    return FileResponse(os.path.join(STATIC, 'economy.html'))

@app.on_event('startup')
async def start_research_inspector():
    # Finish native first-context initialization before requests or schedulers
    # can concurrently invoke AKShare's embedded JavaScript engine.
    try:
        from provider_runtime import warmup
        warmup()
    except ImportError:
        logging.getLogger('idos.data').warning('数据接口脚本引擎未安装，相关来源将标为不可用')
    import asyncio
    import research_ops
    app.state.inspector = asyncio.create_task(research_ops.scheduler())
    import rolling_forecast
    rolling_forecast.start_scheduler()

@app.on_event('shutdown')
async def stop_research_inspector():
    import asyncio
    import rolling_forecast
    await rolling_forecast.stop_scheduler()
    task = getattr(app.state, 'inspector', None)
    if task:
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass



def _read_upload_text(file: UploadFile):
    try:
        data = file.file.read(18000001)
        if len(data)>18000000:raise ValueError('附件超过18MB')
        name = (file.filename or "").lower()
        if name.endswith('.pdf'):
            from pypdf import PdfReader
            reader=PdfReader(io.BytesIO(data))
            if reader.is_encrypted:raise ValueError('不能读取加密PDF')
            pages=[page.extract_text() or '' for page in reader.pages[:100]]
            if not any(t.strip() for t in pages):raise ValueError('PDF没有可提取正文，可能为扫描件；需要OCR后再上传')
            digest=__import__('hashlib').sha256(data).hexdigest()
            archive=Path(__file__).resolve().parents[1]/'upgrade/cache/user-research'/(digest+'.pdf')
            archive.parent.mkdir(parents=True,exist_ok=True);archive.write_bytes(data)
            return '\n'.join('[PDF页 '+str(i+1)+']\n'+text for i,text in enumerate(pages))[:60000]
        if name.endswith(".docx"):
            try:
                from docx import Document
                from docx.table import Table
                d = Document(io.BytesIO(data))
                blocks = d.iter_inner_content() if hasattr(d, 'iter_inner_content') else [*d.paragraphs, *d.tables]
                texts = []
                for block in blocks:
                    text = '\n'.join('\t'.join(cell.text for cell in row.cells) for row in block.rows) if isinstance(block, Table) else block.text
                    if text.strip(): texts.append(text)
            except Exception as exc:
                raise ValueError('Word附件正文读取失败，请检查文件是否损坏，或改用可提取文字的Word/PDF后重试') from exc
            if not texts:
                raise ValueError('Word附件没有可提取正文，可能为空白或只有图片；请补充文字或OCR后重试')
            return '\n'.join(texts)
        for enc in ("utf-8", "gbk", "latin-1"):
            try:
                return data.decode(enc)
            except Exception:
                continue
        return ""
    except Exception as e:
        logger.warning("upload read failed: %s", type(e).__name__)
        raise HTTPException(400,detail=str(e) if isinstance(e,ValueError) else "附件正文读取失败，请检查格式或提供可提取文字的PDF") from e


@app.get("/api/health")
def health():
    return {"status": "ok", "ai_ready": bool(config.DEEPSEEK_API_KEY),
            "data_mode": config.DATA_MODE}


@app.get("/api/samples")
def samples():
    return {"samples": sample_data.list_samples()}


@app.post("/api/stock/analyze")
def analyze(
    code: str = Form(...),
    mode: str = Form("full"),           # full | quick
    include_ai: bool = Form(True),
    include_prefailure: bool = Form(True),
    rates: str = Form(""),              # 宏观 Regime 输入：up/flat/down
    inflation: str = Form(""),          # high/low/mid
    credit: str = Form(""),             # tight/loose/mid
    industry_params: str = Form(""),   # Assumptions only; financials fetched afresh.
    research_pack_id: str = Form(""),
    research_metadata: str = Form(""),
    file: UploadFile = File(None),
):
    ai_enabled = include_ai and mode == "full"
    # A damaged Word file must fail before fetching market data or creating a
    # financial snapshot. Valid text is reused below, not read a second time.
    word_text = None
    if file is not None and (file.filename or '').lower().endswith('.docx'):
        word_text = _read_upload_text(file)
    try:
        if research_pack_id:
            from research_pack import get
            data=get(research_pack_id)['stock']
            if discovery_api.resolve(code)!=discovery_api.resolve(data['code']):raise ValueError('研究快照与股票代码不一致')
        else:
            data = data_provider.get_stock_data(discovery_api.resolve(code),force_mode='live')
        from research_pack import build as freeze_pack
        if not research_pack_id:
            research_pack_id=freeze_pack(data)['id']
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Parse explicit industry assumptions before selecting the permitted framework.
    try:
        overrides = discovery_api.parse_industry_params(industry_params)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    try:
        val = discovery_api.legacy_valuation(data, industry_overrides=overrides)
        val["industry_valuation"] = discovery_api.industry_valuation(data, overrides)
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(400, detail="行业估值参数或数据无效："+str(exc)) from exc

    try:
        metadata=json.loads(research_metadata) if research_metadata else {}
        if not isinstance(metadata,dict) or len(research_metadata)>4000:raise ValueError()
    except (ValueError,TypeError):raise HTTPException(400,detail="研报出处格式无效")
    extra_context = ""
    if file is not None and file.filename:
        txt = word_text if word_text is not None else _read_upload_text(file)
        if txt:
            extra_context = f"\n\n【用户上传补充材料({file.filename})】：\n{txt[:60000]}"

    result = {
        "research_pack_id": research_pack_id,
        "data": data,
        "valuation": val,
        "industry_valuation": val.get("industry_valuation"),
        "upload_note": (file.filename if file and file.filename else None),
    }

    # —— 文档第一波增强模块（纯本地计算，各自独立容错）——
    local_modules(result, data, val)

    # Full company research collects evidence before AI analysis below.

    if ai_enabled and include_prefailure:
        optional_module(result, 'prefailure', lambda: pf.generate_prefailure(data, val))

    # —— 文档第二波新模块（纯本地计算，不依赖 AI Key）——
    regime_inputs = None
    if rates or inflation or credit:
        regime_inputs = {"rates": rates, "inflation": inflation, "credit": credit}
    optional_module(result, 'learning', lambda: ll.build_learning_context(data, val, regime_inputs))

    # Evidence-first report is present in quick mode too; original AI prose remains separate.
    try:
        from research_report import build as build_evidence_report
        prepared=discovery_api.supplement(data)
        inputs={"stock":prepared,"assumptions":{**prepared.get('default_assumptions',{}),**((overrides or {}).get('assumptions',{}))},"channel":(overrides or {}).get('channel',{})}
        if mode=='full':
            from research_pack import build as freeze_pack
            from company_research import company_report
            result['research_report']=company_report({'pack_id':research_pack_id,'assumptions':inputs['assumptions'],'channel':inputs['channel'],'use_ai':ai_enabled,'supplemental_text':extra_context,'supplemental_metadata':metadata})
            result['research_report_state']='saved'
        else:
            result['research_report']=build_evidence_report(inputs)
            result['research_report_state']='preview'
            result['research_report']['research_pack_id']=research_pack_id
            result['research_report']['markdown']='> 快速财务摘要：本次未重新采集外部资料。完整研究请在公司研究档案生成，或选择完整分析。\n\n'+result['research_report']['markdown']
            result['research_report']['reader_markdown']='> 快速财务摘要：本次没有生成完整研究。请切换完整分析，或在研究工作台查看保存的报告。\n\n'+result['research_report']['reader_markdown']
            if research_pack_id:
                import local_store
                with local_store.connection() as conn:
                    for row in conn.execute("SELECT payload FROM records WHERE kind='report' ORDER BY created_at DESC LIMIT 100"):
                        saved=json.loads(row[0])
                        if saved.get('research_pack_id')==research_pack_id and saved.get('snapshot',{}).get('assumptions')==inputs['assumptions'] and saved.get('snapshot',{}).get('channel',{})==inputs['channel']:
                            result['research_report']=saved
                            result['research_report_state']='saved'
                            break
    except Exception:
        logger.exception('company research report failed')
        result['research_report_error']='公司研究报告暂未完成，请重试生成；本次估值及其他已完成结果保留。'
        result.setdefault('module_errors', {})['research_report'] = {
            'label': MODULE_LABELS['research_report'], 'status': 'failed',
            'message': result['research_report_error']}
    # 保存历史（若带 token）
    token = None
    # token 通过 header 传；这里简单从 form 不取，改由前端另存
    return JSONResponse(result)


def _supplement_missing_fields(stock, updates, parent_pack_id):
    """Create a user-labelled working copy; never mutate or overwrite a frozen fact."""
    import copy
    import math
    from datetime import date, datetime, timezone
    from valuation_currency import currency_code
    from financial_derivation import derive
    from input_alignment import report_date as normalize_report_date
    if not isinstance(updates, list) or len(updates) > 30:
        raise ValueError('补充字段须为列表，最多30项')
    data = copy.deepcopy(stock)
    allowed = {'price','shares','revenue','net_income','equity','ocf','capex','fcf','fcff',
               'net_debt','roe','dps','ebitda','ordinary_bvps','operating_ebit',
               'minority_equity','other_equity_instruments','equity_bridge_adjustment','other_equity_distributions','cash_for_debt_bridge',
               'normalized_tax_rate','depreciation_amortization','delta_operating_nwc',
               'right_of_use_additions','interest_expense','finance_lease_additions',
               'stock_compensation','pretax_profit','income_tax_expense','financial_currency','currency'}
    seen = set()
    # Explicitly supplied reporting currency is validated before monetary values.
    for row in sorted(updates, key=lambda x: 0 if isinstance(x,dict) and x.get('field') in ('financial_currency','currency') else 1):
        if not isinstance(row, dict) or row.get('field') not in allowed:
            raise ValueError('不支持的补充字段')
        key = row['field']
        if key in seen: raise ValueError('同一字段不能重复补充')
        seen.add(key)
        if data.get(key) not in (None, '', 'UNKNOWN'):
            raise ValueError('已有字段不能被补充操作覆盖：' + key)
        source, period = row.get('source'), row.get('period')
        if row.get('user_supplied') is not True or not isinstance(source,str) or not 3 <= len(source.strip()) <= 1000:
            raise ValueError('补充字段必须标记为用户提供，并填写来源或文档页码')
        try: observed = date.fromisoformat(period)
        except (ValueError, TypeError): raise ValueError('补充字段期间必须为 YYYY-MM-DD') from None
        if observed > date.today(): raise ValueError('实际财务字段的期间不能在未来；预测应填写估值假设')
        if key not in ('price','currency'):
            report_date = normalize_report_date(data.get('report_date'))
            if report_date and report_date != period: raise ValueError('财务补充期间必须与当前财报期末一致')
            data.update(report_date=period, report_year=period[:4])
        value = row.get('value')
        ccy = None
        if key in ('financial_currency','currency'):
            ccy = currency_code(value)
            if not ccy: raise ValueError('请提供可核验的三位币种代码')
            value = ccy
            if key == 'financial_currency': data['valuation_currency'] = ccy
        else:
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
                raise ValueError('补充数值必须为有限数字')
            if key in ('price','shares') and value <= 0: raise ValueError('股价与股数必须大于零')
            if key in ('dps','capex','depreciation_amortization','right_of_use_additions',
                       'interest_expense','finance_lease_additions','stock_compensation',
                       'other_equity_instruments','other_equity_distributions','equity_bridge_adjustment','cash_for_debt_bridge') and value < 0:
                raise ValueError('该字段须为非负数：'+key)
            if key == 'normalized_tax_rate' and not 0 <= value <= 1: raise ValueError('税率必须为0至1的小数')
            if key not in ('shares','roe','normalized_tax_rate'):
                ccy = currency_code(row.get('currency'))
                expected = currency_code(data.get('currency') if key=='price' else data.get('financial_currency',data.get('currency')))
                if not ccy or ccy != expected: raise ValueError('补充金额币种须与对应报价/财报币种一致；未知时先补充币种依据')
            if key == 'dps': data.update(dps_currency=ccy,dps_period=period,dividend_basis='用户提供的同报告期年度股息，来源待核验')
            if key == 'price': data['as_of'] = period
        data[key] = value
        data.setdefault('field_provenance', {})[key] = {
            'value':value, 'source':source.strip(), 'observation_period':period,
            'currency':ccy, 'unit':'shares' if key=='shares' else '元' if ccy else None,
            'kind':'USER_SUPPLIED_UNVERIFIED', 'status':'user_supplied_unverified',
            'user_supplied':True, 'parent_research_pack_id':parent_pack_id}
        data['user_overrides'] = list(dict.fromkeys([*data.get('user_overrides',[]),key]))
    if updates:
        data['parent_research_pack_id'] = parent_pack_id
        data['fetched_at'] = datetime.now(timezone.utc).isoformat()
        data.setdefault('notes',[]).append('本快照含用户补充字段，来源与期间已记录，尚未独立核验；原始快照保留。')
        data = derive(data)
        def number(key):
            value=data.get(key)
            return value if isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) else None
        shares, price, fcf, income, revenue, dps = (number(k) for k in ('shares','price','fcf','net_income','revenue','dps'))
        data['market_cap']=price*shares if price is not None and shares and shares>0 else None
        data['fcf_per_share']=fcf/shares if fcf is not None and shares and shares>0 else None
        data['eps_current_shares']=income/shares if income is not None and shares and shares>0 else None
        if data.get('eps_reported') is None: data['eps']=data['eps_current_shares']
        data['revenue_per_share']=revenue/shares if revenue is not None and shares and shares>0 else None
        from overview_metrics import build as overview_metrics
        data['dividend_yield']=overview_metrics(data)['dividend_yield']
        if isinstance(data.get('financials'),dict):
            data['financials']={key:data.get(key,value) for key,value in data['financials'].items()}
            data['financials']['div_yield']=data['dividend_yield']
        data['data_availability'] = data_provider.snapshot_availability(data)
        data['data_status'] = 'available' if data['data_availability']['quote'] and data['data_availability']['financials'] else 'partial'
    return data


@app.post("/api/stock/recompute")
async def api_recompute(request: Request):
    """Recalculate current frozen inputs; explicit supplements produce a new snapshot."""
    try:
        raw = await request.body()
        if len(raw)>65536: raise HTTPException(413,detail='重算请求不能超过64KB')
        body = json.loads(raw)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为 JSON")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="请求体需为 JSON 对象")
    code = body.get("code")
    params = body.get("params", {})
    if not code or not isinstance(params, dict):
        raise HTTPException(status_code=400, detail="缺少 code 或 params")
    try:
        from research_pack import get, build as freeze_pack
        pack_id=body.get('research_pack_id')
        if pack_id:
            data=(await run_in_threadpool(get, pack_id))['stock']
            if discovery_api.resolve(code)!=discovery_api.resolve(data['code']):
                raise ValueError('研究快照与股票代码不一致')
        else:
            data = await run_in_threadpool(data_provider.get_stock_data, code)
            pack_id=(await run_in_threadpool(freeze_pack, data))['id']
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    parent_pack_id = pack_id
    modern = any(key in body for key in ('assumptions','channel','simulation','reset_defaults','field_updates'))
    if modern:
        try:
            import math
            from unified_valuation import simulate
            if any(not isinstance(body.get(key,{}),dict) for key in ('assumptions','channel','simulation')):
                raise ValueError('假设、渠道和模拟参数须为对象')
            if not isinstance(body.get('reset_defaults',False),bool): raise ValueError('reset_defaults须为布尔值')
            data = _supplement_missing_fields(data, body.get('field_updates',[]), parent_pack_id)
            defaults = discovery_api.supplement(data)['default_assumptions']
            assumptions = dict(defaults) if body.get('reset_defaults') else {**defaults,**body.get('assumptions',{})}
            numeric = {'years','growth','terminal_growth','wacc','cost_equity','sustainable_roe','terminal_roe',
                       'peer_pe','peer_ps','peer_pb','target_peg','earnings_growth','peer_ev_ebitda','fcff',
                       'forward_profit','forward_years','peer_ev_sales','terminal_market','market_share',
                       'net_margin','future_shares','holding_discount','corporate_cost_pv','realizable_assets','total_claims'}
            for key in numeric & assumptions.keys():
                value=assumptions[key]
                if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
                    raise ValueError('假设须为有限数字：'+key)
            channel = {} if body.get('reset_defaults') else body.get('channel',{})
            sim = body.get('simulation',{})
            val = await run_in_threadpool(simulate,data,assumptions,channel,
                        runs=sim.get('runs',1000),seed=sim.get('seed',20260928),dispersion=sim.get('dispersion',1),
                        model=None if body.get('reset_defaults') else body.get('model') or None)
            val['industry_valuation'] = await run_in_threadpool(discovery_api.industry_valuation,data,{'assumptions':assumptions,'channel':channel})
            if body.get('field_updates'): pack_id = (await run_in_threadpool(freeze_pack,data))['id']
            pack = await run_in_threadpool(get,pack_id)
            result = {'data':data,'valuation':val,'industry_valuation':val['industry_valuation'],
                'default_assumptions':defaults,'research_pack_id':pack_id,'research_pack':pack,
                'parent_research_pack_id':parent_pack_id if pack_id!=parent_pack_id else None,
                'missing_fields':pack['missing_fields'],'module_errors':{},'ai_called':False}
            await run_in_threadpool(local_modules,result,data,val)
            await run_in_threadpool(optional_module,result,'learning',lambda: ll.build_learning_context(data,val))
            return JSONResponse(result)
        except (ValueError,TypeError,KeyError,OverflowError) as exc:
            raise HTTPException(400,detail=str(exc)) from exc
    # Compatibility for existing DCF/DDM callers.
    override = {}
    model_key = params.get("model", "dcf")  # dcf | ddm
    if model_key not in ("dcf", "ddm"):
        raise HTTPException(status_code=400, detail="model 只能是 dcf 或 ddm")
    # 仅允许覆盖白名单内的参数
    allowed = {
        "base_growth_mean", "base_growth_std", "wacc_mean", "wacc_std",
        "cost_equity_mean", "cost_equity_std", "terminal_growth_low",
        "terminal_growth_high", "stage1_years", "mc_runs",
    }
    over = {k: v for k, v in params.items() if k in allowed}
    override[model_key] = over
    if "base_growth_mean" in over or "base_growth_std" in over:
        override["_force_growth"] = model_key
    try:
        val = await run_in_threadpool(discovery_api.legacy_valuation, data, override)
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("recompute failed")
        raise HTTPException(status_code=500, detail=f"重算失败：{e}")
    try:
        mfi = await run_in_threadpool(enh.model_fragility, data, val)
    except Exception as exc:
        logger.warning("recompute sensitivity failed: %s", type(exc).__name__)
        mfi = {"available": False, "reason": "敏感性计算未完成，请重新分析或检查参数。"}
    return JSONResponse({"data": data, "valuation": val, "mfi": mfi, "research_pack_id": pack_id})


@app.post("/api/stock/backtest")
async def api_backtest(request: Request):
    """历史回测：在各年报披露时点重跑估值模型，对比实际走势（评估框架·回测与验证机制）。"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为 JSON")
    if not isinstance(body, dict):
        raise HTTPException(400, detail='请求须为 JSON 对象')
    code = body.get("code")
    if not code:
        raise HTTPException(status_code=400, detail="缺少 code")
    norm, market = data_provider.normalize_code(code)
    if market == "A":
        raise HTTPException(status_code=400,
                            detail="A股历史回测建设中（新浪年报历史序列接入中）；当前支持美股与港股")
    try:
        import math
        years = min(max(int(body.get("years", 8)), 4), 10)
        margin = float(body.get("margin", 0.15))
        if not math.isfinite(margin):raise ValueError()
        margin = min(max(margin, 0.0), 1.0)
        model = body.get('model') or ('DCF' if market=='US' else None)
        if model not in (None,'DCF','DDM'):raise ValueError()
    except (TypeError,ValueError,OverflowError):
        raise HTTPException(400,detail='请检查年数、安全边际及模型（DCF/DDM）')
    try:
        import backtest as bt
        res = await run_in_threadpool(bt.run_backtest, norm, market=market, years=years, margin=margin, model=model)
    except Exception as e:
        logger.exception("backtest failed")
        raise HTTPException(status_code=500, detail=f"回测失败：{e}")
    if res.get('status')=='insufficient_point_in_time_data':
        return JSONResponse(res)
    if res.get("error"):
        raise HTTPException(status_code=502, detail=res["error"])
    return JSONResponse(res)


@app.get("/api/economy/dashboard")
async def api_economy_dashboard():
    """经济观测表：实时宏观面板 + 美林时钟 + 三模型集成预测 + 因子暴露矩阵 + 冲击映射。"""
    try:
        import dynamic_economy as de
        return JSONResponse(await run_in_threadpool(de.dashboard))
    except Exception as e:
        logger.exception("economy dashboard failed")
        raise HTTPException(status_code=500, detail=f"经济面板失败：{e}")


@app.get("/api/economy/forecast_backtest")
async def api_economy_forecast_backtest(n_test: int = 8):
    """经济预测历史回测：walk-forward 逐点预测 vs 真实值 vs 朴素基线。"""
    try:
        import rolling_forecast
        return JSONResponse(await run_in_threadpool(rolling_forecast.current_validation))
    except Exception as e:
        logger.exception("economy forecast backtest failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.get('/api/economy/forecast_history')
def macro_forecast_history():
    import rolling_forecast
    return {'records':rolling_forecast.history(), 'refresh':rolling_forecast.scheduler_status()}


@app.get('/api/economy/forecast_history/{rid}')
def macro_forecast_version(rid: str):
    import rolling_forecast
    try:return rolling_forecast.get_record(rid)
    except LookupError as exc:raise HTTPException(404,detail=str(exc))
    except ValueError as exc:raise HTTPException(400,detail=str(exc))


@app.post('/api/economy/forecast_refresh')
async def macro_forecast_refresh(request: Request):
    discovery_api.require_local_origin(request)
    import rolling_forecast
    return await run_in_threadpool(rolling_forecast.refresh_once,False)


@app.get("/api/economy/snapshot")
async def api_economy_snapshot():
    """轻量宏观快照（专家流水线用）：实时数据 + 美林时钟相位，跳过耗时的预测计算。"""
    try:
        import dynamic_economy as de
        snap = await run_in_threadpool(de.fetch_macro)
        import rolling_forecast
        saved_forecasts = await run_in_threadpool(rolling_forecast.history)
        return JSONResponse({
            "snapshot": {
                "中国": {
                    "GDP 同比%": snap["china"]["gdp_yoy"],
                    "CPI 同比%": snap["china"]["cpi_yoy"],
                    "制造业 PMI": snap["china"]["pmi"],
                    "LPR 1Y%": snap["china"].get("lpr"),
                    "10Y 国债%": snap["china"].get("bond10y"),
                },
                "美国": {
                    "GDP%": snap["usa"]["gdp"],
                    "CPI 同比%": snap["usa"]["cpi_yoy"],
                    "10Y 国债%": snap["usa"].get("bond10y"),
                },
                "汇率": {"USDCNY": snap["fx"]["usdcny"]},
            },
            "clock": [de.clock_position(snap, "CN"), de.clock_position(snap, "US")],
            "as_of": snap["as_of"],
            "field_provenance": snap.get("field_provenance", {}),
            "forecast_id": saved_forecasts[0]['id'] if saved_forecasts else None,
            "note": "公司页仅显示宏观观察摘要；完整预测与历史检验统一在经济预测栏目。",
        })
    except Exception as e:
        logger.exception("economy snapshot failed")
        raise HTTPException(status_code=500, detail=f"宏观快照失败：{e}")


@app.post("/api/economy/scenario")
async def api_economy_scenario(request: Request):
    """情景推演器：四滑块（GDP/CPI/利率/汇率）+ 预设情景，输出行业影响矩阵与跨资产信号。"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为 JSON")
    try:
        def scenario(**params):
            import dynamic_economy as de
            return de.run_scenario(**params)
        def _f(v, lo, hi, dflt):
            try:
                return max(lo, min(hi, float(v)))
            except (TypeError, ValueError):
                return dflt
        res = await run_in_threadpool(scenario,
            gdp_delta=_f(body.get("gdp_delta"), -2.0, 2.0, 0.0),
            cpi_delta=_f(body.get("cpi_delta"), -1.0, 3.0, 0.0),
            rate_bp=_f(body.get("rate_bp"), -100, 100, 0.0),
            fx_pct=_f(body.get("fx_pct"), -5.0, 5.0, 0.0),
            preset=body.get("preset"),
            sector=body.get("sector"),
            name=body.get("name"),
        )
        return JSONResponse(res)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("economy scenario failed")
        raise HTTPException(status_code=500, detail=f"情景推演失败：{e}")


@app.get("/api/experts/masters")
def api_experts_masters():
    """列出所有可用大师 Prompt 模板（含语录数）"""
    try:
        import expert_prompts as ep
        import expert_rag as er
        kb = er.stats()
        masters = ep.list_masters()
        for m in masters:
            m["quotes"] = kb["masters"].get(m["key"], 0)
        return {"masters": masters, "kb_stats": kb}
    except Exception as e:
        logger.exception("experts masters failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/experts/council")
async def api_experts_council(request: Request):
    """专家流水线完整跑一次：6 分析师 → 研究经理多空 → 交易员 → 风控三派 → 组合经理"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为 JSON")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="请求体必须是 dict")
    try:
        import expert_graph as eg
        # 注入economy 上下文（如有 valuation 字段）
        stock = {
            "basic": body.get("basic", {}),
            "financials": body.get("financials", {}),
            "valuation": body.get("valuation", {}),
            "prefailure": body.get("prefailure", {}),
            "economy": body.get("economy", {}),
            "economy_snap": body.get("economy_snap", {}),
            "data_summary": body.get("data_summary", {}),
            "research_evidence": body.get("research_evidence", []),
        }
        # 为本地模板提供缺失字段默认值，避免 evidence 中大量 ?
        stock["basic"].setdefault("product", "?")
        res = await run_in_threadpool(eg.run_council, stock)
        return JSONResponse(res)
    except Exception as e:
        logger.exception("experts council failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/experts/master/{master_key}")
async def api_expert_single(master_key: str, request: Request):
    """单大师快速咨询：含 RAG 检索 + LLM 推理 + 本地回退"""
    try:
        body = await request.json() if request.headers.get("content-length") else {}
    except Exception:
        body = {}
    try:
        import expert_graph as eg
        stock = {
            "basic": body.get("basic", {}),
            "financials": body.get("financials", {}),
            "valuation": body.get("valuation", {}),
            "prefailure": body.get("prefailure", {}),
            "economy": body.get("economy", {}),
            "economy_snap": body.get("economy_snap", {}),
        }
        stock["basic"].setdefault("product", "?")
        use_llm = bool(body.get("use_llm", True))
        stock['research_evidence']=body.get('research_evidence',[])
        res = await run_in_threadpool(eg.run_single_master, master_key, stock, use_llm=use_llm)
        if "error" in res:
            raise HTTPException(status_code=404, detail=res["error"])
        return JSONResponse(res)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("expert single failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/experts/rag/search")
async def api_expert_rag_search(request: Request):
    """RAG 知识库检索（供前端调试/展示）"""
    try:
        body = await request.json()
        q = (body.get("q") or "").strip()
        if not q:
            raise HTTPException(status_code=400, detail="缺少 q 参数")
        k = min(max(int(body.get("k", 6)), 1), 12)
        kinds = body.get("kinds")  # 可选过滤
        def search():
            import expert_rag as er
            return {"q": q, "hits": er.search(q, k=k, kinds=kinds), "stats": er.stats()}
        return await run_in_threadpool(search)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/data/collect")
async def api_data_collect(request: Request):
    """采集个股新闻 + 券商研报（AKShare/东方财富），入库去重。"""
    try:
        body = await request.json() if request.headers.get("content-length") else {}
    except Exception:
        body = {}
    code = (body.get("code") or "").strip()
    if not code:
        raise HTTPException(status_code=400, detail="缺少 code")
    try:
        def collect():
            # The lazy import also initializes the local database.
            import data_hub
            return data_hub.collect(code, market=body.get("market") or "", name=body.get("name") or "")
        return await run_in_threadpool(collect)
    except Exception as e:
        logger.exception("data collect failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/data/records")
def api_data_records(code: str, kind: str = "", days: int = 180, limit: int = 200):
    if not code:
        raise HTTPException(status_code=400, detail="缺少 code")
    try:
        import data_hub
        return data_hub.list_records(code, kind=kind, days=days, limit=limit)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/data/note")
async def api_data_note(request: Request):
    """手动录入一手观察（门店排队/二手溢价/直播销量/本地见闻）。"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为 JSON")
    if not body.get("code"):
        raise HTTPException(status_code=400, detail="缺少 code")
    try:
        def save_note():
            import data_hub
            return data_hub.add_note(
                body["code"], kind=body.get("kind") or "manual",
                title=body.get("title") or "", content=body.get("content") or "",
                source=body.get("source") or "", url=body.get("url") or "",
                date=body.get("date") or "", tag=body.get("tag") or "")
        return await run_in_threadpool(save_note)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/data/metric")
async def api_data_metric(request: Request):
    """录入结构化指标时间序列（月销量/门店数/二手溢价率/社媒声量）。"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为 JSON")
    if not body.get("code") or not body.get("metric"):
        raise HTTPException(status_code=400, detail="缺少 code 或 metric")
    try:
        def save_metric():
            import data_hub
            return data_hub.add_metric(
                body["code"], body["metric"], body.get("value"),
                unit=body.get("unit") or "", date=body.get("date") or "",
                source=body.get("source") or "用户录入", note=body.get("note") or "")
        return await run_in_threadpool(save_metric)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/data/summary")
def api_data_summary(code: str, days: int = 180):
    """供专家流水线引用的证据摘要：情绪分布 + 标签分布 + 指标趋势 + 可点击来源。"""
    if not code:
        raise HTTPException(status_code=400, detail="缺少 code")
    try:
        import data_hub
        return data_hub.summary(code, days=days)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/stock/report/pdf")
@app.post("/api/stock/report/docx")
async def api_report_pdf(request: Request):
    """根据前端传来的分析结果 JSON 生成可下载的 PDF 报告。"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为分析结果 JSON")
    if isinstance(body, dict) and ('version' in body or 'code' in body):
        import report_export
        try:
            report = await run_in_threadpool(report_export.resolve, body.get('code'), body.get('version'))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        is_word=request.url.path.endswith('/docx')
        content = await run_in_threadpool(report_export.word if is_word else report_export.pdf, report)
        return Response(content=content, media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document' if is_word else 'application/pdf',
                        headers={'Content-Disposition': 'attachment; filename=IDOS_research.'+('docx' if is_word else 'pdf')})
    if request.url.path.endswith('/docx'):
        raise HTTPException(status_code=400,detail='Word 导出需选择已保存的研究报告版本')
    if not isinstance(body, dict) or not body.get("data"):
        raise HTTPException(status_code=400, detail="缺少 data 字段")
    try:
        pdf_bytes = await run_in_threadpool(pdf_report.build_pdf, body)
    except Exception as e:
        logger.exception("PDF 生成失败")
        raise HTTPException(status_code=500, detail=f"PDF 生成失败：{e}")
    code = (body.get("data") or {}).get("code") or "report"
    fname = f"IDOS_{code}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )


@app.post("/api/auth/register")
def api_register(username: str = Form(...), password: str = Form(...)):
    return auth.register(username, password)


@app.post("/api/auth/login")
def api_login(username: str = Form(...), password: str = Form(...)):
    return auth.login(username, password)


@app.get("/api/me")
async def api_me(request: Request):
    auth_header = request.headers.get("Authorization", "")
    token = auth_header.replace("Bearer ", "")
    user = auth.verify_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="无效或过期的令牌")
    return {"username": user}


@app.get("/api/payment/qrcode")
def api_payment(request: Request):
    auth_header = request.headers.get("Authorization", "")
    token = auth_header.replace("Bearer ", "")
    user = auth.verify_token(token) or "guest"
    return payment.build_qr(user)


@app.post("/api/stock/save")
async def api_save(request: Request):
    auth_header = request.headers.get("Authorization", "")
    token = auth_header.replace("Bearer ", "")
    user = auth.verify_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="请先登录")
    body = await request.json()
    await run_in_threadpool(auth.save_history, user, body.get("code"), body.get("model"), body)
    return {"ok": True}


# ---------- 压力测试沙盘（纯本地）----------
@app.post("/api/stock/stress")
def api_stress(
    code: str = Form(...),
    growth: float = Form(None),          # 永续增速 %（如 12 表示 12%）
    wacc: float = Form(None),            # 贴现率 %
    terminal: float = Form(None),       # 永续增长 TT %
    fcf_mult: float = Form(None),       # FCF 折损倍数（如 0.7）
    dps_mult: float = Form(None),       # 分红折损倍数
    multiple_mult: float = Form(None),  # 参考倍数冲击
    research_pack_id: str = Form(""),
    industry_params: str = Form(""),
    valuation_model: str = Form(""),
    mc_runs: int = Form(1000, ge=1, le=10000),
    seed: int = Form(20260928),
    dispersion: float = Form(1, ge=0, le=3),
):
    try:
        options = discovery_api.parse_industry_params(industry_params) or {}
        if research_pack_id:
            from research_pack import get
            data = get(research_pack_id)['stock']
            if discovery_api.resolve(code) != discovery_api.resolve(data['code']):
                raise ValueError('研究快照与股票代码不一致')
        else:
            data = data_provider.get_stock_data(discovery_api.resolve(code))
        from unified_valuation import simulate
        val = simulate(data, options.get('assumptions', {}), options.get('channel', {}),
                       runs=mc_runs, seed=seed, dispersion=dispersion, model=valuation_model or None)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    overrides = {}
    if growth is not None:
        overrides["growth"] = growth
    if wacc is not None:
        overrides["wacc"] = wacc
    if terminal is not None:
        overrides["terminal"] = terminal
    if fcf_mult is not None:
        overrides["fcf_mult"] = fcf_mult
    if dps_mult is not None:
        overrides["dps_mult"] = dps_mult
    if multiple_mult is not None:
        overrides["multiple_mult"] = multiple_mult
    try:
        result = st.run_stress(data, val, overrides)
        result['research_pack_id'] = research_pack_id or None
        return JSONResponse(result)
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("stress failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/stock/shock")
async def api_shock(
    code: str = Form(...),
    military: int = Form(0, ge=0, le=10),
    climate: int = Form(0, ge=0, le=10),
    economy: int = Form(0, ge=0, le=10),
    research_pack_id: str = Form(""),
):
    try:
        if research_pack_id:
            from research_pack import get
            data = (await run_in_threadpool(get, research_pack_id))['stock']
            if discovery_api.resolve(code) != discovery_api.resolve(data['code']):
                raise ValueError('研究快照与股票代码不一致')
        else:
            data = await run_in_threadpool(data_provider.get_stock_data, code)
        result = st.shock_matrix({'military': military, 'climate': climate, 'economy': economy}, data.get('price'))
        result.update(currency=data.get('currency'), base_price=data.get('price'), as_of=data.get('as_of'),
                      research_pack_id=research_pack_id or None)
        return JSONResponse(result)
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("shock failed")
        raise HTTPException(status_code=400, detail=str(e))


# ---------- 行业认知体系（纯本地）----------
@app.post("/api/industry/quiz")
async def api_quiz(sector: str = Form("")):
    return ind.get_quiz(sector)


@app.post("/api/industry/grade")
async def api_grade(request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为 JSON")
    try:
        return JSONResponse(ind.grade_quiz(body.get("sector", ""), body.get("answers", {})))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------- 自主学习闭环（纯本地）----------
@app.post("/api/learning/feedback")
def api_feedback(
    code: str = Form(""), regime: str = Form("neutral"),
    expected: str = Form(""), actual: str = Form(""),
    pnl_pct: float = Form(None), note: str = Form("")):
    try:
        ll.record_feedback(code, regime, expected, actual, pnl_pct, note)
        return {"ok": True, "stats": ll.get_feedback_stats()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/learning/strategies")
def api_strategies(regime: str = Form("neutral")):
    try:
        return {"regime": regime, "strategies": ll.list_strategies(regime)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/learning/outcome")
def api_outcome(strategy_id: int = Form(...), correct: bool = Form(...)):
    try:
        ll.record_outcome(strategy_id, correct)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------- 静态资源 ----------
@app.get("/")
def index():
    return FileResponse(discovery_api.APP_DIR / "upgrade" / "index.html",headers={'Cache-Control':'no-store'})


if os.path.isdir(STATIC):
    app.mount("/static", StaticFiles(directory=STATIC), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.HOST, port=config.PORT)
