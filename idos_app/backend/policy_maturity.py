"""Fetch and group the official Treasury marketable-debt schedule by remaining life."""
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

import requests

API = 'https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/debt/mspd/mspd_table_3_market'
SOURCE = 'https://fiscaldata.treasury.gov/datasets/monthly-statement-public-debt/detail-of-treasury-securities-outstanding/'
ROOT = Path(__file__).resolve().parent
SEED = ROOT/'data/us_treasury_maturity_202609.json'
CACHE = ROOT.parent/'upgrade/cache/policy-treasury-maturity.json'


def group(rows, as_of):
    period = date.fromisoformat(as_of)
    cutoffs = [period.replace(year=period.year+n, day=min(period.day, 28))
               if period.month == 2 else period.replace(year=period.year+n) for n in (1,2,3)]
    totals = [0.0]*4
    securities = {}
    for row in rows:
        cusip = row['security_class2_desc']
        raw = row['outstanding_amt']
        if not re.fullmatch(r'[A-Z0-9]{9}', cusip or '') or raw in (None, 'null', ''):
            continue
        if row['record_date'] != as_of:
            raise ValueError('财政部返回了其他观察期间')
        amount = float(raw)/1000
        if amount <= 0:
            continue
        maturity = date.fromisoformat(row['maturity_date'])
        if maturity <= period:
            continue
        identity = (maturity, amount)
        if cusip in securities:
            if securities[cusip] != identity:
                raise ValueError('同一证券的余额或到期日冲突')
            continue
        securities[cusip] = identity
        bucket = next((i for i, cutoff in enumerate(cutoffs) if maturity <= cutoff), 3)
        totals[bucket] += amount
    if len(securities) < 100 or not all(totals):
        raise ValueError('逐券明细覆盖不足，保留上次来源')
    return {'as_of':as_of, 'source':SOURCE, 'count':len(securities),
            'buckets':[{'label':label,'amount':round(total,3)} for label,total in
                       zip(('0–12 个月','12–24 个月','24–36 个月','36 个月以上'),totals)],
            'basis':'MSPD 表3可交易证券逐券剩余期限，含少量政府账户持有。余额单位十亿美元，按券号去重，排除已到期和无法定位的项目。'}


def _fetch(params):
    response = requests.get(API, params=params, timeout=(5,12))
    response.raise_for_status()
    return response.json()


def collect(as_of=None):
    if as_of is None:
        latest = _fetch({'fields':'record_date','sort':'-record_date','page[size]':1})
        as_of = latest['data'][0]['record_date']
    result = _fetch({'filter':'record_date:eq:'+as_of, 'page[size]':10000,
                     'fields':'record_date,security_class2_desc,maturity_date,outstanding_amt'})
    if result['meta']['total-pages'] != 1:
        raise ValueError('逐券数据超过一次可核验的下载范围')
    return group(result['data'], as_of)


def reviewed_maturity():
    for path in (CACHE, SEED):
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
    return None


def refresh():
    data = collect()
    old = reviewed_maturity()
    if old and old['as_of'] > data['as_of']:
        raise ValueError('来源返回较早期间')
    data['fetched_at'] = datetime.now(timezone.utc).isoformat()
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=CACHE.parent, delete=False, mode='w', encoding='utf-8') as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, allow_nan=False)
        pending = Path(handle.name)
    pending.replace(CACHE)
    return data
