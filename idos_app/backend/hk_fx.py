"""Dated ECB reference FX for HK valuation display, never financial restatement."""
import datetime as dt
import hashlib
import math
import threading
import time
import xml.etree.ElementTree as ET

import requests

SOURCE='https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml'
NS='{http://www.ecb.int/vocabulary/2002-08-01/eurofxref}'
_cache=None
_until=0
_lock=threading.Lock()


def positive(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0


def parse(raw, reference_date):
    if len(raw)>128000 or b'<!DOCTYPE' in raw.upper():raise ValueError('汇率文档格式无效')
    root=ET.fromstring(raw)
    dates=root.findall('.//'+NS+'Cube[@time]')
    if len(dates)!=1:raise ValueError('汇率日期不唯一')
    day=dt.date.fromisoformat(dates[0].attrib['time'])
    if not 0<=(dt.date.fromisoformat(reference_date)-day).days<=7:raise ValueError('汇率已过期或日期在未来')
    rates={'EUR':1.0}
    for row in dates[0].findall(NS+'Cube'):
        ccy=row.attrib['currency'];value=float(row.attrib['rate'])
        if ccy in rates or not positive(value):raise ValueError('汇率重复或数值无效')
        rates[ccy]=value
    if not positive(rates.get('HKD')):raise ValueError('缺少同日港币汇率')
    return {'status':'available','provider':'欧洲央行 ECB','source':SOURCE,
            'date':day.isoformat(),'reference_date':reference_date,'base':'EUR','rates':rates,
            'content_hash':hashlib.sha256(raw).hexdigest(),
            'note':'同日欧元参考汇率交叉换算；用于估值展示，非可成交汇率。汇率超过7个日历日不采用。'}


def fetch():
    global _cache,_until
    today=dt.datetime.now(dt.timezone.utc).date().isoformat()
    with _lock:
        if _cache and time.monotonic()<_until:
            # Date validation is repeated when consumed; a cache never refreshes its observation date.
            return {**_cache,'reference_date':today}
        try:
            with requests.get(SOURCE,timeout=12,stream=True) as r:
                r.raise_for_status()
                if r.url!=SOURCE:raise ValueError('汇率来源发生跳转')
                raw=b''
                for chunk in r.iter_content(16384):
                    raw+=chunk
                    if len(raw)>128000:raise ValueError('汇率文档过大')
            result=parse(raw,today);result['fetched_at']=dt.datetime.now(dt.timezone.utc).isoformat()
            _until=time.monotonic()+3600
        except Exception as exc:
            result={'status':'unavailable','source':SOURCE,'reference_date':today,
                    'reason':'未取得有效的同日官方参考汇率（'+type(exc).__name__+'）；保留原币估值，不与港币报价直接比较。'}
            _until=time.monotonic()+300
        _cache=result
        return dict(result)


def conversion(stock, currency):
    """Pure validation of frozen FX. Recomputes never request today's rate."""
    fx=stock.get('valuation_fx') or {}
    if not isinstance(fx,dict):fx={}
    reason='缺少可靠汇率；保留原币估值，暂停港币股价比较。'
    try:
        day=dt.date.fromisoformat(fx['date']);reference=dt.date.fromisoformat(fx['reference_date'])
        rates=fx['rates'];numerator=rates['HKD'];denominator=rates[currency]
        if (fx.get('status')!='available' or fx.get('source')!=SOURCE or fx.get('base')!='EUR'
                or not 0<=(reference-day).days<=7 or not positive(numerator) or not positive(denominator)):
            raise ValueError('汇率来源、方向、日期或数值无效')
        quote_day=str(stock.get('as_of') or '')[:10].replace('/','-')
        if quote_day and abs((dt.date.fromisoformat(quote_day)-day).days)>7:
            raise ValueError('汇率与报价时点相差超过7天')
        rate=numerator/denominator
        if not positive(rate):raise ValueError('交叉汇率无效')
        return {'status':'converted','from_currency':currency,'to_currency':'HKD','rate':rate,
                'date':fx['date'],'reference_date':fx['reference_date'],'source':SOURCE,
                'provider':'欧洲央行 ECB','formula':f'1 {currency} = {numerator} / {denominator} HKD',
                'note':fx.get('note','同日欧元参考汇率交叉换算；非可成交汇率。')}
    except (KeyError,ValueError,TypeError,OverflowError) as exc:
        if isinstance(exc,ValueError):reason='汇率核验未通过：'+str(exc)+'；保留原币估值，暂停港币股价比较。'
        return {'status':'unavailable','from_currency':currency,'to_currency':'HKD',
                'reason':fx.get('reason') or reason,'source':SOURCE}
