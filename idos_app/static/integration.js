if(window.echarts)echarts.registerTheme("idos-fresh",{color:["#5378d9","#a18cc8","#79a6df","#becaf0","#657897","#c5b5df"]});
/* Same-origin navigation and industry model cards; existing analysis remains intact. */
function renderIndustryModels(result){
  const root=document.getElementById("industryModels");
  if(!root)return;
  root.replaceChildren();
  const valuationPage=document.getElementById("industryValuationModels");
  if(valuationPage)valuationPage.replaceChildren();
  if(!result)return;
  const make=(tag,text,cls)=>{const n=document.createElement(tag);n.textContent=text;if(cls)n.className=cls;return n;};
  const card=make("section","","card industry-model-card");
  card.append(make("h3","行业数学估值 · "+result.category));
  const genericUnavailable=CURRENT?.valuation?.model==="NONE";
  card.append(make("p","逐项检查可计算性，并区分主要方法与辅助比较。数值为研究假设下的每股估值，不是已校准的目标价概率。","msg"));
  if(result.currency!==result.quote_currency)card.append(make("p",`估值使用 ${result.currency}，行情使用 ${result.quote_currency}。未自动换汇，不能直接相减判断涨跌空间。`,"msg"));
  const grid=make("div","","kpis");
  for(const m of result.models||[]){const box=make("div","","kpi");box.append(make("div",m.model+(m.role?" · "+m.role:""),"label"));box.append(make("div",m.status==="ok"?Number(m.value).toFixed(2)+" "+result.currency:m.status==="not_applicable"?"不适用":"待补计算条件","val"));if(m.suitability_reason)box.append(make("p",m.suitability_reason,"sub"));if(m.status!=="ok"&&m.reason)box.append(make("p",m.reason,"msg"));box.append(make("p",m.basis||m.formula||"","sub"));grid.append(box);}
  card.append(grid);
  window.renderResearchDetails?.(card,result);
  for(const warning of result.warnings||[])card.append(make("p",warning,"msg"));
  if(result.provenance?.bank_model_note)card.append(make("p",result.provenance.bank_model_note,"msg"));
  if(result.provenance?.assumption_basis)card.append(make("p",result.provenance.assumption_basis,"msg"));
  const link=make("a","调整行业模型假设 →","btn");link.href="/?code="+encodeURIComponent(CURRENT?.data?.code||"")+"#valuation";card.append(link);root.append(card);
  if(valuationPage)valuationPage.replaceChildren(card.cloneNode(true));
  if(genericUnavailable){
    const selection=document.getElementById("selection");
    selection.replaceChildren(make("p","本次估值结果及适用理由见上方模型卡片；币种不一致时，保留财报币种结果，不生成与行情混用的分布。","msg"));
  }
}
window.addEventListener("DOMContentLoaded",()=>{
  const query=new URLSearchParams(location.search),code=query.get("code");
  if(code){document.getElementById("codeInput").value=code;}
  if(query.get("mode")==="quick")document.querySelector('#modeSeg button[data-v="quick"]').click();
  // Full expert/AI work stays on the explicit Start analysis button.
  if(code&&query.get("run")==="1"&&query.get("mode")==="quick")analyze();
});
