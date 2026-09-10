/* IDOS 投资决策助手 - 前端逻辑（离线可用，ECharts 本地） */
const API = "";
let TOKEN = localStorage.getItem("idos_token") || "";
let CURRENT = null;
let MC_CHART = null;
let BT_CHART = null;
let ECON = null;
let ECO_CHARTS = {};
let EXP = null;
let EXPAND_ALL = false;
const STEPS = [
  {label:"① 概览审计", tip:"先看数据源头与反脆弱指标"},
  {label:"② 估值分布", tip:"检查参数与蒙特卡洛分位"},
  {label:"③ 压力生存", tip:"反向推演失败路径与行动触发"},
  {label:"④ 行业认知", tip:"能力圈映射与认知护照"},
  {label:"⑤ 专家辩论", tip:"10 角观点 + 仲裁官共识"},
  {label:"⑥ 学习决策", tip:"Regime、策略库与再平衡"},
  {label:"⑦ IDOS 报告", tip:"五步深度分析全文"},
  {label:"⑧ 专家流水线", tip:"6 大师独立判断 + 7 步协作"},
  {label:"⑨ 经济观测", tip:"宏观驾驶舱：时钟 · 预测 · 因子矩阵 · 情景推演"},
  {label:"⑩ 数据记录", tip:"新闻/研报自动采集 + 一手观察与指标手动录入，积累可核对证据链"},
  {label:"⑪ 全市场观测", tip:"主动扫描 A/港/美，提示当前或即将到达好买点的公司"}
];

/* ---------------- 工具 ---------------- */
function el(id){ return document.getElementById(id); }
function toast(msg){ const t=el("toast"); t.textContent=msg; t.classList.add("show"); setTimeout(()=>t.classList.remove("show"),2200); }
function fmt(v, c){ if(v==null||isNaN(v)) return "—"; return Number(v).toLocaleString("zh-CN",{maximumFractionDigits:c??2}); }
function pct(v){ if(v==null||isNaN(v)) return "—"; return (v*100).toFixed(2)+"%"; }

