"""IDOS 五步分析框架 + 10 角辩论庭（含首席仲裁官与加权投票）。
AI 用 DeepSeek；无 Key 时由本地数据驱动模板兜底，保证可用。
"""
import os
import json
import logging
import config
import ai_client

logger = logging.getLogger("idos.prefailure")

# ===================== IDOS 系统提示词（五步安检门）=====================
IDOS_SYSTEM_PROMPT = """你是严格遵循《IDOS 2.0 投资决策操作系统》的专业基本面分析助手。
核心原则：「正向进攻靠深度，逆向防守靠制度」。你仅做标准化分析，绝不提供任何买卖建议。

【不可突破的底层铁则】
1. 流程强制：必须严格按「五步安检门」顺序输出，每步必须附带防御检查点结论。
2. 防御优先：先提示风险，再讲利好；对乐观假设必须反向质疑，禁止无数据支撑的乐观判断。
3. 矛盾聚焦：反复锚定核心主要矛盾，区分「市场担忧的主要矛盾」和「炒作的次要矛盾」。
4. 诚实边界：数据不足时标注「待用户补充验证」，绝不编造财务数据或行业事实。
5. 合规红线：结论仅为研究辅助，禁出现「买入/卖出/抄底/逃顶」等明确交易指令。

【五步标准化输出规范】
第一步 战略筛选漏斗（看什么）：致命负债筛查；初筛 3 个颠覆风险；第一版主要矛盾；结论(通过/暂缓/排除)。
第二步 深度解剖与实地验证（看透）：芒格做空清单 3 条+逻辑链；一致性验证(财报 vs 行业常识)；待验证项 3 条。
第三步 估值定价与肥尾压测（值多少）：给出估值区间(乐观/中性/悲观)；肥尾极端左尾提示；安全边际与建议观察价；估值结论。
第四步 终极多维审判（买不买）：主次矛盾校验；通关结论(通过/未通过)；附强制看空报告(3 看空逻辑+12个月腰斩推演+量化止损+跟踪指标)。
第五步 决策跟踪与复盘（怎么修正）：决策档案摘要；季度跟踪 5 指标；复盘纠偏标准。
尾部固定免责声明。所有数值以用户提供为准，你只负责解读与推理。"""


def build_data_brief(data, valuation):
    cur = data.get("currency", "CNY")
    brief = []
    brief.append(f"股票：{data.get('name')}({data.get('code')}) 市场:{data.get('market')} 现价:{data.get('price')} {cur}")
    brief.append(f"行业：{data.get('sector')} 是否金融:{data.get('is_financial')}")
    brief.append(f"ROE:{_roepct(data.get('roe'))} 分红率:{_pct(data.get('payout_ratio'))} 每股股利:{data.get('dps')} 股息率:{data.get('dividend_yield')}%")
    brief.append(f"自由现金流FCF:{data.get('fcf')} 总股本:{data.get('shares')} 净负债:{data.get('net_debt')}")
    sel = valuation.get("selection", {})
    brief.append(f"估值模型选型：{valuation.get('model')}；选型理由：{'；'.join(sel.get('reasons', []))}")
    sc = valuation.get("scenarios")
    if sc:
        brief.append(f"蒙特卡洛情景(单位{cur})：乐观P90={sc['optimistic_p90']} 中性P50={sc['neutral_p50']} 悲观P10={sc['pessimistic_p10']} 肥尾P5={sc['fat_tail_p5']}")
        brief.append(f"当前价={sc['current_price']} 中性安全边际={sc['margin_of_safety_p50']}% 概率价值高于现价={sc['prob_value_above_price']}%")
    if valuation.get("dcf") and valuation["dcf"].get("stats"):
        d = valuation["dcf"]["stats"]
        brief.append(f"DCF分布：P10={d['p10']} P50={d['p50']} P90={d['p90']} P5(肥尾)={d['p5']}")
    if valuation.get("ddm") and valuation["ddm"].get("stats"):
        d = valuation["ddm"]["stats"]
        brief.append(f"DDM分布：P10={d['p10']} P50={d['p50']} P90={d['p90']} P5(肥尾)={d['p5']}")
    brief.append(f"数据来源：{data.get('data_source')}（若为 sample 则为离线演示样本，请提示用户以实时数据校验）")
    return "\n".join(brief)


