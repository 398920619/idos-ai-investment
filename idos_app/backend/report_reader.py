"""A readable argument layer; original source audit remains an appendix."""
import re
import hashlib
import json
import math
import copy
from datetime import datetime, timedelta, timezone
from research_quality import strategy_progress, display_gate

STRATEGY_STATES = {'available':'已有观点，仍待独立核验', 'needs_materials':'需定向补证',
                   'citation_failed':'引文核验失败', 'semantic_rejected':'复核拒绝',
                   'needs_review':'待研究或复核', 'call_failed':'调用失败',
                   'not_run':'尚未完成此项研究'}

def _strategy_gap(report, key, fallback):
    diagnostic = (report.get('strategy_progress') or {}).get('groups',{}).get(key) or (report.get('strategy_diagnostics') or {}).get('quadrants', {}).get(key)
    if not diagnostic:
        return fallback
    return STRATEGY_STATES.get(diagnostic.get('status'), '状态待核对')+'；'+str(diagnostic.get('reason') or '请检查逐阶段研究记录。')


def _strategy_label(group,key):
    candidates=' · 另有 '+str(group['candidate_count'])+' 条待核候选' if group.get('candidate_count') else ''
    return '展示 '+str(group['visible_count'])+' 条 · '+('可引用前提' if len(key)==1 else '可审阅策略')+' '+str(group['usable_count'])+' 条'+candidates

def detailed_compose(report):
    sections={s['title']:s for s in report['sections']}
    def rows(title):return sections.get(title,{}).get('evidence',[])
    def source(e):return re.sub(r'https?://[^\s；]+',lambda m:'[原始来源]('+m[0]+')',str(e.get('source') or '来源待核验'))+'；'+str(e.get('as_of') or '日期待核验')
    name=report['company'].get('name') or report['company']['code']
    lines=['# '+name+' · 公司研究报告','研究期：'+str(report['company'].get('report_date') or '待核验'),
        '## 一页研究结论','以下结论来自本次资料与研究假设；引用可定位不等于推论已证实。']
    core=rows('一页研究结论') or rows('商业模式与价值链')[:1]+rows('失败路径与反对证据')[:1]
    for e in core[:3]:lines+=['- '+e['claim'],'  依据：'+source(e)]
    if not core:lines.append('尚未形成可引用的核心论点。下文先列已知事实、经营问题和估值条件。')
    for title in ['商业模式与价值链','产品、地区、渠道与经营驱动','行业、竞争与市场边界','管理层与公司治理','财务质量与资本配置','市场预期与研究分歧','失败路径与反对证据']:
        lines+=['\n## '+title]
        evidence=rows(title)
        for e in evidence[:4]:
            lines+=['**'+e['claim']+'**']
            if e.get('mechanism'):lines.append('原因与传导：'+str(e['mechanism']))
            if e.get('variable'):lines.append('影响的经营或估值变量：'+str(e['variable']))
            if e.get('counterargument'):lines.append('反对证据／另一种解释：'+str(e['counterargument']))
            if e.get('falsifier'):lines.append('需要改变判断的条件：'+str(e['falsifier']))
            lines.append('依据：'+source(e))
        if not evidence:lines.append('本节证据不足。下一步：'+('；'.join(sections.get(title,{}).get('questions',[])[:2]) or '补充该主题的一手披露，暂不作判断。'))
    matrix={k:[] for k in ['S','W','O','T','SO','ST','WO','WT']}
    for e in rows('SWOT 与 TOWS'):
        for field in ['swot_type','tows_type']:
            if e.get(field) in matrix:matrix[e[field]].append(e)
    groups=strategy_progress(report)['groups']
    lines+=['\n## SWOT：内部能力与外部环境']
    for key,label in [('S','内部优势'),('W','内部弱点'),('O','外部机会'),('T','外部威胁')]:
        lines.append('### '+key+' · '+label)
        for i,e in enumerate(matrix[key]):lines+=['- '+key+str(i+1)+'：'+e['claim'],'  依据：'+source(e)]
        lines.append(_strategy_label(groups[key],key))
        if groups[key]['needs_repair']:lines.extend([groups[key]['reason'],groups[key]['action']])
    lines+=['\n## TOWS：企业策略与验证条件','以下讨论企业经营选择，不能直接转化为投资者买卖指令。']
    for key in ['SO','ST','WO','WT']:
        lines.append('### '+key)
        for e in matrix[key]:
            refs=e.get('strategy_refs') or []
            lines+=['- '+e['claim'],'  关联：'+(' × '.join(refs) if refs else '交叉证据关联待核验'),'  传导：'+str(e.get('mechanism') or '待补'),'  观察指标：'+str(e.get('indicator') or '待补'),'  失效条件：'+str(e.get('falsifier') or '待补')]
            lines+=['  代价与反对意见：'+str(e.get('counterargument') or '待补'),'  依据：'+source(e)]
        lines.append(_strategy_label(groups[key],key))
        if groups[key]['needs_repair']:lines.extend([groups[key]['reason'],groups[key]['action']])
    lines+=['\n## 估值如何依赖经营判断','各模型的参数是研究假设；不同方法不能简单平均为目标价。']
    for m in report['valuation']['models']:
        lines.append('- '+m['model']+'：'+(str(m['value'])+' '+str(m.get('currency') or report['valuation']['currency'])+'/股' if m.get('value') is not None else str(m.get('reason') or m['status']))+'；'+str(m.get('suitability_reason') or ''))
    lines+=['\n## 下一步跟踪']
    indicators=list(dict.fromkeys(str(e['indicator']) for s in report['sections'] for e in s['evidence'] if e.get('indicator')))
    lines.extend('- '+x for x in indicators[:8])
    lines.append('模型参数、计算明细、原文摘录和来源完整性见核验附录。')
    return '\n\n'.join(lines),{key:{'count':len(value),'usable_count':groups[key]['usable_count'],
        'status':groups[key]['reason'] if groups[key]['needs_repair'] else '已有论证待核验'} for key,value in matrix.items()}


