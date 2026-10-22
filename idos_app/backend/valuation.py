"""估值引擎：DCF/DDM 自动选型 + 两阶段模型 + 蒙特卡洛(含肥尾)。
铁律：所有数值由代码计算，AI 仅解读，杜绝幻觉。
"""
import numpy as np
import config


def _student_t(size, df, rng):
    """Student-t 采样（无需 scipy），用于制造中等肥尾。"""
    z = rng.standard_normal(size)
    v = rng.chisquare(df, size) / df
    return z / np.sqrt(v)


def _geometric_sum(ratio, years):
    """sum_{t=1..years} ratio^t，向量化，处理 ratio≈1。"""
    ratio = np.asarray(ratio, dtype=float)
    s = np.empty_like(ratio)
    mask = np.isclose(ratio, 1.0)
    s[~mask] = ratio[~mask] * (1 - ratio[~mask] ** years) / (1 - ratio[~mask])
    s[mask] = years * ratio[mask]
    return s


def dcf_value_array(fcf0, g, w, gt, years, net_debt, shares, df_t, tail_prob, rng):
    N = g.shape[0]
    # 极端崩溃情景注入（制造左尾；中等肥尾由正态+崩溃冲击共同体现）
    shock = rng.random(N) < tail_prob
    g_shock = np.where(shock, -0.25 - rng.random(N) * 0.25, g)      # 增长转负 -25%~-50%
    w_shock = np.where(shock, w + 0.03 + rng.random(N) * 0.04, w)   # WACC 飙升
    g_use = g_shock
    w_use = np.maximum(w_shock, gt + 0.005)  # 保证 WACC > 永续增长
    ratio = (1 + g_use) / (1 + w_use)
    pv_explicit = fcf0 * _geometric_sum(ratio, years)
    tv = fcf0 * (1 + g_use) ** years * (1 + gt) / (w_use - gt)
    pv_tv = tv / (1 + w_use) ** years
    equity = pv_explicit + pv_tv - net_debt
    value = equity / shares
    return np.where(np.isfinite(value), value, np.nan)


def ddm_value_array(dps0, g, r, gt, years, shares, df_t, tail_prob, rng):
    N = g.shape[0]
    shock = rng.random(N) < tail_prob
    g_shock = np.where(shock, -0.20 - rng.random(N) * 0.30, g)
    r_shock = np.where(shock, r + 0.03 + rng.random(N) * 0.04, r)
    g_use = g_shock
    r_use = np.maximum(r_shock, gt + 0.005)
    ratio = (1 + g_use) / (1 + r_use)
    pv_div = dps0 * _geometric_sum(ratio, years)
    tv = dps0 * (1 + g_use) ** years * (1 + gt) / (r_use - gt)
    pv_tv = tv / (1 + r_use) ** years
    # dps0 已是每股股利，结果直接为每股价值，无需再除以 shares
    value = (pv_div + pv_tv)
    return np.where(np.isfinite(value), value, np.nan)


def _stats(arr, price):
    arr = arr[np.isfinite(arr)]
    if len(arr) == 0:
        return None
    p = lambda q: float(np.percentile(arr, q))
    mean = float(np.mean(arr))
    median = p(50)
    return {
        "mean": round(mean, 4),
        "p5": round(p(5), 4),
        "p10": round(p(10), 4),
        "p50": round(median, 4),
        "p90": round(p(90), 4),
        "p95": round(p(95), 4),
        "min": round(float(np.min(arr)), 4),
        "max": round(float(np.max(arr)), 4),
        "prob_above_price": round(float(np.mean(arr > price)) * 100, 2),
        "margin_of_safety_p50": round((median - price) / price * 100, 2) if price else None,
    }


def _histogram(arr, bins=31):
    arr = arr[np.isfinite(arr)]
    if len(arr) == 0:
        return {"bins": [], "counts": []}
    counts, edges = np.histogram(arr, bins=bins)
    centers = (edges[:-1] + edges[1:]) / 2
    return {"bins": [round(float(c), 4) for c in centers],
            "counts": [int(c) for c in counts]}


