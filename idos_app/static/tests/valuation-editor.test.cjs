const {test}=require('node:test');
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
class Element{
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this.value='';this.hidden=false;this.disabled=false;this.checked=false;this._text='';}
 set textContent(value){this._text=String(value??'');this.children=[];}get textContent(){return this._text+this.children.map(e=>e.textContent).join(' ');}
 append(...items){for(const child of items){this.children.push(child);child.parentElement=this;}}
 replaceChildren(...items){this.children=[];this._text='';this.append(...items);}
 setAttribute(key,value){this.attributes[key]=value;}scrollIntoView(){}focus(){}
}
const find=(element,key,value)=>element.dataset[key]===value?element:element.children.map(e=>find(e,key,value)).find(Boolean);
const response=value=>({ok:true,json:async()=>value});
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject};};
function result(code='A',pack='pack-a') {return {data:{code,currency:'CNY',financial_currency:'CNY',report_date:'2025-12-31',shares:100},
 research_pack_id:pack,valuation:{model:'DCF',assumptions:{growth:.08,wacc:.1,terminal_growth:.02,years:5},channel:{},simulation:{runs:11,seed:7,dispersion:0}},
 industry_valuation:{models:[{model:'DCF',status:'ok'},{model:'PE',status:'ok'}]}};}
