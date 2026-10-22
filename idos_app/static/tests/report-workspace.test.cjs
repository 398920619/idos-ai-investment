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

test('historical report opens without quotes or AI; all strategy groups and exact failure reasons remain visible',async()=>{
 const env=setup(url=>response(url==='/api/report-center'?catalog(['09992',['old']]):detail('09992','old')));const selected=[];const controller=env.api.mount(env.host,{code:'09992',version:'old',onSelect:s=>selected.push(s)});await controller.ready;
 assert.equal(controller.getSelection().version,'old');assert.ok(selected.at(-1).report);assert.equal(env.calls.length,2);assert.ok(env.calls.every(x=>!x.options.method));
 assert.equal(env.host.querySelector('[data-rw="strategy"]').children.length,8);assert.match(env.host.textContent,/调用超时，未完成威胁审核/);assert.match(env.host.textContent,/T · 威胁/);assert.ok(!env.host.querySelectorAll('[href]').some(x=>String(x.href).startsWith('javascript:')));
 assert.equal(env.businessLoads[0].code,'09992');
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
