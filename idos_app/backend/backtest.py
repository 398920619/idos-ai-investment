"""IDOS 历史回测模块（评估框架·「回测与验证机制」落地）

对单只美股/港股：
1. 拉取多年年报财务序列
   - 美股：东方财富 USF10（营收/净利/EPS/ROE）
   - 港股：AKShare 港股年度三大报表（东财数据中心）
2. 拉取历史月K线（腾讯 ifzq 前复权，美股备用东方财富 push2his）
3. 仅在实际披露日期、当年股数、现金流、币种及复权口径可核验时运行统一估值。
   缺失年份明确列出，禁止以当前股数、派息率和现金转化率回填历史。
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
                 horizon_months: int = 12, margin: float = 0.15, mc_runs: int = 1500,
                 model: str = None):
    """回测主入口：按市场分发。margin=安全边际（P50 高出价格 15% 才建仓）。"""
    code = code.strip()
    market=market.upper()
    model=model or ('DCF' if market=='US' else 'DDM')
    if model not in ('DCF','DDM'):raise ValueError('历史研究模型必须明确选择DCF或DDM')
    if isinstance(years,bool) or not isinstance(years,int) or not 1<=years<=20:
        raise ValueError('历史研究范围必须为1至20年的整数')
    if market=='US':
        if model!='DCF':raise ValueError('美股历史重建当前支持DCF；不能以其他模型替代')
        from us_historical import reconstruct
        return reconstruct(code.upper(),years=years)
    if market=='HK' and code=='09992':
        if model!='DDM':raise ValueError('泡泡玛特当前已核验历史材料支持DDM重建；历史DCF输入仍待补齐')
        from historical_research import reconstruct
        return reconstruct(code,years=years)
    if market == "HK":
        return _backtest_hk(code, years, horizon_months, margin, mc_runs,model=model)
    raise ValueError('历史研究目前支持US或HK市场')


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


def _backtest_hk(code: str, years: int, horizon_months: int, margin: float, mc_runs: int,model='DDM'):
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
        sector=_hk_sector, report_year=hist[-1]["year"],model=model)


def _backtest_core(code, name, currency, bars, hist, shares, payout, fcf_conv,
                   net_debt, is_fin, years, horizon_months, margin, mc_runs,
                   data_source, sector=None, report_year=None,model='DCF',
                   transaction_cost_bps=10, annual_risk_free=0.0):
    """通用回测核心：在每个年报「数据可知」时点用当时财务重跑估值，对比实际走势。"""
    from unified_valuation import simulate
    if model not in ('DCF','DDM'):raise ValueError('回测必须锁定DCF或DDM，不能自动替换估值方法')
    if not 0<=transaction_cost_bps<=500 or not 0<=annual_risk_free<=.2:raise ValueError('交易成本或无风险利率假设超出范围')
    bars=sorted((d,c) for d,c in bars if c and c>0)
    if not bars:return {'status':'insufficient_point_in_time_data','error':'没有有效历史行情','model_points':[],'skipped_years':[]}
    last_date=datetime.date.fromisoformat(bars[-1][0])
    cutoff=last_date.replace(year=last_date.year-years,day=min(last_date.day,28)).isoformat()
    points=[];skipped=[]
    for h in sorted(hist,key=lambda h:str(h.get('year',''))):
        required=['published_at','shares','valuation_currency','price_basis']
        missing=[k for k in required if h.get(k) is None]
        if h.get('valuation_currency')!=currency:missing.append('历史财报与行情同币种或当时汇率')
        if h.get('price_basis')!='qfq_aligned':missing.append('财报每股量与前复权价格的调整核验')
        if h.get('return_basis')!='total_return_verified':missing.append('含拆股与分红的总回报价格核验')
        if h.get('execution_verified') is not True:missing.append('申报披露时间与可交易成交时间核验')
        if model=='DCF' and h.get('fcff') is None:missing.append('当年规范FCFF')
        if model=='DDM' and h.get('dps') is None:missing.append('当年年度每股股息')
        if model=='DCF' and h.get('net_debt') is None:missing.append('当年净债务')
        if missing:
            skipped.append({'year':h.get('year'),'missing':list(dict.fromkeys(missing))});continue
        know_date=str(h['published_at'])[:10]
        try:datetime.date.fromisoformat(know_date)
        except ValueError:
            skipped.append({'year':h.get('year'),'missing':['有效的实际披露日期']});continue
        if datetime.date.fromisoformat(know_date)<datetime.date.fromisoformat(cutoff)-datetime.timedelta(days=366):continue
        if know_date>bars[-1][0]:continue
        # With date-only announcements, never pretend an earlier same-day close was tradable.
        next_day=(datetime.date.fromisoformat(know_date)+datetime.timedelta(days=1)).isoformat()
        got=_price_at_or_after(bars,max(next_day,cutoff))
        if not got:continue
        bar_date,price=got;year=h.get('year');ni_t=h.get('net_income');roe_t=h.get('roe')
        eps_adj=ni_t/h['shares'] if ni_t is not None and h['shares']>0 else None
        data_t={**h,'code':code,'name':name,'price':price,'currency':currency,'is_financial':is_fin,'sector':sector or ''}
        # Fixed declared research assumptions, never latest company financial ratios.
        assumptions=h.get('historical_assumptions') or {'growth':.05,'years':5,'terminal_growth':.02,'wacc':.09,'cost_equity':.1,'cashflow_basis':'strict'}
        try:val=simulate(data_t,assumptions,runs=min(mc_runs,10000),model=model)
        except (ValueError,TypeError):continue
        scen = val.get("scenarios") or {}
        p50 = scen.get("p50")
        if p50 is None:
            skipped.append({'year':year,'missing':['统一模型没有有效分布：'+str(val.get('selection',{}).get('reasons',[]))]});continue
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
        return {'error':code+' 缺少可核验的历史输入，暂停收益与胜率回测；不再使用最新参数回填过去。','skipped_years':skipped,'status':'insufficient_point_in_time_data','model_points':[]}

    # Both accounts begin at the first usable signal inside the requested window.
    points.sort(key=lambda p:(p['date'],str(p['year'])))
    first_signal=points[0]['date']
    bars=[(d,c) for d,c in bars if d>=max(first_signal,cutoff)]
    if len(bars)<2:
        return {'status':'insufficient_point_in_time_data','error':'指定范围内缺少至少两个可比较成交时点','model_points':points,'skipped_years':skipped}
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
    cost=transaction_cost_bps/10000
    equity_s, equity_b = [1.0], [1.0]
    previous_weight=0
    for i in range(1, len(dates)):
        r = closes[i] / closes[i - 1] - 1.0
        cur = active[i - 1]
        if cur:
            under = cur["p50"] >= closes[i - 1] * (1.0 + margin)
        else:
            under = False
        weight=1 if under else 0
        sr=(1-cost*abs(weight-previous_weight))*(1+(r if under else 0.0))-1
        br=(1-cost if i==1 else 1)*(1+r)-1
        # Close both positions at the final observation; one-way cost applies on exit.
        if i==len(dates)-1:
            sr=(1+sr)*(1-cost*weight)-1
            br=(1+br)*(1-cost)-1
        strat_ret.append(sr);bh_ret.append(br)
        equity_s.append(equity_s[-1]*(1+sr));equity_b.append(equity_b[-1]*(1+br))
        previous_weight=weight

    n_months = len(strat_ret)
    years_n = (datetime.date.fromisoformat(dates[-1])-datetime.date.fromisoformat(dates[0])).days/365.25

    def _cagr(eq):
        return (eq[-1] ** (1.0 / years_n) - 1.0) if (years_n > 0 and eq[-1] > 0) else None

    cagr_s, cagr_b = _cagr(equity_s), _cagr(equity_b)

    def _sharpe(rs):
        if len(rs) < 6:
            return None
        months=[int(d[:4])*12+int(d[5:7]) for d in dates]
        if any(b-a!=1 for a,b in zip(months,months[1:])):
            return None
        m = sum(rs) / len(rs)
        var = sum((x - m) ** 2 for x in rs) / (len(rs) - 1)
        sd = var ** 0.5
        if sd < 1e-12:
            return None
        rf_m = (1+annual_risk_free)**(1/12)-1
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
    start_idx = 0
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
        "fcf_conversion": None, "skipped_years": skipped,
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
            "method": "统一估值计算器；只使用具备实际披露日、当年财务、股数及复权核验的历史记录。研究假设固定并明确，不声称还原当年投资者预测。",
            "data_source": data_source,
            "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "model":model,"requested_years":years,"comparison_start":dates[0],"comparison_end":dates[-1],
            "transaction_cost_bps_one_way":transaction_cost_bps,"cash_return_assumption":0,
            "annual_risk_free_assumption":annual_risk_free,
            "assumption_note":"手续费和滑点合计按单边固定基点估计；现金收益为0，无风险利率为显式实验假设，不冒充历史利率。",
            "disclaimer": "历史模拟不等于真实交易；缺资料年份排除，需检查样本选择及交易成本。",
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
