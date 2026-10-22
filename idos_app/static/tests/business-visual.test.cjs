const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const business=require('../business-view.js');
const stage=(overrides={})=>({currency:'CNY',period:'2026年10月',unit:'单店每月订单',unit_price:100,variable_cost_per_unit:60,fixed_cost:30000,volume:1000,capacity_units:2000,...overrides});
const metrics={unit_contribution:40,contribution_margin:.4,revenue:100000,operating_profit:10000,breakeven_volume:750,breakeven_within_capacity:true};

test('conditional profit curve agrees with stored arithmetic, shows threshold, and never invents missing costs',()=>{
 assert.equal(business.profitAt(stage(),1000),10000);
 const curve=business.profitCurve(stage(),metrics);assert.equal(curve.threshold,750);assert.equal(curve.current.profit,10000);assert.equal(curve.segments.length,1);
 assert.equal(business.profitAt(stage({fixed_cost:null}),1000),null);
 assert.match(business.profitCurve(stage({fixed_cost:null}),metrics).reason,/未齐/);
 assert.match(business.profitCurve(stage(),{...metrics,operating_profit:9999}).reason,/不一致/);
 assert.match(business.profitCurve(stage({period:''}),metrics).reason,/经营期间/);
 assert.match(business.profitCurve(stage({volume:1e30,capacity_units:2e30}),{}).reason,/溢出/);
});

test('step costs use ceil at exact capacity boundaries and split the curve at each discontinuity',()=>{
 const s=stage({volume:2500,capacity_units:3000,expansion_base_volume:1000,step_volume:1000,step_fixed_cost:5000});
 assert.equal(business.profitAt(s,1000),10000);assert.equal(business.profitAt(s,2000),45000);
 assert.ok(Math.abs(business.profitAt(s,1000.0001)-5000.004)<1e-7);
 const curve=business.profitCurve(s,{breakeven_volume:750,operating_profit:60000});assert.equal(curve.segments.length,3);
 for(let i=1;i<curve.segments.length;i++){const prior=curve.segments[i-1].at(-1),next=curve.segments[i][0];assert.ok(next.volume>prior.volume);assert.ok(next.profit<prior.profit);}
 assert.equal(business.profitAt(stage({expansion_base_volume:1000,step_volume:1000,step_fixed_cost:null}),500),null);
 assert.equal(business.profitAt(stage({expansion_base_volume:1000,step_volume:1000,step_fixed_cost:0}),1001),10040);
});

test('capacity bounds the feasible curve without moving an infeasible current point or pretending threshold is attainable',()=>{
 const curve=business.profitCurve(stage({capacity_units:500}),metrics);
 assert.equal(curve.end,500);assert.equal(curve.threshold,750);assert.equal(curve.current,null);assert.equal(curve.currentBeyondCapacity,true);
 const unknown=business.profitCurve(stage({capacity_units:null}),metrics);assert.match(unknown.note,/未填产能上限/);
 assert.match(business.profitCurve(stage({capacity_units:0}),metrics).reason,/有效交易量/);
});

const marketInput={currency:'CNY',period:'2028年',boundary:'中国某产品净收入市场',revenue_basis:'net_revenue',target_year:2028,capacity_revenue:800000};
test('market bars share a true numeric scale and retain partial missingness and capacity provenance',()=>{
 const result={input:{market:marketInput},market:{metrics:{TAM:10000000,SAM:5000000,demand_SOM:1000000,SOM:800000}}};
 const chart=business.marketBars(result);assert.deepEqual(chart.rows.map(row=>row.percent),[100,50,10,8]);assert.equal(chart.capacity,800000);
 const partial=business.marketBars({input:result.input,market:{metrics:{TAM:100,SAM:0}}});assert.deepEqual(partial.rows.map(row=>row.key),['TAM','SAM']);assert.equal(partial.rows[1].percent,0);
 assert.match(business.marketBars({input:{market:{...marketInput,revenue_basis:'GMV'}},market:result.market}).reason,/净收入口径/);
 assert.equal(business.marketBars({market:{status:'not_applicable',reason:'金融专用模型'}}).reason,'金融专用模型');
});

