"""Expose research arguments without converting model votes into probabilities."""
import hashlib
import json


def build(stock,analysts):
    rows=[]
    for section in stock.get('research_evidence') or []:
        if isinstance(section,dict):rows.extend(e for e in section.get('evidence',[]) if isinstance(e,dict))
    origin='研究资料中的论点，引用与推论仍需核验'
    if not rows:
        origin='AI提出的研究论点，尚未独立核验来源'
        rows=[e for a in analysts.values() for e in a.get('evidence_chain',[]) if isinstance(e,dict)]
    seen=set();ranked=[]
    for e in rows:
        claim=str(e.get('claim') or '').strip()
        if not claim or claim in seen or claim.startswith('原文阅读线索：'):continue
        seen.add(claim)
        # Argument completeness ranks presentation only, never confidence.
        score=sum(bool(e.get(k)) for k in ('source','as_of','supporting_quote','mechanism','variable','counterargument','falsifier'))
        ranked.append((score,e))
    selected=[e for _,e in sorted(ranked,key=lambda x:x[0],reverse=True)[:5]]
    lines=['## 关键研究依据',origin+'。展示顺序按论证字段完整性，不是投资胜率或重要性评分。']
    for e in selected:
        lines.extend(['### '+str(e['claim']),
          '依据：'+str(e.get('source') or '来源尚未定位')+'；期间：'+str(e.get('as_of') or '未知'),
          '原文摘录：'+str(e.get('supporting_quote') or '尚未提供，不能逐句核验'),
          '机制：'+str(e.get('mechanism') or e.get('reasoning') or '待研究'),
          '影响的估值变量：'+str(e.get('variable') or '尚未关联模型参数'),
          '反对证据：'+str(e.get('counterargument') or '尚未取得；不代表没有风险'),
          '改变判断的条件：'+str(e.get('falsifier') or '尚未明确'),
          '下一次观察：'+str(e.get('indicator') or '尚未明确')])
    if not selected:lines.append('尚无可用论点；先补充公司原始披露，不以专家票数替代依据。')
    digest=hashlib.sha256(json.dumps(stock,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()
    return {'thesis':'\n\n'.join(lines),'arguments':selected,'research_snapshot_id':digest,
            'evidence_status':origin,'confidence':None,'position_size':'由组合风险预算单独计算'}
