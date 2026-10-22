"""Comparable multiples from a declared, consistent-period user-selected peer set."""
from statistics import mean, median
from math import isfinite


def summarize(stocks, target, mode):
    keys = {"peer_pe": "PE", "peer_ps": "PS", "peer_pb": "PB", "peer_ev_ebitda": "EV/EBITDA", "peer_ev_sales": "EV/Sales"}
    values = {k: [] for k in keys}
    excluded = []
    target_date = str(target.get("report_date") or "")[:10]
    target_sector = str(target.get("sector") or "")
    seen = set()
    def positive(v): return isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v) and v > 0
    for s in stocks:
        code = s.get("code")
        reason = None
        if not code or code in seen or code == target.get("code"): reason = "重复或目标公司本身"
        seen.add(code)
        date = str(s.get("report_date") or "")[:10]
        if not reason and (not target_date.endswith("12-31") or date != target_date): reason = "财报期末不一致或非年末，未混入季度数；仍需人工核实全年利润口径"
        if not reason and (not target_sector or s.get("sector") != target_sector): reason = "行业标签不一致；不能仅凭代码认定可比"
        if not reason and s.get("is_financial"): reason = "金融公司不参与本通用倍数统计"
        if not reason and s.get("valuation_currency", s.get("currency")) != s.get("currency"): reason = "股价与财务币种未统一"
        if not reason and (not positive(s.get("price")) or not positive(s.get("shares"))): reason = "缺少有效股价或股数"
        if reason:
            excluded.append({"code": code, "reason": reason}); continue
        equity_value = s["price"]*s["shares"]
        debt = s.get("net_debt")
        ev = equity_value+debt if isinstance(debt, (int, float)) and not isinstance(debt, bool) and isfinite(debt) else None
        for k, denominator in [("peer_pe", "net_income"), ("peer_ps", "revenue"), ("peer_pb", "equity"), ("peer_ev_ebitda", "ebitda"), ("peer_ev_sales", "revenue")]:
            numerator = ev if k.startswith("peer_ev") else equity_value
            if positive(numerator) and positive(s.get(denominator)):
                v = numerator/s[denominator]
                if isfinite(v): values[k].append({"code": code, "name": s.get("name"), "value": v, "numerator": numerator, "denominator": s[denominator], "denominator_key": denominator, "report_date": date, "quote_time": s.get("as_of"), "source": s.get("data_source")})
            else: excluded.append({"code": code, "metric": k, "reason": "分子/分母缺失或非正；负PE不参与均值"})
    stats = {}
    for k, rows in values.items():
        series = [r["value"] for r in rows]
        stats[k] = {"label": keys[k], "count": len(series), "mean": mean(series) if series else None, "median": median(series) if series else None, "usable": len(series)>=3, "members": rows}
    return {"statistics": stats, "excluded": excluded, "mode": mode, "report_date": target_date, "sector": target_sector, "note": "仅为所选可比样本统计，不是全行业平均，也不自动等于合理倍数。至少3个同标签、同期年末、正分母样本才可带入；仍需核实全年/TTM、会计和业务可比性。未剔除高倍数异常值，中位数与均值并列。"}


def reference(body):
    from upgrade.data_bridge import load_stock
    from concurrent.futures import ThreadPoolExecutor
    if not isinstance(body, dict): raise ValueError("需要可比公司参数")
    mode = body.get("mode", "live")
    codes = body.get("codes")
    if mode not in ("live", "sample") or not isinstance(codes, list) or not 1<=len(codes)<=5 or any(not isinstance(c,str) or len(c)>30 for c in codes): raise ValueError("指定1–5个可比公司及 live/sample 模式")
    target = load_stock(body.get("target", ""), mode)
    def fetch(code):
        try: return load_stock(code, mode)
        except Exception: return {"code": code}
    with ThreadPoolExecutor(max_workers=3) as pool: stocks = list(pool.map(fetch, codes))
    return summarize(stocks, target, mode)
