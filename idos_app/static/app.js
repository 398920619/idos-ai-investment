function escapeHtml(value){return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
/* IDOS 投资决策助手 - 前端逻辑（离线可用，ECharts 本地） */
const API = "";
let TOKEN = localStorage.getItem("idos_token") || "";
let CURRENT = null;
let DISPLAYED_REPORT = null;
let ANALYZE_REQUEST = 0;
let RECOMPUTE_REQUEST = 0;
let RESULT_REVISION = 0;
let STRESS_REQUEST = 0;
let SHOCK_REQUEST = 0;
let EXPERT_REQUEST = 0;
let DATA_HUB_REQUEST = 0;
let DATA_COLLECT_REQUEST = 0;
let DATA_NOTE_REQUEST = 0;
let DATA_METRIC_REQUEST = 0;
let MATERIALS_REQUEST = 0;
let MC_CHART = null;
let BT_CHART = null;
let ECON = null;
let EXP = null;
let EXPERT_CATALOG = null;
let EXPERT_CATALOG_PENDING = null;
let EXPERT_BUSY = false;
let MASTER_BUSY = false;
let CURRENT_DISPLAYED_AT = "";
let EXPAND_ALL = false;
let VALUATION_EDITOR = null;
let ANALYSIS_CLOCK = null;
const ANALYSIS_PENDING = new Map();
const STEPS = [
  {label:"概览审计", tip:"先看当前结果，再核对数据与财务质量"},
  {label:"估值分布", tip:"检查参数与蒙特卡洛分位"},
  {label:"压力生存", tip:"反向推演失败路径与行动触发"},
  {label:"行业认知", tip:"能力圈映射与认知护照"},
  {label:"专家辩论", tip:"多角度观点、分歧与待核验结论"},
  {label:"研究复盘", tip:"市场环境、研究记录与复盘"},
  {label:"IDOS 报告", tip:"八个关键问题、经营模型、证据与版本"},
  {label:"独立专家研究", tip:"共享证据的多维研究，流派观点不代表真人评价"},
  {label:"宏观关联", tip:"查看本公司需要核验的宏观问题；完整预测统一在经济预测栏目"},
  {label:"数据记录", tip:"新闻/研报自动采集 + 一手观察与指标手动录入，积累可核对证据链"}
];

/* ---------------- 工具 ---------------- */
function el(id){ return document.getElementById(id); }
function toast(msg){ const t=el("toast"); t.textContent=msg; t.classList.add("show"); setTimeout(()=>t.classList.remove("show"),2200); }
function fmt(v, c){ if(v==null||isNaN(v)) return "—"; return Number(v).toLocaleString("zh-CN",{maximumFractionDigits:c??2}); }
function pct(v){ if(v==null||isNaN(v)) return "—"; return (v*100).toFixed(2)+"%"; }

function analysisContext(){
  // Pending analyses retain the displayed snapshot. Its tasks remain valid until
  // a successful render/recompute replaces that snapshot, even if a new analysis fails.
  const result=CURRENT, revision=RESULT_REVISION;
  return {result, isCurrent:()=>CURRENT===result && RESULT_REVISION===revision};
}

function clearDependentResults(){
  syncDataEntryDrafts();
  RESULT_REVISION++;
  MASTER_REQUEST++; EXPERT_REQUEST++; BACKTEST_REQUEST++; DATA_HUB_REQUEST++;
  DATA_COLLECT_REQUEST++; DATA_NOTE_REQUEST++; DATA_METRIC_REQUEST++; MATERIALS_REQUEST++;
  EXP=null; EXPERT_BUSY=false; MASTER_BUSY=false;
  resetStress(); resetShock();
  if(BT_CHART){ BT_CHART.dispose(); BT_CHART=null; }
  for(const id of ['backtestResult','expSingleResult','expMaterialsResult','expAnalysts','expMasters','expMasterBtns','expDecision','expRisk','expTrader','expPaired','expBull','expBear','dhList','dhMetrics','dhStatus']){
    if(el(id)) el(id).textContent='';
  }
  if(el('expBody')) el('expBody').style.display='none';
  if(el('expStatus')) el('expStatus').textContent='当前公司尚未运行专家研究。';
  if(el('expKbTag')) el('expKbTag').textContent='';
  if(el('dhCount')) el('dhCount').textContent='';
  for(const [id,label] of [['btRunBtn','运行历史回测'],['expLoadBtn','🧠 运行专家研究（AI）'],['expMaterialsBtn','补充公开原文资料（不调用 AI）'],['dhCollectBtn','📥 采集新闻/研报']]){
    if(el(id)){el(id).disabled=false;el(id).textContent=label;}
  }
  if(EXPERT_CATALOG) renderExpertCatalog(EXPERT_CATALOG);
  delete window.__LAST_DS__;
}

function priceComparison(r){
  const v=r.valuation||{}, d=r.data||{};
  const currency=v.currency||d.financial_currency||d.currency;
  const known=c=>typeof c==='string' && /^[A-Z]{3}$/.test(c);
  const comparable=v.price_comparable!==false && known(currency) && known(d.currency) && currency===d.currency && Number.isFinite(d.price) && d.price>0;
  return {comparable,currency,reason:v.comparison_reason||v.price_comparison_reason||'估值与报价的币种或有效价格尚未核对，暂不计算相对现价。'};
}

/* ---------------- 迷你 Markdown 渲染 ---------------- */
// 仅把带分隔行的 Markdown 识别为表格，避免将正文中的竖线误判。
function markdownCells(line){
  const cells = []; let cell = "", ticks = 0;
  const text = line.trim();
  for(let i=0;i<text.length;i++){
    if(text[i]==="\\" && text[i+1]==="|"){ cell+="|"; i++; continue; }
    if(text[i]==="`"){
      let n=1; while(text[i+n]==="`") n++;
      ticks = ticks===n ? 0 : (ticks===0 ? n : ticks);
      cell+="`".repeat(n); i+=n-1; continue;
    }
    if(text[i]==="|" && !ticks){ cells.push(cell.trim()); cell=""; }
    else cell+=text[i];
  }
  cells.push(cell.trim());
  if(text.startsWith("|")) cells.shift();
  if(text.endsWith("|") && cells[cells.length-1]==="") cells.pop();
  return cells;
}
function mdToHtml(md){
  const lines = String(md ?? "").replace(/\r\n?/g,"\n").split("\n");
  let html="", inList=false;
  const esc=s=>s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
  const inline=s=>esc(s).replace(/`([^`]+)`|\*\*(.+?)\*\*/g,(_,code,bold)=>code!==undefined?`<code>${code}</code>`:`<strong>${bold}</strong>`);
  const closeList=()=>{if(inList){html+="</ul>";inList=false;}};
  const nextNonblank=i=>{while(i<lines.length && !lines[i].trim()) i++; return i;};
  for(let i=0;i<lines.length;i++){
    const line=lines[i].trim();
    const sepIdx=nextNonblank(i+1), headers=markdownCells(line);
    const separators=sepIdx<lines.length?markdownCells(lines[sepIdx]):[];
    if(line.includes("|") && headers.length>=2 && separators.length===headers.length && separators.every(c=>/^:?-{3,}:?$/.test(c))){
      closeList();
      const align=separators.map(c=>c.startsWith(":")&&c.endsWith(":")?"center":c.endsWith(":")?"right":"left");
      const row=(cells,tag)=>"<tr>"+headers.map((_,k)=>`<${tag}${tag==="th"?' scope="col"':""} class="align-${align[k]}">${inline(cells[k]||"")}</${tag}>`).join("")+"</tr>";
      html+='<div class="markdown-table-wrap" role="region" aria-label="报告数据表格，可横向滚动" tabindex="0"><table class="markdown-table"><thead>'+row(headers,"th")+'</thead><tbody>';
      i=sepIdx;
      while(true){
        const n=nextNonblank(i+1);
        if(n>=lines.length || !lines[n].includes("|")) break;
        const following=nextNonblank(n+1);
        if(following<lines.length){
          const candidate=markdownCells(lines[following]);
          if(candidate.length===headers.length && candidate.every(c=>/^:?-{3,}:?$/.test(c))) break;
        }
        const cells=markdownCells(lines[n]);
        if(cells.length!==headers.length || cells.every(c=>/^:?-{3,}:?$/.test(c))) break;
        html+=row(cells,"td"); i=n;
      }
      html+='</tbody></table></div>'; continue;
    }
    const heading=line.match(/^(#{1,4})\s+(.+)$/);
    if(heading){closeList(); const n=heading[1].length; html+=`<h${n}>${inline(heading[2])}</h${n}>`;continue;}
    if(/^(?:-{3,}|\*{3,}|_{3,})$/.test(line)){closeList();html+="<hr>";continue;}
    if(/^>\s?/.test(line)){closeList();html+="<blockquote>"+inline(line.replace(/^>\s?/,""))+"</blockquote>";continue;}
    if(/^[-*]\s/.test(line)){if(!inList){html+="<ul>";inList=true;}html+="<li>"+inline(line.slice(2))+"</li>";continue;}
    closeList();
    if(line) html+="<p>"+inline(line)+"</p>";
  }
  closeList(); return html;
}

/* ---------------- 向导 ---------------- */
function buildWizard(){
  const nav=el("wizardNav");
  nav.innerHTML = STEPS.map((s,i)=>
    `<button class="wizard-step" data-idx="${i}" onclick="goStep(${i})"><span class="num">${i+1}</span>${s.label}</button>`
  ).join("");
}
function goStep(idx){
  if(!CURRENT && window.IDOSReportRoute?.active()) idx=6;
  if(!el("wizardPages")) return;
  EXPAND_ALL = false;
  el("wizard").classList.remove("all-expanded");
  el("expandAllBtn").textContent = "全部展开";
  const pages = el("wizardPages").querySelectorAll(".wizard-page");
  pages.forEach(p=>p.classList.remove("active"));
  const navs = el("wizardNav").querySelectorAll(".wizard-step");
  navs.forEach(n=>n.classList.remove("active"));
  if(idx<0) idx=0; if(idx>=pages.length) idx=pages.length-1;
  pages[idx].classList.add("active");
  navs[idx].classList.add("active");
  el("stepHint").textContent = STEPS[idx].tip;
  if(idx===1 && MC_CHART){ MC_CHART.resize(); }
  if(idx===7){
    loadExpertCatalog();
  }
  if(idx===6) window.IDOSReportRoute?.activate();
  if(idx===8) window.IDOSCompanyMacro?.load();
  if(idx===9){ loadDataHub(); }
}
function prevStep(){ const cur=el("wizardPages").querySelector(".wizard-page.active"); const idx=parseInt(cur.dataset.step||0); goStep(idx-1); }
function nextStep(){ const cur=el("wizardPages").querySelector(".wizard-page.active"); const idx=parseInt(cur.dataset.step||0); goStep(idx+1); }
function toggleExpandAll(){
  EXPAND_ALL = !EXPAND_ALL;
  const w = el("wizard");
  if(EXPAND_ALL){ w.classList.add("all-expanded"); el("expandAllBtn").textContent = "收起向导"; }
  else { w.classList.remove("all-expanded"); el("expandAllBtn").textContent = "全部展开"; goStep(0); }
}

/* ---------------- ECharts 蒙特卡洛分布 ---------------- */
function drawMCChart(hist, scenarios, price, cur){
  const dom = el("mcChart"); if(!dom) return;
  if(!hist || !hist.bins.length){ dom.innerHTML = "<p class='msg'>该股票 DCF/DDM 不适用，无贴现估值分布。</p>"; return; }
  if(MC_CHART){ MC_CHART.dispose(); MC_CHART=null; }
  MC_CHART = echarts.init(dom,"idos-fresh", {renderer:"svg"});
  const bins=hist.bins, counts=hist.counts;
  const data = bins.map((b,i)=>({value:[b, counts[i]], itemStyle:{color: b>price?"#6889e7":"#ac97d3"}}));
  const marks = [
    {xAxis: price, name:"现价", lineStyle:{color:"#475569",type:"dashed",width:2}, label:{formatter:"现价 "+fmt(price,0)}},
    {xAxis: scenarios.p50, name:"P50", lineStyle:{color:"#2563eb",type:"dashed",width:1.5}, label:{formatter:"P50 "+fmt(scenarios.p50,0)}},
    {xAxis: scenarios.p90, name:"P90", lineStyle:{color:"#4169d8",type:"dashed",width:1.5}, label:{formatter:"P90 "+fmt(scenarios.p90,0)}},
    {xAxis: scenarios.p10, name:"P10", lineStyle:{color:"#8b78b9",type:"dashed",width:1.5}, label:{formatter:"P10 "+fmt(scenarios.p10,0)}},
    {xAxis: scenarios.p5, name:"P5", lineStyle:{color:"#b45309",type:"dotted",width:1.5}, label:{formatter:"P5 "+fmt(scenarios.p5,0)}},
  ];
  const option = {
    grid:{left:55, right:30, top:40, bottom:45},
    tooltip:{trigger:"axis", formatter:p=>`估值 ${fmt(p[0].value[0],0)} ${cur}<br/>频次 ${p[0].value[1]}`},
    xAxis:{type:"value", name:`每股价值 (${cur})`, nameLocation:"middle", nameGap:28, axisLabel:{fontSize:12}, splitLine:{show:false}},
    yAxis:{type:"value", name:"频次", axisLabel:{fontSize:12}, splitLine:{lineStyle:{color:"#e2e8f0"}}},
    dataZoom:[{type:"inside", xAxisIndex:0, start:0, end:100},{type:"slider", xAxisIndex:0, start:0, end:100, bottom:8}],
    series:[{
      name:"估值分布", type:"bar", data:data, barWidth:"92%",
      markLine:{symbol:"none", data:marks, label:{position:"insideEndTop", fontSize:11}}
    }]
  };
  MC_CHART.setOption(option);
}

/* ---------------- 渲染结果（总入口） ---------------- */
function renderResult(r){
  CURRENT=r;
  CURRENT_DISPLAYED_AT=new Date().toLocaleString("zh-CN");
  rememberValuationContext(r);
  setAnalysisNotice(Object.values(r.module_errors||{}).map(e=>e.label+"："+e.message).join("；"),Boolean(Object.keys(r.module_errors||{}).length));
  clearDependentResults();
  window.IDOSReportRoute?.leaveReadonly();
  el("results").classList.remove("hidden");
  buildWizard();
  renderAnalysisSummary(r);
  renderOverview(r);
  if(typeof renderIndustryModels === "function") renderIndustryModels(r.industry_valuation);
  renderAudit(r);
  renderDupont(r);
  renderFragility(r);
  renderValuation(r,{force:true});
  renderDecisionMap(r);
  if(typeof renderKellyPanel === "function") renderKellyPanel(r);
  renderSurvival(r);
  renderIndustry(r);
  renderDebate(r);
  renderLearning(r);
  renderReport(r);
  goStep(0);
  if(TOKEN){ saveHistory(r.data.code, r.valuation.model, r); }
  el("analysisSummary")?.scrollIntoView?.({behavior:"smooth",block:"start"});
}

function rememberValuationContext(r){
  if(!r?.research_pack_id||!r?.data?.code)return;
  try{sessionStorage.setItem('idos-industry-handoff',JSON.stringify({code:r.data.code,research_pack_id:r.research_pack_id,assumptions:r.valuation?.assumptions||{},channel:r.valuation?.channel||{},model:r.valuation?.requested_model||null,simulation:r.valuation?.simulation||{},comparison_context:{as_of:r.data?.as_of,report_date:r.data?.report_date,price:r.data?.price,quote_currency:r.data?.currency,valuation_currency:r.valuation?.currency,model:r.valuation?.model}}));}catch(_){}
}
function displayMoney(value,currency,perShare=false){
  return window.IDOSDisplay?.money(value,currency,{perShare}) ?? (value==null?'—':fmt(value)+' '+(currency||'币种待核验')+(perShare?'/股':''));
}
function valuationCurrencyNote(v,financialCurrency){
  const fx=v?.fx_conversion;
  const prefix='财报保留 '+(financialCurrency||'待核验币种')+' 原值；';
  if(fx?.status==='converted')return prefix+'估值展示 HKD/股，1 '+fx.from_currency+' = '+Number(fx.rate).toFixed(6)+' HKD。汇率日期 '+fx.date+'，来源 '+fx.provider+'。参考汇率非可成交汇率；预测和财报明细仍为原币。';
  if(fx?.status==='unavailable')return prefix+fx.reason;
  return prefix+'每股估值币种见各模型；已为港币的股息估值不重复换汇。';
}

function renderAnalysisSummary(r){
  const box=el('analysisSummary');if(!box)return;
  const d=r.data||{},v=r.valuation||{},models=r.industry_valuation?.models||v.industry_valuation?.models||[];
  const available=models.filter(m=>m.status==='ok'),missing=models.filter(m=>!['ok','not_applicable'].includes(m.status));
  const computed=!!v.scenarios,status=computed?(d.data_status==='partial'?'部分数据可用 · 条件估值':'已完成条件估值'):'估值条件待补';
  const basisCaption=window.IDOSValuationProgress?.caption?.(available.find(m=>m.model===v.model));
  const comparison=priceComparison(r),currency=v.currency||d.financial_currency;
  const p50=v.scenarios?.p50??v.scenarios?.neutral_p50;
  box.innerHTML=`<div class="summary-heading"><div><p class="summary-eyebrow">本次分析 · ${escapeHtml(CURRENT_DISPLAYED_AT)}</p><h2>${escapeHtml(d.name||d.code)} <span class="badge gray">${escapeHtml(d.code)}</span></h2></div><span class="summary-state">${status}</span></div>
    <p class="summary-context">财务期间 ${escapeHtml(d.report_date||d.report_year||'未取得')} · 行情时点 ${escapeHtml(d.as_of||'未取得')} · ${d.snapshot_recovery?'已保存快照，本次刷新未完成':d.data_source==='sample'?'离线样例':d.data_source==='live'?'接口数据，来源仍需核验':'来源待核验'}</p>
    <div class="summary-values"><div class="summary-value"><span class="label">当前报价</span><strong>${escapeHtml(displayMoney(d.price,d.currency,true))}</strong><small>以报价时点为准</small></div>
    <div class="summary-value"><span class="label">${escapeHtml(v.model||'未选模型')} · 条件估值</span><strong>${escapeHtml(displayMoney(v.deterministic_value,currency,true))}</strong><small>${escapeHtml(basisCaption||'当前假设下的模型结果')}</small></div>
    <div class="summary-value"><span class="label">模拟中位数 P50</span><strong>${escapeHtml(displayMoney(p50,currency,true))}</strong><small>参数模拟，未经收益概率校准</small></div></div>
    <p class="summary-context">${available.length?'可计算模型：'+available.map(m=>escapeHtml(m.model)).join('、'):'模型状态与缺口见下方。'}${comparison.comparable?'': ' '+escapeHtml(comparison.reason)}</p>
    ${missing.length||!computed?'<p class="summary-gap">'+escapeHtml(missing.length?'待补条件：'+missing.map(m=>m.model).join('、')+'。可展开模型说明，按来源补充缺失字段。':(v.selection?.reasons||['请核对数据来源和模型所需条件。']).join('；'))+'</p>':''}
    ${d.market==='HK'?'<p class="summary-context">'+escapeHtml(valuationCurrencyNote(v,d.financial_currency))+'</p>':''}
    ${models.some(m=>m.status==='ok'&&m.bridge_review)?'<p class="summary-gap">DCF / 企业价值倍数结果仍需核对净债务、非经营投资、少数股东权益与股数。可展开“情景、参数依据与模型推导”查看已纳入项目与未核验项。</p>':''}
    <div class="summary-actions"><button class="btn primary" onclick="openValuationEditor()">调整估值假设</button><button class="btn" onclick="showDataSources()">核对数据与来源</button><button class="btn" onclick="goStep(6)">阅读公司报告</button></div>`;
}
function showDataSources(){
  goStep(0);const details=el('auditDetails');if(details){details.open=true;details.scrollIntoView?.({behavior:'smooth',block:'start'});}
}
function openValuationEditor(model,section='assumptions'){
  goStep(1);VALUATION_EDITOR?.focus?.({model,section});el('valuationEditorCard')?.scrollIntoView?.({behavior:'smooth',block:'start'});
}
function applyValuationResult(payload){
  if(!CURRENT||payload.data?.code!==CURRENT.data.code)return;
  const previous=CURRENT;
  CURRENT={...previous,...payload};for(const key of Object.keys(payload.module_errors||{}))delete CURRENT[key];setAnalysisNotice(Object.values(payload.module_errors||{}).map(e=>e.label+"："+e.message).join("；"),Boolean(Object.keys(payload.module_errors||{}).length));rememberValuationContext(CURRENT);CURRENT_DISPLAYED_AT=new Date().toLocaleString('zh-CN');
  clearDependentResults();
  for(const key of ['prefailure','research_report','research_report_state','idos_report'])delete CURRENT[key];
  if(!payload.learning)delete CURRENT.learning;
  CURRENT.research_report_error='估值假设已更新。历史报告保留原版本；可查看已保存报告，或按新假设重新生成研究。';
  window.IDOSReportRoute?.clear(CURRENT.research_report_error);
  window.IDOSReportRoute?.leaveReadonly();
  if(el('reportSrc'))el('reportSrc').textContent='假设已更新';
  renderAnalysisSummary(CURRENT);renderOverview(CURRENT);renderAudit(CURRENT);renderDupont(CURRENT);renderFragility(CURRENT);
  if(typeof renderIndustryModels==='function')renderIndustryModels(CURRENT.industry_valuation);
  renderValuation(CURRENT);renderDecisionMap(CURRENT);renderSurvival(CURRENT);renderIndustry(CURRENT);renderLearning(CURRENT);renderDebate(CURRENT);
  if(typeof renderKellyPanel==='function')renderKellyPanel(CURRENT);
  goStep(1);
}

function renderOverview(r){
  const d=r.data, v=r.valuation, cur=d.currency||"CNY", metrics=r.overview_metrics;
  const dividendYield=metrics?metrics.dividend_yield:d.dividend_yield;
  const finCur=['CNY','HKD','USD'].includes(d.financial_currency)?d.financial_currency:'币种待核验';
  el("overview").innerHTML = `
    <div class="card">
      <h3>${escapeHtml(d.name||'')} <span class="tag">${d.market==='HK'?'港股':d.market==='US'?'美股':'A股'}</span> <span class="badge gray">${escapeHtml(d.code)}</span></h3>
      <div class="kpis">
        <div class="kpi"><div class="label">现价</div><div class="val">${fmt(d.price)} ${cur}</div></div>
        <div class="kpi"><div class="label">总市值</div><div class="val">${escapeHtml(displayMoney(d.market_cap,cur))}</div></div>
        <div class="kpi"><div class="label">${escapeHtml(metrics?.roe_label||'ROE · 期间待核验')}</div><div class="val">${d.roe==null?'—':fmt(d.roe,1)+'%'}</div></div>
        <div class="kpi"><div class="label">${escapeHtml(metrics?.payout_label||'参考分红率 · 期间待核验')}</div><div class="val">${d.payout_ratio==null?'—':pct(d.payout_ratio)}</div></div>
        <div class="kpi"><div class="label">参考股息率</div><div class="val">${dividendYield==null?'未计算':fmt(dividendYield,2)+'%'}</div></div>
        <div class="kpi"><div class="label">每股FCF · ${finCur}</div><div class="val">${fmt(d.fcf_per_share,2)}</div></div>
        <div class="kpi"><div class="label">营收 · ${finCur}</div><div class="val">${escapeHtml(displayMoney(d.revenue,finCur))}</div></div>
        <div class="kpi"><div class="label">净利 · ${finCur}</div><div class="val">${escapeHtml(displayMoney(d.net_income,finCur))}</div></div>
      </div>
      <details><summary>数据来源、股息与财务口径</summary>
      ${d.data_status==='partial'?'<p class="msg warn"><b>部分数据可用：</b>'+escapeHtml(d.data_availability?.quote?'已取得行情，财务数据仍待补齐；仅展示当前可计算的结果。':'已取得部分财务数据，行情尚不可用；不计算相对现价指标。')+'</p>':''}
      ${d.dividend_basis?'<p class="msg"><b>股息口径：</b>'+escapeHtml(d.dividend_basis)+'</p>':''}
      ${metrics?.dividend_note?'<p class="msg"><b>参考股息率：</b>'+escapeHtml(metrics.dividend_note)+'</p>':''}
      <p class="msg"><b>分红率口径：</b>${escapeHtml(metrics?.payout_note||'指标期间与利润归属待核验，不自动视为本页年报分红率。')} ${escapeHtml(metrics?.payout_period||'期间待核验')}</p>
      <p class="msg"><b>ROE 口径：</b>${escapeHtml(metrics?.roe_basis||'接口指标期间及平均净资产口径待核验，不自动年化。')}</p>
      ${d.pe_basis||d.pb_basis?`<p class="msg" style="margin-top:2px">📐 <b>估值口径：</b>${escapeHtml(d.pe_basis||'')}${d.pe_basis&&d.pb_basis?'　':''}${escapeHtml(d.pb_basis||'')}</p>`:''}
      <p class="msg">数据来源：<b>${d.snapshot_recovery?'已保存的接口快照（非本次实时结果，时点见下方）':d.data_source==='live'?'实时数据（腾讯行情；财务接口及逐字段来源'+(d.sec_cik?'，含 SEC 同期披露':'')+'）':'离线样例（网络不可用时演示）'}</b>${d.report_year? '　年报年份：'+d.report_year : ''}　行业：${escapeHtml(d.sector||'—')}${d.reporting_currency && d.reporting_currency!==d.financial_currency? '　财报币种：'+d.reporting_currency+'→'+d.financial_currency : ''}<br><span style="color:#888">${ (d.notes||[]).map(escapeHtml).join('；') }</span></p></details>
    </div>`;

  const sel=v.selection||{};
  let selHtml=`<div class="card"><h3>估值模型选型 <span class="tag">${v.model}</span></h3><ul class="reasons">`;
  (sel.reasons||[]).forEach(x=>selHtml+=`<li>${escapeHtml(x)}</li>`);
  const assessedModels=r.industry_valuation?.models||v.industry_valuation?.models;
  const applicable=assessedModels?assessedModels.filter(m=>m.status!=='not_applicable').map(m=>m.model):(sel.applicable||[]);
  if(applicable.length)selHtml+=`<li>适用模型（部分仍需补齐数据）：<b>${applicable.map(escapeHtml).join(" / ")}</b></li>`;
  selHtml+=`</ul></div>`;
  el("selection").innerHTML=selHtml;

  // Follow the displayed model only when dated reconstruction exists.
  const canBT = d.market==='US' || d.market==='HK';
  const selector=el('btModel');
  if(selector){
    selector.disabled=false;
    selector.value=d.market==='US'||(d.market==='HK'&&['00700','09988','09992'].includes(d.code)&&v.model==='DCF')?'DCF':'';
    for(const opt of selector.options||[])if(opt.value==='DDM')opt.disabled=d.market==='US';
  }
  const btBtn=el("btBtn"), btCard=el("backtestCard");
  if(btBtn) btBtn.style.display = canBT? "" : "none";
  if(btCard) btCard.style.display = canBT? "" : "none";
}

/* ---------------- 数据审计 ---------------- */
function renderAudit(r){
  const a=r.data_audit;
  if(!a){ el("auditSection").classList.add("hidden"); el("audit").innerHTML=""; return; }
  el("auditSection").classList.remove("hidden");
  const rf=a.raw_fields||{};
  const rows=Object.keys(rf).map(k=>{
    const c=k==='price'?r.data?.currency:k==='dps'?(r.data?.dps_currency||r.data?.financial_currency):r.data?.financial_currency;
    const value=window.IDOSDisplay?.field(k,rf[k],c)??fmt(rf[k]);
    const proof=r.data?.field_provenance?.[k]||{};
    return `<tr><td>${escapeHtml(window.IDOSDisplay?.labels[k]||k)}</td><td>${escapeHtml(value)}</td><td>${escapeHtml(rf[k]??'—')}</td><td>${escapeHtml(proof.source||'接口来源，字段证据待核验')}</td></tr>`;
  }).join('');
  const logs=(a.verification_log||[]).map(l=>{
    const cls=l.status==='pass'?'vok':l.status==='warn'?'vwarn':'vinfo';
    return `<li class="${cls}"><b>${escapeHtml(l.check)}</b>（${escapeHtml(l.formula)}）：计算 ${l.computed==null?'—':fmt(l.computed)} / 原始 ${l.reported==null?'—':fmt(l.reported)} — ${escapeHtml(l.msg)}</li>`;
  }).join("");
  const fp = a.fingerprint||{};
  el("audit").innerHTML=`
    <div class="card">
      <div class="audit-meta">
        <span>标的：${escapeHtml(a.name||'—')} ${escapeHtml(a.code||'')}</span>
        <span>来源：${escapeHtml(a.source_api||'—')} · ${escapeHtml(fp.api_version||'')}</span>
        <span>拉取时间戳：${escapeHtml(a.fetched_at||'—')}</span>
        <span>数据指纹：${fp.data_hash||'—'} / ${a.report_year||'—'}</span>
      </div>
      <div class="audit-table-wrap"><table class="mini-table"><thead><tr><th>字段</th><th>显示值与单位</th><th>原始数值</th><th>来源</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="msg">单位：${escapeHtml(a.units_note||'')}</p>
      ${(r.data?.raw_reports||[]).filter(x=>x.id).map(x=>`<p><a target="_blank" rel="noopener" href="/api/research/raw/${encodeURIComponent(x.id)}">${escapeHtml(x.provider||'原始来源')} · ${escapeHtml(x.table||'接口记录')}</a></p>`).join('')}
      <details><summary>🔍 交叉验算日志（${ (a.verification_log||[]).length } 项）</summary><ul class="vlog-list">${logs}</ul></details>
    </div>`;
}

function renderDupont(r){
  const d=r.dupont;
  if(!d||!d.available){ el("dupontSection").classList.remove("hidden"); el("dupont").innerHTML='<div class="card"><p class="msg">'+escapeHtml((d?.notes||['财务拆解尚未完成，请核对数据来源。']).join('；'))+'</p></div>'; return; }
  el("dupontSection").classList.remove("hidden");
  const items=(d.items||[]).map(i=>`<div class="kpi"><div class="label">${escapeHtml(i.name)}</div><div class="val">${i.format==='percent'||i.name==='净利率'?pct(i.value):fmt(i.value,2)+' 倍'}</div><div class="sub">${escapeHtml(i.interpret)}</div></div>`).join("");
  const pa=d.profit_autopsy||{};
  const cc=d.cash_conversion;
  el("dupont").innerHTML=`
    <div class="card">
      <div class="kpis">${items}</div>
      <p class="msg">净利 / 期末净资产 = ${fmt(d.roe_rebuilt,2)}%（系统原始 ${d.roe_reported!=null?fmt(d.roe_reported,2)+'%':'—'}）${pa.warning?'　⚠️ '+pa.warning:''}</p>
      <div class="grid cols-2" style="margin-top:10px">
        <div class="scenario-card neu"><div class="name">现金转化率（经营现金流/合并净利润）</div><div class="price">${cc==null?'—':fmt(cc,2)}</div><div class="name">${escapeHtml(d.cash_conversion_note||(cc==null?'数据缺失，暂不判断':'同口径算术比值，需结合连续年度及营运资金分析'))}</div></div>
        <div class="scenario-card neu"><div class="name">利润与现金流质量</div><div class="price" style="font-size:16px">${escapeHtml(pa.primary_driver||'—')}</div><div class="name">权益乘数 ${fmt(pa.equity_multiplier,2)}</div></div>
      </div>
      ${(d.notes||[]).map(n=>`<p class="msg warn">${escapeHtml(n)}</p>`).join("")}
    </div>`;
}

function renderFragility(r){
  const m=r.mfi, box=el('modelFragility');if(!box)return;
  if(!m?.available){box.innerHTML='<div class="card"><h3>折现率敏感性</h3><p class="msg">'+escapeHtml(m?.reason||'本次尚无可用的敏感性结果；重新分析可按当前快照检查。')+'</p></div>';return;}
  box.innerHTML=`<div class="card"><h3>折现率敏感性 <span class="tag">${escapeHtml(m.model)} · ${escapeHtml(m.currency)}</span></h3>
    <table class="mini-table"><thead><tr><th>情景</th><th>折现率</th><th>每股估值中位数</th></tr></thead><tbody>
    <tr><td>当前基准</td><td>${pct(m.base_wacc)}</td><td>${fmt(m.base_median_value)}</td></tr>
    <tr><td>折现率提高 1 个百分点</td><td>${pct(m.base_wacc+.01)}</td><td>${fmt(m.wacc_plus_1pct_value)}</td></tr>
    <tr><td>折现率降低 1 个百分点</td><td>${pct(m.base_wacc-.01)}</td><td>${fmt(m.wacc_minus_1pct_value)}</td></tr>
    </tbody></table><p>相对基准的最大变化：${fmt(m.sensitivity_pct)}%</p><p class="msg">${escapeHtml(m.note)}</p></div>`;
}

/* ---------------- 估值与蒙特卡洛 ---------------- */
function renderValuation(r,settings={}){
  window.IDOSCompetitionDCF?.valuation(el('competitionValuation'),r.data);
  if(r.valuation?.unified){renderUnifiedSimulation(r,settings);return;}
  if(VALUATION_EDITOR){VALUATION_EDITOR.destroy();VALUATION_EDITOR=null;}
  if(el('recomputeBtn')?.parentElement)el('recomputeBtn').parentElement.hidden=false;
  const v=r.valuation, d=r.data, cur=d.currency||"CNY";
  const available = v.model !== "NONE" && !!v.scenarios;
  if(el("recomputeBtn")) el("recomputeBtn").disabled = !available;
  if(el("resetParamsBtn")) el("resetParamsBtn").disabled = !available;
  el("recomputeResult").innerHTML = "";
  if(!available){
    el("valSummary").innerHTML = `<div class="card markdown">${mdToHtml((v.selection?.reasons || ["估值所需数据不完整，请重新分析。"]).join("\n"))}</div>`;
    el("paramModelTag").textContent = "暂无可用模型";
    el("paramPanel").innerHTML = "<p class='msg'>无可编辑参数。</p>";
    el("scenarioTable").innerHTML = "";
    el("scenarioCards").innerHTML = "";
    if(MC_CHART){ MC_CHART.dispose(); MC_CHART=null; }
    el("mcChart").innerHTML = "<p class='msg'>无估值分布。</p>";
    return;
  }
  const sc=v.scenarios;
  const upside = sc.implied_upside_p50;
  const upBadge = (upside>0)?`<span class="badge red">潜在低估 +${upside}%</span>`:`<span class="badge green">潜在高估 ${upside}%</span>`;
  el("valSummary").innerHTML = `
    <div class="card">
      <p class="msg">假设分布未校准，不代表真实收益概率；P5不是最坏损失。当前模型：<b>${v.model}</b>　${upBadge}　假设模拟中价值>现价的比例 ${sc.prob_value_above_price}%　安全边际(P50) ${fmt(sc.margin_of_safety_p50,1)}%</p>
    </div>`;

  // 参数面板
  buildParamPanel(v);

  // 情景数值表
  el("scenarioTable").innerHTML = `
    <table class="quantile-table">
      <thead><tr><th>指标</th><th>数值 (${cur})</th><th>相对现价</th></tr></thead>
      <tbody>
        <tr><td>均值</td><td>${fmt(sc.mean)}</td><td>${fmt((sc.mean-d.price)/d.price*100,1)}%</td></tr>
        <tr><td>乐观 P90</td><td>${fmt(sc.p90)}</td><td>${fmt((sc.p90-d.price)/d.price*100,1)}%</td></tr>
        <tr><td>假设分布中位数 P50</td><td class="cur">${fmt(sc.p50)}</td><td class="cur">${fmt((sc.p50-d.price)/d.price*100,1)}%</td></tr>
        <tr><td>悲观 P10</td><td>${fmt(sc.p10)}</td><td>${fmt((sc.p10-d.price)/d.price*100,1)}%</td></tr>
        <tr><td>假设分布 P5</td><td>${fmt(sc.p5)}</td><td>${fmt((sc.p5-d.price)/d.price*100,1)}%</td></tr>
        <tr><td>现价</td><td class="cur">${fmt(d.price)}</td><td>—</td></tr>
      </tbody>
    </table>`;

  // 情景卡片
  el("scenarioCards").innerHTML = `
    <div class="grid cols-3">
      <div class="scenario-card opt"><div class="name">假设分布高分位 (P90)</div><div class="price">${fmt(sc.optimistic_p90)}</div><div class="name">${cur}</div></div>
      <div class="scenario-card neu"><div class="name">假设分布中位数 (P50)</div><div class="price">${fmt(sc.neutral_p50)}</div><div class="name">${cur}</div></div>
      <div class="scenario-card pes"><div class="name">悲观情景 (P10)</div><div class="price">${fmt(sc.pessimistic_p10)}</div><div class="name">${cur}</div></div>
    </div>
    <div class="grid cols-3" style="margin-top:14px">
      <div class="scenario-card tail"><div class="name">假设分布左尾分位 (P5)</div><div class="price">${fmt(sc.fat_tail_p5)}</div><div class="name">左尾风险价 ${cur}</div></div>
      <div class="scenario-card neu"><div class="name">当前价</div><div class="price">${fmt(sc.current_price)}</div><div class="name">${cur}</div></div>
      <div class="scenario-card neu"><div class="name">安全边际 / 模拟比例</div><div class="price" style="font-size:18px">${fmt(sc.margin_of_safety_p50,1)}%</div><div class="name">假设模拟中价值>现价的比例 ${sc.prob_value_above_price}%</div></div>
    </div>`;

  // 图表
  drawMCChart(v.histogram, sc, d.price, cur);
}

function renderUnifiedSimulation(r,settings={}){
  const v=r.valuation,sc=v.scenarios;
  el('recomputeBtn').disabled=true;el('resetParamsBtn').disabled=true;
  el('recomputeBtn').parentElement.hidden=true;
  el('recomputeResult').replaceChildren();
  el('paramModelTag').textContent='当前快照 · 本地重算';
  if(window.IDOSValuationEditor){
    if(!VALUATION_EDITOR)VALUATION_EDITOR=window.IDOSValuationEditor.mount(el('paramPanel'),{onResult:applyValuationResult,onSources:showDataSources,onModels:()=>el('industryValuationModels')?.scrollIntoView?.({behavior:'smooth',block:'start'})});
    VALUATION_EDITOR.update(r,settings);
  }else el('paramPanel').textContent='参数编辑器尚未载入，请刷新页面。';
  el('valSummary').textContent=`${v.model} · 确定性基准 ${fmt(v.deterministic_value)} ${v.currency}/股。${v.simulation_note||''} ${priceComparison(r).comparable?'':priceComparison(r).reason}`;
  el('scenarioTable').replaceChildren();el('scenarioCards').replaceChildren();
  if(MC_CHART){MC_CHART.dispose();MC_CHART=null;}
  el('mcChart').replaceChildren();
  if(!sc){el('mcChart').textContent=(v.selection?.reasons||[]).join('；');return;}
  const table=document.createElement('table');table.className='quantile-table';
  for(const row of [['结果',`每股值（${v.currency}）`],['确定性基准',v.deterministic_value],['模拟P5',sc.p5],['模拟P10',sc.p10],['模拟P50',sc.p50],['模拟P90',sc.p90],['模拟P95',sc.p95]]){
    const tr=document.createElement('tr');for(const value of row){const td=document.createElement(row[0]==='结果'?'th':'td');td.textContent=typeof value==='number'?fmt(value):value;tr.append(td);}table.append(tr);
  }
  el('scenarioTable').append(table);
  el('scenarioCards').textContent=`四种参数情景见行业模型；模拟分位数与情景是不同实验。有效样本 ${v.simulation.valid}/${v.simulation.runs}。`;
  if(window.echarts){MC_CHART=echarts.init(el('mcChart'),'idos-fresh',{renderer:'svg'});MC_CHART.setOption({grid:{left:55,right:35,top:35,bottom:80},dataZoom:[{type:'inside',xAxisIndex:0},{type:'slider',xAxisIndex:0,bottom:15,height:22}],tooltip:{trigger:'axis'},xAxis:{type:'category',data:v.histogram.bins.map(x=>Number(x).toFixed(2)),name:v.currency},yAxis:{type:'value',name:'样本数'},series:[{type:'bar',data:v.histogram.counts,itemStyle:{color:'#5378d9'}}]});}
}

function buildParamPanel(v){
  const hasDCF = v.dcf && v.dcf.inputs;
  const hasDDM = v.ddm && v.ddm.inputs;
  const modelSel = (v.model==="DUAL" && hasDCF && hasDDM)
    ? `<div class="param-row"><label>当前编辑模型</label><select id="paramModel" onchange="switchParamModel()" style="padding:6px;border-radius:8px;border:1px solid var(--line);font-size:14px"><option value="dcf">DCF（现金流贴现）</option><option value="ddm">DDM（股利贴现）</option></select></div>`
    : "";
  let html = `<div id="paramForms">${modelSel}`;
  if(hasDCF) html += paramForm("dcf", v.dcf.inputs, "DCF");
  if(hasDDM) html += paramForm("ddm", v.ddm.inputs, "DDM");
  html += `</div>`;
  el("paramPanel").innerHTML = html;
  if(v.model==="DDM" && hasDDM){ switchParamModel("ddm"); }
  else if(v.model==="DCF" && hasDCF){ switchParamModel("dcf"); }
  else { switchParamModel("dcf"); }
}

function paramForm(key, inputs, label){
  const fields = [
    {id:`${key}-base_growth_mean`, name:"阶段一增速 g", unit:"%", def:inputs.base_growth_mean, step:0.1},
    {id:`${key}-base_growth_std`, name:"增速波动 σ", unit:"%", def:inputs.base_growth_std, step:0.1},
    {id:`${key}-wacc_mean`, name:"贴现率 WACC", unit:"%", def:inputs.wacc_mean, step:0.1},
    {id:`${key}-wacc_std`, name:"WACC 波动 σ", unit:"%", def:inputs.wacc_std, step:0.1},
    {id:`${key}-cost_equity_mean`, name:"股权成本 r", unit:"%", def:inputs.cost_equity_mean, step:0.1},
    {id:`${key}-cost_equity_std`, name:"r 波动 σ", unit:"%", def:inputs.cost_equity_std, step:0.1},
    {id:`${key}-terminal_growth_low`, name:"永续增长下限", unit:"%", def:inputs.terminal_growth_range[0], step:0.1},
    {id:`${key}-terminal_growth_high`, name:"永续增长上限", unit:"%", def:inputs.terminal_growth_range[1], step:0.1},
    {id:`${key}-stage1_years`, name:"阶段一年数", unit:"年", def:inputs.stage1_years, step:1},
    {id:`${key}-mc_runs`, name:"模拟次数", unit:"次", def:inputs.runs||10000, step:100},
  ];
  // DCF/DMM 专属只读
  const readonly = key==="dcf"
    ? `<div class="param-row"><label>基期每股 FCF</label><b>${inputs.fcf0_per_share!=null?fmt(inputs.fcf0_per_share,2):'—'}</b></div>
       <div class="param-row"><label>每股净负债</label><b>${inputs.net_debt_per_share!=null?fmt(inputs.net_debt_per_share,2):'—'}</b></div>`
    : (key==="ddm"?`<div class="param-row"><label>每股股利 DPS</label><b>${inputs.dps0!=null?fmt(inputs.dps0,2):'—'}</b></div>`:"");
  return `<div class="param-form" data-key="${key}" style="display:none">
    <div class="sub-h" style="margin-bottom:6px">${label} 可编辑参数</div>
    ${fields.filter(f=>f.def != null && Number.isFinite(Number(f.def))).map(f=>`<div class="param-row">
      <label>${f.name}</label>
      <input type="number" id="${f.id}" value="${Number((Number(f.def)*(f.unit==="%"?100:1)).toFixed(6))}" step="${f.step}" ${f.name.includes("年数")||f.name.includes("次数")?`onchange="syncPct('${f.id}')"`:`oninput="syncPct('${f.id}')"`}>
      <span class="unit">${f.unit}</span>
    </div>`).join("")}
    ${readonly}
  </div>`;
}

function syncPct(id){ /* 数值框已直接是 %，无需换算 */ }
function switchParamModel(force){
  const sel = el("paramModel");
  const key = force || (sel? sel.value : "dcf");
  document.querySelectorAll(".param-form").forEach(f=>f.style.display="none");
  const target = document.querySelector(`.param-form[data-key="${key}"]`);
  if(target) target.style.display="block";
  if(sel && sel.value!==key) sel.value=key;
  el("paramModelTag").textContent = key.toUpperCase();
}

async function runRecompute(){
  if(!CURRENT || !CURRENT.valuation?.scenarios){ toast("暂无可重算的估值，请先重新分析股票"); return; }
  const snapshot = CURRENT;
  const requestId = ++RECOMPUTE_REQUEST;
  const analysisId = ANALYZE_REQUEST;
  const isCurrent = () => requestId === RECOMPUTE_REQUEST && analysisId === ANALYZE_REQUEST && CURRENT === snapshot;
  const sel = el("paramModel"); const model = sel? sel.value : (CURRENT.valuation.dcf?"dcf":"ddm");
  const params = {model: model};
  const mapping = {
    "base_growth_mean":1, "base_growth_std":1, "wacc_mean":1, "wacc_std":1,
    "cost_equity_mean":1, "cost_equity_std":1,
    "terminal_growth_low":1, "terminal_growth_high":1,
    "stage1_years":100, "mc_runs":100
  };
  document.querySelectorAll(`.param-form[data-key="${model}"] input`).forEach(inp=>{
    const k = inp.id.replace(`${model}-`, "");
    if(!(k in mapping)) return;
    let v = parseFloat(inp.value);
    if(isNaN(v)) return;
    params[k] = mapping[k]===1 ? v/100 : v;
  });
  el("recomputeResult").innerHTML = "<span class='msg'>重算中…</span>";
  try{
    const resp = await fetch(API+"/api/stock/recompute", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({code:snapshot.data.code, research_pack_id:snapshot.research_pack_id, params})});
    if(!isCurrent()) return;
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"失败"); }
    const j = await resp.json();
    if(!isCurrent()) return;
    if(!j.valuation?.scenarios){
      throw new Error((j.valuation?.selection?.reasons || ["重新获取的数据不完整，请稍后重试"]).join("；") + "；已保留上次估值");
    }
    CURRENT.data = j.data;
    CURRENT.research_pack_id = j.research_pack_id;
    CURRENT.valuation = j.valuation;
    CURRENT.mfi=j.mfi;renderFragility(CURRENT);
    clearDependentResults();
    for(const key of ['decision_map','survival_timeline','learning','prefailure']) delete CURRENT[key];
    renderDecisionMap(CURRENT); renderSurvival(CURRENT); renderLearning(CURRENT); renderDebate(CURRENT);
    // Old prose must not be exported under the recomputed input snapshot.
    delete CURRENT.research_report;
    delete CURRENT.industry_valuation;
    delete CURRENT.idos_report;
    CURRENT.research_report_error = '估值参数已修改，原报告已失效。请到研究与升级中心按当前输入重新生成证据报告。';
    window.IDOSReportRoute?.clear(CURRENT.research_report_error);
    el('reportSrc').textContent = '待重新生成';
    renderValuation(CURRENT);
    el("recomputeResult").innerHTML = "<span class='msg ok'>✓ 已按新参数重算估值与分布图</span>";
  }catch(e){ if(!isCurrent()) return; el("recomputeResult").innerHTML = `<span class='msg err'>${escapeHtml(e.message)}</span>`; }
}
function resetParams(){ if(CURRENT){ renderValuation(CURRENT); el("recomputeResult").innerHTML=""; } }

/* ---------------- 压力测试与生存 ---------------- */
function renderDecisionMap(r){
  const m=r.decision_map;
  const comparison=priceComparison(r);
  if(!m||!m.available||!comparison.comparable){
    el("decisionSection").classList.remove("hidden");
    const note=document.createElement('p');note.className='card msg';
    note.textContent=m?.reason||(!comparison.comparable?comparison.reason:'当前快照尚无决策区间，请重新分析后查看。');
    el('decisionMap').replaceChildren(note);return;
  }
  el("decisionSection").classList.remove("hidden");
  const zc=m.zone==='green'?'opt':m.zone==='red'?'pes':'neu';
  el("decisionMap").innerHTML=`
    <div class="card">
      <div class="decision-banner ${zc}">${escapeHtml(m.zone_cn)}　|　${escapeHtml(m.action)}</div>
      <div class="grid cols-3" style="margin-top:12px">
        <div class="scenario-card pes"><div class="name">模拟 P10</div><div class="price">${fmt(m.buy_line)}</div><div class="name">${escapeHtml(comparison.currency)} · 非独立情景预测</div></div>
        <div class="scenario-card neu"><div class="name">当前价</div><div class="price">${fmt(r.data.price)}</div><div class="name">${escapeHtml(r.data.currency||'')}</div></div>
        <div class="scenario-card opt"><div class="name">模拟 P90</div><div class="price">${fmt(m.sell_line)}</div><div class="name">${escapeHtml(comparison.currency)} · 非独立情景预测</div></div>
      </div>
      <p class="msg">仓位：<b>${m.suggested_position_pct==null?"待填写下方凯利假设":fmt(m.suggested_position_pct,2)+"%（未校准情景）"}</b>　再平衡：${escapeHtml(m.rebalance_rule)}</p>
    </div>`;
}

function renderSurvival(r){
  syncStressControls(r.valuation?.model);
  const s=r.survival_timeline;
  if(!s||!s.available){ el("survivalSection").classList.add("hidden"); el("survival").innerHTML=""; return; }
  el("survivalSection").classList.remove("hidden");
  const tl=(s.timeline||[]).map(t=>`
    <tr><td>第 ${escapeHtml(t.month)} 月</td><td>${escapeHtml(t.trigger)}</td><td>${escapeHtml(t.chain)}</td><td>${escapeHtml(t.valuation_effect)}</td><td>${escapeHtml(t.cumulative_drop_pct)}% / ${fmt(t.projected_value)}</td></tr>`).join("");
  const cb=(s.circuit_breakers||[]).map(c=>`<li class="vwarn">${escapeHtml(c)}</li>`).join("");
  el("survival").innerHTML=`
    <div class="card">
      <p class="msg">${escapeHtml(s.summary)}　${s.base_kind==='quote'?'基线现价':'基线估值'} ${fmt(s.base_value)} ${escapeHtml(s.currency||r.valuation?.currency||'币种待核验')}</p>
      <table class="mini-table"><thead><tr><th>时间</th><th>触发</th><th>连锁反应</th><th>估值影响</th><th>累计下修 / 测算价</th></tr></thead><tbody>${tl}</tbody></table>
      <p class="msg warn"><b>研究复核条件：</b></p>
      <ul class="vlog-list">${cb}</ul>
    </div>`;
}

function curCode(){ return CURRENT? CURRENT.data.code : ""; }
function syncVal(id, vid){ el(vid).textContent = el(id).value; const toggle=el(id+'Override');if(toggle)toggle.checked=true; }

function invalidateStress(){
  STRESS_REQUEST++;
  el('stressResult').textContent='压力参数已改变，旧结果已清除，请重新运行压力重算。';
}

function syncStressControls(model){
  const support={sGrowth:['DCF','DDM'],sWacc:['DCF','DDM','路径DCF','PB-ROE','RIM'],sTerminal:['DCF','DDM','路径DCF','PB-ROE','RIM'],sFcf:['DCF','路径DCF'],sDps:['DDM'],sMultiple:['PE','PS','PB','PEG','EV/EBITDA']};
  for(const [id,models] of Object.entries(support)){
    const input=el(id);if(!input)continue;
    const enabled=models.includes(model);input.disabled=!enabled;
    const toggle=el(id+'Override');if(toggle){toggle.disabled=!enabled;if(!enabled)toggle.checked=false;}
    const label=input.closest?.('label');if(label)label.hidden=!enabled;
    if(!enabled){input.value=['sFcf','sDps','sMultiple'].includes(id)?'1':'0';if(el(id+'V'))el(id+'V').textContent=input.value;}
  }
}

async function runStress(){
  const code=curCode(); if(!code){ toast("请先分析一只股票"); return; }
  const context=analysisContext(), requestId=++STRESS_REQUEST;
  const isCurrent=()=>context.isCurrent() && requestId===STRESS_REQUEST;
  const valuation=context.result.valuation||{};
  if(!valuation.scenarios || valuation.model==='NONE'){
    el('stressResult').textContent='基准估值不可用：'+(valuation.selection?.reasons||['请先完成有效估值']).join('；');return;
  }
  const fd=new FormData(); fd.append("code",code);
  if(!context.result.research_pack_id){el('stressResult').textContent='当前结果缺少数据快照，请重新分析后再运行压力测试。';return;}
  fd.append('research_pack_id',context.result.research_pack_id);
  fd.append('industry_params',JSON.stringify({assumptions:valuation.assumptions||{},channel:valuation.channel||{}}));
  fd.append('valuation_model',valuation.model||'NONE');
  for(const key of ['runs','seed','dispersion']){
    if(valuation.simulation?.[key]!=null) fd.append(key==='runs'?'mc_runs':key,valuation.simulation[key]);
  }
  for(const [id,key] of [['sGrowth','growth'],['sWacc','wacc'],['sTerminal','terminal']]){
    if(!el(id).disabled && el(id+'Override')?.checked)fd.append(key,parseFloat(el(id).value));
  }
  const f=parseFloat(el("sFcf").value); if(f!==1) fd.append("fcf_mult",f);
  const d=parseFloat(el("sDps").value); if(d!==1) fd.append("dps_mult",d);
  const multiple=parseFloat(el('sMultiple')?.value??'1'); if(multiple!==1)fd.append('multiple_mult',multiple);
  el("stressResult").innerHTML='<p class="loading">重算中…</p>';
  try{
    const resp=await fetch(API+"/api/stock/stress",{method:"POST",body:fd});
    if(!isCurrent()) return;
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"失败"); }
    const result=await resp.json();
    if(isCurrent()) renderStressResult(result);
  }catch(e){ if(isCurrent()) el("stressResult").textContent='压力测试未完成：'+e.message; }
}
function renderStressResult(j){
  if(j.available===false || !j.stressed_scenarios){
    el('stressResult').textContent=j.reason||(j.stressed?.selection?.reasons||[]).join('；')||'当前模型无法完成压力计算，请检查数据与参数。';return;
  }
  const bs=j.baseline_scenarios||{}, ss=j.stressed_scenarios||{}, d=j.delta||{};
  const changed=(j.changed_inputs||[]).join("；")||"无（沿用模型）";
  el("stressResult").innerHTML=`
    <p class="msg">${escapeHtml(CURRENT?.data?.name||'')} ${escapeHtml(CURRENT?.data?.code||'')} · ${escapeHtml(j.model||CURRENT?.valuation?.model||'')} · ${escapeHtml(j.currency||CURRENT?.valuation?.currency||'币种待核验')}/股</p>
    <div class="grid cols-3">
      <div class="scenario-card opt"><div class="name">基线 P90</div><div class="price">${fmt(bs.optimistic_p90)}</div></div>
      <div class="scenario-card neu"><div class="name">基线 P50</div><div class="price">${fmt(bs.neutral_p50)}</div></div>
      <div class="scenario-card pes"><div class="name">基线 P10</div><div class="price">${fmt(bs.pessimistic_p10)}</div></div>
    </div>
    <div class="grid cols-3" style="margin-top:12px">
      <div class="scenario-card opt"><div class="name">压力 P90</div><div class="price">${fmt(ss.optimistic_p90)}</div><div class="name">较基线 ${d.p90_delta_pct!=null?fmt(d.p90_delta_pct,2)+'%':'—'}</div></div>
      <div class="scenario-card neu"><div class="name">压力 P50</div><div class="price">${fmt(ss.neutral_p50)}</div><div class="name">较基线 ${d.p50_delta_pct!=null?fmt(d.p50_delta_pct,2)+'%':'—'}</div></div>
      <div class="scenario-card pes"><div class="name">压力 P10</div><div class="price">${fmt(ss.pessimistic_p10)}</div><div class="name">较基线 ${d.p10_delta_pct!=null?fmt(d.p10_delta_pct,2)+'%':'—'}</div></div>
    </div>
    <p class="msg">已调整输入：${escapeHtml(changed)}</p>`;
}
function resetStress(){
  STRESS_REQUEST++;
  for(const id of ['sGrowth','sWacc','sTerminal'])if(el(id+'Override'))el(id+'Override').checked=false;
  el("sGrowth").value=0; el("sGrowthV").textContent="0";
  el("sWacc").value=0; el("sWaccV").textContent="0";
  el("sTerminal").value=0; el("sTerminalV").textContent="0";
  el("sFcf").value=1; el("sFcfV").textContent="1.0";
  el("sDps").value=1; el("sDpsV").textContent="1.0";
  if(el('sMultiple')){el('sMultiple').value=1;el('sMultipleV').textContent='1.0';}
  el("stressResult").textContent="当前快照尚未运行压力测试。";
}

/* ---------------- 历史回测（美股/港股） ---------------- */
let BACKTEST_REQUEST = 0;
async function runBacktest(){
  const code=curCode(); if(!code){ toast("请先分析一只股票"); return; }
  const snapshot=CURRENT, requestId=++BACKTEST_REQUEST, selector=el('btModel');
  const selectedModel=selector?.value||'';
  const isCurrent=()=>CURRENT===snapshot&&requestId===BACKTEST_REQUEST;
  goStep(1);
  el('backtestCard').style.display='';
  el('backtestCard').scrollIntoView({behavior:'smooth',block:'start'});
  const mkt = CURRENT && CURRENT.data && CURRENT.data.market;
  if(mkt && mkt!=='US' && mkt!=='HK'){ toast("历史回测当前支持美股与港股（A股建设中）"); return; }
  el("backtestResult").textContent=mkt==='US'?'正在读取原申报年度资料并重建 DCF；交易收益单独检查数据条件…':'正在读取历史财报并检查回测条件…';
  const btn=el("btRunBtn"); if(btn){ btn.disabled=true; } if(selector)selector.disabled=true;
  try{
    const resp=await fetch(API+"/api/stock/backtest",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({code:code, years:8, margin:0.15, model:selectedModel||(mkt==='US'?'DCF':'DDM')})});
    if(!isCurrent())return;
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"回测失败"); }
    const result=await resp.json();if(isCurrent())renderBacktest(result);
  }catch(e){ if(isCurrent())el("backtestResult").textContent='未完成：'+e.message; }
  finally{ if(requestId===BACKTEST_REQUEST){ if(btn)btn.disabled=false; if(selector)selector.disabled=false; } }
}
function renderBacktest(j){
  if(j.status==='historical_reconstruction'&&j.reconstruction_model==='DCF'){
    if(j.market==='HK'){window.renderHkDcfHistory(el('backtestResult'),j);return;}
    window.renderDcfHistory(el('backtestResult'),j);return;
  }
  if(j.status==='historical_reconstruction'){
    window.renderHkHistory(el('backtestResult'),j);return;
  }
  if(j.error){
    el('backtestResult').replaceChildren();
    const message=document.createElement('p');message.textContent=j.error;el('backtestResult').append(message);
    for(const row of j.skipped_years||[]){const p=document.createElement('p');p.textContent=`${row.year??'年份未提供'}：${(row.missing||[]).join('；')}`;el('backtestResult').append(p);}
    return;
  }
  const m=j.metrics||{}, meta=j.meta||{}, cur=j.currency||"USD";
  const cagrS=m.cagr_strategy!=null? (m.cagr_strategy*100).toFixed(1)+"%":"—";
  const cagrB=m.cagr_buyhold!=null? (m.cagr_buyhold*100).toFixed(1)+"%":"—";
  const ddS=m.max_dd_strategy!=null? (m.max_dd_strategy*100).toFixed(1)+"%":"—";
  const ddB=m.max_dd_buyhold!=null? (m.max_dd_buyhold*100).toFixed(1)+"%":"—";
  const fwdU=m.fwd_return_mean_undervalued!=null? (m.fwd_return_mean_undervalued*100).toFixed(1)+"%":"—";
  const cards=`
    <div class="kpis" style="margin-top:12px">
      <div class="kpi"><div class="label">方向命中率</div><div class="val">${m.hit_rate!=null? (m.hit_rate*100).toFixed(0)+"%":"—"}</div><div class="sub">${m.n_eval||0} 个可评时点 · 持有期 ${m.horizon_months||12} 个月</div></div>
      <div class="kpi"><div class="label">年化超额收益</div><div class="val">${m.excess_cagr!=null? (m.excess_cagr*100).toFixed(1)+"%":"—"}</div><div class="sub">策略 ${cagrS} / 买入持有 ${cagrB}</div></div>
      <div class="kpi"><div class="label">夏普比率</div><div class="val">${fmt(m.sharpe_strategy,2)}</div><div class="sub">买入持有 ${fmt(m.sharpe_buyhold,2)}</div></div>
      <div class="kpi"><div class="label">最大回撤</div><div class="val">${ddS}</div><div class="sub">买入持有 ${ddB}</div></div>
      <div class="kpi"><div class="label">低估信号</div><div class="val">${m.n_undervalued||0} 次</div><div class="sub">信号后 12 个月均值 ${fwdU}</div></div>
    </div>`;
  const rows=(j.table||[]).map(t=>{
    const ucol = t.upside==null? "—" : `<span style="color:${t.upside>=0?'#4169d8':'#8b78b9'};font-weight:600">${(t.upside*100).toFixed(1)}%</span>`;
    return `<tr><td>${t.year}</td><td>${t.report||''}</td><td>${t.date||''}</td><td>${t.model||''}</td><td>${fmt(t.price)}</td><td>${fmt(t.p50)}</td><td>${ucol}</td><td>${fmt(t.eps,2)}</td><td>${fmt(t.roe,1)}%</td></tr>`;
  }).join("");
  el("backtestResult").innerHTML=`
    ${cards}
    <div id="btChart" style="width:100%;height:380px;margin-top:8px"></div>
    <p class="msg">方法：${meta.method||''}　<br>数据源：${meta.data_source||''}　FCF 现金转化率：${fmt(j.fcf_conversion,2)}</p>
    <table class="mini-table"><thead><tr><th>财年</th><th>报告期</th><th>可知时点</th><th>模型</th><th>当时价</th><th>模型P50</th><th>上行空间</th><th>EPS(前复权)</th><th>ROE</th></tr></thead><tbody>${rows}</tbody></table>
    <p class="msg warn">${meta.disclaimer||''}</p>`;
  drawBtChart(j, cur);
}
function drawBtChart(j, cur){
  const dom=el("btChart"); if(!dom) return;
  if(BT_CHART){ BT_CHART.dispose(); BT_CHART=null; }
  BT_CHART=echarts.init(dom,"idos-fresh",{renderer:"svg"});
  const tl=j.timeline||{};
  const dates=tl.dates||[], prices=tl.price||[];
  const pts=(j.model_points||[]).filter(p=>p.p50 && p.date);
  const option={
    grid:{left:60, right:30, top:38, bottom:55},
    tooltip:{trigger:"axis"},
    legend:{data:["真实股价(前复权)","模型 P50"], top:4},
    xAxis:{type:"category", data:dates, axisLabel:{fontSize:11}},
    yAxis:{type:"value", name:cur, scale:true, axisLabel:{fontSize:11}, splitLine:{lineStyle:{color:"#e2e8f0"}}},
    dataZoom:[{type:"inside"},{type:"slider", bottom:8}],
    series:[
      {name:"真实股价(前复权)", type:"line", data:prices, showSymbol:false,
       lineStyle:{width:2, color:"#2563eb"}, itemStyle:{color:"#2563eb"}},
      {name:"模型 P50", type:"scatter", symbolSize:10,
       data:pts.map(p=>({value:[p.date, p.p50], year:p.year})),
       itemStyle:{color:"#4169d8"},
       label:{show:true, formatter:p=>p.data.year, position:"top", fontSize:10, color:"#4169d8"}}
    ]
  };
  BT_CHART.setOption(option);
}
async function runShock(){
  const code=curCode(); if(!code){ toast("请先分析一只股票"); return; }
  const context=analysisContext(), requestId=++SHOCK_REQUEST;
  const isCurrent=()=>context.isCurrent() && requestId===SHOCK_REQUEST;
  const fd=new FormData(); fd.append("code",code);
  if(!context.result.research_pack_id){el('shockResult').textContent='当前结果缺少数据快照，请重新分析。';return;}
  fd.append('research_pack_id',context.result.research_pack_id);
  fd.append("military",parseInt(el("kMilitary").value,10));
  fd.append("climate",parseInt(el("kClimate").value,10));
  fd.append("economy",parseInt(el("kEconomy").value,10));
  el("shockResult").innerHTML='<p class="loading">推演中…</p>';
  try{
    const resp=await fetch(API+"/api/stock/shock",{method:"POST",body:fd});
    if(!isCurrent()) return;
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"失败"); }
    const j=await resp.json();
    if(!isCurrent()) return;
    const rows=(j.rows||[]).map(r=>`<tr><td>${escapeHtml(r.label)}</td><td>L${r.level}</td><td>-${r.discount_pct}%</td><td>${escapeHtml(r.hedge)}</td></tr>`).join("");
    const hedges=(j.hedge_suggestions||[]).map(h=>`<span class="chip">${escapeHtml(h)}</span>`).join("")||"—";
    el("shockResult").innerHTML=`
      <p class="msg">${escapeHtml(j.method_note||'固定权重教学示例，未经校准。')}</p>
      <p class="msg">${escapeHtml(j.alert_msg||'')}</p>
      <table class="mini-table"><thead><tr><th>冲击因子</th><th>强度</th><th>教学折扣</th><th>待核验敞口</th></tr></thead><tbody>${rows}</tbody></table>
      <div class="grid cols-2" style="margin-top:10px">
        <div class="scenario-card ${j.red_alert?'pes':'neu'}"><div class="name">合计教学折扣</div><div class="price">-${j.total_discount_pct}%</div></div>
        <div class="scenario-card pes"><div class="name">教学折扣后金额</div><div class="price">${fmt(j.stressed_price)} ${escapeHtml(j.currency||'币种待核验')}</div></div>
      </div>
      <p class="msg">基线报价 ${fmt(j.base_price)} ${escapeHtml(j.currency||'')} · ${escapeHtml(j.as_of||'报价日期未提供')}；沿用当前分析快照。</p>
      <p class="msg">研究核验项：${hedges}</p>`;
  }catch(e){ if(isCurrent()) el("shockResult").textContent='冲击推演未完成：'+e.message; }
}
function resetShock(){
  SHOCK_REQUEST++;
  ["kMilitary","kClimate","kEconomy"].forEach(id=>{ el(id).value=0; el(id+"V").textContent="0"; });
  el("shockResult").textContent="当前快照尚未运行冲击推演。";
}

/* ---------------- 行业认知 ---------------- */
function renderIndustry(r){
  const I = r.industry;
  if(!I){ el("indSecSection")?.classList.add("hidden"); el("industry").innerHTML=""; return; }
  let bandNote=I.band_note||'';
  const fx=r.valuation?.fx_conversion;
  if(!Object.prototype.hasOwnProperty.call(I,'fx_conversion')&&r.data?.market==='HK'&&fx?.status==='converted'&&fx.from_currency===r.data.financial_currency&&r.valuation.currency==='HKD'){
    bandNote=valuationCurrencyNote(r.valuation,r.data.financial_currency)+' 行业卡片来自旧页面结果；按当前快照重算后更新行业PE。';
  }
  el("indSecSection")?.classList.remove("hidden");
  const drivers = (I.key_drivers||[]).map(d=>`<span class="chip">${d}</span>`).join("");
  const cycle = (I.cycle_indicators||[]).map(d=>`<span class="chip">${d}</span>`).join("");
  const flags = (I.red_flags||[]).map(f=>`<li class="vwarn">${f}</li>`).join("") || '<li class="vok">未触发明显红旗</li>';
  const reps = (I.representative||[]).join("、") || "—";
  const PA = I.product_analysis;
  let paHtml = "";
  if(PA){
    const rows = [
      ["🎯 核心 IP / 产品矩阵", PA.core_ips],
      ["⏳ 生命周期与验证信号", PA.ip_lifecycle],
      ["🌏 第二增长曲线（海外）", PA.overseas],
      ["🔍 待交叉验证", PA.data_verification],
    ].filter(x=>x[1]);
    paHtml = `<div class="card" style="margin-top:12px;border-left:3px solid var(--accent,#2f6fed)">
      <h3>产品与核心 IP 分析</h3>
      <table class="tbl"><tbody>${rows.map(r2=>`<tr><th style="width:150px;text-align:left;vertical-align:top">${r2[0]}</th><td style="text-align:left">${r2[1]}</td></tr>`).join("")}</tbody></table>
      <p class="msg">以上为行业知识库框架性判断，标注「待交叉验证」的项未接入实时销量/门店/研报数据，请以年报分部收入与券商研报（慧博/同花顺/Wind）核对后再赋予权重。</p>
    </div>`;
  }
  el("industry").innerHTML = `
    <div class="card">
      <h3>行业锚：${I.industry} <span class="tag">${I.sector_text||'—'}</span></h3>
      <div class="grid cols-3">
        <div class="scenario-card neu"><div class="name">PE 框架假设带（非行业统计）</div><div class="price" style="font-size:16px">${I.pe_band?I.pe_band.join(' ~ '):'—'}</div><div class="name">当前 PE ${I.current_pe!=null?I.current_pe:'—'}</div></div>
        <div class="scenario-card neu"><div class="name">PB 框架假设带（非行业统计）</div><div class="price" style="font-size:16px">${I.pb_band?I.pb_band.join(' ~ '):'—'}</div><div class="name">PS ${I.ps_band?I.ps_band.join(' ~ '):'—'}</div></div>
        <div class="scenario-card neu"><div class="name">估值带定位</div><div class="price" style="font-size:13px">${escapeHtml(bandNote||'—')}</div></div>
      </div>
      ${I.current_pe_basis?`<p class="msg">PE口径：${escapeHtml(I.current_pe_basis)}</p>`:''}
      <div class="grid cols-2" style="margin-top:12px">
        <div><div class="sub-h">关键驱动</div><div class="chips">${drivers}</div>
        <div class="sub-h" style="margin-top:8px">周期先行指标</div><div class="chips">${cycle}</div></div>
        <div><div class="sub-h">🚩 红旗扫描</div><ul class="vlog-list">${flags}</ul></div>
      </div>
      ${I.sector_note?`<p class="msg">⚠️ 分类修正：${I.sector_note}${I.sector_original?`（原 GICS 分类：${I.sector_original}）`:''}</p>`:''}
      ${paHtml}
      <p class="msg">代表标的：${reps}　<button class="btn sm" onclick="startQuiz()">📝 行业认知护照测试</button></p>
    </div>`;
}

function startQuiz(){
  const q = CURRENT && CURRENT.industry_quiz;
  if(!q || !q.questions || !q.questions.length){ toast("暂无可用的认知测试"); return; }
  el("quizIndustry").textContent = q.industry||"";
  let html="";
  q.questions.forEach((item,idx)=>{
    const opts = item.options.map((o,oi)=>`<label class="quiz-opt"><input type="radio" name="q${escapeHtml(item.id)}" value="${oi}"/> ${escapeHtml(o)}</label>`).join("");
    html+=`<div class="quiz-q"><div class="q-text">${idx+1}. ${escapeHtml(item.q)} <span class="tag" style="font-size:10px">${escapeHtml(item.dim)}</span></div><div class="quiz-opts">${opts}</div></div>`;
  });
  el("quizBody").innerHTML=html;
  el("quizResult").innerHTML="";
  el("quizPanel").style.display="block";
  el("quizPanel").scrollIntoView({behavior:"smooth", block:"start"});
}
function closeQuiz(){ el("quizPanel").style.display="none"; }
async function gradeQuiz(){
  const q = CURRENT && CURRENT.industry_quiz;
  if(!q) return;
  const answers={};
  q.questions.forEach(item=>{
    const sel=document.querySelector(`input[name="q${item.id}"]:checked`);
    if(sel) answers[item.id]=parseInt(sel.value,10);
  });
  try{
    const resp=await fetch(API+"/api/industry/grade",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({sector:q.industry,answers})});
    if(!resp.ok) throw new Error("评分失败");
    const g=await resp.json();
    const radar=g.radar||{};
    const radarHtml=Object.keys(radar).map(d=>`<span class="chip">${escapeHtml(d)} ${Number(radar[d]||0).toFixed(0)}%</span>`).join("");
    el("quizResult").innerHTML=`<div class="quiz-grade ${g.blocked_below_60?'grade-block':'grade-pass'}">
      <div class="price" style="font-size:20px">准确度 ${escapeHtml(g.accuracy_pct)}%　能力圈评分 ${escapeHtml(g.ability_circle_score)}/10</div>
      <p>弱项维度：${g.weak_dims&&g.weak_dims.length?g.weak_dims.map(escapeHtml).join('、'):'无'}　测验分数不能直接推导仓位</p>
      <p>维度雷达：${radarHtml}</p>
      <p>${escapeHtml(g.note||'')}</p>
      ${g.blocked_below_60?'<p class="msg err">⛔ 能力圈拦截：分数低于 60，建议先补课再深入该行业。</p>':''}
    </div>`;
  }catch(e){ el("quizResult").innerHTML=`<p class='msg err'>错误：${escapeHtml(e.message)}</p>`; }
}

/* ---------------- ⑩ 数据记录中心 ---------------- */
// Form ownership follows the displayed company, never the pending search query.
const DATA_ENTRY_FIELDS={note:['dhTitle','dhContent','dhDate','dhSource','dhUrl'],metric:['dhMetric','dhValue','dhUnit','dhMDate']};
const DATA_ENTRY_DRAFTS=new Map(),DATA_ENTRY_STORAGE_FAILED=new Set();
let DATA_ENTRY_SCOPE=null;
function dataEntryScope(){
  const data=CURRENT?.data,code=String(data?.code||'').trim().toUpperCase();
  return code?JSON.stringify([String(data.market||''),code]):null;
}
function dataEntryValues(kind){return Object.fromEntries((kind?DATA_ENTRY_FIELDS[kind]:Object.values(DATA_ENTRY_FIELDS).flat()).map(id=>[id,String(el(id)?.value??'')]));}
function dataEntryStorageKey(scope){return 'idos-data-entry-draft-v1/'+encodeURIComponent(scope);}
function persistDataEntryDraft(scope,values){
  DATA_ENTRY_DRAFTS.set(scope,{...values});
  try{sessionStorage.setItem(dataEntryStorageKey(scope),JSON.stringify({version:1,scope,fields:values}));DATA_ENTRY_STORAGE_FAILED.delete(scope);}
  catch(_){DATA_ENTRY_STORAGE_FAILED.add(scope);}
}
function readDataEntryDraft(scope){
  if(DATA_ENTRY_DRAFTS.has(scope))return {...DATA_ENTRY_DRAFTS.get(scope)};
  const empty=Object.fromEntries(Object.values(DATA_ENTRY_FIELDS).flat().map(id=>[id,'']));
  try{
    const raw=sessionStorage.getItem(dataEntryStorageKey(scope));
    if(raw){
      const saved=JSON.parse(raw);
      if(saved?.version!==1||saved.scope!==scope||!saved.fields||!Object.keys(empty).every(id=>typeof saved.fields[id]==='string'))throw Error('草稿格式不兼容');
      for(const id of Object.keys(empty))empty[id]=saved.fields[id];
    }
  }catch(_){DATA_ENTRY_STORAGE_FAILED.add(scope);}
  DATA_ENTRY_DRAFTS.set(scope,empty);return {...empty};
}
function dataEntryDraftStatus(){
  const data=CURRENT?.data;
  const text=DATA_ENTRY_SCOPE&&data?'当前录入归属：'+(data.name||data.code)+'（'+data.code+'）。观察和指标草稿按公司、市场隔离，未保存不入库，内容未核验。'+
    (DATA_ENTRY_STORAGE_FAILED.has(DATA_ENTRY_SCOPE)?' 无法在本标签页暂存；切换公司的当前页草稿仍保留，离页或刷新前请先复制。':' 草稿已在本标签页暂存。'):'请先分析公司，再填写和保存观察或指标。';
  for(const id of ['dhDraftStatus','dhMetricDraftStatus']){const target=el(id);if(target&&target.textContent!==text)target.textContent=text;}
}
function rememberDataEntryDraft(){if(DATA_ENTRY_SCOPE){persistDataEntryDraft(DATA_ENTRY_SCOPE,dataEntryValues());dataEntryDraftStatus();}}
function applyDataEntryDraft(values){for(const [id,value]of Object.entries(values)){if(el(id))el(id).value=value;}}
function syncDataEntryDrafts(restore=false){
  const next=dataEntryScope();
  if(next===DATA_ENTRY_SCOPE){if(restore&&next){applyDataEntryDraft(readDataEntryDraft(next));dataEntryDraftStatus();}return;}
  rememberDataEntryDraft();DATA_ENTRY_SCOPE=next;
  applyDataEntryDraft(next?readDataEntryDraft(next):Object.fromEntries(Object.keys(dataEntryValues()).map(id=>[id,''])));
  dataEntryDraftStatus();
}
function ensureDataEntryScope(){
  if(!dataEntryScope()){toast('请先分析一只股票');return false;}
  if(DATA_ENTRY_SCOPE!==dataEntryScope()){
    syncDataEntryDrafts();toast('公司已改变，已切换到该公司的草稿，请核对后再保存。');return false;
  }
  return true;
}
function clearSavedDataEntry(scope,kind,sent,clearIds){
  const active=DATA_ENTRY_SCOPE===scope&&dataEntryScope()===scope;
  if(active)rememberDataEntryDraft();
  const values=readDataEntryDraft(scope);
  // A completed A-company write may update A's draft, never B's visible form.
  // Likewise, editing a new entry while saving must not erase the new input.
  if(!DATA_ENTRY_FIELDS[kind].every(id=>values[id]===sent[id]))return;
  for(const id of clearIds)values[id]='';
  persistDataEntryDraft(scope,values);
  if(active){applyDataEntryDraft(values);dataEntryDraftStatus();}
}

const SENT_COLOR = {"正面":"#4169d8","偏正面":"#f97316","中性":"#64748b","偏负面":"#0ea5e9","负面":"#8b78b9"};
function setDhExamples(){
  const sector = (CURRENT && CURRENT.data && CURRENT.data.sector) || "";
  const map = {
    "潮玩/盲盒/Z世代": {
      title: "例：华东某门店周末排队约40分钟 / 新品上架首周动销",
      content: "例：核心 IP 搪胶产品缺货，店员称补货周期 2 周；新品专区人流相对较弱。请替换为你观察到的具体现象。",
      metric: "例：核心产品二手溢价率 / 渠道库存天数 / 门店到店转化率"
    },
    "半导体": {
      title: "例：某产线产能利用率约85% / 下游客户库存调整接近尾声",
      content: "例：成熟制程稼动率约85%，12英寸硅片库存约6周，大客户下单节奏恢复。请替换为你跟踪的具体产线/客户情况。",
      metric: "例：产能利用率 / 客户集中度 / 晶圆出货量（万片/月）"
    },
    "白酒": {
      title: "例：华东经销商中秋打款进度 / 核心产品批价周环比",
      content: "例：核心大单品批价较上月回落5%，渠道库存约1.5个月，宴席场景恢复弱于预期。请替换为你调研的经销商/终端情况。",
      metric: "例：批价溢价率 / 渠道库存月数 / 开瓶率"
    },
    "医药": {
      title: "例：核心医院处方量月度跟踪 / 医保谈判续约进展",
      content: "例：重点品种入院数量环比+8%，集采续约价格降幅约10%，门诊量恢复至去年同期95%。请替换为你的渠道/临床观察。",
      metric: "例：处方量环比 / 医院覆盖率 / 集采降价幅度"
    }
  };
  const ex = Object.entries(map).find(([k]) => sector.includes(k))?.[1] || {
    title: "例：华东某门店周末排队约40分钟 / 行业展会客流 / 供应商调研",
    content: "例：核心产品缺货，店员称补货周期2周；竞品专区人流相对较弱。请替换为你观察到的具体行业/公司现象。",
    metric: "例：产品二手溢价率 / 渠道库存天数 / 客户集中度 / 产能利用率"
  };
  if(el("dhTitle")) el("dhTitle").placeholder = ex.title;
  if(el("dhContent")) el("dhContent").placeholder = ex.content;
  if(el("dhMetric")) el("dhMetric").placeholder = ex.metric;
}

async function loadDataHub(){
  setDhExamples();
  const context=analysisContext(), requestId=++DATA_HUB_REQUEST;
  const isCurrent=()=>context.isCurrent() && requestId===DATA_HUB_REQUEST;
  const code = curCode();
  if(!code){ el("dhList").innerHTML = "<p class='msg'>请先分析一只股票</p>"; return; }
  try{
    const kind = el("dhKind")?el("dhKind").value:"";
    const days = el("dhDays")?el("dhDays").value:180;
    const r = await fetch(`${API}/api/data/records?code=${encodeURIComponent(code)}&kind=${kind}&days=${days}`);
    if(!r.ok) throw new Error("读取失败");
    const j = await r.json();
    if(!isCurrent()) return;
    el("dhCount").textContent = `${j.count} 条`;
    renderDhList(j);
  }catch(e){ if(isCurrent()) el("dhList").textContent='读取失败：'+e.message; }
}

function externalSourceUrl(value){
  try{const url=new URL(String(value));return ['http:','https:'].includes(url.protocol)?url.href:null;}catch(_){return null;}
}

function renderDhList(j){
  const node=(tag,text,className)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);if(className)n.className=className;return n;};
  const list=el('dhList'), metrics=el('dhMetrics');
  list.replaceChildren();metrics.replaceChildren();
  const notes = j.notes||[];
  if(!notes.length){list.append(node('p','暂无记录，点上方「采集新闻/研报」拉取，或手动录入一手观察。','msg'));}
  else{
    const KIND_ICON = {news:"📰", report:"📄", manual:"✍️", metric:"📈"};
    for(const n of notes){
      const c=Object.hasOwn(SENT_COLOR,n.sentiment)?SENT_COLOR[n.sentiment]:'#64748b';
      const item=node('div',null,'dh-item');
      item.style.cssText=`border-left:3px solid ${c};padding:6px 10px;margin-bottom:8px;background:#f8fafc;border-radius:6px`;
      const title=node('div',`${Object.hasOwn(KIND_ICON,n.kind)?KIND_ICON[n.kind]:'•'} ${n.title||'(无标题)'} `);
      title.style.cssText='font-size:13px;font-weight:600';
      if(n.tag){const tag=node('span',n.tag,'tag');tag.style.fontSize='10px';title.append(tag);}
      const meta=node('div',`${n.date||''}　来源：${n.source||'—'}　来源类型：${n.credibility??'—'}　情绪：`);
      meta.style.cssText='font-size:11px;color:#64748b;margin-top:2px';
      const sentiment=node('b',n.sentiment||'中性');sentiment.style.color=c;meta.append(sentiment);
      const url=externalSourceUrl(n.url);
      if(url){const link=node('a',' 原文 ↗');link.href=url;link.target='_blank';link.rel='noopener noreferrer';meta.append(link);}
      item.append(title,meta);
      if(n.content){const text=String(n.content);const content=node('div',text.slice(0,160)+(text.length>160?'…':''));content.style.cssText='font-size:12px;color:#475569;margin-top:4px';item.append(content);}
      list.append(item);
    }
  }
  const mets = j.metrics||[];
  if(mets.length){
    const byM=new Map();
    for(const m of mets){const key=String(m.metric??'未命名指标');if(!byM.has(key))byM.set(key,[]);byM.get(key).push(m);}
    for(const [key,values] of byM){
      const row=node('div');row.style.marginBottom='6px';row.append(node('b',key));
      const chips=node('div',null,'chips');chips.style.marginTop='3px';
      values.slice().sort((a,b)=>String(a.date||'').localeCompare(String(b.date||''))).forEach((m,i)=>{
        if(i)chips.append(document.createTextNode(' → '));
        chips.append(node('span',`${String(m.date||'').slice(5)} ${m.value??'—'}${m.unit||''}`,'chip'));
      });
      row.append(chips);metrics.append(row);
    }
  }
}

