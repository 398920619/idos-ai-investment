"""Manually reviewed A-share annex facts, bound to issuer, annual period and units.

Amounts below are single CNY, not thousands/millions. These dated references
are never a fallback for another year or for conflicting/missing statements.
"""
import copy
from financial_derivation import finite
from input_alignment import period

DOCUMENTS = {
    '600519': {
        'url': 'https://big5.sse.com.cn/site/cht/www.sse.com.cn/disclosure/listedinfo/announcement/c/new/2026-04-17/600519_20260417_9QS4.pdf',
        'published_at': '2026-04-17',
        'sha256': '474905deeaf0f875fc0a1b097a626c0c7852c427faadc5d7fc7816cbf45ea288',
        'anchors': {'net_income': 82320067101.68, 'equity': 244637811032.18, 'cash': 51690610946.50},
        'facts': {'right_of_use_additions': (13698912.84, 99),
                  'cash_for_debt_bridge': (43127500470.70, 116)},
        'cash_note': '仅纳入附注可随时支付的库存现金、银行存款及其他货币资金；不将存放央行、同业及买入返售资金直接当作多余现金。财务子公司业务仍需分部评估。',
    },
    '300750': {
        'url': 'https://www.hkexnews.hk/listedco/listconews/sehk/2026/0309/2026030901592_c.pdf',
        'published_at': '2026-03-09',
        'sha256': '91c94fb2fd5b00e53f957f790359d240839f5e6ca8eab40841b67cffa49c8ad7',
        'anchors': {'net_income': 72201282000, 'equity': 337107747000, 'cash': 333512927000},
        'facts': {'right_of_use_additions': (2793434000, 181),
                  'cash_for_debt_bridge': (299929741000, 203),
                  'supplier_financing_reference': (37222781000, 204)},
        'cash_note': '采用附注现金及现金等价物；排除保证金、质押定期存款及不可随时支取的存款，不重复扣除受限资金。',
        'debt_gap': '供应商融资安排372.23亿元仍列经营应付，需同时调整营运资本流量后才可改列债务，不能单独再次扣减',
    },
    '601899': {
        'url': 'https://www.hkexnews.hk/listedco/listconews/sehk/2026/0322/2026032200096_c.pdf',
        'published_at': '2026-03-22',
        'sha256': '3c3cee41bbd5e8fe18bc0ccd0d3ea747ec3c1309360d33ebd24eeb2d3e2f33b4',
        'anchors': {'net_income': 51777327785, 'equity': 185541965085, 'cash': 65576737700},
        'facts': {'right_of_use_additions': (598692510, 164),
                  'cash_for_debt_bridge': (61216131725, 165)},
        'cash_note': '采用附注现金及现金等价物；排除三个月以上存款及未列入现金等价物的受限或在途资金，不重复扣除。',
    },
    '600036': {
        'url': 'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0327/2026032703330_c.pdf',
        'published_at': '2026-03-27',
        'sha256': '0ed7b3bbae0233af24c2df978509f454949edd376d2ab7db05ef561e798721d3',
        'anchors': {'net_income': 150181000000, 'equity': 1272875000000, 'other_equity_instruments': 177457000000},
        'facts': {'other_equity_distributions': (6307000000, 250)},
    },
}


def supplement(code, data):
    out = copy.deepcopy(data)
    doc = DOCUMENTS.get(code)
    if not doc or period(out.get('report_date')) != '2025-12-31' or out.get('financial_currency') != 'CNY':
        return out
    if not all(finite(out.get(k)) for k in doc['anchors']):
        return out
    if any(abs(out[k]-v) > max(1, abs(v)*.000001) for k,v in doc['anchors'].items()):
        out.setdefault('data_warnings', []).append('与已核对2025年报金额不一致，未套用指定年度附注')
        return out
    proof = out.setdefault('field_provenance', {})
    for key, (value, page) in doc['facts'].items():
        # An explicitly supplied amount remains the user's assumption, never
        # silently overwritten or relabelled as an official fact.
        if key in out.get('user_overrides', []) or out.get(key) is not None:
            continue
        out[key] = value
        proof[key] = {'kind': 'OFFICIAL_REFERENCE', 'source': doc['url']+'#page='+str(page),
                      'content_hash': doc['sha256'], 'published_at': doc['published_at'],
                      'observation_period': '2025-12-31', 'currency': 'CNY', 'unit': '元',
                      'scope': 'consolidated', 'value': value,
                      'note': '指定公司2025年报附注；不能沿用到其他年度或作为最新时点数据'}
    if 'cash_note' in doc:
        out['cash_for_debt_bridge_note'] = doc['cash_note']
    if doc.get('debt_gap'):
        out['capital_structure_gaps'] = [*out.get('capital_structure_gaps', []), doc['debt_gap']]
    return out
