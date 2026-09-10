"""全市场主动观测（扫描 A / 港股 / 美股，筛选好买点公司主动推荐名单）。

设计要点：
- 预置一个流动性充足的「观测宇宙」（~60 只 A/港/美核心标的），覆盖主要行业，
  既可控制免费数据源的调用频次（并发 + 6 小时缓存），又能给出有代表性的候选池。
- 每只标的调用已有的 data_provider.get_stock_data（实时优先，回退样例），
  用「估值吸引力 + 质量 + 入场时机」三维打分（0-100）排序。
- 打分完全本地、可解释：每个候选都给出理由列表与红旗，绝不黑箱。
- 结果写入 data/market_scan.json 缓存；force=1 才重新扫描。

注意：这是「初筛 + 主动提示」工具，不是买卖指令。命中买点信号的标的仍需进入
完整 IDOS 分析（估值/辩论/压力测试）后决策。
"""
import os
import json
import time
import logging
import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

logger = logging.getLogger("idos.market_scan")

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(BASE), "data")
CACHE_PATH = os.path.join(DATA_DIR, "market_scan.json")
CACHE_TTL = 6 * 3600  # 6 小时

# 观测宇宙：code 已归一化（A 股 6 位、港股 5 位、美股 ticker）
# name 兜底展示，即使实时接口失败也能列出清单。
UNIVERSE = [
    # ---------------- A 股 ----------------
    {"code": "600519", "name": "贵州茅台", "market": "A"},
    {"code": "000858", "name": "五粮液", "market": "A"},
    {"code": "000568", "name": "泸州老窖", "market": "A"},
    {"code": "600036", "name": "招商银行", "market": "A"},
    {"code": "601318", "name": "中国平安", "market": "A"},
    {"code": "601398", "name": "工商银行", "market": "A"},
    {"code": "601166", "name": "兴业银行", "market": "A"},
    {"code": "600900", "name": "长江电力", "market": "A"},
    {"code": "601088", "name": "中国神华", "market": "A"},
    {"code": "600585", "name": "海螺水泥", "market": "A"},
    {"code": "601012", "name": "隆基绿能", "market": "A"},
    {"code": "300750", "name": "宁德时代", "market": "A"},
    {"code": "002594", "name": "比亚迪", "market": "A"},
    {"code": "600276", "name": "恒瑞医药", "market": "A"},
    {"code": "603259", "name": "药明康德", "market": "A"},
    {"code": "000333", "name": "美的集团", "market": "A"},
    {"code": "000651", "name": "格力电器", "market": "A"},
    {"code": "600887", "name": "伊利股份", "market": "A"},
    {"code": "603288", "name": "海天味业", "market": "A"},
    {"code": "688981", "name": "中芯国际", "market": "A"},
    {"code": "002415", "name": "海康威视", "market": "A"},
    {"code": "600309", "name": "万华化学", "market": "A"},
    {"code": "600030", "name": "中信证券", "market": "A"},
    {"code": "000001", "name": "平安银行", "market": "A"},
    {"code": "601628", "name": "中国人寿", "market": "A"},
    {"code": "600028", "name": "中国石化", "market": "A"},
    {"code": "601816", "name": "京沪高铁", "market": "A"},
    {"code": "002475", "name": "立讯精密", "market": "A"},
    {"code": "600104", "name": "上汽集团", "market": "A"},
    # ---------------- 港股 ----------------
    {"code": "00700", "name": "腾讯控股", "market": "HK"},
    {"code": "09988", "name": "阿里巴巴", "market": "HK"},
    {"code": "03690", "name": "美团", "market": "HK"},
    {"code": "09618", "name": "京东集团", "market": "HK"},
    {"code": "01810", "name": "小米集团", "market": "HK"},
    {"code": "00939", "name": "建设银行", "market": "HK"},
    {"code": "01398", "name": "工商银行", "market": "HK"},
    {"code": "02318", "name": "中国平安", "market": "HK"},
    {"code": "00857", "name": "中国石油股份", "market": "HK"},
    {"code": "00388", "name": "香港交易所", "market": "HK"},
    {"code": "02628", "name": "中国人寿", "market": "HK"},
    {"code": "09999", "name": "网易", "market": "HK"},
    {"code": "01024", "name": "快手", "market": "HK"},
    {"code": "00941", "name": "中国移动", "market": "HK"},
    {"code": "00005", "name": "汇丰控股", "market": "HK"},
    {"code": "01299", "name": "友邦保险", "market": "HK"},
    {"code": "02020", "name": "安踏体育", "market": "HK"},
    {"code": "02382", "name": "舜宇光学", "market": "HK"},
    {"code": "00981", "name": "中芯国际", "market": "HK"},
    {"code": "00175", "name": "吉利汽车", "market": "HK"},
    {"code": "09626", "name": "哔哩哔哩", "market": "HK"},
    # ---------------- 美股 ----------------
    {"code": "AAPL", "name": "苹果", "market": "US"},
    {"code": "MSFT", "name": "微软", "market": "US"},
    {"code": "NVDA", "name": "英伟达", "market": "US"},
    {"code": "GOOGL", "name": "谷歌", "market": "US"},
    {"code": "AMZN", "name": "亚马逊", "market": "US"},
    {"code": "META", "name": "Meta", "market": "US"},
    {"code": "TSLA", "name": "特斯拉", "market": "US"},
    {"code": "JPM", "name": "摩根大通", "market": "US"},
    {"code": "BRK-B", "name": "伯克希尔", "market": "US"},
    {"code": "V", "name": "Visa", "market": "US"},
    {"code": "JNJ", "name": "强生", "market": "US"},
    {"code": "PG", "name": "宝洁", "market": "US"},
    {"code": "XOM", "name": "埃克森美孚", "market": "US"},
    {"code": "KO", "name": "可口可乐", "market": "US"},
    {"code": "COST", "name": "开市客", "market": "US"},
    {"code": "AVGO", "name": "博通", "market": "US"},
    {"code": "AMD", "name": "AMD", "market": "US"},
    {"code": "NFLX", "name": "奈飞", "market": "US"},
    {"code": "INTC", "name": "英特尔", "market": "US"},
]


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _score_candidate(d):
    """三维打分：估值吸引力(35) + 质量(30) + 入场时机(35) → 0-100。
    对缺失字段做「中性分」处理，绝不因缺数而误判崩塌。"""
    reasons = []
    flags = []

    pe = d.get("pe_ttm")
    pb = d.get("pb")
    roe = d.get("roe")
    div = d.get("dividend_yield")
    debt = d.get("debt_ratio")
    fcf = d.get("fcf")
    chg = d.get("change_pct")

    # —— 估值吸引力（35）——
    val = 0
    # PE（12）
    if pe and pe > 0:
        if pe <= 10:
            pe_s, pe_t = 12, "PE 仅 %.1f 倍，处于历史极低估值带" % pe
        elif pe <= 15:
            pe_s, pe_t = 10, "PE %.1f 倍，偏低估" % pe
        elif pe <= 20:
            pe_s, pe_t = 7, "PE %.1f 倍，估值合理" % pe
        elif pe <= 30:
            pe_s, pe_t = 4, "PE %.1f 倍，估值偏贵" % pe
        else:
            pe_s, pe_t = 2, "PE %.1f 倍，估值偏贵需高质量支撑" % pe
        val += pe_s
        reasons.append(pe_t)
    else:
        val += 6
        reasons.append("PE 暂缺（亏损或数据未取到），估值吸引力按中性计")
    # PB（8）
    if pb and pb > 0:
        if pb <= 1.0:
            pb_s, pb_t = 8, "PB %.2f 倍（破净），安全边际厚" % pb
        elif pb <= 1.5:
            pb_s, pb_t = 7, "PB %.2f 倍，低于账面价值" % pb
        elif pb <= 3:
            pb_s, pb_t = 5, "PB %.2f 倍，合理" % pb
        elif pb <= 5:
            pb_s, pb_t = 3, "PB %.2f 倍，偏高" % pb
        else:
            pb_s, pb_t = 1, "PB %.2f 倍，资产溢价较高" % pb
        val += pb_s
        reasons.append(pb_t)
    else:
        val += 4
    # 股息率（8）—— 下行缓冲
    if div is not None and div > 0:
        if div >= 4:
            div_s, div_t = 8, "股息率 %.2f%%，高股息提供强下行缓冲" % div
        elif div >= 2.5:
            div_s, div_t = 6, "股息率 %.2f%%，分红回报稳健" % div
        elif div >= 1:
            div_s, div_t = 4, "股息率 %.2f%%" % div
        else:
            div_s, div_t = 2, "股息率 %.2f%%，偏成长型" % div
        val += div_s
        reasons.append(div_t)
    else:
        val += 2
        if pe and pe > 25:
            flags.append("无分红且估值偏贵，下行缺乏股息缓冲")
    # 盈利收益率（ROE/PE，7）
    if pe and pe > 0 and roe and roe > 0:
        ey = roe / pe
        if ey >= 2.2:
            val += 7
            reasons.append("盈利收益率 ROE/PE=%.2f，极高（好生意+低估值）" % ey)
        elif ey >= 1.5:
            val += 5
            reasons.append("盈利收益率 ROE/PE=%.2f，优秀" % ey)
        elif ey >= 1.0:
            val += 3
        else:
            val += 1

    # —— 质量（30）——
    qual = 0
    # ROE（15）
    if roe and roe > 0:
        if roe >= 20:
            qual += 15
            reasons.append("ROE %.1f%%，顶级资本回报率" % roe)
        elif roe >= 15:
            qual += 12
            reasons.append("ROE %.1f%%，优秀" % roe)
        elif roe >= 12:
            qual += 9
            reasons.append("ROE %.1f%%，良好" % roe)
        elif roe >= 8:
            qual += 6
            reasons.append("ROE %.1f%%，一般" % roe)
        else:
            qual += 3
            flags.append("ROE %.1f%% 偏低，资本回报弱" % roe)
    else:
        qual += 2
        if pe and pe > 25:
            flags.append("ROE 缺失且估值偏贵，质量存疑")
    # 负债率（8）
    if debt is not None:
        if debt < 30:
            qual += 8
            reasons.append("负债率 %.1f%%，财务极稳健" % debt)
        elif debt < 50:
            qual += 6
        elif debt < 60:
            qual += 4
        elif debt < 70:
            qual += 2
        else:
            qual += 0
            flags.append("负债率 %.1f%% 偏高，抗风险能力下降" % debt)
    else:
        qual += 4
    # FCF（7）
    if fcf is not None:
        if fcf > 0:
            qual += 7
            reasons.append("自由现金流转正，内生造血能力强")
        else:
            qual += 1
            flags.append("自由现金流为负，需外部输血")
    else:
        qual += 4  # 金融机构 N/A

    # —— 入场时机（35）——
    timing = 0
    # 近期回调（15）：change_pct 为负=潜在更好买点
    if chg is not None:
        if chg <= -5:
            timing += 14
            reasons.append("近期日跌 %.2f%%，出现回调买点" % chg)
        elif chg < 0:
            timing += 10
            reasons.append("近期小幅回调 %.2f%%，估值更友好" % chg)
        elif chg <= 3:
            timing += 7
        elif chg <= 8:
            timing += 4
            flags.append("近期急涨 %.2f%%，追高需谨慎" % chg)
        else:
            timing += 2
            flags.append("近期大涨 %.2f%%，短期已偏热" % chg)
    else:
        timing += 7
    # 质量溢价比 QARP（12）：ROE/PE 已含，这里用「低绝对估值安全垫」补充
    if pe and pe > 0:
        if pe <= 12:
            timing += 12
        elif pe <= 18:
            timing += 8
        elif pe <= 25:
            timing += 4
        else:
            timing += 1
    else:
        timing += 6
    # 股息缓冲（10）
    if div is not None and div >= 3:
        timing += 10
    elif div is not None and div >= 1.5:
        timing += 6
    elif div is not None:
        timing += 3
    else:
        timing += 3

    total = _clamp(val + qual + timing, 0, 100)
    grade = "A" if total >= 75 else "B" if total >= 60 else "C" if total >= 45 else "D"
    buy_signal = (total >= 70) and (chg is None or chg < 2)
    return {
        "score": round(total, 1),
        "grade": grade,
        "buy_signal": buy_signal,
        "reasons": reasons[:6],
        "flags": flags[:4],
        "components": {
            "valuation": round(val, 1),
            "quality": round(qual, 1),
            "timing": round(timing, 1),
        },
    }


