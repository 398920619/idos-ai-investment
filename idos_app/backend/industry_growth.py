"""Auditable industry growth and FCFF working paper. No inferred facts or LLM calls."""
import math

SCENARIOS = {'bear': '悲观', 'base': '中性', 'bull': '乐观'}


def normalize(payload):
    from business_research import _text, _number, _source
    if not isinstance(payload, dict):
        raise ValueError('行业研究必须是对象')
    out = {k: _text(payload.get(k), 4000) for k in
           ('boundary', 'currency', 'basis', 'lifecycle', 'lifecycle_basis', 'counter_evidence',
            'cycle_basis', 'watch', 'moat', 'competition', 'policy')}
    out['base_share'] = _number(payload.get('base_share'), '基期同口径份额', maximum=1)
    if type(payload.get('company_basis_confirmed', False)) is not bool: raise ValueError('公司与市场口径确认必须是布尔值')
    out['company_basis_confirmed'] = payload.get('company_basis_confirmed', False)
    out['points'], out['scenarios'] = [], {}
    points = payload.get('points') or []
    if not isinstance(points, list) or len(points) > 40:
        raise ValueError('行业年度规模最多40项')
    seen = set()
    for row in points:
        if not isinstance(row, dict): raise ValueError('年度规模必须是对象')
        year = _number(row.get('year'), '市场年份', minimum=1900, maximum=2200)
        if year is None or year != int(year) or year in seen:
            raise ValueError('市场年份必须是1900–2200的整数且不可重复')
        seen.add(year)
        kind = row.get('kind', 'estimate')
        if kind not in ('actual', 'historical_estimate', 'estimate', 'forecast'): raise ValueError('市场数据性质无效')
        out['points'].append({'year': int(year), 'value': _number(row.get('value'), '市场规模'),
                              'kind': kind, 'source': _source(row.get('source') or {})})
    out['points'].sort(key=lambda r: r['year'])
    scenarios = payload.get('scenarios') or {}
    if not isinstance(scenarios, dict): raise ValueError('scenarios 必须是对象')
    for key in SCENARIOS:
        s = scenarios.get(key) or {}
        if not isinstance(s, dict): raise ValueError('增长情景必须是对象')
        n = {'basis': _text(s.get('basis')), 'source': _source(s.get('source') or {}), 'years': []}
        for field, low, high in [('discount_rate', 0, 1), ('terminal_growth', -.99, 1),
                                  ('terminal_roic', 0, 10)]:
            n[field] = _number(s.get(field), field, minimum=low, maximum=high)
        rows = s.get('years') or []
        if not isinstance(rows, list) or len(rows) > 10: raise ValueError('每个情景最多10个预测年')
        for row in rows:
            if not isinstance(row, dict): raise ValueError('预测年必须是对象')
            year = _number(row.get('year'), '预测年', minimum=1900, maximum=2200)
            if year is None or year != int(year): raise ValueError('预测年必须是整数')
            r = {'year': int(year)}
            for f, low, high in [('market_growth', -.99, 10), ('share', 0, 1),
                                 ('operating_margin', -1, 1), ('tax_rate', 0, 1),
                                 ('depreciation', 0, 1e18), ('capex', 0, 1e18),
                                 ('delta_nwc', -1e18, 1e18), ('capacity_revenue', 0, 1e18)]:
                r[f] = _number(row.get(f), f, minimum=low, maximum=high)
            n['years'].append(r)
        n['years'].sort(key=lambda r: r['year'])
        out['scenarios'][key] = n
    d = payload.get('replacement') or {}
    if not isinstance(d, dict): raise ValueError('新增替换需求必须是对象')
    out['replacement'] = {f: _number(d.get(f), f, maximum=1 if 'penetration' in f else 1e18)
                          for f in ('customers', 'old_penetration', 'new_penetration', 'replacement_years', 'price')}
    out['replacement']['source'] = _source(d.get('source') or {})
    return out


def cagr(start, end, years):
    return (end / start) ** (1 / years) - 1 if start and start > 0 and end > 0 and years > 0 else None


