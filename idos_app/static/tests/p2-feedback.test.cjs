const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const read=p=>fs.readFileSync(path.join(__dirname,p),'utf8');
class Element{
 constructor(doc){this.doc=doc;this.value='';this.disabled=false;this.tabIndex=0;this.isConnected=true;this.children=[];this._text='';this._html=null;const set=new Set();this.classList={add:k=>set.add(k),remove:k=>set.delete(k),contains:k=>set.has(k)};}
 set textContent(v){this._text=String(v??'');this._html=null;this.children=[];}get textContent(){return this._text;}
 set innerHTML(v){this._html=v;}get innerHTML(){return this._html??this._text.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');}
 append(...n){this.children.push(...n);}replaceChildren(...n){this.children=n;}focus(){this.doc.activeElement=this;}
}
function app(){const ids={},events={},document={getElementById:id=>ids[id]??=new Element(document),createElement:()=>new Element(document)};
 const c={document,window:{addEventListener:(name,fn)=>(events[name]??=[]).push(fn)},localStorage:{getItem:()=>''},FormData,URL,setTimeout(){}};
 vm.createContext(c);vm.runInContext(read('../app.js'),c);return{c,ids,events,document};}
test('empty discovery search keeps existing snapshot, result, revision and avoids requests',async()=>{
 const source=read('../../upgrade/app.js'),start=source.indexOf('async function load('),end=source.indexOf('\nfunction renderCards(',start),fields={loadStatus:{},result:{textContent:'saved result'},companyReport:{textContent:'saved report'}},original={code:'00700'};
 const c={revision:7,currentStock:original,lastResult:{pack:'same'},$:id=>fields[id]??={},jsonRequest(){throw Error('must not fetch');}};
 vm.createContext(c);vm.runInContext(source.slice(start,end),c);for(const input of ['', '  '])assert.equal(await c.load(input),false);
 assert.equal(c.revision,7);assert.equal(c.currentStock,original);assert.equal(c.lastResult.pack,'same');assert.equal(fields.result.textContent,'saved result');assert.equal(fields.companyReport.textContent,'saved report');assert.match(fields.loadStatus.textContent,/请输入公司/);
});
test('invalid search does not hide its warning by scrolling to the old valuation',async()=>{
 const source=read('../../upgrade/app.js'),start=source.indexOf('async function searchCompany('),end=source.indexOf('\n$("search")',start);let scroll=0;const c={$:id=>({value:'',scrollIntoView(){scroll++;}}),load:async()=>false};vm.createContext(c);vm.runInContext(source.slice(start,end),c);await c.searchCompany();assert.equal(scroll,0);c.load=async()=>{};await c.searchCompany();assert.equal(scroll,1);
});
test('login and registration trap Tab, support Escape and restore the opener',()=>{
 const e=app(),c=e.c;const opener=new Element(e.document),submit=new Element(e.document),cancel=new Element(e.document);opener.focus();const user=e.document.getElementById('authUser'),pwd=e.document.getElementById('authPwd'),modal=e.document.getElementById('authModal');modal.querySelectorAll=()=>[user,pwd,submit,cancel];modal.contains=n=>[user,pwd,submit,cancel].includes(n);
 c.showAuth('login');assert.equal(e.document.activeElement,user);assert.equal(e.ids.authTab.value,'login');
 const key=(key,shiftKey=false)=>{for(const fn of e.events.keydown)fn({key,shiftKey,preventDefault(){}});};key('Tab',true);assert.equal(e.document.activeElement,cancel);key('Tab');assert.equal(e.document.activeElement,user);
 key('Escape');assert.equal(modal.classList.contains('show'),false);assert.equal(e.document.activeElement,opener);
 e.ids.authMsg.textContent='old error';c.showAuth('register');assert.equal(e.ids.authMsg.textContent,'');assert.equal(e.ids.authTab.value,'register');c.closeAuth();
});
test('old cached industry hint is replaced without changing the frozen result or inventing PE',()=>{
 const e=app(),r={data:{market:'HK',financial_currency:'CNY'},valuation:{currency:'HKD',fx_conversion:{status:'converted',from_currency:'CNY',rate:1.2,date:'2026-10-28',provider:'欧洲央行 ECB'}},industry:{industry:'互联网',current_pe:null,band_note:'估值为 CNY、报价为 HKD；未经核验换汇'}};const before=JSON.stringify(r);e.c.renderIndustry(r);assert.match(e.ids.industry.innerHTML,/1.200000 HKD/);assert.match(e.ids.industry.innerHTML,/旧页面结果/);assert.doesNotMatch(e.ids.industry.innerHTML,/未经核验换汇/);assert.equal(JSON.stringify(r),before);
});
test('new industry metadata is shown as provided and missing FX never becomes converted',()=>{
 const e=app(),r={data:{market:'HK',financial_currency:'CNY'},valuation:{currency:'CNY'},industry:{industry:'互联网',current_pe:null,band_note:'缺少可靠汇率',fx_conversion:{status:'unavailable'}}};e.c.renderIndustry(r);assert.match(e.ids.industry.innerHTML,/缺少可靠汇率/);assert.doesNotMatch(e.ids.industry.innerHTML,/1.200000/);
 r.industry.band_note='财报保留CNY，估值HKD';r.industry.current_pe_basis='报价 / 同币EPS';e.c.renderIndustry(r);assert.match(e.ids.industry.innerHTML,/PE口径/);
});
test('evidence and authentication controls have explicit label associations',()=>{
 const html=read('../index.html');for(const id of ['dhKind','dhDays','dhDate','dhSource','dhMetric','dhValue','dhUnit','dhMDate','authUser','authPwd'])assert.match(html,new RegExp('<label for="'+id+'"'));
 assert.match(html,/role="dialog" aria-modal="true" aria-labelledby="authTitle"/);assert.match(html,/id="authMsg" role="alert"/);
});
