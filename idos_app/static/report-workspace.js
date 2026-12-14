/* One frozen company-report reader for the analysis page and compatible saved links. */
(function(global){
 'use strict';
 let instanceCount=0;
 const pendingJobs=new Map(),jobListeners=new Set();
 const notifyJobs=()=>{for(const listener of jobListeners)listener();};
 function trackedPost(key,code,label,url,body){
  if(pendingJobs.has(key))return pendingJobs.get(key).promise;
  const job={key,code,label,started:Date.now(),stage:'请求已提交，等待服务端返回；服务端未提供逐阶段进度。',state:'waiting'};
  job.promise=Promise.resolve().then(async()=>{
   try{
    const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    job.stage='已收到响应，正在读取返回结果。';notifyJobs();
    const payload=await response.json();
    if(!response.ok){const error=Error(payload.detail||'操作未完成');error.confirmed=true;throw error;}
    job.state='complete';return payload;
   }catch(error){job.state='failed';job.error=error;if(!error.confirmed)error.message+='；执行结果尚未确认，请先刷新目录核对已保存结果，避免重复提交。';throw error;}
   finally{pendingJobs.delete(key);notifyJobs();}
  });
  job.promise.job=job;pendingJobs.set(key,job);notifyJobs();return job.promise;
 }
 const make=(tag,text)=>{const e=document.createElement(tag);if(text!=null)e.textContent=String(text);return e;};
 const safeLink=(source,label='原始来源')=>{const a=make('a',label);if(/^https?:\/\//i.test(String(source))){a.href=source;a.target='_blank';a.rel='noopener noreferrer';}return a;};
 const markdown=(host,text)=>{if(global.renderChatMarkdown)global.renderChatMarkdown(host,text||'本版本未保存这部分原始记录。');else host.append(make('pre',text||'本版本未保存这部分原始记录。'));};
 const field=(host,label,value)=>{if(value==null||value==='')return;const p=make('p');p.append(make('strong',label+'：'),make('span',value));host.append(p);};
 const brief=(value,limit=120)=>{const s=String(value||'').trim();return s.length<=limit?s:s.slice(0,limit)+'…';};
 function cashReview(data){
  const box=make('section');box.className='rw-cash';box.dataset.rwCash='';
  box.append(make('small','现金流复核  /  补充阅读，不改原报告或估值'),make('h3',data.title+'，'+data.why),
   make('p',data.current+'与上年同期相比，'+data.lead));
  const wrapper=make('div');wrapper.className='rw-cash-table';
  const t=make('table'),head=make('tr');
  for(const label of ['亿元 · 人民币',data.previous,data.current,'变动'])head.append(make('th',label));
  t.append(head);
  for(const r of data.rows){
   const tr=make('tr');tr.append(make('th',r.label),make('td',r.before),make('td',r.now),make('td',(+r.change>0?'+':'')+r.change));t.append(tr);
  }
  wrapper.append(t);box.append(wrapper,make('p',data.basis+data.limit));
  const math=make('details');math.append(make('summary','原始金额与计算依据'),make('p','经营现金净流入减购建支出。按元计算差额和变动，再四舍五入到亿元。'));
  for(const r of data.rows)math.append(make('p',r.label+'（元）　'+r.raw[0]+' → '+r.raw[1]));
  for(const r of data.sources)math.append(safeLink(r.url,r.label),make('span','　'));
  for(const line of data.notes)math.append(make('p',line));
  if(data.document_sha256)math.append(make('small','原始文件 SHA-256 · '+data.document_sha256));
  const drafts=make('details'),buttons=make('div'),text=make('textarea'),status=make('span');
  drafts.append(make('summary','生成与编辑短稿 · 本地生成，不调用 AI'),make('p','只引用表中事实，保留来源与边界。编辑只在当前页保留，切换报告前请复制。'));
  const versions={...data.drafts};let selected;
  const options=[];
  function choose(key){
   if(selected)versions[selected]=text.value;
   selected=key;text.value=versions[key];status.textContent='';
   for(const b of options)b.setAttribute('aria-pressed',String(b.textContent===selected));
  }
  text.setAttribute('aria-label','现金流短稿');text.rows=7;text.oninput=()=>{status.textContent='已编辑，未发布';};
  for(const key of Object.keys(versions)){
   const button=make('button',key);button.type='button';button.onclick=()=>choose(key);
   buttons.append(button);options.push(button);
  }
  const copy=make('button','复制当前稿');copy.type='button';copy.onclick=async()=>{
   const captured=text.value,key=selected;
   try{await navigator.clipboard.writeText(captured);if(selected===key&&text.value===captured)status.textContent='已复制，未发布';}
   catch{if(selected===key){text.select();status.textContent='已选中全文，请手动复制';}}
  };
  choose(Object.keys(versions)[0]);status.setAttribute('role','status');
  drafts.append(buttons,text,copy,status);box.append(math,drafts);return box;
 }
 const strategyNames={S:'优势',W:'劣势',O:'机会',T:'威胁',SO:'优势 × 机会',WO:'劣势 × 机会',ST:'优势 × 威胁',WT:'劣势 × 威胁'};
 const stateNames={available:'已有可审阅观点',needs_materials:'需要补充材料',citation_failed:'引文或出处核对未通过',semantic_rejected:'论点与证据不符',needs_review:'候选等待复核',not_run:'尚未完成此项研究',call_failed:'模型调用失败'};
 const isStrategyTask=report=>report.ai?.task_kind==='strategy_repair'||(!report.ai?.task_kind&&Boolean(report.source_report_version&&report.ai?.strategy_version));
 function strategyReference(item,key,index,report={}){
  const originals=(report.sections||[]).flatMap(s=>s.evidence||[]).filter(e=>e.swot_type===key&&e.claim===item.claim);
  const explicit=item.strategy_ref||(originals.length===1?originals[0].strategy_ref:null);
  return new RegExp('^'+key+'[1-9][0-9]*$').test(String(explicit||''))?explicit:key+(index+1);
 }
 function strategyEntries(view,report){
  const matrix=view?.strategy||{},diagnostics=view?.strategy_diagnostics?.quadrants||report?.strategy_diagnostics?.quadrants||{};
  return Object.keys(strategyNames).map(key=>{
   const items=Array.isArray(matrix[key])?matrix[key]:[],diagnostic=diagnostics[key]||{};
   const progress=view?.strategy_progress?.groups?.[key],count=progress?.usable_count??diagnostic.evidence_count;
   const usable=Number.isInteger(count)?Math.max(0,Math.min(count,items.length)):null;
   const needsRepair=progress?.needs_repair??((usable??items.length)===0);
   const status=progress?.status||(!needsRepair?'available':diagnostic.status==='available'?'needs_review':diagnostic.status||'not_run');
   return {key,title:strategyNames[key],items,status,usable,needsRepair,eligible:progress?.eligible_rows,pending:progress?.candidate_count||0,action:progress?.action,reason:progress?.reason||diagnostic.reason||(needsRepair?'本版本未形成可用于策略的'+key+'证据。':''),evidence_count:usable??items.length};
  });
 }
 function selectionQuery(selection,format,scope='main'){
  if(!selection?.code||!selection?.version)throw Error('请先选择一份已保存的公司报告');
  const query=new URLSearchParams({code:selection.code,version:selection.version,format,scope});
  if(selection.businessVersion)query.set('business_version',selection.businessVersion);
  return query;
 }
 function sectionName(value){return String(value||'').replace(/^#/,'').replace(/[^a-zA-Z0-9_-]/g,'');}
 const template=`
  <div class="rw-intro"><p>同一份保存报告：关键问题、经营模型、SWOT / TOWS、来源与导出。打开历史版本不更新行情，也不调用 AI。</p></div>
  <section class="rw-selector" aria-label="选择已保存的公司研究"><label>已研究的公司<select data-rw="company"><option>正在读取本地目录…</option></select></label><label>报告版本<select data-rw="version" disabled></select></label><button data-rw="reload" type="button">刷新目录</button></section>
  <div class="rw-version-choices" data-rw="version-choices"></div>
  <p class="rw-status" data-rw="status" role="status" aria-live="polite"></p>
  <section class="rw-wait" data-rw="wait" hidden aria-label="当前请求状态"><h3 data-rw="wait-title"></h3><p data-rw="wait-stage"></p><p data-rw="wait-elapsed" role="status" aria-live="polite"></p><div data-rw="wait-choices" hidden><p>等待时间较长。可以继续等待，也可以离开等待继续阅读；离开不会取消服务端任务，请勿重复提交。</p><button data-rw="wait-continue" type="button">继续等待</button><button data-rw="wait-leave" type="button">离开等待，继续阅读</button></div></section>
  <section class="rw-empty" data-rw="empty" hidden><h3>当前没有可读取的保存报告</h3><p>可以先在公司分析中生成研究；已有报告请选择公司及版本。不会自动生成或切换到其他公司。</p><p><button data-rw="standalone-business" type="button">独立打开经营模型 / UE 计算器（不调用 AI）</button></p><details data-rw="standaloneBusinessWorkspace" hidden></details></section>
  <div data-rw="workspace" hidden>
   <section class="rw-overview"><h2 data-rw="report-title"></h2><p class="rw-muted" data-rw="identity"></p><p class="rw-notice" data-rw="notice"></p><div class="rw-readiness" data-rw="readiness"></div><details class="rw-meta"><summary>完整日期、币种依据与版本标识</summary><p data-rw="identity-detail"></p><p class="rw-muted" data-rw="method"></p></details>
    <div class="rw-basis" data-rw="basis"></div>
    <details class="rw-downloads"><summary>下载与分享这份保存报告</summary>
    <div class="rw-export"><label>导出范围<select data-rw="export-scope"><option value="main">主报告 · 八个关键问题</option><option value="full">完整报告 · 含核验附录</option></select></label><button data-rw-format="html" type="button">下载 HTML</button><button data-rw-format="pdf" type="button">下载 PDF</button><button data-rw-format="docx" type="button">下载 Word</button></div>
    <p class="rw-muted">Word 可以编辑；正式分享前请检查表格与分页。</p></details>
    <details><summary>研究审阅条件与执行状态</summary><div data-rw="gate"></div><div data-rw="stages"></div></details><div data-rw="resume"></div><details class="rw-material-tools" data-rw-section="materials"><summary>补充公开资料与采集状态</summary><div data-rw="materials"></div></details>
   </section>
   <details class="rw-comparison"><summary>与其他保存版本比较（不调用 AI）</summary><label>对照报告版本<select data-rw="compare-baseline"></select></label><button data-rw="compare-run" type="button">比较两个保存版本</button><p data-rw="comparison-status" role="status"></p><div data-rw="comparison-output"></div></details>
   <section class="rw-panorama" data-rw="panorama" data-rw-section="industry" hidden></section>
   <section class="rw-focus" data-rw="focus" aria-label="三个决定性问题"></section>
   <details data-rw="businessWorkspace" data-rw-section="businessWorkspace" hidden></details>
   <nav class="rw-contents" data-rw="contents" aria-label="公司报告目录"></nav>
   <article class="rw-chapters" data-rw="chapters"></article>
   <section class="rw-strategy" data-rw="strategy-section" data-rw-section="strategy"><h2>SWOT / TOWS · 论点与行动条件</h2><p>先看四类判断，再点开策略，核对它引用的前提与失效条件。</p><div class="rw-strategy-overview" data-rw="strategy-overview"></div><div class="rw-strategy-grid" data-rw="strategy"></div><details><summary>补全未完成策略（调用 AI）</summary><div data-rw="strategy-repair"></div></details><details><summary>策略候选的审核与退回记录</summary><div data-rw="strategy-audit"></div></details></section>
   <section class="rw-appendix" data-rw-section="appendix"><h2>来源与核验附录</h2><details><summary>来源目录与全文提取状态</summary><div data-rw="sources"></div></details><details><summary>原始计算与证据记录</summary><div class="rw-markdown" data-rw="audit"></div></details><p class="rw-muted" data-rw="view-identity"></p></section>
  </div>`;

 function argument(item){
  const card=make('div');card.className='rw-argument';const tag=make('span',item.classification||'研究观点');tag.className='rw-tag';card.append(tag,make('h3',item.claim));
  if(item.context_note)card.append(make('p','本版补充说明：'+item.context_note));
  if(item.evidence_refs?.length)field(card,'独立引文编号',item.evidence_refs.join('、')+'；见本节多来源证据目录');
  if(item.mechanism)field(card,'传导要点',item.mechanism);
  if(item.alternative){const p=make('div');p.className='rw-counterpoint';field(p,item.counterargument_kind==='sourced_observation'?'反方观察（须核对其独立出处）':'替代解释（待验证）',String(item.alternative).replace(/^待验证解释[:：]\s*/,''));card.append(p);}
  if(item.indicator||item.falsifier)field(card,'下一观察',item.indicator||item.falsifier);
  const why=make('details');why.className='rw-reasoning';why.append(make('summary','为什么成立／什么会推翻'));
  for(const [label,key] of [['分析与传导','mechanism'],['对经营或估值的影响','impact'],['反对意见或替代解释','alternative'],['改变判断的条件','falsifier'],['跟踪指标','indicator']])field(why,label,item[key]);
  if(why.children.length===1)why.append(make('p','本版本未保存完整机制与反证，需要补充研究。'));card.append(why);
  const source=make('p');source.className='rw-muted';source.append(make('span','依据：'));const parts=item.source_parts||[{text:item.source||'未记录'}];
  for(const [index,part] of parts.entries()){if(index)source.append(make('span',' · '));source.append(part.url?safeLink(part.url,part.text):make('span',part.text));}
  source.append(make('span',' · 资料日期（原记录）：'+(item.period||'未记录')));card.append(source);
  for(const detail of item.source_details||[]){const box=make('div');box.className='rw-provenance';
   box.append(make('strong',(detail.provider||'机构未记录')+' · '+(detail.title||'原始材料')));
   field(box,'发布日',detail.published_at||'未核验');field(box,'数据／预测期间',detail.observation_period||'未单独记录，须核对原文，不能把发布日期当作财务期间');
   if(detail.freshness_label)field(box,'研究时效',detail.freshness_label);
   if(detail.measurement_scope)field(box,'原文口径',detail.measurement_scope);
   const pages=(detail.pages||[]).filter(n=>Number.isInteger(n)&&n>0);field(box,'PDF页码',pages.length?pages.join('、'):'未定位；网页来源请核对正文位置');
   if(detail.printed_pages?.length)field(box,'印刷页码',detail.printed_pages.join('、'));
   if(detail.url)box.append(safeLink(pages.length?detail.url.replace(/#.*$/,'')+'#page='+pages[0]:detail.url,'打开原文与所在页'));
   if(detail.content_hash){const digest=make('details');digest.append(make('summary','文件指纹与读取范围'),make('p','SHA-256：'+detail.content_hash),make('p','文字提取 '+(detail.pages_parsed??'未记录')+' / '+(detail.pages_total??'未记录')+' 页；可提取不等于逐页人工审阅。'));box.append(digest);}card.append(box);
  }
  if(item.observation){const d=make('details');d.open=Boolean(item.show_original);d.append(make('summary','原文摘录与定位'),make('blockquote',item.observation));if(item.page_anchors&&typeof item.page_anchors==='object'&&Object.keys(item.page_anchors).length)d.append(make('p','原页定位：'+JSON.stringify(item.page_anchors)));d.append(make('p','摘录可定位不代表研究推论已经验证。'));card.append(d);}
  for(const quote of item.additional_quotes||[]){const d=make('details');d.append(make('summary','补充原文 · PDF第'+quote.page+'页（独立摘录）'),make('blockquote',quote.quote));card.append(d);}
  if(item.strategy_refs?.length)field(card,'交叉依据',item.strategy_refs.join(' × '));return card;
 }
 function models(host,valuation={}){
  global.IDOSResearchReview?.render(host,valuation);global.IDOSResearchReview?.summary(host,valuation);global.IDOSResearchReview?.sensitivity(host,valuation);
  const labels={growth:['预测期增长率','%'],years:['预测年数','年'],wacc:['加权资本成本','%'],terminal_growth:['永续增长率','%'],cost_equity:['股权资本成本','%'],peer_pe:['参考市盈率','倍'],target_peg:['参考 PEG',''],earnings_growth:['盈利增长率','%'],peer_ps:['参考市销率','倍'],peer_pb:['参考市净率','倍'],sustainable_roe:['可持续 ROE','%'],peer_ev_ebitda:['参考 EV/EBITDA','倍']};
  const keys={DCF:['growth','years','wacc','terminal_growth'],DDM:['growth','years','cost_equity','terminal_growth'],PE:['peer_pe'],PEG:['target_peg','earnings_growth'],PS:['peer_ps'],PB:['peer_pb'],'PB-ROE':['sustainable_roe','cost_equity','terminal_growth'],'EV/EBITDA':['peer_ev_ebitda']};
  const value=(v,u)=>typeof v==='number'?(u==='比例'||u==='%'?(global.IDOSDisplay?.percent(v)??(v*100).toLocaleString('zh-CN',{maximumFractionDigits:2})+'%'):(global.IDOSDisplay?.number(v)??v.toLocaleString('zh-CN',{maximumFractionDigits:2}))+' '+(u||'')):String(v)+' '+(u||'');
  const details=make('details');details.className='rw-model-details';details.append(make('summary','逐模型：条件估值、隐含预期与固定假设'));
  for(const row of valuation.models||[]){const card=make('section');card.className='rw-model';card.append(make('h3',row.model));field(card,'条件估值',row.value!=null?value(row.value,row.currency||valuation.currency)+'/股':row.reason||'未能计算');field(card,'适用性',row.suitability_reason||row.role||row.basis||'须核对业务与参数条件');const reverse=row.reverse_valuation||{};field(card,'股价隐含条件',reverse.explanation||reverse.note);if(reverse.label&&reverse.value!=null)field(card,reverse.label,value(reverse.value,reverse.unit));field(card,'求解状态',({solved:'已代回同一正向模型核对',missing:'条件不足',no_root:'给定区间无有效解',out_of_domain:'超出适用域',not_supported:'尚未实现'})[reverse.status]||'历史记录未标注');if(reverse.forward_price!=null)field(card,'代回核对',value(reverse.forward_price,row.currency||valuation.currency)+'/股，目标 '+value(reverse.target_price,row.currency||valuation.currency)+'/股；相对误差 '+value(reverse.relative_error,'比例'));const fixed=reverse.fixed_assumptions||row.assumptions||{},d=make('details');d.append(make('summary','固定假设与适用条件'));for(const key of keys[row.model]||[]){if(fixed[key]!=null){const [label,unit]=labels[key]||[key,''];field(d,label,value(fixed[key],unit));}}field(d,'财务期间',reverse.financial_period);field(d,'数据时点',reverse.observed_at);field(d,'说明',reverse.note||'参数是研究假设，参考倍数不自动等于行业平均。');card.append(d);global.IDOSValuationProgress?.render(card,row);details.append(card);}
  host.append(details);
  if(!valuation.models?.length)host.append(make('p','本版本没有保存模型结果，不能补造估值。'));
 }

 function mount(container,options={}){
  if(!container)throw Error('缺少公司报告容器');
  container.classList.add('idos-report-workspace');container.innerHTML=template;
  const id='idos-rw-'+(++instanceCount),$=key=>container.querySelector('[data-rw="'+key+'"]');
  let companies=[],selected=null,sequence=0,catalogSequence=0,comparisonRevision=0,destroyed=false,section=sectionName(options.section),businessVersion=options.businessVersion||null;
  const chartControllers=[];
  const clearCharts=()=>{for(const chart of chartControllers.splice(0))chart.destroy?.();};
  const status=text=>{$('status').textContent=text;};
  let waitTimer=null,watchedJob=null,detachedJob=null,waitReminder=0;
  const stopWait=()=>{if(waitTimer!==null&&typeof clearInterval==='function')clearInterval(waitTimer);waitTimer=null;};
  const clearSelection=()=>{selected=null;businessVersion=null;clearCharts();stopWait();watchedJob=null;$('wait').hidden=true;options.onClear?.();};
  const current=request=>!destroyed&&request===sequence;
  const notify=()=>{if(selected)options.onSelect?.({...getSelection(),report:selected.report,view:selected.view});};
  const getSelection=()=>selected?{code:selected.view.company.code,version:selected.view.report_version,businessVersion,section}:null;
  function updateWait(){
   if(!watchedJob||destroyed||detachedJob===watchedJob)return;
   const seconds=Math.max(0,Math.floor((Date.now()-watchedJob.started)/1000));
   $('wait-title').textContent=watchedJob.label+' · '+watchedJob.code;
   $('wait-stage').textContent=watchedJob.stage;
   $('wait-elapsed').textContent='已等待 '+(seconds<60?seconds+' 秒':Math.floor(seconds/60)+' 分 '+seconds%60+' 秒')+'；完成时间取决于资料来源和服务响应。';
   $('wait-choices').hidden=seconds<30||Date.now()<waitReminder;
  }
  function syncJobs(){
   if(destroyed)return;
   const code=selected?.view.company.code,job=[...pendingJobs.values()].find(item=>item.code===code);
   container.querySelectorAll('[data-rw-operation]').forEach(button=>button.disabled=Boolean(job));
   if(job===watchedJob){updateWait();return;}
   const previous=watchedJob;stopWait();watchedJob=job||null;
   $('wait').hidden=!job||detachedJob===job;
   if(job&&detachedJob!==job){waitReminder=0;updateWait();if(typeof setInterval==='function')waitTimer=setInterval(updateWait,1000);}
   if(previous&&!job&&previous.code===code){status(previous.state==='complete'?'操作已返回，可刷新目录查看保存结果。':'操作未完成：'+(previous.error?.message||'请检查服务状态。'));}
  }
  jobListeners.add(syncJobs);
  $('wait-continue').onclick=()=>{waitReminder=Date.now()+30000;updateWait();};
  $('wait-leave').onclick=()=>{detachedJob=watchedJob;stopWait();$('wait').hidden=true;status('已离开等待，可以继续阅读。服务端任务没有取消；完成后可刷新目录查看结果，请勿重复提交。');};
  const business=global.IDOSBusinessWorkspace?.mount($('businessWorkspace'),{exportScope:()=>$('export-scope').value,onSelect:value=>{businessVersion=value;notify();}});
  let standaloneBusiness=null;
  const standaloneBtn=$('standalone-business'),standaloneHost=$('standaloneBusinessWorkspace');
  if(standaloneBtn&&standaloneHost){
   standaloneBtn.onclick=async()=>{
    standaloneHost.hidden=false;standaloneHost.open=true;
    if(!standaloneBusiness&&global.IDOSBusinessWorkspace){
     standaloneBusiness=global.IDOSBusinessWorkspace.mount(standaloneHost,{exportScope:()=>'main'});
    }
    if(standaloneBusiness)await standaloneBusiness.load('','');
   };
  }
  function navigate(value,scroll=true){
   section=sectionName(value);let target=container.querySelector('[data-rw-section="'+section+'"]');
   if(section==='report-swot'||section==='report-tows'||section==='appendix')target=section==='appendix'?container.querySelector('[data-rw-section="appendix"]'):$('strategy-section');
   if(target?.tagName==='DETAILS')target.open=true;
   if(scroll&&target)target.scrollIntoView({block:'start',behavior:'smooth'});notify();return Boolean(target);
  }
  function directoryLink(label,target){const link=make('a',label);link.href='#'+target;link.onclick=event=>{event.preventDefault();navigate(target);};return link;}
  function prepareComparison(view){
   comparisonRevision++;
   const list=$('compare-baseline'),out=$('comparison-output'),button=$('compare-run');
   list.replaceChildren();out.replaceChildren();$('comparison-status').textContent='只读比较保存文本，不更新数据，不调用 AI。';
   const rows=(companies.find(c=>c.code===view.company.code)?.versions||[]),index=rows.findIndex(r=>r.version===view.report_version);
   for(const row of rows.filter(r=>r.version!==view.report_version)){const option=make('option',(row.created_at_display||row.created_at||'日期未记录')+' · '+row.version.slice(0,10));option.value=row.version;list.append(option);}
   const preferred=rows[index+1]||rows[index-1];if(preferred)list.value=preferred.version;
   button.disabled=!list.children.length;list.disabled=button.disabled;
   if(button.disabled)$('comparison-status').textContent='本公司只有一个保存版本，暂不能比较。';
  }
  $('compare-baseline').onchange=()=>{comparisonRevision++;$('comparison-output').replaceChildren();$('comparison-status').textContent='对照版本已改变，请重新比较；旧比较结果已清除。';$('compare-run').disabled=false;};
  $('compare-run').onclick=async()=>{
   const button=$('compare-run');if(!selected||button.disabled)return;
   const request=sequence,revision=++comparisonRevision,code=selected.view.company.code,version=selected.view.report_version,baseline=$('compare-baseline').value;
   const active=()=>current(request)&&revision===comparisonRevision;
   button.disabled=true;$('comparison-output').replaceChildren();$('comparison-status').textContent='正在读取两个明确的保存版本…';
   try{
    const query=new URLSearchParams({code,version,baseline}),response=await fetch('/api/report-center/compare?'+query,{cache:'no-store'}),data=await response.json();
    if(!active())return;if(!response.ok)throw Error(data.detail||'比较未完成');
    if(data.code!==code||data.current?.version!==version||data.baseline?.version!==baseline)throw Error('比较返回的公司或版本不匹配，未应用');
    const out=$('comparison-output');out.append(make('p','当前 '+version.slice(0,10)+'（'+data.current_covered+'/8 类） 对照 '+baseline.slice(0,10)+'（'+data.baseline_covered+'/8 类）'),make('p',data.note));
    if(data.current_usable!=null||data.baseline_usable!=null)out.append(make('p','具备可引用前提或可审阅策略的栏目 · 当前 '+(data.current_usable==null?'未记录':data.current_usable+'/8')+' · 对照 '+(data.baseline_usable==null?'未记录':data.baseline_usable+'/8')));
    for(const row of data.basis||[])field(out,row.label,({same:'相同',different:'不同，不能直接归因为研究改善',unknown:'资料未记录，无法判断'})[row.status]+' · 当前 '+(row.current??'见保存底稿')+' / 对照 '+(row.baseline??'见保存底稿'));
    const table=make('table'),head=make('tr');for(const text of ['类别','对照条数','当前条数','措辞新增','当前不再列出'])head.append(make('th',text));table.append(head);
    for(const row of data.strategy||[]){const tr=make('tr');for(const text of [row.key,row.baseline_count,row.current_count,row.added.length,row.not_listed.length])tr.append(make('td',text));table.append(tr);
     if(row.added.length||row.not_listed.length){const detail=make('details');detail.append(make('summary',row.key+' · 查看措辞变化与不再列出的观点'));for(const claim of row.added)detail.append(make('p','当前新增措辞：'+claim));for(const claim of row.not_listed)detail.append(make('p','当前不再列出：'+claim));out.append(detail);}}
    const wrap=make('div');wrap.className='rw-comparison-table';wrap.append(table);out.prepend(wrap);
    const lost=(data.strategy||[]).filter(r=>r.baseline_count>0&&r.current_count===0).map(r=>r.key);
    if(lost.length)out.prepend(make('strong','注意：当前版本不再列出 '+lost.join('、')+' 类论点；最新不等于最好，请核对退回记录与数据时点。'));
    const link=make('a','单独打开对照保存报告');link.href='/analysis?'+new URLSearchParams({tab:'report',code,version:baseline});link.target='_blank';link.rel='noopener noreferrer';out.append(link);
    $('comparison-status').textContent='比较已完成；当前报告、计算与导出选择均未改变。';
   }catch(error){if(active())$('comparison-status').textContent='比较未完成：'+error.message;}
   finally{if(active())button.disabled=false;}
  };
  function renderMaterials(report,view){
   const host=$('materials');host.replaceChildren();const button=make('button','补充公开研究资料（不调用 AI）');button.type='button';button.dataset.rwOperation='materials';
   const message=make('p','按需收集当前公司的公开材料并保存。不会修改当前历史报告；随后补全 SWOT / TOWS 时，可使用本公司新增的可提取正文。仅目录或读取失败的材料不能当作已读证据。'),out=make('div');host.append(button,message,out);
   renderSourceTools(host,report);
   const review=make('section');review.className='rw-source-tools';
   const check=make('button','检查公告与待复核论点');check.type='button';
   const reviewResults=make('div');reviewResults.setAttribute('aria-live','polite');
   const researchSources=(view.sources||[]).filter(item=>item.freshness_label);
   const ages=make('details');ages.append(make('summary','研报日期、数据期间与时效（'+researchSources.length+'项）'));
   for(const source of researchSources){
    const line=make('p');line.append(safeLink(source.url,source.title||'研报原文'),
      make('span',' · '+(source.published_at||'发布日期未记录')+' · '+source.freshness_label+' · '+(source.observation_period||'原数据期间需核对')));
    ages.append(line);
   }
   if(!researchSources.length)ages.append(make('p','本保存版本没有可列出的券商原文。'));
   review.append(make('h3','研究资料时效与公告复核'),
     make('p','报告资料截止 '+(view.research_cutoff||'未记录')+'。当前研究优先采用近180天的研报，181–365天作为补充。更早资料保留为历史对照。'),
     ages,check,reviewResults);host.append(review);
   check.onclick=async()=>{
    if(check.disabled)return;
    const request=sequence;
    check.disabled=true;reviewResults.replaceChildren(make('p','正在读取公司披露目录…'));
    try{
     const response=await fetch('/api/report-center/source-review?'+new URLSearchParams({code:view.company.code,version:view.report_version}));
     const result=await response.json();
     if(!response.ok)throw Error(result.detail||'本次未完成');
     if(!current(request))return;
     reviewResults.replaceChildren(make('p',result.status+' · 报告基准 '+result.cutoff));
     if(!result.reviews.length)reviewResults.append(make('p','在本次目录覆盖内未定位到待复核项。'));
     for(const item of result.reviews){
      const disclosure=make('details');disclosure.open=item.category!=='资本配置';
      disclosure.append(make('summary',item.published_at+' · '+item.category+' · '+item.title),
        safeLink(item.source,'公告原文'));
      for(const target of item.affected){
       disclosure.append(make('h4',target.chapter));
       for(const claim of target.claims)disclosure.append(make('p','待复核 · '+claim));
      }
      reviewResults.append(disclosure);
     }
    }catch(error){if(current(request))reviewResults.replaceChildren(make('p','公告检查未完成 · '+error.message));}
    finally{if(current(request))check.disabled=false;}
   };
   function coverage(result){
    out.replaceChildren();const info=result.source_coverage;
    if(!info){out.append(make('p','接口未提供资料覆盖状态，请查看采集记录。'));return;}
    const items=info.items||[],readable=items.filter(x=>x.status==='已提取部分正文').length,news=items.filter(x=>x.status==='新闻接口摘录，非研报正文').length;out.append(make('p','资料记录 '+items.length+' 项 · 部分正文 '+readable+' 项 · 新闻摘录 '+news+' 项 · 目录或其他状态 '+(items.length-readable-news)+' 项 · 未完成 '+(info.failures?.length||0)+' 项'+(result.collected_at?' · 采集 '+result.collected_at:'')));
    if(info.note)out.append(make('p',info.note));
    if(global.renderEvidenceCards){for(const failure of (info.failures||[]).slice(0,3))out.append(make('p','未完成：'+(failure.source||'来源未记录')+' · '+(failure.reason||'未提供失败原因')));global.renderEvidenceCards(out,result);}
    else {for(const row of items){const p=make('p',(row.provider||'来源机构待核对')+' · '+(row.published_at||'日期未记录')+' · '+(row.title||'材料')+'：'+(row.status||'状态未记录'));if(row.source)p.append(safeLink(row.source,' 查看出处'));out.append(p);}for(const failure of info.failures||[])out.append(make('p','未完成：'+(failure.source||'来源未记录')+' · '+(failure.reason||'未提供失败原因')));}
   }
   if(report.source_coverage){const previous=make('details');previous.append(make('summary','当前保存版本的资料覆盖'));const box=make('div');if(global.renderEvidenceCards)global.renderEvidenceCards(box,{source_coverage:report.source_coverage});else box.append(make('p',report.source_coverage.note||'来源状态见报告附录'));previous.append(box);host.append(previous);}
   button.onclick=async()=>{if(!selected||button.disabled)return;const request=sequence,code=selected.view.company.code;out.replaceChildren(make('p','正在采集 '+code+' 的公开材料，不调用 AI；来源网站响应可能较慢…'));try{const result=await trackedPost('materials:'+code,code,'采集公开材料','/api/research/free-materials',{code});if(!current(request))return;if(String(result.code).toUpperCase()!==String(code).toUpperCase())throw Error('采集结果的公司不匹配，未应用');coverage(result);out.prepend(make('p','已保存本公司补充材料，当前历史报告没有改写。请根据读取状态决定是否补全策略；目录数量不等于有效证据数量。'));}catch(error){if(current(request))out.replaceChildren(make('p','采集未完成：'+error.message));}};
  }
  function renderSourceTools(host,report){
   const supported=report.company?.code==='09992',tools=make('section');tools.className='rw-source-tools';tools.append(make('h3','原文深度研究与来源渠道'));
   const check=make('button','检查公开研报渠道（不调用 AI）'),enrich=make('button','补充已核对原文并保存新研究版本'),result=make('div');check.type=enrich.type='button';check.disabled=!supported;
   const currency=report.snapshot?.stock?.financial_currency;enrich.disabled=!(supported&&report.company?.report_date==='2025-12-31'&&currency==='CNY');
   tools.append(make('p','渠道检查将实际读取公开PDF并比对已核对指纹。原文补充当前试点泡泡玛特2025财年；基于已保存全文，并补充预先核对且不晚于基础快照时点的指定官方公告；逐页复核，不更新财务输入。旧版、行情和估值保留，不调用AI。'),check,enrich,result);host.append(tools);
   if(report.source_enrichment)tools.append(make('p','本版已补充 '+report.source_enrichment.observations+' 条原文观察；基础版本 '+report.source_enrichment.base_version+'。'+report.source_enrichment.note));
   check.onclick=async()=>{if(!selected||check.disabled)return;const request=sequence,selection=getSelection();check.disabled=true;result.replaceChildren(make('p','正在检查公开研报原文，保留逐个来源的失败原因…'));
    try{const info=await trackedPost('source-check:'+selection.code+':'+selection.version,selection.code,'核验公开研报渠道','/api/report-center/source-check',{code:selection.code,version:selection.version});if(!current(request))return;if(info.code!==selection.code)throw Error('渠道检查返回公司不一致');result.replaceChildren(make('p',info.note));
     const names={verified_file:'网络全文与指纹一致',changed:'文件变化，需重新核验',not_pdf:'未返回PDF',unavailable:'本次网络不可用'};
     for(const item of info.items||[]){const row=make('section');row.append(make('strong',(item.provider||'机构未知')+' · '+(names[item.status]||item.status)),make('p',(item.published_at||'日期未记录')+' · '+item.title),make('p',item.reason),make('p','检查时间 '+item.checked_at+'；历史已存 '+(item.cached_pages??'无')+' 页，不能当作本次网络成功。'),safeLink(item.url,'原文'));result.append(row);}
    }catch(error){if(current(request))result.replaceChildren(make('p','检查未完成：'+error.message));}finally{if(current(request))check.disabled=false;}};
   enrich.onclick=async()=>{if(!selected||enrich.disabled)return;const request=sequence,selection=getSelection();enrich.disabled=true;result.replaceChildren(make('p','正在逐页复核原文，保存独立研究版本；不重算估值…'));
    try{const info=await trackedPost('source-depth:'+selection.code+':'+selection.version,selection.code,'补充原文研究','/api/report-center/source-depth',{code:selection.code,version:selection.version});if(!current(request))return;if(info.report?.company?.code!==selection.code||!info.report?.version)throw Error('补充结果的公司或版本无效，未切换');await refresh({code:selection.code,version:info.report.version});}
    catch(error){if(current(request))result.replaceChildren(make('p','原文补充未完成：'+error.message));}finally{if(current(request))enrich.disabled=false;}};
  }
  function showMarginLead(card,lead){
   const section=make('section');section.className='rw-margin-lead';
   section.append(make('strong','分产品毛利率复算线索 · 未计入 W'));
   const table=make('table'),head=make('tr');
   for(const name of ['产品','毛利率','同比（百分点）'])head.append(make('th',name));
   table.append(head);
   for(const row of lead.rows){
    const line=make('tr');
    line.append(make('td',row.product),make('td',row.margin.toFixed(2)+'%'),make('td',(row.change_pp>0?'+':'')+row.change_pp.toFixed(2)));
    table.append(line);
   }
   const original=make('details');
   original.append(make('summary','查看计算口径和表格原文'),make('p',lead.note),make('p',lead.quote));
   section.append(table,safeLink(lead.url.replace(/#.*$/,'')+'#page='+lead.page,lead.title+' · PDF 第 '+lead.page+' 页'),original);
   card.append(section);
  }
  function renderStrategy(view,report){
   $('strategy').replaceChildren();const entries=strategyEntries(view,report);
   if(view.strategy_synthesis||(view.company.code==='09992'&&view.company.report_date==='2025-12-31'&&view.context?.financial_currency==='CNY')){
    const synthesis=make('section');synthesis.className='rw-synthesis';synthesis.dataset.rwSynthesis='';$('strategy').append(synthesis);renderSynthesis(synthesis,view,report);
   }
   const overview=$('strategy-overview');overview.replaceChildren();const refs=new Map();
   for(const group of entries){
    const card=make('section');card.className='rw-strategy-card';card.dataset.strategyKind=group.key.length===1?'swot':'tows';card.id=id+'-strategy-'+group.key;
    const counts='展示 '+group.items.length+' 条 · '+(group.usable==null?'旧版未记录审核数':(group.key.length===1?'可引用前提 ':'可审阅策略 ')+group.usable+' 条')+(group.pending?' · 另有 '+group.pending+' 条待核候选':'');
    card.append(make('h3',group.key+' · '+group.title),make('p',counts),make('p',stateNames[group.status]||group.status));
    const jump=make('button',group.key+' · '+(group.usable==null?group.items.length+'条':'可用 '+group.usable));jump.type='button';jump.setAttribute('aria-label',group.key+' '+counts);jump.onclick=()=>card.scrollIntoView({block:'start',behavior:'smooth'});overview.append(jump);
    if(group.needsRepair&&group.reason){card.append(make('p',brief(group.reason,130)));if(group.reason.length>130){const more=make('details');more.append(make('summary','查看完整缺口或退回原因'),make('p',group.reason));card.append(more);}}
    if(group.needsRepair&&group.action)card.append(make('p',group.action));
    if(group.key==='W'&&view.strategy_margin_lead?.rows?.length)showMarginLead(card,view.strategy_margin_lead);
    if(group.items.length&&group.key.length===1){
     const list=make('ul');list.className='rw-swot-points';group.items.slice(0,2).forEach((item,index)=>{const li=make('li');li.append(make('strong',strategyReference(item,group.key,index,report)+' '),make('span',(group.eligible&&!group.eligible.includes(index+1)?'仅供阅读 · ':'')+brief(item.claim,140)));list.append(li);});card.append(list);
     const more=make('details');more.append(make('summary','查看 '+group.items.length+' 条完整论证与证据'));
     group.items.forEach((item,index)=>{const node=argument(item),ref=strategyReference(item,group.key,index,report);node.id=id+'-claim-'+ref;refs.set(ref,{node,details:more});more.append(node);});card.append(more);
    }else{
     for(const [index,item] of group.items.entries()){const action=make('details');action.className='rw-tows-action';action.append(make('summary',(group.eligible&&!group.eligible.includes(index+1)?'仅供阅读 · ':'')+brief(item.claim,130)));const links=make('div');links.className='rw-cross-links';links.append(make('span','引用前提：'));
      for(const ref of item.strategy_refs||[]){const button=make('button',ref);button.type='button';const target=refs.get(ref);button.disabled=!target;button.setAttribute('aria-label',target?'查看 '+ref+' 的原始论证':'未找到 '+ref+' 前提');button.onclick=()=>{if(!target)return;target.details.open=true;target.node.scrollIntoView({block:'start',behavior:'smooth'});};links.append(button);}
      if(!item.strategy_refs?.length)links.append(make('span','本版本未保存交叉引用，关联仍待核对'));action.append(links,argument(item));card.append(action);
     }
    }
    $('strategy').append(card);
   }
   if(view.legacy_strategy){const legacy=make('details');legacy.append(make('summary','旧版策略原文（未标注结构化审核结果）'));const body=make('div');markdown(body,view.legacy_strategy);legacy.append(body);$('strategy').append(legacy);}
   const repair=$('strategy-repair');repair.replaceChildren();const missing=entries.filter(x=>x.needsRepair);
   const checks=make('fieldset');checks.className='rw-repair-fields';checks.append(make('legend','本次补全范围'));
   const refusedPairs=missing.filter(x=>x.key.length===2&&x.status==='semantic_rejected').map(x=>x.key);
   const planned=view.strategy_progress?.repair_quadrants;
   const inputs=[];for(const key of ['S','W','O','T']){const label=make('label'),input=make('input');input.type='checkbox';input.value=key;input.checked=planned?planned.includes(key):missing.some(x=>x.key===key)||refusedPairs.some(pair=>pair.includes(key));label.append(input,make('span',key+' '+strategyNames[key]));checks.append(label);inputs.push(input);}
   const resumeId=isStrategyTask(report)&&(report.ai?.can_resume||report.strategy_diagnostics?.can_resume)?report.ai?.research_run_id:null;
   const mode=make('select');mode.dataset.rwStrategyMode='';for(const [value,label] of [['continue','继续上次策略任务'],['new','按所选范围新建策略任务']]){const option=make('option',label);option.value=value;mode.append(option);}mode.value=resumeId?'continue':'new';
   const button=make('button');button.type='button';button.dataset.rwStrategyAction='';button.dataset.rwOperation='strategy';const explanation=make('p');
   const updateMode=()=>{const continuing=Boolean(resumeId&&mode.value==='continue');checks.hidden=continuing;checks.disabled=continuing;button.textContent=continuing?'继续上次策略任务（调用 AI）':resumeId?'新建策略任务（调用 AI）':'补全 SWOT / TOWS（调用 AI）';explanation.textContent=continuing?'继续原任务冻结的资料与范围，复用已完成步骤；如需改变范围，请选择新建策略任务。':'默认选择缺失的 SWOT 类别及被退回策略所需的前提，结合退回原因补证；已有观点保留。不勾选时只按已有观点补充 TOWS。';};mode.onchange=updateMode;updateMode();
   repair.append(make('p','仅使用已保存资料补全策略，每次执行最多 5 次 AI 请求；结果保存成新候选，原版本保留。缺乏材料或核验失败会具体列明原因。'));if(resumeId){const label=make('label','执行方式');label.append(mode);repair.append(label);}repair.append(checks,explanation,button);
   const diagnostics=report.strategy_diagnostics||{};if(diagnostics.ai_requests_this_run!=null)repair.append(make('p',(diagnostics.budget_limit!=null?'此版本策略请求 '+diagnostics.ai_requests_this_run+' / '+diagnostics.budget_limit+' 次':'此版本记录请求 '+diagnostics.ai_requests_this_run+' 次；未记录独立策略请求上限')+(diagnostics.budget_exhausted&&(missing.length||diagnostics.can_resume)?'；已达到本轮上限，请查看保留结果与失败原因。':'')));
   button.onclick=async()=>{
    if(!selected||button.disabled)return;
    const request=sequence,code=view.company.code,version=view.report_version,continuing=Boolean(resumeId&&mode.value==='continue');
    mode.disabled=true;
    try{
     const body={code,version};if(continuing)body.resume_run_id=resumeId;else body.quadrants=inputs.filter(x=>x.checked).map(x=>x.value);
     const key=continuing?'resume:'+resumeId:'strategy:'+code+':'+version+':'+body.quadrants.join(',');
     const operation=trackedPost(key,code,continuing?'继续策略研究（AI）':'补全策略研究（AI）','/api/report-center/strategy-repair',body),payload=await operation;
     if(!current(request)||detachedJob===operation.job)return;
     const next=payload.report?.version||payload.version;if(!next)throw Error('服务未返回可读取的新报告版本，原版仍保留');
     await refresh({code,version:next,section:'strategy'});
    }catch(error){if(current(request))status('策略未完成：'+error.message);}
    finally{mode.disabled=false;}
   };
   const audit=$('strategy-audit');audit.replaceChildren();for(const row of report.strategy_audit||[]){const item=make('div');item.className='rw-model';item.append(make('h4',(row.swot_type?row.swot_type+' · ':'')+(row.claim||'策略候选')));field(item,'处置',({accepted:'接受，观点仍须审阅',revise:'退回修改',reject:'拒绝',pending:'待审核'})[row.decision]||row.decision);field(item,'原因',row.reason);if(row.supporting_quote)item.append(make('blockquote',row.supporting_quote));field(item,'来源',row.source);field(item,'期间',row.as_of);field(item,'候选与证据卡',(row.candidate_id||'')+' · '+(row.evidence_card_ids?.join('、')||'未记录'));audit.append(item);}if(!audit.children.length){audit.append(make('p','旧版本未保存逐条审核记录。'));for(const row of report.ai?.excluded_claims||[])audit.append(make('p',typeof row==='string'?row:JSON.stringify(row)));}
   if(report.strategy_source_cards?.length){const sourceCards=make('details');sourceCards.append(make('summary','本次策略可用的原文证据卡'));for(const row of report.strategy_source_cards){const item=make('div');item.append(make('h4',row.title||row.id||'证据卡'),make('blockquote',row.quote||'未保存引文'));if(row.source)item.append(safeLink(row.source,'查看来源'));field(item,'期间与页码',(row.as_of||'日期未记录')+' · '+(row.page||'页码未记录'));field(item,'限制',row.source_notice);sourceCards.append(item);}audit.append(sourceCards);}
  }
  function renderSynthesis(host,view,report){
   host.append(make('h3','多机构研究 · 正反证据与综合评判'));
   const button=make('button','整理多机构评判并保存新版本（不调用 AI）'),status=make('p');button.type='button';button.dataset.rwSynthesisSave='';button.dataset.rwOperation='strategy-synthesis';status.setAttribute('role','status');
   host.append(make('p','当前试点泡泡玛特2025年度CNY财务快照。逐项核对已选原文后保存候选；研报预测不进入估值，旧版保留。'),button,status);
   button.onclick=async()=>{
    if(!selected||button.disabled)return;const request=sequence,selection=getSelection();button.disabled=true;status.textContent='正在核对原文件、期间与逐条引文；不调用AI、不重算估值…';
    try{const result=await trackedPost('strategy-synthesis:'+selection.code+':'+selection.version,selection.code,'整理多机构综合评判','/api/report-center/strategy-synthesis',{code:selection.code,version:selection.version});if(!current(request))return;if(result.report?.company?.code!==selection.code||!result.report?.version)throw Error('返回公司或版本不匹配，未切换');await refresh({code:selection.code,version:result.report.version});}
    catch(error){if(current(request))status.textContent='综合评判未保存：'+error.message;}finally{if(current(request))button.disabled=false;}
   };
   const review=view.strategy_synthesis;if(!review){host.append(make('p','本版本尚未保存多机构综合评判；打开历史报告不会自动补写内容。'));return;}
   host.append(make('p',review.method));field(host,'资料截止',review.cutoff+'；各来源观察期间单列，未更新财务与行情。');
   if(review.superseded)host.append(make('strong','当前SWOT前提已变化：下面是冻结的历史综合评判，不能把其中编号套用到当前前提。'));
   field(host,'研究覆盖',(review.source_counts?.research_documents??0)+'份研究资料、'+(review.source_counts?.research_institutions??0)+'家去重机构；机构数量不是独立事实证据数量。');
   const evidenceNodes=new Map(),ledger=make('details');ledger.className='rw-synthesis-evidence';ledger.append(make('summary','逐项短引、页码与来源目录（'+(review.evidence?.length||0)+'条）'));
   for(const evidence of review.evidence||[]){const source=evidence.source||{},node=make('section');node.className='rw-synthesis-source';node.id=id+'-evidence-'+evidence.id;node.append(make('h4',evidence.id+' · '+(source.provider||'来源未记录')),make('p',source.title));field(node,'材料类型',source.kind);field(node,'发布日',source.published_at);field(node,'观察期间',source.observation_period);field(node,'原文位置',evidence.page?'PDF第'+evidence.page+'页':'网页正文定位：'+evidence.anchor+'（无PDF页码）');node.append(make('blockquote',evidence.quote),safeLink(source.url+(evidence.page?'#page='+evidence.page:''),'打开原文与位置'));const digest=make('details');digest.append(make('summary','文件指纹与核对范围'),make('p','SHA-256：'+source.content_hash),make('p',evidence.verification));node.append(digest);ledger.append(node);evidenceNodes.set(evidence.id,node);}
   const links=(box,label,refs)=>{const line=make('div');line.className='rw-cross-links';line.append(make('span',label+'：'));for(const ref of refs||[]){const jump=make('button',ref);jump.type='button';jump.setAttribute('aria-label','查看证据 '+ref);jump.onclick=()=>{ledger.open=true;evidenceNodes.get(ref)?.scrollIntoView({block:'start',behavior:'smooth'});};line.append(jump);}box.append(line);};
   for(const topic of review.topics||[]){const node=make('article');node.className='rw-synthesis-topic';node.append(make('h4',topic.title),make('strong',topic.verdict),make('p',topic.judgment));for(const [label,key] of [['一手事实','facts'],['支持解释','support'],['反方与边界','counter'],['成立条件','conditions'],['投资者跟踪','watch']])field(node,label,topic[key]);links(node,'事实引文',topic.fact_refs);links(node,'支持引文',topic.support_refs);links(node,'反方引文',topic.counter_refs);host.append(node);}
   const frozenPremises=make('details');frozenPremises.append(make('summary','本综合评判的冻结前提与编号'));for(const premise of review.premises||[]){field(frozenPremises,premise.id,premise.claim);field(frozenPremises,'成立边界',premise.alternative);}host.append(frozenPremises);
   const actions=make('details');actions.append(make('summary','四类行动条件与尚缺桥接（不代表公司已执行）'));
   for(const action of review.actions||[]){const node=make('section');node.className='rw-synthesis-topic';node.append(make('h4',action.tows_type+' · '+(action.status==='reviewable_candidate'?'可审阅条件候选':'关键桥接待补，未计入可审阅策略')),make('p',action.claim));field(node,'前提',action.strategy_refs.join(' × '));for(const [label,key] of [['公司可采取的措施','company_action'],['投资者研究动作','investor_action'],['成本与代价','cost'],['需要补齐','missing'],['可证伪条件','falsifier']])field(node,label,action[key]);links(node,'原文依据',action.evidence_refs);actions.append(node);}host.append(actions,ledger);
   const limits=make('details');limits.append(make('summary','来源适用性、权限与旧论点处理'));for(const note of review.source_limits||[])limits.append(make('p',note));for(const retired of review.retired||[])limits.append(make('p',(retired.classification||'旧论点')+'：'+retired.claim+'；'+retired.reason));host.append(limits);
  }
  function renderPanorama(view){
   const host=$('panorama');
   const card=view.industry_panorama;
   host.replaceChildren();
   host.hidden=!card;
   if(!card)return;
   host.append(make('h2','行业全景图'),make('p',card.scope+' · 资料截止 '+(card.cutoff||'未记录')));
   if(card.competition)global.IDOSCompetitionView?.mount(host,card.competition,view.company);
   const stages=make('div');
   stages.className='rw-stage-track';
   for(const phase of ['导入','成长','成熟','收缩／转型']){
    const step=make('span',phase);
    if(card.selected_phases.includes(phase))step.setAttribute('aria-current','step');
    stages.append(step);
   }
   host.append(stages);
   const focus=make('div');
   focus.className='rw-panorama-grid';
   for(const [label,text] of [['长期阶段',card.long_stage],['短期景气',card.short_cycle],
     ['判断依据',card.stage_basis],['反证与估值',card.counter+' '+card.valuation_effect]]){
    const item=make('div');
    item.append(make('strong',label),make('p',text));
    focus.append(item);
   }
   host.append(focus);
   if(card.trends&&global.IDOSResearchData){
    const query=make('a','在数据查询查看中国潮玩零售额各口径');
    query.href='/data?'+new URLSearchParams({q:'中国潮玩零售额',as_of:card.cutoff});
    host.append(query,...global.IDOSResearchData.panorama(card.trends));
   }
   if(card.segments.length){
    const segments=make('details');
    segments.append(make('summary','按业务、地区与产品查看定位'));
    for(const row of card.segments)segments.append(make('p',row.scope+' · '+row.stage+' · '+row.cycle));
    host.append(segments);
   }
   const grid=make('div');
   grid.className='rw-panorama-grid rw-panorama-topics';
   for(const row of card.rows){
    if(row.key==='competition'&&card.competition&&global.IDOSCompetitionView)continue;
    const item=make('details');
    item.append(make('summary',row.title+' · '+row.status),make('p',row.summary));
    if(row.counter)item.append(make('p','复核条件 · '+row.counter));
    for(const ref of row.refs){
     const evidence=make('p');
     evidence.append(safeLink(ref.url,ref.label),make('span',' · '+ref.date+' · '+ref.period));
     item.append(evidence);
     if(ref.extract)item.append(make('blockquote',ref.extract));
    }
    if(row.key==='moat'){
     for(const moat of card.moats){
      item.append(make('h4',moat.type+' · '+moat.status),make('p',moat.mechanism),
       make('p','验证 · '+moat.measure),make('p','侵蚀信号 · '+moat.erosion));
     }
    }
    grid.append(item);
   }
   host.append(grid);
   if(card.revision){
    const revision=make('details');
    revision.append(make('summary','查看数据补正前后'),make('p',card.revision.before),
      make('p',card.revision.after),make('p',card.revision.reason),
      make('p','基础版本 '+card.revision.base_version+' · 核对日 '+card.revision.reviewed_at));
    host.append(revision);
   }
   if(card.review_available){
    const button=make('button','核对行业与竞争格局，保存新版');
    button.type='button';
    button.onclick=async()=>{
     if(button.disabled)return;
     const request=sequence;
     button.disabled=true;
     try{
      const result=await fetch('/api/report-center/industry-correction',{method:'POST',
       headers:{'Content-Type':'application/json'},body:JSON.stringify({code:view.company.code,version:view.report_version})});
      const data=await result.json();
      if(!result.ok)throw Error(data.detail||'行业补正未完成');
      if(current(request))await refresh({code:data.code,version:data.version,section:'industry'});
     }catch(error){
      if(current(request))status(error.message);
     }finally{
      button.disabled=false;
     }
    };
    host.prepend(button);
   }
  }
  async function render(view,report,selection={},comparison=null){
   selected={view,report};businessVersion=null;$('workspace').hidden=false;$('empty').hidden=true;
   container.querySelectorAll('[data-rw-format]').forEach(button=>button.disabled=false);
   $('report-title').textContent=(view.company.name||view.company.code)+'（'+view.company.code+'）';const context=view.context||{};
   $('identity').textContent='财务期间 '+(context.financial_period_display||'未知')+' · 生成 '+(context.created_at_display||'未知')+' · 行情 '+(context.quote_currency||'未知')+' / 估值 '+(context.valuation_currency||'未知');
   $('identity-detail').textContent='数据时点 '+(context.as_of_display||'未知')+' · 财务币种 '+(context.financial_currency||'未记录')+' · 生成 '+(context.created_at_display||'未知')+' · 完整版本 '+view.report_version;
   $('notice').textContent=view.notice||'保存的历史研究，观点仍须审阅。';if(report.strategy_diagnostics?.reused_claim_count)$('notice').textContent+=' 本次复用 '+report.strategy_diagnostics.reused_claim_count+' 条同期间、同财务输入和同来源的已审阅策略材料；仅补充缺项，复用不等于独立事实核验。';$('method').textContent=(view.method_note||'')+' 财务币种依据：'+(context.financial_currency_basis||'未记录')+'。'+(context.currency_note||'');
   prepareComparison(view);
   $('basis').replaceChildren(make('strong','数据口径：'),make('p','财报金额显示币种 '+(context.financial_currency||'未记录币种')+'（依据：'+(context.financial_currency_basis||'未记录，须核对原财报')+'）；行情 '+(context.quote_currency||'未记录币种')+'；每股估值 '+(context.valuation_currency||'未记录币种')+'/股。总额与每股值不可直接比较，金额单位以各表头和坐标轴为准。'),make('p','财报期间 '+(context.financial_period_display||'未记录')+'；数据时点 '+(context.as_of_display||'未记录')+'。'+(context.currency_note||'未记录汇率依据时，不自行换算。')+' 经营现金流减资本开支不自动等于FCFF；模拟分位数不等于投资胜率。'));
   const gate=view.quality_gate||report.quality_gate||{},gateNames={ready:'达到结构审阅条件，观点仍须核验',ready_for_review:'达到结构审阅条件，观点仍须核验',incomplete:'仍有缺口',complete:'结构完整，观点仍须核验'};$('gate').replaceChildren();field($('gate'),'正文状态',gate.core_status?(gateNames[gate.core_status]||gate.core_status):'旧版本未区分正文与策略完整性，请核对各章材料');field($('gate'),'策略状态',gateNames[gate.strategy_status]||gate.strategy_status||'按下方八类实际内容核对，旧版标签不代表完整');for(const check of gate.checks||[])$('gate').append(make('p',(check.passed?'已有基础材料':'待补')+'：'+check.name));if(gate.note)$('gate').append(make('p',gate.note));
   $('resume').replaceChildren();$('stages').replaceChildren();const names={running:'上次执行中或已中断',complete:'执行完成，观点待审阅',failed:'执行失败，可继续',needs_review:'等待补充复核',pending:'待执行',blocked:'前置步骤未完成'};for(const stage of report.ai?.stages||[])$('stages').append(make('p',(stage.label||stage.key)+'：'+(names[stage.status]||stage.status)+(stage.reason?' · '+stage.reason:'')+(stage.reused?'（已复用）':'')));
   if(view.resume?.available&&(report.ai?.research_run_id||view.resume.run_id)){const button=make('button',isStrategyTask(report)?'继续上次策略任务（调用 AI）':'继续报告的失败步骤（调用 AI）');button.type='button';button.dataset.rwOperation='resume';button.onclick=()=>resume(button,view.company.code,report.ai?.research_run_id||view.resume.run_id);$('resume').append(button,make('p','沿用原任务的资料与范围，复用已完成步骤；继续后保存为新的报告版本。'));}
   if(report.ai?.generation_status==='needs_materials'){
    $('notice').textContent='研究尚未生成：'+(report.ai.reason||'未取得可用公司原文，公司研究和 SWOT/TOWS 尚未启动。');
    for(const failure of (report.collection?.failures||[]).slice(0,4))$('resume').append(make('p',failure.source+'：'+failure.reason));
    if(report.research_pack_id){const button=make('button','重新采集并生成报告（调用 AI）');button.type='button';button.dataset.rwOperation='regenerate';
     button.onclick=async()=>{if(button.disabled||!selected)return;const request=sequence,code=view.company.code;
      try{const operation=trackedPost('regenerate:'+report.research_pack_id,code,'重新采集并生成报告（AI）','/api/research/company-report',{...(report.collection?._request||{}),pack_id:report.research_pack_id,use_ai:true}),payload=await operation;
       if(!current(request)||detachedJob===operation.job)return;const version=payload.report?.version||payload.version;if(!version)throw Error('服务未返回保存版本，请刷新目录核对。');await refresh({code,version,section});
      }catch(error){if(current(request))status('研究未完成：'+error.message);}};
     $('resume').append(button,make('p','重新读取公开财报，沿用该版本财务快照与假设；结果保存为新版本。需要更新财务数据时，请重新开始公司分析。'));
    }
   }
   $('chapters').replaceChildren();$('contents').replaceChildren();$('focus').replaceChildren();
   renderPanorama(view);
   if(view.industry_panorama)$('contents').append(directoryLink('行业全景图','industry'));
   if(view.industry_panorama?.competition)$('contents').append(directoryLink('竞争格局与产能','industry-competition'));
   const chapters=view.chapters||[];
   const readiness=$('readiness');readiness.replaceChildren();
   const entries=strategyEntries(view,report),reviewed=chapters.filter(chapter=>chapter.items?.length).length,covered=entries.filter(group=>group.items.length).length;
   const coreState=gate.core_status||gate.status;
   const coreLabel=['ready','ready_for_review','complete'].includes(coreState)?'已有正文，待审阅':coreState==='incomplete'?'正文仍有缺口':chapters.length?'正文 '+reviewed+'/'+chapters.length+' 章已有论点':'历史正文，状态待核对';
   const usable=view.strategy_progress?.usable_groups;
   const stateLine=make('p',coreLabel+' · 策略 '+covered+'/8 类有内容'+(usable==null?'':' · 可用 '+usable+'/8 类')+' · 观点仍须核验');stateLine.className='rw-state-line';readiness.append(stateLine);
   const limitations=view.research_limitations;
   if(limitations){const detail=make('details');detail.append(make('summary','证据质量与决策限制（栏目齐全不代表已证实）'),make('p',limitations.note));for(const text of limitations.items||[])detail.append(make('p',text));
    if(limitations.issues?.length){const list=make('details');list.append(make('summary','逐项待核验清单（'+limitations.issues.length+'项）'));for(const issue of limitations.issues){const item=make('section');item.append(make('strong',issue.title),make('p','待补：'+issue.missing.join('、')+'。'+issue.action));if(issue.source)item.append(safeLink(issue.source,'查看来源'));list.append(item);}detail.append(list);}readiness.append(detail);}
   const gaps=[...new Set([...(gate.missing||[]),...chapters.filter(chapter=>!chapter.items?.length).map(chapter=>chapter.gaps?.[0]||chapter.title+'：尚无有来源的判断')])];
   const missing=entries.filter(g=>g.needsRepair).map(g=>g.key);
   if(missing.length)gaps.unshift('SWOT / TOWS 待补 '+missing.join('、')+'。请核对可引用的前提与退回原因。');
   if(gaps.length){const list=make('ul');for(const gap of gaps.slice(0,3))list.append(make('li',brief(gap,150)));readiness.append(make('strong','优先补齐'),list);if(gaps.length>3)readiness.append(make('p','其余 '+(gaps.length-3)+' 项见下方各章研究问题和执行状态。'));}
   if(comparison?.rows?.length===3&&comparison.drafts)$('focus').append(cashReview(comparison));
   if(!view.legacy_reader&&chapters.length){
    $('focus').append(make('h2','先看三个决定性问题'));const grid=make('div');grid.className='rw-focus-grid';
    for(const [key,label] of [['business','增长来自哪里？'],['competition','优势能否维持？'],['risk','什么会推翻判断？']]){
     const chapter=chapters.find(c=>c.key===key);if(!chapter)continue;
     const card=make('section');card.append(make('h3',label),make('p',brief(chapter.items?.[0]?.claim||chapter.gaps?.[0]||'本版本尚无可引用判断。',150)),directoryLink('查看依据与反方','report-'+key));grid.append(card);
    }
    $('focus').append(grid);$('focus').hidden=!grid.children.length&&!comparison;
   }else $('focus').hidden=!comparison;
   if(view.legacy_reader){const card=make('details');card.className='rw-chapter rw-markdown';card.append(make('summary','展开旧版完整正文与推导'));const body=make('div');markdown(body,view.legacy_reader);card.append(body);$('chapters').append(card);}
   else for(const [index,chapter] of (view.chapters||[]).entries()){
    const target='report-'+chapter.key,card=make('section');card.className='rw-chapter';card.id=id+'-'+target;card.dataset.rwSection=target;card.append(make('h2',(index+1)+' '+chapter.title),make('p',chapter.question),make('p',chapter.status));$('contents').append(directoryLink((index+1)+'. '+chapter.title,target));
    const items=chapter.items||[];card.append(make('p','本章 '+items.length+' 条已有材料；事实摘录、机构观点与研究推论分别核对。'));
    for(const item of items.slice(0,3))card.append(argument(item));
    if(items.length>3){const more=make('details');more.className='rw-other-arguments';more.dataset.rwMoreArguments=chapter.key;more.append(make('summary','展开其余 '+(items.length-3)+' 条完整研究观点与反证'));for(const item of items.slice(3))more.append(argument(item));card.append(more);}
    if(chapter.key==='finance'){
     if(global.IDOSReportCharts?.mountFinancial){const chart=make('div');chart.dataset.rwChart='finance';card.append(chart);chartControllers.push(global.IDOSReportCharts.mountFinancial(chart,view.financial_quality||{}));}
     const facts=make('details');facts.append(make('summary','财务计算数值、公式与解读'));
     for(const fact of (view.financial_quality?.cards||[]).slice(0,5)){const d=make('div');d.className='rw-model';d.append(make('h3','计算 · '+fact.title));field(d,'数值',fact.display_value);field(d,'期间与币种',(fact.period||'未记录')+' · '+(fact.currency||'未记录'));field(d,'解读',fact.interpretation);facts.append(d);}if(facts.children.length>1)card.append(facts);
    }
    if(chapter.key==='valuation'){
     if(global.IDOSReportCharts?.mountValuation){const chart=make('div');chart.dataset.rwChart='valuation';card.append(chart);chartControllers.push(global.IDOSReportCharts.mountValuation(chart,view.valuation||{}));}
     models(card,view.valuation);
    }
    const gap=make('details');gap.open=!chapter.items?.length;gap.className='rw-gap';gap.append(make('summary','下一步研究问题'));for(const text of chapter.gaps||[])gap.append(make('p',text));card.append(gap);if(chapter.available_count>(chapter.items?.length||0))card.append(make('p','其余 '+(chapter.available_count-chapter.items.length)+' 条材料见原始核验附录。'));$('chapters').append(card);
   }
   $('contents').append(directoryLink('经营模型','businessWorkspace'),directoryLink('SWOT / TOWS','strategy'),directoryLink('资料时效与公告复核','materials'),directoryLink('来源与核验','appendix'));renderStrategy(view,report);renderMaterials(report,view);
   $('sources').replaceChildren();for(const source of view.sources||[]){const d=make('div');d.className='rw-source';const h=make('h3');h.append(safeLink(source.url,source.title||source.id||'来源'));d.append(h,make('p',(source.provider?source.provider+' · ':'')+(source.published_at||'日期未标注')+' · '+(source.kind||'性质未标注')+(source.metadata_only?' · 仅目录，未取得正文':'')));if(source.pages_total)d.append(make('p','原文 '+source.pages_total+' 页 · 文字提取 '+(source.pages_parsed??'未记录')+' 页；提取不代表已经研究全文。'));if(source.pdf_file_complete&&!source.metadata_only)d.append(make('p',source.text_extraction_complete?'完整PDF已取得，逐页文字已提取；引用仍需核对上下文。':'完整PDF已取得，部分页面需OCR或复核。'));if(source.publication_note)d.append(make('p',source.publication_note));$('sources').append(d);}if(global.renderEvidenceCards&&report.source_coverage?.access_requirements?.length)global.renderEvidenceCards($('sources'),{source_coverage:{...report.source_coverage,items:[],failures:[]}});if(!$('sources').children.length)$('sources').append(make('p','历史版本未保存来源目录，请核对各论点与附录。'));
   $('audit').replaceChildren();markdown($('audit'),view.audit_markdown);$('view-identity').textContent='基础报告阅读视图 '+view.schema+' · 内容摘要 '+view.view_hash+'；经营研究另按所选版本保存与组合导出。';
   const directory=companies.find(c=>c.code===view.company.code),newest=directory?.versions?.[0];
   status('已读取所选保存版本，没有调用 AI。'+(newest&&newest.version!==view.report_version?' 当前为较早快照，最新尝试可用上方按钮查看。':''));syncJobs();notify();navigate(selection.section??section,false);
   if(business)await business.load(view.company.code,view.report_version,{businessVersion:selection.businessVersion});
   if(!destroyed&&selected?.view===view&&selection.section)navigate(selection.section,true);
  }
  async function load(code,version,selection={}){
   const request=++sequence;clearSelection();$('workspace').hidden=true;$('empty').hidden=true;status('正在读取保存报告…');
   try{const query=new URLSearchParams({code});if(version)query.set('version',version);const response=await fetch('/api/report-center/report?'+query,{cache:'no-store'}),payload=await response.json();if(!current(request))return;if(!response.ok)throw Error(payload.detail||'报告读取失败');if(String(payload.view?.company?.code).toUpperCase()!==String(code).toUpperCase()||(version&&payload.view?.report_version!==version))throw Error('服务返回的公司或版本与所选报告不一致，未应用');await render(payload.view,payload.report,selection,payload.cash_review);return getSelection();}catch(error){if(current(request)){clearSelection();$('workspace').hidden=true;status(error.message);$('empty').hidden=false;}}
  }
  async function versions(code,preferred,selection={}){
   const company=companies.find(c=>c.code===code);$('version-choices').replaceChildren();$('version').replaceChildren();$('version').disabled=!company;
   if(!company){sequence++;clearSelection();$('workspace').hidden=true;$('empty').hidden=false;status('该公司尚无本地保存报告。');return;}
   const byVersion=v=>company.versions.find(row=>row.version===v);
   const latest=byVersion(company.latest_attempt_version)||company.versions[0],reviewable=byVersion(company.latest_reviewable_version)||company.versions.find(row=>row.reviewable&&!row.can_resume),core=byVersion(company.latest_core_version);
   if(!preferred)preferred=latest?.version;
   if(selection.mode==='latest_attempt')preferred=latest?.version;
   if(selection.mode==='latest_reviewable'){if(!reviewable){sequence++;clearSelection();$('workspace').hidden=true;$('empty').hidden=false;status('该公司尚无可复核版本，未自动改读其他候选。');return;}preferred=reviewable.version;}
   for(const [label,row] of [['最新尝试',latest],['最近可复核版本',reviewable]]){const button=make('button',label);button.type='button';button.disabled=!row;button.dataset.rwVersionChoice=label;button.onclick=()=>refresh({code,mode:label==='最新尝试'?'latest_attempt':'latest_reviewable'});$('version-choices').append(button,make('span',row?(row.created_at_display||row.created_at||'日期未记录')+' · '+row.version.slice(0,10):'尚无符合条件的保存版本'));}
   if(core&&core!==reviewable){const button=make('button','最近正文可读版本');button.type='button';button.onclick=()=>refresh({code,version:core.version});$('version-choices').append(button,make('span',core.version.slice(0,10)+' · 策略可另行补证'));}
   $('version-choices').append(make('p','默认显示最新保存尝试。正文和策略分别审核，切换版本不会更新行情或调用 AI。'));
   for(const row of company.versions){const label=row.reviewable?'达到审阅条件':row.core_status==='ready_for_review'?'正文可读':'仍有缺口';const o=make('option',(row.created_at_display||row.created_at||'日期未知')+' · '+label+(row.strategy_usable_groups==null?'':' · 策略可用 '+row.strategy_usable_groups+'/8')+' · '+row.version.slice(0,10)+(row.can_resume?' · 可继续':''));o.value=row.version;$('version').append(o);}
   if(preferred&&!company.versions.some(row=>row.version===preferred)){sequence++;clearSelection();$('workspace').hidden=true;$('empty').hidden=false;const option=make('option','请求的版本不存在，请明确选择其他保存版本');option.value='';option.disabled=true;$('version').prepend(option);$('version').value='';status('没有找到指定保存版本，未自动切换至最新版本。');return;}
   if(preferred)$('version').value=preferred;return load(code,$('version').value,selection);
  }
  async function refresh(preferred={}){
   const request=++catalogSequence;sequence++;clearSelection();$('workspace').hidden=true;status('正在读取本地报告目录…');
   try{const response=await fetch('/api/report-center',{cache:'no-store'}),payload=await response.json();if(request!==catalogSequence||destroyed)return;if(!response.ok)throw Error(payload.detail||'目录读取失败');companies=payload.companies||[];$('company').replaceChildren();
    if(!companies.length){$('empty').hidden=false;$('version').replaceChildren();status('本机尚无保存的公司研究。');return;}
    for(const c of companies){const o=make('option',(c.name||c.code)+' · '+c.code+' · '+c.version_count+' 个版本');o.value=c.code;$('company').append(o);}
    const code=String(preferred.code||companies[0].code).toUpperCase();if(!companies.some(c=>c.code===code)){const option=make('option','请选择已有公司');option.value='';option.disabled=true;$('company').prepend(option);$('company').value='';$('version').replaceChildren();$('empty').hidden=false;status('代码 '+code+' 尚无保存报告，未自动切换到其他公司。');return;}
    $('company').value=code;section=sectionName(preferred.section??section);return versions(code,preferred.version,preferred);
   }catch(error){if(request===catalogSequence&&!destroyed)status(error.message);}
  }
  async function resume(button,code,runId){
   if(button.disabled||!selected)return;const request=sequence;
   try{const operation=trackedPost('resume:'+runId,code,'继续报告研究（AI）','/api/research/company-report/resume',{code,run_id:runId}),payload=await operation;if(!current(request)||detachedJob===operation.job)return;const version=payload.report?.version||payload.version;if(!version)throw Error('服务未返回保存版本，请刷新目录核对。');await refresh({code,version,section});}
   catch(error){if(current(request))status('研究未完成：'+error.message);}
  }
  container.querySelectorAll('[data-rw-format]').forEach(button=>button.onclick=async()=>{if(!selected)return;const selection=getSelection(),request=sequence,format=button.dataset.rwFormat,scope=$('export-scope').value;button.disabled=true;try{const response=await fetch('/api/report-center/export?'+selectionQuery(selection,format,scope));if(!response.ok){const payload=await response.json();throw Error(payload.detail||'导出失败');}const blob=await response.blob();if(!current(request))return;const url=URL.createObjectURL(blob),a=make('a');a.href=url;a.download='IDOS_'+selection.code+'_'+selection.version.slice(0,12)+'_'+scope+'.'+format;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);status('已导出当前选择的冻结报告'+(selection.businessVersion?'及所选经营版本':'')+'，没有重新生成观点。');}catch(error){if(current(request))status(error.message);}finally{if(current(request))button.disabled=false;}});
  $('company').onchange=()=>{section='';return versions($('company').value);};$('version').onchange=()=>load($('company').value,$('version').value);$('reload').onclick=()=>refresh(getSelection()||{});
  const ready=refresh(options);
  return {ready,open(selection={}){return refresh(selection);},refresh(){return refresh(getSelection()||{});},navigate,getSelection,destroy(){destroyed=true;sequence++;catalogSequence++;jobListeners.delete(syncJobs);clearSelection();business?.destroy();standaloneBusiness?.destroy();container.replaceChildren();}};
 }
 global.IDOSReportWorkspace={mount,strategyEntries,selectionQuery,sectionName,strategyReference};
 if(typeof module!=='undefined'&&module.exports)module.exports=global.IDOSReportWorkspace;
})(typeof window!=='undefined'?window:globalThis);