def analyse(data, financial=False):
    out = {'schema': 'industry-growth/1', 'input': data, 'history': [], 'scenarios': {},
           'issues': [], 'replacement': None, 'status': 'partial'}
    issues = out['issues']
    scope = all(data.get(k) for k in ('boundary', 'currency', 'basis'))
    if not scope: issues.append('先确认行业边界、币种和金额口径；不同口径须另建底稿，不能拼成增长序列。')
    actual = [r for r in data['points'] if r['kind'] in ('actual', 'historical_estimate') and r['value'] is not None]
    forecasts = [r for r in data['points'] if r['kind'] == 'forecast' and r['value'] is not None]
    out['external_forecast_cagr'] = None
    if scope and len(forecasts) >= 2:
        a,b=forecasts[0],forecasts[-1]
        out['external_forecast_cagr']={'from':a['year'],'to':b['year'],'cagr':cagr(a['value'],b['value'],b['year']-a['year'])}
    for r in data['points']:
        s = r['source']
        if not (s.get('source') and s.get('date') and s.get('quote')):
            issues.append(str(r['year']) + '年市场规模缺少来源、日期或原文，数值仍待核验。')
    if scope and len(actual) >= 2:
        for window in (3, 5):
            end = actual[-1]; start = next((r for r in actual if r['year'] == end['year'] - window), None)
            if start:
                out['history'].append({'from': start['year'], 'to': end['year'],
                    'start': start['value'], 'end': end['value'], 'cagr': cagr(start['value'], end['value'], window)})
        if not out['history']:
            a, b = actual[0], actual[-1]
            out['history'].append({'from': a['year'], 'to': b['year'], 'start': a['value'],
                'end': b['value'], 'cagr': cagr(a['value'], b['value'], b['year'] - a['year'])})
    if not actual: issues.append('缺少历史规模基点；外部预测值不能自动当作历史实际。')
    if financial: issues.append('银行保险不使用本模块企业FCFF；需使用对应金融估值模型。')
    for key, s in data['scenarios'].items():
        result = {'label': SCENARIOS[key], 'rows': [], 'enterprise_value': None, 'terminal_value': None,
                  'market_cagr': None, 'revenue_cagr': None, 'issues': [], 'basis': s['basis']}
        out['scenarios'][key] = result
        if not s['years']: continue
        if not scope or not actual or actual[-1]['value'] <= 0:
            result['issues'].append('市场边界或正数实际基期规模不完整，停止外推。'); continue
        base = actual[-1]; previous = base['year']; market = base['value']
        for r in s['years']:
            if r['year'] != previous + 1 or r['market_growth'] is None:
                result['issues'].append('预测年必须紧接实际基期且逐年连续，增长缺失处不插值。'); break
            market *= 1 + r['market_growth']; previous = r['year']
            revenue = market * r['share'] if r['share'] is not None and data['company_basis_confirmed'] else None
            fcff = nopat = None
            row = {**r, 'market': market, 'revenue': revenue, 'nopat': nopat, 'fcff': fcff, 'present_value': None}
            if revenue is not None and r['capacity_revenue'] is not None and revenue > r['capacity_revenue']:
                result['issues'].append(str(r['year']) + '年份额目标超过收入能力上限，停止该年现金流估值。')
            elif not financial and revenue is not None and all(r[f] is not None for f in
                    ('operating_margin', 'tax_rate', 'depreciation', 'capex', 'delta_nwc')):
                ebit = revenue * r['operating_margin']
                # Losses get no unsubstantiated immediate cash tax benefit.
                row['nopat'] = ebit - max(ebit, 0) * r['tax_rate']
                row['fcff'] = row['nopat'] + r['depreciation'] - r['capex'] - r['delta_nwc']
                if s['discount_rate'] is not None and s['discount_rate'] > 0:
                    row['present_value'] = row['fcff'] / (1 + s['discount_rate']) ** (r['year'] - base['year'])
            result['rows'].append(row)
        rows = result['rows']
        if rows:
            last = rows[-1]; n = last['year'] - base['year']
            result['market_cagr'] = cagr(base['value'], last['market'], n)
            if data['base_share'] and last['revenue'] is not None:
                result['revenue_cagr'] = cagr(base['value'] * data['base_share'], last['revenue'], n)
            w, g, roic = (s[k] for k in ('discount_rate', 'terminal_growth', 'terminal_roic'))
            complete = len(rows) == len(s['years']) and all(r['present_value'] is not None for r in rows)
            if complete and all(v is not None for v in (w, g, roic)):
                if not (w > g and roic > 0 and 0 <= g <= roic and last['nopat'] > 0):
                    result['issues'].append('终值要求WACC>永续增长率、0≤g≤终局ROIC且末期NOPAT为正。')
                elif not s['basis']:
                    result['issues'].append('终局增长、利润率持续性与资本回报缺少依据，暂不形成企业价值。')
                else:
                    terminal_fcff = last['nopat'] * (1 + g) * (1 - g / roic)
                    tv = terminal_fcff / (w - g)
                    result['terminal_value'] = tv
                    result['enterprise_value'] = sum(r['present_value'] for r in rows) + tv / (1 + w) ** n
                    result['terminal_pv_fraction'] = (tv / (1 + w) ** n / result['enterprise_value']) if result['enterprise_value'] else None
            if not complete: result['issues'].append('缺少利润率、税、折旧、资本开支、营运资金或WACC，保留收入预测，现金流缺项不按零处理。')
            elif result['enterprise_value'] is None and not result['issues']:
                result['issues'].append('补充WACC、永续增长率和终局ROIC及其依据后才能计算终值。')
        if not s['basis']: result['issues'].append('请说明行业增长、份额、成本与投入假设的证据及反证。')
        if not data['company_basis_confirmed']: result['issues'].append('尚未确认行业与公司收入同业务、地区、币种及净收入口径；未据此计算公司收入与DCF。')
    d = data['replacement']
    fields = ('customers', 'old_penetration', 'new_penetration', 'replacement_years', 'price')
    if all(d[k] is not None for k in fields):
        if d['replacement_years'] <= 0 or d['new_penetration'] < d['old_penetration']:
            issues.append('简化新增替换模型要求替换周期>0且渗透率不下降；收缩市场须另建退出模型。')
        else:
            new = d['customers'] * (d['new_penetration'] - d['old_penetration'])
            replacement = d['customers'] * d['old_penetration'] / d['replacement_years']
            out['replacement'] = {'new_units': new, 'replacement_units': replacement,
                                  'annual_sales': (new + replacement) * d['price']}
    out['status'] = 'conditional' if any(r['rows'] for r in out['scenarios'].values()) else 'partial'
    return out


