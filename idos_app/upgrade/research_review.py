"""Read-only research diagnostics. Never fill financial inputs or normalized earnings."""
import copy
import math
from datetime import date

ANNUAL_SOURCE = 'https://www.hkexnews.hk/listedco/listconews/sehk/2026/0618/2026061800844.pdf'
DISCLOSURES = {'09988': [{
    'period': '2026-06-30', 'published_at': '2026-08-20', 'verified_at': '2026-10-28',
    'kind': '季度业绩', 'title': '阿里巴巴 2026 年 6 月季度业绩',
    'source': 'https://data.alibabagroup.com/ecms-files/1532295521/fa5d65fc-9b3e-4e82-a8fc-4ce1c3e2c407/Alibaba%20Group%20Announces%20June%20Quarter%202026%20Results.pdf',
}]}
SWEEPS = {'PE': ('peer_pe', '参考市盈率', '倍'), 'PS': ('peer_ps', '参考市销率', '倍'),
          'PB': ('peer_pb', '参考市净率', '倍'), 'PEG': ('target_peg', '参考 PEG', '倍'),
          'EV/EBITDA': ('peer_ev_ebitda', '参考 EV/EBITDA', '倍'),
          'DCF': ('wacc', '加权资本成本', '%'), '路径DCF': ('wacc', '加权资本成本', '%'),
          'DDM': ('cost_equity', '股权资本成本', '%'), 'PB-ROE': ('cost_equity', '股权资本成本', '%'),
          'RIM': ('cost_equity', '股权资本成本', '%')}


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def iso(value):
    try:
        return date.fromisoformat(str(value or '').replace('/', '-')[:10]).isoformat()
    except ValueError:
        return None


def freshness(stock, today=None):
    checked = iso(today) or date.today().isoformat()
    period = iso(stock.get('report_date'))
    if stock.get('disclosure_scan_id'):
        import json,local_store
        from filing_updates import discovery_freshness
        with local_store.connection() as c:
            row=c.execute("SELECT payload FROM records WHERE kind='disclosure_scan' AND id=?",(stock['disclosure_scan_id'],)).fetchone()
        if row:
            scan=json.loads(row[0]);day=iso(scan.get('checked_at'))
            if scan.get('code')==stock.get('code') and day and day<=checked:
                return discovery_freshness(stock,scan)
    records = [copy.deepcopy(r) for r in DISCLOSURES.get(str(stock.get('code')), [])
               if r['published_at'] <= checked and r['verified_at'] <= checked]
    newer = [r for r in records if period and r['period'] > period]
    return {'status': 'newer_disclosure' if newer else 'unverified',
            'financial_period': period, 'compared_at': checked, 'records': newer,
            'note': ('已发现晚于当前财务期间的官方披露，尚未纳入本次模型。季度数据不能直接替代全年数据；需完成期间、分部与股数口径核验。'
                     if newer else '尚未完成最新披露的完整性核对，不能据此认定当前财报已是最新。'),
            'scope': '仅比对已人工核验的公告目录；不是实时全市场披露扫描。核验日期随来源记录保留。'}


