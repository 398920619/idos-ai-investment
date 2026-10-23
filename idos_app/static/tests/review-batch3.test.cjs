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
