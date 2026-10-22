const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.style={};this.textContent='';}
 append(...items){this.children.push(...items);}
 replaceChildren(...items){this.children=items;}
 text(){return this.textContent+' '+this.children.map(x=>x.text()).join(' ');}
}
function setup(){const ctx={window:{},URL,document:{createElement:tag=>new Element(tag)}};vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../historical-view.js'),'utf8'),ctx);return ctx.window.renderDcfHistory;}
test('historical disclosure shows zero as zero and keeps missing values unavailable',()=>{
 const box=new Element('div');setup()(box,{code:'NVDA',operating_history:[{year:'2025',currency:'USD',fcff:0,net_debt:null,shares:1000000,dcf_scenarios:{base:0,stress:null}}],strategy_blockers:['历史股数未对齐']});
 assert.match(box.text(),/中性：0/);assert.match(box.text(),/压力：未取得/);assert.match(box.text(),/历史股数未对齐/);
 assert.doesNotMatch(box.text(),/NaN|undefined/);
});
test('untrusted source URLs cannot become javascript links',()=>{
 const box=new Element('div');setup()(box,{operating_history:[{year:'2025',source:'javascript:alert(1)',fcff_basis:'<script>bad()</script>'}]});
 const flatten=n=>[n,...n.children.flatMap(flatten)];assert.equal(flatten(box).filter(n=>n.tag==='a').length,0);
 assert.ok(flatten(box).some(n=>n.textContent==='<script>bad()</script>'));
});
