"""数据层（V2）：实时优先，离线样例兜底。

价格：腾讯行情 qt.gtimg.cn（免费、实时、最稳）
A股财务：AKShare 新浪年报（利润表/现金流量表/资产负债表，精确到最新 12-31 年报）
港股财务：AKShare stock_hk_financial_indicator_em（TTM 快照）+ 分红
无网络 / 接口失败时回退离线样例（data_source='sample'）。

所有数值计算在本地完成，AI 只做解读（符合 IDOS 防幻觉铁律）。
"""
import os
import math
import re
import logging
import datetime
import urllib.request
import urllib.parse
import urllib.error
import json
import time

logger = logging.getLogger("idos.data")

A_PARENT_EQUITY_LABELS = ("归属于母公司股东权益合计", "归属于母公司所有者权益合计",
                          "归属于母公司股东的权益", "归属于母公司的股东权益合计")


def _retry_market_read(read, label):
    """Retry transient read failures at most three times; never substitute data."""
    for attempt in range(1, 4):
        try:
            return read(), attempt
        except urllib.error.HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 3:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as exc:
            if attempt == 3:
                raise
        logger.info('%s retry %s/3', label, attempt + 1)
        time.sleep(.2 * attempt)

try:
    from config import DATA_MODE
except Exception:
    DATA_MODE = os.getenv("DATA_MODE", "auto")  # auto | live | sample

# 金融机构代码（DCF/DDM 不适用），用于模型选型提示
FINANCIAL_CODES = {
    "600036", "601318", "601398", "601166", "600000", "600016",
    "601628", "600030", "600837", "000001", "002142", "601169",
    "00939", "01398", "03988", "00998", "06818", "02318", "03968", "02628",
}
FINANCIAL_KW = ("银行", "保险", "证券", "信托", "期货", "租赁", "财富", "金控", "资管")


def normalize_code(raw: str):
    """返回 (code, market)。支持 600519 / SH600519 / 00700 / HK00700 / AAPL / AAPL.US 等格式。"""
    if raw is None:
        return None, None
    s = raw.strip().upper()
    market = None
    suffix=re.fullmatch(r'(.+)\.(SH|SZ|BJ|HK)',s)
    if suffix:
        s=suffix[1]
        market='HK' if suffix[2]=='HK' else 'A'
        if not s.isdigit() or (market=='A' and len(s)!=6) or (market=='HK' and len(s)>5):
            raise ValueError('证券代码与市场后缀不匹配')
    if market is None and re.fullmatch(r'[A-Z]{1,5}[.-][A-Z]',s):
        return s,'US'
    if s.startswith("SH"):
        market, s = "A", s[2:]
    elif s.startswith("SZ"):
        market, s = "A", s[2:]
    elif s.startswith("BJ"):
        market, s = "A", s[2:]
    elif s.startswith("HK"):
        market, s = "HK", s[2:]
    elif s.endswith(".US") or s.endswith("US"):
        market, s = "US", re.sub(r"\.?US$", "", s)
    if market is None:
        # 纯字母代码（如 AAPL / TSLA）视为美股
        if s.isalpha() and 1 <= len(s) <= 5:
            market = "US"
        elif len(s) >= 6:
            market = "A"
        elif len(s) <= 5:
            market = "HK"
    if market == "HK":
        code = s.zfill(5)
    elif market == "US":
        code = s  # 美股保留原始 ticker（大写）
    else:
        code = s.zfill(6)
    return code, market


def _to_float(x, default=None):
    if x is None:
        return default
    try:
        if isinstance(x, str):
            x = x.replace(",", "").replace("%", "").replace("--", "").strip()
            if x in ("", "-", "None"):
                return default
        value = float(x)
        return value if math.isfinite(value) else default
    except Exception:
        return default


def snapshot_availability(data):
    """Source availability, not a claim that every valuation input is complete."""
    if not isinstance(data, dict):
        return {'usable': False, 'quote': False, 'financials': False, 'financial_fields': []}
    def numeric(key):
        value = data.get(key)
        return not isinstance(value, bool) and _to_float(value) is not None
    price = _to_float(data.get('price'))
    quote = numeric('price') and price > 0
    fields = [key for key in ('shares', 'net_income', 'net_income_consolidated', 'revenue',
              'eps', 'eps_reported', 'equity', 'book_value_per_share', 'total_assets',
              'total_liab', 'cash', 'ocf', 'capex', 'fcf', 'fcff', 'fcff_estimate',
              'net_debt', 'ebitda', 'dps', 'roe', 'payout_ratio') if numeric(key)]
    if 'shares' in fields and _to_float(data['shares']) <= 0:
        fields.remove('shares')
    return {'usable': bool(quote or fields), 'quote': bool(quote),
            'financials': bool(fields), 'financial_fields': fields}


def _detect_reporting_currency(dividend_text: str):
    """根据年报分红方案文字推断港股财报记账货币（CNY/HKD）。"""
    if not dividend_text:
        return "HKD"
    s = str(dividend_text)
    has_rmb = "人民币" in s or "RMB" in s or "CNY" in s
    has_hkd = "港币" in s or "港元" in s or "HKD" in s
    if has_rmb and not has_hkd:
        return "CNY"
    if has_rmb and has_hkd:
        return "CNY"
    return "HKD"


# ----------------------------------------------------------------------------
# 1) 实时行情（腾讯 gtimg，A股 + 港股通用）
# ----------------------------------------------------------------------------
def _gtimg_raw(prefix_code: str):
    url = "http://qt.gtimg.cn/q=" + prefix_code
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return r.read().decode("gbk")


def _parse_gtimg(raw: str):
    """解析 v_xxx="1~名称~代码~现价~昨收~今开~..." 返回行情 dict。"""
    m = re.search(r'="(.*)"', raw)
    if not m:
        raise ValueError("无法解析行情返回")
    parts = m.group(1).split("~")
    name = parts[1]
    price = _to_float(parts[3])
    prev = _to_float(parts[4])
    openp = _to_float(parts[5])
    # 时间 + 涨跌 + 涨跌幅 + 高 + 低：定位时间戳
    ti = None
    for i, p in enumerate(parts):
        if re.match(r"\d{14}$", p) or re.match(r"\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}$", p):
            ti = i
            break
    change = change_pct = high = low = None
    if ti is not None:
        try:
            change = _to_float(parts[ti + 1])
            change_pct = _to_float(parts[ti + 2])
            high = _to_float(parts[ti + 3])
            low = _to_float(parts[ti + 4])
        except Exception:
            pass
    if price is None or prev is None:
        raise ValueError("行情关键字段缺失")
    if change is None:
        change = round(price - prev, 4)
    if change_pct is None:
        change_pct = round((price - prev) / prev * 100, 4) if prev else 0.0
    return {
        "name": name,
        "price": price,
        "prev_close": prev,
        "open": openp,
        "high": high,
        "low": low,
        "change": change,
        "change_pct": change_pct,
        "as_of": parts[ti] if ti is not None else "",
    }


def fetch_quote(code: str, market: str):
    """统一行情入口：A/HK 走腾讯 gtimg，US 走 fetch_us_quote（腾讯 us 前缀）。"""
    if market == "US":
        return fetch_us_quote(code)
    prefix = ("hk" if market == "HK" else _a_prefix(code)) + code
    def read():
        raw = _gtimg_raw(prefix)
        try:
            q = _parse_gtimg(raw)
        except IndexError as exc:
            raise ValueError('行情返回不完整') from exc
        if not snapshot_availability(q)['quote']:
            raise ValueError('行情未返回有效正报价')
        return q
    q, attempts = _retry_market_read(read, '行情 '+code)
    q['quote_fetch_attempts'] = attempts
    q["currency"] = "HKD" if market == "HK" else "CNY"
    return q


def _a_prefix(code: str):
    # 60/68 -> sh; 00/30 -> sz; 8/4 -> bj
    if code.startswith(("60", "68", "90")):
        return "sh"
    if code.startswith(("00", "30", "20")):
        return "sz"
    if code.startswith(("8", "4")):
        return "bj"
    return "sh"


# ----------------------------------------------------------------------------
# 2) A股基本面（新浪年报，精确到最新 12-31）
# ----------------------------------------------------------------------------
def _lazy_akshare():
    try:
        from provider_runtime import warmup
        warmup()
        import akshare as ak
        try:
            ak.set_timeout(10)
            ak.set_retry_times(2)
        except Exception:
            pass
        return ak
    except Exception as e:
        logger.warning("akshare import failed: %s", e)
        return None


def _col(df, *candidates):
    # 先精确匹配，防止“负债合计”命中“流动负债合计”。
    for c in candidates:
        if c in df.columns:
            return c
    for c in candidates:
        hit = [x for x in df.columns if c in str(x)]
        if len(hit) == 1:
            return hit[0]
    return None


def _annual_dates(df):
    if df is None or df.empty:
        return set()
    dates = df.iloc[:, 0].astype(str).str.replace(r"\D", "", regex=True).str[:8]
    return {d for d in dates if len(d) == 8 and d.endswith("1231")}


def _latest_annual(df, date_col):
    dates = df[date_col].astype(str).str.replace(r"\D", "", regex=True).str[:8]
    annual = df[dates.str.endswith("1231") & (dates.str.len() == 8)]
    if annual.empty:
        raise ValueError("缺少年度财报，不能用中报冒充全年数据")
    return annual.loc[dates.loc[annual.index].idxmax()]


def _gval(row, df, *cands):
    if row is None or df is None:
        return None
    for c in cands:
        col = _col(df, c)
        if col:
            value = _to_float(row[col])
            if value is not None:
                return value
    return None


