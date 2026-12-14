const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../../upgrade/app.js'),'utf8').replace(/\r\n/g,'\n');
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return{promise,resolve,reject};};
function harness(handler){
 const elements={},renders=[],loads=[];
 const element=()=>({textContent:'',value:'live',disabled:false,children:[],append(...items){this.children.push(...items);},after(){},replaceChildren(...items){this.textContent='';this.children=items;}});
 const c={currentStock:{code:'00700',research_pack_id:'old'},revision:1,reportRevision:0,radarRevision:0,stocks:[],scan:null,
  $:id=>elements[id]||(elements[id]=element()),node:(tag,text,cls)=>Object.assign(element(),{textContent:text||'',className:cls}),
  jsonRequest:handler,renderCards(){},renderCompanyReader:(out,r)=>{out.textContent=r.text;renders.push(r);},
  restoreHandoff:async()=>false,load:async code=>loads.push(code),URLSearchParams,location:{search:'?code=600519'}};
 vm.createContext(c);
 const run=(start,end)=>{
  const first=source.indexOf(start),last=source.indexOf(end,first);
  assert.ok(first>=0&&last>first,'工作台测试片段无法定位 '+start+' / '+end);
  return vm.runInContext(source.slice(first,last),c);
 };
 return{c,loads,renders,run};
}
test('radar failure does not prevent the requested company from loading',async()=>{
 const e=harness(async url=>{if(url==='/api/stocks')return[];throw Error('雷达暂时不可用');});
 await e.run('(async()=>{try{stocks=', '\n\n$("companyType")');
 assert.deepEqual(e.loads,['600519']);assert.match(e.c.$('radarMeta').textContent,/雷达暂时不可用/);
});
test('a delayed snapshot failure cannot overwrite another company data archive',async()=>{
 const request=deferred(),e=harness(()=>request.promise);
 e.run('async function showPack(', "\n$('buildReport').onclick=");
 const pending=e.c.showPack(e.c.currentStock);e.c.currentStock={code:'600519'};
 e.c.$('packView').textContent='贵州茅台资料';request.reject(Error('腾讯档案失败'));await pending;
 assert.equal(e.c.$('packView').textContent,'贵州茅台资料');
});
test('current company snapshot failure remains visible',async()=>{
 const e=harness(async()=>{throw Error('档案失败');});
 e.run('async function showPack(', "\n$('buildReport').onclick=");await e.c.showPack(e.c.currentStock);
 assert.equal(e.c.$('packView').textContent,'档案失败');
});
for(const failed of [false,true])test(`saved report ${failed?'error':'success'} for old company cannot replace current report`,async()=>{
 const request=deferred(),e=harness(()=>request.promise);
 e.run('const savedReportButton=', '\n\nconst marketScanButton=');
 const pending=vm.runInContext('savedReportButton.onclick()',e.c);
 e.c.currentStock={code:'600519'};e.c.$('companyReport').textContent='贵州茅台报告';
 if(failed)request.reject(Error('腾讯报告失败'));else request.resolve({text:'腾讯报告'});await pending;
 assert.equal(e.c.$('companyReport').textContent,'贵州茅台报告');assert.equal(e.renders.length,0);
});
test('current company saved report errors are shown and retry can succeed',async()=>{
 let failed=true;const e=harness(async()=>{if(failed)throw Error('报告暂时不可用');return{text:'已保存报告'};});
 e.run('const savedReportButton=', '\n\nconst marketScanButton=');
 await vm.runInContext('savedReportButton.onclick()',e.c);assert.equal(e.c.$('companyReport').textContent,'报告暂时不可用');
 failed=false;await vm.runInContext('savedReportButton.onclick()',e.c);assert.equal(e.c.$('companyReport').textContent,'已保存报告');
});
for(const changed of ['company','parameters'])test(`delayed peers error cannot overwrite results after changing ${changed}`,async()=>{
 const request=deferred(),e=harness(()=>request.promise);
 e.c.$('peerCodes').value='00700';
 e.run('$("fetchPeers").onclick=', '\n\nasync function showPack(');
 const pending=e.c.$('fetchPeers').onclick();
 if(changed==='company')e.c.currentStock={code:'600519'};else e.c.revision++;
 e.c.$('peerResult').textContent='当前样本';request.reject(Error('过期请求失败'));await pending;
 assert.equal(e.c.$('peerResult').textContent,'当前样本');assert.equal(e.c.$('fetchPeers').disabled,false);
});
test('a slow radar cannot hold up company valuation',async()=>{
 const radar=deferred(),e=harness(url=>url==='/api/stocks'?Promise.resolve([]):radar.promise);
 const pending=e.run('(async()=>{try{stocks=', '\n\n$("companyType")');
 await new Promise(resolve=>setImmediate(resolve));
 assert.deepEqual(e.loads,['600519']);radar.resolve({items:[]});await pending;
});
test('current peers errors remain visible and allow retry',async()=>{
 const e=harness(async()=>{throw Error('当前样本加载失败');});e.c.$('peerCodes').value='00700';
 e.run('$("fetchPeers").onclick=', '\n\nasync function showPack(');
 await e.c.$('fetchPeers').onclick();assert.equal(e.c.$('peerResult').textContent,'当前样本加载失败');
 assert.equal(e.c.$('fetchPeers').disabled,false);
});
test('switching company while an approved update recalculates cannot overwrite the new status',async()=>{
 const pending=deferred(),elements={loadStatus:{textContent:'腾讯状态'}},c={jsonRequest:async()=>({}),revision:1,currentStock:{code:'00700'},window:{IDOSFilingUpdates:{mount:(host,stock,options)=>{c.options=options;return{};}}},document:{querySelectorAll:()=>[]},$:id=>elements[id]||(elements[id]={}),populate:stock=>{c.currentStock=stock;},calculate:()=>pending.promise,financialUpdateMessage:()=> '腾讯已更新',lastResult:{}};
 vm.createContext(c);const start=source.indexOf('function mountFinancialUpdates('),end=source.indexOf('function financialUpdateMessage(',start);vm.runInContext(source.slice(start,end),c);c.mountFinancialUpdates(c.currentStock);
 const applied=c.options.apply({code:'00700'});c.currentStock={code:'600519'};elements.loadStatus.textContent='贵州茅台正常';pending.resolve();await applied;assert.equal(elements.loadStatus.textContent,'贵州茅台正常');
});
test('identical cache and refresh warnings are displayed once in the source card',()=>{
 const e=harness(async()=>({}));e.run('function dateText(', '\nfunction populate(');
 e.c.displaySource({code:'00700',name:'腾讯',snapshot_recovery:{},cache_note:'本次刷新未完成',fetch_warning:'本次刷新未完成'});
 assert.equal(e.c.$('dataStatus').children.filter(x=>x.textContent==='本次刷新未完成').length,1);
 assert.equal(e.c.$('dataStatus').children.find(x=>x.textContent==='本次刷新未完成').className,'error');
});
test('different cache and refresh notices both remain available',()=>{
 const e=harness(async()=>({}));e.run('function dateText(', '\nfunction populate(');
 e.c.displaySource({code:'00700',name:'腾讯',cache_note:'缓存的原始时间',fetch_warning:'来源未完成'});
 assert.equal(e.c.$('dataStatus').children.filter(x=>['缓存的原始时间','来源未完成'].includes(x.textContent)).length,2);
});
test('non-JSON gateway errors remain readable and successful JSON is unchanged',async()=>{
 const c={fetch:async()=>({ok:false,status:502,json:async()=>{throw SyntaxError('Unexpected token <');}})};vm.createContext(c);
 const start=source.indexOf('async function jsonRequest('),end=source.indexOf('async function restoreHandoff(',start);vm.runInContext(source.slice(start,end),c);
 await assert.rejects(c.jsonRequest('/api/stock'),/502/);
 c.fetch=async()=>({ok:true,status:200,json:async()=>({models:[{model:'DCF',value:123}]})});
 assert.deepEqual(await c.jsonRequest('/api/valuation'),{models:[{model:'DCF',value:123}]});
});
for(const fail of [false,true])test(`latest report selection wins over an earlier ${fail?'failed':'successful'} request for the same company`,async()=>{
 const old=deferred(),e=harness(url=>url.includes('latest_attempt')?old.promise:Promise.resolve({text:'最近可复核报告'}));
 e.run('const savedReportButton=', '\n\nconst marketScanButton=');
 const pending=vm.runInContext('savedReportButton.onclick()',e.c);
 await vm.runInContext('reviewableReportButton.onclick()',e.c);
 if(fail)old.reject(Error('较早请求失败'));else old.resolve({text:'最新研究尝试'});await pending;
 assert.equal(e.c.$('companyReport').textContent,'最近可复核报告');
});
for(const fail of [false,true])test(`latest radar scan wins over an earlier ${fail?'failed':'successful'} scan`,async()=>{
 const old=deferred(),e=harness(url=>url.endsWith('market-scan')?Promise.resolve({scope:'市场最新结果'}):old.promise);
 e.c.$('scanCodes').value='00700';e.run('async function refresh(', '\nasync function searchCompany(');
 e.run('const marketScanButton=', "\n$('refresh').textContent=");
 const pending=e.c.refresh();await vm.runInContext('marketScanButton.onclick()',e.c);
 if(fail)old.reject(Error('自选扫描失败'));else old.resolve({scope:'旧自选结果'});await pending;
 assert.equal(e.c.scan.scope,'市场最新结果');assert.doesNotMatch(e.c.$('radarMeta').textContent,/失败/);
});
test('a failed valuation cannot be relabelled as zero calculable models by load',async()=>{
 const stock={code:'00700',name:'腾讯'},e=harness(async()=>stock);e.c.lastResult=null;
 e.c.populate=s=>e.c.currentStock=s;e.c.calculate=async()=>{e.c.$('loadStatus').textContent='估值请求失败';};
 e.run('async function load(', '\nfunction renderResult(');await e.c.load('00700');
 assert.equal(e.c.$('loadStatus').textContent,'估值请求失败');
});
for(const fail of [false,true])test(`startup radar ${fail?'error':'response'} cannot overwrite a manual scan`,async()=>{
 const pending=deferred(),e=harness(url=>url==='/api/stocks'?Promise.resolve([]):pending.promise);
 const init=e.run('(async()=>{try{stocks=', '\n\n$("companyType")');await new Promise(r=>setImmediate(r));
 e.c.radarRevision++;e.c.scan={scope:'主动扫描'};e.c.$('radarMeta').textContent='当前扫描结果';
 if(fail)pending.reject(Error('启动缓存失败'));else pending.resolve({scope:'启动缓存'});await init;
 assert.equal(e.c.scan.scope,'主动扫描');assert.equal(e.c.$('radarMeta').textContent,'当前扫描结果');
});
for(const fail of [false,true])test(`report generation ${fail?'failure':'completion'} preserves a subsequently selected saved report`,async()=>{
 const old=deferred(),e=harness(()=>old.promise);Object.assign(e.c,{reportBusy:false,lastResult:{research_pack_id:'old',input:{assumptions:{peer_pe:20},channel:{}}},reportAvailability(){}});
 e.run("$('buildReport').onclick=", "\n$('sector').parentElement.hidden=");
 e.run('const savedReportButton=', '\n\nconst marketScanButton=');
 const building=e.c.$('buildReport').onclick();e.c.jsonRequest=async()=>({text:'用户后选的报告'});
 await vm.runInContext('reviewableReportButton.onclick()',e.c);
 if(fail)old.reject(Error('生成失败'));else old.resolve({text:'刚生成的报告'});await building;
 assert.equal(e.c.$('companyReport').textContent,'用户后选的报告');assert.equal(e.c.reportBusy,false);
});
test('valuation retry replaces the old error status only after a successful response',async()=>{
 let fail=true;const e=harness(async()=>{if(fail)throw Error('估值请求失败');return{models:[{model:'DCF',status:'ok'}]};});
 Object.assign(e.c,{lastResult:null,financial:{},assumptions:{},channel:{},window:{},readFields:()=>({}),editor:{annotateFinancialChanges:s=>s},reportAvailability(){},renderResult(){}});
 e.c.currentStock.name='腾讯';e.c.$('advancedParams').value='';e.run('async function calculate(', '\nfunction renderCards(');
 await e.c.calculate(false);assert.equal(e.c.$('loadStatus').textContent,'估值请求失败');assert.equal(e.c.lastResult,null);assert.equal(e.c.$('export').disabled,true);
 fail=false;await e.c.calculate(false);assert.match(e.c.$('loadStatus').textContent,/1 项模型可计算/);assert.equal(e.c.$('export').disabled,false);
});
test('malformed advanced JSON shows an actionable message without sending a valuation',async()=>{
 const e=harness(async()=>{throw Error('must not send');});Object.assign(e.c,{lastResult:null,reportAvailability(){}});
 e.c.$('advancedParams').value='[';e.run('async function calculate(', '\nfunction renderCards(');await e.c.calculate(false);
 assert.match(e.c.$('loadStatus').textContent,/高级参数不是有效的 JSON/);assert.equal(e.c.lastResult,null);assert.equal(e.c.$('export').disabled,true);assert.equal(e.c.$('calculate').disabled,false);
});
test('failed company fetch replaces its source loading state and leaves retry available',async()=>{
 const e=harness(async()=>{throw Error('接口暂时不可用');});e.c.lastResult=null;e.run('async function load(', '\nfunction renderResult(');await e.c.load('00700');
 assert.match(e.c.$('dataStatus').children[0].textContent,/公司数据未取得/);assert.match(e.c.$('loadStatus').textContent,/接口暂时不可用/);assert.equal(e.c.currentStock,null);assert.equal(e.c.$('calculate').disabled,true);
});
