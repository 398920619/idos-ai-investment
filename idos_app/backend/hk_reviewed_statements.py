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
                 'equity':(1060886000000,186,'归母股东权益，不含夹层权益7,845百万元及少数权益57,539百万元'),
                 'ordinary_income_adjustment':(2312000000,183,'夹层权益增值转回：归母利润103,592 + 2,312 = 普通股利润105,904百万元；非经常性收益，不自动外推')},
        # Only these positively identified provider aggregates may be replaced.
        'incorrect':{'capex':130660000000,'equity':1068731000000},
        'references':[
            ('股权法投资购入（不计入现金资本支出）',3723000000,190),
            ('夹层权益（不属于普通股净资产）',7845000000,186),
            ('普通股股东应占利润',105904000000,183),
            ('折旧、设备减值与土地租赁费合计（不能视作纯折旧）',37067000000,190),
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
    out['cashflow_review_reason']=doc['reason']
    out['valuation_model_blockers']={**out.get('valuation_model_blockers',{}),
                                      **{m:doc['reason'] for m in ['DCF','路径DCF','EV/EBITDA']}}
    out['capital_structure_reference']={
        'period':doc['period'],'published_at':doc['published_at'],'content_hash':doc['sha256'],
        'note':doc['reason']+' 以下保留原文金额，和手动研究假设分开。',
        'rows':[{'label':label,'value':value,'unit':'CNY','source':doc['url']+'#page='+str(page)}
                for label,value,page in [*[(note,value,page) for value,page,note in doc['facts'].values()],*doc['references']]]}
    return out