def _a_share_table(code):
    """Same Eastmoney share-structure endpoint as AKShare, with an explicit timeout."""
    import pandas as pd
    suffix = {"sh": "SH", "sz": "SZ", "bj": "BJ"}[_a_prefix(code)]
    symbol = f'{code}.{suffix}'
    params = {'reportName':'RPT_F10_EH_EQUITY',
              'columns':'SECUCODE,SECURITY_CODE,END_DATE,TOTAL_SHARES',
              'filter':f'(SECUCODE="{symbol}")', 'pageNumber':'1', 'pageSize':'20',
              'sortTypes':'-1', 'sortColumns':'END_DATE', 'source':'HSF10', 'client':'PC'}
    url = 'https://datacenter.eastmoney.com/securities/api/data/v1/get?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'User-Agent':'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=8) as response:
        payload = json.loads(response.read().decode('utf-8'))
    result = payload.get('result') if isinstance(payload, dict) else None
    rows = result.get('data') if isinstance(result, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError('股本结构返回为空')
    if any(not isinstance(r, dict) or r.get('SECUCODE') != symbol or r.get('SECURITY_CODE') != code for r in rows):
        raise ValueError('股本结构证券身份不匹配')
    return pd.DataFrame([{'变更日期':r.get('END_DATE'), '总股本':r.get('TOTAL_SHARES')} for r in rows])


def fetch_a_share_count(code):
    """单位为股；只使用有效日期的最新记录，绝不以股本金额代替。"""
    def read():
        frame = _a_share_table(code).copy()
        if frame.empty or not {'变更日期', '总股本'} <= set(frame.columns):
            raise ValueError('股本结构缺少日期或总股本')
        def date(value):
            try:return datetime.date.fromisoformat(str(value)[:10])
            except ValueError:return None
        frame['_date'] = frame['变更日期'].map(date)
        frame = frame[frame['_date'].map(lambda d:d is not None and d <= datetime.date.today())]
        if frame.empty:
            raise ValueError('股本结构没有有效日期')
        latest = frame[frame['_date'] == frame['_date'].max()]
        values = [_to_float(v) if not isinstance(v, bool) else None for v in latest['总股本']]
        if any(v is None or v <= 0 or not v.is_integer() for v in values) or len(set(values)) != 1:
            raise ValueError('最新股数缺失、无效或同日记录冲突')
        return {'shares':values[0], 'shares_source':'东方财富股本结构（单位：股）',
                'shares_as_of':latest['_date'].iloc[0].isoformat()}
    result, attempts = _retry_market_read(read, '股数 '+code)
    result['shares_fetch_attempts'] = attempts
    return result


def fetch_a_fundamentals(code: str):
    ak = _lazy_akshare()
    if ak is None:
        return None
    pl = cf = bs = None
    try:
        pl = ak.stock_financial_report_sina(stock=code, symbol="利润表")
    except Exception as e:
        logger.warning("A 利润表 failed %s: %s", code, e)
    try:
        cf = ak.stock_financial_report_sina(stock=code, symbol="现金流量表")
    except Exception as e:
        logger.warning("A 现金流量表 failed %s: %s", code, e)
    try:
        bs = ak.stock_financial_report_sina(stock=code, symbol="资产负债表")
    except Exception as e:
        logger.warning("A 资产负债表 failed %s: %s", code, e)

    if pl is None and cf is None and bs is None:
        return None

    out = {}
    frames = [frame for frame in (pl, cf, bs) if frame is not None and not frame.empty]
    from raw_evidence import capture
    out['raw_reports']=capture(code,'AKShare / 新浪财报',{'利润表':pl,'现金流量表':cf,'资产负债表':bs})
    common = set.intersection(*[_annual_dates(frame) for frame in frames]) if frames else set()
    if not common:
        raise ValueError("三张财报没有共同年度，停止混用不同报告期")
    report_date = max(common)
    def annual_row(frame):
        if frame is None or frame.empty:
            return None
        dates = frame.iloc[:, 0].astype(str).str.replace(r"\D", "", regex=True).str[:8]
        return frame[dates == report_date].iloc[-1]
    p, c, b = (annual_row(frame) for frame in (pl, cf, bs))
    out.update(report_year=report_date[:4], report_date=report_date,
               financial_currency="CNY", financial_units="元", roe_unit="percent")
    net_income = _gval(p, pl, "归属于母公司所有者的净利润", "归属于母公司股东的净利润", "归属于母公司的净利润", "归母净利润")
    revenue = _gval(p, pl, "营业总收入", "营业收入", "已赚保费", "保费业务收入", "利息收入")
    cogs = _gval(p, pl, "营业成本", "营业总成本")
    eps = _gval(p, pl, "每股收益", "基本每股收益")
    share_capital = _gval(b, bs, "实收资本(或股本)", "股本", "实收资本")
    shares = None
    try:
        out.update(fetch_a_share_count(code))
        shares = out["shares"]
    except Exception as exc:
        logger.warning("A share count unavailable %s: %s", code, type(exc).__name__)
        out["data_warnings"] = ["股份数量未核实，不以股本金额代替股份数"]
    equity = _gval(b, bs, *A_PARENT_EQUITY_LABELS)
    total_assets = _gval(b, bs, "资产总计")
    total_liab = _gval(b, bs, "负债合计")
    cash = _gval(b, bs, "货币资金")
    ocf = _gval(c, cf, "经营活动产生的现金流量净额")
    capex = _gval(c, cf, "购建固定")
    fcf = (ocf - abs(capex)) if (ocf is not None and capex is not None) else None

    if shares and net_income and eps and net_income > 0 and eps > 0:
        eps_ratio = (net_income / shares) / eps
        if not 0.2 <= eps_ratio <= 5:
            shares = None
            out.pop("shares", None)
            out["data_warnings"] = ["股份数与披露 EPS 相差超过五倍，疑似单位或股本变动问题，停止每股 DCF 估值"]
    # 分红（最新年度）
    dps = None
    try:
        dv = ak.stock_dividend_cninfo(symbol=code)
        # 按财报所属年度汇总中期、季度及年度分红，不能只取最后一次派息。
        ann = dv[dv["报告时间"].astype(str).str.startswith(out["report_year"])]
        ann = ann.drop_duplicates(subset=["报告时间", "除权日", "派息比例"])
        amounts = [_to_float(value) for value in ann["派息比例"]]
        if amounts and all(value is not None for value in amounts):
            dps = sum(amounts) / 10.0  # 源字段为每 10 股派息金额。
            out["dividend_basis"] = out["report_year"] + " 财年已披露实施分红合计（含中期/季度）"
    except Exception as e:
        logger.warning("A dividend fetch failed %s: %s", code, e)

    out.update({
        "net_income": net_income,
        "net_income_consolidated": _gval(p, pl, "净利润"),
        "income_tax_expense": _gval(p, pl, "所得税费用"),
        "interest_expense": _gval(p, pl, "利息费用"),
        "pretax_profit": _gval(p, pl, "利润总额"),
        "eps_reported": eps,
        "share_capital_cny": share_capital,
        "ocf": ocf, "capex": abs(capex) if capex is not None else None,
        "cash": cash, "total_liab": total_liab,
        "revenue": revenue,
        "eps": eps,
        "shares": shares,
        "equity": equity,
        "total_assets": total_assets,
        "fcf": fcf,
        "dps": dps,
    })
    # Use the cash-flow supplement, not fixed asset balances, for period D&A.
    # FA_IR_DEPR may include investment-property depreciation (IR_DEPR).
    # Reconcile a total to its components rather than summing overlapping totals.
    try:
        extra = ak.stock_cash_flow_sheet_by_yearly_em(symbol=_a_prefix(code).upper()+code)
        dates = extra['REPORT_DATE'].astype(str).str.replace(r'\D', '', regex=True).str[:8]
        matched = extra[dates == report_date]
        if matched.empty:
            raise ValueError('现金流补充资料没有相同年度')
        out['raw_reports'] += capture(code, 'AKShare / 东方财富现金流补充资料', {'现金流补充资料': matched})
        row = matched.iloc[0]
        depreciation = _gval(row, extra, 'FA_IR_DEPR', 'OILGAS_BIOLOGY_DEPR')
        other_depreciation = _gval(row, extra, 'OILGAS_BIOLOGY_DEPR')
        if depreciation is not None and other_depreciation is not None and abs(depreciation-other_depreciation)>max(1,abs(depreciation)*.000001):
            investment_depreciation = _gval(row, extra, 'IR_DEPR')
            reconciled = (investment_depreciation is not None and investment_depreciation >= 0
                          and abs(depreciation-other_depreciation-investment_depreciation)<=max(1,abs(depreciation)*.000001))
            if reconciled:
                out['depreciation_reconciliation'] = {
                    'total': depreciation, 'fixed_assets_component': other_depreciation,
                    'investment_property_component': investment_depreciation,
                    'period': report_date,
                    'note': 'FA_IR_DEPR = OILGAS_BIOLOGY_DEPR + IR_DEPR；采用合计一次，不重复加总。接口内对账，非独立审计。'}
            else:
                depreciation=None
                out.setdefault('data_warnings',[]).append('折旧合计与分项无法对账，需查原文确认是否重叠，暂停自动相加')
        components = {'折旧（合计别名只取一次）': depreciation,
                      '无形资产摊销': _gval(row, extra, 'IA_AMORTIZE'),
                      '长期待摊费用摊销': _gval(row, extra, 'LPE_AMORTIZE'),
                      '使用权资产摊销': _gval(row, extra, 'USERIGHT_ASSET_AMORTIZE')}
        out['da_components'] = components
        # Missing lease amortization cannot silently become zero.
        if all(v is not None for v in components.values()):
            out['depreciation_amortization'] = sum(components.values())
        comparisons = []
        for field, original, alternate in [('合并净利润', out['net_income_consolidated'], _gval(row, extra, 'NETPROFIT')),
                                            ('经营现金流', ocf, _gval(row, extra, 'NETCASH_OPERATE'))]:
            diff = alternate-original if original is not None and alternate is not None else None
            comparisons.append({'field': field, 'primary': original, 'secondary': alternate, 'difference': diff,
                                'status': '接口一致，非独立审计' if diff is not None and abs(diff) <= max(1,abs(original)*.000001) else '待核对', 'period': report_date})
        out['cross_checks'] = comparisons
        out.update(inventory_decrease=_gval(row,extra,'INVENTORY_REDUCE'),
                   operating_receivables_decrease=_gval(row,extra,'OPERATE_RECE_REDUCE'),
                   operating_payables_increase=_gval(row,extra,'OPERATE_PAYABLE_ADD'))
        if any(r['status']=='待核对' for r in comparisons):
            out.pop('depreciation_amortization', None)
            out.setdefault('data_warnings', []).append('现金流补充资料与主表尚未对齐，暂停混源 EBITDA 推导')
    except Exception as exc:
        out.setdefault('data_warnings', []).append('折旧摊销补充资料未完成：'+type(exc).__name__)
    # Historical series uses the same three statements and actual annual dates.
    history = []
    for date in sorted(common, reverse=True)[:6]:
        def at(frame):
            if frame is None or frame.empty:return None
            ds=frame.iloc[:,0].astype(str).str.replace(r'\D','',regex=True).str[:8]
            matches=frame[ds==date]
            return None if matches.empty else matches.iloc[-1]
        hp,hc,hb=(at(f) for f in (pl,cf,bs))
        ho=_gval(hc,cf,'经营活动产生的现金流量净额');hx=_gval(hc,cf,'购建固定')
        history.append({'year':int(date[:4]),'report_date':date,'currency':'CNY','revenue':_gval(hp,pl,'营业总收入','营业收入'),
                        'net_income':_gval(hp,pl,'归属于母公司所有者的净利润','归属于母公司股东的净利润','归属于母公司的净利润'),
                        'ocf':ho,'capex':abs(hx) if hx is not None else None,'fcf':ho-abs(hx) if ho is not None and hx is not None else None,
                        'equity':_gval(hb,bs,*A_PARENT_EQUITY_LABELS)})
    out['history']=history
    from a_capital import extract, derive_bridges
    from a_disclosures import supplement as supplement_a_disclosures
    capital = extract(b, _to_float, report_date, 'AKShare / 新浪同年度合并资产负债表')
    out.update({k: v for k, v in capital.items() if k != 'field_provenance'})
    out.setdefault('field_provenance', {}).update(capital['field_provenance'])
    out['cashflow_derivation_method'] = 'a_financing_leases'
    out = supplement_a_disclosures(code, out)
    out = derive_bridges(out)
    from financial_derivation import derive
    out = derive(out)
    from overview_metrics import set_period_end_roe
    set_period_end_roe(out)
    if revenue and cogs and revenue > cogs:
        out["gross_margin"] = round((revenue - cogs) / revenue * 100, 2)
    if net_income and revenue:
        out["net_margin"] = round(net_income / revenue * 100, 2)
    if total_assets and total_liab is not None:
        out["debt_ratio"] = round(total_liab / total_assets * 100, 2)
    if shares and dps and net_income:
        out["payout_ratio"] = round(dps * shares / net_income, 4)
    # A股行业
    try:
        info = ak.stock_individual_info_em(symbol=code)
        if info is not None and len(info):
            row = info.set_index("item")
            for key in ["行业", "所属行业", "板块"]:
                if key in row.index:
                    sector = str(row.loc[key, "value"])
                    if sector and sector != "nan":
                        out["sector"] = sector
                        break
    except Exception as e:
        logger.warning("A sector fetch failed %s: %s", code, e)
    # 仅保留非 None 字段，便于上层按需兜底
    return {k: v for k, v in out.items() if v is not None}


# ----------------------------------------------------------------------------
# 3) 港股基本面（AKShare 港股年报 + TTM 指标 + 分红）
# ----------------------------------------------------------------------------
def _hk_report_item(df, names):
    """从 East Money 港股标准化年报中按 STD_ITEM_NAME 取最新报告期金额；优先精确匹配，再按名称长度优先（避免匹配到带括号的子项）。"""
    if df is None or df.empty:
        return None
    latest_date = df["REPORT_DATE"].max()
    latest = df[df["REPORT_DATE"] == latest_date]
    # 1) 精确匹配
    for name in names:
        mask = latest["STD_ITEM_NAME"].astype(str) == name
        if mask.any():
            return _to_float(latest.loc[mask, "AMOUNT"].iloc[0])
    # 2) 子串匹配，优先名称更短的（避免 "现金及等价物" 匹配到 "现金及等价物(非流动)"）
    for name in names:
        mask = latest["STD_ITEM_NAME"].astype(str).str.contains(name, na=False)
        if mask.any():
            matches = latest[mask].copy()
            matches["_len"] = matches["STD_ITEM_NAME"].astype(str).str.len()
            matches = matches.sort_values("_len")
            return _to_float(matches.iloc[0]["AMOUNT"])
    return None


def _hk_safe_pct(val, unit=None):
    """Normalize only an explicit unit, never infer it from magnitude or sign."""
    if isinstance(val, bool) or _to_float(val) is None:
        return None
    if unit == 'percent':return round(_to_float(val), 6)
    if unit == 'fraction':return round(_to_float(val) * 100, 6)
    return None


def fetch_hk_financial_history(code: str, years: int = 8):
    """港股多年年报序列（回测用）：每个年度报告期一行 {year, report_date, revenue,
    net_income, eps, roe, equity, total_assets, total_liab, fcf}。
    财报保留各年度原币；没有当时可用的汇率和披露时间证据时，不计算历史港币估值。"""
    ak = _lazy_akshare()
    if ak is None:
        return None
    try:
        pl = ak.stock_financial_hk_report_em(stock=code, symbol="利润表", indicator="年度")
        cf = ak.stock_financial_hk_report_em(stock=code, symbol="现金流量表", indicator="年度")
        bs = ak.stock_financial_hk_report_em(stock=code, symbol="资产负债表", indicator="年度")
    except Exception as e:
        logger.warning("HK history report fetch failed %s: %s", code, e)
        return None
    if pl is None or not len(pl):
        return None

    # 报告期去重（年度，按 REPORT_DATE 降序取最近 N 年）
    dates = sorted({str(d)[:10] for d in pl["REPORT_DATE"]}, reverse=True)
    dates = [d for d in dates if d[5:7] == "12"][:years]   # 只取年报期
    dates.sort()

    # Same-period metadata only. Dividends and present-day FX cannot establish
    # a historical statement's currency or historical exchange rate.
    report_rows=[]
    try:
        metadata=_dc_get({'reportName':'RPT_CUSTOM_HKSK_APPFN_CASHFLOW_SUMMARY',
            'columns':'SECUCODE,SECURITY_CODE,SECURITY_NAME_ABBR,START_DATE,REPORT_DATE,FISCAL_YEAR,CURRENCY,ACCOUNT_STANDARD,REPORT_TYPE','filter':f'(SECUCODE="{code}.HK")','source':'F10'},retries=1)
        report_rows=(metadata or [{}])[0].get('REPORT_LIST',[])
    except Exception:
        pass
    from valuation_currency import currency_code

    def _items(df, names, rdate):
        if df is None or not len(df):
            return None
        sub = df[df["REPORT_DATE"].astype(str).str.startswith(rdate)]
        if not len(sub):
            return None
        for name in names:
            m = sub["STD_ITEM_NAME"].astype(str) == name
            if m.any():
                return _to_float(sub.loc[m, "AMOUNT"].iloc[0])
        for name in names:
            m = sub["STD_ITEM_NAME"].astype(str).str.contains(name, na=False)
            if m.any():
                mm = sub[m].copy()
                mm["_len"] = mm["STD_ITEM_NAME"].astype(str).str.len()
                return _to_float(mm.sort_values("_len").iloc[0]["AMOUNT"])
        return None

    history = []
    for rd in dates:
        rev = _items(pl, ["营业额", "营业收入", "营业总收入"], rd)
        ni = _items(pl, ["股东应占溢利", "归母净利润", "净利润", "期内溢利"], rd)
        eps = _items(pl, ["每股基本盈利", "基本每股收益"], rd)
        eq = _items(bs, ["股东权益", "归母净资产", "所有者权益"], rd)
        ta = _items(bs, ["总资产"], rd)
        tl = _items(bs, ["总负债"], rd)
        ocf = _items(cf, ["经营业务现金净额", "经营活动产生的现金流量净额"], rd)
        capex = _items(cf, ["购建固定资产", "购买物业厂房及设备"], rd)
        fcf = (ocf - capex) if ocf is not None and capex is not None else None
        currencies={currency_code(r.get('CURRENCY')) for r in report_rows if str(r.get('REPORT_DATE',''))[:10]==rd}
        reporting_currency=next(iter(currencies)) if len(currencies)==1 and None not in currencies else 'UNKNOWN'
        roe = round(ni / eq * 100, 2) if (ni and eq) else None
        if ni is None:
            continue
        history.append({
            "year": rd[:4], "report_date": rd, "report": "年报",
            "financial_currency":reporting_currency,"valuation_currency":reporting_currency,"financial_units":"元",
            "revenue": rev, "net_income": ni, "eps": eps, "roe": roe,
            "equity": eq, "total_assets": ta, "total_liab": tl, "fcf": fcf,
        })
    if not history:
        return None

    # Do not fetch current shares or payout ratios for historical observations.
    return {
        "history": history,
        "reporting_currency": history[-1]["financial_currency"],
        "fx_note": "历史财报保留原币；缺少当时可用的可靠汇率时暂停跨币种回测，不用当前或固定近似汇率回填。",
    }


def _hk_dividend_summary(frame, fiscal_year, as_of=None):
    """Aggregate dated, paid regular events; preserve ambiguous/special events separately."""
    from valuation_currency import currency_code
    today = as_of or datetime.date.today()
    year = str(fiscal_year or '')
    result = {'fiscal_year': year, 'status': 'incomplete', 'amount': None,
              'currency': None, 'events': [], 'special_events': [], 'issues': []}
    if frame is None or frame.empty or not re.fullmatch(r'\d{4}', year):
        result['issues'].append('缺少同财年的分红记录，不能推断全年股息为零')
        return result
    def date_value(value):
        try:
            return datetime.date.fromisoformat(str(value)[:10])
        except (TypeError, ValueError):
            return None
    currency_pattern = r'人民币|港币|港元|美元|美金|港仙|美仙|RMB|CNY|HKD|USD|HK\$|US\$'
    def parse_cash(text):
        aliases = {'HK$': 'HKD', 'US$': 'USD', '港仙': 'HKD', '美仙': 'USD', '美金': 'USD'}
        tokens = re.findall(currency_pattern, text, flags=re.I)
        currencies = {currency_code(aliases.get(t.upper(), t)) for t in tokens}
        if len(currencies) != 1 or None in currencies:
            return None, None
        number = r'([\d,]+(?:\.\d+)?)'
        before = re.findall(r'每股(?:派息|派发|分派|派)?\s*(' + currency_pattern + r')\s*' + number + r'\s*(元|仙|分)?', text, flags=re.I)
        after = re.findall(r'每股(?:派息|派发|分派|派)?\s*' + number + r'\s*(' + currency_pattern + r')\s*(元|仙|分)?', text, flags=re.I)
        matches = [(c, n, u) for c, n, u in before] + [(c, n, u) for n, c, u in after]
        if len(matches) != 1:
            return None, None
        c, n, unit = matches[0]
        amount = _to_float(n)
        if amount is None or amount < 0:
            return None, None
        if c in ('港仙', '美仙') or unit in ('仙', '分'):
            amount /= 100
        return amount, next(iter(currencies))
    events = {}
    for row in frame.to_dict('records'):
        fiscal = re.fullmatch(r'(\d{4})(?:年|年度|财年)?', str(row.get('财政年度', '')).strip())
        if not fiscal or fiscal[1] != year:
            continue
        text = str(row.get('分红方案') or '')
        kind = str(row.get('分配类型') or '')
        paid, ex_date = date_value(row.get('发放日')), date_value(row.get('除净日'))
        announced = date_value(row.get('最新公告日期'))
        amount, currency = parse_cash(text)
        event = {'fiscal_year': year, 'type': kind, 'plan': text, 'amount': amount,
                 'currency': currency, 'paid_at': str(paid) if paid else None,
                 'ex_date': str(ex_date) if ex_date else None,
                 'announced_at': str(announced) if announced else None}
        # Same event may be re-published; conflicting undated revisions cannot be added.
        key = (kind, event['ex_date'], event['paid_at'])
        previous = events.get(key)
        if previous and (previous['amount'], previous['currency']) != (amount, currency):
            if not previous['announced_at'] or not announced or previous['announced_at'] == str(announced):
                result['issues'].append('同一分红事件存在无法判定先后的金额冲突')
            elif previous['announced_at'] > str(announced):
                continue
        elif previous and previous['announced_at'] and (not announced or previous['announced_at'] > str(announced)):
            continue
        events[key] = event
    regular = []
    for event in events.values():
        if '特别' in event['type'] + event['plan'] or '特殊' in event['type'] + event['plan']:
            result['special_events'].append(event)
            continue
        result['events'].append(event)
        paid = date_value(event['paid_at'])
        announced = date_value(event['announced_at'])
        if paid is None or paid > today or (announced and announced > today):
            result['issues'].append('同财年存在尚未实施或日期未核验的普通分红')
        elif event['amount'] is None or not event['currency']:
            result['issues'].append('同财年普通分红金额或币种未核验')
        else:
            regular.append(event)
    if not regular or not any(any(k in e['type'] for k in ('末期', '年度', '全年')) for e in regular):
        result['issues'].append('未确认该财年的末期/全年分红，不能将中期股息当全年')
    currencies = {e['currency'] for e in regular}
    if len(currencies) > 1:
        result['issues'].append('同财年普通分红币种不一致，未自动换汇合计')
    if regular and not result['issues']:
        result.update(status='available', amount=sum(e['amount'] for e in regular), currency=next(iter(currencies)))
    result['issues'] = list(dict.fromkeys(result['issues']))
    return result


def fetch_hk_fundamentals(code: str):
    ak = _lazy_akshare()
    if ak is None:
        return None
    out = {}

    # ---- A. 优先使用年度财报（最准确，含完整现金流量表） ----
    annual_ok = False
    try:
        pl = ak.stock_financial_hk_report_em(stock=code, symbol="利润表", indicator="年度")
        cf = ak.stock_financial_hk_report_em(stock=code, symbol="现金流量表", indicator="年度")
        bs = ak.stock_financial_hk_report_em(stock=code, symbol="资产负债表", indicator="年度")
        if pl is not None and len(pl) and cf is not None and len(cf):
            from raw_evidence import capture
            out['raw_reports']=capture(code,'AKShare / 东方财富港股年度财报',{'利润表':pl,'现金流量表':cf,'资产负债表':bs})
            common=set(pl['REPORT_DATE'].astype(str)) & set(cf['REPORT_DATE'].astype(str))
            if bs is not None and len(bs):common &= set(bs['REPORT_DATE'].astype(str))
            if not common:raise ValueError('港股三表没有共同年度，不能混期估值')
            selected=max(common)
            pl=pl[pl['REPORT_DATE'].astype(str)==selected]
            cf=cf[cf['REPORT_DATE'].astype(str)==selected]
            if bs is not None:bs=bs[bs['REPORT_DATE'].astype(str)==selected]
            report_date = selected[:10]
            report_year = report_date[:4]

            revenue = _hk_report_item(pl, ["营运收入", "营业总收入", "营业收入", "营业额"])
            net_income = _hk_report_item(pl, ["股东应占溢利", "本公司擁有人應佔溢利", "归母净利润", "归属于母公司股东的净利润", "净利润", "期内溢利"])
            eps = _hk_report_item(pl, ["每股基本盈利", "基本每股收益"])
            gross_profit = _hk_report_item(pl, ["毛利", "毛利率", "销售毛利"])

            ocf = _hk_report_item(cf, ["经营业务现金净额", "经营活动产生的现金流量净额", "经营活动所得现金净额", "经营产生现金"])
            from hk_financials import capital_expenditure
            capex = capital_expenditure(cf)
            fcf = (ocf - capex) if ocf is not None and capex is not None else None

            cash = _hk_report_item(bs, ["现金及等价物", "现金及现金等价物", "货币资金"])
            total_assets = _hk_report_item(bs, ["总资产", "资产总额", "资产总计"])
            total_liab = _hk_report_item(bs, ["总负债", "负债总额", "负债合计"])
            equity = _hk_report_item(bs, ["股东权益", "本公司擁有人應佔權益", "归属于母公司股东的权益", "所有者权益", "净资产"])

            out.update({
                "report_year": report_year,
                "report_date": report_date,
                "financial_units": "元",
                "revenue": revenue,
                "net_income": net_income,
                "eps": eps,
                "gross_profit": gross_profit,
                "ocf": ocf,
                "capex": capex,
                "fcf": fcf,
                "cash": cash,
                "total_assets": total_assets,
                "total_liab": total_liab,
                "equity": equity,
            })
            from hk_financials import components
            out.update(components(pl, cf, bs))
            # 毛利率（仅当毛利为金额且不大于营收时才可信，防止拿到的是比率字段）
            if gross_profit and revenue and 0 < gross_profit <= revenue:
                out["gross_margin"] = round(gross_profit / revenue * 100, 2)
            if net_income and revenue:
                out["net_margin"] = round(net_income / revenue * 100, 2)
            if total_liab is not None and total_assets:
                out["debt_ratio"] = round(total_liab / total_assets * 100, 2)
            annual_ok = True
    except Exception as e:
        logger.warning("HK annual report fetch failed %s: %s", code, e)

    # ---- B. TTM 指标补充 股本 / ROE / 派息率 / 股息 / 市值 等 ----
    try:
        ind = ak.stock_hk_financial_indicator_em(symbol=code)
        if ind is not None and len(ind):
            row = ind.iloc[0]
            get = lambda k: _to_float(row[_col(ind, k)]) if _col(ind, k) else None
            shares = get("已发行股本(股)")
            dps = get("每股股息TTM")
            def percent(key):
                column = _col(ind, key)
                if not column:return None
                raw = row[column]
                value = _hk_safe_pct(raw, 'percent' if '%' in str(column) or '％' in str(column) else None)
                if _to_float(raw) is not None and value is None:
                    out.setdefault('data_warnings', []).append(key+'单位未明确，未按数值大小猜测百分比')
                return value
            payout = percent("派息比率")
            roe = percent("股东权益回报率")
            ocf_ps = get("每股经营现金流")
            bvps = get("每股净资产")

            if shares and out.get("shares") is None:
                out["shares"] = shares
            if dps is not None and dps >= 0:
                column = _col(ind, '每股股息TTM') or ''
                ttm_currency = 'HKD' if any(unit in column for unit in ('港元', '港币')) else 'UNKNOWN'
                out.update(dps_ttm=dps, dps_ttm_currency=ttm_currency)
                if ttm_currency != 'UNKNOWN':
                    out.update(dps=dps, dps_currency=ttm_currency, dps_period='TTM',
                               dividend_basis='接口每股股息TTM（港元/股）；最近十二个月口径，特别股息是否包含需核验，不代表未来可持续股息')
                    out.setdefault('field_provenance', {})['dps'] = {
                        'source': '东方财富港股指标：' + column, 'kind': 'RETRIEVED_UNVERIFIED',
                        'observation_period': 'TTM', 'currency': ttm_currency, 'value': dps}
            if bvps:
                out["book_value_per_share"] = bvps
            if payout is not None and out.get("payout_ratio") is None:
                # payout_ratio 全系统统一为小数口径（0.2429 表示 24.29%），与 A 股/美股/回测一致
                out["payout_ratio"] = round(payout / 100.0, 6)
                out['payout_period'] = '接口指标，期间未单列'
                out.setdefault('field_provenance', {})['payout_ratio'] = {
                    'source':'东方财富港股指标：'+str(_col(ind, '派息比率')),
                    'kind':'RETRIEVED_UNVERIFIED', 'unit':'fraction',
                    'value':out['payout_ratio'], 'observation_period':out['payout_period']}
            if roe is not None and out.get("roe") is None:
                out["roe"] = roe
                out['roe_unit'] = 'percent'
                out['roe_period'] = '接口指标，期间未单列'
                out.setdefault('field_provenance', {})['roe'] = {
                    'source':'东方财富港股指标：'+str(_col(ind, '股东权益回报率')),
                    'kind':'RETRIEVED_UNVERIFIED', 'unit':'percent', 'value':roe,
                    'observation_period':out['roe_period']}
            if out.get('fcf') is None:
                out['fcf_note']='资本支出未完整取得时，不将经营现金流冒充自由现金流'
    except Exception as e:
        logger.warning("HK TTM indicator fetch failed %s: %s", code, e)

    # ---- C. 同财年普通分红汇总；最新单次派息不能替代全年/TTM ----
    try:
        dv = ak.stock_hk_dividend_payout_em(symbol=code)
        out['dividend_annual'] = _hk_dividend_summary(dv, out.get('report_year'))
    except Exception as e:
        logger.warning("HK dividend fetch failed: %s", e)

    # ---- D. 行业 ----
    try:
        prof = ak.stock_hk_company_profile_em(symbol=code)
        if prof is not None and len(prof) and "所属行业" in prof.columns:
            sector = str(prof["所属行业"].iloc[0])
            if sector and sector != "nan":
                out["sector"] = sector
    except Exception as e:
        logger.warning("HK company profile fetch failed %s: %s", code, e)

    # Dividend currency cannot establish the currency of financial statements.
    out['financial_currency']='UNKNOWN'
    out['valuation_currency']='UNKNOWN'
    out['currency_note']='接口三表未提供可靠币种标识；不从股息币种推断，不进行自动换汇。请以原始披露核验。'
    unknown_currency_note = out['currency_note']
    out.setdefault('data_warnings', []).append(unknown_currency_note)
    try:
        metadata=_dc_get({'reportName':'RPT_CUSTOM_HKSK_APPFN_CASHFLOW_SUMMARY','columns':'SECUCODE,SECURITY_CODE,SECURITY_NAME_ABBR,START_DATE,REPORT_DATE,FISCAL_YEAR,CURRENCY,ACCOUNT_STANDARD,REPORT_TYPE','filter':f'(SECUCODE="{code}.HK")','source':'F10'},retries=1)
        report_rows=(metadata or [{}])[0].get('REPORT_LIST',[])
        chosen=[r for r in report_rows if str(r.get('REPORT_DATE',''))[:10]==out.get('report_date')]
        currencies={str(r.get('CURRENCY','')) for r in chosen}
        mapping={'人民币':'CNY','人民币元':'CNY','港元':'HKD','港币':'HKD','美元':'USD','CNY':'CNY','HKD':'HKD','USD':'USD','RMB':'CNY'}
        if len(currencies)==1 and next(iter(currencies)) in mapping:
            ccy=mapping[next(iter(currencies))]
            out.update(financial_currency=ccy,valuation_currency=ccy,reporting_currency=ccy,currency_note='财报币种来自同报告期元数据，财报金额保留原币；估值展示另按已核验的汇率换算。')
            out['data_warnings']=[note for note in out['data_warnings'] if note != unknown_currency_note]
            out.setdefault('raw_reports',[]).extend(capture(code,'东方财富同报告期币种元数据',{'报告列表':chosen}))
    except Exception as exc:
        logger.warning('HK reporting currency metadata unavailable: %s',type(exc).__name__)
    annual = out.get('dividend_annual') or {}
    if annual.get('status') == 'available' and (annual['currency'] == out['financial_currency'] or out.get('dps') is None):
        out.update(dps=annual['amount'], dps_currency=annual['currency'], dps_period=annual['fiscal_year'],
                   dividend_basis=annual['fiscal_year'] + ' 财年已取得的普通分红实施记录合计（已去重，不含特别股息；完整性仍需原文核验）')
        out.setdefault('field_provenance', {})['dps'] = {
            'source': '东方财富港股分红派息记录', 'kind': 'DERIVED_UNVERIFIED',
            'observation_period': annual['fiscal_year'], 'currency': annual['currency'],
            'value': annual['amount'], 'events': annual['events']}
    if out.get('dps') is not None and out.get('dps_currency') != out['financial_currency']:
        out['dps_note'] = '股息按其原币单列；与财报币种不一致时，DDM需先核验年度口径和换汇。'
    # ---- F. 衍生字段 ----
    # Total liabilities include trade payables and cannot replace interest-bearing debt.
    out.setdefault('net_debt_note','净债务需有息负债与现金；总负债不得替代有息负债')
    from hk_disclosures import supplement as supplement_disclosure
    from financial_derivation import derive
    out = derive(supplement_disclosure(code, out))
    from overview_metrics import set_period_end_roe
    set_period_end_roe(out)
    return {k: v for k, v in out.items() if v is not None}


# ----------------------------------------------------------------------------
# 4) 汇总
# ----------------------------------------------------------------------------
def _detect_financial(name: str, code: str):
    if code in FINANCIAL_CODES:
        return True
    if name and any(k in name for k in FINANCIAL_KW):
        return True
    return False


# 4) 美股基本面（东方财富 push2 主力 + 腾讯 + yfinance + AKShare 兜底）
def _fetch_us_eastmoney_quote(code: str):
    """美股实时行情 + 部分财务字段（PE/市值），无 key、免费、实时。
    接口：push2.eastmoney.com/api/qt/stock/get?secid=105.{code}&invt=2&fltt=2
    字段：f43=现价 f44=高 f45=低 f46=开 f47=量 f48=额 f57=code f58=中文名
          f60=昨收 f86=时间戳 f116=总市值 f117=流通市值 f114=PE(动) f173=PE(TTM)
          f169=涨跌额 f170=涨跌幅% f171=振幅% f168=量比
    """
    import time
    for attempt in range(3):
        try:
            url = ("https://push2.eastmoney.com/api/qt/stock/get?"
                   "secid=105." + code.strip().upper() +
                   "&fields=f43,f44,f45,f46,f47,f48,f57,f58,f60,f86,f107,f116,f117,"
                   "f114,f152,f161,f162,f163,f164,f167,f168,f169,f170,f171,f173,f191,f192"
                   "&invt=2&fltt=2")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0",
                                                        "Referer": "https://quote.eastmoney.com/"})
            d = json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8", errors="ignore"))
            data = d.get("data") or {}
            if data and "f43" in data and data["f43"] not in (None, "-"):
                ts = data.get("f86")
                try:
                    as_of = datetime.datetime.fromtimestamp(int(ts)).isoformat() if ts else None
                except Exception:
                    as_of = None
                pe = _to_float(data.get("f173"))   # PE-TTM
                mcap = _to_float(data.get("f116"))  # 总市值（USD）
                return {
                    "price": float(data["f43"]),
                    "prev_close": _to_float(data.get("f60")),
                    "open": _to_float(data.get("f46")),
                    "high": _to_float(data.get("f44")),
                    "low": _to_float(data.get("f45")),
                    "volume": _to_float(data.get("f47")),
                    "turnover": _to_float(data.get("f48")),
                    "currency": "USD",
                    "as_of": as_of or datetime.date.today().isoformat(),
                    "name": data.get("f58") or code,
                    "pe_ttm": pe,          # 关键：行业带对照直接用
                    "mcap": mcap,          # 关键：用于 EPS 反推
                    "change": _to_float(data.get("f169")),
                    "change_pct": _to_float(data.get("f170")),
                    "amplitude_pct": _to_float(data.get("f171")),
                }
            # 限速/无数据：等一下重试
            if attempt < 2:
                time.sleep(0.5 * (attempt + 1))
        except Exception as e:
            logger.warning("us eastmoney quote failed %s (attempt %d): %s", code, attempt + 1, e)
            if attempt < 2:
                time.sleep(0.5 * (attempt + 1))
    return None


