const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../app.js'),'utf8');
class Element{
 constructor(){this.children=[];this.style={};this.dataset={};this.value='';this.files=[];this.disabled=false;this._text='';this._html='';const values=new Set();this.classList={add:x=>values.add(x),remove:x=>values.delete(x),contains:x=>values.has(x)};}
 set textContent(s){this._text=String(s??'');this._html='';this.children=[];}get textContent(){return this._text+this.children.map(c=>c.textContent).join('');}
 set innerHTML(s){this._html=s;this._text='';this.children=[];}get innerHTML(){return this._html||this.textContent.replaceAll('&','&amp;').replaceAll('<','&lt;');}
 append(...items){this.children.push(...items);}replaceChildren(...items){this.children=[];this._text='';this.append(...items);}querySelectorAll(){return Array.from({length:10},()=>new Element());}
}
function harness(){const nodes={};const c={localStorage:{getItem:()=>''},window:{addEventListener(){}},FormData,URL,setTimeout(){},document:{getElementById:id=>nodes[id]??=new Element(),createElement:()=>new Element()}};vm.createContext(c);vm.runInContext(source,c);const set=r=>{c.__r=r;vm.runInContext('CURRENT=__r;CURRENT_DISPLAYED_AT="2026/10/22 10:00"',c);};set(stock());c.el('modeSeg').dataset.mode='quick';return{c,nodes,set};}
function stock(){return {data:{code:'00700',name:'腾讯控股'},valuation:{model:'DCF',scenarios:{p50:100}}};}
const catalog={masters:[{key:'buffett',name:'巴菲特',emoji:'👤'},{key:'munger',name:'芒格'}],kb_stats:{total:10}};
const response=j=>({ok:true,json:async()=>j});
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return{promise,resolve,reject};};

