"""IDOS 增强模块（文档第一波落地）。

对应《IDOS系统_深度架构讨论v3》的核心「地基 + 反脆弱 + 决策闭环」模块，
全部为纯本地计算，不依赖任何外部 AI，杜绝幻觉。

包含：
  - data_audit        : 数据堡垒 / 原始数据审计快照（交叉验算 + 来源 + 时间戳）
  - dupont_and_cash   : 杜邦拆解 + 现金转化率 + 利润真实性验尸
  - model_fragility   : MFI 模型失效指数（估值对 WACC ±1% 的敏感度）
  - decision_map      : 决策触发地图（买入 / 持有 / 卖出区 + 仓位建议）
  - survival_timeline : 生存时间线压力测试（1/3/6/12 月连锁推演 + 防跌闸）
"""
import datetime
import hashlib
import json
import numpy as np


def _safe(x):
    return None if x is None else float(x)


# ---------------------------------------------------------------------------
# 1) 数据堡垒：原始数据审计快照
# ---------------------------------------------------------------------------
def data_audit(data: dict) -> dict:
    """生成「数据审计快照」：原始关键字段 + 来源 + 时间戳 + 交叉验算日志。
    对应文档第二篇「强制原始数据预览面板」与「四重数据校验」的自动化部分。"""
    logs = []
    price = _safe(data.get("price"))
    shares = _safe(data.get("shares"))
    net_income = _safe(data.get("net_income"))
    equity = _safe(data.get("equity"))
    revenue = _safe(data.get("revenue"))
    total_assets = _safe(data.get("total_assets"))
    ocf = _safe(data.get("ocf"))
    fcf = _safe(data.get("fcf"))
    roe_reported = _safe(data.get("roe"))
    eps = _safe(data.get("eps_reported") if data.get("eps_reported") is not None else data.get("eps"))
    dps = _safe(data.get("dps"))

    # 交叉验算 1：ROE = 净利润 / 净资产
    if net_income and equity:
        roe_calc = net_income / equity * 100
        if roe_reported is not None:
            diff = abs(roe_calc - roe_reported)
            ok = diff <= 0.5
            logs.append({
                "check": "ROE 验算",
                "formula": "净利润 / 净资产",
                "computed": round(roe_calc, 4),
                "reported": roe_reported,
                "status": "pass" if ok else "warn",
                "msg": ("一致" if ok else f"偏差 {diff:.4f}，超过 0.5% 阈值，建议人工复核"),
            })
        else:
            logs.append({"check": "ROE 验算", "formula": "净利润 / 净资产",
                          "computed": round(roe_calc, 4), "reported": None,
                          "status": "info", "msg": "已据净利润/净资产重算（原始未提供）"})

    # 交叉验算 2：每股指标
    if eps and net_income and shares:
        eps_calc = net_income / shares
        diff = abs(eps_calc - eps)
        logs.append({
            "check": "EPS 验算",
            "formula": "净利润 / 总股本",
            "computed": round(eps_calc, 4),
            "reported": eps,
            "status": "pass" if diff <= max(0.05, abs(eps) * 0.05) else "warn",
            "msg": "一致" if diff <= max(0.05, abs(eps) * 0.05) else f"偏差 {diff:.4f}",
        })

    # 交叉验算 3：单位嗅探（股本异常）
    if shares is not None:
        # 总股本以「股」计；若 < 1e6 明显异常（疑似单位错配）
        if shares < 1e6:
            logs.append({"check": "单位嗅探（股本）", "formula": "总股本",
                          "computed": shares, "reported": shares,
                          "status": "warn",
                          "msg": "总股本异常偏小（<100万股），疑似单位错配，已标红待核"})
        else:
            logs.append({"check": "单位嗅探（股本）", "formula": "总股本",
                          "computed": shares, "reported": shares,
                          "status": "pass", "msg": "数量级正常"})

    # 前向推导验证（DCF 跑飞护栏）：股价 / 每股估值倍数
    cur = data.get("currency", "CNY")
    snapshot = {
        "name": data.get("name"),
        "code": data.get("code"),
        "currency": cur,
        "as_of": data.get("as_of") or data.get("fetched_at") or "—",
        "fetched_at": data.get("fetched_at") or datetime.datetime.now().isoformat(timespec="seconds"),
        "data_source": data.get("data_source", "live"),
        "report_year": data.get("report_year"),
        "source_api": _source_api(data),
        "raw_fields": {
            "price": price,
            "shares": shares,
            "share_capital_cny": data.get("share_capital_cny"),
            "capex": data.get("capex"),
            "interest_bearing_debt": data.get("interest_bearing_debt"),
            "net_debt": data.get("net_debt"),
            "total_assets": total_assets,
            "net_income": net_income,
            "equity": equity,
            "revenue": revenue,
            "ocf": ocf,
            "fcf": fcf,
            "eps": eps,
            "dps": dps,
            "roe": roe_reported,
            "fcf_per_share": round(fcf / shares, 4) if (fcf and shares) else None,
        },
        "units_note": "金额单位：人民币/港元（与股价币种一致）；股本单位：股",
        "verification_log": logs,
    }
    # —— 数据快照版本控制（防篡改指纹）——
    # 文档要求：每次生成报告记录「API 版本号 + 毫秒级拉取时间戳 + 数据哈希值」。
    fp_fields = {
        "price": price, "shares": shares, "total_assets": total_assets,
        "net_income": net_income, "equity": equity, "revenue": revenue,
        "ocf": ocf, "fcf": fcf, "eps": eps, "dps": dps, "roe": roe_reported,
    }
    fp_fields = {k: v for k, v in fp_fields.items() if v is not None}
    fp_src = json.dumps(fp_fields, ensure_ascii=False, sort_keys=True, default=str)
    snapshot["fingerprint"] = {
        "api_version": "idos-data-audit/v1",
        "fetched_at_ms": int(datetime.datetime.now().timestamp() * 1000),
        "data_hash": hashlib.sha256(fp_src.encode("utf-8")).hexdigest()[:16],
        "hash_fields": sorted(fp_fields.keys()),
    }
    return snapshot