def _fetch_us_tencent_quote(code: str):
    """美股实时价（USD）。优先腾讯 qt.gtimg.cn?q=usNVDA（免费实时，沙箱内可用）。
    返回 {"price","prev_close","open","high","low","volume","turnover","currency",
          "mcap","as_of","name"}，失败返回 None。
    字段说明（实测）：v_usNVDA="200~中文名~ticker.OQ~现~昨~开~量~五档~...~时间~涨跌~涨跌幅~高~低~币种~额~市值(百万USD)~委比~PE动~?~PEttm~换手~52周高~52周低~英文名~ROE~..."
    关键索引：3=现 4=昨 5=开 6=量 30=时间 31=涨跌额 32=涨跌幅% 33=高 34=低 35=币 45=总市值(百万USD) 39/41=PE
    """
    try:
        url = "http://qt.gtimg.cn/q=us" + code.strip().upper()
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"})
        raw = urllib.request.urlopen(req, timeout=8).read().decode("gbk", errors="ignore")
        m = re.search(r'="([^"]+)"', raw)
        if not m:
            return None
        parts = m.group(1).split("~")
        if len(parts) < 35 or parts[0] != "200":
            return None
        price = _to_float(parts[3])
        if price is None or price <= 0:
            return None
        # 定位时间戳（格式 2026-09-08 16:00:02）
        as_of = None
        for i, p in enumerate(parts):
            if re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", p):
                as_of = p
                break
        if not as_of:
            as_of = datetime.date.today().isoformat()
        # 腾讯美股 parts[45] = 总市值（百万美元）；如 46149.7 = 4.6T USD
        mcap = _to_float(parts[45]) if len(parts) > 45 else None
        if mcap:
            mcap = mcap * 1e8  # 亿 USD → USD 原始单位（腾讯 parts[45]=14540.65 亿 = 1.45T USD）
        # PE(动)/PE(TTM) 在 parts[39]/parts[41]，但部分股票异常，宁可不用
        return {
            "price": float(price),
            "prev_close": _to_float(parts[4]),
            "open": _to_float(parts[5]),
            "high": _to_float(parts[33]) if len(parts) > 33 else None,
            "low": _to_float(parts[34]) if len(parts) > 34 else None,
            "volume": _to_float(parts[6]),
            "turnover": _to_float(parts[36]) if len(parts) > 36 else None,
            "currency": parts[35] if len(parts) > 35 and parts[35] else "USD",
            "as_of": as_of,
            "name": parts[1] or code,
            "mcap": mcap,  # 兜底市值（百万美元 → USD）
            "change": _to_float(parts[31]) if len(parts) > 31 else None,
            "change_pct": _to_float(parts[32]) if len(parts) > 32 else None,
        }
    except Exception as e:
        logger.warning("us tencent quote failed %s: %s", code, e)
        return None