def _pct(x, digits=2):
    """将小数格式化为百分比字符串。"""
    if x is None:
        return "—"
    try:
        return f"{round(float(x) * 100, digits)}%"
    except Exception:
        return str(x)


def _roepct(x, digits=2):
    """ROE 展示：系统统一为百分比口径（22.23 表示 22.23%），仅小数口径（<=1）时×100。"""
    if x is None:
        return "—"
    try:
        v = float(x)
        return f"{round(v * 100, digits) if 0 < v <= 1 else round(v, digits)}%"
    except Exception:
        return str(x)


def _b(x, digits=2):
    """将金额格式化为 B（十亿）单位字符串。"""
    if x is None:
        return "—"
    try:
        return f"{round(float(x) / 1e9, digits)}B"
    except Exception:
        return str(x)


def generate_idos_report(data, valuation):
    brief = build_data_brief(data, valuation)
    user = f"以下是已核算的数据与估值结果，请按 IDOS 五步框架输出结构化分析报告（Markdown）：\n\n{brief}"
    txt = ai_client.chat(IDOS_SYSTEM_PROMPT, user, max_tokens=3000, temperature=0.3)
    if txt:
        return {"source": "deepseek", "report": txt}
    # 本地兜底
    return {"source": "local-template", "report": _local_idos_report(data, valuation)}



