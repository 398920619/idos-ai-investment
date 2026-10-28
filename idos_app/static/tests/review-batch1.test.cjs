const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../app.js'),'utf8');
class Element {
  constructor(tag='div'){this.tagName=tag;this.children=[];this.style={};this.value='0';this.classList={add(){},remove(){}};this._text='';this._html='';}
  set textContent(value){this._text=String(value??'');this._html='';this.children=[];}
  get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
  set innerHTML(value){this._html=value;this._text='';this.children=[];}
  get innerHTML(){return this._html||this.textContent.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=[];this._text='';this._html='';this.append(...nodes);}
}
function harness(){
  const nodes={};
  const c={localStorage:{getItem:()=>''},window:{addEventListener(){}},FormData,URL,setTimeout(){},
    document:{getElementById:id=>nodes[id]??=new Element(),createElement:tag=>new Element(tag),createTextNode:text=>{const n=new Element('#text');n.textContent=text;return n;}}};
  vm.createContext(c);vm.runInContext(source,c);
  const set=r=>{c.__result=r;vm.runInContext('CURRENT=__result',c);};
  return {c,nodes,set};
}
function stock(code='00700',pack='p1'){
  return {data:{code,name:code==='00700'?'腾讯':'茅台',price:100,currency:'HKD',financial_currency:'CNY'},research_pack_id:pack,
    valuation:{model:'PE',currency:'CNY',price_comparable:false,scenarios:{p50:10},assumptions:{peer_pe:20},channel:{},simulation:{runs:1000,seed:7,dispersion:1}}};
}
function stressResult(p50=10){return {available:true,model:'PE',currency:'CNY',baseline_scenarios:{neutral_p50:p50},stressed_scenarios:{neutral_p50:p50},delta:{p50_delta_pct:0}};}
function leaves(node){return [node,...node.children.flatMap(leaves)];}

test('decision map rejects stale comparable flag for different currencies',()=>{
  const {c,nodes}=harness(),r=stock();
  r.valuation.price_comparable=true;r.decision_map={available:true,buy_line:90,sell_line:120,zone_cn:'低估'};
  c.renderDecisionMap(r);
  assert.match(nodes.decisionMap.textContent,/币种|报价/);
  assert.doesNotMatch(nodes.decisionMap.innerHTML,/低估/);
  r.valuation.currency='HKD';c.renderDecisionMap(r);
  assert.match(nodes.decisionMap.innerHTML,/HKD · 非独立情景预测/);
  r.valuation.currency='UNKNOWN';c.renderDecisionMap(r);
  assert.doesNotMatch(nodes.decisionMap.innerHTML,/低估/);
});

test('stress uses displayed snapshot, assumptions and simulation settings',async()=>{
  const {c,nodes,set}=harness();set(stock());nodes.sFcf=new Element();nodes.sFcf.value='1';nodes.sDps=new Element();nodes.sDps.value='1';
  let sent;c.fetch=async(url,opts)=>{sent=opts.body;return {ok:true,json:async()=>stressResult()};};
  await c.runStress();
  assert.equal(sent.get('research_pack_id'),'p1');assert.equal(sent.get('valuation_model'),'PE');assert.equal(sent.get('seed'),'7');
  assert.deepEqual(JSON.parse(sent.get('industry_params')),{assumptions:{peer_pe:20},channel:{}});
  assert.equal(sent.get('mc_runs'),'1000');assert.equal(sent.get('fcf_mult'),null);
  assert.match(nodes.stressResult.innerHTML,/腾讯.*00700.*CNY/);
});

