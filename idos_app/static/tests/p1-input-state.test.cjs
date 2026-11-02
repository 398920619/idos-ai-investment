const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8');
class Element{
 constructor(tag,doc){this.tagName=tag.toUpperCase();this.doc=doc;this.children=[];this.dataset={};this.attrs={};this.events={};this.value='';this.disabled=false;this.open=false;this._text='';}
 set value(v){this._value=String(v??'');}get value(){return this._value;}
 append(...nodes){for(const n of nodes){n.parentElement=this;this.children.push(n);}}
 replaceChildren(...nodes){this.children=[];this._text='';this.append(...nodes);}
 set textContent(v){this._text=String(v);this.children=[];}get textContent(){return this._text+this.children.map(n=>n.textContent).join(' ');}
 setAttribute(k,v){this.attrs[k]=String(v);}removeAttribute(k){delete this.attrs[k];}
 addEventListener(k,fn){this.events[k]=fn;}
 focus(){this.doc.activeElement=this;}
 get isConnected(){return this===this.doc.body||!!this.parentElement?.isConnected;}
 remove(){const p=this.parentElement;if(p)p.children=p.children.filter(n=>n!==this);this.parentElement=null;}
 showModal(){this.open=true;}close(){this.open=false;}
}
function dom(){const d={createElement(tag){return new Element(tag,d);}};d.body=d.createElement('body');d.activeElement=d.body;return d;}
const walk=n=>[n,...n.children.flatMap(walk)];
function dialog(){const document=dom(),window={};vm.runInNewContext(source('input-dialog.js'),{document,window});return{document,open:window.IDOSInputDialog.open,
 nodes:()=>walk(document.body),input:key=>walk(document.body).find(e=>['INPUT','TEXTAREA'].includes(e.tagName)&&e.name.endsWith('-'+key)),
 form:()=>walk(document.body).find(e=>e.tagName==='FORM'),button:text=>walk(document.body).find(e=>e.tagName==='BUTTON'&&e.textContent===text),
 submit(){return this.form().onsubmit({preventDefault(){}});}};}