def fetch_us_quote(code: str):
    """美股实时价（USD）。主路径：东方财富 push2（免费实时，含 PE/市值/涨跌）。"""
    q = _fetch_us_eastmoney_quote(code)
    if q:
        return q
    q = _fetch_us_tencent_quote(code)
    if q:
        return q
    # 兜底：yfinance
    try:
        import yfinance as yf
        t = yf.Ticker(code)
        price = None
        mcap = None
        try:
            price = float(t.fast_info["last_price"])
        except Exception:
            price = None
        if price is None:
            info = t.info or {}
            price = info.get("regularMarketPrice") or info.get("currentPrice")
            mcap = info.get("marketCap")
        if price:
            return {"price": float(price), "currency": "USD",
                    "as_of": datetime.date.today().isoformat(),
                    "name": (t.info or {}).get("shortName") or code,
                    "mcap": float(mcap) if mcap else None}
    except Exception as e:
        logger.warning("us yfinance quote failed %s: %s", code, e)
    try:
        import akshare as ak
        df = ak.stock_us_spot_em()
        row = df[df["代码"].astype(str).str.upper() == code.upper()]
        if len(row):
            r = row.iloc[0]
            return {"price": float(r["最新价"]), "currency": "USD",
                    "as_of": datetime.date.today().isoformat(), "name": r.get("名称", code)}
    except Exception as e:
        logger.warning("us akshare quote failed %s: %s", code, e)
    return None


