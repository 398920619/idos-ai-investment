"""Versioned, source-bound observations. Never calls valuation or an LLM."""
import copy
import hashlib
import json
from datetime import date
from pathlib import Path

import local_store

CATALOG = Path(__file__).with_name('data') / 'popmart_depth_2025.json'


def catalog():
    return json.loads(CATALOG.read_text(encoding='utf-8'))


def applicable(report):
    configuration = catalog()
    company = report.get('company') or {}
    stock = report.get('snapshot', {}).get('stock') or {}
    return (company.get('code') == configuration['company_code']
            and company.get('report_date') == configuration['financial_period']
            and stock.get('financial_currency') == configuration['financial_currency'])


def observations(report, configuration=None):
    """Check every source window against the hash-bound PDF itself, not an AI summary."""
    configuration = configuration or catalog()
    from upgrade.documents_worker import CACHE_ROOT, open_reader
    from document_library import locate
    documents = {d.get('content_hash'): d for d in report.get('collection', {}).get('documents', [])}
    readers, rows, excluded = {}, [], []
    cutoff = str(report.get('company', {}).get('as_of') or '').replace('/', '-')[:10]
    for item in configuration['items']:
        digest = item['document_hash']
        doc = documents.get(digest)
        try:
            if not doc or doc.get('metadata_only') or not doc.get('id'):
                raise ValueError('所选报告未保存该指纹的全文来源')
            if not doc.get('published_at'):
                raise ValueError('来源发布日期未记录，不能自动归入该历史研究版本')
            expected = configuration['sources'][digest]
            if any(doc.get(key) != expected.get(key) for key in ('provider', 'published_at', 'url')):
                raise ValueError('机构、日期或原文地址与已核对文件标识不一致')
            if date.fromisoformat(doc['published_at'][:10]) > date.fromisoformat(cutoff):
                raise ValueError('来源发布时间晚于基础快照的数据时点，未跨时点回填')
            if digest not in readers:
                raw = (CACHE_ROOT / (digest + '.pdf')).read_bytes()
                if hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError('原PDF指纹不一致')
                readers[digest] = open_reader(raw)
            citations = [{'page': item['page'], 'quote': item['quote']}, *item.get('additional_quotes', [])]
            for citation in citations:
                page = readers[digest].pages[citation['page'] - 1]
                normalize = lambda text: ''.join(str(text).split())
                if not 15 <= len(citation['quote']) <= 800 or normalize(citation['quote']) not in normalize(page.extract_text()):
                    raise ValueError('连续原文未能在指定PDF页定位')
                if citation['page'] not in locate(doc, citation['quote']):
                    raise ValueError('本地逐页索引与原PDF不一致')
            rows.append({
                'section': item['section'], 'claim': item['claim'], 'claim_type': 'observation',
                'source': doc['url'], 'as_of': doc['published_at'],
                'kind': ('机构观点／历史研究；非当前一致预期' if item['kind'] == 'opinion' else '原文摘录／人工整理披露观察；解释仍待核验'),
                'evidence_ids': [doc['id']], 'supporting_quote': item['quote'],
                'additional_quotes': copy.deepcopy(item.get('additional_quotes', [])),
                'page_anchors': {doc['id']: list(dict.fromkeys(c['page'] for c in citations))},
                'printed_page_anchors': {doc['id']: [c['page'] - (item['page'] - item['printed_page']) for c in citations]} if item.get('printed_page') is not None else {},
                'observation_period': item['observation_period'],
                'measurement_scope': item.get('measurement_scope'),
                'mechanism': item['mechanism'], 'variable': item['watch'], 'indicator': item['watch'],
                'falsifier': item['falsifier'], 'counterargument': item['alternative'],
                'counterargument_kind': 'hypothesis',
                'citation_check': '原PDF指纹与指定页连续摘录已核对',
                'semantic_check': '披露观察与有边界的研究解释；不构成独立事实审计或投资结论',
                'curated_observation_id': item['key'],
                'argument': {'importance': 'decision_critical' if item['key'] in ('quarter-overall', 'quarter-channels', 'quarter-preliminary', 'growth-profit', 'ip-concentration', 'region-mix', 'channels', 'product-mix') else 'material'},
            })
        except (ValueError, OSError, IndexError, KeyError) as error:
            excluded.append({'key': item['key'], 'reason': str(error)})
    return rows, excluded


