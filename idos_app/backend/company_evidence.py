"""Read-only retrieval of previously collected company disclosures for chat."""
import json
import hashlib
import re
from functools import lru_cache
from pathlib import Path
import local_store
import research_freshness as freshness


def _read_archive(code, version=None):
    """Only decode the selected record, even on installations with many long reports."""
    statement = """SELECT kind, payload FROM records
                   WHERE kind IN ('report','report_candidate') AND json_valid(payload)
                   AND json_extract(payload,'$.company.code')=?"""
    params = [code]
    if version is not None:
        statement += " AND json_extract(payload,'$.version')=?"
        params.append(version)
    else:
        statement += " AND kind='report'"
    statement += """ ORDER BY json_extract(payload,'$.created_at') DESC,
                        (kind='report') DESC, created_at DESC, rowid DESC LIMIT 1"""
    with local_store.connection() as db:
        row = db.execute(statement, params).fetchone()
    if row:
        return {**json.loads(row[1]), 'record_kind': row[0]}


def frozen_report(request):
    """Pin reads to the server's copy for this request. A missing version never falls back."""
    page = request['page']
    if '_frozen_report' not in request:
        code = page['stock']['code']
        version = page.get('revision')
        request['_frozen_report'] = _read_archive(code, version) if version else None
    return request['_frozen_report']


def _private(doc):
    return (doc.get('user_research') or doc.get('user_supplied') or doc.get('private')
            or str(doc.get('id', '')).startswith('U-')
            or any(t in str(doc.get('kind','')) for t in ('用户材料','用户提交','用户补充','私人笔记')))


def _permitted_claim(item, private):
    refs = [*(item.get('evidence_ids') or []), *(item.get('counter_evidence_ids') or [])]
    return (item.get('claim') and not _private(item) and '用户' not in str(item.get('source', ''))
            and (not private or item.get('evidence_ids'))
            and not any(str(key) in private or str(key).startswith('U-') for key in refs)
            and item.get('review_status') not in ('awaiting_review','revision_citation_failed')
            and item.get('final_review_decision') != 'reject')


def _fields(row, keys, limit=500):
    """Omit oversized structured values instead of sending partial JSON as evidence."""
    result = {}
    for key in keys.split():
        value = row.get(key)
        if value is None:
            continue
        if isinstance(value, str):
            result[key] = value if len(value) <= limit else value[:limit] + '…（节选）'
        elif len(json.dumps(value, ensure_ascii=False)) <= limit:
            result[key] = value
    return result


