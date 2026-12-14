"""Evidence identity and publication gate, not probability or accuracy scores."""
import hashlib,json,re
import local_store
KEYS=('S','W','O','T','SO','ST','WO','WT')

_REPAIR_STEPS={
    'S':'查分部披露中的客户、产品或成本优势，并与同口径同行比较。',
    'W':'核对分产品毛利率、客户依赖或资金约束，区分公司弱点与全行业波动。',
    'O':'寻找相同产品、客户和地区的外部需求或准入变化，不能用公司扩产计划替代需求。',
    'T':'核对受影响业务、竞争替代、政策适用范围及生效日。',
}

def strategy_progress(report):
    """Keep displayed observations distinct from eligible premises, without rewriting snapshots."""
    from strategy_research import sourced_premise, business_conflict
    sections=[s for s in report.get('sections') or [] if s.get('title')=='SWOT 与 TOWS']
    rows=[e for section in sections for e in section.get('evidence') or [] if e.get('claim')]
    diagnostics=(report.get('strategy_diagnostics') or {}).get('quadrants') or {}
    coverage=report.get('strategy_coverage') or {}
    candidates=(report.get('ai') or {}).get('candidate_claims') or []
    groups={}
    linked={}
    for key in KEYS:
        label='swot_type' if len(key)==1 else 'tows_type'
        items=[e for e in rows if e.get(label)==key]
        pending=[e for e in candidates if isinstance(e,dict) and e.get(label)==key and e.get('section') in (None,'SWOT 与 TOWS')]
        failed=sum(e.get('review_status')=='revision_citation_failed' for e in pending)
        visible=len(items) if sections else (coverage.get(key) or {}).get('count',0)
        diagnostic=diagnostics.get(key) or {}
        blocked=diagnostic.get('status') not in (None,'available')
        cap=diagnostic.get('evidence_count')
        cap=min(visible, max(0,cap)) if type(cap) is int else visible
        eligible=[]
        explanation=''
        for i,e in enumerate(items,1):
            if e.get('review_status') in ('awaiting_review','revision_citation_failed','strategy_hypothesis') or e.get('final_review_decision')=='reject' or e.get('review_decision')=='reject':
                continue
            if len(key)==1:
                if not sourced_premise(e):
                    explanation='本地观察保留供阅读，缺少可引用的原文、来源或证据编号。'
                    continue
                ref=e.get('strategy_ref') or key+str(i)
                if not isinstance(ref,str) or not re.fullmatch(key+r'[1-9]\d*',ref) or ref in linked:
                    explanation='前提编号冲突，需核对原始证据。'
                    continue
                if not blocked and len(eligible)<cap:
                    linked[ref]=e
            else:
                refs=e.get('strategy_refs') or []
                quotes=e.get('premise_quotes') or {}
                if (not isinstance(refs,list) or len(refs)!=2 or not all(isinstance(r,str) and r in linked for r in refs)
                        or {r[0] for r in refs}!=set(key)
                        or (quotes and (not isinstance(quotes,dict) or any(quotes.get(r)!=linked[r]['supporting_quote'] for r in refs)))):
                    explanation='策略引用缺失、前提未通过或原文已不匹配。'
                    continue
                explanation=business_conflict(*(linked[r] for r in refs))
                if explanation:continue
            eligible.append(i)
        usable=0 if blocked else min(len(eligible),cap)
        reason=diagnostic.get('reason') or ''
        action=''
        if not usable:
            missing=[x for x in key if x in groups and not groups[x]['usable_count']]
            if missing:action='先补足 '+ '、'.join(missing)+' 的可引用前提，再检验 '+key+' 的传导、成本和停止条件。'
            elif len(key)==1:action=_REPAIR_STEPS[key]
            else:action='核对 '+key[0]+' 和 '+key[1]+' 是否来自同一业务，跨业务须补充客户、产品或渠道可转移的证据。'
            if diagnostic.get('status')=='available':reason=''
            if failed:reason=f'{failed} 条候选修订后未通过引文或数字校验，需回到原表核对。'
            reason=' '.join(s for s in [explanation,reason] if s) or '缺少可复核的原文或策略引用。'
        status='available' if usable else diagnostic.get('status') if blocked else 'needs_review' if visible else 'not_run'
        if not usable and explanation.startswith('业务范围'):status='semantic_rejected'
        groups[key]={'visible_count':visible,'usable_count':usable,'eligible_rows':eligible[:usable],
                     'candidate_count':len(pending),'citation_failed_count':failed,
                     'status':status,'reason':reason,'action':action,'needs_repair':not usable}
    missing=[k for k,g in groups.items() if g['needs_repair']]
    rejected=[k for k in missing if len(k)==2 and groups[k]['status']=='semantic_rejected']
    return {'groups':groups,'missing':missing,'visible_groups':sum(bool(g['visible_count']) for g in groups.values()),
            'usable_groups':len(KEYS)-len(missing),
            'repair_quadrants':[k for k in KEYS[:4] if k in missing or any(k in pair for pair in rejected)],
            'diagnosed':bool(diagnostics)}