test('late stress response cannot overwrite another company or reset result',async()=>{
  const {c,nodes,set}=harness();set(stock());
  let finish;c.fetch=()=>new Promise(resolve=>finish=resolve);
  const pending=c.runStress();set(stock('600519','p2'));c.resetStress();
  finish({ok:true,json:async()=>stressResult(999)});await pending;
  assert.match(nodes.stressResult.textContent,/尚未运行/);assert.doesNotMatch(nodes.stressResult.innerHTML,/999/);
  const again=c.runStress();c.resetStress();finish({ok:true,json:async()=>stressResult(888)});await again;
  assert.doesNotMatch(nodes.stressResult.innerHTML,/888/);
});

test('same company new snapshot invalidates pending stress and independent cards',async()=>{
  const {c,nodes,set}=harness();set(stock());let finish;c.fetch=()=>new Promise(resolve=>finish=resolve);
  const pending=c.runStress();
  for(const id of ['shockResult','backtestResult','expSingleResult','dhMetrics']){nodes[id]=new Element();nodes[id].textContent='old-company';}
  for(const name of ['buildWizard','renderOverview','renderAudit','renderDupont','renderValuation','renderDecisionMap','renderSurvival','renderIndustry','renderDebate','renderLearning','renderReport','goStep'])c[name]=()=>{};
  c.renderResult(stock('00700','p2'));
  finish({ok:true,json:async()=>stressResult(777)});await pending;
  assert.match(nodes.stressResult.textContent,/尚未运行/);
  for(const id of ['shockResult','backtestResult','expSingleResult','dhMetrics'])assert.doesNotMatch(nodes[id].textContent,/old-company/);
});

test('newest stress request wins and unavailable result explains failure',async()=>{
  const {c,nodes,set}=harness();set(stock());const requests=[];c.fetch=()=>new Promise(resolve=>requests.push(resolve));
  const first=c.runStress(),second=c.runStress();
  requests[1]({ok:true,json:async()=>stressResult(222)});await second;
  requests[0]({ok:true,json:async()=>stressResult(111)});await first;
  assert.match(nodes.stressResult.innerHTML,/222/);assert.doesNotMatch(nodes.stressResult.innerHTML,/111/);
  c.renderStressResult({available:false,reason:'参数越界'});assert.equal(nodes.stressResult.textContent,'参数越界');
});

test('missing baseline never starts a stress request',async()=>{
  const {c,nodes,set}=harness(),r=stock();r.valuation.scenarios=null;r.valuation.selection={reasons:['币种待核验']};set(r);
  c.fetch=()=>{throw Error('must not request');};await c.runStress();assert.match(nodes.stressResult.textContent,/币种待核验/);
});

test('survival uses the currency of the actual baseline',()=>{
  const {c,nodes}=harness(),r=stock();r.survival_timeline={available:true,base_value:100,base_kind:'quote',currency:'HKD',summary:'情景'};
  c.renderSurvival(r);assert.match(nodes.survival.innerHTML,/基线现价 100 HKD/);
  r.survival_timeline={...r.survival_timeline,base_kind:'valuation',currency:'CNY'};c.renderSurvival(r);
  assert.match(nodes.survival.innerHTML,/基线估值 100 CNY/);
});

test('late shock and data records never overwrite the current snapshot',async()=>{
  const {c,nodes,set}=harness();set(stock());let finish;c.fetch=()=>new Promise(resolve=>finish=resolve);
  let pending=c.runShock();set(stock('600519','p2'));c.resetShock();finish({ok:true,json:async()=>({alert_msg:'stale-company'})});await pending;
  assert.doesNotMatch(nodes.shockResult.innerHTML,/stale-company/);
  pending=c.loadDataHub();set(stock());nodes.dhList=new Element();nodes.dhList.textContent='current';
  finish({ok:true,json:async()=>({count:1,notes:[{title:'stale-company'}]})});await pending;
  assert.equal(nodes.dhList.textContent,'current');
});

