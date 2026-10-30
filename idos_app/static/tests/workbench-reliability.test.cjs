const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../../upgrade/app.js'),'utf8');
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return{promise,resolve,reject};};
function setup(handler=async()=>({})){
 const controls={},calls=[],rendered=[];
 const c={currentStock:{code:'TEST',research_pack_id:'original',default_assumptions:{growth:.08}},
  revision:0,reportRevision:0,radarRevision:0,reportBusy:false,lastResult:{research_pack_id:'recomputed',input:{assumptions:{growth:.2},channel:{source:'test'}}},
  $:key=>controls[key]||(controls[key]={disabled:false,value:'00700',checked:false,textContent:'',replaceChildren(){}}),
  node:()=>({}),renderCards(){},renderCompanyReader:(out,r)=>rendered.push(r),
  jsonRequest:async(url,options)=>{calls.push({url,body:JSON.parse(options.body)});return handler(url);}};
 vm.createContext(c);
 for(const [start,end] of [['function reportAvailability(', 'function dateText('],
 ['async function refresh(', 'async function searchCompany('], ["$('buildReport').onclick=", "\n$('sector')"]]){
  vm.runInContext(source.slice(source.indexOf(start),source.indexOf(end,source.indexOf(start))),c);
 }
 c.reportAvailability();return{c,controls,calls,rendered};
}
test('dirty parameters block report requests, successful recomputation sends its exact snapshot and assumptions',async()=>{
 const e=setup();e.c.invalidate();assert.equal(e.c.$('buildReport').disabled,true);
 await e.c.$('buildReport').onclick();assert.equal(e.calls.length,0);
 assert.match(e.c.$('reportInputStatus').textContent,/重新计算/);
 e.c.lastResult={research_pack_id:'edited-financials',input:{assumptions:{growth:.2,wacc:.11},channel:{source:'declared'}}};
 e.c.reportAvailability();assert.equal(e.c.$('buildReport').disabled,false);
 await e.c.$('buildReport').onclick();assert.deepEqual(e.calls[0].body,{pack_id:'edited-financials',assumptions:{growth:.2,wacc:.11},channel:{source:'declared'},use_ai:false});
});
test('editing during report generation prevents a stale report being displayed as current',async()=>{
 const pending=deferred(),e=setup(()=>pending.promise);const first=e.c.$('buildReport').onclick();
 await e.c.$('buildReport').onclick();assert.equal(e.calls.length,1);
 e.c.revision++;e.c.invalidate();pending.resolve({version:'old'});await first;
 assert.equal(e.rendered.length,0);assert.equal(e.c.$('buildReport').disabled,true);
 assert.match(e.c.$('companyReport').textContent,/提交时的参数保存/);
});
test('report errors restore availability without replacing calculation or retrying automatically',async()=>{
 const e=setup(async()=>{throw Error('暂时不可用')});await e.c.$('buildReport').onclick();
 assert.equal(e.c.$('buildReport').disabled,false);assert.equal(e.c.lastResult.research_pack_id,'recomputed');
 assert.match(e.c.$('companyReport').textContent,/暂时不可用/);assert.equal(e.calls.length,1);
});
test('scans recover after success and failure and can run repeatedly',async()=>{
 let count=0;const e=setup(async()=>{if(++count===2)throw Error('数据源失败');return{items:[]};});
 for(let i=0;i<3;i++){await e.c.refresh();assert.equal(e.c.$('refresh').disabled,false);}
 assert.equal(e.calls.length,3);
});
test('duplicate scan clicks are ignored but changing selected company cannot strand the button',async()=>{
 const pending=deferred(),e=setup(()=>pending.promise);const first=e.c.refresh();await e.c.refresh();
 e.c.currentStock={code:'OTHER'};pending.resolve({items:[]});await first;
 assert.equal(e.calls.length,1);assert.equal(e.c.$('refresh').disabled,false);
});