def compose(report):
    detailed,coverage=detailed_compose(report)
    report['strategy_markdown']=detailed.split('## SWOT：',1)[-1].split('## 估值如何',1)[0]
    report['strategy_markdown']='## SWOT：'+report['strategy_markdown']
    sections={s['title']:s['evidence'] for s in report['sections']}
    def select(title,limit=2):
        return sorted([e for e in sections.get(title,[]) if not e['claim'].startswith('原文阅读线索：') and e.get('kind')!='接口值，未独立核验'], key=lambda e:{'decision_critical':0,'material':1,'context':2}.get((e.get('argument') or {}).get('importance'),2))[:limit]
    def describe(e):
        source=re.sub(r'https?://[^\s；]+',lambda m:'[来源]('+m[0]+')',str(e.get('source') or '来源待核验'))
        argument=e.get('argument') or {}
        lines=['- **'+e['claim']+'**','  依据：'+source+' · '+str(e.get('as_of') or '期间未知')]
        for label,value in [('分析与传导',argument.get('mechanism') or e.get('mechanism')),('另一种解释',argument.get('alternative_explanation') or e.get('counterargument')),('对估值的影响',argument.get('valuation_impact') or e.get('variable')),('改变判断的条件',argument.get('falsifier') or e.get('falsifier'))]:
            if value:lines.append('  '+label+'：'+str(value))
        return '\n'.join(lines)

    company=report['company'];lines=['# '+str(company.get('name') or company['code'])+' · 核心研究',
        '财务研究期：'+str(company.get('report_date') or '未知')+'。事实、假设与研究观点分别核验；完整明细见附录。','## 一页结论']
    core=select('一页研究结论',2) or select('商业模式与价值链',1)
    lines.extend(describe(e) for e in core)
    if not core:lines.append('尚未形成可引用的核心判断，不能由估值数值代替经营结论。')
    lines+=['## 三个决定性问题']
    questions=[('产品、地区、渠道与经营驱动','增长来自何处，能否持续？'),('行业、竞争与市场边界','竞争优势能否维持？'),('失败路径与反对证据','什么会推翻当前判断？')]
    for title,question in questions:
        rows=select(title,4 if title=='行业、竞争与市场边界' else 3);lines.append('**'+question+'**')
        if rows:
            for e in rows:
                lines+=[describe(e),'检验条件：'+str(e.get('falsifier') or '待补具体经营指标')]
        else:lines.append('关键证据尚未取得，列入研究缺口。')
    for title in ['管理层与公司治理','财务质量与资本配置','市场预期与研究分歧','市场、政策与业务传导']:
        lines.append('## '+title)
        rows=select(title,4);lines.extend(describe(e) for e in rows)
        if not rows:lines.append('尚无可引用判断，详见资料缺口。')
    lines+=['## 财务计算与研究缺口']
    for c in report.get('financial_quality',{}).get('cards',[])[:5]:
        lines.append('- '+c['title']+'：'+format(c['value'],',.2f')+' '+str(c.get('unit') or '')+'。'+c['interpretation'])
    from upgrade.research_review import markdown as review_markdown
    lines += review_markdown(report['valuation'].get('research_review'))
    lines+=['## 估值成立的条件']
    for m in report['valuation']['models']:
        if m.get('value') is not None:lines.append('- '+m['model']+'：'+str(m['value'])+' '+str(m.get('currency') or report['valuation']['currency'])+'/股；'+str(m.get('suitability_reason') or m.get('role') or '研究假设下的条件值'))
    lines+=['模型参数、情景、币种桥接及无法计算的方法见附录；不将各模型简单平均。','## 跟踪与改变判断']
    follow=select('跟踪指标与下一步研究',3)
    lines.extend(describe(e) for e in follow)
    if not follow:lines.append('优先补齐上述决定性问题，再评估是否需要调整估值假设。')
    missing=[k for k,v in coverage.items() if not v['usable_count']]
    lines.append('SWOT/TOWS：'+('缺少 '+ '、'.join(missing)+'；原因与已有内容可展开核对。' if missing else '各类研究观点已形成，证据和策略关联可展开核对。'))
    return '\n\n'.join(lines),coverage