function environment(handler=()=>response(result()),draftStorage){
 const host=new Element('div'),calls=[],applied=[];
 const context={window:{},document:{createElement:tag=>new Element(tag)},fetch:async(url,options)=>{calls.push({url,body:JSON.parse(options.body)});return handler(url,options);}};
 vm.createContext(context);if(draftStorage){context.window.localStorage=draftStorage;vm.runInContext(fs.readFileSync(path.join(__dirname,'../field-drafts.js'),'utf8'),context);}vm.runInContext(fs.readFileSync(process.env.IDOS_REVIEW_EDITOR_SOURCE||path.join(__dirname,'../valuation-editor.js'),'utf8'),context);
 const api=context.window.IDOSValuationEditor,controller=api.mount(host,{onResult:value=>applied.push(value)});controller.update(result());
 return {api,controller,host,calls,applied,control:name=>find(host,'ve',name),param:name=>find(host,'veParam',name)};
}
test('percentage UI round-trip sends 9 as 0.09 and defaults to current model',async()=>{
 const env=environment();assert.equal(Number(env.param('wacc').value),10);assert.equal(env.control('model').value,'DCF');
 env.param('wacc').value='9';env.param('wacc').oninput();assert.equal(env.controller.isDirty(),true);
 await env.control('apply').onclick();assert.equal(env.calls[0].body.assumptions.wacc,.09);assert.equal(env.calls[0].body.model,'DCF');
 assert.equal(env.calls[0].body.research_pack_id,'pack-a');assert.equal(env.applied.length,1);assert.equal(env.controller.isDirty(),false);
});
test('company notes apply only to the exact input and editing a rate detaches the old basis',async()=>{
 const env=environment();
 const change=(name,value)=>{const input=find(env.host,'veBasis','growth-'+name);input.value=value;input.oninput();};
 change('basis','company');change('source','年报 p.23');change('as_of','2025-12-31');
 change('reason','历史销量与新增产能');
 await env.control('apply').onclick();
 assert.deepEqual(env.calls[0].body.assumptions.evidence.growth,{value:.08,basis:'company',source:'年报 p.23',as_of:'2025-12-31',reason:'历史销量与新增产能'});
 change('source','原始来源');
 const growth=env.param('growth');growth.value='6';growth.oninput();
 assert.equal(find(env.host,'veBasis','growth-source').value,'');
 await env.control('apply').onclick();
 assert.equal(env.calls[1].body.assumptions.evidence.growth,undefined);
});
test('same snapshot updates preserve unapplied drafts and errors',async()=>{
 const env=environment(()=>({ok:false,json:async()=>({detail:'未完成'})}));env.param('growth').value='12';env.param('growth').oninput();
 env.controller.update(result());assert.equal(env.controller.getContext().assumptions.growth,.12);
 await env.control('apply').onclick();assert.equal(env.applied.length,0);assert.equal(env.controller.isDirty(),true);
 assert.equal(env.controller.getContext().error,'未完成');assert.equal(env.control('apply').disabled,false);
});
test('a late old-company result cannot change current-company inputs or busy state',async()=>{
 const first=deferred(),second=deferred();let n=0;const env=environment(()=>++n===1?first.promise:second.promise);
 const old=env.control('apply').onclick();env.controller.update(result('B','pack-b'));const current=env.control('apply').onclick();
 first.resolve(response(result()));await old;assert.equal(env.control('apply').disabled,true);assert.equal(env.controller.getContext().code,'B');assert.equal(env.applied.length,0);
 second.resolve(response(result('B','pack-b')));await current;assert.equal(env.applied.length,1);assert.equal(env.control('apply').disabled,false);
});
test('forced fresh analysis of the same company and pack invalidates the old pending calculation',async()=>{
 const pending=deferred(),env=environment(()=>pending.promise);
 env.param('wacc').value='9';env.param('wacc').oninput();const old=env.control('apply').onclick();
 const fresh=result();fresh.valuation.assumptions.wacc=.13;env.controller.update(fresh,{force:true});
 assert.equal(Number(env.param('wacc').value),13);assert.equal(env.controller.isDirty(),false);
 pending.resolve(response(result()));await old;
 assert.equal(env.applied.length,0);assert.equal(env.controller.getContext().assumptions.wacc,.13);assert.equal(env.control('apply').disabled,false);
});
test('repeated clicks issue one request and reset uses the same snapshot',async()=>{
 const pending=deferred(),env=environment(()=>pending.promise);const calculation=env.control('reset').onclick();await env.control('apply').onclick();await env.control('reset').onclick();
 assert.equal(env.calls.length,1);assert.equal(env.calls[0].body.reset_defaults,true);assert.equal(env.calls[0].body.research_pack_id,'pack-a');pending.resolve(response(result()));await calculation;
});
test('model-card focus during recomputation cannot rebuild enabled controls or switch the editing model',async()=>{
 const wait=deferred(),e=environment(()=>wait.promise),original=e.param('wacc');
 const pending=e.control('apply').onclick();e.controller.focus({model:'PE',section:'assumptions'});
 assert.equal(e.param('wacc'),original);assert.equal(original.disabled,true);assert.equal(e.param('peer_pe'),undefined);assert.equal(e.controller.getContext().editing_model,'DCF');
 assert.match(e.control('status').textContent,/等待完成/);wait.resolve(response(result()));await pending;
 e.controller.focus({model:'PE'});assert.ok(e.param('peer_pe'));assert.equal(e.param('peer_pe').disabled,false);
});
test('busy editor ignores late input and model-change events without mutating the sent assumptions',async()=>{
 const wait=deferred(),e=environment(()=>wait.promise);e.param('wacc').value='9';e.param('wacc').oninput();const pending=e.control('apply').onclick();
 e.param('wacc').value='30';e.param('wacc').oninput();e.control('model').value='PE';e.control('model').onchange();
 assert.equal(e.controller.getContext().assumptions.wacc,.09);assert.equal(e.controller.getContext().model,'DCF');assert.equal(e.control('model').value,'DCF');assert.equal(e.param('wacc').disabled,true);
 const returned=result();returned.valuation.assumptions.wacc=.09;wait.resolve(response(returned));await pending;
 assert.equal(Number(e.param('wacc').value),9);assert.equal(e.calls[0].body.assumptions.wacc,.09);
});
test('opening missing fields while computing keeps all supplement controls locked',async()=>{
 const wait=deferred(),e=environment(()=>wait.promise);const pending=e.control('apply').onclick();e.controller.focus({section:'fields'});
 for(const name of ['field','field-value','field-source','field-period','field-currency','user-supplied','supplement'])assert.equal(e.control(name).disabled,true,name);
 wait.resolve(response(result()));await pending;assert.equal(e.control('field').disabled,false);
});
test('busy focus does not strand error recovery or lose the original draft',async()=>{
 const wait=deferred(),e=environment(()=>wait.promise);e.param('wacc').value='9';e.param('wacc').oninput();const pending=e.control('apply').onclick();e.controller.focus({model:'PE'});
 wait.resolve({ok:false,json:async()=>({detail:'QA failure'})});await pending;
 assert.equal(e.controller.getContext().assumptions.wacc,.09);assert.equal(e.control('apply').disabled,false);assert.equal(e.param('wacc').disabled,false);assert.match(e.control('status').textContent,/QA failure/);
 e.controller.focus({model:'PE'});assert.equal(e.param('peer_pe').disabled,false);
});
test('a destroyed editor ignores focus requests',()=>{
 const e=environment();e.controller.destroy();assert.doesNotThrow(()=>e.controller.focus({model:'PE',section:'fields'}));assert.equal(e.host.children.length,0);assert.equal(e.calls.length,0);
});
test('missing-field supplement requires explicit user marker and carries source period and currency',async()=>{
 const env=environment();env.control('field').value='equity';env.control('field').onchange();env.control('field-value').value='1500';
 env.control('field-source').value='2025 年报，第 3 页';env.control('field-period').value='2025-12-31';env.control('field-currency').value='CNY';
 await env.control('supplement').onclick();assert.equal(env.calls.length,0);env.control('user-supplied').checked=true;await env.control('supplement').onclick();
 const update=env.calls[0].body.field_updates[0];assert.deepEqual(update,{field:'equity',value:1500,source:'2025 年报，第 3 页',period:'2025-12-31',currency:'CNY',user_supplied:true});
});
test('bank inputs prioritize equity models and never enable inapplicable DCF',()=>{
 const env=environment(),bank=result();bank.data.is_financial=true;bank.data.sector='银行';bank.valuation.model='PB-ROE';
 bank.industry_valuation.models=[{model:'PB-ROE',status:'ok'},{model:'RIM',status:'ok'},{model:'DCF',status:'not_applicable'}];
 env.controller.update(bank,{force:true});assert.ok(env.param('sustainable_roe'));assert.equal(env.param('wacc'),undefined);
 env.controller.focus({model:'DCF',section:'assumptions'});assert.equal(env.controller.getContext().model,'PB-ROE');
});
test('point-model focus edits its own assumptions while keeping the supported distribution model',async()=>{
 const env=environment(),payload=result();payload.industry_valuation.models.push({model:'PS',status:'ok'});payload.valuation.assumptions.peer_ps=3;
 env.controller.update(payload,{force:true});env.controller.focus({model:'PS',section:'assumptions'});
 assert.ok(env.param('peer_ps'));assert.equal(env.param('wacc'),undefined);assert.equal(env.controller.getContext().model,'DCF');
 assert.equal(env.controller.getContext().editing_model,'PS');assert.match(env.host.textContent,/当前编辑点估值模型/);
 env.param('peer_ps').value='5';env.param('peer_ps').oninput();await env.control('apply').onclick();
 assert.equal(env.calls[0].body.assumptions.peer_ps,5);assert.equal(env.calls[0].body.model,'DCF');
});
test('PS can be explicitly selected for distribution and submits its own model',async()=>{
 const env=environment(),payload=result();payload.industry_valuation.models.push({model:'PS',status:'ok'});payload.valuation.assumptions.peer_ps=3;
 env.controller.update(payload,{force:true});
 assert.ok(env.control('model').children.some(option=>option.value==='PS'));
 env.control('model').value='PS';env.control('model').onchange();
 assert.ok(env.param('peer_ps'));assert.equal(env.param('wacc'),undefined);
 await env.control('apply').onclick();assert.equal(env.calls[0].body.model,'PS');
});
test('supplemental tax uses percentage UI and decimal storage',async()=>{
 const env=environment();env.control('field').value='normalized_tax_rate';env.control('field').onchange();
 env.control('field-value').value='25';env.control('field-source').value='年报税率附注';env.control('field-period').value='2025-12-31';env.control('user-supplied').checked=true;
 await env.control('supplement').onclick();assert.equal(env.calls[0].body.field_updates[0].value,.25);assert.match(env.host.textContent,/字段值（%）/);
});
test('unsubmitted field edits remain dirty and cannot be silently discarded by assumption apply',async()=>{
 const env=environment();env.control('field-value').value='12';env.control('field-value').oninput();
 assert.equal(env.controller.isDirty(),true);assert.ok(env.controller.getContext().pending_field);
 env.controller.update(result());assert.equal(env.control('field-value').value,'12');
 await env.control('apply').onclick();assert.equal(env.calls.length,0);assert.match(env.control('status').textContent,/尚未保存/);
});
test('workbench financial edits require attribution and preserve frozen original evidence',()=>{
 const env=environment(),original={equity:100,financial_currency:'CNY',report_date:'2025-12-31',research_pack_id:'pack-original',field_provenance:{equity:{value:100,source:'original'}}};
 assert.throws(()=>env.api.annotateFinancialChanges({...original,equity:200},original,['equity'],{}),/来源/);
 const changed=env.api.annotateFinancialChanges({...original,equity:200},original,['equity'],{source:'annual report page 3',period:'2025-12-31',currency:'CNY',user_supplied:true});
 assert.equal(changed.field_provenance.equity.value,200);assert.equal(changed.field_provenance.equity.user_supplied,true);assert.equal(original.field_provenance.equity.value,100);
 assert.equal(changed.parent_research_pack_id,'pack-original');assert.throws(()=>env.api.annotateFinancialChanges({...original,equity:200},original,['equity'],{source:'filing',period:'2025-12-31',currency:'HKD',user_supplied:true}),/币种/);
});
test('destroy ignores pending responses and leaves no detached callbacks',async()=>{
 const pending=deferred(),env=environment(()=>pending.promise);const action=env.control('apply').onclick();env.controller.destroy();pending.resolve(response(result()));await action;
 assert.equal(env.host.children.length,0);assert.equal(env.applied.length,0);
});
test('workbench and editor use the same percentage parameter definitions',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../../upgrade/app.js'),'utf8');assert.match(source,/const modelInputs = editor.modelInputs/);
 assert.match(source,/editor\.fromInput\(key,el.value\)/);assert.match(source,/editor\.toInput\(key,stock.default_assumptions/);
 assert.match(source,/async function restoreHandoff/);assert.match(source,/research_pack_id:handoff.research_pack_id/);
});