def enrich(base):
    if not applicable(base):
        raise ValueError('原文补充目前适用于泡泡玛特2025财年CNY快照；其他公司与期间不得套用该材料。')
    report = copy.deepcopy(base)
    acquisition_failures = []
    configuration = catalog()
    documents = report.setdefault('collection', {}).setdefault('documents', [])
    known_hashes = {document.get('content_hash') for document in documents}
    for digest, metadata in configuration.get('sources', {}).items():
        if not metadata.get('acquire') or digest in known_hashes:
            continue
        try:
            cutoff = date.fromisoformat(str(report['company'].get('as_of') or '').replace('/', '-')[:10])
            if date.fromisoformat(metadata['published_at']) > cutoff:
                raise ValueError('材料晚于基础快照时点，未获取或回填')
            from upgrade.documents_worker import extract_document
            document = extract_document({**metadata, 'expected_sha256': digest})
            if (document.get('error') or document.get('metadata_only') or
                    document.get('content_hash') != digest or not document.get('pages_total')):
                raise ValueError('新增原文未通过文件指纹及全文格式校验，未补入研究材料')
            document.update(id='SRC-'+digest[:24], retrieved_at=local_store.now(), pdf_file_complete=True,
                            text_extraction_complete=document.get('pages_parsed') == document.get('pages_total'))
            documents.append(document); known_hashes.add(digest)
        except (ValueError, OSError) as error:
            acquisition_failures.append({'source': metadata['title'], 'reason': str(error)})
    rows, excluded = observations(report)
    if not rows:
        raise ValueError('当前未取得可逐页复核的新增原文；没有编造内容或重用不匹配期间。')
    for key in ('record_id', 'record_kind', 'business_research'):
        report.pop(key, None)
    original_version = base.get('source_enrichment', {}).get('base_version') or base['version']
    # A newer catalogue replaces only this module's previous observations in
    # the new candidate. Reusing the old rows would bind a new identity to stale
    # quotes; the old saved candidate itself remains immutable.
    for section in report['sections']:
        section['evidence'] = [e for e in section.get('evidence', []) if not e.get('curated_observation_id')]
    for row in rows:
        section = next(s for s in report['sections'] if s['title'] == row['section'])
        section.setdefault('evidence', []).append(row)
    for section in report['sections']:
        if section['title'] == '管理层与公司治理':
            for entry in section.get('evidence', []):
                if any(row['curated_observation_id'] == 'leadership-scope' for row in rows) and str(entry.get('claim') or '').startswith('现有材料未提供董事长、CEO及CFO'):
                    entry['context_note'] = '这是基础版本当时的资料缺口。本版已补充年报中的职责背景；具体决策回报、承诺兑现和接班安排仍需另行核验，不能继续把已补背景写成完全未取得。'
                elif str(entry.get('context_note') or '').startswith('这是基础版本当时的资料缺口。'):
                    entry.pop('context_note', None)
    report['source_enrichment'] = {
        'schema': 'source-depth/1', 'base_version': original_version,
        'verified_at': catalog()['verified_at'], 'observations': len(rows), 'excluded': excluded,
        'acquisition_failures': acquisition_failures,
        'ai_called': False, 'note': '新增原文观察及有边界的解释；旧版保留。财务、行情与估值沿用基础快照；季度经营更新单列观察期间，不与全年财报混算或直接年化。来源日期与数据期间分列，推论仍须核验。',
    }
    report['display_notice'] = report['source_enrichment']['note']
    report['ai'] = {**report.get('ai', {}), 'can_resume': False}
    from research_quality import attach
    attach(report, report.get('collection', {}))
    notice = report.get('display_notice', '')
    report['display_notice'] = report['source_enrichment']['note'] + (' ' + notice if notice != report['source_enrichment']['note'] else '')
    assert report['snapshot'] == base['snapshot'] and report['valuation'] == base['valuation']
    # Stable identity: retries and concurrent clicks share one version. A changed
    # verified catalogue creates a different candidate; the old one stays frozen.
    identity = {'base': original_version, 'rows': rows, 'schema': 'source-depth/1'}
    version = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    report['version'] = version
    report['created_at'] = local_store.now()
    from report_reader import frozen_view, frozen_markdown
    report['markdown'] = frozen_markdown(frozen_view(report))
    rid = 'source-depth-' + version
    with local_store.connection() as connection:
        inserted = connection.execute('INSERT OR IGNORE INTO records VALUES(?,?,?,?,?)',
            (rid, 'report_candidate', json.dumps(report, ensure_ascii=False, allow_nan=False), report['created_at'], report['created_at'])).rowcount
        if inserted:
            connection.execute('INSERT INTO audit(action,target,payload,created_at) VALUES(?,?,?,?)',
                ('source_depth_saved', rid, json.dumps({'code': report['company']['code'], 'base_version': original_version, 'ai_called': False}), report['created_at']))
        saved = connection.execute('SELECT payload FROM records WHERE id=?', (rid,)).fetchone()
    result = json.loads(saved['payload'])
    result['record_id'] = rid
    return result
