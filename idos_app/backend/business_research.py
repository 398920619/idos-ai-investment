"""Deterministic, versioned business research. No network or language-model calls.

Financial statements are reference material, never silently converted into store or
customer economics. Missing values stay missing; manual inputs remain assumptions.
"""
import copy
import hashlib
import json
import math
import re
from datetime import datetime, timezone

SCHEMA = 'business-research/1'
CANVAS = {
    'customer_segments': ('客户细分', '谁使用、谁付款？分群、地区和支付能力有何证据？'),
    'value_proposition': ('价值主张', '满足什么需求？质量、价格、情感价值如何验证？'),
    'channels': ('渠道', '通过什么渠道成交？控制权、转化率和渠道成本如何？'),
    'customer_relationships': ('客户关系', '复购、留存和获客成本如何变化？是否依赖补贴？'),
    'revenue_streams': ('收入来源', '如何收费？成交额、净收入和授权收入分别是多少？'),
    'key_resources': ('关键资源', 'IP、品牌、技术、客户与数据归谁所有？'),
    'key_activities': ('关键活动', '哪些活动创造价值，哪些环节限制规模和质量？'),
    'key_partners': ('关键合作伙伴', '谁承担库存、资金与履约风险？议价权如何？'),
    'cost_structure': ('成本结构', '现金变动成本、固定成本、资本投入和规模台阶分别是多少？'),
}
STAGES = {'current': '当前状态', 'breakeven': '盈亏平衡状态', 'mature': '成熟状态'}
STAGE_NUMBERS = ('volume', 'unit_price', 'variable_cost_per_unit', 'fixed_cost',
    'cash_investment', 'periods_per_year', 'maintenance_capex', 'tax_cash',
    'working_capital_increase', 'capacity_units', 'expansion_base_volume',
    'step_volume', 'step_fixed_cost')
MARKET_NUMBERS = ('customers', 'frequency', 'net_spend', 'serviceable_ratio',
                  'som_share', 'capacity_revenue', 'target_year')
LABELS = {'volume': '期间销量', 'unit_price': '单位净收入', 'variable_cost_per_unit': '单位现金变动成本',
    'fixed_cost': '期间现金固定成本', 'cash_investment': '初始现金投入',
    'periods_per_year': '每年相同经营期间数', 'maintenance_capex': '期间维持性资本开支',
    'tax_cash': '期间现金税费', 'working_capital_increase': '期间营运资金增加',
    'capacity_units': '期间产能上限', 'expansion_base_volume': '既有容量',
    'step_volume': '每次扩张新增容量', 'step_fixed_cost': '每次扩张新增固定成本',
    'customers': '目标客户数', 'frequency': '期间购买频次', 'net_spend': '单次净收入',
    'serviceable_ratio': '可服务比例', 'som_share': '目标可获得份额',
    'capacity_revenue': '同期间渠道或产能收入上限', 'target_year': '目标年份'}
METRIC_LABELS = {'unit_contribution': '单位贡献利润', 'contribution_margin': '贡献利润率',
    'breakeven_volume': '盈亏平衡销量', 'breakeven_within_capacity': '盈亏平衡是否在产能上限内',
    'revenue': '期间净收入', 'expansion_steps': '所需扩张台阶数', 'step_fixed_cost': '扩张新增固定成本',
    'operating_profit': '期间现金经营利润', 'period_cash_proxy': '期间经营现金近似',
    'cash_payback_years': '静态现金回本期（年）', 'TAM': '潜在市场 TAM', 'SAM': '可服务市场 SAM',
    'demand_SOM': '目标份额假设对应收入', 'SOM': '受供给约束的可获得市场 SOM',
    'implied_share_of_SAM': '可获得市场占可服务市场比例'}


def _display(value, ratio=False):
    if value is None:
        return '未定义或无法计算'
    if type(value) is bool:
        return '是' if value else '否'
    if type(value) in (int, float):
        if ratio:
            return format(value, '.2%')
        precision = 4 if 0 < abs(value) < .01 else 2
        if 0 < abs(value) < .0001:
            return format(value, '.4g')
        return format(value, ',.' + str(precision) + 'f').rstrip('0').rstrip('.')
    return str(value)


def _has_basis(source):
    return bool(source and any(source.get(k) for k in ('source', 'quote', 'note')))


def _text(value, limit=4000):
    if value is None:
        return ''
    if not isinstance(value, str):
        raise ValueError('文字字段必须是文本')
    if len(value) > limit:
        raise ValueError('文字字段过长')
    return value.strip()


def _number(value, path, maximum=1e18, minimum=0):
    if value in (None, ''):
        return None
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(path + ' 必须是有限数值；缺失请留空')
    if value < minimum or value > maximum:
        raise ValueError(path + ' 超出允许范围')
    return value


def _issue(issues, path, message, severity='gap'):
    issues.append({'path': path, 'message': message, 'severity': severity})


