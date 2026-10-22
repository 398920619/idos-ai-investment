"""Reviewed disclosure references, strictly bound to issuer AND reporting period.

These are dated supplements, not live API data or a universal HK coverage claim.
"""
POPMART_ANNUAL = 'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0421/2026042100395_c.pdf'
DOCUMENTS = {'09992': [
    {'title':'泡泡玛特2025年报', 'url':POPMART_ANNUAL, 'published_at':'2026-04-21',
     'provider':'香港交易所公司披露', 'kind':'公司年报原文', 'required_pages':[34,47,52,222,223,226,287,291,299,300,301],
     'expected_sha256':'0900d931d40b535a81173fa4fa97c2b7e6509a438934039093c470f4f5cc58c1',
     'scan_pages':list(range(1,76))+list(range(120,145))+[222,223,226,287,291,299,300,301]},
]}


def supplement(code, data):
    out = dict(data)
    if code != '09992' or out.get('report_date') != '2025-12-31':
        return out
    # Do not combine reviewed annex figures with a conflicting provider statement.
    for key, expected in [('net_income',12775689000),('cash',13775087000),('operating_ebit',16890474000)]:
        value=out.get(key)
        if value is not None and abs(value-expected)>max(1000,abs(expected)*.00001):
            out.setdefault('data_warnings',[]).append('接口与2025年报关键金额冲突，暂停附注补充：'+key)
            return out
    # Amounts converted from RMB'000 in the original annual-report tables.
    facts = {'right_of_use_additions': (2419286000,300),
             'bank_borrowings': (0,34), 'annual_report_shares': (1342943150,52)}
    provenance = dict(out.get('field_provenance', {}))
    for key,(value,page) in facts.items():
        out[key] = value
        provenance[key] = {'kind':'OFFICIAL_REFERENCE','source':POPMART_ANNUAL+'#page='+str(page),
            'observation_period':'2025-12-31','published_at':'2026-04-21','value':value,
            'note':'人工核对的指定年度原文，后续年度不可沿用'}
    out['financial_currency'] = out['valuation_currency'] = out['reporting_currency'] = 'CNY'
    out['currency_note'] = '2025年报报表为人民币千元，接口金额为元；估值先保留人民币，不与港币报价直接比较'
    if out.get('shares') is None:
        out['shares'] = out['annual_report_shares']
        provenance['shares'] = {**provenance['annual_report_shares'], 'note':'期末已发行股数，非最新回购后流通股数或摊薄股数'}
    # For this specific balance sheet, only bank borrowing is explicitly confirmed zero.
    # Include the disclosed long-term payable conservatively rather than omit it.
    from financial_derivation import finite
    if all(finite(out.get(k)) for k in ['lease_current','lease_noncurrent','cash']):
        out['net_debt'] = out['lease_current']+out['lease_noncurrent']+5525000-out['cash']
        out['net_debt_note'] = '银行借款原文为零；租赁负债 + 长期应付款552.5万元 − 现金。不加回短期存款，其他应付款性质待核验'
        out['net_debt_unconfirmed_components'] = ['其他应付款中是否有债务性质项目','短期存款的可用性（暂不加回）']
        provenance['net_debt'] = {'kind':'DERIVED_UNVERIFIED','source':POPMART_ANNUAL+'#page=222',
            'observation_period':'2025-12-31','note':out['net_debt_note']}
    if out.get('dps') is None or out.get('dps_currency') != 'CNY':
        out['dps'] = 2.3817
        out['dps_currency'] = 'CNY'
        out['dividend_basis'] = '2025年报董事会建议末期股息2.3817人民币/股，作为DDM研究起点；不是已支付股息，决议及未来派息率需另核验'
        provenance['dps'] = {'kind':'OFFICIAL_REFERENCE','source':POPMART_ANNUAL+'#page=291',
            'observation_period':'2025-12-31','note':out['dividend_basis']}
    out['field_provenance'] = provenance
    if finite(out.get('minority_equity')):
        out['equity_bridge_adjustment'] = out['minority_equity']
        out['equity_bridge_note'] = '扣除少数股东权益账面值作为研究近似，尚非少数权益公允价值'
    return out
