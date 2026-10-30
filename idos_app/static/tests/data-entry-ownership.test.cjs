const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(process.env.IDOS_REVIEW_APP_SOURCE||path.join(__dirname,'../app.js'),'utf8');
const ids=['dhTitle','dhContent','dhDate','dhSource','dhUrl','dhMetric','dhValue','dhUnit','dhMDate'];
class Element{
 constructor(){this.value='';this.textContent='';this.style={};this.disabled=false;this.dataset={};this.files=[];this.events={};this.classList={add(){},remove(){}};}
 addEventListener(name,fn){(this.events[name]??=[]).push(fn);}
 querySelectorAll(){return [];}
}
function storage(){const data=new Map();return{data,getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};}
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return{promise,resolve};};
const fixture={dhTitle:'QA-A observation',dhContent:'QA-A multiline\nnot a company fact',dhDate:'2026-10-30',dhSource:'QA source',dhUrl:'https://example.invalid/QA',dhMetric:'QA-A count',dhValue:'0',dhUnit:'QA-count',dhMDate:'2026-10-29'};
function environment(sessionStorage=storage()){
 const nodes={},events={},calls=[],messages=[];
 const c={sessionStorage,localStorage:{getItem:()=>''},window:{addEventListener:(name,fn)=>(events[name]??=[]).push(fn)},
  document:{getElementById:id=>nodes[id]??=new Element(),createElement:()=>new Element()},setTimeout(){},URL,FormData,
  fetch:async(url,options)=>{calls.push({url,body:JSON.parse(options.body)});return {ok:true,json:async()=>({ok:true,sentiment:'中性'})};}};
 vm.createContext(c);vm.runInContext(source,c);
 for(const name of ['updateAuthUI','loadSamples','buildWizard','resetStress','resetShock','loadDataHub'])c[name]=()=>{};
 c.toast=text=>messages.push(text);events.DOMContentLoaded[0]();
 const $=id=>c.document.getElementById(id);
 const select=(code='600519',market='A股',pack='QA-pack')=>{c.__result={data:{code,market,name:'QA '+code},research_pack_id:pack};vm.runInContext('CURRENT=__result',c);c.clearDependentResults();};
 const fill=values=>{for(const[id,value]of Object.entries(values)){$(id).value=value;for(const fn of $(id).events.input||[])fn();}};
 return{c,$,calls,messages,events,storage:sessionStorage,select,fill,values:()=>Object.fromEntries(ids.map(id=>[id,$(id).value]))};
}
test('switching companies isolates all observation and metric fields and restores the original draft',()=>{
 const e=environment();e.select();e.fill(fixture);e.select('00700','港股');assert.ok(Object.values(e.values()).every(v=>v===''));
 assert.match(e.$('dhDraftStatus').textContent,/00700/);assert.match(e.$('dhMetricDraftStatus').textContent,/00700/);
 e.fill({dhTitle:'QA-B',dhMetric:'QA-B count',dhValue:'7'});e.select();assert.deepEqual(e.values(),fixture);assert.equal(e.calls.length,0);
 e.select('00700','港股');assert.equal(e.$('dhTitle').value,'QA-B');assert.equal(e.$('dhValue').value,'7');
});
test('a blank new-company draft cannot submit the old company observation or metric',async()=>{
 const e=environment();e.select();e.fill(fixture);e.select('00700','港股');await e.c.addDataNote();await e.c.addDataMetric();assert.equal(e.calls.length,0);
});
test('independent new-company entries submit that company and retain zero as a valid metric',async()=>{
 const e=environment();e.select();e.fill(fixture);e.select('00700','港股');e.fill({dhTitle:'QA-B',dhContent:'QA-B only',dhMetric:'QA-B count',dhValue:'0'});
 await e.c.addDataNote();await e.c.addDataMetric();assert.deepEqual(e.calls.map(x=>x.body.code),['00700','00700']);assert.equal(e.calls[1].body.value,0);
 e.select();assert.deepEqual(e.values(),fixture);
});
test('same-company recomputation preserves all unsubmitted data-entry drafts',()=>{
 const e=environment();e.select();e.fill(fixture);e.select('600519','A股','new-pack');assert.deepEqual(e.values(),fixture);assert.equal(e.calls.length,0);
});
test('refresh restores exact draft strings without any automatic database submission',()=>{
 const shared=storage(),a=environment(shared);a.select();a.fill(fixture);const b=environment(shared);b.select();assert.deepEqual(b.values(),fixture);assert.equal(b.calls.length,0);
});
test('the same code in another market never inherits the draft',()=>{
 const e=environment();e.select('QA','A股');e.fill(fixture);e.select('QA','港股');assert.ok(Object.values(e.values()).every(v=>v===''));e.select('QA','A股');assert.deepEqual(e.values(),fixture);
});
test('pending search text cannot change the ownership of the displayed company submission',async()=>{
 const e=environment();e.select();e.fill(fixture);e.$('codeInput').value='00700';await e.c.addDataNote();assert.equal(e.calls[0].body.code,'600519');
});
test('an unexpected ownership mismatch stops the save before making a request',async()=>{
 const e=environment();e.select();e.fill(fixture);e.c.__result={data:{code:'00700',market:'港股'}};vm.runInContext('CURRENT=__result',e.c);
 await e.c.addDataNote();assert.equal(e.calls.length,0);assert.equal(e.$('dhTitle').value,'');assert.match(e.messages.at(-1),/核对后再保存/);
});
test('normal observation success clears only its previous clearable fields and preserves the metric draft',async()=>{
 const e=environment();e.select();e.fill(fixture);await e.c.addDataNote();assert.equal(e.$('dhTitle').value,'');assert.equal(e.$('dhContent').value,'');assert.equal(e.$('dhUrl').value,'');
 for(const id of ['dhDate','dhSource','dhMetric','dhValue','dhUnit','dhMDate'])assert.equal(e.$(id).value,fixture[id]);
});
test('normal metric success retains unit and date without changing the observation draft',async()=>{
 const e=environment();e.select();e.fill(fixture);await e.c.addDataMetric();assert.equal(e.$('dhMetric').value,'');assert.equal(e.$('dhValue').value,'');
 for(const id of ids.filter(id=>!['dhMetric','dhValue'].includes(id)))assert.equal(e.$(id).value,fixture[id]);
});
for(const [kind,method]of [['note','addDataNote'],['metric','addDataMetric']]){
 test(`late ${kind} success clears the saved old draft but never new-company inputs`,async()=>{
  const e=environment(),wait=deferred();e.select();e.fill(fixture);e.c.fetch=()=>wait.promise;const pending=e.c[method]();
  e.select('00700','港股');e.fill({dhTitle:'QA-B unsaved',dhMetric:'QA-B count',dhValue:'2'});const next=e.values();
  wait.resolve({ok:true,json:async()=>({ok:true})});await pending;assert.deepEqual(e.values(),next);
  e.select();if(kind==='note'){assert.equal(e.$('dhTitle').value,'');assert.equal(e.$('dhMetric').value,fixture.dhMetric);}else{assert.equal(e.$('dhMetric').value,'');assert.equal(e.$('dhTitle').value,fixture.dhTitle);}
 });
 test(`editing a new ${kind} during save preserves the new input and its refresh draft`,async()=>{
  const shared=storage(),e=environment(shared),wait=deferred();e.select();e.fill(fixture);e.c.fetch=()=>wait.promise;const pending=e.c[method]();
  const changes=kind==='note'?{dhTitle:'QA next',dhContent:'QA next text'}:{dhMetric:'QA next count',dhValue:'-2'};e.fill(changes);
  wait.resolve({ok:true,json:async()=>({ok:true})});await pending;const b=environment(shared);b.select();for(const[id,value]of Object.entries(changes))assert.equal(b.$(id).value,value);
 });
 test(`a failed ${kind} save retains the draft and allows a same-company retry`,async()=>{
  const e=environment();e.select();e.fill(fixture);const original=e.c.fetch;e.c.fetch=async()=>({ok:false,json:async()=>({detail:'QA failure'})});await e.c[method]();assert.deepEqual(e.values(),fixture);
  e.c.fetch=original;await e.c[method]();assert.equal(e.calls[0].body.code,'600519');
 });
}
test('unavailable storage still isolates companies and protects current memory drafts on pageshow',()=>{
 const broken={getItem(){throw Error('denied');},setItem(){throw Error('quota');}},e=environment(broken);e.select();e.fill(fixture);e.select('00700','港股');e.fill({dhTitle:'QA-B'});e.select();
 assert.deepEqual(e.values(),fixture);assert.match(e.$('dhDraftStatus').textContent,/无法.*暂存/);
 e.fill({dhTitle:'QA newest'});e.$('dhTitle').value='browser autofill';e.events.pageshow[0]();assert.equal(e.$('dhTitle').value,'QA newest');
});
test('incompatible stored scope is ignored and cannot borrow other-company content',()=>{
 const shared=storage();shared.setItem('idos-data-entry-draft-v1/'+encodeURIComponent(JSON.stringify(['港股','00700'])),JSON.stringify({version:1,scope:JSON.stringify(['A股','600519']),fields:fixture}));
 const e=environment(shared);e.select('00700','港股');assert.ok(Object.values(e.values()).every(v=>v===''));assert.match(e.$('dhDraftStatus').textContent,/无法.*暂存/);
});
test('pagehide and pageshow preserve tab-local draft identity without auto-saving to evidence',()=>{
 const shared=storage(),e=environment(shared);e.select();e.$('dhTitle').value='QA pagehide';e.events.pagehide[0]();e.$('dhTitle').value='wrong history autofill';e.events.pageshow[0]();
 assert.equal(e.$('dhTitle').value,'QA pagehide');assert.equal(e.calls.length,0);const b=environment(shared);b.select();assert.equal(b.$('dhTitle').value,'QA pagehide');
});
test('no displayed company prevents unowned input from being written',async()=>{
 const e=environment();e.fill(fixture);await e.c.addDataNote();await e.c.addDataMetric();assert.equal(e.calls.length,0);assert.deepEqual(e.values(),fixture);
});