def _source(value):
    if not isinstance(value, dict):
        raise ValueError('输入来源必须是对象')
    kind = value.get('kind', 'assumption')
    if kind not in ('reported', 'assumption'):
        raise ValueError('来源类型只能是 reported 或 assumption')
    result = {k: _text(value.get(k), 6000 if k == 'quote' else 2000)
              for k in ('source', 'title', 'date', 'quote', 'note')}
    result['kind'] = kind
    result['verification'] = ('用户提供的原文与数值，尚未独立核验' if kind == 'reported'
                              else '研究假设，不是已公布事实')
    if kind == 'reported' and not all(result[k] for k in ('source', 'date', 'quote')):
        raise ValueError('标记为已披露输入时，必须提供来源、日期和支持该数值的原文')
    return result


def _normalize(payload):
    if not isinstance(payload, dict):
        raise ValueError('商业研究输入必须是对象')
    if len(json.dumps(payload, ensure_ascii=False, allow_nan=True)) > 190000:
        raise ValueError('商业研究输入过大')
    c = payload.get('company') or {}
    if not isinstance(c, dict):
        raise ValueError('company 必须是对象')
    code = _text(c.get('code'), 30).upper()
    if code and not re.fullmatch(r'[A-Z0-9._-]{1,30}', code):
        raise ValueError('公司代码无效')
    company = {k: _text(c.get(k), 300) for k in ('name', 'currency', 'unit', 'period', 'report_version')}
    company['code'] = code
    company['template'] = c.get('template', 'retail')
    if company['template'] not in ('retail', 'financial'):
        raise ValueError('当前支持零售/订单经营模板；金融机构使用单独研究问题模板')
    sources = payload.get('sources') or {}
    if not isinstance(sources, dict) or len(sources) > 220:
        raise ValueError('sources 必须是路径到来源的对象，最多220项')
    result = {'company': company, 'canvas': {}, 'stages': {}, 'market': {},
              'sources': {_text(k, 180): _source(v) for k, v in sources.items()},
              'notes': _text(payload.get('notes'), 6000)}
    canvas = payload.get('canvas') or {}
    if not isinstance(canvas, dict):
        raise ValueError('canvas 必须是九格对象')
    for key in CANVAS:
        cell = canvas.get(key) or {}
        if not isinstance(cell, dict):
            raise ValueError('画布格必须是对象')
        evidence = cell.get('evidence') or []
        if not isinstance(evidence, list) or len(evidence) > 12:
            raise ValueError('每格证据最多12项')
        normalized = []
        for e in evidence:
            if not isinstance(e, dict):
                raise ValueError('证据必须包含来源和摘录')
            normalized.append({k: _text(e.get(k), 6000 if k in ('quote', 'claim') else 1500)
                               for k in ('source', 'title', 'date', 'quote', 'claim', 'classification')})
        result['canvas'][key] = {k: _text(cell.get(k)) for k in ('claim', 'variable', 'falsifier')}
        result['canvas'][key]['evidence'] = normalized
    stages = payload.get('stages') or {}
    if not isinstance(stages, dict):
        raise ValueError('stages 必须是对象')
    for key in STAGES:
        s = stages.get(key) or {}
        result['stages'][key] = _normalize_stage(s, company, 'stages.' + key)
    m = payload.get('market') or {}
    if not isinstance(m, dict):
        raise ValueError('market 必须是对象')
    for key in ('period', 'currency', 'revenue_basis', 'competition_basis', 'capability_basis', 'boundary'):
        result['market'][key] = _text(m.get(key), 4000)
    for key in MARKET_NUMBERS:
        value = _number(m.get(key), 'market.' + key, maximum=1 if key in ('serviceable_ratio', 'som_share') else 1e18)
        if key == 'target_year' and value is not None and (value != int(value) or not 1900 <= value <= 2200):
            raise ValueError('目标年份须为1900–2200之间的整数')
        result['market'][key] = value
    if payload.get('operating_detail') is not None:
        from business_detail import normalize
        result['operating_detail'] = normalize(payload['operating_detail'])
    if payload.get('industry_growth') is not None:
        from industry_growth import normalize
        result['industry_growth'] = normalize(payload['industry_growth'])
    # Immutable reference facts are reconstructed server-side by the API; callers
    # cannot promote arbitrary "reference_facts" into saved report facts.
    return result


def _normalize_stage(s, company, path, allow_cohorts=True):
    if not isinstance(s, dict):
        raise ValueError(path + ' 必须是对象')
    out = {k: _text(s.get(k) or company.get(k), 300) for k in ('period', 'currency', 'unit')}
    for key in STAGE_NUMBERS:
        out[key] = _number(s.get(key), path + '.' + key,
                           minimum=-1e18 if key == 'working_capital_increase' else 0)
    if out['periods_per_year'] is not None and not 0 < out['periods_per_year'] <= 366:
        raise ValueError('每年经营期间数须大于0且不超过366')
    out['assumptions'] = _text(s.get('assumptions'), 4000)
    cohorts = s.get('cohorts') or []
    if not isinstance(cohorts, list) or len(cohorts) > 12 or (cohorts and not allow_cohorts):
        raise ValueError('每阶段最多12个经营批次，不支持嵌套')
    out['cohorts'] = []
    if allow_cohorts:
        for i, row in enumerate(cohorts):
            item = _normalize_stage(row, out, path + '.cohorts.' + str(i), allow_cohorts=False)
            item['name'] = _text(row.get('name'), 100) or '批次' + str(i + 1)
            out['cohorts'].append(item)
    return out