def _local_idos_report(data, valuation):
    cur = data.get("currency", "CNY")
    sel = valuation.get("selection", {})
    sc = valuation.get("scenarios")
    lines = []
    lines.append(f"# {data.get('name')}（{data.get('code')}）IDOS 五步分析报告")
    lines.append(f"> 数据来源：{data.get('data_source')}｜模型选型：**{valuation.get('model')}**")
    lines.append("")

    # 第一步：战略筛选漏斗（表格）
    lines.append("## 第一步 战略筛选漏斗（看什么）")
    concl = "通过（可进入深度解剖）" if not data.get("is_financial") else "暂缓（金融机构需专用框架）"
    lines.append("| 检查项 | 数值/结论 | 说明 |")
    lines.append("|---|---|---|")
    lines.append(f"| 行业属性 | {data.get('sector') or '—'} | 初判生意模式与周期位置 |")
    lines.append(f"| 是否金融机构 | {'是' if data.get('is_financial') else '否'} | 金融机构需用 PB-ROE/资本充足率框架 |")
    lines.append(f"| 净负债 | {_b(data.get('net_debt'))} {cur} | 负值=净现金，安全性更高 |")
    lines.append(f"| ROE | {_roepct(data.get('roe'))} | 资本回报质量 |")
    lines.append(f"| 分红率 | {_pct(data.get('payout_ratio'))} | 资本配置与再投资特征 |")
    lines.append(f"| 主要矛盾 | 市场担忧 vs 实际基本面 | 第一版假设，需用后续步骤证伪 |")
    lines.append(f"| 防御检查点结论 | **{concl}** | — |")
    lines.append("")

    # 第二步：深度解剖与实地验证（表格）
    lines.append("## 第二步 深度解剖与实地验证（看透）")
    lines.append("| 检查项 | 数值 | 解读 |")
    lines.append("|---|---|---|")
    lines.append(f"| FCF | {_b(data.get('fcf'))} {cur} | 利润含金量与再投资能力 |")
    lines.append(f"| 净利润 | {_b(data.get('net_income'))} {cur} | 与 FCF 口径比对，看利润质量 |")
    lines.append(f"| 毛利率 | {_pct(data.get('gross_margin'))} | 定价权与成本结构 |")
    lines.append(f"| 负债率 | {_pct(data.get('debt_ratio'))} | 高杠杆会放大周期波动 |")
    lines.append(f"| 芒格做空清单 | ROE/净负债/成长透支 | 高 ROE 是否靠杠杆？分红是否可持续？ |")
    lines.append(f"| 待验证项 | ① 近 3 年营收/利润复合增速 ② 资本开支强度 ③ 大股东与治理 | 需用户用实时财报核验 |")
    lines.append(f"| 防御检查点结论 | **数据基本自洽，关键假设待核验** | — |")
    lines.append("")

    # 第三步：估值定价与肥尾压测（表格）
    lines.append("## 第三步 估值定价与肥尾压测（值多少）")
    lines.append(f"**选型理由**：{'；'.join(sel.get('reasons', []))}")
    if sc:
        lines.append("| 情景 | 估值 | 含义 |")
        lines.append("|---|---|---|")
        lines.append(f"| 乐观（P90） | **{sc['optimistic_p90']}** {cur} | 偏乐观假设下的内在价值 |")
        lines.append(f"| 中性（P50） | **{sc['neutral_p50']}** {cur} | 基准假设下的内在价值 |")
        lines.append(f"| 悲观（P10） | **{sc['pessimistic_p10']}** {cur} | 偏悲观假设下的内在价值 |")
        lines.append(f"| 肥尾极端低位（P5） | **{sc['fat_tail_p5']}** {cur} | 左尾极端风险价 |")
        lines.append(f"| 当前价 | **{sc['current_price']}** {cur} | — |")
        lines.append(f"| 中性安全边际 | **{sc['margin_of_safety_p50']}%** | P50 相对现价的空间 |")
        lines.append(f"| 价值高于现价概率 | **{sc['prob_value_above_price']}%** | 蒙特卡洛 1 万次统计 |")
        lines.append(f"| 50%安全边际观察价 | **{round(sc['neutral_p50']*0.5,2)}** {cur} | 仅供参考的极端击球区 |")
    lines.append(f"- **防御检查点结论：估值区间已给出，肥尾左尾须作为仓位上限约束。**")
    lines.append("")

    # 第四步：终极多维审判（表格）
    lines.append("## 第四步 终极多维审判（买不买）")
    if sc and sc.get("margin_of_safety_p50") is not None and sc["margin_of_safety_p50"] > 30:
        verdict = "通过（安全边际充足，但仅作研究参考）"
    else:
        verdict = "未通过/暂缓（安全边际不足或数据有限）"
    lines.append("| 维度 | 结论 | 说明 |")
    lines.append("|---|---|---|")
    lines.append(f"| 主次矛盾校验 | 当前以次要矛盾（短期情绪）驱动时需触发最高警告 | 避免被短期叙事带偏 |")
    lines.append(f"| 通关结论 | **{verdict}** | 综合估值、质量、风险后的初步裁决 |")
    lines.append(f"| 强制看空报告 | 需求证伪/分红失效/贴现率上行 | 任一情景发生都可能导致估值中枢下移 30%+ |")
    lines.append(f"| 12 个月腰斩推演 | 估值与情绪双杀 | 概率中等偏低但非零 |")
    lines.append(f"| 量化风控 | 单仓≤15%、行业≤30% | 硬止损与仓位上限 |")
    lines.append("")

    # 第五步：决策跟踪与复盘（表格）
    lines.append("## 第五步 决策跟踪与复盘（怎么修正）")
    lines.append("| 跟踪项 | 频率 | 纠偏标准 |")
    lines.append("|---|---|---|")
    lines.append("| 营收增速 | 季度 | 实际增速偏离假设 >30% 时重新建模 |")
    lines.append("| 净利润 | 季度 | 与 FCF 口径出现持续背离时预警 |")
    lines.append("| FCF | 季度 | 自由现金流转负或大幅下滑时复核 |")
    lines.append("| 分红率 | 季度 | 分红不可持续时 DDM/绝对估值失效 |")
    lines.append("| ROE | 季度 | ROE 趋势恶化时重新评估护城河 |")
    lines.append("")

    lines.append("---")
    lines.append("⚠️ 免责声明：本报告仅为个人研究辅助，所有数值由模型推算，不构成任何投资建议。投资有风险，决策须自主。")
    # 规范化：表格前必须有空行。
    # 否则 Markdown 解析器会把「标题/粗体说明 + 表格行」视为同一个块，
    # 块的 every(startsWith("|")) 判定失败，表格会退化成纯文本 pipe 行。
    norm = []
    for i, ln in enumerate(lines):
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        is_tbl_head = (
            ln.strip().startswith("|")
            and bool(nxt)
            and "-" in nxt
            and set(nxt) <= set("|-: ")
        )
        if is_tbl_head and norm and norm[-1].strip() != "":
            norm.append("")
        norm.append(ln)
    return "\n".join(norm)


