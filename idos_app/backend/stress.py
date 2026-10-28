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

import copy
from unified_valuation import simulate, snapshot_hash

logger = logging.getLogger("idos.stress")

# 三维冲击因子对估值中枢的冲击权重（每 1 级强度对应的折扣%）
SHOCK_WEIGHTS = {
    "military": {"label": "军事 / 地缘", "per_level": 0.8, "hedge": "核验地区收入、供应链集中度及合同币种"},
    "climate": {"label": "气候 / 资源", "per_level": 0.6, "hedge": "核验原料成本敏感度、保险范围及替代供应"},
    "economy": {"label": "经济 / 债务", "per_level": 1.0, "hedge": "核验债务到期结构、利率敞口及融资余量"},
}


def run_stress(data: dict, baseline_val: dict, overrides: dict):
    """Replay one immutable baseline through the shared calculator, then apply shocks."""
    allowed = {'growth', 'wacc', 'terminal', 'fcf_mult', 'dps_mult', 'multiple_mult'}
    if not isinstance(overrides, dict) or set(overrides) - allowed:
        raise ValueError('压力参数仅接受增速、折现率、永续增长和现金流/股息倍数')
    for key, value in overrides.items():
        if value is not None and (isinstance(value, bool) or not math.isfinite(float(value))):
            raise ValueError(f'{key} 必须为有限数值')
    for key in ('fcf_mult', 'dps_mult', 'multiple_mult'):
        if overrides.get(key) is not None and float(overrides[key]) < 0:
            raise ValueError(f'{key} 不能为负数')
    # Older callers may still supply the retired result shape. Both sides must
    # nevertheless be rebuilt with the current engine, never compared across engines.
    baseline = baseline_val if baseline_val.get('unified') else simulate(data)
    if baseline.get('source_snapshot_hash') != snapshot_hash(data):
        raise ValueError('压力测试与基准研究快照不一致，请使用同一快照重算')
    model = baseline.get('model')
    result = {'available': False, 'reason': '', 'model': model, 'stressed_model': model,
              'currency': baseline.get('currency'), 'quote_currency': data.get('currency'),
              'price_comparable': baseline.get('price_comparable', False),
              'source_snapshot_hash': baseline['source_snapshot_hash'],
              'baseline_scenarios': baseline.get('scenarios') or {},
              'stressed_scenarios': {}, 'delta': None, 'changed_inputs': []}
    if not baseline.get('scenarios') or model == 'NONE':
        result['reason'] = '基准估值不可用：' + '；'.join(baseline.get('selection', {}).get('reasons', []))
        return result
    a = copy.deepcopy(baseline['assumptions'])
    d2 = copy.deepcopy(data)
    center = a.pop('scenarios', {}).get('base', {})
    d2.update(copy.deepcopy(center.get('stock', {})))
    # assumptions in the result already include the effective base scenario.
    changed = result['changed_inputs']
    multiple = {'PE':'peer_pe','PS':'peer_ps','PB':'peer_pb','PEG':'target_peg','EV/EBITDA':'peer_ev_ebitda'}.get(model)
    factor = float(overrides.get('multiple_mult') if overrides.get('multiple_mult') is not None else 1)
    if factor != 1:
        if not multiple:raise ValueError(f'{model} 不使用参考倍数冲击')
        a[multiple] *= factor
        changed.append(f'参考倍数×{factor:g}')
    support = {'growth': {'DCF', 'DDM'},
               'wacc': {'DCF', 'DDM', '路径DCF', 'PB-ROE', 'RIM'},
               'terminal': {'DCF', 'DDM', '路径DCF', 'PB-ROE', 'RIM'}}
    for key, target, label in [('growth', 'growth', '预测期增长'),
                                ('wacc', 'wacc' if model in ('DCF', '路径DCF') else 'cost_equity', '折现率'),
                                ('terminal', 'terminal_growth', '永续增长')]:
        if overrides.get(key) is None:
            continue
        value = float(overrides[key]) / 100
        if value == a.get(target):
            continue
        if model not in support[key]:
            raise ValueError(f'{model} 不使用{label}参数，不能用该参数模拟压力')
        a[target] = value
        changed.append(f'{label}={value*100:g}%')
    for key, label in [('fcf_mult', '现金流'), ('dps_mult', '股息')]:
        factor = float(overrides.get(key) if overrides.get(key) is not None else 1)
        if factor == 1:
            continue
        if key == 'dps_mult' and model == 'DDM':
            d2['dps'] *= factor
        elif key == 'fcf_mult' and model == '路径DCF':
            for row in a['fcff_path']:
                row['fcff'] *= factor
        elif key == 'fcf_mult' and model == 'DCF':
            if a.get('fcff') is not None:
                a['fcff'] *= factor
            else:
                field = 'fcff' if d2.get('fcff') is not None else 'fcff_estimate' if a.get('cashflow_basis') == 'derived' else 'fcf'
                d2[field] *= factor
        else:
            raise ValueError(f'{model} 不使用{label}作为基数，不能应用该折损')
        changed.append(f'{label}折损×{factor:g}')
    cfg = baseline['simulation']
    stressed = simulate(d2, a, baseline.get('channel'), runs=cfg['runs'],
                        seed=cfg['seed'], dispersion=cfg['dispersion'], model=model)
    ss = stressed.get('scenarios') or {}
    result['stressed_scenarios'] = ss
    result['simulation'] = stressed['simulation']
    if not ss:
        result['reason'] = '受压后模型不可用：' + '；'.join(stressed.get('selection', {}).get('reasons', []))
        return result
    bs = result['baseline_scenarios']
    result['available'] = True
    result['delta'] = {
        'p10_delta_pct': _pct_change(bs.get('pessimistic_p10'), ss.get('pessimistic_p10')),
        'p50_delta_pct': _pct_change(bs.get('neutral_p50'), ss.get('neutral_p50')),
        'p90_delta_pct': _pct_change(bs.get('optimistic_p90'), ss.get('optimistic_p90')),
        'mos_delta_pct': _delta(bs.get('margin_of_safety_p50'), ss.get('margin_of_safety_p50')),
    }
    return result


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
        lvl = factors.get(key, 0)
        if isinstance(lvl, bool) or not isinstance(lvl, int) or not 0 <= lvl <= 10:
            raise ValueError('冲击强度须为 0 至 10 的整数')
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
        "educational_only": True,
        "method_note": "固定教学权重：军事/地缘每级 0.8%、气候/资源 0.6%、经济/债务 1%；线性相加，没有按公司敞口或历史数据校准，不是 DCF 重算或价格预测。",
        "rows": rows,
        "total_discount_pct": round(total_discount, 2),
        "stressed_price": stressed_price,
        "red_alert": red_alert,
        "alert_msg": ("教学输入达到预设高强度阈值，不代表公司风险已获验证。"
                      if red_alert else "当前仅演示所填强度的算术影响；零输入不代表没有风险。"),
        "hedge_suggestions": hedges,
    }
