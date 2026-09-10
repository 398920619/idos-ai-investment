"""IDOS 历史回测模块（评估框架·「回测与验证机制」落地）

对单只美股/港股：
1. 拉取多年年报财务序列
   - 美股：东方财富 USF10（营收/净利/EPS/ROE）
   - 港股：AKShare 港股年度三大报表（东财数据中心）
2. 拉取历史月K线（腾讯 ifzq 前复权，美股备用东方财富 push2his）
3. 在每个年报「数据可知」时点（披露日，缺省=财年末+120天）重跑 IDOS 估值模型：
   - FCF(t) ≈ NI(t) × 现金转化率（最新年报 FCF/NI，历年视为稳定）
   - DPS(t) = EPS(t) × 派息率（最新年报）
   - 股本统一用当前股本（等效前复权，自动消除拆股影响）
4. 对比公允价值 P50(t) 与实际价格走势：
   - 方向命中率、年化超额收益、夏普比率、最大回撤
   - 策略：P50 ≥ 价格×(1+安全边际) 时持有，否则空仓；对比买入持有

输出结构（供前端 ECharts 渲染）：
{
  "code", "name", "currency", "model_points": [...],
  "timeline": {"dates": [...], "price": [...], "p50": [...]},
  "metrics": {...}, "table": [...], "meta": {...}
}
"""
import datetime
import json
import logging
import urllib.request

import config
import valuation
from data_provider import (fetch_us_financials, fetch_hk_financial_history,
                           _fetch_us_secucode, _to_float, get_stock_data)

logger = logging.getLogger("idos.backtest")

_KLINE_URL = ("https://push2his.eastmoney.com/api/qt/stock/kline/get?"
              "secid={secid}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f53&"
              "klt=103&fqt=1&beg=0&end=20500000")
_TX_KLINE_URL = "https://web.ifzq.gtimg.cn/appstock/app/usfqkline/get?param={sym},month,,,{count},qfq"
_TX_HK_KLINE_URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=hk{code},month,,,{count},qfq"

# 美股交易所前缀：.O=纳斯达克(105) .N=纽交所(106) .A=美交所(107)
_US_EXCHANGE = {".O": "105", ".N": "106", ".A": "107"}
# 东财 SECUCODE 后缀 → 腾讯美股后缀
_TX_SUFFIX = {".O": ".OQ", ".N": ".N", ".A": ".A"}


def _tx_monthly(sym: str, count: int = 320):
    """腾讯 ifzq 月K（前复权），返回 [(iso_date, close)] 升序；失败 None。"""
    import time as _time
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(_TX_KLINE_URL.format(sym=sym, count=count), headers={
                "User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"})
            d = json.loads(urllib.request.urlopen(req, timeout=12).read().decode("utf-8", errors="ignore"))
            node = (d.get("data") or {}).get(sym) or {}
            rows = node.get("month") or node.get("qfqmonth") or []
            out = []
            for r in rows:
                if len(r) >= 3 and r[0] and r[2]:
                    out.append((r[0], _to_float(r[2])))
            return out or None
        except Exception as e:
            last = e
            _time.sleep(1.0 * (attempt + 1))
    logger.warning("tencent kline failed %s: %s", sym, last)
    return None


def _hk_monthly(code: str, count: int = 320):
    """腾讯港股月K（前复权）：param=hk{code}，返回 [(iso_date, close)]；失败 None。"""
    import time as _time
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(_TX_HK_KLINE_URL.format(code=code, count=count), headers={
                "User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"})
            d = json.loads(urllib.request.urlopen(req, timeout=12).read().decode("utf-8", errors="ignore"))
            node = (d.get("data") or {}).get("hk" + code) or {}
            rows = node.get("qfqmonth") or node.get("month") or []
            out = []
            for r in rows:
                if len(r) >= 3 and r[0] and r[2]:
                    out.append((r[0], _to_float(r[2])))
            return out or None
        except Exception as e:
            last = e
            _time.sleep(1.0 * (attempt + 1))
    logger.warning("tencent hk kline failed %s: %s", code, last)
    return None


def _em_monthly(secid: str):
    """东方财富 push2his 月K（前复权），返回 [(iso_date, close)] 升序；失败 None。"""
    import time as _time
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(_KLINE_URL.format(secid=secid), headers={
                "User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"})
            d = json.loads(urllib.request.urlopen(req, timeout=12).read().decode("utf-8", errors="ignore"))
            klines = (d.get("data") or {}).get("klines") or []
            out = []
            for row in klines:
                parts = row.split(",")
                if len(parts) >= 2:
                    out.append((parts[0], _to_float(parts[1])))
            return out or None
        except Exception as e:
            last = e
            _time.sleep(1.2 * (attempt + 1))
    logger.warning("eastmoney kline failed %s: %s", secid, last)
    return None


