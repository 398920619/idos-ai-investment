/* One evidence view for the jury and individual investment-method reviews. */
(()=>{'use strict';
 const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const link=(source,url)=>{try{const u=new URL(url||source);if(!['http:','https:'].includes(u.protocol))throw Error();return `<a href="${escape(u.href)}" target="_blank" rel="noopener noreferrer">${escape(source||u.hostname)} ↗</a>`;}catch{return escape(source||'来源待补');}};
 const types={observation:'原文观察',inference:'分析推论',scenario:'条件假设'};
 window.renderExpertChainHtml=(rows,open=false)=>{
  if(!rows?.length)return '<p class="msg">当前视角没有可定位的论证。查看资料缺口后再研究。</p>';
  return `<details ${open?'open':''}><summary>展开论证与原文（${rows.length} 条）</summary>${rows.map(e=>`<article class="expert-evidence-card">
   <h4>${escape(e.claim||'待研究论点')}</h4>
   <p>性质：${escape(types[e.claim_type]||e.claim_type||'历史观点，分类待核验')} · 财务或来源日期：${escape(e.as_of||'未提供')}</p>
   <p><b>推导：</b>${escape(e.mechanism||e.reasoning||'本版本没有记录完整推导')}</p>
   <p><b>影响变量：</b>${escape(e.variable||'待明确')}</p>
   <p><b>反对解释：</b>${escape(e.counterargument||'待补相反证据')}</p>
   ${e.counter_quote?'<blockquote>相反证据原文：'+escape(e.counter_quote)+'</blockquote><p>'+link('相反证据来源',e.counter_source)+'</p>':''}
   <p><b>观察指标：</b>${escape(e.indicator||'待补')}</p>
   <p><b>推翻条件：</b>${escape(e.falsifier||'待补')}</p>
   ${e.claim_id||e.targets_claim_ids?.length?'<details><summary>论证定位与质询对应关系</summary><p>记录编号：'+escape(e.claim_id||'未保存')+(e.targets_claim_ids?.length?'；质询对象：'+e.targets_claim_ids.map(escape).join('、'):'')+'</p></details>':''}
   ${e.supporting_quote?'<blockquote>'+escape(e.supporting_quote)+'</blockquote>':'<p>此历史观点没有保留可定位原文。</p>'}
   ${e.period_quote?'<p>财报期间与单位的同表依据：</p><blockquote>'+escape(e.period_quote)+'</blockquote>':''}
   ${e.period_page_anchors?.length?'<p>期间表头 PDF 页：'+e.period_page_anchors.map(escape).join('、')+'</p>':''}
   <p>出处：${link(e.source,e.source_url)}${e.page_anchors?.length?' · PDF 页 '+e.page_anchors.map(escape).join('、'):''}</p>
   <p>${escape(e.citation_status||'引用核验状态未记录；不代表事实已核验')}</p>
  </article>`).join('')}</details>`;
 };
 // Pair a challenge with its actual target. An unchallenged claim is never
 // presented as surviving an adversarial review.
 window.renderExpertDebateHtml=research=>{
  const claims=research.research_bull?.evidence_chain||[];
  const challenges=research.research_bear?.evidence_chain||[];
  const ids=new Set(claims.map(c=>c.claim_id).filter(Boolean));
  const render=rows=>window.renderExpertChainHtml(rows,true);
  const pairs=claims.map((claim,index)=>{
   const opposed=challenges.filter(c=>claim.claim_id&&c.targets_claim_ids?.includes(claim.claim_id));
   return `<section class="research-claim-pair"><h3>论点 ${index+1} · ${escape(claim.claim||'待检验观点')}</h3><p class="research-pair-status">${opposed.length?'有 '+opposed.length+' 条针对性质询；分歧仍须核验':'尚无针对性质询，不能视为已经通过反方检验'}</p><div class="research-pair-columns"><div><h4>支持依据与成立条件</h4>${render([claim])}</div><div><h4>针对这条论点的反方质询</h4>${opposed.length?render(opposed):'<p class="msg">需要反方核对原始材料、替代解释与失效条件。</p>'}</div></div></section>`;
  });
  const unmatched=challenges.filter(c=>!(c.targets_claim_ids||[]).some(id=>ids.has(id)));
  if(unmatched.length)pairs.push('<section class="research-claim-pair"><h3>尚未匹配到当前论点的质询</h3><p>质询对象可能来自其他保存版本，不能当作已完成本轮交叉检验。</p>'+render(unmatched)+'</section>');
  return pairs.join('')||'<p>此版本没有结构化论点，下面保留原有研究输出供核对。</p>';
 };
 window.renderPairedExpertDebate=research=>{
  const root=document.getElementById('expPaired');if(!root)return;
  const hasRows=Boolean(research.research_bull?.evidence_chain?.length||research.research_bear?.evidence_chain?.length);
  root.innerHTML=hasRows?window.renderExpertDebateHtml(research):'';
  for(const id of ['expBull','expBear']){const legacy=document.getElementById(id);if(legacy)legacy.closest('.card').hidden=hasRows;}
  for(const table of document.querySelectorAll?.('.research-pipeline-layout table,.research-debate table')||[]){
   table.tabIndex=0;
   table.setAttribute('aria-label','论证表格（可横向滚动，聚焦后可用左右方向键）');
  }
 };
})();