# ===================== 10 角辩论庭 + 首席仲裁官 + 加权投票 =====================
# 10 位专家覆盖更细分的视角，避免单一极端观点主导；首席仲裁官（AI）总结分歧、
# 模拟辩论并输出「共识概率分布」；加权投票让历史准确率高的专家权重更高。
ROLE_DEFS = [
    {"key": "bull", "name": "乐观派（成长多头）", "stance": "看涨",
     "focus": "论证核心投资逻辑为何成立，列出最有力的看涨理由与催化剂。"},
    {"key": "bear", "name": "做空派（芒格式清单）", "stance": "看空",
     "focus": "列出公司最可能失败的合理理由，并给出逻辑链（逆向思维）。"},
    {"key": "redteam", "name": "红队攻击手", "stance": "看空",
     "focus": "针对估值与核心假设逐条找漏洞（增长率、贴现率、分红可持续性）。"},
    {"key": "risk", "name": "风险与合规官", "stance": "风控",
     "focus": "极端情景冲击、仓位上限、合规红线与信息披露风险。"},
    {"key": "judge", "name": "终审法官（预先失败推演）", "stance": "中性",
     "focus": "综合裁决(通过/未通过/暂缓)；若 12 个月后失败，最可能是为什么。"},
    {"key": "cycle", "name": "周期派（美林时钟）", "stance": "中性",
     "focus": "把标的放进宏观周期（衰退/复苏/过热/滞胀）与利率环境审视。"},
    {"key": "quant", "name": "估值派（安全边际）", "stance": "中性",
     "focus": "相对估值与绝对安全边际：当前价相对 P50/P10 的便宜程度。"},
    {"key": "industry", "name": "产业派（产业链）", "stance": "看涨",
     "focus": "产业链位置、竞争格局、技术路线与护城河可持续性。"},
    {"key": "behavior", "name": "行为金融派", "stance": "中性",
     "focus": "市场情绪、认知偏差、筹码结构与一致性预期风险。"},
    {"key": "allocator", "name": "资本配置派（全天候）", "stance": "中性",
     "focus": "机会成本：相对股票/债券/实业/现金，这笔配置是否最优。"},
]

BASE = os.path.dirname(os.path.abspath(__file__))
ROLE_WEIGHTS_PATH = os.path.join(BASE, "role_weights.json")


