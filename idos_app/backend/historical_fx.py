"""Official historical reference rates; never consult the current FX adapter.

ECB rates are published after Hong Kong trading hours. With date-only disclosure
evidence we conservatively use an observation strictly BEFORE that date.
"""
import datetime as dt
import hashlib
import threading
import time
import xml.etree.ElementTree as ET

import requests
from hk_fx import NS, positive

SOURCE = 'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml'
LIMIT = 20_000_000
_lock = threading.Lock()
_cache = None
_until = 0


def parse(raw):
    if len(raw) > LIMIT or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('历史汇率文档格式无效')
    observations = {}
    for node in ET.fromstring(raw).findall('.//' + NS + 'Cube[@time]'):
        day = dt.date.fromisoformat(node.attrib['time']).isoformat()
        if day in observations:
            raise ValueError('历史汇率日期重复')
        rates = {'EUR': 1.0}
        for row in node.findall(NS + 'Cube'):
            currency, rate = row.attrib['currency'], float(row.attrib['rate'])
            if currency in rates or not positive(rate):
                raise ValueError('历史汇率重复或数值无效')
            rates[currency] = rate
        observations[day] = rates
    if not observations:
        raise ValueError('历史汇率为空')
    return {'observations': observations, 'source': SOURCE, 'base': 'EUR',
            'content_hash': hashlib.sha256(raw).hexdigest()}


def fetch():
    global _cache, _until
    with _lock:
        if _cache is not None and time.monotonic() < _until:
            return _cache
        try:
            with requests.get(SOURCE, stream=True, timeout=15) as response:
                response.raise_for_status()
                if response.url != SOURCE:
                    raise ValueError('历史汇率来源发生跳转')
                raw = bytearray()
                for chunk in response.iter_content(65536):
                    raw.extend(chunk)
                    if len(raw) > LIMIT:
                        raise ValueError('历史汇率文档过大')
            result = parse(bytes(raw))
            result['fetched_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
            _until = time.monotonic() + 3600
        except Exception as exc:
            result = {'source': SOURCE, 'error': '官方历史汇率获取或核验失败（' + type(exc).__name__ + '）'}
            _until = time.monotonic() + 60
        _cache = result
        return result


def conversion(currency, published_at, archive=None):
    """Same-day EUR cross rates, at most seven calendar days old; no backfill."""
    unavailable = {'status': 'unavailable', 'from_currency': currency,
                   'to_currency': 'HKD', 'source': SOURCE, 'reference_date': published_at}
    try:
        cutoff = dt.date.fromisoformat(published_at)
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
        if cutoff > today:
            raise ValueError('披露日在未来')
        if currency == 'HKD':
            return {**unavailable, 'status': 'identity', 'rate': 1.0,
                    'source': None, 'note': '原始每股金额已为港币，不进行汇率换算。'}
        data = fetch() if archive is None else archive
        if data.get('source') != SOURCE or data.get('base') != 'EUR':
            raise ValueError(data.get('error') or '历史汇率来源或基准币无效')
        days = [day for day in data.get('observations', {}) if day < published_at]
        if not days:
            raise ValueError('没有披露日前的官方汇率')
        day = max(days)
        if not 1 <= (cutoff - dt.date.fromisoformat(day)).days <= 7:
            raise ValueError('披露日前历史汇率超过7个日历日')
        rates = data['observations'][day]
        numerator, denominator = rates.get('HKD'), rates.get(currency)
        if not positive(numerator) or not positive(denominator):
            raise ValueError('缺少同日原币与港币汇率')
        rate = numerator / denominator
        if not positive(rate):
            raise ValueError('交叉汇率无效')
        return {**unavailable, 'status': 'available', 'rate': rate, 'date': day,
                'provider': '欧洲央行 ECB', 'formula': f'1 {currency} = {numerator} / {denominator} HKD',
                'content_hash': data.get('content_hash'), 'fetched_at': data.get('fetched_at'),
                'note': '采用披露日前最近一条ECB同日交叉参考汇率，非成交价。当前取得的官方历史序列，并非当日下载存档；不据此认证交易收益。'}
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        return {**unavailable, 'reason': str(exc) + '；不使用最新、固定或未来汇率回填。'}