def _fetch_monthly_kline(code: str, secucode: str = None):
    """美股月K线（前复权）：腾讯 ifzq 主源（最稳），东方财富 push2his 兜底。"""
    suffix = ""
    if secucode and "." in secucode:
        suffix = _TX_SUFFIX.get(secucode[secucode.rfind("."):], ".OQ")
    for sym in ("us%s%s" % (code.upper(), suffix), "us%s.OQ" % code.upper(),
                "us%s.N" % code.upper(), "us%s.A" % code.upper()):
        bars = _tx_monthly(sym)
        if bars and len(bars) >= 24:
            return bars
    em = _US_EXCHANGE.get(suffix, "105")
    return _em_monthly("%s.%s" % (em, code.upper()))


def _us_secid(code: str, secucode: str = None):
    """构造东方财富 secid（105.NVDA / 106.BABA）。"""
    if secucode and "." in secucode:
        suffix = secucode[secucode.rfind("."):]
        if suffix in _US_EXCHANGE:
            return _US_EXCHANGE[suffix] + "." + code.upper()
    return "105." + code.upper()


def _price_at_or_after(bars, target_date):
    """第一个 >= target_date 的月收盘价（无则 None）。bars 为 (date, close) 升序。"""
    for d, c in bars:
        if d >= target_date and c:
            return d, c
    return None


def _price_at_or_before(bars, target_date):
    best = None
    for d, c in bars:
        if d <= target_date and c:
            best = (d, c)
    return best


def _max_drawdown(equity):
    peak = -1e18
    mdd = 0.0
    for v in equity:
        peak = max(peak, v)
        if peak > 0:
            mdd = min(mdd, v / peak - 1.0)
    return mdd


def run_backtest(code: str, market: str = "US", years: int = 8,
                 horizon_months: int = 12, margin: float = 0.15, mc_runs: int = 1500):
    """回测主入口：按市场分发。margin=安全边际（P50 高出价格 15% 才建仓）。"""
    code = code.strip()
    if market == "HK":
        return _backtest_hk(code, years, horizon_months, margin, mc_runs)
    return _backtest_us(code.upper(), years, horizon_months, margin, mc_runs)


def _backtest_us(code: str, years: int, horizon_months: int, margin: float, mc_runs: int):
    info = _fetch_us_secucode(code)
    if not info:
        return {"error": "未找到该美股（%s）的公司资料，无法回测" % code}
    fin = fetch_us_financials(code, years=max(4, years))
    if not fin or not fin.get("history"):
        return {"error": "未获取到 %s 的历史财报，无法回测" % code}
    bars = _fetch_monthly_kline(code, info.get("secucode"))
    if not bars or len(bars) < 24:
        return {"error": "未获取到 %s 的历史月K线（腾讯/东方财富均失败）" % code}

    ni_now = fin.get("net_income") or 0.0
    fcf_now = fin.get("fcf")
    fcf_conv = (fcf_now / ni_now) if (fcf_now and ni_now > 0) else 0.85
    return _backtest_core(
        code=code, name=fin.get("name") or info.get("name") or code, currency="USD",
        bars=bars, hist=fin["history"], shares=fin.get("shares"),
        payout=fin.get("payout_ratio") or 0.0, fcf_conv=fcf_conv,
        net_debt=fin.get("net_debt"), is_fin=fin.get("is_financial"),
        years=years, horizon_months=horizon_months, margin=margin, mc_runs=mc_runs,
        data_source="eastmoney USF10 + push2his/腾讯 月K(前复权)",
        sector=fin.get("sector"), report_year=fin.get("report_year"))


