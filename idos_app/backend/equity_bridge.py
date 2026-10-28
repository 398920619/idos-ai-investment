"""Shared EV-to-common-equity checks; undisclosed claims remain unverified."""
import math
from input_alignment import conflicts

EV_MODELS={'DCF','路径DCF','EV/EBITDA','EV/Sales','SOTP','rNPV'}


def _amount(stock, key):
    value = stock.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError('缺少有效金额：'+key)
    return value


def _capital_conflicts(stock, keys):
    issues = conflicts(stock, keys)
    currency = stock.get('financial_currency') or stock.get('currency')
    for key in keys:
        meta = (stock.get('field_provenance') or {}).get(key) or {}
        if stock.get(key) is None: continue
        denomination = meta.get('currency') or (meta.get('unit') if meta.get('unit') in ('CNY','HKD','USD','EUR') else None)
        if denomination and currency and denomination != currency:
            issues.append(key+'与财报币种不同')
        if meta.get('unit') and meta['unit'] not in ('元','units','CNY','HKD','USD','EUR'):
            issues.append(key+'尚未归一为原币金额')
    return issues


def ordinary_book(stock):
    """Recompute against current inputs; do not cache an adjusted BVPS."""
    if stock.get('ordinary_bvps') is not None:
        value = _amount(stock, 'ordinary_bvps')
        from input_alignment import period
        meta = (stock.get('field_provenance') or {}).get('ordinary_bvps') or {}
        observed = period(meta.get('observation_period') or meta.get('period'))
        if observed and stock.get('report_date') and observed != period(stock['report_date']):
            raise ValueError('普通股每股净资产与当前财报期间不一致，不能跨期套用')
        currency = stock.get('financial_currency') or stock.get('valuation_currency') or stock.get('currency')
        if meta.get('currency') and currency and meta['currency'] != currency:
            raise ValueError('普通股每股净资产与财报币种不一致')
        if meta.get('unit') and meta['unit'] not in ('元/股', '元', 'units', 'CNY', 'HKD', 'USD', 'EUR'):
            raise ValueError('普通股每股净资产单位未经归一')
        return value, '单独提供的普通股每股净资产（来源和期间见输入依据）', None
    equity, shares = _amount(stock, 'equity'), _amount(stock, 'shares')
    if shares <= 0:
        raise ValueError('股数必须大于零')
    other = stock.get('other_equity_instruments')
    if other is None:
        return equity/shares, '归母净资产 / 总股数；其他权益工具是否存在尚待核验', None
    other = _amount(stock, 'other_equity_instruments')
    issues = _capital_conflicts(stock, ['equity', 'other_equity_instruments'])
    if other < 0 or issues:
        raise ValueError('普通股净资产口径无效：'+'；'.join(issues or ['其他权益工具不能为负数']))
    value = (equity-other)/shares
    basis = '（归母净资产 − 其他权益工具合计）/ 当前快照股数；不重复扣少数股东权益或优先股、永续债分项'
    return value, basis, {'title': '普通股净资产调整', 'formula': basis,
                         'inputs': {'equity': equity, 'other_equity_instruments': other, 'shares': shares},
                         'ordinary_equity': equity-other, 'bvps': value,
                         'period': stock.get('report_date'),
                         'source': (stock.get('field_provenance') or {}).get('other_equity_instruments', {}).get('source')}


def ordinary_income(stock):
    income = _amount(stock, 'net_income')
    if stock.get('ordinary_income_adjustment') is not None:
        adjustment = _amount(stock, 'ordinary_income_adjustment')
        issues = _capital_conflicts(stock, ['net_income','ordinary_income_adjustment'])
        from input_alignment import period
        meta=(stock.get('field_provenance') or {}).get('ordinary_income_adjustment') or {}
        if meta.get('observation_period') and stock.get('report_date') and period(meta['observation_period']) != period(stock['report_date']):
            issues.append('利润归属调整与当前财报期间不一致')
        if stock.get('other_equity_distributions') is not None:
            raise ValueError('普通股利润归属调整与其他权益分配同时提供，须确认是否重复，暂停计算')
        if issues:raise ValueError('普通股利润口径无效：'+'；'.join(issues))
        return income+adjustment, '（归母净利润 + 有符号普通股利润归属调整）/ 当前快照股数；夹层权益增值或转回不是可持续增长依据'
    if stock.get('other_equity_distributions') is None:
        return income, '归母净利润 / 当前快照股数；普通股利润归属、库存股和潜在稀释仍需核验'
    distribution = _amount(stock, 'other_equity_distributions')
    issues = _capital_conflicts(stock, ['net_income', 'other_equity_distributions'])
    if distribution < 0 or issues:
        raise ValueError('普通股利润口径无效：'+'；'.join(issues or ['其他权益分配不能为负数']))
    return income-distribution, '（归母净利润 − 同年度优先股股息及永续债利息）/ 当前快照股数；不是期间加权平均EPS'


