"""Expose valid intermediate arithmetic without inventing a per-share value."""
import math
from input_alignment import conflicts
from valuation_currency import display_currency_context


def positive(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def enterprise_stage(stock, assumptions):
    ebitda=stock.get('ebitda'); multiple=assumptions.get('peer_ev_ebitda')
    calculation=(stock.get('calculations') or {}).get('ebitda') or {}
    if stock.get('is_financial') or not positive(ebitda) or not positive(multiple) or not .001 <= multiple <= 200:
        return None
    if stock.get('cashflow_review_reason') and not stock.get('ebitda_scope_verified'):
        return None
    if calculation.get('calculated_value') != ebitda or calculation.get('alignment_issues'):
        return None
    if conflicts(stock,list(calculation.get('inputs',{}))):return None
    context=display_currency_context(stock,'EV/EBITDA')
    if not context['valuation_ready']:return None
    original=ebitda*multiple
    if not math.isfinite(original):return None
    fx=context.get('fx_conversion',{})
    value=original*fx['rate'] if fx.get('status')=='converted' else original
    if stock.get('market')=='HK' and context['currency']!='HKD':value=None
    return {'kind':'enterprise_value_only','value':value,'original_value':original,
            'currency':context['currency'],'original_currency':context['calculation_currency'],
            'unit':'总额','formula':'经营 EBITDA × 假设 EV/EBITDA 倍数',
            'ebitda':ebitda,'multiple':multiple,'financial_period':stock.get('report_date'),
            'fx_conversion':fx,'price_comparable':False,
            'notice':'仅完成企业价值情景；倍数是研究假设。尚未扣减债务及其他权益，也未加回非经营资产，不是普通股价值或每股价格。',
            'bridge_reference':stock.get('debt_disclosure_reference')}


def missing_conditions(model, stock, assumptions, reason):
    issues=[reason] if reason else []
    if model=='SOTP':
        parts=assumptions.get('segments')
        if not isinstance(parts,list) or not parts:
            issues.append('尚未提供完整分部估值假设、对应倍数、折现年数和来源；支持 EBITDA 或单独注明的经调整 EBITA，二者不能互换倍数。')
        if stock.get('segment_disclosure_reference'):
            issues.append('同年分部经调整 EBITA 已取得；亏损分部、分部间抵销、未分配费用及股权激励需单独确定估值处理，不能省略或默认零。')
        if stock.get('net_debt') is None:issues.append('缺少与分部企业价值一致口径的净债务。')
        if assumptions.get('corporate_cost_pv') is None:issues.append('总部成本现值尚未提供，不能默认零。')
        if assumptions.get('holding_discount') is None:issues.append('控股折价假设尚未提供，不能默认零。')
    return list(dict.fromkeys(issues))