def _backtest_hk(code: str, years: int, horizon_months: int, margin: float, mc_runs: int):
    fhist = fetch_hk_financial_history(code, years=max(4, years))
    if not fhist or not fhist.get("history"):
        return {"error": "未获取到港股 %s 的历史年报（AKShare 东财港股报表），无法回测" % code}
    bars = _hk_monthly(code)
    if not bars or len(bars) < 24:
        return {"error": "未获取到 %s 的历史月K线（腾讯港股接口失败）" % code}
    if not fhist.get("shares"):
        return {"error": "未获取到 %s 的已发行股本（TTM 指标缺失），无法做前复权口径回测" % code}

    hist = fhist["history"]
    # 现金转化率：最新年报 FCF/NI，历年视为稳定
    latest = hist[-1]
    ni_now = latest.get("net_income") or 0.0
    fcf_now = latest.get("fcf")
    fcf_conv = (fcf_now / ni_now) if (fcf_now and ni_now > 0) else 0.85
    fcf_conv = max(0.05, min(fcf_conv, 1.5))
    # 名称与行业：优先取行情快照（保证与前端顶部一致）
    _hk_name = fhist.get("name") or ("港股 %s" % code)
    _hk_sector = None
    try:
        snap = get_stock_data(code)
        _hk_name = snap.get("name") or _hk_name
        _hk_sector = snap.get("sector")
    except Exception:
        pass

    return _backtest_core(
        code=code, name=_hk_name, currency="HKD",
        bars=bars, hist=hist, shares=fhist["shares"],
        payout=fhist.get("payout_ratio") or 0.0, fcf_conv=fcf_conv,
        net_debt=None, is_fin=False,
        years=years, horizon_months=horizon_months, margin=margin, mc_runs=mc_runs,
        data_source="AKShare(东财)港股年报 + 腾讯港股月K(前复权)%s" % (
            "；人民币财报按即期汇率换算港币" if fhist.get("reporting_currency") == "CNY" else ""),
        sector=_hk_sector, report_year=hist[-1]["year"])