# 4b) 美股财报（东方财富 USF10 数据中心：年报主要指标 + 现金流量表 + 资产负债表，免费无 key）
# 接口已实测：NVDA FY2025 营收 215.9B / 净利 120B / FCF≈96.7B 与真实财报一致
_DC_BASE = "https://datacenter.eastmoney.com/securities/api/data/v1/get"


def _dc_get(params, retries=2):
    """东方财富数据中心通用 GET（带重试），返回行列表；失败返回 None，成功但空返回 []。"""
    full = {"source": "SECURITIES", "client": "PC"}
    full.update(params)
    last_err = None
    for i in range(max(1, retries)):
        try:
            url = _DC_BASE + "?" + urllib.parse.urlencode(full)
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://emweb.securities.eastmoney.com/"})
            d = json.loads(urllib.request.urlopen(req, timeout=12).read().decode("utf-8", errors="ignore"))
            return (d.get("result") or {}).get("data") or []
        except Exception as e:
            last_err = e
            time.sleep(0.8 * (i + 1))
    logger.warning("datacenter get failed (%s): %s", full.get("reportName"), last_err)
    return None


def _fetch_us_secucode(code):
    """查美股 SECUCODE（如 NVDA → NVDA.O）+ 所属行业。"""
    rows = _dc_get({
        "reportName": "RPT_USF10_INFO_ORGPROFILE",
        "columns": "SECUCODE,SECURITY_CODE,ORG_CODE,SECURITY_INNER_CODE,ORG_EN_ABBR,BELONG_INDUSTRY",
        "filter": '(SECURITY_CODE="%s")' % code.strip().upper(),
        "pageNumber": 1, "pageSize": 5,
    })
    if not rows:
        return None
    r = rows[0]
    return {"secucode": r.get("SECUCODE"), "org_code": r.get("ORG_CODE"),
            "name": r.get("ORG_EN_ABBR") or code, "industry": r.get("BELONG_INDUSTRY")}


