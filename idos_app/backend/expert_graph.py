"""
专家研究编排适配层。

原 6 分析师/多空辩论规则模板流水线已全部退役，现统一委托给
`industry_jury`（按原始资料与交叉质询校验）执行；保留 `node_trader`
供凯利仓位单元测试兼容。
"""
from __future__ import annotations
import logging
import time
from typing import Any, Dict, List, Optional

import ai_client
import expert_prompts as ep

logger = logging.getLogger("idos.experts")

EVIDENCE_SOURCE_WEIGHT = {
    "本地财报": 0.85,
    "估值模型": 0.80,
    "宏观模型": 0.75,
    "行业知识库": 0.70,
    "RAG": 0.65,
    "AKShare": 0.80,
    "多空研究经理": 0.70,
    "未知": 0.30,
}


def _safe_float(x, default=0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _evidence(claim: str, indicator: str, value: Any, source: str,
              reasoning: str, source_cred: Optional[float] = None,
              data_quality: float = 0.7, logic_strength: float = 0.7,
              conflict_risk: float = 0.1, source_url: str = None) -> Dict:
    src = source or "未知"
    sc = source_cred if source_cred is not None else EVIDENCE_SOURCE_WEIGHT.get(src, 0.5)
    out = {
        "claim": claim,
        "indicator": indicator,
        "value": value if value is not None else "?",
        "source": src,
        "source_credibility": round(_clamp(sc, 0, 1), 2),
        "data_quality": round(_clamp(data_quality, 0, 1), 2),
        "logic_strength": round(_clamp(logic_strength, 0, 1), 2),
        "conflict_risk": round(_clamp(conflict_risk, 0, 1), 2),
        "reasoning": reasoning,
    }
    if source_url:
        out["source_url"] = source_url
    return out


def node_trader(state: Dict) -> Dict:
    """兼容旧交易员节点：仅按用户输入的凯利假设计算仓位，缺输入不报数值。"""
    bull = state["research_bull"]
    bear = state["research_bear"]
    bw = bull["weight"]
    br = bear["weight"]
    total = bw + br
    ratio = bw / total if total else 0.5
    val = state["stock"].get("valuation") or {}
    upside = _safe_float(val.get("upside"))
    conf = min(bull.get("confidence", 60), bear.get("confidence", 60))

    if ratio >= 0.6 and upside > 0:
        action = "建仓"
        conf_adj = min(85, int(conf * (0.5 + 0.5 * ratio)))
    elif ratio >= 0.45:
        action = "观察"
        conf_adj = int(conf * 0.9)
    else:
        action = "回避"
        conf_adj = min(85, int(conf * (0.5 + 0.5 * (1 - ratio))))

    pos = "待填写凯利假设"
    sizing = state["stock"].get("position_sizing") or {}
    try:
        from position_sizing import kelly_scenario
        if sizing.get("input"):
            sizing = kelly_scenario(sizing["input"])
            pos = f"{sizing['position_pct']:.2f}%（凯利情景，未校准）"
    except (ValueError, TypeError, AttributeError):
        pos = "凯利输入无效，暂不计算"
    evidences = [
        _evidence("多空证据权重对比", "多头权重 / 空头权重", f"{bw:.1f} vs {br:.1f}", "多空研究经理", "多头占比高则行动偏激进，空头占比高则保守。"),
        _evidence("估值上行空间", "upside", f"{upside:+.1f}%", "估值模型", " upside 为正提供赔率，为负限制仓位。"),
    ]
    return {"trader": {
        "role": "交易员",
        "action": action,
        "confidence": conf_adj,
        "confidence_derivation": "置信度=min(多头置信,空头置信)×多空强度调整",
        "position_size": pos,
        "thesis": f"多空票数 {bw:.1f} vs {br:.1f}（多头占 {ratio*100:.0f}%），upside={upside:+.1f}%，建议{action}，仓位上限 {pos}",
        "evidence_chain": evidences,
        "weight_derivation": "多头强度仅解释研究信号；仓位单独按用户输入的凯利假设计算，缺输入不报数值",
        "stop_loss_pct": -8,
        "take_profit_pct": upside * 0.6 if upside > 0 else 10,
    }}


def run_council(stock: Dict) -> Dict:
    """Five research responsibilities and actual claim-targeted challenges."""
    t0 = time.time()
    from industry_jury import run as run_industry_jury
    result = run_industry_jury(stock)
    analysts = result.get('output') or {}
    neutral = {'verdict': None, 'confidence': None, 'thesis': '研究意见按证据与质询展示；交易和仓位由组合风险预算单独计算。', 'evidence_chain': []}
    meta = result.get('jury_meta', {})
    disagreements = meta.get('unresolved_disagreements', [])
    subject_claims = [c for key, a in analysts.items() if key != 'challenger' for c in a.get('evidence_chain', [])]
    challenger = analysts.get('challenger') or {'evidence_chain': [], 'thesis': '尚无有原文支持的反方质询'}
    observations = '\n'.join('- [' + c['claim_id'] + '] ' + c['claim'] for c in subject_claims) or '尚无通过来源检查的专项论点。'
    tasks = '\n\n'.join('观察：' + c['indicator'] + '\n推翻条件：' + c['falsifier'] + '\n依据：' + str(c.get('source') or '待补原始资料') for c in meta.get('next_checks', [])) or '先取得公司原始披露，补齐各研究职责列出的证据缺口。'
    gap_text = '\n'.join('- ' + analysts[g['role']]['role'] + '：' + g['question'] for g in meta.get('evidence_gaps', []) if g.get('role') in analysts) or '角色未申报额外缺口；仍需人工核验推论，不能视为事实已全部确认。'
    decision_text = '## 尚未解决的关键分歧\n' + ('\n\n'.join('论点：' + d['claim'] + '\n质询：' + d['challenge'] + '\n检验：' + d['test'] + '\n观察：' + d['indicator'] for d in disagreements) or '尚未形成有原文支持的交叉质询；不能据此判定所有论点成立。')
    decision_text += '\n\n## 下一步实践检验\n' + ('\n'.join('- ' + c['indicator'] + '；推翻条件：' + c['falsifier'] for c in meta.get('next_checks', [])) or '先取得公司原始披露，再验证各研究职责的关键问题。')
    state = {
        'analysts': analysts,
        'research_bull': {**neutral, 'role': '已提出的专项论点', 'thesis': observations, 'evidence_chain': subject_claims},
        'research_bear': {**neutral, **challenger, 'role': '反方交叉质询'},
        'trader': {**neutral, 'action': '逐项开展实践检验', 'thesis': tasks, 'next_checks': meta.get('next_checks', []),
                   'position_size': '请在仓位模块单独设置风险预算', 'stop_loss_pct': None, 'take_profit_pct': None},
        'risk_debate': {'moderate': {**neutral, 'role': '分歧与证据缺口', 'thesis': decision_text + '\n\n证据缺口：\n' + gap_text,
                                     'unresolved_disagreements': disagreements, 'evidence_gaps': meta.get('evidence_gaps', [])}},
        'decision': {**neutral, 'verdict': None, 'research_status': '待核验研究观点' if result.get('output') else '研究未完成',
                     'confidence': None, 'thesis': decision_text, 'position_size': '由组合风险预算单独计算'},
        'llm_used': result.get('output') is not None,
        'fallback_reason': result.get('reason'),
        'elapsed_ms': int((time.time() - t0) * 1000),
    }
    from decision_card import build as build_decision_card
    card = build_decision_card({**stock, 'research_evidence': []}, analysts)
    card['thesis'] = decision_text
    state['decision'].update(card)
    state['decision']['unresolved_disagreements'] = disagreements
    state['decision']['next_checks'] = meta.get('next_checks', [])
    state['decision']['evidence_gaps'] = meta.get('evidence_gaps', [])
    state['jury_meta'] = result.get('jury_meta', {})
    state['llm_used'] = bool(state['jury_meta'].get('calls'))
    state['decision']['research_status'] = '待核验研究观点' if any(a.get('evidence_chain') for a in analysts.values()) else '研究未完成'
    return state


def run_single_master(master_key: str, stock: Dict, use_llm: bool = True) -> Dict:
    """Single method label, with the same original-source checks as the jury."""
    if master_key not in ep.MASTER_PROMPTS:
        return {"error": f"未知大师：{master_key}", "available": list(ep.MASTER_PROMPTS.keys())}

    cfg = ep.MASTER_PROMPTS[master_key]
    prompt = ep.build_master_prompt(master_key, stock)
    from industry_jury import run_framework
    result = run_framework(master_key, stock, prompt, use_llm=use_llm)
    output = result['output']
    output['role'] = cfg['name'] + '相关方法研究（非本人意见）'
    output['models_used'] = cfg.get('models', [])
    llm_used = bool(result.get('calls'))
    has_evidence = bool(output['evidence_chain'])
    return {
        "master": master_key, "name": cfg["name"], "emoji": cfg["emoji"],
        "rag_hits": [], "llm_used": llm_used, "output": output,
        "source": ("缓存中的原文支持研究" if result.get('cache_reused') else str(result.get('provider') or 'AI') + ' · 原文支持研究') if has_evidence else "专项证据未完成",
        "fallback_reason": result.get("reason"), "model": result.get("model"),
        "prompt_excerpt": prompt[:300], "models": cfg.get("models", []),
        "cache_reused": bool(result.get('cache_reused')), "source_report_version": result.get('source_report_version'),
        "materials_record_id": result.get('materials_record_id'), "materials_collected_at": result.get('materials_collected_at'),
        "materials_after_report_snapshot": bool(result.get('materials_after_report_snapshot')),
        "research_status": "待核验研究观点" if has_evidence else "待补专项证据",
        "schema": "expert-framework/3", "public_person_note": "研究方法标签不代表任何真实人物本人意见。",
    }


def _validate_master_output(text, materials=None):
    """No trusted material pack means no acceptable company-specific claims."""
    from industry_jury import validate_output
    if not materials:
        return None
    return validate_output(text, materials, 'framework')