def _backtest_core(code, name, currency, bars, hist, shares, payout, fcf_conv,
                   net_debt, is_fin, years, horizon_months, margin, mc_runs,
                   data_source, sector=None, report_year=None):
    """通用回测核心：在每个年报「数据可知」时点用当时财务重跑估值，对比实际走势。"""
    fcf_conv = max(0.05, min(fcf_conv, 1.5))
    hist = sorted([h for h in hist if h.get("net_income") and h.get("eps")],
                  key=lambda h: h.get("year") or "")
    override = {"dcf": {"mc_runs": mc_runs}, "ddm": {"mc_runs": mc_runs}}

    points = []
    for h in hist:
        year = h.get("year")
        if not year:
            continue
        # 「数据可知」时点：优先财报期末日+90天（法定披露窗口内）
        rd = h.get("report_date")
        if rd and len(rd) == 10:
            know_date = (datetime.date.fromisoformat(rd) + datetime.timedelta(days=90)).isoformat()
        else:
            try:
                know_date = (datetime.date(int(year), 12, 31) + datetime.timedelta(days=120)).isoformat()
            except ValueError:
                continue
        got = _price_at_or_after(bars, know_date)
        if not got:
            continue
        bar_date, price = got
        ni_t = h["net_income"]
        roe_t = h.get("roe")
        # 拆股统一：每股量用 NI/当前股本（等效前复权），与前复权价格口径一致
        eps_adj = ni_t / shares if (shares and ni_t) else h.get("eps")
        data_t = {
            "price": price, "currency": currency,
            "shares": shares,
            "fcf": ni_t * fcf_conv if not is_fin else None,
            "dps": (ni_t / shares) * payout if (shares and payout) else 0.0,
            "net_income": ni_t, "revenue": h.get("revenue"),
            "roe": roe_t, "payout_ratio": payout,
            "net_debt": net_debt, "is_financial": is_fin,
        }
        try:
            val = valuation.run_valuation(data_t, override)
        except Exception as e:
            logger.warning("backtest valuation failed %s %s: %s", code, year, e)
            continue
        scen = val.get("scenarios") or {}
        p50 = scen.get("p50")
        points.append({
            "year": year, "report": h.get("report"), "date": bar_date,
            "price": round(price, 2),
            "p50": round(p50, 2) if p50 else None,
            "model": val.get("model"),
            "upside": round(p50 / price - 1.0, 4) if (p50 and price) else None,
            "eps": round(eps_adj, 3) if eps_adj else None, "roe": roe_t,
            "net_income": ni_t,
        })

    if not points:
        return {"error": "%s 的历史年报均无法匹配到行情价格，回测中止" % code}

    # ---- 方向命中率：P50>价 判断 vs 未来 horizon_months 实际涨跌 ----
    hits, n_eval = 0, 0
    fwd_all, fwd_cheap = [], []
    for i, p in enumerate(points):
        try:
            d0 = datetime.date.fromisoformat(p["date"])
            tgt = (d0 + datetime.timedelta(days=int(horizon_months * 30.44))).isoformat()
        except Exception:
            continue
        if tgt > bars[-1][0]:
            continue
        fut = _price_at_or_after(bars, tgt)
        if not fut or not p.get("p50"):
            continue
        pf = fut[1]
        actual_up = pf > p["price"]
        model_up = p["p50"] > p["price"]
        n_eval += 1
        if actual_up == model_up:
            hits += 1
        fwd_all.append(pf / p["price"] - 1.0)
        if p.get("upside") is not None and p["upside"] >= margin:
            fwd_cheap.append(pf / p["price"] - 1.0)
    hit_rate = (hits / n_eval) if n_eval else None

    # ---- 策略模拟（月度网格）：最新已披露年报的 P50 决定仓位 ----
    dates, closes = zip(*[(d, c) for d, c in bars if c])
    active = []
    for d, c in bars:
        cur = None
        for p in points:
            if p["date"] <= d and p.get("p50"):
                cur = p
        active.append(cur)
    strat_ret, bh_ret = [], []
    equity_s, equity_b = [1.0], [1.0]
    for i in range(1, len(dates)):
        r = closes[i] / closes[i - 1] - 1.0
        cur = active[i - 1]
        if cur:
            under = cur["p50"] >= closes[i - 1] * (1.0 + margin)
        else:
            under = False
        strat_ret.append(r if under else 0.0)
        bh_ret.append(r)
        equity_s.append(equity_s[-1] * (1.0 + (r if under else 0.0)))
        equity_b.append(equity_b[-1] * (1.0 + r))

    n_months = len(strat_ret)
    years_n = n_months / 12.0

    def _cagr(eq):
        return (eq[-1] ** (1.0 / years_n) - 1.0) if (years_n > 0 and eq[-1] > 0) else None

    cagr_s, cagr_b = _cagr(equity_s), _cagr(equity_b)

    def _sharpe(rs):
        if len(rs) < 6:
            return None
        m = sum(rs) / len(rs)
        var = sum((x - m) ** 2 for x in rs) / (len(rs) - 1)
        sd = var ** 0.5
        if sd < 1e-12:
            return None
        rf_m = 0.04 / 12.0
        return (m - rf_m) / sd * (12.0 ** 0.5)

    metrics = {
        "hit_rate": hit_rate,
        "n_eval": n_eval,
        "cagr_strategy": cagr_s,
        "cagr_buyhold": cagr_b,
        "excess_cagr": (cagr_s - cagr_b) if (cagr_s is not None and cagr_b is not None) else None,
        "sharpe_strategy": _sharpe(strat_ret),
        "sharpe_buyhold": _sharpe(bh_ret),
        "max_dd_strategy": _max_drawdown(equity_s),
        "max_dd_buyhold": _max_drawdown(equity_b),
        "fwd_return_mean_all": (sum(fwd_all) / len(fwd_all)) if fwd_all else None,
        "fwd_return_mean_undervalued": (sum(fwd_cheap) / len(fwd_cheap)) if fwd_cheap else None,
        "n_undervalued": len(fwd_cheap),
        "months": n_months,
        "margin": margin,
        "horizon_months": horizon_months,
    }

    # ---- 供 ECharts 的月度时间轴（最近 N 年） ----
    start_idx = max(0, len(dates) - int(years * 12 + 12))
    timeline = {
        "dates": list(dates[start_idx:]),
        "price": [round(c, 2) for c in closes[start_idx:]],
        "p50": [None] * (len(dates) - start_idx),
    }
    for p in points:
        for j in range(start_idx, len(dates)):
            if dates[j] >= p["date"]:
                timeline["p50"][j - start_idx] = p["p50"]
                break

    return {
        "code": code, "name": name,
        "currency": currency, "sector": sector,
        "report_year": report_year,
        "fcf_conversion": round(fcf_conv, 3),
        "model_points": points,
        "timeline": timeline,
        "metrics": metrics,
        "table": [
            {"year": p["year"], "model": p["model"], "price": p["price"],
             "p50": p["p50"], "upside": p["upside"], "eps": p["eps"],
             "roe": p["roe"], "net_income": p["net_income"]}
            for p in points
        ],
        "meta": {
            "method": "每个年报披露时点用「当时可知」财务数据重跑 DCF/DDM（蒙特卡洛 %d 次），"
                     "FCF≈NI×现金转化率(%.2f)、股本按当前口径前复权；策略= P50≥价格×(1+%.0f%%) 持有，否则空仓"
                     % (mc_runs, fcf_conv, margin * 100),
            "data_source": data_source,
            "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "disclaimer": "历史回测仅供研究，不构成投资建议；简化假设（现金转化率恒定、股本不变）会引入偏差。",
        },
    }


if __name__ == "__main__":
    import sys
    argv = sys.argv[1:] or ["NVDA"]
    code = argv[0]
    market = argv[1].upper() if len(argv) > 1 else "US"
    res = run_backtest(code, market=market)
    if "error" in res:
        print("ERROR:", res["error"])
    else:
        print(json.dumps(res["metrics"], ensure_ascii=False, indent=2))
        print("points:")
        for p in res["model_points"]:
            print("  %s %s price=%s p50=%s model=%s upside=%s" % (
                p["year"], p["date"], p["price"], p["p50"], p["model"], p["upside"]))
