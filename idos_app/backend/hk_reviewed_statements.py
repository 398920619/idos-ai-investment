"""Issuer/period-bound original-statement corrections, never generic zero filling."""
import copy
from financial_derivation import finite

DOCUMENTS = {
    '01810': {
        'period':'2025-12-31', 'published_at':'2026-04-28', 'basis':'IFRS',
        'url':'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0428/2026042800526.pdf',
        'sha256':'b787f0290513e48a95078ed2a68dc1e240da68d204e5dd9aedc59b66a7c75ec2',
        'anchors':{'net_income':41643389000,'cash':26914377000,'operating_ebit':47900920000,'ocf':34142377000},
        'facts':{'capex':(12769155000,278,'现金购入物业、设备、土地使用权及无形资产合计'),
                 'lease_current':(2079368000,362,'流动租赁负债'),
                 'lease_noncurrent':(3634869000,362,'非流动租赁负债'),
                 'borrowings_total':(36123659000,399,'借款合计，含可转债，不再次叠加债券')},
        'references':[
            ('使用权资产新增总额（含土地，未直接作为融资租赁再投资）',3189548000,362),
            ('租赁负债其他非现金变动（不等同新增资产）',3010894000,399),
            ('分期购入无形资产应付款',2803642000,399),
            ('基金投资者负债',13906689000,399),
            ('经营利润中包含的金融工具公允价值收益',13311733000,270)],
        'reason':'小米2025年报：使用权资产新增含土地，租赁负债非现金变动不等于新增资产；分期购入无形资产、基金投资者负债及经营利润中的投资收益尚未与再投资和净债务统一口径。现金资本支出已补齐，不把上述缺口按零处理。',
    },
    '09988': {
        'period':'2026-03-31', 'published_at':'2026-06-18', 'basis':'US GAAP',
        'url':'https://www.hkexnews.hk/listedco/listconews/sehk/2026/0618/2026061800844.pdf',
        'sha256':'cfd546af210e57bbf687c4c34eba6826fa61b6cf2c4c54638a703c1d74ed4cc7',
        'anchors':{'net_income':103592000000,'cash':131530000000,'operating_ebit':50150000000,'ocf':76213000000},
        'facts':{'capex':(126937000000,190,'土地、物业设备126,063百万元 + 无形资产874百万元；不含股权法投资3,723百万元'),
                 'depreciation_amortization':(45014000000,238,'物业设备折旧34,963百万元（PDF238页）+无形资产及版权摊销10,051百万元（PDF190页）；不加回土地经营租赁费用和设备减值'),
                 'equity':(1060886000000,186,'归母股东权益，不含夹层权益7,845百万元及少数权益57,539百万元'),
                 'ordinary_income_adjustment':(2312000000,183,'夹层权益增值转回：归母利润103,592 + 2,312 = 普通股利润105,904百万元；非经常性收益，不自动外推')},
        # Only these positively identified provider aggregates may be replaced.
        'incorrect':{'capex':130660000000,'equity':1068731000000,'depreciation_amortization':47118000000},
        'references':[
            ('股权法投资购入（不计入现金资本支出）',3723000000,190),
            ('夹层权益（不属于普通股净资产）',7845000000,186),
            ('普通股股东应占利润',105904000000,183),
            ('折旧、设备减值与土地租赁费合计（不能视作纯折旧）',37067000000,190),
            ('物业及设备当期折旧（附注15单独披露）',34963000000,238),
            ('无形资产及版权摊销',10051000000,190)],
        'reason':'阿里采用美国会计准则，经营租赁维持费用口径，不能套用全部租赁融资化公式；接口折旧摊销合计混含设备减值和土地租赁费，需拆分并核对营运资本、版权及权益桥接后才能用于DCF或EV/EBITDA。不得用经营租赁新增替代融资租赁新增。',
    },
}


