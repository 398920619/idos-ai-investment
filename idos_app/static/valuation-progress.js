(function(global){
 'use strict';
 const node=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
 const amount=(value,currency)=>Number(value/1e8).toLocaleString('zh-CN',{maximumFractionDigits:4})+' 亿 '+currency+'（总额）';
 function render(host,row){
  const segment=row.segment_reference;
  if(segment){
   const box=node('section');box.className='model-progress';
   box.append(node('h4','已核对：分部经营数据（尚未完成 SOTP 估值）'),node('p',`财报期末 ${segment.period} · 原币 ${segment.currency} · 经调整 EBITA`));
   const table=node('table'),head=node('tr');head.append(node('th','分部'),node('th','收入（亿）'),node('th','经调整 EBITA（亿）'));table.append(head);
   for(const part of segment.rows||[]){const tr=node('tr');tr.append(node('td',part.name),node('td',(part.revenue/1e8).toLocaleString('zh-CN',{maximumFractionDigits:2})),node('td',(part.amount/1e8).toLocaleString('zh-CN',{maximumFractionDigits:2})));table.append(tr);}
   box.append(table,node('p',segment.notice));
   const details=node('details');details.append(node('summary','分部利润与集团经营利润对账'));
   const recon=node('table');
   for(const part of segment.reconciliation||[]){const tr=node('tr');tr.append(node('td',part.name),node('td',(part.amount/1e8).toLocaleString('zh-CN',{maximumFractionDigits:2})+' 亿 '+segment.currency));recon.append(tr);}
   details.append(recon);box.append(details);
   for(const [label,url] of [['查看分部原页',segment.source],['查看调节表原页',segment.reconciliation_source]])if(/^https:\/\//.test(url||'')){const a=node('a',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';box.append(a,node('span',' '));}
   host.append(box);
  }
  const stage=row.enterprise_stage;
  if(stage?.kind==='enterprise_value_only'){
   const box=node('section');box.className='model-progress';
   box.append(node('h4','已完成：企业价值情景（尚未到每股价值）'));
   if(Number.isFinite(stage.value))box.append(node('p',amount(stage.value,stage.currency)));
   else box.append(node('p','汇率未可靠核验，暂不展示港币企业价值。'));
   box.append(node('p',stage.formula+'：'+amount(stage.ebitda,stage.original_currency)+' × '+stage.multiple+' 倍'),node('p',stage.notice));
   const fx=stage.fx_conversion||{};
   if(fx.status==='converted')box.append(node('p',`1 ${stage.original_currency} = ${Number(fx.rate).toFixed(6)} ${stage.currency}；汇率日期 ${fx.date}，来源 ${fx.provider}。`));
   const ref=stage.bridge_reference;
   if(ref){
    const details=node('details');details.append(node('summary','已核对的债务披露（财报原币，尚未用于权益扣减）'));
    const table=node('table'),head=node('tr');head.append(node('th','项目'),node('th','金额（亿 '+ref.currency+'）'));table.append(head);
    for(const r of [...(ref.rows||[]),{label:'上述借款及票据账面小计',value:ref.debt_carrying_subtotal},{label:'现金及现金等价物（不含短期投资）',value:ref.cash}]){
     if(!Number.isFinite(r.value))continue;
     const tr=node('tr');tr.append(node('td',r.label),node('td',(r.value/1e8).toLocaleString('zh-CN',{maximumFractionDigits:4})));table.append(tr);
    }
    details.append(node('p','财报期末：'+ref.period),table,node('p',ref.notice),node('p',ref.lease_note));
    for(const [label,url] of [['查看债务原页',ref.source],['查看租赁原页',ref.lease_source]])if(/^https:\/\//.test(url||'')){const a=node('a',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';details.append(a,node('span',' '));}
    box.append(details);
   }
   host.append(box);
  }
  if((row.missing_conditions||[]).length>1){
   const details=node('details');details.append(node('summary','仍需补齐的计算条件'));
   const list=node('ul');for(const text of row.missing_conditions)list.append(node('li',text));details.append(list);host.append(details);
  }
 }
 global.IDOSValuationProgress={render};
})(window);
