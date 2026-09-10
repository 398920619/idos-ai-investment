"""IDOS 投资决策助手 - FastAPI 主程序"""
import os
import io
import logging
from fastapi import FastAPI, Request, Form, File, UploadFile, HTTPException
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
import market_scan as ms
import industry_chain as ichain
import auth
import payment
import sample_data
import pdf_report

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("idos.main")

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "..", "static")

app = FastAPI(title="IDOS 投资决策助手", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _read_upload_text(file: UploadFile):
    try:
        data = file.file.read()
        name = (file.filename or "").lower()
        if name.endswith(".docx"):
            try:
                from docx import Document
                d = Document(io.BytesIO(data))
                return "\n".join(p.text for p in d.paragraphs if p.text.strip())
            except Exception:
                return ""
        for enc in ("utf-8", "gbk", "latin-1"):
            try:
                return data.decode(enc)
            except Exception:
                continue
        return ""
    except Exception as e:
        logger.warning("upload read failed: %s", e)
        return ""


@app.get("/api/health")
def health():
    return {"status": "ok", "ai_ready": bool(config.DEEPSEEK_API_KEY),
            "data_mode": config.DATA_MODE}


@app.get("/api/samples")
def samples():
    return {"samples": sample_data.list_samples()}


@app.post("/api/stock/analyze")
async def analyze(
    code: str = Form(...),
    mode: str = Form("full"),           # full | quick
    include_ai: bool = Form(True),
    include_prefailure: bool = Form(True),
    rates: str = Form(""),              # 宏观 Regime 输入：up/flat/down
    inflation: str = Form(""),          # high/low/mid
    credit: str = Form(""),             # tight/loose/mid
    file: UploadFile = File(None),
):
    try:
        data = data_provider.get_stock_data(code)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    val = valuation.run_valuation(data)

    extra_context = ""
    if file is not None and file.filename:
        txt = _read_upload_text(file)
        if txt:
            extra_context = f"\n\n【用户上传补充材料({file.filename})】：\n{txt[:2000]}"

    result = {
        "data": data,
        "valuation": val,
        "upload_note": (file.filename if file and file.filename else None),
    }

    # —— 文档第一波增强模块（纯本地计算，各自独立容错）——
    for _name, _fn in (
        ("data_audit", lambda: enh.data_audit(data)),
        ("dupont", lambda: enh.dupont_and_cash(data)),
        ("mfi", lambda: enh.model_fragility(data, val)),
        ("decision_map", lambda: enh.decision_map(val, data)),
        ("survival_timeline", lambda: enh.survival_timeline(data, val)),
    ):
        try:
            result[_name] = _fn()
        except Exception as e:
            logger.warning("enhancement %s failed: %s", _name, e)

    if include_ai and mode in ("full", "quick"):
        rep = pf.generate_idos_report(data, val)
        if extra_context:
            # 用补充材料重新生成一次（仅在 full 时）
            if mode == "full":
                rep = pf.generate_idos_report(data, val)  # 本地/AI 已含 data；补充材料作为旁注
        result["idos_report"] = rep

    if include_prefailure and mode in ("full",):
        pr = pf.generate_prefailure(data, val)
        result["prefailure"] = pr

    # —— 文档第二波新模块（纯本地计算，不依赖 AI Key）——
    regime_inputs = None
    if rates or inflation or credit:
        regime_inputs = {"rates": rates, "inflation": inflation, "credit": credit}
    try:
        result["learning"] = ll.build_learning_context(data, val, regime_inputs)
        result["industry"] = ind.industry_card(data, val)
        result["industry_quiz"] = ind.get_quiz(data.get("sector"))
    except Exception as e:
        logger.warning("new modules failed: %s", e)

    # 产业链深度分析（腾讯等旗舰公司 curated，其余按行业骨架 generic）
    try:
        result["chain"] = ichain.get_chain_analysis(data)
    except Exception as e:
        logger.warning("chain analysis failed: %s", e)

    # 保存历史（若带 token）
    token = None
    # token 通过 header 传；这里简单从 form 不取，改由前端另存
    return JSONResponse(result)


@app.post("/api/stock/recompute")
async def api_recompute(request: Request):
    """用户覆盖 DCF/DDM 核心参数后重新跑估值（参数透明、可纠偏）。"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为 JSON")
    code = body.get("code")
    params = body.get("params", {})
    if not code or not isinstance(params, dict):
        raise HTTPException(status_code=400, detail="缺少 code 或 params")
    try:
        data = data_provider.get_stock_data(code)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    # 构造覆盖：用户给的 key 直接落到对应模型
    override = {"_force_growth": True}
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
    try:
        val = valuation.run_valuation(data, override)
    except Exception as e:
        logger.exception("recompute failed")
        raise HTTPException(status_code=500, detail=f"重算失败：{e}")
    return JSONResponse({"data": data, "valuation": val})


@app.post("/api/stock/backtest")
async def api_backtest(request: Request):
    """历史回测：在各年报披露时点重跑估值模型，对比实际走势（评估框架·回测与验证机制）。"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为 JSON")
    code = body.get("code")
    if not code:
        raise HTTPException(status_code=400, detail="缺少 code")
    norm, market = data_provider.normalize_code(code)
    if market == "A":
        raise HTTPException(status_code=400,
                            detail="A股历史回测建设中（新浪年报历史序列接入中）；当前支持美股与港股")
    years = min(max(int(body.get("years", 8)), 4), 10)
    margin = min(max(float(body.get("margin", 0.15)), 0.0), 1.0)
    try:
        import backtest as bt
        res = bt.run_backtest(norm, market=market, years=years, margin=margin)
    except Exception as e:
        logger.exception("backtest failed")
        raise HTTPException(status_code=500, detail=f"回测失败：{e}")
    if res.get("error"):
        raise HTTPException(status_code=502, detail=res["error"])
    return JSONResponse(res)


