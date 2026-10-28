"""Reviewed AFM archive transcription, not year-end ownership or valuation.

The original archived page was inspected in a browser. The pinned local capture
is an accessibility transcript, NOT original HTML or a fresh network validation.
Archive time proves availability by that date, not the first publication date.
"""
import hashlib
import json
from datetime import date
from pathlib import Path

LEDGER_PATH = Path(__file__).with_name('data') / 'tencent_umg_afm_20250525.json'
CAPTURE_PATH = LEDGER_PATH.with_suffix('.txt')
LEDGER_HASH = '23032ddff295247567cb0c7e39b6066302c3b9260ef963e6aab414969b6fdd85'


def audit(year, cutoff):
    result = dict(status='unavailable', rows=[], registered_shares=None,
                  registered_votes=None, actual_year_end_parent_percent=None,
                  tax_basis=None, noncontrolling_value=None, ready_for_valuation=False,
                  note='仅核验2025年5月21日申报时点的持有路径。5月25日存档证明该日已公开，不代表首次发布日期。'
                  '这不是年末实际持股，也不是腾讯普通股股数；未推算最终归母份额、逐项税基或少数权益价值。'
                  '协议投票权不计入股份合计，反向持股未简单连乘或重复计价。')
    try:
        if type(year) is not int or year != 2025:
            raise ValueError('没有该年度的监管股数底稿，未跨年回填')
        payload = LEDGER_PATH.read_bytes()
        if hashlib.sha256(payload).hexdigest() != LEDGER_HASH:
            raise ValueError('监管股数底稿未通过完整性核验')
        data = json.loads(payload)
        if hashlib.sha256(CAPTURE_PATH.read_bytes()).hexdigest() != data['capture_sha256']:
            raise ValueError('监管历史页面留存未通过完整性核验')
        if not (date(year, 1, 1) <= date.fromisoformat(data['notification_date'])
                <= date.fromisoformat(data['archived_at']) <= date(year, 12, 31)
                and date.fromisoformat(data['archived_at']) <= date.fromisoformat(cutoff)):
            raise ValueError('监管存档在历史截止日尚不可用或不属于本年度')
        result.update(status='archived_notification_only', rows=data['rows'],
                      notification_date=data['notification_date'], archived_at=data['archived_at'],
                      source=data['source'], evidence_kind=data['capture_kind'],
                      registered_shares=sum(r['shares'] for r in data['rows']),
                      registered_votes=sum(r['votes'] for r in data['rows']))
    except OSError:
        result['reason'] = '监管历史底稿或页面留存不可读取；保留缺口'
    except (ValueError, TypeError, KeyError) as exc:
        result['reason'] = str(exc)
    return result
