/* Source-bound observation charts and a read-only research search. */
(() => {
  'use strict';
  const colors = ['#456bc1','#8665ae','#2e6582'];
  const make = (tag, text) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    return node;
  };
  const finite = value => typeof value === 'number' && Number.isFinite(value);
  const number = value => value.toLocaleString('zh-CN',{maximumFractionDigits:5});
  const reading = row => finite(row.value) ? number(row.value)+' '+row.unit
    : finite(row.low) && finite(row.high) ? number(row.low)+' 至 '+number(row.high)+' '+row.unit : '官方未发布';
  const link = (label, href) => {
    const a = make('a', label);
    if (/^(https:\/\/|\/(?!\/))/.test(href || '')) a.href = href;
    return a;
  };
  const dataUrl = id => '/data?'+new URLSearchParams({id});
  function group(rows) {
    const groups = new Map();
    for (const row of rows) {
      if (!groups.has(row.series)) groups.set(row.series, []);
      groups.get(row.series).push(row);
    }
    return groups;
  }
  function grid(rows, cutoff='') {
    const host=make('div');host.className='research-observation-table';
    const table=make('table'),head=make('thead'),header=make('tr'),body=make('tbody');
    for (const text of ['期间','指标','读数','性质','发布','资料']) {
      const col=make('th',text);col.scope='col';header.append(col);
    }
    head.append(header);table.append(head,body);host.append(table);
    for (const row of rows) {
      const tr=make('tr');
      for (const value of [row.period,row.name,reading(row),row.kind_label,row.published_at || '未记录']) tr.append(make('td',value));
      const cell=make('td');
      const url=dataUrl(row.id)+(cutoff?'&as_of='+encodeURIComponent(cutoff):'');
      cell.append(link('查数与来源',url),document.createTextNode(' · '),link('原文',row.source));
      tr.append(cell);body.append(tr);
    }
    return host;
  }
  const svgNode = (tag, attrs={}, label) => {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,value);
    if (label != null) el.textContent=label;
    return el;
  };
  function chart(rows, title, note, periodKeys) {
    const host=make('section');host.className='research-observation-chart';
    host.append(make('h3',title),make('p',note));
    const valid=rows.filter(r=>finite(r.value)||finite(r.low)&&finite(r.high));
    if (!valid.length) {host.append(make('p','该截止日期没有可绘制的读数。'));return host;}
    const keys=periodKeys||[...new Set(valid.map(r=>r.period))].sort();
    const groups=group(valid);
    const allValues=valid.flatMap(r=>finite(r.value)?[r.value]:[r.low,r.high]);
    const low=Math.min(0,...allValues),high=Math.max(1,...allValues);
    const width=840,height=248,left=64,top=20,plotWidth=726,plotHeight=180;
    const y=v=>top+(high-v)/(high-low)*plotHeight;
    const x=k=>left+keys.indexOf(k)*plotWidth/Math.max(1,keys.length-1);
    const drawing=svgNode('svg',{viewBox:`0 0 ${width} ${height}`,role:'img','aria-label':title+'，'+valid[0].unit});
    for (const value of [...new Set([low,0,high])]) {
      drawing.append(svgNode('line',{x1:left,x2:left+plotWidth,y1:y(value),y2:y(value),stroke:'#c8d6ec'}),
        svgNode('text',{x:left-7,y:y(value)+4,'text-anchor':'end',class:'data-chart-axis'},number(value)));
    }
    for(const key of keys) drawing.append(svgNode('text',{x:x(key),y:224,'text-anchor':'middle',class:'data-chart-axis'},key));
    const legend=make('div');legend.className='data-chart-legend';
    let index=0;
    for(const series of groups.values()){
      const color=colors[index++%colors.length],byPeriod=new Map(series.map(r=>[r.period,r]));
      const marker=make('span',series[0].name);marker.style.setProperty('--chart-color',color);legend.append(marker);
      let previous=null;
      for (const key of keys) {
        const row=byPeriod.get(key),at=x(key);
        if(!row){previous=null;continue;}
        if(finite(row.value)){
          const dashed=row.kind==='forecast';
          if(previous) drawing.append(svgNode('line',{x1:previous.x,x2:at,y1:previous.y,y2:y(row.value),stroke:color,'stroke-width':2.5,
            ...(dashed||previous.dashed?{'stroke-dasharray':'7 5'}:{})}));
          const point=svgNode('circle',{cx:at,cy:y(row.value),r:4.5,fill:dashed?'white':color,stroke:color,'stroke-width':2});
          point.append(svgNode('title',{},row.name+' · '+key+' · '+reading(row)+' · '+row.kind_label));
          drawing.append(point);previous={x:at,y:y(row.value),dashed};
        } else {
          const bar=svgNode('line',{x1:at-8,x2:at-8,y1:y(row.low),y2:y(row.high),stroke:color,'stroke-width':6,'stroke-linecap':'round'});
          bar.append(svgNode('title',{},row.name+' · '+key+' · '+reading(row)));
          drawing.append(bar);previous=null;
        }
      }
    }
    host.append(legend,drawing);
    const details=make('details');details.append(make('summary','查看逐点数值、发布日期与原文'),grid(rows));host.append(details);
    return host;
  }
  function panorama(trends){
    return [
      chart(trends.market,'中国潮玩零售额（亿元人民币）',
        'TOP TOY 申请稿的 2020–2025 年同口径历史估算复合增速为 28.6%。实线为历史估算，虚线为原报告预测。缺年留空。',
        Array.from({length:11},(_,i)=>String(2020+i))),
      chart(trends.peers,'泡泡玛特与 TOP TOY · 季度收入同比（%）',
        '泡泡玛特为集团全球口径，TOP TOY 为品牌全球对外收入。竖线保留公告区间，泡泡玛特二季度单季空缺。',
        ['2026Q1','2026Q2','2026Q3'])
    ];
  }
  window.IDOSResearchData={panorama};
  if (!document.getElementById('researchData')) return;
  const query=document.getElementById('dataQuery'),cutoff=document.getElementById('dataCutoff');
  const detail=document.getElementById('dataDetail'),results=document.getElementById('dataResults'),status=document.getElementById('dataStatus');
  const parameters=new URLSearchParams(location.search);
  query.value=parameters.get('q')||'';cutoff.value=parameters.get('as_of')||'';
  let request=0;
  async function fetchData(path){
    const response=await fetch(path,{cache:'no-store'}),data=await response.json();
    if(!response.ok)throw Error(data.detail||'查询未完成');
    return data;
  }
  async function load(identity){
    const current=++request,asOf=cutoff.value;
    detail.replaceChildren();detail.hidden=true;results.replaceChildren();status.textContent='正在查询本地研究数据…';
    try{
      const filter=new URLSearchParams({q:query.value.trim()});if(asOf)filter.set('as_of',asOf);
      const data=await fetchData('/api/research-data?'+filter);
      if(current!==request)return;
      const groups=group(data.observations||[]);
      status.textContent=groups.size?'找到 '+groups.size+' 个口径，共 '+data.observations.length+' 条观测。':'该关键词和截止日期没有已收录记录。';
      for(const series of groups.values()){
        const latest=series.at(-1),box=make('details');box.className='data-series';
        box.append(make('summary',latest.name+' · '+series.length+' 条'),make('p',latest.scope+' · '+latest.provider),
          make('p',latest.basis),grid([...series].reverse(),asOf));
        if(query.value.trim()||groups.size===1)box.open=true;
        results.append(box);
      }
      if(!identity)return;
      const suffix=asOf?'?'+new URLSearchParams({as_of:asOf}):'';
      const version=await fetchData('/api/research-data/'+encodeURIComponent(identity)+suffix);
      if(current!==request)return;
      const record=version.observation;
      detail.hidden=false;
      detail.append(make('h2',record.name),make('p',record.period+' · '+reading(record)+' · '+record.kind_label),
        make('p',record.scope+' · '+record.provider),make('p',record.basis),
        make('p','发布日期 '+(record.published_at||'未记录')+' · 可见日期 '+record.available_at),
        link(record.locator||'查看原文',record.source));
      if(record.formula)detail.append(make('p',record.formula));
      detail.append(make('h3','同口径版本'),grid(version.versions,asOf),make('h3','引用报告'));
      for(const report of version.reports){
        const line=make('p');
        line.append(link((report.name||report.code)+' · '+report.created_on,
          '/analysis?'+new URLSearchParams({code:report.code,version:report.version,tab:'report'})+'#industry'));
        detail.append(line);
      }
      if(!version.reports.length)detail.append(make('p','暂无已关联的保存报告。'));
    }catch(error){if(current===request)status.textContent=error.message;}
  }
  document.getElementById('dataSearch').onsubmit=event=>{event.preventDefault();load();};
  for(const button of document.querySelectorAll('[data-query]'))button.onclick=()=>{query.value=button.dataset.query;load();};
  load(parameters.get('id'));
})();
