"""
专家模型流水线编排引擎（LangGraph 风格，纯 Python 实现）

2026-09-09 重大升级：
- 6 分析师输出强制 evidence_chain（指标/来源/可信度/推理/局限）
- 证据审查节点：给每条证据打分并反馈
- 权重与置信度公式化、可展示
- 引入多元学科模型：护城河/波特五力/管理层资本配置/周期/反身性
- 宏观分析师区分中国周期 vs 全球产业周期
- 9 位投资大师（+达利欧/苏世民/索罗斯）

架构：
  节点 = 函数（输入 state dict，输出 state 增量）
  边 = 节点间数据传递（dict merge）
  共享存储 = ctx dict（贯穿全流程）
"""
from __future__ import annotations
import json
import time
import logging
from typing import Dict, List, Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

import ai_client
import expert_prompts as ep
import expert_rag as er
import industry as ind

logger = logging.getLogger("idos.experts")

# ------------------- 工具函数 -------------------
def _safe_float(x, default=0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _safe_json(text: str) -> Optional[Dict]:
    if not text:
        return None
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    s = text.find("{")
    e = text.rfind("}")
    if s == -1 or e == -1:
        return None
    try:
        return json.loads(text[s:e+1])
    except Exception:
        return None


def _llm_call(system: str, user: str = "", json_mode: bool = True,
              max_tokens: int = 800, temperature: float = 0.4,
              model: Optional[str] = None) -> Optional[str]:
    try:
        return ai_client.chat(system, user or "请输出 JSON 判断。",
                              max_tokens=max_tokens, temperature=temperature,
                              json_mode=json_mode, model=model)
    except Exception as e:
        logger.warning("LLM 调用异常：%s", e)
        return None


# ------------------- 证据链基础设施 -------------------
EVIDENCE_SOURCE_WEIGHT = {
    "本地财报": 0.85,
    "估值模型": 0.80,
    "宏观模型": 0.75,
    "行业知识库": 0.70,
    "RAG": 0.65,
    "AKShare": 0.80,
    "AKShare(国家统计局/东财聚合)": 0.80,
    "AKShare(BEA/BLS 聚合)": 0.80,
    "AKShare(国家统计局/全国银行间同业拆借中心)": 0.80,
    "东方财富港股报表": 0.80,
    "腾讯行情": 0.80,
    "本地数据记录库(东财新闻/券商研报)": 0.65,
    "用户录入/本地记录": 0.40,
    "预先失败推理": 0.60,
    "规则模板": 0.50,
    "宏观数据缺失": 0.20,
    "未知": 0.30,
}


def _evidence(claim: str, indicator: str, value: Any, source: str,
              reasoning: str, source_cred: Optional[float] = None,
              data_quality: float = 0.7, logic_strength: float = 0.7,
              conflict_risk: float = 0.1, source_url: str = None) -> Dict:
    """生成一条结构化证据（source_url 供用户自行点开查证）"""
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


def _audit_evidence(evidences: List[Dict]) -> Dict:
    """证据审查：给证据链打分并返回审计报告"""
    if not evidences:
        return {
            "avg_source_credibility": 0.0,
            "avg_data_quality": 0.0,
            "avg_logic_strength": 0.0,
            "max_conflict_risk": 1.0,
            "conflict_flag": "高度冲突",
            "audit_summary": "无证据链，不可信",
        }
    avg_src = sum(e["source_credibility"] for e in evidences) / len(evidences)
    avg_data = sum(e["data_quality"] for e in evidences) / len(evidences)
    avg_logic = sum(e["logic_strength"] for e in evidences) / len(evidences)
    max_conflict = max(e["conflict_risk"] for e in evidences)
    # 冲突检测：看是否有 evidence 的 claim 明显相反（简易：conflict_risk 平均值>0.4）
    avg_conflict = sum(e["conflict_risk"] for e in evidences) / len(evidences)
    if avg_conflict > 0.5:
        flag = "高度冲突"
    elif avg_conflict > 0.25:
        flag = "部分冲突"
    else:
        flag = "无冲突"
    summary = (
        f"证据 {len(evidences)} 条：来源可信度 {avg_src:.2f}，数据质量 {avg_data:.2f}，"
        f"逻辑强度 {avg_logic:.2f}，冲突风险 {avg_conflict:.2f}"
    )
    return {
        "avg_source_credibility": round(avg_src, 2),
        "avg_data_quality": round(avg_data, 2),
        "avg_logic_strength": round(avg_logic, 2),
        "max_conflict_risk": round(max_conflict, 2),
        "conflict_flag": flag,
        "audit_summary": summary,
    }


def _derive_confidence(audit: Dict) -> int:
    """置信度公式：来源 30% + 数据质量 25% + 逻辑强度 35% + (1-冲突) 10%"""
    base = (
        audit["avg_source_credibility"] * 0.30 +
        audit["avg_data_quality"] * 0.25 +
        audit["avg_logic_strength"] * 0.35 +
        (1 - audit["max_conflict_risk"]) * 0.10
    )
    return int(round(_clamp(base, 0.1, 1.0) * 100))


def _finalize_analyst(role: str, verdict: str, thesis: str,
                      evidences: List[Dict], risks: List[str],
                      models: List[str]) -> Dict:
    """包装分析师输出，自动完成证据审查与置信度推导"""
    audit = _audit_evidence(evidences)
    confidence = _derive_confidence(audit)
    return {
        "role": role,
        "verdict": verdict,
        "confidence": confidence,
        "confidence_derivation": "置信度=round((avg_source_cred×0.3 + avg_data_quality×0.25 + avg_logic_strength×0.35 + (1-max_conflict)×0.1)×100)",
        "thesis": thesis,
        "evidence_chain": evidences,
        "evidence_audit": audit,
        "models_used": models,
        "risks": risks,
    }


# ------------------- 财务派生指标（多维评分） -------------------
def _score_metrics(stock: Dict) -> Dict[str, Any]:
    """对当前股票生成多维评分 - 给本地回退模板用"""
    fin = stock.get("financials") or {}
    val = stock.get("valuation") or {}
    prf = stock.get("prefailure") or {}
    out = {}

    score_fund = 0
    roe = _safe_float(fin.get("roe"))
    if roe > 25: score_fund += 30
    elif roe > 15: score_fund += 20
    elif roe > 8: score_fund += 10
    gm = _safe_float(fin.get("gross_margin"))
    if gm > 50: score_fund += 25
    elif gm > 30: score_fund += 15
    elif gm > 15: score_fund += 8
    debt = _safe_float(fin.get("debt_ratio"))
    if debt < 30: score_fund += 20
    elif debt < 60: score_fund += 12
    elif debt < 80: score_fund += 5
    fcf = _safe_float(fin.get("fcf"))
    if fcf > 0: score_fund += 15
    pe = _safe_float(fin.get("pe_ttm"))
    if 0 < pe < 20: score_fund += 10
    elif 0 < pe < 40: score_fund += 5
    out["fundamental"] = min(score_fund, 100)

    upside = _safe_float(val.get("upside"))
    grade = (val.get("grade") or "").strip()
    score_val = 50
    if upside > 50: score_val += 35
    elif upside > 20: score_val += 25
    elif upside > 0: score_val += 10
    elif upside > -20: score_val -= 10
    else: score_val -= 30
    if "低估" in grade: score_val += 15
    elif "合理" in grade: score_val += 5
    elif "高估" in grade: score_val -= 15
    out["valuation"] = max(0, min(score_val, 100))

    ind_impact = (stock.get("economy") or {}).get("ind_impact", 0)
    out["industry"] = max(0, min(50 + ind_impact * 10, 100))

    dissent_score = 0
    if prf.get("top_dissent"):
        dissent_score += 30
    out["reverse_risk"] = min(dissent_score, 100)

    # 管理层/资本配置（若传入）
    cap = _safe_float(fin.get("capital_allocation_score"), 5.0)
    out["mgmt"] = cap * 10
    return out


# ------------------- 节点 1：并行分析师 -------------------
def _analyst_fundamental(state: Dict) -> Dict:
    """基本面分析师：产品、管理层、上下游、五力、资本配置"""
    stock = state["stock"]
    fin = stock.get("financials", {})
    basic = stock.get("basic", {})
    metrics = state["scores"]
    score = metrics["fundamental"]
    evidences = []

    # 护城河 / 产品
    gm = _safe_float(fin.get("gross_margin"))
    roe = _safe_float(fin.get("roe"))
    evidences.append(_evidence(
        claim="产品具备一定差异化或规模优势",
        indicator="毛利率",
        value=f"{gm:.1f}%",
        source="本地财报",
        reasoning=f"毛利率 {gm:.1f}% {'高于 50%，定价权强' if gm > 50 else '处于 30-50%，具备一定护城河' if gm > 30 else '低于 30%，差异化弱'}。",
        data_quality=0.8 if gm else 0.4,
        logic_strength=0.75,
    ))

    # 管理层 / 资本配置
    cap = _safe_float(fin.get("capital_allocation_score"), 5.0)
    fcf = _safe_float(fin.get("fcf"))
    evidences.append(_evidence(
        claim="管理层资本配置纪律较好" if cap >= 6 else "管理层资本配置存疑",
        indicator="资本配置评分 / FCF",
        value=f"评分 {cap:.1f}/10，FCF={fcf:.2e}",
        source="本地财报" if fcf else "规则模板",
        reasoning="FCF 为正且资本配置评分>=6 说明利润能转化为股东回报；否则存在乱投资或低效并购风险。",
        data_quality=0.7 if cap != 5.0 else 0.4,
        logic_strength=0.7,
    ))

    # 上下游 / 客户集中度
    cc = fin.get("customer_concentration", "?")
    evidences.append(_evidence(
        claim="下游客户结构可被观察" if cc != "?" else "下游客户集中度数据缺失",
        indicator="前五大客户占比 / 依赖大客户风险",
        value=cc,
        source="本地财报" if cc != "?" else "未知",
        reasoning="客户集中度低说明议价能力强；过度依赖单一大客户则存在被压价风险。",
        data_quality=0.8 if cc != "?" else 0.2,
        logic_strength=0.7,
    ))

    # 负债 / FCF
    debt = _safe_float(fin.get("debt_ratio"))
    evidences.append(_evidence(
        claim="财务杠杆可控" if debt < 60 else "财务杠杆偏高",
        indicator="负债率",
        value=f"{debt:.1f}%",
        source="本地财报",
        reasoning="负债率<60% 提供安全边际；>70% 在行业下行期易触发违约。",
        data_quality=0.85,
        logic_strength=0.8,
    ))

    if score >= 75:
        verdict, thesis = "BUY", "财务质量极佳：高 ROE+高毛利+低负债+正 FCF，产品与管理 evidence 均正向"
    elif score >= 55:
        verdict, thesis = "HOLD", "财务质量合格，但护城河或管理层 evidence 未形成强共振"
    elif score >= 35:
        verdict, thesis = "SELL", "财务质量低于均值，下游或杠杆 evidence 存在瑕疵"
    else:
        verdict, thesis = "AVOID", "财务质量极差，多项指标触雷"

    return {"fundamental": _finalize_analyst(
        "基本面分析师", verdict, thesis, evidences,
        ["数据时效性", "行业周期", "会计政策选择", "管理层变更"],
        ["护城河", "波特五力", "管理层资本配置", "财务稳健性"]
    )}


def _analyst_technical(state: Dict) -> Dict:
    """技术/估值分析师：基于估值模型与价格位置"""
    stock = state["stock"]
    val = stock.get("valuation", {})
    fin = stock.get("financials", {})
    upside = _safe_float(val.get("upside"))
    p50 = val.get("p50")
    p10 = val.get("p10")
    p90 = val.get("p90")
    price = stock.get("basic", {}).get("price")
    method = val.get("method", "?")
    evidences = []

    evidences.append(_evidence(
        claim="估值模型给出定量上行/下行空间",
        indicator="P50 较现价 upside",
        value=f"{upside:+.1f}% (方法={method})",
        source="估值模型",
        reasoning="本地 DCF/DDM/DUAL 基于财报推导 g 与 WACC，给出 P50/P10/P90；upside>30% 显著低估。",
        data_quality=0.75,
        logic_strength=0.7 if method != "NONE" else 0.4,
    ))
    evidences.append(_evidence(
        claim="安全边际宽度可被量化",
        indicator="P10/P50/P90 区间",
        value=f"P10={p10}, P50={p50}, P90={p90}",
        source="估值模型",
        reasoning="P10 距离现价越远，下行保护越足；区间越窄，预测确定性越高。",
        data_quality=0.7,
        logic_strength=0.75,
    ))
    pe = _safe_float(fin.get("pe_ttm"))
    evidences.append(_evidence(
        claim="相对估值处于可观察区间",
        indicator="PE-TTM",
        value=f"{pe:.1f}",
        source="本地财报",
        reasoning="PE 需结合增长率与行业均值；单一 PE 不能判定，但与 P50 交叉验证可增强。",
        data_quality=0.7,
        logic_strength=0.6,
    ))

    if upside > 30:
        v, t = "BUY", f"估值模型显示显著上行空间（{upside:+.1f}%），价格低于 P10 安全边际"
    elif upside > 10:
        v, t = "BUY", f"估值轻度上行（{upside:+.1f}%），P50 较现价仍有正向空间"
    elif upside > -10:
        v, t = "HOLD", f"价格接近 P50（upside={upside:+.1f}%），估值合理"
    else:
        v, t = "SELL", f"价格显著高于 P50，估值模型提示下行风险"

    return {"technical": _finalize_analyst(
        "技术/估值分析师", v, t, evidences,
        ["模型假设失效", "WACC/g 估计误差", "黑天鹅"],
        ["DCF/DDM", "安全边际", "概率加权", "蒙特卡洛分位"]
    )}


def _analyst_sentiment(state: Dict) -> Dict:
    """情绪/行为金融分析师：基于预先失败推理与市场共识"""
    prf = state["stock"].get("prefailure") or {}
    consensus = prf.get("consensus", "")
    dissent = prf.get("dissent", "")
    top_dissent = prf.get("top_dissent", "")
    evidences = []

    evidences.append(_evidence(
        claim="预先失败推理暴露共识与反对观点",
        indicator="共识派 / 反对派 / 首席反对点",
        value=f"共识={consensus}，反对派={dissent}，反对点={top_dissent or '无'}",
        source="预先失败推理",
        reasoning="10 角辩论机制强制生成反对证据；top_dissent 存在意味着市场乐观叙事有缺口。",
        data_quality=0.7 if top_dissent else 0.5,
        logic_strength=0.75 if top_dissent else 0.5,
    ))
    # 行为金融：如果共识都是买入且估值上行空间有限 -> 警惕社会证明
    val = state["stock"].get("valuation", {})
    upside = _safe_float(val.get("upside"))
    crowded = "买入" in consensus and upside < 20
    evidences.append(_evidence(
        claim="市场情绪可能存在社会证明偏差" if crowded else "市场情绪未出现过热偏差",
        indicator="共识方向 vs 估值上行空间",
        value=f"共识={consensus}, upside={upside:+.1f}%",
        source="行为金融推断",
        reasoning="若共识一致乐观而估值上行空间收窄，可能存在群体非理性拥挤。",
        data_quality=0.5,
        logic_strength=0.65,
    ))

    if top_dissent and "买入" in consensus:
        v, t = "HOLD", "共识乐观但首席反对点存在，需等待证据证伪"
    elif "买入" in consensus and not top_dissent:
        v, t = "BUY", "市场情绪一致乐观且反向风险低"
    elif "卖出" in consensus:
        v, t = "SELL", "市场情绪一致悲观，回避为宜"
    else:
        v, t = "HOLD", "市场存在显著分歧，等待共识收敛"

    return {"sentiment": _finalize_analyst(
        "情绪/行为金融分析师", v, t, evidences,
        ["群体性误判", "情绪反转", "激励机制扭曲"],
        ["误判心理学", "社会证明", "预先失败推理"]
    )}


def _analyst_industry(state: Dict) -> Dict:
    """产业链分析师：波特五力、上下游议价力、转换成本、行业周期"""
    stock = state["stock"]
    impact = (stock.get("economy") or {}).get("ind_impact", 0)
    phase = (stock.get("economy") or {}).get("phase_cn", "?")
    industry = stock.get("basic", {}).get("industry", "?")
    fin = stock.get("financials", {})
    gm = _safe_float(fin.get("gross_margin"))
    cc = fin.get("customer_concentration", "?")
    evidences = []

    evidences.append(_evidence(
        claim="宏观冲击对所属行业的影响可量化",
        indicator="行业 β 冲击",
        value=f"{impact:+.2f}pp（宏观阶段 {phase}）",
        source="宏观模型",
        reasoning="基于 12 行业×4 因子 β 矩阵与当前周期权重动态计算；+ 表示受益，- 表示受损。",
        data_quality=0.75,
        logic_strength=0.75,
    ))
    evidences.append(_evidence(
        claim="毛利率反映产业链议价力",
        indicator="毛利率",
        value=f"{gm:.1f}%",
        source="本地财报",
        reasoning="高毛利通常意味着对上下游议价能力强；低毛利意味着中间环节被挤压。",
        data_quality=0.8,
        logic_strength=0.7,
    ))
    evidences.append(_evidence(
        claim="下游客户结构影响转换成本与定价权",
        indicator="客户集中度 / 依赖大客户",
        value=cc,
        source="本地财报" if cc != "?" else "未知",
        reasoning="客户分散+高转换成本 -> 定价权；客户集中 -> 被压价风险。",
        data_quality=0.7 if cc != "?" else 0.3,
        logic_strength=0.7,
    ))

    # ---- 产品/核心 IP 维度证据（行业知识库 product_analysis） ----
    prof = ind.match_industry(industry)
    pa = prof.get("product_analysis") or {}
    if pa:
        evidences.append(_evidence(
            claim="核心产品/IP 矩阵决定收入稳定性（非财报科目，需外部数据验证）",
            indicator="核心 IP / 产品矩阵",
            value=pa.get("core_ips", "?")[:180],
            source="行业知识库",
            reasoning="消费/内容类公司收入高度依赖单一产品或 IP 组合；矩阵越分散、单品生命周期越长，收入可预测性越高。此条为定性框架，需用年报分部收入与研报量化验证后再用于决策。",
            data_quality=0.55,
            logic_strength=0.75,
            conflict_risk=0.25,
        ))
        evidences.append(_evidence(
            claim="产品生命周期位置决定增长可持续性",
            indicator="生命周期与验证信号",
            value=pa.get("ip_lifecycle", "?")[:180],
            source="行业知识库",
            reasoning="任何 IP/产品都有生命周期；判断处于导入、爆发还是衰退，必须看可观测的量化信号（二手价、复购率、声量），而非主观印象。",
            data_quality=0.55,
            logic_strength=0.8,
            conflict_risk=0.3,
        ))
        if pa.get("overseas"):
            evidences.append(_evidence(
                claim="第二增长曲线（海外/新渠道）决定长期空间",
                indicator="扩张路径与验证信号",
                value=pa["overseas"][:180],
                source="行业知识库",
                reasoning="国内渗透率见顶后，成长性取决于新市场的单位经济模型（单店店效/获客成本）能否跑通；扩张本身不是利好，跑通才是。",
                data_quality=0.5,
                logic_strength=0.75,
                conflict_risk=0.3,
            ))
        # 若本地数据记录库已有外部证据（新闻/研报/一手观察），把它并入证据链
        ds = state["stock"].get("data_summary") or {}
        if ds.get("has_evidence"):
            dist = ds.get("sentiment_dist") or {}
            tags = ds.get("tag_dist") or {}
            pos = sum(v for k, v in dist.items() if "正面" in k)
            neg = sum(v for k, v in dist.items() if "负面" in k)
            top = (ds.get("top_links") or [{}])[0]
            evidences.append(_evidence(
                claim="核心产品/IP 的市场热度存在可追溯的外部证据（非主观判断）",
                indicator="本地数据记录库（近 %s 天）" % ds.get("window_days", 180),
                value=("共 %s 条：情绪 正面%s/负面%s；话题分布 %s" % (
                    ds.get("note_count", 0), pos, neg,
                    "、".join(f"{k}{v}" for k, v in list(tags.items())[:5]) or "—")),
                source="本地数据记录库(东财新闻/券商研报)",
                source_url=top.get("url"),
                reasoning="这些记录来自东方财富个股新闻与券商研报，每条都保留原文链接与来源机构，可点开逐条核对。"
                          "它回答的是「产品在真实世界卖不卖得动」，是财报数字的领先指标——财报只告诉你上个季度，新闻与终端动销告诉你现在。",
                data_quality=0.7 if ds.get("note_count", 0) >= 5 else 0.5,
                logic_strength=0.8,
                conflict_risk=0.2 if pos >= neg else 0.45,
            ))
            for tr in (ds.get("metric_trends") or [])[:3]:
                evidences.append(_evidence(
                    claim=f"「{tr['metric']}」已形成可跟踪的时间序列",
                    indicator=tr["metric"],
                    value="%s → %s%s（%s 至 %s，%s 个观测点，变动 %s%%）" % (
                        tr.get("from"), tr.get("to"), tr.get("unit") or "",
                        tr.get("from_date"), tr.get("to_date"), tr.get("points"),
                        tr.get("change_pct") if tr.get("change_pct") is not None else "—"),
                    source="用户录入/本地记录",
                    reasoning="单一时点的数字没有意义，趋势才有。该序列由用户持续录入（门店数/二手溢价率/销量等），"
                              "是判断 IP 处于放量期还是退潮期最直接的证据。注意样本量与录入者主观性，需与财报交叉验证。",
                    data_quality=0.6 if (tr.get("points") or 0) >= 4 else 0.4,
                    logic_strength=0.85,
                    conflict_risk=0.15,
                ))
        evidences.append(_evidence(
            claim="上述产品论断尚未完成交叉验证，属「待验证假设」",
            indicator="待验证风险项",
            value=pa.get("data_verification", "需以年报分部数据、券商研报、权威媒体交叉验证"),
            source="行业知识库",
            source_url="https://www.hibor.com.cn/",
            reasoning="本条明确标注为假设而非结论：系统当前没有接入实时销量/门店/研报数据，因此不做结论性判断。请以公司年报分部收入 + 券商研报（慧博/同花顺/Wind）核对后再赋予权重。",
            data_quality=0.35,
            logic_strength=0.6,
            conflict_risk=0.5,
        ))
    # 行业红旗扫描：把知识库 red_flags 作为可证伪清单展示
    flags = prof.get("red_flags") or []
    if flags:
        evidences.append(_evidence(
            claim=f"{prof.get('name', industry)}：行业级风险清单（逐项证伪后再下注）",
            indicator="行业红旗（知识库）",
            value="；".join(flags[:6]),
            source="行业知识库",
            reasoning="这些是该类商业模式的典型失效路径。每项都需要用当期数据回答「是/否/无法判断」，任一项命中都应下调估值溢价或仓位。",
            data_quality=0.6,
            logic_strength=0.75,
            conflict_risk=0.2,
        ))

    if impact > 1.5:
        v, t = "BUY", f"行业冲击 +{impact:.2f}pp，当前 {phase} 周期下产业链受益，议价力 evidence 正向"
    elif impact > 0.3:
        v, t = "BUY", f"行业温和受益（+{impact:.2f}pp），{phase} 周期有支撑"
    elif impact > -0.3:
        v, t = "HOLD", f"行业中性影响（{impact:.2f}pp），{phase} 周期中性"
    else:
        v, t = "SELL", f"行业冲击 {impact:.2f}pp，处于周期逆风位置"

    return {"industry_chain": _finalize_analyst(
        "产业链分析师", v, t, evidences,
        ["周期判断失误", "产业链意外重构", "技术路线颠覆", "核心产品/IP 生命周期退潮"],
        ["波特五力", "上下游议价力", "转换成本", "行业周期",
         "产品生命周期", "第二增长曲线单位经济模型"] + (["核心 IP 矩阵分析"] if pa else [])
    )}


def _analyst_macro(state: Dict) -> Dict:
    """宏观分析师：区分中国周期位置与全球产业周期，给出 evidence"""
    eco = state["stock"].get("economy") or {}
    phase_cn = eco.get("phase_cn", "?")
    phase_us = eco.get("phase_us", "?")
    # 快照数据若传入（来自 /api/economy/dashboard 的 snapshot）
    snap = (state["stock"].get("economy_snap") or {})
    cn = snap.get("中国", {})
    us = snap.get("美国", {})
    evidences = []

    # 中国证据链（附官方来源链接，用户可自行查证）
    cn_gdp = _safe_float(cn.get("GDP 同比%"))
    cn_cpi = _safe_float(cn.get("CPI 同比%"))
    cn_pmi = _safe_float(cn.get("制造业 PMI"))
    _has_cn = any(cn.get(k) is not None for k in ("GDP 同比%", "CPI 同比%", "制造业 PMI"))
    evidences.append(_evidence(
        claim=f"中国当前处于 {phase_cn} 阶段",
        indicator="GDP/CPI/PMI 组合",
        value=(f"GDP={cn_gdp:.1f}%, CPI={cn_cpi:.1f}%, PMI={cn_pmi:.1f}" if _has_cn
               else "宏观数据快照未传入（请先加载经济驾驶舱）"),
        source="AKShare(国家统计局/东财聚合)" if _has_cn else "宏观数据缺失",
        source_url="https://data.stats.gov.cn/easyquery.htm?cn=B01" if _has_cn else None,
        reasoning="美林时钟按增长与通胀相对 5 年均值的 z-score 划分；GDP 低于趋势而通胀粘性 -> 滞胀/衰退。数据源为国家统计局官方口径（AKShare 聚合），可点开链接自行核对。",
        data_quality=0.8 if _has_cn else 0.3,
        logic_strength=0.8,
    ))

    # 美国/全球证据
    us_gdp = _safe_float(us.get("GDP%"))
    us_cpi = _safe_float(us.get("CPI 同比%"))
    us_10y = _safe_float(us.get("10Y 国债%"))
    _has_us = any(us.get(k) is not None for k in ("GDP%", "CPI 同比%", "10Y 国债%"))
    evidences.append(_evidence(
        claim=f"美国/全球周期为 {phase_us}，中国不能独立引领全球产业周期",
        indicator="美国 GDP/CPI/10Y",
        value=(f"GDP={us_gdp:.1f}%, CPI={us_cpi:.1f}%, 10Y={us_10y:.2f}%" if _has_us
               else "宏观数据快照未传入"),
        source="AKShare(BEA/BLS 聚合)" if _has_us else "宏观数据缺失",
        source_url="https://www.bea.gov/data/gdp/gross-domestic-product" if _has_us else None,
        reasoning="中国对全球需求敏感（出口、大宗商品、半导体周期），全球周期是中国周期的边界条件。",
        data_quality=0.8 if _has_us else 0.3,
        logic_strength=0.8,
    ))

    # 复苏逻辑：若 phase_cn 是复苏，必须给出证据
    if "复苏" in phase_cn:
        evidences.append(_evidence(
            claim="中国若处复苏期，证据是内需/政策/库存共振而非主观定义",
            indicator="PMI 是否>50 / LPR 下调 / 库存周期",
            value=f"PMI={cn_pmi:.1f}, LPR={_safe_float(cn.get('LPR 1Y%')):.2f}%",
            source="AKShare(国家统计局/全国银行间同业拆借中心)",
            source_url="https://www.chinamoney.com.cn/",
            reasoning="复苏需 PMI 持续>50、信用利差收窄、企业补库存；单一指标不能定义。",
            data_quality=0.7,
            logic_strength=0.8,
        ))

    # 综合判断
    if "滞胀" in phase_cn or "衰退" in phase_cn:
        v, t = "SELL", f"中国 {phase_cn}，系统性下行风险；全球 {phase_us} 为中国周期边界"
    elif "复苏" in phase_cn and ("复苏" in phase_us or "过热" in phase_us):
        v, t = "BUY", f"中国 {phase_cn} + 全球 {phase_us}，顺周期资产受益，证据链一致"
    elif "复苏" in phase_cn:
        v, t = "HOLD", f"中国 {phase_cn} 但全球 {phase_us}，内需链优于外需链"
    else:
        v, t = "HOLD", f"中美 {phase_cn}/{phase_us}，宏观中性"

    return {"macro": _finalize_analyst(
        "宏观分析师", v, t, evidences,
        ["预测失误", "政策突变", "地缘冲击", "数据修订"],
        ["美林时钟", "全球产业链", "利率/汇率传导", "政策乘数"]
    )}


def _analyst_news(state: Dict) -> Dict:
    """事件/催化分析师：基于估值预警与潜在事件"""
    stock = state["stock"]
    val = stock.get("valuation", {})
    grade = val.get("grade", "")
    prf = stock.get("prefailure") or {}
    top_dissent = prf.get("top_dissent", "")
    evidences = []

    evidences.append(_evidence(
        claim="估值等级提示潜在定价风险/机会",
        indicator="估值上行评级",
        value=grade or "?",
        source="估值模型",
        reasoning="'显著低估'或'低估'提供正向催化空间；'高估'提示事件兑现不及预期的风险。",
        data_quality=0.7,
        logic_strength=0.65,
    ))
    evidences.append(_evidence(
        claim="首席反对点可能是尚未被市场定价的负面催化",
        indicator="top_dissent",
        value=top_dissent or "无",
        source="预先失败推理",
        reasoning="如果反对点涉及政策/技术/客户流失等具体事件，则构成潜在下行催化。",
        data_quality=0.6 if top_dissent else 0.4,
        logic_strength=0.7 if top_dissent else 0.5,
    ))

    if "高估" in grade or top_dissent:
        v, t = "SELL", "估值预警或首席反对点触发，存在未被定价的负面催化"
    elif "低估" in grade:
        v, t = "BUY", "估值等级提供正向催化空间，事件方向偏向上行"
    else:
        v, t = "HOLD", "无重大事件触发，按基本面分析"

    return {"news": _finalize_analyst(
        "事件/催化分析师", v, t, evidences,
        ["黑天鹅事件", "信息滞后", "政策突变"],
        ["事件驱动", "催化日历", "风险预警"]
    )}


# ------------------- 分析师权重公式 -------------------
ROLE_RELEVANCE = {
    "fundamental": 1.2,
    "technical": 1.0,
    "sentiment": 0.85,
    "industry_chain": 0.95,
    "macro": 0.75,
    "news": 0.65,
}


def _weight_analyst(name: str, a: Dict) -> float:
    """分析师投票权重公式：角色相关性 × 证据质量 × 时效性（本地模板时效=1.0）"""
    base = ROLE_RELEVANCE.get(name, 0.8)
    audit = a.get("evidence_audit", {})
    eq = (audit.get("avg_source_credibility", 0.5) +
          audit.get("avg_data_quality", 0.5) +
          audit.get("avg_logic_strength", 0.5)) / 3
    eq = _clamp(eq, 0.3, 1.0)
    recency = 1.0  # 本地实时数据
    weight = base * (0.4 + 0.6 * eq) * recency
    return round(weight, 2)


def node_analysts_parallel(state: Dict) -> Dict:
    """节点 1：6 位分析师并行"""
    analysts_local = [
        _analyst_fundamental, _analyst_technical, _analyst_sentiment,
        _analyst_industry, _analyst_macro, _analyst_news,
    ]
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {ex.submit(fn, state): fn.__name__ for fn in analysts_local}
        results = {}
        for fut in as_completed(futures):
            try:
                results.update(fut.result(timeout=10))
            except Exception as e:
                logger.warning("%s 异常: %s", futures[fut], e)
    return results


# ------------------- 节点 3/4：多空研究经理 -------------------
def node_research_bull(state: Dict) -> Dict:
    analysts = state["analysts"]
    bull_points = []
    bull_evidences = []
    bull_weight = bear_weight = 0.0
    for name, a in analysts.items():
        if not isinstance(a, dict):
            continue
        w = _weight_analyst(name, a)
        if a.get("verdict") == "BUY":
            bull_points.append(a.get("thesis", ""))
            bull_evidences.extend(a.get("evidence_chain", []))
            bull_weight += w
        elif a.get("verdict") in ("SELL", "AVOID"):
            bear_weight += w
    audit = _audit_evidence(bull_evidences[:6])
    conf = _derive_confidence(audit)
    return {"research_bull": {
        "role": "多头研究经理",
        "thesis": "多头观点(" + f"{bull_weight:.1f}票 vs {bear_weight:.1f}票)：" +
                  "；".join(bull_points[:3]) if bull_points else "多头观点较弱",
        "evidence_chain": bull_evidences[:8],
        "evidence_audit": audit,
        "weight": round(bull_weight, 2),
        "bear_weight": round(bear_weight, 2),
        "confidence": conf,
        "weight_derivation": "权重=Σ(分析师 BUY 投票×角色相关性×证据质量)；证据链经审计后推导置信度",
    }}


def node_research_bear(state: Dict) -> Dict:
    analysts = state["analysts"]
    bear_points = []
    bear_evidences = []
    bull_weight = bear_weight = 0.0
    for name, a in analysts.items():
        if not isinstance(a, dict):
            continue
        w = _weight_analyst(name, a)
        if a.get("verdict") in ("SELL", "AVOID"):
            bear_points.append(a.get("thesis", ""))
            bear_evidences.extend(a.get("evidence_chain", []))
            bear_weight += w
        elif a.get("verdict") == "BUY":
            bull_weight += w
    audit = _audit_evidence(bear_evidences[:6])
    conf = _derive_confidence(audit)
    return {"research_bear": {
        "role": "空头研究经理",
        "thesis": "空头观点(" + f"{bear_weight:.1f}票 vs {bull_weight:.1f}票)：" +
                  "；".join(bear_points[:3]) if bear_points else "空头观点较弱",
        "evidence_chain": bear_evidences[:8],
        "evidence_audit": audit,
        "weight": round(bear_weight, 2),
        "bull_weight": round(bull_weight, 2),
        "confidence": conf,
        "weight_derivation": "权重=Σ(分析师 SELL/AVOID 投票×角色相关性×证据质量)；证据链经审计后推导置信度",
    }}


# ------------------- 节点 5：交易员 -------------------
def node_trader(state: Dict) -> Dict:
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

    # Voting confidence is not a calibrated probability of investment profit.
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


# ------------------- 节点 6：风控三派 -------------------
def _risk_evidence(upside: float, debt: float, has_dissent: bool, label: str) -> List[Dict]:
    return [
        _evidence(f"{label}：评估上行空间", "upside", f"{upside:+.1f}%", "估值模型", "upside 越高，激进派越愿承担风险；越低，保守派越占上风。"),
        _evidence(f"{label}：评估杠杆安全垫", "负债率", f"{debt:.1f}%", "本地财报", "负债率>70% 大幅压缩容错空间。"),
        _evidence(f"{label}：评估反向证据", "top_dissent", "有" if has_dissent else "无", "预先失败推理", "存在首席反对点时，保守派权重上升。"),
    ]


def node_risk_debate(state: Dict) -> Dict:
    prf = state["stock"].get("prefailure") or {}
    has_dissent = bool(prf.get("top_dissent"))
    upside = _safe_float((state["stock"].get("valuation") or {}).get("upside"))
    debt = _safe_float((state["stock"].get("financials") or {}).get("debt_ratio"))

    # 激进派：上行空间大、负债低、无反对证据
    if upside > 30 and debt < 50 and not has_dissent:
        aggr_v, aggr_t = "BUY", f"激进派：上行空间 {upside:.1f}%、杠杆低、无首席反对，仍需核验凯利输入，不能从上行空间直接推导仓位"
    else:
        aggr_v, aggr_t = "HOLD", "激进派：条件不满足，放弃激进策略"

    # 保守派：上行有限 or 负债高 or 有反对证据
    if upside < 5 or debt > 70 or has_dissent:
        cons_v, cons_t = "SELL", f"保守派：上行有限 {upside:.1f}% / 负债 {debt:.1f}% / 反对点存在，建议观望"
    else:
        cons_v, cons_t = "HOLD", "保守派：复核亏损情景和凯利假设，止损价不保证实际成交"

    # 中性派：综合
    mod_t = "中性派：复核组合相关性与损失预算，仓位统一参考凯利情景计算"

    return {"risk_debate": {
        "aggressive": {"verdict": aggr_v, "thesis": aggr_t, "evidence_chain": _risk_evidence(upside, debt, has_dissent, "激进派")},
        "moderate": {"verdict": "HOLD", "thesis": mod_t, "evidence_chain": _risk_evidence(upside, debt, has_dissent, "中性派")},
        "conservative": {"verdict": cons_v, "thesis": cons_t, "evidence_chain": _risk_evidence(upside, debt, has_dissent, "保守派")},
    }}


# ------------------- 节点 7：组合经理 -------------------
def node_portfolio_manager(state: Dict) -> Dict:
    analysts = state["analysts"]
    trader = state["trader"]
    risk = state["risk_debate"]
    bull = state["research_bull"]
    bear = state["research_bear"]

    score_map = {"BUY": 1, "HOLD": 0, "SELL": -1, "AVOID": -1.5}
    weighted = 0.0
    weight_sum = 0.0
    for name, a in analysts.items():
        if not isinstance(a, dict):
            continue
        w = _weight_analyst(name, a)
        c = a.get("confidence", 50) / 100
        weighted += score_map.get(a.get("verdict"), 0) * w * c
        weight_sum += w * c
    avg_signal = weighted / weight_sum if weight_sum else 0

    bull_score = bull["weight"] - bull["bear_weight"]
    bear_score = bear["weight"] - bear["bull_weight"]
    action = trader["action"]
    pos = trader["position_size"]

    # 最终决策
    if avg_signal > 0.4 and bull_score > 0 and action in ("建仓", "观察"):
        final, conf = "BUY", min(85, int((avg_signal + 1) * 40))
    elif avg_signal < -0.4 or (bear_score > 0.5 and action == "回避"):
        final, conf = "SELL", min(85, int((1 - avg_signal) * 40))
    else:
        final, conf = "HOLD", 55

    arbiter = (
        f"分析师加权信号={avg_signal:+.3f}（权重=Σ 角色相关性×证据质量×置信度），"
        f"多头={bull_score:+.1f} vs 空头={bear_score:+.1f}，"
        f"交易员={action}（仓位{pos}），"
        f"三派风控：激进={aggressive_verdict(risk)} | 中性=HOLD | 保守={conservative_verdict(risk)}。"
        f"综合得出 {final} 评级。"
    )

    return {
        "decision": {
            "role": "组合经理（首席仲裁官）",
            "verdict": final,
            "confidence": conf,
            "confidence_derivation": "置信度基于加权分析师信号绝对值×交易员置信×风控一致性",
            "position_size": pos,
            "thesis": arbiter,
            "consensus_strength": round(abs(avg_signal), 2),
            "analyst_signal": round(avg_signal, 3),
            "weight_derivation": "分析师信号=Σ(verdict_score×权重×置信度)/Σ(权重×置信度)；权重=角色相关性×证据质量",
        }
    }


def aggressive_verdict(risk: Dict) -> str:
    return risk.get("aggressive", {}).get("verdict", "HOLD")


def conservative_verdict(risk: Dict) -> str:
    return risk.get("conservative", {}).get("verdict", "HOLD")


# ------------------- 主入口 -------------------
def run_council(stock: Dict) -> Dict:
    """Five research responsibilities and actual claim-targeted challenges."""
    t0 = time.time()
    from industry_jury import run as run_industry_jury
    result=run_industry_jury(stock)
    analysts=result.get('output')
    neutral={'verdict':None,'confidence':None,'thesis':'研究意见按证据与质询展示；交易和仓位由组合风险预算单独计算。','evidence_chain':[]}
    meta=result.get('jury_meta',{})
    disagreements=meta.get('unresolved_disagreements',[])
    subject_claims=[c for key,a in analysts.items() if key!='challenger' for c in a.get('evidence_chain',[])]
    challenger=analysts.get('challenger') or {'evidence_chain':[],'thesis':'尚无有原文支持的反方质询'}
    observations='\n'.join('- ['+c['claim_id']+'] '+c['claim'] for c in subject_claims) or '尚无通过来源检查的专项论点。'
    tasks='\n\n'.join('观察：'+c['indicator']+'\n推翻条件：'+c['falsifier']+'\n依据：'+str(c.get('source') or '待补原始资料') for c in meta.get('next_checks',[])) or '先取得公司原始披露，补齐各研究职责列出的证据缺口。'
    gap_text='\n'.join('- '+analysts[g['role']]['role']+'：'+g['question'] for g in meta.get('evidence_gaps',[])) or '角色未申报额外缺口；仍需人工核验推论，不能视为事实已全部确认。'
    decision_text='## 尚未解决的关键分歧\n'+('\n\n'.join('论点：'+d['claim']+'\n质询：'+d['challenge']+'\n检验：'+d['test']+'\n观察：'+d['indicator'] for d in disagreements) or '尚未形成有原文支持的交叉质询；不能据此判定所有论点成立。')
    decision_text+='\n\n## 下一步实践检验\n'+('\n'.join('- '+c['indicator']+'；推翻条件：'+c['falsifier'] for c in meta.get('next_checks',[])) or '先取得公司原始披露，再验证各研究职责的关键问题。')
    state={'analysts':analysts,'research_bull':{**neutral,'role':'已提出的专项论点','thesis':observations,'evidence_chain':subject_claims},
        'research_bear':{**neutral,**challenger,'role':'反方交叉质询'},
        'trader':{**neutral,'action':'逐项开展实践检验','thesis':tasks,'next_checks':meta.get('next_checks',[]),
                  'position_size':'请在仓位模块单独设置风险预算','stop_loss_pct':None,'take_profit_pct':None},
        'risk_debate':{'moderate':{**neutral,'role':'分歧与证据缺口','thesis':decision_text+'\n\n证据缺口：\n'+gap_text,
                                    'unresolved_disagreements':disagreements,'evidence_gaps':meta.get('evidence_gaps',[])}},
        'decision':{**neutral,'verdict':None,'research_status':'待核验研究观点' if result.get('output') else '研究未完成','confidence':None,'thesis':decision_text,'position_size':'由组合风险预算单独计算'},'llm_used':result.get('output') is not None,
        'fallback_reason':result.get('reason'),'elapsed_ms':int((time.time()-t0)*1000)}
    from decision_card import build as build_decision_card
    card=build_decision_card({**stock,'research_evidence':[]},analysts)
    card['thesis']=decision_text
    state['decision'].update(card)
    state['decision']['unresolved_disagreements']=disagreements
    state['decision']['next_checks']=meta.get('next_checks',[])
    state['decision']['evidence_gaps']=meta.get('evidence_gaps',[])
    state['jury_meta']=result.get('jury_meta',{})
    state['llm_used']=bool(state['jury_meta'].get('calls'))
    state['decision']['research_status']='待核验研究观点' if any(a.get('evidence_chain') for a in analysts.values()) else '研究未完成'
    return state


# ------------------- 单大师独立咨询（RAG + 可选 LLM） -------------------
def run_single_master(master_key: str, stock: Dict, use_llm: bool = True) -> Dict:
    """Single method label, with the same original-source checks as the jury."""
    if master_key not in ep.MASTER_PROMPTS:
        return {"error": f"未知大师：{master_key}", "available": list(ep.MASTER_PROMPTS.keys())}

    cfg = ep.MASTER_PROMPTS[master_key]
    prompt = ep.build_master_prompt(master_key, stock)
    from industry_jury import run_framework
    result=run_framework(master_key,stock,prompt,use_llm=use_llm)
    output=result['output']
    output['role']=cfg['name']+'相关方法研究（非本人意见）'
    output['models_used']=cfg.get('models',[])
    llm_used=bool(result.get('calls'))
    has_evidence=bool(output['evidence_chain'])
    return {
        "master": master_key, "name": cfg["name"], "emoji": cfg["emoji"],
        "rag_hits": [], "llm_used": llm_used, "output": output,
        "source": ("缓存中的原文支持研究" if result.get('cache_reused') else str(result.get('provider') or 'AI')+' · 原文支持研究') if has_evidence else "专项证据未完成",
        "fallback_reason": result.get("reason"), "model": result.get("model"),
        "prompt_excerpt": prompt[:300], "models": cfg.get("models", []),
        "cache_reused":bool(result.get('cache_reused')),"source_report_version":result.get('source_report_version'),
        "materials_record_id":result.get('materials_record_id'),"materials_collected_at":result.get('materials_collected_at'),
        "materials_after_report_snapshot":bool(result.get('materials_after_report_snapshot')),
        "research_status":"待核验研究观点" if has_evidence else "待补专项证据",
        "schema":"expert-framework/3","public_person_note":"研究方法标签不代表任何真实人物本人意见。",
    }


def _validate_master_output(text,materials=None):
    """No trusted material pack means no acceptable company-specific claims."""
    from industry_jury import validate_output
    if not materials:return None
    return validate_output(text,materials,'framework')


def _local_master_judgment(master_key: str, stock: Dict, hits: List[Dict]) -> Dict:
    """A failed AI call yields an evidence summary, never invented expert votes."""
    cfg=ep.MASTER_PROMPTS[master_key]
    sections=stock.get('research_evidence') or []
    rows=[e for section in sections if isinstance(section,dict) for e in section.get('evidence',[]) if isinstance(e,dict) and e.get('source')]
    evidence=[_evidence(e.get('claim',''),e.get('indicator') or e.get('section','研究材料'),e.get('variable','待检验'),e['source'],e.get('mechanism') or '报告证据摘要；尚未形成独立专家论证',source_cred=.4,data_quality=.4,logic_strength=.3) for e in rows[:12]]
    return {'verdict':'HOLD','confidence':0,'confidence_derivation':'未形成独立研究判断，不用默认数值计算置信度',
        'thesis':'规则摘要：AI未完成分析；HOLD表示暂不形成行动判断，不是持有建议',
        'evidence_chain':evidence,'evidence_audit':_audit_evidence(evidence),'models_used':cfg.get('models',[]),
        'risks':['缺失指标保持未知，未以零代替','投资框架标签不代表相关人物本人意见'],
        'checklist_pass':[], 'checklist_fail':['商业模式与产品竞争','管理层激励与兑现','未来经营驱动','反对证据与证伪条件'],
        'one_line':'研究未完成，查看证据与待核验问题','mode':'evidence_summary'}


def _retired_threshold_master_judgment(master_key: str, stock: Dict, hits: List[Dict]) -> Dict:
    """基于大师风格 + 数据 + RAG 的本地回退判断，输出 evidence_chain"""
    cfg = ep.MASTER_PROMPTS[master_key]
    fin = stock.get("financials") or {}
    val = stock.get("valuation") or {}
    roe = _safe_float(fin.get("roe"))
    pe = _safe_float(fin.get("pe_ttm"))
    upside = _safe_float(val.get("upside"))
    debt = _safe_float(fin.get("debt_ratio"))
    fcf = _safe_float(fin.get("fcf"))
    div_yield = _safe_float(fin.get("div_yield"))
    gm = _safe_float(fin.get("gross_margin"))
    industry = stock.get("basic", {}).get("industry", "")
    cap = _safe_float(fin.get("capital_allocation_score"), 5.0)

    evidences = []
    verdict = "HOLD"
    thesis = "数据不足，建议补充"

    # 通用证据：估值
    evidences.append(_evidence(
        "估值模型给出定量空间", "upside", f"{upside:+.1f}%", "估值模型",
        "DCF/DDM 仅作工具，需结合护城河与管理判断。",
        data_quality=0.75, logic_strength=0.7,
    ))

    if master_key == "buffett":
        score = 0
        if roe > 20:
            score += 30; evidences.append(_evidence("高 ROE", "ROE", f"{roe:.1f}%", "本地财报", "ROE>20% 显示生意优秀。", data_quality=0.85, logic_strength=0.8))
        elif roe > 15:
            score += 15; evidences.append(_evidence("合格 ROE", "ROE", f"{roe:.1f}%", "本地财报", "ROE>15% 合格但非卓越。"))
        else:
            evidences.append(_evidence("ROE 偏低", "ROE", f"{roe:.1f}%", "本地财报", "ROE<15% 可能是平庸生意。", data_quality=0.85, logic_strength=0.75))
        if fcf > 0:
            score += 25; evidences.append(_evidence("正 FCF", "FCF", f"{fcf:.2e}", "本地财报", "FCF 为正是利润含金量的关键证据。"))
        if debt < 40:
            score += 20; evidences.append(_evidence("低负债", "负债率", f"{debt:.1f}%", "本地财报", "低负债提供安全边际。"))
        if gm > 40:
            score += 15; evidences.append(_evidence("强定价权", "毛利率", f"{gm:.1f}%", "本地财报", "毛利率>40% 暗示护城河。"))
        if cap >= 6:
            score += 10; evidences.append(_evidence("资本配置纪律", "资本配置评分", f"{cap:.1f}/10", "本地财报", "管理层能增厚每股价值。"))
        if "银行" in industry or "保险" in industry:
            score -= 15; evidences.append(_evidence("金融业局限", "行业", industry, "行业知识库", "金融业难以评估护城河，保守观望。"))
        verdict = "BUY" if score >= 60 else "HOLD" if score >= 30 else "AVOID"
        thesis = f"巴菲特视角：护城河 evidence {len(evidences)} 条，综合得分 {score}，{verdict}"

    elif master_key == "munger":
        upside_score = 35 if upside > 30 else 20 if upside > 10 else 5 if upside > 0 else -20
        roe_score = min(30, max(0, roe * 1.5))
        score = upside_score + roe_score
        if upside > 50:
            evidences.append(_evidence("警惕叙事溢价", "upside", f"{upside:+.1f}%", "行为金融推断", "上涨空间过大，需检查是否陷入群体性乐观。", conflict_risk=0.4))
        verdict = "BUY" if score >= 50 else "HOLD" if score >= 20 else "SELL"
        thesis = f"芒格视角：跨学科证据（ROE/估值/心理陷阱）综合，{verdict}"

    elif master_key == "graham":
        cp, cf = [], []
        if 0 < pe < 15: cp.append(f"PE {pe:.1f}<15")
        elif pe > 0: cf.append(f"PE {pe:.1f} 偏高")
        if roe > 8: cp.append(f"ROE {roe:.1f}% 稳定")
        if div_yield > 3.5: cp.append(f"股息率 {div_yield:.1f}%")
        elif div_yield > 0: cf.append(f"股息率 {div_yield:.1f}% 偏低")
        if debt < 50: cp.append(f"负债率 {debt:.1f}%<50%")
        else: cf.append(f"负债率 {debt:.1f}% 偏高")
        if upside > 30: cp.append(f"上涨空间 {upside:.1f}% 充足")
        elif upside < 0: cf.append("价格已透支，无安全边际")
        score = len(cp) * 20 - len(cf) * 15
        verdict = "BUY" if score >= 50 else "HOLD" if score >= 10 else "AVOID"
        thesis = f"格雷厄姆视角：量化清单 {len(cp)} 通过 / {len(cf)} 未通过，{verdict}"
        for c in cp: evidences.append(_evidence("量化通过", c, "通过", "本地财报", "满足防御型投资者标准。"))
        for c in cf: evidences.append(_evidence("量化未通过", c, "未通过", "本地财报", "不满足安全边际标准。", conflict_risk=0.35))

    elif master_key == "lynch":
        peg = pe / roe if roe > 0 else pe / 10
        verdict = "BUY" if peg < 1 else "HOLD" if peg < 2 else "SELL"
        evidences.append(_evidence("PEG", "PEG", f"{peg:.2f}", "本地财报", "PEG<1 是林奇快速增长股阈值。"))
        evidences.append(_evidence("增长持续性", "ROE", f"{roe:.1f}%", "本地财报", "ROE 是增长质量的一面镜子。"))
        thesis = f"林奇视角：PEG={peg:.2f}，{verdict}"

    elif master_key == "memos":
        phase = (stock.get("economy") or {}).get("phase_cn", "?")
        upside_score = 30 if upside > 30 else 10 if upside > 0 else 0
        verdict = "BUY" if upside_score >= 20 else "HOLD"
        evidences.append(_evidence("周期位置", "宏观阶段", phase, "宏观模型", "当前周期决定赔率/胜率。"))
        evidences.append(_evidence("赔率/胜率", "upside", f"{upside:+.1f}%", "估值模型", "上涨空间>30% 才值得承担周期风险。"))
        thesis = f"马克斯视角：{phase} 周期，赔率{'合适' if upside > 20 else '不足'}，{verdict}"

    elif master_key == "damodaran":
        # 理论增速 g = ROE × 留存率（百分比口径：22.23 × 0.6 ≈ 13.3%）
        payout = min(_safe_float(fin.get("payout_ratio"), 0.4) or 0.4, 1.0)
        g_theory = roe * (1 - payout) if roe > 0 else 0
        coherent = 3 <= g_theory <= 18   # 可持续增速区间 3%~18% 视为故事与数字自洽
        verdict = "BUY" if upside > 20 and coherent else "HOLD" if upside > 0 else "SELL"
        evidences.append(_evidence("增长率闭环", "理论增速 g=ROE×留存率", f"{g_theory:.1f}%（ROE {roe:.1f}% × 留存 {1-payout:.0%}）", "估值模型", "增速=再投资率×ROE，需自洽。"))
        evidences.append(_evidence("估值工具交叉验证", "upside", f"{upside:+.1f}%", "估值模型", "DCF 只是工具，需与相对估值交叉。"))
        thesis = f"达莫达兰视角：DCF 故事与数字{'自洽' if coherent else '不自洽'}，{verdict}"

    elif master_key == "dalio":
        phase = (stock.get("economy") or {}).get("phase_cn", "?")
        debt_ok = debt < 60
        # 可信度加权：证据质量越高，结论越稳
        score = 0
        if debt_ok:
            score += 20; evidences.append(_evidence("杠杆安全", "负债率", f"{debt:.1f}%", "本地财报", "长期债务周期下行阶段，低杠杆是生存前提。"))
        if fcf > 0:
            score += 20; evidences.append(_evidence("现金创造", "FCF", f"{fcf:.2e}", "本地财报", "真实现金流是抗周期波动的护城河。"))
        if "复苏" in phase or "过热" in phase:
            score += 15; evidences.append(_evidence("周期位置有利", "宏观阶段", phase, "宏观模型", "增长超预期环境利好顺周期资产。"))
        else:
            evidences.append(_evidence("周期位置不利", "宏观阶段", phase, "宏观模型", "滞胀/衰退阶段优先保护本金。", conflict_risk=0.4))
        verdict = "BUY" if score >= 45 and upside > 10 else "HOLD" if score >= 20 else "SELL"
        thesis = f"达利欧视角：可信度加权 evidence {len(evidences)} 条，周期 {phase}，{verdict}"

    elif master_key == "schwarzman":
        score = 0
        if debt < 40:
            score += 25; evidences.append(_evidence("低杠杆", "负债率", f"{debt:.1f}%", "本地财报", "最坏情景下本金保护更强。"))
        if fcf > 0:
            score += 25; evidences.append(_evidence("正 FCF", "FCF", f"{fcf:.2e}", "本地财报", "自由现金流是干粉来源。"))
        if cap >= 6:
            score += 20; evidences.append(_evidence("资本配置优秀", "资本配置评分", f"{cap:.1f}/10", "本地财报", "管理层执行与资本纪律良好。"))
        if upside < 0:
            score -= 20; evidences.append(_evidence("估值无安全边际", "upside", f"{upside:+.1f}%", "估值模型", "价格高于内在价值时，先求不败。", conflict_risk=0.35))
        verdict = "BUY" if score >= 50 and upside > 10 else "HOLD" if score >= 20 else "SELL"
        thesis = f"苏世民视角：下行保护与资本配置 evidence 综合，{verdict}"

    elif master_key == "soros":
        phase = (stock.get("economy") or {}).get("phase_cn", "?")
        # 反身性：若 upside 高且宏观叙事有利 -> 叙事自我强化
        narrative_strength = 1 if upside > 20 and ("复苏" in phase or "过热" in phase) else -1 if upside < 0 else 0
        if narrative_strength == 1:
            verdict = "BUY"
            thesis = f"索罗斯视角：{phase} 周期下 AI/成长叙事与价格可能反身性强化，小仓位试探"
        elif narrative_strength == -1:
            verdict = "SELL"
            thesis = "索罗斯视角：主流叙事与价格互相强化至拥挤，等待证伪信号即退出"
        else:
            verdict = "HOLD"
            thesis = "索罗斯视角：叙事方向不明，不确定性高，控制仓位"
        evidences.append(_evidence("反身性叙事", "宏观阶段+upside", f"{phase}/{upside:+.1f}%", "宏观叙事推断", "价格与基本面反馈环方向决定仓位。"))
        evidences.append(_evidence("证伪清单", "top_dissent", (stock.get("prefailure") or {}).get("top_dissent") or "无", "预先失败推理", "明确可证伪条件才能在错误变贵前退出。"))

    else:
        return _empty_output(cfg["name"])

    audit = _audit_evidence(evidences)
    conf = _derive_confidence(audit)
    return {
        "verdict": verdict,
        "confidence": conf,
        "confidence_derivation": "置信度=round((avg_source_cred×0.3 + avg_data_quality×0.25 + avg_logic_strength×0.35 + (1-max_conflict)×0.1)×100)",
        "thesis": thesis,
        "evidence_chain": evidences,
        "evidence_audit": audit,
        "models_used": cfg.get("models", []),
        "risks": ["证据时效性", "模型假设", "黑天鹅"] + (["LLM 未启用，本地规则可能偏保守"] if not hits else []),
        "checklist_pass": [e["claim"] for e in evidences if e["conflict_risk"] < 0.3][:4],
        "checklist_fail": [e["claim"] for e in evidences if e["conflict_risk"] >= 0.3][:4],
        "one_line": f"{cfg['name']}：{verdict}，{thesis[:40]}",
    }


def _empty_output(name: str) -> Dict:
    return {
        "verdict": "HOLD", "confidence": 50,
        "thesis": "数据不足，建议补充", "evidence_chain": [],
        "evidence_audit": _audit_evidence([]), "models_used": [],
        "risks": [], "checklist_pass": [], "checklist_fail": [],
        "one_line": f"{name}：数据不足",
    }


if __name__ == "__main__":
    sample = {
        "basic": {"name": "英伟达", "code": "NVDA", "market": "US",
                  "industry": "半导体/科技", "price": 175.0, "currency": "USD",
                  "product": "GPU/AI 芯片"},
        "financials": {"roe": 101.5, "pe_ttm": 45, "pb": 25, "div_yield": 0.03,
                       "gross_margin": 75, "net_margin": 50, "debt_ratio": 30, "fcf": 96700000000,
                       "customer_concentration": "前四大云厂商占 40%+", "capital_allocation_score": 8.5},
        "valuation": {"method": "DCF", "p50": 220, "p10": 110, "p90": 380,
                "upside": 25.7, "grade": "适度低估"},
        "prefailure": {"consensus": "买入", "dissent": "", "top_dissent": "AI 资本开支见顶"},
        "economy": {"phase_cn": "滞胀", "phase_us": "过热", "ind_impact": -2.84},
    }
    print("===== 单大师测试（达利欧）=====")
    r = run_single_master("dalio", sample)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    print("\n===== 7 步流水线测试 =====")
    res = run_council(sample)
    print(json.dumps(res["decision"], ensure_ascii=False, indent=2))
    print(f"耗时 {res['elapsed_ms']} ms")
