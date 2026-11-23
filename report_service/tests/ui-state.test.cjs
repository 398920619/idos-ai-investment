const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const script=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8');
const flush=()=>new Promise(resolve=>setImmediate(resolve));
function setup(){
 const elements=new Map();
 function element(){return {children:[],dataset:{},value:'',hidden:false,disabled:false,textContent:'',events:{},append(...nodes){this.children.push(...nodes);},replaceChildren(...nodes){this.children=[...nodes];},addEventListener(name,handler){this.events[name]=handler;},scrollIntoView(){}};}
 const node=id=>{if(!elements.has(id))elements.set(id,element());return elements.get(id);};
 const pending=[];
 const ctx=vm.createContext({document:{getElementById:node,createElement:element},URL,URLSearchParams,Date,fetch:async(url)=>{
  if(url==='/api/health')return {ok:true,json:async()=>({today:'2026-11-02'})};
  if(url==='/api/sources')return {ok:true,json:async()=>({limits:[]})};
  return new Promise(resolve=>pending.push({url,finish(value,ok=true){resolve({ok,json:async()=>value});}}));
 }});
 vm.runInContext(script,ctx);
 return {node,pending,run:code=>vm.runInContext(code,ctx)};
}
const company={id:'HK:09992',name:'泡泡玛特'};
function result(title='新结果',hasMore=false){return {items:[{id:title,title,material_type:'broker_research'}],sources:[{name:'测试渠道',status:'ok',items:1,has_more:hasMore}],status:'ok',coverage_complete:false,note:'隔离测试记录'};}

test('editing company while an identity request is pending prevents stale candidates and unlocks lookup',async()=>{
 const s=setup();await flush();s.node('query').value='旧公司';const first=s.node('lookup').onsubmit({preventDefault(){}});await flush();
 s.node('query').value='新公司';s.node('query').events.input();const second=s.node('lookup').onsubmit({preventDefault(){}});await flush();
 s.pending[1].finish({items:[company],matched_count:1,note:'',sources:[]});await second;
 s.pending[0].finish({items:[{id:'A:600519',name:'旧公司'}],matched_count:1,note:'',sources:[]});await first;
 assert.equal(s.node('companies').children.length,1);assert.equal(s.node('companies').children[0].children[0].textContent,'泡泡玛特');assert.equal(s.node('lookupButton').disabled,false);
});
test('changing report filters clears old pagination and older responses cannot overwrite new cards',async()=>{
 const s=setup();await flush();s.run('company='+JSON.stringify(company));const old=s.run('searchReports()');await flush();
 s.node('kind').value='research';s.node('kind').events.change();assert.equal(s.node('next').disabled,true);assert.equal(s.node('previous').disabled,true);
 const current=s.run('searchReports()');await flush();s.pending[1].finish(result());await current;s.pending[0].finish(result('旧结果'));await old;
 assert.equal(s.node('reports').children.length,1);assert.equal(s.node('reports').children[0].children[0].textContent,'新结果');assert.equal(s.node('searchButton').disabled,false);
});
test('leaving a company during PDF acquisition hides the old verification without stranding its button',async()=>{
 const s=setup();await flush();s.run('company='+JSON.stringify(company));s.run("var testButton=document.createElement('button');var request=verify({id:'old',title:'旧研报'},testButton)");await flush();
 assert.equal(s.run('testButton.disabled'),true);s.node('query').events.input();
 s.pending[0].finish({file_state:'complete_pdf',pages:[],issues:[]});await s.run('request');
 assert.equal(s.node('verification').hidden,true);assert.equal(s.node('verifyContent').children.length,0);assert.equal(s.run('testButton.disabled'),false);
});
test('failed pagination restores retry and previous-page controls; page limit disables next',async()=>{
 const s=setup();await flush();s.run('company='+JSON.stringify(company)+';page=2');let task=s.run('searchReports()');await flush();s.pending[0].finish({detail:'隔离故障'},false);await task;
 assert.match(s.node('searchStatus').textContent,/隔离故障/);assert.equal(s.node('searchButton').disabled,false);assert.equal(s.node('previous').disabled,false);
 s.run('page=20');task=s.run('searchReports()');await flush();s.pending[1].finish(result('末页',true));await task;assert.equal(s.node('next').disabled,true);
});
test('PDF acquisition failure stays explicit and restores retry without fabricating document contents',async()=>{
 const s=setup();await flush();s.run('company='+JSON.stringify(company));s.run("var testButton=document.createElement('button');var request=verify({id:'old',title:'旧研报'},testButton)");await flush();
 s.pending[0].finish({detail:'来源暂不可用'},false);await s.run('request');assert.equal(s.run('testButton.disabled'),false);assert.match(s.node('verifyStatus').textContent,/来源暂不可用/);assert.equal(s.node('verifyContent').children.length,0);
});
