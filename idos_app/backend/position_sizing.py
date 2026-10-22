"""Long-only binary-return Kelly scenarios; never infer p from valuation or AI."""
import math

SOURCE = "https://theory.stanford.edu/~blynn/pr/kelly.html"


def kelly_scenario(inputs):
    if not isinstance(inputs, dict):
        raise ValueError("凯利输入必须为对象")

    def number(key, low, high, strict_low=False):
        value = inputs.get(key)
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
            raise ValueError(f"{key} 必须为有限数值")
        if value > high or value < low or (strict_low and value == low):
            raise ValueError(f"{key} 超出允许范围")
        return float(value)

    p = number("win_probability", 0, 1)
    u = number("gain", 1e-8, 10)
    loss = number("loss", 1e-8, 1)
    fraction = number("kelly_fraction", 0, 1, True)
    cap = number("position_cap", 0, 1)
    budget = number("loss_budget", 0, 1)
    months = number("horizon_months", 1, 120)
    if not months.is_integer():
        raise ValueError("持有期必须为整数月")
    basis = inputs.get("basis")
    if not isinstance(basis, str) or not basis.strip() or len(basis) > 1000:
        raise ValueError("请填写胜率、盈亏幅度的依据（最长 1000 字）；示例需明确标注")
    normalized = dict(win_probability=p, gain=u, loss=loss, kelly_fraction=fraction,
                      position_cap=cap, loss_budget=budget, horizon_months=months, basis=basis.strip())

    def solve(probability, downside):
        raw = probability / downside - (1-probability) / u
        fraction_target = fraction * max(0, raw)
        final = min(1, fraction_target, cap, budget / downside)
        # At f=1 and loss=1, any nonzero loss probability makes log growth -inf.
        if probability < 1 and final * downside >= 1:
            log_growth = None
        else:
            log_growth = probability * math.log1p(final*u)
            if probability < 1:
                log_growth += (1-probability)*math.log1p(-final*downside)
        return dict(raw_kelly_pct=raw*100, unlevered_full_kelly_pct=min(1,max(0,raw))*100,
                    fractional_target_pct=fraction_target*100, position_pct=final*100,
                    scenario_loss_pct=final*downside*100, expected_log_growth=log_growth)

    result = solve(p, loss)
    sensitivity = []
    for label, prob, downside in [("胜率下降 5 个百分点", max(0,p-.05), loss),
                                  ("亏损幅度扩大 50%", p, min(1,loss*1.5)),
                                  ("两项同时恶化", max(0,p-.05), min(1,loss*1.5))]:
        sensitivity.append(dict(label=label, win_probability=prob, loss=downside, **solve(prob,downside)))
    return {"status":"scenario", "calibration":"用户输入，系统未核验；不代表已校准胜率",
            "input":normalized, **result, "break_even_probability":loss/(u+loss),
            "expected_asset_return":p*u-(1-p)*loss, "sensitivity":sensitivity,
            "formula":"G(f)=p·ln(1+f·u)+(1−p)·ln(1−f·l)；f*=p/l−(1−p)/u",
            "constraint":"情景仓位=min(100%, λ×max(0,f*), 单标的上限, 组合损失预算/l)。先分数凯利，再约束；不加杠杆。",
            "source":SOURCE,
            "warnings":["p、u、l 必须属于同一持有期；盈亏幅度应包含分红、费用和滑点。现金基准按零收益处理。",
                        "二项盈亏是简化情景，不是股票实际收益分布。模型估值高于现价的概率和 AI 投票均不能充当 p。",
                        "损失预算仅约束所填亏损情景，不是最大回撤保证；跳空和永久损失可能超过输入。",
                        "未纳入其他持仓及相关性，不能把各股票的单独凯利仓位相加。",
                        "λ、单标的上限和损失预算是用户风控假设，不是公式自动推导的事实。"]}
