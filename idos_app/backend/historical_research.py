"""Dated official disclosure reconstruction, kept separate from trading returns."""
import hashlib
import datetime as dt
from pathlib import Path
from upgrade.engine import evaluate_base

DISCLOSURES=[
 {'year':2023,'published_at':'2024-04-25','dps':.2821,'page':42,'revenue':6301002000,'net_income':1082344000,'hash':'ca4125d06142fb8407233b0f6a5a29eda45c09cdb994d86cffbe66e7f95ea0dc','url':'https://www.hkexnews.hk/listedco/listconews/sehk/2024/0425/2024042500731_c.pdf'},
 {'year':2024,'published_at':'2025-04-23','dps':.8146,'page':47,'revenue':13037749000,'net_income':3125473000,'hash':'1166e6d8f80ef93f9a227225b638a7d95697faf426bb409c9f6eaf54c7bff0d2','url':'https://www1.hkexnews.hk/listedco/listconews/sehk/2025/0423/2025042300688_c.pdf'},
]

# Exact original annual reports, PDF pages (not printed page numbers).
# These are issued shares at that year end, never EPS weighted-average shares.
for disclosure, shares, page in zip(DISCLOSURES, (1348243150, 1342943150), (47, 52)):
    disclosure.update(issued_shares=shares, shares_page=page)

DISCLOSURES.append(dict(year=2025,published_at='2026-04-21',published_time_hk='16:33',
    dps=2.3817,page=291,revenue=37120052000,net_income=12775689000,
    issued_shares=1342943150,shares_page=52,
    hash='0900d931d40b535a81173fa4fa97c2b7e6509a438934039093c470f4f5cc58c1',
    url='https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0421/2026042100395_c.pdf',
    publication_source='https://www1.hkexnews.hk/search/titlesearch.xhtml?category=0&market=SEHK&stockId=1000068054'))

CACHE = Path(__file__).resolve().parents[1] / 'upgrade/cache/public-disclosures'


def verified_document(url, digest):
    """Reviewed facts are usable only with the exact original official PDF.

    Missing local caches are recovered from the pinned public source, so a fresh
    checkout works too. Changed files fail closed, never silently replace facts.
    """
    path = CACHE / (digest + '.pdf')
    try:
        if path.exists():
            raw = path.read_bytes()
        else:
            from web_research import retrieve
            _, _, raw = retrieve(url, limit=18_000_000, allow_pdf=True)
        if not raw.startswith(b'%PDF') or hashlib.sha256(raw).hexdigest() != digest:
            return False
        if not path.exists():
            import os, tempfile
            CACHE.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as stream:
                stream.write(raw)
                temporary = stream.name
            os.replace(temporary, path)
        return True
    except Exception:
        return False


