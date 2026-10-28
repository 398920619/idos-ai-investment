"""Reviewed original-year option schedules, NOT an option pricing model.

Directors' reports: 2024 PDF pp32-40; 2025 pp32-39. Continuation rows
inherit their visibly merged grant/exercise-period cells, not another year.
Every movement and price band reconciles to the independently recorded Note 35.
The caller verifies the original PDF before calling the capital audit.
"""
import datetime as dt
import hashlib
import json
import math
from decimal import Decimal
from pathlib import Path

LEDGER_PATH = Path(__file__).with_name('data') / 'tencent_option_cohorts.json'
LEDGER_HASH = '17b1002ea6a3c234007942bd8df68943f938604107997907b80d61b269ae2ec7'
DOCUMENTS = {
    2024: ('95b0652da8294527d150a56a9de293627b53e73b4a4c21202c153ea6eb4e9134',149,38,39),
    2025: ('2a7547168077c3d9994af673125e77612e8656bc0f17ad189371d7e4088f4e98',129,37,38),
}
MOVEMENTS = {'opening':'options_open','granted':'options_granted',
             'exercised':'options_exercised','lapsed':'options_lapsed','outstanding':'options_outstanding'}
VESTING = {
    1:'授予满1年起，每年50%，共2批',2:'授予满1年起，每年三分之一，共3批',
    3:'授予满1年起，每年25%，共4批',4:'授予满2年起，每年25%，共4批',
    5:'授予满3年起，每年25%，共4批',6:'授予满5年一次性归属',
    7:'满足约定条件后，自行权期首日起每年25%，共4批',
    8:'自行权期首日起，每年25%，共4批',9:'自行权期首日起，每年50%，共2批',
    10:'自行权期首日起，每年三分之一，共3批',11:'行权期首日一次性归属',
}


def load_rows(year):
    payload=LEDGER_PATH.read_bytes()
    if hashlib.sha256(payload).hexdigest()!=LEDGER_HASH:
        raise ValueError('unreviewed option schedule')
    return json.loads(payload).get(str(year), [])


def diagnose_moneyness(terms,market):
    """Arithmetic exposure only, not fair value or a lower bound for employee awards.

    Vesting/forfeiture, time value and behaviour are deliberately NOT invented.
    Keep source quality (2024 reference versus 2025 exchange close) explicit.
    """
    result={'status':'unavailable','currency':'HKD','underlying_price':None,
            'covered_options':None,'in_the_money_options':None,'intrinsic_amount_hkd':None,
            'year_end_fair_value':None,'ready_for_valuation':False,'rows':[],
            'formula':'逐批 Σ max(年末普通股价格－合同行权价, 0) × 该批期末未行权份数',
            'note':'仅为价内金额核对，不是期权估值或价值下限。含未归属工具，未估计归属、离职、行权行为及时间价值；不能替代年末权利价值、不能作为权益扣款或稀释分母。2024仅采用已核验机构年末参考价，其证据等级保留。'}
    try:
        if terms['status']!='terms_reconciled' or terms['period']!=market['period']:
            raise ValueError('unverified or mismatched period')
        price=market.get('stock_close') or market.get('stock_price_reference')
        if (not price or price['period']!=terms['period'] or price['code']!='00700'
                or price['unit']!='HKD_per_share' or price['currency']!='HKD'
                or price['status'] not in ('observed','cross_checked_reference')
                or type(price['value']) not in (int,float) or not math.isfinite(price['value']) or price['value']<=0):
            raise ValueError('unverified stock price')
        spot=Decimal(str(price['value']));total=Decimal(0);count=itm=0;seen=set();details=[]
        for row in terms['rows']:
            n=row['outstanding'];strike=row['strike_hkd']
            if (type(n) is not int or n<0 or type(strike) not in (int,float) or not math.isfinite(strike) or strike<=0
                    or row['strike_currency']!='HKD' or row['period']!=terms['period'] or row['id'] in seen):
                raise ValueError('invalid schedule input')
            seen.add(row['id'])
            if not n:continue
            difference=max(spot-Decimal(str(strike)),Decimal(0));amount=difference*n
            total+=amount;count+=n
            if difference>0:itm+=n
            details.append({'id':row['id'],'grant_date':row['grant_date'],'outstanding':n,'strike_hkd':strike,
                            'intrinsic_amount_hkd':float(amount),'source':row['source']})
        if type(terms['outstanding']) is not int or count!=terms['outstanding'] or count<=0:
            raise ValueError('incomplete quantities')
        if not math.isfinite(float(total)):
            raise ValueError('non-finite diagnostic')
        result.update(status='arithmetic_only',period=terms['period'],underlying_price=price['value'],
                      price_basis=price.get('basis','交易所原始普通股收盘价'),price_status=price['status'],
                      price_source=price['source'],price_content_hash=price['content_hash'],
                      covered_options=count,in_the_money_options=itm,intrinsic_amount_hkd=float(total),rows=details)
    except (KeyError,ValueError,TypeError,ArithmeticError,OverflowError):
        result['reason']='年末价格或期权批次未通过同年、币种与数量核验，未计算价内金额，也不使用其他日期补齐'
    return result


