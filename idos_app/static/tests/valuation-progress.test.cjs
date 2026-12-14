const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Element{constructor(tag){this.tag=tag;this.children=[];this.textContent='';}append(...items){this.children.push(...items);}}
function render(row){const context={window:{},document:{createElement:tag=>new Element(tag)}};vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../valuation-progress.js'),'utf8'),context);const host=new Element('div');context.window.IDOSValuationProgress.render(host,row);const text=e=>[e.textContent,...e.children.map(text)].join(' ');return{host,text:text(host)};}
const stage={kind:'enterprise_value_only',value:1e9,currency:'HKD',original_currency:'CNY',ebitda:1e8,multiple:10,notice:'尚未到每股价格',formula:'EBITDA × 倍数'};
test('frozen legacy report values stay unchanged and never imply someone supplied defaults',()=>{
 const legacy={key:'growth',kind:'用户输入假设',value:.08,source:'无外部取值证据'};
 const {text}=render({model:'DCF',evidence:[legacy,{key:'fcff',kind:'live',value:1e8}]});
 assert.match(text,/8%/);assert.match(text,/旧模板默认值/);assert.doesNotMatch(text,/用户输入假设|手填 FCFF/);
 assert.equal(legacy.kind,'用户输入假设');
});
test('chosen peers and their quote dates remain visible',()=>{
 const {text}=render({model:'PE',evidence:[{input_type:'assumption',origin:'peer_median',kind:'所选样本中位数',key:'peer_pe',value:17,as_of:'2025-12-31',members:[{code:'AAA',value:17,quote_time:'2026-03-10'}]}]});
 for(const label of ['所选样本中位数','17 倍','AAA','2026-03-10','2025-12-31'])assert.ok(text.includes(label));
});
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
