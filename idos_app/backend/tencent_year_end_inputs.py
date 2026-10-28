"""Reviewed historical market observations, not employee-option fair values.

HKMA daily tables retain their original tenor/quote basis; no interpolation,
zero-curve conversion, or latest-data substitution is performed. The reviewed
extract is pinned independently of the financial-statement ledger. Updating it
requires reviewing source dates, columns and hashes again.
"""
import hashlib
import json
import math
import re
from copy import deepcopy
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

LEDGER_PATH = Path(__file__).with_name('data') / 'tencent_year_end_market.json'
LEDGER_HASH = '377f5642bd733e15c445bba593d8f3596e8c7185a88e8c07e2daca81335898bb'


def load_year(year):
    payload = LEDGER_PATH.read_bytes()
    if hashlib.sha256(payload).hexdigest() != LEDGER_HASH:
        raise ValueError('unreviewed market ledger')
    return json.loads(payload)[str(year)]


def _source(row, host):
    url = urlparse(row['source'])
    if (url.scheme != 'https' or url.hostname != host or url.username or url.password
            or not re.fullmatch(r'[0-9a-f]{64}', row['content_hash'])
            or not row['location']):
        raise ValueError('unverified source identity')


def _number(value, positive=False):
    if type(value) not in (float, int) or not math.isfinite(value) or (positive and value <= 0):
        raise ValueError('invalid observation')


def _reviewed_fields(record, year):
    """Semantic checks complement the byte pin; evidence cannot set model gates."""
    period = f'{year}-12-31'
    if record['period'] != period:
        raise ValueError('wrong period')
    date.fromisoformat(record['retrieved_on'])
    close, reference = record.get('stock_close'), record.get('stock_price_reference')
    for item, kind in [(close, 'close'), (reference, 'reference')]:
        if item is None:
            continue
        _number(item['value'], positive=True)
        if (item['period'] != period or item['code'] != '00700'
                or item['currency'] != 'HKD' or item['unit'] != 'HKD_per_share'):
            raise ValueError('wrong price basis')
        if kind == 'close':
            _source(item, 'www.hkex.com.hk')
            if item['status'] != 'observed':
                raise ValueError('not an observed close')
        else:
            _source(item, 'www.troweprice.com')
            other = item['cross_check']
            _source(other, 'files.bocomgroup.com')
            _number(other['value'], positive=True)
            if (item['status'] != 'cross_checked_reference' or other['value'] != item['value']
                    or other['unit'] != item['unit'] or other['code'] != item['code']
                    or other['document_date'] != f'{year+1}-01-02'):
                raise ValueError('conflicting corroboration')
    rates = record['rate_observations']
    keys = set()
    for row in rates:
        _source(row, 'www.hkma.gov.hk')
        if (row['period'] != period or row['currency'] != 'HKD'
                or row['unit'] != 'percent_per_annum' or row['key'] in keys
                or not row['tenor'] or not row['basis']):
            raise ValueError('wrong rate basis')
        keys.add(row['key'])
        if row['value'] is None:
            if row['status'] != 'not_reported':
                raise ValueError('missing observation mislabeled')
        else:
            _number(row['value'])
            if row['status'] != 'observed':
                raise ValueError('unobserved rate')
    return deepcopy({'period':period, 'retrieved_on':record['retrieved_on'],
                     'stock_close':close, 'stock_price_reference':reference, 'rate_observations':rates})


def audit(year):
    result = {
        'status': 'incomplete', 'stock_close': None, 'stock_price_reference': None, 'rate_observations': [],
        'risk_free_rate': None, 'expected_volatility': None,
        'expected_dividend_yield': None, 'expected_exercise_life': None,
        'year_end_option_value': None, 'ready_for_valuation': False,
        'note': '原始历史市场观察与期权定价假设分开。收益率保留原期限及百分比年率；没有将债券收益率直接用作零息利率，没有填补缺失期限。收盘价是普通股价格，不是期权价值。',
        'timing_note': '历史表在本次核验时下载，未取得当年的完整发布版本及具体发布时间；只能用于年报公开后的财年末重建，不能据此声称可在年末当时交易。',
        'remaining': [
            '仍缺经核验的期限匹配零息曲线及复利口径，未自动套用短期、授予日或美元利率',
            '仍缺年末预期波动率、未来股息及提前行权／离职行为的可靠估计依据；历史波动率也不能不加说明当作预期波动率',
            '仍需逐项对齐归属、奖励及子公司权利与FCFF费用，不能同时扣权利价值并重复增加稀释分母',
        ],
    }
    if type(year) is not int or year not in (2024, 2025):
        result['reason'] = '尚未核验该年度的定价依据'
        return result
    try:
        # Only the hash-pinned extract is admitted; no live provider fallback.
        result.update(_reviewed_fields(load_year(year), year))
    except (OSError, ValueError, KeyError, TypeError):
        result['reason'] = '年末市场底稿缺失、损坏或未经复核；未采用其他年份或最新数据'
    if result['stock_close'] is None:
        result['remaining'].insert(0, '机构年末参考价格已交叉核验，但交易所原始收盘记录仍未取得；两种证据等级分开保留' if result['stock_price_reference'] else '该年末普通股收盘价尚未从原始行情资料核验；不以其他日期价格代替')
    return result