def fetch_us_financials(code, years=6):
    """美股年报财报（东方财富 USF10）：真实三大报表，可支撑 DCF/DDM。
    返回最新年报标准化字段 + history 多年序列（供历史回测），失败返回 None。
    注意：roe 以百分比存储，payout_ratio 以分数存储（与 A/港股口径一致）。"""
    info = _fetch_us_secucode(code)
    if not info or not info.get("secucode"):
        return None
    sc = info["secucode"]
    # 1) 年报主要指标（多年，REPORT_DATE 倒序）
    main_rows = _dc_get({
        "reportName": "RPT_USF10_FN_GMAININDICATOR",
        "columns": "USF10_FN_GMAININDICATOR",
        "filter": '(SECUCODE="%s")(DATE_TYPE_CODE="001")' % sc,
        "sortTypes": -1, "sortColumns": "REPORT_DATE",
        "pageNumber": 1, "pageSize": max(4, years),
    })
    if not main_rows:
        return None
    latest = main_rows[0]
    report = latest.get("REPORT_TYPE") or ""
    report_date = str(latest.get('REPORT_DATE') or '')[:10]
    # 2) 现金流量表（最新年报）：OCF/资本开支/股利/回购
    cf = {}
    cf_rows = []
    if report:
        cf_rows = _dc_get({
            "reportName": "RPT_USSK_FN_CASHFLOW",
            "columns": "SECUCODE,REPORT_DATE,REPORT_TYPE,REPORT,STD_ITEM_CODE,AMOUNT,ITEM_NAME",
            "filter": '(SECUCODE="%s")(REPORT="%s")' % (sc, report),
            "sortTypes": "1,-1", "sortColumns": "STD_ITEM_CODE,REPORT_DATE",
            "pageNumber": 1, "pageSize": 400,
        })
        for r in cf_rows or []:
            if str(r.get("REPORT_DATE") or "")[:10] != report_date:continue
            cf[r.get("STD_ITEM_CODE")] = _to_float(r.get("AMOUNT"))
    ocf = cf.get("003999")          # 经营现金流净额
    capex = cf.get("005002")        # 购买固定资产（负数）
    fcf = (ocf + capex) if (ocf is not None and capex is not None) else None
    div_paid = cf.get("007005")     # 股息支付（负数）
    buyback = cf.get("007002")      # 回购（负数）
    # 3) 资产负债表（最新年报）：现金/债务/权益
    bs_rows = []
    bs = {}
    if report:
        bs_rows = _dc_get({
            "reportName": "RPT_USF10_FN_BALANCE",
            "columns": "SECUCODE,REPORT_DATE,REPORT_TYPE,REPORT,STD_ITEM_CODE,AMOUNT,ITEM_NAME",
            "filter": '(SECUCODE="%s")(REPORT="%s")' % (sc, report),
            "sortTypes": "1,-1", "sortColumns": "STD_ITEM_CODE,REPORT_DATE",
            "pageNumber": 1, "pageSize": 400,
        }) or []
        for r in bs_rows:
            if str(r.get("REPORT_DATE") or "")[:10] != report_date:continue
            bs[r.get("STD_ITEM_CODE")] = _to_float(r.get("AMOUNT"))
    cash = bs.get("004001001")
    debt_short = bs.get('004007007')
    debt_long = bs.get('004009005')
    notes_payable = bs.get('004007003')
    equity_bv = bs.get("004013999") or bs.get("004017999")
    debt_total = sum(abs(v) for v in (debt_short,debt_long,notes_payable)) if all(v is not None for v in (debt_short,debt_long,notes_payable)) else None
    net_debt = (debt_total - cash) if cash is not None and debt_total is not None else None
    # Profit statement is required: a headline FCF alone cannot support FCFF.
    pl_rows = _dc_get({'reportName':'RPT_USF10_FN_INCOME','columns':'ALL',
        'filter':'(SECUCODE="%s")(REPORT="%s")' % (sc, report),
        'pageNumber':1,'pageSize':400}) if report else []
    pl = {r.get('STD_ITEM_CODE'):_to_float(r.get('AMOUNT')) for r in pl_rows or []
          if str(r.get('REPORT_DATE') or '')[:10]==report_date}
    # Discard rows from any other fiscal period before deriving values.
    cf = {r.get('STD_ITEM_CODE'):_to_float(r.get('AMOUNT')) for r in cf_rows or []
          if str(r.get('REPORT_DATE') or '')[:10]==report_date}
    # 4) 标准化字段
    rev = _to_float(latest.get("OPERATE_INCOME"))
    ni = _to_float(latest.get("PARENT_HOLDER_NETPROFIT"))
    eps = _to_float(latest.get("BASIC_EPS"))
    roe = _to_float(latest.get("ROE_AVG"))          # 百分比
    shares = None  # NI/EPS is weighted-average shares, not current outstanding shares.
    dps = None
    payout = (abs(div_paid) / ni) if (div_paid is not None and ni and ni>0) else None
    from valuation_currency import currency_code
    report_currency = currency_code(latest.get('CURRENCY') or latest.get('CURRENCY_CODE')) or 'UNKNOWN'
    res = {
        "name": latest.get("SECURITY_NAME_ABBR") or info.get("name") or code,
        "sector": info.get("industry") or "—",
        "price": None,   # 由调用方用实时行情覆盖
        "shares": shares,
        "fcf": fcf, "dps": dps,
        "net_income": ni, "revenue": rev,
        "roe": roe, "payout_ratio": payout,
        "equity": equity_bv,
        "net_debt": net_debt,
        "net_debt_note":'东方财富标准项目：短期债务+长期负债+流动应付票据−现金；需核对票据性质与租赁范围。缺少项目不视为零。',
        "pe_ttm": None, "mcap": None,
        "buyback_amount": abs(buyback) if buyback else 0.0,
        "gross_margin": _to_float(latest.get("GROSS_PROFIT_RATIO")),
        "net_margin": _to_float(latest.get("NET_PROFIT_RATIO")),
        "report_year": '财年截止 '+report_date,
        "provider_report_label": latest.get("REPORT_DATA_TYPE") or report,
        "report_date": str(latest.get('REPORT_DATE') or '')[:10],
        "ocf":ocf,"capex":abs(capex) if capex is not None else None,
        "financial_currency": report_currency,
        "financial_units": "元",
        "as_of": None, "currency": "USD",
        "history": [
            {"year": (r.get("REPORT_DATE") or "")[:4],
             "report": r.get("REPORT_TYPE"),
             "report_date": (r.get("REPORT_DATE") or "")[:10],   # 财报期末日（如 2026-01-25）
             "notice_date": (r.get("NOTICE_DATE") or "")[:10],
             "revenue": _to_float(r.get("OPERATE_INCOME")),
             "net_income": _to_float(r.get("PARENT_HOLDER_NETPROFIT")),
             "eps": _to_float(r.get("BASIC_EPS")),
             "roe": _to_float(r.get("ROE_AVG")),
             "revenue_yoy": _to_float(r.get("OPERATE_INCOME_YOY")),
             "net_income_yoy": _to_float(r.get("PARENT_HOLDER_NETPROFIT_YOY")),
             } for r in main_rows
        ],
    }
    res.update(operating_ebit=pl.get('004009999'),pretax_profit=pl.get('004011999'),
        income_tax_expense=pl.get('004013001'),net_income_consolidated=pl.get('004013999'),
        depreciation_amortization=cf.get('001002'),stock_compensation=cf.get('001003'))
    from raw_evidence import capture
    res['raw_reports']=capture(code,'东方财富 USF10',{'主要财务指标':main_rows,'利润表':pl_rows,'现金流量表':cf_rows,'资产负债表':bs_rows})
    res["is_financial"] = bool(any(
        k in (info.get("industry") or "") for k in ("银行", "保险", "证券", "金融", "信贷")))
    return res


