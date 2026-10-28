"""A-share capital inputs: keep reported facts separate from valuation bridges."""
import copy
from financial_derivation import finite
from input_alignment import conflicts, period

CAPITAL_LABELS = {'minority_equity': ('少数股东权益',),
                  'other_equity_instruments': ('其他权益工具',)}
DEBT_LABELS = ('短期借款', '长期借款', '应付债券', '租赁负债', '一年内到期的非流动负债', '应付短期债券')


def extract(row, number, report_date, source):
    """Exact columns only: other equity investments are assets, not claims."""
    out = {'field_provenance': {}, 'debt_components': {}}
    for key, labels in CAPITAL_LABELS.items():
        value = next((number(row[label]) for label in labels if row is not None and label in row.index), None)
        if value is not None:
            out[key] = value
            out['field_provenance'][key] = {
                'source': source, 'observation_period': period(report_date), 'currency': 'CNY',
                'unit': '元', 'scope': 'consolidated', 'kind': 'RETRIEVED_UNVERIFIED'}
    for label in DEBT_LABELS:
        out['debt_components'][label] = number(row[label]) if row is not None and label in row.index else None
    return out


def derive_bridges(stock):
    out = copy.deepcopy(stock)
    proof = out.setdefault('field_provenance', {})
    overrides = out.get('user_overrides', [])
    meta = {'kind': 'BOOK_VALUE_APPROXIMATION', 'currency': 'CNY', 'unit': '元',
            'scope': 'consolidated', 'observation_period': period(out.get('report_date'))}
    keys = list(CAPITAL_LABELS)
    if 'equity_bridge_adjustment' not in overrides:
        out.pop('equity_bridge_adjustment', None)
        present = [out[k] for k in keys if finite(out.get(k))]
        issues = conflicts(out, keys)
        if present and all(x >= 0 for x in present) and not issues:
            out['equity_bridge_adjustment'] = sum(present)
            out['equity_bridge_note'] = '扣除已披露少数股东权益及其他权益工具账面值；合计只扣一次，不再叠加其优先股、永续债分项。账面值不等于公允价值。'
            out['equity_bridge_unconfirmed_components'] = [k for k in keys if not finite(out.get(k))]
            proof['equity_bridge_adjustment'] = {**meta, 'source': '同年度合并资产负债表已披露资本项目', 'note': out['equity_bridge_note']}
    if 'net_debt' not in overrides:
        out.pop('net_debt', None)
        components = out.get('debt_components') or {}
        present = [v for v in components.values() if finite(v)]
        out['net_debt_unconfirmed_components'] = [k for k,v in components.items() if not finite(v)]
        out['net_debt_unconfirmed_components'] += out.get('capital_structure_gaps', [])
        out['net_debt_unconfirmed_components'].append('其他应付款、融资及金融业务的债务性质与经营现金流范围尚未完整核验')
        cash = out.get('cash_for_debt_bridge')
        cash_meta = proof.get('cash_for_debt_bridge') or {}
        cash_aligned = (period(cash_meta.get('observation_period')) == period(out.get('report_date'))
                        and cash_meta.get('currency') == 'CNY' and cash_meta.get('unit') in ('元', 'CNY', 'units'))
        if present and all(v >= 0 for v in present) and finite(cash) and cash >= 0 and cash_aligned:
            debt = sum(present)
            out['interest_bearing_debt'] = debt
            out['net_debt'] = round(debt-cash, 2)
            out['net_debt_note'] = '已取得借款、债券、租赁及到期非流动负债小计 − 附注核对现金；未取得的债务项目仍是缺口，不代表零。'+out.get('cash_for_debt_bridge_note', '')
            out['net_debt_basis'] = out['net_debt_note']
            proof['net_debt'] = {**meta, 'source': cash_meta['source'], 'note': out['net_debt_note']}
        else:
            out['net_debt_unconfirmed_components'].append('缺少同年度可用于桥接的现金依据或有效债务金额；不直接抵扣全部货币资金')
    return out