def validate_shares(stock):
    meta=(stock.get('field_provenance') or {}).get('shares') or {}
    basis=stock.get('shares_basis') or meta.get('basis')
    if basis in ('weighted_average','diluted_weighted_average','free_float') or 'WeightedAverage' in str(meta.get('tag') or ''):
        raise ValueError('每股分母口径不适用：不能以期间加权平均或自由流通股数代替估值股数')
    if meta.get('unit') and meta['unit'] not in ('shares','股','units'):
        raise ValueError('每股分母单位不明确或未归一为股，暂停每股估值')


def claims(stock):
    if stock.get('enterprise_valuation_blockers'):
        raise ValueError('企业价值转股权价值口径待核验：'+'；'.join(stock['enterprise_valuation_blockers']))
    keys=['net_debt','equity_bridge_adjustment']
    issues=conflicts(stock,keys)
    currency=stock.get('financial_currency') or stock.get('valuation_currency') or stock.get('currency')
    for key in keys:
        meta=(stock.get('field_provenance') or {}).get(key) or {}
        if stock.get(key) is None:continue
        unit=meta.get('unit')
        denomination=meta.get('currency') or (unit if unit in ('CNY','HKD','USD','EUR') else None)
        if denomination and currency and denomination!=currency:issues.append(key+'币种与财报原币不一致')
        if unit and unit not in ('CNY','HKD','USD','EUR','元','units'):issues.append(key+'尚未归一为原币金额')
    if issues:raise ValueError('权益桥接口径冲突：'+'；'.join(issues))
    value=stock.get('equity_bridge_adjustment')
    if value is None:
        minority=stock.get('minority_equity')
        if isinstance(minority,(int,float)) and not isinstance(minority,bool) and minority!=0:
            raise ValueError('已披露少数股东权益但未确定权益扣减口径，不能静默按零扣减')
        other = stock.get('other_equity_instruments')
        if isinstance(other, (int, float)) and not isinstance(other, bool) and other != 0:
            raise ValueError('已披露其他权益工具但未确定权益扣减口径，不能静默按零扣减')
        return 0  # Coverage only; bridge_review explicitly labels unverified gaps.
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
        raise ValueError('其他权益扣减必须是非负有限金额')
    return value


def market_multiples(stock):
    """Quote-implied multiples using the same common-equity bridge as valuation.

    Convert the quote to statement currency only with the frozen, checked FX
    context. A blocked metric must not leak into peer statistics or the UI.
    """
    from valuation_currency import display_currency_context
    context = display_currency_context(stock)
    results = {}
    for model in ('PE', 'PS', 'PB', 'EV/EBITDA', 'EV/Sales'):
        row = {'value': None, 'currency': context['calculation_currency'],
               'fx_conversion': context.get('fx_conversion'),
               'basis': '当前报价与同快照财务输入；非自动保证TTM，来源及会计范围仍须核验'}
        try:
            if not context['price_comparable']:
                raise ValueError(context['comparison_reason'])
            validate_shares(stock)
            blocker = (stock.get('valuation_model_blockers') or {}).get(model)
            if blocker: raise ValueError(blocker)
            shares = _amount(stock, 'shares')
            if shares <= 0: raise ValueError('股数必须大于零')
            price = _amount(stock, 'price')
            if context.get('fx_conversion', {}).get('status') == 'converted':
                price /= context['fx_conversion']['rate']
            numerator = price * shares
            if model == 'PE':
                denominator, row['basis'] = ordinary_income(stock)
                key = 'ordinary_income'
            elif model == 'PB':
                bvps, row['basis'], _ = ordinary_book(stock)
                denominator, key = bvps * shares, 'ordinary_equity'
            else:
                key = 'ebitda' if model == 'EV/EBITDA' else 'revenue'
                denominator = _amount(stock, key)
            if model.startswith('EV/'):
                numerator += _amount(stock, 'net_debt') + claims(stock)
                row['basis'] += '；企业价值 = 普通股市值 + 净债务 + 已提供其他权益扣减，未提供不代表已核实为零'
            if not math.isfinite(numerator) or not math.isfinite(denominator) or numerator <= 0 or denominator <= 0:
                raise ValueError('分子或分母非正或无效，不参与正倍数统计')
            value = numerator / denominator
            if not math.isfinite(value): raise ValueError('倍数超出有效范围')
            row.update(value=value, numerator=numerator, denominator=denominator, denominator_key=key)
        except ValueError as exc:
            row['reason'] = str(exc)
        results[model] = row
    return results