def earnings(stock):
    from input_alignment import conflicts, unknown_metadata
    keys = ('operating_ebit', 'net_income', 'ocf', 'capex')
    labels = ('营业利润', '归母净利润', '经营活动现金流净额', '资本开支现金支出')
    proof = stock.get('field_provenance') or {}
    rows = [{'label': label, 'value': stock.get(key) if finite(stock.get(key)) else None,
             'period': (proof.get(key) or {}).get('observation_period') or stock.get('report_date'),
             'currency': (proof.get(key) or {}).get('currency') or stock.get('financial_currency'),
             'source': (proof.get(key) or {}).get('source') or stock.get('data_source') or '来源待核验'}
            for key, label in zip(keys, labels)]
    out = {'period': stock.get('report_date'), 'currency': stock.get('financial_currency'), 'rows': rows,
           'normalized_profit': None, 'bridge': [], 'source': None,
           'note': '可持续利润尚未测算。报表归母利润、普通股利润、非 GAAP 利润不能自动互换；PE 与 PEG 共用盈利基础。',
           'cash_note': '现金流受营运资本与投资周期影响；单期现金差额不能证明盈利好坏，也不是 FCFF。'}
    from hk_reviewed_statements import DOCUMENTS
    doc = DOCUMENTS['09988']
    anchored = str(stock.get('code')) == '09988' and stock.get('report_date') == doc['period'] and stock.get('financial_currency') == 'CNY'
    for key, amount in {**doc['anchors'], 'capex': 126937000000, 'ordinary_income_adjustment': 2312000000}.items():
        anchored = anchored and finite(stock.get(key)) and abs(stock[key] - amount) <= 1
        anchored = anchored and key not in (stock.get('user_overrides') or []) and not (proof.get(key) or {}).get('user_supplied')
    if anchored:
        out['source'] = ANNUAL_SOURCE + '#page=183'
        out['bridge'] = [{'label': label, 'value': value * 1000000, 'kind': kind} for label, value, kind in (
            ('营业利润', 50150, 'start'), ('利息及投资收益净额', 87512, 'adjustment'),
            ('利息费用', -9793, 'adjustment'), ('其他收益净额', 1518, 'adjustment'),
            ('所得税费用', -30045, 'adjustment'), ('权益法投资损益', 2785, 'adjustment'),
            ('合并净利润', 102127, 'subtotal'), ('少数股东亏损归属调整', 1465, 'adjustment'),
            ('归母净利润', 103592, 'subtotal'), ('夹层权益增值转回', 2312, 'adjustment'),
            ('普通股股东净利润', 105904, 'total'))]
        out['note'] += ' 利息及投资收益净额较大，含不同性质的项目；缺少逐项税务及归属映射，不能直接从归母利润扣除后称为经常性利润。'
    end=iso(stock.get('report_date'))
    aligned = (bool(end) and not conflicts(stock, ['ocf', 'capex']) and not unknown_metadata(stock, ['ocf', 'capex'])
               and all(iso((proof.get(k) or {}).get('start'))
                       and iso((proof.get(k) or {})['start']) < end
                       and iso((proof.get(k) or {}).get('observation_period') or (proof.get(k) or {}).get('period')) == iso(stock.get('report_date'))
                       and ((proof.get(k) or {}).get('currency') or (proof.get(k) or {}).get('unit')) == stock.get('financial_currency')
                       and (proof.get(k) or {}).get('unit') in ('元','units',stock.get('financial_currency'))
                       for k in ('ocf', 'capex')))
    if not stock.get('is_financial') and (anchored or aligned) and all(finite(stock.get(k)) for k in ('ocf', 'capex')) and stock['capex'] >= 0:
        out['cash_difference'] = stock['ocf'] - stock['capex']
        out['cash_note'] = ('经营现金流低于资本开支，需核验投资回报和资金来源。' if out['cash_difference'] < 0 else '经营现金流覆盖当期资本开支，不等于可全部分配给股东。') + ' 此差额不是 FCFF，也未判断维持性与扩张性开支。'
    else:
        out['cash_difference'] = None
        out['cash_note'] += ' 金融机构不按此差额判断；其他公司需先补齐一致的期间、币种、单位与报表范围。'
    return out


