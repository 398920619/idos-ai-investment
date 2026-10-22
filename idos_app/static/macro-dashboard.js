/* Observation and conditional transmission views; no forecast fitting or AI. */
(function(root){
  'use strict';
  const escape=v=>String(v==null?'':v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const number=v=>typeof v==='number'&&Number.isFinite(v)?v.toFixed(2):'未取得';
  const link=(url,label)=>/^https?:\/\//i.test(url||'')?`<a href="${escape(url)}" target="_blank" rel="noopener noreferrer">${escape(label)}</a>`:escape(label);
  const table=(headers,rows,cls='')=>`<div class="macro-table"><table class="mini-table ${cls}"><thead><tr>${headers.map(h=>'<th>'+escape(h)+'</th>').join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
  const state=v=>({live:'已从接口取得，待核对口径',retrieved_unverified:'已获取，尚未独立核验',official_fallback:'官方备用接口',stale_cache:'旧缓存',fallback:'内置历史回退',unavailable:'未取得'})[v]||v||'未提供';
  const betaClass=v=>typeof v!=='number'?'':v>0?'macro-positive':v<0?'macro-negative':'macro-zero';
  const signed=v=>typeof v==='number'&&Number.isFinite(v)?(v>0?'+':'')+number(v):'未取得';

  const finite=v=>typeof v==='number'&&Number.isFinite(v);
  const periods=t=>(t?.rows||[]).map(r=>r.period).filter(Boolean).join('、')||'观察期未取得';
  function clockChartHtml(c={},options={}){
    const g=c.trend_evidence?.gdp||{},i=c.trend_evidence?.cpi||{};
    const region=String(c.region||''),growthBasis=['中国','CN'].includes(region)?'GDP累计同比':['美国','US'].includes(region)?'实际GDP季度环比折年率':'GDP（口径未记录）';
    const endPeriod=t=>t.rows?.at(-1)?.period||'观察期未取得';
    const levels=`<div class="macro-clock-levels"><span>保存水平 · ${escape(growthBasis)} <b>${finite(c.growth)?number(c.growth)+'%':'未取得'}</b> · ${escape(endPeriod(g))}</span><span>CPI同比 <b>${finite(c.inflation)?number(c.inflation)+'%':'未取得'}</b> · ${escape(endPeriod(i))}（窗口末月）</span></div>`;
    const growthValid=g.status==='available'&&finite(c.growth_change_pp),inflationValid=i.status==='available'&&finite(c.inflation_change_pp);
    const proposedExtent=Math.max(.5,...[c.growth_change_pp,c.inflation_change_pp].filter(finite).map(Math.abs))*1.25;
    const scaleValid=finite(proposedExtent),extent=scaleValid?proposedExtent:.625;
    const valid=growthValid&&inflationValid&&scaleValid;
    const threshold=.1,band=threshold/extent*100;
    const top=valid?50-c.inflation_change_pp/extent*50:50;
    const point=valid?`<span class="macro-clock-point" data-clock-point data-clock-label-position="${top<25?'below':'above'}" style="left:${50+c.growth_change_pp/extent*50}%;top:${top}%" title="${escape(c.region)}：增长变化 ${signed(c.growth_change_pp)}；通胀变化 ${signed(c.inflation_change_pp)} 个百分点"><span>${escape(c.region)}</span></span>`:'';
    const reason=valid?'当前位置由本次可用窗口计算；未保存可比历史位置时不补画移动轨迹。':!scaleValid?'变化数值超出可稳定绘图范围，请核对原始输入。':[!growthValid?'增长：'+(g.reason||(g.status==='available'?'变化不是有效有限数值':'日期完整的有效资料未取得')):'',!inflationValid?'通胀：'+(i.reason||(i.status==='available'?'变化不是有效有限数值':'日期完整的有效资料未取得')):''].filter(Boolean).join('；');
    return `<figure class="macro-clock-figure${options.compact?' macro-clock-compact':''}" data-clock-valid="${valid}" aria-label="${escape(c.region||'地区')}增长与通胀动量。${valid?'增长变化'+signed(c.growth_change_pp)+'，通胀变化'+signed(c.inflation_change_pp)+'个百分点。':'缺少有效资料，未定位。'}"><figcaption><b>${escape(c.region||'地区')}</b><span>${escape(valid?(c.phase_label||c.phase||'方向待核对'):'资料不足，暂不定位')}</span></figcaption><div class="macro-clock-y-label">通胀动能变化 ↑</div><div class="macro-clock-plot"><span class="macro-quadrant q-top-left">增长下行<br>通胀上行</span><span class="macro-quadrant q-top-right">增长上行<br>通胀上行</span><span class="macro-quadrant q-bottom-left">增长下行<br>通胀下行</span><span class="macro-quadrant q-bottom-right">增长上行<br>通胀下行</span><span class="macro-clock-band macro-clock-band-x" style="left:${50-band/2}%;width:${band}%"></span><span class="macro-clock-band macro-clock-band-y" style="top:${50-band/2}%;height:${band}%"></span><span class="macro-clock-axis axis-x"></span><span class="macro-clock-axis axis-y"></span><span class="macro-clock-limit limit-positive">+${number(extent)}</span><span class="macro-clock-limit limit-negative">−${number(extent)}</span><span class="macro-clock-origin">0</span>${point}${valid?'':'<span class="macro-clock-unavailable">未定位</span>'}</div><div class="macro-clock-x-label">← 增长减速　增长动能变化（百分点）　增长加速 →</div><div class="macro-clock-values"><span>增长 <b>${growthValid&&scaleValid?signed(c.growth_change_pp):'未取得有效值'}</b> 个百分点</span><span>通胀 <b>${inflationValid&&scaleValid?signed(c.inflation_change_pp):'未取得有效值'}</b> 个百分点</span></div>${levels}<p class="macro-viz-caption">灰色带：±0.1个百分点描述性横盘区，并非统计显著性。</p><details class="macro-clock-evidence"><summary>观察窗口与定位依据</summary><p>增长：${escape(periods(g))}<br>${escape(g.method||'方法未取得')}；${link(g.source,'来源')}</p><p>通胀：${escape(periods(i))}<br>${escape(i.method||'方法未取得')}；${link(i.source,'来源')}</p><p>${escape(reason)}</p></details></figure>`;
  }

  function clocksHtml(data){
    const clocks=(data.clock||[]).map(c=>clockChartHtml(c)).join('');
    return `<h2>中美经济时钟 · 增长 × 通胀动量</h2><p class="macro-viz-caption">两国按各自口径并排观察，不比较点的远近。增长放缓不等于衰退，通胀回落不等于物价下降。</p><div class="macro-clock-grid">${clocks||'<p>本次没有可用的趋势资料，未生成位置。</p>'}</div>`;
  }

  function observationsHtml(data){
    const snapshots=Object.entries(data.snapshot||{}).map(([region,values])=>'<section><h3>'+escape(region)+'</h3>'+Object.entries(values).map(([name,value])=>'<p>'+escape(name)+'：<b>'+number(value)+'</b></p>').join('')+'</section>').join('');
    const rows=Object.entries(data.field_provenance||{}).map(([name,p])=>'<tr>'+[name,link(p.source,p.source||'未提供'),p.observation_period||'未提供',p.published_at||'未提供',p.fetched_at||'未提供',state(p.status)].map((v,i)=>'<td>'+(i===1?v:escape(v))+'</td>').join('')+'</tr>');
    const clocks=(data.clock||[]).map(c=>{
      const evidence=Object.entries(c.trend_evidence||{}).map(([name,t])=>`<details><summary>${escape(name)} · ${escape(t.direction||'无法判断')}</summary><p>${escape(t.reason||t.method)} · ${escape(t.threshold_note||'')}</p><p>前窗口均值 ${number(t.previous_mean)}%；后窗口均值 ${number(t.recent_mean)}%；变化 ${signed(t.change_pp)} 个百分点。</p>${table(['目标观察期','数值'],(t.rows||[]).map(r=>'<tr><td>'+escape(r.period)+'</td><td>'+number(r.value)+'%</td></tr>'))}<p>来源：${link(t.source,t.source||'未提供')}</p></details>`).join('');
      return `<details><summary>${escape(c.region)} · 趋势计算明细</summary><p>${escape(c.logic||'历史不足，不能判断趋势')}</p><p class="muted">${escape(c.method||'方法未提供')}</p>${evidence}</details>`;
    }).join('');
    const p=data.us_policy||{};
    return `${clocksHtml(data)}<details><summary>当前数值、来源和趋势计算明细</summary><div class="macro-observations">${snapshots}</div><p class="muted">本次抓取 ${escape(data.as_of||'未知')}；不同指标观察期不同，不能把抓取时间当作发布日期。</p>${table(['字段','来源','观察期','发布时间','获取时间','状态'],rows)}${clocks}<p>未核验、回退和过期状态如实保留；数值非空不等于已完成独立核验。</p></details><h3>美国政策事实</h3><p>${escape(p.published_at||'发布日期未取得')} · ${escape(p.action||'本次未取得')}<br>${escape(p.statement||p.note||'请核对官方公告')}</p>${link(p.source,'官方公告')}<p class="macro-viz-caption">政策事实独立于趋势象限；最新政策行动以上述公告为准。</p>`;
  }

  function transmissionHtml(data){
    const factors=['gdp','cpi','rate','fx'];
    const maxBeta=Math.max(1,...Object.values(data.betas||{}).flatMap(b=>factors.map(f=>finite(b[f])?Math.abs(b[f]):0)));
    const rows=Object.entries(data.betas||{}).map(([industry,b])=>`<tr><td>${escape(industry)}</td>${factors.map(f=>'<td class="'+betaClass(b[f])+'"'+(finite(b[f])?' style="--beta-strength:'+(.12+Math.abs(b[f])/maxBeta*.65).toFixed(3)+'"':'')+'>'+signed(b[f])+'</td>').join('')}</tr>`);
    const shocks=(data.shock_map||[]).map(s=>'<tr><td>'+escape(s.event)+'</td><td>'+escape((s.good||[]).join('、')||'未列明')+'</td><td>'+escape((s.bad||[]).join('、')||'未列明')+'</td><td>'+escape(s.logic)+'</td></tr>');
    return `<h3>行业 × 因子 β 热图</h3><p><span class="macro-positive">蓝色：β&gt;0，同向</span> · <span class="macro-negative">紫色：β&lt;0，反向</span> · 浅灰：β=0；色深表示绝对值，格内保留数值。</p><p>颜色不能直接解释为受益或受损。方向取决于 β × 因子变动；冲击反向时影响方向也反转。</p>${table(['行业','GDP +1个百分点','CPI +1个百分点','利率 +100基点','人民币贬值 +1%'],rows,'macro-beta')}<p class="macro-note">当前系数来自产品方案设定，未经历史回归及样本外校准。这是条件研究工具，不是实测预测能力。</p><details><summary>常见冲击的研究假说与传导限制</summary>${table(['宏观条件','可能正向的行业线索','可能负向的行业线索','传导机制待核验'],shocks)}<p>行业线索仍需用公司的收入、成本、融资币种及套保验证，不自动生成买卖判断。</p></details>`;
  }

  function scenarioHtml(result){
    const inputs=result.inputs||{};
    const impacts=(result.industry_impacts||[]).map(r=>'<tr><td>'+escape(r.industry)+'</td><td class="'+betaClass(r.impact)+'">'+signed(r.impact)+'</td><td>'+escape(Object.entries(r.contribution||{}).map(([k,v])=>k+' '+signed(v)).join('；'))+'</td></tr>');
    const cross=(result.cross_asset||[]).map(r=>'<tr><td>'+escape(r.asset)+'</td><td class="'+betaClass(r.delta)+'">'+signed(r.delta)+'</td><td>'+escape(r.logic)+'</td></tr>');
    const stock=result.stock;
    const stockHtml=stock?`<h3>指定公司：${escape(stock.name||stock.sector)}</h3><p>行业匹配 ${escape(stock.matched)} · 条件映射数值 ${signed(stock.impact_pct)}。行业匹配不等于公司实际业务暴露，不直接作为收益率或折现率调整。</p>`:'';
    return `<p class="macro-note">固定研究规则的条件映射；未经收益回测。此处数值不能解释为未来12个月收益率预测。</p><p>输入：GDP ${signed(inputs.gdp_delta)} 个百分点；CPI ${signed(inputs.cpi_delta)} 个百分点；利率 ${signed(inputs.rate_bp)} 基点；人民币贬值 ${signed(inputs.fx_pct)}%。</p><p>描述性象限 ${escape(result.phase_label||result.phase)}；规则权重 ${escape(Object.entries(result.phase_weights||{}).map(([k,v])=>k+'×'+v).join('、'))}。</p>${stockHtml}${table(['行业','条件映射数值','各因子贡献（规则单位）'],impacts)}<h3>跨资产规则对照</h3>${table(['资产','条件映射数值','规则解释'],cross)}<details><summary>政策经验乘数（未校准）</summary><p>${escape(result.policy?.note||'未提供')}</p><p>以上数值是产品研究假设，不是对现实政策效果的识别。</p></details>`;
  }

  function render(data){
    document.getElementById('macroObservation').innerHTML=observationsHtml(data);
    document.getElementById('macroTransmission').innerHTML=transmissionHtml(data);
  }
  root.IDOSMacroDashboard={render,observationsHtml,transmissionHtml,scenarioHtml,betaClass,clockChartHtml,clocksHtml};
  if(typeof module!=='undefined'&&module.exports)module.exports=root.IDOSMacroDashboard;
})(typeof window!=='undefined'?window:globalThis);
