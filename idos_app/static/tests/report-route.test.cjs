const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../report-route.js'),'utf8');
function harness(){
 const nodes={},moves=[],mounts=[],urls=[];let analyzeCalls=0;
 const classes=()=>({add(){},remove(){},contains(){return true;}});
 for(const name of ['report','results','pageReport','codeInput','reportSrc'])nodes[name]={classList:classes(),replaceChildren(){},querySelector(){return true;},textContent:''};
 const selection={code:'09992',version:'base-1',section:'report-risk',report:{company:{code:'09992'},version:'base-1'}};
 const window={location:{href:'http://127.0.0.1:8011/analysis?tab=report&code=09992&version=base-1#report-risk'},
  IDOSReportWorkspace:{mount(root,options){mounts.push(options);return {ready:Promise.resolve().then(()=>options.onSelect(selection)),getSelection:()=>selection,destroy(){},open:()=>Promise.resolve()};}}};
 const context={window,URL,document:{getElementById:id=>nodes[id],body:{classList:classes()}},history:{replaceState(...args){urls.push(args[2]);}},
  CURRENT:null,DISPLAYED_REPORT:null,goStep:index=>moves.push(index),analyze:()=>analyzeCalls++};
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
