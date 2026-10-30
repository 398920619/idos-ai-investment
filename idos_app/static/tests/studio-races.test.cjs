const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../studio.js'),'utf8');
const defer=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return{promise,resolve,reject};};
function node(tag='div',text=''){return{tagName:tag.toUpperCase(),textContent:text,value:'',disabled:false,children:[],append(...items){this.children.push(...items);},replaceChildren(...items){this.children=items;this.textContent=items.map(x=>x.textContent).join(' ');},remove(){this.removed=true;}};}
function reports(api,fetch){const nodes={},actions={};const $=id=>nodes[id]||(nodes[id]=node());
 const c={$: $,action:(id,fn)=>actions[id]=fn,api,fetch,window:{renderChatMarkdown:(n,text)=>n.textContent=text,print(){}},el:node,item:(title,text)=>node('article',title+' '+text),download(){}};
 vm.createContext(c);vm.runInContext(source.slice(source.indexOf('let evidence=[],report=null'),source.indexOf('\nconst example=')),c);
 $('reportInput').value=JSON.stringify({stock:{code:'A'}});$('reportCode').value='A';$('reportMode').value='sample';
 for(const id of ['exportReport','exportSnapshot','printReport'])$(id).disabled=true;
 return{nodes,$,actions,history:()=>c.reportHistory()};}
const record=(id,markdown)=>({id,company:{code:id,name:'QA '+id},markdown,version:id.repeat(16),created_at:'QA'});
test('an edited report input cannot be replaced by the old generated report or exported',async()=>{
 const waiting=defer(),e=reports(url=>url==='/report'?waiting.promise:Promise.resolve([]));const pending=e.actions.buildReport();
 e.$('reportInput').value=JSON.stringify({stock:{code:'B'}});e.$('reportInput').oninput();waiting.resolve(record('A','old report A'));
 assert.match(await pending,/旧报告未覆盖/);assert.match(e.$('reportOutput').textContent,/输入已改变/);assert.equal(e.$('exportReport').disabled,true);
});
test('unchanged report input still renders and allows existing exports',async()=>{
 const e=reports(url=>Promise.resolve(url==='/report'?record('A','report A'):[]));await e.actions.buildReport();
 assert.equal(e.$('reportOutput').textContent,'report A');assert.equal(e.$('exportSnapshot').disabled,false);
});
test('loading another company makes a pending report obsolete before the company fetch returns',async()=>{
 const build=defer(),load=defer(),e=reports(url=>url==='/report'?build.promise:Promise.resolve([]),()=>load.promise);
 const pending=e.actions.buildReport();e.$('reportCode').value='B';const loading=e.actions.loadReport();build.resolve(record('A','report A'));assert.match(await pending,/旧报告未覆盖/);assert.equal(e.$('exportReport').disabled,true);
 load.resolve({ok:true,json:async()=>({code:'B',name:'QA B',data_source:'sample'})});await loading;assert.equal(JSON.parse(e.$('reportInput').value).stock.code,'B');
});
test('editing the company query during fetch cannot attach data from the old company',async()=>{
 const waiting=defer(),e=reports(()=>Promise.resolve([]),()=>waiting.promise);const loading=e.actions.loadReport();e.$('reportCode').value='B';waiting.resolve({ok:true,json:async()=>({code:'A',name:'QA A'})});
 assert.match(await loading,/旧载入结果未覆盖/);assert.equal(e.$('reportSource').textContent,'');
});
test('starting a company load cannot generate a report from the previous company while it is pending',async()=>{
 const waiting=defer();let calls=0;const e=reports(()=>{calls++;return Promise.resolve([]);},()=>waiting.promise);const loading=e.actions.loadReport();assert.match(await e.actions.buildReport(),/公司正在载入/);assert.equal(calls,0);
 waiting.resolve({ok:true,json:async()=>({code:'A',name:'QA A'})});await loading;
});
test('new evidence while a report is generating invalidates the old evidence snapshot',async()=>{
 const waiting=defer(),e=reports(url=>url==='/report'?waiting.promise:Promise.resolve([]));const pending=e.actions.buildReport();
 e.$('eClaim').value='QA evidence';e.$('eSource').value='QA source';await e.actions.addEvidence();waiting.resolve(record('A','without new evidence'));
 assert.match(await pending,/旧报告未覆盖/);assert.equal(e.$('exportSnapshot').disabled,true);
});
test('choosing a saved report prevents an older pending generation from replacing it',async()=>{
 const waiting=defer(),saved=record('B','saved B'),e=reports(url=>url==='/report'?waiting.promise:Promise.resolve([{id:'B',payload:saved}]));const pending=e.actions.buildReport();await e.history();
 e.$('reportHistory').children[0].children[0].onclick();waiting.resolve(record('A','new A'));assert.match(await pending,/旧报告未覆盖/);assert.equal(e.$('reportOutput').textContent,'saved B');
});
test('older report history response cannot replace a later list',async()=>{
 const a=defer(),b=defer();let count=0;const e=reports(()=>++count===1?a.promise:b.promise);const first=e.history(),second=e.history();
 b.resolve([{id:'B',payload:record('B','saved B')}]);await second;a.resolve([]);await first;assert.equal(e.$('reportHistory').children.length,1);
});
test('old report error after an input edit does not imply the new inputs failed',async()=>{
 const waiting=defer(),e=reports(()=>waiting.promise);const pending=e.actions.buildReport();e.$('reportInput').oninput();waiting.reject(Error('old request error'));
 assert.match(await pending,/旧报告请求的错误未覆盖/);assert.match(e.$('reportOutput').textContent,/输入已改变/);
});
function risk(){let version=0,fn;const out=node(),waiting=defer();const c={action:(_id,callback)=>fn=callback,api:()=>waiting.promise,window:{riskEditor:{read:()=>({capital:1000000}),revision:()=>version}},$:()=>out,item:(title,text)=>node('article',title+' '+text),el:node,details(){}};
 const start=source.indexOf("action('calculateRisk',");vm.runInNewContext(source.slice(start,source.indexOf("\n$('reviewForm')",start)),c);
 return{run:()=>fn(),waiting,out,edit(){version++;out.replaceChildren(node('p','输入已改变，请重新计算。'));}};}
const riskResult={additional_weight_range:[0,.05],note:'QA original',binding_constraints:['QA']};
test('editing risk inputs before completion rejects the old result',async()=>{
 const e=risk(),pending=e.run();e.edit();e.waiting.resolve(riskResult);assert.match(await pending,/旧计算结果已忽略/);assert.match(e.out.textContent,/重新计算/);assert.doesNotMatch(e.out.textContent,/5.00/);
});
test('changing risk input and changing back still requires a new calculation',async()=>{
 const e=risk(),pending=e.run();e.edit();e.edit();e.waiting.resolve(riskResult);assert.match(await pending,/旧计算结果已忽略/);
});
test('unchanged risk request retains the exact existing range presentation',async()=>{
 const e=risk(),pending=e.run();e.waiting.resolve(riskResult);await pending;assert.match(e.out.textContent,/0–5.00%/);
});
test('old risk failures cannot replace a newer edit state',async()=>{
 const e=risk(),pending=e.run();e.edit();e.waiting.reject(Error('QA old error'));assert.match(await pending,/旧计算结果已忽略/);assert.match(e.out.textContent,/重新计算/);
});
