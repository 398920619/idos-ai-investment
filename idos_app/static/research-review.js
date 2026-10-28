(function(global){
 'use strict';
 const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
 const num=v=>Number.isFinite(v)?v.toLocaleString('zh-CN',{maximumFractionDigits:2}):'未核验';
 const money=(v,c)=>Number.isFinite(v)?num(v/1e8)+' 亿 '+(c||'币种待核验'):'缺少数据';
 function link(host,title,url){if(/^https:\/\//.test(url||'')){const a=node('a',title);a.href=url;a.target='_blank';a.rel='noopener noreferrer';host.append(a);}}
 function table(headers,rows){const wrap=node('div',undefined,'rr-table-wrap'),t=node('table'),thead=node('thead'),h=node('tr'),body=node('tbody');for(const x of headers)h.append(node('th',x));thead.append(h);for(const row of rows){const tr=node('tr');for(const x of row){const td=node('td');if(x&&typeof x==='object')td.append(x);else td.textContent=x;tr.append(td);}body.append(tr);}t.append(thead,body);wrap.append(t);return wrap;}
 function sourceCell(source){const span=node('span');if(/^https:\/\//.test(source||''))link(span,'查看字段来源',source);else span.textContent=source==='live'?'接口数据（待原文核验）':source||'来源待核验';return span;}
 function fillFreshness(notice,f){
  notice.append(node('h4',f.status==='newer_disclosure'?'发现更新财报 · 当前模型尚未纳入':'财报更新状态 · 待完整核验'),node('p',`模型财报期末 ${f.financial_period||'待核验'} · 本次目录比对 ${f.compared_at||'未记录'}`),node('p',f.note));
  for(const r of f.records||[]){const p=node('p',`${r.kind}期末 ${r.period} · 公布 ${r.published_at} · 来源核验 ${r.verified_at} `);link(p,r.title,r.source);notice.append(p);}
  notice.append(node('small',f.scope));
 }
 function updateFreshness(host,f){const notice=host.querySelector('.rr-freshness');if(notice){notice.replaceChildren();notice.className='rr-freshness '+(f.status==='newer_disclosure'?'rr-attention':'');fillFreshness(notice,f);}}
 function render(host,result){
  const review=result.research_review;
  if(!review){host.append(node('p','此保存版本未记录财报更新核对与盈利质量分析；请在当前工作台重新核验，历史结果保持原样。','rr-legacy'));return;}
  const box=node('div',undefined,'research-review'),f=review.freshness||{},notice=node('div',undefined,'rr-freshness '+(f.status==='newer_disclosure'?'rr-attention':''));
  fillFreshness(notice,f);box.append(notice);
  const e=review.earnings||{},quality=node('details',undefined,'rr-quality');quality.append(node('summary','盈利质量 · 报表利润不等于可持续利润'));
  quality.append(node('p',e.note),table(['指标（原币总额）','金额','财务期末','来源'],(e.rows||[]).map(r=>[r.label,money(r.value,r.currency),r.period||'待核验',sourceCell(r.source)])));
  quality.append(node('p','经营现金流 − 资本开支：'+money(e.cash_difference,e.currency)),node('p',e.cash_note));
  if(e.bridge?.length){quality.append(node('h4','营业利润到普通股利润对账'),node('p',`原文期间 ${e.period} · 所有金额为亿 ${e.currency}；小计不重复相加。`),table(['项目','金额（亿 '+e.currency+'）','行类型'],e.bridge.map(r=>[r.label,num(r.value/1e8),({start:'起点',adjustment:'调整',subtotal:'小计',total:'最终合计'})[r.kind]])));link(quality,'查看年报利润表原页',e.source);}
  box.append(quality);host.append(box);
 }
 function summary(host,result){
  const box=node('div',undefined,'research-review rr-models');box.append(node('h3','模型分层 · 条件估值'),node('p',result.research_review?.dependency_note||'多个模型可能共用财务输入，不能视为独立验证。'));
  const valid=(result.models||[]).filter(m=>m.status==='ok'&&Number.isFinite(m.value));
  const group=m=>m.role==='主要方法候选'?'主要方法候选':m.role==='条件性参考'?'条件性参考':'辅助比较';
  for(const label of ['主要方法候选','条件性参考','辅助比较']){const rows=valid.filter(m=>group(m)===label);if(!rows.length)continue;
   box.append(node('h4',label));const grid=node('div',undefined,'rr-value-grid '+(label==='主要方法候选'?'rr-primary':'rr-secondary'));
   for(const m of rows){const tile=node('div',undefined,'rr-value-tile');tile.append(node('span',m.model),node('strong',num(m.value)),node('small',(m.currency||result.currency||'币种待核验')+' / 股'),node('p',m.suitability_reason||'需核验适用条件'));grid.append(tile);}box.append(grid);
  }
  const blocked=(result.models||[]).filter(m=>m.status!=='ok');if(blocked.length){const d=node('details');d.append(node('summary',`暂不可计算 / 不适用（${blocked.length} 项）`),table(['模型','原因'],blocked.map(m=>[m.model,m.reason||'条件待核验'])));box.append(d);}
  host.append(box);
 }
 function sensitivity(host,result){
  const r=result.research_review;if(!r)return;
  const box=node('div',undefined,'research-review rr-sensitivity');box.append(node('h3','敏感性 · 假设改变，结论如何变化'),node('p',r.sensitivity_note));
  if(!r.sensitivity?.length)box.append(node('p','当前没有满足条件的敏感性重算；不会为缺数据的模型补造结果。'));
  else box.append(table(['模型 / 假设','较低参数情景','当前假设','较高参数情景','本次报价'],r.sensitivity.map(s=>[s.model+' · '+s.label,...s.rows.map(x=>`${num(x.parameter_value*(s.unit==='%'?100:1))}${s.unit} → ${x.value==null?'无法计算：'+(x.reason||'超出适用域'):num(x.value)+' '+s.currency+'/股'}`),s.quote==null?'币种或报价不可比较':num(s.quote)+' '+s.currency+'/股'])));
  host.append(box);
 }
 global.IDOSResearchReview={render,summary,sensitivity,updateFreshness};
})(window);