def _source_api(data: dict) -> str:
    m = data.get("market")
    if m == "HK":
        return "腾讯行情(qt.gtimg.cn) + AKShare 港股年报(stock_financial_hk_report_em)"
    if m == "A":
        return "腾讯行情(qt.gtimg.cn) + 新浪年报(stock_financial_report_sina)"
    return "数据源未知"


# ---------------------------------------------------------------------------
# 2) 反脆弱质疑层：杜邦 + 现金转化率 + 利润真实性验尸
# ---------------------------------------------------------------------------
def dupont_and_cash(data: dict) -> dict:
    """杜邦拆解 ROE = 净利率 × 资产周转率 × 权益乘数；现金转化率；利润真实性验尸。
    对应文档第四篇二「反脆弱质疑层」。"""
    net_income = _safe(data.get("net_income"))
    revenue = _safe(data.get("revenue"))
    total_assets = _safe(data.get("total_assets"))
    equity = _safe(data.get("equity"))
    ocf = _safe(data.get("ocf"))
    roe = _safe(data.get("roe"))

    res = {"available": False, "items": [], "cash_conversion": None,
           "profit_autopsy": None, "notes": []}

    if not (net_income and revenue and total_assets and equity):
        res["notes"].append("杜邦三因子所需字段（净利润/营收/总资产/净资产）不全，无法拆解，已跳过。")
        return res

    net_margin = net_income / revenue                       # 净利率
    asset_turn = revenue / total_assets                     # 资产周转率
    equity_mult = total_assets / equity                     # 权益乘数
    roe_rebuilt = net_margin * asset_turn * equity_mult     # 杜邦重建 ROE

    res["available"] = True
    res["items"] = [
        {"name": "净利率", "value": round(net_margin, 4),
         "interpret": "高=产品溢价/费用控制强"},
        {"name": "资产周转率", "value": round(asset_turn, 4),
         "interpret": "高=资产运营效率高"},
        {"name": "权益乘数", "value": round(equity_mult, 4),
         "interpret": "高=杠杆高、风险上升"},
    ]
    res["roe_rebuilt"] = round(roe_rebuilt * 100, 2)      # 统一百分比口径（22.23 = 22.23%）
    res["roe_reported"] = (round(roe, 2) if roe is not None and roe > 1
                          else round(roe * 100, 2) if roe is not None else None)

    # 利润真实性验尸：ROE 上升来自净利率（好）还是权益乘数（杠杆，风险）
    if equity_mult >= 2.5:
        driver = "杠杆驱动（权益乘数偏高）"
        warning = "ROE 含较高杠杆水分，若利率上行或资产质量恶化，ROE 易反向下坠。"
        res["notes"].append(warning)
    elif net_margin >= 0.15:
        driver = "盈利驱动（净利率扎实）"
        warning = None
    else:
        driver = "周转/均衡驱动"
        warning = None
    res["profit_autopsy"] = {
        "primary_driver": driver,
        "equity_multiplier": round(equity_mult, 4),
        "warning": warning,
    }

    # 现金转化率 = 经营现金流 / 净利润
    if ocf is not None and net_income:
        cc = ocf / net_income
        res["cash_conversion"] = round(cc, 4)
        if cc < 0.3 and roe is not None and roe > 0.15:
            res["notes"].append(
                f"现金转化率仅 {cc:.2f}，但 ROE 达 {roe:.2f}——「纸面利润」风险，系统强制扣分：利润含金量低。")
        elif cc < 0.7:
            res["notes"].append(f"现金转化率 {cc:.2f} 偏低，利润兑现为现金的能力一般。")
    return res