def reconstruct(code, years=8, as_of=None):
    if code not in ('00700', '09992', '09988'):
        return None
    if isinstance(years, bool) or not isinstance(years, int) or not 1 <= years <= 20:
        raise ValueError('历史研究范围必须为1至20年的整数')
    from hk_historical_sources import TENCENT, ALIBABA
    import historical_fx
    today = as_of or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    disclosures = {'00700': TENCENT, '09992': DISCLOSURES, '09988': ALIBABA}[code]
    by_year = {d['year']: d for d in disclosures}
    assumptions = {'years': 5, 'growth': .05, 'terminal_growth': .02, 'cost_equity': .1}
    rows, missing = [], []
    # Include only completed fiscal years, then gate each by publication date.
    fiscal_end = (3, 31) if code == '09988' else (12, 31)
    last_year = today.year if (today.month, today.day) >= fiscal_end else today.year - 1
    for year in range(last_year - years + 1, last_year + 1):
        d = by_year.get(year)
        if not d or d['published_at'] > today.isoformat():
            missing.append({'year': year, 'missing': ['尚无该可知时点已核验的原始年度披露；不使用后来年报比较数或最新数据回填']})
            continue
        if not verified_document(d['url'], d['hash']):
            missing.append({'year': year, 'missing': ['指定年度官方原始文件未取得或指纹不符']})
            continue
        if d.get('publication_hash') and not verified_document(d['publication_source'], d['publication_hash']):
            missing.append({'year': year, 'missing': ['年度发布通知未取得或指纹不符']})
            continue
        report_date = d.get('report_date', str(year) + '-12-31')
        dividend_currency = d.get('dividend_currency', 'HKD' if code == '00700' else 'CNY')
        fx = historical_fx.conversion('CNY', d['published_at'])
        dividend_fx = historical_fx.conversion(dividend_currency, d['published_at']) if dividend_currency != 'CNY' else fx
        can_convert = dividend_fx['status'] in ('available', 'identity')
        stock = {'code': code, 'sector': '一般企业', 'dps': d['dps'], 'dps_currency': dividend_currency,
                 'valuation_currency': dividend_currency, 'currency': dividend_currency,
                 'report_date': report_date}
        values, original = {}, {}
        for name, growth, rate in [('悲观', .03, .11), ('中性', .05, .1), ('乐观', .07, .09), ('压力', -.01, .13)]:
            result = evaluate_base(stock, {**assumptions, 'growth': growth, 'cost_equity': rate},
                                   locked_route=('一般企业', ['DDM']))
            model = result['models'][0]
            value = model.get('value') if model.get('status') == 'ok' else None
            original[name] = value
            values[name] = round(value * dividend_fx['rate'], 4) if value is not None and can_convert else None
        gaps = []
        if fx['status'] == 'unavailable':
            gaps.append(fx['reason'])
        if dividend_fx['status'] == 'unavailable' and dividend_fx != fx:
            gaps.append('股息换汇：' + dividend_fx['reason'])
        if not d.get('issued_shares'):
            gaps.append('期末已发行股数尚未逐页核验；不以加权平均或最新股数代替')
        rows.append({**{k: d[k] for k in ('year', 'published_at', 'revenue', 'net_income', 'dps')},
            'published_time_hk': d.get('published_time_hk'), 'report_date': report_date,
            'currency': 'CNY', 'financial_currency': 'CNY', 'financial_units': '元',
            'dividend_currency': dividend_currency, 'valuation_currency': 'HKD',
            'dividend_kind': d.get('dividend_kind', '拟派末期现金股息'),
            'excluded_special_dps': d.get('special_dps'),
            'ddm_scenarios': values, 'original_ddm_scenarios': original, 'fx': fx, 'dividend_fx': dividend_fx,
            'issued_shares': d.get('issued_shares'), 'shares_unit': '股', 'shares_as_of': report_date,
            'shares_basis': ('原始年报期末已发行股数；不是加权平均或自由流通股数。库存股、奖励计划持股及权益桥接尚待完整核验，暂不作为DCF每股分母。' if d.get('issued_shares') else '期末股数尚未核验，不使用当前股数或EPS加权平均股数回填。'),
            'shares_source': d['url'] + '#page=' + str(d['shares_page']) if d.get('shares_page') else None,
            'source': d['url'] + '#page=' + str(d['page']), 'content_hash': d['hash'],
            'publication_source': d.get('publication_source') or d['url'],
            'financial_summary_source': d['url'] + '#page=' + str(d.get('financial_summary_page', 4 if code == '00700' else 7)),
            'gaps': gaps,
            'basis': d.get('basis', '原始年报披露的拟派末期现金股息，尚待股东批准；不是已支付全年股息，不含实物特别分派。采用整份年报发布日保守确定可知时点，不提前到董事会日期。'),
            'model_role': '条件性DDM研究实验；假设为本次预先声明的规则，不代表当年预期或DCF估值。'})
    count = sum(all(v is not None for v in r['ddm_scenarios'].values()) for r in rows)
    return {'status': 'historical_reconstruction', 'reconstruction_model': 'DDM', 'code': code,
        'currency': 'HKD', 'operating_history': rows, 'skipped_years': missing, 'assumptions': assumptions,
        'coverage': {'requested_years': years, 'financial_rows': len(rows), 'per_share_values': count,
                     'issued_share_rows': sum(r['issued_shares'] is not None for r in rows),
                     'historical_fx_rows': sum(r['fx']['status'] == 'available' for r in rows), 'strategy_eligible_years': 0},
        'note': '按原始年度披露重建：财报保留人民币，DDM结果为港币每股。腾讯股息原本为港币，不重复换汇；人民币或美元股息仅在披露日前历史汇率核验通过后换算；常规与一次性股息分开。未核验年份逐项列出，没有收益、胜率或买卖结论。',
        'strategy_blockers': ['尚缺逐年完整FCFF、普通股权益桥接及库存股调整核验',
                              '尚未完成拆股、现金及实物分派的总回报对齐（参考汇率不是成交价）',
                              '尚未完成披露后成交时点、交易成本和持仓规则验证']}