@app.get("/api/economy/dashboard")
async def api_economy_dashboard():
    """经济观测表：实时宏观面板 + 美林时钟 + 三模型集成预测 + 因子暴露矩阵 + 冲击映射。"""
    try:
        import dynamic_economy as de
        return JSONResponse(de.dashboard())
    except Exception as e:
        logger.exception("economy dashboard failed")
        raise HTTPException(status_code=500, detail=f"经济面板失败：{e}")


@app.get("/api/economy/forecast_backtest")
async def api_economy_forecast_backtest(n_test: int = 8):
    """经济预测历史回测：walk-forward 逐点预测 vs 真实值 vs 朴素基线。"""
    try:
        import dynamic_economy as de
        return JSONResponse(de.forecast_backtest(n_test=max(3, min(int(n_test), 24))))
    except Exception as e:
        logger.exception("economy forecast backtest failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/economy/snapshot")
async def api_economy_snapshot():
    """轻量宏观快照（专家流水线用）：实时数据 + 美林时钟相位，跳过耗时的预测计算。"""
    try:
        import dynamic_economy as de
        snap = de.fetch_macro()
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
        import dynamic_economy as de
        def _f(v, lo, hi, dflt):
            try:
                return max(lo, min(hi, float(v)))
            except (TypeError, ValueError):
                return dflt
        res = de.run_scenario(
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
async def api_experts_masters():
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
        }
        # 为本地模板提供缺失字段默认值，避免 evidence 中大量 ?
        stock["basic"].setdefault("product", "?")
        res = eg.run_council(stock)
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
        res = eg.run_single_master(master_key, stock, use_llm=use_llm)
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
        import expert_rag as er
        k = min(max(int(body.get("k", 6)), 1), 12)
        kinds = body.get("kinds")  # 可选过滤
        hits = er.search(q, k=k, kinds=kinds)
        return {"q": q, "hits": hits, "stats": er.stats()}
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
        import data_hub
        return data_hub.collect(code, market=body.get("market") or "", name=body.get("name") or "")
    except Exception as e:
        logger.exception("data collect failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/data/records")