test('cancel and Escape never invoke the save callback and restore focus',async()=>{
 const e=dialog(),trigger=e.document.createElement('button');e.document.body.append(trigger);trigger.focus();let calls=0;
 for(const method of ['button','escape']){
  const result=e.open({title:'名称',fields:[{key:'title',label:'名称'}],onSubmit:()=>calls++});
  if(method==='button')e.button('取消').onclick();else e.nodes().find(n=>n.tagName==='DIALOG').events.keydown({key:'Escape',preventDefault(){}});
  assert.equal(await result,false);assert.equal(e.document.activeElement,trigger);assert.equal(e.nodes().length,2);
 }assert.equal(calls,0);
});
test('required settlement fields reject blanks without treating zero as missing',async()=>{
 const e=dialog(),calls=[];const done=e.open({title:'实际',fields:[{key:'actual',label:'实际值',type:'number'},{key:'source',label:'来源'},{key:'vintage',label:'版本'}],onSubmit:v=>calls.push(v)});
 e.input('actual').value='0';await e.submit();assert.equal(calls.length,0);assert.match(e.document.body.textContent,/请填写来源/);
 e.input('source').value='  QA 隔离来源  ';await e.submit();assert.equal(calls.length,0);
 e.input('vintage').value=' QA 版本 ';await e.submit();assert.equal(await done,true);assert.deepEqual(JSON.parse(JSON.stringify(calls)),[{actual:'0',source:'QA 隔离来源',vintage:'QA 版本'}]);
});
test('a title input has a distinct id from the dialog heading and an associated label',async()=>{
 const e=dialog(),done=e.open({title:'名称',fields:[{key:'title',label:'新的会话名称'}],onSubmit(){}});
 const nodes=e.nodes(),ids=nodes.map(n=>n.id).filter(Boolean);assert.equal(new Set(ids).size,ids.length);
 assert.ok(nodes.some(n=>n.tagName==='LABEL'&&n.htmlFor===e.input('title').id));
 e.button('取消').onclick();await done;
});
test('non-finite input is rejected; finite negatives remain available to existing validation',async()=>{
 const e=dialog(),calls=[];const done=e.open({title:'实际',fields:[{key:'actual',label:'实际值',type:'number'}],onSubmit:v=>calls.push(v)});
 e.input('actual').value='Infinity';await e.submit();assert.equal(calls.length,0);assert.match(e.document.body.textContent,/有限数值/);
 e.input('actual').value='-0.5';await e.submit();assert.equal(await done,true);assert.equal(calls[0].actual,'-0.5');
});
test('failed save keeps all inputs, shows error and supports explicit retry',async()=>{
 const e=dialog();let calls=0;const done=e.open({title:'名称',fields:[{key:'title',label:'名称'}],onSubmit:async()=>{if(++calls===1)throw Error('测试网络失败');}});
 e.input('title').value='QA retry';await e.submit();assert.match(e.document.body.textContent,/测试网络失败/);assert.equal(e.input('title').value,'QA retry');assert.equal(e.button('保存').disabled,false);
 await e.submit();assert.equal(await done,true);assert.equal(calls,2);
});
test('double submit and cancellation while saving cannot issue duplicate writes',async()=>{
 const e=dialog();let finish,calls=0;const pending=new Promise(resolve=>finish=resolve);const done=e.open({title:'保存',fields:[{key:'value',label:'值'}],onSubmit:()=>{calls++;return pending;}});
 e.input('value').value='x';const first=e.submit();await e.submit();e.button('取消').onclick();assert.ok(e.form());assert.equal(calls,1);finish();await first;assert.equal(await done,true);assert.equal(e.nodes().length,1);
});
test('Tab cycles within the dialog and concurrent open does not replace unsaved input',async()=>{
 const e=dialog();const done=e.open({title:'名称',fields:[{key:'title',label:'名称'}],onSubmit(){}});e.input('title').value='preserved';
 assert.equal(await e.open({title:'other',fields:[],onSubmit(){}}),false);assert.equal(e.input('title').value,'preserved');
 const d=e.nodes().find(n=>n.tagName==='DIALOG');e.button('保存').focus();d.events.keydown({key:'Tab',preventDefault(){}});assert.equal(e.document.activeElement,e.input('title'));
 d.events.keydown({key:'Tab',shiftKey:true,preventDefault(){}});assert.equal(e.document.activeElement,e.button('保存'));e.button('取消').onclick();await done;
});
function risk(storage=new Map(),blocked=false){const document=dom(),events={},window={addEventListener:(k,f)=>events[k]=f},ids={};
 for(const id of ['riskForm','riskInput','riskOutput']){ids[id]=document.createElement(id==='riskForm'?'form':'div');document.body.append(ids[id]);}
 document.getElementById=id=>ids[id];const sessionStorage={setItem(k,v){if(blocked)throw Error('blocked');storage.set(k,v);},getItem(k){if(blocked)throw Error('blocked');return storage.get(k)||null;}};
 vm.runInNewContext(source('risk-form.js'),{document,window,sessionStorage});return{document,ids,events,storage,editor:window.riskEditor,
 nodes:()=>walk(ids.riskForm),inputs:key=>walk(ids.riskForm).filter(n=>n.tagName==='INPUT'&&n.dataset.field===key),
 button(text,index=0){return walk(ids.riskForm).filter(n=>n.tagName==='BUTTON'&&n.textContent===text)[index];},
 input(node,value){node.value=value;ids.riskForm.events.input({target:node});}};}

