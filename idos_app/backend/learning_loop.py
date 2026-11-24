"""本地研究跟踪与人工反馈记录。
策略展示次数与已结算反馈分开；未实现季度调度、自动参数学习或样本外投资业绩评价。
独立 research_ops 负责主动巡检与冻结预测复核。
"""
import os
import json
import sqlite3
import datetime
import logging

import config

logger = logging.getLogger("idos.learning")

DB_PATH = config.DB_PATH


import threading

_LL_WAL_INIT = set()
_LL_WAL_LOCK = threading.Lock()


def _conn():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    key = os.path.abspath(str(DB_PATH))
    if key not in _LL_WAL_INIT:
        with _LL_WAL_LOCK:
            if key not in _LL_WAL_INIT:
                try:
                    conn.execute("PRAGMA journal_mode=WAL")
                except sqlite3.OperationalError:
                    pass
                _LL_WAL_INIT.add(key)
    return conn


def init_db():
    conn = _conn()
    try:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS strategies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            regime_tag TEXT NOT NULL,          -- bull / bear / volatile / any
            description TEXT,
            win_rate REAL DEFAULT 0.5,
            use_count INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        )""")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS decision_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT,
            regime TEXT,
            expected TEXT,                     -- 预期方向 bull/bear
            actual TEXT,                       -- 实际方向 bull/bear
            pnl_pct REAL,
            note TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        )""")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            price REAL,
            p50 REAL,
            model TEXT,
            payload TEXT,                      -- 完整 valuation JSON
            created_at TEXT DEFAULT (datetime('now'))
        )""")
        columns={r[1] for r in conn.execute('PRAGMA table_info(strategies)')}
        if 'settled_count' not in columns:
            from pathlib import Path
            backup=Path(str(DB_PATH)+'.pre-research-v2.sqlite3')
            if not backup.exists():
                source=sqlite3.connect(DB_PATH)
                try:
                    target=sqlite3.connect(backup)
                    try: source.backup(target)
                    finally: target.close()
                finally: source.close()
        for name in ('settled_count','correct_count'):
            if name not in columns: conn.execute('ALTER TABLE strategies ADD COLUMN '+name+' INTEGER DEFAULT 0')
        # 种子策略库（仅在为空时插入）
        n = conn.execute("SELECT COUNT(*) AS c FROM strategies").fetchone()["c"]
        if n == 0:
            seed = [
                ("高质量红利（防守）", "bear", "高分红、低估值、现金流稳定的标的，在熊市/震荡中提供安全垫与再投资弹药。", 0.62),
                ("景气反转（进攻）", "bull", "周期/成长龙头在复苏早期布局，押注盈利与估值双升，需严格止损。", 0.55),
                ("全天候风险平价", "any", "按风险贡献而非资金分配配置，股/债/金/现金再平衡，降低单一 Regime 暴露。", 0.60),
                ("高 ROE 复利持有", "bull", "ROE>15% 且现金转化率高，长期持有吃复利，忽略短期波动。", 0.66),
                ("事件驱动套利", "volatile", "利用财报/政策/并购事件的差价，快进快出，依赖严格仓位上限。", 0.5),
                ("困境反转（左侧）", "bear", "优质公司因情绪错杀至 P10 以下，分批左侧建仓，需确认负债表安全。", 0.48),
            ]
            conn.executemany(
                "INSERT INTO strategies(name,regime_tag,description,win_rate) VALUES(?,?,?,?)", seed)
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# L3 宏观 Regime 自适应
# ---------------------------------------------------------------------------
REGIME_PROFILES = {
    "bull": {
        "label": "复苏 / 过热（多头）",
        "desc": "增长上行、风险偏好抬升；可适度提高成长与仓位暴露，但仍需安全边际。",
        "risk_note": "顺势而为，但警惕估值透支；对高杠杆容忍度略升。",
    },
    "bear": {
        "label": "衰退 / 滞胀（空头）",
        "desc": "增长下行、避险主导；提升现金与红利防守权重，压缩久期与高负债敞口。",
        "risk_note": "加息/信用收缩期，对高权益乘数（杠杆）个股自动加风险权重，降低仓位上限。",
    },
    "volatile": {
        "label": "震荡 / 高波动",
        "desc": "方向不明、波动放大；以事件驱动与套利为主，严控单仓、快进快出。",
        "risk_note": "不押单边，依赖再平衡与止损纪律。",
    },
    "neutral": {
        "label": "中性（默认）",
        "desc": "无明确宏观输入时使用基准框架；建议保持均衡配置与纪律。",
        "risk_note": "无 Regime 偏置，按个股基本面独立判断。",
    },
}


def detect_regime(inputs: dict = None, data: dict = None):
    """感知当前 Regime。inputs 可包含 rates(up/flat/down)、inflation(high/low)、
    credit(tight/loose)；缺省时回退 neutral，但可用个股特征做轻度校正。"""
    inputs = inputs or {}
    rates = (inputs.get("rates") or "flat").lower()
    infl = (inputs.get("inflation") or "mid").lower()
    credit = (inputs.get("credit") or "mid").lower()

    # 利率方向本身不能区分需求复苏、衰退应对和供给冲击，更不能推出牛熊。
    if inputs.get("volatility") == "high":
        key = "volatile"
    else:
        key = "neutral"

    prof = REGIME_PROFILES[key]
    # 个股杠杆自适应：高权益乘数在加息/熊市下风险权重上调
    equity_mult = data.get("equity_multiplier") if data else None
    leverage_risk_boost = False
    if equity_mult and (key == "volatile" or rates == 'up' or credit == 'tight'):
        if equity_mult >= 2.5:
            leverage_risk_boost = True
    return {
        "key": key,
        "label": prof["label"],
        "desc": prof["desc"],
        "risk_note": prof["risk_note"],
        "leverage_risk_boost": leverage_risk_boost,
        "inputs": {"rates": rates, "inflation": infl, "credit": credit},
        "interpretation": "利率与信用条件仅为观察输入；缺少增长、通胀成因和市场定价证据时，不自动判断牛熊。",
    }


# ---------------------------------------------------------------------------
# L2 策略库 + 反馈
# ---------------------------------------------------------------------------
def list_strategies(regime: str = None):
    conn = _conn()
    try:
        if regime and regime != "any":
            rows = conn.execute(
                "SELECT * FROM strategies WHERE regime_tag=? OR regime_tag='any' ORDER BY id ASC",
                (regime,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM strategies ORDER BY id ASC").fetchall()
        return [{**dict(r), "legacy_unverified_win_rate":r["win_rate"], "win_rate":r["correct_count"]/r["settled_count"] if r["settled_count"] else None, "calibration":"人工反馈命中率，非投资胜率；旧预设值仅存档"} for r in rows]
    finally:
        conn.close()


def add_strategy(name, regime_tag, description="", win_rate=0.5):
    conn = _conn()
    try:
        cur = conn.execute(
            "INSERT INTO strategies(name,regime_tag,description,win_rate) VALUES(?,?,?,?)",
            (name, regime_tag, description, float(win_rate)))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def recommend_strategy(regime: str):
    """按当前 Regime 推荐最优（win_rate 最高）策略；记录使用次数。"""
    rows = list_strategies(regime)
    if not rows:
        return None
    best = rows[0]
    conn = _conn()
    try:
        conn.execute("UPDATE strategies SET use_count=use_count+1 WHERE id=?", (best["id"],))
        conn.commit()
    finally:
        conn.close()
    return dict(best)


def record_outcome(strategy_id, correct: bool):
    conn = _conn()
    try:
        conn.execute("UPDATE strategies SET settled_count=settled_count+1, correct_count=correct_count+? WHERE id=?", (int(bool(correct)), strategy_id))
        conn.commit()
    finally:
        conn.close()


def record_feedback(code, regime, expected, actual, pnl_pct=None, note=""):
    conn = _conn()
    try:
        conn.execute(
            "INSERT INTO decision_feedback(code,regime,expected,actual,pnl_pct,note) VALUES(?,?,?,?,?,?)",
            (code, regime, expected, actual, pnl_pct, note))
        conn.commit()
    finally:
        conn.close()


def get_feedback_stats():
    conn = _conn()
    try:
        total = conn.execute("SELECT COUNT(*) c FROM decision_feedback").fetchone()["c"]
        if total == 0:
            return {"total": 0, "win_rate": None, "by_regime": {}, "avg_pnl": None}
        won = conn.execute("SELECT COUNT(*) c FROM decision_feedback WHERE expected=actual").fetchone()["c"]
        avg = conn.execute("SELECT AVG(pnl_pct) a FROM decision_feedback WHERE pnl_pct IS NOT NULL").fetchone()["a"]
        by_regime = {}
        for r in conn.execute("SELECT regime, COUNT(*) c, SUM(CASE WHEN expected=actual THEN 1 ELSE 0 END) w FROM decision_feedback GROUP BY regime").fetchall():
            by_regime[r["regime"]] = {"total": r["c"], "win": r["w"], "win_rate": round(r["w"] / r["c"], 3)}
        return {"total": total, "win_rate": round(won / total, 3),
                "avg_pnl": round(avg, 2) if avg is not None else None, "by_regime": by_regime}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# L1 季度重算 + 预警阈值
# ---------------------------------------------------------------------------
def save_snapshot(code, data, valuation):
    conn = _conn()
    try:
        p50 = (valuation.get("scenarios") or {}).get("neutral_p50")
        conn.execute(
            "INSERT INTO snapshots(code,price,p50,model,payload) VALUES(?,?,?,?,?)",
            (code, data.get("price"), p50, valuation.get("model"), json.dumps(valuation, default=str)))
        conn.commit()
    finally:
        conn.close()


def get_last_snapshot(code):
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT * FROM snapshots WHERE code=? ORDER BY created_at DESC LIMIT 1", (code,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def threshold_monitor(data: dict, valuation: dict):
    """预警阈值监控（本地规则）。返回 alerts 列表。"""
    alerts = []
    # 高负债 / 高杠杆
    em = data.get("equity_multiplier")
    if em and em >= 2.5:
        alerts.append({"level": "warn", "metric": "权益乘数",
                       "msg": f"权益乘数 {em:.2f}≥2.5，高杠杆；加息周期下风险权重应上调，建议降低仓位上限。"})
    # 自由现金流为负（非金融）
    if not data.get("is_financial") and data.get("fcf") is not None and data.get("fcf") <= 0:
        alerts.append({"level": "warn", "metric": "自由现金流",
                       "msg": "本期 FCF≤0；需分解经营现金流、扩张资本开支和营运资本变化，不能直接判定现金创造能力缺失。固定正增长 DCF 不宜硬推转正，应核查逐年现金流及融资需求。"})
    # 分红率 > 100%（不可持续）
    pr = data.get("payout_ratio")
    if pr is not None and pr > 1.0:
        alerts.append({"level": "warn", "metric": "分红率",
                       "msg": f"分红率 {pr*100:.0f}%>100%，分红靠动用留存/举债，不可持续。"})
    # 显著高估（现价 > 乐观 P90）
    sc = valuation.get("scenarios") or {}
    price = data.get("price")
    p90 = sc.get("optimistic_p90")
    from valuation_currency import currency_context
    comparison = currency_context(data, valuation)
    if price and p90 and comparison['price_comparable'] and price > p90:
        alerts.append({"level": "danger", "metric": "估值透支",
                       "msg": f"现价 {price} 已高于乐观情景 P90 {p90}，市场已充分甚至过度乐观，安全边际为负。"})
    elif p90 and not comparison['price_comparable']:
        alerts.append({'level': 'info', 'metric': '估值比较待核验', 'msg': comparison['comparison_reason']})
    # 毛利率连续下滑（若有历史字段）
    gm = data.get("gross_margin")
    gm_prev = data.get("gross_margin_prev")
    if gm is not None and gm_prev is not None and gm < gm_prev:
        alerts.append({"level": "warn", "metric": "毛利率",
                       "msg": "毛利率较上期下滑，需警惕「连续两季下滑」触发重新审视投资逻辑。"})
    if not alerts:
        alerts.append({"level": "ok", "metric": "预警监控", "msg": "当前未触发核心预警阈值。"})
    return alerts


def quarterly_recompute(code, data, valuation, prev_snapshot=None):
    """季度重算对比：与上次快照比较价格/估值中枢变化，输出 diff 与提醒。"""
    prev = prev_snapshot or get_last_snapshot(code)
    diff = None
    from valuation_currency import currency_context, currency_code
    current = currency_context(data, valuation)
    previous = {}
    if prev:
        try:
            previous = json.loads(prev.get('payload') or '{}')
        except (TypeError, ValueError):
            previous = {}
    same_currency = (current['valuation_ready'] and current['currency'] != 'UNKNOWN'
                     and isinstance(previous, dict)
                     and currency_code(previous.get('currency')) == current['currency'])
    if prev and prev.get("p50") and valuation.get("scenarios") and same_currency:
        cur_p50 = valuation["scenarios"].get("neutral_p50")
        if cur_p50:
            diff = {
                "prev_p50": round(prev["p50"], 4),
                "cur_p50": round(cur_p50, 4),
                "p50_change_pct": round((cur_p50 - prev["p50"]) / max(prev["p50"], 1e-9) * 100, 2),
                "prev_price": prev.get("price"),
                "cur_price": data.get("price"),
            }
    note = "本次快照对比；未建立季度自动重算任务。模拟中位数下修或毛利率下降是复核线索，不是交易指令。"
    if prev and not same_currency:
        note = '前后快照估值币种缺失或不一致，暂停金额变化比较。' + note
    return {"diff": diff, "note": note}


# ---------------------------------------------------------------------------
# 汇总：给前端一次拿全
# ---------------------------------------------------------------------------
def build_learning_context(data, valuation, regime_inputs=None):
    init_db()
    regime = detect_regime(regime_inputs, data)
    strat = recommend_strategy(regime["key"])
    alerts = threshold_monitor(data, valuation)
    stats = get_feedback_stats()
    recompute = quarterly_recompute(data.get("code"), data, valuation)
    strategies = list_strategies(regime["key"])
    return {
        "regime": regime,
        "recommended_strategy": strat,
        "strategies": strategies[:6],
        "threshold_alerts": alerts,
        "feedback_stats": stats,
        "quarterly_recompute": recompute,
    }


if __name__ == "__main__":
    init_db()
    print(json.dumps(build_learning_context(
        {"code": "600519", "price": 1680, "equity_multiplier": 1.2, "fcf": 70e9,
         "is_financial": False, "payout_ratio": 0.52},
        {"model": "DUAL", "scenarios": {"neutral_p50": 1139}},
        {"rates": "up"}), ensure_ascii=False, indent=2))
