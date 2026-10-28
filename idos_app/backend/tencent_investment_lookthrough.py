"""Year-specific UMG shareholder disclosures: evidence, never equity valuation.

Reviewed original annual reports, PDF pages 78 (2024) and 80 (2025).
AFM notification percentages can differ from actual year-end holdings. The
notification holder and aggregated votes are not ultimate economic ownership.
"""
from copy import deepcopy
from datetime import date
import math
from historical_research import verified_document
from tencent_umg_registration import audit as registration_audit

RECORDS = {
    2024: {
        'period':'2024-12-31', 'published_at':'2025-03-27', 'page':78,
        'hash':'c3aa0c44e766fb3d7fc3472444928f7f26aabe5d523da5c684b7fcbd25a8c9c9',
        'url':'https://downloads.ctfassets.net/e66ejtqbaazg/Yt3zzyacZ1VRFc3dcEt85/b9d00d3ac6ffedea5bb01c770e825c8b/UMG_2024_Annual_Report.pdf',
        'publication_source':'https://www.universalmusic.com/universal-music-group-board-publishes-2024-annual-report-and-agenda-for-2025-annual-general-meeting-of-shareholders/',
        'notification_date':'2023-06-30', 'notifying_holder':'Concerto Partners LLC',
        'registered_capital_percent':19.92, 'registered_voting_percent':48.33,
        'holding_entities':['Scherzo Investment B.V.','Concerto Investment B.V.'],
        'reverse_holding':dict(period='2024-12-31',holder='UMG',investee='TME',page=224,
            currency='EUR',unit='million',interest_percent=0.79,carrying_value=134,
            unrealized_gain=134,average_purchase_price_status='not_applicable'),
        'structure_event':None,
        'ownership_gap':'财团登记权益未拆分至腾讯、腾讯音乐及其他投资人；不能将财团19.92%全部归属腾讯，也不能使用2025年分派后的结构回填。',
    },
    2025: {
        'period':'2025-12-31', 'published_at':'2026-03-26', 'page':80,
        'hash':'9b98a385874b9b2226a58dfc36f0924a48628615f5b7d204a92f9ea0ed8e5d9d',
        'url':'https://assets.ctfassets.net/e66ejtqbaazg/7HObJrt5UDQfjjfKYN454B/201bf057190c5ed4ee185b04a34ec095/UMG_2025_Annual_Report.pdf',
        'publication_source':'https://www.universalmusic.com/universal-music-group-board-publishes-2025-annual-report-and-agenda-for-2026-annual-general-meeting-of-shareholders/',
        'notification_date':'2025-05-21', 'notifying_holder':'Tencent Holdings Limited',
        'registered_capital_percent':11.45, 'registered_voting_percent':39.90,
        'holding_entities':['Tencent Mobility Limited','Tencent Music Entertainment Hong Kong Limited'],
        'year_end_statement':dict(period='2025-12-31',page=163,holder='Tencent Holdings Limited',
            basis='indirect_via_two_subsidiaries',precision='approximate',interest_percent=11.45),
        'reverse_holding':dict(period='2025-12-31',holder='UMG',investee='TME',page=235,
            currency='EUR',unit='million',interest_percent=0.80,carrying_value=183,
            unrealized_gain=183,average_purchase_price_status='not_applicable'),
        'structure_event':{'date':'2025-03-26','note':'Concerto与Scherzo向财团投资人分派UMG股份；该变化仅属于2025年。'},
        'ownership_gap':'登记总比例包含腾讯音乐持有路径；未取得两条路径的年末实际份额及逐层归属，不能把11.45%直接当作腾讯股东经济权益，也不能把整体都乘腾讯音乐持股比例。',
    },
}
NOTE = ('以下仅为环球音乐一项投资的持有路径证据，不是全部投资清单。资本权益与投票权分开列示；'
        '投票权含协议汇总，不能代替经济权益。AFM按门槛申报，登记比例可能不同于年末实际比例。'
        '各层少数权益价值及反向持股仍须单独核验；同一投资若已包含在子公司整体价值中，不再另行重复加回或扣减。')


def year_end_statement_review(record, period, url):
    """Annual governance narrative is an approximate group holding, not a ledger.

    Called after the original report's publication and PDF integrity checks.
    Never derive exact shares, a path split, or ultimate ownership from this.
    """
    result=dict(status='unavailable',period=period,approximate_group_percent=None,
        exact_year_end_shares=None,actual_year_end_parent_percent=None,
        tax_basis=None,noncontrolling_value=None,ready_for_valuation=False,
        note='公司治理披露的集团持股约数不能替代最终归母比例或各路径的年末实际股数。'
             '不能据此确认5月申报股数延续至年末，不能反推精确股数或直接扣除腾讯音乐外部股东比例。'
             'UMG的金融工具递延税为多项投资汇总，不能分摊倒算该投资税基；各层少数权益仍须统一范围及消除重复。')
    if (not isinstance(record,dict) or period!='2025-12-31' or record.get('period')!=period
            or record.get('page')!=163 or record.get('holder')!='Tencent Holdings Limited'
            or record.get('basis')!='indirect_via_two_subsidiaries'
            or record.get('precision')!='approximate'
            or type(record.get('interest_percent')) not in (int,float)
            or record['interest_percent']!=11.45):
        result['reason']='年末约数说明的年度、主体或口径未通过核验'
        return result
    result.update(status='approximate_year_end_statement',approximate_group_percent=11.45,
        source=url+'#page=163',tax_scope_source=url+'#page=218')
    result['note']='年报董事独立性说明以2025年末为背景，称腾讯通过两家子公司间接持有约11.45%；'+result['note']
    return result