def _fetch_one(item, timeout=16):
    """抓取单只标的并打分；失败或超时（网络抖动）返回最小信息。
    用内层线程 + 硬超时兜底：某个标的网络卡死时不会长期占住并发槽位。"""
    code, name, market = item["code"], item["name"], item["market"]
    rec = {
        "code": code, "name": name, "market": market,
        "price": None, "currency": None, "pe_ttm": None, "pb": None,
        "roe": None, "dividend_yield": None, "change_pct": None,
        "debt_ratio": None, "fcf": None, "sector": None,
        "data_source": None, "error": None,
    }
    try:
        import data_provider as dp
        from concurrent.futures import ThreadPoolExecutor as _TPE
        ex = _TPE(max_workers=1)
        fut = ex.submit(dp.get_stock_data, code)
        try:
            d = fut.result(timeout=timeout)
        except Exception:
            # 超时或子线程异常：放弃该标的（下面回退分支给中性分）。
            # 关键：shutdown(wait=False) 让卡死的子线程在后台自行结束，
            # 不阻塞当前并发槽位；否则 with 语句退出会 join 线程，等于没设超时。
            raise
        finally:
            try:
                ex.shutdown(wait=False)
            except Exception:
                pass
        rec.update({
            "price": d.get("price"),
            "currency": d.get("currency"),
            "pe_ttm": d.get("pe_ttm"),
            "pb": d.get("pb"),
            "roe": d.get("roe"),
            "dividend_yield": d.get("dividend_yield"),
            "change_pct": d.get("change_pct"),
            "debt_ratio": d.get("debt_ratio"),
            "fcf": d.get("fcf"),
            "sector": d.get("sector"),
            "data_source": d.get("data_source"),
        })
    except Exception as e:
        rec["error"] = str(e)[:80]
        logger.warning("scan fetch failed %s: %s", code, e)
    sc = _score_candidate(rec)
    rec.update(sc)
    return rec


