const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../chat-context.js'),'utf8');
test('chat follows the selected frozen company and never mixes current quote',()=>{
 const context={window:{addEventListener(){}},document:{body:{classList:{contains:()=>true}},getElementById:()=>null},
  CURRENT:{data:{code:'MSFT',name:'当前行情公司',price:999}},DISPLAYED_REPORT:{version:'old-09992',created_at:'2026-09-01',company:{code:'09992',name:'冻结公司',as_of:'2026-08-01'},snapshot:{stock:{code:'09992',price:100}},sections:[]}};
 vm.runInNewContext(source,context);
 const p=context.window.getChatPageContext();assert.equal(p.stock.code,'09992');assert.equal(p.stock.price,100);assert.equal(p.revision,'old-09992');assert.equal(p.surface,'saved_report');assert.equal(p.dirty,true);assert.match(p.error,/冻结历史报告/);
});
test('a report surface without an available frozen version never reuses current quote context',()=>{
 for(const readonly of [true,false]){
  const context={window:{addEventListener(){}},document:{body:{classList:{contains:()=>readonly}},getElementById:()=>({classList:{contains:()=>true}})},CURRENT:{data:{code:'MSFT',name:'另一家公司',price:999}},DISPLAYED_REPORT:null};
  vm.runInNewContext(source,context);assert.equal(context.window.getChatPageContext(),null);
 }
});