def markdown(result):
    from business_research import _display
    d = result['input']; text = lambda v: str(v or '未提供').replace('|', '｜').replace('\n', ' ')
    lines = ['### 行业规模、周期与DCF增长推导',
             '边界：' + text(d['boundary']) + '；币种：' + text(d['currency']) + '；口径：' + text(d['basis']),
             '数值为输入材料或条件测算，来源尚需核验。企业价值未扣净债务、未作权益桥接，不能视为每股价格。',
             '| 年份 | 市场规模 | 性质 | 来源与原文 |', '|---|---|---|---|']
    for r in d['points']:
        s = r['source']; lines.append('| ' + ' | '.join([str(r['year']), _display(r['value']),
            {'actual':'提供的历史实际','historical_estimate':'机构历史估算','estimate':'未确认期间属性的估计','forecast':'外部预测'}[r['kind']],
            text(s.get('source')) + '；' + text(s.get('date')) + '；' + text(s.get('quote'))]) + ' |')
    for r in result['history']:
        lines.append(str(r['from'])+'—'+str(r['to'])+'年历史CAGR：'+_display(r['cagr'], True)+'（端点法，不代表中间每年同速增长）')
    if result.get('external_forecast_cagr'):
        r=result['external_forecast_cagr'];lines.append(str(r['from'])+'—'+str(r['to'])+'年外部预测端点CAGR：'+_display(r['cagr'],True)+'；不是公司收入或现金流增速。')
    for k, label in [('lifecycle','长期生命周期判断'), ('lifecycle_basis','阶段证据'),
                     ('cycle_basis','短期景气与读数'), ('counter_evidence','反证'), ('moat','护城河与同行比较'),
                     ('competition','竞争与产业链利润分布'), ('policy','政策及业务传导'), ('watch','观察期限与推翻条件')]:
        lines.append(label+'：'+text(d[k]))
    for key, s in result['scenarios'].items():
        if not s['rows']: continue
        lines += ['#### '+s['label']+'增长情景', '依据：'+text(s['basis']),
                  '市场预测CAGR：'+_display(s['market_cagr'], True)+'；公司收入预测CAGR：'+_display(s['revenue_cagr'], True),
                  '| 年份 | 行业规模 | 公司份额 | 公司收入 | NOPAT | FCFF | 折现值 |', '|---|---|---|---|---|---|---|']
        for r in s['rows']:
            lines.append('| '+' | '.join([str(r['year']), _display(r['market']), _display(r['share'], True),
                *[_display(r[f]) for f in ('revenue','nopat','fcff','present_value')]])+' |')
        lines.append('FCFF = EBIT − 现金税近似 + 折旧摊销 − 资本开支 − 营运资金增加；亏损不默认获得即时退税。')
        lines.append('条件企业价值：'+_display(s['enterprise_value'])+'；终值：'+_display(s['terminal_value']))
        inp = d['scenarios'][key]; source = inp['source']
        lines.append('WACC：'+_display(inp['discount_rate'],True)+'；永续g：'+_display(inp['terminal_growth'],True)+'；终局ROIC：'+_display(inp['terminal_roic'],True))
        lines.append('情景来源：'+text(source.get('source'))+'；'+text(source.get('date'))+'；'+text(source.get('quote') or source.get('note')))
        lines += ['- '+i for i in s['issues']]
    if result['replacement']:
        lines.append('简化新增替换需求：'+str(result['replacement'])+'；仅适用于固定目标客户、稳定替换的年度近似，未包含退出、二手和购买年龄分布；不再乘整体渗透率。')
    lines += ['- '+i for i in result['issues']]
    return '\n\n'.join(lines)