# ---------------------------------------------------------------------------
# 3) MFI：模型失效指数（估值对 WACC ±1% 的敏感度）
# ---------------------------------------------------------------------------
def model_fragility(data: dict, valuation: dict) -> dict:
    """模型失效指数 MFI：当折现率（WACC）变动 ±1% 时，估值中枢波动幅度。
    波动 > 50% 判定「极其脆弱」。对应文档第四篇二「强制运行 MFI」。"""
    import valuation as V

    sel = (valuation or {}).get("model")
    if sel not in ("DCF", "DUAL"):
        return {"available": False,
                "reason": "当前估值模型非 DCF/DUAL，MFI 仅对现金流贴现类模型有意义。"}

    dcf = (valuation or {}).get("dcf")
    if not dcf:
        return {"available": False, "reason": "缺少 DCF 输入参数。"}

    p = dict(dcf["inputs"])
    base_wacc = _safe(p.get("wacc_mean"))
    if base_wacc is None:
        return {"available": False, "reason": "缺少 WACC 基准。"}

    # 从已暴露的 inputs 还原蒙特卡洛参数（与 run_valuation 完全一致）
    g_mean = _safe(p.get("base_growth_mean")) or 0.0
    g_std = _safe(p.get("base_growth_std")) or 0.05
    w_std = _safe(p.get("wacc_std")) or 0.015
    seed = int(p.get("seed") or 42)              # 必须为 int，_safe 会转 float 触发 numpy 报错
    tg = p.get("terminal_growth_range") or [0.005, 0.03]
    tg_low, tg_high = tg[0], tg[1]
    mc_runs = int(_safe(p.get("runs")) or 10000)  # size 参数需 int
    stage1 = int(_safe(p.get("stage1_years")) or 5)
    t_df = _safe(p.get("fat_tail_df")) or 5
    tail_prob = _safe(p.get("tail_shock_prob")) or 0.05
    fcf0 = _safe(data.get("fcf")) or 0.0
    net_debt = _safe(data.get("net_debt")) or 0.0
    shares = _safe(data.get("shares")) or 0.0

    rng = np.random.default_rng(seed)
    base_vals = V.dcf_value_array(
        fcf0=fcf0, g=rng.normal(g_mean, g_std, mc_runs),
        w=rng.normal(base_wacc, w_std, mc_runs),
        gt=rng.uniform(tg_low, tg_high, mc_runs),
        years=stage1, net_debt=net_debt, shares=shares,
        df_t=t_df, tail_prob=tail_prob, rng=rng)
    base_median = float(np.median(base_vals[np.isfinite(base_vals)]))

    # WACC +1%
    rng2 = np.random.default_rng(seed)
    up_vals = V.dcf_value_array(
        fcf0=fcf0, g=rng2.normal(g_mean, g_std, mc_runs),
        w=rng2.normal(base_wacc + 0.01, w_std, mc_runs),
        gt=rng2.uniform(tg_low, tg_high, mc_runs),
        years=stage1, net_debt=net_debt, shares=shares,
        df_t=t_df, tail_prob=tail_prob, rng=rng2)
    up_median = float(np.median(up_vals[np.isfinite(up_vals)]))

    # WACC -1%
    rng3 = np.random.default_rng(seed)
    dn_vals = V.dcf_value_array(
        fcf0=fcf0, g=rng3.normal(g_mean, g_std, mc_runs),
        w=rng3.normal(base_wacc - 0.01, w_std, mc_runs),
        gt=rng3.uniform(tg_low, tg_high, mc_runs),
        years=stage1, net_debt=net_debt, shares=shares,
        df_t=t_df, tail_prob=tail_prob, rng=rng3)
    dn_median = float(np.median(dn_vals[np.isfinite(dn_vals)]))

    if base_median:
        sens_up = (up_median - base_median) / base_median
        sens_dn = (dn_median - base_median) / base_median
        max_swing = max(abs(sens_up), abs(sens_dn))
    else:
        max_swing = 0.0

    fragile = max_swing > 0.5
    return {
        "available": True,
        "base_wacc": round(base_wacc, 4),
        "base_median_value": round(base_median, 4),
        "wacc_plus_1pct_value": round(up_median, 4),
        "wacc_minus_1pct_value": round(dn_median, 4),
        "sensitivity_pct": round(max_swing * 100, 2),
        "verdict": "极其脆弱" if fragile else ("较敏感" if max_swing > 0.3 else "稳健"),
        "fragile": fragile,
        "note": ("折现率仅 ±1% 波动即导致估值大幅偏移，结论对假设高度敏感，建议结合安全边际保守使用。"
                 if fragile else "估值对折现率假设具备一定韧性。"),
    }


