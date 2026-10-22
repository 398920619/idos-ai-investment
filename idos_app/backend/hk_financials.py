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
    out['cashflow_derivation_method'] = 'hk_operating'
    # A lease-financing valuation must account for newly leased assets as reinvestment.
    # Never infer zero additions from an omitted standardized cash-flow line.
    if all(finite(out.get(k)) for k in ['borrowings_total','lease_current','lease_noncurrent','cash']):
        out['net_debt'] = out['borrowings_total']+out['lease_current']+out['lease_noncurrent']-out['cash']
        out['net_debt_note'] = '披露借款合计 + 流动及非流动租赁负债 − 非受限现金；其他债务类项目仍需核验'
    return {k:v for k,v in out.items() if v is not None}
