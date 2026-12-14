"""Point-in-time HK DCF evidence, isolated from current models and historical DDM.

Enterprise scenarios are deliberately conditional reported-basis experiments.
No per-share result is emitted without a reviewed common-equity bridge; issued
shares are evidence only, not a silently accepted valuation denominator.
"""
import datetime as dt
import math
from copy import deepcopy

from financial_derivation import derive
from historical_research import verified_document, DISCLOSURES as POPMART
from upgrade.engine import evaluate_base
import historical_fx
import hk_dcf_facts
from hk_historical_sources import TENCENT, ALIBABA

SCENARIOS = {'悲观': {'growth': .02, 'wacc': .12}, '中性': {'growth': .05, 'wacc': .10},
             '乐观': {'growth': .08, 'wacc': .09}, '压力': {'growth': -.05, 'wacc': .14}}
BASE = {'years': 5, 'terminal_growth': .02, 'cashflow_basis': 'derived'}
WORKING = ('wc_receivables', 'wc_inventory', 'wc_prepaid', 'wc_payables',
           'wc_other_payables', 'wc_other_tax', 'wc_deferred')
REQUIRED = ('operating_ebit', 'pretax_profit', 'income_tax_expense',
            'cash_generated_operations', 'ppe_cash', 'intangible_cash', 'land_cash',
            'right_of_use_additions', 'depreciation', 'amortization', *WORKING)
BRIDGE_GAPS = [
    '普通股权益桥接未完成：需核验同期全部融资负债（含租赁）、可用现金及非经营资产价值；不直接采用公司净现金指标',
    '少数股东权益及其他优先索偿尚未完成价值口径调整，不能用账面值或零值代替',
    '已发行股数仅为原始资料；库存股、待注销回购及奖励计划持股尚未核验，不能直接作为每股DCF分母',
]
ALI_GAPS = [
    '虽已分离物业设备折旧，土地经营租赁费用与减值仍未逐项拆分，不能将现金流表混合项作为折旧加回',
    '营运资金变动包含长期授权版权、所得税和其他资产负债；经营再投资及租赁口径尚未完成对齐',
    '经营利润、非现金减值、经营税率与非经营现金流尚未形成完整桥接；经营现金流减资本支出不等同FCFF',
]


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _row(code, disclosure, facts):
    d = disclosure
    period = d.get('report_date', f"{d['year']}-12-31")
    inputs, provenance = {}, {}
    multiplier, unit = (1000,'人民币千元') if code=='09992' else (1000000,'人民币百万元')
    for key, f in facts.items():
        if not finite(f.get('value')) or not isinstance(f.get('page'), int) or f['page'] < 1:
            continue
        inputs[key] = f['value'] * multiplier
        provenance[key] = {**f, 'value': inputs[key], 'original_value': f['value'],
            'original_unit': unit, 'unit': '元', 'currency': 'CNY',
            'scope': '合并', 'observation_period': period, 'published_at': d['published_at'],
            'source': d['url'] + '#page=' + str(f['page']), 'content_hash': d['hash']}
    capital_audit = None
    if code == '00700':
        from tencent_historical_capital import audit
        from tencent_historical_share_events import audit as audit_share_events
        capital_audit = audit(d)
        capital_audit['prepublication'] = audit_share_events(d, verified_document)
        # This later-date observation is deliberately independent of year-end
        # equity readiness; missing publication-date trust shares cannot create
        # a spurious gap in an otherwise verified year-end share ledger.
    gaps = list(capital_audit['blockers'] if capital_audit else BRIDGE_GAPS)
    capex_keys = {'00700': ('ppe_cash','intangible_cash','land_cash'),
                  '09992': ('ppe_cash','intangible_cash'),
                  '09988': ('ppe_land_cash','intangible_cash')}[code]
    capex = sum(inputs[k] for k in capex_keys) if all(k in inputs for k in capex_keys) else None
    fcff, calculation = None, None
    if code in ('00700','09992'):
        working = WORKING
        da = ('depreciation','amortization')
        required = REQUIRED
        if code=='09992':
            working = hk_dcf_facts.POP_WORKING + (('wc_restricted',) if d['year']==2025 else ())
            da += ('rou_depreciation',)
            required = ('operating_ebit','pretax_profit','income_tax_expense','cash_generated_operations',
                        'right_of_use_additions',*capex_keys,*da,*working)
        absent = [k for k in required if k not in inputs]
        if absent:
            gaps.insert(0, '原始FCFF输入未齐：' + '、'.join(absent))
        else:
            derived = {'capex': capex, 'depreciation_amortization': sum(inputs[k] for k in da),
                       'working_capital_before': inputs['cash_generated_operations'] - sum(inputs[k] for k in working)}
            for key, value in derived.items():
                provenance[key] = {'kind': 'DERIVED', 'value': value, 'currency': 'CNY', 'unit': '元',
                    'scope': '合并', 'observation_period': period, 'source': d['url'],
                    'content_hash': d['hash']}
            snapshot = derive({**inputs, **derived, 'report_date': period,
                'financial_currency': 'CNY', 'currency': 'CNY', 'valuation_currency': 'CNY',
                'cashflow_derivation_method': 'hk_operating', 'field_provenance': provenance})
            fcff = snapshot.get('fcff_estimate')
            calculation = snapshot['calculations']['fcff_estimate']
            if fcff is None:
                gaps.insert(0, calculation['status'])
    else:
        gaps = list(ALI_GAPS) + gaps
    original, converted = {}, {}
    fx = historical_fx.conversion('CNY', d['published_at'])
    for label, changes in SCENARIOS.items():
        # An EV-only input deliberately excludes unresolved cash/debt, investment
        # and ownership facts. Never forward a default-zero equity bridge.
        value = None
        if finite(fcff):
            model = evaluate_base({'fcff_estimate': fcff, 'currency': 'CNY', 'valuation_currency': 'CNY'},
                {**BASE, **changes}, locked_route=('历史报表口径条件性DCF', ['DCF']))['models'][0]
            value = model.get('enterprise_value')
            if value is None and model.get('reason'):
                gaps.append(model['reason'])
        original[label] = value
        converted[label] = value * fx['rate'] if finite(value) and fx.get('status') == 'available' else None
    if fx['status'] != 'available':
        gaps.append(fx.get('reason', '披露前可靠历史汇率未取得'))
    return {'year': d['year'], 'report_date': period, 'published_at': d['published_at'],
        'published_time_hk': d.get('published_time_hk'), 'currency': 'CNY', 'valuation_currency': 'HKD',
        'source': d['url'], 'content_hash': d['hash'], 'publication_source': d.get('publication_source', d['url']),
        'inputs': inputs, 'field_provenance': provenance, 'capex': capex, 'capex_components': list(capex_keys),
        'issued_shares': d.get('issued_shares'), 'shares_source': d['url'] + '#page=' + str(d['shares_page']),
        'capital_audit': capital_audit,
        'shares': None, 'net_debt': None, 'fcff': fcff, 'fcff_calculation': calculation,
        'original_enterprise_scenarios': original, 'enterprise_scenarios': converted,
        'dcf_scenarios': {label: None for label in SCENARIOS}, 'fx': fx,
        'status': 'conditional_enterprise' if finite(original['中性']) else 'inputs_incomplete',
        'missing': list(dict.fromkeys(gaps)),
        'basis': ('仅按原始报表经营利润和当期有效税率推导研究起点；一次性损益、现金税及营运资金需规范化。'
                  '股权激励保留为经营费用，不加回；租赁按融资处理，扣新增使用权资产，土地付款单列，负值为退款。'
                  if code == '00700' else
                  '以各年合并年报本年栏为准，原表人民币千元转元。按经营利润及当期有效税率估算，股权激励保留费用，'
                  '折旧摊销含使用权折旧，另扣新增使用权资产。营运资金按当年附注现金影响逐项求和，2025 年包含单列的受限制存款。未规范化一次性项目。'
                  if code=='09992' else '只展示原始报表已核验字段；混合折旧项与纯折旧分开，不硬凑FCFF。'),
        'model_role': '固定假设下的企业价值实验，不是普通股每股价值、历史目标价或买卖信号'}


