if(window.echarts)echarts.registerTheme("idos-fresh",{color:["#5378d9","#a18cc8","#79a6df","#becaf0","#657897","#c5b5df"]});
/* Same-origin navigation and industry model cards; existing analysis remains intact. */
function renderIndustryModels(result){
  const roots=[document.getElementById('industryModels'),document.getElementById('industryValuationModels')].filter(Boolean);
  for(const root of roots){
    root.replaceChildren();if(!result)continue;
    const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
    const card=make('section',null,'card industry-model-card');
    const models=result.models||[],count=models.filter(m=>m.status==='ok').length;
    card.append(make('h3','模型适用性与数据缺口 · '+result.category),make('p',`${count} / ${models.length} 项模型可计算。展开某一项查看理由；不同模型不作简单平均。`,'msg'));
    window.IDOSResearchReview?.render(card,result);window.IDOSResearchReview?.summary(card,result);window.IDOSResearchReview?.sensitivity(card,result);
    const list=make('div',null,'model-list');
    for(const m of models){
      const row=make('details'),summary=make('summary',m.model);
      const amount=m.status==='ok'?(window.IDOSDisplay?.money(m.value,m.currency||result.currency,{perShare:true})??m.value+' '+(m.currency||result.currency)+'/股'):m.status==='not_applicable'?'当前业务不适用':'待补条件';
      summary.append(make('span',amount,'model-state'));row.append(summary);
      if(m.role||m.suitability_reason)row.append(make('p',[m.role,m.suitability_reason].filter(Boolean).join(' · ')));
      row.append(make('p',m.status==='ok'?(m.basis||m.formula||'查看模型参数及来源'):(m.reason||'条件尚不完整')));
      if(m.status!=='not_applicable'){
        window.IDOSValuationProgress?.renderBasis?.(row,m);
        const button=make('button',m.status==='ok'?'调整本次假设':'查看缺口与补充字段','btn sm');button.type='button';button.onclick=()=>openValuationEditor(m.model,m.status==='ok'?'assumptions':'fields');row.append(button);
      }
      const source=make('button','核对原始数据','btn sm');source.type='button';source.onclick=showDataSources;row.append(source);list.append(row);
    }
    card.append(list);
    const evidence=make('details');evidence.append(make('summary','情景、参数依据与模型推导'));window.renderResearchDetails?.(evidence,result);
    for(const warning of result.warnings||[])evidence.append(make('p',warning,'msg'));
    if(result.provenance?.bank_model_note)evidence.append(make('p',result.provenance.bank_model_note,'msg'));
    card.append(evidence);root.append(card);
  }
}
async function restoreAnalysisHandoff(requested){
  let handoff;try{handoff=JSON.parse(sessionStorage.getItem('idos-industry-handoff')||'null');}catch(_){return false;}
  if(!handoff?.code||!handoff.research_pack_id||(requested&&String(requested).toUpperCase()!==String(handoff.code).toUpperCase()))return false;
  if(!handoff.assumptions||Array.isArray(handoff.assumptions)||typeof handoff.assumptions!=='object'||!handoff.channel||Array.isArray(handoff.channel)||typeof handoff.channel!=='object')return false;
  const code=handoff.code,requestId=++ANALYZE_REQUEST;document.getElementById('codeInput').value=code;
  startAnalysisProgress(requestId,code,'quick');setAnalysisNotice('正在恢复上次研究快照与已应用假设，不刷新行情，也不调用 AI。');
  try{
    const response=await fetch(API+'/api/stock/recompute',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      code,research_pack_id:handoff.research_pack_id,assumptions:handoff.assumptions,channel:handoff.channel,
      simulation:handoff.simulation||{},model:handoff.model||null})});
    const result=await response.json();
    if(requestId!==ANALYZE_REQUEST||document.getElementById('codeInput').value.trim()!==code)return true;
    if(!response.ok)throw Error(result.detail||'快照恢复失败');
    if(result.data?.code!==code||result.research_pack_id!==handoff.research_pack_id)throw Error('返回的快照与公司不一致');
    result.analysis_mode='quick';
    result.research_report_error='已恢复估值快照。历史报告保留各自原始假设，可通过顶部“已保存报告”明确选择查看。';
    renderResult(result);setAnalysisNotice('已恢复上次使用的数据快照与假设；行情未刷新。保存报告仍保留各自原始版本。');
  }catch(error){if(requestId===ANALYZE_REQUEST)setAnalysisNotice('未能恢复上次研究：'+error.message+'。可点击开始分析重新载入。',true);}
  finally{if(requestId===ANALYZE_REQUEST)finishAnalysisProgress();}
  return true;
}
window.addEventListener("DOMContentLoaded",async()=>{
  const query=new URLSearchParams(location.search),code=query.get("code");
  if(query.get('tab')==='report')return;
  if(code){document.getElementById("codeInput").value=code;}
  if(query.get("mode")==="quick")document.querySelector('#modeSeg button[data-v="quick"]').click();
  if(await restoreAnalysisHandoff(code))return;
  // Full expert/AI work stays on the explicit Start analysis button.
  if(code&&query.get("run")==="1"&&query.get("mode")==="quick")analyze();
});
