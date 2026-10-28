(function(global){
 'use strict';
 const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
 const fmt=v=>Number.isFinite(v)?v.toLocaleString('zh-CN',{maximumFractionDigits:2}):'未取得';
 const statusText={ready:'已完成期间核对，等待你确认',unchanged:'未取得不同的年度财务输入，当前模型保持原样',blocked:'候选数据尚不能替换当前财报'};
 function table(headers,rows){const wrap=el('div',undefined,'rr-table-wrap'),t=el('table'),head=el('tr');headers.forEach(v=>head.append(el('th',v)));t.append(head);rows.forEach(row=>{const tr=el('tr');row.forEach(v=>{const td=el('td');typeof v==='object'?td.append(v):td.textContent=v;tr.append(td);});t.append(tr);});wrap.append(t);return wrap;}
 function mount(host,stock,options){
  if(!/^\d{5,6}$/.test(stock.code||'')||!stock.research_pack_id||stock.data_source==='sample')return;
  const box=el('section',undefined,'research-review filing-updates');box.setAttribute('aria-label','财报更新核对');
  const out=el('div'),preview=el('div'),scan=el('button','重新检查披露'),prepare=el('button','核对年度数据更新');
  scan.type=prepare.type='button';
  box.append(el('h3','财报发现与更新确认'),el('p',`当前模型财报期末：${stock.report_date||'未核验'}。发现新披露后仍需单独核对完整年度数据；不会把季度或半年报直接换入全年模型。`),scan,prepare,out,preview);host.append(box);
  let serial=0;
  const alive=()=>options.isCurrent();
  async function discover(refresh=false){
   const version=++serial;scan.disabled=true;out.replaceChildren(el('p','正在检查披露目录…'));
   try{const d=await options.request('/api/financial-updates/discover?code='+encodeURIComponent(stock.code)+'&period='+encodeURIComponent(stock.report_date||'')+(refresh?'&refresh=1':''));if(!alive()||version!==serial)return;
    options.onDiscovery?.(d);
    const newer=d.records.filter(r=>stock.report_date&&r.reporting_period>stock.report_date);
    out.replaceChildren(el('p',newer.length?`发现 ${newer.length} 条较新披露线索 · 尚未纳入模型`:'本次有限目录检查未发现更晚期间，不能据此认定已是最新',newer.length?'rr-attention':''),el('p',`检查时间：${new Date(d.checked_at).toLocaleString('zh-CN')} · ${d.scope}`,'muted'));
    for(const reason of d.failures)out.append(el('p',reason,'error'));
    const renderRows=rows=>table(['披露文件','报告期末 / 类型','披露日期','来源'],rows.map(r=>{const link=el('span',r.provider ? r.provider+' · ' : '');if(/^https:\/\//.test(r.url||'')){const a=el('a','查看原文');a.href=r.url;a.target='_blank';a.rel='noopener noreferrer';link.append(a);}return [r.title,`${r.reporting_period} / ${r.report_type||r.kind||'待核验'}`,r.published_at||'未核验（不取网址或网站更新日）',link];}));
    if(newer.length)out.append(renderRows(newer));
    const rest=d.records.filter(r=>!newer.includes(r)),details=el('details');details.append(el('summary',`其他已发现披露（${rest.length} 条）`));
    if(rest.length){details.append(renderRows(rest));out.append(details);}
   }catch(e){if(alive())out.replaceChildren(el('p','披露检查未完成：'+e.message+'。当前财报保持原样。','error'));}
   finally{if(alive()&&version===serial)scan.disabled=false;}
  }
  prepare.onclick=async()=>{
   if(!alive()||prepare.disabled)return;const state=options.state();prepare.disabled=true;preview.replaceChildren(el('p','正在重新读取年度数据并核对三表，最多约 65 秒；当前输入保持原样…'));
   try{const context=options.context?.()||{};const p=await options.request('/api/financial-updates/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({base_pack_id:stock.research_pack_id,...context})});if(!alive())return;
    if(options.state()!==state){preview.replaceChildren(el('p','输入已改变，请重新核对更新，避免覆盖你的修改。'));return;}
    preview.replaceChildren(el('h4',p.status==='ready'&&p.kind==='quote_only'?'年度财务输入未变化，行情或汇率有更新，等待确认':statusText[p.status]||'更新状态待核验'),el('p',p.note));
    for(const issue of p.alignment.issues)preview.append(el('p',issue,'error'));
    preview.append(table(['字段','当前输入','候选输入'],p.changes.map(r=>[r.label,`${fmt(r.before)} ${r.before_currency||r.unit||'单位待核验'} · ${r.before_period||'期间未知'}`,`${fmt(r.after)} ${r.after_currency||r.unit||'单位待核验'} · ${r.after_period||'期间未知'}`])));
    if(p.quotes?.length)preview.append(table(['行情','当前快照','候选快照'],p.quotes.map(r=>[r.label,`${fmt(r.before)} ${r.before_currency||''} · ${r.before_at||'时点未知'}`,`${fmt(r.after)} ${r.after_currency||''} · ${r.after_at||'时点未知'}`])));
    if(p.fx_change){const fx=f=>f.status==='converted'?`1 ${f.from_currency} = ${Number.isFinite(f.rate)?f.rate.toFixed(6):'未核验'} HKD · ${f.date} · ${f.provider}`:f.reason||'汇率未核验';preview.append(table(['汇率','当前快照','候选快照'],[['估值换算',fx(p.fx_change.before),fx(p.fx_change.after)]]));}
    for(const change of p.model_changes||[])preview.append(el('p',`${change.model}：${change.before||'此前未列出'} → ${change.after}；${change.reason||'适用性发生变化'}`));
    preview.append(el('p','股数为各快照的股数口径，不代表财报期末股数；具体时点以来源档案为准。行情随整份候选快照更新。估值假设保留，已保存报告不会改写。','muted'));
    if(p.status==='ready'){
     const accept=el('button',p.kind==='quote_only'?'确认刷新行情并重算':'确认采用候选年度数据并重算'),cancel=el('button','保留当前数据');accept.type=cancel.type='button';accept.className='primary';
     if(options.hasFinancialEdits()){accept.disabled=true;preview.append(el('p','当前存在手动财务修改、高级参数或逐年预测，请先保存并清理这些输入，再按新报告期核对，避免跨期沿用。','error'));}
     accept.onclick=async()=>{if(!alive())return;if(options.state()!==state){preview.replaceChildren(el('p','输入已改变，请重新核对更新。'));return;}accept.disabled=cancel.disabled=true;
      try{const s=await options.request('/api/financial-updates/confirm',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:p.id,base_pack_id:stock.research_pack_id,...context})});if(!alive()||options.state()!==state){if(alive())preview.replaceChildren(el('p','确认期间输入已改变，未应用候选数据，请重新核对。'));return;}await options.apply(s);}
      catch(e){if(alive()){preview.append(el('p',e.message,'error'));accept.disabled=cancel.disabled=false;}}
     };
     cancel.onclick=()=>preview.replaceChildren(el('p','已保留当前数据。'));preview.append(accept,cancel);
    }
   }catch(e){if(alive())preview.replaceChildren(el('p','更新核对未完成：'+e.message+'。当前数据未改变。','error'));}
   finally{if(alive())prepare.disabled=false;}
  };
  scan.onclick=()=>discover(true);discover();
  return {prepare:()=>{if(!prepare.disabled)return prepare.onclick();}};
 }
 global.IDOSFilingUpdates={mount};
})(window);