def _run_dcf(data, p, rng):
    fcf0 = float(data["fcf"])
    shares = float(data["shares"])
    net_debt = float(data.get("net_debt") or 0)
    N = p["mc_runs"]
    g = rng.normal(p["base_growth_mean"], p["base_growth_std"], N)
    w = rng.normal(p["wacc_mean"], p["wacc_std"], N)
    gt = rng.uniform(p["terminal_growth_low"], p["terminal_growth_high"], N)
    vals = dcf_value_array(fcf0, g, w, gt, p["stage1_years"], net_debt, shares,
                           p["t_df"], p["tail_shock_prob"], rng)
    price = float(data["price"])
    stats = _stats(vals, price)
    hist = _histogram(vals)
    return {
        "model": "DCF",
        "inputs": {
            "fcf0_per_share": round(fcf0 / shares, 4) if shares else None,
            "base_growth_mean": p["base_growth_mean"],
            "base_growth_std": p["base_growth_std"],
            "wacc_mean": p["wacc_mean"],
            "wacc_std": p["wacc_std"],
            "seed": p["seed"],
            "terminal_growth_range": [p["terminal_growth_low"], p["terminal_growth_high"]],
            "stage1_years": p["stage1_years"],
            "net_debt_per_share": round(net_debt / shares, 4) if shares else None,
            "runs": N, "fat_tail_df": p["t_df"], "tail_shock_prob": p["tail_shock_prob"],
        },
        "stats": stats, "histogram": hist, "values": vals,
    }


def _run_ddm(data, p, rng):
    dps0 = float(data["dps"])
    shares = float(data.get("shares") or 0)
    N = p["mc_runs"]
    g = rng.normal(p["base_growth_mean"], p["base_growth_std"], N)
    r = rng.normal(p["cost_equity_mean"], p["cost_equity_std"], N)
    gt = rng.uniform(p["terminal_growth_low"], p["terminal_growth_high"], N)
    vals = ddm_value_array(dps0, g, r, gt, p["stage1_years"], shares,
                           p["t_df"], p["tail_shock_prob"], rng)
    price = float(data["price"])
    stats = _stats(vals, price)
    hist = _histogram(vals)
    return {
        "model": "DDM",
        "inputs": {
            "dps0": dps0,
            "base_growth_mean": p["base_growth_mean"],
            "base_growth_std": p["base_growth_std"],
            "cost_equity_std": p["cost_equity_std"],
            "cost_equity_mean": p["cost_equity_mean"],
            "terminal_growth_range": [p["terminal_growth_low"], p["terminal_growth_high"]],
            "stage1_years": p["stage1_years"],
            "runs": N, "fat_tail_df": p["t_df"], "tail_shock_prob": p["tail_shock_prob"],
        },
        "stats": stats, "histogram": hist, "values": vals,
    }


def derive_growth(data, default_mean, fallback_std=0.05):
    """由基本面推导可持续增速 g = ROE × 留存率(1-派息率)，并做合理封顶。
    这样估值真正跟随公司质量，而不是千篇一律的固定假设。
    注意：roe 为百分比口径（22.23 表示 22.23%），payout_ratio 为小数（0.4 表示 40%）。"""
    roe = data.get("roe")
    payout = data.get("payout_ratio")
    if roe is not None and payout is not None:
        roe_f = float(roe) / 100.0   # 输入单位明确为百分比
        retention = max(0.0, 1.0 - min(float(payout), 1.0))            # 派息率>100% 时留存率封底为0
        g = roe_f * retention
        g = max(0.0, min(g, 0.20))                       # 长期增速合理上限 20%
        g_std = max(0.03, abs(g) * 0.4)
        return float(g), float(g_std)
    return float(default_mean), float(fallback_std)


