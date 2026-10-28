"""Research arithmetic with explicit input provenance, periods and unresolved causes."""
import math


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def build_financial_quality(stock):
    """Never infer missing expenses, audit status, or future cash quality from a ratio."""
    cards, gaps = [], []
    period = stock.get('report_date')
    currency = stock.get('financial_currency')
    unit = stock.get('financial_units') or '原接口金额单位（未声明缩放）'

    def entry(key, record=None):
        record = stock if record is None else record
        meta = (record.get('field_provenance') or {}).get(key) or {}
        return {'key': key, 'value': record.get(key),
                'period': meta.get('observation_period') or meta.get('period') or record.get('report_date') or str(record.get('year') or ''),
                'currency': meta.get('currency') or record.get('financial_currency') or record.get('currency') or currency,
                'unit': meta.get('unit') or record.get('financial_units') or unit,
                'source': meta.get('source') or record.get('data_source') or stock.get('data_source') or '来源未声明',
                'verification': meta.get('kind') or '接口值，尚未独立核验'}

    def card(key, title, keys, formula, compute, interpretation, required_check,
             out_unit=None, significance='material', predicate=None):
        inputs = [entry(k) for k in keys]
        missing = [i['key'] for i in inputs if not _number(i['value'])]
        mismatches = []
        for dimension in ('period', 'currency', 'unit'):
            values = {i[dimension] for i in inputs if i[dimension]}
            if len(values) > 1:
                mismatches.append(dimension)
        values = [i['value'] for i in inputs]
        invalid = bool(not missing and predicate and not predicate(values))
        if missing or mismatches or invalid:
            reason = ('缺少 ' + '、'.join(missing)) if missing else ('输入口径不一致：' + '、'.join(mismatches)) if mismatches else '分母或输入范围不适用'
            gaps.append({'id': key, 'question': title, 'reason': reason, 'needed': required_check})
            return
        value = compute(values)
        if not _number(value):
            return
        cards.append({'id': key, 'title': title, 'value': value,
                      'unit': out_unit or unit, 'currency': currency if not out_unit else None,
                      'period': period, 'formula': formula, 'inputs': inputs,
                      'status': 'arithmetic_only', 'importance': significance,
                      'interpretation': interpretation, 'verification_needed': required_check,
                      'assumptions': ['同一快照中未逐字段声明的单位和期间沿用财报快照；仍需原文核对'],
                      'verification': '根据接口输入计算；不是审计意见，也不代表因果关系已经验证'})

    card('cash_profit_gap', '利润到现金：尚需解释的差额', ['ocf', 'net_income_consolidated'],
         '经营现金流 − 合并净利润', lambda v: v[0] - v[1],
         '差额可能来自折旧、股权激励、营运资金、税费和其他调整；差额为正本身不能证明盈利质量优良。',
         '逐项核对现金流量表调节项目；合并经营现金流必须与合并净利润比较，不能混用归母净利润。',
         significance='decision_critical')
    card('cash_conversion', '合并利润的现金实现率', ['ocf', 'net_income_consolidated'],
         '经营现金流 ÷ 合并净利润', lambda v: v[0] / v[1],
         '仅在合并净利润为正时展示；应结合连续年度以及预收、应付的暂时变动解释。',
         '比较连续年度现金流调节表和营运资金，检验现金释放能否重复。', out_unit='倍', predicate=lambda v: v[1] > 0)
    card('cash_after_capex', '经营现金能否覆盖现金资本支出', ['ocf', 'capex'],
         '经营现金流 − 现金资本支出', lambda v: v[0] - v[1],
         '这是资本支出覆盖差额，不自动等于FCFF；负值可能来自扩张，也可能来自经营压力。',
         '拆分维护与扩张投入，核对租赁再投资、收购支出及项目投产后的回报。',
         significance='decision_critical', predicate=lambda v: v[1] >= 0)
    card('gross_margin_computed', '产品组合与成本：计算毛利率', ['gross_profit', 'revenue'],
         '毛利 ÷ 收入 × 100', lambda v: v[0] / v[1] * 100,
         '需要用价格、成本、产品及地区结构解释变动，不能由单期毛利率直接判定品牌壁垒。',
         '取得同口径前期和分部毛利率，区分结构变化与同产品毛利变化。', out_unit='%', predicate=lambda v: v[1] > 0)
    card('parent_margin', '归母净利润占收入比重', ['net_income', 'revenue'],
         '归母净利润 ÷ 收入 × 100', lambda v: v[0] / v[1] * 100,
         '该比率包含所得税、非经营损益及少数股东影响，不能替代经营利润率。',
         '拆分费用率、税率、一次性损益和合并范围变化。', out_unit='%', predicate=lambda v: v[1] > 0)
    card('sbc_intensity', '股权激励的经济成本', ['stock_compensation', 'revenue'],
         '股权激励费用 ÷ 收入 × 100', lambda v: v[0] / v[1] * 100,
         '非现金费用仍有股东经济成本；需结合新增股份、回购成本和激励条件，避免重复扣减。',
         '核对已授予与已确认费用、稀释股数及公司调整后利润口径。', out_unit='%', predicate=lambda v: v[1] > 0 and v[0] >= 0)

    # Providers serialize calendar years as strings as well as integers. Do not
    # mutate the saved snapshot or borrow current-period field provenance.
    history = []
    for row in stock.get('history') or []:
        if not isinstance(row, dict):
            continue
        year = str(row.get('year', ''))
        if len(year) == 4 and year.isdigit() and 1900 <= int(year) <= 2200:
            history.append({**row, 'year': int(year)})
    history.sort(key=lambda h: h['year'])
    if len(history) >= 2:
        before, after = history[-2:]
        for key, title in [('revenue', '收入增长'), ('net_income', '归母净利润增长'), ('inventory', '存货增长'), ('accounts_receivable', '应收账款增长')]:
            old, new = before.get(key), after.get(key)
            inputs = [entry(key, before), entry(key, after)]
            comparable = after['year'] == before['year'] + 1 and all(len({i[d] for i in inputs if i[d]}) <= 1 for d in ('unit', 'currency'))
            if _number(old) and old > 0 and _number(new) and comparable:
                cards.append({'id': key + '_growth', 'title': title, 'value': (new / old - 1) * 100,
                              'unit': '%', 'currency': None, 'period': str(before['year']) + ' → ' + str(after['year']),
                              'formula': '(本期数 ÷ 上期数 − 1) × 100', 'inputs': inputs,
                              'status': 'arithmetic_only', 'importance': 'material',
                              'interpretation': '增长是观察结果；销量、价格、并表和汇率贡献尚须分别解释。' if key in ('revenue', 'net_income') else '须与同期间收入、销售成本及周转情况联合判断，不能把余额增长直接判为恶化。',
                              'verification_needed': '确认完整年度、重述、合并范围与币种可比；年度标签相邻不自动证明口径一致。',
                              'assumptions': ['按接口年度标签比较；未自动消除汇率、收购和重述影响'],
                              'verification': '算术推导，原始财报口径尚未独立核验'})
            else:
                gaps.append({'id': key + '_growth', 'question': title, 'reason': '缺少可比较的相邻年度正基数或币种、单位不一致', 'needed': '取得同口径至少两年数据；负基数不报告误导性增长百分比。'})
    else:
        gaps.append({'id': 'growth_bridge', 'question': '增长从哪里来？', 'reason': '缺少可比较的两年历史', 'needed': '同口径年度收入、利润，并进一步拆解销量、价格、结构、新店、同店、地区和汇率。'})
    for key, question, needed in [
        ('inventory_quality', '库存是否隐藏损失？', '需要存货库龄、跌价准备、折扣与销售成本；没有这些资料不推导库存健康程度。'),
        ('nonrecurring', '利润是否依赖一次性项目？', '需要非经营及一次性损益、税务调整与公司调整后利润调节表。'),
        ('capital_returns', '扩张是否创造股东价值？', '需要项目投入、开业批次、单店利润、回收期及同口径投入资本；不把集团利润增长等同项目回报。'),
        ('leases', '租赁与回购是否被现金流掩盖？', '核对租赁新增、支付及负债，回购与稀释，避免与估值中的租赁处理重复。'),
    ]:
        gaps.append({'id': key, 'question': question, 'reason': '结构化快照不能独立解释该问题', 'needed': needed})
    return {'schema': 'financial-quality/1', 'cards': cards, 'gaps': gaps,
            'limitations': ['可信度来自输入核验与因果证据，不由指标数量或数值好坏打分。', '金融企业的经营现金流及资本投入具有行业特殊性，通用现金转换比率不直接用于银行质量评价。']}