test('opening expert page fetches catalog only and makes independent consultation available',async()=>{
 const {c,nodes}=harness(),urls=[];c.fetch=async u=>{urls.push(u);return response(catalog);};
 c.goStep(7);await c.loadExpertCatalog();c.goStep(7);
 assert.deepEqual(urls,['/api/experts/masters']);assert.equal(nodes.expMasterBtns.children.length,2);
 assert.equal(nodes.expMasterBtns.children[1].disabled,false);assert.match(nodes.expCatalogStatus.textContent,/独立咨询/);
});
test('catalog failure exposes retry without starting AI and recovers',async()=>{
 const {c,nodes}=harness();c.fetch=async()=>({ok:false,json:async()=>({detail:'暂时不可用'})});await c.loadExpertCatalog();
 assert.match(nodes.expCatalogStatus.textContent,/暂时不可用/);assert.equal(nodes.expCatalogRetry.classList.contains('hidden'),false);
 c.fetch=async()=>response(catalog);await c.loadExpertCatalog();assert.equal(nodes.expMasterBtns.children.length,2);assert.equal(nodes.expCatalogRetry.classList.contains('hidden'),true);
});
test('council error leaves catalog usable and duplicate submission calls only once',async()=>{
 const {c,nodes}=harness();c.fetch=async()=>response(catalog);await c.loadExpertCatalog();c.ensureEconomy=async()=>{};c.ensureDataSummary=async()=>({});const wait=deferred();let calls=0;c.fetch=()=>{calls++;return wait.promise;};
 const first=c.loadExperts();await c.loadExperts();await new Promise(setImmediate);assert.equal(calls,1);
 wait.reject(Error('上游暂时失败'));await first;assert.equal(nodes.expLoadBtn.disabled,false);assert.equal(nodes.expMasterBtns.children[1].disabled,false);assert.match(nodes.expStatus.textContent,/上游暂时失败/);
});
test('single master works before council and duplicate click is suppressed',async()=>{
 const {c,nodes}=harness();c.fetch=async()=>response(catalog);await c.loadExpertCatalog();const wait=deferred();let calls=0;c.fetch=u=>{assert.equal(u,'/api/experts/master/munger');calls++;return wait.promise;};
 const first=c.runSingleMaster('munger');await c.runSingleMaster('munger');assert.equal(calls,1);assert.ok(nodes.expMasterBtns.children.every(b=>b.disabled));
 wait.resolve(response({name:'芒格',source:'本地框架',output:{thesis:'证据待核对'}}));await first;
 assert.match(nodes.expSingleResult.innerHTML,/证据待核对/);assert.ok(nodes.expMasterBtns.children.every(b=>!b.disabled));
});
test('invalid input preserves prior result without network or chart disposal',async()=>{
 const {c,nodes}=harness();c.el('codeInput').value='@@@';c.el('results').textContent='腾讯已有估值';c.fetch=()=>{throw Error('must not fetch');};vm.runInContext('MC_CHART={dispose(){throw Error("must not dispose")}}',c);
 await c.analyze();assert.equal(nodes.results.textContent,'腾讯已有估值');assert.equal(nodes.results.classList.contains('hidden'),false);assert.match(nodes.analysisNoticeText.textContent,/00700.*2026/);assert.equal(nodes.analysisRetry.classList.contains('hidden'),false);
});
test('network failure retains prior result with company identity and valid retry succeeds',async()=>{
 const {c,nodes}=harness();c.el('codeInput').value='600519';c.el('results').textContent='腾讯已有估值';c.fetch=async()=>{throw Error('连接中断');};await c.analyze();
 assert.equal(nodes.results.textContent,'腾讯已有估值');assert.match(nodes.analysisNoticeText.textContent,/600519.*连接中断.*腾讯控股.*00700/);assert.equal(nodes.loading.classList.contains('hidden'),true);
 let result;c.renderResult=r=>{result=r;c.setAnalysisNotice('');};c.fetch=async()=>response({data:{code:'600519'}});await c.analyze();assert.equal(result.data.code,'600519');assert.equal(nodes.analysisNotice.className,'card hidden');
});
test('a superseded failed analysis cannot replace new result status',async()=>{
 const {c,nodes}=harness();const a=deferred(),b=deferred();let n=0;c.fetch=()=>++n===1?a.promise:b.promise;c.el('codeInput').value='00700';const first=c.analyze();c.el('codeInput').value='600519';const second=c.analyze();c.renderResult=()=>c.setAnalysisNotice('新结果');b.resolve(response({}));await second;a.reject(Error('旧错误'));await first;assert.equal(nodes.analysisNoticeText.textContent,'新结果');
});
test('new analysis invalidates a pending expert operation without stranding its controls',async()=>{
 const {c,nodes}=harness(),wait=deferred();c.ensureEconomy=()=>wait.promise;const pending=c.loadExperts();c.el('codeInput').value='600519';c.fetch=async()=>{throw Error('分析失败');};await c.analyze();assert.equal(nodes.expLoadBtn.disabled,false);wait.resolve();await pending;assert.doesNotMatch(nodes.expStatus.textContent,/研究已返回/);
});
test('quick debate shows an explicit state and hides empty result containers without AI',()=>{
 const {c,nodes}=harness();c.fetch=()=>{throw Error('must not fetch');};c.renderDebate(stock());assert.match(nodes.debateStateText.textContent,/尚未运行/);assert.equal(nodes.debateContent.classList.contains('hidden'),true);assert.equal(nodes.debateSummary.classList.contains('hidden'),true);
 c.renderDebate({prefailure:{roles:[{name:'观点',argument:'证据'}],source:'deepseek'}});assert.equal(nodes.debateContent.classList.contains('hidden'),false);assert.equal(nodes.debateState.classList.contains('hidden'),true);
 c.renderDebate({prefailure:{error:'失败'}});assert.match(nodes.debateStateText.textContent,/未返回有效观点/);
});
test('sensitivity card displays unified baseline and explicit unavailable reason',()=>{
 const {c,nodes}=harness();c.renderFragility({mfi:{available:true,model:'DCF',currency:'CNY',base_wacc:.09,base_median_value:18.59,wacc_plus_1pct_value:16,wacc_minus_1pct_value:22,sensitivity_pct:18.34,note:'同一快照'}});
 assert.match(nodes.modelFragility.innerHTML,/18.59/);assert.match(nodes.modelFragility.innerHTML,/10.00%/);assert.match(nodes.modelFragility.innerHTML,/8.00%/);
 c.renderFragility({mfi:{available:false,reason:'当前模型不使用 WACC'}});assert.match(nodes.modelFragility.innerHTML,/不使用 WACC/);assert.doesNotMatch(nodes.modelFragility.innerHTML,/18.59/);
});
test('failed new analysis leaves old displayed material collection able to finish and unlock',async()=>{
 const {c,nodes}=harness(),materials=deferred(),collection=deferred();c.fetch=url=>url.includes('free-materials')?materials.promise:url.includes('/data/collect')?collection.promise:Promise.reject(Error('分析连接失败'));
 const a=c.refreshExpertMaterials(),b=c.collectData();c.el('codeInput').value='600519';await c.analyze();
 materials.resolve(response({}));collection.resolve(response({fetched:1,inserted:1}));await Promise.all([a,b]);
 assert.equal(nodes.expMaterialsBtn.disabled,false);assert.equal(nodes.dhCollectBtn.disabled,false);assert.match(nodes.analysisNoticeText.textContent,/腾讯控股.*00700/);
});
test('successful new analysis still prevents old material response overwriting its status',async()=>{
 const {c,nodes,set}=harness(),wait=deferred();c.fetch=()=>wait.promise;const pending=c.refreshExpertMaterials();
 set({data:{code:'600519',name:'贵州茅台'},valuation:{}});c.clearDependentResults();nodes.expMaterialsResult.textContent='新公司尚未采集';wait.reject(Error('旧公司的失败'));await pending;
 assert.equal(nodes.expMaterialsResult.textContent,'新公司尚未采集');assert.equal(nodes.expMaterialsBtn.disabled,false);
});
