(function(global){
 'use strict';
 const node=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
 const amount=(value,currency)=>Number(value/1e8).toLocaleString('zh-CN',{maximumFractionDigits:4})+' 亿 '+currency+'（总额）';
 // These are the historical template values, used only to describe old, untagged snapshots.
 const original={years:5,growth:.08,terminal_growth:.02,wacc:.09,cost_equity:.10,sustainable_roe:.12,terminal_roe:.10,peer_pe:20,peer_ps:3,peer_pb:1,target_peg:1,earnings_growth:.15,peer_ev_ebitda:10};
 const labels={years:'预测期',growth:'预测增长',terminal_growth:'永续增长',wacc:'WACC',cost_equity:'权益成本',sustainable_roe:'可持续 ROE',terminal_roe:'期末 ROE',peer_pe:'参考 PE',peer_ps:'参考 PS',peer_pb:'参考 PB',target_peg:'目标 PEG',earnings_growth:'盈利增长',peer_ev_ebitda:'参考 EV/EBITDA',peer_ev_sales:'参考 EV/Sales',fcff:'手填 FCFF',fcff_path:'年度 FCFF',market_share:'市场份额',net_margin:'净利率',forward_profit:'前瞻利润',terminal_market:'终期市场规模',forward_years:'前瞻期',future_shares:'摊薄股数',segments:'分部',pipelines:'管线',holding_discount:'控股折价',corporate_cost_pv:'总部成本现值',realizable_assets:'可变现资产',total_claims:'优先索偿',cashflow_factor:'现金流系数'};
 const rates=new Set(['growth','terminal_growth','wacc','cost_equity','sustainable_roe','terminal_roe','earnings_growth','market_share','net_margin','holding_discount']);
 function basisRows(row){
  return (Array.isArray(row?.evidence)?row.evidence:[]).filter(r=>r&&r.value!=null&&labels[r.key]&&
   (r.input_type==='assumption'||(!r.input_type&&/假设/.test(r.kind)))&&!(r.key==='cashflow_factor'&&r.value===1))
  .map(r=>{
    if(r.origin)return r;
    const same=original[r.key]===r.value;
    return {...r,origin:'legacy',kind:same?'与旧模板默认值相同，原始依据待核对':'历史假设，来源待核对'};
  });
 }
 function valueText(r,currency){
  if(Array.isArray(r.value))return r.value.length+' 项';
  if(!Number.isFinite(r.value))return String(r.value);
  const format=n=>n.toLocaleString('zh-CN',{maximumFractionDigits:5});
  if(rates.has(r.key))return format(r.value*100)+'%';
  const unit=r.key.endsWith('years')?' 年':r.key.startsWith('peer_')||r.key==='target_peg'?' 倍':r.key==='future_shares'?' 股':r.key==='cashflow_factor'?'':' '+(currency||'财报原币');
  return format(r.value)+unit;
 }
 function caption(row){
  const rows=basisRows(row);
  if(!rows.length)return '';
  const group=new Set(rows.map(r=>r.origin));
  if(group.has('stale'))return '依据与参数不符，需重新核对';
  if(group.has('legacy'))return '历史假设 · 来源待核对';
  if(group.has('default'))return '含默认假设 · 未校准';
  if(group.has('peer_median'))return '所选样本中位数 · 可比性待核对';
  if(group.has('dated_reference'))return '含历史参考 · 未来待验证';
  return '自定义假设 · 待核验';
 }
 function renderBasis(host,row){
  if(row?.status==='not_applicable')return;
  const rows=basisRows(row);
  if(!rows.length)return;
  const details=node('details');details.className='valuation-basis';
  details.append(node('summary',caption(row)+' · 查看 '+rows.length+' 项参数'));
  const list=node('dl');
  for(const r of rows){
   list.append(node('dt',labels[r.key]+'  '+valueText(r,row.calculation_currency||row.currency)));
   const desc=node('dd');
   desc.append(node('strong',r.kind));
   if(r.as_of&&r.as_of!=='未提供')desc.append(node('span',' · '+(r.origin==='peer_median'?'财报期末 ':'')+r.as_of));
   if(r.source&&r.source!=='无外部取值证据'){
    const ref=node(/^https:\/\//.test(r.source)?'a':'span',r.source);
    if(/^https:\/\//.test(r.source)){ref.href=r.source;ref.target='_blank';ref.rel='noopener noreferrer';}
    desc.append(node('br'),ref);
   }
   if(Array.isArray(r.members))for(const m of r.members)desc.append(node('div',m.code+'  '+valueText({key:r.key,value:m.value})+' · 报价 '+(m.quote_time||'日期待核对')));
   if(r.reason)desc.append(node('div',r.reason));
   const effective=row.effective_inputs?.[r.key];
   if(['growth','terminal_growth'].includes(r.key)&&Number.isFinite(effective)&&effective!==r.value)
    desc.append(node('strong','渠道调整后实际采用 '+valueText({...r,value:effective})));
   list.append(desc);
  }
  details.append(list,node('p','以上均为条件估值。默认倍数没有行业均值的含义，填写来源也不代表已独立核验。'));
  host.append(details);
 }
 function render(host,row){
  renderBasis(host,row);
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
 global.IDOSValuationProgress={render,renderBasis,caption,basisRows};
})(window);