def fetch_us_fundamentals(code: str):
    """美股基本面。主源：东方财富 USF10 真实年报（支撑 DCF/DDM）+ 实时行情覆盖价格；
    yfinance / AKShare 仅兜底。roe 百分比，payout_ratio 分数。"""
    em_q = _fetch_us_eastmoney_quote(code)
    tq = _fetch_us_tencent_quote(code) if not (em_q and em_q.get("price")) else None
    best_q = em_q or tq
    fin = fetch_us_financials(code)
    from us_disclosures import supplement as supplement_sec
    fin = supplement_sec(fin or {}, code)
    if fin.get('report_date'):
        if best_q and best_q.get("price"):
            fin["price"] = best_q["price"]
            fin["as_of"] = best_q.get("as_of")
            fin['mcap']=best_q.get('mcap')
        if em_q:
            fin["pe_ttm"] = fin.get("pe_ttm") or em_q.get("pe_ttm")
            fin["mcap"] = fin.get("mcap") or em_q.get("mcap")
            fin["change_pct"] = em_q.get("change_pct")
        if not fin.get("name") or fin["name"] == code:
            fin["name"] = (best_q or {}).get("name") or fin.get("name") or code
        # A current market-cap/price ratio is not necessarily the same share class
        # as the annual ordinary shares (notably ADRs and multi-class issuers).
        reported_shares = _to_float(fin.get('shares'))
        if reported_shares is not None and reported_shares > 0:
            fin['shares_reported'] = fin['shares']
            fin['shares_reported_as_of'] = fin.get('shares_as_of') or fin.get('report_date')
            provenance = dict(fin.get('field_provenance') or {})
            if 'shares' in provenance:
                provenance['shares_reported'] = dict(provenance['shares'])
            fin['field_provenance'] = provenance
        if best_q:
            from valuation_currency import currency_code
            quote_ccy = currency_code(best_q.get('currency'))
            cap_ccy = currency_code(best_q.get('mcap_currency', best_q.get('currency')))
            quote_cap, quote_price = _to_float(best_q.get('mcap')), _to_float(best_q.get('price'))
            if quote_cap and quote_cap > 0 and quote_price and quote_price > 0 and quote_ccy and cap_ccy == quote_ccy:
                fin['shares_quote_candidate'] = {
                    'value': quote_cap / quote_price, 'formula': '同次行情总市值 ÷ 股价',
                    'market_cap': quote_cap, 'price': quote_price, 'currency': quote_ccy,
                    'observed_at': best_q.get('as_of'), 'status': 'unverified_not_selected',
                    'source': '东方财富行情' if best_q is em_q else '腾讯行情',
                    'note': '股份类别、ADR比例及总市值覆盖范围未核验，未替换财报股数，也未用于估值。'}
        fin['shares_note'] = '优先保留已取得的财报期末股数及其证据；未核验行情股份类别时，不用市值/价格覆盖或填补。'
        fin['valuation_currency'] = fin.get('financial_currency') or 'UNKNOWN'
        from financial_derivation import derive
        return derive(fin)
    # ---- 兜底 1：yfinance ----
    # ---- 兜底 1：yfinance ----
    em_pe = em_q.get("pe_ttm") if em_q else None
    em_mcap = em_q.get("mcap") if em_q else None
    try:
        import yfinance as yf
        t = yf.Ticker(code)
        info = t.info or {}
        if not info:
            return None
        shares = info.get("sharesOutstanding")
        price = info.get("regularMarketPrice")
        if price is None and hasattr(t, "fast_info"):
            try:
                price = float(t.fast_info["last_price"])
            except Exception:
                price = None
        # 关键：用东方财富实时价覆盖 yfinance 延迟价（解决 TSLA 价不对的问题）
        if em_q and em_q.get("price"):
            price = em_q["price"]
        from valuation_currency import currency_code
        financial_currency = currency_code(info.get('financialCurrency')) or 'UNKNOWN'
        quote_currency = currency_code(info.get('currency')) or 'USD'
        fcf = info.get("freeCashflow")
        dps = info.get("dividendRate")
        ni = info.get("netIncomeToCommon")
        rev = info.get("totalRevenue")
        roe_f = info.get("returnOnEquity")  # 分数
        bv = info.get("bookValue")
        equity = float(bv) * float(shares) if (bv and shares) else None
        td = info.get("totalDebt"); tc = info.get("totalCash")
        net_debt = (float(td) - float(tc)) if (td is not None and tc is not None) else None
        payout = None
        if dps and ni and shares and financial_currency == quote_currency:
            payout = float(dps) * float(shares) / float(ni)
        elif info.get("payoutRatio"):
            payout = info.get("payoutRatio")
        sector = info.get("sector") or info.get("industry") or "—"
        # 净利润兜底：若 yfinance 没拿到 NI 而东方财富有 PE/市值，则 NI ≈ mcap/PE
        # Market cap / PE is not an independently reported net income.
        res = {
            "name": info.get("longName") or info.get("shortName") or (em_q or {}).get("name") or code,
            "sector": sector,
            "price": float(price) if price else None,
            "shares": float(shares) if shares else None,
            "fcf": float(fcf) if fcf else None,
            "dps": float(dps) if dps is not None else None,
            "net_income": float(ni) if ni else None,
            "revenue": float(rev) if rev else None,
            "roe": round(float(roe_f) * 100, 2) if roe_f else None,  # → 百分比
            "payout_ratio": float(payout) if payout is not None else None,
            "equity": float(equity) if equity else None,
            "pe_ttm": em_pe,    # 东方财富 PE-TTM，行业带对照直接用
            "mcap": em_mcap,    # 总市值
            "net_debt": net_debt,
            "report_year": "最近财年(TTM)",
            "as_of": (em_q.get("as_of") if em_q else None) or datetime.date.today().isoformat(),
            "currency": quote_currency,
            "financial_currency": financial_currency,
            "financial_units": "元",
            "valuation_currency": financial_currency,
            "dps_currency": quote_currency,
            "currency_note": "保留财报原币与报价币种；未自动换汇，币种不同不能直接比较。",
        }
        res["is_financial"] = bool(sector and any(
            k in sector for k in ("Financial", "Insurance", "Bank", "Banking", "Credit")))
        return res
    except Exception as e:
        logger.warning("us yfinance fundamentals failed %s: %s", code, e)
    # AKShare 兜底（估值概览）+ 东方财富/腾讯实时价+市值覆盖
    try:
        import akshare as ak
        val = ak.stock_us_valuation_baidu(symbol=code)
        if isinstance(val, dict) and val.get("code") == 0 and val.get("d"):
            d = val["d"]
            em_q2 = _fetch_us_eastmoney_quote(code)
            tq2 = _fetch_us_tencent_quote(code) if not em_q2 else None
            best = em_q2 or tq2
            price = (best.get("price") if best else None) or _to_float(d.get("newPrice"))
            mcap = (em_q2.get("mcap") if em_q2 else None) or (tq2.get("mcap") if tq2 else None)
            pe_ttm = (em_q2.get("pe_ttm") if em_q2 else None)
            return {
                "name": (best.get("name") if best else None) or code, "sector": "—",
                "price": price,
                "shares": None, "fcf": None, "dps": None,
                "net_income": None, "revenue": None, "roe": None,
                "payout_ratio": None, "equity": None, "net_debt": None,
                "pe_ttm": pe_ttm, "mcap": mcap,
                "report_year": "最近财年(TTM)",
                "as_of": (best.get("as_of") if best else None) or datetime.date.today().isoformat(),
                "currency": "USD",
            }
    except Exception as e:
        logger.warning("us akshare fundamentals failed %s: %s", code, e)
    # 最终兜底：东方财富（或腾讯）实时价 + PE/市值
    em_q3 = _fetch_us_eastmoney_quote(code)
    tq3 = _fetch_us_tencent_quote(code) if not em_q3 else None
    best3 = em_q3 or tq3
    if best3:
        pe = best3.get("pe_ttm"); mcap = best3.get("mcap")
        ni = None  # A valuation multiple cannot independently verify reported earnings.
        return {
            "name": best3.get("name") or code, "sector": "—",
            "price": best3.get("price"),
            "shares": None, "fcf": None, "dps": None,
            "net_income": ni, "revenue": None,
            "roe": None, "payout_ratio": None, "equity": None,
            "net_debt": None, "pe_ttm": pe, "mcap": mcap,
            "report_year": "最近财年(TTM)",
            "as_of": best3.get("as_of") or datetime.date.today().isoformat(),
            "currency": "USD",
        }
    return None


# 行业兜底映射：AKShare 行业接口失败/字段缺失时，保证行业护照仍可识别常见标的
SECTOR_FALLBACK = {
    "600519": "白酒/消费", "000858": "白酒/消费", "000568": "白酒/消费", "603369": "白酒/消费",
    "00700": "互联网/平台", "09999": "互联网/平台", "03690": "互联网/平台", "09618": "互联网/平台",
    "600036": "银行", "601398": "银行", "601288": "银行", "03988": "银行",
    "601318": "保险", "601628": "保险", "02318": "保险",
    "300750": "新能源/电池", "002594": "汽车/新能源", "601127": "汽车/新能源",
    "600460": "半导体/科技", "688981": "半导体/科技", "002049": "半导体/科技", "00981": "半导体/科技",
    "600585": "能源/石油", "601088": "能源/石油", "00857": "能源/石油",
    "601816": "公用事业/铁路", "600900": "公用事业/铁路",
    "600276": "医药", "01801": "医药", "603259": "医药",
    "AAPL": "半导体/科技", "MSFT": "软件/云计算", "NVDA": "半导体/科技", "GOOGL": "互联网/平台",
    "AMZN": "互联网/平台", "META": "互联网/平台", "TSLA": "汽车/新能源", "JPM": "银行", "BRK-B": "保险",
}

# 行业强制覆盖：官方 GICS 分类与真实商业模式不符时，按真实业务重标（用户实测反馈）
# 例：泡泡玛特港股官方标注"家庭电器及用品"，实际为潮玩/盲盒/Z世代消费
SECTOR_OVERRIDE = {
    "00700": "互联网/平台",      # 社交、游戏、广告及金融科技平台，不能只套软件订阅框架
    "09992": "潮玩/盲盒/Z世代",   # 泡泡玛特（GICS 误标"家庭电器及用品"）
    "00325": "潮玩/盲盒/Z世代",   # 布鲁可（积木潮玩）
    "01024": "互联网/平台",      # 快手；https://ir.kuaishou.com/zh-hans/investor-resources/investor-faqs
}


