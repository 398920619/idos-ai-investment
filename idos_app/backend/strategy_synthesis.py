"""Multi-source, versioned research candidates; never changes model inputs or calls AI."""
import copy
import hashlib
import json
import re
from datetime import date
from pathlib import Path

import local_store

CATALOG = Path(__file__).with_name('data') / 'popmart_strategy_2026.json'


def catalog():
    return json.loads(CATALOG.read_text(encoding='utf-8'))


def basis_signature(rows):
    fields = ('claim', 'swot_type', 'tows_type', 'strategy_ref', 'strategy_refs', 'evidence_ids')
    return hashlib.sha256(json.dumps([{key:row.get(key) for key in fields} for row in rows],
                                    ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def input_signature(report, configuration):
    # Repeating this operation is idempotent, but changes made by another
    # research operation must never resolve back to an older candidate.
    pack_hashes = {source['content_hash'] for source in configuration['sources'].values()}
    context = {key:report.get(key) for key in ('company','snapshot','valuation')}
    context['sections'] = [s for s in report['sections'] if s['title'] != 'SWOT 与 TOWS']
    context['other_documents'] = [d for d in report.get('collection', {}).get('documents', [])
                                  if d.get('content_hash') not in pack_hashes]
    return hashlib.sha256(json.dumps(context, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def applicable(report, configuration):
    return (report.get('company', {}).get('code') == configuration['company_code']
            and report['company'].get('report_date') == configuration['financial_period']
            and report.get('snapshot', {}).get('stock', {}).get('financial_currency') == configuration['financial_currency'])


def html_text(raw):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(raw, 'html.parser')
    for node in soup(['script', 'style', 'noscript']):
        node.decompose()
    return soup.get_text(' ', strip=True)


def verified_bundle(base, configuration):
    """Read pinned originals, checking every citation independently, including opposing evidence."""
    from upgrade.documents_worker import CACHE_ROOT, extract_document, open_reader, _atomic_cache_write
    from web_research import retrieve
    normalize = lambda value: re.sub(r'\s+', '', str(value))
    cutoff = date.fromisoformat(str(base['company'].get('as_of') or '').replace('/', '-')[:10])
    documents, originals = {}, {}
    existing = {d.get('content_hash'): d for d in base.get('collection', {}).get('documents', [])}
    for key, metadata in configuration['sources'].items():
        digest = metadata['content_hash']
        if not re.fullmatch(r'[a-f0-9]{64}', digest):
            raise ValueError('来源指纹无效：'+key)
        if date.fromisoformat(metadata['published_at']) > cutoff:
            raise ValueError('材料晚于所选研究时点：'+metadata['title'])
        if metadata['format'] not in ('pdf', 'html'):
            raise ValueError('摘要或目录不得充作原文：'+key)
        if metadata['format'] == 'pdf':
            saved = existing.get(digest)
            if saved and any(saved.get(field) != metadata.get(field) for field in ('url', 'provider', 'published_at')):
                raise ValueError('所选来源标识不一致：'+key)
            doc = extract_document({**metadata, 'expected_sha256': digest})
            raw = (CACHE_ROOT / (digest+'.pdf')).read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError('PDF指纹核对未通过：'+key)
            originals[key] = open_reader(raw)
            doc.update(id=(saved or {}).get('id') or 'SY-'+digest[:24], pdf_file_complete=True,
                       text_extraction_complete=doc['pages_parsed'] == doc['pages_total'])
        else:
            path = CACHE_ROOT / (digest+'.html')
            if path.exists():
                raw = path.read_bytes()
            else:
                final, kind, raw = retrieve(metadata['url'], limit=3000000)
                if 'html' not in kind or final != metadata['url'] or hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError('网页已变化，需重新核验正文、日期与范围：'+key)
                _atomic_cache_write(path, raw)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError('网页指纹核对未通过：'+key)
            text = html_text(raw)
            if metadata['title_marker'] not in text or metadata['date_marker'] not in text:
                raise ValueError('网页标题或发布日期依据缺失：'+key)
            originals[key] = text
            # The local raw archive remains complete. The research excerpt
            # excludes navigation but does not pretend to be a PDF or database.
            start = text.index(metadata['title_marker'])
            end = text.find(metadata.get('end_marker', 'GENERAL DISCLOSURE'), start)
            excerpt = text[start:end if end > start else len(text)]
            doc = {**metadata, 'id':'SY-'+digest[:24], 'text':excerpt[:40000],
                   'metadata_only':False, 'pdf_file_complete':False,
                   'extraction_note':'公开网页正文；无PDF页码。原始HTML按指纹保存，非完整付费研报或数据库。'}
        documents[key] = doc
    evidence = {}
    for item in configuration['evidence']:
        source, quote = item['source_key'], item['quote']
        metadata = configuration['sources'][source]
        if not 5 <= len(quote) <= 800 or source not in originals:
            raise ValueError('引文不完整或来源未获取：'+item['id'])
        if metadata['format'] == 'pdf':
            page = item.get('page')
            if not isinstance(page, int) or isinstance(page, bool) or not 1 <= page <= len(originals[source].pages):
                raise ValueError('PDF页码不正确：'+item['id'])
            text = originals[source].pages[page-1].extract_text()
        else:
            if item.get('page') is not None or not item.get('anchor'):
                raise ValueError('网页须有正文定位，不能编造PDF页码：'+item['id'])
            text = originals[source]
            if normalize(item['anchor']) not in normalize(text):
                raise ValueError('网页定位段落未找到：'+item['id'])
        if normalize(quote) not in normalize(text):
            raise ValueError('指定原文未定位：'+item['id'])
        evidence[item['id']] = {**item, 'source':copy.deepcopy(metadata),
                               'document_id':documents[source]['id'],
                               'verification':'原始文件指纹及逐项引文位置已核对；不代表解释已独立证实'}
    return documents, evidence


def synthesize(base):
    configuration = catalog()
    if not applicable(base, configuration):
        raise ValueError('当前多机构资料包只适配泡泡玛特2025年度CNY财务快照；其他公司、期间不能套用。')
    try:
        documents, evidence = verified_bundle(base, configuration)
    except (OSError, ValueError) as error:
        raise ValueError('原文核对未完成，未保存研究候选：'+str(error)) from error
    report = copy.deepcopy(base)
    sections = {s['title']: s for s in report['sections']}
    target = sections['SWOT 与 TOWS']
    retired = [{'claim':row.get('claim'), 'classification':row.get('swot_type') or row.get('tows_type'),
                'reason':'旧版论点保留在原版本；本版按近期经营相关性及正反证据重新审阅，不沿用旧编号。'}
               for row in target.get('evidence', [])]
    for entry in retired:
        if '使用权资产' in str(entry['claim']):
            entry['reason'] = '余额增加本身不能证明成本已经发生、效率恶化或租金覆盖不足，退回为历史会计观察。'
        elif '预付商标' in str(entry['claim']):
            entry['reason'] = '商标注册预付不能直接证明合规压力、整改风险或经营劣势，退回为历史会计观察。'
        elif entry['classification'] == 'S' and any(word in str(entry['claim']) for word in ('包装', 'KOL')):
            entry['reason'] = '基础经营动作或历史推广方式不能单独证明当前竞争优势；原文仍保留在旧版。'
    rows, refs = [], {}
    def build(item):
        citations = [evidence[ref] for ref in item['evidence_refs']]
        ids = list(dict.fromkeys(c['document_id'] for c in citations))
        anchors = {identity:list(dict.fromkeys(c['page'] for c in citations if c['document_id'] == identity and c.get('page'))) for identity in ids}
        return {'section':'SWOT 与 TOWS', 'claim':item['claim'],
                'swot_type':item.get('swot_type'), 'tows_type':item.get('tows_type'),
                'strategy_ref':item.get('id'), 'strategy_refs':item.get('strategy_refs', []),
                'source':'；'.join(dict.fromkeys(c['source']['url'] for c in citations)),
                'as_of':'；'.join(dict.fromkeys(c['source']['published_at'] for c in citations)),
                'observation_period':item['scope'],
                'citation_periods':{c['document_id']:c['source']['observation_period'] for c in citations},
                'kind':'人工综合研究候选；原文已定位，判断及效果仍待审阅',
                'claim_type':'scenario' if item.get('tows_type') else 'observation',
                'evidence_ids':ids, 'evidence_refs':item['evidence_refs'], 'page_anchors':anchors,
                'supporting_quote':citations[0]['quote'], 'mechanism':item['mechanism'],
                'variable':item['indicator'], 'indicator':item['indicator'], 'falsifier':item['falsifier'],
                'counterargument':item['alternative'], 'counterargument_kind':'hypothesis',
                'semantic_check':'人工综合评判候选，未冒充模型语义终审或事实审计',
                'context_note':'首条摘录仅对应第一来源；全部独立引文请按证据编号查本节证据目录。'}
    for item in configuration['premises']:
        if item['id'] in refs or item['swot_type'] not in ('S', 'W', 'O', 'T'):
            raise ValueError('SWOT编号重复或分类无效')
        row = build(item); refs[item['id']] = row; rows.append(row)
    for item in configuration['actions']:
        linked = item['strategy_refs']
        if item['tows_type'] not in ('SO','ST','WO','WT') or len(linked) != 2 or any(ref not in refs for ref in linked) or set(refs[ref]['swot_type'] for ref in linked) != set(item['tows_type']):
            raise ValueError('TOWS引用前提或类别不匹配')
        if item.get('status') not in ('reviewable_candidate','bridge_pending') or not item['evidence_refs'] or any(ref not in evidence for ref in item['evidence_refs']):
            raise ValueError('TOWS候选状态或证据引用无效')
        if item['status'] == 'bridge_pending' and not item.get('missing'):
            raise ValueError('待补桥接须明确缺口')
        if item.get('status') == 'reviewable_candidate':
            rows.append(build(item))
    for topic in configuration['topics']:
        for ref in topic['fact_refs'] + topic['support_refs'] + topic['counter_refs']:
            if ref not in evidence:
                raise ValueError('综合评判证据缺失：'+ref)
    target['evidence'] = rows
    target['questions'] = [item['missing'] for item in configuration['actions'] if item.get('status') != 'reviewable_candidate']
    for key in ('record_id', 'record_kind', 'business_research'):
        report.pop(key, None)
    root = base.get('strategy_synthesis', {}).get('base_version') or base['version']
    input_hash = input_signature(base, configuration)
    docs = report.setdefault('collection', {}).setdefault('documents', [])
    hashes = {d.get('content_hash') for d in docs}
    for doc in documents.values():
        if doc['content_hash'] not in hashes:
            docs.append(doc); hashes.add(doc['content_hash'])
    report['strategy_synthesis'] = {'schema':'strategy-synthesis/2', 'base_version':root, 'input_context_hash':input_hash,
        'cutoff':str(base['company']['as_of']).replace('/', '-')[:10], 'prepared_at':configuration['prepared_at'],
        'method':'人工整理多来源正反评判；逐项原文核对，未调用AI；研究解释与行动效果仍待审阅。',
        'source_counts':{'research_documents':sum(s.get('role') == 'research' for s in configuration['sources'].values()),
                         'research_institutions':len({s['institution_group'] for s in configuration['sources'].values() if s.get('role') == 'research'})},
        'topics':copy.deepcopy(configuration['topics']), 'evidence':list(evidence.values()),
        'premises':copy.deepcopy(configuration['premises']), 'basis_signature':basis_signature(rows),
        'actions':copy.deepcopy(configuration['actions']), 'retired':retired,
        'source_limits':configuration['source_limits'], 'ai_called':False}
    counts = {key:sum((r.get('swot_type') or r.get('tows_type')) == key for r in rows) for key in ('S','W','O','T','SO','ST','WO','WT')}
    report['strategy_coverage'] = {key:{'count':value, 'status':'有来源的人工研究候选' if value else '关键桥接待补，不计入可审阅策略'} for key,value in counts.items()}
    report['strategy_diagnostics'] = {'note':report['strategy_synthesis']['method'], 'ai_requests_this_run':0,
        'quadrants':{key:{'status':'available' if value else 'needs_materials', 'evidence_count':value,
            'reason':'研究候选不等于结论已证实。' if value else next((a['missing'] for a in configuration['actions'] if a['tows_type'] == key), '材料待补')} for key,value in counts.items()}}
    report['ai'] = {**report.get('ai', {}), 'can_resume':False}
    from research_quality import attach
    attach(report, report['collection'])
    report['display_notice'] = '多机构综合评判新候选，旧版保留；研究材料期间单列，财务及估值仍沿用基础快照。'+report['display_notice']
    if report['snapshot'] != base['snapshot'] or report['valuation'] != base['valuation']:
        raise ValueError('财务或估值发生变化，未保存研究候选')
    identity = {'base':root, 'inputs':input_hash, 'configuration':configuration, 'schema':'strategy-synthesis/2'}
    report['version'] = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    report['created_at'] = local_store.now()
    from report_reader import frozen_view, frozen_markdown
    report['markdown'] = frozen_markdown(frozen_view(report))
    rid = 'strategy-synthesis-'+report['version']
    with local_store.connection() as connection:
        inserted = connection.execute('INSERT OR IGNORE INTO records VALUES(?,?,?,?,?)',
            (rid,'report_candidate',json.dumps(report,ensure_ascii=False,allow_nan=False),report['created_at'],report['created_at'])).rowcount
        if inserted:
            connection.execute('INSERT INTO audit(action,target,payload,created_at) VALUES(?,?,?,?)',
                ('strategy_synthesis_saved',rid,json.dumps({'base_version':root,'ai_called':False}),report['created_at']))
        saved = connection.execute('SELECT payload FROM records WHERE id=?',(rid,)).fetchone()
    result = json.loads(saved['payload']);result['record_id'] = rid
    return result


def synthesis_markdown(review):
    lines = ['## SWOT/TOWS 多机构综合评判', review['method'],
             '研究材料截止 '+review['cutoff']+'；财务及估值沿用基础快照。机构数量不代表独立事实证据数量。']
    if review.get('superseded'):
        lines.append('注意：当前SWOT前提已变化，本综合评判及其中编号仅为冻结的历史研究，不得套用到当前前提。')
    lines += ['### 本综合评判的冻结前提']
    for item in review.get('premises', []):
        lines += [item['id']+'：'+item['claim'], '成立边界：'+item['alternative'],
                  '核对指标：'+item['indicator'], '证据编号：'+', '.join(item['evidence_refs'])]
    for topic in review['topics']:
        lines += ['### '+topic['title'], topic['verdict']+'：'+topic['judgment']]
        for label,key in [('一手事实','facts'),('支持解释','support'),('反方与边界','counter'),('成立条件','conditions'),('投资者跟踪','watch')]:
            lines.append(label+'：'+topic[key])
        lines.append('独立引文编号：'+', '.join(dict.fromkeys(topic['fact_refs']+topic['support_refs']+topic['counter_refs'])))
    lines += ['### 四类行动条件；执行及效果均待验证']
    for action in review['actions']:
        lines += [action['tows_type']+' · '+('可审阅条件候选' if action['status']=='reviewable_candidate' else '关键桥接待补，未计为可审阅策略'),
                  action['claim'],'公司可采取的措施：'+action['company_action'],
                  '投资者研究动作：'+action['investor_action'],'成本与代价：'+action['cost'],
                  '可证伪条件：'+action['falsifier']]
        if action.get('missing'):lines.append('缺口：'+action['missing'])
    lines += ['### 本轮证据目录；网页不编造PDF页码']
    for item in review['evidence']:
        source=item['source'];position='PDF第'+str(item['page'])+'页' if item.get('page') else '网页正文定位：'+item['anchor']
        lines += [item['id']+' · '+source['provider']+' · '+source['published_at']+' · '+source['title'],
                  '期间与范围：'+source['observation_period']+'；'+position,
                  '短引：'+item['quote'], '['+'打开原文'+']('+source['url']+')；SHA-256 '+source['content_hash']]
    lines += ['### 来源与权限限制']+['- '+note for note in review['source_limits']]
    return lines