async function collectData(){
  const code = curCode();
  if(!code){ toast("请先分析一只股票"); return; }
  const context=analysisContext(), requestId=++DATA_COLLECT_REQUEST;
  const isCurrent=()=>context.isCurrent() && requestId===DATA_COLLECT_REQUEST;
  const btn = el("dhCollectBtn"); if(btn){ btn.disabled=true; btn.textContent="采集中…"; }
  el("dhStatus").innerHTML = "<p class='loading'>正在抓取东方财富新闻与研报…</p>";
  try{
    const r = await fetch(API+"/api/data/collect", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({code:code, market:(CURRENT&&CURRENT.data&&CURRENT.data.market)||"",
                            name:(CURRENT&&CURRENT.data&&CURRENT.data.name)||""})
    });
    const j = await r.json();
    if(!isCurrent()) return;
    if(!r.ok||j.detail) throw new Error(j.detail||'采集失败');
    el("dhStatus").textContent = `✓ 抓取 ${j.fetched} 条，新增入库 ${j.inserted} 条（重复自动跳过）${j.message?"　"+j.message:""}`;
    loadDataHub();
  }catch(e){ if(isCurrent()) el("dhStatus").textContent = '✗ '+e.message; }
  finally{ if(btn&&isCurrent()){ btn.disabled=false; btn.textContent="📥 采集新闻/研报"; } }
}

