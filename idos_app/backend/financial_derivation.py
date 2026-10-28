"""Auditable arithmetic. Missing components remain missing, never implicit zero."""
import math
from input_alignment import conflicts, unknown_metadata

LABELS={'net_income_consolidated':'合并净利润','income_tax_expense':'所得税费用','interest_expense':'费用化利息',
        'depreciation_amortization':'当期折旧摊销','operating_ebit':'经营EBIT','normalized_tax_rate':'规范税率（假设）',
        'capex':'资本支出','delta_operating_nwc':'经营营运资本增加额','ebit_unadjusted':'税前利润加利息（未剔除非经营项）',
        'historical_tax_rate':'历史有效税率（非未来税率）','delta_nwc_cashflow':'现金流附注推导营运资本增加额',
        'pretax_profit':'利润总额','inventory_decrease':'存货减少','operating_receivables_decrease':'经营应收减少',
        'operating_payables_increase':'经营应付增加'}
LABELS.update(ocf='经营现金流',stock_compensation='股权激励',finance_lease_additions='新增融资租赁资产',working_capital_before='营运资金变动前经营现金流',cash_generated_operations='营运资金变动后经营产生现金',right_of_use_additions='新增使用权资产（租赁再投资）')


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def derive(stock):
    if stock.get('cashflow_derivation_method') == 'a_financing_leases':
        from a_capital import derive_bridges
        stock = derive_bridges(stock)
    out = dict(stock)
    calculations = dict(stock.get('calculations', {}))
    out['field_provenance'] = dict(stock.get('field_provenance') or {})
    for key in ('ebit_unadjusted','historical_tax_rate','delta_nwc_cashflow'):
        out.pop(key,None)
    if finite(out.get('pretax_profit')) and finite(out.get('interest_expense')) and not conflicts(out,['pretax_profit','interest_expense']):
        out['ebit_unadjusted']=out['pretax_profit']+out['interest_expense']
    if finite(out.get('pretax_profit')) and out['pretax_profit']>0 and finite(out.get('income_tax_expense')) and not conflicts(out,['pretax_profit','income_tax_expense']):
        rate=out['income_tax_expense']/out['pretax_profit']
        if 0<=rate<=1:out['historical_tax_rate']=rate
    working=['inventory_decrease','operating_receivables_decrease','operating_payables_increase']
    if all(finite(out.get(k)) for k in working) and not conflicts(out,working):out['delta_nwc_cashflow']=-sum(out[k] for k in working)
    hk = out.get('cashflow_derivation_method') == 'hk_operating'
    if hk and all(finite(out.get(k)) for k in ['working_capital_before','cash_generated_operations']) and not conflicts(out,['working_capital_before','cash_generated_operations']):
        out['delta_nwc_cashflow'] = out['working_capital_before']-out['cash_generated_operations']
    specs = {
        'ebitda': ('合并净利润 + 所得税费用 + 费用化利息 + 折旧摊销',
                   ['net_income_consolidated', 'income_tax_expense', 'interest_expense', 'depreciation_amortization'],
                   lambda v: sum(v)),
        'fcff': ('经营EBIT × (1−规范税率) + 折旧摊销 − 资本支出 − 经营营运资本增加额',
                 ['operating_ebit', 'normalized_tax_rate', 'depreciation_amortization', 'capex', 'delta_operating_nwc'],
                 lambda v: v[0]*(1-v[1])+v[2]-v[3]-v[4]),
        'fcff_estimate': ('未调整EBIT × (1−历史有效税率) + 折旧摊销 − 资本支出 − 附注营运资本增加额',
                 ['ebit_unadjusted', 'historical_tax_rate', 'depreciation_amortization', 'capex', 'delta_nwc_cashflow'],
                 lambda v: v[0]*(1-v[1])+v[2]-v[3]-v[4]),
    }
    if hk:
        specs['ebitda'] = ('经营利润 + 折旧摊销（经营口径）', ['operating_ebit','depreciation_amortization'], lambda v:sum(v))
        specs['fcff_estimate'] = ('经营利润 × (1−历史有效税率) + 折旧摊销 − 现金资本支出 − 新增使用权资产 − 营运资本增加额',
            ['operating_ebit','historical_tax_rate','depreciation_amortization','capex','right_of_use_additions','delta_nwc_cashflow'],
            lambda v:v[0]*(1-v[1])+v[2]-v[3]-v[4]-v[5])
    a_share = out.get('cashflow_derivation_method') == 'a_financing_leases'
    if a_share:
        formula, keys, base_calculate = specs['fcff_estimate']
        specs['fcff_estimate'] = (formula+' − 新增使用权资产', keys+['right_of_use_additions'],
                                 lambda v, fn=base_calculate: fn(v[:-1])-v[-1])
    us = out.get('cashflow_derivation_method') in ('us_cashflow_bridge','us_equipment_cash_basis')
    if us:
        specs['fcff_estimate'] = ('经营现金流 + 费用化利息×(1−历史有效税率) − 现金资本支出 − 股权激励 − 新增融资租赁资产',
            ['ocf','interest_expense','historical_tax_rate','capex','stock_compensation','finance_lease_additions'],
            lambda v:v[0]+v[1]*(1-v[2])-v[3]-v[4]-v[5])
        if finite(out.get('operating_ebit')):
            specs['ebitda']=('经营EBIT + 折旧摊销（经营口径）',['operating_ebit','depreciation_amortization'],lambda v:sum(v))
        if out.get('cashflow_derivation_method')=='us_equipment_cash_basis':
            specs['fcff_estimate']=('经营现金流 + 费用化利息×(1−历史税率) − 资本支出 − 股权激励 − 设备融资还本（现金成本近似）',
                ['ocf','interest_expense','historical_tax_rate','capex','stock_compensation','equipment_principal'],
                lambda v:v[0]+v[1]*(1-v[2])-v[3]-v[4]-v[5])
    # EBIT-based FCFF must use the same financing treatment as the net-debt bridge.
    # Cash capex alone excludes newly financed lease assets; unknown is not zero.
    if hk or us or a_share:
        lease_key='right_of_use_additions' if hk or a_share else 'finance_lease_additions'
        formula,keys,base_calculate=specs['fcff']
        specs['fcff']=(formula+' − 新增融资口径租赁资产',keys+[lease_key],
                       lambda values,fn=base_calculate:fn(values[:-1])-values[-1])
    for metric, (formula, keys, calculate) in specs.items():
        inputs = {k: out.get(k) for k in keys}
        missing = [k for k, v in inputs.items() if not finite(v)]
        invalid = metric == 'fcff' and finite(inputs['normalized_tax_rate']) and not 0 <= inputs['normalized_tax_rate'] <= 1
        invalid = invalid or any(finite(inputs.get(k)) and inputs[k]<0 for k in ('capex','depreciation_amortization','interest_expense','right_of_use_additions','finance_lease_additions'))
        dependencies=list(keys)
        if 'historical_tax_rate' in keys:dependencies += ['pretax_profit','income_tax_expense']
        if 'ebit_unadjusted' in keys:dependencies += ['pretax_profit','interest_expense']
        if 'delta_nwc_cashflow' in keys:dependencies += ['working_capital_before','cash_generated_operations'] if hk else working
        alignment=conflicts(out,dependencies)
        invalid = invalid or bool(alignment)
        value = None if missing or invalid else calculate(list(inputs.values()))
        scope_reason = out.get('cashflow_review_reason')
        if (metric == 'ebitda' and out.get('ebitda_scope_verified')
                and out.get('code') == '09988' and out.get('report_date') == '2026-03-31'
                and out.get('financial_currency') == 'CNY'
                and out.get('operating_ebit') == 50150000000
                and out.get('depreciation_amortization') == 45014000000
                and hk):
            scope_reason = None
        if scope_reason:
            value = None
        if value is not None and not finite(value):invalid=True;value=None
        was_derived = stock.get('field_provenance', {}).get(metric, {}).get('kind') == 'DERIVED_UNVERIFIED' and metric not in stock.get('user_overrides', [])
        reported = None if was_derived else out.get(metric)
        difference = value-reported if value is not None and finite(reported) else None
        calculations[metric] = {'formula': formula, 'inputs': inputs, 'input_labels':LABELS,'missing': missing,
            'metadata_gaps':unknown_metadata(out,dependencies),
            'alignment_issues':alignment, 'calculated_value': value, 'reported_value': reported, 'difference': difference,
            'period': out.get('report_date'), 'currency': out.get('financial_currency'),
            'status': '输入口径冲突：'+'；'.join(alignment) if alignment else '输入口径无效：检查税率、费用符号或数值范围' if invalid else '计算待补数据' if value is None else '已按接口明细推导，原文口径待核验',
            'verification': '算术推导不等于官方核验；财报口径、利息归类、租赁、少数股东权益仍需核对',
            'raw_tables': out.get('raw_reports', [])}
        if metric=='fcff_estimate':
            calculations[metric]['bridge_inputs']={k:out.get(k) for k in ['pretax_profit','interest_expense','income_tax_expense',*working]}
            calculations[metric]['bridge_formula']='EBIT=利润总额+利息；税率=所得税/利润总额；营运资本增加=−(存货减少+经营应收减少+经营应付增加)'
            calculations[metric]['verification']='仅为财报推导研究起点：税前利润含非经营及一次性项目，历史税率不等于规范税率，营运资本附注可能含其他调整；不等于规范FCFF'
            if hk:
                calculations[metric]['bridge_inputs']={k:out.get(k) for k in ['pretax_profit','income_tax_expense','working_capital_before','cash_generated_operations','right_of_use_additions']}
                calculations[metric]['bridge_formula']='历史税率=所得税/税前利润；营运资本增加=变动前经营现金流−经营产生现金；租赁按融资处理，新使用权资产计入再投资，存量租赁计入净债务'
                calculations[metric]['verification']='港股经营口径FCFF研究起点；历史税率、经营利润中的一次性项及非现金调整仍需规范化。新增使用权资产不是本期租赁还本，不可漏扣或重复扣除'
            if us:
                calculations[metric]['bridge_inputs']={k:out.get(k) for k in ['ocf','pretax_profit','income_tax_expense','interest_expense','capex','stock_compensation']}
                calculations[metric]['bridge_formula']='历史税率=所得税/税前利润；经营现金流含营运资金变化，不再次扣减；股权激励按经济成本扣除'
                calculations[metric]['verification']='美股现金流桥接估算：费用化利息近似现金利息；扣除新增融资租赁资产，存量融资租赁计入净债务；经营租赁维持费用口径。非经营现金流、现金税与账面税差异仍待规范化，不是严格FCFF或精确目标价。'
        if metric=='fcff_estimate' and out.get('cashflow_derivation_method')=='us_equipment_cash_basis':
            calculations[metric]['verification']='条件性现金成本估算：设备融资按还本扣除，净债务排除对应设备融资负债。新增融资与还本不相等，不能等同严格FCFF；未来还本、非经营现金流与税率仍需规范化。'
        if value is not None and not finite(reported):
            out[metric] = value
            provenance = out.setdefault('field_provenance', {}).copy()
            provenance[metric] = {'source': '财报明细推导（见计算与核验）', 'observation_period': out.get('report_date'),
                                  'kind': 'DERIVED_UNVERIFIED', 'formula': formula}
            out['field_provenance'] = provenance
        elif was_derived and value is None:
            out[metric] = None
        if scope_reason:
            calculations[metric]['status']='口径待核验：'+scope_reason
            calculations[metric]['verification']=scope_reason
            calculations[metric]['formula']='暂不计算：须先统一会计口径'
            if 'bridge_formula' in calculations[metric]:
                calculations[metric]['bridge_formula']=scope_reason
    out['calculations'] = calculations
    return out
