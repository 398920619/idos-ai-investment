const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');

class Element{
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this.value='';this.hidden=false;this.disabled=false;this.classList={add(){}};this.style={};this._text='';}
 set textContent(value){this._text=String(value??'');this.children=[];}get textContent(){return this._text+this.children.map(e=>e.textContent).join(' ');}
 set innerHTML(html){this.children=[];const stack=[this];for(const token of html.match(/<[^>]+>|[^<]+/g)||[]){if(token.startsWith('</')){stack.pop();continue;}if(token.startsWith('<')){const match=token.match(/^<([\w-]+)/);if(!match)continue;const e=new Element(match[1]);for(const a of token.matchAll(/([\w-]+)(?:="([^"]*)")?/g)){if(a.index===1)continue;const key=a[1],value=a[2]??'';e.attributes[key]=value;if(key.startsWith('data-'))e.dataset[key.slice(5).replace(/-([a-z])/g,(_,x)=>x.toUpperCase())]=value;if(key==='disabled')e.disabled=true;if(key==='value')e.value=value;}stack.at(-1).append(e);if(!['INPUT','BR','HR'].includes(e.tagName))stack.push(e);}else stack.at(-1)._text+=token;}}
 append(...items){for(const item of items){this.children.push(item);if(this.tagName==='SELECT'&&this.children.length===1)this.value=item.value;}}
 prepend(...items){this.children.unshift(...items);}replaceChildren(...items){this.children=[];this._text='';this.append(...items);}
 addEventListener(name,fn){this['on'+name]=fn;}scrollIntoView(){}
 querySelectorAll(selector){const match=selector.match(/^\[([\w-]+)(?:="([^"]*)")?\]$/);if(!match)return [];return this.children.flatMap(e=>{const value=e.attributes[match[1]]??e.dataset[match[1].slice(5).replace(/-([a-z])/g,(_,x)=>x.toUpperCase())];return [...(value!==undefined&&(match[2]===undefined||value===match[2])?[e]:[]),...e.querySelectorAll(selector)];});}
 querySelector(selector){return this.querySelectorAll(selector)[0]||null;}
}
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
const response=value=>({ok:true,json:async()=>value});
const input=(code='A',version='report-a')=>({company:{code,report_version:version,currency:'CNY',unit:'订单',period:'2026年'},sources:{},canvas:{},stages:{},market:{}});
const result=(code='A',version='report-a',marker='保存经营结果')=>({input:input(code,version),ue:{status:'not_applicable',reason:marker},market:{status:'not_applicable',reason:'资料待补'},issues:[]});
function environment(handler){
 const calls=[],host=new Element('details');
 const context={window:{},URLSearchParams,document:{createElement:tag=>new Element(tag)},fetch:async(url,options={})=>{
  calls.push({url,options});const value=await handler(url,options);if(value!==undefined)return value;
  if(url.includes('/history?'))return response({records:[]});
  if(url.includes('/default?')){const query=new URL(url,'http://localhost').searchParams;return response({input:input(query.get('code'),query.get('report_version'))});}
  throw Error('Unexpected request '+url);
 }};
 vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../business-view.js'),'utf8'),context);
 const controller=context.window.IDOSBusinessWorkspace.mount(host);
 const control=name=>host.querySelector('[data-business-control="'+name+'"]');
 const busy=value=>{assert.equal(control('businessCalculate').disabled,value);assert.equal(control('businessSave').disabled,value);};
 return {host,calls,controller,control,busy};
}

test('switching to a saved version releases the prior calculation buttons and ignores its late result',async()=>{
 const pending=deferred();const env=environment(url=>url.endsWith('/calculate')?pending.promise:url.includes('/versions/')?response(result()):undefined);
 await env.controller.load('A','report-a');env.busy(false);
 const calculating=env.control('businessCalculate').onclick();env.busy(true);
 await env.control('businessVersions').onchange({target:{value:'saved-a'}});env.busy(false);
 assert.equal(env.controller.getSelection(),'saved-a');const status=env.control('businessStatus').textContent;
 pending.resolve(response({result:result('A','report-a','迟到旧结果')}));await calculating;
 env.busy(false);assert.equal(env.controller.getSelection(),'saved-a');assert.equal(env.control('businessStatus').textContent,status);
 assert.doesNotMatch(env.control('businessResult').textContent,/迟到旧结果/);
});

test('an old calculation finally cannot unlock a new company save operation',async()=>{
 const first=deferred(),second=deferred();let n=0;
 const env=environment(url=>url.endsWith('/calculate')?(++n===1?first.promise:second.promise):undefined);
 await env.controller.load('A','report-a');const old=env.control('businessCalculate').onclick();
 await env.controller.load('B','report-b');env.busy(false);
 const current=env.control('businessSave').onclick();env.busy(true);
 first.reject(Error('旧公司请求失败'));await old;env.busy(true);
 assert.equal(env.control('businessStatus').textContent,'正在本地计算…');
 second.resolve(response({id:'saved-b',result:result('B','report-b','新公司结果')}));await current;
 env.busy(false);assert.equal(env.controller.getSelection(),'saved-b');assert.match(env.control('businessResult').textContent,/新公司结果/);
});

test('a pending version load owns busy state after the old calculation finishes',async()=>{
 const calculating=deferred(),opening=deferred();
 const env=environment(url=>url.endsWith('/calculate')?calculating.promise:url.includes('/versions/')?opening.promise:undefined);
 await env.controller.load('A','report-a');const old=env.control('businessSave').onclick();
 const selected=env.control('businessVersions').onchange({target:{value:'saved-a'}});env.busy(true);
 calculating.resolve(response({id:'old-save',result:result()}));await old;env.busy(true);
 assert.equal(env.controller.getSelection(),null);
 opening.resolve(response(result()));await selected;env.busy(false);assert.equal(env.controller.getSelection(),'saved-a');
});

test('new unsaved research resets busy state even when an old response remains pending',async()=>{
 const pending=deferred();const env=environment(url=>url.endsWith('/calculate')?pending.promise:undefined);
 await env.controller.load('A','report-a');const old=env.control('businessCalculate').onclick();env.busy(true);
 await env.control('businessVersions').onchange({target:{value:''}});env.busy(false);assert.equal(env.controller.getSelection(),null);
 pending.resolve(response({result:result('A','report-a','旧输入结果')}));await old;
 env.busy(false);assert.doesNotMatch(env.control('businessResult').textContent,/旧输入结果/);
});

test('failed version loading restores editable state and both calculation actions',async()=>{
 const env=environment(url=>url.includes('/versions/')?{ok:false,json:async()=>({detail:'版本未找到'})}:undefined);
 await env.controller.load('A','report-a');await env.control('businessVersions').onchange({target:{value:'missing'}});
 env.busy(false);assert.match(env.control('businessStatus').textContent,/版本未找到/);assert.ok(env.control('businessEditor').children.length);
});

test('calculate and save cannot issue overlapping requests for the same state',async()=>{
 const pending=deferred();const env=environment(url=>url.endsWith('/calculate')?pending.promise:undefined);
 await env.controller.load('A','report-a');const calculation=env.control('businessCalculate').onclick();
 await env.control('businessSave').onclick();await env.control('businessCalculate').onclick();
 assert.equal(env.calls.filter(call=>call.options.method==='POST').length,1);env.busy(true);
 pending.resolve(response({result:result()}));await calculation;env.busy(false);
});

test('destroying during calculation never touches detached controls or publishes results',async()=>{
 const pending=deferred();const env=environment(url=>url.endsWith('/calculate')?pending.promise:undefined);
 await env.controller.load('A','report-a');const calculation=env.control('businessCalculate').onclick();env.controller.destroy();
 pending.resolve(response({result:result()}));await calculation;
 assert.equal(env.host.children.length,0);assert.equal(env.controller.getSelection(),null);
});
