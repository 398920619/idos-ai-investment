/* Dated financial reconstruction; no trading statistics without aligned prices. */
(function(){
  const make=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;return n;};
  const number=v=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString('zh-CN',{maximumFractionDigits:2}):'未取得';
  const amount=v=>typeof v==='number'&&Number.isFinite(v)?number(v/1e6):'未取得';
  const labels={pessimistic:'悲观',base:'中性',optimistic:'乐观',stress:'压力',bear:'悲观',bull:'乐观',tail:'压力'};
  const scenarios=(values,units)=>Object.entries(values||{}).map(([key,value])=>`${labels[key]||key}：${units==='millions'?amount(value):number(value)}`).join('；')||'计算条件未齐';
  window.renderDcfHistory=(box,result)=>{
    box.replaceChildren();
    box.append(make('h4',`${result.code||''} · 历史 DCF 情景重建`),make('p',result.note||'按原申报及当时公开的年度数据重建，情景为预先声明的研究假设。'));
    const rows=result.operating_history||[];
    box.append(make('p',`取得 ${rows.length} 个财年；每股值使用对应历史股数。不同财年的股数可能受拆股影响，未统一调整前不能直接比较每股价格。`));
    const wrap=make('div');wrap.className='research-table-wrap';
    const table=make('table');table.className='mini-table';const head=make('tr');
    ['财年截止／披露日','币种','现金流起点（百万）','净债务（百万）','股数（百万）','DCF 每股情景'].forEach(x=>head.append(make('th',x)));table.append(head);
    for(const row of rows){const tr=make('tr');
      [String(row.report_date||row.year)+' / '+String(row.published_at||'未取得'),row.currency||result.currency||'未知',amount(row.fcff??row.fcff_estimate),amount(row.net_debt),amount(row.shares),scenarios(row.dcf_scenarios)].forEach(x=>tr.append(make('td',x)));table.append(tr);
    }
    wrap.append(table);box.append(wrap);
    const assumptions=make('details');assumptions.append(make('summary','展开固定假设与计算底稿'));
    const pre=make('pre',JSON.stringify(result.assumptions||{},null,2));pre.style.whiteSpace='pre-wrap';assumptions.append(pre);
    for(const row of rows){
      const detail=make('details');detail.append(make('summary',String(row.report_date||row.year)+' · 原始来源与企业价值'));
      detail.append(make('p',row.fcff_basis||row.basis||'财报推导，非未来现金流承诺'),make('p','企业价值情景（百万）：'+scenarios(row.enterprise_scenarios,'millions')));
      if(row.missing?.length)detail.append(make('p','缺口：'+row.missing.join('；')));
      if(row.calculations||row.fcff_calculation){const calc=make('pre',JSON.stringify(row.calculations||row.fcff_calculation,null,2));calc.style.whiteSpace='pre-wrap';detail.append(calc);}
      try{const url=new URL(row.source);if(['https:','http:'].includes(url.protocol)){const link=make('a','查看该期原始披露');link.href=url.href;link.target='_blank';link.rel='noopener';detail.append(link);}}catch{}
      assumptions.append(detail);
    }
    box.append(assumptions);
    for(const row of result.skipped_years||[])box.append(make('p',String(row.year??'未知年份')+'：'+(row.missing||[]).join('；')));
    box.append(make('p','交易收益回测状态：'+(result.strategy_blockers||['尚未核验历史交易口径']).join('；')));
    box.append(make('p','情景区间不是历史胜率；本表不输出未经验证的策略收益。'));
  };
})();