async function addDataNote(){
  if(!ensureDataEntryScope())return;
  rememberDataEntryDraft();const scope=DATA_ENTRY_SCOPE,sent=dataEntryValues('note');
  const code = curCode();
  const title = el("dhTitle").value.trim(), content = el("dhContent").value.trim();
  if(!code){ toast("请先分析一只股票"); return; }
  if(!title && !content){ toast("请填写标题或内容"); return; }
  const context=analysisContext(), requestId=++DATA_NOTE_REQUEST;
  const isCurrent=()=>context.isCurrent() && requestId===DATA_NOTE_REQUEST;
  try{
    const r = await fetch(API+"/api/data/note", {method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({code:code, title:title, content:content, date:el("dhDate").value,
                           source:el("dhSource").value.trim(), url:el("dhUrl").value.trim()})});
    const j = await r.json();
    if(!r.ok||j.detail) throw new Error(j.detail||'保存失败');
    clearSavedDataEntry(scope,'note',sent,['dhTitle','dhContent','dhUrl']);
    if(!isCurrent()) return;
    toast("已存入证据库（情绪：" + (j.sentiment||"中性") + "）");
    loadDataHub();
  }catch(e){ if(isCurrent()) toast("保存失败："+e.message); }
}

async function addDataMetric(){
  if(!ensureDataEntryScope())return;
  rememberDataEntryDraft();const scope=DATA_ENTRY_SCOPE,sent=dataEntryValues('metric');
  const code = curCode();
  const metric = el("dhMetric").value.trim(), value = el("dhValue").value;
  if(!code){ toast("请先分析一只股票"); return; }
  if(!metric || value===""){ toast("请填写指标名与数值"); return; }
  const context=analysisContext(), requestId=++DATA_METRIC_REQUEST;
  const isCurrent=()=>context.isCurrent() && requestId===DATA_METRIC_REQUEST;
  try{
    const r = await fetch(API+"/api/data/metric", {method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({code:code, metric:metric, value:parseFloat(value),
                           unit:el("dhUnit").value.trim(), date:el("dhMDate").value})});
    const j = await r.json();
    if(!r.ok||j.detail) throw new Error(j.detail||'保存失败');
    clearSavedDataEntry(scope,'metric',sent,['dhValue','dhMetric']);
    if(!isCurrent()) return;
    toast("已记录指标");
    loadDataHub();
  }catch(e){ if(isCurrent()) toast("保存失败："+e.message); }
}