def _load_role_weights():
    try:
        with open(ROLE_WEIGHTS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_role_weights(w):
    try:
        with open(ROLE_WEIGHTS_PATH, "w", encoding="utf-8") as f:
            json.dump(w, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def record_role_accuracy(key, correct: bool):
    """记录某专家一次预测对错，更新其历史权重（对了+0.1，错了-0.2，夹在[0.3,3]）。"""
    w = _load_role_weights()
    cur = float(w.get(key, 1.0))
    cur = max(0.3, min(3.0, cur + (0.1 if correct else -0.2)))
    w[key] = round(cur, 3)
    _save_role_weights(w)
    return w


def get_role_weights():
    w = _load_role_weights()
    return {r["key"]: float(w.get(r["key"], 1.0)) for r in ROLE_DEFS}


DEBATE_SYSTEM_PROMPT = """你是一支「10 角辩论庭 + 首席仲裁官」的主持与综合者。请让 10 个不同立场的专家分饰辩论同一笔投资，
每个角色独立、尖锐、有依据，不得和稀泥。角色定义（key / 立场）：
1. bull 乐观派（成长多头）看涨
2. bear 做空派（芒格式清单）看空
3. redteam 红队攻击手 看空
4. risk 风险与合规官 风控
5. judge 终审法官（预先失败推演） 中性
6. cycle 周期派（美林时钟） 中性
7. quant 估值派（安全边际） 中性
8. industry 产业派（产业链） 看涨
9. behavior 行为金融派 中性
10. allocator 资本配置派（全天候） 中性
你额外担任「首席仲裁官」：不输出自己的观点，而是总结核心分歧点，针对分歧让正反双方辩论模拟，
最终输出共识概率分布（如 60% 乐观 / 40% 悲观）。
输出严格 JSON：{
 "roles":[{"key","name","stance","argument"}],
 "arbitrator":{"summary":"仲裁官总结","key_divergences":["分歧1","分歧2"],"consensus_distribution":{"bullish_pct":60,"bearish_pct":40}},
 "weighted_vote":{"bullish":6.0,"bearish":3.0,"neutral":1.0,"note":"历史准确率高者权重高"}
}。
中文输出，论据须结合给定数据，不得编造。"""


def generate_prefailure(data, valuation):
    """10 角辩论 + 首席仲裁官 + 加权投票。返回 {source, roles[10], arbitrator, weighted_vote, consensus}。"""
    brief = build_data_brief(data, valuation)
    user = f"请基于以下已核算数据，完成 10 角辩论庭（含首席仲裁官共识分布）并输出 JSON：\n\n{brief}"
    txt = ai_client.chat(DEBATE_SYSTEM_PROMPT, user, max_tokens=4200, temperature=0.4, json_mode=True)
    if txt:
        try:
            obj = json.loads(txt)
            obj["source"] = "deepseek"
            # 兼容 PDF：保留 consensus 字段
            if "consensus" not in obj and obj.get("arbitrator"):
                cd = obj["arbitrator"].get("consensus_distribution", {})
                obj["consensus"] = {
                    "verdict": "由 AI 仲裁官裁决",
                    "summary": obj["arbitrator"].get("summary", ""),
                    "prefailure_if_failed": "详见各角色辩论与仲裁官总结。",
                }
            return obj
        except Exception as e:
            logger.warning("debate JSON 解析失败：%s", e)
    return _local_debate(data, valuation)


def _local_debate(data, valuation):
    cur = data.get("currency", "CNY")
    sc = valuation.get("scenarios") or {}
    price = data.get("price")
    mos = sc.get("margin_of_safety_p50")
    prob_up = sc.get("prob_value_above_price")
    if prob_up is None and sc.get("neutral_p50"):
        prob_up = max(0, min(100, 50 + (sc["neutral_p50"] - price) / max(price, 1e-9) * 100))
    prob_up = int(prob_up or 0)

    name = data.get("name"); sector = data.get("sector") or "该行业"
    roe = _roepct(data.get("roe")); payout = _pct(data.get("payout_ratio"))
    fcf = _b(data.get("fcf")); net_debt = _b(data.get("net_debt"))
    p50 = sc.get("neutral_p50"); p10 = sc.get("pessimistic_p10"); p5 = sc.get("fat_tail_p5")
    upside = sc.get("implied_upside_p50")

    roles = [
        {"key": "bull", "name": ROLE_DEFS[0]["name"], "stance": "看涨",
         "argument": f"核心逻辑：{name} 所处 {sector} 具备持续盈利能力（ROE {roe}）。若中性估值 {p50} {cur} 计，较现价 {price} 有 {upside}% 上行空间；分红率 {payout}、自由现金流 {fcf} 提供安全垫。"},
        {"key": "bear", "name": ROLE_DEFS[1]["name"], "stance": "看空",
         "argument": f"①若行业需求永久放缓，当前增速假设失效；②若 {sector} 竞争加剧，毛利率与 ROE 双降；③若分红/现金流不可持续，DDM/DCF 基数崩塌。逻辑链：需求证伪→利润下修→估值与情绪双杀。"},
        {"key": "redteam", "name": ROLE_DEFS[2]["name"], "stance": "看空",
         "argument": f"假设漏洞：蒙特卡洛中性增长 {config.DEFAULT_PARAMS['dcf']['base_growth_mean']} 可能高估；WACC {config.DEFAULT_PARAMS['dcf']['wacc_mean']} 未充分计入宏观利率上行；金融/周期股用 DCF/DDM 本身存在口径风险。"},
        {"key": "risk", "name": ROLE_DEFS[3]["name"], "stance": "风控",
         "argument": f"极端情景：肥尾左尾价 {p5} {cur} 提示下行可达 {(1 - p5 / max(p50 or 1, 1e-9)) * 100:.0f}%。建议单仓≤15%、行业≤30%；仅限个人研究，禁止对外商业化。"},
        {"key": "judge", "name": ROLE_DEFS[4]["name"], "stance": "中性",
         "argument": f"综合裁决：**{'通过（研究参考）' if (mos or 0) > 30 else '暂缓（安全边际不足）'}**。预先失败推演：若 12 个月后失败，最可能是「增长假设证伪 + 宏观贴现率抬升」叠加，使中性估值跌向肥尾区间。须以实时财报复核后再决策。"},
        {"key": "cycle", "name": ROLE_DEFS[5]["name"], "stance": "中性",
         "argument": f"宏观位置：若处加息/过热期，高权益乘数（{_pct(data.get('equity_multiplier'))}）个股风险权重应上调；若处衰退期，确定性分红资产相对占优。当前净负债 {net_debt} {cur} 决定对利率的敏感度。"},
        {"key": "quant", "name": ROLE_DEFS[6]["name"], "stance": "中性",
         "argument": f"安全边际视角：现价 {price} 相对中性 P50 {p50} 的偏差为 {upside}%，相对悲观 P10 {p10} 的安全垫厚度决定建仓节奏；估值结论应服从「模糊正确」而非精确错误。"},
        {"key": "industry", "name": ROLE_DEFS[7]["name"], "stance": "看涨",
         "argument": f"产业链视角：{name} 在 {sector} 的护城河（技术/渠道/牌照/网络效应）是否随时间加深？若份额与议价能力稳定，短期估值波动不改长期复利。"},
        {"key": "behavior", "name": ROLE_DEFS[8]["name"], "stance": "中性",
         "argument": f"情绪与筹码：当一致预期极度看多时往往是风险点；当前价格已部分反映的乐观程度（溢价 vs P50）提示「预期差」方向——价格越贴近 P90，越需警惕拥挤交易。"},
        {"key": "allocator", "name": ROLE_DEFS[9]["name"], "stance": "中性",
         "argument": f"机会成本：同等风险预算下，这笔配置 vs 现金/债券/实业，是否预期回报与能力圈最匹配？若对该行业认知深度不足，应主动降低仓位上限（见能力圈映射）。"},
    ]

    verdict = "通过（研究参考）" if (mos or 0) > 30 else "暂缓（安全边际不足）"
    consensus = {
        "verdict": verdict,
        "summary": "本地模板生成的 10 角辩论（未调用 AI）。接入 DeepSeek 后将获得更有依据的多视角推理与仲裁官共识分布。",
        "prefailure_if_failed": "增长证伪 + 贴现率上行 + 分红不可持续，三者任一兑现即可能失败。",
    }
    arbitrator = {
        "summary": f"10 位专家中乐观与悲观并存；核心分歧集中在「增长假设可持续性」与「宏观贴现率方向」。基于蒙特卡洛，估值高于现价概率约 {prob_up}%，仲裁官给出共识分布。",
        "key_divergences": [
            "增长假设是否被当前价格透支（乐观派 vs 红队）",
            "宏观利率走向对贴现率的冲击方向（周期派 vs 估值派）",
            "护城河能否抵御竞争加剧（产业派 vs 做空派）",
        ],
        "consensus_distribution": {"bullish_pct": prob_up, "bearish_pct": 100 - prob_up},
    }
    # 加权投票：历史准确率高的专家权重高
    weights = get_role_weights()
    bull = sum(weights.get(r["key"], 1.0) for r in roles if r["stance"] == "看涨")
    bear = sum(weights.get(r["key"], 1.0) for r in roles if r["stance"] == "看空")
    neu = sum(weights.get(r["key"], 1.0) for r in roles if r["stance"] == "风控" or r["stance"] == "中性")
    weighted_vote = {
        "bullish": round(bull, 2), "bearish": round(bear, 2), "neutral": round(neu, 2),
        "note": "权重来自各专家历史预测准确率（record_role_accuracy 校准），连续错误自动下调；当前为本地默认权重。",
    }
    return {"source": "local-template", "roles": roles, "arbitrator": arbitrator,
            "weighted_vote": weighted_vote, "consensus": consensus}