def reconstruct(code, years=8, as_of=None):
    if code not in ('00700', '09988', '09992'):
        raise ValueError('该港股尚无逐年核验的历史DCF底稿')
    if isinstance(years, bool) or not isinstance(years, int) or not 1 <= years <= 20:
        raise ValueError('历史研究范围必须为1至20年的整数')
    today = as_of or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    if isinstance(today, str):
        today = dt.date.fromisoformat(today)
    fiscal_end = (3, 31) if code == '09988' else (12, 31)
    last_year = today.year if (today.month, today.day) >= fiscal_end else today.year - 1
    sources,ledger = {'00700':(TENCENT,hk_dcf_facts.TENCENT),
                      '09988':(ALIBABA,hk_dcf_facts.ALIBABA),
                      '09992':(POPMART,hk_dcf_facts.POPMART)}[code]
    documents = {d['year']: d for d in sources}
    rows, skipped = [], []
    for year in range(last_year - years + 1, last_year + 1):
        d = documents.get(year)
        reason = None
        if not d or d['published_at'] > today.isoformat() or year not in ledger:
            reason = '尚无在该可知时点已核验的原始年度DCF底稿；不采用后来年报比较数或最新数据回填'
        elif not verified_document(d['url'], d['hash']):
            reason = '原始年度文件未取得或指纹不符，已停止使用该年输入'
        if reason:
            skipped.append({'year': year, 'missing': [reason]})
        else:
            rows.append(_row(code, d, deepcopy(ledger[year])))
    return {'status': 'historical_reconstruction', 'reconstruction_model': 'DCF', 'market': 'HK',
        'code': code, 'currency': 'HKD', 'operating_history': rows, 'skipped_years': skipped,
        'assumptions': {**BASE, 'scenarios': deepcopy(SCENARIOS),
            'scope': '各年使用相同研究参数，不代表当年WACC或市场预期；未按事后价格优化'},
        'coverage': {'requested_years': years, 'financial_rows': len(rows),
            'reconciled_share_rows': sum((r.get('capital_audit') or {}).get('share_status') == 'reconciled_basic' for r in rows),
            'enterprise_values': sum(r['status'] == 'conditional_enterprise' for r in rows),
            'hkd_enterprise_values': sum(finite(r['enterprise_scenarios']['中性']) for r in rows),
            'per_share_values': 0, 'strategy_eligible_years': 0},
        'note': '财报保留人民币；企业价值仅以披露日前可靠历史汇率换算为港币。企业价值不等于每股价值。缺少权益桥接时不输出每股DCF，也不以DDM替代。',
        'strategy_blockers': ['历史普通股权益桥接及每股估值尚未完成',
            '拆股、现金及实物分派、披露后成交价格和交易成本尚未对齐，不计算策略收益或胜率']}
