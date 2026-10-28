const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Element{constructor(tag){this.tag=tag;this.children=[];this.textContent='';}append(...items){this.children.push(...items);}}
function render(row){const context={window:{},document:{createElement:tag=>new Element(tag)}};vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../valuation-progress.js'),'utf8'),context);const host=new Element('div');context.window.IDOSValuationProgress.render(host,row);const text=e=>[e.textContent,...e.children.map(text)].join(' ');return{host,text:text(host)};}
const stage={kind:'enterprise_value_only',value:1e9,currency:'HKD',original_currency:'CNY',ebitda:1e8,multiple:10,notice:'尚未到每股价格',formula:'EBITDA × 倍数'};
test('enterprise total has explicit total units and is not a per-share tile',()=>{
 const {text}=render({enterprise_stage:stage});assert.match(text,/10 亿 HKD（总额）/);assert.match(text,/尚未到每股价值/);assert.doesNotMatch(text,/HKD\s*\/\s*股/);
});
test('unavailable exchange rate does not display a fabricated HKD number',()=>{
 const {text}=render({enterprise_stage:{...stage,value:null}});assert.match(text,/汇率未可靠核验/);assert.doesNotMatch(text,/10 亿 HKD/);
});
test('all missing prerequisites remain visible and source text is not interpreted as HTML',()=>{
 const {host,text}=render({missing_conditions:['净债务未核验','<script>wrong()</script>']});assert.match(text,/净债务未核验/);assert.match(text,/<script>/);assert.equal(host.children[0].children[1].children[1].tag,'li');
});
test('segment EBITA keeps losses and original currency without presenting a per-share valuation',()=>{
 const {text}=render({segment_reference:{period:'2026-03-31',currency:'CNY',rows:[{name:'Cloud',revenue:1e9,amount:1e8},{name:'Loss business',revenue:2e9,amount:-2e8}],reconciliation:[{name:'Operating income',amount:-1e8}],notice:'EBITA 不能作为 EBITDA'}});
 assert.match(text,/经调整 EBITA/);assert.match(text,/Loss business -?20 -2/);assert.match(text,/尚未完成 SOTP/);assert.doesNotMatch(text,/HKD\s*\/\s*股/);assert.match(text,/2026-03-31/);
});
