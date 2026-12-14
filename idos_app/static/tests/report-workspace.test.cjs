const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');

class Element{
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this.style={};this.value='';this.hidden=false;this.disabled=false;this.className='';this.classList={add:()=>{}};this._text='';}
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

test('competition charts preserve cutoff, cited ranges, missing quarters and links for every calculation input', async()=>{
 const fixture=detail('09992','saved');
 fixture.view.industry_panorama={
  scope:'中国',cutoff:'2026-11-23',selected_phases:[],segments:[],rows:[],
  competition:{
   as_of:'2026-11-23',scope:'品牌样本',summary:'收入同比区间',
   headline:[{question:'谁拿利润？',answer:'需要核对品牌毛利率'}],
   sources:[{id:'a',name:'公告 A',period:'2026Q3'},{id:'b',name:'公告 B',period:'2025Q3'}],
   horizontal:{title:'同行份额与盈利',status:'样本比较',rows:[{label:'同比差',value:'推导值',observation_ids:['a','b']}]},
   charts:[{section:'horizontal',title:'同行样本',unit:'%',scope:'季度同比',periods:['2026Q1','2026Q2','2026Q3'],
    series:[{label:'品牌',points:[{period:'2026Q1',value:0,observation_ids:['b']},{period:'2026Q3',low:-50,high:-45,observation_ids:['a']}]}]}]
  }
 };
 const env=setup(url=>response(url==='/api/report-center'?catalog(['09992',['saved']]):fixture));
 vm.runInContext(fs.readFileSync(path.join(__dirname,'../competition-view.js'),'utf8'),env.context);
 const viewer=env.api.mount(env.host,{code:'09992',version:'saved'});await viewer.ready;
 const region=env.host.querySelector('[data-rw-section="industry-competition"]');
 assert.ok(region);assert.match(region.textContent,/谁拿利润/);
 assert.match(region.textContent,/0 %/);assert.match(region.textContent,/缺数/);assert.match(region.textContent,/-50 至 -45 %/);
 const nodes=e=>[e,...e.children.flatMap(nodes)];
 const links=nodes(region).filter(e=>e.tagName==='A');
 for(const a of links)assert.equal(new URL(a.href,'http://localhost').searchParams.get('as_of'),'2026-11-23');
 const range=links.find(a=>a.textContent==='-50 至 -45 %');assert.match(range.href,/id=a/);
 const derivation=nodes(region).find(e=>e.tagName==='DETAILS'&&e.children[0]?.textContent==='推导值');
 assert.equal(derivation.children.filter(e=>e.tagName==='A').length,2);
 assert.ok(env.calls.every(c=>!c.options.method));
});
function setup(fetcher){const body=new Element('body'),downloads=[],calls=[],businessLoads=[];const context={window:{IDOSBusinessWorkspace:{mount(host,options){return {load:async(code,version,s={})=>{businessLoads.push({code,version,...s});options.onSelect(s.businessVersion||null);},destroy(){}};} }},URL:class extends URL{static createObjectURL(){return 'blob:test';}static revokeObjectURL(){}},URLSearchParams,setTimeout:()=>0,document:{body,createElement(tag){const e=new Element(tag);if(tag==='a')e.click=()=>downloads.push({href:e.href,download:e.download});return e;}},fetch:async(url,options={})=>{calls.push({url:String(url),options});return fetcher(String(url),options);}};vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../report-workspace.js'),'utf8'),context);const host=new Element('div');return {api:context.window.IDOSReportWorkspace,context,host,calls,downloads,businessLoads};}

for(const [name,anchors,visible] of [['document-page mapping',{'D-original':[1,221]},true],['legacy page array',[1,221],true],['empty mapping',{},false],['empty array',[],false],['missing location',undefined,false],['invalid legacy text','221',false]]){
 test('saved quotation location supports '+name+' without changing evidence',async()=>{
  const d=detail('09992','frozen'),item={claim:'有来源的研究观点',observation:'保留原始引文，不改写内容。',page_anchors:anchors};
  d.view.strategy.W=[item];d.view.chapters=[{key:'core',title:'核心判断',items:[item],gaps:[]}];
  const before=JSON.stringify(d),env=setup(url=>response(url==='/api/report-center'?catalog(['09992',['frozen']]):d));
  const controller=env.api.mount(env.host,{code:'09992',version:'frozen'});await controller.ready;
  for(const key of ['chapters','strategy']){const text=env.host.querySelector('[data-rw="'+key+'"]').textContent;assert.equal(text.includes('原页定位：'),visible);if(visible)assert.ok(text.includes(JSON.stringify(anchors)));}
  assert.equal(JSON.stringify(d),before);assert.ok(env.calls.every(c=>!c.options.method));
 });
}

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

test('visual reader shows three complete claims, folds only overflow, and preserves chart lifecycle',async()=>{
 const payload=(code,version)=>{const d=detail(code,version);d.view.context={financial_period_display:'2025年',quote_currency:'HKD',valuation_currency:'CNY'};d.view.valuation={currency:'CNY'};d.view.financial_quality={cards:[]};d.view.chapters=['business','competition','finance','valuation','risk'].map(key=>({key,title:key,question:key+'问题',status:'待审阅',items:[1,2,3,4,5].map(n=>({claim:key+'论点'+n,alternative:'反方'+n,indicator:'观察'+n})),gaps:[],available_count:5}));return d;};
 const env=setup(url=>response(url==='/api/report-center'?catalog(['A',['a']],['B',['b']]):url.includes('code=A')?payload('A','a'):payload('B','b'))),mounted=[],destroyed=[];
 env.context.window.IDOSReportCharts={mountValuation(host,data){mounted.push(['valuation',data]);return {destroy:()=>destroyed.push('valuation')};},mountFinancial(host,data){mounted.push(['finance',data]);return {destroy:()=>destroyed.push('finance')};}};
 const reader=env.api.mount(env.host,{code:'A',version:'a'});await reader.ready;
 const chapters=env.host.querySelector('[data-rw="chapters"]');
 for(const card of chapters.children){assert.equal(card.children.filter(c=>c.className==='rw-argument').length,3);const more=card.children.find(c=>c.className==='rw-other-arguments');assert.ok(more);assert.notEqual(more.open,true);assert.equal(more.children.length,3);}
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

test('a visible unquoted W still needs repair and extracted margins remain leads',async()=>{
 const item=detail('TEST','one'),v=item.view;
 v.strategy.W=[{claim:'本地观察'}];v.strategy.O=[{claim:'客户需求'}];v.strategy.T=[{claim:'行业竞争'}];
 v.strategy_progress={usable_groups:3,repair_quadrants:['S','W','O'],groups:{
   W:{usable_count:0,candidate_count:2,eligible_rows:[],needs_repair:true,reason:'修订后校验失败',action:'核对产品成本'},
   SO:{status:'semantic_rejected',usable_count:0,needs_repair:true,reason:'业务范围不一致'}}};
 v.strategy_margin_lead={page:16,title:'半年报',url:'https://example.com/doc.pdf',quote:'表格原文',note:'本期毛利率复算',
   rows:[{product:'产品甲',margin:-10.04,change_pp:2.33}]};
 const env=setup(url=>response(url==='/api/report-center'?catalog(['TEST',['one']]):item));
 const reader=env.api.mount(env.host,{code:'TEST',version:'one'});await reader.ready;
 const area=env.host.querySelector('[data-rw="strategy"]');
 assert.match(area.textContent,/可引用前提 0 条 · 另有 2 条待核候选/);
 assert.match(area.textContent,/仅供阅读 · 本地观察/);
 assert.match(area.textContent,/未计入 W/);assert.match(area.textContent,/-10.04%/);assert.match(area.textContent,/\+2.33/);
 const walk=n=>[n,...n.children.flatMap(walk)],nodes=walk(area);
 assert.ok(nodes.some(n=>n.href==='https://example.com/doc.pdf#page=16'));
 const checks=walk(env.host.querySelector('[data-rw="strategy-repair"]')).filter(n=>n.type==='checkbox'&&n.checked);
 assert.deepEqual(checks.map(n=>n.value),['S','W','O']);
 assert.ok(env.calls.every(call=>!call.options.method));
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

test('comparison is explicit, company-bound, and leaves selected report/export unchanged',async()=>{
 const a=detail('09992','new'),b=detail('09992','old'),before=JSON.stringify([a,b]);
 const compared={code:'09992',current:{version:'new'},baseline:{version:'old'},current_covered:6,baseline_covered:7,note:'只比较保存文本',basis:[{label:'财报币种',current:'CNY',baseline:'CNY',status:'same'}],strategy:[{key:'WT',current_count:0,baseline_count:1,added:[],not_listed:['旧条件策略']}]};
 const env=setup(url=>response(url==='/api/report-center'?catalog(['09992',['new','old']]):url.includes('/compare?')?compared:url.includes('version=old')?b:a));
 const controller=env.api.mount(env.host,{code:'09992',version:'new'});await controller.ready;
 assert.ok(!env.calls.some(c=>c.url.includes('/compare?')));
 await env.host.querySelector('[data-rw="compare-run"]').onclick();
 const output=env.host.querySelector('[data-rw="comparison-output"]').textContent;
 assert.match(output,/当前版本不再列出 WT/);assert.match(output,/旧条件策略/);
 assert.equal(controller.getSelection().version,'new');assert.equal(JSON.stringify([a,b]),before);
 assert.ok(env.calls.every(c=>!c.options.method));
 const query=new URL(env.calls.at(-1).url,'http://local').searchParams;assert.equal(query.get('baseline'),'old');
});

test('a pending comparison cannot overwrite a different selected company',async()=>{
 const delayed=deferred();const env=setup(url=>url.includes('/compare?')?delayed.promise:response(url==='/api/report-center'?catalog(['A',['a','older']],['B',['b']]):url.includes('code=B')?detail('B','b'):detail('A','a')));
 const controller=env.api.mount(env.host,{code:'A',version:'a'});await controller.ready;
 const pending=env.host.querySelector('[data-rw="compare-run"]').onclick();await controller.open({code:'B',version:'b'});
 delayed.resolve(response({code:'A',current:{version:'a'},baseline:{version:'older'},strategy:[],basis:[]}));await pending;
 assert.equal(controller.getSelection().code,'B');assert.doesNotMatch(env.host.querySelector('[data-rw="comparison-output"]').textContent,/当前 a/);
 assert.equal(env.host.querySelector('[data-rw="compare-run"]').disabled,true);
});

test('changing comparison input rejects the old response and clears old output',async()=>{
 const pending=deferred();const env=setup(url=>url.includes('/compare?')?pending.promise:response(url==='/api/report-center'?catalog(['A',['a','b','c']]):detail('A','a')));
 const controller=env.api.mount(env.host,{code:'A',version:'a'});await controller.ready;
 const task=env.host.querySelector('[data-rw="compare-run"]').onclick(),input=env.host.querySelector('[data-rw="compare-baseline"]');input.value='c';input.onchange();
 pending.resolve(response({code:'A',current:{version:'a'},baseline:{version:'b'},strategy:[],basis:[]}));await task;
 assert.equal(env.host.querySelector('[data-rw="comparison-output"]').textContent,'');assert.match(env.host.querySelector('[data-rw="comparison-status"]').textContent,/重新比较/);
});

test('comparison failure is retryable without changing current report',async()=>{
 const env=setup(url=>url.includes('/compare?')?{ok:false,json:async()=>({detail:'读取失败'})}:response(url==='/api/report-center'?catalog(['A',['a','b']]):detail('A','a')));
 const controller=env.api.mount(env.host,{code:'A',version:'a'});await controller.ready;const button=env.host.querySelector('[data-rw="compare-run"]');await button.onclick();
 assert.match(env.host.querySelector('[data-rw="comparison-status"]').textContent,/比较未完成.*读取失败/);assert.equal(button.disabled,false);assert.equal(controller.getSelection().version,'a');
});

test('currency hint exposes model-basis fallback instead of claiming original reporting currency',async()=>{
 const d=detail('A','a');d.view.context={financial_currency:'HKD',financial_currency_basis:'按保存的模型金额口径展示，财报币种未单列，须核对'};
 const env=setup(url=>response(url==='/api/report-center'?catalog(['A',['a']]):d));const controller=env.api.mount(env.host,{code:'A',version:'a'});await controller.ready;
 assert.match(env.host.querySelector('[data-rw="basis"]').textContent,/财报币种未单列，须核对/);assert.doesNotMatch(env.host.querySelector('[data-rw="basis"]').textContent,/财报保留 HKD/);
});

const sourceReady=(version='old')=>{const d=detail('09992',version);d.report.company.report_date='2025-12-31';d.report.snapshot={stock:{financial_currency:'CNY'}};d.view.context.financial_currency='CNY';return d;};
const nodesOf=e=>[e,...e.children.flatMap(nodesOf)];
const sourceButton=(env,name)=>nodesOf(env.host).find(e=>e.tagName==='BUTTON'&&e.textContent===name);

test('source metadata and original observation are complete, safe, and period-specific',async()=>{
 const d=sourceReady();d.view.chapters=[{key:'core',title:'核心',items:[{claim:'观察',show_original:true,observation:'同页原文',source_details:[{provider:'机构',title:'全文标题',published_at:'2026-04-21',observation_period:'2025实际',url:'javascript:bad()',pages:[7],content_hash:'a'.repeat(64)}]}],gaps:[]}];
 const env=setup(url=>response(url==='/api/report-center'?catalog(['09992',['old']]):d));await env.api.mount(env.host,{code:'09992',version:'old'}).ready;
 assert.match(env.host.textContent,/2025实际/);assert.match(env.host.textContent,/全文标题/);assert.ok(nodesOf(env.host).some(n=>n.tagName==='DETAILS'&&n.open===true));assert.ok(!env.host.querySelectorAll('[href]').some(e=>String(e.href).startsWith('javascript:')));
});

test('source enrichment uses the captured report version and opens its saved candidate',async()=>{
 const env=setup((url,options)=>response(url==='/api/report-center'?catalog(['09992',['old','new']]):options.method==='POST'?{report:{company:{code:'09992'},version:'new'}}:sourceReady(url.includes('version=new')?'new':'old')));
 const reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;await sourceButton(env,'补充已核对原文并保存新研究版本').onclick();
 const request=env.calls.find(c=>c.url.endsWith('/source-depth'));assert.deepEqual(JSON.parse(request.options.body),{code:'09992',version:'old'});assert.equal(reader.getSelection().version,'new');
});

test('source response after company switch cannot replace the newly selected report',async()=>{
 const pending=deferred();const env=setup((url,options)=>url==='/api/report-center'?response(catalog(['09992',['old']],['00700',['tencent']])):options.method==='POST'?pending.promise:response(url.includes('code=00700')?detail('00700','tencent'):sourceReady()));
 const reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;const task=sourceButton(env,'补充已核对原文并保存新研究版本').onclick();await new Promise(setImmediate);await reader.open({code:'00700',version:'tencent'});pending.resolve(response({report:{company:{code:'09992'},version:'new'}}));await task;
 assert.equal(reader.getSelection().code,'00700');assert.equal(reader.getSelection().version,'tencent');
});

test('source check suppresses duplicate clicks, reports network failure, and can retry',async()=>{
 const pending=deferred();let posts=0;const env=setup((url,options)=>url==='/api/report-center'?response(catalog(['09992',['old']])):options.method==='POST'?(posts++,pending.promise):response(sourceReady()));
 await env.api.mount(env.host,{code:'09992',version:'old'}).ready;const button=sourceButton(env,'检查公开研报渠道（不调用 AI）'),task=button.onclick();await button.onclick();await new Promise(setImmediate);assert.equal(posts,1);
 pending.resolve(response({code:'09992',note:'不会把缓存当网络成功',items:[{provider:'机构',status:'unavailable',reason:'连接失败',title:'报告',url:'https://example.com',cached_pages:4}]}));await task;assert.equal(button.disabled,false);assert.match(env.host.textContent,/本次网络不可用/);assert.match(env.host.textContent,/不能当作本次网络成功/);await button.onclick();assert.equal(posts,2);
});

test('failed source save retains the selected base report and re-enables retry',async()=>{
 const env=setup((url,options)=>url==='/api/report-center'?response(catalog(['09992',['old']])):options.method==='POST'?{ok:false,json:async()=>({detail:'缺少原文，不写入'})}:response(sourceReady()));
 const reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;const button=sourceButton(env,'补充已核对原文并保存新研究版本');await button.onclick();assert.equal(reader.getSelection().version,'old');assert.equal(button.disabled,false);assert.match(env.host.textContent,/缺少原文，不写入/);
});

const synthesisName='整理多机构评判并保存新版本（不调用 AI）';
test('multi-source review preserves conflict, separate webpage anchors, and pending strategy status',async()=>{
 const d=sourceReady();d.view.strategy_synthesis={method:'人工候选；不是模型终审',cutoff:'2026-10-30',source_counts:{research_documents:6,research_institutions:5},premises:[{id:'W1',claim:'冻结的弱点候选',alternative:'仍有其他解释'}],topics:[{title:'费用口径冲突',verdict:'暂不采纳冲突数值',facts:'公司23.1%',support:'机构35.2%',counter:'口径未解释',judgment:'保留差异',conditions:'等待澄清',watch:'核对公告',fact_refs:['E1'],support_refs:['E1'],counter_refs:[]}],evidence:[{id:'E1',quote:'Short exact quotation',anchor:'正文标题',page:null,source:{title:'Article',kind:'官网公开文章',provider:'Institution',published_at:'2026-08-21',observation_period:'2026H1',content_hash:'a'.repeat(64),url:'https://example.com/research'}}],actions:[{tows_type:'WO',status:'bridge_pending',strategy_refs:['W1','O1'],claim:'有条件的待核查路径',company_action:'小范围试验',investor_action:'核对披露',cost:'未知',missing:'同地区同SKU数据',falsifier:'转化无改善'}],source_limits:['不是全文PDF'],retired:[]};
 const env=setup(url=>response(url==='/api/report-center'?catalog(['09992',['old']]):d));await env.api.mount(env.host,{code:'09992',version:'old'}).ready;
 assert.match(env.host.textContent,/公司23.1%/);assert.match(env.host.textContent,/机构35.2%/);assert.match(env.host.textContent,/5家/);assert.match(env.host.textContent,/关键桥接待补/);assert.match(env.host.textContent,/网页正文定位/);assert.doesNotMatch(env.host.textContent,/PDF第null页/);
 const evidenceButton=nodesOf(env.host).find(n=>n.tagName==='BUTTON'&&n.textContent==='E1');evidenceButton.onclick();assert.ok(nodesOf(env.host).some(n=>n.scrolled));
 d.view.strategy_synthesis.superseded=true;
});
test('multi-source save captures selected version and never makes duplicate concurrent requests',async()=>{
 const pending=deferred();const env=setup((url,options)=>options.method==='POST'?pending.promise:response(url==='/api/report-center'?catalog(['09992',['old','new']]):sourceReady(url.includes('version=new')?'new':'old')));
 const reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;const b=sourceButton(env,synthesisName),task=b.onclick();await b.onclick();
 assert.equal(env.calls.filter(c=>c.options.method==='POST').length,1);assert.deepEqual(JSON.parse(env.calls.find(c=>c.options.method==='POST').options.body),{code:'09992',version:'old'});
 pending.resolve(response({report:{company:{code:'09992'},version:'new'}}));await task;assert.equal(reader.getSelection().version,'new');
});
test('multi-source response cannot replace a newer company selection',async()=>{
 const pending=deferred();const env=setup((url,options)=>options.method==='POST'?pending.promise:response(url==='/api/report-center'?catalog(['09992',['old']],['00700',['tencent']]):url.includes('code=00700')?detail('00700','tencent'):sourceReady()));
 const reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;const task=sourceButton(env,synthesisName).onclick();await reader.open({code:'00700',version:'tencent'});pending.resolve(response({report:{company:{code:'09992'},version:'new'}}));await task;assert.equal(reader.getSelection().code,'00700');assert.equal(sourceButton(env,synthesisName),undefined);
});
test('failed original verification is retryable and keeps the current report',async()=>{
 const env=setup((url,options)=>options.method==='POST'?{ok:false,json:async()=>({detail:'原文指纹不符，未保存'})}:response(url==='/api/report-center'?catalog(['09992',['old']]):sourceReady()));const reader=env.api.mount(env.host,{code:'09992',version:'old'});await reader.ready;const b=sourceButton(env,synthesisName);await b.onclick();assert.equal(reader.getSelection().version,'old');assert.equal(b.disabled,false);assert.match(env.host.textContent,/原文指纹不符/);
});
test('superseded multi-source judgments visibly retain their frozen premise basis',async()=>{
 const d=sourceReady();d.view.strategy_synthesis={superseded:true,method:'候选',cutoff:'2026-10-30',source_counts:{},premises:[{id:'S1',claim:'历史前提内容',alternative:'旧边界'}],topics:[],actions:[],evidence:[],source_limits:[],retired:[]};const env=setup(url=>response(url==='/api/report-center'?catalog(['09992',['old']]):d));await env.api.mount(env.host,{code:'09992',version:'old'}).ready;assert.match(env.host.textContent,/不能把其中编号套用/);assert.match(env.host.textContent,/历史前提内容/);
});
test('cash review compares raw evidence and retains separate edits when switching draft styles',async()=>{
 const fixture=detail('002129','saved');
 fixture.cash_review={title:'现金缺口缩小',why:'支出下降',current:'2026年前三季度',previous:'2025年前三季度',lead:'数据',basis:'来源',limit:'仅限现金覆盖',
 rows:[0,1,2].map(n=>({label:'金额',before:'1.00',now:'2.00',change:'1.00',raw:['100000000','200000000']})),
 sources:[{label:'三季报',url:'https://example.com/doc.pdf'}],notes:[],drafts:{雪球短评:'短稿',公众号开头:'长稿'}};
 const e=setup(url=>response(url==='/api/report-center'?catalog(['002129',['saved']]):fixture));
 await e.api.mount(e.host,{code:'002129',version:'saved'}).ready;
 const card=e.host.querySelector('[data-rw-cash]');assert.match(card.textContent,/现金缺口缩小/);
 const walk=n=>[n,...n.children.flatMap(walk)],nodes=walk(card);
 const text=nodes.find(x=>x.tagName==='TEXTAREA');
 assert.equal(text.value,'短稿');text.value='短稿修改';
 nodes.find(n=>n.textContent==='公众号开头').onclick();assert.equal(text.value,'长稿');
 nodes.find(n=>n.textContent==='雪球短评').onclick();assert.equal(text.value,'短稿修改');
});
