/* Read current form values on every send, never cache a prior company's context. */
(() => {
  const fields='code name sector currency valuation_currency financial_currency data_source report_date as_of price shares net_income revenue equity ebitda net_debt dps fcf ordinary_bvps roe payout_ratio default_assumptions user_overrides bank_model_source bank_model_report_date bank_model_note dividend_basis dcf_blocked_reason is_financial bank_model_roe field_provenance enterprise_valuation_blockers equity_bridge_adjustment minority_equity other_equity_instruments other_equity_distributions ordinary_income_adjustment valuation_model_blockers'.split(' ');
  const pick=s=>Object.fromEntries(fields.filter(k=>s[k]!==undefined).map(k=>[k,s[k]]));
  window.getChatPageContext=()=>{
    if(typeof currentStock!=='undefined'){
      if(!currentStock)return null;
      const stock=pick(currentStock);let a={},c={},error=null;
      try{
        for(const key of Object.keys(financial))delete stock[key];
        Object.assign(stock,readFields('f_',financial));stock.user_overrides=Object.keys(financial).filter(k=>(stock[k]??null)!==(currentStock[k]??null));
        const extra=document.getElementById('advancedParams').value.trim();
        a={...readFields('a_',assumptions),...(extra?JSON.parse(extra):{}),company_type:document.getElementById('companyType').value,simulate_tail:document.getElementById('simulateTail').checked,liquor_tier:document.getElementById('liquorTier').value,cashflow_factor:Number(document.getElementById('shock').value),cashflow_basis:document.getElementById('cashflowBasis').value};c=readFields('c_',channel);
      }catch(_){error='页面高级参数尚未填写为合法JSON，请修正后再计算。';}
      return{surface:"workbench",stock,assumptions:a,channel:c,dirty:!lastResult||!!error,revision, captured_at:new Date().toISOString(),error};
    }
    const reportSurface=document.body.classList.contains('report-only')||document.getElementById('pageReport')?.classList.contains('active');
    // Selection changes clear the saved report immediately. A failed or pending
    // read must not fall through to another company's current valuation.
    if(reportSurface&&(typeof DISPLAYED_REPORT==='undefined'||!DISPLAYED_REPORT?.version))return null;
    if(typeof DISPLAYED_REPORT!=='undefined'&&DISPLAYED_REPORT?.version&&reportSurface){
      const report=DISPLAYED_REPORT,company=report.company||{},saved=report.snapshot?.stock||{};
      const stock=pick({...saved,code:company.code,name:company.name,report_date:company.report_date,as_of:company.as_of});
      return{surface:'saved_report',stock,assumptions:{},channel:{},dirty:true,revision:report.version,captured_at:new Date().toISOString(),
        error:'当前是冻结历史报告，不能按实时行情重估；如需最新估值，请先查询实时数据。',
        legacy:{report_version:report.version,created_at:report.created_at,notice:'冻结历史研究，原文定位与模型复核均不等于独立证实',
          sections:(report.sections||[]).map(section=>({title:section.title,evidence:(section.evidence||[]).slice(0,3).map(e=>({claim:e.claim,source:e.source,as_of:e.as_of,mechanism:e.mechanism,falsifier:e.falsifier}))}))}};
    }
    if(typeof CURRENT!=='undefined'&&CURRENT?.data){
      const editor=typeof VALUATION_EDITOR!=='undefined'?VALUATION_EDITOR?.getContext?.():null;
      if(editor?.dirty||editor?.error)return {surface:'analysis',stock:pick(CURRENT.data),assumptions:editor.assumptions||{},channel:editor.channel||{},dirty:true,revision:JSON.stringify([CURRENT.research_pack_id,editor.assumptions,editor.channel]),captured_at:new Date().toISOString(),error:editor.error||'估值假设已编辑，尚未重算；当前显示的结果仍属于上次参数。请先应用假设。'};
      const iv=CURRENT.industry_valuation||CURRENT.valuation?.industry_valuation;
      // Legacy parameter edits are marked dirty by comparing each rendered input's initial value.
      const changed=[...document.querySelectorAll('#paramForms input')].some(el=>el.value!==el.defaultValue);
      const v=CURRENT.valuation||{};const legacy={model:v.model,selection:v.selection,scenarios:v.scenarios,dcf_inputs:v.dcf?.inputs,ddm_inputs:v.ddm?.inputs};
      const pending=Object.fromEntries([...document.querySelectorAll('#paramForms input')].map(el=>[el.id,el.value]));
      return{surface:"analysis",legacy:changed?null:legacy,legacy_pending:changed?pending:null,stock:pick(CURRENT.data),assumptions:CURRENT.valuation?.assumptions||iv?.assumptions||{},channel:CURRENT.valuation?.channel||iv?.input_channel||{},dirty:changed||!iv,revision:JSON.stringify([CURRENT.data.code,CURRENT.data.as_of,iv?.assumptions,changed]),captured_at:new Date().toISOString(),error:changed?'原版蒙特卡洛参数已编辑，尚未重算；请先点击页面重算，聊天不能把这些参数当成行业模型参数。':null};
    }
    return null;
  };
})();

window.addEventListener('DOMContentLoaded',()=>{const link=document.querySelector('.studio-link');if(link)link.addEventListener('click',()=>{const p=window.getChatPageContext?.();if(p?.stock&&!p.error)sessionStorage.setItem('idos-report-input',JSON.stringify({stock:p.stock,assumptions:p.assumptions,channel:p.channel}));});});