def select_valuation_model(data):
    fcf = data.get("fcf")
    if not data.get("shares") or data["shares"] <= 0 or data.get("dcf_blocked_reason"):
        fcf = None  # 缺少有效股数，无法计算每股 DCF。
    dps = data.get("dps")
    payout = data.get("payout_ratio")
    roe = data.get("roe")
    is_fin = data.get("is_financial")
    reasons = []
    if is_fin:
        reasons.append("金融机构（银行/保险）经营现金流与分红结构特殊，DCF 的自由现金流与 DDM 的股利政策均不适用；建议改用 PB-ROE 或 内含价值(EV) 框架。")
        return {"model": "NONE", "applicable": ["PB-ROE", "EV(内含价值)"], "reasons": reasons}
    if fcf and fcf > 0 and (not dps or dps <= 0):
        return {"model": "DCF", "reasons": ["自由现金流与股数可用，但缺少有效每股股利，仅运行 DCF。"]}
    if fcf and fcf > 0 and (payout is None or payout < 0.3):
        reasons.append("自由现金流为正且分红率偏低(<30%)，成长再投资特征明显 → 适用 DCF（现金流贴现）。")
        return {"model": "DCF", "reasons": reasons}
    if dps and dps > 0 and payout and payout >= 0.5 and roe and 10 <= roe <= 25:
        reasons.append("分红率高(≥50%)且 ROE 稳定(10%~25%)，盈利可预测 → 适用 DDM（股利贴现）。")
        return {"model": "DDM", "reasons": reasons}
    if fcf and fcf > 0 and payout and 0.3 <= payout < 0.5:
        reasons.append("自由现金流为正且分红率中等(30%~50%)，两种模型均有参考意义 → 双模型并行(DCF+DDM)。")
        return {"model": "DUAL" if dps and dps > 0 else "DCF", "reasons": reasons}
    if fcf and fcf > 0 and payout and payout >= 0.5:
        reasons.append("自由现金流为正且高分红（即使 ROE 超出经典区间），消费蓝筹特征 → 双模型并行(DCF+DDM)互相校验。")
        return {"model": "DUAL" if dps and dps > 0 else "DCF", "reasons": reasons}
    if dps and dps > 0 and payout and payout >= 0.3:
        reasons.append("有稳定股利且分红率≥30% → 适用 DDM。")
        return {"model": "DDM", "reasons": reasons}
    if data.get("fcf") and data["fcf"] > 0 and (not data.get("shares") or data["shares"] <= 0):
        return {"model": "NONE", "reasons": ["已取得现金流，但缺少有效总发行股数，无法计算每股 DCF；请重新获取数据。"], "missing_fields": ["shares"]}
    if data.get("dcf_blocked_reason"):
        return {"model": "NONE", "reasons": [data["dcf_blocked_reason"]]}
    reasons.append("既无稳健自由现金流，也无有意义的分红，DCF/DDM 均缺乏可依赖的基数 → 当前不适用，建议用 PS/期权价值/赛道预期等非贴现框架，或补充财报数据。")
    return {"model": "NONE", "applicable": ["PS(市销率)", "赛道预期", "实物期权"], "reasons": reasons}


def _validate_params(params):
    """在分配模拟数组前校验参数，避免无效输入和无界资源消耗。"""
    for key, value in params.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
            raise ValueError(f"{key} 必须为有限数值")
    for key, low, high in (("mc_runs", 100, 100000), ("stage1_years", 1, 50)):
        value = params[key]
        if not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"{key} 必须为 {low} 到 {high} 的整数")
    for key in ("base_growth_std", "wacc_std", "cost_equity_std"):
        if key in params and not 0 <= params[key] <= 1:
            raise ValueError(f"{key} 必须在 0 到 1 之间")
    if not -1 < params["base_growth_mean"] <= 1:
        raise ValueError("base_growth_mean 必须大于 -1 且不超过 1")
    low, high = params["terminal_growth_low"], params["terminal_growth_high"]
    if not -1 < low <= high < 1:
        raise ValueError("永续增长上下界必须满足 -1 < low <= high < 1")
    rate = params.get("wacc_mean", params.get("cost_equity_mean"))
    if not 0 < rate <= 1 or rate <= high:
        raise ValueError("贴现率必须在 0 到 1 之间且高于永续增长上界")