# ---------------------------------------------------------------------------
# 4) 决策触发地图
# ---------------------------------------------------------------------------
def decision_map(valuation: dict, data: dict) -> dict:
    """决策触发地图：基于蒙特卡洛情景价，划分买入/持有/卖出区并给仓位建议。
    对应文档第三篇五「决策触发地图」（极高优先级）。"""
    sc = (valuation or {}).get("scenarios")
    if not sc:
        return {"available": False, "reason": "无估值情景（模型 NONE）。"}
    price = _safe(data.get("price"))
    p10 = _safe(sc.get("pessimistic_p10"))
    p50 = _safe(sc.get("neutral_p50"))
    p90 = _safe(sc.get("optimistic_p90"))
    if not (price and p10 and p50 and p90):
        return {"available": False, "reason": "情景价缺失。"}

    # 阈值：买入线=悲观价(P10)，卖出线=乐观价(P90)
    buy_line = p10
    sell_line = p90
    mos = _safe(sc.get("margin_of_safety_p50"))  # 中性安全边际 %

    if price < buy_line:
        zone = "green"
        zone_cn = "绿色买入区"
        action = f"当前价低于悲观情景价 {buy_line:.2f}，安全边际充足 → 建议建仓"
        # 仓位：安全边际越高仓位越高，封顶 80%
        position = min(0.8, max(0.2, (mos or 0) / 100.0)) if mos else 0.4
        action += f" {int(position*100)}% 仓位"
    elif price > sell_line:
        zone = "red"
        zone_cn = "红色卖出区"
        action = f"当前价高于乐观情景价 {sell_line:.2f}，估值透支 → 建议减仓"
        position = 0.1
        action += f" 保留 {int(position*100)}% 观察仓"
    else:
        zone = "yellow"
        zone_cn = "黄色持有区"
        action = f"当前价处于悲观~乐观区间（{buy_line:.2f}~{sell_line:.2f}）→ 持有并监控"
        position = 0.3
        action += f" 维持 {int(position*100)}% 仓位"

    return {
        "available": True,
        "buy_line": round(buy_line, 4),
        "sell_line": round(sell_line, 4),
        "zone": zone,
        "zone_cn": zone_cn,
        "action": action,
        "suggested_position_pct": int(position * 100),
        "rebalance_rule": "若组合内该标的因上涨致仓位超限，自动触发卖出部分持仓再平衡。",
    }