/* ---------------- 迷你 Markdown 渲染（支持标题/列表/引用/表格） ---------------- */
function mdToHtml(md){
  if(!md) return "";
  const esc=s=>s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
  const inline=s=>esc(s).replace(/\*\*(.+?)\*\*/g,"<strong>$1</strong>").replace(/`(.+?)`/g,"<code>$1</code>");
  const blocks = md.split(/\n\s*\n/);
  let html = "";
  for(const blk of blocks){
    const lines = blk.split("\n").filter(l=>l.trim()!=="");
    // 表格块：所有行以 | 开头，且第二行为分隔线 |---|---|
    if(lines.length>=2 && lines.every(l=>l.trim().startsWith("|"))){
      const rows = lines.map(l=>l.trim().split("|").slice(1,-1).map(c=>c.trim()));
      if(rows.length>=2 && rows[1].every(c=>/^[-:\s]+$/i.test(c))){
        const head = rows[0];
        const body = rows.slice(2);
        html += `<table class="mini-table"><thead><tr>${head.map(h=>`<th>${inline(h)}</th>`).join("")}</tr></thead><tbody>${
          body.map(r=>`<tr>${r.map(c=>`<td>${inline(c)}</td>`).join("")}</tr>`).join("")
        }</tbody></table>`;
        continue;
      }
    }
    // 非表格块按行处理
    let inList=false;
    for(const raw of lines){
      let line=raw;
      if(/^####\s/.test(line)){ if(inList){html+="</ul>";inList=false;} html+="<h4>"+inline(line.slice(5))+"</h4>"; continue; }
      if(/^###\s/.test(line)){ if(inList){html+="</ul>";inList=false;} html+="<h3>"+inline(line.slice(4))+"</h3>"; continue; }
      if(/^##\s/.test(line)){ if(inList){html+="</ul>";inList=false;} html+="<h2>"+inline(line.slice(3))+"</h2>"; continue; }
      if(/^#\s/.test(line)){ if(inList){html+="</ul>";inList=false;} html+="<h1>"+inline(line.slice(2))+"</h1>"; continue; }
      if(/^>\s?/.test(line)){ html+="<blockquote>"+inline(line.replace(/^>\s?/,""))+"</blockquote>"; continue; }
      if(/^[-*]\s/.test(line)){ if(!inList){html+="<ul>";inList=true;} html+="<li>"+inline(line.slice(2))+"</li>"; continue; }
      if(line.trim()===""){ if(inList){html+="</ul>";inList=false;} continue; }
      if(inList){html+="</ul>";inList=false;}
      html+="<p>"+inline(line)+"</p>";
    }
    if(inList) html+="</ul>";
  }
  return html;
}

/* ---------------- 向导 ---------------- */
function buildWizard(){
  const nav=el("wizardNav");
  nav.innerHTML = STEPS.map((s,i)=>
    `<button class="wizard-step" data-idx="${i}" onclick="goStep(${i})"><span class="num">${i+1}</span>${s.label}</button>`
  ).join("");
}
function goStep(idx){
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
    if(!EXP){ loadExperts(); }
  }
  if(idx===8){
    if(!ECON){ loadEconomy(); }
    else { Object.values(ECO_CHARTS).forEach(c=>{ try{ c.resize(); }catch(e){} }); }
  }
  if(idx===9){ loadDataHub(); }
  if(idx===10){ loadMarketScan(0); }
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
  MC_CHART = echarts.init(dom, null, {renderer:"svg"});
  const bins=hist.bins, counts=hist.counts;
  const data = bins.map((b,i)=>({value:[b, counts[i]], itemStyle:{color: b>price?"#f87171":"#4ade80"}}));
  const marks = [
    {xAxis: price, name:"现价", lineStyle:{color:"#475569",type:"dashed",width:2}, label:{formatter:"现价 "+fmt(price,0)}},
    {xAxis: scenarios.p50, name:"P50", lineStyle:{color:"#2563eb",type:"dashed",width:1.5}, label:{formatter:"P50 "+fmt(scenarios.p50,0)}},
    {xAxis: scenarios.p90, name:"P90", lineStyle:{color:"#dc2626",type:"dashed",width:1.5}, label:{formatter:"P90 "+fmt(scenarios.p90,0)}},
    {xAxis: scenarios.p10, name:"P10", lineStyle:{color:"#16a34a",type:"dashed",width:1.5}, label:{formatter:"P10 "+fmt(scenarios.p10,0)}},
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
  el("results").classList.remove("hidden");
  buildWizard();
  renderOverview(r);
  renderAudit(r);
  renderDupont(r);
  renderValuation(r);
  renderDecisionMap(r);
  renderSurvival(r);
  renderIndustry(r);
  renderChain(r);
  renderDebate(r);
  renderLearning(r);
  renderReport(r);
  goStep(0);
  if(TOKEN){ saveHistory(r.data.code, r.valuation.model, r); }
}

function renderOverview(r){
  const d=r.data, v=r.valuation, cur=d.currency||"CNY";
  el("overview").innerHTML = `
    <div class="card">
      <h3>${d.name||''} <span class="tag">${d.market==='HK'?'港股':d.market==='US'?'美股':'A股'}</span> <span class="badge gray">${d.code}</span></h3>
      <div class="kpis">
        <div class="kpi"><div class="label">现价</div><div class="val">${fmt(d.price)} ${cur}</div></div>
        <div class="kpi"><div class="label">总市值</div><div class="val">${d.market_cap? (d.market_cap/1e9).toFixed(1)+'B': '—'}</div></div>
        <div class="kpi"><div class="label">ROE</div><div class="val">${fmt(d.roe,1)}%</div></div>
        <div class="kpi"><div class="label">分红率</div><div class="val">${fmt(d.payout_ratio!=null?d.payout_ratio*100:null,1)}%</div></div>
        <div class="kpi"><div class="label">股息率</div><div class="val">${fmt(d.dividend_yield,2)}%</div></div>
        <div class="kpi"><div class="label">每股FCF</div><div class="val">${fmt(d.fcf_per_share,2)}</div></div>
        <div class="kpi"><div class="label">营收${d.report_ccy?('('+d.report_ccy+')'):''}</div><div class="val">${fmt(d.revenue_report_ccy!=null?d.revenue_report_ccy/1e8:d.revenue!=null?d.revenue/1e8:null,1)}亿</div></div>
        <div class="kpi"><div class="label">净利${d.report_ccy?('('+d.report_ccy+')'):''}</div><div class="val">${fmt(d.net_income_report_ccy!=null?d.net_income_report_ccy/1e8:d.net_income!=null?d.net_income/1e8:null,1)}亿</div></div>
      </div>
      ${d.report_ccy && d.report_ccy!==cur ? `<p class="msg" style="margin-top:2px">💱 <b>财报原值（${d.report_ccy}，可直接核对年报）：</b>营收 ${fmt(d.revenue_report_ccy/1e8,1)}亿　净利 ${fmt(d.net_income_report_ccy/1e8,1)}亿　净资产 ${fmt(d.equity_report_ccy/1e8,1)}亿；已按即期汇率 ${d.fx_rate_cny_hkd?d.fx_rate_cny_hkd.toFixed(4):'—'} 换算为 ${cur} 用于估值。</p>`:''}
      ${d.roe_basis?`<p class="msg" style="margin-top:6px">📐 <b>ROE 口径：</b>${d.roe_basis}</p>`:''}
      ${d.pe_basis||d.pb_basis?`<p class="msg" style="margin-top:2px">📐 <b>估值口径：</b>${d.pe_basis||''}${d.pe_basis&&d.pb_basis?'　':''}${d.pb_basis||''}</p>`:''}
      <p class="msg">数据来源：<b>${d.data_source==='live'?'实时数据（腾讯行情 + AKShare '+ (d.report_year||'最新') +' 年报）':'离线样例（网络不可用时演示）'}</b>${d.report_year? '　年报年份：'+d.report_year : ''}　行业：${d.sector||'—'}${d.reporting_currency && d.reporting_currency!==d.financial_currency? '　财报币种：'+d.reporting_currency+'→'+d.financial_currency : ''}<br><span style="color:#888">${ (d.notes||[]).join('；') }</span></p>
    </div>`;

  const sel=v.selection;
  let selHtml=`<div class="card"><h3>估值模型选型 <span class="tag">${v.model}</span></h3><ul class="reasons">`;
  (sel.reasons||[]).forEach(x=>selHtml+=`<li>${x}</li>`);
  if(sel.applicable) selHtml+=`<li>建议改用框架：<b>${sel.applicable.join(" / ")}</b></li>`;
  selHtml+=`</ul></div>`;
  el("selection").innerHTML=selHtml;

  // 历史回测：仅美股开放
  const canBT = d.market==='US' || d.market==='HK';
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
  const rows=Object.keys(rf).map(k=>`<tr><td>${k}</td><td>${rf[k]==null?'—':fmt(rf[k])}</td></tr>`).join("");
  const logs=(a.verification_log||[]).map(l=>{
    const cls=l.status==='pass'?'vok':l.status==='warn'?'vwarn':'vinfo';
    return `<li class="${cls}"><b>${l.check}</b>（${l.formula}）：计算 ${l.computed==null?'—':fmt(l.computed)} / 原始 ${l.reported==null?'—':fmt(l.reported)} — ${l.msg}</li>`;
  }).join("");
  const fp = a.fingerprint||{};
  el("audit").innerHTML=`
    <div class="card">
      <div class="audit-meta">
        <span>标的：${a.name||'—'} ${a.code||''}</span>
        <span>来源：${fp.api_version||a.source_api||'—'}</span>
        <span>拉取时间戳：${a.fetched_at||'—'}</span>
        <span>数据指纹：${fp.data_hash||'—'} / ${a.report_year||'—'}</span>
      </div>
      <table class="mini-table"><tbody>${rows}</tbody></table>
      <p class="msg">单位：${a.units_note||''}</p>
      <details><summary>🔍 交叉验算日志（${ (a.verification_log||[]).length } 项）</summary><ul class="vlog-list">${logs}</ul></details>
    </div>`;
}

function renderDupont(r){
  const d=r.dupont;
  if(!d||!d.available){ el("dupontSection").classList.add("hidden"); el("dupont").innerHTML=""; return; }
  el("dupontSection").classList.remove("hidden");
  const items=(d.items||[]).map(i=>`<div class="kpi"><div class="label">${i.name}</div><div class="val">${fmt(i.value,3)}</div><div class="sub">${i.interpret}</div></div>`).join("");
  const pa=d.profit_autopsy||{};
  const cc=d.cash_conversion;
  el("dupont").innerHTML=`
    <div class="card">
      <div class="kpis">${items}</div>
      <p class="msg">杜邦重建 ROE = ${fmt(d.roe_rebuilt,2)}%（系统原始 ${d.roe_reported!=null?fmt(d.roe_reported,2)+'%':'—'}）${pa.warning?'　⚠️ '+pa.warning:''}</p>
      <div class="grid cols-2" style="margin-top:10px">
        <div class="scenario-card neu"><div class="name">现金转化率（经营现金流/净利润）</div><div class="price">${cc==null?'—':fmt(cc,2)}</div><div class="name">${cc!=null&&cc<0.7?'偏低，利润兑现弱':'正常'}</div></div>
        <div class="scenario-card neu"><div class="name">利润真实性验尸</div><div class="price" style="font-size:16px">${pa.primary_driver||'—'}</div><div class="name">权益乘数 ${fmt(pa.equity_multiplier,2)}</div></div>
      </div>
      ${(d.notes||[]).map(n=>`<p class="msg warn">${n}</p>`).join("")}
    </div>`;
}

/* ---------------- 估值与蒙特卡洛 ---------------- */
function renderValuation(r){
  const v=r.valuation, d=r.data, cur=d.currency||"CNY";
  if(v.model==="NONE"){
    el("valSummary").innerHTML = `<div class="card"><p class="msg">该标的为金融机构或缺乏稳健现金流/分红，DCF/DDM 均不适用。建议改用 PB-ROE / 内含价值(EV) 等专用框架。</p></div>`;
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
      <p class="msg">当前模型：<b>${v.model}</b>　${upBadge}　价值>现价概率 ${sc.prob_value_above_price}%　安全边际(P50) ${fmt(sc.margin_of_safety_p50,1)}%</p>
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
        <tr><td>中性 P50</td><td class="cur">${fmt(sc.p50)}</td><td class="cur">${fmt((sc.p50-d.price)/d.price*100,1)}%</td></tr>
        <tr><td>悲观 P10</td><td>${fmt(sc.p10)}</td><td>${fmt((sc.p10-d.price)/d.price*100,1)}%</td></tr>
        <tr><td>肥尾 P5</td><td>${fmt(sc.p5)}</td><td>${fmt((sc.p5-d.price)/d.price*100,1)}%</td></tr>
        <tr><td>现价</td><td class="cur">${fmt(d.price)}</td><td>—</td></tr>
      </tbody>
    </table>`;

  // 情景卡片
  el("scenarioCards").innerHTML = `
    <div class="grid cols-3">
      <div class="scenario-card opt"><div class="name">乐观情景 (P90)</div><div class="price">${fmt(sc.optimistic_p90)}</div><div class="name">${cur}</div></div>
      <div class="scenario-card neu"><div class="name">中性情景 (P50)</div><div class="price">${fmt(sc.neutral_p50)}</div><div class="name">${cur}</div></div>
      <div class="scenario-card pes"><div class="name">悲观情景 (P10)</div><div class="price">${fmt(sc.pessimistic_p10)}</div><div class="name">${cur}</div></div>
    </div>
    <div class="grid cols-3" style="margin-top:14px">
      <div class="scenario-card tail"><div class="name">肥尾极端低位 (P5)</div><div class="price">${fmt(sc.fat_tail_p5)}</div><div class="name">左尾风险价 ${cur}</div></div>
      <div class="scenario-card neu"><div class="name">当前价</div><div class="price">${fmt(sc.current_price)}</div><div class="name">${cur}</div></div>
      <div class="scenario-card neu"><div class="name">安全边际 / 胜率</div><div class="price" style="font-size:18px">${fmt(sc.margin_of_safety_p50,1)}%</div><div class="name">价值>现价概率 ${sc.prob_value_above_price}%</div></div>
    </div>`;

  // 图表
  drawMCChart(v.histogram, sc, d.price, cur);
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
    {id:`${key}-base_growth_mean`, name:"永续增速 g", unit:"%", def:inputs.base_growth_mean, step:0.1},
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
    ${fields.map(f=>`<div class="param-row">
      <label>${f.name}</label>
      <input type="number" id="${f.id}" value="${fmt(f.def*100,2)}" step="${f.step}" ${f.name.includes("年数")||f.name.includes("次数")?`onchange="syncPct('${f.id}')"`:`oninput="syncPct('${f.id}')"`}>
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
  if(!CURRENT){ toast("请先完成一次分析"); return; }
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
    const resp = await fetch(API+"/api/stock/recompute", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({code:CURRENT.data.code, params})});
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"失败"); }
    const j = await resp.json();
    // 保留原 selection、idos_report 等
    j.valuation.selection = CURRENT.valuation.selection;
    CURRENT.valuation = j.valuation;
    renderValuation(CURRENT);
    el("recomputeResult").innerHTML = "<span class='msg ok'>✓ 已按新参数重算估值与分布图</span>";
  }catch(e){ el("recomputeResult").innerHTML = `<span class='msg err'>${e.message}</span>`; }
}
function resetParams(){ if(CURRENT){ renderValuation(CURRENT); el("recomputeResult").innerHTML=""; } }

/* ---------------- 压力测试与生存 ---------------- */
function renderDecisionMap(r){
  const m=r.decision_map;
  if(!m||!m.available){ el("decisionSection").classList.add("hidden"); el("decisionMap").innerHTML=""; return; }
  el("decisionSection").classList.remove("hidden");
  const zc=m.zone==='green'?'opt':m.zone==='red'?'pes':'neu';
  el("decisionMap").innerHTML=`
    <div class="card">
      <div class="decision-banner ${zc}">${m.zone_cn}　|　${m.action}</div>
      <div class="grid cols-3" style="margin-top:12px">
        <div class="scenario-card pes"><div class="name">绿色买入线 (P10)</div><div class="price">${fmt(m.buy_line)}</div><div class="name">低估建仓区</div></div>
        <div class="scenario-card neu"><div class="name">当前价</div><div class="price">${fmt(r.data.price)}</div><div class="name">${r.data.currency||''}</div></div>
        <div class="scenario-card opt"><div class="name">红色卖出线 (P90)</div><div class="price">${fmt(m.sell_line)}</div><div class="name">高估减仓区</div></div>
      </div>
      <p class="msg">建议仓位：<b>${m.suggested_position_pct}%</b>　再平衡：${m.rebalance_rule}</p>
    </div>`;
}

function renderSurvival(r){
  const s=r.survival_timeline;
  if(!s||!s.available){ el("survivalSection").classList.add("hidden"); el("survival").innerHTML=""; return; }
  el("survivalSection").classList.remove("hidden");
  const tl=(s.timeline||[]).map(t=>`
    <tr><td>第 ${t.month} 月</td><td>${t.trigger}</td><td>${t.chain}</td><td>${t.valuation_effect}</td><td>${t.cumulative_drop_pct}% / ${fmt(t.projected_value)}</td></tr>`).join("");
  const cb=(s.circuit_breakers||[]).map(c=>`<li class="vwarn">${c}</li>`).join("");
  el("survival").innerHTML=`
    <div class="card">
      <p class="msg">${s.summary}　基线估值 ${fmt(s.base_value)} ${s.currency}</p>
      <table class="mini-table"><thead><tr><th>时间</th><th>触发</th><th>连锁反应</th><th>估值影响</th><th>累计下修 / 测算价</th></tr></thead><tbody>${tl}</tbody></table>
      <p class="msg warn"><b>防跌闸（Circuit Breakers）：</b></p>
      <ul class="vlog-list">${cb}</ul>
    </div>`;
}

function curCode(){ return CURRENT? CURRENT.data.code : ""; }
function syncVal(id, vid){ el(vid).textContent = el(id).value; }

async function runStress(){
  const code=curCode(); if(!code){ toast("请先分析一只股票"); return; }
  const fd=new FormData(); fd.append("code",code);
  const g=parseFloat(el("sGrowth").value); if(g!==0) fd.append("growth",g);
  const w=parseFloat(el("sWacc").value); if(w!==0) fd.append("wacc",w);
  const t=parseFloat(el("sTerminal").value); if(t!==0) fd.append("terminal",t);
  const f=parseFloat(el("sFcf").value); if(f!==1) fd.append("fcf_mult",f);
  const d=parseFloat(el("sDps").value); if(d!==1) fd.append("dps_mult",d);
  el("stressResult").innerHTML='<p class="loading">重算中…</p>';
  try{
    const resp=await fetch(API+"/api/stock/stress",{method:"POST",body:fd});
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"失败"); }
    renderStressResult(await resp.json());
  }catch(e){ el("stressResult").innerHTML=`<p class="msg err">${e.message}</p>`; }
}
function renderStressResult(j){
  const bs=j.baseline_scenarios||{}, d=j.delta||{};
  const changed=(j.changed_inputs||[]).join("；")||"无（沿用模型）";
  el("stressResult").innerHTML=`
    <div class="grid cols-3">
      <div class="scenario-card opt"><div class="name">基线 P90</div><div class="price">${fmt(bs.optimistic_p90)}</div></div>
      <div class="scenario-card neu"><div class="name">基线 P50</div><div class="price">${fmt(bs.neutral_p50)}</div></div>
      <div class="scenario-card pes"><div class="name">基线 P10</div><div class="price">${fmt(bs.pessimistic_p10)}</div></div>
    </div>
    <div class="grid cols-3" style="margin-top:12px">
      <div class="scenario-card opt"><div class="name">压力 P90 Δ</div><div class="price">${d.p90_delta_pct!=null?d.p90_delta_pct+'%':'—'}</div></div>
      <div class="scenario-card neu"><div class="name">压力 P50 Δ</div><div class="price">${d.p50_delta_pct!=null?d.p50_delta_pct+'%':'—'}</div></div>
      <div class="scenario-card pes"><div class="name">压力 P10 Δ</div><div class="price">${d.p10_delta_pct!=null?d.p10_delta_pct+'%':'—'}</div></div>
    </div>
    <p class="msg">已调整输入：${changed}</p>`;
}
function resetStress(){
  el("sGrowth").value=0; el("sGrowthV").textContent="0";
  el("sWacc").value=0; el("sWaccV").textContent="0";
  el("sTerminal").value=0; el("sTerminalV").textContent="0";
  el("sFcf").value=1; el("sFcfV").textContent="1.0";
  el("sDps").value=1; el("sDpsV").textContent="1.0";
  el("stressResult").innerHTML="";
}