def public_reference(code):
    """Explicit opt-in reference, never attached to historical report by default."""
    if code.upper() not in ('09992','09992.HK'): return None
    from research_data import _seed
    quotes = {2024:'2024年，中国潮玩市场规模为587亿元',
              2025:'预计到2025年，中国潮玩市场规模将达到825亿元',
              2030:'预计到2030年，市场规模将突破2,133亿元'}
    points = [{'year':int(r['period']),'value':r['value']*100000000,'kind':r['kind'],
               'source':{'kind':'reported','source':r['source'],'date':r['published_at'],
                         'quote':quotes[int(r['period'])],
                         'note':'毕马威引述弗若斯特沙利文。单位为完整人民币元。数据查询记录 '+r['id']}}
              for r in _seed() if r['series']=='toy_kpmg']
    return {'boundary':'中国潮玩市场；不能代表泡泡玛特全球业务或直接与集团净收入求份额',
        'currency':'CNY','basis':'行业市场金额，零售/公司净收入口径仍需核对；公司份额不得直接用集团收入除以此值',
        'points':points,
        'lifecycle':'研究材料指向扩张，阶段仍待渗透率与竞争证据检验',
        'lifecycle_basis':'2026年4月毕马威报告第8页记载2024年增长36.5%；历史增速不能单独证明未来阶段。',
        'counter_evidence':'2025与2030是该报告预测，发布时已经过2025年也不能改标实际；报告18.7%标注2026E—2030E，与2025—2030端点CAGR期间不同。',
        'watch':'复核更新后的行业统计、品类与零售/净收入边界，再讨论公司份额及DCF；本参考核对日期2026-11-05。',
        'scenarios':{},'replacement':{}}