# A deterministic reader for saved reports. It never generates new claims or edits
# a stored snapshot: changing presentation has its own hash, not a report version.
RESEARCH_QUESTIONS = (
    ('core', '核心判断与主要矛盾', '哪几个条件决定公司的价值，最强反对意见是什么？',
     ('一页研究结论',), ('需要明确可证伪的核心判断，以及支持和反对它的材料。',)),
    ('business', '商业模式与增长来源', '客户为什么购买，增长来自销量、价格、产品还是地区？',
     ('商业模式与价值链', '产品、地区、渠道与经营驱动'),
     ('需要同期间的产品、地区、渠道与量价拆分，检验增长是否可持续。',)),
    ('competition', '产品客户与同行比较', '竞争优势是否可以与同类公司同口径比较？',
     ('行业、竞争与市场边界',),
     ('需要实名可比公司、相同期间和口径，比较产品、价格、客户行为及资本回报。',)),
    ('management', '管理层决策与资本配置记录', '管理层做过哪些成功和失败的决策，结果能否合理归因？',
     ('管理层与公司治理',),
     ('需要人物经历与任期、重大决策、投入、事后结果和失败纠错记录。',
      '需要区分管理层贡献与行业景气，不能由持股比例或职位推断能力。')),
    ('finance', '财务质量与资本配置', '利润如何变成现金，增长需要投入多少资本？',
     ('财务质量与资本配置',),
     ('需要核对利润到现金的桥接、营运资金、资本支出、债务和资本回报的期间口径。',)),
    ('policy', '市场政策与实际业务暴露', '政策如何通过公司的收入、成本、资产或资金来源影响价值？',
     ('市场、政策与业务传导',),
     ('需要原文、政策状态与生效日期，以及公司实际业务暴露；政策目录不构成公司影响证据。',)),
    ('valuation', '估值与股价隐含预期', '当前价格要求什么条件，哪些方法适用，什么假设最敏感？',
     ('市场预期与研究分歧', '估值与反向估值'),
     ('需要可核对的参数、财务期间、币种与适用性；不同方法不能简单平均为目标价。',)),
    ('risk', '反对证据失效条件与跟踪', '什么结果会推翻判断，下一次应观察哪个指标？',
     ('失败路径与反对证据', '跟踪指标与下一步研究'),
     ('需要最强替代解释、可观察指标、复核日期和明确失效条件。',)),
)


def _research_item(e, documents=None):
    argument = e.get('argument') or {}
    kind = str(e.get('kind') or '')
    if '确定性推导' in kind or '计算' in kind:
        classification = '计算'
    elif '假设' in kind or e.get('tows_type'):
        classification = '假设'
    elif '机构观点' in kind:
        classification = '机构观点／历史研究'
    elif '原文摘录' in kind and 'AI' not in kind:
        classification = '事实摘录待核验'
    elif '接口值' in kind:
        classification = '接口观察待核验'
    else:
        classification = '研究推论待核验'
    details = []
    for identity in e.get('evidence_ids') or []:
        document = (documents or {}).get(identity)
        if not document:
            continue
        details.append({k: document.get(k) for k in ('id', 'title', 'provider', 'published_at', 'url', 'content_hash', 'pages_total', 'pages_parsed', 'research_scope')})
        details[-1]['pages'] = (e.get('page_anchors') or {}).get(identity, [])
        details[-1]['printed_pages'] = (e.get('printed_page_anchors') or {}).get(identity, [])
        details[-1]['observation_period'] = (e.get('citation_periods') or {}).get(identity) or e.get('observation_period') or document.get('observation_period')
        details[-1]['measurement_scope'] = e.get('measurement_scope')
    return {
        'claim': str(e.get('claim') or ''), 'classification': classification,
        'kind': kind or '历史记录未标注性质',
        'observation': str(e.get('supporting_quote') or ''),
        'mechanism': str(argument.get('mechanism') or e.get('mechanism') or ''),
        'impact': str(argument.get('valuation_impact') or e.get('variable') or ''),
        'alternative': str(argument.get('alternative_explanation') or e.get('counterargument') or ''),
        'falsifier': str(argument.get('falsifier') or e.get('falsifier') or ''),
        'indicator': str(e.get('indicator') or ''), 'source': str(e.get('source') or ''),
        'source_parts': source_parts(e.get('source')),
        'period': e.get('as_of'), 'unit': e.get('unit'), 'currency': e.get('currency'),
        'page_anchors': e.get('page_anchors') or [], 'evidence_ids': e.get('evidence_ids') or [],
        'importance': argument.get('importance') or 'context',
        'swot_type': e.get('swot_type'), 'tows_type': e.get('tows_type'),
        'strategy_refs': e.get('strategy_refs') or [],
        **({'evidence_refs': e['evidence_refs']} if e.get('evidence_refs') else {}),
        'source_details': details, 'observation_period': e.get('observation_period'),
        'counterargument_kind': e.get('counterargument_kind') or 'hypothesis',
        'counter_quote': e.get('counter_quote'),
        'additional_quotes': e.get('additional_quotes') or [],
        'show_original': bool(e.get('curated_observation_id')),
        'context_note': e.get('context_note'),
    }


