const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const display=require('../display-format.js');
class Element{
 constructor(){this.children=[];this.style={};this.dataset={};this.value='';this.files=[];this.disabled=false;this._text='';this._html='';const values=new Set();this.classList={add:x=>values.add(x),remove:x=>values.delete(x),contains:x=>values.has(x)};}
 set textContent(s){this._text=String(s??'');this._html='';this.children=[];}get textContent(){return this._text+this.children.map(c=>c.textContent).join('');}
 set innerHTML(s){this._html=s;this._text='';this.children=[];}get innerHTML(){return this._html||this.textContent.replaceAll('&','&amp;').replaceAll('<','&lt;');}
 append(...items){this.children.push(...items);}replaceChildren(...items){this.children=[];this._text='';this.append(...items);}querySelectorAll(){return [];}
}
function harness(){const nodes={},timers=new Map();let now=0;const c={localStorage:{getItem:()=>''},sessionStorage:{setItem(){},getItem:()=>null},window:{addEventListener(){},IDOSDisplay:display},Date:class extends Date{static now(){return now;}},FormData,URL,setTimeout(){},setInterval:fn=>{const id={};timers.set(id,fn);return id;},clearInterval:id=>timers.delete(id),document:{getElementById:id=>nodes[id]??=new Element(),createElement:()=>new Element()}};vm.createContext(c);vm.runInContext(fs.readFileSync(path.join(__dirname,'../app.js'),'utf8'),c);const set=r=>{c.__r=r;vm.runInContext('CURRENT=__r',c);};set(stock());c.el('modeSeg').dataset.mode='quick';return{c,nodes,set,timers,tick:seconds=>{now+=seconds*1000;for(const fn of timers.values())fn();}};}
const stock=()=>({data:{code:'00700',name:'腾讯控股',price:380,currency:'HKD',financial_currency:'CNY',report_date:'2025-12-31',as_of:'2026-10-22'},valuation:{model:'PE',currency:'CNY',price_comparable:false,deterministic_value:490,scenarios:{p50:495},assumptions:{peer_pe:20}},industry_valuation:{models:[{model:'PE',status:'ok'},{model:'DCF',status:'missing'}]}});
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return{promise,resolve,reject};};
test('money and rates use explicit units without rescaling API data or missing values',()=>{
 assert.equal(display.money(3458800000000,'HKD'),'3.46万亿 HKD');assert.equal(display.money(-250000000,'CNY'),'-2.5亿 CNY');assert.equal(display.percent(.09),'9%');assert.equal(display.field('roe',9.97),'9.97%');assert.equal(display.field('shares',120000000),'1.2亿股');assert.equal(display.money(380.4,'HKD',{perShare:true}),'380.4 HKD/股');
 for(const x of [null,undefined,NaN,Infinity]){assert.equal(display.money(x,'CNY'),'—');assert.equal(display.percent(x),'—');}assert.match(display.money(10,'UNKNOWN'),/待核验/);
});
test('summary preserves currency distinction and makes unavailable models explicit',()=>{
 const {c,nodes}=harness();c.renderAnalysisSummary(stock());const html=nodes.analysisSummary.innerHTML;
 for(const text of ['腾讯控股','00700','2025-12-31','380 HKD/股','490 CNY/股','495 CNY/股','待补条件：DCF'])assert.ok(html.includes(text),text);
 assert.doesNotMatch(html,/上行空间|安全边际|NaN/);const r=stock();r.valuation={model:'NONE',selection:{reasons:['股数缺失']}};r.industry_valuation=null;c.renderAnalysisSummary(r);assert.match(nodes.analysisSummary.innerHTML,/估值条件待补|股数缺失/);
});
test('same pending analysis is not submitted twice and controls unlock on failure',async()=>{
 const {c,nodes,timers,tick}=harness(),wait=deferred();c.el('codeInput').value='00700';let count=0;c.fetch=()=>{count++;return wait.promise;};
 const pending=c.analyze();await c.analyze();assert.equal(count,1);assert.equal(nodes.analyzeBtn.disabled,true);tick(46);assert.match(nodes.analysisElapsed.textContent,/46 秒/);assert.equal(nodes.analysisSlow.classList.contains('hidden'),false);
 wait.reject(Error('请求失败'));await pending;assert.equal(nodes.analyzeBtn.disabled,false);assert.equal(timers.size,0);assert.match(nodes.analysisNoticeText.textContent,/请求失败/);
});
test('late analysis completion never stops the newer request clock',async()=>{
 const {c,nodes,timers,tick}=harness(),a=deferred(),b=deferred();let n=0;c.fetch=()=>++n===1?a.promise:b.promise;c.el('codeInput').value='00700';const first=c.analyze();c.el('codeInput').value='600519';const second=c.analyze();a.reject(Error('旧错误'));await first;tick(2);assert.equal(nodes.analyzeBtn.disabled,true);assert.equal(timers.size,1);assert.match(nodes.analysisElapsed.textContent,/2 秒/);
 c.renderResult=()=>{};b.resolve({ok:true,json:async()=>({})});await second;assert.equal(timers.size,0);assert.equal(nodes.analyzeBtn.disabled,false);
});
test('explicit analysis rereads provider data instead of reusing an expired frozen pack',async()=>{
 const {c}=harness();c.el('codeInput').value='00700';c.sessionStorage.getItem=()=>JSON.stringify({code:'00700',research_pack_id:'expired-pack',assumptions:{peer_pe:18},channel:{}});
 let sent;c.fetch=async(url,options)=>{sent=options.body;return{ok:true,json:async()=>({})};};c.renderResult=()=>{};
 await c.analyze();assert.equal(sent.has('research_pack_id'),false);assert.equal(JSON.parse(sent.get('industry_params')).assumptions.peer_pe,18);
});
test('expert elapsed clock stops when company context changes',()=>{
 const {c,nodes,set,timers,tick}=harness();const context=c.analysisContext();c.operationClock(c.el('expStatus'),'等待研究',context.isCurrent);tick(48);assert.match(nodes.expStatus.textContent,/48 秒/);set({data:{code:'600519'}});nodes.expStatus.textContent='新公司';tick(1);assert.equal(nodes.expStatus.textContent,'新公司');assert.equal(timers.size,0);
});
test('recomputed results refresh current snapshot and invalidate old prose',()=>{
 const {c,set}=harness(),old={...stock(),research_report:{version:'old-report'},learning:{old:true},prefailure:{roles:[{}]}};set(old);
 let cleared=0,leftHistory=0;c.window.IDOSReportRoute={clear:()=>cleared++,leaveReadonly:()=>leftHistory++};
 for(const name of ['renderAnalysisSummary','renderOverview','renderAudit','renderDupont','renderFragility','renderValuation','renderDecisionMap','renderSurvival','renderIndustry','renderLearning','renderDebate','goStep'])c[name]=()=>{};
 c.applyValuationResult({data:{...old.data,net_debt:100},valuation:{...old.valuation,deterministic_value:200},research_pack_id:'new-pack',industry_valuation:{models:[]}});
 const current=vm.runInContext('CURRENT',c);assert.equal(current.research_pack_id,'new-pack');assert.equal(current.valuation.deterministic_value,200);assert.equal(current.research_report,undefined);assert.equal(current.learning,undefined);assert.equal(old.research_report.version,'old-report');
 assert.equal(cleared,1);assert.equal(leftHistory,1);
});
test('missing cash conversion is never described as normal',()=>{
 const {c,nodes}=harness();c.renderDupont({dupont:{available:true,items:[],cash_conversion:null,profit_autopsy:{}}});assert.match(nodes.dupont.innerHTML,/数据缺失，暂不判断/);assert.doesNotMatch(nodes.dupont.innerHTML,/正常/);
});
test('bank model guidance excludes explicitly inapplicable enterprise DCF',()=>{
 const {c,nodes}=harness(),r=stock();r.data.market='CN';r.valuation.selection={applicable:['PB-ROE','DCF']};r.industry_valuation.models=[{model:'PB-ROE',status:'ok'},{model:'DCF',status:'not_applicable'}];
 c.renderOverview(r);assert.match(nodes.selection.innerHTML,/PB-ROE/);assert.doesNotMatch(nodes.selection.innerHTML,/DCF|建议改用/);
});
test('opening a legacy result destroys the detached editor and restores legacy actions',()=>{
 const {c,nodes}=harness();let destroyed=0;c.__editor={destroy:()=>destroyed++};vm.runInContext('VALUATION_EDITOR=__editor',c);
 c.el('recomputeBtn').parentElement={hidden:true};c.renderValuation({data:{currency:'CNY'},valuation:{model:'NONE'}});
 assert.equal(destroyed,1);assert.equal(vm.runInContext('VALUATION_EDITOR',c),null);assert.equal(nodes.recomputeBtn.parentElement.hidden,false);
});
test('stress controls follow the selected model and discard hidden previous shocks',()=>{
 const {c,nodes}=harness();c.el('sFcf').value='.5';c.el('sMultiple').value='.8';
 c.syncStressControls('DDM');assert.equal(nodes.sDps.disabled,false);assert.equal(nodes.sFcf.disabled,true);assert.equal(nodes.sFcf.value,'1');assert.equal(nodes.sMultiple.disabled,true);
 c.syncStressControls('PS');assert.equal(nodes.sMultiple.disabled,false);assert.equal(nodes.sGrowth.disabled,true);assert.equal(nodes.sDps.disabled,true);
 c.syncStressControls('DCF');assert.equal(nodes.sFcf.disabled,false);assert.equal(nodes.sGrowth.disabled,false);assert.equal(nodes.sMultiple.disabled,true);
});
test('missing learning context shows a recovery path instead of an empty page',()=>{
 const {c,nodes}=harness();c.renderLearning(stock());assert.match(nodes.learning.innerHTML,/研究复盘尚未完成|本次复盘尚未完成/);assert.match(nodes.learning.innerHTML,/studio#review/);
});

test('HK summary separates original financial currency from converted HKD and dated FX',()=>{
 const {c,nodes}=harness(),r=stock();r.data.market='HK';r.valuation.currency='HKD';r.valuation.quote_currency='HKD';r.valuation.price_comparable=true;
 r.valuation.fx_conversion={status:'converted',from_currency:'CNY',rate:1.2,date:'2026-10-23',provider:'欧洲央行 ECB'};
 c.renderAnalysisSummary(r);const html=nodes.analysisSummary.innerHTML;
 assert.match(html,/财报保留 CNY 原值/);assert.match(html,/估值展示 HKD\/股/);assert.match(html,/1 CNY = 1.200000 HKD/);assert.match(html,/2026-10-23/);assert.match(html,/欧洲央行 ECB/);
 r.valuation.currency='CNY';r.valuation.price_comparable=false;r.valuation.fx_conversion={status:'unavailable',reason:'汇率已过期；保留原币估值'};
 c.renderAnalysisSummary(r);assert.match(nodes.analysisSummary.innerHTML,/汇率已过期/);assert.doesNotMatch(nodes.analysisSummary.innerHTML,/1.200000/);
 r.data.report_ccy='CNY';r.data.fx_rate_cny_hkd=1.166;c.renderOverview(r);assert.doesNotMatch(nodes.overview.innerHTML,/已按即期汇率|1.166/);
});

test('converted HK model details label original cashflows and HKD sensitivity separately',()=>{
 const {c}=harness();vm.runInContext(fs.readFileSync(path.join(__dirname,'../research.js'),'utf8'),c);
 const root=new Element();c.window.renderResearchDetails(root,{currency:'HKD',models:[{model:'DCF',currency:'HKD',calculation_currency:'CNY',enterprise_value:100000000,terminal_share:.7,
  forecast_cashflows:[{year:1,cashflow:20000000,present_value:18000000}],equity_bridge:{enterprise_value:100000000,net_debt:50000000,shares:1000000},
  cashflow_calculation:{inputs:{operating_ebit:30000000,historical_tax_rate:.25,right_of_use_additions:10000000,delta_nwc_cashflow:-3000000}},sensitivity:[{parameter:'wacc',change:'+1个百分点',value:60,delta:-10}]}]});
 const text=root.textContent;assert.match(text,/2,000万 CNY/);assert.match(text,/1,800万 CNY/);assert.match(text,/100万股/);assert.match(text,/25%/);assert.match(text,/1,000万 CNY/);assert.match(text,/-300万 CNY/);
 assert.match(text,/重算值（HKD\/股）/);assert.doesNotMatch(text,/2,000万 HKD|1,800万 HKD|25 CNY/);
});


test('explicit zero stress overrides are sent and reset restores baseline',async()=>{
 const {c,nodes,set}=harness();set({...stock(),research_pack_id:'frozen',valuation:{model:'DCF',scenarios:{p50:100}}});
 c.syncStressControls('DCF');for(const id of ['sGrowth','sWacc','sTerminal'])c.el(id).value='0';
 for(const id of ['sFcf','sDps','sMultiple'])c.el(id).value='1';
 let sent;c.fetch=async(url,options)=>{sent=options.body;return{ok:true,json:async()=>({available:false,reason:'test'})};};
 c.el('sGrowthOverride').checked=true;c.el('sTerminalOverride').checked=true;
 await c.runStress();assert.equal(sent.get('growth'),'0');assert.equal(sent.get('terminal'),'0');assert.equal(sent.has('wacc'),false);
 c.resetStress();await c.runStress();assert.equal(sent.has('growth'),false);assert.equal(sent.has('terminal'),false);
 c.syncVal('sGrowth','sGrowthV');assert.equal(nodes.sGrowthOverride.checked,true);
 c.syncStressControls('PS');assert.equal(nodes.sGrowthOverride.checked,false);assert.equal(nodes.sGrowthOverride.disabled,true);
});
test('stress shows actual stressed prices and signed change',()=>{
 const {c,nodes}=harness();c.renderStressResult({baseline_scenarios:{neutral_p50:100},stressed_scenarios:{neutral_p50:80},delta:{p50_delta_pct:-20},changed_inputs:['growth 0%']});
 assert.match(nodes.stressResult.innerHTML,/压力 P50/);assert.match(nodes.stressResult.innerHTML,/>80</);assert.match(nodes.stressResult.innerHTML,/较基线 -20%/);
});
test('frozen overview metrics display converted dividend and suppress guessed annualization',()=>{
 const {c,nodes}=harness(),r=stock();r.data.dividend_yield=null;r.data.roe_basis='年化约 20%';
 r.overview_metrics={dividend_yield:2.4,dividend_note:'ECB 2026-10-23',roe_basis:'期间需核验，不自动年化'};c.renderOverview(r);
 assert.match(nodes.overview.innerHTML,/2.4%/);assert.match(nodes.overview.innerHTML,/ECB 2026-10-23/);assert.doesNotMatch(nodes.overview.innerHTML,/年化约/);
});

test('overview exposes ratio period and method beside values, including old snapshots',()=>{
 const {c,nodes}=harness(),r=stock();r.data.roe=1;r.data.payout_ratio=.2;
 c.renderOverview(r);assert.match(nodes.overview.innerHTML,/ROE · 期间待核验/);assert.match(nodes.overview.innerHTML,/参考分红率 · 期间待核验/);
 r.overview_metrics={roe_label:'净利 / 期末净资产',payout_label:'参考分红率 · TTM',payout_note:'不可与年报利润混算',payout_period:'TTM'};
 c.renderOverview(r);assert.match(nodes.overview.innerHTML,/净利 \/ 期末净资产/);assert.match(nodes.overview.innerHTML,/不可与年报利润混算/);
 r.overview_metrics.roe_label='<img src=x>';c.renderOverview(r);assert.doesNotMatch(nodes.overview.innerHTML,/<img src=x>/);
});