const example={capital:1000000,currency:'CNY',horizon:'12月',funding_code:null,basis:'QA',cash_weight:.6,cash_reserve:.2,loss_budget:.1,company_cap:.15,sector_cap:.5,country_cap:1,liquidity_cap:.1,target:{code:'B',sector:'消费',country:'中国'},holdings:[{code:'A',sector:'消费',country:'中国',weight:.4}],scenarios:[{name:'down',source:'QA',target_loss:.4,losses:{A:.2}}]};
test('risk form keeps the original API payload and percentage conversion',()=>{
 const e=risk();e.editor.load(example);assert.deepEqual(JSON.parse(JSON.stringify(e.editor.read())),example);
 let prevented=false;e.ids.riskForm.events.submit({preventDefault(){prevented=true;}});assert.equal(prevented,true);
});
test('risk dynamic rows have distinct names and add/remove buttons cannot submit the form',()=>{
 const e=risk();e.editor.load(example);const nodes=()=>walk(e.ids.riskForm),inputs=()=>nodes().filter(n=>n.tagName==='INPUT');
 const initial=inputs().map(n=>n.name);assert.equal(new Set(initial).size,initial.length);assert.ok(initial.every(n=>n.startsWith('idos-risk-')));
 nodes().find(n=>n.textContent==='＋ 添加持仓').onclick();const names=inputs().map(n=>n.name);assert.equal(new Set(names).size,names.length);
 assert.ok(nodes().filter(n=>n.tagName==='BUTTON').every(n=>n.type==='button'));
 nodes().filter(n=>n.tagName==='BUTTON'&&n.textContent==='移除持仓输入')[1].onclick();assert.deepEqual(JSON.parse(JSON.stringify(e.editor.read())),example);
});
test('studio separates risk and review form ownership with stable review names',()=>{
 const html=source('studio.html');assert.match(html,/<form id="riskForm" name="idos-portfolio-risk">/);assert.match(html,/<form id="reviewForm" name="idos-research-review">/);
 const review=html.slice(html.indexOf('<form id="reviewForm"'),html.indexOf('</form>',html.indexOf('<form id="reviewForm"')));
 for(const id of ['fThesis','fMetric','fPeriod','fDue','fPrediction','fTolerance','fSource','fVersion','fEvaluation','fSnapshot'])assert.match(review,new RegExp('id="'+id+'" name="idos-review-'+id+'"'));
 assert.equal((review.match(/<form/g)||[]).length,1);
});
test('chat rename saves the selected session, uses current title, and cancellation sends nothing',async()=>{
 const text=source('chat.js'),handler=text.slice(text.indexOf('renameChat.onclick='),text.indexOf('\n  deleteChat.onclick='));let options;const calls=[];
 let focused=false;const c={renameChat:{isConnected:true,focus(){focused=true;}},sessionId:'original',sessionSelect:{selectedOptions:[{textContent:'old title'}]},operate:fn=>fn(),window:{IDOSInputDialog:{open:o=>{options=o;}}},api:async(...args)=>calls.push(args),refreshSessions:async()=>calls.push(['refresh'])};
 vm.createContext(c);vm.runInContext(handler,c);await c.renameChat.onclick();assert.equal(focused,true);assert.equal(calls.length,0);assert.equal(options.fields[0].value,'old title');c.sessionId='different';await options.onSubmit({title:'new title'});assert.equal(calls[0][0],'/sessions/original');assert.equal(calls[0][1].title,'new title');assert.equal(calls.length,2);
});
test('settlement keeps future records disabled, submits zero with attribution and refreshes once',async()=>{
  const text=source('studio.js'),fn=text.slice(text.indexOf('let forecastListRevision=0;'),text.indexOf('\nlet feedbackInputRevision'));const document=dom(),container=document.createElement('div'),calls=[];let options,reads=0;
 const rows=[{id:'due',payload:{target_period:'QA',thesis:'count',due_at:'2000-01-01T00:00:00Z',prediction:5}},{id:'future',payload:{target_period:'QA',thesis:'count',due_at:'2999-01-01T00:00:00Z'}}];
 const c={$:id=>id==='notice'?document.createElement('p'):container,el:(tag,text)=>{const n=document.createElement(tag);if(text)n.textContent=text;return n;},item:(title,text)=>{const n=document.createElement('article');n.textContent=title+text;return n;},details(){},api:async(url,p)=>{if(!p){reads++;return rows;}calls.push({url,p});rows[0].payload.outcome={abs_error:5};},window:{IDOSInputDialog:{open:async o=>{options=o;}}}};
 vm.createContext(c);vm.runInContext(fn,c);await c.forecasts();const buttons=walk(container).filter(n=>n.tagName==='BUTTON');assert.equal(buttons[0].disabled,false);assert.equal(buttons[1].disabled,true);
 await buttons[0].onclick();assert.equal(calls.length,0);assert.equal(buttons[0].disabled,false);assert.equal(options.fields.length,4);
 await options.onSubmit({actual:'0',source:'QA source',vintage:'QA date',attribution:'QA'});assert.equal(calls[0].p.actual,0);assert.equal(calls[0].p.attribution,'QA');assert.equal(reads,2);assert.match(container.textContent,/已结算，绝对误差 5/);
});
test('successful settlement followed by a list failure closes the save path and cannot be submitted twice',async()=>{
  const text=source('studio.js'),fn=text.slice(text.indexOf('let forecastListRevision=0;'),text.indexOf('\nlet feedbackInputRevision'));
 const document=dom(),container=document.createElement('div'),notice=document.createElement('p');document.body.append(container);let options,saves=0;
 const rows=[{id:'QA',payload:{target_period:'QA',thesis:'isolated',due_at:'2000-01-01T00:00:00Z',prediction:5}}];
 const c={$:id=>id==='notice'?notice:container,el:(tag,text)=>{const n=document.createElement(tag);n.textContent=text||'';return n;},item:(a,b)=>{const n=document.createElement('article');n.textContent=a+b;return n;},details(){},
  api:async(_url,p)=>{if(p){saves++;return{ok:true};}if(saves)throw Error('QA read failed');return rows;},
  window:{IDOSInputDialog:{open:async o=>{options=o;await o.onSubmit({actual:'0',source:'QA',vintage:'QA version',attribution:''});}}}};
 vm.createContext(c);vm.runInContext(fn,c);await c.forecasts();const button=walk(container).find(n=>n.tagName==='BUTTON');await button.onclick();
 assert.equal(saves,1);assert.equal(button.disabled,true);assert.match(notice.textContent,/实际结果已保存，但列表刷新失败/);assert.match(notice.textContent,/勿重复登记/);await button.onclick();assert.equal(saves,1);
});