def reverse_holding_review(record, period, url):
    """Evidence for UMG -> TME, never TME -> UMG or Tencent's net claim.

    Called only after original annual document and publication gating succeeded.
    The disclosed 'na' is not zero purchase cost, and neither cost nor cumulative
    gains establishes a tax basis. No EUR conversion or recursive valuation here.
    """
    result=dict(status='unavailable',holder='UMG',investee='TME',period=period,
        interest_percent=None,carrying_value_eur=None,unrealized_gain_eur=None,
        average_purchase_price=None,tax_basis=None,ultimate_tencent_percent=None,
        nci_value=None,net_equity_adjustment=None,ready_for_valuation=False,
        note='这是UMG持有腾讯音乐的反向权益，金额属于UMG的投资资产，不能视作腾讯股东资产或少数权益扣项。存在双向持有路径，不能简单连乘比例；必须先统一各层权益范围、归属和重叠关系。平均购买价原文na表示不适用，不等于零；累计未实现收益不是税基，也不据此倒算零税基。保留欧元，不与人民币合计或自动换成港币。')
    if not isinstance(record,dict):
        result['reason']='反向持股底稿未取得';return result
    year=period[:4]
    expected_page={'2024':224,'2025':235}.get(year)
    if (expected_page is None or record.get('period')!=period or record.get('holder')!='UMG' or record.get('investee')!='TME'
            or record.get('page')!=expected_page or record.get('currency')!='EUR'
            or record.get('unit')!='million' or record.get('average_purchase_price_status')!='not_applicable'):
        result['reason']='反向持股年度、方向、单位或原文口径未通过核验';return result
    for key in ('interest_percent','carrying_value','unrealized_gain'):
        value=record.get(key)
        try:
            valid=(type(value) in (int,float) and math.isfinite(value) and value>=0
                   and (value<=100 if key=='interest_percent' else math.isfinite(value*1000000)))
        except OverflowError:
            valid=False
        if not valid:
            result['reason']='反向持股金额或比例未通过核验';return result
    result.update(status='original_year_disclosure',currency='EUR',original_unit='EUR_million',
        interest_percent=record['interest_percent'],carrying_value_eur=record['carrying_value']*1000000,
        unrealized_gain_eur=record['unrealized_gain']*1000000,
        average_purchase_price_status='not_applicable',source=url+'#page='+str(expected_page))
    return result


def audit(disclosure):
    result={'status':'unavailable','rows':[], 'ready_for_valuation':False,
            'after_tax_parent_value':None,'noncontrolling_value':None,'note':NOTE}
    try:
        year=disclosure['year']
        if type(year) is not int or year not in RECORDS:
            raise ValueError('没有该年度的原始投资底稿')
        r=deepcopy(RECORDS[year])
        period=date(year,12,31)
        cutoff=date.fromisoformat(disclosure['published_at'])
        if (date.fromisoformat(r['period'])!=period
                or disclosure.get('report_date',period.isoformat())!=period.isoformat()
                or not date.fromisoformat(r['notification_date'])<=period
                or not period<date.fromisoformat(r['published_at'])<=cutoff):
            raise ValueError('投资底稿年度或公开日期不符合本次历史截止日')
        for key in ('registered_capital_percent','registered_voting_percent'):
            value=r[key]
            if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=100:
                raise ValueError('登记比例未通过校验')
        event=r['structure_event']
        if event and not date(year,1,1)<=date.fromisoformat(event['date'])<=period:
            raise ValueError('持有结构变化不属于本年度')
        if not verified_document(r['url'],r['hash']):
            raise ValueError('原始投资年报未通过文件校验')
        r.update(entity='环球音乐 UMG',status='registered_interest_only',
                 source=r['url']+'#page='+str(r['page']),knowledge_cutoff=cutoff.isoformat(),
                 actual_year_end_parent_percent=None,tax_basis=None,disposal_tax=None,
                 after_tax_parent_value=None,noncontrolling_value=None,ready_for_valuation=False,
                 tax_gap='未取得各持有主体的逐项税基、税务管辖及处置／汇出税负；购买成本、账面值和合并递延税均不能替代。',
                 nci_gap='未取得财团／中间持有公司／非全资子公司各层外部权益的同日价值及重叠关系；未将账面少数权益、利润分成或持股补数当作估值。')
        r['reverse_holding_review']=reverse_holding_review(r.pop('reverse_holding',None),r['period'],r['url'])
        if year == 2025:
            r['registration_review']=registration_audit(year,cutoff.isoformat())
            r['year_end_statement_review']=year_end_statement_review(r.pop('year_end_statement',None),r['period'],r['url'])
        result.update(status='partial_evidence',rows=[r],period=period.isoformat(),knowledge_cutoff=cutoff.isoformat())
    except (KeyError,TypeError,ValueError,OverflowError) as exc:
        result['reason']=str(exc)
    except Exception:
        # Optional external evidence must not break verified parent-company facts.
        result['reason']='投资原始资料暂不可核验；保留缺口，不影响已核验的其他底稿'
    return result