function handoffEnvironment(handoff,handler){
 const env=environment(),fields={},calls=[];const source=fs.readFileSync(path.join(__dirname,'../../upgrade/app.js'),'utf8');
 const fn=source.slice(source.indexOf('async function restoreHandoff('),source.indexOf('async function load('));
 const context={revision:0,currentStock:null,lastResult:null,editor:env.api,reportAvailability(){},node:(tag,text)=>{const e=new Element(tag);e.textContent=text;return e;},
   assumptions:{growth:'增长',wacc:'折现率'},channel:{contract_liability_yoy:'同比',source:'来源'},
   sessionStorage:{getItem:()=>JSON.stringify(handoff)},$:key=>fields[key]||(fields[key]=new Element('input')),
   jsonRequest:async(url,options)=>{calls.push({url,body:JSON.parse(options.body)});return handler();},
   populate:stock=>{context.currentStock=stock;},renderResult:()=>{}};
 vm.createContext(context);vm.runInContext(fn,context);return {context,fields,calls};
}
test('returning to workbench restores same frozen pack and percent inputs without live-fetching',async()=>{
 const handoff={code:'A',research_pack_id:'pack-a',assumptions:{growth:.07,wacc:.09},channel:{contract_liability_yoy:.12,source:'filing'}};
 const payload=result();payload.valuation.assumptions=handoff.assumptions;payload.default_assumptions={wacc:.1};
 const env=handoffEnvironment(handoff,()=>payload);assert.equal(await env.context.restoreHandoff('A'),true);
 assert.equal(env.calls.length,1);assert.equal(env.calls[0].url,'/api/stock/recompute');assert.equal(env.calls[0].body.research_pack_id,'pack-a');
 assert.equal(Number(env.fields.a_wacc.value),9);assert.equal(Number(env.fields.a_growth.value),7);assert.equal(Number(env.fields.c_contract_liability_yoy.value),12);
 assert.equal(env.context.lastResult.research_pack_id,'pack-a');assert.equal(env.context.currentStock.default_assumptions.wacc,.1);
});
test('workbench ignores other-company handoff and stale responses',async()=>{
 const pending=deferred(),handoff={code:'A',research_pack_id:'pack-a',assumptions:{},channel:{}};
 const env=handoffEnvironment(handoff,()=>pending.promise);assert.equal(await env.context.restoreHandoff('B'),false);assert.equal(env.calls.length,0);
 const restore=env.context.restoreHandoff('A');env.context.revision++;env.context.currentStock={code:'B'};pending.resolve(result());await restore;
 assert.equal(env.context.currentStock.code,'B');assert.equal(env.context.lastResult,null);
});
function analysisHandoffEnvironment(search,handler){
 const calls=[],applied=[],notices=[],input=new Element('input');let ready;
 const handoff={code:'A',research_pack_id:'pack-a',assumptions:{wacc:.09},channel:{}};
 const context={window:{addEventListener:(name,fn)=>{ready=fn;}},location:{search},URLSearchParams,API:'',ANALYZE_REQUEST:0,
   sessionStorage:{getItem:()=>JSON.stringify(handoff)},document:{getElementById:()=>input,querySelector:()=>({click(){}})},
   fetch:async(url,options)=>{calls.push({url,body:JSON.parse(options.body)});return handler();},
   startAnalysisProgress(){},finishAnalysisProgress(){},setAnalysisNotice:message=>notices.push(message),
   renderResult:r=>applied.push(r),analyze:()=>{throw Error('unexpected analysis request');}};
 vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../integration.js'),'utf8'),context);
 return {context,calls,applied,notices,input,ready:()=>ready()};
}
test('analysis landing restores same frozen assumptions without invoking analysis or AI',async()=>{
 const env=analysisHandoffEnvironment('?code=A',()=>response(result()));await env.ready();
 assert.equal(env.calls.length,1);assert.equal(env.calls[0].url,'/api/stock/recompute');assert.equal(env.calls[0].body.assumptions.wacc,.09);
 assert.equal(env.applied.length,1);assert.equal(env.applied[0].research_pack_id,'pack-a');assert.match(env.notices.at(-1),/行情未刷新/);
 assert.match(env.applied[0].research_report_error,/历史报告保留各自原始假设/);
});
test('saved-report routes never restore an unrelated valuation snapshot',async()=>{
 const env=analysisHandoffEnvironment('?tab=report&code=A&version=saved-version',()=>response(result()));await env.ready();
 assert.equal(env.calls.length,0);assert.equal(env.applied.length,0);
});
test('analysis restore cannot overwrite a later company selection',async()=>{
 const pending=deferred(),env=analysisHandoffEnvironment('?code=A',()=>pending.promise);const restoring=env.ready();
 env.context.ANALYZE_REQUEST++;env.input.value='B';pending.resolve(response(result()));await restoring;assert.equal(env.applied.length,0);
});

