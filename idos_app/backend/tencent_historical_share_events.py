"""Pre-publication capital snapshots from exact original HKEX returns.

These are dated observations, not year-end facts or fully diluted denominators.
Part A treasury shares and Part B repurchases awaiting cancellation are distinct.
The annual-report publication date is the frozen knowledge cutoff, even if the
request is made years later. Same-day returns are excluded without time evidence.
"""
import datetime as dt
from copy import deepcopy

from hk_historical_sources import TENCENT

RETURNS = {
    2024: dict(
        url='https://www.hkexnews.hk/listedco/listconews/sehk/2025/0407/2025040701334.pdf',
        hash='0f9046977baed5e7e8230063a1384e6a1f56dab34ab3b3710d77e561d9c45dce',
        published_at='2025-04-07', observed_at='2025-04-07', opening_date='2025-04-03',
        code='00700', unit='shares', opening_issued=9202391012, option_net_issued=784603,
        issued_total=9203175615, issued_ex_treasury=9203175615, treasury=0,
        pending_count=10,
        pending=[('2025-03-24',980000),('2025-03-25',989000),('2025-03-26',990000),
                 ('2025-03-27',981000),('2025-03-28',982000),('2025-03-31',1002000),
                 ('2025-04-01',991000),('2025-04-02',996000),('2025-04-03',1011000),
                 ('2025-04-07',1350000)]),
    2025: dict(
        url='https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0408/2026040801737.pdf',
        hash='2ec5c5e06d08e009d9d737efff40a81bc9adbc341e5f04c1000e9bea43add92e',
        published_at='2026-04-08', observed_at='2026-04-08', opening_date='2026-04-02',
        code='00700', unit='shares', opening_issued=9125546916, option_net_issued=50720,
        issued_total=9125597636, issued_ex_treasury=9125597636, treasury=0,
        pending_count=7,
        pending=[('2026-03-26',590000),('2026-03-27',610000),('2026-03-30',624000),
                 ('2026-03-31',621000),('2026-04-01',603000),('2026-04-02',615000),
                 ('2026-04-08',1979000)]),
}


def audit(disclosure, verify_document):
    """Failure of this optional evidence cannot invalidate verified annual FCFF."""
    result = dict(status='unavailable', issued_total=None, treasury=None,
        pending_cancellation=None, issued_after_repurchase=None, change_from_year_end=None,
        award_trust_shares=None, basic_shares=None, diluted_shares=None,
        valuation_shares=None, ready_for_per_share=False, pending_rows=[], checks=[],
        note='仅核验公告时点股数，未作为估值分母；不拿年末奖励计划持股回填公告时点。')
    def fail(reason):
        return {**result, 'reason':reason}
    year = disclosure.get('year')
    annual = next((d for d in TENCENT if d['year'] == year), None)
    record = RETURNS.get(year)
    if not record or not annual or any(disclosure.get(k) != annual[k] for k in ('hash','published_at','issued_shares')):
        return fail('股本公告未与指定原始年报及公开日绑定，不跨年替代')
    if disclosure.get('report_date',f'{year}-12-31') != f'{year}-12-31':
        return fail('财年截止日不匹配，不混用不同时点股数')
    r = deepcopy(record)
    try:
        cutoff = dt.date.fromisoformat(annual['published_at'])
        observed = dt.date.fromisoformat(r['observed_at'])
        published = dt.date.fromisoformat(r['published_at'])
        opening = dt.date.fromisoformat(r['opening_date'])
        if not dt.date(year,12,31) < opening <= observed <= published < cutoff:
            return fail('公告日期未通过时点校验；没有公开时刻证据的同日公告也不提前使用')
        counts = ('opening_issued','option_net_issued','issued_total','issued_ex_treasury','treasury','pending_count')
        if r.get('code') != '00700' or r.get('unit') != 'shares' or any(type(r.get(k)) is not int or r[k] < 0 for k in counts):
            return fail('原始股数、证券代码或单位无效，未生成调整值')
        pending = r['pending']
        if not isinstance(pending,list) or len(pending) != r['pending_count'] or not pending:
            return fail('回购待注销明细不完整；不能把缺项当成零')
        dates=[]
        for date,count in pending:
            day=dt.date.fromisoformat(date)
            if type(count) is not int or count < 0 or day > observed:
                return fail('待注销明细数量或日期无效')
            dates.append(day)
        if len(set(dates)) != len(dates) or dates != sorted(dates):
            return fail('待注销逐日明细重复或顺序异常，停止汇总')
        total_pending=sum(count for _,count in pending)
        checks=[
            ('公告内已发行股数变动',r['opening_issued']+r['option_net_issued']==r['issued_total']),
            ('已发行总数与库存股分类',r['issued_ex_treasury']+r['treasury']==r['issued_total']),
            ('待注销明细完整性',len(pending)==r['pending_count']),
            ('扣减待注销后股数为正',0 < r['issued_ex_treasury']-total_pending <= r['issued_total']),
        ]
        if not all(ok for _,ok in checks):
            return fail('公告内股数勾稽不一致，暂停使用该时点股数')
        if not verify_document(r['url'],r['hash']):
            return fail('指定股本公告未取得或文件指纹不符；年度底稿仍单独保留')
    except (KeyError,TypeError,ValueError,OverflowError):
        return fail('股本公告字段缺失或格式无效，未推导股数')
    except Exception:
        # Optional retrieval must not take down the already verified EV result.
        return fail('股本公告核验暂不可用；年度底稿仍单独保留')
    return {**result,'status':'snapshot_reconciled','cutoff':annual['published_at'],
        'observed_at':r['observed_at'],'published_at':r['published_at'],'opening_date':r['opening_date'],
        'opening_issued':r['opening_issued'],'option_net_issued':r['option_net_issued'],
        'issued_total':r['issued_total'],'treasury':r['treasury'],
        'issued_ex_treasury':r['issued_ex_treasury'],'pending_cancellation':total_pending,
        'issued_after_repurchase':r['issued_ex_treasury']-total_pending,
        'change_from_year_end':r['issued_total']-annual['issued_shares'],
        'source':r['url'],'content_hash':r['hash'],'policy_source':r['url']+'#page=3',
        'publication_basis':'公告第1页呈交日期与港交所发布日一致；保守只采用年报公开日前的原始公告，不采用同日或后来披露。',
        'pending_rows':[dict(date=date,shares=count,source=r['url']+'#page=2') for date,count in pending],
        'checks':[dict(label=label,status='matched') for label,_ in checks],
        'note':'公告A栏库存股与B栏回购待注销分开扣除；B栏仍含在A栏已发行总数中。扣减后仅是待核验基数，不是基本／稀释股数。',
        'remaining':'该公告未给出同日奖励计划持股、未归属奖励及完整期权存量；也未更新同期现金与其他权益调整。不能沿用年末数、不能把期权净发行数当作期权消耗数量。',
        'change_note':'与财年末的差额仅表示两个已发行股数时点的净变化，不是逐项完整滚动核验，不用于调整年末FCFF或现金余额。'}
