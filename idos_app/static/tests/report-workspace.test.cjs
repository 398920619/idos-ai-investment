const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');

class Element{
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this.value='';this.hidden=false;this.disabled=false;this.className='';this.classList={add:()=>{}};this._text='';}
 set textContent(value){this._text=String(value??'');this.children=[];}get textContent(){return this._text+this.children.map(x=>x.textContent).join(' ');}
 set innerHTML(html){this.children=[];const stack=[this];for(const token of html.match(/<[^>]+>|[^<]+/g)||[]){if(token.startsWith('</')){stack.pop();continue;}if(token.startsWith('<')){const m=token.match(/^<([\w-]+)/);if(!m)continue;const e=new Element(m[1]);for(const a of token.matchAll(/([\w-]+)(?:="([^"]*)")?/g)){if(a.index===1)continue;const key=a[1],v=a[2]??'';e.attributes[key]=v;if(key.startsWith('data-'))e.dataset[key.slice(5).replace(/-([a-z])/g,(_,x)=>x.toUpperCase())]=v;if(key==='hidden')e.hidden=true;if(key==='disabled')e.disabled=true;if(key==='value')e.value=v;}stack.at(-1).append(e);if(!['INPUT','BR','HR','META','LINK'].includes(e.tagName)&&!token.endsWith('/>'))stack.push(e);}else stack.at(-1)._text+=token;}}
 append(...items){for(const item of items){this.children.push(item);item.parent=this;if(this.tagName==='SELECT'&&this.children.length===1)this.value=item.value;}}
 prepend(...items){this.children.unshift(...items);}replaceChildren(...items){this.children=[];this._text='';if(this.tagName==='SELECT')this.value='';this.append(...items);}
 setAttribute(key,value){this.attributes[key]=value;}addEventListener(name,fn){this['on'+name]=fn;}scrollIntoView(){this.scrolled=true;}click(){this.clicked=true;}remove(){this.removed=true;}
 matches(selector){const m=selector.match(/^\[([\w-]+)(?:="?([^\]"]+)"?)?\]$/);if(!m)return false;const actual=m[1].startsWith('data-')?this.dataset[m[1].slice(5).replace(/-([a-z])/g,(_,x)=>x.toUpperCase())]:this.attributes[m[1]];return actual!==undefined&&(m[2]===undefined||actual===m[2]);}
 querySelectorAll(selector){return this.children.flatMap(e=>[...(e.matches(selector)?[e]:[]),...e.querySelectorAll(selector)]);}querySelector(selector){return this.querySelectorAll(selector)[0]||null;}
}
const response=value=>({ok:true,json:async()=>value,blob:async()=>({mock:true})});
const deferred=()=>{let resolve;return {promise:new Promise(r=>resolve=r),resolve};};
const report=(code,version)=>({company:{code,name:code+'公司'},version,quality_gate:{status:'ready'},ai:{},strategy_diagnostics:{quadrants:{T:{status:'call_failed',reason:'调用超时，未完成威胁审核'}}}});
function detail(code,version){const r=report(code,version);return {report:r,view:{company:r.company,report_version:version,context:{},quality_gate:r.quality_gate,resume:{},chapters:[],strategy:{S:[{claim:'已定位的优势',classification:'条件推论',source_parts:[{url:'javascript:bad()',text:'不可执行来源'}]}],W:[],O:[],T:[],SO:[],ST:[],WO:[],WT:[]},sources:[],schema:'test',view_hash:'frozen-'+version}};}
const catalog=(...rows)=>({companies:rows.map(([code,versions])=>({code,name:code,version_count:versions.length,versions:versions.map(version=>({version,created_at:'2026-10-20',reviewable:false}))}))});
function setup(fetcher){const body=new Element('body'),downloads=[],calls=[],businessLoads=[];const context={window:{IDOSBusinessWorkspace:{mount(host,options){return {load:async(code,version,s={})=>{businessLoads.push({code,version,...s});options.onSelect(s.businessVersion||null);},destroy(){}};} }},URL:class extends URL{static createObjectURL(){return 'blob:test';}static revokeObjectURL(){}},URLSearchParams,setTimeout:()=>0,document:{body,createElement(tag){const e=new Element(tag);if(tag==='a')e.click=()=>downloads.push({href:e.href,download:e.download});return e;}},fetch:async(url,options={})=>{calls.push({url:String(url),options});return fetcher(String(url),options);}};vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../report-workspace.js'),'utf8'),context);const host=new Element('div');return {api:context.window.IDOSReportWorkspace,context,host,calls,downloads,businessLoads};}

test('uncollected report shows a direct recovery action without pretending AI already ran',async()=>{
 const missing=detail('00700','old');missing.report.research_pack_id='frozen-tencent';missing.report.ai={generation_status:'needs_materials',reason:'未取得公司原文'};missing.report.collection={failures:[{source:'腾讯年报',reason:'连接超时'}]};
 const env=setup((url,options)=>url==='/api/report-center'?response(catalog(['00700',['old','new']])):options.method==='POST'?response({version:'new'}):response(url.includes('version=new')?detail('00700','new'):missing));
 const controller=env.api.mount(env.host,{code:'00700',version:'old'});await controller.ready;
 assert.match(env.host.querySelector('[data-rw="notice"]').textContent,/研究尚未生成.*未取得公司原文/);assert.match(env.host.querySelector('[data-rw="resume"]').textContent,/腾讯年报：连接超时/);
 const button=env.host.querySelector('[data-rw-operation="regenerate"]');assert.ok(button);await button.onclick();
 const posts=env.calls.filter(c=>c.options.method==='POST');assert.equal(posts.length,1);assert.equal(posts[0].url,'/api/research/company-report');assert.equal(JSON.parse(posts[0].options.body).pack_id,'frozen-tencent');assert.equal(controller.getSelection().version,'new');
});

test('historical report opens without quotes or AI; all strategy groups and exact failure reasons remain visible',async()=>{
 const env=setup(url=>response(url==='/api/report-center'?catalog(['09992',['old']]):detail('09992','old')));const selected=[];const controller=env.api.mount(env.host,{code:'09992',version:'old',onSelect:s=>selected.push(s)});await controller.ready;
 assert.equal(controller.getSelection().version,'old');assert.ok(selected.at(-1).report);assert.equal(env.calls.length,2);assert.ok(env.calls.every(x=>!x.options.method));
 assert.equal(env.host.querySelector('[data-rw="strategy"]').children.length,8);assert.match(env.host.textContent,/调用超时，未完成威胁审核/);assert.match(env.host.textContent,/T · 威胁/);assert.ok(!env.host.querySelectorAll('[href]').some(x=>String(x.href).startsWith('javascript:')));
 assert.equal(env.businessLoads[0].code,'09992');
});

test('quality gaps identify the actual source and claim without changing frozen research',async()=>{
 const d=detail('00700','old');d.view.research_limitations={note:'待核验',items:[],issues:[{title:'年报日期',missing:['发布日期'],action:'核对交易所',source:'javascript:bad()'},{title:'经营论点',missing:['替代解释'],action:'补证据'}]};
 const before=JSON.stringify(d),env=setup(url=>response(url==='/api/report-center'?catalog(['00700',['old']]):d));
 const controller=env.api.mount(env.host,{code:'00700',version:'old'});await controller.ready;
 assert.match(env.host.textContent,/逐项待核验清单（2项）/);assert.match(env.host.textContent,/经营论点/);
 assert.equal(JSON.stringify(d),before);assert.ok(env.calls.every(x=>!x.options.method));
 assert.ok(!env.host.querySelectorAll('[href]').some(x=>String(x.href).startsWith('javascript:')));
});

test('a late report response cannot replace a newer selected company',async()=>{
 const old=deferred();const env=setup(url=>url==='/api/report-center'?response(catalog(['A',['a']],['B',['b']])):url.includes('code=A')?old.promise:response(detail('B','b')));
 const controller=env.api.mount(env.host,{code:'A',version:'a'});await new Promise(setImmediate);await controller.open({code:'B',version:'b'});old.resolve(response(detail('A','a')));await controller.ready;
 assert.equal(controller.getSelection().code,'B');assert.match(env.host.querySelector('[data-rw="report-title"]').textContent,/B公司/);assert.deepEqual(env.businessLoads.map(x=>x.code),['B']);
});

test('switching from a loaded report to a pending or failed company clears chat context without current-quote fallback',async()=>{
 const pending=deferred(),env=setup(url=>url==='/api/report-center'?response(catalog(['A',['a']],['B',['b']])):url.includes('code=A')?response(detail('A','a')):pending.promise);
 env.context.DISPLAYED_REPORT=null;env.context.CURRENT={data:{code:'UNRELATED',price:999}};
 env.context.document.body.classList.contains=()=>true;env.context.document.getElementById=()=>null;env.context.window.addEventListener=()=>{};
 vm.runInContext(fs.readFileSync(path.join(__dirname,'../chat-context.js'),'utf8'),env.context);
 const controller=env.api.mount(env.host,{code:'A',version:'a',onSelect:s=>env.context.DISPLAYED_REPORT=s.report,onClear:()=>{env.context.DISPLAYED_REPORT=null;}});
 await controller.ready;assert.equal(env.context.window.getChatPageContext().stock.code,'A');
 const opening=controller.open({code:'B',version:'b'});await new Promise(setImmediate);
 assert.equal(env.context.window.getChatPageContext(),null);assert.equal(controller.getSelection(),null);
 pending.resolve({ok:false,json:async()=>({detail:'B报告读取失败'})});await opening;
 assert.equal(env.context.window.getChatPageContext(),null);assert.equal(controller.getSelection(),null);
 assert.match(env.host.textContent,/B报告读取失败/);assert.ok(env.calls.every(x=>!x.options.method));
});

test('missing requested report version does not silently open the latest snapshot',async()=>{
 const env=setup(()=>response(catalog(['09992',['latest']])));const controller=env.api.mount(env.host,{code:'09992',version:'missing'});await controller.ready;
 assert.equal(controller.getSelection(),null);assert.equal(env.calls.length,1);assert.match(env.host.textContent,/未自动切换至最新版本/);
});

test('exports bind the exact report and business version and do not download a stale company after selection changes',async()=>{
 const exportRequest=deferred();const env=setup(url=>url==='/api/report-center'?response(catalog(['A',['a']],['B',['b']])):url.includes('/export?')?exportRequest.promise:response(url.includes('code=A')?detail('A','a'):detail('B','b')));
 const controller=env.api.mount(env.host,{code:'A',version:'a',businessVersion:'business-a'});await controller.ready;
 const button=env.host.querySelectorAll('[data-rw-format]')[0],pending=button.onclick();const query=new URL(env.calls.at(-1).url,'http://localhost').searchParams;assert.equal(query.get('code'),'A');assert.equal(query.get('version'),'a');assert.equal(query.get('business_version'),'business-a');
 await controller.open({code:'B',version:'b'});exportRequest.resolve(response({}));await pending;assert.equal(env.downloads.length,0);assert.equal(button.disabled,false);assert.equal(controller.getSelection().code,'B');
});

test('strategy repair is explicit, limited to selected quadrants, and opens the returned candidate version',async()=>{
 let repaired=false;const env=setup((url,options)=>{if(url==='/api/report-center')return response(catalog(['09992',repaired?['new','old']:['old']]));if(url==='/api/report-center/strategy-repair'){repaired=true;return response({report:report('09992','new')});}return response(detail('09992',url.includes('version=new')?'new':'old'));});
 const controller=env.api.mount(env.host,{code:'09992',version:'old'});await controller.ready;assert.ok(env.calls.every(x=>!x.options.method));
 const repair=env.host.querySelector('[data-rw="strategy-repair"]'),button=repair.children.at(-1);await button.onclick();const post=env.calls.find(x=>x.options.method==='POST');const sent=JSON.parse(post.options.body);assert.deepEqual(sent.quadrants,['W','O','T']);assert.equal(sent.version,'old');assert.equal(controller.getSelection().version,'new');
});

test('business model bindings require both company and base report version',()=>{
 const business=require('../business-view.js');const result={input:{company:{code:'09992',report_version:'v1'}}};assert.equal(business.matchesReport(result,'09992','v1'),true);assert.equal(business.matchesReport(result,'MSFT','v1'),false);assert.equal(business.matchesReport(result,'09992','v2'),false);
});

test('complete SWOT with missing TOWS sends an empty quadrant list instead of rerunning all SWOT research',async()=>{
 const env=setup((url,options)=>{if(url==='/api/report-center')return response(catalog(['09992',['old']]));if(options.method==='POST')return {ok:false,json:async()=>({detail:'模拟仅检查提交内容'})};const d=detail('09992','old');for(const key of ['W','O','T'])d.view.strategy[key]=[{claim:key+'已保存观点'}];return response(d);});
 const controller=env.api.mount(env.host,{code:'09992',version:'old'});await controller.ready;const repair=env.host.querySelector('[data-rw="strategy-repair"]');await repair.children.at(-1).onclick();const sent=JSON.parse(env.calls.find(x=>x.options.method==='POST').options.body);assert.deepEqual(sent.quadrants,[]);assert.equal(controller.getSelection().version,'old');
});

test('real business workspace discards an old company default after a new report was selected',async()=>{
 const pending=deferred(),host=new Element('details'),notifications=[];
 const context={window:{},URLSearchParams,document:{createElement:tag=>new Element(tag)},fetch:async url=>{const query=new URL(String(url),'http://localhost').searchParams,code=query.get('code');if(String(url).includes('/history'))return response({records:[]});if(code==='A')return pending.promise;return response({input:{company:{code:'B',report_version:'b',currency:'USD',unit:'订单',period:'2026年'},sources:{},canvas:{},stages:{},market:{}},reference_facts:[]});}};
 vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../business-view.js'),'utf8'),context);const business=context.window.IDOSBusinessWorkspace.mount(host,{onSelect:value=>notifications.push(value)});
 const old=business.load('A','a');await business.load('B','b');pending.resolve(response({input:{company:{code:'A',report_version:'a',currency:'CNY',unit:'订单',period:'2025年'},sources:{},canvas:{},stages:{},market:{}}}));await old;
 const editor=host.querySelector('[data-business-control="businessEditor"]');assert.match(editor.textContent,/当前研究期间/);const descendants=node=>[node,...node.children.flatMap(descendants)];const values=descendants(editor).filter(n=>n.tagName==='INPUT').map(n=>n.value);assert.ok(values.includes('USD'));assert.ok(!values.includes('CNY'));assert.equal(business.getSelection(),null);
});

test('public research collection is explicit and displays real reading failures without rewriting the selected report',async()=>{
 const env=setup((url,options)=>{if(url==='/api/report-center')return response(catalog(['09992',['old']]));if(url==='/api/research/free-materials')return response({code:'09992',collected_at:'2026-10-20',source_coverage:{items:[{title:'年报',status:'已提取部分正文',source:'https://example.com/report.pdf'},{title:'目录',status:'仅目录／正文未取得'}],failures:[{source:'另一网站',reason:'正文下载失败'}],note:'目录不是正文'}});return response(detail('09992','old'));});
 const controller=env.api.mount(env.host,{code:'09992',version:'old'});await controller.ready;assert.equal(env.calls.filter(x=>x.options.method).length,0);const materials=env.host.querySelector('[data-rw="materials"]');await materials.children[0].onclick();const sent=JSON.parse(env.calls.find(x=>x.url==='/api/research/free-materials').options.body);assert.equal(sent.code,'09992');assert.match(materials.textContent,/部分正文 1 项/);assert.match(materials.textContent,/正文下载失败/);assert.equal(controller.getSelection().version,'old');
});

test('visual reader keeps one primary claim, folds the rest, binds charts and releases them on company switches',async()=>{
 const payload=(code,version)=>{const d=detail(code,version);d.view.context={financial_period_display:'2025年',quote_currency:'HKD',valuation_currency:'CNY'};d.view.valuation={currency:'CNY'};d.view.financial_quality={cards:[]};d.view.chapters=['business','competition','finance','valuation','risk'].map(key=>({key,title:key,question:key+'问题',status:'待审阅',items:[1,2,3].map(n=>({claim:key+'论点'+n,alternative:'反方'+n,indicator:'观察'+n})),gaps:[],available_count:3}));return d;};
 const env=setup(url=>response(url==='/api/report-center'?catalog(['A',['a']],['B',['b']]):url.includes('code=A')?payload('A','a'):payload('B','b'))),mounted=[],destroyed=[];
 env.context.window.IDOSReportCharts={mountValuation(host,data){mounted.push(['valuation',data]);return {destroy:()=>destroyed.push('valuation')};},mountFinancial(host,data){mounted.push(['finance',data]);return {destroy:()=>destroyed.push('finance')};}};
 const reader=env.api.mount(env.host,{code:'A',version:'a'});await reader.ready;
 const chapters=env.host.querySelector('[data-rw="chapters"]');
 for(const card of chapters.children){assert.equal(card.children.filter(c=>c.className==='rw-argument').length,1);const more=card.children.find(c=>c.className==='rw-other-arguments');assert.ok(more);assert.notEqual(more.open,true);assert.equal(more.children.length,3);}
 assert.equal(env.host.querySelector('[data-rw="focus"]').children[1].children.length,3);assert.deepEqual(mounted.map(x=>x[0]),['finance','valuation']);
 assert.match(env.host.querySelector('[data-rw="identity"]').textContent,/行情 HKD \/ 估值 CNY/);
 await reader.open({code:'B',version:'b'});assert.deepEqual(destroyed,['finance','valuation']);reader.destroy();assert.deepEqual(destroyed,['finance','valuation','finance','valuation']);
 assert.ok(env.calls.every(call=>!call.options.method));
});

test('TOWS links open the actual stored premise and missing references stay disabled',async()=>{
 const d=detail('09992','old');d.report.sections=[{evidence:[{claim:'已定位的优势',swot_type:'S',strategy_ref:'S3'}]}];d.view.strategy.O=[{claim:'机会',classification:'推论'}];d.view.strategy.SO=[{claim:'条件策略',strategy_refs:['S3','O1','S9']}];
 const env=setup(url=>response(url==='/api/report-center'?catalog(['09992',['old']]):d)),reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;
 const all=node=>[node,...node.children.flatMap(all)],nodes=all(env.host),action=nodes.find(e=>e.className==='rw-tows-action'),buttons=all(action).filter(e=>e.tagName==='BUTTON');
 assert.deepEqual(buttons.map(e=>e.textContent),['S3','O1','S9']);assert.equal(buttons[2].disabled,true);
 const premise=nodes.find(e=>e.id?.endsWith('-claim-S3'));assert.ok(premise);assert.notEqual(premise.parent.open,true);buttons[0].onclick();assert.equal(premise.parent.open,true);assert.equal(premise.scrolled,true);
 assert.equal(reader.getSelection().version,'old');assert.ok(env.calls.every(call=>!call.options.method));
});

for(const legacy of [false,true])test('strategy continue uses the real run id and frozen scope'+(legacy?' for legacy candidates':''),async()=>{
 const payload=detail('09992','candidate');payload.report.source_report_version='base';payload.report.ai={research_run_id:'original-run',can_resume:true,strategy_version:'strategy/6',...(legacy?{}:{task_kind:'strategy_repair'})};payload.report.strategy_diagnostics.can_resume=true;payload.report.strategy_diagnostics.requested_quadrants=['O'];
 const env=setup((url,options)=>response(url==='/api/report-center'?catalog(['09992',['candidate']]):options.method==='POST'?{version:'candidate'}:payload));
 const reader=env.api.mount(env.host,{code:'09992',version:'candidate'});await reader.ready;
 const repair=env.host.querySelector('[data-rw="strategy-repair"]'),action=repair.querySelector('[data-rw-strategy-action]'),mode=repair.querySelector('[data-rw-strategy-mode]');
 assert.equal(mode.value,'continue');assert.match(action.textContent,/继续上次策略任务/);assert.match(repair.textContent,/冻结的资料与范围/);assert.equal(repair.children.find(x=>x.tagName==='FIELDSET').hidden,true);
 await action.onclick();const sent=JSON.parse(env.calls.find(x=>x.options.method==='POST').options.body);
 assert.deepEqual(sent,{code:'09992',version:'candidate',resume_run_id:'original-run'});
});

test('explicitly starting a new strategy task does not send the old run id',async()=>{
 const payload=detail('09992','candidate');payload.report.ai={task_kind:'strategy_repair',research_run_id:'original-run',can_resume:true};payload.report.strategy_diagnostics.can_resume=true;
 const env=setup((url,options)=>response(url==='/api/report-center'?catalog(['09992',['candidate']]):options.method==='POST'?{version:'candidate'}:payload));
 const reader=env.api.mount(env.host,{code:'09992',version:'candidate'});await reader.ready;
 const repair=env.host.querySelector('[data-rw="strategy-repair"]'),mode=repair.querySelector('[data-rw-strategy-mode]');mode.value='new';mode.onchange();
 assert.equal(repair.children.find(x=>x.tagName==='FIELDSET').hidden,false);const action=repair.querySelector('[data-rw-strategy-action]');assert.match(action.textContent,/新建策略任务/);
 await action.onclick();assert.deepEqual(JSON.parse(env.calls.find(x=>x.options.method==='POST').options.body),{code:'09992',version:'candidate',quadrants:['W','O','T']});
});

test('a company report incomplete strategy does not misroute its full-report task to strategy repair',async()=>{
 const payload=detail('09992','old');payload.report.ai={task_kind:'company_report',research_run_id:'company-run',can_resume:true};payload.report.strategy_diagnostics.can_resume=true;
 const env=setup((url,options)=>response(url==='/api/report-center'?catalog(['09992',['old']]):options.method==='POST'?{version:'old'}:payload));
 const reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;
 const repair=env.host.querySelector('[data-rw="strategy-repair"]');assert.equal(repair.querySelector('[data-rw-strategy-mode]'),null);
 await repair.querySelector('[data-rw-strategy-action]').onclick();assert.equal(JSON.parse(env.calls.find(x=>x.options.method==='POST').options.body).resume_run_id,undefined);
});

test('top-level resume uses actual AI task id and identifies a strategy task',async()=>{
 const payload=detail('09992','candidate');payload.report.ai={task_kind:'strategy_repair',research_run_id:'original-run',can_resume:true};payload.view.resume={available:true,run_id:'stale-view-id'};
 const env=setup((url,options)=>response(url==='/api/report-center'?catalog(['09992',['candidate']]):options.method==='POST'?{version:'candidate'}:payload));
 const reader=env.api.mount(env.host,{code:'09992',version:'candidate'});await reader.ready;
 const button=env.host.querySelector('[data-rw="resume"]').children[0];assert.match(button.textContent,/继续上次策略任务/);await button.onclick();
 const post=env.calls.find(x=>x.options.method==='POST');assert.equal(post.url,'/api/research/company-report/resume');assert.deepEqual(JSON.parse(post.options.body),{code:'09992',run_id:'original-run'});
});

function timers(env){let now=0,id=0;const active=new Map();env.context.Date=class extends Date{static now(){return now;}};env.context.setInterval=fn=>{active.set(++id,fn);return id;};env.context.clearInterval=id=>active.delete(id);return {active,tick(ms){now+=ms;for(const fn of active.values())fn();}};}

test('report first screen retains date, currencies, status and key gaps while export and audit stay folded',async()=>{
 const d=detail('09992','old');d.view.context={financial_period_display:'2025年',created_at_display:'2026-10-22',quote_currency:'HKD',valuation_currency:'CNY'};d.view.quality_gate={core_status:'incomplete',missing:['核对现金流期间','补充客户复购记录','核对竞争来源','补充董事激励']};
 const env=setup(url=>response(url==='/api/report-center'?catalog(['09992',['old']]):d));const reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;
 assert.match(env.host.querySelector('[data-rw="identity"]').textContent,/2025年.*2026-10-22.*HKD.*CNY/);
 const summary=env.host.querySelector('[data-rw="readiness"]');assert.match(summary.textContent,/正文仍有缺口.*1\/8/);assert.match(summary.textContent,/核对现金流期间/);assert.doesNotMatch(summary.textContent,/补充董事激励/);
 const all=node=>[node,...node.children.flatMap(all)];const exports=all(env.host).find(node=>node.attributes.class==='rw-downloads');assert.equal(exports.tagName,'DETAILS');assert.notEqual(exports.open,true);
 assert.notEqual(env.host.querySelector('[data-rw="audit"]').parent.open,true);reader.destroy();
});

test('long material request shows honest elapsed time, blocks duplicates and lets the user leave waiting',async()=>{
 const pending=deferred();const env=setup((url,options)=>options.method==='POST'?pending.promise:response(url==='/api/report-center'?catalog(['09992',['old']]):detail('09992','old'))),clock=timers(env);
 const reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;
 const button=env.host.querySelector('[data-rw="materials"]').children[0],request=button.onclick();await new Promise(setImmediate);
 assert.equal(button.disabled,true);assert.equal(env.host.querySelector('[data-rw="wait"]').hidden,false);
 clock.tick(31000);assert.match(env.host.querySelector('[data-rw="wait-elapsed"]').textContent,/31 秒/);assert.equal(env.host.querySelector('[data-rw="wait-choices"]').hidden,false);
 assert.match(env.host.querySelector('[data-rw="wait-stage"]').textContent,/未提供逐阶段进度/);
 env.host.querySelector('[data-rw="wait-continue"]').onclick();assert.equal(env.host.querySelector('[data-rw="wait-choices"]').hidden,true);
 env.host.querySelector('[data-rw="wait-leave"]').onclick();assert.equal(clock.active.size,0);assert.equal(env.host.querySelector('[data-rw="wait"]').hidden,true);assert.match(env.host.querySelector('[data-rw="status"]').textContent,/没有取消/);
 await button.onclick();assert.equal(env.calls.filter(call=>call.options.method==='POST').length,1);
 pending.resolve(response({code:'09992',source_coverage:{items:[]}}));await request;assert.equal(button.disabled,false);assert.equal(reader.getSelection().version,'old');reader.destroy();
});

test('resuming through one control blocks the alternate strategy action and leaving does not switch the report on completion',async()=>{
 const pending=deferred(),d=detail('09992','old');d.report.ai={task_kind:'strategy_repair',research_run_id:'run',can_resume:true};d.view.resume={available:true,run_id:'run'};
 const env=setup((url,options)=>options.method==='POST'?pending.promise:response(url==='/api/report-center'?catalog(['09992',['old']]):d)),clock=timers(env);
 const reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;
 const request=env.host.querySelector('[data-rw="resume"]').children[0].onclick();await new Promise(setImmediate);
 const alternate=env.host.querySelector('[data-rw-strategy-action]');assert.equal(alternate.disabled,true);await alternate.onclick();
 clock.tick(31000);env.host.querySelector('[data-rw="wait-leave"]').onclick();pending.resolve(response({version:'new'}));await request;
 assert.equal(env.calls.filter(call=>call.options.method==='POST').length,1);assert.equal(reader.getSelection().version,'old');assert.match(env.host.querySelector('[data-rw="status"]').textContent,/刷新目录/);reader.destroy();
});

test('pending job remains deduplicated after leaving and reopening its company and stale completion cannot replace another company',async()=>{
 const pending=deferred();const env=setup((url,options)=>options.method==='POST'?pending.promise:response(url==='/api/report-center'?catalog(['A',['a']],['B',['b']]):url.includes('code=B')?detail('B','b'):detail('A','a'))),clock=timers(env);
 const reader=env.api.mount(env.host,{code:'A',version:'a'});await reader.ready;const request=env.host.querySelector('[data-rw="materials"]').children[0].onclick();await new Promise(setImmediate);
 await reader.open({code:'B',version:'b'});assert.equal(clock.active.size,0);
 await reader.open({code:'A',version:'a'});const button=env.host.querySelector('[data-rw="materials"]').children[0];assert.equal(button.disabled,true);assert.equal(clock.active.size,1);
 await button.onclick();assert.equal(env.calls.filter(call=>call.options.method==='POST').length,1);
 await reader.open({code:'B',version:'b'});pending.resolve(response({code:'A',source_coverage:{items:[]}}));await request;
 assert.equal(reader.getSelection().code,'B');assert.doesNotMatch(env.host.querySelector('[data-rw="materials"]').textContent,/已保存本公司补充材料/);reader.destroy();assert.equal(clock.active.size,0);
});

test('destroy cleans the elapsed timer and an uncertain network outcome never auto-retries',async()=>{
 let reject;const pending=new Promise((resolve,fail)=>reject=fail);const env=setup((url,options)=>options.method==='POST'?pending:response(url==='/api/report-center'?catalog(['A',['a']]):detail('A','a'))),clock=timers(env);
 const reader=env.api.mount(env.host,{code:'A',version:'a'});await reader.ready;const request=env.host.querySelector('[data-rw="materials"]').children[0].onclick();await new Promise(setImmediate);
 assert.equal(clock.active.size,1);reader.destroy();assert.equal(clock.active.size,0);reject(Error('连接中断'));await request;
 assert.equal(env.host.children.length,0);assert.equal(env.calls.filter(call=>call.options.method==='POST').length,1);
});

test('semantic TOWS rejection selects its premise categories while retaining existing results',async()=>{
 const env=setup((url,options)=>{if(url==='/api/report-center')return response(catalog(['00700',['old']]));if(options.method==='POST')return {ok:false,json:async()=>({detail:'test stops after request'})};const d=detail('00700','old');for(const key of ['W','O','T'])d.view.strategy[key]=[{claim:key+'已保存观点'}];d.report.strategy_diagnostics.quadrants.ST={status:'semantic_rejected',reason:'技术效率不能改变法律准入限制'};return response(d);});
 const controller=env.api.mount(env.host,{code:'00700',version:'old'});await controller.ready;const repair=env.host.querySelector('[data-rw="strategy-repair"]');await repair.children.at(-1).onclick();const sent=JSON.parse(env.calls.find(x=>x.options.method==='POST').options.body);assert.deepEqual(sent.quadrants,['S','T']);assert.equal(controller.getSelection().version,'old');assert.match(repair.textContent,/结合退回原因补证/);
});

test('latest attempt and latest reviewable are explicit read-only choices',async()=>{
 const data=catalog(['09988',['new','good']]);data.companies[0].versions[1].reviewable=true;
 const env=setup(url=>response(url==='/api/report-center'?data:detail('09988',new URL(url,'http://local').searchParams.get('version'))));
 const c=env.api.mount(env.host,{code:'09988',version:'new'});await c.ready;
 await env.host.querySelectorAll('[data-rw-version-choice]')[1].onclick();assert.equal(c.getSelection().version,'good');assert.match(env.host.textContent,/较早快照/);
 await env.host.querySelectorAll('[data-rw-version-choice]')[0].onclick();assert.equal(c.getSelection().version,'new');assert.ok(env.calls.every(call=>!call.options.method));
});
test('no reviewable report disables the choice without switching company',async()=>{
 const env=setup(url=>response(url==='/api/report-center'?catalog(['09988',['candidate']]):detail('09988','candidate')));
 const c=env.api.mount(env.host,{code:'09988'});await c.ready;
 assert.equal(env.host.querySelectorAll('[data-rw-version-choice]')[1].disabled,true);
 assert.match(env.host.textContent,/尚无符合条件/);assert.equal(c.getSelection().code,'09988');
});