def _provenance(path, sources):
    source = sources.get(path)
    if _has_basis(source):
        return source
    return {'kind': 'assumption', 'verification': '未提供依据的手工输入，仅作研究假设',
            'source': '', 'date': '', 'quote': '', 'note': ''}


def _calculation(rows, key, label, formula, inputs, result, unit, sources):
    if not math.isfinite(result) or abs(result) > 1e30:
        raise ValueError(label + '计算溢出，请核对数量级')
    row = {'key': key, 'label': label, 'formula': formula,
           'inputs': [{'path': p, 'value': v, 'provenance': _provenance(p, sources)} for p, v in inputs.items()],
           'result': result, 'unit': unit, 'classification': '确定性计算；可靠程度取决于输入及模型适用性'}
    rows.append(row)
    return result


def _steps(s, volume):
    extra = s.get('step_fixed_cost')
    if extra is None and any(s.get(k) is not None for k in ('expansion_base_volume', 'step_volume')):
        return None, None
    if extra in (None, 0):
        return 0, 0
    base, block = s.get('expansion_base_volume'), s.get('step_volume')
    if base is None or block is None or block <= 0:
        return None, None
    n = max(0, math.ceil((volume - base) / block))
    return n, n * extra


def _break_even(contribution, fixed, s):
    if contribution <= 0:
        return None, '单位贡献利润不为正，增加销量无法覆盖固定成本；须改变价格或成本结构'
    simple = fixed / contribution
    if _steps(s, 0)[0] is None:
        return None, '扩张台阶参数不完整，不能把未知新增固定成本视为零'
    if not s.get('step_fixed_cost'):
        return simple, ''
    base, block, cost = s['expansion_base_volume'], s['step_volume'], s['step_fixed_cost']
    if base is None or block is None or block <= 0:
        return None, '扩张台阶已填写，但既有容量或每次新增容量缺失，不能按固定成本不变外推'
    if simple <= base:
        return simple, ''
    surplus = contribution * block - cost
    need = fixed - contribution * base
    if surplus <= 0:
        return None, '每个扩张台阶的新增贡献不足以覆盖新增固定成本，既有容量内也未盈亏平衡'
    blocks = max(1, math.ceil(need / surplus - 1e-12))
    threshold = (fixed + blocks * cost) / contribution
    return threshold, '已计入扩张台阶；阈值按连续销量近似，实际订单须取可行整数并复算'