/* ---------------- 10 角辩论庭 ---------------- */
function renderDebate(r){
  const p = r.prefailure;
  const available=!!p?.roles?.length;
  for(const id of ['debateContent','debateSummary']) el(id)?.classList[available?'remove':'add']('hidden');
  el('debateState')?.classList[available?'add':'remove']('hidden');
  if(!available){
    el('debateStateText').textContent=p?'本次专家讨论未返回有效观点，可前往专家研究重试或补充材料。':'尚未运行专家讨论。快速分析只计算估值；浏览本页不会调用 AI。';
    for(const id of ['debate','arbitrator','weightedVote','prefailSrc']) el(id).textContent='';
    return;
  }
  el("prefailSrc").textContent = p.source==='deepseek'?'AI 研究观点，仍需核验':'本地框架参考，AI 讨论未完成';
  let grid="";
  (p.roles||[]).forEach(role=>{
    const sb = role.stance==='看涨'?'<span class="badge red">看涨</span>': role.stance==='看空'?'<span class="badge green">看空</span>': role.stance==='风控'?'<span class="badge gray">风控</span>':'<span class="badge gray">中性</span>';
    grid+=`<div class="role-card"><div class="role-name">${escapeHtml(role.name)}</div><div class="stance">${sb}</div><div class="arg markdown">${mdToHtml(role.argument)}</div></div>`;
  });
  el("debate").innerHTML = grid;

  const arb = p.arbitrator||{};
  const cd = arb.consensus_distribution||{};
  const bull = Math.max(0, Math.min(100, Number(cd.bullish_pct)||0));
  const bear = Math.max(0, Math.min(100, Number(cd.bearish_pct)||0));
  const diverg = (arb.key_divergences||[]).map(d=>`<li>${escapeHtml(d)}</li>`).join("") || "<li>—</li>";
  el("arbitrator").innerHTML = `
    <div class="markdown">${mdToHtml(arb.summary)}</div>
    <div class="consensus-dist">
      <div class="cd-row"><span>乐观共识 ${bull}%</span><div class="cd-bar"><div class="cd-fill bull" style="width:${bull}%"></div></div></div>
      <div class="cd-row"><span>悲观共识 ${bear}%</span><div class="cd-bar"><div class="cd-fill bear" style="width:${bear}%"></div></div></div>
    </div>
    <details><summary>核心分歧点</summary><ul class="vlog-list">${diverg}</ul></details>`;

  const wv = p.weighted_vote||{};
  const maxv = Math.max(wv.bullish||0, wv.bearish||0, wv.neutral||0, 0.1);
  el("weightedVote").innerHTML = `
    <div class="wv-row"><span class="wv-label">看涨</span><div class="wv-bar"><div class="wv-fill bull" style="width:${(wv.bullish||0)/maxv*100}%"></div></div><b>${fmt(wv.bullish,2)}</b></div>
    <div class="wv-row"><span class="wv-label">看空</span><div class="wv-bar"><div class="wv-fill bear" style="width:${(wv.bearish||0)/maxv*100}%"></div></div><b>${fmt(wv.bearish,2)}</b></div>
    <div class="wv-row"><span class="wv-label">中性/风控</span><div class="wv-bar"><div class="wv-fill neu" style="width:${(wv.neutral||0)/maxv*100}%"></div></div><b>${fmt(wv.neutral,2)}</b></div>
    <p class="msg">${escapeHtml(wv.note||'')}</p>`;
}