test('cashflow gaps prioritize exact missing components without inventing values or enabling DCF',()=>{
 const env=environment(),payload=result();payload.data.calculations={fcff_estimate:{missing:['interest_expense','finance_lease_additions']}};
 payload.industry_valuation.models=[{model:'DCF',status:'missing',reason:'FCFF待补：费用化利息、新增融资租赁资产'},{model:'PE',status:'ok'}];payload.valuation.model='PE';
 payload.data.cashflow_input_gaps=[{field:'interest_expense',period:'2025-12-31',reason:'未知不等于零',source:'https://www.sec.gov/Archives/example/'}];
 env.controller.update(payload,{force:true});assert.deepEqual(env.control('field').children.slice(0,2).map(o=>o.value),['interest_expense','finance_lease_additions']);assert.equal(env.control('field-value').value,'');assert.match(env.host.textContent,/非全部租赁或期末余额/);assert.match(env.host.textContent,/未知不等于零/);assert.match(env.host.textContent,/查看该期 SEC 申报/);assert.ok(!env.control('model').children.some(o=>o.value==='DCF'));
});

test('original filing audit distinguishes verified gaps from retrieval failures and preserves usable models',()=>{
 const env=environment(),payload=result();
 payload.data.calculations={fcff_estimate:{missing:['interest_expense','finance_lease_additions']}};
 payload.data.cashflow_source_audit={fields:{interest_expense:{status:'not_found'}}};
 payload.industry_valuation.models=[{model:'DCF',status:'missing'},{model:'PE',status:'ok'},{model:'DDM',status:'ok'}];payload.valuation.model='PE';
 env.controller.update(payload,{force:true});
 assert.match(env.host.textContent,/原始申报核验已完成/);assert.match(env.host.textContent,/DCF 暂不生成/);
 assert.ok(env.control('model').children.some(o=>o.value==='DDM'));assert.equal(env.control('field-value').value,'');
 payload.data.cashflow_source_audit={status:'unavailable',reason:'原始申报核验未完成；可稍后重试'};
 env.controller.update(payload,{force:true});assert.match(env.host.textContent,/核验未完成/);assert.doesNotMatch(env.host.textContent,/核验已完成/);
 payload.data.cashflow_source_audit={fields:{interest_expense:{status:'not_found'}}};payload.industry_valuation.models[0].status='ok';
 env.controller.update(payload,{force:true});assert.doesNotMatch(env.host.textContent,/DCF 暂不生成/);
});