/* ---------------- 历史回测（美股/港股） ---------------- */
async function runBacktest(){
  const code=curCode(); if(!code){ toast("请先分析一只股票"); return; }
  const mkt = CURRENT && CURRENT.data && CURRENT.data.market;
  if(mkt && mkt!=='US' && mkt!=='HK'){ toast("历史回测当前支持美股与港股（A股建设中）"); return; }
  el("backtestResult").innerHTML=`<p class="loading">回测中：逐个年报时点重跑估值模型（约10-30秒）${mkt==='HK'?' · 港股年报+月K拉取中':''}…</p>`;
  const btn=el("btRunBtn"); if(btn){ btn.disabled=true; }
  try{
    const resp=await fetch(API+"/api/stock/backtest",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({code:code, years:8, margin:0.15})});
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"回测失败"); }
    renderBacktest(await resp.json());
  }catch(e){ el("backtestResult").innerHTML=`<p class="msg err">${e.message}</p>`; }
  finally{ if(btn){ btn.disabled=false; } }
}
function renderBacktest(j){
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
    const ucol = t.upside==null? "—" : `<span style="color:${t.upside>=0?'#dc2626':'#16a34a'};font-weight:600">${(t.upside*100).toFixed(1)}%</span>`;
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
  BT_CHART=echarts.init(dom,null,{renderer:"svg"});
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
       itemStyle:{color:"#dc2626"},
       label:{show:true, formatter:p=>p.data.year, position:"top", fontSize:10, color:"#dc2626"}}
    ]
  };
  BT_CHART.setOption(option);
}
async function runShock(){
  const code=curCode(); if(!code){ toast("请先分析一只股票"); return; }
  const fd=new FormData(); fd.append("code",code);
  fd.append("military",parseInt(el("kMilitary").value,10));
  fd.append("climate",parseInt(el("kClimate").value,10));
  fd.append("economy",parseInt(el("kEconomy").value,10));
  el("shockResult").innerHTML='<p class="loading">推演中…</p>';
  try{
    const resp=await fetch(API+"/api/stock/shock",{method:"POST",body:fd});
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"失败"); }
    const j=await resp.json();
    const rows=(j.rows||[]).map(r=>`<tr><td>${r.label}</td><td>L${r.level}</td><td>-${r.discount_pct}%</td><td>${r.hedge}</td></tr>`).join("");
    const hedges=(j.hedge_suggestions||[]).map(h=>`<span class="chip">${h}</span>`).join("")||"—";
    el("shockResult").innerHTML=`
      <p class="${j.red_alert?'msg err':'msg ok'}">${j.alert_msg||''}</p>
      <table class="mini-table"><thead><tr><th>冲击因子</th><th>强度</th><th>估值折扣</th><th>对冲建议</th></tr></thead><tbody>${rows}</tbody></table>
      <div class="grid cols-2" style="margin-top:10px">
        <div class="scenario-card ${j.red_alert?'pes':'neu'}"><div class="name">合计估值折扣</div><div class="price">-${j.total_discount_pct}%</div></div>
        <div class="scenario-card pes"><div class="name">冲击后参考价</div><div class="price">${fmt(j.stressed_price)}</div></div>
      </div>
      <p class="msg">对冲组合：${hedges}</p>`;
  }catch(e){ el("shockResult").innerHTML=`<p class="msg err">${e.message}</p>`; }
}
function resetShock(){
  ["kMilitary","kClimate","kEconomy"].forEach(id=>{ el(id).value=0; el(id+"V").textContent="0"; });
  el("shockResult").innerHTML="";
}