test('multiline dialog preserves paragraphs and confirmation without fields receives keyboard focus',async()=>{
 const e=dialog();let saved;let done=e.open({title:'记忆',fields:[{key:'text',label:'内容',multiline:true,value:'第一行\n第二行'}],onSubmit:v=>saved=v.text});
 assert.equal(e.input('text').tagName,'TEXTAREA');await e.submit();assert.equal(await done,true);assert.equal(saved,'第一行\n第二行');
 done=e.open({title:'确认',fields:[],submitText:'确认删除',onSubmit(){}});assert.equal(e.document.activeElement,e.button('确认删除'));e.button('取消').onclick();assert.equal(await done,false);
});
test('optional multiline decisions accept blank opinions and retain input after failed save',async()=>{
 const e=dialog();let calls=0;const done=e.open({title:'意见',fields:[{key:'note',label:'原因',multiline:true,required:false}],onSubmit:()=>{if(++calls===1)throw Error('isolated failure');}});
 await e.submit();assert.match(e.document.body.textContent,/isolated failure/);e.input('note').value='保留\n多行';await e.submit();assert.equal(await done,true);assert.equal(calls,2);
});
test('complete risk draft reload keeps API payload exactly and never restores computed results',()=>{
 const e=risk();e.editor.load(example);e.ids.riskOutput.textContent='OLD CALCULATION';const next=risk(e.storage);
 assert.deepEqual(JSON.parse(JSON.stringify(next.editor.read())),example);assert.match(next.ids.riskOutput.textContent,/重新计算/);assert.doesNotMatch(next.ids.riskOutput.textContent,/OLD/);
});
test('partial dynamic rows, zero, negative and blank loss inputs survive reload',()=>{
 const e=risk();e.editor.load(example);e.button('＋ 添加持仓').onclick();e.input(e.inputs('code')[2],'QA-SECOND');e.input(e.inputs('weight')[1],'');
 e.input(e.inputs('loss')[0],'0');e.input(e.inputs('loss')[1],'-12.5');e.button('＋ 添加情景').onclick();
 const next=risk(e.storage);assert.equal(next.inputs('weight').length,2);assert.deepEqual(next.inputs('loss').map(x=>x.value),['0','-12.5','','']);
 assert.equal(next.inputs('weight')[1].value,'');assert.throws(()=>next.editor.read(),/未知值不要当作零/);
});
test('renaming or temporarily clearing holding code retains losses by row identity',()=>{
 const e=risk();e.editor.load(example);e.input(e.inputs('code')[1],'RENAMED');assert.equal(e.inputs('loss')[0].value,'20');
 e.input(e.inputs('code')[1],'');assert.equal(e.inputs('loss')[0].value,'20');e.input(e.inputs('code')[1],'NEW');assert.equal(e.editor.read().scenarios[0].losses.NEW,.2);
 assert.equal(e.editor.read().scenarios[0].losses.A,undefined);
});
test('removing dynamic rows persists removal; newly added rows cannot inherit removed loss values',()=>{
 const e=risk();e.editor.load(example);e.button('＋ 添加持仓').onclick();e.input(e.inputs('code')[2],'OTHER');e.input(e.inputs('loss')[1],'99');
 e.button('移除持仓输入',1).onclick();const next=risk(e.storage);next.button('＋ 添加持仓').onclick();assert.equal(next.inputs('loss')[1].value,'');
 next.button('移除情景输入').onclick();assert.equal(risk(next.storage).inputs('target_loss').length,0);
});
test('restored noncontiguous identities cannot collide after multiple new rows',()=>{
 const e=risk();e.editor.load(example);e.button('＋ 添加持仓').onclick();e.button('＋ 添加持仓').onclick();e.button('移除持仓输入',1).onclick();
 const next=risk(e.storage);next.button('＋ 添加持仓').onclick();next.button('＋ 添加持仓').onclick();
 const draft=JSON.parse([...e.storage.values()][0]);assert.equal(new Set(draft.holdings.map(h=>h.id)).size,4);
});
test('advanced invalid JSON stays a text draft and cannot enter the form until explicit import',()=>{
 const e=risk();e.editor.load(example);e.ids.riskInput.value='{ QA invalid';e.ids.riskInput.events.input();
 const next=risk(e.storage);assert.equal(next.ids.riskInput.value,'{ QA invalid');assert.deepEqual(JSON.parse(JSON.stringify(next.editor.read())),example);
});
test('pageshow overrides browser-restored stale row values from authoritative tab draft',()=>{
 const e=risk();e.editor.load(example);e.inputs('weight')[0].value='987';e.events.pageshow();assert.equal(e.inputs('weight')[0].value,'40');
 assert.deepEqual(JSON.parse(JSON.stringify(e.editor.read())),example);
});
test('unavailable storage never stops editing and shows a recoverable warning',()=>{
 const e=risk(new Map(),true);e.editor.load(example);assert.deepEqual(JSON.parse(JSON.stringify(e.editor.read())),example);
 assert.match(e.ids.riskForm.textContent,/无法暂存草稿/);e.input(e.inputs('capital')[0],'2000000');assert.equal(e.editor.read().capital,2000000);
});
test('risk draft write failure cannot let pageshow replace newer edits with old stored input',()=>{
 class QuotaStorage extends Map{set(k,v){if(this.denied)throw Error('quota');return super.set(k,v);}}
 const storage=new QuotaStorage(),e=risk(storage);e.editor.load(example);storage.denied=true;e.input(e.inputs('capital')[0],'2000000');
 e.events.pagehide();e.events.pageshow();assert.equal(e.editor.read().capital,2000000);assert.match(e.ids.riskForm.textContent,/无法暂存草稿/);
 storage.denied=false;e.input(e.inputs('capital')[0],'3000000');assert.equal(risk(storage).editor.read().capital,3000000);
});
test('corrupt or incompatible drafts do not replace fields or compute anything',()=>{
 for(const value of ['bad JSON','{"version":2}','{"version":1,"fields":null}']){const e=risk(new Map([['idos-portfolio-risk-draft-v1',value]]));assert.equal(e.inputs('capital')[0].value,'');assert.match(e.ids.riskForm.textContent,/草稿不可读取/);assert.equal(e.ids.riskOutput.textContent,'');}
});
test('structurally invalid JSON cannot partially replace a valid portfolio or its draft',()=>{
 const e=risk();e.editor.load(example);const stored=[...e.storage.values()][0];
 for(const value of [null,[],{capital:123,holdings:{}},{target:[]},{scenarios:[null]},{holdings:[null]},{scenarios:[{losses:[]}]}]){
  assert.throws(()=>e.editor.load(value),/结构无效/);assert.deepEqual(JSON.parse(JSON.stringify(e.editor.read())),example);assert.equal([...e.storage.values()][0],stored);
 }
});
test('all studio and chat prompt or confirmation entries use the shared dialog',()=>{
 for(const name of ['studio.js','chat.js'])assert.doesNotMatch(source(name),/\b(?:prompt|confirm)\s*\(/);
});
test('chat deletion binds to the selected session and cancellation never sends a deletion',async()=>{
 const text=source('chat.js'),handler=text.slice(text.indexOf('deleteChat.onclick='),text.indexOf('\n  exportChat.onclick='));let options;const calls=[];
 const c={deleteChat:{isConnected:true,focus(){}},sessionId:'selected',operate:fn=>fn(),window:{IDOSInputDialog:{open:async o=>options=o}},api:async(...args)=>calls.push(args),fresh:async()=>calls.push(['fresh'])};
 vm.createContext(c);vm.runInContext(handler,c);await c.deleteChat.onclick();assert.equal(calls.length,0);c.sessionId='other';await options.onSubmit();assert.equal(calls[0][0],'/sessions/selected');assert.equal(calls[0][1].delete,true);assert.equal(calls.length,2);
});
