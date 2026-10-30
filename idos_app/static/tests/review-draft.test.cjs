const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8');
const keys=['fThesis','fMetric','fPeriod','fDue','fPrediction','fTolerance','fSource','fVersion','fEvaluation','fSnapshot'];
const key='idos-research-review-draft-v1';
const example={fThesis:'QA 未冻结论点',fMetric:'QA观察值',fPeriod:'QA期间',fDue:'2099-12-01',fPrediction:'0',fTolerance:'0',fSource:'QA隔离来源',fVersion:'QA-v1',fEvaluation:'QA评价，非真实预测',fSnapshot:'{\n  "QA": "未核验"\n}'};
function environment(storage=new Map(),failure={}){
 const nodes=Object.fromEntries([...keys,'reviewForm','reviewDraftStatus'].map(id=>[id,{value:'',textContent:'',events:{},addEventListener(k,fn){this.events[k]=fn;}}]));
 const events={},calls=[];const window={addEventListener(k,fn){events[k]=fn;}};
 const sessionStorage={getItem(k){if(failure.read)throw Error('read denied');return storage.get(k)||null;},setItem(k,v){if(failure.write)throw Error('write denied');storage.set(k,v);},removeItem(k){if(failure.remove)throw Error('remove denied');storage.delete(k);}};
 const context={document:{getElementById:id=>nodes[id]},window,sessionStorage,fetch:()=>calls.push('UNEXPECTED NETWORK')};vm.createContext(context);vm.runInContext(read('review-draft.js'),context);
 return{storage,nodes,events,calls,context,draft:window.IDOSReviewDraft,values:()=>Object.fromEntries(keys.map(k=>[k,nodes[k].value])),fill(values){for(const[k,v]of Object.entries(values))nodes[k].value=v;nodes.reviewForm.events.input();},status:()=>nodes.reviewDraftStatus.textContent};
}
const json=x=>JSON.parse(JSON.stringify(x));
test('all ten review fields survive reload as exact unverified strings, with zero and multiline snapshot',()=>{
 const e=environment();e.fill(example);const next=environment(e.storage);assert.deepEqual(next.values(),example);assert.match(next.status(),/未冻结草稿/);assert.match(next.status(),/未核验/);assert.equal(next.calls.length,0);
});
test('partial fields preserve blanks and negative numbers without conversion or manufactured defaults',()=>{
 const e=environment();const partial={...Object.fromEntries(keys.map(k=>[k,''])),fPrediction:'-0.25',fThesis:'QA部分草稿'};e.fill(partial);
 assert.deepEqual(environment(e.storage).values(),partial);assert.equal(JSON.parse(e.storage.get(key)).fields.fTolerance,'');
});
test('restoring on pageshow replaces browser crossfilled values without a network call',()=>{
 const e=environment();e.fill(example);e.nodes.fThesis.value='RISK VALUE';e.events.pageshow();assert.deepEqual(e.values(),example);assert.equal(e.calls.length,0);
});
test('change and pagehide both persist input without automatic freezing',()=>{
 const e=environment();e.nodes.fDue.value='2099-01-01';e.nodes.reviewForm.events.change();assert.equal(environment(e.storage).values().fDue,'2099-01-01');
 e.nodes.fThesis.value='QA pagehide';e.events.pagehide();assert.equal(environment(e.storage).values().fThesis,'QA pagehide');assert.equal(e.calls.length,0);
});
test('review storage key never changes risk or company supplement drafts',()=>{
 const e=environment(new Map([['idos-portfolio-risk-draft-v1','RISK SENTINEL'],['idos-fields','COMPANY SENTINEL']]));e.fill(example);
 assert.equal(e.storage.get('idos-portfolio-risk-draft-v1'),'RISK SENTINEL');assert.equal(e.storage.get('idos-fields'),'COMPANY SENTINEL');
});
test('separate tab storage never imports another review draft',()=>{
 const a=environment(),b=environment();a.fill(example);b.fill({fThesis:'QA B'});assert.equal(environment(a.storage).values().fThesis,example.fThesis);assert.equal(environment(b.storage).values().fThesis,'QA B');
});
test('clearing all fields removes only the review draft and refresh cannot resurrect it',()=>{
 const e=environment(new Map([['idos-portfolio-risk-draft-v1','RISK']]));e.fill(example);e.fill(Object.fromEntries(keys.map(k=>[k,''])));
 assert.equal(e.storage.has(key),false);assert.equal(e.storage.get('idos-portfolio-risk-draft-v1'),'RISK');assert.ok(Object.values(environment(e.storage).values()).every(v=>v===''));
});
test('unreadable or incompatible drafts cannot partially replace existing inputs',()=>{
 for(const text of ['broken','null','{"version":2,"state":"draft"}','{"version":1,"state":"draft","fields":{"fThesis":"BAD"}}','{"version":1,"state":"verified","fields":{}}']){
  const e=environment(new Map([[key,text]]));assert.ok(Object.values(e.values()).every(v=>v===''));assert.match(e.status(),/未替换当前输入/);assert.equal(e.calls.length,0);
 }
});
test('storage blocked preserves current edits and warns about refresh rather than claiming they were saved',()=>{
 const e=environment(new Map(),{read:true,write:true,remove:true});e.fill(example);assert.deepEqual(e.values(),example);assert.match(e.status(),/无法暂存/);assert.match(e.status(),/离页或刷新前复制/);
});
test('a failed storage write cannot let pageshow overwrite newer in-page edits with an older draft',()=>{
 const failure={},e=environment(new Map(),failure);e.fill(example);failure.write=true;e.fill({fThesis:'QA volatile newer input'});e.events.pagehide();e.events.pageshow();
 assert.equal(e.values().fThesis,'QA volatile newer input');assert.match(e.status(),/无法暂存/);
 failure.write=false;e.nodes.reviewForm.events.input();assert.equal(environment(e.storage).values().fThesis,'QA volatile newer input');
});
test('successful manual freeze leaves current values intact but writes a value-free submission marker',()=>{
 const e=environment();e.fill(example);e.draft.markSubmitted(e.draft.capture());assert.deepEqual(e.values(),example);assert.deepEqual(JSON.parse(e.storage.get(key)),{version:1,state:'submitted'});assert.match(e.status(),/不代表数据已核验/);
 e.events.pagehide();assert.equal(JSON.parse(e.storage.get(key)).state,'submitted');
 const next=environment(e.storage);assert.ok(Object.values(next.values()).every(v=>v===''));assert.match(next.status(),/未恢复为未冻结草稿/);assert.equal(next.calls.length,0);
});
test('edits while manual freeze is in flight remain an independent unsubmitted draft',()=>{
 const e=environment();e.fill(example);const sent=e.draft.capture();e.fill({fThesis:'QA新版本',fPrediction:'-2'});e.draft.markSubmitted(sent);
 assert.equal(JSON.parse(e.storage.get(key)).state,'draft');assert.equal(environment(e.storage).values().fThesis,'QA新版本');assert.match(e.status(),/当前输入仍是未冻结草稿/);
});
test('new edits after a completed freeze start a new draft without altering the previous submission object',()=>{
 const e=environment();e.fill(example);const sent=e.draft.capture();e.draft.markSubmitted(sent);e.fill({fPrediction:'1'});assert.equal(JSON.parse(e.storage.get(key)).state,'draft');assert.equal(sent.fPrediction,'0');assert.equal(environment(e.storage).values().fPrediction,'1');
});
test('editing then reverting to previously submitted values restores the current draft rather than an intermediate edit',()=>{
 const e=environment();e.fill(example);e.draft.markSubmitted(e.draft.capture());e.fill({fThesis:'intermediate'});e.fill(example);
 assert.deepEqual(environment(e.storage).values(),example);assert.equal(JSON.parse(e.storage.get(key)).state,'draft');
});
test('failed submission marker write removes stale draft when possible and gives an explicit warning',()=>{
 const failure={},e=environment(new Map(),failure);e.fill(example);failure.write=true;e.draft.markSubmitted(e.draft.capture());assert.equal(e.storage.has(key),false);assert.match(e.status(),/冻结记录已保存/);assert.match(e.status(),/避免重复提交/);
});
function freezeHarness(failure={}){
 const e=environment();e.fill(example);const source=read('studio.js'),start=source.indexOf("action('freeze',"),end=source.indexOf('\nasync function forecasts()',start),calls=[];let fn,refresh=0;
 Object.assign(e.context,{action:(_id,callback)=>fn=callback,$:id=>e.nodes[id],api:async(url,p)=>{calls.push({url,p:json(p)});if(failure.post)throw Error('POST failed');if(failure.edit)e.fill({fThesis:'QA changed during request'});return{id:'QA-only'};},forecasts:async()=>{refresh++;if(failure.refresh)throw Error('GET failed');}});
 vm.runInContext(source.slice(start,end),e.context);return{...e,calls,submit:()=>fn(),refresh:()=>refresh};
}
test('manual freeze keeps existing payload, date boundary, number conversion and explicit-only submission',async()=>{
 const e=freezeHarness();assert.equal(e.calls.length,0);await e.submit();assert.equal(e.calls.length,1);assert.deepEqual(e.calls[0],{url:'/records/forecast',p:{thesis:example.fThesis,metric:example.fMetric,target_period:example.fPeriod,due_at:'2099-12-01T23:59:59+08:00',prediction:0,error_tolerance:0,source:example.fSource,model_version:example.fVersion,evaluation:example.fEvaluation,data_snapshot:example.fSnapshot}});assert.equal(e.refresh(),1);
});
test('failed manual freeze keeps draft and exact inputs for retry',async()=>{
 const e=freezeHarness({post:true});await assert.rejects(e.submit,/POST failed/);assert.equal(JSON.parse(e.storage.get(key)).state,'draft');assert.deepEqual(environment(e.storage).values(),example);assert.equal(e.refresh(),0);
});
test('freeze success followed by list failure remains submitted and never asks user to repeat the write',async()=>{
 const e=freezeHarness({refresh:true});await assert.rejects(e.submit,/研究判断已冻结.*勿重复冻结/);assert.equal(JSON.parse(e.storage.get(key)).state,'submitted');assert.equal(e.calls.length,1);
});
test('original required numerical field check remains and an empty value cannot freeze',async()=>{
 const e=freezeHarness();e.fill({fPrediction:''});await assert.rejects(e.submit,/预测值与容忍误差必填/);assert.equal(e.calls.length,0);assert.equal(JSON.parse(e.storage.get(key)).state,'draft');
});
test('studio loads review draft before event handlers and retains stable form ownership',()=>{
 const html=read('studio.html');assert.ok(html.indexOf('/static/review-draft.js')<html.indexOf('/static/studio.js'));assert.match(html,/id="reviewDraftStatus"[^>]*role="status"/);assert.match(html,/<form id="reviewForm" name="idos-research-review">/);assert.match(html,/<form id="riskForm" name="idos-portfolio-risk">/);
});
