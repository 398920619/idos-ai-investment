const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../report-route.js'),'utf8');
function harness(recent=null){
 const nodes={},moves=[],mounts=[],urls=[];let analyzeCalls=0;
 const classes=()=>({add(){},remove(){},contains(){return true;}});
 const element=tag=>({tagName:String(tag||'div').toUpperCase(),children:[],classList:classes(),replaceChildren(...items){this.children=items;},append(...items){this.children.push(...items);},prepend(...items){this.children.unshift(...items);},querySelector(){return true;},textContent:''});
 for(const name of ['report','results','pageReport','codeInput','reportSrc'])nodes[name]=element();
 const selection={code:'09992',version:'base-1',section:'report-risk',report:{company:{code:'09992'},version:'base-1'}};
 const window={location:{href:'http://127.0.0.1:8011/analysis?tab=report&code=09992&version=base-1#report-risk'},
  IDOSReportWorkspace:{mount(root,options){mounts.push(options);return {ready:Promise.resolve().then(()=>options.onSelect(selection)),getSelection:()=>selection,destroy(){},open:()=>Promise.resolve()};}}};
 const context={window,URL,document:{getElementById:id=>nodes[id],createElement:element,body:{classList:classes()}},history:{replaceState(...args){urls.push(args[2]);}},
  CURRENT:recent,DISPLAYED_REPORT:null,goStep:index=>moves.push(index),analyze:()=>analyzeCalls++};
 vm.runInNewContext(source,context);
 return {api:window.IDOSReportRoute,mounts,moves,urls,nodes,get displayedReport(){return context.DISPLAYED_REPORT;},get analyzeCalls(){return analyzeCalls;}};
}
test('exact saved URL retains company, version, supplement and section',()=>{
 const h=harness(),s=h.api.routeSelection('http://127.0.0.1:8011/analysis?tab=report&code=msft&version=old-v&business_version='+'a'.repeat(32)+'#report-risk');
 assert.equal(s.code,'MSFT');assert.equal(s.version,'old-v');assert.equal(s.section,'report-risk');assert.equal(s.businessVersion,'a'.repeat(32));
 assert.equal(h.api.routeSelection('http://127.0.0.1:8011/analysis'),null);
});
test('malformed versions and sections cannot silently open latest',()=>{
 const h=harness();
 for(const q of ['version=v1','code=../MSFT','code=09992&version=../file','business_version=bad','code=09992#%E0%A4%A'])assert.ok(h.api.routeSelection('http://127.0.0.1:8011/analysis?tab=report&'+q).error);
});
test('direct history route opens only reader and never stock analysis or AI',async()=>{
 const h=harness();await h.api.init();
 assert.equal(h.analyzeCalls,0);assert.deepEqual(h.moves,[6]);assert.equal(h.mounts.length,1);
 assert.equal(h.mounts[0].code,'09992');assert.equal(h.mounts[0].version,'base-1');
 assert.equal(h.nodes.codeInput.value,'09992');assert.match(h.urls.at(-1),/version=base-1/);assert.match(h.urls.at(-1),/#report-risk$/);
 assert.equal(h.displayedReport.company.code,'09992');h.mounts[0].onClear();assert.equal(h.displayedReport,null);
});

test('quick unsaved summary never requests its content hash as a saved version and opens history only on explicit action',async()=>{
 const h=harness();await h.api.show({research_report_state:'preview',data:{code:'09992'},research_report:{company:{code:'09992',name:'公司'},version:'unsaved-hash',reader_markdown:'本次快速摘要'}});
 assert.equal(h.mounts.length,0);assert.equal(h.displayedReport,null);assert.match(h.nodes.reportSrc.textContent,/尚未保存/);
 const all=node=>[node,...(node.children||[]).flatMap(all)],nodes=all(h.nodes.report);assert.ok(nodes.some(node=>node.textContent.includes('没有生成并保存完整公司研究')));
 const button=nodes.find(node=>node.tagName==='BUTTON');await button.onclick();
 assert.equal(h.mounts.length,1);assert.equal(h.mounts[0].code,'09992');assert.equal(h.mounts[0].version,undefined);assert.equal(h.analyzeCalls,0);
});

test('saved report state takes precedence over quick wording and keeps exact version binding',async()=>{
 const h=harness();await h.api.show({research_report_state:'saved',research_report:{company:{code:'09992'},version:'saved-quick',reader_markdown:'> 快速财务摘要：历史保存内容'}});
 assert.equal(h.mounts.length,1);assert.equal(h.mounts[0].version,'saved-quick');assert.equal(h.analyzeCalls,0);
});

test('older quick responses without an explicit state are still labelled unsaved and do not open another report',async()=>{
 const h=harness();await h.api.show({research_report:{company:{code:'09992'},version:'unsaved',reader_markdown:'> 快速财务摘要：本次没有生成完整研究。'}});
 assert.equal(h.mounts.length,0);assert.match(h.nodes.reportSrc.textContent,/尚未保存/);assert.equal(h.displayedReport,null);
});


test('report gaps expose company-specific recovery without automatically running AI',async()=>{
 const h=harness();await h.api.show({data:{code:'00700'},research_report_error:'假设已更新'});
 const links=h.nodes.report.children.filter(x=>x.tagName==='A');assert.equal(links.length,2);
 assert.equal(links[0].href,'/analysis?tab=report&code=00700');assert.equal(links[1].href,'/analysis?code=00700&mode=full#analyze');
 assert.equal(h.analyzeCalls,0);assert.equal(h.mounts.length,0);assert.equal(h.displayedReport,null);
});

test('saved report and recent analysis compare context without recomputing or changing saved report',async()=>{
 const current={data:{code:'09992',price:130,currency:'HKD',as_of:'2026-10-26'},valuation:{currency:'HKD',assumptions:{growth:.08}}};
 const before=JSON.stringify(current),h=harness(current);await h.api.init();
 const panel=h.nodes.report.children.find(x=>x.id==='reportContextComparison');
 assert.ok(panel);assert.match(panel.children.map(x=>x.textContent).join(' '),/130 HKD/);
 assert.match(panel.children.map(x=>x.textContent).join(' '),/不使用最新行情或汇率改写/);
 assert.equal(h.displayedReport.company.code,'09992');assert.equal(h.displayedReport.valuation,undefined);
 assert.equal(JSON.stringify(current),before);assert.equal(h.analyzeCalls,0);
 const unrelated=harness({...current,data:{...current.data,code:'AAPL'}});await unrelated.api.init();
 assert.ok(!unrelated.nodes.report.children.some(x=>x.id==='reportContextComparison'));
});
