(()=>{
const $=id=>document.getElementById(id),el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
async function api(path,p){const r=await fetch('/api/studio'+path,p===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});const j=await r.json();if(!r.ok)throw Error(j.detail||'请求失败');return j;}
const action=(id,fn)=>$(id).onclick=async()=>{const b=$(id);if(b.disabled)return;b.disabled=true;$('notice').textContent='正在处理…';try{const message=await fn();$('notice').textContent=typeof message==='string'?message:'已完成，本次操作仅在本机保存。';}catch(e){$('notice').textContent=e.message;}finally{b.disabled=false;}};
const download=(name,value,type='application/json')=>{const u=URL.createObjectURL(new Blob([typeof value==='string'?value:JSON.stringify(value,null,2)],{type})),a=el('a');a.href=u;a.download=name;a.click();URL.revokeObjectURL(u);};
function item(title,text){const n=el('article');n.className='item';n.append(el('h3',title),el('p',text));return n;}
function details(parent,title,obj){const d=el('details');d.append(el('summary',title),el('pre',JSON.stringify(obj,null,2)));parent.append(d);}
const localTime=v=>v?new Date(v).toLocaleString('zh-CN',{hour12:false}):'未安排';
async function inputAction(button,options){
 if(button.disabled)return;button.disabled=true;
 try{await window.IDOSInputDialog.open(options);}catch(error){$('notice').textContent=error.message;}
 finally{button.disabled=false;if(button.isConnected)button.focus();}
}
function adviceCard(r,position){
 const p=r.payload,detected=p.observation_status==='detected',n=item((position?position+' · ':'')+(p.priority||'待分级')+' · '+p.title,p.impact||p.proposal||'旧版记录，尚未按当前诊断规范复核');
 n.classList.add('advice-card');n.dataset.priority=p.priority||'';
 const state=el('p',(p.status||'待决定')+' · '+(p.schema!=='idos-advice/2'?'历史规范记录':detected?'本轮仍检出':'本轮未检出；未自动判定已解决'));state.className='advice-state';n.append(state);
 if(p.user_note)n.append(el('p','你的决定依据：'+p.user_note));
 if(p.recommendation)n.append(el('p','投入建议：'+p.recommendation));
 function field(parent,label,value){if(!value)return;const line=el('p');line.append(el('strong',label+'：'),document.createTextNode(typeof value==='string'?value:JSON.stringify(value)));parent.append(line);}
 field(n,'最小方案',p.minimum_solution||p.proposal);field(n,'资源成本',p.cost);field(n,'怎样验收',p.acceptance);
 const d=el('details');d.append(el('summary','查看案例证据、原因、完整方案和不做的代价'));
 field(d,'具体证据',p.evidence);field(d,'已知与未知原因',p.root_cause);field(d,'完整方案',p.full_solution);field(d,'不做的代价',p.inaction_cost);field(d,'判断限制',p.limits);
 field(d,'首次发现',localTime(p.first_seen));field(d,'最后检出',localTime(p.last_seen));field(d,'最后检查',localTime(p.last_checked));n.append(d);
 const task=el('button','导出具体开发任务');task.onclick=async()=>{try{download('IDOS-task-'+r.id+'.json',await api('/tasks/'+r.id));}catch(error){$('notice').textContent=error.message;}};n.append(task);
 for(const decision of ['安排开发','继续修改','暂缓','拒绝','确认已解决']){const b=el('button',decision);b.onclick=()=>inputAction(b,{title:decision+' · 诊断建议',description:p.title,fields:[{key:'note',label:decision==='确认已解决'?'复核证据或案例（可留空）':'意见或原因（可留空）',multiline:true,required:false}],submitText:'记录决定',onSubmit:async({note})=>{await api('/suggestions/'+r.id,{decision,note});await upgrades();}});n.append(b);}
 return n;
}
async function upgrades(){
 const s=await api('/upgrades');$('inspectionEnabled').checked=s.settings.enabled;$('inspectionMinutes').value=s.settings.minutes;
 $('runtime').textContent=`规则巡检：${!s.settings.enabled?'已关闭':s.runtime.running?'已启用，本地服务运行中':'调度器未运行'} · 上次：${localTime(s.last_run?.at)} · 下次：${localTime(s.runtime.next_run)} · 错误：${s.last_run?.error||'无'} · 本轮 AI 调用：${s.last_run?.ai_calls??'尚无新版记录'}`;
 $('inspectionLimits').textContent=s.note+' '+(s.last_run?.limits||'新规范巡检尚未运行，请点击立即诊断。');
 $('executorScope').textContent=s.executor.scope+' '+s.executor.token_usage;
 $('legacyCandidateSetting').textContent=s.executor.legacy_auto_prepare?'旧版自动准备设置仍保存在历史配置中；当前建议优先模式不执行该设置，也不自动启用候选。':'当前仅手动准备工程候选；巡检不会修改生产文件。';
 $('recipes').replaceChildren();for(const recipe of s.executor.recipes||[]){const button=el('button','准备候选：'+recipe.title);button.onclick=async()=>{button.disabled=true;try{await api('/candidates/prepare',{recipe:recipe.id});await upgrades();}catch(error){$('notice').textContent=error.message;}finally{button.disabled=false;}};$('recipes').append(button);}
 $('topSuggestions').replaceChildren();const tops=s.top_suggestions||[],topIds=new Set(tops.map(r=>r.id));tops.forEach((r,i)=>$('topSuggestions').append(adviceCard(r,i+1)));
 if(!tops.length)$('topSuggestions').append(el('p','当前没有未决定的新版研究问题；可能尚未巡检、已有决定或未加载资料，不能据此认定系统可靠。'));
 $('suggestions').replaceChildren();$('engineeringAdvice').replaceChildren();for(const r of s.suggestions||[]){if(topIds.has(r.id))continue;const destination=r.payload.category==='engineering'?'engineeringAdvice':'suggestions';$(destination).append(adviceCard(r));}
 if(!s.suggestions.length)$('suggestions').append(el('p','没有保存的建议。'));
 $('candidates').replaceChildren();for(const row of s.candidates){const p=row.payload;if(!p.schema)continue;const labels={ready:'等待验收',enabled:'已启用',changes_requested:'继续修改',deferred:'暂缓',rejected:'拒绝',rolled_back:'已回滚',stale:'旧版本验收已失效',invalid:'候选材料校验未通过'};
 const card=item(p.title,(labels[p.status]||p.status)+' · 准备于 '+localTime(p.created_at));
 if(p.display_notice)card.append(el('p',p.display_notice));
 const comparison=p.comparison||{};card.append(el('p','修改前：'+(p.recipe==='home_navigation'?'首页缺少报告、政策和升级的直接入口':comparison.before)),el('p','修改后：'+(p.recipe==='home_navigation'?'增加公司报告、全球政策、巡检与升级的直接入口':comparison.after)),el('p',comparison.impact));
 const preview=el('a','打开真实差异预览');if(/^(\/|https?:\/\/)/i.test(String(p.preview_url||''))){preview.href=p.preview_url;preview.target='_blank';preview.rel='noopener noreferrer';}card.append(preview);details(card,'验证、限制、版本指纹与回滚方案',{validation:p.validation,limitations:p.limitations,manifest_hash:p.manifest_hash,changes:p.changes,rollback_plan:p.rollback_plan,health:p.health});
 if(['ready','changes_requested','deferred','rejected'].includes(p.status)){
  const check=el('input');check.type='checkbox';const label=el('label','我已查看差异、验证材料与限制，验收本版本');label.prepend(check);card.append(label);
  for(const choice of ['验收通过，正式启用','继续修改','暂缓','拒绝']){const button=el('button',choice);if(choice==='验收通过，正式启用'){button.disabled=true;check.onchange=()=>button.disabled=!check.checked;}
   button.onclick=async()=>{
    if(choice!=='验收通过，正式启用')return inputAction(button,{title:choice+' · 工程候选',description:p.title,fields:[{key:'note',label:'意见或原因（可留空）',multiline:true,required:false}],submitText:'记录验收意见',onSubmit:async({note})=>{await api('/candidates/'+row.id+'/decision',{decision:choice,note,manifest_hash:p.manifest_hash});await upgrades();$('notice').textContent='已记录验收意见。';}});
    if(button.disabled)return;button.disabled=true;try{await api('/candidates/'+row.id+'/decision',{decision:choice,note:'用户已核对本版本材料',manifest_hash:p.manifest_hash});await upgrades();$('notice').textContent='所验收的受限修复已启用；可打开新版页面核对。';}catch(error){$('notice').textContent=error.message;button.disabled=false;}
   };card.append(button);}
 }
 if(p.status==='enabled'){const rollback=el('button','恢复此候选启用前版本');rollback.onclick=()=>inputAction(rollback,{title:'恢复候选启用前版本',description:'恢复此候选修改前的文件？后续已有其他修改时会停止回滚。',fields:[],submitText:'确认恢复',onSubmit:async()=>{await api('/candidates/'+row.id+'/rollback',{manifest_hash:p.manifest_hash});await upgrades();$('notice').textContent='已回滚，并核对恢复后的文件。';}});card.append(rollback);}
 $('candidates').append(card);
 }
 if(!s.candidates.length)$('candidates').append(el('p','尚无工程候选；可手动准备固定文字修补，巡检只生成建议。'));
}
action('inspect',async()=>{await api('/inspect',{});await upgrades();});action('saveInspection',async()=>{await api('/inspection-settings',{enabled:$('inspectionEnabled').checked,minutes:Number($('inspectionMinutes').value)});await upgrades();});
const sections=['一页研究结论','商业模式与价值链','行业、竞争与市场边界','产品、地区、渠道与经营驱动','管理层与公司治理','财务质量与资本配置','SWOT 与 TOWS','估值与反向估值','失败路径与反对证据','跟踪指标与下一步研究','来源、假设与版本'];for(const t of sections)$('eSection').append(el('option',t));
for(const t of ['董事长、CEO、CFO及任期','持股、激励、稀释与利益冲突','历史承诺与实际兑现','并购、回购、分红和扩产回报','关联交易、审计与披露','核心人员变动与接班梯队','人才培养和创始人依赖'])$('eTopic').append(el('option',t));
let evidence=[],report=null,reportRevision=0,reportLoadRevision=0,reportHistoryRevision=0,reportLoading=false;
function invalidateReport(){reportRevision++;report=null;$('exportReport').disabled=true;$('exportSnapshot').disabled=true;$('printReport').disabled=true;$('reportOutput').replaceChildren(el('p','输入已改变，请重新生成报告。'));}
$('reportInput').oninput=invalidateReport;
action('loadReport',async()=>{
 const load=++reportLoadRevision,version=++reportRevision,query=$('reportCode').value,mode=$('reportMode').value;reportLoading=true;
 const current=()=>load===reportLoadRevision&&version===reportRevision&&query===$('reportCode').value&&mode===$('reportMode').value;
 try{
  const r=await fetch('/api/stock?query='+encodeURIComponent(query)+'&mode='+mode),s=await r.json();
  if(!current())return '公司或研究输入已改变，旧载入结果未覆盖本页；请按当前公司重新载入。';
  if(!r.ok)throw Error(s.detail||'数据获取失败');$('reportInput').value=JSON.stringify({stock:s,assumptions:s.default_assumptions||{},channel:{}},null,2);$('reportSource').textContent=`${s.name} · ${s.data_source} · 财报 ${s.report_date||'缺失'} · 行情 ${s.as_of||'缺失'}`;evidence=[];$('evidenceList').replaceChildren();invalidateReport();
 }catch(error){if(!current())return '公司或研究输入已改变，旧载入请求已忽略。';throw error;}
 finally{if(load===reportLoadRevision)reportLoading=false;}
});
action('addEvidence',async()=>{if(!$('eClaim').value.trim()||!$('eSource').value.trim())throw Error('主张和来源必填');evidence.push({section:$('eSection').value,management_topic:$('eTopic').value,claim:$('eClaim').value,source:$('eSource').value,as_of:$('eDate').value,kind:'用户提供，待核验',mechanism:$('eMechanism').value,variable:$('eVariable').value,indicator:$('eIndicator').value,falsifier:$('eFalsifier').value});$('evidenceList').replaceChildren();evidence.forEach((e,i)=>{const n=item(e.section,e.claim+' · '+e.source),b=el('button','移除此条');b.onclick=()=>{const index=evidence.indexOf(e);if(index>=0)evidence.splice(index,1);n.remove();invalidateReport();};n.append(b);$('evidenceList').append(n);});invalidateReport();});
action('buildReport',async()=>{
 if(reportLoading)return '公司正在载入，请等待完成后再生成报告。';
 const p=JSON.parse($('reportInput').value),version=++reportRevision;
 const stale='报告已按提交时输入保存，当前研究已改变，旧报告未覆盖本页；可在本机已保存报告中查看。';
 let created;
 try{created=await api('/report',{...p,evidence});}catch(error){if(version!==reportRevision)return '研究输入已改变，旧报告请求的错误未覆盖当前研究；请按当前输入重新生成。';throw error;}
 if(version===reportRevision){report=created;window.renderChatMarkdown($('reportOutput'),report.markdown);$('exportReport').disabled=false;$('exportSnapshot').disabled=false;$('printReport').disabled=false;}
 try{await reportHistory();}catch(error){return (version!==reportRevision?stale:'报告已生成并保存。')+' 历史列表刷新失败：'+error.message;}
 if(version!==reportRevision)return stale;
});
action('exportReport',async()=>{if(!report)throw Error('请先生成报告');download('IDOS-report-'+report.company.code+'.md',report.markdown,'text/markdown');});$('printReport').onclick=()=>window.print();
action('exportSnapshot',async()=>{if(!report)throw Error('请先生成报告');download('IDOS-snapshot-'+report.company.code+'.json',report);});
async function reportHistory(){const version=++reportHistoryRevision,rows=await api('/records/report');if(version!==reportHistoryRevision)return;$('reportHistory').replaceChildren();if(!rows.length){$('reportHistory').append(el('p','本机尚无已保存的公司报告。请先载入公司并点击“生成可复核报告”。'));return;}for(const r of rows){const p=r.payload,n=item((p.company.name||p.company.code)+' · '+p.created_at,'快照版本 '+p.version.slice(0,12)),b=el('button','查看已保存版本');b.onclick=()=>{reportRevision++;report={...p,id:r.id};window.renderChatMarkdown($('reportOutput'),p.markdown);$('exportReport').disabled=false;$('exportSnapshot').disabled=false;$('printReport').disabled=false;$('reportSource').textContent='正在查看历史报告，内容保持原版本；新建报告须重新核对输入。';};n.append(b);$('reportHistory').append(n);}}

const example={capital:1000000,currency:'CNY',horizon:'12个月',basis:'虚构演示：不是用户组合或真实预测',cash_weight:.6,cash_reserve:.2,loss_budget:.1,company_cap:.15,sector_cap:.5,country_cap:1,liquidity_cap:.1,holdings:[{code:'DEMO-A',sector:'消费',country:'中国',weight:.4}],target:{code:'DEMO-B',sector:'消费',country:'中国'},scenarios:[{name:'消费共同下行（虚构）',source:'人为演示假设，未校准',losses:{'DEMO-A':.2},target_loss:.4}]};
action('riskExample',async()=>{window.riskEditor.load(example);$('riskOutput').replaceChildren(el('p','已载入虚构样品，尚未计算。'));});$('riskInput').oninput=()=>$('riskOutput').replaceChildren(el('p','输入已改变，旧结果已清除。'));
action('importRisk',async()=>{window.riskEditor.load(JSON.parse($('riskInput').value));$('riskOutput').replaceChildren();});
action('calculateRisk',async()=>{
 const input=window.riskEditor.read(),version=window.riskEditor.revision?.();
 const stale=()=>window.riskEditor.revision?.()!==version;
 const ignored='组合输入已改变，旧计算结果已忽略；请核对后重新计算。';
 let r;try{r=await api('/position',input);}catch(error){if(stale())return ignored;throw error;}
 if(stale())return ignored;
 $('riskOutput').replaceChildren(item('新增仓位可行区间：0–'+(r.additional_weight_range[1]*100).toFixed(2)+'%',r.note),el('p','限制来自：'+r.binding_constraints.join('、')));details($('riskOutput'),'共同压力损失、约束、敏感性及输入',r);
});
$('reviewForm')?.addEventListener('submit',event=>event.preventDefault());
action('freeze',async()=>{const draft=window.IDOSReviewDraft?.capture();for(const id of ['fPrediction','fTolerance'])if(!$(id).value.trim())throw Error('预测值与容忍误差必填');await api('/records/forecast',{thesis:$('fThesis').value,metric:$('fMetric').value,target_period:$('fPeriod').value,due_at:$('fDue').value+'T23:59:59+08:00',prediction:Number($('fPrediction').value),error_tolerance:Number($('fTolerance').value),source:$('fSource').value,model_version:$('fVersion').value,evaluation:$('fEvaluation').value,data_snapshot:$('fSnapshot').value});window.IDOSReviewDraft?.markSubmitted(draft);try{await forecasts();}catch(error){throw Error('研究判断已冻结，但列表刷新失败：'+error.message+'。请刷新查看已保存记录，勿重复冻结。');}});
let forecastListRevision=0;
async function forecasts(){
 const version=++forecastListRevision;let rows;
 try{rows=await api('/records/forecast');}catch(error){if(version!==forecastListRevision)return;throw error;}
 if(version!==forecastListRevision)return;$('forecasts').replaceChildren();
 for(const r of rows){
  const p=r.payload,n=item(p.target_period+' · '+p.thesis,p.outcome?'已结算，绝对误差 '+p.outcome.abs_error:'已冻结，复核时间 '+p.due_at);
  details(n,'不可覆盖的原始预测及结算记录',p);
  if(!p.outcome){
   const b=el('button','到期登记实际结果');b.type='button';b.disabled=new Date(p.due_at)>new Date();
   b.onclick=async()=>{
    if(b.disabled)return;b.disabled=true;let settled=false;
    try{
     await window.IDOSInputDialog.open({title:'登记实际结果',description:p.target_period+' · '+p.thesis+'；原始预测保留，结算结果不能覆盖。',submitText:'保存实际结果',
      fields:[{key:'actual',label:'实际值',type:'number'},{key:'source',label:'实际值来源'},{key:'vintage',label:'实际值版本 / 发布日期'},{key:'attribution',label:'错误归因（可选）',required:false}],
      onSubmit:async values=>{await api('/records/forecast/'+r.id,{actual:Number(values.actual),source:values.source,vintage:values.vintage,attribution:values.attribution});
       // The write has completed. A read failure must not keep the dialog open
       // asking the user to repeat an immutable settlement.
       settled=true;b.disabled=true;b.textContent='实际结果已保存';
       try{await forecasts();$('notice').textContent='实际结果已保存，原始预测和结算记录保留。';}
       catch(error){$('notice').textContent='实际结果已保存，但列表刷新失败：'+error.message+'。请刷新查看已结算记录，勿重复登记。';}
      }});
    }catch(error){$('notice').textContent=error.message;}
    finally{b.disabled=settled||!!p.outcome||new Date(p.due_at)>new Date();if(b.isConnected&&!b.disabled)b.focus();}
   };
   n.append(b);
  }
  $('forecasts').append(n);
 }
}
let feedbackInputRevision=0,memoryInputRevision=0;
for(const id of ['feedbackCategory','feedbackText'])for(const type of ['input','change'])$(id).addEventListener(type,()=>feedbackInputRevision++);
for(const id of ['memoryText','memoryConfirm'])for(const type of ['input','change'])$(id).addEventListener(type,()=>memoryInputRevision++);
action('saveFeedback',async()=>{
 const payload={category:$('feedbackCategory').value,text:$('feedbackText').value},version=feedbackInputRevision;
 await api('/records/feedback',payload);
 if(version===feedbackInputRevision&&payload.category===$('feedbackCategory').value&&payload.text===$('feedbackText').value){$('feedbackText').value='';return '本条反馈已保存。';}
 return '本条反馈已保存；保存期间的新输入已保留，尚未提交。';
});
action('saveMemory',async()=>{
 const payload={text:$('memoryText').value,confirmed:$('memoryConfirm').checked},version=memoryInputRevision;
 await api('/records/memory',payload);
 const unchanged=version===memoryInputRevision&&payload.text===$('memoryText').value&&payload.confirmed===$('memoryConfirm').checked;
 if(unchanged){$('memoryText').value='';$('memoryConfirm').checked=false;}
 const message=unchanged?'本条记忆已保存。':'本条记忆已保存；保存期间的新输入已保留，尚未提交。';
 try{await memories();}catch(error){return message+' 列表刷新失败：'+error.message+'。请刷新查看已保存记录，勿重复保存本条。';}
 return message;
});
let memoryListRevision=0;
async function memories(){
 const version=++memoryListRevision;let rows;
 try{rows=await api('/records/memory');}catch(error){if(version!==memoryListRevision)return;throw error;}
 if(version!==memoryListRevision)return;$('memories').replaceChildren();
 for(const r of rows){const n=item('已确认 · '+r.updated_at,r.payload.text);for(const kind of ['编辑','删除']){const b=el('button',kind);b.onclick=()=>inputAction(b,kind==='删除'?{title:'删除长期记忆',description:'删除这条长期记忆？删除后无法恢复。',fields:[],submitText:'确认删除',onSubmit:async()=>{await api('/records/memory/'+r.id,{delete:true});await memories();}}:{title:'修改长期记忆',description:'仅在你确认保存后更新；不会自动发送给 AI。',fields:[{key:'text',label:'记忆内容',value:r.payload.text,multiline:true,maxLength:8000}],submitText:'确认保存',onSubmit:async({text})=>{await api('/records/memory/'+r.id,{text,confirmed:true});await memories();}});n.append(b);}$('memories').append(n);}
}
try{const handoff=JSON.parse(sessionStorage.getItem('idos-report-input')||'null');if(handoff){$('reportInput').value=JSON.stringify(handoff,null,2);$('reportSource').textContent='来自研究页面的发送时输入快照，请核对后生成。';sessionStorage.removeItem('idos-report-input');}}catch(_){}
async function checkLocalService(){
 const target=$('localHealth');if(!target)return;
 try{
  const res=await fetch('/api/health',{cache:'no-store',signal:AbortSignal.timeout(6000)});
  if(!res.ok)throw Error('offline');
  const data=await res.json(),s=data.service||{};
  const login=s.login_shortcut==null?'':s.login_shortcut?' · 已检测到 Windows 登录启动快捷方式':' · 未检测到登录启动快捷方式';
  const watch=s.monitor==='active'?'最近健康检查 '+localTime(s.last_check):s.monitor==='stale'?'健康检查记录已过期':'尚未确认后台监测';
  target.textContent='本机服务可连接 · '+watch+login+'。关闭电脑后停止运行。';
 }catch{target.textContent='暂时无法连接本机服务。请先保留输入，稍后重试。若未恢复，可双击 start_idos.cmd 启动。';}
}
checkLocalService();setInterval(()=>{if(!document.hidden)checkLocalService();},60000);
Promise.allSettled([upgrades(),forecasts(),memories(),reportHistory()]).then(rs=>{const bad=rs.find(r=>r.status==='rejected');if(bad)$('notice').textContent=bad.reason.message;});
})();