def _stage(key, s, sources, issues, rows):
    path = 'stages.' + key
    result = {'label': STAGES.get(key, s.get('name') or key), 'period': s['period'],
              'currency': s['currency'], 'unit': s['unit'], 'metrics': {},
              'assumptions': s.get('assumptions') or '',
              'sensitivity': [], 'cohorts': [], 'warnings': [], 'status': 'partial'}
    for i, cohort in enumerate(s.get('cohorts', [])):
        # Independent batches remain useful even when group aggregates are absent.
        co = _stage(key + '.cohorts.' + str(i), cohort, sources, issues, rows)
        co['name'] = cohort['name']
        result['cohorts'].append(co)
    if result['cohorts']:
        result['warnings'].append('批次分别计算，不自动加总成公司整体；须先确认覆盖范围、期间、币种和固定成本分摊')
    if not s.get('assumptions'):
        _issue(issues, path + '.assumptions', '说明经营范围、成本定义，以及达到该阶段的路径、投入和时间；不能默认成熟后改善')
    if not all(s[k] for k in ('period', 'currency', 'unit')):
        _issue(issues, path, '先填写经营期间、币种和经营单位，才能解释单位经济结果')
        return result
    if any(s.get(k) is None for k in ('unit_price', 'variable_cost_per_unit')):
        _issue(issues, path, '缺少单位净收入或单位现金变动成本；集团毛利率不能代替单店/单客资料')
        return result
    calc = lambda k, label, formula, fields, value, unit: _calculation(rows, path + '.' + k,
        result['label'] + ' · ' + label, formula,
        {path + '.' + f: s[f] for f in fields}, value, unit, sources)
    price, cost = s['unit_price'], s['variable_cost_per_unit']
    cm = calc('contribution', '单位贡献利润', '单位净收入 − 单位现金变动成本',
              ('unit_price', 'variable_cost_per_unit'), price - cost, s['currency'] + '/' + s['unit'])
    metrics = result['metrics']
    metrics['unit_contribution'] = cm
    if price > 0:
        metrics['contribution_margin'] = cm / price
    else:
        result['warnings'].append('单位净收入为零，贡献利润率无定义')
    if cm <= 0:
        result['warnings'].append('单位贡献利润不为正，不能依靠增加销量实现盈利')
    fixed, volume = s['fixed_cost'], s['volume']
    if fixed is not None:
        threshold, reason = _break_even(cm, fixed, s)
        metrics['breakeven_volume'] = threshold
        if reason:
            result['warnings'].append(reason)
        if threshold is not None:
            calc('breakeven_volume', '盈亏平衡销量',
                 '最小 q，使 q × 单位贡献利润 ≥ 固定成本 + 扩张台阶成本',
                 tuple(k for k in ('unit_price', 'variable_cost_per_unit', 'fixed_cost',
                                  'expansion_base_volume', 'step_volume', 'step_fixed_cost') if s[k] is not None),
                 threshold, s['unit'] + '/' + s['period'])
            cap = s.get('capacity_units')
            metrics['breakeven_within_capacity'] = None if cap is None else threshold <= cap
            if cap is not None and threshold > cap:
                result['warnings'].append('盈亏平衡销量超过已填产能/渠道上限，按当前条件不可实现')
            if s.get('step_fixed_cost'):
                result['warnings'].append('新增固定成本会使利润在扩张台阶处下降；首次达到盈亏平衡不保证所有更高销量都盈利')
    else:
        _issue(issues, path + '.fixed_cost', '缺少现金固定成本，不能计算经营利润和盈亏平衡销量')
    if volume is not None:
        metrics['revenue'] = calc('revenue', '期间净收入', '期间销量 × 单位净收入',
            ('volume', 'unit_price'), volume * price, s['currency'])
        if s['capacity_units'] is not None and volume > s['capacity_units']:
            result['warnings'].append('输入销量超过产能上限；此销量方案尚不可行')
        count, added = _steps(s, volume)
        metrics['expansion_steps'] = count
        if fixed is not None and added is not None:
            metrics['step_fixed_cost'] = added
            profit = calc('operating_profit', '期间经营利润',
                '销量 × (单位净收入 − 单位现金变动成本) − 固定成本 − 扩张台阶成本',
                tuple(k for k in ('volume', 'unit_price', 'variable_cost_per_unit', 'fixed_cost',
                                 'expansion_base_volume', 'step_volume', 'step_fixed_cost') if s[k] is not None),
                volume * cm - fixed - added, s['currency'])
            metrics['operating_profit'] = profit
            cash_fields = ('maintenance_capex', 'tax_cash', 'working_capital_increase')
            if all(s[k] is not None for k in cash_fields):
                cash = calc('period_cash_proxy', '期间经营现金近似',
                    '经营利润 − 现金税费 − 维持性资本开支 − 营运资金增加',
                    tuple(k for k in STAGE_NUMBERS if s[k] is not None),
                    profit - sum(s[k] for k in cash_fields), s['currency'])
                metrics['period_cash_proxy'] = cash
                result['warnings'].append('现金近似要求成本均为现金经营成本且不含重复税费/融资成本；不是完整FCFF或项目IRR')
                if s['cash_investment'] is not None and s['periods_per_year'] is not None:
                    metrics['cash_payback_years'] = (s['cash_investment'] / cash / s['periods_per_year'] if cash > 0 else None)
                    if cash <= 0:
                        result['warnings'].append('期间现金近似不为正，无法计算有限回本期')
                    else:
                        calc('cash_payback_years', '静态现金回本期',
                             '初始现金投入 ÷ 期间现金近似 ÷ 每年相同经营期间数',
                             tuple(k for k in STAGE_NUMBERS if s[k] is not None),
                             metrics['cash_payback_years'], '年')
                        result['warnings'].append('静态回本假设经营现金保持不变；没有计入爬坡、折现、扩张资本投入和现金时序')
                else:
                    _issue(issues, path + '.payback', '现金投入或每年经营期间数缺失，不能推导回本年限')
            else:
                _issue(issues, path + '.cash', '税费、维持性资本开支和营运资金增加须明确填写（无则填0），才计算现金近似与回本期')
            # Arithmetic stress tests, never called estimated demand elasticity.
            for field, multipliers in (('unit_price', (.9, 1.1)), ('volume', (.8, 1.2)),
                                       ('variable_cost_per_unit', (.9, 1.1))):
                for multiplier in multipliers:
                    scenario = {**s, field: s[field] * multiplier}
                    _, stair = _steps(scenario, scenario['volume'])
                    result['sensitivity'].append({'variable': field, 'change': multiplier - 1,
                        'operating_profit': scenario['volume'] * (scenario['unit_price'] - scenario['variable_cost_per_unit']) - fixed - stair,
                        'capacity_feasible': None if s['capacity_units'] is None else scenario['volume'] <= s['capacity_units'],
                        'note': '其他输入固定的算术敏感性，不代表真实价格弹性或预测概率'})
            result['status'] = 'calculated_with_assumptions'
        elif added is None:
            _issue(issues, path + '.expansion', '扩张台阶参数不完整，不能假设扩张成本为零')
    else:
        _issue(issues, path + '.volume', '缺少期间销量；仅计算单位贡献和可用的盈亏阈值')
    if key == 'mature':
        result['warnings'].append('成熟状态不是乐观情景；须计入竞争、价格压力、维护投入与扩张后的回报变化')
    return result


