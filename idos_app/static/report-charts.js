/* Read-only charts for one frozen report. No fitting, data fetch or AI. */
(function(root){
 'use strict';
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const finite=v=>typeof v==='number'&&Number.isFinite(v);
 const fmt=(v,digits=2)=>finite(v)?v.toLocaleString('zh-CN',{maximumFractionDigits:digits}):'未提供';
 const compact=v=>Math.abs(v)>=1e7?v.toExponential(1):fmt(v,Math.abs(v)<1?2:0);
 const labels={bear:'悲观',base:'基准',bull:'乐观',tail:'极端压力'};
 const parameters={growth:'预测期增长率',wacc:'加权资本成本',terminal_growth:'永续增长率',cost_equity:'股权资本成本',earnings_growth:'盈利增长率',sustainable_roe:'可持续 ROE',terminal_roe:'终局 ROE',peer_pe:'参考 PE',peer_pb:'参考 PB',peer_ps:'参考 PS',target_peg:'参考 PEG',peer_ev_ebitda:'参考 EV/EBITDA',cashflow_factor:'现金流系数',fcff:'自由现金流'};
 const para=v=>'<p class="rc-note">'+esc(v)+'</p>';
 const table=(heads,rows)=>'<div class="rc-table"><table><thead><tr>'+heads.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 const detail=(title,html)=>'<details class="rc-data"><summary>'+esc(title)+'</summary>'+html+'</details>';
 function extent(values){let lo=Math.min(0,...values),hi=Math.max(0,...values);if(lo===hi){lo-=1;hi+=1;}const pad=(hi-lo)*.08;return [lo<0?lo-pad:0,hi>0?hi+pad:0];}
 const text=(x,y,t,cls='',anchor='start')=>`<text x="${x}" y="${y}" class="${cls}" text-anchor="${anchor}">${esc(t)}</text>`;
 function axis(width,height,values,{left=95,right=20,top=24,bottom=38}={}){
  const [lo,hi]=extent(values),x=v=>left+(v-lo)/(hi-lo)*(width-left-right),count=width<500?3:5;
  let grid='';for(let i=0;i<count;i++){const v=lo+(hi-lo)*i/(count-1),at=x(v);grid+=`<line x1="${at}" x2="${at}" y1="${top}" y2="${height-bottom}" class="rc-grid"/>`+text(at,height-bottom+20,compact(v),'rc-tick',i===0?'start':i===count-1?'end':'middle');}
  return {x,left,right,top,bottom,grid};
 }
 const svg=(w,h,title,content)=>`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${esc(title)}"><title>${esc(title)}</title>${content}</svg>`;
 function scenarioRows(valuation={}){
  return (valuation.models||[]).map(m=>({model:m.model,currency:m.currency||valuation.currency,scenarios:(m.scenarios||[]).filter(s=>finite(s.value)&&(s.status==null||s.status==='ok')&&(!s.currency||s.currency===(m.currency||valuation.currency))).map(s=>({key:s.key,label:s.label||labels[s.key]||s.key,value:s.value})),status:m.status,reason:m.reason})).filter(m=>m.currency===valuation.currency&&m.scenarios.length);
 }
 function comparablePrice(valuation={}){return valuation.price_comparable===true&&Boolean(valuation.currency)&&valuation.currency===valuation.quote_currency&&finite(valuation.price)?valuation.price:null;}
 function scenarioHtml(valuation={},width=720){
  const rows=scenarioRows(valuation),currency=valuation.currency;
  if(!currency)return para('估值币种未记录，先核对币种后再绘制比较图。');
  if(!rows.length)return para('本版本没有可绘制的同币种情景结果；缺失值不会按零填入。');
  const quote=comparablePrice(valuation),values=rows.flatMap(r=>r.scenarios.map(s=>s.value));if(quote!=null)values.push(quote);
  const h=rows.length*58+64,a=axis(width,h,values,{left:width<480?90:110,right:20,top:18,bottom:38});let marks=a.grid;
  if(quote!=null)marks+=`<line x1="${a.x(quote)}" x2="${a.x(quote)}" y1="18" y2="${h-38}" class="rc-price"/>`;
  for(const [i,row] of rows.entries()){
   const y=34+i*58,main=row.scenarios.filter(s=>s.key!=='tail'),xs=main.map(s=>a.x(s.value));
   marks+=text(6,y+4,row.model,'rc-row-label');
   if(xs.length>1)marks+=`<line x1="${Math.min(...xs)}" x2="${Math.max(...xs)}" y1="${y}" y2="${y}" class="rc-range"/>`;
   for(const s of row.scenarios){const x=a.x(s.value),title=`${row.model} · ${s.label} ${fmt(s.value)} ${currency}/股`;
    marks+=s.key==='tail'?`<path d="M${x},${y-6}l6,6l-6,6l-6,-6Z" class="rc-tail"><title>${esc(title)}</title></path>`:`<circle cx="${x}" cy="${y}" r="${s.key==='base'?6:4}" class="rc-${['base','bear','bull'].includes(s.key)?s.key:'base'}"><title>${esc(title)}</title></circle>`;
   }
  }
  let html='<h3>各模型情景 · '+esc(currency)+'/股</h3>'+para('范围连接悲观、基准与乐观条件；菱形为极端压力。情景没有校准概率，不是置信区间，各模型不作简单平均。')+'<div class="rc-legend"><span class="rc-key rc-key-bear">○ 悲观</span><span class="rc-key rc-key-base">● 基准</span><span class="rc-key rc-key-bull">○ 乐观</span><span class="rc-key rc-key-tail">◆ 极端压力</span></div>'+svg(width,h,'同币种模型情景比较，单位'+currency+'/股',marks);
  html+='<div class="rc-base-values" aria-label="逐模型基准情景数值">'+rows.map(row=>{const base=row.scenarios.find(s=>s.key==='base');return '<p><strong>'+esc(row.model)+'</strong><span class="rc-base-value">'+(base?'基准 '+fmt(base.value)+' '+esc(currency)+'/股':'未保存基准情景')+'</span></p>';}).join('')+'</div>';
  if(quote!=null)html+=para('虚线为同币种现价 '+fmt(quote)+' '+currency+'/股。');
  else if(finite(valuation.price))html+=para('现价 '+fmt(valuation.price)+' '+(valuation.quote_currency||'币种未记录')+' 未与估值同轴展示：币种转换或可比性尚未核验。');
  html+=detail('查看逐情景数值',table(['模型','情景','条件估值（'+currency+'/股）'],rows.flatMap(r=>r.scenarios.map(s=>[r.model,s.label,fmt(s.value)]))));
  const unavailable=(valuation.models||[]).filter(m=>!rows.some(r=>r.model===m.model));if(unavailable.length)html+=para('未绘制：'+unavailable.map(m=>m.model+'（'+(m.reason||'没有可用情景或币种不一致')+'）').join('；'));
  return html;
 }
 function sensitivityHtml(model={},currency,width=720){
  if(!currency)return para('敏感性结果的币种未记录，核对后再绘图。');
  const rows=(model.sensitivity||[]).filter(s=>finite(s.delta)&&(!s.status||s.status==='ok'));
  if(!rows.length)return para('本模型没有保存可绘制的单变量敏感性结果。');
  const h=rows.length*58+64,a=axis(width,h,rows.map(r=>r.delta),{left:width<480?110:155,right:45,top:18,bottom:38});let content=a.grid+`<line x1="${a.x(0)}" x2="${a.x(0)}" y1="18" y2="${h-38}" class="rc-zero"/>`;
  rows.forEach((r,i)=>{const y=30+i*58,start=a.x(Math.min(0,r.delta)),end=a.x(Math.max(0,r.delta));content+=text(4,y,parameters[r.parameter]||r.parameter,'rc-row-label')+text(4,y+18,r.change||'变化未标注','rc-tick')+`<rect x="${start}" y="${y-9}" width="${Math.max(.8,end-start)}" height="14" class="${r.delta<0?'rc-down':'rc-up'}"><title>${esc((parameters[r.parameter]||r.parameter)+' '+r.change+'：每股差额 '+fmt(r.delta)+' '+currency)}</title></rect>`+text(r.delta>=0?end+5:a.x(0)+5,y+3,(r.delta>0?'+':'')+fmt(r.delta),'rc-value','start');});
  return '<h3>'+esc(model.model)+' · 哪项假设影响更大？</h3>'+para('横轴是本次单变量冲击带来的每股估值差额（'+currency+'）。各参数冲击幅度不同，不是统一标准化弹性；其他输入固定。')+svg(width,h,'单变量敏感性，每股估值变化'+currency,content)+detail('查看参数与重算数值',table(['参数','输入变化','重算估值','每股差额'],rows.map(r=>[parameters[r.parameter]||r.parameter,r.change,fmt(r.value),fmt(r.delta)])));
 }
 function cashflowHtml(model={},currency,width=720){
  if(!currency)return para('现金流的模型币种未记录，核对后再绘图。');
  const flows=(model.forecast_cashflows||[]).filter(r=>finite(r.year)&&finite(r.cashflow)&&finite(r.present_value));
  if(!flows.length)return para('本版本未保存逐年预测现金流，不从估值反推补造。');
  const left=width<480?70:85,right=16,top=20,bottom=46,h=260,max=Math.max(0,...flows.flatMap(r=>[r.cashflow,r.present_value])),min=Math.min(0,...flows.flatMap(r=>[r.cashflow,r.present_value]));let lo=min,hi=max;if(lo===hi)hi=lo+1;const y=v=>top+(hi-v)/(hi-lo)*(h-top-bottom),step=(width-left-right)/flows.length,bw=Math.min(22,step*.28);let content='';
  for(let i=0;i<4;i++){const v=lo+(hi-lo)*i/3,at=y(v);content+=`<line x1="${left}" x2="${width-right}" y1="${at}" y2="${at}" class="rc-grid"/>`+text(left-7,at+4,compact(v),'rc-tick','end');}
  const tickCount=Math.min(flows.length,Math.max(2,Math.floor((width-left-right)/55))),tickIndices=new Set(Array.from({length:tickCount},(_,i)=>Math.round(i*(flows.length-1)/Math.max(1,tickCount-1))));
  flows.forEach((r,i)=>{const cx=left+step*(i+.5);for(const [key,offset,cls] of [['cashflow',-bw-1,'rc-up'],['present_value',1,'rc-discounted']]){const v=r[key],base=y(0);content+=`<rect x="${cx+offset}" y="${Math.min(y(v),base)}" width="${bw}" height="${Math.max(.8,Math.abs(base-y(v)))}" class="${cls}"><title>${esc('预测第'+r.year+'年 · '+(key==='cashflow'?'现金流':'折现值')+' '+fmt(v)+' '+currency+'（模型金额）')}</title></rect>`;}if(tickIndices.has(i))content+=text(cx,h-24,'第'+r.year+'年','rc-tick',i===0?'start':i===flows.length-1?'end':'middle');});
  let html='<h3>DCF · 现金流与折现</h3>'+para('以下为固定假设下的预测年次，并非已发生经营数据。纵轴沿用模型金额 '+currency+'，未转换为亿元。')+'<div class="rc-legend"><span class="rc-key rc-key-base">■ 预测现金流</span><span class="rc-key rc-key-tail">■ 折现值</span></div>'+svg(width,h,'DCF逐年现金流及其折现值，模型金额'+currency,content);
  if(finite(model.terminal_share)&&model.terminal_share>=0&&model.terminal_share<=1){const terminal=model.terminal_share*100;html+='<div class="rc-terminal"><div class="rc-terminal-track" role="img" aria-label="'+esc('终值占企业价值'+fmt(terminal,1)+'%，预测期折现值占'+fmt(100-terminal,1)+'%')+'"><span style="width:'+(100-terminal)+'%"></span><span style="width:'+terminal+'%"></span></div><p>终值占企业价值 <strong>'+fmt(terminal,1)+'%</strong>；预测期折现值占 '+fmt(100-terminal,1)+'%。终值占比高意味着结果更依赖长期假设。</p></div>';}
  return html+detail('查看逐年现金流',table(['预测年次','现金流（模型金额）','折现值（模型金额）'],flows.map(r=>['第'+r.year+'年',fmt(r.cashflow),fmt(r.present_value)])));
 }
 function financialData(quality={}){
  const keys=['net_income_consolidated','ocf','capex'],names={net_income_consolidated:'合并净利润',ocf:'经营现金流',capex:'现金资本支出'},found={};
  for(const c of quality.cards||[])for(const row of c.inputs||[])if(keys.includes(row.key)&&finite(row.value)){if(found[row.key]&&JSON.stringify(found[row.key])!==JSON.stringify(row))return {reason:'同名财务输入存在冲突，暂不绘图，请先核对期间、币种和数值。'};found[row.key]=row;}
  const rows=keys.filter(k=>found[k]).map(k=>({...found[k],label:names[k]}));
  if(rows.length<2)return {reason:'尚未取得同口径利润与现金输入，暂不绘制财务对照。'};
  if(rows.some(r=>!r.currency||!r.period||!r.unit)||new Set(rows.map(r=>[r.currency,r.period,r.unit].join('|'))).size!==1)return {reason:'财务输入的期间、币种或单位不一致，先核对后再比较。'};
  if(rows.some(r=>/未声明|未知|待核验|未核验|未确认|不明|待确认/.test(String(r.unit))))return {reason:'财务金额的单位或缩放尚未确认，暂不绘制同尺度对照；先核对原始财报的金额单位。',pendingInputs:rows};
  return {rows,currency:rows[0].currency,period:rows[0].period,unit:rows[0].unit};
 }
 function financialHtml(quality={},width=720){
  const data=financialData(quality);if(!data.rows)return para(data.reason)+(data.pendingInputs?detail('查看待核验输入与原单位',table(['项目','保存输入','期间','币种与单位'],data.pendingInputs.map(r=>[r.label,fmt(r.value),r.period,r.currency+' · '+r.unit]))):'');
  const h=data.rows.length*50+65,a=axis(width,h,data.rows.map(r=>r.value),{left:width<480?100:130,right:20,top:16,bottom:38});let content=a.grid;
  data.rows.forEach((r,i)=>{const y=30+i*50,x=a.x(Math.min(0,r.value)),end=a.x(Math.max(0,r.value));content+=text(4,y+4,r.label,'rc-row-label')+`<rect x="${x}" y="${y-10}" width="${Math.max(.8,end-x)}" height="18" class="rc-up"><title>${esc(r.label+' '+fmt(r.value)+' '+data.currency+' · '+data.unit)}</title></rect>`;});
  return '<h3>利润与现金 · 同期对照</h3>'+para(data.period+' · '+data.currency+' · '+data.unit+'。只展示保存输入，不推断历史改善，也不拆造差额原因。')+svg(width,h,'同期利润、经营现金流和现金资本支出；'+data.unit,content)+detail('查看原始数值与单位',table(['项目','保存输入','期间','币种与单位'],data.rows.map(r=>[r.label,fmt(r.value),r.period,r.currency+' · '+r.unit])));
 }
 function responsive(host,renderer){
  let width=0;const paint=()=>{const measured=Math.round(host.clientWidth||640),next=Math.max(280,measured);if(next===width)return;width=next;host.innerHTML=renderer(next);};paint();
  const observer=typeof ResizeObserver!=='undefined'?new ResizeObserver(paint):null;observer?.observe(host);
  return {destroy(){observer?.disconnect();}};
 }
 function mountValuation(host,valuation={}){
  const controllers=[];
  const currencies=[...new Set([valuation.currency,...(valuation.models||[]).filter(m=>m.status==='ok').map(m=>m.currency||valuation.currency)].filter(Boolean))];
  for(const currency of currencies){
   const scenarios=document.createElement('section');scenarios.className='report-chart';host.append(scenarios);
   const models=(valuation.models||[]).filter(m=>(m.currency||valuation.currency)===currency);
   const group={...valuation,currency,models,price_comparable:currency===valuation.currency?valuation.price_comparable:models.some(m=>m.price_comparable===true)};
   controllers.push(responsive(scenarios,w=>scenarioHtml(group,w)));
  }
  const available=(valuation.models||[]).filter(m=>(m.currency||valuation.currency)&&(m.sensitivity||[]).some(s=>finite(s.delta)));
  if(available.length){const section=document.createElement('section');section.className='report-chart';const label=document.createElement('label');label.textContent='敏感性模型 ';const select=document.createElement('select');select.setAttribute('aria-label','敏感性模型');for(const [i,m] of available.entries()){const option=document.createElement('option');option.value=String(i);option.textContent=m.model+' · '+(m.currency||valuation.currency);select.append(option);}label.append(select);const canvas=document.createElement('div');section.append(label,canvas);host.append(section);let current=0,controller=responsive(canvas,w=>sensitivityHtml(available[current],available[current].currency||valuation.currency,w));select.onchange=()=>{current=Number(select.value);controller.destroy();canvas.replaceChildren();controller=responsive(canvas,w=>sensitivityHtml(available[current],available[current].currency||valuation.currency,w));};controllers.push({destroy(){controller.destroy();}});}
  const dcf=(valuation.models||[]).find(m=>m.model==='DCF'&&m.forecast_cashflows?.length);if(dcf){const section=document.createElement('section');section.className='report-chart';host.append(section);controllers.push(responsive(section,w=>cashflowHtml(dcf,dcf.cashflow_calculation?.currency||dcf.calculation_currency||dcf.currency||valuation.currency,w)));}
  return {destroy(){controllers.forEach(c=>c.destroy());}};
 }
 function mountFinancial(host,quality){host.classList.add('report-chart');return responsive(host,w=>financialHtml(quality,w));}
 root.IDOSReportCharts={scenarioRows,comparablePrice,scenarioHtml,sensitivityHtml,cashflowHtml,financialData,financialHtml,mountValuation,mountFinancial};
 if(typeof module!=='undefined'&&module.exports)module.exports=root.IDOSReportCharts;
})(typeof window!=='undefined'?window:globalThis);
