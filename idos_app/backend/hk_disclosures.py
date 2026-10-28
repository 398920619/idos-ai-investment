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

# A pinned, dated primary document also belongs in report collection. An IR
# navigation page or broker directory cannot stand in for its financial text.
from hk_reviewed_statements import DOCUMENTS as REVIEWED_STATEMENTS
_ali=REVIEWED_STATEMENTS['09988']
DOCUMENTS['09988']=[{'title':'阿里巴巴2026财年年报（截至2026-03-31）',
    'url':_ali['url'],'published_at':_ali['published_at'],
    'reporting_period':_ali['period'],'provider':'香港交易所公司披露',
    'kind':'指定财年公司年报原文；不代表最新中期业绩',
    'expected_sha256':_ali['sha256'],'required_pages':[183,185,186,190,191,238]}]


def supplement(code, data):
    out = dict(data)
    if code in ('01810', '09988'):
        from hk_reviewed_statements import supplement as reviewed_supplement
        return reviewed_supplement(code, out)
    if code == '00883':
        from cnooc_disclosures import supplement as cnooc_supplement
        return cnooc_supplement(code, out)
    if code == '00700':
        return tencent_supplement(out)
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
    out['currency_note'] = '2025年报报表为人民币千元，接口金额为元，财报保留人民币；估值仅在汇率核验通过后换算港币并比较股价。'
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
        out['dps_period'] = '2025 财年末期（建议）'
        out['dividend_basis'] = '2025年报董事会建议末期股息2.3817人民币/股，作为DDM研究起点；不是已支付股息，决议及未来派息率需另核验'
        provenance['dps'] = {'kind':'OFFICIAL_REFERENCE','source':POPMART_ANNUAL+'#page=291',
            'observation_period':'2025-12-31','published_at':'2026-04-21','note':out['dividend_basis']}
    out['field_provenance'] = provenance
    if finite(out.get('minority_equity')):
        out['equity_bridge_adjustment'] = out['minority_equity']
        out['equity_bridge_note'] = '扣除少数股东权益账面值作为研究近似，尚非少数权益公允价值'
    return out


def tencent_supplement(data):
    """Dated annex fact, checked against the official 2025 annual report.

    English PDF SHA256: 2a7547168077c3d9994af673125e77612e8656bc0f17ad189371d7e4088f4e98.
    PDF page 218, Note 19(a), RMB million: additions 6,839 (not closing balance).
    """
    from financial_derivation import finite
    from official_materials import TENCENT_KNOWN_ANNUAL
    out=dict(data)
    if out.get('report_date')!='2025-12-31':return out
    # Require positive issuer/period reconciliation, rather than supplement an
    # empty or conflicting statement merely because its code matches.
    checks={'net_income':224842000000,'cash':141041000000,'operating_ebit':241562000000}
    if not all(finite(out.get(key)) for key in checks):return out
    for key,expected in checks.items():
        if abs(out[key]-expected)>max(1000,abs(expected)*.00001):
            out['data_warnings']=[*out.get('data_warnings',[]),'接口与腾讯2025年报关键金额冲突，暂停附注补充：'+key]
            return out
    if out.get('financial_currency')!='CNY':return out
    provenance=dict(out.get('field_provenance',{}))
    if out.get('right_of_use_additions') is None:
        out['right_of_use_additions']=6839000000
        provenance['right_of_use_additions']={'kind':'OFFICIAL_REFERENCE','source':TENCENT_KNOWN_ANNUAL+'#page=218',
            'observation_period':'2025-12-31','published_at':'2026-04-09','value':6839000000,
            'note':'2025年报附注19(a)：新增使用权资产6,839人民币百万元，转换为元；不含土地使用权，后续年度不可沿用'}
    out['field_provenance']=provenance
    # Reference amounts are deliberately separate from valuation adjustments.
    # An investment's carrying amount is not its after-tax distributable value.
    facts=[('期末已发行股数',9120235999,'股',244),
           ('回购待注销股份（次年1月注销）',6322000,'股',246),
           ('奖励计划持股（包含在已发行股数中）',81092614,'股',245),
           ('联营公司投资账面值',342409000000,'CNY',132),
           ('合营公司投资账面值',6303000000,'CNY',132),
           ('非流动定期存款',70302000000,'CNY',132),
           ('流动定期存款',236801000000,'CNY',132),
           ('受限现金（不可直接当多余现金）',6977000000,'CNY',132)]
    out['capital_structure_reference']={'period':'2025-12-31','published_at':'2026-04-09',
        'content_hash':'2a7547168077c3d9994af673125e77612e8656bc0f17ad189371d7e4088f4e98',
        'rows':[{'label':label,'value':value,'unit':unit,'source':TENCENT_KNOWN_ANNUAL+'#page='+str(page)} for label,value,unit,page in facts],
        'note':'已核对指定年度原文，仅作拆分核验。历史待注销股份不从当前股数再次扣减；奖励持股不等同库存股；账面投资和定期存款未直接加回估值，须排除现金流重复、限制及税负。'}
    if finite(out.get('minority_equity')) and out.get('equity_bridge_adjustment') is None:
        out['equity_bridge_adjustment']=out['minority_equity']
        out['equity_bridge_note']='扣除少数股东权益账面值作为研究近似；未加回长期投资和定期存款，不能视作完整分部估值'
        provenance['equity_bridge_adjustment']={**(provenance.get('minority_equity') or {}),
            'source':TENCENT_KNOWN_ANNUAL+'#page=133' if out['minority_equity']==86913000000 else '接口少数股东权益，尚未与原文对齐','observation_period':'2025-12-31','currency':'CNY',
            'kind':'BOOK_VALUE_APPROXIMATION','note':out['equity_bridge_note']}
    return out