def review(stock, assumptions, result, channel, calculate):
    sensitivities = []
    for model in result.get('models', []):
        name = model['model']
        if model.get('status') != 'ok' or name not in SWEEPS:
            continue
        key, label, unit = SWEEPS[name]
        center = assumptions.get(key)
        if not finite(center):
            continue
        values = [center - .01, center, center + .01] if unit == '%' else [center * .75, center, center * 1.25]
        rows = []
        for i, value in enumerate(values):
            a = copy.deepcopy(assumptions)
            a[key] = value
            try:
                changed = model if i == 1 else calculate(copy.deepcopy(stock), a, channel, locked_route=(result['category'], [name]))['models'][0]
                rows.append({'parameter_value': value, 'value': changed.get('value') if changed.get('status') == 'ok' and finite(changed.get('value')) else None,
                             'status': changed.get('status'), 'reason': changed.get('reason'), 'baseline': i == 1})
            except (ValueError, OverflowError) as exc:
                rows.append({'parameter_value': value, 'value': None, 'status': 'missing', 'reason': str(exc), 'baseline': i == 1})
        comparable = model.get('price_comparable') is True and model.get('currency') == result.get('quote_currency') and finite(stock.get('price')) and stock['price'] > 0
        sensitivities.append({'model': name, 'parameter': key, 'label': label, 'unit': unit,
                              'currency': model.get('currency'), 'rows': rows,
                              'quote': stock['price'] if comparable else None})
    return {'freshness': freshness(stock), 'earnings': earnings(stock), 'sensitivity': sensitivities,
            'sensitivity_note': '单变量重算：倍数为当前假设的 75% / 100% / 125%，折现率为当前假设 ±1 个百分点。其余输入固定；不是合理估值区间或概率分布。默认参数未按行业校准。',
            'dependency_note': 'PE 与 PEG 共用盈利基础；PB、PB-ROE 与 RIM 共用净资产基础。多个可计算模型不等于多项独立证据。DDM 仅反映股利情景，不能自动代表全部股东回报。'}


def markdown(review_data):
    """Export only recorded diagnostics; never recompute an old report."""
    if not review_data:
        return []
    f = review_data.get('freshness') or {}
    e = review_data.get('earnings') or {}
    lines = ['### 财报更新核对',
             '当前财务期末：'+str(f.get('financial_period') or '待核验')+'；目录比对日期：'+str(f.get('compared_at') or '未记录'),
             str(f.get('note') or ''), str(f.get('scope') or '')]
    for r in f.get('records', []):
        lines.append('- '+r['kind']+'期末 '+r['period']+'；公布 '+r['published_at']+'；来源核验 '+r['verified_at']+'；[官方披露]('+r['source']+')')
    lines += ['### 盈利质量', str(e.get('note') or ''), str(e.get('cash_note') or '')]
    if finite(e.get('cash_difference')):
        lines.append('经营现金流减资本开支：'+format(e['cash_difference']/1e8, ',.2f')+' 亿 '+str(e.get('currency'))+'（总额，不是 FCFF）。')
    if e.get('bridge'):
        lines += ['原文期末 '+str(e.get('period'))+'；[查看原文利润表]('+e['source']+')',
                  '| 利润对账项目 | 金额（亿 '+str(e.get('currency'))+'） | 行类型 |', '| --- | ---: | --- |']
        labels={'start':'起点','adjustment':'调整','subtotal':'小计','total':'最终合计'}
        lines += ['| '+r['label']+' | '+format(r['value']/1e8, ',.2f')+' | '+labels[r['kind']]+' |' for r in e['bridge']]
        lines.append('小计不重复相加；未推定可持续利润。')
    lines += ['### 模型分层与敏感性', str(review_data.get('dependency_note') or ''), str(review_data.get('sensitivity_note') or '')]
    if review_data.get('sensitivity'):
        lines += ['| 模型 / 参数 | 较低参数情景 | 当前假设 | 较高参数情景 |', '| --- | --- | --- | --- |']
        for s in review_data['sensitivity']:
            cells=[]
            for r in s['rows']:
                parameter=format(r['parameter_value']*(100 if s['unit']=='%' else 1), ',.2f')+s['unit']
                value=format(r['value'], ',.2f')+' '+str(s['currency'])+'/股' if finite(r.get('value')) else '无法计算（超出适用条件）'
                cells.append(parameter+' → '+value)
            lines.append('| '+s['model']+' / '+s['label']+' | '+' | '.join(cells)+' |')
    return lines
