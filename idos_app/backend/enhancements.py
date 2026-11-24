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
import copy
import hashlib
import json
import math
from valuation_currency import currency_context


def _safe(x):
    try:
        return float(x) if x is not None and not isinstance(x, bool) and math.isfinite(float(x)) else None
    except (TypeError, ValueError, OverflowError):
        return None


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
    if net_income is not None and equity and equity > 0:
        roe_calc = net_income / equity * 100
        if roe_reported is not None:
            diff = abs(roe_calc - roe_reported)
            ok = diff <= 0.5
            logs.append({
                "check": "ROE 口径对照",
                "formula": "净利润 / 净资产",
                "computed": round(roe_calc, 4),
                "reported": roe_reported,
                "status": "info",
                "msg": "期末净资产算术对照；披露 ROE 可能使用平均净资产或不同期间，差异不能直接判错",
            })
        else:
            logs.append({"check": "ROE 口径对照", "formula": "净利润 / 净资产",
                          "computed": round(roe_calc, 4), "reported": None,
                          "status": "info", "msg": "已据净利润/净资产重算（原始未提供）"})

    # 交叉验算 2：每股指标
    if eps is not None and net_income is not None and shares and shares > 0:
        eps_calc = net_income / shares
        diff = abs(eps_calc - eps)
        logs.append({
            "check": "EPS 口径对照",
            "formula": "净利润 / 总股本",
            "computed": round(eps_calc, 4),
            "reported": eps,
            "status": "info",
            "msg": "当前股数算术对照；披露 EPS 使用期间加权平均股数及普通股股东利润，需核验期间和归属，差异不能直接判错",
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
            "fcf_per_share": round(fcf / shares, 4) if (fcf is not None and shares and shares > 0) else None,
        },
        "units_note": "财报金额："+str(data.get('financial_currency') or data.get('currency') or '待核验')+"；股价："+str(data.get('currency') or '待核验')+"；股数单位：股。币种不同不能直接比较。",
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
    sources = sorted({str(meta.get('source')) for meta in (data.get('field_provenance') or {}).values()
                      if isinstance(meta, dict) and meta.get('source')})
    if sources:
        return '逐字段来源：' + '；'.join(sources)
    m = data.get("market")
    if m == "HK":
        return "腾讯行情(qt.gtimg.cn) + AKShare 港股年报(stock_financial_hk_report_em)"
    if m == "A":
        return "腾讯行情(qt.gtimg.cn) + 新浪年报(stock_financial_report_sina)"
    return "逐字段来源待核验（快照来源：" + str(data.get("data_source") or "未声明") + "）"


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

    if net_income is None or any(v is None or v <= 0 for v in (revenue, total_assets, equity)):
        res["notes"].append("缺少净利润或正的营收、总资产、净资产，暂不拆解。")
        return res
    keys = ('net_income', 'revenue', 'total_assets', 'equity')
    provenance = data.get('field_provenance') or {}
    for dimension in ('period', 'currency', 'unit'):
        values = {str((provenance.get(k) or {}).get('observation_period' if dimension == 'period' else dimension) or
                      (provenance.get(k) or {}).get(dimension) or '') for k in keys}
        values.discard('')
        if len(values) > 1:
            res['notes'].append('输入口径不一致：' + dimension + '，暂不拆解。')
            return res
    net_margin, asset_turn, equity_mult = net_income / revenue, revenue / total_assets, total_assets / equity
    res['available'] = True
    res['items'] = [
        {'name': '归母利润 / 收入', 'value': round(net_margin, 4), 'format': 'percent', 'interpret': '不是合并净利率或经营利润率'},
        {'name': '收入 / 期末总资产', 'value': round(asset_turn, 4), 'interpret': '期末余额近似，未使用平均资产'},
        {'name': '期末总资产 / 归母净资产', 'value': round(equity_mult, 4), 'interpret': '含少数股东权益影响，不直接判定风险'},
    ]
    res['roe_rebuilt'] = round(net_income / equity * 100, 2)
    res['roe_reported'] = round(roe, 2) if roe is not None else None
    res['profit_autopsy'] = {'primary_driver': '单期数据不足以判断 ROE 变动驱动', 'equity_multiplier': round(equity_mult, 4), 'warning': None}
    res['notes'].append('上述乘积为归母净利润 / 期末归母净资产；不等于平均净资产 ROE。期间和单位未逐字段声明时沿用快照，仍需原文核验。')
    from financial_quality import build_financial_quality
    quality = build_financial_quality(data)
    cash = next((c for c in quality['cards'] if c['id'] == 'cash_conversion'), None)
    gap = next((c for c in quality['gaps'] if c['id'] == 'cash_conversion'), None)
    if data.get('is_financial'):
        res['cash_conversion_note'] = '金融企业不采用通用现金转化率评价。'
    elif cash:
        res['cash_conversion'] = round(cash['value'], 4)
        res['cash_conversion_note'] = cash['interpretation']
    else:
        res['cash_conversion_note'] = (gap or {}).get('reason', '合并净利润口径未核验')
    return res


# ---------------------------------------------------------------------------
# 3) MFI：模型失效指数（估值对 WACC ±1% 的敏感度）
# ---------------------------------------------------------------------------
def model_fragility(data: dict, valuation: dict) -> dict:
    """Replay the current DCF distribution with WACC shifted by ±1 percentage point."""
    from unified_valuation import simulate, snapshot_hash

    val = valuation or {}
    model = val.get('model')
    result = {'available': False, 'model': model, 'currency': val.get('currency')}

    def unavailable(reason):
        return {**result, 'reason': reason}

    def finite(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    def median(simulation):
        value = (simulation.get('scenarios') or {}).get('neutral_p50')
        return value if finite(value) else None

    if model not in ('DCF', '路径DCF'):
        return unavailable('当前模型不使用 WACC；敏感性分析仅适用于 DCF 或路径DCF。')
    if not val.get('unified'):
        return unavailable('缺少统一估值结果，请重新分析后计算敏感性。')
    if val.get('source_snapshot_hash') != snapshot_hash(data):
        return unavailable('敏感性分析与基准研究快照不一致，请使用同一快照重算。')
    context = currency_context(data, val)
    if not context['valuation_ready']:
        return unavailable(context['comparison_reason'])
    if not isinstance(val.get('assumptions'), dict) or not isinstance(val.get('channel'), dict):
        return unavailable('缺少统一估值的有效假设或渠道参数。')
    cfg = val.get('simulation')
    if not isinstance(cfg, dict) or any(key not in cfg for key in ('runs', 'seed', 'dispersion')):
        return unavailable('缺少基准模拟次数、种子或扰动幅度。')
    base_median = median(val)
    if base_median is None or base_median <= 0:
        return unavailable('基准估值分布缺失或中位数非正，无法计算百分比敏感性。')

    try:
        assumptions = copy.deepcopy(val['assumptions'])
        stock = copy.deepcopy(data)
        # simulate() exposes effective base assumptions. Apply only its stock
        # overrides and remove the scenario wrapper so a WACC shift is not reset.
        center = assumptions.pop('scenarios', {}).get('base', {})
        stock.update(copy.deepcopy(center.get('stock', {})))
        base_wacc = assumptions.get('wacc')
        if not finite(base_wacc):
            return unavailable('缺少有效 WACC 基准。')
        channel = copy.deepcopy(val['channel'])

        def replay(wacc):
            return simulate(stock, {**assumptions, 'wacc': wacc}, channel,
                            runs=cfg['runs'], seed=cfg['seed'], dispersion=cfg['dispersion'], model=model)

        replayed = replay(base_wacc)
        replayed_median = median(replayed)
        if replayed_median is None or not math.isclose(replayed_median, base_median, rel_tol=1e-10, abs_tol=1e-10):
            return unavailable('基准估值无法按当前快照和参数复现，请先重新分析。')
        values = []
        for change, label in ((.01, '+1'), (-.01, '-1')):
            shifted = replay(base_wacc + change)
            value = median(shifted)
            if value is None:
                reasons = '；'.join(shifted.get('selection', {}).get('reasons', []))
                return unavailable(f'WACC {label} 个百分点后模型不可用：' + (reasons or '参数越界或模拟分布无效。'))
            values.append(value)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        return unavailable('敏感性参数或模型不可用：' + str(exc))

    up_median, down_median = values
    max_swing = max(abs(up_median / base_median - 1), abs(down_median / base_median - 1))
    fragile = max_swing > .5
    return {**result, 'available': True, 'source_snapshot_hash': val['source_snapshot_hash'],
            'simulation': {key: cfg[key] for key in ('runs', 'seed', 'dispersion')},
            'base_wacc': base_wacc, 'base_median_value': base_median,
            'wacc_plus_1pct_value': up_median, 'wacc_minus_1pct_value': down_median,
            'sensitivity_pct': round(max_swing * 100, 2), 'fragile': fragile,
            'verdict': '极其脆弱' if fragile else ('较敏感' if max_swing > .3 else '较低敏感度'),
            'note': '同一快照、模型及模拟配置，仅改变 WACC ±1 个百分点；该敏感度不是模型可靠性或投资胜率。'}


# ---------------------------------------------------------------------------
# 4) 决策触发地图
# ---------------------------------------------------------------------------
def decision_map(valuation: dict, data: dict) -> dict:
    """决策触发地图：基于蒙特卡洛情景价，划分买入/持有/卖出区并给仓位建议。
    对应文档第三篇五「决策触发地图」（极高优先级）。"""
    context = currency_context(data, valuation)
    if not context['price_comparable']:
        return {'available': False, 'reason': context['comparison_reason'], **context}
    sc = (valuation or {}).get("scenarios")
    if not sc:
        return {"available": False, "reason": "无估值情景（模型 NONE）。"}
    price = _safe(data.get("price"))
    p10 = _safe(sc.get("pessimistic_p10"))
    p50 = _safe(sc.get("neutral_p50"))
    p90 = _safe(sc.get("optimistic_p90"))
    if price is None or price <= 0 or any(x is None for x in (p10, p50, p90)):
        return {"available": False, "reason": "情景价缺失。"}

    # 阈值：买入线=悲观价(P10)，卖出线=乐观价(P90)
    buy_line = p10
    sell_line = p90
    if price < buy_line:
        zone, zone_cn = "green", "低于模拟 P10"
        action = "当前估值假设下价格较低；不能据此推导真实胜率或仓位"
    elif price > sell_line:
        zone, zone_cn = "red", "高于模拟 P90"
        action = "当前估值假设下价格较高；需核验增长和折现率"
    else:
        zone, zone_cn = "yellow", "位于模拟 P10–P90 区间"
        action = "估值区间不构成持有或仓位指令"

    return {
        "available": True,
        "buy_line": round(buy_line, 4),
        'currency': context['currency'],
        "sell_line": round(sell_line, 4),
        "zone": zone,
        "zone_cn": zone_cn,
        "action": action,
        "suggested_position_pct": None,
        "position_method": "凯利情景计算；需用户提供同一持有期下的胜率及盈亏依据",
        "rebalance_rule": "达到自设上限后提示人工复核；系统不会自动交易。",
    }


# ---------------------------------------------------------------------------
# 5) 生存时间线压力测试
# ---------------------------------------------------------------------------
def survival_timeline(data: dict, valuation: dict) -> dict:
    """生存时间线压力测试：从核心驱动恶化出发，推演 1/3/6/12 月连锁「怎么死」，
    并给出防跌闸。对应文档第三篇三。基于规则的本地推演，不依赖 AI。"""
    sc = (valuation or {}).get("scenarios")
    context = currency_context(data, valuation)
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
    use_valuation = bool(p50 and context['valuation_ready'] and context['currency'] != 'UNKNOWN')
    base = p50 if use_valuation else price if context['quote_currency'] != 'UNKNOWN' else None
    base_currency = context['currency'] if use_valuation else context['quote_currency']

    net_debt = _safe(data.get("net_debt"))
    is_net_cash = net_debt is not None and net_debt < 0
    if is_net_cash:
        timeline = [
            {"month": 1, "trigger": "终端需求走弱 / 渠道动销放缓",
             "chain": "渠道库存累积压制批价，毛利率与预收/合同负债承压。",
             "valuation_effect": "估值中枢下修约 -5%~-8%"},
            {"month": 3, "trigger": "盈利预期下调，提价逻辑受阻",
             "chain": "净现金结构提供财务缓冲，但增长中枢下移导致估值倍数回落。",
             "valuation_effect": "成长假设下修，估值再下修约 -8%~-12%"},
            {"month": 6, "trigger": "核心单品量价承压 / 资本配置效率下降",
             "chain": "业绩增速不及预期，市场重新定价长期 ROE 与分红持续性，触发戴维斯双杀。",
             "valuation_effect": "估值下修约 -15%~-25%"},
            {"month": 12, "trigger": "高增长叙事证伪 / 估值向成熟低增长回归",
             "chain": "虽无债务违约链条，但盈利与估值双杀仍可能导致较大回撤。",
             "valuation_effect": "累计下修可达 -40%~-55%"},
        ]
    else:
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
        triggers.append("权益乘数较高：结合行业、平均资产和融资结构复核，不能凭单一阈值决定仓位。")
    if debt_ratio and debt_ratio >= 0.6:
        triggers.append(f"资产负债率 {debt_ratio*100:.0f}%：复核债务期限、流动性及再融资条件；行业差异需单独考虑。")
    if context['price_comparable']:
        triggers.append("价格低于模拟 P10 时重新核验模型假设和基本面；分位数不是止损价或交易指令。")
    else:
        triggers.append(context['comparison_reason'])
    triggers.append("建议设置财报更新及重大事件复核节点，观察期限由研究计划决定。")

    return {
        "available": True,
        "base_value": round(base, 4) if base else None,
        "currency": base_currency,
        'base_kind': 'valuation' if use_valuation else 'quote',
        'price_comparable': context['price_comparable'],
        "timeline": timeline,
        "circuit_breakers": triggers,
        "summary": "教学压力路径：下表事件及累计下修 7% / 17% / 35% / 50% 是预设示例，没有按本公司经营数据推导，不是事件预测或模型重算。实际参数冲击请使用上方沙盘；防跌闸仅供制定个人复核规则。",
    }
