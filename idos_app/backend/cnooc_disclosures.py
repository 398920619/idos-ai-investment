"""Reviewed 2025 CNOOC annexes; no current-year or cross-issuer backfilling."""
import copy
from financial_derivation import finite

URL = 'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0409/2026040900764.pdf'
SHA256 = 'c8d481b6f5aaaa73128acef9dfe397f6c733afef1a560e9301dac7b7ed7871fc'
ANCHORS = {'net_income':122082000000, 'equity':802750000000, 'cash':78679000000,
           'operating_ebit':169593000000, 'ocf':209042000000}
FACTS = {
    'capex': (111555000000, 85, '现金流量表 Capital expenditure 合计，不能再叠加接口固定资产行'),
    'right_of_use_additions': (1917000000, 139, '融资负债调节表 New lease entered；与附注14非土地新增使用权资产一致，不是还本额或期末余额'),
    'borrowings_total': (60140000000, 130, '流动1,308及非流动58,832人民币百万元，已含票据和应付利息，不再加一次债券'),
    'lease_current': (2046000000, 82, '流动租赁负债'),
    'lease_noncurrent': (7614000000, 83, '非流动租赁负债'),
    'minority_equity': (2434000000, 83, '合并少数股东权益账面值'),
}
BLOCKER = ('2025年报披露弃置义务1,166.85亿元；尚未核对其与预测现金流、油气储量年限及终值的覆盖关系，'
           '暂停企业价值转股权价值，避免漏扣或重复扣除。已补齐现金资本支出及新增租赁，不能据此认定DCF已可用')


def supplement(code, data):
    out = copy.deepcopy(data)
    if code != '00883' or out.get('report_date') != '2025-12-31' or out.get('financial_currency') != 'CNY':
        return out
    if not all(finite(out.get(k)) for k in ANCHORS):
        return out
    if any(abs(out[k]-v) > max(1,abs(v)*.000001) for k,v in ANCHORS.items()):
        out.setdefault('data_warnings', []).append('中海油接口与2025年报关键金额冲突，未套用指定年度附注')
        return out
    proof = out.setdefault('field_provenance', {})
    for key, (value, page, note) in FACTS.items():
        if out.get(key) is not None or key in out.get('user_overrides', []) or (proof.get(key) or {}).get('user_supplied'):
            continue
        out[key] = value
        proof[key] = {'kind':'OFFICIAL_REFERENCE', 'source':URL+'#page='+str(page),
                      'content_hash':SHA256, 'published_at':'2026-04-09', 'observation_period':'2025-12-31',
                      'currency':'CNY', 'unit':'元', 'scope':'consolidated', 'value':value,
                      'note':note+'；原文单位人民币百万元，已转换为元，仅适用指定年度'}
    if (out.get('fcf') is None and 'fcf' not in out.get('user_overrides', [])
            and finite(out.get('capex')) and out['capex'] >= 0
            and 'capex' not in out.get('user_overrides', [])):
        out['fcf'] = out['ocf']-out['capex']
        proof['fcf'] = {'kind':'DERIVED_UNVERIFIED', 'source':URL+'#page=85',
                        'observation_period':'2025-12-31', 'currency':'CNY', 'unit':'元',
                        'scope':'consolidated', 'value':out['fcf'],
                        'note':'经营现金流减现金资本支出；此现金差额不是可直接用于DCF的规范FCFF'}
    # Keep the debt subtotal separate: the original statement does not establish
    # that every material non-financing claim is already captured in FCFF.
    out['capital_structure_reference'] = {
        'period':'2025-12-31', 'published_at':'2026-04-09', 'content_hash':SHA256,
        'rows':[{'label':label, 'value':value, 'unit':'CNY', 'source':URL+'#page='+str(page)}
                for label,value,page in [
                    ('现金资本支出合计',111555000000,85),
                    ('新增融资口径租赁',1917000000,139),
                    ('借款合计（已含票据）',60140000000,130),
                    ('租赁负债合计',9660000000,132),
                    ('少数股东权益账面值',2434000000,83),
                    ('弃置义务（含流动部分，未擅自计入净债务）',116685000000,132)]],
        'note':'指定年度原文参考，与手动输入分开保留。弃置义务尚未与预测现金流协调，不直接相加到净债务；资产储量及再投资路径核对完成前不输出企业价值型每股估值。'}
    out['enterprise_valuation_blockers'] = list(dict.fromkeys([*out.get('enterprise_valuation_blockers', []), BLOCKER]))
    out['net_debt_unconfirmed_components'] = list(dict.fromkeys([
        *out.get('net_debt_unconfirmed_components', []), '弃置义务与预测现金流覆盖关系']))
    return out
