const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../app.js'),'utf8');
const context={localStorage:{getItem:()=>''},window:{addEventListener:()=>{}}};
vm.createContext(context); vm.runInContext(source,context);
const render=context.mdToHtml;
test('report table with blank lines, bold text and following conclusion',()=>{
 const html=render('### 致命负债筛查\n\n| 指标 | 数值 | 解读 |\n\n|---|---:|---|\n\n| 净负债 | 661.13 亿元 | **关注现金流** |\n\n| ROE | 22.78% | 盈利水平 |\n\n结论：继续观察');
 assert.equal((html.match(/<th scope/g)||[]).length,3);
 assert.equal((html.match(/<td /g)||[]).length,6);
 assert.match(html,/<strong>关注现金流<\/strong>/);
 assert.match(html,/<\/table><\/div><p>结论：继续观察<\/p>/);
 assert.match(html,/class="align-right">661.13/);
});
test('optional outer pipes, escaped pipes, inline code and alignment',()=>{
 const html=render('项目 | 值\n:---: | ---:\nA\\|B | `x|y`');
 assert.match(html,/align-center">A\|B/);
 assert.match(html,/<code>x\|y<\/code>/);
});
test('plain pipes remain prose; unsafe HTML stays escaped',()=>{
 assert.equal(render('现价 | 行业 | 金融'),'<p>现价 | 行业 | 金融</p>');
 const html=render('|a|b|\n|---|---|\n|<img src=x onerror=alert(1)>|&|');
 assert.ok(!html.includes('<img'));
 assert.match(html,/&lt;img/);
});
test('multiple tables, CRLF and existing formatting',()=>{
 const table='|a|b|\r\n|---|---|\r\n|1|2|';
 const html=render('# 标题\n- 列表\n---\n'+table+'\n\n正文\n\n'+table);
 assert.equal((html.match(/<table /g)||[]).length,2);
 assert.match(html,/<ul><li>列表<\/li><\/ul><hr>/);
});

test('adjacent tables remain separate',()=>{
 const table='|a|b|\n|---|---|\n|1|2|';
 assert.equal((render(table+'\n\n'+table).match(/<table /g)||[]).length,2);
});

test('expert payload includes flat financial data and computed valuation',()=>{
 vm.runInContext('CURRENT={data:{name:"样例公司",code:"600519",sector:"消费",roe:30,fcf:700,pb:5,dividend_yield:2},valuation:{model:"DUAL",scenarios:{p50:100,p10:50,p90:150,margin_of_safety_p50:25}}}',context);
 const stock=context.expertStockContext();
 assert.equal(stock.basic.name,'样例公司');
 assert.equal(stock.financials.roe,30);
 assert.equal(stock.financials.div_yield,2);
 assert.equal(stock.valuation.upside,25);
 assert.equal(stock.valuation.p50,100);
});

test('parameter form keeps years/runs in native units and filters model fields',()=>{
 const html=context.paramForm('dcf',{base_growth_mean:.12,base_growth_std:.05,wacc_mean:.09,wacc_std:.015,terminal_growth_range:[.005,.03],stage1_years:5,runs:10000},'DCF');
 assert.match(html,/id="dcf-stage1_years" value="5"/);
 assert.match(html,/id="dcf-mc_runs" value="10000"/);
 assert.match(html,/id="dcf-base_growth_mean" value="12"/);
 assert.ok(!html.includes('id="dcf-cost_equity_mean"'));
 assert.ok(!html.includes('value="NaN"'));
});

test('unavailable valuation shows actual reason and disables recompute',()=>{
 const nodes={};
 context.document={getElementById:id=>nodes[id]??=( {innerHTML:'',textContent:'',disabled:false})};
 context.renderValuation({data:{currency:'HKD'},valuation:{model:'NONE',selection:{reasons:['缺少有效总发行股数']}}});
 assert.equal(nodes.recomputeBtn.disabled,true);
 assert.equal(nodes.resetParamsBtn.disabled,true);
 assert.equal(nodes.paramModelTag.textContent,'暂无可用模型');
 assert.match(nodes.valSummary.innerHTML,/缺少有效总发行股数/);
 assert.ok(!nodes.valSummary.innerHTML.includes('金融机构'));
});

test('failed data refresh preserves previous valuation',async()=>{
 const nodes={paramModel:{value:'dcf'}};
 context.document={getElementById:id=>nodes[id]??={innerHTML:'',textContent:''},querySelectorAll:()=>[]};
 vm.runInContext('CURRENT={data:{code:"00700"},valuation:{model:"DCF",scenarios:{p50:100}}}',context);
 context.fetch=async()=>({ok:true,json:async()=>({data:{code:'00700'},valuation:{model:'NONE',selection:{reasons:['缺少股数']}}})});
 await context.runRecompute();
 assert.match(nodes.recomputeResult.innerHTML,/已保留上次估值/);
 assert.equal(vm.runInContext('CURRENT.valuation.scenarios.p50',context),100);
});

test('PDF export binds displayed historical report without replacing live analysis',async()=>{
 const nodes={pdfBtn:{textContent:'PDF',disabled:false}};
 context.document={getElementById:id=>nodes[id]??={textContent:'',classList:{add(){},remove(){}}},createElement:()=>({click(){},remove(){}}),body:{appendChild(){}}};
 context.URL={createObjectURL:()=> 'blob:test',revokeObjectURL(){}};
 context.setTimeout=()=>0;
 vm.runInContext('CURRENT={data:{code:"MSFT"},research_report:{version:"original"}};DISPLAYED_REPORT={company:{code:"MSFT"},version:"selected-history"}',context);
 let sent;
 context.fetch=async(path,opts)=>{sent=JSON.parse(opts.body);return {ok:true,blob:async()=>({})};};
 await context.downloadPdf();
 assert.deepEqual(sent,{code:'MSFT',version:'selected-history'});
 assert.equal(vm.runInContext('CURRENT.research_report.version',context),'original');
});

test('late recompute cannot overwrite a different stock',async()=>{
 const nodes={paramModel:{value:'dcf'}};
 context.document={getElementById:id=>nodes[id]??={innerHTML:'',textContent:''},querySelectorAll:()=>[]};
 vm.runInContext('CURRENT={data:{code:"00700"},valuation:{model:"DCF",scenarios:{p50:100}}}',context);
 let resolve;
 context.fetch=()=>new Promise(r=>{resolve=r});
 const pending=context.runRecompute();
 vm.runInContext('CURRENT={data:{code:"601899"},valuation:{model:"DCF",scenarios:{p50:30}}}',context);
 resolve({ok:true,json:async()=>({data:{code:'00700'},valuation:{model:'DCF',scenarios:{p50:200}}})});
 await pending;
 assert.equal(vm.runInContext('CURRENT.data.code',context),'601899');
 assert.equal(vm.runInContext('CURRENT.valuation.scenarios.p50',context),30);
});

test('only the newest analysis response is rendered',async()=>{
 const nodes={codeInput:{value:'00700'},modeSeg:{dataset:{mode:'quick'}},fileInput:{files:[]}};
 context.document={getElementById:id=>nodes[id]??={classList:{add(){},remove(){}},innerHTML:''}};
 context.FormData=class{append(){}};
 const requests=[];
 context.fetch=()=>new Promise(resolve=>requests.push(resolve));
 const rendered=[];
 const original=context.renderResult;
 context.renderResult=r=>rendered.push(r.code);
 try{
  const first=context.analyze();nodes.codeInput.value='601899';const second=context.analyze();
  requests[1]({ok:true,json:async()=>({code:'601899'})});await second;
  requests[0]({ok:true,json:async()=>({code:'00700'})});await first;
  assert.deepEqual(rendered,['601899']);
 }finally{context.renderResult=original;}
});