/* ---------------- 行业认知 ---------------- */
function renderIndustry(r){
  const I = r.industry;
  if(!I){ el("indSecSection")?.classList.add("hidden"); el("industry").innerHTML=""; return; }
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
        <div class="scenario-card neu"><div class="name">PE 合理中枢</div><div class="price" style="font-size:16px">${I.pe_band?I.pe_band.join(' ~ '):'—'}</div><div class="name">当前 PE ${I.current_pe!=null?I.current_pe:'—'}</div></div>
        <div class="scenario-card neu"><div class="name">PB 合理中枢</div><div class="price" style="font-size:16px">${I.pb_band?I.pb_band.join(' ~ '):'—'}</div><div class="name">PS ${I.ps_band?I.ps_band.join(' ~ '):'—'}</div></div>
        <div class="scenario-card neu"><div class="name">估值带定位</div><div class="price" style="font-size:13px">${I.band_note||'—'}</div></div>
      </div>
      <div class="grid cols-2" style="margin-top:12px">
        <div><div class="sub-h">关键驱动</div><div class="chips">${drivers}</div>
        <div class="sub-h" style="margin-top:8px">周期先行指标</div><div class="chips">${cycle}</div>
        <div class="sub-h" style="margin-top:8px">📚 学习策略</div><p class="msg" style="margin:0;font-size:12px;line-height:1.5">${I.learning_strategy||"暂无该行业学习路径，建议从商业模式、周期指标、红旗信号三方面补课。"}</p></div>
        <div><div class="sub-h">🚩 红旗扫描</div><ul class="vlog-list">${flags}</ul></div>
      </div>
      ${I.sector_note?`<p class="msg">⚠️ 分类修正：${I.sector_note}${I.sector_original?`（原 GICS 分类：${I.sector_original}）`:''}</p>`:''}
      ${paHtml}
      <p class="msg">代表标的：${reps}　<button class="btn sm" onclick="startQuiz()">📝 行业认知护照测试</button></p>
    </div>`;
}

function renderChain(r){
  const c = r.chain;
  const box = el("chain");
  if(!c || (!c.upstream && !c.downstream && !c.business_lines)){
    if(box) box.innerHTML = "";
    return;
  }
  const mkt = (r.data&&r.data.market==='HK')?'港股':(r.data&&r.data.market==='US')?'美股':'A股';
  const isCurated = c.type==="curated";
  const tag = isCurated ? `<span class="tag" style="background:#16a34a;color:#fff">旗舰库定制</span>`
                        : (c.type==="generic" ? `<span class="tag">行业骨架</span>` : `<span class="tag">未识别</span>`);
  let blHtml = "";
  if(c.business_lines){
    blHtml = `<div class="card" style="margin-top:12px;border-left:3px solid #16a34a">
      <h3>🏢 主营业务拆解 ${tag}</h3>
      <table class="mini-table"><thead><tr><th>业务线</th><th>营收占比(约)</th><th>说明</th></tr></thead><tbody>${
        c.business_lines.map(b=>`<tr><td style="text-align:left">${b.name}</td><td style="text-align:left">${b.share||'—'}</td><td style="text-align:left">${b.note||''}</td></tr>`).join("")
      }</tbody></table></div>`;
  }
  let geHtml = "";
  if(c.growth_engines){
    geHtml = `<div class="card" style="margin-top:12px;border-left:3px solid #2563eb">
      <h3>🚀 未来高发展业务及领袖</h3>
      <table class="mini-table"><thead><tr><th>业务</th><th>业务领袖</th><th>为什么是高增长方向</th></tr></thead><tbody>${
        c.growth_engines.map(g=>`<tr><td style="text-align:left"><b>${g.name}</b></td><td style="text-align:left">${g.leader||'—'}</td><td style="text-align:left">${g.why||''}</td></tr>`).join("")
      }</tbody></table></div>`;
  }
  if(!blHtml && !geHtml){
    // generic 也给出业务提示
    blHtml = `<div class="card" style="margin-top:12px">
      <p class="msg">按「${c.sector||''}」行业框架梳理（通用骨架，非「${c.company||''}」定制）：建议补充其真实分部收入与上下游龙头后再下结论。</p></div>`;
  }
  const col = (arr,title)=> `<div class="chain-col"><div class="chain-h">${title}</div><ul class="vlog-list">${(arr||[]).map(x=>`<li>${x}</li>`).join("")||'<li class="vok">—</li>'}</ul></div>`;
  box.innerHTML = `
    <div class="card" style="margin-top:14px;background:linear-gradient(135deg,#0f172a,#1e293b);color:#e2e8f0">
      <h3 style="color:#fff">🔗 产业链深度分析 · ${c.company||''} <span class="tag">${mkt} ${c.ticker||''}</span></h3>
      <p class="msg" style="color:#cbd5e1">${c.summary||''}</p>
      <div class="chain-grid">
        ${col(c.upstream,"⬆ 上游（资源/要素/技术）")}
        ${col(c.midstream,"⬌ 中游（平台/制造/运营）")}
        ${col(c.downstream,"⬇ 下游（用户/客户/生态）")}
      </div>
      ${blHtml}
      ${geHtml}
      <p class="msg" style="color:#cbd5e1;white-space:pre-line">${c.chain_note||''}</p>
      ${c.verify?`<p class="msg" style="color:#94a3b8">📌 核对来源：${c.verify}</p>`:''}
    </div>`;
}

function startQuiz(){
  const q = CURRENT && CURRENT.industry_quiz;
  if(!q || !q.questions || !q.questions.length){ toast("暂无可用的认知测试"); return; }
  el("quizIndustry").textContent = q.industry||"";
  let html="";
  q.questions.forEach((item,idx)=>{
    const opts = item.options.map((o,oi)=>`<label class="quiz-opt"><input type="radio" name="q${item.id}" value="${oi}"/> ${o}</label>`).join("");
    html+=`<div class="quiz-q"><div class="q-text">${idx+1}. ${item.q} <span class="tag" style="font-size:10px">${item.dim}</span></div><div class="quiz-opts">${opts}</div></div>`;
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
    const radarHtml=Object.keys(radar).map(d=>`<span class="chip">${d} ${radar[d].toFixed(0)}%</span>`).join("");
    el("quizResult").innerHTML=`<div class="quiz-grade ${g.blocked_below_60?'grade-block':'grade-pass'}">
      <div class="price" style="font-size:20px">准确度 ${g.accuracy_pct}%　能力圈评分 ${g.ability_circle_score}/10</div>
      <p>弱项维度：${g.weak_dims&&g.weak_dims.length?g.weak_dims.join('、'):'无'}　建议仓位上限 <b>${g.suggested_position_cap_pct}%</b></p>
      <p>维度雷达：${radarHtml}</p>
      <p>${g.note||''}</p>
      ${g.blocked_below_60?'<p class="msg err">⛔ 能力圈拦截：分数低于 60，建议先补课再深入该行业。</p>':''}
    </div>`;
  }catch(e){ el("quizResult").innerHTML=`<p class='msg err'>错误：${e.message}</p>`; }
}

/* ---------------- 经济预测能力回测 ---------------- */
let EBT_CHARTS = {};
async function runEconBacktest(){
  const btn = el("btBtBtn");
  if(btn){ btn.disabled=true; btn.textContent="回测中…"; }
  el("econBt").innerHTML = "<p class='loading'>逐点滚动预测中（walk-forward，约 10-30 秒）…</p>";
  try{
    const r = await fetch(API+"/api/economy/forecast_backtest?n_test=8");
    const j = await r.json();
    if(j.detail) throw new Error(j.detail);
    renderEconBacktest(j);
  }catch(e){ el("econBt").innerHTML = `<p class='msg err'>${e.message}</p>`; }
  finally{ if(btn){ btn.disabled=false; btn.textContent="▶ 跑预测回测"; } }
}

function renderEconBacktest(j){
  const inds = j.indicators || [];
  if(!inds.length){ el("econBt").innerHTML = `<p class='msg err'>${j.note||"无可用数据"}</p>`; return; }
  const rows = inds.map(i=>{
    const ok = i.beat_naive;
    const skill = i.skill_score!=null ? (i.skill_score*100).toFixed(1)+"%" : "—";
    const dir = i.dir_hit_model!=null ? (i.dir_hit_model*100).toFixed(0)+"%" : "—";
    return `<tr><td><b>${i.name}</b></td><td>${i.points}</td>
      <td>${i.rmse_model!=null?i.rmse_model.toFixed(3):"—"}</td>
      <td>${i.rmse_naive!=null?i.rmse_naive.toFixed(3):"—"}</td>
      <td>${skill}</td><td>${dir}</td>
      <td class="${ok?'vok':'vwarn'}">${ok?"✓ 跑赢基线":"✗ 未跑赢，别信短期预测"}</td></tr>`;
  }).join("");
  const charts = inds.map((i,idx)=>
    `<div class="sub-h" style="margin-top:10px">${i.name}：实际 vs 预测</div>
     <div id="ebtChart${idx}" style="width:100%;height:250px"></div>`).join("");
  el("econBt").innerHTML = `
    <p class="msg">${j.note||""}</p>
    <table class="mini-table"><thead><tr>
      <th>指标</th><th>观测点</th><th>模型 RMSE</th><th>基线 RMSE</th><th>技巧分</th><th>方向命中</th><th>结论</th>
    </tr></thead><tbody>${rows}</tbody></table>
    ${charts}`;
  // 画折线图
  Object.values(EBT_CHARTS).forEach(c=>{ try{ c.dispose(); }catch(e){} });
  EBT_CHARTS = {};
  inds.forEach((i,idx)=>{
    const dom = el("ebtChart"+idx); if(!dom || typeof echarts==="undefined") return;
    const c = echarts.init(dom,null,{renderer:"svg"});
    EBT_CHARTS[idx]=c;
    c.setOption({
      grid:{left:52,right:24,top:34,bottom:30},
      tooltip:{trigger:"axis"},
      legend:{data:["实际值","模型预测","朴素基线"], top:2, textStyle:{fontSize:11}},
      xAxis:{type:"category", data:(i.dates&&i.dates.length?i.dates:i.actual.map((_,k)=>"T"+(k+1))), axisLabel:{fontSize:10, rotate:30}},
      yAxis:{type:"value", scale:true, axisLabel:{fontSize:10}, splitLine:{lineStyle:{color:"#e2e8f0"}}},
      series:[
        {name:"实际值", type:"line", data:i.actual, smooth:true, symbolSize:5,
         lineStyle:{width:2.4,color:"#0f172a"}, itemStyle:{color:"#0f172a"}},
        {name:"模型预测", type:"line", data:i.pred, smooth:true, symbolSize:4,
         lineStyle:{width:2,color:"#dc2626",type:"solid"}, itemStyle:{color:"#dc2626"}},
        {name:"朴素基线", type:"line", data:i.naive, smooth:true, symbolSize:3,
         lineStyle:{width:1.4,color:"#94a3b8",type:"dashed"}, itemStyle:{color:"#94a3b8"}},
      ]
    });
  });
}

/* ---------------- ⑩ 数据记录中心 ---------------- */
const SENT_COLOR = {"正面":"#dc2626","偏正面":"#f97316","中性":"#64748b","偏负面":"#0ea5e9","负面":"#16a34a"};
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
  const code = curCode();
  if(!code){ el("dhList").innerHTML = "<p class='msg'>请先分析一只股票</p>"; return; }
  try{
    const kind = el("dhKind")?el("dhKind").value:"";
    const days = el("dhDays")?el("dhDays").value:180;
    const r = await fetch(`${API}/api/data/records?code=${encodeURIComponent(code)}&kind=${kind}&days=${days}`);
    if(!r.ok) throw new Error("读取失败");
    const j = await r.json();
    el("dhCount").textContent = `${j.count} 条`;
    renderDhList(j);
  }catch(e){ el("dhList").innerHTML = `<p class='msg err'>${e.message}</p>`; }
}

function renderDhList(j){
  const notes = j.notes||[];
  if(!notes.length){ el("dhList").innerHTML = "<p class='msg'>暂无记录，点上方「采集新闻/研报」拉取，或手动录入一手观察。</p>"; }
  else{
    const KIND_ICON = {news:"📰", report:"📄", manual:"✍️", metric:"📈"};
    el("dhList").innerHTML = notes.map(n=>{
      const c = SENT_COLOR[n.sentiment] || "#64748b";
      const link = n.url ? ` <a href="${n.url}" target="_blank" rel="noopener">原文 ↗</a>` : "";
      const tagTxt = n.tag ? `<span class="tag" style="font-size:10px">${n.tag}</span>` : "";
      return `<div class="dh-item" style="border-left:3px solid ${c};padding:6px 10px;margin-bottom:8px;background:#f8fafc;border-radius:6px">
        <div style="font-size:13px;font-weight:600">${KIND_ICON[n.kind]||"•"} ${n.title||"(无标题)"} ${tagTxt}</div>
        <div style="font-size:11px;color:#64748b;margin-top:2px">
          ${n.date||""}　来源：${n.source||"—"}　可信度：${n.credibility||"—"}
          　情绪：<b style="color:${c}">${n.sentiment||"中性"}</b>${link}
        </div>
        ${n.content?`<div style="font-size:12px;color:#475569;margin-top:4px">${n.content.slice(0,160)}${n.content.length>160?"…":""}</div>`:""}
      </div>`;
    }).join("");
  }
  const mets = j.metrics||[];
  if(mets.length){
    const byM = {};
    mets.forEach(m=>{ (byM[m.metric]=byM[m.metric]||[]).push(m); });
    el("dhMetrics").innerHTML = Object.keys(byM).map(k=>{
      const arr = byM[k].slice().sort((a,b)=>(a.date||"").localeCompare(b.date||""));
      const spark = arr.map(m=>`<span class="chip">${m.date.slice(5)} ${m.value}${m.unit||""}</span>`).join(" → ");
      return `<div style="margin-bottom:6px"><b>${k}</b><div class="chips" style="margin-top:3px">${spark}</div></div>`;
    }).join("");
  }
}

async function collectData(){
  const code = curCode();
  if(!code){ toast("请先分析一只股票"); return; }
  const btn = el("dhCollectBtn"); if(btn){ btn.disabled=true; btn.textContent="采集中…"; }
  el("dhStatus").innerHTML = "<p class='loading'>正在抓取东方财富新闻与研报…</p>";
  try{
    const r = await fetch(API+"/api/data/collect", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({code:code, market:(CURRENT&&CURRENT.data&&CURRENT.data.market)||"",
                            name:(CURRENT&&CURRENT.data&&CURRENT.data.name)||""})
    });
    const j = await r.json();
    if(j.detail) throw new Error(j.detail);
    el("dhStatus").innerHTML = `<p class="msg" style="color:#16a34a">✓ 抓取 ${j.fetched} 条，新增入库 ${j.inserted} 条（重复自动跳过）${j.message?"　"+j.message:""}</p>`;
    loadDataHub();
  }catch(e){ el("dhStatus").innerHTML = `<p class='msg err'>✗ ${e.message}</p>`; }
  finally{ if(btn){ btn.disabled=false; btn.textContent="📥 采集新闻/研报"; } }
}

async function addDataNote(){
  const code = curCode();
  const title = el("dhTitle").value.trim(), content = el("dhContent").value.trim();
  if(!code){ toast("请先分析一只股票"); return; }
  if(!title && !content){ toast("请填写标题或内容"); return; }
  try{
    const r = await fetch(API+"/api/data/note", {method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({code:code, title:title, content:content, date:el("dhDate").value,
                           source:el("dhSource").value.trim(), url:el("dhUrl").value.trim()})});
    const j = await r.json();
    if(j.detail) throw new Error(j.detail);
    toast("已存入证据库（情绪：" + (j.sentiment||"中性") + "）");
    el("dhTitle").value=""; el("dhContent").value=""; el("dhUrl").value="";
    loadDataHub();
  }catch(e){ toast("保存失败："+e.message); }
}

async function addDataMetric(){
  const code = curCode();
  const metric = el("dhMetric").value.trim(), value = el("dhValue").value;
  if(!code){ toast("请先分析一只股票"); return; }
  if(!metric || value===""){ toast("请填写指标名与数值"); return; }
  try{
    const r = await fetch(API+"/api/data/metric", {method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({code:code, metric:metric, value:parseFloat(value),
                           unit:el("dhUnit").value.trim(), date:el("dhMDate").value})});
    const j = await r.json();
    if(j.detail) throw new Error(j.detail);
    toast("已记录指标");
    el("dhValue").value=""; el("dhMetric").value="";
    loadDataHub();
  }catch(e){ toast("保存失败："+e.message); }
}

/* ---------------- 10 角辩论庭 ---------------- */
function renderDebate(r){
  const p = r.prefailure;
  if(!p){ el("prefailSection")?.classList.add("hidden"); el("debate").innerHTML=""; el("arbitrator").innerHTML=""; el("weightedVote").innerHTML=""; return; }
  el("prefailSection")?.classList.remove("hidden");
  el("prefailSrc").textContent = p.source==='deepseek'?'由 DeepSeek 分饰 10 角（含仲裁官）':'本地模板 10 角（DeepSeek 暂不可用：未配置 Key 或账户余额不足）';
  let grid="";
  (p.roles||[]).forEach(role=>{
    const sb = role.stance==='看涨'?'<span class="badge red">看涨</span>': role.stance==='看空'?'<span class="badge green">看空</span>': role.stance==='风控'?'<span class="badge gray">风控</span>':'<span class="badge gray">中性</span>';
    grid+=`<div class="role-card"><div class="role-name">${role.name}</div><div class="stance">${sb}</div><div class="arg">${role.argument}</div></div>`;
  });
  el("debate").innerHTML = grid;

  const arb = p.arbitrator||{};
  const cd = arb.consensus_distribution||{};
  const bull = cd.bullish_pct!=null?cd.bullish_pct:0;
  const bear = cd.bearish_pct!=null?cd.bearish_pct:0;
  const diverg = (arb.key_divergences||[]).map(d=>`<li>${d}</li>`).join("") || "<li>—</li>";
  el("arbitrator").innerHTML = `
    <p>${arb.summary||''}</p>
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
    <p class="msg">${wv.note||''}</p>`;
}

/* ---------------- 自主学习闭环 ---------------- */
function renderLearning(r){
  const L = r.learning;
  if(!L){ el("learnSection")?.classList.add("hidden"); el("learning").innerHTML=""; return; }
  el("learnSection")?.classList.remove("hidden");
  const reg = L.regime||{};
  const boost = reg.leverage_risk_boost ? ` <span class="badge red">⚠ 高杠杆风险权重上调</span>` : '';
  const strat = L.recommended_strategy;
  const stratHtml = strat ? `<div class="scenario-card neu"><div class="name">当前 Regime 推荐策略</div><div class="price" style="font-size:16px">${strat.name}</div><div class="name">胜率 ${(strat.win_rate*100).toFixed(0)}% · 已用 ${strat.use_count} 次</div></div>` : `<p class="msg">无推荐策略。</p>`;
  const alerts = (L.threshold_alerts||[]).map(a=>{
    const cls = a.level==='danger'?'vwarn':a.level==='warn'?'vwarn':'vok';
    return `<li class="${cls}"><b>${a.metric}</b>：${a.msg}</li>`;
  }).join("") || '<li class="vok">当前未触发核心预警阈值。</li>';
  const strRows = (L.strategies||[]).map(s=>`<tr><td>${s.name}</td><td>${s.regime_tag}</td><td>${(s.win_rate*100).toFixed(0)}%</td><td>${s.use_count}</td></tr>`).join("");
  const qc = L.quarterly_recompute||{};
  const diff = qc.diff;
  const diffHtml = diff ? `P50 ${fmt(diff.prev_p50)} → ${fmt(diff.cur_p50)}（${diff.p50_change_pct>0?'+':''}${diff.p50_change_pct}%）` : '首次分析，暂无历史快照可对比。';
  const fs = L.feedback_stats||{};
  el("learning").innerHTML = `
    <div class="card">
      <div class="kpis">
        <div class="kpi"><div class="label">宏观 Regime</div><div class="val" style="font-size:15px">${reg.label||'—'}${boost}</div></div>
        <div class="kpi"><div class="label">Regime 风险备注</div><div class="val" style="font-size:12px;font-weight:600">${reg.risk_note||'—'}</div></div>
      </div>
      <p class="msg">${stratHtml}</p>
      <div class="grid cols-2" style="margin-top:6px">
        <div><div class="sub-h">🚨 预警阈值监控</div><ul class="vlog-list">${alerts}</ul></div>
        <div><div class="sub-h">📚 策略库（按 Regime 排序）</div><table class="mini-table"><thead><tr><th>策略</th><th>适用</th><th>胜率</th><th>使用</th></tr></thead><tbody>${strRows||'<tr><td colspan="4">—</td></tr>'}</tbody></table></div>
      </div>
      <div class="grid cols-2" style="margin-top:12px">
        <div class="scenario-card neu"><div class="name">季度重算对比</div><div class="price" style="font-size:14px">${diffHtml}</div></div>
        <div class="scenario-card neu"><div class="name">决策反馈统计</div><div class="price" style="font-size:14px">样本 ${fs.total||0} · 胜率 ${fs.win_rate!=null?(fs.win_rate*100).toFixed(0)+'%':'—'} · 均收益 ${fs.avg_pnl!=null?fmt(fs.avg_pnl,1)+'%':'—'}</div></div>
      </div>
      <p class="msg">${qc.note||''}</p>
    </div>`;
}

/* ---------------- IDOS 报告 ---------------- */
function renderReport(r){
  if(r.idos_report){
    el("reportSection")?.classList.remove("hidden");
    el("reportSrc").textContent = r.idos_report.source==='deepseek'?'由 DeepSeek 实时生成':'本地模板生成（DeepSeek 暂不可用：未配置 Key 或账户余额不足）';
    el("report").innerHTML = mdToHtml(r.idos_report.report);
  } else {
    el("reportSection")?.classList.add("hidden");
    el("report").innerHTML = "";
  }
}

/* ---------------- 操作 ---------------- */
async function analyze(){
  const code=el("codeInput").value.trim();
  if(!code){ toast("请输入股票代码"); return; }
  const mode = el("modeSeg").dataset.mode || "full";
  const fd=new FormData();
  fd.append("code",code); fd.append("mode",mode);
  fd.append("include_ai","true"); fd.append("include_prefailure","true");
  const f=el("fileInput").files[0]; if(f) fd.append("file",f);
  el("loading").classList.remove("hidden");
  el("results").classList.add("hidden");
  if(MC_CHART){ MC_CHART.dispose(); MC_CHART=null; }
  try{
    const resp=await fetch(API+"/api/stock/analyze",{method:"POST",body:fd});
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"分析失败"); }
    const r=await resp.json();
    el("loading").classList.add("hidden");
    renderResult(r);
  }catch(e){ el("loading").classList.add("hidden"); toast("错误："+e.message); }
}

async function saveHistory(code,model,payload){
  try{ await fetch(API+"/api/stock/save",{method:"POST",headers:{"Authorization":"Bearer "+TOKEN,"Content-Type":"application/json"},body:JSON.stringify({code,model,payload})}); }catch(e){}
}

async function downloadPdf(){
  if(!CURRENT){ toast("请先完成一次分析"); return; }
  const btn=el("pdfBtn");
  const old=btn.textContent; btn.textContent="⏳ 生成中…"; btn.disabled=true;
  try{
    const resp=await fetch(API+"/api/stock/report/pdf",{
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify(CURRENT)
    });
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"生成失败"); }
    const blob=await resp.blob();
    const url=URL.createObjectURL(blob);
    const a=document.createElement("a");
    a.href=url; a.download=`IDOS_${CURRENT.data.code}.pdf`;
    document.body.appendChild(a); a.click(); a.remove();
    URL.revokeObjectURL(url);
    toast("PDF 已生成并开始下载");
  }catch(e){ toast("错误："+e.message); }
  finally{ btn.textContent=old; btn.disabled=false; }
}

async function loadSamples(){
  try{
    const r=await fetch(API+"/api/samples"); const j=await r.json();
    el("samples").innerHTML = j.samples.map(s=>`<span class="sample-chip" onclick="el('codeInput').value='${s.code}'">${s.name} ${s.code}</span>`).join("");
  }catch(e){}
}

/* ---------------- 认证 ---------------- */
function showAuth(tab){
  el("authModal").classList.add("show");
  el("authTitle").textContent = tab==="login"?"登录账户":"注册账户";
  el("authTab").value=tab;
}
function closeAuth(){ el("authModal").classList.remove("show"); }
async function submitAuth(){
  const tab=el("authTab").value;
  const u=el("authUser").value.trim(), p=el("authPwd").value;
  if(!u||!p){ el("authMsg").className="msg err"; el("authMsg").textContent="请输入用户名与密码"; return; }
  const fd=new FormData(); fd.append("username",u); fd.append("password",p);
  const resp=await fetch(API+"/api/auth/"+tab,{method:"POST",body:fd});
  const j=await resp.json();
  if(j.ok){ TOKEN=j.token; localStorage.setItem("idos_token",TOKEN); el("authMsg").className="msg ok"; el("authMsg").textContent="成功！"; updateAuthUI(); setTimeout(closeAuth,600); }
  else { el("authMsg").className="msg err"; el("authMsg").textContent=j.msg||"失败"; }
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
    const j=await resp.json();
    el("payQr").innerHTML = `<img alt="pay qr" src="${j.qr_svg}" style="width:220px;height:220px;border:1px solid var(--line);border-radius:10px"/>` || j.qr_svg;
    el("payNote").textContent=j.note;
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
  try{
    const code = curCode(); if(!code) return {};
    const r = await fetch(`${API}/api/data/summary?code=${encodeURIComponent(code)}&days=180`);
    if(r.ok){
      const j = await r.json();
      window.__LAST_DS__ = j;
      return j;
    }
  }catch(e){ console.warn("data summary failed", e); }
  return {};
}

async function loadExperts(){
  const btn=el("expLoadBtn");
  btn.disabled=true; btn.textContent="⏳ 召集专家…";
  el("expStatus").textContent="";
  try{
    // 0. 保证宏观快照已加载（专家证据链依赖真实 GDP/CPI/PMI）
    await ensureEconomy();
    // 1. 拉大师清单
    const r = await fetch(API+"/api/experts/masters");
    const j = await r.json();
    if(j.error){ throw new Error(j.error); }
    EXP = { masters: j.masters, kb_stats: j.kb_stats };
    el("expKbTag").textContent = `RAG 知识库 ${j.kb_stats.total} 条 / 大师 ${Object.keys(j.kb_stats.masters).length} 位`;
    // 大师卡片
    el("expMasters").innerHTML = `<div class="debate-grid">${j.masters.map(m=>`
      <div class="debate-card">
        <h4>${m.emoji} ${m.name}</h4>
        <p class="msg">${m.tagline}</p>
        <p style="font-size:11px;color:#94a3b8">📚 ${m.quotes} 条语录</p>
      </div>`).join("")}</div>`;
    // 单大师按钮
    el("expMasterBtns").innerHTML = j.masters.map(m=>
      `<button class="btn sm" onclick="runSingleMaster('${m.key}')">${m.emoji} ${m.name}</button>`
    ).join("");

    // 2. 拉 7 步流水线结果
    const eco = window.__LAST_ECON__ || {};
    const cn = (eco.clock||[]).find(c=>c.region==="CN") || {};
    const us = (eco.clock||[]).find(c=>c.region==="US") || {};
    const fin = CURRENT?.data?.financials || {};
    const stock = {
      basic: Object.assign({product: CURRENT?.data?.sector || "?"}, CURRENT?.data?.basic || {}),
      financials: {
        roe: fin.roe, pe_ttm: fin.pe_ttm, pb: fin.pb, div_yield: fin.div_yield,
        gross_margin: fin.gross_margin, net_margin: fin.net_margin,
        debt_ratio: fin.debt_ratio, fcf: fin.fcf,
        customer_concentration: fin.customer_concentration || "?",
        capital_allocation_score: fin.capital_allocation_score || 5.0,
        revenue_growth: fin.revenue_growth,
        net_income_growth: fin.net_income_growth,
        operating_margin: fin.operating_margin,
      },
      valuation: CURRENT?.valuation || {},
      prefailure: CURRENT?.prefailure || {},
      economy: {
        phase_cn: CURRENT?.economy?.phase_cn || cn.phase || "复苏",
        phase_us: CURRENT?.economy?.phase_us || us.phase || "过热",
        ind_impact: window.__LAST_SCEN__?.industry_impacts?.find(x=>x.industry===(CURRENT?.data?.sector||""))?.impact ?? 0,
      },
      economy_snap: eco.snapshot || {},
      data_summary: await ensureDataSummary(),
    };
    const cr = await fetch(API+"/api/experts/council", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify(stock)
    });
    const cj = await cr.json();
    if(cj.detail){ throw new Error(cj.detail); }
    renderExperts(cj);
    el("expBody").style.display="";
    el("expStatus").innerHTML = `<span style="color:#16a34a">✓ 流水线完成，耗时 ${cj.elapsed_ms} ms</span>`;
  }catch(e){
    el("expStatus").innerHTML = `<span style="color:#dc2626">✗ 加载失败：${e.message}</span>`;
  }finally{
    btn.disabled=false; btn.textContent="🧠 重新召集专家";
  }
}

function renderExperts(j){
  // 渲染 evidence_chain 通用函数
  const renderChain = (arr, open=false)=>{
    if(!arr || !arr.length) return '<p style="font-size:11px;color:#94a3b8">暂无结构化证据</p>';
    return `<details ${open?'open':''}><summary style="font-size:12px">证据链 (${arr.length} 条)</summary>
      <div style="margin-top:6px">${arr.map(e=>{
        const src = e.source || '?';
        const srcHtml = e.source_url
          ? `<a href="${e.source_url}" target="_blank" rel="noopener" style="color:#2563eb;text-decoration:underline">${src} ↗</a>`
          : src;
        const sc=e.source_credibility!=null?Math.round(e.source_credibility*100):'?';const dq=e.data_quality!=null?Math.round(e.data_quality*100):'?';const ls=e.logic_strength!=null?Math.round(e.logic_strength*100):'?';const cr=e.conflict_risk!=null?Math.round(e.conflict_risk*100):'?';
        return `<div style="border-left:3px solid #cbd5e1;padding-left:8px;margin:6px 0">
          <div style="font-size:12px"><b>${e.claim || '论断'}</b></div>
          <div style="font-size:11px;color:#475569">指标：${e.indicator || '?'} · 值：${e.value != null ? e.value : '—'}</div>
          <div style="font-size:11px;color:#64748b;margin:3px 0">${e.reasoning || ''}</div>
          <div style="font-size:10px;color:#94a3b8">来源：${srcHtml} · 可信度 ${sc}% · 数据质量 ${dq}% · 逻辑强度 ${ls}% · 冲突风险 ${cr}%</div>
        </div>`;
      }).join('')}</div></details>`;
  };
  const renderAudit = (audit)=>{
    if(!audit) return '';
    return `<details><summary style="font-size:12px;color:#475569">证据审查：${audit.conflict_flag || '—'} · 来源 ${Math.round((audit.avg_source_credibility||0)*100)}% · 逻辑 ${Math.round((audit.avg_logic_strength||0)*100)}%</summary>
      <p style="font-size:11px;color:#64748b">${audit.audit_summary || ''}</p></details>`;
  };
  const renderDerivation = (d)=>{
    if(!d) return '';
    return `<p style="font-size:10px;color:#94a3b8;margin-top:4px">${d.confidence_derivation || d.weight_derivation || ''}</p>`;
  };

  // 6 分析师
  const analysts = j.analysts || {};
  const roleMap = {
    fundamental:"📊 基本面", technical:"📈 技术/估值", sentiment:"💬 情绪",
    industry_chain:"🔗 产业链", macro:"🌐 宏观", news:"📰 事件"
  };
  el("expAnalysts").innerHTML = Object.entries(analysts).map(([k,a])=>{
    const v = a.verdict || "?";
    const c = v==="BUY" ? "#16a34a" : v==="SELL"||v==="AVOID" ? "#dc2626" : "#ca8a04";
    const models = (a.models_used||[]).join(" / ");
    return `<div class="debate-card">
      <h4>${roleMap[k]||k}</h4>
      <p><span class="verdict ${v.toLowerCase()}" style="color:${c}">${v}</span> · 置信 ${a.confidence||0}% · 证据 ${(a.evidence_chain||[]).length}</p>
      <p style="font-size:12px">${a.thesis||""}</p>
      <p style="font-size:10px;color:#64748b">模型：${models||'—'}</p>
      ${renderDerivation(a)}
      ${renderAudit(a.evidence_audit)}
      ${renderChain(a.evidence_chain)}
    </div>`;
  }).join("");

  // 多空
  const bull = j.research_bull || {};
  el("expBull").innerHTML = `<p><b>权重 ${bull.weight||0}</b> vs 空头 ${bull.bear_weight||0}</p>
    <p style="font-size:13px">${bull.thesis||""}</p>
    ${renderDerivation(bull)}
    ${renderAudit(bull.evidence_audit)}
    ${renderChain(bull.evidence_chain)}`;
  const bear = j.research_bear || {};
  el("expBear").innerHTML = `<p><b>权重 ${bear.weight||0}</b> vs 多头 ${bull.weight||0}</p>
    <p style="font-size:13px">${bear.thesis||""}</p>
    ${renderDerivation(bear)}
    ${renderAudit(bear.evidence_audit)}
    ${renderChain(bear.evidence_chain)}`;

  // 交易员
  const tr = j.trader || {};
  el("expTrader").innerHTML = `
    <p>行动：<b style="color:#1e40af;font-size:16px">${tr.action||"?"}</b> · 仓位 ${tr.position_size||"?"} · 置信 ${tr.confidence||0}%</p>
    <p style="font-size:12px">${tr.thesis||""}</p>
    ${renderDerivation(tr)}
    ${renderChain(tr.evidence_chain)}
    <p style="font-size:11px;color:#94a3b8">⛔ 止损 ${tr.stop_loss_pct||0}% · 🎯 止盈 ${(tr.take_profit_pct||0).toFixed(1)}%</p>`;

  // 风控
  const rk = j.risk_debate || {};
  const renderRisk = (o,col)=>(o?`
    <div class="risk-row"><b style="color:${col}">${o.verdict || '?'} ·</b> ${o.thesis||""}</div>
    ${renderChain(o.evidence_chain)}`:'<div class="risk-row">—</div>');
  el("expRisk").innerHTML = `
    ${renderRisk(rk.aggressive, "#dc2626")}
    ${renderRisk(rk.moderate, "#ca8a04")}
    ${renderRisk(rk.conservative, "#16a34a")}`;

  // 最终决策
  const d = j.decision || {};
  const v = d.verdict || "?";
  const c = v==="BUY" ? "#22c55e" : v==="SELL"||v==="AVOID" ? "#f87171" : "#fbbf24";
  el("expDecision").innerHTML = `
    <h2 style="color:${c};font-size:36px;margin:0">${v}</h2>
    <p style="font-size:18px">置信 ${d.confidence||0}% · 仓位上限 ${d.position_size||"?"}</p>
    <p style="font-size:14px;line-height:1.6;margin-top:12px">${d.thesis||""}</p>
    ${renderDerivation(d)}
    <p style="font-size:11px;color:#cbd5e1;margin-top:8px">共识强度 ${d.consensus_strength||0} · 分析师综合信号 ${d.analyst_signal||0}</p>`;
}

async function runSingleMaster(key){
  const eco = await ensureEconomy();
  const cn = (eco.clock||[]).find(c=>c.region==="CN") || {};
  const fin = CURRENT?.data?.financials || {};
  const stock = {
    basic: Object.assign({product: CURRENT?.data?.sector || "?"}, CURRENT?.data?.basic || {}),
    financials: {
      roe: fin.roe, pe_ttm: fin.pe_ttm, pb: fin.pb, div_yield: fin.div_yield,
      gross_margin: fin.gross_margin, net_margin: fin.net_margin,
      debt_ratio: fin.debt_ratio, fcf: fin.fcf,
      customer_concentration: fin.customer_concentration || "?",
      capital_allocation_score: fin.capital_allocation_score || 5.0,
    },
    valuation: CURRENT?.valuation || {},
    prefailure: CURRENT?.prefailure || {},
    economy: { phase_cn: cn.phase || "复苏" },
    economy_snap: eco.snapshot || {},
  };
  el("expSingleResult").innerHTML = `<p class="msg">⏳ 调用 ${key} 思考中…</p>`;
  try{
    const r = await fetch(API+`/api/experts/master/${key}`, {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({...stock, use_llm:true})
    });
    const j = await r.json();
    if(j.detail){ throw new Error(j.detail); }
    const o = j.output || {};
    const v = o.verdict || "?";
    const color = v==="BUY" ? "#16a34a" : v==="SELL"||v==="AVOID" ? "#dc2626" : "#ca8a04";
    const chain = (o.evidence_chain||[]).map(e=>{
      const sc=e.source_credibility!=null?Math.round(e.source_credibility*100):'?';const dq=e.data_quality!=null?Math.round(e.data_quality*100):'?';const ls=e.logic_strength!=null?Math.round(e.logic_strength*100):'?';const cr=e.conflict_risk!=null?Math.round(e.conflict_risk*100):'?';
      const srcHtml = e.source_url
        ? `<a href="${e.source_url}" target="_blank" rel="noopener" style="color:#2563eb;text-decoration:underline">${e.source||'?'} ↗</a>`
        : (e.source||'?');
      return `<li style="margin:4px 0"><b>${e.claim||'?'}</b> · ${e.indicator||'?'}=${e.value!=null?e.value:'—'}<br><span style="font-size:11px;color:#64748b">${e.reasoning||''}</span><br><span style="font-size:10px;color:#94a3b8">来源 ${srcHtml} · 可信 ${sc}% / 数据 ${dq}% / 逻辑 ${ls}% / 冲突 ${cr}%</span></li>`;
    }).join('');
    const audit=o.evidence_audit||{};
    el("expSingleResult").innerHTML = `
      <div class="card" style="border-left:4px solid ${color};margin-top:12px">
        <h4>${j.emoji} ${j.name} <span class="tag">${j.source||"本地"}</span></h4>
        <p><b style="color:${color};font-size:20px">${v}</b> · 置信 ${o.confidence||0}%</p>
        <p style="font-size:10px;color:#94a3b8">${o.confidence_derivation||''}</p>
        <p style="font-size:13px;line-height:1.6">${o.thesis||""}</p>
        <p style="font-size:11px;color:#64748b">模型：${(o.multidisciplinary_models||o.models_used||[]).join(' · ')||'—'}</p>
        <details open><summary>证据链 (${(o.evidence_chain||[]).length} 条)</summary>
          <ul>${chain}</ul></details>
        <details><summary>证据审查：${audit.conflict_flag||'—'} · 来源 ${Math.round((audit.avg_source_credibility||0)*100)}% · 逻辑 ${Math.round((audit.avg_logic_strength||0)*100)}%</summary>
          <p style="font-size:11px;color:#64748b">${audit.audit_summary||''}</p></details>
        <details><summary>风险</summary>
          <ul>${(o.risks||[]).map(e=>`<li>${e}</li>`).join("")}</ul></details>
        ${(o.checklist_pass||[]).length?`<details><summary style="color:#16a34a">✓ 检查清单（${o.checklist_pass.length} 项通过）</summary>
          <ul style="color:#16a34a">${o.checklist_pass.map(e=>`<li>${e}</li>`).join("")}</ul></details>`:""}
        ${(o.checklist_fail||[]).length?`<details><summary style="color:#dc2626">✗ 未通过 (${o.checklist_fail.length})</summary>
          <ul style="color:#dc2626">${o.checklist_fail.map(e=>`<li>${e}</li>`).join("")}</ul></details>`:""}
        <details><summary>RAG 检索证据 (${(j.rag_hits||[]).length} 条)</summary>
          <ul style="font-size:11px;color:#94a3b8">${(j.rag_hits||[]).map(h=>`<li>[${h.kind}/${h.expert}/${h.topic}] ${h.content}</li>`).join("")}</ul></details>
        <p style="font-size:14px;color:#475569;margin-top:8px;border-top:1px dashed #cbd5e1;padding-top:6px"><b>一句话：</b>${o.one_line||""}</p>
      </div>`;
  }catch(e){
    el("expSingleResult").innerHTML = `<p class="msg err">✗ 失败：${e.message}</p>`;
  }
}

/* ---------------- 经济观测表 · 动态经济模型 ---------------- */
async function loadEconomy(){
  const btn=el("ecoLoadBtn");
  el("econStatus").innerHTML='<p class="loading">拉取宏观数据并运行三模型集成预测（约10秒）…</p>';
  if(btn) btn.disabled=true;
  try{
    const resp=await fetch(API+"/api/economy/dashboard");
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"加载失败"); }
    ECON=await resp.json();
    window.__LAST_ECON__ = ECON;
    renderEconomy(ECON);
  }catch(e){
    el("econStatus").innerHTML=`<p class="msg err">${e.message}</p>`;
    if(btn) btn.disabled=false;
    return;
  }
  el("econStatus").innerHTML="";
  el("econLoadCard").style.display="none";
  el("econBody").style.display="";
  if(btn) btn.disabled=false;
}

function renderEconomy(j){
  // 1) 实时宏观面板
  const snap=j.snapshot||{};
  let snapHtml="";
  for(const region in snap){
    const kpis=Object.keys(snap[region]).map(k=>{
      const v=snap[region][k];
      return `<div class="kpi"><div class="label">${k}</div><div class="val">${v==null?'—':fmt(v,2)}</div></div>`;
    }).join("");
    snapHtml+=`<div style="margin-bottom:6px"><b>${region}</b></div><div class="kpis">${kpis}</div>`;
  }
  el("econSnapshot").innerHTML=snapHtml+
    `<p class="msg">数据源：${(j.source||[]).join("；")}　更新：${j.as_of||'—'}<br>${j.baseline_note||''}</p>`;
  el("econAsOf").textContent="更新 "+(j.as_of||"");

  // 2) 美林时钟
  drawClockChart(j.clock||[]);
  const clockRows=(j.clock||[]).map(c=>`
    <div class="kpi"><div class="label">${c.region} · ${c.phase}</div>
      <div class="val" style="font-size:18px">${c.phase}</div>
      <div class="sub">增长 ${fmt(c.growth,1)}% (z ${fmt(c.growth_z,1)}) · 通胀 ${fmt(c.inflation,1)}% (z ${fmt(c.inflation_z,1)})</div>
      <div class="sub">超配 <b style="color:#dc2626">${c.overweight}</b> / 低配 <b style="color:#16a34a">${c.underweight}</b></div>
      <div class="sub" style="margin-top:6px;color:#475569;line-height:1.5">${c.phase_advice||c.logic}</div>
    </div>`).join("");
  el("econClockText").innerHTML=`<div class="kpis">${clockRows}</div>
    <p class="msg">${(j.clock||[]).map(c=>`<b>${c.region} · ${c.phase}</b>：${c.phase_advice||c.logic}`).join("<br>")}</p>`;
  const cn=(j.clock||[])[0]||{};
  el("econPhaseTag").textContent="当前中国周期："+(cn.phase||"—")+" · 因子权重动态调整";

  // 3) 预测表
  const fr=(j.forecasts||[]).map(f=>{
    const hasF=f.forecast!=null;
    const dis=f.disagreement!=null? (f.disagreement*100).toFixed(1)+"%":"—";
    const disCls=(f.disagreement||0)>0.3?"style='color:#b45309;font-weight:600'":"";
    const w=f.weights? Object.entries(f.weights).map(([k,v])=>k+" "+Math.round(v*100)+"%").join(" · "):"—";
    const target = f.target_date ? `<span class="tag" style="font-size:10px">${f.target_date}</span>` : '—';
    return `<tr><td>${f.name} ${target}</td><td>${fmt(f.current,2)}</td>
      <td><b>${hasF? fmt(f.forecast,2):'—'}</b></td>
      <td>${hasF? "["+fmt(f.lo,2)+", "+fmt(f.hi,2)+"]":'—'}</td>
      <td ${disCls}>${hasF? dis:'—'}</td><td>${w}</td><td>${f.note||f.family||''}</td></tr>`;
  }).join("");
  el("econForecast").innerHTML=`
    <table class="mini-table"><thead><tr><th>指标·目标期</th><th>当前</th><th>预测</th><th>80%区间</th><th>分歧度</th><th>模型权重</th><th>说明</th></tr></thead><tbody>${fr}</tbody></table>
    <p class="msg">目标期 = 以当前日期为起点、按指标频率（月/季度）推算的预测终点；分歧度 = 各模型预测的离散程度，越大代表未来不确定性越高。</p>`;

  // 4) 因子暴露热力图 + 冲击映射
  drawBetaHeat(j.betas||{});
  const shocks=(j.shock_map||[]).map(s=>`
    <tr><td><b>${s.event}</b></td><td style="color:#dc2626">${(s.good||[]).join("、")||"—"}</td>
    <td style="color:#16a34a">${(s.bad||[]).join("、")||"—"}</td><td>${s.logic}</td></tr>`).join("");
  el("econShock").innerHTML=`<table class="mini-table"><thead><tr><th>宏观事件</th><th>利好行业</th><th>利空行业</th><th>传导逻辑</th></tr></thead><tbody>${shocks}</tbody></table>`;

  // 5) 预设情景按钮
  const pr=Object.keys(j.presets||{}).map(k=>
    `<button class="btn sm ghost" onclick="applyPreset('${k}')" title="${j.presets[k].desc}">${k}</button>`).join("");
  el("econPresets").innerHTML="预设："+pr;
}

function drawClockChart(clock){
  const dom=el("econClock"); if(!dom) return;
  if(ECO_CHARTS.clock){ ECO_CHARTS.clock.dispose(); }
  ECO_CHARTS.clock=echarts.init(dom,null,{renderer:"svg"});
  const quads=[
    {name:"滞胀（现金）", x:0, y:0, color:"#fde8e8"},
    {name:"过热（商品）", x:1, y:0, color:"#fef3c7"},
    {name:"衰退（债券）", x:0, y:1, color:"#e0f2fe"},
    {name:"复苏（股票）", x:1, y:1, color:"#dcfce7"},
  ];
  // ECharts markArea: 每个区域是两个角点，name/样式放在第一个点
  const areas=[
    [{name:"滞胀 · 现金",xAxis:-3,yAxis:0,itemStyle:{color:"#fde8e8"},label:{show:true,fontSize:12,position:"inside"}},
     {xAxis:0,yAxis:3}],
    [{name:"过热 · 商品",xAxis:0,yAxis:0,itemStyle:{color:"#fef3c7"},label:{show:true,fontSize:12,position:"inside"}},
     {xAxis:3,yAxis:3}],
    [{name:"衰退 · 债券",xAxis:-3,yAxis:-3,itemStyle:{color:"#e0f2fe"},label:{show:true,fontSize:12,position:"inside"}},
     {xAxis:0,yAxis:0}],
    [{name:"复苏 · 股票",xAxis:0,yAxis:-3,itemStyle:{color:"#dcfce7"},label:{show:true,fontSize:12,position:"inside"}},
     {xAxis:3,yAxis:0}],
  ];
  const pts=clock.map((c,i)=>({
    value:[Math.max(-2.5,Math.min(2.5,c.growth_z)), Math.max(-2.5,Math.min(2.5,c.inflation_z)), c.region+" · "+c.phase],
    name:c.region, symbolSize:18, itemStyle:{color:i===0?"#dc2626":"#2563eb"},
    label:{show:true,formatter:c.region,position:"top",fontWeight:"bold",color:i===0?"#dc2626":"#2563eb"}
  }));
  ECO_CHARTS.clock.setOption({
    grid:{left:50,right:20,top:30,bottom:40},
    tooltip:{formatter:p=>p.data? p.data.value[2]:""},
    xAxis:{min:-2.5,max:2.5,name:"增长动能 z",nameLocation:"middle",nameGap:25,axisLabel:{fontSize:11},splitLine:{show:false}},
    yAxis:{min:-2.5,max:2.5,name:"通胀动能 z",axisLabel:{fontSize:11},splitLine:{show:false}},
    series:[{type:"scatter",data:pts,markArea:{silent:true,data:areas}}]
  });
}

function drawBetaHeat(betas){
  const dom=el("econHeat"); if(!dom) return;
  if(ECO_CHARTS.heat){ ECO_CHARTS.heat.dispose(); }
  ECO_CHARTS.heat=echarts.init(dom,null,{renderer:"svg"});
  const inds=Object.keys(betas), factors=["gdp","cpi","rate","fx"];
  const fnames={gdp:"GDP",cpi:"CPI",rate:"利率(100bp)",fx:"汇率"};
  const data=[];
  inds.forEach((ind,y)=>factors.forEach((f,x)=>{
    data.push([x,y,betas[ind][f]]);
  }));
  ECO_CHARTS.heat.setOption({
    grid:{left:110,right:80,top:20,bottom:40},
    tooltip:{position:"top",formatter:p=>{
      const b=betas[inds[p.value[1]]];
      return `${inds[p.value[1]]} · ${fnames[factors[p.value[0]]]}<br/>β = ${p.value[2]}　综合敏感性：${b.sens}`;
    }},
    xAxis:{type:"category",data:Object.values(fnames),axisLabel:{fontSize:11},splitArea:{show:true}},
    yAxis:{type:"category",data:inds,axisLabel:{fontSize:11},inverse:true},
    visualMap:{min:-1.5,max:1.5,calculable:true,orient:"vertical",right:0,top:"center",
      inRange:{color:["#16a34a","#e2e8f0","#dc2626"]},  // 绿=受损 红=受益
      textStyle:{fontSize:10}},
    series:[{type:"heatmap",data:data,label:{show:true,fontSize:10,formatter:p=>p.value[2]},
      itemStyle:{borderColor:"#fff",borderWidth:2}}]
  });
}

function applyPreset(name){
  const p=ECON && ECON.presets && ECON.presets[name];
  if(!p) return;
  const i=p.inputs||{};
  el("eGdp").value=i.gdp_delta||0; el("eGdpV").textContent=(i.gdp_delta||0);
  el("eCpi").value=i.cpi_delta||0; el("eCpiV").textContent=(i.cpi_delta||0);
  el("eRate").value=i.rate_bp||0; el("eRateV").textContent=(i.rate_bp||0);
  el("eFx").value=i.fx_pct||0; el("eFxV").textContent=(i.fx_pct||0);
  runScenario(name);
}

function resetScenario(){
  ["eGdp","eCpi","eRate","eFx"].forEach((id,i)=>{
    el(id).value=0; el(id+"V").textContent=["0","0","0","0"][i];
  });
  el("econScenario").innerHTML="";
}

async function runScenario(preset){
  if(!ECON){ toast("请先加载经济驾驶舱"); return; }
  el("econScenario").innerHTML='<p class="loading">推演中：重算行业因子暴露与跨资产信号…</p>';
  const body={
    gdp_delta:parseFloat(el("eGdp").value)||0,
    cpi_delta:parseFloat(el("eCpi").value)||0,
    rate_bp:parseFloat(el("eRate").value)||0,
    fx_pct:parseFloat(el("eFx").value)||0,
  };
  if(preset) body.preset=preset;
  if(CURRENT && CURRENT.data){
    body.sector=CURRENT.data.sector||"";
    body.name=CURRENT.data.name||"";
  }
  try{
    const resp=await fetch(API+"/api/economy/scenario",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    if(!resp.ok){ const e=await resp.json().catch(()=>({detail:resp.statusText})); throw new Error(e.detail||"推演失败"); }
    renderScenario(await resp.json());
  }catch(e){ el("econScenario").innerHTML=`<p class="msg err">${e.message}</p>`; }
}

function renderScenario(s){
  const inp=s.inputs||{};
  window.__LAST_SCEN__ = s;
  el("econPhaseTag").textContent="当前中国周期："+s.phase+" · 因子权重 "+Object.entries(s.phase_weights||{}).map(([k,v])=>k+"×"+v).join(" ");
  // 行业影响横向条形图
  let chartDom=el("econImpactChart");
  if(!chartDom){
    el("econScenario").innerHTML='<div id="econImpactChart" style="width:100%;height:420px"></div><div id="econScenarioText"></div>';
    chartDom=el("econImpactChart");
  }
  if(ECO_CHARTS.impact){ ECO_CHARTS.impact.dispose(); }
  ECO_CHARTS.impact=echarts.init(chartDom,null,{renderer:"svg"});
  const rows=(s.industry_impacts||[]).slice().reverse();
  ECO_CHARTS.impact.setOption({
    grid:{left:110,right:50,top:20,bottom:40},
    tooltip:{formatter:p=>`${p.name}<br/>影响 ${p.value>0?"+":""}${p.value} pp`},
    xAxis:{type:"value",name:"12个月预期超额收益变化 (pp)",axisLabel:{fontSize:11}},
    yAxis:{type:"category",data:rows.map(r=>r.industry),axisLabel:{fontSize:11}},
    series:[{type:"bar",data:rows.map(r=>({
      value:r.impact,
      itemStyle:{color:r.impact>=0?"#dc2626":"#16a34a"}
    })),label:{show:true,position:"right",fontSize:10,formatter:p=>(p.value>0?"+":"")+p.value}}]
  });
  const stock=s.stock;
  const stockHtml=stock?`
    <div class="card" style="border:1px solid var(--accent)">
      <h3>🎯 当前标的映射：${stock.name||stock.sector} <span class="tag">${stock.matched}</span></h3>
      <div class="kpis">
        <div class="kpi"><div class="label">行业β综合影响</div><div class="val" style="color:${stock.impact_pct>=0?"#dc2626":"#16a34a"}">${stock.impact_pct>0?"+":""}${stock.impact_pct} pp</div><div class="sub">未来12个月预期超额收益</div></div>
        <div class="kpi"><div class="label">折现率联动</div><div class="val">${stock.wacc_delta_pp>0?"+":""}${stock.wacc_delta_pp} pp</div><div class="sub">估值端（分母）影响</div></div>
      </div>
      <table class="mini-table"><thead><tr><th>因子</th><th>β</th><th>权重</th><th>贡献 (pp)</th></tr></thead><tbody>
        ${Object.entries(stock.contribution).map(([k,v])=>{
          const b=stock.betas[k]||"—";
          const w=(s.phase_weights||{})[k]||1;
          return `<tr><td>${k.toUpperCase()}</td><td>${b}</td><td>×${w}</td><td>${v>0?"+":""}${v}</td></tr>`;
        }).join("")}
      </tbody></table>
      <p class="msg">${stock.interpret||''}</p>
    </div>`:"";
  const ca=(s.cross_asset||[]).map(a=>`
    <div class="kpi"><div class="label">${a.asset}</div>
      <div class="val" style="color:${a.delta>0.2?"#dc2626":(a.delta<-0.2?"#16a34a":"#64748b")}">${a.signal}</div>
      <div class="sub">${a.delta>0?"+":""}${fmt(a.delta,2)} · ${a.logic}</div></div>`).join("");
  el("econScenarioText").innerHTML=`
    ${stockHtml}
    <div class="section-title">跨资产信号</div>
    <div class="kpis">${ca}</div>
    <p class="msg">政策乘数解读：${(s.policy||{}).note||''}</p>
    <p class="msg warn">输入：GDP ${inp.gdp_delta>0?"+":""}${inp.gdp_delta}pp · CPI ${inp.cpi_delta>0?"+":""}${inp.cpi_delta}pp · 利率 ${inp.rate_bp>0?"+":""}${inp.rate_bp}bp · 人民币 ${inp.fx_pct>0?"贬值":"升值"} ${Math.abs(inp.fx_pct)}%　（β为研究性映射，非投资建议）</p>`;
}

/* ---------------- 全市场主动观测 ---------------- */
async function loadMarketScan(force){
  const btn = el("msScanBtn");
  if(btn){ btn.disabled=true; btn.textContent="扫描中…"; }
  el("msList").innerHTML = `<p class="loading">🔭 正在扫描 A/港/美 观测宇宙（首次约 30-60 秒，结果缓存 6 小时）…</p>`;
  try{
    const r = await fetch(API+"/api/market/scan?force="+(force?1:0)+"&top_n=24");
    const j = await r.json();
    if(j.detail) throw new Error(j.detail);
    renderMarketScan(j);
  }catch(e){
    el("msList").innerHTML = `<p class="msg err">扫描失败：${e.message}</p>`;
  }finally{
    if(btn){ btn.disabled=false; btn.textContent="🔭 扫描全市场买点"; }
  }
}

function renderMarketScan(j){
  const cs = j.candidates||[];
  el("msMeta").textContent = `更新于 ${j.updated_at||''} · 扫描 ${j.scanned||0}/${j.universe_size||0} 只 · ${j.source_note||''}`;
  if(!cs.length){ el("msList").innerHTML = `<p class="msg">未取到候选，请稍后重试。</p>`; return; }
  const rows = cs.map((c,i)=>{
    const mkt = c.market==='HK'?'港股':c.market==='US'?'美股':'A股';
    const cur = c.currency|| (c.market==='HK'?'HKD':c.market==='US'?'USD':'CNY');
    const scoreColor = c.score>=75?'#16a34a':c.score>=60?'#2563eb':c.score>=45?'#d97706':'#dc2626';
    const sig = c.buy_signal ? `<span class="tag" style="background:#16a34a;color:#fff">🟢 买点信号</span>` : '';
    const reasons = (c.reasons||[]).map(x=>`<li>${x}</li>`).join('');
    const flags = (c.flags||[]).map(x=>`<li class="vwarn">${x}</li>`).join('');
    const comp = c.components||{};
    return `<div class="scan-card" onclick="pickScan('${c.code}')">
      <div class="scan-rank">${i+1}</div>
      <div class="scan-main">
        <div class="scan-head"><b>${c.name}</b> <span class="badge gray">${c.code}</span> <span class="tag">${mkt}</span> <span class="tag" style="background:${scoreColor};color:#fff">评级 ${c.grade}</span> ${sig}</div>
        <div class="scan-kpis">
          <span>现价 <b>${fmt(c.price)} ${cur}</b></span>
          <span>PE ${fmt(c.pe_ttm,1)}</span>
          <span>PB ${fmt(c.pb,2)}</span>
          <span>ROE ${fmt(c.roe,1)}%</span>
          <span>股息率 ${fmt(c.dividend_yield,2)}%</span>
          <span>近一日 ${fmt(c.change_pct,2)}%</span>
        </div>
        <div class="scan-score"><div class="scan-bar"><div class="scan-fill" style="width:${c.score}%;background:${scoreColor}"></div></div><span class="scan-score-num">${c.score} 分</span><span class="scan-comp">估值${comp.valuation??'-'} · 质量${comp.quality??'-'} · 时机${comp.timing??'-'}</span></div>
        <ul class="scan-reasons">${reasons}</ul>
        ${flags?`<ul class="scan-flags">${flags}</ul>`:''}
      </div>
    </div>`;
  }).join("");
  el("msList").innerHTML = `<div class="scan-list">${rows}</div>
    <p class="msg">点击任意卡片 → 进入该标的完整 IDOS 分析（估值/辩论/压力测试）。评分越高代表「估值吸引力+质量+入场时机」综合越优，但仍需人工复核，且依赖免费数据源的实时性与完整性。</p>`;
}

async function pickScan(code){
  el("codeInput").value = code;
  el("modeSeg").dataset.mode = "full";
  goStep(0);
  toast("正在加载 "+code+" 的完整分析…");
  await analyze();
}

/* ---------------- 初始化 ---------------- */
window.addEventListener("DOMContentLoaded",()=>{
  updateAuthUI(); loadSamples();
  el("analyzeBtn").onclick=analyze;
  el("modeSeg").querySelectorAll("button").forEach(b=>b.onclick=()=>{ el("modeSeg").dataset.mode=b.dataset.v; el("modeSeg").querySelectorAll("button").forEach(x=>x.classList.remove("active")); b.classList.add("active"); });
  el("fileInput").onchange=()=>{ el("uploadName").textContent = el("fileInput").files[0]? el("fileInput").files[0].name : "上传补充材料（财报/笔记）"; };
  buildWizard();
  window.addEventListener("resize",()=>{ if(MC_CHART) MC_CHART.resize(); });
});