test('compact A-share date prefills supplement and accepts only the same reporting period',()=>{
 const env=environment(),payload=result();payload.data.report_date='20251231';env.controller.update(payload,{force:true});
 env.control('field').value='normalized_tax_rate';env.control('field').onchange();
 assert.equal(env.control('field-period').value,'2025-12-31');
 const original={equity:100,financial_currency:'CNY',report_date:'20251231'};
 const metadata={source:'test-only annual report fixture',period:'2025-12-31',currency:'CNY',user_supplied:true};
 assert.equal(env.api.annotateFinancialChanges({...original,equity:200},original,['equity'],metadata).equity,200);
 assert.throws(()=>env.api.annotateFinancialChanges({...original,equity:200},original,['equity'],{...metadata,period:'2024-12-31'}),/期间/);
 for(const invalid of ['20250230','2025-02-30','unknown','2025'])assert.equal(env.api.reportDate(invalid),'');
 assert.equal(env.api.reportDate('20261026161450'),'2026-10-26');
});
test('failed frozen handoff leaves a clear retryable state without substituting live data',async()=>{
 const env=handoffEnvironment({code:'A',research_pack_id:'missing',assumptions:{wacc:.09},channel:{}},()=>{throw Error('研究快照不存在');});
 assert.equal(await env.context.restoreHandoff('A'),true);
 assert.equal(env.calls.length,1);assert.equal(env.context.currentStock,null);assert.equal(env.context.lastResult,null);
 assert.match(env.fields.result.textContent,/恢复.*失败/);assert.match(env.fields.dataStatus.textContent,/未恢复/);assert.equal(env.fields.calculate.disabled,true);
});
test('a late handoff failure cannot replace the current company status',async()=>{
 const pending=deferred(),env=handoffEnvironment({code:'A',research_pack_id:'old',assumptions:{},channel:{}},()=>pending.promise);
 const action=env.context.restoreHandoff('A');env.context.revision++;env.context.currentStock={code:'B'};env.context.$('loadStatus').textContent='B正常';
 pending.reject(Error('A已失效'));await action;assert.equal(env.fields.loadStatus.textContent,'B正常');assert.equal(env.context.currentStock.code,'B');
});
test('source periods and supplement date defaults use each field own observation',()=>{
 const env=environment(),payload=result();Object.assign(payload.data,{price:10,dps:2,roe:12,as_of:'2026-10-29T10:00:00+08:00',shares_as_of:'2026-09-30',dps_period:'TTM',roe_period:'2026-06-30'});
 env.controller.update(payload,{force:true});
 assert.match(env.host.textContent,/报价：.*期间 2026-10-29/);assert.match(env.host.textContent,/普通股股数：.*期间 2026-09-30/);assert.match(env.host.textContent,/每股股息：.*期间 TTM/);
 delete payload.data.shares_as_of;env.controller.update(payload,{force:true});assert.match(env.host.textContent,/普通股股数：.*期间 待核验/);
 const original=JSON.stringify(payload);env.control('field').value='dps';env.control('field').onchange();assert.equal(env.control('field-period').value,'');assert.equal(JSON.stringify(payload),original);
});
test('HTML gateway failure preserves drafts and permits successful retry',async()=>{
 let fail=true;const env=environment(()=>fail?{ok:false,status:502,json:async()=>{throw SyntaxError('Unexpected <');}}:response(result()));
 env.param('wacc').value='9';env.param('wacc').oninput();await env.control('apply').onclick();assert.match(env.control('status').textContent,/502/);assert.equal(env.controller.getContext().assumptions.wacc,.09);assert.equal(env.control('apply').disabled,false);
 fail=false;await env.control('apply').onclick();assert.equal(env.applied.length,1);
});
test('explicit field evidence dates take precedence and missing share/dividend dates stay blank',()=>{
 const env=environment(),payload=result();payload.data.dps=1;payload.data.dps_period='TTM';payload.data.field_provenance={dps:{source:'原始派息记录',period:'2025-06-30'},shares:{source:'股份变更记录',observation_period:'2026-09-01'}};
 env.controller.update(payload,{force:true});assert.match(env.host.textContent,/每股股息：.*期间 2025-06-30/);assert.match(env.host.textContent,/普通股股数：.*期间 2026-09-01/);
 delete payload.data.dps;delete payload.data.dps_period;delete payload.data.field_provenance.dps;env.controller.update(payload,{force:true});env.control('field').value='dps';env.control('field').onchange();assert.equal(env.control('field-period').value,'');
});
function chooseField(e,key){e.control('field').value=key;e.control('field').onchange();}
function editField(e,key,value){e.control('field-'+key).value=value;e.control('field-'+key).oninput();}
test('field switching preserves independent values sources dates currencies and confirmation',()=>{
 const e=environment();chooseField(e,'equity');editField(e,'value','1200');editField(e,'source','来源A');editField(e,'period','2024-12-31');editField(e,'currency','USD');e.control('user-supplied').checked=true;e.control('user-supplied').onchange();
 chooseField(e,'ocf');assert.equal(e.control('field-source').value,'');assert.equal(e.control('user-supplied').checked,false);editField(e,'value','-50');editField(e,'source','来源B');
 chooseField(e,'equity');assert.equal(e.control('field-value').value,'1200');assert.equal(e.control('field-source').value,'来源A');assert.equal(e.control('field-period').value,'2024-12-31');assert.equal(e.control('field-currency').value,'USD');assert.equal(e.control('user-supplied').checked,true);
 chooseField(e,'ocf');assert.equal(e.control('field-value').value,'-50');assert.equal(e.control('field-source').value,'来源B');assert.equal(e.controller.getContext().pending_fields.length,2);
});
test('offscreen drafts block ordinary apply and can be explicitly cleared without resetting assumptions',async()=>{
 const e=environment();chooseField(e,'equity');editField(e,'source','尚未提交');chooseField(e,'ocf');
 assert.equal(e.controller.isDirty(),true);assert.equal(e.controller.getContext().pending_field,null);await e.control('apply').onclick();assert.equal(e.calls.length,0);
 chooseField(e,'equity');e.control('discard-field').onclick();assert.equal(e.controller.isDirty(),false);assert.equal(e.controller.getContext().assumptions.wacc,.1);await e.control('apply').onclick();assert.equal(e.calls.length,1);
});
test('saving one field sends only it and preserves another draft across new-snapshot rerender',async()=>{
 const updated=result('A','pack-new');updated.data.equity=1200;const e=environment(()=>response(updated));
 chooseField(e,'ocf');editField(e,'value','30');editField(e,'source','现金流出处');
 chooseField(e,'equity');editField(e,'value','1200');editField(e,'source','净资产出处');e.control('user-supplied').checked=true;e.control('user-supplied').onchange();
 await e.control('supplement').onclick();assert.deepEqual(e.calls[0].body.field_updates.map(x=>x.field),['equity']);assert.equal(e.controller.isDirty(),true);
 e.controller.update(updated);chooseField(e,'ocf');assert.equal(e.control('field-value').value,'30');assert.equal(e.control('field-source').value,'现金流出处');assert.equal(e.controller.getContext().pending_fields.length,1);
});
test('failed save keeps all drafts and switching fields does not strand retry',async()=>{
 const e=environment(()=>({ok:false,json:async()=>({detail:'出处需要核对'})}));chooseField(e,'ocf');editField(e,'source','现金出处');chooseField(e,'equity');editField(e,'value','100');editField(e,'source','权益出处');e.control('user-supplied').checked=true;e.control('user-supplied').onchange();await e.control('supplement').onclick();
 chooseField(e,'ocf');assert.equal(e.control('field-source').value,'现金出处');chooseField(e,'equity');assert.equal(e.control('field-value').value,'100');assert.equal(e.control('user-supplied').checked,true);assert.equal(e.control('supplement').disabled,false);
});
test('resetting model assumptions does not discard pending supplements for the same period',async()=>{
 const e=environment();chooseField(e,'equity');editField(e,'source','未保存来源');await e.control('reset').onclick();chooseField(e,'equity');assert.equal(e.control('field-source').value,'未保存来源');assert.equal(e.controller.isDirty(),true);assert.deepEqual(e.calls[0].body.field_updates,[]);
});
test('different company or report period never inherits pending field drafts',()=>{
 for(const change of ['company','period']){const e=environment();chooseField(e,'equity');editField(e,'value','999');editField(e,'source','旧草稿');const next=result(change==='company'?'B':'A','new');if(change==='period')next.data.report_date='2026-06-30';e.controller.update(next,{force:true});chooseField(e,'equity');assert.equal(e.control('field-value').value,'');assert.equal(e.control('field-source').value,'');assert.equal(e.controller.isDirty(),false);}
});
test('checkbox-only draft is tracked and cannot leak its confirmation to another field',()=>{
 const e=environment();chooseField(e,'equity');e.control('user-supplied').checked=true;e.control('user-supplied').onchange();chooseField(e,'ocf');assert.equal(e.control('user-supplied').checked,false);assert.equal(e.controller.isDirty(),true);chooseField(e,'equity');assert.equal(e.control('user-supplied').checked,true);
});
test('clearing the current draft preserves other pending fields and ordinary parameter changes',async()=>{
 const e=environment();e.param('wacc').value='9';e.param('wacc').oninput();chooseField(e,'equity');editField(e,'source','A');chooseField(e,'ocf');editField(e,'source','B');e.control('discard-field').onclick();
 assert.equal(e.controller.getContext().pending_fields.length,1);assert.equal(e.controller.getContext().assumptions.wacc,.09);await e.control('apply').onclick();assert.equal(e.calls.length,0);chooseField(e,'equity');assert.equal(e.control('field-source').value,'A');
});
test('same snapshot refresh and external context reads cannot mutate retained drafts',()=>{
 const e=environment();chooseField(e,'equity');editField(e,'source','原草稿');const c=e.controller.getContext();c.pending_fields[0].source='外部修改';e.controller.update(result());chooseField(e,'ocf');chooseField(e,'equity');assert.equal(e.control('field-source').value,'原草稿');assert.equal(e.controller.isDirty(),true);
});
test('a late save cannot carry old-company drafts into another company',async()=>{
 const pending=deferred(),e=environment(()=>pending.promise);chooseField(e,'equity');editField(e,'value','10');editField(e,'source','A出处');e.control('user-supplied').checked=true;e.control('user-supplied').onchange();const action=e.control('supplement').onclick();
 e.controller.update(result('B','pack-b'),{force:true});chooseField(e,'equity');editField(e,'source','B草稿');pending.resolve(response(result('A','pack-new')));await action;assert.equal(e.controller.getContext().code,'B');assert.equal(e.control('field-source').value,'B草稿');assert.equal(e.applied.length,0);
});
test('a field resolved by server derivation keeps its unsubmitted draft inspectable but cannot overwrite the new value',async()=>{
 const updated=result('A','new');updated.data.equity=100;updated.data.fcf=20;const e=environment(()=>response(updated));
 chooseField(e,'fcf');editField(e,'value','999');editField(e,'source','未核验草稿');chooseField(e,'equity');editField(e,'value','100');editField(e,'source','出处');e.control('user-supplied').checked=true;e.control('user-supplied').onchange();await e.control('supplement').onclick();
 chooseField(e,'fcf');assert.equal(e.control('field-value').value,'999');assert.match(e.host.textContent,/已有值，草稿未应用/);await e.control('supplement').onclick();assert.equal(e.calls.length,1);assert.match(e.control('status').textContent,/不覆盖已有数值/);e.control('discard-field').onclick();assert.equal(e.controller.isDirty(),false);assert.equal(e.control('field').children.some(option=>option.value==='fcf'),false);
});
test('changing the displayed model preserves supplemental drafts and does not submit them',async()=>{
 const e=environment();chooseField(e,'equity');editField(e,'source','未提交出处');e.control('model').value='PE';e.control('model').onchange();chooseField(e,'ocf');chooseField(e,'equity');assert.equal(e.control('field-source').value,'未提交出处');await e.control('apply').onclick();assert.equal(e.calls.length,0);assert.equal(e.controller.getContext().model,'PE');
});
function localDraftStorage(){const data=new Map();return{data,getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};}
test('refresh restores local drafts with all metadata without changing financial inputs or calling API',()=>{
 const storage=localDraftStorage(),first=environment(undefined,storage);chooseField(first,'equity');editField(first,'value','123');editField(first,'source','草稿出处');editField(first,'period','2024-12-31');editField(first,'currency','USD');first.control('user-supplied').checked=true;first.control('user-supplied').onchange();first.controller.destroy();
 const second=environment(undefined,storage);assert.equal(second.control('field').value,'equity');chooseField(second,'equity');assert.equal(second.control('field-value').value,'123');assert.equal(second.control('field-source').value,'草稿出处');assert.equal(second.control('field-period').value,'2024-12-31');assert.equal(second.control('field-currency').value,'USD');assert.equal(second.control('user-supplied').checked,true);assert.equal(second.calls.length,0);assert.equal(second.controller.isDirty(),true);assert.equal(second.controller.getContext().research_pack_id,'pack-a');
});
test('persistent drafts isolate companies periods currencies and sample records then restore original context',()=>{
 const storage=localDraftStorage(),e=environment(undefined,storage);chooseField(e,'equity');editField(e,'source','A期末草稿');
 for(const change of [{code:'B'},{report_date:'2026-06-30'},{financial_currency:'USD'},{currency:'HKD'},{data_source:'sample'}]){const next=result('A','new');Object.assign(next.data,change);e.controller.update(next,{force:true});chooseField(e,'equity');assert.equal(e.control('field-source').value,'');}
 e.controller.update(result(),{force:true});chooseField(e,'equity');assert.equal(e.control('field-source').value,'A期末草稿');
});
test('cleared and submitted local drafts stay cleared after refresh while other fields survive',async()=>{
 const storage=localDraftStorage(),updated=result('A','new');updated.data.equity=10;const e=environment(()=>response(updated),storage);chooseField(e,'ocf');editField(e,'source','另一项');chooseField(e,'equity');editField(e,'value','10');editField(e,'source','出处');e.control('user-supplied').checked=true;e.control('user-supplied').onchange();await e.control('supplement').onclick();
 const reload=environment(undefined,storage);chooseField(reload,'equity');assert.equal(reload.control('field-value').value,'');chooseField(reload,'ocf');assert.equal(reload.control('field-source').value,'另一项');reload.control('discard-field').onclick();assert.equal(environment(undefined,storage).controller.isDirty(),false);
});
test('quota failure retains in-page input and queued clear; retry persists deletion instead of resurrecting it',()=>{
 const storage=localDraftStorage(),e=environment(undefined,storage);chooseField(e,'equity');editField(e,'source','最初草稿');const set=storage.setItem,remove=storage.removeItem;storage.setItem=storage.removeItem=()=>{throw Error('quota');};editField(e,'source','编辑后');assert.match(e.host.textContent,/本地保存或读取未完成/);assert.equal(e.control('field-source').value,'编辑后');e.control('discard-field').onclick();storage.setItem=set;storage.removeItem=remove;e.control('retry-drafts').onclick();assert.equal(environment(undefined,storage).controller.isDirty(),false);
});
test('corrupt local draft cannot block valid fields or become verified data',()=>{
 const storage=localDraftStorage(),first=environment(undefined,storage);chooseField(first,'equity');editField(first,'source','正常草稿');chooseField(first,'ocf');editField(first,'source','损坏项');const k=[...storage.data.keys()].find(x=>x.endsWith('/ocf'));storage.setItem(k,'broken-json');const e=environment(undefined,storage);chooseField(e,'equity');assert.equal(e.control('field-source').value,'正常草稿');chooseField(e,'ocf');assert.equal(e.control('field-source').value,'');assert.match(e.host.textContent,/格式异常/);assert.equal(e.calls.length,0);
});
test('independent tabs writing different fields do not erase each other local drafts',()=>{
 const storage=localDraftStorage(),a=environment(undefined,storage),b=environment(undefined,storage);chooseField(a,'equity');editField(a,'source','A');chooseField(b,'ocf');editField(b,'source','B');a.control('discard-field').onclick();const c=environment(undefined,storage);chooseField(c,'ocf');assert.equal(c.control('field-source').value,'B');
});
test('disabled browser storage cannot break existing calculations or destroy in-page edits',async()=>{
 const storage={getItem(){throw Error('denied');},setItem(){throw Error('denied');},removeItem(){throw Error('denied');}},e=environment(undefined,storage);assert.match(e.host.textContent,/本地保存或读取未完成/);await e.control('apply').onclick();assert.equal(e.applied.length,1);chooseField(e,'equity');editField(e,'source','仍在页面');chooseField(e,'ocf');chooseField(e,'equity');assert.equal(e.control('field-source').value,'仍在页面');
});
test('missing financial period does not persist or borrow a report date',()=>{
 const storage=localDraftStorage(),e=environment(undefined,storage),payload=result();delete payload.data.report_date;e.controller.update(payload,{force:true});chooseField(e,'equity');editField(e,'source','未知期间草稿');assert.equal(e.control('field-period').value,'');assert.match(e.host.textContent,/缺少可核对的公司或财报期间/);assert.equal(storage.data.size,0);
});
test('oversized input is never falsely reported as persisted and can be corrected',()=>{
 const storage=localDraftStorage(),e=environment(undefined,storage);chooseField(e,'equity');editField(e,'source','x'.repeat(12001));assert.match(e.host.textContent,/尚未保存到本机/);assert.equal(e.control('field-source').value.length,12001);editField(e,'source','有效长度');assert.doesNotMatch(e.host.textContent,/尚未保存到本机/);const reload=environment(undefined,storage);assert.equal(reload.control('field-source').value,'有效长度');
});