def run_valuation(data, override_params=None):
    """主入口：选型 + 蒙特卡洛 + 情景汇总。"""
    selection = select_valuation_model(data)
    model = selection["model"]
    price = float(data["price"])
    if not np.isfinite(price) or price <= 0:
        raise ValueError("股票价格必须为正的有限数值")

    p_dcf = dict(config.DEFAULT_PARAMS["dcf"])
    p_ddm = dict(config.DEFAULT_PARAMS["ddm"])
    if override_params:
        p_dcf.update(override_params.get("dcf", {}))
        p_ddm.update(override_params.get("ddm", {}))

    _validate_params(p_dcf)
    _validate_params(p_ddm)
    if model == "DUAL":
        # 明确指定次数时采用用户值；未指定时保留默认值。
        requested = [(override_params or {}).get(key, {}).get("mc_runs") for key in ("dcf", "ddm")]
        requested = [n for n in requested if n is not None]
        if len(set(requested)) > 1:
            raise ValueError("双模型必须使用相同的模拟次数")
        runs = requested[0] if requested else p_dcf["mc_runs"]
        p_dcf["mc_runs"] = p_ddm["mc_runs"] = runs

    result = {
        "model": model,
        "selection": selection,
        "price": price,
        "currency": data.get("currency", "CNY"),
        "dcf": None, "ddm": None,
    }

    if model in ("DCF", "DUAL") and data.get("fcf") and data["fcf"] > 0:
        # 增速由基本面推导（g = ROE×留存率），不再用固定 12%
        gm, gs = derive_growth(data, p_dcf["base_growth_mean"], p_dcf["base_growth_std"])
        if override_params and override_params.get("_force_growth") in (True, "dcf"):
            explicit = override_params.get("dcf", {})
            gm = explicit.get("base_growth_mean", gm)
            gs = explicit.get("base_growth_std", gs)
        p_dcf["base_growth_mean"] = gm
        p_dcf["base_growth_std"] = gs
        rng = np.random.default_rng(p_dcf["seed"])
        result["dcf"] = _run_dcf(data, p_dcf, rng)
    if model in ("DDM", "DUAL") and data.get("dps") and data["dps"] > 0:
        gm, gs = derive_growth(data, p_ddm["base_growth_mean"], p_ddm["base_growth_std"])
        if override_params and override_params.get("_force_growth") in (True, "ddm"):
            explicit = override_params.get("ddm", {})
            gm = explicit.get("base_growth_mean", gm)
            gs = explicit.get("base_growth_std", gs)
        p_ddm["base_growth_mean"] = gm
        p_ddm["base_growth_std"] = gs
        rng = np.random.default_rng(p_ddm["seed"])
        result["ddm"] = _run_ddm(data, p_ddm, rng)

    if model == "NONE":
        result["scenarios"] = None
        result["histogram"] = {"bins": [], "counts": []}
        return result

    # 情景汇总（DUAL 取两模型等权平均）
    if model == "DUAL" and result["dcf"] and result["ddm"]:
        combined = (result["dcf"]["values"] + result["ddm"]["values"]) / 2.0
    elif result["dcf"]:
        combined = result["dcf"]["values"]
    else:
        combined = result["ddm"]["values"]

    cs = _stats(combined, price)
    result["scenarios"] = {
        "mean": cs["mean"],
        "p5": cs["p5"],
        "p10": cs["p10"],
        "p50": cs["p50"],
        "p90": cs["p90"],
        "p95": cs["p95"],
        "optimistic_p90": cs["p90"],
        "neutral_p50": cs["p50"],
        "pessimistic_p10": cs["p10"],
        "fat_tail_p5": cs["p5"],
        "current_price": price,
        "prob_value_above_price": cs["prob_above_price"],
        "margin_of_safety_p50": cs["margin_of_safety_p50"],
        "implied_upside_p50": round((cs["p50"] - price) / price * 100, 2),
    }
    result["histogram"] = _histogram(combined)
    # 清理 numpy 数组，避免 JSON 序列化问题
    for k in ("dcf", "ddm"):
        if result[k]:
            result[k].pop("values", None)
    return result
