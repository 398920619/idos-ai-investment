"""Annual SEC vintage reconstruction, deliberately separate from trading returns."""
import datetime as dt
import math
from collections import Counter

import us_disclosures as sec
from financial_derivation import derive
from upgrade.engine import evaluate_base


SCENARIOS = {
    '悲观': {'growth': .02, 'wacc': .12},
    '中性': {'growth': .05, 'wacc': .10},
    '乐观': {'growth': .08, 'wacc': .09},
    '压力': {'growth': -.05, 'wacc': .14},
}
BASE = {'years': 5, 'terminal_growth': .02, 'cashflow_basis': 'derived'}


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def annual_anchors(payload, years, as_of):
    """Earliest original annual accession per fiscal end, never a later amendment."""
    rows = payload.get('facts', {}).get('us-gaap', {}).get(
        'NetCashProvidedByUsedInOperatingActivities', {}).get('units', {}).get('USD', [])
    candidates = {}
    cutoff = as_of.replace(year=as_of.year-years, day=min(as_of.day, 28))
    for row in rows:
        try:
            start = dt.date.fromisoformat(row['start'])
            end = dt.date.fromisoformat(row['end'])
            filed = dt.date.fromisoformat(row['filed'])
        except (KeyError, TypeError, ValueError):
            continue
        if (row.get('form') != '10-K' or not row.get('accn') or not finite(row.get('val'))
                or not 330 <= (end-start).days <= 380
                or not cutoff <= end <= as_of or not end < filed <= as_of
                or (filed-end).days > 365):
            continue
        key = row['end']
        old = candidates.get(key)
        if old is None or (row['filed'], row['accn']) < (old['filed'], old['accn']):
            candidates[key] = row
    return [candidates[end] for end in sorted(candidates)]


def _row(payload, cik, code, anchor):
    # normalize must keep all duration and instant items inside this accession.
    snapshot = sec.normalize(payload, cik, accession=anchor['accn'],
                             period_end=anchor['end'], as_of=anchor['filed'])
    snapshot.update(code=code, market='US', currency='USD', valuation_currency='USD')
    if code=='NVDA':
        from us_cashflow_materials import supplement_nvidia
        snapshot=supplement_nvidia(snapshot,as_of=anchor['filed'])
    snapshot = derive(snapshot)
    missing = []
    enterprise, per_share = {}, {}
    for label, changes in SCENARIOS.items():
        model = evaluate_base(snapshot, {**BASE, **changes},
                              locked_route=('历史固定假设DCF', ['DCF']))['models'][0]
        enterprise[label] = model.get('enterprise_value')
        per_share[label] = model.get('value') if model.get('status') == 'ok' else None
        if model.get('reason'):
            missing.append(model['reason'])
    basis_key = 'fcff' if finite(snapshot.get('fcff')) else 'fcff_estimate'
    calculation = snapshot.get('calculations', {}).get(basis_key, {})
    if snapshot.get('net_debt') is None:
        missing.append('同期净债务及融资租赁桥接未完整核验')
    if not finite(snapshot.get('shares')) or snapshot['shares'] <= 0:
        missing.append('同期实际流通普通股股数（加权平均EPS股数不能替代）')
    missing.extend(snapshot.get('data_issues') or [])
    return {
        'year': int(anchor['end'][:4]), 'report_date': anchor['end'],
        'published_at': anchor['filed'], 'accession': anchor['accn'],
        'source': f'https://www.sec.gov/Archives/edgar/data/{cik}/{anchor["accn"].replace("-", "")}/',
        'currency': 'USD', 'fcff': snapshot.get(basis_key), 'fcff_basis': basis_key,
        'fcff_calculation': calculation, 'enterprise_value': enterprise['中性'],
        'net_debt': snapshot.get('net_debt'), 'shares': snapshot.get('shares'),
        'net_debt_note': snapshot.get('net_debt_note'),
        'shares_date': snapshot.get('shares_date'),
        'dcf_scenarios': per_share, 'enterprise_scenarios': enterprise,
        'revenue': snapshot.get('revenue'), 'net_income': snapshot.get('net_income'),
        'field_provenance': snapshot.get('field_provenance', {}),
        'missing': list(dict.fromkeys(missing)),
        'basis': '同一原始10-K申报；最早可取得披露版本。每股值采用该申报股数口径，未与后来拆股后的行情对齐。',
        'model_role': '本次固定假设的历史财务重建；不是当年预测、目标价或可交易信号',
    }


def reconstruct(code, years=8, *, payload=None, cik=None, as_of=None):
    if isinstance(years, bool) or not isinstance(years, int) or not 1 <= years <= 20:
        raise ValueError('历史重建范围必须为1至20年的整数')
    as_of = as_of or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    if isinstance(as_of, str):
        as_of = dt.date.fromisoformat(as_of)
    rows, skipped = [], []
    blockers = [
        '尚未逐年核验普通股数量、拆股和分红与历史总回报价格的对齐',
        '申报日仅有日期，尚未核验公告时刻与下一可交易成交价',
        '本页固定增长和折现率是当前声明的研究规则，不是当年预测；未完成样本外策略和成交成本验证',
    ]
    anchors = []
    try:
        cik = cik if cik is not None else sec.company(code)
        payload = payload if payload is not None else sec.download(
            f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json')
        anchors = annual_anchors(payload, years, as_of)
        for anchor in anchors:
            try:
                rows.append(_row(payload, cik, code, anchor))
            except (ValueError, TypeError, KeyError) as exc:
                skipped.append({'year': int(anchor['end'][:4]), 'report_date': anchor['end'],
                                'published_at': anchor['filed'], 'missing': [str(exc)]})
        if not anchors:
            skipped.append({'year': None, 'missing': ['指定期间没有可核验的原始年度SEC现金流申报']})
    except Exception as exc:
        skipped.append({'year': None, 'missing': ['SEC年度资料暂不可用：'+str(exc)[:250]]})
    counts = Counter(reason for row in rows for reason in row['missing'])
    return {
        'status': 'historical_reconstruction', 'reconstruction_model': 'DCF',
        'code': code, 'name': payload.get('entityName', code) if payload else code,
        'currency': 'USD', 'operating_history': rows, 'skipped_years': skipped,
        'assumptions': {**BASE, 'scenarios': SCENARIOS,
                        'scope': '所有年度使用相同预先声明的实验参数；未按事后股价优化，亦不是历史WACC或市场预期'},
        'strategy_blockers': blockers,
        'coverage': {'requested_years': years, 'as_of': as_of.isoformat(),
                     'annual_filings': len(anchors), 'financial_rows': len(rows),
                     'enterprise_values': sum(row['enterprise_value'] is not None for row in rows),
                     'per_share_values': sum(row['dcf_scenarios']['中性'] is not None for row in rows),
                     'strategy_eligible_years': 0, 'missing_reasons': dict(counts)},
        'note': '历史DCF情景重建已与收益回测分开。只使用该年度原始申报可见数据，不以最新财报、股数或修订申报回填。四种情景不是概率分布；本页不输出收益、胜率、夏普或买卖结论。',
    }
