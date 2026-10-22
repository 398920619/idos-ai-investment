(()=>{
  'use strict';
  const byId=id=>document.getElementById(id),button=byId('reloadMacro'),status=byId('macroStatus');
  let snapshot=null,report=null,loading=0,scenarioRequest=0;
  async function json(url,options){const response=await fetch(url,{cache:'no-store',...options});const result=await response.json();if(!response.ok)throw Error(result.detail||'请求未完成');return result;}
  function emptyRolling(outlook){return {display_year:outlook.years?.[0]||new Date().getFullYear(),series:['cn_gdp','us_gdp','cn_cpi','us_cpi'].map(id=>({id,country:id.startsWith('cn')?'中国':'美国',name:(id.startsWith('cn')?'中国':'美国')+(id.endsWith('gdp')?'GDP':'CPI'),metric:id.endsWith('gdp')?'GDP':'CPI',frequency:id.endsWith('gdp')?'quarterly':'monthly',annual:[],current_year:[],path:[],validation:[],limitations:['宏观快照本次未取得，未重新生成统计结果']})),history:[]};}
  function setPresets(data){
    const box=byId('macroPresets');box.replaceChildren();
    for(const [name,preset] of Object.entries(data.presets||{})){const b=document.createElement('button');b.type='button';b.textContent=name;b.title=preset.desc||'';b.onclick=()=>{for(const [id,k] of [['macroGdp','gdp_delta'],['macroCpi','cpi_delta'],['macroRate','rate_bp'],['macroFx','fx_pct']])byId(id).value=preset.inputs?.[k]??0;byId('macroScenarioForm').requestSubmit();};box.append(b);}
  }
  async function load(){
    const request=++loading;button.disabled=true;status.textContent='正在读取宏观快照与机构出版物参照，不调用AI…';
    const [dashboard,reference]=await Promise.allSettled([json('/api/economy/dashboard'),json('/api/economy/outlook')]);
    if(request!==loading)return;
    const outlook=reference.status==='fulfilled'?reference.value:{};
    try{
      if(dashboard.status==='fulfilled'){
        snapshot=dashboard.value;if(!snapshot.rolling_forecast)throw Error('本机服务尚未加载滚动预测，请核对运行版本');
        window.IDOSMacroView.render(byId('macroReader'),snapshot.rolling_forecast,snapshot.forecast_refresh,outlook);
        window.IDOSMacroDashboard.render(snapshot);setPresets(snapshot);
        status.textContent='已读取。同一份宏观快照集中展示；季度路径、历史检验与修订单独切换。'+(reference.status==='rejected'?'机构参照未取得：'+reference.reason.message:'机构出版物已标注发布日期，尚未核对的年份不会补造。');
      }else if(reference.status==='fulfilled'){
        snapshot=null;window.IDOSMacroView.render(byId('macroReader'),emptyRolling(outlook),{},outlook);byId('macroObservation').textContent='本次未取得宏观观察，未将旧缓存展示为当前结果。';byId('macroTransmission').textContent='本次未取得行业矩阵。';byId('macroPresets').replaceChildren();status.textContent='本次宏观观察读取失败：'+dashboard.reason.message+'。仍可阅读已收录的机构出版物，未生成新统计预测。';
      }else throw dashboard.reason;
    }catch(error){snapshot=null;byId('macroReader').textContent='本次未取得完整宏观结果，未更新预测。';byId('macroObservation').textContent='宏观观察本次未取得。';byId('macroTransmission').textContent='行业矩阵本次未取得。';byId('macroPresets').replaceChildren();status.textContent='未完成：'+error.message;}finally{button.disabled=false;}
  }
  byId('macroScenarioForm').onsubmit=async event=>{
    event.preventDefault();const current=++scenarioRequest,run=byId('macroScenarioRun');run.disabled=true;byId('macroScenarioStatus').textContent='按条件重算研究映射，不调用AI…';
    const body={gdp_delta:Number(byId('macroGdp').value),cpi_delta:Number(byId('macroCpi').value),rate_bp:Number(byId('macroRate').value),fx_pct:Number(byId('macroFx').value),name:byId('macroCompany').value.trim(),sector:byId('macroSector').value.trim()};
    try{const result=await json('/api/economy/scenario',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(current!==scenarioRequest)return;byId('macroScenarioResult').innerHTML=window.IDOSMacroDashboard.scenarioHtml(result);byId('macroScenarioStatus').textContent='条件映射已完成，未修改公司估值、年度预测或仓位。';}catch(error){if(current===scenarioRequest)byId('macroScenarioStatus').textContent=error.message;}finally{run.disabled=false;}
  };
  byId('macroScenarioReset').onclick=()=>{scenarioRequest++;for(const id of ['macroGdp','macroCpi','macroRate','macroFx'])byId(id).value='0';byId('macroScenarioResult').replaceChildren();byId('macroScenarioStatus').textContent='条件已重置。';};
  function showReport(value){report=value;if(window.renderChatMarkdown)window.renderChatMarkdown(byId('macroReportOutput'),value.markdown||'');else byId('macroReportOutput').textContent=value.markdown||'';byId('macroReportStatus').textContent=(value.status==='partial'?'有缺口的保存快照':'保存快照')+' · '+(value.created_at||'时间未记录')+'；机构参照不等于已实现数据。';byId('macroReportExport').disabled=!value.markdown;}
  byId('macroReportBuild').onclick=async()=>{const b=byId('macroReportBuild');b.disabled=true;byId('macroReportStatus').textContent='读取快照、生成并保存宏观报告，不调用AI…';try{showReport(await json('/api/economy/report',{method:'POST'}));}catch(error){byId('macroReportStatus').textContent='未完成：'+error.message;}finally{b.disabled=false;}};
  byId('macroReportRead').onclick=async()=>{try{showReport(await json('/api/economy/report/latest'));}catch(error){byId('macroReportStatus').textContent=error.message;}};
  byId('macroReportExport').onclick=()=>{if(!report?.markdown)return;const url=URL.createObjectURL(new Blob([report.markdown],{type:'text/markdown;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='IDOS-宏观报告-'+String(report.created_at||'保存版本').slice(0,10)+'.md';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);};
  const parameters=new URLSearchParams(location.search);byId('macroCompany').value=(parameters.get('name')||'').slice(0,80);byId('macroSector').value=(parameters.get('sector')||'').slice(0,80);
  button.onclick=load;load();
})();
