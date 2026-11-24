# -*- coding: utf-8 -*-
"""
数据采集与记录中心（#73）

目标：把"核心 IP 卖不卖得出去"这类定性判断，变成可积累、可追溯、可核对的证据链。

三类数据：
1. news   —— 个股新闻（AKShare 东方财富个股新闻，支持 A/HK/美股代码与中文名）
2. report —— 券商研报（AKShare 东方财富研报，A 股覆盖最好；含 PDF 原文链接与盈利预测）
3. manual —— 用户手动录入的一手观察（门店排队、二手溢价率、直播销量、本地见闻）
4. metric —— 结构化指标时间序列（月销量、门店数、二手溢价率、社媒声量……）

设计原则：
- 每条记录必须带 source 与（尽可能）url，用户可点开自行查证；没有来源的一律标注"用户录入/未证实"。
- 不做结论，只做积累：系统负责归档与情绪标注，判断权留给用户与专家流水线。
- 全部本地 SQLite，不依赖任何付费数据源。
"""
from __future__ import annotations

import datetime
import logging
import os
import re
import sqlite3

logger = logging.getLogger("idos.datahub")

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "idos_data.db")

# 情绪词典（中文投资语境，轻量可解释）
_POS = ["增长", "大涨", "超预期", "创新高", "爆火", "热销", "售罄", "扩店", "上调", "买入",
        "增持", "看好", "强劲", "复苏", "突破", "合作", "授权", "提价", "供不应求", "火爆"]
_NEG = ["下滑", "下跌", "不及预期", "破发", "降温", "退潮", "关店", "下调", "减持", "卖出",
        "看空", "亏损", "承压", "库存", "压货", "仿冒", "盗版", "投诉", "裁员", "疲软", "遇冷"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL,
    market TEXT,
    kind TEXT NOT NULL,           -- news / report / manual / metric
    date TEXT,                    -- 业务发生日期（新闻发布时间、研报日期、录入日期）
    title TEXT,
    content TEXT,
    source TEXT,
    url TEXT,
    tag TEXT,                     -- 归类：核心IP / 海外扩张 / 门店 / 二手价 / 财报 / 宏观 / 其他
    sentiment TEXT,               -- 正面 / 中性 / 负面
    credibility TEXT,             -- 官方 / 权威媒体 / 券商 / 自媒体 / 用户录入
    created_at TEXT,
    UNIQUE(code, kind, title, date)
);
CREATE INDEX IF NOT EXISTS idx_notes_code ON notes(code);
CREATE INDEX IF NOT EXISTS idx_notes_date ON notes(date);

CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL,
    date TEXT NOT NULL,
    metric TEXT NOT NULL,         -- 例：海外门店数 / LABUBU二手溢价率 / 月销量
    value REAL,
    unit TEXT,
    source TEXT,
    note TEXT,
    created_at TEXT,
    UNIQUE(code, date, metric, source)
);
CREATE INDEX IF NOT EXISTS idx_metrics_code ON metrics(code);