# ---------------------------------------------------------------------------
# 5) 生存时间线压力测试
# ---------------------------------------------------------------------------
def survival_timeline(data: dict, valuation: dict) -> dict:
    """生存时间线压力测试：从核心驱动恶化出发，推演 1/3/6/12 月连锁「怎么死」，
    并给出防跌闸。对应文档第三篇三。基于规则的本地推演，不依赖 AI。"""
    sc = (valuation or {}).get("scenarios")
    p50 = _safe(sc.get("neutral_p50")) if sc else None
    price = _safe(data.get("price"))
    equity_mult = None
    # 用杜邦推权益乘数
    ta = _safe(data.get("total_assets")); eq = _safe(data.get("equity"))
    if ta and eq:
        equity_mult = ta / eq
    gross_margin_proxy = _safe(data.get("gross_margin"))  # 可能无
    debt_ratio = None
    tl = _safe(data.get("total_liab"))
    if tl and ta:
        debt_ratio = tl / ta

    # 基线估值（中性）
    base = p50 if p50 else price

    timeline = [
        {"month": 1, "trigger": "毛利率下降 2pct",
         "chain": "毛利压缩直接侵蚀净利率与自由现金流（FCF）。",
         "valuation_effect": "估值中枢下修约 -5%~-8%"},
        {"month": 3, "trigger": "FCF 转弱，研发投入被迫削减",
         "chain": "现金流紧张 → 砍研发/资本开支，中长期竞争力受损。",
         "valuation_effect": "成长假设下修，估值再下修约 -8%~-12%"},
        {"month": 6, "trigger": "核心产品 / 产能延期",
         "chain": "交付不及预期，市场预期恶化，戴维斯双杀启动。",
         "valuation_effect": "估值下修约 -15%~-25%"},
        {"month": 12, "trigger": "盈利证伪 / 股价腰斩",
         "chain": "逻辑崩塌，融资能力丧失，最坏情形触发债务连锁。",
         "valuation_effect": "累计下修可达 -40%~-55%"},
    ]

    # 累计下修（取中位路径）
    cum_drop = [0.07, 0.17, 0.35, 0.50]
    for i, t in enumerate(timeline):
        t["cumulative_drop_pct"] = int(cum_drop[i] * 100)
        t["projected_value"] = round(base * (1 - cum_drop[i]), 4) if base else None

    # 防跌闸（依据杠杆/负债率个性化）
    triggers = []
    if equity_mult and equity_mult >= 2.5:
        triggers.append("权益乘数≥2.5（高杠杆）：毛利率连续两季下滑 → 立即减仓 50%。")
    if debt_ratio and debt_ratio >= 0.6:
        triggers.append(f"资产负债率 {debt_ratio*100:.0f}%≥60%：任一评级下调或再融资受阻 → 清仓避险。")
    triggers.append("估值跌破悲观价(P10)且基本面无改善 → 触发认错止损，了结头寸。")
    triggers.append("模糊正确决策钟：最长持有观察期 12 个月，到期无论盈亏强制复盘。")

    return {
        "available": True,
        "base_value": round(base, 4) if base else None,
        "currency": data.get("currency", "CNY"),
        "timeline": timeline,
        "circuit_breakers": triggers,
        "summary": "本测试为生存推演（非概率预测）：聚焦「如何失败」并预设防跌闸，而非「值多少」。",
    }
