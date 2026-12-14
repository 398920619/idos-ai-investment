/* Dated macro reader: attributed institutional outlooks and local statistical paths. */
(function(root){
  'use strict';
  const escape=v=>String(v==null?'':v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const number=v=>typeof v==='number'&&Number.isFinite(v)?v.toFixed(2):'—';
  const time=v=>{if(!v)return '尚未记录';const d=new Date(v);return Number.isNaN(d.getTime())?String(v):d.toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false});};
  const dataState=v=>({live:'已从接口取得，仍须核对口径',retrieved_unverified:'已获取，尚未独立核验',official_fallback:'官方备用接口',stale_cache:'旧缓存，本次未刷新',fallback:'内置历史回退，不用于新预测',unavailable:'未取得'})[v]||v||'未取得';
  const link=(url,label)=>/^https?:\/\//i.test(url||'')?`<a href="${escape(url)}" target="_blank" rel="noopener noreferrer">${escape(label)}</a>`:escape(label);
  const table=(headers,rows)=>`<div class="macro-table"><table class="mini-table"><thead><tr>${headers.map(h=>`<th>${escape(h)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
  const country=s=>s.country||(String(s.name).includes('美国')?'美国':'中国');
  const metric=s=>s.metric||(String(s.name).includes('CPI')?'CPI':'GDP');
  const finite=v=>typeof v==='number'&&Number.isFinite(v);
  function periodIndex(period,frequency){
    const match=String(period||'').match(frequency==='quarterly'?/^(\d{4})Q([1-4])$/:/^(\d{4})-(\d{2})$/);
    if(!match)return null;const year=+match[1],part=+match[2],count=frequency==='quarterly'?4:12;
    return part>=1&&part<=count?year*count+part:null;
  }
  function trendRows(series){
    const frequency=series.frequency==='quarterly'?'quarterly':'monthly',mapped=new Map();
    const observed=series.input_rows?.length?series.input_rows:(series.current_year||[]).filter(r=>r.status==='observed');
    for(const row of series.path||[]){const index=periodIndex(row.period,frequency);if(index!=null)mapped.set(index,{...row,index,forecast:true});}
    for(const row of observed){const index=periodIndex(row.period,frequency);if(index!=null)mapped.set(index,{...row,index,forecast:false});}
    const rows=[...mapped.values()].sort((a,b)=>a.index-b.index),lastActual=rows.filter(r=>!r.forecast).at(-1)?.index;
    const cutoff=lastActual==null?-Infinity:lastActual-(frequency==='quarterly'?15:23);
    return rows.filter(r=>r.index>=cutoff);
  }
  function trendChartHtml(series){
    const rows=trendRows(series),valid=rows.filter(r=>finite(r.value));
    if(!valid.length)return '<figure class="macro-viz"><h3>历史与未来趋势</h3><p class="macro-gap">没有可绘制的日期完整数值；未使用零值或连线填补。</p></figure>';
    const x0=46,x1=338,y0=28,y1=181,minIndex=Math.min(...rows.map(r=>r.index)),maxIndex=Math.max(...rows.map(r=>r.index));
    const low=Math.min(0,...valid.map(r=>r.value)),high=Math.max(0,...valid.map(r=>r.value)),pad=Math.max(.2,(high-low)*.12),min=low-pad,max=high+pad;
    const x=index=>x0+(index-minIndex)/Math.max(1,maxIndex-minIndex)*(x1-x0),y=value=>y1-(value-min)/(max-min)*(y1-y0);
    const segments=forecast=>{const selected=rows.filter(r=>r.forecast===forecast);if(forecast){const first=selected[0],previous=rows.filter(r=>!r.forecast&&finite(r.value)).at(-1);if(first&&previous&&first.index-previous.index===1)selected.unshift(previous);}const groups=[];let group=[];for(const row of selected){if(!finite(row.value)||(group.length&&row.index-group.at(-1).index!==1)){if(group.length)groups.push(group);group=[];}if(finite(row.value))group.push(row);}if(group.length)groups.push(group);return groups.map(g=>g.map((r,i)=>(i?'L':'M')+x(r.index).toFixed(2)+','+y(r.value).toFixed(2)).join(' '));};
    const forecast=rows.find(r=>r.forecast),actual=valid.filter(r=>!r.forecast),last=actual.at(-1);
    const ticks=[...new Set([0,Math.floor((rows.length-1)/3),Math.floor((rows.length-1)*2/3),rows.length-1])].map(i=>rows[i]);
    const horizontal=[low,(low+high)/2,high].filter((v,i,a)=>a.indexOf(v)===i).map(v=>`<line x1="${x0}" y1="${y(v)}" x2="${x1}" y2="${y(v)}" class="macro-chart-grid"/><text x="${x0-7}" y="${y(v)+4}" text-anchor="end" class="macro-chart-label">${number(v)}</text>`).join('');
    const dots=valid.map(r=>`<circle cx="${x(r.index)}" cy="${y(r.value)}" r="${r.forecast?3:2.5}" class="${r.forecast?'macro-chart-forecast-point':'macro-chart-point'}"><title>${escape(r.period)}：${number(r.value)}%，${r.forecast?'保存版本的统计条件预测':'保存版本中的观察值'}</title></circle>`).join('');
    const boundary=forecast?`<rect x="${x(forecast.index)}" y="${y0}" width="${x1-x(forecast.index)}" height="${y1-y0}" fill="#f3eff8"/><line x1="${x(forecast.index)}" x2="${x(forecast.index)}" y1="${y0}" y2="${y1}" class="macro-chart-boundary"/>`:'';
    return `<figure class="macro-viz" data-chart="macro-trend"><h3>${escape(series.name||'指标')} · 历史与未来趋势</h3><div class="macro-chart-legend"><span><i class="macro-chart-swatch"></i>观察值</span><span><i class="macro-chart-swatch forecast"></i>统计条件预测 · 非主判断</span></div><svg viewBox="0 0 360 220" role="img" aria-label="${escape(series.name||'指标')}历史观察和统计预测，单位百分比；断档不连接"><text x="6" y="18" class="macro-chart-title">%</text>${boundary}${horizontal}<line x1="${x0}" x2="${x1}" y1="${y1}" y2="${y1}" class="macro-chart-axis"/>${segments(false).map(d=>'<path d="'+d+'" class="macro-chart-actual"/>').join('')}${segments(true).map(d=>'<path d="'+d+'" class="macro-chart-forecast"/>').join('')}${dots}${ticks.map((r,i)=>`<text x="${x(r.index)}" y="202" text-anchor="${i===0?'start':i===ticks.length-1?'end':'middle'}" class="macro-chart-label">${escape(r.period)}</text>`).join('')}</svg><figcaption class="macro-viz-caption">${escape(series.basis||'口径须核对')}。${last?'最后观察 '+escape(last.period)+'：'+number(last.value)+'%。 ':''}${forecast?'预测从 '+escape(forecast.period)+' 起；紫色区域为预测期间，不是概率区间。':'本版没有可用未来路径。'} 缺失值不按零处理，不跨断档连线。</figcaption></figure>`;
  }
  function annualChartHtml(series,outlook={},displayYear){
    const proposed=Number(displayYear||series.annual?.[0]?.year),year=Number.isInteger(proposed)&&proposed>=1900&&proposed<=2200?proposed:new Date().getFullYear(),years=[year,year+1,year+2];
    const rows=(outlook.rows||[]).filter(r=>r.series_id===series.id&&years.includes(r.target_year)&&finite(r.value));
    const institutions=[...new Set(rows.map(r=>r.institution))],max=Math.max(1,...rows.map(r=>r.value))*1.2,min=Math.min(0,...rows.map(r=>r.value))-.1;
    const x=v=>72+(v-min)/(max-min)*228,colors=['#416bd2','#8962ad','#8394ad'];
    let marks='';
    years.forEach((y,index)=>{const top=58+index*74,items=rows.filter(r=>r.target_year===y);marks+=`<text x="4" y="${top+5}" class="macro-chart-title">${y}年</text><line x1="72" y1="${top}" x2="302" y2="${top}" class="macro-chart-grid"/>`;if(!items.length)marks+=`<text x="88" y="${top+5}" class="macro-chart-label">未收录可比机构值</text>`;items.forEach((r,i)=>{const cy=top+(i-(items.length-1)/2)*20,color=colors[institutions.indexOf(r.institution)%colors.length];marks+=`<circle cx="${x(r.value)}" cy="${cy}" r="4" fill="${color}"><title>${escape(r.institution)} ${y}年 ${number(r.value)}%，发布${escape(r.published_at)}；${escape(r.basis)}</title></circle><text x="${Math.min(x(r.value)+8,307)}" y="${cy+4}" class="macro-chart-label">${number(r.value)}%</text>`;});});
    const legend=institutions.map((name,i)=>{const dates=[...new Set(rows.filter(r=>r.institution===name).map(r=>r.published_at).filter(Boolean))].join('、');return '<span><i class="macro-reference-dot" style="background:'+colors[i%colors.length]+'"></i>'+escape(name)+' · '+escape(dates||'日期未记录')+'</span>';}).join('');
    return `<figure class="macro-viz macro-reference-chart" data-chart="annual-reference"><h3>${year}—${year+2} 年机构展望</h3><div class="macro-chart-legend">${legend||'本版尚无可比机构预测'}</div><svg viewBox="0 0 360 250" role="img" aria-label="三个年度的机构独立预测点，不连接为预测路径">${marks}<line x1="72" y1="231" x2="302" y2="231" class="macro-chart-axis"/>${[min,(min+max)/2,max].map((v,i)=>`<text x="${x(v)}" y="248" text-anchor="${i===0?'start':i===2?'end':'middle'}" class="macro-chart-label">${number(v)}%</text>`).join('')}</svg><figcaption class="macro-reference-footnote">每个点是一项有日期的机构预测，不是已实现数据；不同机构之差不是概率区间。数值、旧版出版物和原始来源可在下方展开。</figcaption></figure>`;
  }
  function errorChartHtml(series){
    const rows=(series.validation||[]).filter(r=>r.points>=3&&finite(r.rmse_model)&&r.rmse_model>=0&&finite(r.rmse_naive)&&r.rmse_naive>=0&&[1,2,4,8,12,24,36].includes(r.horizon));
    if(!rows.length)return '<p class="macro-gap">同期限验证样本不足，暂不画能力比较。</p>';
    const replay=r=>finite(r.rmse_replay)&&r.rmse_replay>=0;
    const max=Math.max(.001,...rows.flatMap(r=>[r.rmse_model,r.rmse_naive,replay(r)?r.rmse_replay:0]));
    const line=(v,name,cls)=>`<div class="macro-error-line"><span class="macro-error-track"><span class="macro-error-fill ${cls}" style="display:block;width:${v/max*100}%" title="${name} RMSE ${number(v)}"></span></span><span class="macro-error-value">${number(v)}</span></div>`;
    return `<figure class="macro-viz" data-chart="macro-errors"><h3>同期限误差 · 越短越好</h3>
      <div class="macro-chart-legend"><span><i class="macro-chart-swatch"></i>阻尼 AR(1)</span><span><i class="macro-chart-swatch baseline"></i>上一期不变</span>${rows.some(replay)?'<span><i class="macro-chart-swatch replay"></i>逐期选法回放</span>':''}</div>
      <div class="macro-error-bars">${rows.map(r=>`<div class="macro-error-row"><span class="macro-error-name">${r.horizon}${series.frequency==='quarterly'?'个季度':'个月'}</span><div class="macro-error-pair">${line(r.rmse_model,'阻尼 AR','')}${line(r.rmse_naive,'上一期不变','naive')}${replay(r)?line(r.rmse_replay,'逐期选法回放','replay'):''}</div></div>`).join('')}</div>
      <figcaption class="macro-viz-caption">均方根误差（RMSE），单位为百分点。各期限使用各自配对样本。最新修订历史仍存在修订偏差。</figcaption></figure>`;
  }

  function methodSummary(series){
    const first=series.path?.[0], score=series.validation?.find(v=>v.horizon===first?.horizon);
    if(!first?.selected_model||!score)return '';
    const fallback=series.path.filter(p=>p.selected_model==='naive').length;
    const unit=series.frequency==='quarterly'?'个季度':'个月';
    const caution=finite(score.rmse_replay)&&finite(score.rmse_naive)&&score.rmse_replay>=score.rmse_naive
      ?'逐期重新选法在这组样本上没有胜过始终沿用上期增速。':'';
    const comparison=score.points?`<p>近 ${escape(score.points)} 期同跨度误差（RMSE，百分点） · AR ${number(score.rmse_model)}　上期不变 ${number(score.rmse_naive)}　逐期选法回放 ${number(score.rmse_replay)}</p>
      <small>AR 平均偏差 ${number(score.bias_model)} 个百分点，偏高 ${escape(score.high_count)} 期，偏低 ${escape(score.low_count)} 期。${caution}使用最新修订历史，详见历史能力检验。</small>`:'';
    return `<section class="macro-method" aria-label="本期统计方法">
      <h3>${escape(series.name)} · ${escape(first.period)} 统计对照 ${number(first.value)}%</h3>
      <small>${escape(first.status_label)} · 以 ${escape(series.last_observation)} 为起点，提前 ${escape(first.horizon)} ${unit} · ${escape(series.basis)}</small>
      <p><b>${escape(first.method_label)}</b> · ${escape(first.selection_reason)}。全部 ${series.path.length} 个预测期限中 ${fallback} 个采用上期增速。</p>
      ${comparison}</section>`;
  }

  function currentYearSummary(series,outlook={},year){
    const quarterly=series.frequency==='quarterly',count=quarterly?4:12;
    const periods=Array.from({length:count},(_,i)=>quarterly?`${year}Q${i+1}`:`${year}-${String(i+1).padStart(2,'0')}`);
    const actuals=new Map((series.input_rows||[]).map(p=>[p.period,{...p,status:'observed'}]));
    for(const p of series.current_year||[])if(p.status==='observed')actuals.set(p.period,p);
    const estimates=new Map([...(series.path||[]),...(series.current_year||[]).filter(p=>p.status!=='observed')].map(p=>[p.period,p]));
    const cards=periods.map(period=>{
      const observed=actuals.has(period),p=actuals.get(period)||estimates.get(period)||{},valid=finite(p.value);
      const state=!valid?(p.status_label||'缺少数值'):observed?'保存观察值 · 仍须核对来源':p.status==='observed'?'状态冲突，待核对':p.status?(p.status_label?p.status_label+' · ':'')+'统计条件预测 · 非主判断':'状态未记录，待核对';
      return `<section class="macro-period-card"><h4>${escape(period)}</h4><strong>${valid?number(p.value)+'%':'—'}</strong><small>${escape(state)}${p.method_label?' · '+escape(p.method_label):''}</small></section>`;
    }).join('');
    const annual=(series.annual||[]).find(p=>p.year===year)||{};
    const refs=(outlook.rows||[]).filter(p=>p.series_id===series.id&&p.target_year===year&&finite(p.value));
    const annualState=annual.status==='observed'?'保存的完整年度观察值':annual.status?'保存的统计条件预测 · 非主判断':'状态未记录，待核对';
    return `<section class="macro-current-year" aria-label="${year}年进度与全年预测"><h3>${year}年 · ${quarterly?'一至四季度':'一至十二月'}与全年</h3><p class="macro-version">仅读取现有保存结果，不补值、不重算。季度／月度口径：${escape(series.basis||'未记录，暂不能横向比较')}。统计输入截止 ${escape(series.last_observation||'未记录')} · 获取 ${escape(time(series.fetched_at))}。</p><div class="macro-period-grid">${cards}</div><div class="macro-year-total"><h4>${year}年全年</h4><p>本机统计对照：${finite(annual.value)?number(annual.value)+'% · '+escape(annualState):'无法计算／未保存，不以季度或月度均值补齐'} · ${escape(annual.basis||'年度口径未记录')}</p>${refs.length?refs.map(p=>`<p>机构参照：${escape(p.institution)} ${number(p.value)}% · ${escape(p.basis)} · 发布 ${escape(p.published_at||'日期未记录')} · ${link(p.source_url,'原始出版物')}</p>`).join(''):'<p>本版未收录该年可核对的机构预测，不沿用上年值。</p>'}</div><p class="macro-note">中国GDP累计同比不等于单季同比；美国季度环比折年率不能直接平均成全年同比；CPI全年平均涨幅与十二月同比分开。以上统计值与机构参照不是已验证的IDOS主预测，缺失不等于零。</p></section>`;
  }

  function annualCards(series,outlook={},displayYear,includePrimary=true){
    const proposed=Number(displayYear||series.annual?.[0]?.year),year=Number.isInteger(proposed)&&proposed>=1900&&proposed<=2200?proposed:new Date().getFullYear();
    return `<div class="macro-annual">${[year,year+1,year+2].map(y=>{
      const a=(series.annual||[]).find(r=>r.year===y)||{};
      const refs=(outlook.rows||[]).filter(r=>r.series_id===series.id&&r.target_year===y).sort((a,b)=>String(b.published_at).localeCompare(String(a.published_at)));
      const referenceHtml=r=>`<div class="macro-reference"><b>${escape(r.institution)} ${number(r.value)}%</b><small>机构预测 · 发布 ${escape(r.published_at)}${r.freshness==='older_publication'?' · 较旧出版物，并非最新观点':''}</small><small>${escape(r.basis)} · ${link(r.source_url,'原始出版物')}</small><details><summary>来源、定位与口径</summary><p>${escape(r.publication)}<br>${escape(r.locator)}<br>核对 ${escape(r.checked_at)} · ${escape(r.verification)}</p>${r.information_cutoff?'<p>机构信息截止：'+escape(r.information_cutoff)+'</p>':''}${r.source_note?'<p>'+escape(r.source_note)+'</p>':''}${link(r.landing_url,'出版物目录')}</details></div>`;
      const sources=refs.slice(0,2).map(referenceHtml).join('')+(refs.length>2?'<details class="macro-older"><summary>较早出版物（'+(refs.length-2)+'份）</summary>'+refs.slice(2).map(referenceHtml).join('')+'</details>':'');
      const status=a.status==='observed'?'已取得完整观察值':a.value!=null?'统计条件预测':'缺少可比水平/指数';
      return `<section class="macro-year" data-target-year="${y}"><p class="macro-year-label">${y}年${y===year?'全年估计':'年度展望'}</p><div class="macro-reference-list">${sources||'<p class="macro-gap">本版未收录该年可核对的机构原始预测，不能沿用上年值。</p>'}</div><div class="macro-baseline"><span>本机统计对照 · 非主判断</span><strong>${a.value!=null?number(a.value)+'%':'暂不可计算'}</strong><small>${escape(status)} · ${escape(a.basis||'年度口径待补齐')}${a.method_label?' · '+escape(a.method_label):''}</small>${a.december_yoy!=null?'<small>另列十二月同比 '+number(a.december_yoy)+'%（不是全年平均）</small>':''}</div><details><summary>统计假设、敏感性与缺口</summary><p>${escape(a.note||'本机结果由本次统计路径汇总，不是消费、投资或政策的结构性预测。')}</p><p>${escape(a.sensitivity?.assumption||'无可用条件分析')}</p><p>条件较低 / 较高：${number(a.sensitivity?.lower)}% / ${number(a.sensitivity?.higher)}%。不是概率区间。</p></details></section>`;
    }).join('')}</div>${includePrimary?'<p class="macro-primary">三年共用说明 · IDOS主判断：尚未建立经独立年度验证的主预测。</p>':''}<p class="macro-note">${escape(outlook.note||'未附机构参照版本；本机统计对照不等于可靠主预测。')} 年度误差尚未独立验证；季度回测成绩不能证明未来两年准确。</p>`;
  }

  function periodHtml(series){
    const current=(series.current_year||[]).map(p=>`<tr><td>${escape(p.period)}</td><td>${number(p.value)}%</td><td>${escape(p.status_label||p.status)}</td></tr>`);
    const future=(series.path||[]).map(p=>`<tr><td><b>${escape(p.period)}</b></td><td>${number(p.value)}%</td><td>${escape(p.status_label||p.status)}</td><td>${escape(p.method_label||'旧版未标注')}</td><td>${number(p.raw_forecast)} / ${number(p.naive_forecast)}</td><td>${escape(p.horizon)}${series.frequency==='quarterly'?'个季度':'个月'}</td><td>${p.lo!=null?number(p.lo)+'%—'+number(p.hi)+'%':'同期限样本不足'}</td></tr>`);
    return `${trendChartHtml(series)}<details><summary>当年${series.frequency==='quarterly'?'季度':'月份'}数值与未来完整路径</summary><p>${escape(series.basis)}</p>${table(['目标期间','数值','状态'],current)}<h3>统计路径 · ${future.length} 个可用目标期</h3><p>以下是统计对照；目标期明确到年份。不是机构预测，也不代表IDOS主判断。</p>${future.length?table(['目标期','统计对照值','状态','采用方法','AR / 上期不变（%）','距离最后观察期','历史同跨度误差示意'],future):'<p>本次未生成路径：'+escape((series.limitations||[]).join('；'))+'</p>'}<p class="macro-note">${escape(series.path?.find(p=>p.interval_note)?.interval_note||'误差示意来自最新修订历史的分位，未经过独立覆盖率校准。')}</p></details>`;
  }

  // Review only saved predictions. Changing the displayed sample must not
  // change the forecast rule, fit a new model, fetch data or save a version.
  function reviewWindow(series,horizon,count){
    const raw=series.validation?.find(v=>v.horizon===horizon)?.details||[];
    const last=periodIndex(series.last_observation,series.frequency)??Math.max(...raw.map(d=>periodIndex(d.target_period,series.frequency)??-Infinity));
    const pairs=new Map();
    for(const d of raw){
      const target=periodIndex(d.target_period,series.frequency),origin=periodIndex(d.training_last_period,series.frequency);
      if(target==null||origin==null||target-origin!==horizon||target<=last-count||target>last)continue;
      if(![d.actual,d.forecast,d.naive].every(finite))continue;
      // Do not count a target twice or choose between conflicting duplicates.
      pairs.set(target,pairs.has(target)?null:d);
    }
    const rows=[...pairs.entries()].sort((a,b)=>a[0]-b[0]).map(p=>p[1]).filter(Boolean);
    const n=rows.length;
    if(!n)return '<p class="macro-gap">这段时间没有同跨度、同目标期的完整配对。未借用窗口外数据。</p>';
    const errors=key=>rows.map(d=>d[key]-d.actual);
    const base=errors('naive');
    const replay=rows.every(d=>finite(d.replay_forecast));
    const winner=(a,b)=>Math.abs(a)+1e-10<Math.abs(b);
    const tile=(key,title,against)=>{
      const values=errors(key),other=errors(against);
      const wins=values.filter((v,i)=>winner(v,other[i])).length;
      const rmse=Math.sqrt(values.reduce((sum,v)=>sum+v*v,0)/n);
      return `<div><span>${title}</span><strong>${number(rmse)}</strong><small>胜过${against==='naive'?'上期不变':'AR'} ${wins} / ${n} 期</small></div>`;
    };
    const lines=rows.map((d,i)=>{
      const err=d.forecast-d.actual;
      const lead=winner(err,base[i])?'AR':winner(base[i],err)?'上期不变':'持平';
      const replayMethod=d.replay_method==='ar1'?'AR':d.replay_method==='naive'?'上期不变':'';
      return `<tr><td>${escape(d.training_last_period)}</td><td>${escape(d.target_period)}</td><td>${number(d.actual)}</td><td>${number(d.forecast)}</td><td>${number(d.naive)}</td><td>${lead}</td>${replay?'<td>'+number(d.replay_forecast)+' '+replayMethod+'</td>':''}</tr>`;
    });
    return `<p>${escape(rows[0].target_period)} 至 ${escape(rows.at(-1).target_period)} · 近 ${count} 期中有 ${n} 组可比数据${n<count?'，缺口不补值':''}。均方根误差（RMSE，百分点）越低越好。</p>
      <div class="macro-audit-metrics">${tile('forecast','阻尼 AR(1)','naive')}${tile('naive','上期不变','forecast')}${replay?tile('replay_forecast','逐期选法回放','naive'):''}</div>
      <p>按未四舍五入的绝对误差逐期比较，持平不计胜。${replay?'回放沿用各起点当时选用的方法。':'本窗口没有完整回放记录。'}</p>
      ${table(['历史起点','目标期','实际%','AR%','上期不变%','两者谁更近',...(replay?['回放% / 选法']:[])],lines)}`;
  }
  function windowControls(series){
    const available=(series.validation||[]).filter(v=>v.details?.length&&Number.isInteger(v.horizon)&&v.horizon>0);
    if(!available.length)return '';
    const first=available.find(v=>v.horizon===series.path?.[0]?.horizon)||available[0];
    const unit=series.frequency==='quarterly'?'个季度':'个月';
    const options=available.map(v=>`<option value="${v.horizon}"${v===first?' selected':''}>提前 ${v.horizon} ${unit}</option>`).join('');
    return `<section class="macro-audit" data-macro-audit><h3>同跨度复盘</h3>
      <div class="macro-audit-controls"><label>预测跨度 <select data-audit-horizon>${options}</select></label>
      ${[4,8,12].map(n=>`<button type="button" data-audit-window="${n}" aria-pressed="${n===12}">近 ${n} 期</button>`).join('')}</div>
      <p>窗口只影响本区复盘，不改预测或选法。仅使用本地保存的最新修订数据，不调用 AI，不产生费用。</p>
      <div data-audit-results aria-live="polite">${reviewWindow(series,first.horizon,12)}</div></section>`;
  }
  function bindReview(widget,series){
    if(!widget||!series)return;
    const select=widget.querySelector('[data-audit-horizon]'),output=widget.querySelector('[data-audit-results]');
    const buttons=widget.querySelectorAll('[data-audit-window]');
    let count=12;
    const refresh=()=>{output.innerHTML=reviewWindow(series,Number(select.value),count);};
    select.addEventListener('change',refresh);
    buttons.forEach(button=>button.addEventListener('click',()=>{
      count=Number(button.dataset.auditWindow);
      buttons.forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
      refresh();
    }));
  }
  function validationHtml(series){
    const checks=series.validation||[],unit=series.frequency==='quarterly'?'个季度':'个月';
    const rows=checks.map(v=>{
      const dates=(v.details||[]).map(p=>p.target_period).sort();
      const target=series.path?.find(p=>p.horizon===v.horizon);
      return `<tr><td>${escape(v.horizon)}${unit}</td><td>${escape(target?.period||'—')} ${escape(target?.method_label||'')}</td>
        <td>${dates.length?escape(dates[0]+' 至 '+dates[dates.length-1]):'目标期未记录'}</td><td>${escape(v.points||0)}</td>
        <td>${number(v.rmse_model)} / ${number(v.rmse_naive)} / ${number(v.rmse_replay)}</td>
        <td>${number(v.bias_model)} / ${number(v.bias_naive)} / ${number(v.bias_replay)}</td>
        <td>${v.points<3?'历史不足':v.beat_naive?'本样本优于不变基线':'本样本未优于不变基线'}</td></tr>`;
    });
    const details=checks.filter(v=>v.details?.length).map(v=>{
      const values=v.details.map(d=>`<tr><td>${escape(d.training_last_period)}</td><td>${escape(d.target_period)}</td>
        <td>${number(d.actual)}</td><td>${number(d.forecast)}</td><td>${number(d.naive)}</td><td>${number(d.replay_forecast)}</td>
        <td>${escape(d.selection_last_target||'—')}</td></tr>`);
      return `<details><summary>提前 ${escape(v.horizon)} ${unit} · ${values.length} 组数据</summary>${table(['历史起点','目标期间','实际%','AR%','上期不变%','回放%','选法样本截至'],values)}</details>`;
    }).join('');
    const explanation=checks.some(v=>v.selected_model)?`<p>${escape(series.method)}。回放在每个历史起点仅用当时已到期的样本重新选法，不把今天的选择套回过去。平均偏差为预测减实际，正值表示高估。</p>`:'';
    return `<h3>历史能力检验 · 预测跨度不是未来年份</h3>${errorChartHtml(series)}${explanation}<details><summary>样本日期、数值与验证限制</summary><p>“1${series.frequency==='quarterly'?'个季度':'个月'}”表示在历史的每个起点预测${series.frequency==='quarterly'?'下一季度':'下个月'}，再与该目标期实际值比较。年度展望单列，跨度回测无法直接验证年度判断。</p>${rows.length?table(['预测跨度','本次目标和方法','回看目标期范围','样本','RMSE（AR / 不变 / 回放）','平均偏差（AR / 不变 / 回放）','AR 对照'],rows):'<p>有效历史不足，不能判断预测能力。</p>'}<p class="macro-note">最新修订历史不等于当时可见数据；本机首见值不等于官方首次公布值。年度预测尚未单独检验。</p>${details}</details><details><summary>方法、限制及逐点复算记录</summary><p>${escape(series.method||'数据不足，未执行模型')}</p><ul>${(series.limitations||[]).map(x=>'<li>'+escape(x)+'</li>').join('')}</ul>${series.gap_note?'<p>'+escape(series.gap_note)+'</p>':''}<pre>${escape(JSON.stringify({validation:series.validation,input_rows:series.input_rows,level_rows:series.level_rows,parameters:series.parameters},null,2))}</pre></details>`;
  }

  function renderSeries(series,outlook={},displayYear){
    const checks=(series.validation||[]).filter(v=>v.points>=3),missed=checks.filter(v=>!v.beat_naive);
    const assessment=checks.length?`阻尼 AR 同期限检查：${checks.length}个期限中，${missed.length}个未优于上一期不变基线。这里只描述本样本。`:'没有足够验证样本，不能判断预测能力。';
    return `<article class="macro-series"><h2>${escape(series.name)}</h2><p class="muted">最新观察期 ${escape(series.last_observation||'未取得')} · 获取 ${escape(time(series.fetched_at))} · ${escape(dataState(series.data_status))}</p><p class="macro-note">${escape(assessment)}</p>${methodSummary(series)}${annualCards(series,outlook,displayYear)}<details><summary>季度 / 月份路径：目标年、公布值与统计对照</summary>${periodHtml(series)}</details><details><summary>历史能力检验与计算记录</summary>${validationHtml(series)}</details><p class="muted">观察序列来源：${link(series.source,series.source||'未取得')} · ${escape(series.source_vintage||'')}</p></article>`;
  }

  function historyHtml(result){
    const comparison=result.history_comparison||{},realized=result.realized_evaluation||{};
    const changes=(comparison.changes||[]).map(p=>`<tr><td>${escape(p.series_id)}</td><td>${escape(p.period)}</td><td>${number(p.previous)}%</td><td>${number(p.latest)}%</td><td>${number(p.change_pp)}个百分点</td></tr>`);
    const points=(realized.points||[]).map(p=>`<tr><td>${escape(p.series_id)} / ${escape(p.period)}</td><td>${number(p.forecast)}%</td><td>${number(p.first_seen_actual)}%</td><td>${number(p.latest_actual)}%</td><td>${number(p.error_first_seen)} / ${number(p.error_latest)}</td></tr>`);
    const revisions=(realized.revisions||[]).map(p=>`<tr><td>${escape(p.series_id)} / ${escape(p.period)}</td><td>${number(p.first_seen_value)}%</td><td>${number(p.latest_value)}%</td><td>${number(p.revision)}个百分点</td></tr>`);
    return `<h3>同一目标期的预测修订</h3><p>${escape(comparison.note)}</p>${changes.length?table(['指标','目标期间','上次','本次','变化'],changes):'<p>暂无可比较的同目标期。</p>'}<h3>真正保存后发生的结果 · ${realized.point_count||0}点</h3><p>${escape(realized.note)}</p>${points.length?table(['指标/目标期','当时预测','本机首见实际','最新修订实际','两种误差'],points):'<p>暂无可结算记录；不把历史回填成当时预测。</p>'}${revisions.length?table(['指标/期间','本机首见值','最新值','数据修订'],revisions):''}<details><summary>全部统计预测保存版本（${(result.history||[]).length}）</summary><p>旧数值不覆盖。打开历史版本仅读取；不会附上当前机构参照冒充当时信息。</p><ul>${(result.history||[]).map(p=>`<li><button type="button" data-macro-history="${escape(p.id)}">${escape(time(p.generated_at))}</button> · ${escape(p.model_version)}</li>`).join('')}</ul><p data-macro-history-status></p><div data-macro-history-output></div></details>`;
  }

  function renderSaved(result,refresh={},outlook={},selection={}){
    const series=result.series||[],countries=[...new Set(series.map(country))],selectedCountry=selection.country||countries[0]||'中国';
    const available=series.filter(s=>country(s)===selectedCountry),selected=available.find(s=>metric(s)===(selection.metric||'GDP'))||available[0];
    const sourceState=outlook.rows?`机构参照核对 ${escape(outlook.checked_at)} · ${escape(outlook.catalog_version)}`:'机构参照暂未取得，本机统计对照仍可查看';
    const head=`<div class="macro-toolbar"><div class="macro-selection"><label>国家<select data-macro-country>${countries.map(c=>`<option${c===selectedCountry?' selected':''}>${escape(c)}</option>`).join('')}</select></label><label>指标<select data-macro-metric>${available.map(s=>`<option value="${escape(metric(s))}"${s===selected?' selected':''}>${metric(s)==='GDP'?'GDP · 全年实际增长':'CPI · 全年平均涨幅'}</option>`).join('')}</select></label></div><p class="macro-version">统计计算生成 ${escape(time(result.generated_at))} · ${sourceState}</p></div>`;
    const controls=`<nav class="macro-tabs" aria-label="宏观研究视图"><button type="button" data-macro-tab="outlook" aria-pressed="true">未来年度展望</button><button type="button" data-macro-tab="periods" aria-pressed="false">季度与月份</button><button type="button" data-macro-tab="validation" aria-pressed="false">历史能力检验</button><button type="button" data-macro-tab="revisions" aria-pressed="false">预测修订与历史</button></nav>`;
    const checks=(selected?.validation||[]).filter(v=>v.points>=3),missed=checks.filter(v=>!v.beat_naive);
    const assessment=checks.length?`阻尼 AR 的 ${checks.length}个受测期限中，${missed.length}个未优于上一期不变基线；年度能力尚未单独验证。`:'验证样本不足；年度能力尚未单独验证。';
    const currentYear=Number(result.display_year)||Number(new Intl.DateTimeFormat('en',{timeZone:'Asia/Shanghai',year:'numeric'}).format(new Date()));
    return head+(selected?methodSummary(selected)+currentYearSummary(selected,outlook,currentYear):'')+controls+(selected?`<h2 class="macro-selected-name">${escape(selected.name)}</h2><section data-macro-panel="outlook"><div class="macro-visual-summary">${annualChartHtml(selected,outlook,result.display_year)}${trendChartHtml(selected)}</div><p class="macro-primary">IDOS主判断：尚未建立经独立年度验证的主预测；统计路径仅作对照。</p><details class="macro-year-details"><summary>逐年数值、来源与统计对照</summary>${annualCards(selected,outlook,result.display_year,false)}</details></section><section data-macro-panel="periods" hidden>${periodHtml(selected)}</section><section data-macro-panel="validation" hidden>${windowControls(selected)}${validationHtml(selected)}</section><details class="macro-context"><summary>指标口径、统计截期与回测摘要</summary><p>${escape(selected.basis)}</p><p class="muted">统计输入截止 ${escape(selected.last_observation||'未取得')} · ${escape(dataState(selected.data_status))} · ${link(selected.source,'观察序列来源')}</p><p class="macro-note">${escape(assessment)} 本机统计结果降为对照，不据此自动形成投资方向。</p></details>`:'<p>本次没有可用指标。</p>')+`<section data-macro-panel="revisions" hidden>${historyHtml(result)}</section><details class="macro-runtime"><summary>来源版本、更新时间与运行状态</summary><p>模型版本 ${escape(result.model_version||'旧版未标注')} · 统计快照：${escape(result.record_id||'预览未保存')} · 输入版本 ${escape(result.input_hash||'未记录')}</p><p>${escape(outlook.primary_note||'机构展望未加载')}</p><p>${escape(outlook.refresh_policy||'')}</p><p>${escape(outlook.missing_year_note||'')}</p><p>${escape(result.cost_note)}<br>${escape(result.update_policy)}</p><p>本地检查：${refresh.enabled?(refresh.running?'正在采集计算':'已启用'):'未启用'} · 上次成功 ${escape(time(refresh.last_success_at))} · 下次 ${escape(time(refresh.next_run_at))}${refresh.last_error?'<br>最近错误 '+escape(refresh.last_error):''}</p><p>${escape(result.validation_note)}</p></details>`;
  }

  function render(container,result,refresh,outlook={}){
    let selection={country:country((result.series||[])[0]||{}),metric:'GDP'};
    const paint=()=>{
      container.innerHTML=renderSaved(result,refresh,outlook,selection);
      const available=(result.series||[]).filter(s=>country(s)===selection.country);
      bindReview(container.querySelector('[data-macro-audit]'),available.find(s=>metric(s)===selection.metric)||available[0]);
      container.querySelector('[data-macro-country]')?.addEventListener('change',event=>{selection={country:event.target.value,metric:'GDP'};paint();});
      container.querySelector('[data-macro-metric]')?.addEventListener('change',event=>{selection.metric=event.target.value;paint();});
      container.querySelectorAll('[data-macro-tab]').forEach(button=>button.addEventListener('click',()=>{
        container.querySelectorAll('[data-macro-tab]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
        container.querySelectorAll('[data-macro-panel]').forEach(p=>{p.hidden=p.dataset.macroPanel!==button.dataset.macroTab;});
      }));
      container.querySelectorAll('[data-macro-history]').forEach(button=>button.addEventListener('click',async()=>{
        const status=container.querySelector('[data-macro-history-status]'),output=container.querySelector('[data-macro-history-output]');
        status.textContent='读取冻结的历史版本…';button.disabled=true;
        try{const response=await fetch('/api/economy/forecast_history/'+encodeURIComponent(button.dataset.macroHistory));const saved=await response.json();if(!response.ok)throw Error(saved.detail||'读取失败');if(!container.contains(status))return;output.innerHTML=`<p>历史统计快照 ${escape(time(saved.generated_at))}；没有附加今天的机构预测，不代表最新判断。</p>`+(saved.series||[]).map(s=>renderSeries(s,{},saved.display_year)).join('');status.textContent='已读取旧版本，没有重算或调用AI。';}catch(error){status.textContent='无法读取：'+error.message;}finally{button.disabled=false;}
      }));
    };paint();
  }
  root.IDOSMacroView={render,renderSaved,renderSeries,annualCards,periodHtml,validationHtml,trendChartHtml,trendRows,annualChartHtml,errorChartHtml,currentYearSummary,reviewWindow};
  if(typeof module!=='undefined'&&module.exports)module.exports=root.IDOSMacroView;
})(typeof window!=='undefined'?window:globalThis);