def report_context(request):
    from research_quality import display_gate, strategy_progress
    page = request['page']
    result = {'stock': page['stock'], 'report_version': page['revision'], 'result': None, 'saved_research': None}
    report = frozen_report(request)
    if not report:
        return {**result, 'error': '本机未找到所选公司和报告版本，请重新打开该报告。未读取其他版本。'}
    stock = (report.get('snapshot') or {}).get('stock') or {}
    result['stock'] = {**_fields(stock, 'price currency financial_currency valuation_currency equity revenue net_income fcf shares as_of report_date'),
                       **_fields(report['company'], 'code name sector currency report_date as_of')}
    progress = strategy_progress(report)
    gate = display_gate(report, progress)
    valuation = report.get('valuation') or {}
    details = {'record_kind': report['record_kind'], 'created_at': report.get('created_at'),
               'report_version': report['version'],
               'quality': _fields(gate, 'status core_status strategy_status missing strategy_missing'),
               'sections': [], 'currency': valuation.get('currency'), 'models': []}
    for model in (valuation.get('models') or [])[:14]:
        value = _fields(model,'model status value currency reason',220)
        # Send applied numerical assumptions, never free-text editor notes.
        if model.get('status') == 'ok':
            value['assumptions'] = [
                _fields(row,'key value kind origin',80) for row in model.get('evidence') or []
                if type(row.get('value')) in (int,float)
                and (row.get('input_type')=='assumption' or '假设' in str(row.get('kind')))
            ][:10]
        details['models'].append(value)
    documents = (report.get('collection') or {}).get('documents') or []
    private = {str(doc.get('id')) for doc in documents if _private(doc)}
    at = freshness.cutoff(report)
    by_id = {doc.get('id'):doc for doc in documents if doc.get('id') and not _private(doc)}
    if progress['diagnosed'] or progress['visible_groups']:
        details['strategy'] = {key:_fields(group,'visible_count usable_count status',80)
                               for key,group in progress['groups'].items()}
    question = request['message'] + ' ' + request.get('selection', '')[:300]
    terms = set(re.findall(r'(?=([\u4e00-\u9fff]{2}))', question))
    terms.update(re.findall('[A-Za-z]{2,}', question))
    terms = sorted(terms)[:80]
    candidates = []
    counters = {}
    for section in (report.get('sections') or [])[:25]:
        target = {**_fields(section, 'title', 120), 'evidence': []}
        details['sections'].append(target)
        for i, item in enumerate(section.get('evidence') or []):
            quadrant = item.get('swot_type') or item.get('tows_type')
            if quadrant in progress['groups'] and item.get('claim'):
                counters[quadrant] = counters.get(quadrant,0) + 1
                if counters[quadrant] not in progress['groups'][quadrant]['eligible_rows']:
                    continue
            if not _permitted_claim(item, private):
                continue
            summary = _fields(item, 'claim kind as_of source evidence_ids page_anchors printed_page_anchors supporting_quote '
                                   'mechanism variable falsifier indicator swot_type tows_type strategy_ref strategy_refs counterargument')
            documents_used = [by_id[key] for key in item.get('evidence_ids') or [] if key in by_id]
            if any(freshness.recency(doc.get('published_at'),at)=='future' for doc in documents_used):
                continue
            labels = [freshness.source_status(doc,at).get('freshness_label') for doc in documents_used if freshness.is_research(doc)]
            if labels:
                summary['research_age_at_report'] = list(dict.fromkeys(labels))
            fragment = (str(target.get('title')) + str(summary['claim'])).lower()
            score = sum(t.lower() in fragment for t in terms)
            # Cover all eight groups before returning a second claim in any group.
            rank = counters.get(quadrant, i + 1)
            candidates.append((score, rank, target, summary))
    # Leave space for the other sections, prioritising the user's question.
    budget = 14500
    for _, _, section, summary in sorted(candidates, key=lambda x: (-x[0], x[1])):
        size = len(json.dumps(summary, ensure_ascii=False))
        if size <= budget and len(section['evidence']) < 8:
            section['evidence'].append(summary)
            budget -= size
    result['saved_research'] = details
    result['note'] = ('所选冻结报告的节选，未重算估值。候选及待复核论点不等于已证实事实。'
                      '章节空白可能因摘选、旧格式或隐私过滤，不能推断未披露。行情和估值仅对应生成时点。')
    return result


@lru_cache(maxsize=3)
def _pdf_pages(path, digest, modified_ns, size):
    """Reuse extraction only for the same previously validated local document."""
    from pypdf import PdfReader
    from io import BytesIO
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        return ()
    reader = PdfReader(BytesIO(data))
    return tuple((i+1, page.extract_text() or '') for i, page in enumerate(reader.pages[:400]))