test('data record fields are text only and source links allow HTTP(S) only',()=>{
  const {c,nodes}=harness();
  const payload='<img src=x onerror="alert(1)">';
  c.renderDhList({notes:[{kind:'manual',title:payload,tag:payload,source:payload,date:payload,credibility:payload,sentiment:payload,content:payload,url:'javascript:alert(1)'},
    {title:'合法来源',url:'https://example.com/article?q=%22'}],metrics:[{metric:'__proto__',date:'2026-10-22',value:1,unit:payload},{metric:payload,date:null,value:2}]});
  const all=[...leaves(nodes.dhList),...leaves(nodes.dhMetrics)];
  assert.equal(all.filter(x=>x.tagName==='img').length,0);assert.ok(all.every(x=>!x._html));
  assert.ok(nodes.dhList.textContent.includes(payload));assert.ok(nodes.dhMetrics.textContent.includes(payload));
  const links=all.filter(x=>x.tagName==='a');assert.equal(links.length,1);assert.equal(links[0].href,'https://example.com/article?q=%22');
  assert.match(links[0].rel,/noopener/);
  for(const value of ['data:text/html,test','file:///tmp/a','javascript:alert(1)','//example.com','not-a-url'])assert.equal(c.externalSourceUrl(value),null);
  c.renderDhList({notes:[],metrics:[]});assert.equal(nodes.dhMetrics.textContent,'');
});

test('stale expert loading stops before issuing council request for a new company',async()=>{
  const {c,set}=harness();set(stock());let finish;c.ensureEconomy=()=>new Promise(resolve=>finish=resolve);
  let calls=0;c.fetch=async()=>{calls++;throw Error('should not fetch');};
  const pending=c.loadExperts();set(stock('600519','p2'));finish();await pending;assert.equal(calls,0);
});

test('late collection and note saves leave the new company status and inputs intact',async()=>{
  const {c,nodes,set}=harness();set(stock());let finish;c.fetch=()=>new Promise(resolve=>finish=resolve);
  let pending=c.collectData();set(stock('600519','p2'));c.clearDependentResults();
  assert.equal(nodes.dhCollectBtn.disabled,false);nodes.dhStatus.textContent='new-company';
  finish({ok:true,json:async()=>({fetched:1,inserted:1,message:'old-company'})});await pending;
  assert.equal(nodes.dhStatus.textContent,'new-company');
  nodes.dhTitle=new Element();nodes.dhTitle.value='old-title';nodes.dhContent=new Element();nodes.dhContent.value='old-content';
  pending=c.addDataNote();set(stock('00700','p3'));nodes.dhTitle.value='new-title';nodes.dhContent.value='new-content';
  finish({ok:true,json:async()=>({sentiment:'中性'})});await pending;
  assert.equal(nodes.dhTitle.value,'new-title');assert.equal(nodes.dhContent.value,'new-content');
  nodes.dhMetric=new Element();nodes.dhMetric.value='old-metric';nodes.dhValue=new Element();nodes.dhValue.value='1';
  pending=c.addDataMetric();set(stock('600519','p4'));nodes.dhMetric.value='new-metric';nodes.dhValue.value='2';
  finish({ok:true,json:async()=>({})});await pending;
  assert.equal(nodes.dhMetric.value,'new-metric');assert.equal(nodes.dhValue.value,'2');
});

test('old materials failure cannot replace new status or unlock its busy button',async()=>{
  const {c,nodes,set}=harness();set(stock());const requests=[];c.fetch=()=>new Promise((resolve,reject)=>requests.push({resolve,reject}));
  const first=c.refreshExpertMaterials();set(stock('600519','p2'));c.clearDependentResults();
  const second=c.refreshExpertMaterials();requests[0].reject(Error('old-company'));await first;
  assert.equal(nodes.expMaterialsBtn.disabled,true);assert.doesNotMatch(nodes.expMaterialsResult.textContent,/old-company/);
  requests[1].resolve({ok:true,json:async()=>({})});await second;
  assert.equal(nodes.expMaterialsBtn.disabled,false);assert.match(nodes.expMaterialsResult.textContent,/已保存/);
});