def _market(m, sources, issues, rows):
    result = {'status': 'partial', 'metrics': {}, 'warnings': [],
        'definitions': {'TAM': '已定义市场边界内的全部潜在需求',
                        'SAM': '受产品、地区、法规和服务能力约束的可服务市场，不等于已满足需求',
                        'SOM': '考虑竞争、渠道、资源后在指定期限现实可获得的部分，不等于当前收入'}}
    if not all(m.get(k) for k in ('period', 'currency', 'boundary')):
        _issue(issues, 'market', '市场规模须先定义期间、币种、产品/地区/客户边界')
        return result
    if m['revenue_basis'] != 'net_revenue':
        _issue(issues, 'market.revenue_basis', '当前只计算同口径净收入市场，GMV、零售额和授权收入不能混算')
        return result
    if any(m[k] is None for k in ('customers', 'frequency', 'net_spend')):
        _issue(issues, 'market.TAM', '缺少客户数、期间频次或单次净收入，不能推算TAM')
        return result
    calc = lambda key, label, formula, fields, value: _calculation(rows, 'market.' + key,
        label, formula, {'market.' + f: m[f] for f in fields}, value, m['currency'], sources)
    tam = calc('TAM', '潜在市场 TAM', '目标客户数 × 期间购买频次 × 单次净收入',
               ('customers', 'frequency', 'net_spend'), m['customers'] * m['frequency'] * m['net_spend'])
    result['metrics']['TAM'] = tam
    if m['serviceable_ratio'] is None:
        _issue(issues, 'market.SAM', '缺少可服务比例；需解释地区、产品和法规限制，不能以已满足需求代替')
        return result
    sam = calc('SAM', '可服务市场 SAM', 'TAM × 可服务比例',
               ('customers', 'frequency', 'net_spend', 'serviceable_ratio'), tam * m['serviceable_ratio'])
    result['metrics']['SAM'] = sam
    if m['som_share'] is None or m['target_year'] is None:
        _issue(issues, 'market.SOM', '缺少可获得份额或目标年份；不能直接假设拿到市场1%')
        return result
    years = set(re.findall(r'(?<!\d)(?:19|20|21)\d{2}(?!\d)', m['period']))
    if years and str(int(m['target_year'])) not in years:
        _issue(issues, 'market.target_year', '目标年份与市场测算期间不一致；不能直接用当前市场推成未来SOM')
        return result
    demand_som = sam * m['som_share']
    result['metrics']['demand_SOM'] = calc('demand_SOM', '份额假设对应收入', 'SAM × 目标可获得份额',
        ('customers', 'frequency', 'net_spend', 'serviceable_ratio', 'som_share'), demand_som)
    if not m['competition_basis'] or not m['capability_basis']:
        _issue(issues, 'market.SOM', '份额缺少竞争和执行能力依据，仅展示份额假设对应收入，不称为可实现SOM')
        return result
    if m['capacity_revenue'] is None:
        _issue(issues, 'market.capacity_revenue', '缺少同期间渠道/产能上限；SOM仍是条件估计')
        result['warnings'].append('尚无供给侧上限校验，不能确认可获得规模')
        return result
    som = min(demand_som, m['capacity_revenue'])
    result['metrics']['SOM'] = calc('SOM', '受供给约束的 SOM', 'min(SAM × 目标份额, 同期间渠道/产能收入上限)',
        tuple(k for k in MARKET_NUMBERS if m[k] is not None), som)
    result['metrics']['implied_share_of_SAM'] = som / sam if sam > 0 else None
    result['status'] = 'calculated_with_assumptions'
    result['warnings'].append('份额和需求都属于条件测算，文字依据尚需人工核验；不是销量承诺')
    if demand_som > m['capacity_revenue']:
        result['warnings'].append('份额目标超过渠道/产能收入上限，已按上限约束；须解释扩产资金和时间')
    return result


def build(payload):
    """Pure build; deep-normalizes inputs and returns formula/input/result chains."""
    normalized = _normalize(payload)
    issues, calculations = [], []
    result = {'schema_version': SCHEMA, 'input': normalized,
              'company': normalized['company'], 'canvas': [], 'ue': {},
              'calculations': calculations, 'issues': issues, 'ai_called': False,
              'note': '可复算的研究工作底稿；用户输入和摘录未经独立核验，不产生交易或仓位建议'}
    for key, (title, question) in CANVAS.items():
        cell = normalized['canvas'][key]
        complete = all(cell.get(k) for k in ('claim', 'variable', 'falsifier')) and any(
            e.get('source') and e.get('quote') for e in cell['evidence'])
        result['canvas'].append({'key': key, 'title': title, 'question': question, **cell,
             'status': '有材料待检验' if complete else '待补充',
             'classification': '研究判断，原文摘录与推论分别复核'})
        if not complete:
            _issue(issues, 'canvas.' + key, question)
    if normalized['company']['template'] == 'financial':
        result['ue'] = {'status': 'not_applicable', 'reason': '银行/保险不能套用订单贡献利润UE；应分析净息差、信用损失、资本占用、成本收入比及风险调整收益',
                        'questions': ['分业务收入和信用成本是否同口径？', '资本充足约束下增长需要多少资本？',
                                      '风险调整资本收益能否覆盖资本成本？']}
        result['market'] = {'status': 'not_applicable', 'reason': '金融业务的资产规模、保费、成交额与净收入不是同一市场口径；另建金融分业务测算'}
    else:
        for key in STAGES:
            result['ue'][key] = _stage(key, normalized['stages'][key], normalized['sources'], issues, calculations)
        result['market'] = _market(normalized['market'], normalized['sources'], issues, calculations)
        units = {normalized['stages'][key]['unit'] for key in STAGES if normalized['stages'][key]['unit']}
        currencies = {normalized['stages'][key]['currency'] for key in STAGES if normalized['stages'][key]['currency']}
        if len(units) > 1 or len(currencies) > 1:
            _issue(issues, 'stages.comparison', '三个阶段的经济单位或币种不同，仅分别计算，不能直接比较阶段改善幅度')
    for path in sorted({i['path'] for c in calculations for i in c['inputs']}):
        if not _has_basis(normalized['sources'].get(path)):
            _issue(issues, path, '已参与计算，但尚无来源或假设说明；结果只作为未证实的手工假设', 'assumption')
    result['summary'] = {'calculation_count': len(calculations),
                         'canvas_with_material_count': sum(c['status'] == '有材料待检验' for c in result['canvas']),
                         'evidence_gaps': sum(i['severity'] == 'gap' for i in issues),
                         'unattributed_inputs': sum(i['severity'] == 'assumption' for i in issues)}
    result['status'] = ('not_applicable' if normalized['company']['template'] == 'financial'
                        else 'partial' if result['summary']['evidence_gaps'] else 'ready_for_review')
    if 'operating_detail' in normalized:
        from business_detail import analyse
        result['operating_detail'] = analyse(normalized)
    if 'industry_growth' in normalized:
        from industry_growth import analyse
        result['industry_growth'] = analyse(normalized['industry_growth'], normalized['company']['template'] == 'financial')
    result['content_hash'] = hashlib.sha256(json.dumps(normalized, ensure_ascii=False,
        sort_keys=True, allow_nan=False).encode()).hexdigest()
    return result