def source_parts(source):
    text = str(source or '')
    parts, position, number = [], 0, 0
    for match in re.finditer(r'https?://[^\s；]+', text):
        plain = text[position:match.start()].strip('；; \n')
        if plain:parts.append({'text':plain})
        number += 1
        parts.append({'url':match[0], 'text':'原始来源 '+str(number)})
        position = match.end()
    tail = text[position:].strip('；; \n')
    if tail:parts.append({'text':tail})
    return parts


def display_financial_value(card):
    value = card.get('value')
    unit = str(card.get('unit') or '单位未标注')
    shown = format(value, ',.2f') if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else str(value)
    # Financial-quality percent cards already store percentage points. Do not
    # multiply them by 100 as for reverse-model ratio parameters.
    return shown + (unit if unit in ('%', '倍') else ' '+unit)


def display_date(value):
    if value is None:return '未记录'
    text = str(value)
    try:
        if re.fullmatch(r'\d{8}', text):
            return datetime.strptime(text, '%Y%m%d').strftime('%Y-%m-%d')
        if re.fullmatch(r'\d{14}', text):
            return datetime.strptime(text, '%Y%m%d%H%M%S').strftime('%Y-%m-%d %H:%M:%S')
        parsed = datetime.fromisoformat(text.replace('Z', '+00:00').replace('/', '-'))
        if parsed.tzinfo:
            return parsed.astimezone(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')+'（北京时间）'
        if re.search(r'[T ]\d{2}:\d{2}', text):return parsed.strftime('%Y-%m-%d %H:%M:%S')
        return parsed.strftime('%Y-%m-%d')
    except (ValueError, TypeError):return text


def frozen_view(report):
    sections = {s.get('title'): s for s in report.get('sections', [])}
    documents = {d.get('id'): d for d in report.get('collection', {}).get('documents', [])}
    chapters = []
    for key, title, question, old_titles, standard_gaps in RESEARCH_QUESTIONS:
        candidates = [e for t in old_titles for e in sections.get(t, {}).get('evidence', [])
                      if e.get('claim') and not str(e.get('claim')).startswith('原文阅读线索：')]
        candidates.sort(key=lambda e: (not bool(e.get('curated_observation_id')),
            {'decision_critical': 0, 'material': 1, 'context': 2}.get((e.get('argument') or {}).get('importance'), 2),
            -int((re.sub(r'\D', '', str(e.get('as_of') or ''))[:8] or '0')) if e.get('curated_observation_id') else 0))
        # Avoid repeated claims within a chapter while retaining every source in
        # the frozen audit appendix. This is presentation, not claim verification.
        seen = set()
        items = []
        for e in candidates:
            if e['claim'] in seen:
                continue
            seen.add(e['claim'])
            items.append(_research_item(e, documents))
        gaps = list(dict.fromkeys(q for t in old_titles for q in sections.get(t, {}).get('questions', [])))
        gaps += [g for g in standard_gaps if g not in gaps]
        chapters.append({'key': key, 'title': title, 'question': question, 'items': items,
                         'available_count': len(items), 'gaps': gaps,
                         'status': '已有材料，论证待审阅' if items else '尚未形成有来源的判断'})
    matrix = {k: [] for k in ('S', 'W', 'O', 'T', 'SO', 'ST', 'WO', 'WT')}
    for e in sections.get('SWOT 与 TOWS', {}).get('evidence', []):
        for key in (e.get('swot_type'), e.get('tows_type')):
            if key in matrix:
                matrix[key].append(_research_item(e, documents))
    company = report.get('company') or {}
    valuation = report.get('valuation') or {}
    stock = report.get('snapshot', {}).get('stock') or {}
    financial_currency = stock.get('financial_currency') or stock.get('reporting_currency')
    financial_currency_basis = '保存快照声明的财报币种' if financial_currency else '未记录财报币种'
    if not financial_currency and stock.get('valuation_currency'):
        financial_currency = stock['valuation_currency']
        financial_currency_basis = '按保存的模型金额口径展示，财报币种未单列，须核对'
    from valuation_review import report_review
    view = {
        'research_limitations':report_review(report),
        'schema': 'idos-report-view/1', 'company': company,
        'report_version': report.get('version'), 'created_at': report.get('created_at'),
        'context': {'quote_currency':company.get('currency') or stock.get('currency') or '未记录',
                    'financial_currency':financial_currency or '未记录',
                    'financial_currency_basis':financial_currency_basis,
                    'valuation_currency':valuation.get('currency') or '未记录',
                    'currency_note':stock.get('currency_note') or '',
                    'created_at_display':display_date(report.get('created_at')),
                    'financial_period_display':display_date(company.get('report_date')),
                    'as_of_display':display_date(company.get('as_of'))},
        'notice': report.get('display_notice') or '保存的历史研究快照，观点仍须审阅。',
        'chapters': chapters, 'strategy': matrix,
        'valuation': valuation,
        'financial_quality': {**(report.get('financial_quality') or {}),
            'cards': [{**c, 'display_value':display_financial_value(c)}
                      for c in (report.get('financial_quality') or {}).get('cards', [])]},
        'quality_gate': report.get('quality_gate') or {},
        'sources': [{'id': d.get('id'), 'title': d.get('title'), 'url': d.get('url'),
                     'published_at': d.get('published_at'), 'kind': d.get('kind'), 'provider': d.get('provider'),
                     'pdf_file_complete': bool(d.get('pdf_file_complete')), 'text_extraction_complete': bool(d.get('text_extraction_complete')),
                     'publication_note':d.get('publication_note'),'research_scope':d.get('research_scope'),'rights_note':d.get('rights_note'),
                     'metadata_only': bool(d.get('metadata_only')),
                     'pages_total': d.get('pages_total'), 'pages_parsed': d.get('pages_parsed'),
                     'content_hash': d.get('content_hash')}
                    for d in report.get('collection', {}).get('documents', [])],
        'resume': {'available': bool(report.get('ai', {}).get('can_resume')),
                   'run_id': report.get('ai', {}).get('research_run_id')},
        'legacy_reader': '' if sections else report.get('reader_markdown') or report.get('markdown') or '',
        'audit_markdown': report.get('audit_markdown') or '',
        'legacy_strategy': '' if sections else report.get('strategy_markdown') or '',
        'method_note': '本视图重新组织已保存材料，不补写未知事实，不更新财务数据。原文定位仅验证摘录存在，不验证研究推论；计算依赖输入，假设必须分别核对。',
    }
    from industry_panorama import build as industry_panorama
    view['industry_panorama'] = report.get('industry_panorama') or industry_panorama(report, chapters)
    from research_freshness import cutoff, source_status
    evidence_date = cutoff(report)
    for chapter in chapters:
        for item in chapter.get('items', []):
            for detail in item.get('source_details', []):
                detail.update(source_status(documents[detail['id']], evidence_date, detail.get('observation_period')))
    for detail in view['sources']:
        doc = documents.get(detail['id'])
        if doc:
            detail.update(source_status(doc, evidence_date))
    view['research_cutoff'] = evidence_date.isoformat()
    from industry_panorama import COMPETITION_PILOTS
    if view['company'].get('code') in COMPETITION_PILOTS and not view['industry_panorama'].get('competition'):
        view['industry_panorama'] = {**view['industry_panorama'], 'review_available':True}
    if report.get('business_research'):
        view['business_research'] = report['business_research']
    if report.get('source_enrichment'):
        view['source_enrichment'] = copy.deepcopy(report['source_enrichment'])
    if report.get('strategy_synthesis'):
        view['strategy_synthesis'] = copy.deepcopy(report['strategy_synthesis'])
        from strategy_synthesis import basis_signature
        if view['strategy_synthesis'].get('basis_signature') != basis_signature(sections.get('SWOT 与 TOWS', {}).get('evidence', [])):
            view['strategy_synthesis']['superseded'] = True
    # Older frozen views retain exactly their original hash. New strategy work
    # preserves its diagnostics and per-claim review in the same frozen export.
    if report.get('strategy_diagnostics') is not None:
        view['strategy_diagnostics'] = copy.deepcopy(report['strategy_diagnostics'])
        progress=strategy_progress(report)
        view['strategy_progress']=progress
        view['quality_gate']=display_gate(report,progress)
        if 'W' in progress['missing']:
            from strategy_evidence import margin_lead
            lead=margin_lead(report)
            if lead:view['strategy_margin_lead']=lead
        if progress['missing'] and view['quality_gate'].get('core_status')=='ready_for_review':
            view['notice']='正文可审阅。策略尚缺可用证据或引用的栏目有 '+ '、'.join(progress['missing'])+'。保留原始快照，观点仍需独立核验。'
    if report.get('strategy_audit') is not None:
        view['strategy_audit'] = copy.deepcopy(report['strategy_audit'])
    view['view_hash'] = hashlib.sha256(json.dumps(view, sort_keys=True, ensure_ascii=False,
                                               default=str).encode()).hexdigest()
    return view


def frozen_markdown(view, include_appendix=True):
    c = view['company']
    context = view['context']
    lines = ['# '+str(c.get('name') or c.get('code') or '')+' 公司研究报告',
             '报告版本：'+str(view.get('report_version') or '未知'),
             '研究生成日期：'+context['created_at_display']+'；财务期间：'+context['financial_period_display']+'；数据时点：'+context['as_of_display'],
             '行情币种：'+context['quote_currency']+'；财务币种：'+context['financial_currency']+'；估值币种：'+context['valuation_currency'],
             '财务币种依据：'+context['financial_currency_basis'],
             view['notice'], view['method_note']]
    if context['currency_note']:lines.append('币种口径：'+context['currency_note'])
    if view.get('industry_panorama'):
        from industry_panorama import markdown as panorama_markdown
        lines.extend(panorama_markdown(view['industry_panorama']))
    if view.get('source_enrichment'):
        enrichment = view['source_enrichment']
        lines.extend(['原文补充的基础报告版本：'+str(enrichment['base_version']),
                      '原文核对日：'+str(enrichment['verified_at'])+'；新增可定位观察 '+str(enrichment['observations'])+' 条；本次原文补充不调用AI。', enrichment['note']])
    if not include_appendix:
        lines.append('本次导出主报告。SWOT、来源目录与原始核验记录可在报告中心展开，或选择完整报告导出。')
    if view.get('legacy_reader'):
        lines += [view['legacy_reader']]
        if include_appendix: lines.append(view.get('legacy_strategy') or '')
    else:
        for n, chapter in enumerate(view['chapters'], 1):
            lines += ['## '+str(n)+' '+chapter['title'], chapter['question'], chapter['status']]
            for item in chapter['items']:
                lines += _item_markdown(item)
            if chapter['key'] == 'finance':
                for card in view['financial_quality'].get('cards', [])[:5]:
                    lines += ['- 计算：'+str(card.get('title') or '')+' = '+card['display_value'],
                              '  期间：'+str(card.get('period') or '未记录')+'；币种：'+str(card.get('currency') or '未记录'),
                              '  解读：'+str(card.get('interpretation') or '须按财务口径核对')]
            if chapter['key'] == 'valuation':
                lines += _valuation_markdown(view['valuation'])
            if chapter['available_count'] > len(chapter['items']):
                lines.append('正文保留关键材料；本节其余 '+str(chapter['available_count']-len(chapter['items']))+' 条见原始核验附录。')
            lines += ['### 下一步研究问题'] + ['- '+q for q in chapter['gaps']]
        if view.get('strategy_synthesis'):
            from strategy_synthesis import synthesis_markdown
            lines += synthesis_markdown(view['strategy_synthesis'])
        if include_appendix:
            lines += ['## 附录一 SWOT 与 TOWS', '以下为已有研究观点与经营策略假设，缺项不解释为不存在该因素。']
            for key, items in view['strategy'].items():
                lines.append('### '+key)
                if not items:
                    lines.append(_strategy_gap(view,key,'尚未取得足够材料。'))
                for item in items:
                    lines += _item_markdown(item)
                    if item['strategy_refs']:
                        lines.append('交叉依据：'+' × '.join(item['strategy_refs']))
    if view.get('strategy_diagnostics'):
        diagnostics = view['strategy_diagnostics']
        lines += ['## 综合研究状态', diagnostics.get('note') or '逐条模型复核仍须独立核验。']
        progress=view.get('strategy_progress') or {}
        if progress:
            lines.append('有内容 '+str(progress['visible_groups'])+'/8 类 · 可用 '+str(progress['usable_groups'])+'/8 类。保留的本地观察不自动成为策略前提。')
        for key, diagnostic in (progress.get('groups') or diagnostics.get('quadrants', {})).items():
            label=_strategy_label(diagnostic,key)+' · ' if progress else ''
            lines.append('- '+key+'：'+label+STRATEGY_STATES.get(diagnostic.get('status'), '状态待核对')+'；'+str(diagnostic.get('reason') or ''))
            if diagnostic.get('action'):lines.append(diagnostic['action'])
            if key=='W' and view.get('strategy_margin_lead'):
                lead=view['strategy_margin_lead']
                lines.append('分产品毛利率复算线索（未计入 W） · '+lead['title']+' PDF 第 '+str(lead['page'])+' 页 · '+lead['url'])
                lines.extend(f"- {row['product']} 毛利率 {row['margin']:.2f}%，同比 {row['change_pp']:+.2f} 个百分点" for row in lead['rows'])
                lines.append(lead['note'])
                if include_appendix:lines.append(lead['quote'])
            if not include_appendix:
                for item in view['strategy'].get(key, [])[:1]:
                    lines += ['  '+item['claim']]
                    lines += [text for text in _item_markdown(item) if text.startswith('依据：')]
        if include_appendix and view.get('strategy_audit'):
            lines.append('### 候选逐条复核记录')
            decisions = {'accepted':'保留有限论点', 'revise':'收窄论点', 'reject':'拒绝', 'pending':'等待复核'}
            for entry in view['strategy_audit']:
                lines += ['- '+str(entry.get('swot_type') or '')+' '+str(entry.get('claim') or ''),
                          '  处理：'+decisions.get(entry.get('decision'),str(entry.get('decision') or '未记录'))+'；原因：'+str(entry.get('reason') or '未记录')]
    if view.get('business_research'):
        business = view['business_research']
        lines += ['## 经营研究补充版本',
                  '经营研究记录：'+str(business['id'])+'；保存时间：'+display_date(business['created_at']),
                  '本补充与所选基础报告分别保存。单位经营模型不会自动改写基础报告的估值；尚未完成到公司自由现金流的桥接时，不作等同处理。',
                  business['markdown'] if include_appendix else business.get('summary_markdown',business['markdown'])]
    if not include_appendix:
        return '\n\n'.join(lines)
    lines += ['## 附录二 来源与核验状态']
    for source in view['sources']:
        url = source.get('url') or ''
        label = '['+str(source.get('title') or source.get('id') or '来源')+']('+url+')' if re.match(r'^https?://', url) else str(source.get('title') or source.get('id') or '来源')
        lines += ['- '+label+'；机构：'+str(source.get('provider') or '未记录')+'；发布日期：'+str(source.get('published_at') or '未标注')+'；'+str(source.get('kind') or '性质未标注')+('；仅目录，未取得正文' if source.get('metadata_only') else '')]
        if source.get('publication_note'):lines.append('  日期核对：'+source['publication_note'])
        if source.get('pages_total'):
            lines.append('  原文 '+str(source['pages_total'])+' 页，提取文字 '+str(source.get('pages_parsed', '未记录'))+' 页；提取不代表全部内容已研究。')
    if not view['sources']:
        lines.append('历史快照未记录资料目录，请在论点来源及原始附录核对。')
    if view.get('audit_markdown'):
        lines += ['## 附录三 原始计算与证据记录', view['audit_markdown']]
    return '\n\n'.join(lines)


def _item_markdown(item):
    lines = ['**'+item['classification']+'：'+item['claim']+'**']
    if item.get('context_note'):
        lines.append('本版补充说明：'+item['context_note'])
    for label, key in (('原文观察', 'observation'), ('分析与传导', 'mechanism'),
                       ('对经营或估值的影响', 'impact'), ('反对意见或替代解释', 'alternative'),
                       ('改变判断的条件', 'falsifier'), ('跟踪指标', 'indicator')):
        if item[key]:
            lines.append(label+'：'+item[key])
    source = '；'.join('['+part['text']+']('+part['url']+')' if part.get('url') else part['text'] for part in item['source_parts'])
    lines.append('依据：'+(source or '未记录')+'；期间：'+str(item['period'] or '未记录'))
    for detail in item.get('source_details') or []:
        pages = '、'.join(str(page) for page in detail.get('pages') or []) or '未定位'
        lines.append('出处：'+str(detail.get('provider') or '机构未记录')+' ｜ '+str(detail.get('title') or '标题未记录')+' ｜ 发布日 '+str(detail.get('published_at') or '未核验')+' ｜ PDF页 '+pages+' ｜ 数据/预测期间 '+str(detail.get('observation_period') or '未单独记录')+' ｜ 文件指纹 '+str(detail.get('content_hash') or '未记录')+(' ｜ '+detail['freshness_label'] if detail.get('freshness_label') else ''))
        if detail.get('printed_pages'):
            lines.append('印刷页码：'+'、'.join(str(page) for page in detail['printed_pages']))
        if detail.get('measurement_scope'):
            lines.append('原文口径：'+str(detail['measurement_scope']))
    for quote in item.get('additional_quotes') or []:
        lines.append('补充原文（PDF第'+str(quote['page'])+'页，单独连续摘录）：'+quote['quote'])
    if item['page_anchors']:
        lines.append('原页定位：'+json.dumps(item['page_anchors'], ensure_ascii=False))
    return lines


def _valuation_markdown(valuation):
    from upgrade.research_review import markdown as review_markdown
    lines = review_markdown(valuation.get('research_review')) + ['### 模型条件与价格隐含预期']
    for model in valuation.get('models', []):
        lines.append('**'+str(model.get('model') or '未标注模型')+'**')
        lines.append('条件估值：'+(str(model['value'])+' '+str(model.get('currency') or valuation.get('currency') or '')+'/股' if model.get('value') is not None else str(model.get('reason') or '未能计算')))
        lines.append('适用性：'+str(model.get('suitability_reason') or model.get('role') or model.get('basis') or '须核对业务与参数条件'))
        if model.get('status')!='not_applicable':
            for entry in model.get('evidence') or []:
                key=entry.get('key')
                if key not in PARAMETER_LABELS or entry.get('value') is None:continue
                if not (entry.get('input_type')=='assumption' or '假设' in str(entry.get('kind'))):continue
                label,unit=PARAMETER_LABELS[key]
                value=entry['value']
                shown=(format(value*100,',.3f').rstrip('0').rstrip('.')+'%' if unit=='%' and isinstance(value,(int,float)) else str(value)+unit)
                kind=entry.get('kind') if entry.get('origin') else '历史假设，来源待核对'
                lines.append('取值依据 '+label+' '+shown+' · '+str(kind)+' · '+str(entry.get('source') or '未提供出处')+
                             ' · '+str(entry.get('as_of') or '日期待核对')+'。'+str(entry.get('reason') or '需独立核验'))
        reverse = model.get('reverse_valuation') or {}
        if reverse.get('explanation'):
            lines.append('股价隐含条件：'+str(reverse['explanation']))
        elif reverse.get('note'):
            lines.append('反向求解说明：'+str(reverse['note']))
        if reverse.get('label') and reverse.get('value') is not None:
            value = reverse['value']
            unit = reverse.get('unit') or ''
            shown = (format(value*100, ',.2f')+'%' if unit == '比例' and isinstance(value, (int, float)) else
                     format(value, ',.2f')+' '+unit if isinstance(value, (int, float)) else str(value)+' '+unit)
            lines.append(reverse['label']+'：'+shown+'；求解状态：'+{'solved':'已代回核对','missing':'条件不足','no_root':'区间无有效解','out_of_domain':'超出适用域','not_supported':'尚未支持'}.get(reverse.get('status'), str(reverse.get('status') or '旧记录未标注')))
        if reverse.get('forward_price') is not None:
            lines.append('代回正向模型：'+str(reverse['forward_price'])+'；目标股价：'+str(reverse.get('target_price'))+'；相对误差：'+str(reverse.get('relative_error')))
        fixed = reverse.get('fixed_assumptions') or model.get('assumptions') or {}
        for key in MODEL_PARAMETER_KEYS.get(model.get('model'), ()):
            if key in fixed:
                label, unit = PARAMETER_LABELS.get(key, (key, ''))
                value = fixed[key]
                shown = (format(value*100, ',.2f')+'%' if unit == '%' and isinstance(value, (int, float)) else str(value)+unit)
                lines.append('固定假设 '+label+'：'+shown)
    if not valuation.get('models'):
        lines.append('此版本未保存模型结果，不能补造估值。')
    return lines


MODEL_PARAMETER_KEYS = {
    'DCF': ('growth','years','wacc','terminal_growth'),
    'DDM': ('growth','years','cost_equity','terminal_growth'),
    'PE': ('peer_pe',), 'PEG': ('target_peg','earnings_growth'),
    'PS': ('peer_ps',), 'PB': ('peer_pb',),
    'PB-ROE': ('sustainable_roe','cost_equity','terminal_growth'),
    'EV/EBITDA': ('peer_ev_ebitda',),
}
PARAMETER_LABELS = {
    'growth': ('预测期增长率','%'), 'years': ('预测年数','年'), 'wacc': ('加权资本成本','%'),
    'terminal_growth': ('永续增长率','%'), 'cost_equity': ('股权资本成本','%'),
    'peer_pe': ('参考市盈率','倍'), 'target_peg': ('参考 PEG',''),
    'earnings_growth': ('盈利增长率','%'), 'peer_ps': ('参考市销率','倍'),
    'peer_pb': ('参考市净率','倍'), 'sustainable_roe': ('可持续 ROE','%'),
    'peer_ev_ebitda': ('参考 EV/EBITDA','倍'),
    'terminal_roe':('期末 ROE','%'),'peer_ev_sales':('参考 EV/Sales','倍'),
    'forward_years':('前瞻年数','年'),'market_share':('终期市场份额','%'),'net_margin':('终期净利率','%'),
    'fcff':('手填 FCFF','（原币）'),'forward_profit':('前瞻归母净利润','（原币）'),
    'terminal_market':('终期市场规模','（原币）'),'future_shares':('终期摊薄股数','股'),
    'holding_discount':('控股折价','%'),'corporate_cost_pv':('总部成本现值','（原币）'),
    'realizable_assets':('可变现资产','（原币）'),'total_claims':('优先索偿','（原币）'),
}