def display_gate(report,progress=None):
    gate=report.get('quality_gate') or {}
    if not (report.get('strategy_diagnostics') or {}).get('quadrants'):return gate
    missing=(progress or strategy_progress(report))['missing']
    return {**gate,'strategy_missing':missing,'strategy_status':'incomplete' if missing else 'ready_for_review',
            'status':'incomplete' if missing else gate.get('status','历史快照')}


def complete(report):
    gate=display_gate(report)
    if gate.get('strategy_missing'):return False
    if gate.get('schema')=='research-quality/2':
        return gate.get('status')=='ready_for_review'
    coverage=report.get('strategy_coverage',{})
    return all(coverage.get(k,{}).get('count',0)>0 for k in KEYS)

def readiness(report):
    """Question/evidence coverage, explicitly not a truth or confidence score."""
    core=('商业模式与价值链','行业、竞争与市场边界','管理层与公司治理','财务质量与资本配置','失败路径与反对证据')
    sections={s.get('title'):s for s in report.get('sections',[])}
    checks=[]
    for title in core:
        rows=sections.get(title,{}).get('evidence',[])
        usable=[e for e in rows if all(e.get(k) for k in ('claim','source','mechanism','variable','falsifier'))
                and (e.get('supporting_quote') or e.get('kind','').startswith('确定性推导'))]
        checks.append({'name':title,'passed':bool(usable),'basis':'至少一条有来源、推导路径、影响变量与反证条件的论点；仍须人工审阅'})
    company=report.get('company',{})
    checks.append({'name':'数据时点与财务期间','passed':bool(company.get('as_of') and company.get('report_date'))})
    models=report.get('valuation',{}).get('models',[])
    checks.append({'name':'估值结果或明确阻断原因','passed':bool(models) and all(
        (m.get('status')=='ok' and m.get('value') is not None and bool(m.get('evidence')))
        or (m.get('status')!='ok' and bool(m.get('reason'))) for m in models)})
    missing=[c['name'] for c in checks if not c['passed']]
    matrix_missing=strategy_progress(report)['missing']
    return {'schema':'research-quality/2','status':'incomplete' if missing or matrix_missing else 'ready_for_review',
            'core_status':'incomplete' if missing else 'ready_for_review',
            'strategy_status':'incomplete' if matrix_missing else 'ready_for_review',
            'missing':missing,'checks':checks,'strategy_missing':matrix_missing,
            'note':'研究问题与证据链达到最低审阅条件不等于研究结论可靠；SWOT/TOWS 缺项单独列示，不以填满八格代替研究质量。'}
def _legacy_latest(code):
    reports=[r['payload'] for r in local_store.records('report') if r['payload'].get('company',{}).get('code')==code]
    candidates=[r['payload'] for r in local_store.records('report_candidate') if r['payload'].get('company',{}).get('code')==code]
    current=[r for r in reports+candidates if r.get('ai',{}).get('pipeline_version')=='evidence/4']
    if current:
        result=dict(max(current,key=lambda r:r.get('created_at','')))
        if not complete(result):
            result['display_notice']='当前证据流程的最新候选仍有缺口；展示已有内容和缺口，不用旧流程的完整报告掩盖新核验结果。'
        return result
    good=next((r for r in reports if complete(r)),None)
    if good:
        result=dict(good)
        if (reports and reports[0].get('version')!=good.get('version')) or (candidates and candidates[0].get('created_at','')>good.get('created_at','')):
            result['display_notice']='最新一次生成未通过完整性检查，展示较早的可用报告。请注意生成日期和历史快照；完整不代表结论正确。'
        return result
    return reports[0] if reports else candidates[0] if candidates else None

def evidence_cards(documents):
    cards=[]
    for d in documents:
        if d.get('metadata_only'):continue
        text=str(d.get('text') or '')
        for n,part in enumerate(re.split(r'\[PDF页 (\d+)\]',text)):
            if not part.strip() or part.isdigit():continue
            page=None
            preceding=re.split(r'\[PDF页 (\d+)\]',text)
            if n>0 and preceding[n-1].isdigit():page=int(preceding[n-1])
            for start in range(0,len(part),1200):
                excerpt=part[start:start+1200]
                key=hashlib.sha256((str(d.get('content_hash') or d.get('url') or d.get('id'))+'|'+str(page)+'|'+excerpt).encode()).hexdigest()[:24]
                cards.append({'id':'E-'+key,'document_id':d.get('id'),'title':d.get('title'),'provider':d.get('provider'),'source':d.get('url'),'published_at':d.get('published_at'),'pdf_page':page,'excerpt':excerpt,'status':'原文摘录待核验，不等于已证实事实','kind':d.get('kind'),'content_hash':d.get('content_hash')})
    return cards