def search_company(query, question, *, pinned=None):
    from upgrade.data_bridge import resolve
    aliases={'泡泡玛特':'09992','泡泡瑪特':'09992','POP MART':'09992'}
    query=aliases.get(query.strip(),query.strip())
    try:code=resolve(query)
    except ValueError:code=query
    if pinned is not None:
        company = pinned['company']
        if code != company['code'] and query not in (company.get('code'), company.get('name')):
            return {'status': 'different_company', 'error': '当前问答已绑定所选报告。请切换报告后再查其他公司的归档资料。', 'items': []}
        report = pinned
    else:
        report = _read_archive(code)
        if not report:
            with local_store.connection() as db:
                row = db.execute("""SELECT payload FROM records WHERE kind='report' AND json_valid(payload)
                                   AND json_extract(payload,'$.company.name')=? ORDER BY created_at DESC LIMIT 1""", (query,)).fetchone()
            if row:
                report = {**json.loads(row[0]), 'record_kind': 'report'}
    if report is None:
        return {'status':'not_collected','company':query,'items':[],'note':'未找到该公司的已采集报告；可搜索官方披露，或先在公司档案采集资料。不能据此说公司没有披露。'}
    # Chinese questions often contain no whitespace. A full-sentence substring
    # would miss e.g. “光伏产能及毛利率” even on pages containing all three topics.
    stop={'公司','企业','如何','多少','怎样','情况','什么','目前','哪些','是否','怎么','现在','对比','分析','一下','里的','这家','报告','以及'}
    parts=re.split(r'[和及与或的、，？。\s]|如何|多少|情况|怎样|是否|哪些|怎么|这家|公司|分析|一下',question.lower())
    terms={word for word in parts if len(word)>=2 and word not in stop}
    pairs={pair for part in parts for pair in re.findall(r'(?=([\u4e00-\u9fff]{2}))',part) if pair not in stop}
    groups=[('海外','境外','海内外','国际','international','overseas'),('收入','营收','销售','销量','收益','revenue','sales'),('管理层','董事','治理','management'),('风险','威胁','竞争','risk')]
    for group in groups:
        if any(t.lower() in question.lower() for t in group):terms.update(group)
    if any(t in question for t in ('海外','境外','海内外','国内')):terms.update(['中國','中国','海外','境外','港澳台','亞太','北美','歐洲','亚太','美洲'])
    terms={term.lower() for term in terms}
    pairs=sorted(pairs-terms)[:80]
    hits=[]
    at = freshness.cutoff(report)
    for doc in (report.get('collection') or {}).get('documents') or []:
        if doc.get('metadata_only') or _private(doc):continue
        published = doc.get('published_at')
        tier = freshness.recency(published,at)
        if tier=='future':continue
        # A highly repetitive old broker report must not displace current
        # issuer disclosures. Retain dated commentary for explicit look-backs.
        if freshness.is_research(doc) and tier in ('historical','unknown'):
            stamp = freshness.day(published)
            if not stamp or str(stamp.year) not in question:continue
        parts=re.split(r'\[PDF页 (\d+)\]', str(doc.get('text') or doc.get('snippet') or ''))
        pages=[(None,parts[0])] + [(int(parts[n]),parts[n+1]) for n in range(1,len(parts),2)]
        digest=doc.get('content_hash')
        if isinstance(digest,str) and re.fullmatch('[a-f0-9]{64}',digest):
            path=Path(__file__).resolve().parents[1]/'upgrade/cache/public-disclosures'/(digest+'.pdf')
            try:
                # The material library already keeps a full index. Re-parsing
                # each PDF on every follow-up can take longer than the AI reply.
                from document_library import load
                index = load(digest)
                indexed = [(row['page'],row['text']) for row in index['pages'] if row.get('text')] if (
                    index and index.get('schema')==1 and index.get('content_hash')==digest and
                    index.get('pages_total')==len(index['pages'])) else []
            except (OSError,ValueError,TypeError,KeyError,AttributeError):
                indexed=[]
            if indexed:
                pages=indexed
            elif path.is_file():
                try:
                    stat=path.stat()
                    pages=_pdf_pages(path,digest,stat.st_mtime_ns,stat.st_size) or pages
                except Exception:pass
        for page,text in pages:
            for start in range(0,len(text),2000):
                chunk=text[max(0,start-200):start+2400]
                lowered=chunk.lower()
                score=sum(min(3,lowered.count(term)) for term in terms)
                score+=sum(1 for pair in pairs if pair in lowered)
                if any(t in question for t in ('海外','境外','海内外','国内')):
                    score+=5*sum(min(2,chunk.count(t)) for t in ['中國內地','中国内地','港澳台','海外','美洲','亞太','歐洲'])
                if score:hits.append({'score':score,'source_id':doc.get('id'),'title':doc.get('title'),'url':doc.get('url'),'published_at':published,'pdf_page':page,'excerpt':chunk,'kind':doc.get('kind'),**freshness.source_status(doc,at)})
    hits.sort(key=lambda x:(x['score'],not x.get('freshness'),x.get('published_at') or ''),reverse=True)
    return {'status':'retrieved' if hits else 'no_matching_passage','company':_fields(report['company'],'code name as_of report_date'),'report_created_at':report.get('created_at'),'report_version':report.get('version'),'record_kind':report.get('record_kind'),'items':hits[:8],
        'note':'既有披露资料程序检索，未经人工复核，可能不是最新期；引用须说明报告期及PDF页。收入金额不是销售件数；不同地区、币种、期间不能混比。未检索到不等于未披露。PDF表格提取可能错列，歧义时不擅自配对数值。'}
