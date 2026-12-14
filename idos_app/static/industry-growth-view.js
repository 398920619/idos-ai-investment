/* Company/report-bound industry evidence and growth-to-FCFF working paper. */
(function(g){'use strict';
 const names={bear:'悲观',base:'中性',bull:'乐观'},make=(tag,text)=>{const e=document.createElement(tag);if(text!=null)e.textContent=String(text);return e;};
 const number=v=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString('zh-CN',{maximumFractionDigits:2}):'待补',pct=v=>typeof v==='number'&&Number.isFinite(v)?(v*100).toFixed(2)+'%':'待补';
 function field(host,label,obj,key,change,numeric=false){const box=make('label',label),e=make(numeric?'input':'textarea');if(numeric){e.type='number';e.step='any';}else e.rows=2;e.value=obj[key]??'';e.oninput=()=>{obj[key]=numeric?(e.value===''?null:Number(e.value)):e.value;change();};box.append(e);host.append(box);}
 function select(host,label,obj,key,choices,change){const box=make('label',label),e=make('select');for(const [v,t]of choices){const o=make('option',t);o.value=v;e.append(o);}e.value=obj[key]||choices[0][0];e.onchange=()=>{obj[key]=e.value;change();};box.append(e);host.append(box);}
 function source(host,row,change){row.source||={kind:'assumption'};const d=make('details');d.append(make('summary','来源、原文与假设依据'));select(d,'性质',row.source,'kind',[['assumption','假设或待核验材料'],['reported','提供的披露值（仍需独立核验）']],change);for(const[k,t]of [['source','原始链接或文件页码'],['date','发布日期'],['quote','支持数值的原文'],['note','限制与假设说明']])field(d,t,row.source,k,change);host.append(d);}
 function editor(host,state,changed){
  if(state.company.template==='financial'){host.append(make('p','银行保险需按分业务规模与金融模型研究，本企业FCFF底稿不适用。'));return;}
  const data=state.industry_growth||{points:[],scenarios:{},replacement:{}};data.points||=[];data.scenarios||={};data.replacement||={};
  const change=()=>{state.industry_growth=data;changed();};
  const area=make('details');area.className='industry-growth-editor';area.append(make('summary','四 · 行业周期、市场CAGR与DCF增长推导'));host.append(area);
  if(!data.points.length){const load=make('button','查找已核对的公开行业参考');load.type='button';const note=make('p','当前资料须明确引入，不回填历史报告。');load.onclick=async()=>{load.disabled=true;try{const code=state.company.code,response=await fetch('/api/business/industry-reference?code='+encodeURIComponent(code));if(!response.ok)throw Error('参考接口暂不可用');const r=await response.json();if(!area.isConnected)return;if(!r.input){note.textContent='该公司尚无已核对行业序列，请补充同口径的官方或机构资料。';return;}if(data.points.length)throw Error('你已补充数据，请保留当前输入，勿覆盖。');state.industry_growth=r.input;changed();area.remove();editor(host,state,changed);}catch(e){note.textContent=e.message;}finally{load.disabled=false;}};area.append(load,note);}
  area.append(make('p','金额统一用完整币种单位（例如人民币元），同一底稿仅研究一个行业、地区与业务口径。集团收入与零售额须先对齐；未披露数据保留假设。比例均填小数，例如8%填0.08。'));
  const scope=make('div');scope.className='business-fields';for(const[k,t]of [['boundary','行业、产品、地区与客户边界'],['currency','币种，例如CNY'],['basis','金额口径，例如不含税出厂收入']])field(scope,t,data,k,change);field(scope,'基期公司同口径市场份额（0—1）',data,'base_share',change,true);area.append(scope);
  const confirm=make('label'),check=make('input');check.type='checkbox';check.checked=data.company_basis_confirmed===true;check.onchange=()=>{data.company_basis_confirmed=check.checked;change();};confirm.append(check,make('span','已核对行业与公司收入为同业务、同地区、同币种及同一净收入口径；允许用份额推导收入（仍需核验证据）'));area.append(confirm);
  const annual=make('section');area.append(annual);
  function points(){annual.replaceChildren();annual.append(make('h4','年度行业规模 · 历史实际、估计与外部预测分别标注'));
   data.points.forEach((r,i)=>{const card=make('section');card.className='business-detail-row';field(card,'年份',r,'year',change,true);field(card,'规模（完整金额）',r,'value',change,true);select(card,'数据性质',r,'kind',[['actual','提供的历史实际'],['historical_estimate','机构历史估算'],['estimate','估计值'],['forecast','外部机构预测']],change);source(card,r,change);const del=make('button','移除此年份');del.type='button';del.onclick=()=>{data.points.splice(i,1);change();points();};card.append(del);annual.append(card);});
   const add=make('button','增加行业规模年份');add.type='button';add.disabled=data.points.length>=40;add.onclick=()=>{data.points.push({year:null,value:null,kind:'estimate',source:{kind:'assumption'}});change();points();};annual.append(add);
  }points();
  const life=make('details');life.append(make('summary','生命周期、景气、护城河与实践检验'));
  for(const[k,t]of [['lifecycle','长期生命周期判断（允许无法定位或阶段区间）'],['lifecycle_basis','阶段依据：渗透率、需求、进入退出等，附日期与来源'],['cycle_basis','短期景气：订单、价格、库存、利用率的实际读数与趋势'],['counter_evidence','与当前判断相反的证据'],['moat','同行比较：质量、成交溢价、复购、单位成本、转换成本；附来源'],['competition','竞争份额与产业链利润分布；资源控制与替代风险'],['policy','政策状态、生效日、公司业务暴露与收入成本传导'],['watch','下次检查日期、观察指标与推翻条件']])field(life,t,data,k,change);area.append(life);
  for(const[key,title]of Object.entries(names)){
   const s=data.scenarios[key]||{years:[]};data.scenarios[key]=s;s.years||=[];const panel=make('details');panel.append(make('summary',title+' · 逐年收入与FCFF'));area.append(panel);
   field(panel,'行业增长、份额、利润率、投入及终局持续性的证据与反证',s,'basis',change);source(panel,s,change);
   const terms=make('div');terms.className='business-fields';for(const[k,t]of [['discount_rate','WACC（例如0.10）'],['terminal_growth','永续增长率（例如0.02，不能照搬行业高增长）'],['terminal_roic','终局新增投入资本回报率（例如0.12）']])field(terms,t,s,k,change,true);panel.append(terms);
   const rows=make('section');panel.append(rows);
   function years(){rows.replaceChildren();for(const[rIndex,r]of s.years.entries()){const card=make('details');card.open=true;card.append(make('summary','预测年 '+(r.year||'待填')));const fields=make('div');fields.className='business-stage-fields';for(const[k,t]of [['year','年份（紧接最新实际年且连续）'],['market_growth','行业当年增长率'],['share','公司市场份额'],['capacity_revenue','公司同年收入能力上限（可留空）'],['operating_margin','EBIT利润率'],['tax_rate','盈利现金税率'],['depreciation','折旧摊销金额'],['capex','资本开支金额（含维护与扩张）'],['delta_nwc','营运资金增加金额（回收填负）']])field(fields,t,r,k,change,true);card.append(fields);const remove=make('button','移除此预测年');remove.type='button';remove.onclick=()=>{s.years.splice(rIndex,1);change();years();};card.append(remove);rows.append(card);}
    const add=make('button','增加'+title+'预测年');add.type='button';add.disabled=s.years.length>=10;add.onclick=()=>{const actual=data.points.filter(r=>['actual','historical_estimate'].includes(r.kind)&&r.value!=null&&r.year).sort((a,b)=>a.year-b.year),last=s.years.at(-1);s.years.push({year:last?.year?last.year+1:actual.at(-1)?.year?actual.at(-1).year+1:null});change();years();};rows.append(add);
   }years();
  }
  const replacement=make('details');replacement.append(make('summary','新增购买＋存量替换需求（年度简化模型）'),make('p','适用于固定客户总体、渗透率不下降和稳定替换近似；收藏消费应另看新客与复购，不能机械套用替换周期。'));
  for(const[k,t]of [['customers','目标客户总数'],['old_penetration','期初渗透率'],['new_penetration','期末渗透率'],['replacement_years','平均替换周期（年）'],['price','单次净收入']])field(replacement,t,data.replacement,k,change,true);source(replacement,data.replacement,change);area.append(replacement);
 }
 function table(host,headers,rows){const wrap=make('div');wrap.style.overflowX='auto';const t=make('table');t.className='tbl';const head=make('tr');headers.forEach(x=>head.append(make('th',x)));t.append(head);for(const row of rows){const tr=make('tr');row.forEach(x=>tr.append(make('td',x)));t.append(tr);}wrap.append(t);host.append(wrap);}
 function chart(host,lines,title,currency){
  const valid=lines.filter(l=>l.rows.length);if(!valid.length)return;
  const rows=valid.flatMap(l=>l.rows),years=rows.map(r=>r.year),values=rows.map(r=>r.value);const minYear=Math.min(...years),maxYear=Math.max(...years),lo=Math.min(0,...values),hi=Math.max(1,...values),colors=['#446fc2','#8962b5','#647b92','#b48135','#527e96','#7566ac'];
  const svg=(tag,attrs,text)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const[k,v]of Object.entries(attrs||{}))e.setAttribute(k,String(v));if(text!=null)e.textContent=text;return e;};
  const figure=make('figure'),plot=svg('svg',{viewBox:'0 0 760 300',role:'img','aria-label':title});plot.style.width='100%';plot.style.height='auto';const x=y=>75+(y-minYear)/Math.max(1,maxYear-minYear)*650,y=v=>245-(v-lo)/(hi-lo)*210;
  for(let i=0;i<4;i++){const v=lo+(hi-lo)*i/3;plot.append(svg('line',{x1:75,x2:725,y1:y(v),y2:y(v),stroke:'#dde4ef'}),svg('text',{x:68,y:y(v)+4,'text-anchor':'end','font-size':12},v.toLocaleString('zh-CN',{notation:'compact',maximumFractionDigits:1})));}
  [...new Set(years)].sort((a,b)=>a-b).forEach(v=>plot.append(svg('text',{x:x(v),y:270,'text-anchor':'middle','font-size':12},v)));
  valid.forEach((l,i)=>{let last=null;for(const r of l.rows){if(last&&r.year===last.year+1)plot.append(svg('line',{x1:x(last.year),y1:y(last.value),x2:x(r.year),y2:y(r.value),stroke:colors[i%colors.length],'stroke-width':2,'stroke-dasharray':l.dashed?'6 4':''}));const p=svg('circle',{cx:x(r.year),cy:y(r.value),r:4,fill:colors[i%colors.length]});p.append(svg('title',{},l.label+' '+r.year+'：'+number(r.value)));plot.append(p);last=r;}});
  figure.append(plot,make('figcaption',title+' · '+currency+'；'+valid.map(l=>l.label+(l.dashed?'（虚线条件值）':'')).join(' / ')+'。缺年不连线，准确金额见表。'));host.append(figure);
 }
 function render(host,result){const r=result.industry_growth;if(!r)return;const d=r.input,area=make('section');area.className='industry-growth-result';host.append(area);area.append(make('h3','行业规模 → 份额 → 收入 → 现金流'),make('p',(d.boundary||'行业边界待补')+' · '+(d.currency||'币种待补')+' · '+(d.basis||'口径待补')));
  area.append(make('p','长期阶段：'+(d.lifecycle||'尚未定位')+'；依据：'+(d.lifecycle_basis||'待补证据')),make('p','短期景气：'+(d.cycle_basis||'待补订单、量价和库存读数')));
  const phases=make('div');phases.style.display='grid';phases.style.gridTemplateColumns='repeat(4,minmax(0,1fr))';phases.style.gap='6px';
  for(const label of ['导入','成长','成熟','收缩/转型']){const cell=make('div',label),selected=Boolean(d.lifecycle_basis&&d.lifecycle?.includes(label));cell.style.padding='12px 6px';cell.style.border='1px solid #cbd5e6';cell.style.borderRadius='8px';cell.style.background=selected?'#e6e2f6':'#f2f5fa';if(selected)cell.append(make('small',' · 研究定位，待检验'));phases.append(cell);}area.append(phases,make('p','阶段带是研究框架；行业增长、产品热度与短期景气分别检验，未用示意S曲线冒充真实预测。'));
  for(const h of r.history)area.append(make('p',h.from+'—'+h.to+'年历史市场CAGR：'+pct(h.cagr)+'。端点法，不能代表中间每年同速增长。'));
  const history=(d.points||[]).filter(p=>['actual','historical_estimate'].includes(p.kind)&&p.value!=null).map(p=>({year:p.year,value:p.value}));
  if(r.external_forecast_cagr){const c=r.external_forecast_cagr;area.append(make('p',c.from+'—'+c.to+'年外部预测端点CAGR：'+pct(c.cagr)+'；不直接等于公司现金流增长。'));}
  const lines=[{label:'历史值（含机构估算，待核验）',rows:history},{label:'外部预测（来源原值）',dashed:true,rows:d.points.filter(p=>p.kind==='forecast'&&p.value!=null).map(p=>({year:p.year,value:p.value}))},...Object.entries(r.scenarios).map(([k,s])=>({label:names[k],dashed:true,rows:s.rows.length?[...history.slice(-1),...s.rows.map(p=>({year:p.year,value:p.market}))]:[]}))];chart(area,lines,'行业规模与情景路径',d.currency);
  table(area,['年份','行业规模','性质','原始来源'],d.points.map(p=>[p.year,number(p.value),{actual:'提供的历史实际',historical_estimate:'机构历史估算',estimate:'估计',forecast:'外部预测'}[p.kind],p.source?.source||'待补']));
  for(const s of Object.values(r.scenarios)){if(!s.rows.length)continue;const card=make('details');card.open=s.label==='中性';card.append(make('summary',s.label+'：行业CAGR '+pct(s.market_cagr)+' → 公司收入CAGR '+pct(s.revenue_cagr)),make('p',s.basis||'情景依据待补'));table(card,['年份','行业规模','份额','公司收入','FCFF','折现值'],s.rows.map(p=>[p.year,number(p.market),pct(p.share),number(p.revenue),number(p.fcff),number(p.present_value)]));card.append(make('p','条件企业价值：'+number(s.enterprise_value)+' '+d.currency+'；终值现值占比：'+pct(s.terminal_pv_fraction)+'。尚未扣净债务或转为每股价格。'));chart(card,[{label:'FCFF',dashed:true,rows:s.rows.filter(p=>p.fcff!=null).map(p=>({year:p.year,value:p.fcff}))}],'逐年自由现金流',d.currency);for(const i of s.issues)card.append(make('p',i));area.append(card);}
  if(r.replacement)area.append(make('p','新增购买 '+number(r.replacement.new_units)+' ＋ 替换 '+number(r.replacement.replacement_units)+'；年度销售额 '+number(r.replacement.annual_sales)+'。未重复乘渗透率，退出与年龄分布尚未建模。'));
  for(const[k,t]of [['counter_evidence','反证'],['moat','同行与护城河'],['competition','竞争和行业利润分布'],['policy','政策传导'],['watch','实践检验']])area.append(make('p',t+'：'+(d[k]||'尚缺材料')));
  for(const i of r.issues)area.append(make('p',i));
 }
 g.IDOSIndustryGrowth={editor,render,chart};
})(typeof window!=='undefined'?window:globalThis);