def default_input(code='', report=None):
    """No invented unit economics; report excerpts are research leads, not facts."""
    report = report or {}
    company = report.get('company') or {}
    stock = (report.get('snapshot') or {}).get('stock') or {}
    financial_currency = stock.get('financial_currency') or stock.get('reporting_currency') or ''
    name = str(company.get('name') or code)
    financial_text = (str(company.get('industry') or stock.get('industry') or stock.get('sector') or '') + name).lower()
    financial = bool(stock.get('is_financial')) or any(k in financial_text for k in ('银行', '保险', 'bank', 'insurance'))
    p = {'company': {'code': str(company.get('code') or code).upper(), 'name': name,
                    'currency': financial_currency, 'unit': '',
                    'period': '',
                    'report_version': str(report.get('version') or ''),
                    'template': 'financial' if financial else 'retail'},
         'canvas': {key: {'claim': '', 'evidence': [], 'variable': '', 'falsifier': ''} for key in CANVAS},
         'stages': {}, 'market': {key: None for key in MARKET_NUMBERS}, 'sources': {},
         'notes': '已有财报截止日：' + str(company.get('report_date') or '未记录') + '；具体经营期间须另行填写，财报截止日不能替代销量/成本覆盖期间'}
    for key in STAGES:
        p['stages'][key] = {**{field: None for field in STAGE_NUMBERS}, 'period': '',
                             'currency': financial_currency, 'unit': '', 'assumptions': '', 'cohorts': []}
    p['market'].update(period='', currency=financial_currency, revenue_basis='net_revenue',
                       boundary='', competition_basis='', capability_basis='')
    mapping = {'customer_segments': ('客户', '消费者', '用户'), 'value_proposition': ('情绪', '情感', '产品质量', '差异化', '性价比', '购买动机', '使用体验'),
        'channels': ('门店', '渠道', '线上', '直营'), 'customer_relationships': ('复购', '留存', '会员'),
        'revenue_streams': ('收入', '收费', '授权'), 'key_resources': ('IP', '品牌', '专利', '技术'),
        'key_activities': ('设计', '供应链', '生产', '研发'), 'key_partners': ('供应商', '合作', '加盟'),
        'cost_structure': ('成本', '租金', '费用', '库存')}
    # Existing claims guide research but are explicitly not promoted to disclosure.
    for section in report.get('sections') or []:
        title = str(section.get('title') or '')
        business_sections = ('商业模式与价值链', '产品、地区、渠道与经营驱动', '行业、竞争与市场边界',
                             '商业模式', '经营模式', '产品与客户', '行业与竞争')
        for evidence in section.get('evidence') or []:
            claim = str(evidence.get('claim') or '')
            quote = str(evidence.get('supporting_quote') or '')
            if not claim or not evidence.get('source') or not quote:
                continue
            matched = [k for k, terms in mapping.items() if any(t in claim for t in terms)
                       and (title in business_sections or (k == 'cost_structure' and title == '财务质量与资本配置'))]
            for key in matched:
                cell = p['canvas'][key]
                if len(cell['evidence']) >= 2:
                    continue
                cell['evidence'].append({'source': str(evidence['source']),
                    'title': str(section.get('title') or ''), 'date': str(evidence.get('as_of') or ''),
                    'quote': quote[:6000], 'claim': claim[:4000],
                    'classification': '历史报告研究线索，推论与原文仍须复核'})
                if not cell['claim']:
                    cell.update(claim='待复核线索：' + claim[:3900],
                                variable=str(evidence.get('variable') or '')[:4000],
                                falsifier=str(evidence.get('falsifier') or '')[:4000])
    return p


