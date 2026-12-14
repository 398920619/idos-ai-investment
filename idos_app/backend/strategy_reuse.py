"""Reuse reviewed strategy fragments only within unchanged financial/source scope."""
import copy
import json


def financial_scope(stock):
    from research_pack import FIELDS
    keys = (set(FIELDS) - {'price'}) | {'code','report_date','financial_currency','dps_currency','market',
        'operating_ebit','cash','pretax_profit','income_tax_expense','ordinary_bvps','user_overrides'}
    return json.dumps({k:stock.get(k) for k in sorted(keys)}, sort_keys=True, ensure_ascii=False)


def reusable_fragments(code, documents, stock):
    from research_quality import _saved
    from strategy_research import business_conflict
    from research_claims import continuous_quote
    current = {d['content_hash']:d for d in documents if d.get('content_hash') and not d.get('metadata_only')}
    if not current or not stock.get('report_date') or not stock.get('financial_currency'):
        return []
    reports=[]
    for report in _saved(code):
        old_stock=report.get('snapshot',{}).get('stock') or {}
        if report.get('ai',{}).get('pipeline_version') != 'evidence/5':continue
        if report.get('strategy_diagnostics',{}).get('strategy_version') != 'strategy/8':continue
        if financial_scope(old_stock) != financial_scope(stock):continue
        old={d['id']:d for d in report.get('collection',{}).get('documents',[]) if d.get('id')}
        # New or changed substantive documents can contradict prior findings.
        if {d.get('content_hash') for d in old.values() if d.get('content_hash') and not d.get('metadata_only')} != set(current):continue
        reports.append((report,old))
    def identity(e):
        return (e.get('swot_type') or e.get('tows_type'),e.get('claim'),e.get('supporting_quote'))
    # A newer explicit rejection wins over an older acceptance of the same claim.
    rejected=set(); seen=set(); eligible=[]; decisions={}
    for report,old in reports:
        for audit in report.get('strategy_audit',[]):
            key=identity(audit)
            if key not in seen:
                seen.add(key)
                decisions[key]=audit
                if audit.get('decision')=='reject':rejected.add(key)
        rows=[e for s in report.get('sections',[]) if s.get('title')=='SWOT 与 TOWS' for e in s.get('evidence',[])]
        for row in rows:seen.add(identity(row))
        eligible.append((report,old,rows))
    output=[]; used={}; used_quotes={}
    def verified(row,report,old):
        if identity(row) in rejected:return None
        row=copy.deepcopy(row)
        audit=decisions.get(identity(row),{})
        if row.get('tows_type') and not row.get('premise_quotes') and audit.get('decision')=='accepted' and audit.get('mechanism')==row.get('mechanism'):
            original=row.get('strategy_refs_original') or row.get('strategy_refs') or []
            refs=row.get('strategy_refs') or []
            quotes=audit.get('premise_quotes') or {}
            if len(original)==len(refs)==2 and set(original)==set(quotes):
                row.update(premise_quotes={new:quotes[old] for old,new in zip(original,refs)},
                           final_review_decision='accepted',final_review_reason=audit.get('reason'),
                           review_metadata_recovered_from_audit=True)
        reviewed=(row.get('review_decision') in ('accepted','revise') and row.get('review_status')=='reviewed_by_model') if row.get('swot_type') else row.get('final_review_decision')=='accepted'
        if not reviewed:return None
        ids=row.get('evidence_ids') or []
        docs=[current.get(old.get(i,{}).get('content_hash')) for i in ids]
        if not ids or any(d is None for d in docs) or not continuous_quote(row.get('supporting_quote'),docs):return None
        counter=row.get('counter_evidence_ids') or []
        counter_docs=[current.get(old.get(i,{}).get('content_hash')) for i in counter]
        if row.get('counterargument_kind')=='sourced_observation' and (not counter or any(d is None for d in counter_docs) or not continuous_quote(row.get('counter_quote'),counter_docs)):return None
        item=copy.deepcopy(row); id_map={i:d['id'] for i,d in zip(ids,docs)}
        item.update(evidence_ids=[d['id'] for d in docs],reused_from=report['version'],
                    reuse_check='同财报期间、财务输入、正文指纹和策略规则；引文重新定位。复用模型审阅结果，不表示独立事实核验。')
        if counter:item['counter_evidence_ids']=[d['id'] for d in counter_docs if d]
        if item.get('page_anchors'):item['page_anchors']={id_map[i]:v for i,v in item['page_anchors'].items() if i in id_map}
        return item
    def add_premise(item):
        key=(item['swot_type'],item['claim'])
        if key not in used:
            used_quotes[key]=item.get('supporting_quote')
            kind=item['swot_type'];ref=kind+str(1+sum(e.get('swot_type')==kind for e in output))
            item['strategy_ref']=ref;used[key]=ref;output.append(item)
        return used[key]
    for report,old,rows in eligible:
        local={}; counts={}
        for row in rows:
            kind=row.get('swot_type')
            if kind not in ('S','W','O','T'):continue
            counts[kind]=counts.get(kind,0)+1
            ref=row.get('strategy_ref') or kind+str(counts[kind])
            item=verified(row,report,old)
            if item:local[ref]=item
        # Start with the newest reviewed premises; older records only supply
        # missing categories or the exact premises of a reusable strategy.
        existing_kinds={e.get('swot_type') for e in output}
        for item in local.values():
            if item['swot_type'] not in existing_kinds:add_premise(item)
        for row in rows:
            kind=row.get('tows_type')
            if kind not in ('SO','ST','WO','WT') or any(e.get('tows_type')==kind for e in output):continue
            item=verified(row,report,old);refs=row.get('strategy_refs') or []
            quotes=(item or {}).get('premise_quotes') or {}
            if not item or len(refs)!=2 or set(x[0] for x in refs if isinstance(x,str) and x)!=set(kind):continue
            if any(ref not in local or quotes.get(ref)!=local[ref].get('supporting_quote') for ref in refs):continue
            if business_conflict(*(local[ref] for ref in refs)):continue
            if any((local[ref]['swot_type'],local[ref]['claim']) in used_quotes and used_quotes[(local[ref]['swot_type'],local[ref]['claim'])]!=quotes[ref] for ref in refs):continue
            remap={ref:add_premise(local[ref]) for ref in refs}
            item.update(strategy_refs=[remap[ref] for ref in refs],premise_quotes={remap[ref]:quotes[ref] for ref in refs})
            output.append(item)
    # draft_strategy numbers premises by category/order; keep that order stable.
    return [e for k in ('S','W','O','T','SO','ST','WO','WT') for e in output if (e.get('swot_type') or e.get('tows_type'))==k]