async def api_data_records(code: str, kind: str = "", days: int = 180, limit: int = 200):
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
        import data_hub
        return data_hub.add_note(
            body["code"], kind=body.get("kind") or "manual",
            title=body.get("title") or "", content=body.get("content") or "",
            source=body.get("source") or "", url=body.get("url") or "",
            date=body.get("date") or "", tag=body.get("tag") or "")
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
        import data_hub
        return data_hub.add_metric(
            body["code"], body["metric"], body.get("value"),
            unit=body.get("unit") or "", date=body.get("date") or "",
            source=body.get("source") or "用户录入", note=body.get("note") or "")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/data/summary")
async def api_data_summary(code: str, days: int = 180):
    """供专家流水线引用的证据摘要：情绪分布 + 标签分布 + 指标趋势 + 可点击来源。"""
    if not code:
        raise HTTPException(status_code=400, detail="缺少 code")
    try:
        import data_hub
        return data_hub.summary(code, days=days)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/stock/report/pdf")
async def api_report_pdf(request: Request):
    """根据前端传来的分析结果 JSON 生成可下载的 PDF 报告。"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体需为分析结果 JSON")
    if not isinstance(body, dict) or not body.get("data"):
        raise HTTPException(status_code=400, detail="缺少 data 字段")
    try:
        pdf_bytes = pdf_report.build_pdf(body)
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
async def api_register(username: str = Form(...), password: str = Form(...)):
    return auth.register(username, password)


@app.post("/api/auth/login")
async def api_login(username: str = Form(...), password: str = Form(...)):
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
async def api_payment(request: Request):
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
    auth.save_history(user, body.get("code"), body.get("model"), body)
    return {"ok": True}


# ---------- 压力测试沙盘（纯本地）----------
@app.post("/api/stock/stress")
async def api_stress(
    code: str = Form(...),
    growth: float = Form(None),          # 永续增速 %（如 12 表示 12%）
    wacc: float = Form(None),            # 贴现率 %
    terminal: float = Form(None),       # 永续增长 TT %
    fcf_mult: float = Form(None),       # FCF 折损倍数（如 0.7）
    dps_mult: float = Form(None),       # 分红折损倍数
):
    try:
        data = data_provider.get_stock_data(code)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    val = valuation.run_valuation(data)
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
    try:
        return JSONResponse(st.run_stress(data, val, overrides))
    except Exception as e:
        logger.exception("stress failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/stock/shock")
async def api_shock(
    code: str = Form(...),
    military: int = Form(0),
    climate: int = Form(0),
    economy: int = Form(0),
):
    try:
        data = data_provider.get_stock_data(code)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    try:
        return JSONResponse(st.shock_matrix(
            {"military": military, "climate": climate, "economy": economy},
            data.get("price") or 0))
    except Exception as e:
        logger.exception("shock failed")
        raise HTTPException(status_code=500, detail=str(e))


# ---------- 全市场主动观测（扫描 A/港/美 买点候选）----------
@app.get("/api/market/scan")
async def api_market_scan(force: int = 0, top_n: int = 24):
    """扫描观测宇宙，按估值吸引力+质量+入场时机三维打分，返回买点候选名单。
    force=1 强制重扫；结果缓存 6 小时。"""
    try:
        payload = ms.scan_market(force=bool(force), top_n=max(8, min(int(top_n), 48)))
        return JSONResponse(payload)
    except Exception as e:
        logger.exception("market scan failed")
        raise HTTPException(status_code=500, detail=f"全市场扫描失败：{e}")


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
async def api_feedback(
    code: str = Form(""), regime: str = Form("neutral"),
    expected: str = Form(""), actual: str = Form(""),
    pnl_pct: float = Form(None), note: str = Form("")):
    try:
        ll.record_feedback(code, regime, expected, actual, pnl_pct, note)
        return {"ok": True, "stats": ll.get_feedback_stats()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/learning/strategies")
async def api_strategies(regime: str = Form("neutral")):
    try:
        return {"regime": regime, "strategies": ll.list_strategies(regime)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/learning/outcome")
async def api_outcome(strategy_id: int = Form(...), correct: bool = Form(...)):
    try:
        ll.record_outcome(strategy_id, correct)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------- 静态资源 ----------
@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))


if os.path.isdir(STATIC):
    app.mount("/static", StaticFiles(directory=STATIC), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.HOST, port=config.PORT)
