"""Conditional inverse calculations, validated through the production forward model."""
import math


def solve(model, stock, assumptions, channel, category, calculate):
    def number(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)

    note = '固定其他输入的单变量条件，不是市场一致预测，也不是实现概率。'
    result = {'status': 'missing', 'note': note, 'fixed_assumptions': dict(assumptions),
              'financial_period': stock.get('report_date'), 'observed_at': stock.get('as_of')}
    price, shares = stock.get('price'), stock.get('shares')
    from backend.valuation_currency import display_currency_context
    comparison = display_currency_context(stock, model)
    if not comparison['price_comparable']:
        return {**result, 'explanation': comparison['comparison_reason']}
    if not number(price) or price <= 0 or not number(shares) or shares <= 0:
        return {**result, 'explanation': '缺少有效股价或股数，不能反解。'}

    def forward(s, a, allow_nonpositive=False):
        row = calculate(s, a, channel, locked_route=(category, [model]))['models'][0]
        value = row.get('value')
        # A negative lower endpoint can bracket a positive price. Preserve the
        # public model's positive-equity rule; use signed EV only inside solving.
        if allow_nonpositive and model == 'DCF' and row.get('reason') == '模型未产生有效的正权益价值，不能用于估值比较':
            bridge = row.get('equity_bridge') or {}
            inputs = [bridge.get('enterprise_value'), bridge.get('net_debt'), bridge.get('other_claims'), bridge.get('shares')]
            if all(number(x) for x in inputs) and inputs[3] > 0:
                signed = (inputs[0] - inputs[1] - inputs[2]) / inputs[3]
                return signed * comparison.get('fx_conversion', {}).get('rate', 1)
        return value if row.get('status') == 'ok' and number(value) else None

    supported = ('PE', 'PEG', 'PS', 'PB', 'PB-ROE', 'EV/EBITDA', 'DCF', 'DDM')
    if model not in supported:
        return {**result, 'status': 'not_supported', 'explanation': '此模型尚未实现单变量反解。'}
    if forward(stock, assumptions) is None:
        return {**result, 'explanation': '正向模型条件未满足；先补齐来源、输入或适用性条件。'}
    s, a = dict(stock), dict(assumptions)
    input_price=price/(comparison.get('fx_conversion',{}).get('rate',1))
    cap = input_price * shares
    currency = comparison.get('calculation_currency',comparison['currency'])
    unit = currency + '（与输入财务数据同一金额单位）'
    if model == 'PE':
        value = cap / a['peer_pe']; s['net_income'] = value + (s.get('other_equity_distributions') or 0) - (s.get('ordinary_income_adjustment') or 0)
        result['fixed_pe'] = a['peer_pe']
        key, label = 'implied_net_income', '所需普通股净利润' if s.get('other_equity_distributions') is not None or s.get('ordinary_income_adjustment') is not None else '所需归母净利润'
    elif model == 'PS':
        value = cap / a['peer_ps']; s['revenue'] = value
        result['fixed_ps'] = a['peer_ps']
        key, label = 'implied_revenue', '所需营业收入'
    elif model == 'EV/EBITDA':
        value = (cap + s['net_debt'] + s.get('equity_bridge_adjustment', 0)) / a['peer_ev_ebitda']
        s['ebitda'] = value
        key, label = 'implied_ebitda', '所需 EBITDA'
        result['equity_bridge_adjustment'] = s.get('equity_bridge_adjustment', 0)
        result['bridge_note'] = '未提供其他权益扣减时沿用正向模型的零假设，不代表已核验为零。'
    elif model == 'PEG':
        from equity_bridge import ordinary_income
        value = cap / ordinary_income(s)[0] / a['target_peg'] / 100
        a['earnings_growth'] = value
        key, label, unit = 'implied_earnings_growth', '目标 PEG 下所需盈利增长率', '比例'
    elif model == 'PB':
        value = input_price / a['peer_pb']; s['ordinary_bvps'] = value
        key, label, unit = 'implied_bvps', '所需普通股每股净资产', currency + '/股'
    elif model == 'PB-ROE':
        from equity_bridge import ordinary_book
        bv = ordinary_book(s)[0]
        value = input_price / bv * (a['cost_equity'] - a['terminal_growth']) + a['terminal_growth']
        a['sustainable_roe'] = value
        key, label, unit = 'implied_sustainable_roe', '所需可持续 ROE', '比例'
    else:
        lo, hi = -.5, 1.
        low, high = forward(s, {**a, 'growth': lo}, True), forward(s, {**a, 'growth': hi}, True)
        result['search_range'] = [lo, hi]
        if low is None or high is None or not low <= price <= high:
            return {**result, 'status': 'no_root', 'explanation': '固定当前假设，在增长率 -50% 至 100% 区间未找到有效解；不能据此断言股价不合理。'}
        for _ in range(50):
            mid = (lo + hi) / 2
            trial = forward(s, {**a, 'growth': mid}, True)
            if trial is None:
                return {**result, 'status': 'out_of_domain', 'explanation': '求解中遇到无效模型输入。'}
            if trial < price: lo = mid
            else: hi = mid
        value = (lo + hi) / 2; a['growth'] = value
        key, label, unit = 'implied_growth', ('预测期 FCFF 增长率' if model == 'DCF' else '预测期每股股利增长率'), '比例'
        result['horizon_years'] = a.get('years')
    check = forward(s, a)
    solved_parameter = {'PEG': 'earnings_growth', 'PB-ROE': 'sustainable_roe', 'DCF': 'growth', 'DDM': 'growth'}.get(model)
    if solved_parameter:
        result['fixed_assumptions'].pop(solved_parameter, None)
    result['fixed_assumptions'].pop('scenarios', None)
    error = abs(check - price) / price if check is not None else None
    result.update({key: value, 'label': label, 'value': value, 'unit': unit,
                   'target_price': price, 'forward_price': check, 'relative_error': error,
                   'status': 'solved' if error is not None and error <= .001 else 'out_of_domain',
                   'explanation': '将反解条件代回同一正向模型，与当前股价核对（容差 0.1%）。'})
    if result['status'] != 'solved':
        result['explanation'] = '代数条件超出模型适用域或未通过正向核对，不能作为有效隐含预期。'
    return result
