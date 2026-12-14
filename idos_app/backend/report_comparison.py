"""Read-only differences between explicit saved versions; no research or repricing."""
KEYS = ('S', 'W', 'O', 'T', 'SO', 'ST', 'WO', 'WT')


def _matrix(report):
    result = {key: [] for key in KEYS}
    for section in report.get('sections') or []:
        if section.get('title') != 'SWOT 与 TOWS':
            continue
        for row in section.get('evidence') or []:
            for key in (row.get('swot_type'), row.get('tows_type')):
                if key in result and isinstance(row.get('claim'), str) and row['claim'].strip():
                    result[key].append(row['claim'])
    return result


def _identity(report):
    company = report.get('company') or {}
    stock = (report.get('snapshot') or {}).get('stock') or {}
    return {'version': report.get('version'), 'created_at': report.get('created_at'),
            'financial_period': company.get('report_date'), 'as_of': company.get('as_of'),
            'financial_currency': stock.get('financial_currency') or stock.get('reporting_currency'),
            'valuation_currency': (report.get('valuation') or {}).get('currency')}


def compare_reports(current, baseline):
    from research_quality import strategy_progress
    code = str((current.get('company') or {}).get('code') or '').upper()
    if not code or code != str((baseline.get('company') or {}).get('code') or '').upper():
        raise ValueError('只能比较同一公司的明确保存版本')
    if not current.get('version') or not baseline.get('version'):
        raise ValueError('比较双方必须有保存版本标识')
    now, old = _matrix(current), _matrix(baseline)
    active,previous=strategy_progress(current),strategy_progress(baseline)
    rows = []
    for key in KEYS:
        # Exact saved wording only: no semantic equivalence or validity inference.
        a, b = set(now[key]), set(old[key])
        rows.append({'key': key, 'current_count': len(now[key]), 'baseline_count': len(old[key]),
                     'current_usable':active['groups'][key]['usable_count'] if active['diagnosed'] else None,
                     'baseline_usable':previous['groups'][key]['usable_count'] if previous['diagnosed'] else None,
                     'added': list(dict.fromkeys(x for x in now[key] if x not in b)),
                     'not_listed': list(dict.fromkeys(x for x in old[key] if x not in a)),
                     'retained_wording_count': len(a & b)})
    identities = [_identity(current), _identity(baseline)]
    basis = []
    for key, label in [('financial_period', '财报期间'), ('as_of', '数据时点'),
                       ('financial_currency', '财报币种'), ('valuation_currency', '估值币种')]:
        a, b = (row[key] for row in identities)
        basis.append({'label': label, 'current': a, 'baseline': b,
                      'status': 'unknown' if a in (None, '') or b in (None, '') else 'same' if a == b else 'different'})
    for key, label in [('snapshot', '保存的财务输入与假设'), ('valuation', '保存的估值结果')]:
        a, b = current.get(key), baseline.get(key)
        basis.append({'label': label, 'status': 'unknown' if not a or not b else 'same' if a == b else 'different'})
    return {'schema': 'saved-report-comparison/1', 'code': code,
            'current': identities[0], 'baseline': identities[1], 'basis': basis, 'strategy': rows,
            'current_covered': sum(bool(now[k]) for k in KEYS),
            'baseline_covered': sum(bool(old[k]) for k in KEYS),
            'current_usable':active['usable_groups'] if active['diagnosed'] else None,
            'baseline_usable':previous['usable_groups'] if previous['diagnosed'] else None,
            'note': '只比较保存版本的栏目数量与原文措辞。新增不等于成立，不再列出不等于被证伪；措辞修改可能同时计入新增与不再列出。底稿比较包含资料与说明元数据，底稿不同不等于计算数值必然改变。不合并观点、不更新行情、不调用AI。'}