def get_stock_data(raw_code: str, upload_text: str = None, force_mode: str = None):
    """返回标准化股票数据 dict。实时优先（价格与基本面独立容错），回退样例。"""
    code, market = normalize_code(raw_code)
    if code is None:
        raise ValueError("无法识别股票代码: %s" % raw_code)

    from sample_data import get_sample
    sample = get_sample(code)

    mode = force_mode or DATA_MODE
    if mode not in ("auto", "live", "sample"):
        raise ValueError("数据模式必须为 auto、live 或 sample")
    notes = []
    data = None
    live_price = False

    if mode != "sample":
        # 价格与基本面分开抓取：任一步失败都不影响另一步
        quote = None
        try:
            quote = fetch_quote(code, market)
            live_price = snapshot_availability(quote)['quote']
            if not live_price:
                notes.append('实时行情未返回有效价格')
        except Exception as e:
            logger.warning("live quote failed %s: %s", code, e)
            notes.append("实时行情获取失败: %s" % str(e)[:60])

        fund = None
        if mode != 'sample':
            try:
                if market == "A":
                    fund = fetch_a_fundamentals(code)
                elif market == "HK":
                    fund = fetch_hk_fundamentals(code)
                else:  # US
                    fund = fetch_us_fundamentals(code)
            except Exception as e:
                logger.warning("live fundamentals failed %s: %s", code, e)
                notes.append("基本面拉取部分失败: %s" % str(e)[:60])

        candidate = dict(quote) if isinstance(quote, dict) else {}
        if isinstance(fund, dict):
            candidate.update({k: v for k, v in fund.items() if v is not None})
        if live_price:
            candidate.update(price=quote['price'], as_of=quote.get('as_of'))
        availability = snapshot_availability(candidate)
        if availability['usable']:
            # 真实价 + 真实基本面；缺失字段不回退假样例（保持数据诚实）
            data = candidate
            data["data_source"] = "live"
            data['data_status'] = 'available' if availability['quote'] and availability['financials'] else 'partial'
            data['data_availability'] = availability
            data["market"] = market
            data["currency"] = quote.get('currency') if live_price and quote.get('currency') else data.get('currency') or ('CNY' if market=='A' else 'HKD' if market=='HK' else 'USD')
            if not availability['quote']:
                data['price'] = None
            notes.append("实时价截至 %s" % (data.get("as_of") or "时点未知") if availability['quote'] else '行情缺失，保留实际取得的财务数据；不能计算相对现价指标')
            if fund and fund.get("report_year"):
                notes.append("%s 年报/财报" % fund["report_year"])
            if fund and fund.get("currency_note"):
                notes.append(fund["currency_note"])
            if not availability['financials']:
                notes.append("仅获实时价，基本面暂缺")

    if data is None:
        if mode == "live":
            raise ValueError("实时行情与有效财务数据均未取得，live 模式不使用离线样例")
        if sample is None:
            raise ValueError("无可用数据（既无网络也无样例）：%s" % code)
        data = dict(sample)
        data["data_source"] = "sample"
        data['data_status'] = 'sample'
        notes.append("离线样例数据（非实时）")

    data["code"] = code
    data["market"] = market or data.get("market", "A")
    data.setdefault("currency", "CNY" if data["market"] == "A" else "HKD")
    if data['market']=='HK' and data.get('data_source')=='live':
        from hk_fx import fetch as fetch_verified_fx
        data['valuation_fx']=fetch_verified_fx()
    data["name"] = data.get("name") or ""
    # 行业兜底：实时接口没给 sector 时，先借用同名样例的行业，再用内置映射
    if not data.get("sector") or data.get("sector") in ("—", "nan", "None"):
        if sample and sample.get("sector"):
            data["sector"] = sample["sector"]
        elif code in SECTOR_FALLBACK:
            data["sector"] = SECTOR_FALLBACK[code]
    # 行业强制覆盖：GICS 官方分类与真实商业模式不符时，以真实业务为准
    if code in SECTOR_OVERRIDE:
        if data.get("sector") and data["sector"] != SECTOR_OVERRIDE[code]:
            data["sector_original"] = data["sector"]   # 保留原始官方标注供查证
            data['sector_note']=f"接口分类为'{data['sector']}'；研究框架按主要业务采用'{SECTOR_OVERRIDE[code]}'，不代表全部业务同质。"
            notes.append(data['sector_note'])
        data["sector"] = SECTOR_OVERRIDE[code]
    data.setdefault("is_financial", _detect_financial(data.get("name", ""), code))
    data.setdefault("payout_ratio", None)
    data.setdefault("roe", None)
    data.setdefault("net_debt", None)
    if data.get("is_financial"):
        data["fcf"] = None  # 金融机构自由现金流不适用，避免展示无意义大数
    notes.extend(data.get("data_warnings") or [])
    if data.get("shares_source"):
        notes.append("股份数量来源：" + data["shares_source"] + "；股本金额不作为股份数")
    for key,label in [('quote_fetch_attempts','行情'),('shares_fetch_attempts','股数')]:
        if data.get(key,1)>1:notes.append(f'{label}数据经 {data[key]} 次请求取得；使用本次成功返回值')
    data["notes"] = notes
    data["fetched_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")

    # 衍生指标
    price = _to_float(data.get('price'))
    data['price']=price
    shares = _to_float(data.get("shares"))
    fcf = data.get("fcf")
    dps = data.get("dps")
    data["shares"] = shares
    data["market_cap"] = round(price * shares, 2) if shares and price is not None else None
    if fcf is not None and shares:
        data["fcf_per_share"] = round(fcf / shares, 4)
    else:
        data["fcf_per_share"] = None
    dividend_currency=data.get('dps_currency') or data.get('financial_currency') or data.get('currency')
    from overview_metrics import build as overview_metrics
    dividend_metrics = overview_metrics(data)
    data["dividend_yield"] = dividend_metrics['dividend_yield']
    if data.get("net_income") is not None and shares:
        data["eps_current_shares"] = round(data["net_income"] / shares, 4)
        data["eps"] = data.get("eps_reported") if data.get("eps_reported") is not None else data["eps_current_shares"]
    else:
        data["eps"] = data.get("eps")
    if data.get("revenue") is not None and shares:
        data["revenue_per_share"] = round(data["revenue"] / shares, 4)
    if market != "HK" and data.get("payout_ratio") is None and dps and data.get("eps") and dividend_currency == data.get('financial_currency', data.get('currency')):
        data["payout_ratio"] = round(dps / data["eps"], 4)
    from overview_metrics import set_period_end_roe, derive_hk_payout
    if market == "HK":
        derive_hk_payout(data)
    set_period_end_roe(data)
    # ROE 统一为百分比口径（22.23 表示 22.23%）；历史小数口径一律纠正
    if data.get("roe_unit") == "fraction" and data.get("roe") is not None:
        data["roe"] = round(data["roe"] * 100, 2)
        data["roe_unit"] = "percent"
    # Keep provider ROE separate from period-end arithmetic; never guess annualization.
    metrics = overview_metrics(data)
    data['roe_basis'] = metrics['roe_basis']
    data['roe_period_end'] = metrics.get('roe_period_end')

    # ---- 估值与财务比率：能算就算，绝不显示"未知" ----
    mcap = data.get("market_cap")
    ni = data.get("net_income")
    eq = data.get("equity")
    if data.get("financial_currency",data.get("currency"))==data.get("currency") and data.get("pe_ttm") is None and mcap and ni and ni > 0:
        data["pe_ttm"] = round(mcap / ni, 2)
        data["pe_basis"] = "%s 年报归母净利 %.2f 亿" % (data.get("report_year", ""), ni / 1e8)
    if data.get("financial_currency",data.get("currency"))==data.get("currency") and data.get("pb") is None and mcap and eq and eq > 0:
        data["pb"] = round(mcap / eq, 2)
        data["pb_basis"] = "%s 年报归母净资产 %.2f 亿" % (data.get("report_year", ""), eq / 1e8)
    if data.get("debt_ratio") is None and data.get("total_liab") is not None and data.get("total_assets"):
        data["debt_ratio"] = round(data["total_liab"] / data["total_assets"] * 100, 2)
    if data.get("net_margin") is None and ni and data.get("revenue"):
        data["net_margin"] = round(ni / data["revenue"] * 100, 2)

    # ---- 口径镜像：前端与专家流水线统一从 data.basic / data.financials 取数 ----
    # 历史实现把财务字段放在顶层，前端却读 data.financials，导致"有数据却显示未知"。
    # 这里同时输出两套视图，保证任何取数路径都拿到同一份校准后的数字。
    data["basic"] = {
        "name": data.get("name") or "",
        "code": data.get("code") or code,
        "market": data.get("market") or "A",
        "industry": data.get("sector") or "",
        "price": data.get("price"),
        "currency": data.get("currency") or "",
        "product": data.get("sector") or "?",
        "report_year": data.get("report_year"),
    }
    data["financials"] = {
        "roe": data.get("roe"),
        "pe_ttm": data.get("pe_ttm"),
        "pe_basis": data.get("pe_basis"),
        "pb": data.get("pb"),
        "pb_basis": data.get("pb_basis"),
        "div_yield": data.get("dividend_yield"),
        "gross_margin": data.get("gross_margin"),
        "net_margin": data.get("net_margin"),
        "debt_ratio": data.get("debt_ratio"),
        "fcf": data.get("fcf"),
        "revenue": data.get("revenue"),
        "net_income": data.get("net_income"),
        "equity": data.get("equity"),
        "eps": data.get("eps"),
        "payout_ratio": data.get("payout_ratio"),
        "customer_concentration": data.get("customer_concentration") or "?",
        "roe_basis": data.get("roe_basis"),
        "roe_period_end": data.get("roe_period_end"),
        "capital_allocation_score": data.get("capital_allocation_score"),
        "financial_currency": data.get("financial_currency"),
    }
    if data.get('data_source')=='live':
        data['capital_allocation_score']=None
        data['financials']['capital_allocation_score']=None
        data['capital_allocation_note']='需要管理层任期、承诺兑现与投资回报证据，不用财务比率拼凑管理层评分'
    return data