def supplement(code, data):
    out = copy.deepcopy(data)
    doc = DOCUMENTS.get(code)
    if not doc or out.get('report_date') != doc['period'] or out.get('financial_currency') != 'CNY':
        return out
    if not all(finite(out.get(k)) and abs(out[k]-v) <= max(1,abs(v)*.000001) for k,v in doc['anchors'].items()):
        return out
    proof = out.setdefault('field_provenance', {})
    def user(key):
        return key in out.get('user_overrides', []) or (proof.get(key) or {}).get('user_supplied')
    def meta(value,page,note):
        return {'kind':'OFFICIAL_REFERENCE','source':doc['url']+'#page='+str(page),'value':value,
                'observation_period':doc['period'],'published_at':doc['published_at'],'content_hash':doc['sha256'],
                'currency':'CNY','unit':'元','scope':'consolidated','note':note}
    for key,(value,page,note) in doc['facts'].items():
        if user(key):continue
        previous=out.get(key)
        incorrect=doc.get('incorrect',{}).get(key)
        if previous is not None and previous != incorrect:continue
        out[key]=value
        proof[key]=meta(value,page,note)
        if previous is not None:
            proof[key]['provider_value']=previous
            out.setdefault('statement_corrections',[]).append({'field':key,'before':previous,'after':value,'source':proof[key]['source'],'note':note})
    # Recalculate only the recognized provider arithmetic; never overwrite a
    # separately reported or user-supplied cash-flow amount.
    old_capex=doc.get('incorrect',{}).get('capex')
    old_fcf=out['ocf']-old_capex if old_capex is not None else None
    if (not user('fcf') and not user('capex') and out.get('capex') == doc['facts']['capex'][0]
            and (out.get('fcf') is None or out.get('fcf') == old_fcf)):
        out['fcf']=out['ocf']-out['capex']
        proof['fcf']={**meta(out['fcf'],doc['facts']['capex'][1],'经营现金流减现金资本支出，仅为现金差额，不是规范FCFF'), 'kind':'DERIVED_UNVERIFIED'}
    out['accounting_basis']=doc['basis']
    reason=doc['reason']
    # An EBITDA arithmetic reconciliation does not validate a cash-flow model
    # or enterprise-to-common-equity bridge. Release only that calculation.
    if code == '09988':
        out.setdefault('code',code)
        da=out.get('depreciation_amortization')
        verified=(da == 45014000000 and not user('depreciation_amortization')
                  and proof.get('depreciation_amortization',{}).get('content_hash') == doc['sha256'])
        out['ebitda_scope_verified']=verified
        if verified:
            proof['depreciation_amortization']['sources']=[doc['url']+'#page=238',doc['url']+'#page=190']
            out['segment_disclosure_reference']={
                'period':doc['period'],'currency':'CNY','metric':'ADJUSTED_EBITA',
                'source':doc['url']+'#page=254','reconciliation_source':doc['url']+'#page=255',
                'published_at':doc['published_at'],'content_hash':doc['sha256'],
                'rows':[
                    {'id':'china_commerce','name':'中国电商集团','revenue':554217000000,'amount':107509000000},
                    {'id':'international_commerce','name':'国际数字商业集团','revenue':144170000000,'amount':-2051000000},
                    {'id':'cloud','name':'云智能集团','revenue':158132000000,'amount':14265000000},
                    {'id':'others','name':'其他业务','revenue':254367000000,'amount':-35737000000}],
                'reconciliation':[
                    {'name':'分部经调整 EBITA 合计','amount':83986000000},
                    {'name':'未分配项目（本期费用，不是总部成本现值）','amount':-5150000000},
                    {'name':'分部间抵销','amount':-2420000000},
                    {'name':'集团经调整 EBITA','amount':76416000000},
                    {'name':'非现金股权激励费用','amount':-11180000000},
                    {'name':'无形资产摊销及减值','amount':-5079000000},
                    {'name':'商誉减值及其他','amount':-10007000000},
                    {'name':'集团经营利润','amount':50150000000}],
                'notice':'原文为经调整 EBITA，不能作为 EBITDA；收入包含分部间交易。两项亏损保留负号，不得删掉或按零计值。未分配费用、抵销、股权激励及减值需在估值中明确处理，不能将本期费用直接视为现值。'}
            # Balance-sheet carrying amounts are evidence, not a completed
            # valuation bridge. In particular, immaterial is not exact zero.
            debt_rows=[('流动银行借款',28224000000),('非流动银行借款',47450000000),
                       ('非流动优先票据',117485000000),('非流动可转换优先票据',55861000000),
                       ('非流动可交换债券',10976000000)]
            out['debt_disclosure_reference']={
                'period':doc['period'],'currency':'CNY','source':doc['url']+'#page=185',
                'published_at':doc['published_at'],'content_hash':doc['sha256'],
                'rows':[{'label':label,'value':value} for label,value in debt_rows],
                'debt_carrying_subtotal':sum(v for _,v in debt_rows),
                'cash':131530000000,
                'notice':'以上为同年报账面借款及票据，不是最终估值净债务；现金可分配性、可转债处理、少数及夹层权益仍需核验。',
                'lease_note':'年报称无重大融资租赁，未披露精确为零；不据此将融资租赁余额或新增额填零。',
                'lease_source':doc['url']+'#page=203'}
            reason='阿里2026财年纯折旧及摊销已按年报拆分；美国会计准则经营租赁继续作为费用。DCF仍需核对营运资本中的版权投入、融资租赁再投资及普通股权益桥接；当期经营现金流减现金资本支出为负，不能硬改为正或套用稳定正增长。'
    out['cashflow_review_reason']=reason
    out['valuation_model_blockers']={**out.get('valuation_model_blockers',{}),
                                      **{m:reason for m in ['DCF','路径DCF','EV/EBITDA']}}
    if code == '09988' and out.get('ebitda_scope_verified'):
        out['valuation_model_blockers']['EV/EBITDA']='经营口径EBITDA已可计算；净债务、融资租赁、夹层权益和少数权益尚未完成一致口径桥接，暂不生成每股EV/EBITDA估值。总负债不能替代有息债务，缺项不能当零。'
    out['capital_structure_reference']={
        'period':doc['period'],'published_at':doc['published_at'],'content_hash':doc['sha256'],
        'note':reason+' 以下保留原文金额，和手动研究假设分开。',
        'rows':[{'label':label,'value':value,'unit':'CNY','source':doc['url']+'#page='+str(page)}
                for label,value,page in [*[(note,value,page) for value,page,note in doc['facts'].values()],*doc['references']]]}
    return out
