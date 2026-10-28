"""Original TME full-year preliminary results, available before Tencent's cutoff.

These are UNAUDITED subgroup book amounts, never Tencent's fair-value NCI.
Only each announcement's current-year RMB column is used, not later comparatives.
"""
from copy import deepcopy
from datetime import date
from historical_research import verified_document

RECORDS = {
    2024:dict(period='2024-12-31',published_at='2025-03-18',page=15,
        url='https://www.hkexnews.hk/listedco/listconews/sehk/2025/0318/2025031800951.pdf',
        hash='216c21dae419d94da0a49db63b931a831e017f2b8a4ba48036dd653b4f871693',
        currency='CNY',unit='million',audit_status='unaudited',
        holder_components=[2,29035,-520,-550,19845,20051],
        holder_equity=67863,nested_nci=1863,total_equity=69726,deferred_tax_liability=198,
        distribution=None),
    2025:dict(period='2025-12-31',published_at='2026-03-17',page=18,
        url='https://www.hkexnews.hk/listedco/listconews/sehk/2026/0317/2026031700836.pdf',
        hash='c15aad1b08527c9817eda39aed0e11aae6358d6c54ff17ba312190aab318914f',
        currency='CNY',unit='million',audit_status='unaudited',
        holder_components=[2,29919,-801,-664,22450,29381],
        holder_equity=80287,nested_nci=2763,total_equity=83050,deferred_tax_liability=504,
        distribution=dict(month='2025-03',received_percent=2,reported_gain_billion_cny=2.37,page=9)),
}
NOTE = ('腾讯音乐股东应占权益属于腾讯音乐的全体股东，不等于腾讯控股股东应占权益；'
        '其非控股权益属于腾讯音乐下属公司的外部股东，不是腾讯音乐自身外部股东在腾讯集团中的权益。'
        '本表只核对账面层次，不与腾讯集团少数权益或投资合计直接相加；'
        '各层公允价值、税后归属及合并抵销仍未齐，未按持股比例推算价值。')


def audit(disclosure):
    result=dict(status='unavailable',entity='腾讯音乐集团',note=NOTE,
        ready_for_valuation=False,holder_equity=None,nested_nci=None,total_equity=None,
        deferred_tax_liability=None,investment_tax_basis=None,disposal_tax=None,
        ultimate_tencent_percent=None,nci_fair_value=None,distribution=None,checks=[])
    try:
        year=disclosure['year']
        if type(year) is not int or year not in RECORDS:
            raise ValueError('该年度尚无腾讯音乐分层底稿')
        r=deepcopy(RECORDS[year]);period=date(year,12,31)
        cutoff=date.fromisoformat(disclosure['published_at'])
        if (date.fromisoformat(r['period'])!=period
                or disclosure.get('report_date',period.isoformat())!=period.isoformat()
                or not period<date.fromisoformat(r['published_at'])<=cutoff):
            raise ValueError('腾讯音乐原始资料年度或公开日期不符合历史截止日')
        if (r['currency'],r['unit'],r['audit_status'])!=('CNY','million','unaudited'):
            raise ValueError('原始资料币种、金额单位或审计状态不匹配')
        if not verified_document(r['url'],r['hash']):
            raise ValueError('腾讯音乐原始公告文件校验未通过')
        result.update(status='partial_evidence',period=r['period'],published_at=r['published_at'],
            knowledge_cutoff=cutoff.isoformat(),currency='CNY',original_unit='CNY_million',
            audit_status='unaudited',content_hash=r['hash'],source=r['url']+'#page='+str(r['page']),
            publication_source=r['url']+'#page=1',equity_status='unavailable',tax_status='unavailable',
            tax_note='该递延税负债是腾讯音乐集团整体账面余额，未逐项对应UMG或其他投资；不能据此倒算投资税基、认定免税或推算出售税款。')
        components=r.get('holder_components')
        valid=(isinstance(components,list) and len(components)==6
               and all(type(v) is int for v in components)
               and all(type(r.get(k)) is int and r[k]>=0 for k in ('holder_equity','nested_nci','total_equity')))
        checks=[]
        if valid:
            checks=[dict(label='腾讯音乐股东应占权益明细合计',difference=sum(components)-r['holder_equity']),
                    dict(label='股东应占权益加下属公司非控股权益',difference=r['holder_equity']+r['nested_nci']-r['total_equity'])]
            for check in checks:check['status']='matched' if check['difference']==0 else 'conflict'
        result['checks']=checks
        if valid and all(c['difference']==0 for c in checks):
            result.update(equity_status='book_reconciled',**{k:r[k]*1000000 for k in ('holder_equity','nested_nci','total_equity')})
        else:result['equity_reason']='权益明细或层次合计未通过校验，未采用其账面金额，也未将缺项当作零'
        tax=r.get('deferred_tax_liability')
        if type(tax) is int and tax>=0:
            result.update(tax_status='book_only',deferred_tax_liability=tax*1000000)
        event=r.get('distribution')
        if event:
            # This source establishes a receipt event, not closing-date ownership.
            if (year!=2025 or event.get('month')!='2025-03' or type(event.get('received_percent')) is not int
                    or event['received_percent']!=2 or type(event.get('reported_gain_billion_cny')) not in (int,float)
                    or event['reported_gain_billion_cny']!=2.37 or event.get('page')!=9):
                result['distribution_reason']='股份分派事件未通过年度及原文口径核验'
            else:
                result['distribution']={**event,'measurement_basis':'distribution_event',
                    'source':r['url']+'#page=9','status':'event_only',
                    'year_end_tme_percent':None,'ultimate_tencent_percent':None,'tax_basis':None,
                    'note':'原公告说明2025年3月收到UMG 2%股份，之后直接持有并列为FVOCI；未单列年末实际比例。23.7亿元为公告报告的视同处置收益，不是股份成本、税基、现金收入或年末公允价值。未将2%外推至年末，也未与其他日期的11.45%相减或乘腾讯持股比例。'}
    except (KeyError,TypeError,ValueError,OverflowError) as exc:
        result['reason']=str(exc)
    except Exception:
        result['reason']='腾讯音乐原始资料暂不可核验，保留其他已核验底稿'
    return result
