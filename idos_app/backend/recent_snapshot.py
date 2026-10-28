"""Recover an intact recent source snapshot, never mix periods or quote vintages."""
import copy
import json
import math
from datetime import datetime, timezone
import local_store
from input_alignment import report_date


def has_statements(stock):
    def number(key):
        value = stock.get(key)
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return (bool(stock.get('report_date')) and stock.get('financial_currency') in ('CNY', 'HKD', 'USD')
            and number('shares') and stock['shares'] > 0
            and any(number(key) for key in ('revenue', 'net_income', 'equity', 'total_assets')))


def recover(code, reason, current=None):
    if not (code.isdigit() and len(code) in (5, 6)):
        return None
    current = current or {}
    now = datetime.now(timezone.utc)
    # Select only this issuer. Read-only: do not refresh the original timestamp
    # or write recovered values into the latest-response cache.
    with local_store.connection() as connection:
        rows = connection.execute("""SELECT id,payload FROM records
            WHERE kind='research_pack'
              AND CASE WHEN json_valid(payload) THEN json_extract(payload,'$.stock.code') END=?
            ORDER BY created_at DESC LIMIT 80""", (code,)).fetchall()
    for row in rows:
        try:
            stock = json.loads(row['payload'])['stock']
            if not isinstance(stock,dict):continue
            provenance=stock.get('field_provenance',{})
            if not isinstance(provenance,dict):continue
            timestamp = datetime.fromisoformat(stock['fetched_at'].replace('Z', '+00:00'))
            if timestamp.tzinfo is None:timestamp = timestamp.astimezone()
            age = (now-timestamp).total_seconds()
            if not 0 <= age <= 86400:continue
            if stock.get('code') != code or stock.get('data_source') != 'live':continue
            if stock.get('user_overrides') or stock.get('snapshot_recovery'):continue
            if any(p.get('user_supplied') for p in provenance.values() if isinstance(p, dict)):continue
            if not stock.get('raw_reports') or not has_statements(stock):continue
            period=report_date(stock['report_date'])
            if not period:continue
            if current.get('report_date') and report_date(current['report_date']) != period:continue
            if current.get('financial_currency') in ('CNY','HKD','USD') and current['financial_currency'] != stock['financial_currency']:continue
            price = stock.get('price')
            if not isinstance(price, (int, float)) or isinstance(price, bool) or not math.isfinite(price) or price <= 0:continue
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
        result = copy.deepcopy(stock)
        notice = (reason+'；当前展示24小时内保存的完整接口快照，非本次实时结果。'
                  '行情时间：'+str(stock.get('as_of') or '未知')+'；财报期末：'+stock['report_date']+
                  '。股价、汇率与财务数据整份保留，不与新行情拼接，请稍后刷新。')
        result.update(data_status='cached_reference', fetch_warning=notice, cache_note=notice,
                      snapshot_recovery={'pack_id':row['id'], 'original_fetched_at':stock['fetched_at'],
                                         'attempted_at':now.isoformat(), 'reason':reason})
        result['notes'] = list(stock.get('notes') or [])+[notice]
        return result
    return None