/* ---------------- 研究跟踪与复盘 ---------------- */
function renderLearning(r){
  const L = r.learning;
  if(!L){
    el('learning').innerHTML='<div class="card"><h3>研究复盘</h3><p class="msg">本次复盘尚未完成。估值结果仍然保留，可重新计算后重试，或进入研究复盘查看已保存记录。</p><a class="btn" href="/studio#review">查看研究复盘记录</a></div>';
    return;
  }
  el("learnSection")?.classList.remove("hidden");
  const reg = L.regime||{};
  const boost = reg.leverage_risk_boost ? ` <span class="badge red">⚠ 高杠杆风险权重上调</span>` : '';
  const strat = L.recommended_strategy;
  const stratHtml = strat ? `<div class="scenario-card neu"><div class="name">当前 Regime 推荐策略</div><div class="price" style="font-size:16px">${escapeHtml(strat.name)}</div><div class="name">人工反馈命中 ${strat.win_rate==null?"未结算":(strat.win_rate*100).toFixed(0)+"%"} · 结算 ${escapeHtml(strat.settled_count||0)} · 展示 ${escapeHtml(strat.use_count)} 次</div></div>` : `<p class="msg">无推荐策略。</p>`;
  const alerts = (L.threshold_alerts||[]).map(a=>{
    const cls = a.level==='danger'?'vwarn':a.level==='warn'?'vwarn':'vok';
    return `<li class="${cls}"><b>${escapeHtml(a.metric)}</b>：${escapeHtml(a.msg)}</li>`;
  }).join("") || '<li class="vok">当前未触发核心预警阈值。</li>';
  const strRows = (L.strategies||[]).map(s=>`<tr><td>${escapeHtml(s.name)}</td><td>${escapeHtml(s.regime_tag)}</td><td>${s.win_rate==null?"未结算":(s.win_rate*100).toFixed(0)+"%"}</td><td>${escapeHtml(s.use_count)}</td></tr>`).join("");
  const qc = L.quarterly_recompute||{};
  const diff = qc.diff;
  const diffHtml = diff ? `P50 ${fmt(diff.prev_p50)} → ${fmt(diff.cur_p50)}（${diff.p50_change_pct>0?'+':''}${escapeHtml(diff.p50_change_pct)}%）` : '首次分析，暂无历史快照可对比。';
  const fs = L.feedback_stats||{};
  el("learning").innerHTML = `
    <div class="card">
      <div class="kpis">
        <div class="kpi"><div class="label">宏观 Regime</div><div class="val" style="font-size:15px">${escapeHtml(reg.label||'—')}${boost}</div></div>
        <div class="kpi"><div class="label">Regime 风险备注</div><div class="val" style="font-size:12px;font-weight:600">${escapeHtml(reg.risk_note||'—')}</div></div>
      </div>
      <p class="msg">${stratHtml}</p>
      <div class="grid cols-2" style="margin-top:6px">
        <div><div class="sub-h">🚨 预警阈值监控</div><ul class="vlog-list">${alerts}</ul></div>
        <div><div class="sub-h">📚 策略库（按 Regime 排序）</div><table class="mini-table"><thead><tr><th>策略</th><th>适用</th><th>人工反馈命中（非投资胜率）</th><th>展示次数</th></tr></thead><tbody>${strRows||'<tr><td colspan="4">—</td></tr>'}</tbody></table></div>
      </div>
      <div class="grid cols-2" style="margin-top:12px">
        <div class="scenario-card neu"><div class="name">季度重算对比</div><div class="price" style="font-size:14px">${diffHtml}</div></div>
        <div class="scenario-card neu"><div class="name">决策反馈统计</div><div class="price" style="font-size:14px">样本 ${escapeHtml(fs.total||0)} · 标签一致率 ${fs.win_rate!=null?(fs.win_rate*100).toFixed(0)+'%':'—'} · 均收益 ${fs.avg_pnl!=null?fmt(fs.avg_pnl,1)+'%':'—'}</div></div>
      </div>
      <p class="msg">${escapeHtml(qc.note||'')}</p>
    </div>`;
}

