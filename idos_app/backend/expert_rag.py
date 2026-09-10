"""
专家模型 RAG 知识库（纯本地，无外部向量库依赖）
- BM25 关键词检索 + TF-IDF 余弦相似度（混合打分）
- 三类语料：大师语录 / 财报要点 / 行业规则
- 数据可在线追加（API 留 add_doc 钩子）

设计目标：把"大师讲过什么/财报里有什么/行业里有什么规则"快速检索出来，
塞进 LLM 的上下文，作为可追溯的知识底座，大幅降低幻觉。
"""
import json
import math
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import List, Dict, Tuple, Optional

# ------------------- 数据 -------------------
DB_PATH = Path(__file__).parent / "expert_kb.db"


# ------------------- 预置语料（开箱即用） -------------------
_SEED_DOCS = [
    # 巴菲特
    ("master", "buffett", "巴菲特·护城河", "真正的护城河是这家公司不断提高产品价格的能力，而非低廉的成本。当一家公司拥有持久的竞争优势，且管理层诚实能干，并以股东利益为重时，我会非常兴奋。",),
    ("master", "buffett", "巴菲特·能力圈", "投资最大的错误是越过自己的能力圈行事。我们只在看得懂的领域下重注。模糊的正确胜过精确的错误。",),
    ("master", "buffett", "巴菲特·长期持有", "我们最喜欢的持有期是永远。如果你不打算持有一只股票十年，那连十分钟都不要持有。",),
    ("master", "buffett", "巴菲特·安全边际", "用 5 毛钱买值 1 块钱的东西。这就是投资的全部秘密。"),
    ("master", "buffett", "巴菲特·管理层", "我们寻找的是那些连傻子都能经营好的公司，因为迟早会有一个傻子来经营它。"),
    # 芒格
    ("master", "munger", "芒格·多元思维", "手里只有一把锤子，看什么都像钉子。跨学科思维是投资的灵魂——心理学、物理学、历史学的回报率比任何单一模型都高。",),
    ("master", "munger", "芒格·逆向", "我只想知道我会死在哪里，然后永远不走那条路。倒过来想，总是倒过来想。",),
    ("master", "munger", "芒格·心理", "人类误判心理学 25 条倾向：激励机制扭曲、避免不一致、压力下崩溃、社会证明……每一条都在制造投资错误。",),
    ("master", "munger", "芒格·好生意", "钓鱼去鱼多的地方。一家好生意的标志是：提价不丢客户、扩张不增成本、不需大额资本开支还能赚更多钱。",),
    # 格雷厄姆
    ("master", "graham", "格雷厄姆·深度价值", "市场短期是投票机，长期是称重机。我们要找的是市值低于清算价值的公司，给予 50% 的安全边际。",),
    ("master", "graham", "格雷厄姆·量化", "防御型投资者应聚焦：PE<15、PB<1.5、股息率>3.5%、负债率<50%、盈利稳定。",),
    # 林奇
    ("master", "lynch", "林奇·PEG", "PEG<1 的成长股最诱人。增速 20% 的股票，PE 不到 20 倍，就是捡便宜。",),
    ("master", "lynch", "林奇·六类公司", "缓慢增长、稳定增长、快速增长、周期、困境反转、隐蔽资产——六类股票用完全不同的估值方法。",),
    ("master", "lynch", "林奇·调研", "你买股票之前先买这家公司：去门店看看、查竞争对手、和员工聊聊。华尔街的研究报告里看不到这些。",),
    # 马克斯
    ("master", "memos", "马克斯·二级思维", "第一层思维：'这是一家好公司，股票会涨'。第二层思维：'这家公司被多数人看好，但价格已经反映了所有利好'。赚钱的都是二级思维者。",),
    ("master", "memos", "马克斯·周期", "投资最重要的是知道我们身处周期的哪个位置。市场极度乐观时减仓，极度悲观时加仓。",),
    ("master", "memos", "马克斯·风险", "风险不是波动，而是本金永久损失的可能性。伟大的投资不在于正确率多高，而在于错的时候少亏多少。",),
    # 达莫达兰
    ("master", "damodaran", "达莫达兰·估值", "任何估值都是讲故事 + 数字。故事要简洁、可信、与现金流路径一致。三个最常用模型：DCF、相对估值、概率加权估值。",),
    ("master", "damodaran", "达莫达兰·增长率", "增长不是拍脑袋——增速应等于再投资率×ROE÷(COE-g)，三者构成闭环验证。增速高、ROE 低、再投资不足一定是骗局。",),
    ("master", "damodaran", "达莫达兰·叙事估值", "在 AI、加密、电动车等叙事主导的赛道，给定增长率的最大变量不是数字，而是故事的可持续性。先验故事，再算估值。",),
    ("master", "damodaran", "达莫达兰·DCF局限", "DCF 只是工具之一，不是真理。模型 garbage in garbage out——输入的永续增长率、WACC  slightest 变化都会让终值大幅摆动。DCF 必须配合护城河、管理层、周期一起用。",),

    # 瑞·达利欧
    ("master", "dalio", "达利欧·原则", "真相——对现实准确的理解——是产生良好结果的根本基础。痛苦 + 反思 = 进步。把决策写成原则，不断回测。",),
    ("master", "dalio", "达利欧·债务周期", "长期债务周期大约 75-100 年一轮。当债务增速持续超过收入增速，央行被迫在通胀与通缩之间走钢丝。识别当前处于周期哪个位置，比预测拐点更重要。",),
    ("master", "dalio", "达利欧·可信度加权", "不是所有观点权重相同。要给每个观点加上可信度权重——提出者的过往业绩、证据质量、逻辑严谨度。我要的是证据和逻辑，不是随口一说。",),
    ("master", "dalio", "达利欧·全天候", "任何资产都有环境影响。股票在增长超预期时好，债券在衰退时好，商品在通胀超预期时好。理解资产在哪种经济状态下表现好，再组合。",),

    # 苏世民
    ("master", "schwarzman", "苏世民·资本配置", "投资中最难的是择时与资本配置。黑石的原则：不要亏钱、不要亏钱、不要亏钱。每一笔投资都要问：最坏情况下我能拿回多少本金？",),
    ("master", "schwarzman", "苏世民·并购与执行", "伟大的交易 80% 靠执行。优秀的管理层能在逆风中兑现承诺；平庸的管理层会把顺风也搞砸。看人比看数字重要。",),
    ("master", "schwarzman", "苏世民·危机", "金融危机中最好的资产往往是那些被错杀的优质公司。但前提是：你有充足的干粉、有长期的资本结构、有不被迫卖出的能力。",),

    # 索罗斯
    ("master", "soros", "索罗斯·反身性", "市场价格不仅影响基本面，也改变基本面。认知与现实之间的双向反馈形成反身性。当叙事与价格互相强化时，趋势会走得更远，但崩溃也更剧烈。",),
    ("master", "soros", "索罗斯·宏观叙事", "我先建假设，再寻找能证伪它的证据。当市场主流叙事与我的假设冲突最大、且我能承担风险时，才下重注。不确定性越高，越要控制仓位。",),
    ("master", "soros", "索罗斯·证伪", "我富有只因为我能承认错误。投资的核心不是证明自己正确，而是在错误变贵之前退出。",),

    # 财报要点 - A 股
    ("finance", "cn_a", "A股·护城河识别", "毛利率连续 5 年>40% 通常意味着差异化定价能力；ROE 连续 5 年>15% 是优质企业的最低门槛；经营现金流/净利润>1 说明利润是真金白银。",),
    ("finance", "cn_a", "A股·避雷要点", "应收账款增速远大于营收增速（>30pp）=在放白条；存货周转天数大幅恶化=产品滞销；商誉占总资产>30%=地雷；大股东高比例质押=危险信号。",),
    ("finance", "cn_a", "A股·分红与回购", "连续 3 年分红率>50% 且股息率>3% 是优质现金奶牛；持续回购说明管理层认为股价低估。",),
    # 财报要点 - 港股
    ("finance", "hk", "港股·派息文化", "港股高股息策略有效，但需排除'股息陷阱'：派息率>80% 且自由现金流为负的公司常常不可持续。要用 FCF 派息覆盖率验证。",),
    ("finance", "hk", "港股·汇率口径", "部分港股财报以人民币计价（泡泡玛特、腾讯系），估值需折算成港元与股价口径一致。",),
    # 财报要点 - 美股
    ("finance", "us", "美股·回购与注销", "回购金额占自由现金流>50% 是强烈的低估信号，但要看回购是否真注销股票——有些公司回购给员工发期权等于稀释。",),
    ("finance", "us", "美股·FCF 含金量", "GAAP 净利容易被一次性收益美化（资产出售、税收减免），FCF 才是评估企业真实赚钱能力的金标准。",),
    ("finance", "us", "美股·科技股指标", "SaaS 核心看 ARR 增速+净美元留存率>120%+Rule of 40；硬件看库存周转+ASP 趋势；半导体看市场份额+ASP+产能利用率。",),

    # 行业规则
    ("industry", "tech", "科技·护城河", "科技股的护城河三件套：网络效应（每多一个用户价值上升）、规模效应（成本下降曲线）、转换成本（用户离不开）。三者占两个才是真护城河。",),
    ("industry", "tech", "科技·估值", "高增长 SaaS 公司常用 EV/Revenue 而非 PE；成熟期看 PE+FCF yield；硬件股 PE+ROE+库存周转并用。",),
    ("industry", "consumer", "消费·品牌护城河", "消费股的护城河 = 品牌力（提价能力）+ 渠道力（铺货深度）+ 产品力（迭代速度）。毛利率的稳定性比绝对水平更重要。",),
    ("industry", "finance", "金融·估值", "银行用 PB-ROE 散点：PB 应等于 ROE÷长期增长率；保险用内含价值 EV+新业务价值 NBV；券商用 PE+PB 双轨。",),
    ("industry", "energy", "能源·周期", "能源股估值锚是油价× 桶数；化工看产品价差；新能源看装机量+补贴退坡进度；周期股不应用平均 PE，应在 PB<1 且股息率>5% 时买入。",),
    ("industry", "pharma", "医药·管线", "创新药公司的估值是 DCF + rNPV（风险调整净现值）。管线深度（5+ 在研品种）、临床成功率（Phase I→III 通常 10%）、专利悬崖风险决定生死。",),
]


