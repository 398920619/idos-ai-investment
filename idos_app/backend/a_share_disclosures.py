"""Bounded A-share filing discovery independent of optional AKShare helpers.

Uses the public announcement endpoint documented by AKShare's notice adapter.
The company code, announcement ID and publication date must match before a PDF
is offered to the existing reader. Directory metadata never becomes evidence.
"""
import json
import re
from datetime import date, timedelta
from urllib.parse import urlencode

import web_research as web


def documents(code, today=None, include_quarters=False):
    if not isinstance(code, str) or not re.fullmatch(r'\d{6}', code):
        return []
    today = today or date.today()
    begin = today - timedelta(days=540)
    params = {'sr': '-1', 'page_size': 100, 'page_index': 1, 'ann_type': 'A',
              'client_source': 'web', 'f_node': 1, 's_node': 0, 'stock_list': code,
              'begin_time': begin.isoformat(), 'end_time': today.isoformat()}
    _, _, raw = web.retrieve('https://np-anotice-stock.eastmoney.com/api/security/ann?' + urlencode(params))
    payload = json.loads(raw)
    data = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(data, dict) or not isinstance(data.get('list'), list):
        raise ValueError('公司公告目录未返回有效列表，请稍后重试')
    candidates = []
    for row in data['list']:
        if not isinstance(row, dict):
            continue
        issuers = row.get('codes')
        if not isinstance(issuers, list) or not any(
            isinstance(issuer, dict) and str(issuer.get('stock_code', '')).zfill(6) == code
            for issuer in issuers
        ):
            continue
        title = str(row.get('title') or '')
        types = '半年度|年度|第一季度|第三季度' if include_quarters else '半年度|年度'
        report = re.search(r'(20\d{2})年?(' + types + r')报告(?:[（(](?:修订|更新|更正).*?[）)])?$', title)
        if not report or any(word in title for word in ('摘要', '取消', '提示', '英文', '审议', '审核', '意见')):
            continue
        identifier = str(row.get('art_code') or '')
        if not re.fullmatch(r'AN\d+', identifier):
            continue
        stamp = str(row.get('notice_date') or '')[:10]
        try:
            published = date.fromisoformat(stamp)
        except ValueError:
            continue
        if not begin <= published <= today or int(report[1]) > published.year:
            continue
        candidates.append({
            'title': title,
            'url': f'https://pdf.dfcfw.com/pdf/H2_{identifier}_1.pdf',
            'notice_url': f'https://data.eastmoney.com/notices/detail/{code}/{identifier}.html',
            'published_at': stamp, 'issuer_code': code,
            'report_year': int(report[1]), 'report_type': report[2],
            'reporting_period': str(report[1]) + {'年度':'-12-31','半年度':'-06-30','第一季度':'-03-31','第三季度':'-09-30'}[report[2]],
            'provider': '公司公告 / 东方财富公开镜像',
            'kind': '公司披露文件镜像，需核对发行人、报告期及后续更正公告',
        })
    # Prefer the latest revision of each period, never two versions of one report.
    selected = {}
    for item in sorted(candidates, key=lambda item: item['published_at'], reverse=True):
        selected.setdefault((item['report_year'], item['report_type']), item)
    return list(selected.values())[:8 if include_quarters else 2]