/* ---------------- IDOS 报告 ---------------- */
function renderReportMarkdown(root,text){
  if(window.renderChatMarkdown)window.renderChatMarkdown(root,text||'');
  else root.innerHTML=mdToHtml(text||'');
}
function renderReport(r){
  DISPLAYED_REPORT=r.research_report||null;
  if(window.IDOSReportRoute) window.IDOSReportRoute.show(r);
  else el('report').textContent='报告阅读器尚未加载，请刷新新版页面。';
}

/* ---------------- 操作 ---------------- */
function validAnalysisCode(code){
  // Accept the market prefixes/suffixes and Chinese company aliases supported by the server.
  return /^(?:\d{1,6}|(?:SH|SZ|BJ)\d{6}|HK\d{1,5}|\d{6}\.(?:SH|SZ|BJ)|\d{1,5}\.HK|[A-Z]{1,5}(?:[.-][A-Z])?(?:\.?US)?|[\u3400-\u9fff·（）()A-Za-z]{2,30})$/i.test(code);
}
function previousAnalysisLabel(){
  return CURRENT?.data ? `当前仍显示 ${CURRENT.data.name||''}（${CURRENT.data.code}）的上次结果${CURRENT_DISPLAYED_AT?'，完成于 '+CURRENT_DISPLAYED_AT:''}。` : '';
}
function setAnalysisNotice(message,error=false){
  const box=el('analysisNotice'); if(!box)return;
  box.className='card'+(message?'':' hidden');
  el('analysisNoticeText').textContent=message;
  el('analysisNoticeText').className=error?'msg err':'msg';
  el('analysisRetry').classList[error?'remove':'add']('hidden');
  el('analysisPrevious').classList[CURRENT?'remove':'add']('hidden');
}
function showPreviousAnalysis(){
  (el('analysisSummary')||el('results'))?.scrollIntoView?.({behavior:'smooth',block:'start'});
}
function operationClock(target,label,isCurrent){
  const started=Date.now();let timer=null;
  const stop=()=>{if(timer!==null){clearInterval(timer);timer=null;}};
  const tick=()=>{if(!isCurrent()){stop();return;}const seconds=Math.floor((Date.now()-started)/1000);target.textContent=label+` · 已等待 ${seconds} 秒。`+(seconds>=45?'服务仍未返回，可继续等待或浏览其他内容；不要重复提交。':'');};
  tick();if(typeof setInterval==='function')timer=setInterval(tick,1000);return stop;
}
function finishAnalysisProgress(){
  if(ANALYSIS_CLOCK!==null){clearInterval(ANALYSIS_CLOCK);ANALYSIS_CLOCK=null;}
  el('analysisProgress')?.classList.add('hidden');el('loading')?.classList.add('hidden');
  if(el('analyzeBtn')){el('analyzeBtn').disabled=false;el('analyzeBtn').textContent='开始分析';}
}
function startAnalysisProgress(requestId,code,mode){
  if(ANALYSIS_CLOCK!==null){clearInterval(ANALYSIS_CLOCK);ANALYSIS_CLOCK=null;}
  const started=Date.now();
  el('analysisProgress')?.classList.remove('hidden');el('loading')?.classList.add('hidden');
  el('analysisProgressLabel').textContent=mode==='quick'?`已提交 ${code}：读取财报并计算估值，不调用 AI。`:`已提交 ${code}：读取财报、计算估值及生成研究；会使用已配置 AI。`;
  el('analysisSlow').classList.add('hidden');el('analysisPreviousWhileLoading').classList[CURRENT?'remove':'add']('hidden');
  el('analyzeBtn').disabled=true;el('analyzeBtn').textContent='分析进行中…';
  const tick=()=>{if(requestId!==ANALYZE_REQUEST)return;const seconds=Math.floor((Date.now()-started)/1000);el('analysisElapsed').textContent=`已等待 ${seconds} 秒 · 等待服务返回，暂无分阶段进度。`;if(seconds>=45)el('analysisSlow').classList.remove('hidden');};
  tick();if(typeof setInterval==='function')ANALYSIS_CLOCK=setInterval(tick,1000);
}
async function analyze(){
  const code=el("codeInput").value.trim();
  if(!validAnalysisCode(code)){ setAnalysisNotice("请输入有效的股票代码，如 600519、00700 或 AAPL。"+previousAnalysisLabel(),true); return; }
  const mode = el("modeSeg").dataset.mode || "full";
  const file=el('fileInput').files[0],pendingKey=JSON.stringify([code.toUpperCase(),mode,file?.name,file?.size,file?.lastModified]);
  if(ANALYSIS_PENDING.has(pendingKey)){setAnalysisNotice('相同分析仍在进行，请等待本次返回，避免重复生成。'+previousAnalysisLabel());return;}
  const requestId = ++ANALYZE_REQUEST;
  ANALYSIS_PENDING.set(pendingKey,requestId);
  RECOMPUTE_REQUEST++;
  MASTER_REQUEST++;
  if(EXPERT_BUSY){EXPERT_REQUEST++;EXPERT_BUSY=false;el('expLoadBtn').disabled=false;el('expLoadBtn').textContent='🧠 运行专家研究（AI）';el('expStatus').textContent='已开始新的分析，先前进行中的专家结果不会采用。';}
  if(MASTER_BUSY){MASTER_BUSY=false;el('expSingleResult').textContent='已开始新的分析，先前进行中的咨询结果不会采用。';if(EXPERT_CATALOG)renderExpertCatalog(EXPERT_CATALOG);}
  const fd=new FormData();
  fd.append("code",code); fd.append("mode",mode);
  fd.append("include_ai",String(mode==="full")); fd.append("include_prefailure",String(mode==="full"));
  try {
    const handoff=JSON.parse(sessionStorage.getItem("idos-industry-handoff")||"null");
    // Explicit analysis rereads provider data. Frozen-pack reuse belongs to the
    // editor and page restore, so an expired snapshot cannot trap this action.
    if(handoff && handoff.code===code) fd.append("industry_params",JSON.stringify({assumptions:handoff.assumptions,channel:handoff.channel}));
  } catch (_) {}
  const f=el("fileInput").files[0]; if(f){fd.append("file",f);fd.append("research_metadata",JSON.stringify({institution:el("researchInstitution")?.value||"",published_at:el("researchDate")?.value||"",source:el("researchSource")?.value||"",title:f.name}));}
  startAnalysisProgress(requestId,code,mode);
  setAnalysisNotice(`正在分析 ${code}。`+previousAnalysisLabel());
  try{
    const resp=await fetch(API+"/api/stock/analyze",{method:"POST",body:fd});
    if(requestId !== ANALYZE_REQUEST) return;
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"分析失败"); }
    const r=await resp.json();
    if(requestId !== ANALYZE_REQUEST) return;
    el("loading").classList.add("hidden");
    r.analysis_mode=mode;renderResult(r);
  }catch(e){ if(requestId !== ANALYZE_REQUEST) return; el("loading").classList.add("hidden"); setAnalysisNotice(`未能完成 ${code} 的分析：${e.message}。`+previousAnalysisLabel()+"可重试或修改代码后重新分析。",true); }
  finally{ANALYSIS_PENDING.delete(pendingKey);if(requestId===ANALYZE_REQUEST)finishAnalysisProgress();}
}