# ------------------- 数据库 -------------------
def _conn():
    c = sqlite3.connect(DB_PATH)
    c.execute("""CREATE TABLE IF NOT EXISTS docs(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT, expert TEXT, topic TEXT, content TEXT,
        tokens TEXT, n INTEGER DEFAULT 0
    )""")
    c.commit()
    return c


def _tokenize(text: str) -> List[str]:
    """中英混合分词：英文按词，中文按双字+单字"""
    text = re.sub(r"[【】\[\]【】、，。；：？！《》「」『』（）()]", " ", text)
    toks = []
    # 英文/数字
    for w in re.findall(r"[A-Za-z][A-Za-z0-9]+|\d+\.?\d*", text):
        toks.append(w.lower())
    # 中文：保留所有 2~3 字组合 + 单字
    cn = re.findall(r"[\u4e00-\u9fff]+", text)
    for seg in cn:
        for i in range(len(seg)):
            for n in (2, 3):
                if i + n <= len(seg):
                    toks.append(seg[i:i + n])
            toks.append(seg[i])
    return toks


def _bm25_score(qtoks: List[str], dtoks: List[str], df: Dict[str, int], N: int,
                k1: float = 1.5, b: float = 0.75) -> float:
    if not dtoks:
        return 0.0
    tf = Counter(dtoks)
    dl = len(dtoks)
    avgdl = 100.0  # 兜底
    score = 0.0
    for q in qtoks:
        if q not in tf:
            continue
        n_q = df.get(q, 0)
        idf = math.log(1 + (N - n_q + 0.5) / (n_q + 0.5))
        score += idf * (tf[q] * (k1 + 1)) / (tf[q] + k1 * (1 - b + b * dl / avgdl))
    return score