class Element{
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this.value='';this.hidden=false;this.disabled=false;this.className='';this.classList={add:()=>{}};this.style={};this._text='';}
 set textContent(value){this._text=String(value??'');this.children=[];}get textContent(){return this._text+this.children.map(x=>x.textContent).join(' ');}
 set innerHTML(html){this.children=[];const stack=[this];for(const token of html.match(/<[^>]+>|[^<]+/g)||[]){if(token.startsWith('</')){stack.pop();continue;}if(token.startsWith('<')){const m=token.match(/^<([\w-]+)/);if(!m)continue;const e=new Element(m[1]);for(const a of token.matchAll(/([\w-]+)(?:="([^"]*)")?/g)){if(a.index===1)continue;const key=a[1],v=a[2]??'';e.attributes[key]=v;if(key.startsWith('data-'))e.dataset[key.slice(5).replace(/-([a-z])/g,(_,x)=>x.toUpperCase())]=v;if(key==='hidden')e.hidden=true;if(key==='disabled')e.disabled=true;if(key==='value')e.value=v;}stack.at(-1).append(e);if(!['INPUT','BR','HR','META','LINK'].includes(e.tagName)&&!token.endsWith('/>'))stack.push(e);}else stack.at(-1)._text+=token;}}
 append(...items){for(const item of items){this.children.push(item);item.parent=this;if(this.tagName==='SELECT'&&this.children.length===1)this.value=item.value;}}
 prepend(...items){this.children.unshift(...items);}replaceChildren(...items){this.children=[];this._text='';if(this.tagName==='SELECT')this.value='';this.append(...items);}
 setAttribute(key,value){this.attributes[key]=value;}addEventListener(name,fn){this['on'+name]=fn;}scrollIntoView(){this.scrolled=true;}
 matches(selector){const m=selector.match(/^\[([\w-]+)(?:="?([^\]"]+)"?)?\]$/);if(!m)return false;const actual=m[1].startsWith('data-')?this.dataset[m[1].slice(5).replace(/-([a-z])/g,(_,x)=>x.toUpperCase())]:this.attributes[m[1]];return actual!==undefined&&(m[2]===undefined||actual===m[2]);}
 querySelectorAll(selector){return this.children.flatMap(e=>[...(e.matches(selector)?[e]:[]),...e.querySelectorAll(selector)]);}querySelector(selector){return this.querySelectorAll(selector)[0]||null;}
}
const descendants=node=>[node,...node.children.flatMap(descendants)];
const response=value=>({ok:true,json:async()=>value});
const input=()=>({company:{code:'09992',report_version:'v1',currency:'CNY',period:'2026年10月',unit:'单店每月订单'},sources:{},canvas:{},stages:{current:stage(),breakeven:stage({volume:750}),mature:stage({volume:1200})},market:{...marketInput}});
function fixture(){return {input:input(),ue:{current:{...stage(),metrics:{...metrics}},breakeven:{...stage({volume:750}),metrics:{...metrics,operating_profit:0}},mature:{...stage({volume:1200}),metrics:{...metrics,operating_profit:18000}}},market:{metrics:{TAM:10000000,SAM:5000000,demand_SOM:1000000,SOM:800000}},issues:[]};}
function environment(fetcher){const calls=[],downloads=[],context={window:{},URLSearchParams,URL:{createObjectURL:()=> 'blob:test',revokeObjectURL:()=>{}},setTimeout:()=>0,document:{createElement:tag=>{const e=new Element(tag);if(tag==='a')e.click=()=>downloads.push({href:e.href,download:e.download});return e;},createElementNS:(_,tag)=>new Element(tag)},fetch:async(url,options={})=>{calls.push({url:String(url),options});return fetcher(String(url),options);}};vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../business-view.js'),'utf8'),context);const host=new Element('details');return {context,host,calls,downloads,api:context.window.IDOSBusinessWorkspace};}

test('saved result is read-only and shown before the collapsed editor; dirty inputs remove charts and disable frozen exports',async()=>{
 const env=environment(url=>response(url.includes('/default?')?{input:input()}:url.includes('/history?')?{records:[]}:fixture()));
 const controller=env.api.mount(env.host);await controller.load('09992','v1',{businessVersion:'biz1'});
 assert.equal(controller.getSelection(),'biz1');assert.equal(env.host.querySelector('[data-business-control="businessEditorPanel"]').open,false);assert.equal(env.host.querySelector('[data-business-control="businessEmpty"]').hidden,true);
 const result=env.host.querySelector('[data-business-control="businessResult"]');assert.match(result.textContent,/三个独立的条件状态/);assert.match(result.textContent,/TAM/);assert.ok(descendants(result).some(e=>e.tagName==='SVG'));assert.ok(!descendants(result).some(e=>Object.values(e.attributes).some(v=>String(v).includes('NaN'))));
 assert.ok(env.calls.every(call=>!call.options.method));
 const field=descendants(env.host.querySelector('[data-business-control="businessEditor"]')).find(e=>e.tagName==='INPUT');field.value='USD';field.oninput();
 assert.equal(controller.getSelection(),null);assert.equal(result.children.length,0);assert.ok(env.host.querySelectorAll('[data-business-export]').every(button=>button.disabled));assert.match(env.host.querySelector('[data-business-control="businessEmpty"]').textContent,/输入已改变/);
});

test('no saved model starts with a specific input path, not fictitious unit metrics or SVG',async()=>{
 const env=environment(url=>response(url.includes('/history?')?{records:[]}:{input:input()}));const controller=env.api.mount(env.host);await controller.load('09992','v1');
 assert.equal(controller.getSelection(),null);assert.equal(env.host.querySelector('[data-business-control="businessEmpty"]').hidden,false);assert.match(env.host.textContent,/尚未选择保存的经营结果/);assert.ok(!descendants(env.host).some(e=>e.tagName==='SVG'));
});

test('a calculation for another report is rejected and cannot populate visual results',async()=>{
 const env=environment((url,options)=>{if(options.method==='POST'){const wrong=fixture();wrong.input.company.report_version='OTHER';return response({result:wrong});}return response(url.includes('/history?')?{records:[]}:{input:input()});});
 const controller=env.api.mount(env.host);await controller.load('09992','v1');await env.host.querySelector('[data-business-control="businessCalculate"]').onclick();
 assert.match(env.host.querySelector('[data-business-control="businessStatus"]').textContent,/版本不匹配/);assert.equal(env.host.querySelector('[data-business-control="businessResult"]').children.length,0);assert.equal(controller.getSelection(),null);
});

test('default operating clues for another company are rejected before they populate the editor',async()=>{
 const wrong=input();wrong.company.code='OTHER';
 const env=environment(()=>response({input:wrong}));const controller=env.api.mount(env.host);await controller.load('09992','v1');
 assert.equal(env.calls.length,1);assert.match(env.host.querySelector('[data-business-control="businessStatus"]').textContent,/公司或报告版本不匹配/);
 assert.equal(env.host.querySelector('[data-business-control="businessEditor"]').children.length,0);assert.equal(controller.getSelection(),null);
});

test('switching reports while an export body is still loading never downloads the old operating version',async()=>{
 let releaseBlob;const body=new Promise(resolve=>releaseBlob=resolve);
 const env=environment(url=>{
  if(url.includes('/export?'))return {ok:true,blob:()=>body};
  if(url.includes('/history?'))return response({records:[]});
  if(url.includes('/versions/'))return response(fixture());
  const selected=input();if(url.includes('code=MSFT'))selected.company={...selected.company,code:'MSFT',report_version:'v2'};
  return response({input:selected});
 });
 const controller=env.api.mount(env.host);await controller.load('09992','v1',{businessVersion:'biz1'});
 const pending=env.host.querySelectorAll('[data-business-export]')[0].onclick();await new Promise(setImmediate);
 const query=new URL(env.calls.at(-1).url,'http://localhost').searchParams;assert.equal(query.get('code'),'09992');assert.equal(query.get('version'),'v1');assert.equal(query.get('business_version'),'biz1');
 await controller.load('MSFT','v2');releaseBlob({});await pending;
 assert.equal(env.downloads.length,0);assert.equal(controller.getSelection(),null);
});
