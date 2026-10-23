/* Shared, text-only rendering. Model output never becomes executable HTML. */
(() => {
  const make=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
  window.renderEvidenceCards=(root,report)=>{
    const coverage=report.source_coverage;
    if(coverage){
      const status=make('details');status.append(make('summary','免费研究资料：读取状态与缺口'),make('p',coverage.note));
      for(const r of coverage.items||[]){const p=make('p',`${r.provider||'来源机构待核对'} · ${r.published_at||'日期未知'} · ${r.title||'材料'}：${r.status}${r.cache_reused?'（复用已校验本地文件）':''}`);
        try{const u=new URL(r.source);if(['http:','https:'].includes(u.protocol)){const a=make('a',' 查看出处');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';p.append(a);}}catch{}status.append(p);}
      for(const f of coverage.failures||[])status.append(make('p',`未完成：${f.source} · ${f.reason}`));
      root.append(status);
    }
    const cards=report.evidence_cards||[];if(!cards.length)return;
    const group=make('details');group.append(make('summary',`展开原文证据卡（${cards.length} 条）`));
    group.append(make('p','摘录用于追溯来源，不等于已独立核验的事实。PDF 页码按文件页数；AI 判断仍需核对上下文。'));
    for(const c of cards){
      const item=make('details');item.append(make('summary',`${c.title||'来源材料'} · ${c.published_at||'日期待核对'}${c.pdf_page?' · PDF 第 '+c.pdf_page+' 页':''}`));
      item.append(make('p',`${c.id} · ${c.status||'待核验'}`),make('blockquote',c.excerpt||''));
      try{const u=new URL(c.source);if(['https:','http:'].includes(u.protocol)){if(c.pdf_page)u.hash='page='+c.pdf_page;const a=make('a','打开原文核对');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';item.append(a);}}catch{}
      group.append(item);
    }
    root.append(group);
  };
  const names={net_income:"归母净利润",shares:"总股数",revenue:"收入",equity:"归母净资产",ebitda:"EBITDA",net_debt:"净债务",ordinary_bvps:"普通股每股净资产",dps:"每股股利",fcf:"接口FCF",fcff:"录入FCFF",peer_pe:"参考PE（倍）",peer_ps:"参考PS（倍）",peer_pb:"参考PB（倍）",peer_ev_ebitda:"参考EV/EBITDA（倍）",target_peg:"目标PEG",earnings_growth:"盈利增长率",growth:"预测增长率",terminal_growth:"永续增长率",wacc:"WACC",cost_equity:"权益成本",sustainable_roe:"可持续ROE",terminal_roe:"终期ROE",years:"预测年数",cashflow_factor:"现金流比例",forward_profit:"前瞻归母净利润",forward_years:"前瞻年数",peer_ev_sales:"参考EV/Sales",future_shares:"终期摊薄股数",market_share:"终期市场份额",net_margin:"终期净利率",terminal_market:"终期市场规模",holding_discount:"控股折价",corporate_cost_pv:"总部成本现值",realizable_assets:"可变现资产",total_claims:"全部优先索偿额",segments:"分部明细",pipelines:"管线现金流"};
  const fmt=v=>v==null?"未提供":typeof v==="object"?JSON.stringify(v):typeof v==="number"?Number(v.toFixed(6)).toLocaleString("zh-CN",{maximumFractionDigits:6}):String(v);
  const table=(headers,rows)=>{const wrap=make("div",undefined,"research-table-wrap"),t=make("table",undefined,"research-table"),head=make("tr");headers.forEach(x=>head.append(make("th",x)));t.append(head);rows.forEach(row=>{const tr=make("tr");row.forEach(x=>tr.append(make("td",fmt(x))));t.append(tr);});wrap.append(t);return wrap;};
  function evidence(rows,currency){return table(["参数 / 实际值","性质 / 日期","来源与取值理由"],(rows||[]).map(r=>[`${names[r.key]||r.key}：${window.IDOSDisplay?.field(r.key,r.value,currency)??fmt(r.value)}`,`${r.kind} · ${r.as_of||"日期缺失"}`,`${r.source}；${r.reason}${r.verification?"；"+(r.verification==="unverified"?"尚未核验":r.verification):""}`]));}
  window.renderResearchDetails=(root,result)=>{
    const section=make("section",undefined,"research-detail");
    section.append(make("h3","情景与证据 · 每个数字都应可追问"),make("p",result.scenario_note,"research-note"),make("p",result.probability_basis,"research-note"));
    for(const m of result.models||[]){
      const d=make("details"),sum=make("summary",`${m.model} · 情景 / 参数依据`);d.append(sum);
      if(m.enterprise_value!=null){d.append(make('p','假设下企业价值：'+fmt(m.enterprise_value)+' '+result.currency+'；终值占比：'+fmt(m.terminal_share*100)+'%。企业价值不等于股权价值。'));
        d.append(table(['预测年度','现金流','折现值'],(m.forecast_cashflows||[]).map(r=>[r.year,r.cashflow,r.present_value])));
        d.append(make('p','股权桥接：'+fmt(m.equity_bridge)));}
      if(m.cashflow_calculation){const c=m.cashflow_calculation;d.append(make('p',c.formula),table(['底稿项目','数值'],Object.entries(c.inputs||{}).map(([k,v])=>[c.input_labels?.[k]||k,v])),make('p',c.verification));}
      d.append(table(["情景","每股值（"+result.currency+"）","概率 / 状态"],(m.scenarios||[]).map(x=>[x.label,x.value==null?x.reason||"条件不满足":x.value,x.probability==null?"未指定概率 · "+({ok:"已计算",missing:"待补条件",planned:"待接入"}[x.status]||x.status):(x.probability*100).toFixed(1)+"% · "+({ok:"已计算",missing:"待补条件",planned:"待接入"}[x.status]||x.status)])));
      if(m.weighted_value!=null)d.append(make("p",`用户概率加权值：${fmt(m.weighted_value)}；不等于经校准的预期收益。`));
      if(m.unfloored_value<0)d.append(make("p",`债务桥接前未截断权益值：${fmt(m.unfloored_value)}，展示下限为0，不能解释为保底价值。`));
      const dist=m.distribution||{};d.append(make("p",dist.note||"尚无分布证据","research-note"));
      if(dist.status==="hypothetical")d.append(make("p",`假设模拟：有效 ${dist.valid}/${dist.draws}，无效 ${dist.invalid}。${dist.quantiles?Object.entries(dist.quantiles).map(([k,v])=>k+"="+fmt(v)).join("；"):"存在无效样本，不公布分位数。"}`));
      d.append(make("h4","基准情景：输入与来源"),evidence(m.evidence,result.currency));
      d.append(make("p","当前市场指标："+fmt(m.market_metric?.value)+"；"+(m.market_metric?.basis||"")));
      d.append(make("p",m.benchmarks?.note||""));
      d.append(table(["敏感变量","变动","重算值","每股值变化"],(m.sensitivity||[]).map(x=>[names[x.parameter]||x.parameter,x.change,x.value,x.delta])));
      const rev=m.reverse_valuation||{};
      d.append(make("h4","反向估值 · 价格隐含条件"));
      if(rev.status==='solved'){
        d.append(make('p',`${rev.label}：${rev.unit==='比例'?fmt(rev.value*100)+'%':fmt(rev.value)+' '+rev.unit}${rev.horizon_years?'；预测期 '+rev.horizon_years+' 年':''}`));
        d.append(make('p',`代回正向模型：${fmt(rev.forward_price)}；当前股价：${fmt(rev.target_price)}；相对误差：${fmt(rev.relative_error*100)}%。`));
      }
      d.append(make('p',rev.explanation||'此历史快照尚无反向核对结果，请重新计算。'),make('p',rev.note||''));
      if(rev.bridge_note)d.append(make('p',rev.bridge_note));
      if(rev.fixed_assumptions){const fixed=make('details');fixed.append(make('summary','本次固定假设与口径'),table(['假设','值'],Object.entries(rev.fixed_assumptions).filter(([k,v])=>typeof v!=='object').map(([k,v])=>[names[k]||k,window.IDOSDisplay?.field(k,v,result.currency)??v])),make('p',`财务期间：${rev.financial_period||'未提供'}；观察日期：${rev.observed_at||'未提供'}。来源与取值理由见上方基准情景。`));d.append(fixed);}
      for(const x of m.scenarios||[]){const more=make("details");more.append(make("summary",x.label+" · 实际输入"),evidence(x.inputs,result.currency));if(x.effective_inputs)more.append(make("p","模型实际生效输入（含渠道校正）："+fmt(x.effective_inputs)));d.append(more);}
      section.append(d);
    }
    root.append(section);
  };
})();