def _tfidf_cosine(qtoks: List[str], dtoks: List[str], df: Dict[str, int], N: int) -> float:
    """简易 TF-IDF 余弦相似度"""
    if not qtoks or not dtoks:
        return 0.0
    qtf = Counter(qtoks)
    dtf = Counter(dtoks)
    inter = set(qtf) & set(dtf)
    if not inter:
        return 0.0
    def weight(tf, t):
        return (1 + math.log(tf[t])) * math.log(1 + N / (df.get(t, 1)))
    dot = sum(weight(qtf, t) * weight(dtf, t) for t in inter)
    qn = math.sqrt(sum(weight(qtf, t) ** 2 for t in qtf))
    dn = math.sqrt(sum(weight(dtf, t) ** 2 for t in dtf))
    return dot / (qn * dn) if qn and dn else 0.0


def init_db(force: bool = False):
    """初始化数据库；若 docs 为空或预置语料有更新则重灌"""
    c = _conn()
    if force:
        c.execute("DELETE FROM docs")
    cur = c.execute("SELECT COUNT(*) FROM docs")
    n = cur.fetchone()[0]
    cur = c.execute("SELECT COUNT(DISTINCT expert) FROM docs WHERE kind='master'")
    master_count = cur.fetchone()[0]
    # 预期大师数 = 9；不足则自动重灌（语料升级时）
    if n == 0 or master_count < 9:
        c.execute("DELETE FROM docs")
        for kind, expert, topic, content in _SEED_DOCS:
            toks = _tokenize(content)
            c.execute(
                "INSERT INTO docs(kind, expert, topic, content, tokens, n) VALUES(?,?,?,?,?,?)",
                (kind, expert, topic, content, json.dumps(toks, ensure_ascii=False), len(toks)),
            )
        c.commit()
    c.close()