async function saveHistory(code,model,payload){
  try{ await fetch(API+"/api/stock/save",{method:"POST",headers:{"Authorization":"Bearer "+TOKEN,"Content-Type":"application/json"},body:JSON.stringify({code,model,payload})}); }catch(e){}
}

async function downloadPdf(){
  if(!CURRENT){ toast("请先完成一次分析"); return; }
  const btn=el("pdfBtn");
  const old=btn.textContent; btn.textContent="⏳ 生成中…"; btn.disabled=true;
  const selected=DISPLAYED_REPORT;
  const payload=selected?{code:selected.company?.code,version:selected.version}:CURRENT;
  const downloadCode=selected?.company?.code||CURRENT.data.code;
  try{
    const resp=await fetch(API+"/api/stock/report/pdf",{
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify(payload)
    });
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"生成失败"); }
    const blob=await resp.blob();
    const url=URL.createObjectURL(blob);
    const a=document.createElement("a");
    a.href=url; a.download=`IDOS_${downloadCode}${selected?'_'+selected.version.slice(0,12):''}.pdf`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(()=>URL.revokeObjectURL(url), 1000);
    toast("PDF 已生成并开始下载");
  }catch(e){ toast("错误："+e.message); }
  finally{ btn.textContent=old; btn.disabled=false; }
}

async function loadSamples(){
  try{
    const r=await fetch(API+"/api/samples"); const j=await r.json();
    const box=el("samples"); box.replaceChildren();
    for(const s of (j.samples||[])){
      const chip=document.createElement("span"); chip.className="sample-chip";
      chip.textContent=`${s.name||""} ${s.code||""}`.trim();
      chip.addEventListener("click",()=>{ el("codeInput").value=String(s.code||""); });
      box.append(chip);
    }
  }catch(e){}
}

/* ---------------- 认证 ---------------- */
let AUTH_PREVIOUS_FOCUS=null;
function showAuth(tab){
  if(!el("authModal").classList.contains("show"))AUTH_PREVIOUS_FOCUS=document.activeElement;
  el("authModal").classList.add("show");
  el("authTitle").textContent = tab==="login"?"登录账户":"注册账户";
  el("authTab").value=tab;
  el("authMsg").textContent="";
  el("authUser").focus();
}
function closeAuth(){
  el("authModal").classList.remove("show");
  if(AUTH_PREVIOUS_FOCUS?.isConnected)AUTH_PREVIOUS_FOCUS.focus();
  AUTH_PREVIOUS_FOCUS=null;
}
window.addEventListener('keydown',event=>{
  const modal=el('authModal');
  if(!modal?.classList.contains('show'))return;
  if(event.key==='Escape'){event.preventDefault();closeAuth();return;}
  if(event.key!=='Tab')return;
  const fields=[...modal.querySelectorAll('input:not([type=hidden]),button,select,textarea,[tabindex]')].filter(node=>!node.disabled&&node.tabIndex!==-1);
  if(!fields.length){event.preventDefault();return;}
  const first=fields[0],last=fields[fields.length-1],focused=document.activeElement;
  if(!modal.contains(focused)){event.preventDefault();(event.shiftKey?last:first).focus();}
  else if(event.shiftKey&&focused===first){event.preventDefault();last.focus();}
  else if(!event.shiftKey&&focused===last){event.preventDefault();first.focus();}
});
async function submitAuth(){
  const tab=el("authTab").value;
  const u=el("authUser").value.trim(), p=el("authPwd").value;
  if(!u||!p){ el("authMsg").className="msg err"; el("authMsg").textContent="请输入用户名与密码"; return; }
  const fd=new FormData(); fd.append("username",u); fd.append("password",p);
  try{
    const resp=await fetch(API+"/api/auth/"+encodeURIComponent(tab),{method:"POST",body:fd});
    let j={}; try{ j=await resp.json(); }catch(_){}
    if(resp.ok && j.ok){ TOKEN=j.token; localStorage.setItem("idos_token",TOKEN); el("authMsg").className="msg ok"; el("authMsg").textContent="成功！"; updateAuthUI(); setTimeout(closeAuth,600); }
    else { el("authMsg").className="msg err"; el("authMsg").textContent=j.msg||j.detail||`失败（HTTP ${resp.status}）`; }
  }catch(e){ el("authMsg").className="msg err"; el("authMsg").textContent="网络异常："+(e.message||"请稍后重试"); }
}
function logout(){ TOKEN=""; localStorage.removeItem("idos_token"); updateAuthUI(); toast("已退出"); }
function updateAuthUI(){
  const box=el("authArea");
  if(TOKEN){ box.innerHTML=`<span class="btn ghost sm" id="meBtn">我的</span><button class="btn sm" onclick="logout()">退出</button>`; }
  else { box.innerHTML=`<button class="btn ghost sm" onclick="showAuth('login')">登录</button><button class="btn primary sm" onclick="showAuth('register')">注册</button>`; }
}