def scan_market(force=False, top_n=24, max_workers=16, per_timeout=16):
    """扫描观测宇宙，返回排名后的买点候选名单。force 强制重扫。"""
    os.makedirs(DATA_DIR, exist_ok=True)
    if not force and os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                cached = json.load(f)
            age = time.time() - cached.get("ts", 0)
            if age < CACHE_TTL:
                return cached
        except Exception:
            pass

    results = []
    ok = 0
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(_fetch_one, it, per_timeout): it for it in UNIVERSE}
        for fut in as_completed(futs):
            try:
                r = fut.result()
                if r.get("price") is not None:
                    ok += 1
                results.append(r)
            except Exception as e:
                logger.warning("scan task error: %s", e)

    results.sort(key=lambda x: x.get("score", 0), reverse=True)
    top = results[:top_n]
    payload = {
        "ts": int(time.time()),
        "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "universe_size": len(UNIVERSE),
        "scanned": len(results),
        "ok": ok,
        "source_note": "实时优先（AKShare/东方财富/腾讯行情），失败回退离线样例；评分本地可解释。",
        "candidates": top,
        "all": results,  # 含未进前 N 的全部，前端可展开
    }
    try:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
    except Exception as e:
        logger.warning("scan cache write failed: %s", e)
    return payload


if __name__ == "__main__":
    import sys
    p = scan_market(force="--force" in sys.argv)
    print("scanned=%d ok=%d" % (p["scanned"], p["ok"]))
    for c in p["candidates"][:15]:
        print("%s %s %s 分=%.1f 级=%s 买点=%s" % (
            c["code"], c["name"], c["market"], c["score"], c["grade"], c["buy_signal"]))