def add_doc(kind: str, expert: str, topic: str, content: str):
    """在线追加知识（供 API 调用）"""
    c = _conn()
    toks = _tokenize(content)
    c.execute(
        "INSERT INTO docs(kind, expert, topic, content, tokens, n) VALUES(?,?,?,?,?,?)",
        (kind, expert, topic, content, json.dumps(toks, ensure_ascii=False), len(toks)),
    )
    c.commit()
    c.close()


def search(query: str, k: int = 6, kinds: Optional[List[str]] = None) -> List[Dict]:
    """检索：BM25 + TF-IDF 余弦相似度混合打分"""
    c = _conn()
    rows = c.execute("SELECT id, kind, expert, topic, content, tokens, n FROM docs").fetchall()
    c.close()
    if not rows:
        return []

    # 文档频率
    df: Dict[str, int] = {}
    for r in rows:
        toks = set(json.loads(r[5]))
        for t in toks:
            df[t] = df.get(t, 0) + 1
    N = len(rows)

    qtoks = _tokenize(query)
    scored: List[Tuple[float, Dict]] = []
    for r in rows:
        if kinds and r[1] not in kinds:
            continue
        dtoks = json.loads(r[5])
        bm = _bm25_score(qtoks, dtoks, df, N)
        tf = _tfidf_cosine(qtoks, dtoks, df, N)
        # 混合：BM25 主导（更稳）+ TF-IDF 余弦做语义补充
        score = bm * 0.6 + tf * 60 * 0.4
        if score > 0:
            scored.append((score, {
                "id": r[0], "kind": r[1], "expert": r[2],
                "topic": r[3], "content": r[4], "score": round(score, 3),
            }))
    scored.sort(key=lambda x: -x[0])
    return [d for _, d in scored[:k]]


def stats() -> Dict:
    """知识库统计"""
    c = _conn()
    total = c.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    by_kind = c.execute("SELECT kind, COUNT(*) FROM docs GROUP BY kind").fetchall()
    by_expert = c.execute("SELECT expert, COUNT(*) FROM docs WHERE kind='master' GROUP BY expert").fetchall()
    c.close()
    return {
        "total": total,
        "by_kind": {k: v for k, v in by_kind},
        "masters": {k: v for k, v in by_expert},
    }


# 启动时自动初始化
init_db()


if __name__ == "__main__":
    s = stats()
    print(f"KB 统计: {s}")
    print("\n=== 测试检索 ===")
    for q in ["护城河", "PEG 成长股", "估值方法", "新能源 周期", "现金流", "回购买入信号"]:
        print(f"\n>>> {q}")
        for d in search(q, k=3):
            print(f"  [{d['kind']}/{d['expert']}/{d['topic']}] score={d['score']}")
            print(f"    {d['content'][:80]}...")