def attach(report,collection):
    from free_research import coverage
    report['source_coverage']=coverage(collection)
    report['evidence_cards']=evidence_cards(collection.get('documents',[]))
    # The initial report was composed before the model diagnostics were attached.
    if report.get('strategy_diagnostics') and report.get('sections') and report.get('strategy_markdown'):
        from report_reader import compose
        previous=report['reader_markdown']+'\n\n'+report['strategy_markdown']
        report['reader_markdown'],report['strategy_coverage']=compose(report)
        report['markdown']=report['markdown'].replace(previous,report['reader_markdown']+'\n\n'+report['strategy_markdown'],1)
    report['quality_gate']=readiness(report)
    missing=report['quality_gate']['missing']
    strategy_missing=report['quality_gate']['strategy_missing']
    if missing or strategy_missing:
        report['display_notice']='本次报告尚未完整：'+('核心章节 '+ '、'.join(missing)+'。' if missing else '核心章节已具备最低审阅条件。')+('SWOT/TOWS 缺少 '+ '、'.join(strategy_missing)+'；请查看材料、引用与复核的具体原因。' if strategy_missing else '')+'保留为候选，不能作为已完成研究。'
    report['external_research']=[{'title':d.get('title'),'institution':d.get('provider'),'published_at':d.get('published_at'),'source':d.get('url'),'status':'仅目录' if d.get('metadata_only') else '已提取正文，观点待核验','content_hash':d.get('content_hash'),'note':'不按机构品牌评分；预测不等于事实，同源转载不构成独立验证'} for d in collection.get('documents',[]) if '研究' in str(d.get('kind')) or '券商' in str(d.get('kind')) or d.get('user_research')]
    if report['external_research']:
        lines=['\n## 外部研究来源与分歧核对','机构观点不等于事实；重点核对预测期间、增长与利润率假设、估值方法及反对证据。']
        for row in report['external_research'][:4]:
            lines.append('- '+str(row['title'])+' · '+str(row['institution'] or '机构待核对')+' · '+str(row['published_at'] or '日期待核对')+' · '+row['status'])
        report['reader_markdown']+='\n'.join(lines)
    return report


def reusable_strategy(code,documents,pipeline_version=None):
    """Reuse only byte-identical source evidence; current valuation is still recalculated."""
    from company_research import quote_matches
    by_hash={d.get('content_hash'):d for d in documents if d.get('content_hash')}
    for record in local_store.records('report'):
        report=record['payload']
        if pipeline_version and report.get('ai',{}).get('pipeline_version')!=pipeline_version:continue
        if report.get('company',{}).get('code')!=code or not complete(report):continue
        old={d['id']:d for d in report.get('collection',{}).get('documents',[]) if d.get('id')}
        old_hashes={d.get('content_hash') for d in old.values() if d.get('content_hash')}
        if old_hashes!=set(by_hash):continue
        result=[]
        for section in report.get('sections',[]):
            if section['title']!='SWOT 与 TOWS':continue
            for e in section['evidence']:
                ids=e.get('evidence_ids') or []
                mapped=[by_hash.get(old.get(i,{}).get('content_hash')) for i in ids]
                if not ids or any(d is None for d in mapped) or not quote_matches(e.get('supporting_quote'),mapped):break
                result.append({**e,'evidence_ids':[d['id'] for d in mapped],'reused_from':report.get('version')})
            else:
                keys={e.get('swot_type') or e.get('tows_type') for e in result}
                if all(k in keys for k in KEYS):return result
    return []


def _saved(code):
    rows=[]
    for kind in ('report','report_candidate'):
        for item in local_store.records(kind):
            r=item['payload']
            if r.get('company',{}).get('code')==code:
                rows.append({**r,'record_id':item['id'],'record_kind':kind})
    return sorted(rows,key=lambda r:r.get('created_at',''),reverse=True)


def history(code):
    return [{'version':r.get('version'),'created_at':r.get('created_at'),'record_kind':r['record_kind'],
             'pipeline_version':r.get('ai',{}).get('pipeline_version','旧流程'),
             'complete':complete(r),'status':display_gate(r).get('status','历史快照'),
             'can_resume':r.get('ai',{}).get('can_resume',False)} for r in _saved(code) if r.get('version')]


def get_version(code,version):
    return next((r for r in _saved(code) if r.get('version')==version),None)


def latest(code,mode=None):
    if mode is None:return _legacy_latest(code)
    if mode not in ('latest_attempt','latest_reviewable'):raise ValueError('报告选择模式无效')
    rows=_saved(code)
    if mode=='latest_reviewable':
        rows=[r for r in rows if complete(r) and not r.get('ai',{}).get('can_resume')]
    if not rows:return None
    result=dict(rows[0])
    original_notice=result.get('display_notice','')
    result['display_notice']=('最新保存的研究尝试。' if mode=='latest_attempt' else '最近可复核的保存版本；使用生成时快照，不代表当前行情或结论已独立核验。')
    if original_notice:result['display_notice']+=' '+original_notice
    elif not complete(result):result['display_notice']+=' 本次仍有研究缺口，请查看逐项原因。'
    if result.get('ai',{}).get('pipeline_version')!='evidence/5':
        result['display_notice']+=' 旧流程生成，尚未按当前规则重新复核。'
    return result