def audit(disclosure, values, bands):
    """Fail closed independently, so a bad schedule does not erase annual FCFF."""
    def unavailable(reason):
        return {'status':'unavailable','reason':reason,'rows':[],
                'weighted_remaining_years':None,'year_end_fair_value':None,'ready_for_valuation':False}
    year=disclosure.get('year') if isinstance(disclosure,dict) else None
    spec=DOCUMENTS.get(year) if type(year) is int else None
    if type(year) is not int or not spec or disclosure.get('hash')!=spec[0] or disclosure.get('report_date',f'{year}-12-31')!=f'{year}-12-31':
        return unavailable('期权批次与原始年度文件不匹配')
    try:
        raw=load_rows(year)
    except (OSError,ValueError,TypeError,AttributeError):
        return unavailable('原始期权批次底稿未取得或格式无效')
    if not isinstance(raw,list) or len(raw)!=spec[1]:
        return unavailable('原始期权批次行数不完整，未推导剩余期限')
    period=dt.date(year,12,31);seen=set();rows=[];totals={key:0 for key in MOVEMENTS}
    try:
        for r in raw:
            if not isinstance(r,dict):raise ValueError('invalid row')
            identifier=r.get('id');page=r.get('page');note=r.get('vesting_note')
            if (not isinstance(identifier,str) or not identifier.startswith(f'{year}-p{page}-r') or identifier in seen
                    or type(page) is not int or not 32<=page<=spec[2] or type(note) is not int or note not in VESTING):
                raise ValueError('duplicate or invalid row identity')
            seen.add(identifier)
            for key in MOVEMENTS:
                if type(r.get(key)) is not int or r[key]<0:raise ValueError('invalid count')
                totals[key]+=r[key]
            if r['opening']+r['granted']-r['exercised']-r['lapsed']!=r['outstanding']:
                raise ValueError('movement conflict')
            grant,start,end=[dt.date.fromisoformat(r[key]) for key in ('grant_date','exercise_start','expiry_date')]
            if not grant<=period or not grant<=start<=end:raise ValueError('invalid dates')
            if end!=grant.replace(year=grant.year+7)-dt.timedelta(days=1):raise ValueError('contract date conflict')
            if r['outstanding'] and end<=period:raise ValueError('expired outstanding option')
            if type(r.get('strike_hkd')) not in (int,float):raise ValueError('invalid strike type')
            strike=Decimal(str(r['strike_hkd']))
            if not strike.is_finite() or strike<=0 or strike*100!=(strike*100).to_integral_value():
                raise ValueError('invalid HKD strike')
            rows.append({**r,'unit':'份','strike_currency':'HKD','remaining_days':(end-period).days if r['outstanding'] else None,
                'vesting_terms':VESTING[note], 'source':disclosure['url']+'#page='+str(page),
                'vesting_source':disclosure['url']+'#page='+str(spec[3]+(note==11)),
                'period':period.isoformat(),'published_at':disclosure['published_at'],'content_hash':spec[0]})
    except (KeyError,ValueError,TypeError,ArithmeticError,OverflowError):
        return unavailable('期权批次数量、日期、行权价或归属条款无效／不一致')
    if any(type(values.get(reference)) is not int or totals[key]!=values[reference] for key,reference in MOVEMENTS.items()):
        return unavailable('期权批次变动合计与附注35不一致，未推导剩余期限')
    outstanding=[r for r in rows if r['outstanding']]
    if not outstanding:return unavailable('没有可核验的存续期权，未假定零价值')
    for index,(low,high,_) in enumerate(bands):
        count=sum(r['outstanding'] for r in outstanding if low<=r['strike_hkd']<=high)
        if count!=values.get(f'option_band_{index}'):
            return unavailable('期权批次行权价区间与附注35不一致')
    total=totals['outstanding']
    weighted_strike=sum(Decimal(str(r['strike_hkd']))*r['outstanding'] for r in outstanding)/total
    try:
        reported_strike=Decimal(str(values['options_average_strike']))
        if not reported_strike.is_finite() or abs(weighted_strike-reported_strike)>Decimal('0.005'):
            return unavailable('期权批次加权行权价与附注35不一致')
    except (KeyError,ArithmeticError,ValueError):
        return unavailable('期权加权行权价缺失或无效')
    weighted_days=sum(r['outstanding']*r['remaining_days'] for r in outstanding)/total
    return {'status':'terms_reconciled','period':period.isoformat(),'rows':rows,
        'reviewed_rows':len(rows),'outstanding_rows':len(outstanding),'outstanding':total,
        'weighted_strike_hkd':float(weighted_strike),'weighted_remaining_years':weighted_days/365.25,
        'earliest_expiry':min(r['expiry_date'] for r in outstanding),'latest_expiry':max(r['expiry_date'] for r in outstanding),
        'year_end_fair_value':None,'ready_for_valuation':False,
        'note':'逐行变动、五项合计、行权价区间及加权行权价已与附注35核对。合同剩余年限按期末存续数量加权、实际天数除以365.25计算，不是预期行权年限，也未从年末重新计算7年。',
        'remaining':'准确行权价、到期日和批次归属条款已补齐；仍缺与年末匹配的定价输入及归属／提前行权估计。未把当年授予日公允价值、内在价值或全额行权所得当作年末权利价值。',
        'vesting_note':'批次条款并不披露每个子批次剩余未行权数量；未将首次可行权日等同全数已归属，也未按当前剩余总数重新平均分批。'}
