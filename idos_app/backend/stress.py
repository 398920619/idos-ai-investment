"""压力测试沙盘（纯本地）。

对应文档第四篇「终极压力测试」与第三篇生存时间线：
1) 假设可调沙盘：用户拖动 增速/WACC/永续增长/FCF 折损/分红折损，复用 run_valuation
   实时重算情景价与蒙特卡洛，输出相对基线的变化。
2) 三维冲击联动机：军事/地缘(M) × 气候/资源(C) × 经济/债务(E)，各取强度 1-10，
   绘制「红色预警」与对冲建议（做多黄金、买入石油看涨、清仓高耗能制造业）。
不依赖任何外部 AI Key。
"""
import logging
import math

import valuation as V

logger = logging.getLogger("idos.stress")

# 三维冲击因子对估值中枢的冲击权重（每 1 级强度对应的折扣%）
SHOCK_WEIGHTS = {
    "military": {"label": "军事 / 地缘", "per_level": 0.8, "hedge": "做多黄金 / 避险货币，降低权益整体暴露"},
    "climate": {"label": "气候 / 资源", "per_level": 0.6, "hedge": "买入石油/农产品看涨期权，关注航运与粮食链"},
    "economy": {"label": "经济 / 债务", "per_level": 1.0, "hedge": "拉长久期国债 / 降低高负债高耗能制造业仓位"},
}


def run_stress(data: dict, baseline_val: dict, overrides: dict):
    """overrides: {growth, wacc, terminal, fcf_mult, dps_mult}（百分比或倍数，可缺省）。
    返回 {baseline, stressed, delta, changed_inputs}。"""
    for key, value in overrides.items():
        if value is not None and (isinstance(value, bool) or not math.isfinite(float(value))):
            raise ValueError(f"{key} 必须为有限数值")
    for key in ("fcf_mult", "dps_mult"):
        if overrides.get(key) is not None and float(overrides[key]) < 0:
            raise ValueError(f"{key} 不能为负数")
    d2 = dict(data)
    if overrides.get("fcf_mult") is not None and data.get("fcf") is not None:
        d2["fcf"] = float(data["fcf"]) * float(overrides["fcf_mult"])
    if overrides.get("dps_mult") is not None and data.get("dps") is not None:
        d2["dps"] = float(data["dps"]) * float(overrides["dps_mult"])

    ov = {"dcf": {}, "ddm": {}, "_force_growth": False}
    changed = []
    if overrides.get("growth") is not None:
        g = float(overrides["growth"]) / 100.0
        ov["dcf"]["base_growth_mean"] = g
        ov["ddm"]["base_growth_mean"] = g
        ov["_force_growth"] = True
        changed.append(f"阶段一增速 g={g*100:.1f}%")
    if overrides.get("wacc") is not None:
        w = float(overrides["wacc"]) / 100.0
        ov["dcf"]["wacc_mean"] = w
        ov["ddm"]["cost_equity_mean"] = w
        changed.append(f"WACC={w*100:.1f}%")
    if overrides.get("terminal") is not None:
        t = float(overrides["terminal"]) / 100.0
        ov["dcf"]["terminal_growth_low"] = t
        ov["dcf"]["terminal_growth_high"] = t
        ov["ddm"]["terminal_growth_low"] = t
        ov["ddm"]["terminal_growth_high"] = t
        changed.append(f"永续增长 TT={t*100:.1f}%")
    if overrides.get("fcf_mult") is not None:
        changed.append(f"FCF 折损×{overrides['fcf_mult']}")
    if overrides.get("dps_mult") is not None:
        changed.append(f"分红折损×{overrides['dps_mult']}")

    stressed = V.run_valuation(d2, override_params=ov)
    bs = baseline_val.get("scenarios") or {}
    ss = stressed.get("scenarios") or {}

    def _g(d, k):
        return (d or {}).get(k)

    delta = None
    if bs and ss:
        delta = {
            "p10_delta_pct": _pct_change(_g(bs, "pessimistic_p10"), _g(ss, "pessimistic_p10")),
            "p50_delta_pct": _pct_change(_g(bs, "neutral_p50"), _g(ss, "neutral_p50")),
            "p90_delta_pct": _pct_change(_g(bs, "optimistic_p90"), _g(ss, "optimistic_p90")),
            "mos_delta_pct": _delta(_g(bs, "margin_of_safety_p50"), _g(ss, "margin_of_safety_p50")),
        }
    return {
        "baseline_scenarios": bs,
        "stressed_scenarios": ss,
        "stressed_model": stressed.get("model"),
        "delta": delta,
        "changed_inputs": changed,
    }


def _pct_change(a, b):
    if a in (None, 0) or b is None:
        return None
    return round((b - a) / abs(a) * 100, 2)


def _delta(a, b):
    if a is None or b is None:
        return None
    return round(b - a, 2)


def shock_matrix(factors: dict, base_price: float):
    """factors: {military, climate, economy} 各 1-10（0 或空表示无冲击）。
    返回三维冲击联动结果 + 红色预警 + 对冲建议。"""
    factors = factors or {}
    rows = []
    total_discount = 0.0
    for key, w in SHOCK_WEIGHTS.items():
        lvl = int(factors.get(key, 0) or 0)
        contrib = lvl * w["per_level"]
        total_discount += contrib
        rows.append({
            "factor": key, "label": w["label"], "level": lvl,
            "discount_pct": round(contrib, 2), "hedge": w["hedge"],
        })
    total_discount = min(total_discount, 90.0)
    stressed_price = round(base_price * (1 - total_discount / 100.0), 4) if base_price else None
    red_alert = any(r["level"] >= 8 for r in rows) or total_discount >= 25
    hedges = sorted({r["hedge"] for r in rows if r["level"] >= 4})
    return {
        "rows": rows,
        "total_discount_pct": round(total_discount, 2),
        "stressed_price": stressed_price,
        "red_alert": red_alert,
        "alert_msg": ("⚠️ 红色预警：存在因子逼近临界阈值，建议立即启动对冲并降低权益暴露。"
                      if red_alert else "当前冲击强度可控，维持纪律性再平衡。"),
        "hedge_suggestions": hedges,
    }
