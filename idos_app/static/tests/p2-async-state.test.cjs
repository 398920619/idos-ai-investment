const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=(name,override)=>fs.readFileSync(override||path.join(__dirname,'..',name),'utf8');
const studioSource=read('studio.js',process.env.IDOS_STUDIO_SOURCE),appSource=read('app.js',process.env.IDOS_APP_SOURCE);
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return{promise,resolve,reject};};
const response=(value,ok=true)=>({ok,json:async()=>value});
class Element{
 constructor(tag='div'){this.tagName=tag.toUpperCase();this.children=[];this.value='';this.checked=false;this.disabled=false;this.events={};this.style={};this.dataset={};this._text='';this.classList={add(){},remove(){},contains(){return false;}};}
 set textContent(v){this._text=String(v??'');this.children=[];}get textContent(){return this._text+this.children.map(x=>x.textContent).join(' ');}
 set innerHTML(v){this.textContent=v;}get innerHTML(){return this.textContent;}
 append(...items){this.children.push(...items);}replaceChildren(...items){this._text='';this.children=items;}
 addEventListener(type,fn){(this.events[type]??=[]).push(fn);}emit(type){for(const fn of this.events[type]||[])fn({target:this,preventDefault(){}});}
 querySelectorAll(){return [];}closest(){return null;}focus(){}get isConnected(){return true;}
}
function studio(handler){
 const nodes={},calls=[],options=[],$=id=>nodes[id]??=new Element();
 const document={getElementById:$,createElement:tag=>new Element(tag)};
 const c={document,window:{IDOSInputDialog:{open:async o=>options.push(o)}},fetch:async(url,config)=>{const call={url,body:config?.body?JSON.parse(config.body):undefined};calls.push(call);return handler?handler(call):response([]);}};
 vm.createContext(c);
 vm.runInContext(studioSource.slice(studioSource.indexOf('const $='),studioSource.indexOf('const download='))+studioSource.slice(studioSource.indexOf('function item('),studioSource.indexOf('const localTime='))+studioSource.slice(studioSource.indexOf("$('reviewForm')"),studioSource.indexOf('try{const handoff=')),c);
 const edit=(id,value,type='input')=>{const n=$(id);if(typeof value==='boolean')n.checked=value;else n.value=value;n.emit(type);};
 return{c,$,calls,options,edit,click:id=>$(id).onclick(),list:()=>c.forecasts(),memories:()=>c.memories()};
}
const memoryRow=text=>({id:text,updated_at:'QA',payload:{text}});
const forecastRow=(id,settled=false)=>({id,payload:{thesis:'QA '+id,target_period:'QA period',due_at:'2000-01-01T00:00:00Z',...(settled?{outcome:{abs_error:0}}:{})}});
function fields(e){e.edit('feedbackText','QA first feedback');e.edit('feedbackCategory','问题','change');e.edit('memoryText','QA first memory');e.edit('memoryConfirm',true,'change');}
test('unchanged feedback still saves the same payload and clears only its text',async()=>{
 const e=studio(()=>response({ok:true}));fields(e);await e.click('saveFeedback');assert.deepEqual(e.calls[0].body,{category:'问题',text:'QA first feedback'});assert.equal(e.$('feedbackText').value,'');assert.equal(e.$('feedbackCategory').value,'问题');
});
test('feedback typed while saving survives the old success and is not automatically submitted',async()=>{
 const wait=deferred(),e=studio(()=>wait.promise);fields(e);const pending=e.click('saveFeedback');e.edit('feedbackText','QA second feedback');wait.resolve(response({ok:true}));await pending;
 assert.equal(e.$('feedbackText').value,'QA second feedback');assert.equal(e.calls.length,1);assert.match(e.$('notice').textContent,/新输入.*保留/);
});
test('changing feedback category preserves the draft belonging to the new category',async()=>{
 const wait=deferred(),e=studio(()=>wait.promise);fields(e);const pending=e.click('saveFeedback');e.edit('feedbackCategory','建议','change');wait.resolve(response({ok:true}));await pending;assert.equal(e.$('feedbackText').value,'QA first feedback');assert.equal(e.$('feedbackCategory').value,'建议');
});
test('feedback edited and restored to the same text is still an unsubmitted edit',async()=>{
 const wait=deferred(),e=studio(()=>wait.promise);fields(e);const pending=e.click('saveFeedback');e.edit('feedbackText','QA temporary');e.edit('feedbackText','QA first feedback');wait.resolve(response({ok:true}));await pending;assert.equal(e.$('feedbackText').value,'QA first feedback');
});
test('feedback save failure keeps input, releases the button and supports explicit retry',async()=>{
 let fail=true;const e=studio(()=>fail?Promise.reject(Error('QA write failed')):response({ok:true}));fields(e);await e.click('saveFeedback');assert.equal(e.$('feedbackText').value,'QA first feedback');assert.equal(e.$('saveFeedback').disabled,false);assert.match(e.$('notice').textContent,/QA write failed/);
 fail=false;await e.click('saveFeedback');assert.equal(e.calls.length,2);assert.equal(e.$('feedbackText').value,'');
});
test('repeated clicks while feedback is saving cannot duplicate a request',async()=>{
 const wait=deferred(),e=studio(()=>wait.promise);fields(e);const pending=e.click('saveFeedback');await e.click('saveFeedback');assert.equal(e.calls.length,1);wait.resolve(response({ok:true}));await pending;assert.equal(e.$('saveFeedback').disabled,false);
});
test('unchanged memory saves explicit confirmation, clears its form and refreshes its list',async()=>{
 const e=studio(call=>response(call.body?{ok:true}:[memoryRow('QA first memory')]));fields(e);await e.click('saveMemory');assert.deepEqual(e.calls[0].body,{text:'QA first memory',confirmed:true});assert.equal(e.$('memoryText').value,'');assert.equal(e.$('memoryConfirm').checked,false);assert.match(e.$('memories').textContent,/QA first memory/);
});
test('new memory input and its current confirmation survive an older save success',async()=>{
 const wait=deferred(),e=studio(call=>call.body?wait.promise:response([memoryRow('QA first memory')]));fields(e);const pending=e.click('saveMemory');e.edit('memoryText','QA second memory');wait.resolve(response({ok:true}));await pending;
 assert.equal(e.$('memoryText').value,'QA second memory');assert.equal(e.$('memoryConfirm').checked,true);assert.equal(e.calls.filter(x=>x.body).length,1);assert.match(e.$('notice').textContent,/新输入.*保留/);assert.doesNotMatch(e.$('memories').textContent,/QA second memory/);
});
test('unchecking memory confirmation while saving is retained without erasing text',async()=>{
 const wait=deferred(),e=studio(call=>call.body?wait.promise:response([]));fields(e);const pending=e.click('saveMemory');e.edit('memoryConfirm',false,'change');wait.resolve(response({ok:true}));await pending;assert.equal(e.$('memoryText').value,'QA first memory');assert.equal(e.$('memoryConfirm').checked,false);
});
test('memory edited and changed back remains a draft rather than being cleared',async()=>{
 const wait=deferred(),e=studio(call=>call.body?wait.promise:response([]));fields(e);const pending=e.click('saveMemory');e.edit('memoryText','QA temporary');e.edit('memoryText','QA first memory');wait.resolve(response({ok:true}));await pending;assert.equal(e.$('memoryText').value,'QA first memory');assert.equal(e.$('memoryConfirm').checked,true);
});
test('memory write failure retains the draft and confirmation and permits explicit retry',async()=>{
 let fail=true;const e=studio(call=>call.body&&fail?Promise.reject(Error('QA write failed')):response(call.body?{ok:true}:[]));fields(e);await e.click('saveMemory');assert.equal(e.$('memoryText').value,'QA first memory');assert.equal(e.$('memoryConfirm').checked,true);assert.equal(e.$('saveMemory').disabled,false);fail=false;await e.click('saveMemory');assert.equal(e.calls.filter(x=>x.body).length,2);assert.equal(e.$('memoryText').value,'');
});
test('a memory list failure after a successful save is reported as saved without retrying the write',async()=>{
 const e=studio(call=>call.body?response({ok:true}):Promise.reject(Error('QA list failed')));fields(e);await e.click('saveMemory');assert.match(e.$('notice').textContent,/已保存.*列表刷新失败.*勿重复/);assert.equal(e.calls.filter(x=>x.body).length,1);assert.equal(e.$('memoryText').value,'');assert.equal(e.$('saveMemory').disabled,false);
});
test('a memory list failure cannot erase edits made while the write was pending',async()=>{
 const wait=deferred(),e=studio(call=>call.body?wait.promise:Promise.reject(Error('QA list failed')));fields(e);const pending=e.click('saveMemory');e.edit('memoryText','QA second memory');wait.resolve(response({ok:true}));await pending;assert.equal(e.$('memoryText').value,'QA second memory');assert.equal(e.$('memoryConfirm').checked,true);assert.match(e.$('notice').textContent,/已保存.*列表刷新失败/);
});
test('an older forecast response cannot replace the later forecast list',async()=>{
 const old=deferred(),fresh=deferred();let n=0;const e=studio(()=>++n===1?old.promise:fresh.promise),a=e.list(),b=e.list();fresh.resolve(response([forecastRow('new')]));await b;old.resolve(response([]));await a;assert.match(e.$('forecasts').textContent,/QA new/);
});
test('a superseded forecast error does not override the newer successful state',async()=>{
 const old=deferred();let n=0;const e=studio(()=>++n===1?old.promise:response([forecastRow('new')]));const a=e.list();await e.list();old.reject(Error('QA old error'));await a;assert.match(e.$('forecasts').textContent,/QA new/);
});
test('the latest forecast failure leaves the previous list visible and still reports the error',async()=>{
 let fail=false;const e=studio(()=>fail?Promise.reject(Error('QA latest error')):response([forecastRow('existing')]));await e.list();fail=true;await assert.rejects(e.list(),/QA latest error/);assert.match(e.$('forecasts').textContent,/QA existing/);
});
test('a freeze refresh supersedes the pending initial forecast list without freezing twice',async()=>{
 const old=deferred();let gets=0;const e=studio(call=>call.body?response({ok:true}):++gets===1?old.promise:response([forecastRow('frozen')]));
 const initial=e.list();for(const id of ['fPrediction','fTolerance'])e.$(id).value='0';e.$('fDue').value='2000-01-01';await e.click('freeze');old.resolve(response([]));await initial;assert.match(e.$('forecasts').textContent,/QA frozen/);assert.equal(e.calls.filter(x=>x.body).length,1);assert.equal(e.calls.find(x=>x.body).body.prediction,0);
});
test('a settlement refresh cannot be replaced by an older uncompleted forecast list',async()=>{
 const old=deferred();let gets=0;const e=studio(call=>call.body?response({ok:true}):++gets===2?old.promise:response([forecastRow('due',gets>=3)]));await e.list();const stale=e.list();await e.$('forecasts').children[0].children.find(n=>n.tagName==='BUTTON').onclick();await e.options[0].onSubmit({actual:'0',source:'QA',vintage:'QA version',attribution:''});
 old.resolve(response([forecastRow('due')]));await stale;assert.match(e.$('forecasts').textContent,/已结算/);assert.equal(e.$('forecasts').children[0].children.filter(n=>n.tagName==='BUTTON').length,0);
});
test('late memory list responses cannot append duplicates or remove newly saved memory',async()=>{
 const old=deferred();let n=0;const e=studio(()=>++n===1?old.promise:response([memoryRow('QA new')]));const a=e.memories();await e.memories();old.resolve(response([memoryRow('QA old')]));await a;assert.match(e.$('memories').textContent,/QA new/);assert.doesNotMatch(e.$('memories').textContent,/QA old/);assert.equal(e.$('memories').children.length,1);
});
test('a superseded memory list failure is ignored while the latest failure preserves the displayed list',async()=>{
 const old=deferred();let n=0;const e=studio(()=>++n===1?old.promise:n===2?response([memoryRow('QA new')]):Promise.reject(Error('QA latest error')));const a=e.memories();await e.memories();old.reject(Error('QA old error'));await a;await assert.rejects(e.memories(),/QA latest error/);assert.match(e.$('memories').textContent,/QA new/);
});
function stress(){
 const nodes={},events={},calls=[],$=id=>nodes[id]??=new Element();
 const c={document:{getElementById:$,createElement:tag=>new Element(tag)},window:{addEventListener:(type,fn)=>(events[type]??=[]).push(fn)},localStorage:{getItem:()=>''},sessionStorage:{getItem:()=>null,setItem(){}},setTimeout(){},URL,FormData,fetch:async(url,config)=>{calls.push({url,body:config.body});return response({id:'QA same'});}};
 vm.createContext(c);vm.runInContext(appSource,c);for(const name of ['updateAuthUI','loadSamples','buildWizard'])c[name]=()=>{};events.DOMContentLoaded[0]();
 c.__result={data:{code:'600519',name:'QA'},research_pack_id:'QA-fixed-pack',valuation:{model:'PE',scenarios:{neutral_p50:10},assumptions:{pe:20},channel:{},simulation:{runs:100,seed:42,dispersion:1}}};vm.runInContext('CURRENT=__result',c);c.resetStress();c.syncStressControls('PE');c.renderStressResult=j=>$('stressResult').textContent=j.id;
 const edit=(id,value,type='input')=>{if(typeof value==='boolean')$(id).checked=value;else $(id).value=String(value);if(type==='input'&&id.startsWith('s')&&!id.endsWith('Override'))c.syncVal(id,id+'V');$(id).emit(type);};return{c,$,calls,edit,run:()=>c.runStress()};
}
test('editing completed pressure parameters immediately invalidates the displayed old result',async()=>{
 const e=stress();await e.run();assert.equal(e.$('stressResult').textContent,'QA same');e.edit('sMultiple',.8);assert.match(e.$('stressResult').textContent,/参数已改变.*重新/);assert.doesNotMatch(e.$('stressResult').textContent,/QA same/);
});
test('a pressure response for .8 cannot be displayed after the user moves to .6',async()=>{
 const e=stress(),wait=deferred();e.edit('sMultiple',.8);e.c.fetch=(url,config)=>{e.calls.push({url,body:config.body});return wait.promise;};const pending=e.run();e.edit('sMultiple',.6);wait.resolve(response({id:'QA stale .8'}));await pending;assert.match(e.$('stressResult').textContent,/参数已改变/);assert.doesNotMatch(e.$('stressResult').textContent,/QA stale/);assert.equal(e.calls[0].body.get('multiple_mult'),'0.8');
});
test('an obsolete pressure error cannot replace the current edited-parameter status',async()=>{
 const e=stress(),wait=deferred();e.c.fetch=()=>wait.promise;const pending=e.run();e.edit('sMultiple',.6);wait.reject(Error('QA old failure'));await pending;assert.match(e.$('stressResult').textContent,/参数已改变/);assert.doesNotMatch(e.$('stressResult').textContent,/QA old failure/);
});
test('pressure editing and reverting still invalidates an old pending request',async()=>{
 const e=stress(),wait=deferred();e.c.fetch=()=>wait.promise;const pending=e.run();e.edit('sMultiple',.6);e.edit('sMultiple',1);wait.resolve(response({id:'QA stale'}));await pending;assert.doesNotMatch(e.$('stressResult').textContent,/QA stale/);
});
test('override checkbox changes invalidate pressure results, including explicit zero assumptions',async()=>{
 const e=stress();e.c.__result.valuation.model='DCF';e.c.syncStressControls('DCF');e.edit('sGrowth',0);await e.run();assert.equal(e.calls[0].body.get('growth'),'0');e.edit('sGrowthOverride',false,'change');assert.match(e.$('stressResult').textContent,/参数已改变/);await e.run();assert.equal(e.calls[1].body.has('growth'),false);
});
test('each pressure slider and override invalidates its old result through actual bound events',()=>{
 const e=stress();for(const id of ['sGrowth','sWacc','sTerminal','sFcf','sDps','sMultiple']){e.$('stressResult').textContent='QA OLD';e.edit(id,.5);assert.doesNotMatch(e.$('stressResult').textContent,/QA OLD/,id);}
 for(const id of ['sGrowthOverride','sWaccOverride','sTerminalOverride']){e.$('stressResult').textContent='QA OLD';e.edit(id,true,'change');assert.doesNotMatch(e.$('stressResult').textContent,/QA OLD/,id);}
});
test('unchanged pressure requests keep the original snapshot, assumptions and simulation payload',async()=>{
 const e=stress();e.edit('sMultiple',.6);await e.run();const fd=e.calls[0].body;assert.equal(fd.get('code'),'600519');assert.equal(fd.get('research_pack_id'),'QA-fixed-pack');assert.deepEqual(JSON.parse(fd.get('industry_params')),{assumptions:{pe:20},channel:{}});assert.equal(fd.get('valuation_model'),'PE');assert.equal(fd.get('mc_runs'),'100');assert.equal(fd.get('seed'),'42');assert.equal(fd.get('multiple_mult'),'0.6');assert.equal(e.$('stressResult').textContent,'QA same');
});
test('newer pressure requests win even when an older request completes last',async()=>{
 const e=stress(),old=deferred();let n=0;e.c.fetch=()=>++n===1?old.promise:Promise.resolve(response({id:'QA latest'}));const a=e.run();await e.run();old.resolve(response({id:'QA old'}));await a;assert.equal(e.$('stressResult').textContent,'QA latest');
});
test('latest pressure errors remain visible and an explicit retry can still succeed',async()=>{
 const e=stress();e.c.fetch=()=>Promise.reject(Error('QA current failure'));await e.run();assert.match(e.$('stressResult').textContent,/QA current failure/);e.c.fetch=async()=>response({id:'QA retried'});await e.run();assert.equal(e.$('stressResult').textContent,'QA retried');
});