CREATE TABLE IF NOT EXISTS collect_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT,
    kind TEXT,
    fetched INTEGER,
    inserted INTEGER,
    ok INTEGER,
    message TEXT,
    ran_at TEXT
);
"""


from contextlib import contextmanager
import threading

_HUB_WAL_INIT = set()
_HUB_WAL_LOCK = threading.Lock()

@contextmanager
def _conn():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    key = os.path.abspath(str(DB_PATH))
    if key not in _HUB_WAL_INIT:
        with _HUB_WAL_LOCK:
            if key not in _HUB_WAL_INIT:
                try:
                    conn.execute("PRAGMA journal_mode=WAL")
                except sqlite3.OperationalError:
                    pass
                _HUB_WAL_INIT.add(key)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with _conn() as c:
        c.executescript(SCHEMA)
    return DB_PATH


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _today():
    return datetime.date.today().isoformat()


# ------------------- 情绪与可信度标注 -------------------
def _sentiment(text: str) -> str:
    if not text:
        return "中性"
    t = str(text)
    pos = sum(1 for w in _POS if w in t)
    neg = sum(1 for w in _NEG if w in t)
    if pos - neg >= 2:
        return "正面"
    if neg - pos >= 2:
        return "负面"
    if pos > neg:
        return "偏正面"
    if neg > pos:
        return "偏负面"
    return "中性"


def _credibility(source: str, kind: str) -> str:
    if kind == "manual":
        return "用户录入"
    s = str(source or "").strip()
    if any(k in s for k in ("证券时报", "上海证券报", "中国证券报", "新华社", "人民日报",
                            "央视", "财联社", "第一财经", "经济观察报", "21世纪")):
        return "权威媒体"
    # The report collector explicitly identifies broker research. News source
    # names such as 国际金融报/Capital cannot establish that identity alone.
    if kind == 'report' or re.search(r'(证券(?:股份有限公司|有限公司|研究所|研究)?|\bsecurities)\s*$', s, re.I):
        return "券商"
    if any(k in s for k in ("东方财富", "同花顺", "新浪", "网易", "腾讯", "凤凰")):
        return "门户财经"
    if s:
        return "其他媒体"
    return "未标注来源"


def _tag(title: str, content: str) -> str:
    t = f"{title or ''} {content or ''}"
    rules = [
        ("核心IP", ["LABUBU", "labubu", "Labubu", "星星人", "MOLLY", "SKULLPANDA", "DIMOO", "IP", "盲盒", "搪胶"]),
        ("海外扩张", ["海外", "出海", "泰国", "东南亚", "欧美", "门店", "首店", "海外收入", "国际"]),
        ("门店", ["门店", "开店", "首店", "旗舰店", "零售店", "机器人商店"]),
        ("二手价", ["二手", "溢价", "得物", "StockX", "破发", "炒价", "黄牛"]),
        ("财报", ["年报", "中报", "季报", "业绩", "营收", "净利", "财报", "盈利", "指引"]),
        ("宏观", ["GDP", "CPI", "PMI", "利率", "降息", "美联储", "汇率", "关税", "政策"]),
        ("研报", ["评级", "目标价", "盈利预测", "深度报告", "点评"]),
    ]
    for tag, kws in rules:
        if any(k in t for k in kws):
            return tag
    return "其他"


# ------------------- 采集：新闻 / 研报 -------------------
def _fetch_news(code: str, name: str = "") -> list:
    """东方财富个股新闻（AKShare）。港股/A股/美股代码与中文名均可试。"""
    import akshare as ak
    out = []
    for sym in [s for s in (code, name) if s]:
        try:
            df = ak.stock_news_em(symbol=str(sym))
        except Exception as e:
            logger.debug("news fetch fail %s: %s", sym, e)
            continue
        if df is None or not len(df):
            continue
        for _, r in df.iterrows():
            out.append({
                "kind": "news",
                "date": str(r.get("发布时间") or "")[:10],
                "title": str(r.get("新闻标题") or "").strip(),
                "content": str(r.get("新闻内容") or "").strip()[:600],
                "source": str(r.get("文章来源") or "").strip(),
                "url": str(r.get("新闻链接") or "").strip(),
            })
        break  # 一个符号拿到就够了
    return out


def _fetch_reports(code: str, market: str = "") -> list:
    """东方财富券商研报（AKShare）。A 股覆盖最全，含 PDF 原文与盈利预测。"""
    import akshare as ak
    if market == "HK" or (code.isdigit() and len(code) == 5):
        return []            # 港股该接口无数据，不浪费时间
    out = []
    try:
        df = ak.stock_research_report_em(symbol=str(code))
    except Exception as e:
        logger.debug("report fetch fail %s: %s", code, e)
        return out
    if df is None or not len(df):
        return out
    for _, r in df.iterrows():
        def g(k):
            return str(r.get(k) or "").strip() if k in df.columns else ""
        out.append({
            "kind": "report",
            "date": str(r.get("日期") or "")[:10],
            "title": g("报告名称"),
            "content": "机构=%s｜评级=%s｜%s年盈利预测EPS=%s（对应PE=%s）｜近一月研报数=%s" % (
                g("机构"), g("东财评级"),
                datetime.date.today().year, g("%d-盈利预测-收益" % datetime.date.today().year),
                g("%d-盈利预测-市盈率" % datetime.date.today().year),
                g("近一月个股研报数")),
            "source": g("机构") or "东方财富研报",
            "url": g("报告PDF链接"),
            "credibility": "券商",
        })
    return out


# ------------------- 对外 API -------------------
def collect(code: str, market: str = "", name: str = "") -> dict:
    """采集并入库（去重）。返回本次新增条数。"""
    init_db()
    code = str(code).strip()
    fetched, inserted = 0, 0
    msgs = []

    items = []
    try:
        items += _fetch_news(code, name)
    except Exception as e:
        msgs.append("新闻采集失败：%s" % str(e)[:80])
    try:
        items += _fetch_reports(code, market)
    except Exception as e:
        msgs.append("研报采集失败：%s" % str(e)[:80])
    fetched = len(items)

    with _conn() as c:
        for it in items:
            if not it.get("title"):
                continue
            sent = _sentiment((it.get("title") or "") + " " + (it.get("content") or ""))
            try:
                cur = c.execute(
                    "INSERT OR IGNORE INTO notes "
                    "(code, market, kind, date, title, content, source, url, tag, sentiment, credibility, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (code, market, it["kind"], it.get("date") or _today(), it.get("title"),
                     it.get("content"), it.get("source") or "东方财富",
                     it.get("url"), _tag(it.get("title"), it.get("content")), sent,
                     it.get("credibility") or _credibility(it.get("source"), it["kind"]), _now()))
                inserted += cur.rowcount or 0
            except Exception as e:
                logger.debug("insert fail: %s", e)
        c.execute("INSERT INTO collect_log (code, kind, fetched, inserted, ok, message, ran_at) "
                  "VALUES (?,?,?,?,?,?,?)",
                  (code, "news+report", fetched, inserted, 1, "；".join(msgs), _now()))
    return {"ok": True, "fetched": fetched, "inserted": inserted,
            "message": "；".join(msgs) or "采集完成"}


def add_note(code: str, kind: str = "manual", title: str = "", content: str = "",
             source: str = "", url: str = "", date: str = "", tag: str = "") -> dict:
    init_db()
    if not title and not content:
        return {"ok": False, "error": "标题或内容不能为空"}
    sent = _sentiment(f"{title} {content}")
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO notes "
            "(code, market, kind, date, title, content, source, url, tag, sentiment, credibility, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (str(code), "", kind, date or _today(), title, content,
             source or "用户录入", url, tag or _tag(title, content), sent, "用户录入", _now()))
    return {"ok": True, "sentiment": sent}


def add_metric(code: str, metric: str, value, unit: str = "", date: str = "",
               source: str = "用户录入", note: str = "") -> dict:
    init_db()
    if not metric or value is None:
        return {"ok": False, "error": "指标名与数值不能为空"}
    try:
        v = float(value)
    except (TypeError, ValueError):
        return {"ok": False, "error": "数值无法解析：%s" % value}
    with _conn() as c:
        c.execute("INSERT OR REPLACE INTO metrics (code, date, metric, value, unit, source, note, created_at) "
                  "VALUES (?,?,?,?,?,?,?,?)",
                  (str(code), date or _today(), metric, v, unit, source, note, _now()))
    return {"ok": True}


def list_records(code: str, kind: str = "", days: int = 180, limit: int = 200) -> dict:
    init_db()
    since = (datetime.date.today() - datetime.timedelta(days=max(1, int(days)))).isoformat()
    sql = "SELECT * FROM notes WHERE code=? AND (date IS NULL OR date>=?)"
    args = [str(code), since]
    if kind:
        sql += " AND kind=?"
        args.append(kind)
    sql += " ORDER BY date DESC, id DESC LIMIT ?"
    args.append(int(limit))
    with _conn() as c:
        notes = [dict(r) for r in c.execute(sql, args)]
        mets = [dict(r) for r in c.execute(
            "SELECT * FROM metrics WHERE code=? AND date>=? ORDER BY date DESC, id DESC LIMIT ?",
            (str(code), since, int(limit)))]
    # Old automatic news labels may contain the former broad-keyword error.
    # Reclassify only the returned view; preserve stored content, user labels
    # and frozen report snapshots.
    for note in notes:
        if note.get('kind') == 'news' and note.get('credibility') != '用户录入':
            note['credibility'] = _credibility(note.get('source'), 'news')
    return {"code": code, "notes": notes, "metrics": mets, "count": len(notes) + len(mets)}


def summary(code: str, days: int = 180) -> dict:
    """给专家流水线用的精简摘要：情绪分布 + 标签分布 + 关键指标趋势 + 可引用链接。"""
    rec = list_records(code, days=days, limit=300)
    notes = rec["notes"]
    dist, tags = {}, {}
    links = []
    for n in notes:
        dist[n.get("sentiment") or "中性"] = dist.get(n.get("sentiment") or "中性", 0) + 1
        tags[n.get("tag") or "其他"] = tags.get(n.get("tag") or "其他", 0) + 1
        if n.get("url"):
            links.append({"date": n.get("date"), "title": n.get("title"),
                          "source": n.get("source"), "url": n["url"],
                          "credibility": n.get("credibility")})
    # 指标趋势：每个指标按时间排序，给出首末值与变化
    series = {}
    for m in rec["metrics"]:
        k = m["metric"]
        series.setdefault(k, []).append((m["date"], m["value"], m.get("unit") or ""))
    trends = []
    for k, arr in series.items():
        arr.sort()
        first, last = arr[0], arr[-1]
        chg = None
        if first[1]:
            chg = round((last[1] - first[1]) / abs(first[1]) * 100, 1)
        trends.append({"metric": k, "unit": last[2], "points": len(arr),
                       "from": first[1], "to": last[1], "from_date": first[0],
                       "to_date": last[0], "change_pct": chg})
    return {
        "code": code,
        "window_days": days,
        "note_count": len(notes),
        "sentiment_dist": dist,
        "tag_dist": tags,
        "metric_trends": trends,
        "top_links": links[:12],
        "has_evidence": len(notes) > 0 or len(trends) > 0,
    }


init_db()
