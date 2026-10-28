"""Exact HK statement mappings; no substring collisions or missing-as-zero."""
from financial_derivation import finite


def exact(frame, names):
    if frame is None or frame.empty:
        return None
    for name in names:
        rows = frame[frame['STD_ITEM_NAME'].astype(str) == name]
        if rows.empty:
            continue
        try:
            value = float(rows.iloc[0]['AMOUNT'])
        except (TypeError, ValueError):
            continue
        if finite(value):
            return value
    return None


def components(pl, cf, bs):
    fields = {
        'operating_ebit': (pl, ['经营溢利', '营业利润', '经营利润']),
        'pretax_profit': (pl, ['除税前溢利', '税前利润']),
        'income_tax_expense': (pl, ['税项', '所得税费用']),
        'net_income_consolidated': (pl, ['除税后溢利', '本年利润']),
        'depreciation_amortization': (cf, ['加:折旧及摊销', '折旧及摊销']),
        'working_capital_before': (cf, ['营运资金变动前经营溢利']),
        'cash_generated_operations': (cf, ['经营产生现金']),
        'right_of_use_additions': (cf, ['新增使用权资产', '使用权资产添置', '使用权资产增加']),
        'lease_current': (bs, ['融资租赁负债(流动)', '租赁负债(流动)']),
        'lease_noncurrent': (bs, ['融资租赁负债(非流动)', '租赁负债(非流动)']),
        'minority_equity': (bs, ['少数股东权益']),
        'cash': (bs, ['现金及等价物', '现金及现金等价物']),
        'borrowings_total': (bs, ['借款总额', '借款合计']),
    }
    out = {key: exact(*spec) for key, spec in fields.items()}
    # Standardised HK tables may split financing across four rows. Trade bills
    # can share the notes label, so retain a qualification on this research bridge.
    if out['borrowings_total'] is None:
        parts = [exact(bs, names) for names in [
            ['短期贷款','借款(流动)'], ['长期贷款','借款(非流动)'],
            ['应付票据','应付票据(流动)'], ['应付票据(非流动)']]]
        if all(finite(value) and value >= 0 for value in parts):
            out['borrowings_total'] = sum(parts)
            out['borrowings_note'] = '短期贷款 + 长期贷款 + 流动及非流动票据；票据融资性质须结合原文复核，缺行不按零处理'
    out['cashflow_derivation_method'] = 'hk_operating'
    # A lease-financing valuation must account for newly leased assets as reinvestment.
    # Never infer zero additions from an omitted standardized cash-flow line.
    if all(finite(out.get(k)) for k in ['borrowings_total','lease_current','lease_noncurrent','cash']):
        out['net_debt'] = out['borrowings_total']+out['lease_current']+out['lease_noncurrent']-out['cash']
        out['net_debt_note'] = '披露借款合计 + 流动及非流动租赁负债 − 现金及等价物；现金可用性及其他债务类项目仍需核验'
    return {k:v for k,v in out.items() if v is not None}


def capital_expenditure(cf):
    """Only an explicit aggregate or both disclosed components covers cash capex."""
    total = exact(cf, ['资本支出', '资本开支', 'Capital expenditure'])
    if total is not None:
        return abs(total)
    ppe = exact(cf, ['购建固定资产', '购买物业厂房及设备', '购买固定资产'])
    intangible = exact(cf, ['购建无形资产及其他资产', '购买无形资产', '购买其他资产'])
    return abs(ppe)+abs(intangible) if ppe is not None and intangible is not None else None
