const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../../upgrade/app.js'),'utf8');
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return{promise,resolve,reject};};
function harness(handler){
 const elements={},renders=[],loads=[];
 const element=()=>({textContent:'',value:'live',disabled:false,children:[],append(...items){this.children.push(...items);},after(){},replaceChildren(...items){this.textContent='';this.children=items;}});
 const c={currentStock:{code:'00700',research_pack_id:'old'},revision:1,stocks:[],scan:null,
  $:id=>elements[id]||(elements[id]=element()),node:(tag,text,cls)=>Object.assign(element(),{textContent:text||'',className:cls}),
  jsonRequest:handler,renderCards(){},renderCompanyReader:(out,r)=>{out.textContent=r.text;renders.push(r);},
  restoreHandoff:async()=>false,load:async code=>loads.push(code),URLSearchParams,location:{search:'?code=600519'}};
 vm.createContext(c);
 const run=(start,end)=>vm.runInContext(source.slice(source.indexOf(start),source.indexOf(end,source.indexOf(start))),c);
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