def reference_facts(report):
    if not report:
        return []
    stock = (report.get('snapshot') or {}).get('stock') or {}
    fields = ('revenue', 'net_income', 'ocf', 'capex', 'total_assets', 'equity')
    field_labels = {'revenue': '集团营业收入', 'net_income': '归母净利润', 'ocf': '集团经营现金流',
                    'capex': '集团资本开支', 'total_assets': '集团总资产', 'equity': '集团权益'}
    output = []
    for key in fields:
        value = stock.get(key)
        if type(value) in (int, float) and math.isfinite(value):
            output.append({'key': key, 'label': field_labels[key], 'value': value, 'period': report.get('company', {}).get('report_date'),
                'currency': stock.get('financial_currency') or stock.get('reporting_currency'),
                'provenance': copy.deepcopy((stock.get('field_provenance') or {}).get(key)),
                'classification': '原保存报告快照，未在本次重新获取或核验',
                'report_version': report.get('version'),
                'note': '集团财务数据，仅供参考，不能代替单店、单客或订单UE输入'})
    return output


def render_summary(model):
    """Short report presentation of frozen results; never recompute the model."""
    c=model['company']
    lines=['### 商业模式九格画布 · 摘要',
           '经营研究属于有条件的工作底稿；原文定位、参数假设与研究推论须分别核验。完整画布和逐项计算见完整报告。']
    for cell in model['canvas']:
        claim=cell.get('claim') or cell['question']
        if len(claim)>180:claim=claim[:180]+'…（完整内容见底稿）'
        lines.append('- '+cell['title']+'：'+claim)
    lines += ['### 三阶段单位经济 UE',
              '公式：单位贡献=单位净收入−单位现金变动成本；经营结果=交易量×单位贡献−固定成本−扩张新增费用。',
              '金额币种：'+(c.get('currency') or '未声明')+'；经济单位：'+(c.get('unit') or '未声明')]
    if model['ue'].get('status')=='not_applicable':
        lines.append(model['ue']['reason'])
    else:
        stages=[model['ue'][k] for k in STAGES]
        table = ['| 项目 | 当前状态 | 盈亏平衡状态 | 成熟状态 |', '|---|---|---|---|',
                  '| 期间 | '+' | '.join(s.get('period') or '未提供' for s in stages)+' |',
                  '| 币种与单位 | '+' | '.join((s.get('currency') or '未声明')+' / '+(s.get('unit') or '未声明') for s in stages)+' |']
        for key in ('unit_contribution','revenue','operating_profit','breakeven_volume','period_cash_proxy','cash_payback_years'):
            table.append('| '+METRIC_LABELS[key]+' | '+' | '.join(_display(s['metrics'].get(key)) for s in stages)+' |')
        lines.append('\n'.join(table))
        for s in stages:
            lines.append('- '+s['label']+'：'+(s.get('assumptions') or '尚未说明实现路径和时限；不能视为能够达到'))
            if s.get('warnings'):lines.append('  约束：'+'；'.join(s['warnings']))
    lines += ['### TAM / SAM / SOM', '市场规模按所声明期间、币种和净收入口径计算；SAM是可服务市场，SOM是受竞争和供给约束的条件估计。']
    market=model['market']
    for key in ('TAM','SAM','demand_SOM','SOM'):
        lines.append('- '+METRIC_LABELS[key]+'：'+_display(market.get('metrics',{}).get(key)))
    if market.get('reason'):lines.append(market['reason'])
    if market.get('warnings'):lines.append('约束：'+'；'.join(market['warnings']))
    if model.get('industry_growth'):
        growth=model['industry_growth'];lines.append('### 行业增长推导摘要')
        for s in growth['scenarios'].values():
            if s['rows']:lines.append(s['label']+'：行业CAGR '+_display(s['market_cagr'],True)+'；公司收入CAGR '+_display(s['revenue_cagr'],True)+'；条件企业价值 '+_display(s['enterprise_value']))
        lines.append('行业边界：'+growth['input']['boundary']+'；全部年度、来源与FCFF输入见完整经营报告。')
    lines.append('### 数据与假设状态')
    for key in STAGES:
        data=model['input']['stages'][key]
        fields=[LABELS[k]+'='+_display(data[k]) for k in ('volume','unit_price','variable_cost_per_unit','fixed_cost') if data.get(k) is not None]
        if fields:lines.append('- '+STAGES[key]+'输入：'+'；'.join(fields))
    sources=list(dict.fromkeys(s.get('source') for s in model['input'].get('sources',{}).values() if s.get('source')))
    lines.append('数值来源：'+('；'.join(sources) if sources else '未提供可独立核验的数值出处，结果仅反映手工研究假设'))
    for issue in model.get('issues',[])[:6]:lines.append('- '+issue['message'])
    if len(model.get('issues',[]))>6:lines.append('其余缺口、全部输入、来源和算式见完整经营底稿。')
    if model.get('operating_detail'):
        detail=model['operating_detail']; cash=detail.get('cash_path', {})
        lines += ['### 经营明细与动态现金路径摘要',
                  detail.get('reason') or '三阶段成本/驱动明细独立核对，未自动替换UE；完整来源与逐月输入见完整底稿。',
                  '现金路径状态：'+str(cash.get('status', '不适用'))+'；期末现金：'+_display(cash.get('summary', {}).get('ending_cash')),
                  '融资不计入项目回本；缺月、缺数不插值。']
    return '\n\n'.join(lines)


