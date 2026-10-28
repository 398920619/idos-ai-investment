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
function environment(handler=()=>response(result())){
 const host=new Element('div'),calls=[],applied=[];
 const context={window:{},document:{createElement:tag=>new Element(tag)},fetch:async(url,options)=>{calls.push({url,body:JSON.parse(options.body)});return handler(url,options);}};
 vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../valuation-editor.js'),'utf8'),context);
 const api=context.window.IDOSValuationEditor,controller=api.mount(host,{onResult:value=>applied.push(value)});controller.update(result());
 return {api,controller,host,calls,applied,control:name=>find(host,'ve',name),param:name=>find(host,'veParam',name)};
}
test('percentage UI round-trip sends 9 as 0.09 and defaults to current model',async()=>{
 const env=environment();assert.equal(Number(env.param('wacc').value),10);assert.equal(env.control('model').value,'DCF');
 env.param('wacc').value='9';env.param('wacc').oninput();assert.equal(env.controller.isDirty(),true);
 await env.control('apply').onclick();assert.equal(env.calls[0].body.assumptions.wacc,.09);assert.equal(env.calls[0].body.model,'DCF');
 assert.equal(env.calls[0].body.research_pack_id,'pack-a');assert.equal(env.applied.length,1);assert.equal(env.controller.isDirty(),false);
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
 const context={revision:0,currentStock:null,lastResult:null,editor:env.api,reportAvailability(){},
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
