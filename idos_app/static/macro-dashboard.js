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
  const endPeriod=t=>t.rows?.at(-1)?.period||'观察期未取得';
  const percent=(metric, value)=>finite(value)?value.toFixed(metric.digits??2)+(metric.label.includes('指数')?'':'%'):'未取得';
  function observationHtml(metric){
    const previous=metric.previous_period&&finite(metric.previous_value)
      ? `<small>前值 ${escape(metric.previous_period)} · ${percent(metric,metric.previous_value)}</small>` : '';
    return `<div class="macro-clock-reading"><span>${link(metric.source,metric.label)}</span>
      <b>${percent(metric,metric.value)}</b><small>${escape(metric.period||'观察期未取得')}${metric.status==='stale_cache'?' · 缓存':''}${metric.published_at?' · 发布 '+escape(metric.published_at):''}</small>${previous}</div>`;
  }
  function evidenceHtml(signal){
    const change=finite(signal.change_pp)
      ? `<p>前窗口 ${number(signal.previous_mean)}% → 后窗口 ${number(signal.recent_mean)}%，变化 ${signed(signal.change_pp)} 个百分点。</p>` : '';
    return `<p>${escape(signal.reason||signal.method||'方法未取得')} · ${link(signal.source,'数据来源')}</p>${change}
      ${signal.rows?.length?table(['观察期','数值'],signal.rows.map(r=>`<tr><td>${escape(r.period)}</td><td>${number(r.value)}%</td></tr>`)):''}`;
  }
  function monthlyHeadline(c, mom){
    const general=c.observations?.find(row=>row.label==='总体CPI季调环比');
    if(general?.status==='stale_cache'||!/^\d{4}-\d{2}$/.test(general?.period||'')||!finite(general.value))return '';
    const month=Number(general.period.slice(-2));
    const level=general.value>0?'物价继续上涨':general.value<0?'物价环比下降':'物价环比持平';
    const previous=general.previous_value;
    const slowdown=general.value>0&&finite(previous)&&previous>general.value?'，单月涨幅放缓':'';
    const trend=mom?.status==='available'&&mom.change_pp>.1?'，近三个月平均涨速回升':'';
    return month+' 月'+level+slowdown+trend;
  }
  function axisReading(axis, label, valid, change){
    const value=valid?`<button type="button" class="macro-axis-reading" data-clock-evidence="${axis}"
      aria-label="查看${escape(label)} ${signed(change)} 个百分点的计算依据">${signed(change)}</button>`:'<b>未取得有效值</b>';
    return `<span>${axis==='gdp'?'横轴':'纵轴'} ${value} 个百分点</span>`;
  }
  function clockChartHtml(c={},options={}){
    const g=c.trend_evidence?.gdp||{},i=c.trend_evidence?.cpi||{};
    const region=String(c.region||'');
    const growthBasis=c.growth_basis||(['中国','CN'].includes(region)?'GDP累计同比':['美国','US'].includes(region)?'实际GDP季度环比折年率':'GDP（口径未记录）');
    const inflationBasis=c.inflation_basis||'CPI同比';
    const gap=c.inflation_yoy_gap;
    const levels=c.observations?.length ?
      `<div class="macro-clock-levels macro-clock-readings">${c.observations.map(observationHtml).join('')}</div>` :
      `<div class="macro-clock-levels"><span>保存水平 · ${escape(growthBasis)} <b>${finite(c.growth)?number(c.growth)+'%':'未取得'}</b> · ${escape(endPeriod(g))}</span><span>CPI同比 <b>${finite(c.inflation)?number(c.inflation)+'%':'未取得'}</b> · ${escape(endPeriod(i))}（窗口末月）</span></div>`;
    const growthValid=g.status==='available'&&finite(c.growth_change_pp),inflationValid=i.status==='available'&&finite(c.inflation_change_pp);
    const proposedExtent=Math.max(.5,...[c.growth_change_pp,c.inflation_change_pp].filter(finite).map(Math.abs))*1.25;
    const scaleValid=finite(proposedExtent),extent=scaleValid?proposedExtent:.625;
    const valid=growthValid&&inflationValid&&scaleValid;
    const threshold=.1,band=threshold/extent*100;
    const top=valid?50-c.inflation_change_pp/extent*50:50;
    const point=valid?`<span class="macro-clock-point" data-clock-point data-clock-label-position="${top<25?'below':'above'}" style="left:${50+c.growth_change_pp/extent*50}%;top:${top}%" title="${escape(growthBasis)}变化 ${signed(c.growth_change_pp)} 个百分点，${escape(inflationBasis)}动量 ${signed(c.inflation_change_pp)} 个百分点"><span>${escape(c.region)}</span></span>`:'';
    const reason=valid?'':!scaleValid?'变化数值超出可绘图范围。':[g.reason,i.reason].filter(Boolean).join('。');
    const mom=c.trend_evidence?.[c.inflation_mom_key];
    const headline=monthlyHeadline(c,mom);
    const momChange=mom?.status==='available' && finite(mom.change_pp)
      ? `<p class="macro-clock-context">CPI环比动量截至 ${escape(endPeriod(mom))} <b>${signed(mom.change_pp)} 个百分点</b>。最近三个月平均环比 ${number(mom.recent_mean)}%，此前三个月 ${number(mom.previous_mean)}%。</p>` : '';
    return `<figure class="macro-clock-figure${options.compact?' macro-clock-compact':''}" data-clock-valid="${valid}" aria-label="${escape(c.region||'地区')} GDP与CPI趋势">
      <figcaption><b>${escape(c.region||'地区')}</b><span>${escape(valid?(c.phase_label||'方向待核对'):'资料不足，暂不定位')}</span></figcaption>
      ${headline?`<p class="macro-clock-context macro-clock-headline"><strong>${escape(headline)}</strong></p>`:''}
      <div class="macro-clock-y-label">↑ 纵轴 · ${escape(inflationBasis)}动量（百分点） · 截至 ${escape(endPeriod(i))}</div>
      <div class="macro-clock-plot">
        <span class="macro-quadrant q-top-left">GDP增速放缓<br>CPI同比涨幅走高</span>
        <span class="macro-quadrant q-top-right">GDP增速加快<br>CPI同比涨幅走高</span>
        <span class="macro-quadrant q-bottom-left">GDP增速放缓<br>CPI同比涨幅回落</span>
        <span class="macro-quadrant q-bottom-right">GDP增速加快<br>CPI同比涨幅回落</span>
        <span class="macro-clock-band macro-clock-band-x" style="left:${50-band/2}%;width:${band}%"></span>
        <span class="macro-clock-band macro-clock-band-y" style="top:${50-band/2}%;height:${band}%"></span>
        <span class="macro-clock-axis axis-x"></span><span class="macro-clock-axis axis-y"></span>
        <span class="macro-clock-limit limit-positive">+${number(extent)}</span><span class="macro-clock-limit limit-negative">−${number(extent)}</span><span class="macro-clock-origin">0</span>${point}${valid?'':'<span class="macro-clock-unavailable">未定位</span>'}
      </div>
      <div class="macro-clock-x-label">横轴 · ${escape(growthBasis)}变化（百分点） · 截至 ${escape(endPeriod(g))} →</div>
      <div class="macro-clock-values">
        ${axisReading('gdp',growthBasis,growthValid&&scaleValid,c.growth_change_pp)}
        ${axisReading('cpi',inflationBasis,inflationValid&&scaleValid,c.inflation_change_pp)}
      </div>
      ${levels}
      ${gap?`<p class="macro-clock-context">${escape(gap.reason)}。同比纵轴截至 ${escape(endPeriod(i))}。 ${link(gap.source,'查看来源')}</p>`:''}
      ${momChange}
      <p class="macro-viz-caption">灰色带 · ±0.1个百分点为描述性横盘区，并非统计显著性。</p>
      <details class="macro-clock-evidence"><summary>观察窗口与定位依据</summary>
        <h4 tabindex="-1" data-clock-section="gdp">${escape(growthBasis)}</h4>${evidenceHtml(g)}
        <h4 tabindex="-1" data-clock-section="cpi">${escape(inflationBasis)}</h4>${evidenceHtml(i)}
        ${mom?`<h4>${escape(mom.label||'CPI环比')}</h4>${evidenceHtml(mom)}`:''}
        ${reason?`<p>${escape(reason)}</p>`:''}
      </details></figure>`;
  }

  function clocksHtml(data){
    const clocks=(data.clock||[]).map(c=>clockChartHtml(c)).join('');
    return `<h2>中美经济时钟 · 增长 × 通胀动量</h2><p class="macro-viz-caption">两国按各自口径并排观察，不比较点的远近。同比看去年同期，环比看上一期。增速仍为正时，即使涨幅回落，水平仍比对应基期高。</p><div class="macro-clock-grid">${clocks||'<p>本次没有可用的趋势资料，未生成位置。</p>'}</div>`;
  }

  function observationsHtml(data){
    const snapshots=Object.entries(data.snapshot||{}).map(([region,values])=>'<section><h3>'+escape(region)+'</h3>'+Object.entries(values).map(([name,value])=>'<p>'+escape(name)+'：<b>'+number(value)+'</b></p>').join('')+'</section>').join('');
    const rows=Object.entries(data.field_provenance||{}).map(([name,p])=>'<tr>'+[name,link(p.source,p.source||'未提供'),p.observation_period||'未提供',p.published_at||'未提供',p.fetched_at||'未提供',state(p.status)].map((v,i)=>'<td>'+(i===1?v:escape(v))+'</td>').join('')+'</tr>');
    const clocks=(data.clock||[]).map(c=>{
      const evidence=Object.entries(c.trend_evidence||{}).map(([name,t])=>`<details><summary>${escape(t.label||name)} · ${escape(t.direction||'无法判断')}</summary>${evidenceHtml(t)}</details>`).join('');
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
  if(typeof document!=='undefined')document.addEventListener('click',event=>{
    const button=event.target.closest?.('[data-clock-evidence]');
    if(!button)return;
    const evidence=button.closest('figure')?.querySelector('.macro-clock-evidence');
    if(!evidence)return;
    evidence.open=true;
    evidence.querySelector('[data-clock-section="'+button.dataset.clockEvidence+'"]')?.focus();
  });
  if(typeof module!=='undefined'&&module.exports)module.exports=root.IDOSMacroDashboard;
})(typeof window!=='undefined'?window:globalThis);