def render_markdown(model):
    """One frozen business output reused by HTML/PDF/Word exports."""
    c = model['company']
    lines = ['## 商业模式、市场与三阶段单位经济',
        '公司：' + str(c.get('name') or c.get('code')) + '（' + str(c.get('code')) + '）',
        '绑定报告版本：' + str(c.get('report_version') or '独立工作底稿'),
        '工作底稿指纹：' + str(model.get('content_hash', '')), model['note'],
        '### 商业模式九格画布']
    for cell in model['canvas']:
        lines.extend(['#### ' + cell['title'], '研究问题：' + cell['question'],
            '研究判断：' + (cell['claim'] or '尚未形成判断'),
            '影响变量：' + (cell['variable'] or '待明确'),
            '失效条件：' + (cell['falsifier'] or '待明确')])
        for evidence in cell['evidence']:
            lines.extend(['材料分类：' + (evidence.get('classification') or '用户提供材料，待核验'),
                '来源：' + evidence.get('source', '') + '；日期：' + (evidence.get('date') or '未记录'),
                '原文摘录：' + (evidence.get('quote') or '未提供')])
    lines.append('### 三阶段单位经济 UE')
    if model['ue'].get('status') == 'not_applicable':
        lines.append(model['ue']['reason'])
    else:
        for key in STAGES:
            stage = model['ue'][key]
            lines.extend(['#### ' + stage['label'],
                '期间：' + stage['period'] + '；币种：' + stage['currency'] + '；单位：' + stage['unit'],
                '状态：' + ('已按输入计算，假设尚待证实' if stage['status'] == 'calculated_with_assumptions' else '输入不完整，保留可计算部分'),
                '阶段演进假设/条件/时限：' + (stage.get('assumptions') or '尚未说明当前状态如何演进到该状态')])
            for metric, value in stage['metrics'].items():
                lines.append('- ' + METRIC_LABELS.get(metric, metric) + '：' + _display(value, metric == 'contribution_margin'))
            lines.extend('- ' + w for w in stage['warnings'])
            for scenario in stage['sensitivity']:
                lines.append('- 算术敏感性：' + LABELS.get(scenario['variable'], scenario['variable']) + '变化' +
                    format(scenario['change'], '.0%') + '；经营利润=' + _display(scenario['operating_profit']) + '；' + scenario['note'])
            for cohort in stage.get('cohorts', []):
                lines.append('##### 批次 ' + cohort['name'])
                lines.append('期间：' + cohort['period'] + '；币种：' + cohort['currency'] + '；单位：' + cohort['unit'])
                lines.append('批次假设：' + (cohort.get('assumptions') or '未说明；批次输入仍需核验'))
                for metric, value in cohort['metrics'].items():
                    lines.append('- ' + METRIC_LABELS.get(metric, metric) + '：' + _display(value, metric == 'contribution_margin'))
                lines.extend('- ' + w for w in cohort['warnings'])
    lines.append('### TAM / SAM / SOM')
    market = model['market']
    if market.get('reason'):
        lines.append(market['reason'])
    lines.append('状态：' + ('已按研究假设计算，份额可实现性待核验' if market.get('status') == 'calculated_with_assumptions'
                            else '部分测算或不适用，缺口见后文'))
    market_input = model['input']['market']
    lines.extend(['市场边界：' + (market_input.get('boundary') or '未填写'),
                  '期间：' + (market_input.get('period') or '未填写') + '；币种：' + (market_input.get('currency') or '未填写'),
                  '竞争依据：' + (market_input.get('competition_basis') or '未填写'),
                  '执行能力依据：' + (market_input.get('capability_basis') or '未填写')])
    for key, definition in market.get('definitions', {}).items():
        lines.append('- ' + key + '：' + definition)
    for key, value in market.get('metrics', {}).items():
        lines.append('- ' + METRIC_LABELS.get(key, key) + '：' + _display(value, key == 'implied_share_of_SAM'))
    lines.extend('- ' + w for w in market.get('warnings', []))
    lines.append('### 计算、输入与来源')
    for calc in model['calculations']:
        lines.extend(['#### ' + calc['label'], '公式：' + calc['formula'],
                      '结果：' + _display(calc['result']) + ' ' + calc['unit'], calc['classification']])
        for item in calc['inputs']:
            source = item['provenance']
            lines.append('- 输入 ' + LABELS.get(item['path'].split('.')[-1], item['path']) + '（' + item['path'] + '）=' + _display(item['value']) + '；' + source['verification'] +
                '；来源：' + (source.get('source') or '未提供') + '；日期：' + (source.get('date') or '未提供') +
                '；摘录/假设说明：' + (source.get('quote') or source.get('note') or '未提供'))
    lines.append('### 未解决问题')
    lines.extend('- ' + item['path'] + '：' + item['message'] for item in model['issues'])
    if model.get('operating_detail'):
        from business_detail import markdown
        lines.append(markdown(model))
    if model.get('industry_growth'):
        from industry_growth import markdown
        lines.append(markdown(model['industry_growth']))
    return '\n\n'.join(lines)
