/* Research attempts and historical snapshots remain distinct from live valuation. */
(() => {
 const make=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;return n;};
 window.renderReportControls=(root,report,options)=>{
  const card=make('section');card.className='report-controls';
  const status=make('p','已保存的研究快照；选择历史版本不会替换当前行情和估值。');status.setAttribute('role','status');
  const actions=make('div');actions.className='report-actions';card.append(actions,status);
  if(report.version&&report.company?.code){const business=make('a','商业画布、市场规模与三阶段 UE →');business.href='/analysis?'+new URLSearchParams({tab:'report',code:report.company.code,version:report.version})+'#businessWorkspace';actions.append(business);}
  let request=0;
  if(report.version&&report.company?.code){for(const [label,format] of [['导出本版 Word','docx'],['导出本版 PDF','pdf']]){const button=make('button',label);button.onclick=async()=>{button.disabled=true;try{const response=await fetch(options.api+'/api/stock/report/'+format,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:report.company.code,version:report.version})});if(!response.ok){const error=await response.json();throw Error(error.detail||'导出失败');}const url=URL.createObjectURL(await response.blob()),link=make('a');link.href=url;link.download=`IDOS_${report.company.code}_${report.version.slice(0,12)}.${format}`;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);status.textContent='已导出所选报告快照，没有更新或重新生成观点。';}catch(error){status.textContent=error.message;}finally{button.disabled=false;}};actions.append(button);}}
  const active=()=>card.isConnected&&options.isCurrent();
  const fetchReport=async(path,body)=>{
   const id=++request;status.textContent=!body?'正在读取保存的报告…':path.endsWith('/resume')?'正在继续未完成步骤，已完成步骤将复用；这次会调用 AI。':'正在重新采集公司原文并生成研究；本次会调用 AI，结果返回后保存为新版本。';
   try{const response=await fetch(options.api+path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:undefined);
    const result=await response.json();if(!active()||id!==request)return;
    if(!response.ok)throw Error(result.detail||'请求未完成');options.onReport(result);
   }catch(error){if(active()&&id===request)status.textContent=error.message;}
  };
  for(const [label,mode] of [['最新尝试','latest_attempt'],['最近结构完整版本','latest_reviewable']]){
   const b=make('button',label);b.onclick=()=>fetchReport('/api/research/company-report/latest?code='+encodeURIComponent(options.code)+'&mode='+mode);actions.append(b);
  }
  const history=make('button','历史版本');const list=make('div');list.hidden=true;card.append(list);
  history.onclick=async()=>{
   list.hidden=!list.hidden;if(list.hidden)return;list.textContent='正在读取版本目录…';
   try{const response=await fetch(options.api+'/api/research/company-report/versions?code='+encodeURIComponent(options.code));const result=await response.json();if(!active())return;
    if(!response.ok)throw Error(result.detail||'目录暂不可用');list.replaceChildren();
    for(const row of result.versions||[]){const b=make('button',`${row.created_at||'日期未知'} · ${row.complete?'结构完整，观点待核验':'仍有缺口'} · ${row.pipeline_version||'旧流程'}`);
     b.onclick=()=>fetchReport('/api/research/company-report/version?code='+encodeURIComponent(options.code)+'&version='+encodeURIComponent(row.version));list.append(b);}
    if(!result.versions?.length)list.textContent='尚无历史报告';
   }catch(error){if(active())list.textContent=error.message;}
  };actions.append(history);
  const ai=report.ai||{};
  if(ai.generation_status==='needs_materials'){
   const notice=make('section');notice.className='report-controls';notice.setAttribute('role','status');
   notice.append(make('h3','研究尚未生成：没有取得可用的公司原文'),make('p',ai.reason||'本次只取得目录或新闻摘要，尚未启动公司研究与 SWOT/TOWS。'));
   for(const failure of (report.collection?.failures||[]).slice(0,4))notice.append(make('p',`${failure.source}：${failure.reason}`));
   if(report.research_pack_id){const retry=make('button','重新采集并生成报告（调用 AI）');retry.onclick=()=>{retry.disabled=true;fetchReport('/api/research/company-report',{...(report.collection?._request||{}),pack_id:report.research_pack_id,use_ai:true}).finally(()=>retry.disabled=false);};notice.append(retry);}
   card.prepend(notice);
  }
  if(report.version&&report.company?.code){const tracking=make('details');tracking.append(make('summary','冻结关键研究判断，供到期复盘（最多三项）'),make('p','填写可观察指标及数值，确认后与本报告版本绑定；到期提醒不调用 AI，实际结果需要核验后登记。'));
   const form=make('form'),fields={};
   for(const [key,label,type] of [['thesis','研究判断','text'],['metric','观察指标','text'],['prediction','预计数值','number'],['unit','单位（如亿元、%）','text'],['error_tolerance','允许绝对误差（同单位）','number'],['target_period','指标所属期间','text'],['due_at','复核日期','date'],['source','计划核对的原始来源','text'],['falsifier','什么结果会推翻判断','text']]){const labelNode=make('label',label+'：'),input=make('input');input.type=type;input.required=true;if(type==='number')input.step='any';if(key==='error_tolerance')input.min='0';fields[key]=input;labelNode.append(input);form.append(labelNode,make('br'));}
   const confirm=make('input');confirm.type='checkbox';confirm.required=true;const confirmLabel=make('label','我确认上述口径与条件，并冻结本次判断');confirmLabel.prepend(confirm);const submit=make('button','确认并冻结');submit.type='submit';const outcome=make('p');form.append(confirmLabel,submit,outcome);
   form.onsubmit=async(event)=>{event.preventDefault();submit.disabled=true;try{const payload=Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.value]));payload.prediction=Number(payload.prediction);payload.error_tolerance=Number(payload.error_tolerance);payload.due_at=new Date(payload.due_at+'T23:59:59').toISOString();payload.evaluation='按预设指标同期间同单位核对绝对误差，并复核推翻条件';Object.assign(payload,{code:report.company.code,version:report.version,confirmed:confirm.checked});const response=await fetch(options.api+'/api/studio/report-forecast',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const data=await response.json();if(!response.ok)throw Error(data.detail||'未能冻结');outcome.textContent='已冻结。可在研究工作台的预测复盘中查看与登记实际值。';form.reset();}catch(error){outcome.textContent=error.message;}finally{submit.disabled=false;}};
   tracking.append(form);card.append(tracking);}
  if(report.quality_gate?.checks){const gate=make('details');gate.append(make('summary','研究审阅条件与缺口'),make('p',report.quality_gate.note));
   for(const check of report.quality_gate.checks)gate.append(make('p',`${check.passed?'已有基础材料':'待补'}：${check.name}`));
   if(report.quality_gate.strategy_missing?.length)gate.append(make('p','SWOT/TOWS 单独缺项：'+report.quality_gate.strategy_missing.join('、')));card.append(gate);}
  if(report.research_pack_id){const deep=make('button','按专题深入研究（调用 AI）');deep.onclick=()=>{deep.disabled=true;fetchReport('/api/research/company-report',{pack_id:report.research_pack_id,...(report.collection?._request||{}),research_mode:'deep',use_ai:true}).finally(()=>deep.disabled=false);};actions.append(deep);card.append(make('p','深入模式分开研究竞争、增长、管理层与财务，最多 10 个 AI 步骤；单步可能重试。失败可继续，已完成步骤复用。'));}
  const pdfs=(report.collection?.documents||[]).filter(d=>d.pages_total);
  if(pdfs.length){const detail=make('details');detail.append(make('summary','全文读取与页码覆盖'));
   for(const doc of pdfs){detail.append(make('h4',doc.title),make('p',`原文 ${doc.pages_total} 页 · 文字提取 ${doc.pages_parsed??'旧版未记录'} 页 · 本轮送给 AI ${doc.pages_supplied?.length??'未记录'} 页（非整页通读） · OCR／失败 ${doc.pages_unread?.length??'未记录'} 页`),make('p',doc.extraction_note));
    const input=make('input');input.type='number';input.min='1';input.max=String(doc.pages_total);input.value=String(doc.pages_supplied?.[0]||1);input.setAttribute('aria-label','PDF页码');const b=make('button','查看原页文字（不调用AI）'),out=make('pre');out.style.whiteSpace='pre-wrap';b.onclick=async()=>{try{const r=await fetch(options.api+'/api/research/document/'+encodeURIComponent(doc.content_hash)+'/page/'+Number(input.value));const j=await r.json();out.textContent=r.ok?j.text||j.status:j.detail;}catch(e){out.textContent=e.message;}};detail.append(input,b,out);
   }card.append(detail);}
  if(ai.can_resume&&ai.research_run_id){const b=make('button','继续失败步骤（调用 AI）');b.onclick=()=>{b.disabled=true;fetchReport('/api/research/company-report/resume',{code:options.code,run_id:ai.research_run_id}).finally(()=>{b.disabled=false;});};actions.append(b);}
  const names={running:'上次运行中断或尚在进行',complete:'步骤已完成，结论仍需核验',failed:'执行失败，可继续',pending:'等待执行',blocked:'前置步骤未完成'};
  if(ai.stages?.length){const detail=make('details');detail.open=!!ai.can_resume;detail.append(make('summary','研究步骤与失败原因'));
   for(const stage of ai.stages)detail.append(make('p',`${stage.label||stage.key}：${names[stage.status]||stage.status}${stage.reused?'（复用已保存成果）':''}${stage.reason?' · '+stage.reason:''}`));card.append(detail);}
  if(ai.candidate_claims?.length){const d=make('details');d.append(make('summary',`已保留 ${ai.candidate_claims.length} 条待复核 SWOT`),make('p','复核尚未完成，以下不是通过核验的研究结论，也不会用于生成 TOWS。'));
   for(const e of ai.candidate_claims)d.append(make('p',`${e.swot_type||''}：${e.claim||''}`),make('blockquote',e.supporting_quote||''));card.append(d);}
  if(report.question_coverage?.length){const d=make('details');d.append(make('summary','研究问题与材料覆盖'));
   for(const topic of report.question_coverage){d.append(make('h4',topic.topic),make('p',topic.question),make('p',topic.status),make('p','需要回答：'+(topic.required||[]).join('；')),make('p','不能据此下结论：'+topic.invalid_shortcut));
    d.append(make('p','已选材料：'+((topic.documents||[]).map(x=>x.title||x.id).join('；')||'尚无')));}
   card.append(d);}
  root.prepend(card);
 };
})();