/* ---------------- 支付 ---------------- */
async function showPayment(){
  el("payModal").classList.add("show");
  el("payQr").innerHTML="<p class='loading'>生成二维码中…</p>";
  try{
    const resp=await fetch(API+"/api/payment/qrcode",{headers:TOKEN?{"Authorization":"Bearer "+TOKEN}:{}});
    if(!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const j=await resp.json();
    const box=el("payQr"); box.replaceChildren();
    if(typeof j.qr_svg==="string" && /^data:image\/(svg\+xml|png|jpeg|webp);/i.test(j.qr_svg)){
      const img=document.createElement("img"); img.alt="pay qr"; img.src=j.qr_svg;
      img.style.cssText="width:220px;height:220px;border:1px solid var(--line);border-radius:10px";
      box.append(img);
    }else{
      const p=document.createElement("p"); p.className="msg"; p.textContent="二维码暂不可用"; box.append(p);
    }
    el("payNote").textContent=j.note||"";
  }catch(e){ el("payQr").innerHTML="<p class='msg err'>生成失败</p>"; }
}
function closePay(){ el("payModal").classList.remove("show"); }

/* ---------------- 专家流水线 · 6 大师 + 7 步协作 ---------------- */
async function ensureEconomy(){
  /* 专家流水线依赖宏观快照；若经济面板尚未加载，先拉轻量快照（防 GDP=0 空证据链） */
  if(window.__LAST_ECON__ && window.__LAST_ECON__.snapshot) return window.__LAST_ECON__;
  try{
    const r=await fetch(API+"/api/economy/snapshot");
    if(r.ok){
      const j=await r.json();
      if(j.snapshot){ ECON=Object.assign({clock:j.clock||[]}, j); window.__LAST_ECON__=ECON; return ECON; }
    }
  }catch(e){ console.warn("economy snapshot failed", e); }
  return window.__LAST_ECON__ || {};
}

async function ensureDataSummary(){
  /* 让产业链分析师能引用真实新闻/研报/一手观察，而不是只给框架性假设 */
  const context=analysisContext();
  try{
    const code = curCode(); if(!code) return {};
    const r = await fetch(`${API}/api/data/summary?code=${encodeURIComponent(code)}&days=180`);
    if(r.ok){
      const j = await r.json();
      if(!context.isCurrent()) return {};
      window.__LAST_DS__ = j;
      return j;
    }
  }catch(e){ console.warn("data summary failed", e); }
  return {};
}

function renderExpertCatalog(j){
  el('expCatalogRetry').classList.add('hidden');
  const masters=j.masters||[], stats=j.kb_stats||{};
  el('expKbTag').textContent=`投资方法 ${masters.length} 位 · 知识条目 ${stats.total??0} 条`;
  el('expMasters').innerHTML='<div class="debate-grid">'+masters.map(m=>`<div class="debate-card"><h4>${escapeHtml(m.emoji)} ${escapeHtml(m.name)}</h4><p class="msg">${escapeHtml(m.tagline)}</p></div>`).join('')+'</div>';
  el('expMasterBtns').replaceChildren();
  for(const m of masters){
    const button=document.createElement('button');button.className='btn sm';
    button.textContent=`${m.emoji||''} ${m.name}`;button.disabled=MASTER_BUSY;
    button.onclick=()=>runSingleMaster(m.key);el('expMasterBtns').append(button);
  }
  el('expCatalogStatus').textContent='选择一位投资方法研究者即可独立咨询；执行时会尝试调用 AI。';
}
async function loadExpertCatalog(){
  if(EXPERT_CATALOG){renderExpertCatalog(EXPERT_CATALOG);return;}
  if(EXPERT_CATALOG_PENDING)return EXPERT_CATALOG_PENDING;
  el('expCatalogStatus').textContent='正在读取投资方法清单，不调用 AI…';
  el('expCatalogRetry').classList.add('hidden');
  EXPERT_CATALOG_PENDING=(async()=>{
    try{
      const r=await fetch(API+'/api/experts/masters'), j=await r.json();
      if(!r.ok||j.error||!Array.isArray(j.masters))throw Error(j.error||j.detail||'清单读取失败');
      EXPERT_CATALOG=j;renderExpertCatalog(j);
    }catch(error){
      el('expCatalogStatus').textContent='清单加载失败：'+error.message;
      el('expCatalogRetry').classList.remove('hidden');
    }finally{EXPERT_CATALOG_PENDING=null;}
  })();
  return EXPERT_CATALOG_PENDING;
}
async function loadExperts(){
  if(!CURRENT||EXPERT_BUSY) return;
  EXPERT_BUSY=true;
  const context=analysisContext(), requestId=++EXPERT_REQUEST;
  const sizingRevision=typeof KELLY_REVISION==="undefined"?0:KELLY_REVISION;
  const isCurrent=()=>context.isCurrent() && requestId===EXPERT_REQUEST && sizingRevision===(typeof KELLY_REVISION==="undefined"?0:KELLY_REVISION);
  const btn=el("expLoadBtn");
  btn.disabled=true; btn.textContent="⏳ 研究进行中…";
  const stopClock=operationClock(el("expStatus"),"已提交专家研究，等待资料与研究服务返回",isCurrent);
  try{
    await ensureEconomy();
    if(!isCurrent()) return;
    const eco = window.__LAST_ECON__ || {};
    const dataSummary=await ensureDataSummary();
    if(!isCurrent()) return;
    const stock = {...expertStockContext(eco), data_summary:dataSummary};
    const cr = await fetch(API+"/api/experts/council", {
      method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(stock)
    });
    const cj = await cr.json();
    if(!isCurrent()) return;
    if(!cr.ok||cj.detail||cj.error) throw new Error(cj.detail||cj.error||'专家研究失败');
    EXP=cj;renderExperts(cj);
    el("expBody").style.display="";
    const hasResearch=Object.values(cj.analysts||{}).some(a=>a.evidence_chain?.length);
    el("expStatus").textContent = hasResearch ? `${cj.llm_used?'专项研究已返回':'已读取保存的专项研究，本次未调用 AI'}；推论仍须核验 · 耗时 ${cj.elapsed_ms} ms` : `尚无通过原文检查的专项论证：${cj.fallback_reason||'查看各职责的资料缺口，补充原文后再研究'}。`;
  }catch(e){
    if(isCurrent()) el("expStatus").textContent='研究未完成：'+e.message+'。可重试；单大师咨询仍可独立使用。'+(EXP?'下方保留上次研究结果。':'');
  }finally{
    stopClock();
    if(context.isCurrent() && requestId===EXPERT_REQUEST){
      EXPERT_BUSY=false;btn.disabled=false;btn.textContent=EXP?"🧠 重新运行专家研究":"🧠 运行专家研究（AI）";
      if(!isCurrent())el('expStatus').textContent='参数已变化，刚才的研究结果未采用，请重新运行。';
    }
  }
}

async function refreshExpertMaterials(){
  if(!CURRENT){toast('请先分析股票');return;}
  const context=analysisContext(), requestId=++MATERIALS_REQUEST;
  const isCurrent=()=>context.isCurrent() && requestId===MATERIALS_REQUEST;
  const code=curCode(),button=el('expMaterialsBtn'),out=el('expMaterialsResult');button.disabled=true;out.textContent='正在采集官方披露与公开材料，不调用 AI…';
  try{const response=await fetch(API+'/api/research/free-materials',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code})});const result=await response.json();if(!isCurrent())return;if(!response.ok)throw Error(result.detail||'采集未完成');out.replaceChildren();const note=document.createElement('p');note.textContent='已保存补充原文档案。旧报告与财务快照保持原版本；可重新召集专家读取这些材料，研究调用会耗用 AI。';out.append(note);window.renderEvidenceCards?.(out,result);}catch(error){if(isCurrent())out.textContent=error.message;}finally{if(isCurrent())button.disabled=false;}
}

function renderExperts(j){
  // 渲染 evidence_chain 通用函数
  const renderChain=(arr,open=false)=>window.renderExpertChainHtml?.(arr,open)||'<p>论证视图尚未载入，请刷新后查看。</p>';
  const renderAudit=audit=>audit?'<p>'+escapeHtml(audit.audit_summary||'引用及逻辑仍需人工核验')+'</p>':'';
  const renderDerivation=()=>'';
  // 6 分析师
  const analysts = j.analysts || {};
  const roleMap = {
    product_customer:"产品与客户", competition_chain:"竞争与产业链", management_capital:"管理层与资本配置", finance_valuation:"财务与估值", challenger:"反方质询", fundamental:"基本面", technical:"技术/估值", sentiment:"反方",
    industry_chain:"🔗 产业链", macro:"🌐 宏观", news:"📰 事件"
  };
  el("expAnalysts").innerHTML = Object.entries(analysts).map(([k,a])=>{
    const v = a.verdict || "?";
    const c = v==="BUY" ? "#8b78b9" : v==="SELL"||v==="AVOID" ? "#4169d8" : "#ca8a04";
    const models = (a.models_used||[]).map(escapeHtml).join(" / ");
    return `<div class="debate-card">
      <h4>${escapeHtml(a.role||roleMap[k]||k)}</h4>
      <p>研究状态：${escapeHtml(v)} · 已定位论证 ${(a.evidence_chain||[]).length}</p>${(a.missing_questions||[]).length?"<p>关键资料缺口："+a.missing_questions.map(escapeHtml).join("；")+"</p>":""}
      <div class="markdown" style="font-size:12px">${mdToHtml(a.thesis)}</div>
      <p style="font-size:10px;color:#64748b">模型：${models||'—'}</p>
      ${renderDerivation(a)}
      ${renderAudit(a.evidence_audit)}
      ${renderChain(a.evidence_chain)}
    </div>`;
  }).join("");

  // 多空
  if(j.jury_meta){const note=document.createElement('p');note.textContent=`行业：${j.jury_meta.industry} · 本次 AI 步骤 ${j.jury_meta.calls}（最多${j.jury_meta.max_stage_calls||5}步，单步可能重试）。${j.jury_meta.cache_reused?'复用同一资料的已保存分析。':''}${j.jury_meta.note} ${j.jury_meta.public_person_note||""}`;el('expAnalysts').prepend(note);}
  if(j.jury_meta?.materials_record_id){const source=document.createElement('p');source.textContent=`本次使用补充原文档案，采集于 ${j.jury_meta.materials_collected_at||'未记录'}。旧报告和财务快照保持原版本，需分别核对期间。`;el('expAnalysts').prepend(source);}
  if(j.jury_meta?.stage_status){const stages=document.createElement('details'),summary=document.createElement('summary');summary.textContent='专项资料与执行状态';stages.append(summary);for(const [key,status] of Object.entries(j.jury_meta.stage_status)){const line=document.createElement('p');line.textContent=`${roleMap[key]||key}：${status.cache_reused?'复用保存结果':'本轮处理'}${status.reason?'；'+status.reason:''}${status.unreviewed_claim_ids?.length?'；尚未质询的论点：'+status.unreviewed_claim_ids.join('、'):''}`;stages.append(line);}el('expAnalysts').append(stages);}
  const bull = j.research_bull || {};
  el("expBull").innerHTML = `<p>待检验观点，不按专家票数分配权重</p>
    <div class="markdown" style="font-size:13px">${mdToHtml(bull.thesis)}</div>
    ${renderDerivation(bull)}
    ${renderAudit(bull.evidence_audit)}
    ${renderChain(bull.evidence_chain)}`;
  const bear = j.research_bear || {};
  el("expBear").innerHTML = `<p>替代解释与反对意见；尚未证实的风险不冒充事实</p>
    <div class="markdown" style="font-size:13px">${mdToHtml(bear.thesis)}</div>
    ${renderDerivation(bear)}
    ${renderAudit(bear.evidence_audit)}
    ${renderChain(bear.evidence_chain)}`;

  // 交易员
  const tr = j.trader || {};
  const tpNum = tr.take_profit_pct==null ? null : Number(tr.take_profit_pct);
  const tpText = Number.isFinite(tpNum) ? tpNum.toFixed(1)+"%" : (tr.take_profit_pct==null ? "未推导" : escapeHtml(tr.take_profit_pct));
  el("expTrader").innerHTML = `
    <p>行动：<b style="color:#1e40af;font-size:16px">${escapeHtml(tr.action||"?")}</b> · 仓位 ${escapeHtml(tr.position_size||"?")}</p>
    <div class="markdown" style="font-size:12px">${mdToHtml(tr.thesis)}</div>
    ${renderDerivation(tr)}
    ${renderChain(tr.evidence_chain)}
    <p style="font-size:11px;color:#94a3b8">⛔ 止损 ${tr.stop_loss_pct==null?"未推导":escapeHtml(tr.stop_loss_pct)+"%"} · 🎯 止盈 ${tpText}</p>`;

  // 风控
  const rk = j.risk_debate || {};
  const renderRisk = (o,col)=>(o?`
    <div class="risk-row markdown"><b style="color:${col}">${escapeHtml(o.verdict || '?')} ·</b> ${mdToHtml(o.thesis)}</div>
    ${renderChain(o.evidence_chain)}`:'<div class="risk-row">—</div>');
  el("expRisk").innerHTML = `
    ${renderRisk(rk.aggressive, "#4169d8")}
    ${renderRisk(rk.moderate, "#ca8a04")}
    ${renderRisk(rk.conservative, "#8b78b9")}`;

  // 最终决策
  const d = j.decision || {};
  const v = d.research_status || (d.confidence===0?'研究未完成':d.verdict) || "研究未完成";
  const c = v==="BUY" ? "#9580c6" : v==="SELL"||v==="AVOID" ? "#6889e7" : "#fbbf24";
  el("expDecision").innerHTML = `
    <h2 style="color:${c};font-size:36px;margin:0">${escapeHtml(v)}</h2>
    <p style="font-size:18px">预测概率：尚不可评估 · 仓位：由组合风险预算单独计算</p>
    <div class="markdown" style="font-size:14px;line-height:1.6;margin-top:12px">${mdToHtml(d.thesis)}</div>
    ${renderDerivation(d)}
    <p style="font-size:11px;color:#cbd5e1;margin-top:8px">研究意见不等于独立证据；未进行样本外概率校准，不显示投资胜率。</p>`;
  window.renderPairedExpertDebate?.(j);
}

function expertStockContext(eco = {}) {
  const data = CURRENT?.data || {};
  const fin = {...data, ...(data.financials || {})};
  const val = CURRENT?.valuation || {};
  const sc = val.scenarios || {};
  return {
    basic: {...data.basic, name:data.name, code:data.code, market:data.market,
      price:data.price, currency:data.currency, industry:data.sector, product:data.sector},
    financials: {...fin, pe_ttm:fin.pe_ttm ?? fin.pe, div_yield:fin.div_yield ?? fin.dividend_yield},
    valuation: {...val, method:val.model, p50:sc.p50, p10:sc.p10, p90:sc.p90,
      upside:sc.margin_of_safety_p50},
    position_sizing: CURRENT?.position_sizing || {},
    research_evidence: CURRENT?.research_report?.sections || [],
    prefailure: CURRENT?.prefailure || {},
    economy: {
      phase_cn: CURRENT?.economy?.phase_cn || (eco.clock||[]).find(c=>c.region==="CN")?.phase || "未知",
      phase_us: CURRENT?.economy?.phase_us || (eco.clock||[]).find(c=>c.region==="US")?.phase || "未知",
      ind_impact: window.__LAST_SCEN__?.industry_impacts?.find(x=>x.industry===data.sector)?.impact ?? 0,
    },
    economy_snap:eco.snapshot || {},
  };
}
let MASTER_REQUEST = 0;
async function runSingleMaster(key){
  if(!CURRENT){toast("请先分析股票");return;}
  if(MASTER_BUSY)return;
  MASTER_BUSY=true;
  const context=analysisContext(),requestId = ++MASTER_REQUEST;
  const isCurrent=()=>context.isCurrent() && requestId===MASTER_REQUEST;
  if(EXPERT_CATALOG)renderExpertCatalog(EXPERT_CATALOG);
  const stock = expertStockContext(window.__LAST_ECON__ || {});
  const stopClock=operationClock(el("expSingleResult"),"正在运行独立咨询，等待研究服务返回",isCurrent);
  try{
    const r = await fetch(API+`/api/experts/master/${key}`, {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({...stock, use_llm:true})
    });
    const j = await r.json();
    if(!r.ok||j.detail||j.error){ throw new Error(j.detail||j.error||"咨询失败"); }
    if(!isCurrent()) return;
    const o=j.output||{};
    el('expSingleResult').innerHTML=`<div class="card" style="margin-top:12px">
      <h4>${escapeHtml(j.name||'投资方法研究')} <span class="tag">${escapeHtml(j.source||'资料待核验')}</span></h4>
      <p>此处使用公开投资方法作分析框架，不代表该人物本人意见。</p>
      ${j.fallback_reason?'<p class="msg">'+escapeHtml(j.fallback_reason)+'</p>':''}
      <p>研究状态：${escapeHtml(o.verdict||'待研究')}；已定位论证 ${(o.evidence_chain||[]).length} 条。</p>
      <div class="markdown">${mdToHtml(o.thesis||'')}</div>
      ${window.renderExpertChainHtml?.(o.evidence_chain,true)||''}
      ${(o.missing_questions||[]).length?'<p>资料缺口：'+o.missing_questions.map(escapeHtml).join('；')+'</p>':''}
      <p>${escapeHtml(o.one_line||'')}</p>
    </div>`;  }catch(e){
    if(!isCurrent()) return;
    el("expSingleResult").textContent = "咨询未完成："+e.message+"。可重新选择该研究者重试。";
  }finally{
    stopClock();
    if(context.isCurrent() && requestId===MASTER_REQUEST){MASTER_BUSY=false;if(EXPERT_CATALOG)renderExpertCatalog(EXPERT_CATALOG);}
  }
}

/* ---------------- 初始化 ---------------- */
window.addEventListener("DOMContentLoaded",()=>{
  for(const id of ['sGrowth','sWacc','sTerminal','sFcf','sDps','sMultiple','sGrowthOverride','sWaccOverride','sTerminalOverride']){
    el(id)?.addEventListener('input',invalidateStress);
    el(id)?.addEventListener('change',invalidateStress);
  }
  for(const id of Object.values(DATA_ENTRY_FIELDS).flat()){
    el(id)?.addEventListener('input',rememberDataEntryDraft);
    el(id)?.addEventListener('change',rememberDataEntryDraft);
  }
  window.addEventListener('pagehide',rememberDataEntryDraft);
  window.addEventListener('pageshow',()=>syncDataEntryDrafts(true));
  updateAuthUI(); loadSamples();
  el("analyzeBtn").onclick=analyze;
  el("modeSeg").querySelectorAll("button").forEach(b=>b.onclick=()=>{ el("modeSeg").dataset.mode=b.dataset.v; el("modeSeg").querySelectorAll("button").forEach(x=>x.classList.remove("active")); b.classList.add("active"); });
  el("fileInput").onchange=()=>{ el("uploadName").textContent = el("fileInput").files[0]? el("fileInput").files[0].name : "上传补充材料（财报/笔记）"; };
  buildWizard();
  window.IDOSReportRoute?.init();
  window.addEventListener("resize",()=>{ if(MC_CHART) MC_CHART.resize(); });
});
