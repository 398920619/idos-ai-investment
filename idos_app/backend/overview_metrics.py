"""Presentation arithmetic from a frozen snapshot; never fetch or mutate inputs."""
import math
from hk_fx import conversion


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def build(stock):
    dps, price = stock.get('dps'), stock.get('price')
    source = stock.get('dps_currency') or stock.get('financial_currency') or stock.get('currency')
    quote = stock.get('currency')
    out = {'dividend_yield': None, 'dividend_note': '', 'fx': None}
    if not number(dps) or dps < 0 or not number(price) or price <= 0:
        out['dividend_note'] = '缺少有效的每股现金股息或正报价，暂不计算股息率。'
    elif not source or source == 'UNKNOWN' or not quote or quote == 'UNKNOWN':
        out['dividend_note'] = '股息或报价币种待核验，暂不计算股息率。'
    else:
        rate = 1.0
        if source != quote:
            fx = conversion(stock, source) if stock.get('market') == 'HK' and quote == 'HKD' else {}
            out['fx'] = fx
            if fx.get('status') != 'converted':
                rate = None
                out['dividend_note'] = '跨币种股息率暂不计算：' + fx.get('reason', '缺少可靠的同快照汇率。')
            else:
                rate = fx['rate']
                out['dividend_note'] = f"1 {source} = {rate:.6f} HKD；{fx['provider']}，{fx['date']}。"
        if rate is not None:
            out['dividend_yield'] = round(dps * rate / price * 100, 2)
            out['dividend_note'] += '以快照中的每股现金股息和报价计算，不代表未来分红收益。'
    period = stock.get('dps_period') or '待核验'
    proof = (stock.get('field_provenance') or {}).get('dps') or {}
    # Old frozen snapshots may retain a TTM label after an official annual supplement.
    # Show the conflict rather than rewrite the saved evidence or invent a period.
    if period == 'TTM' and proof.get('kind') == 'OFFICIAL_REFERENCE' and proof.get('observation_period'):
        period = str(proof['observation_period']) + '（字段来源期间；旧 TTM 标记与出处不一致）'
    out['dividend_note'] += ' 股息期间：' + str(period) + '；' + str(stock.get('dividend_basis') or '派息口径待核验')
    roe, ni, equity = stock.get('roe'), stock.get('net_income'), stock.get('equity')
    rc, pc = ratio_context(stock, 'roe'), ratio_context(stock, 'payout_ratio')
    out.update(roe_label=rc['label'], roe_period=rc['period'], payout_label=pc['label'],
               payout_note=stock.get('payout_note') or pc['note'], payout_period=pc['period'])
    out['roe_basis'] = rc['note'] + ' 指标期间：' + rc['period'] + '；来源：' + rc['source']
    from input_alignment import conflicts
    if number(ni) and number(equity) and equity > 0 and not conflicts(stock, ['net_income','equity']):
        out['roe_period_end'] = ni / equity * 100
        out['roe_basis'] += f" {stock.get('report_year') or '财报期'}归母净利润 / 期末归母净资产 = {out['roe_period_end']:.2f}%，仅作口径对照，不能替代平均净资产 ROE。"
    return out


def ratio_context(stock, key):
    """Describe the ratio's own evidence, never borrow the annual report date."""
    proof = (stock.get('field_provenance') or {}).get(key) or {}
    field = 'roe_period' if key == 'roe' else 'payout_period'
    own_period = proof.get('observation_period') or stock.get(field)
    known = bool(own_period) and not any(w in str(own_period) for w in ('未单列','待核验','未知'))
    end_basis = key == 'roe' and stock.get('roe_method') == 'period_end'
    label = '净利 / 期末净资产' if end_basis else 'ROE' if key == 'roe' else '参考分红率'
    if not known and not end_basis:
        label += ' · 期间待核验'
    elif not end_basis:
        label += ' · ' + str(own_period)
    note = ('归母净利润除以期末归母净资产，仅作算术对照，不是平均净资产 ROE。' if end_basis else
            '接口 ROE 的期间及平均净资产口径需核验，不自动年化。' if key == 'roe' else
            '保留接口派息比率，不默认属于本页年报；普通股利润归属、特别股息和分红期间仍需核验。')
    if key=='payout_ratio' and proof.get('kind')=='DERIVED_UNVERIFIED' and proof.get('note'):
        note=proof['note']
    return {'label':label, 'period':str(own_period or '期间待核验'), 'note':note,
            'source':proof.get('source') or '来源未单列'}


def set_period_end_roe(stock):
    """Fill missing arithmetic only; leave an explicit method/period trail."""
    from input_alignment import conflicts
    if 'roe' in stock.get('user_overrides', []) or ((stock.get('field_provenance') or {}).get('roe') or {}).get('user_supplied'):
        return
    ni, eq = stock.get('net_income'), stock.get('equity')
    if stock.get('roe') is None and number(ni) and number(eq) and eq > 0 and not conflicts(stock, ['net_income','equity']):
        stock.update(roe=round(ni / eq * 100, 2), roe_unit='percent', roe_method='period_end',
                     roe_period=stock.get('report_date') or stock.get('report_year') or '期间待核验')
        stock.setdefault('field_provenance', {})['roe'] = {
            'source':'同快照归母净利润 / 期末归母净资产', 'kind':'DERIVED_UNVERIFIED',
            'observation_period':stock['roe_period'], 'unit':'percent', 'value':stock['roe'],
            'note':'期末净资产口径，不能替代平均净资产 ROE'}


def derive_hk_payout(stock):
    """Only explicit, matched dividend/EPS periods and currencies can be divided."""
    from input_alignment import period
    from datetime import date
    proof=stock.get('field_provenance') or {}
    if 'payout_ratio' in stock.get('user_overrides', []) or (proof.get('payout_ratio') or {}).get('user_supplied'):
        return
    dividend=proof.get('dps') or {}; earnings=proof.get('eps_reported') or {}
    dp=period(dividend.get('observation_period') or stock.get('dps_period'))
    ep=period(earnings.get('observation_period') or stock.get('eps_period'))
    # Equal vague 'TTM' labels do not establish matching start/end dates.
    ds,es=period(dividend.get('start')),period(earnings.get('start'))
    try:
        dated = len(dp)==10 and len(ds)==10 and date.fromisoformat(ds)<date.fromisoformat(dp)
    except ValueError:
        dated=False
    dc=dividend.get('currency') or stock.get('dps_currency')
    ec=earnings.get('currency') or stock.get('financial_currency')
    dps,eps=stock.get('dps'),stock.get('eps_reported')
    if (stock.get('payout_ratio') is None and dated and dp==ep and ds and ds==es
            and dc in ('CNY','HKD','USD','EUR') and dc==ec
            and number(dps) and dps>=0 and number(eps) and eps>0
            and dividend.get('share_basis')=='ordinary_share' and earnings.get('share_basis')=='ordinary_share'):
        stock['payout_ratio']=round(dps/eps,6)
        stock['payout_period']=ds+' 至 '+dp
        stock.setdefault('field_provenance',{})['payout_ratio']={
            'source':'同期间、同币种普通股 DPS / 披露 EPS', 'kind':'DERIVED_UNVERIFIED',
            'observation_period':stock['payout_period'], 'unit':'fraction','value':stock['payout_ratio'],
            'note':'仅作每股比率对照；派息资格股数与 EPS 加权平均股数可能不同，不等同现金分红总额 / 普通股利润'}
    elif stock.get('payout_ratio') is None:
        stock['payout_note']='股息与披露 EPS 的期间、币种或每股口径未匹配，未用 TTM 股息或当前股数 EPS 拼算分红率。'
