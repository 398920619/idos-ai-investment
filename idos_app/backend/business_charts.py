"""Presentation of explicitly selected frozen UE metrics, without rebuilding them."""
import io
import math

NAMES={'current':'当前','breakeven':'盈亏平衡','mature':'终局/成熟'}
def finite(v):return type(v) in (int,float) and math.isfinite(v)

def specs(model):
    detail=model.get('operating_detail') or {}
    result=[]
    growth=model.get('industry_growth') or {};data=growth.get('input') or {}
    series=[]
    for kind,label in [('actual','历史实际'),('historical_estimate','机构历史估算'),('forecast','外部预测')]:
        rows=[{'year':r['year'],'value':r['value']} for r in data.get('points',[]) if r['kind']==kind and finite(r.get('value'))]
        if rows:series.append({'label':label,'rows':rows,'dashed':kind=='forecast'})
    for s in (growth.get('scenarios') or {}).values():
        if s['rows']:series.append({'label':s['label'],'rows':[{'year':r['year'],'value':r['market']} for r in s['rows']], 'dashed':True})
    if series:result.append({'kind':'trend','title':'行业规模与增长情景','currency':data.get('currency',''),'series':series,
                            'note':'虚线为外部预测或条件情景；缺年不连线；来源与口径详见数值表。'})
    if not detail or detail.get('status')=='not_applicable':return result
    for key,title in NAMES.items():
        check=(detail.get('stages') or {}).get(key) or {}
        rows=check.get('reconciliation') or []
        stage=(model.get('input',{}).get('stages') or {}).get(key) or {}
        metrics=(model.get('ue',{}).get(key) or {}).get('metrics') or {}
        if not check.get('scope_ok') or len(rows)!=2 or not all(r.get('complete') and finite(r.get('difference')) and abs(r['difference'])<1e-8 for r in rows):continue
        revenue,profit,extra=metrics.get('revenue'),metrics.get('operating_profit'),metrics.get('step_fixed_cost')
        if not all(finite(v) for v in [revenue,profit,extra,stage.get('volume'),stage.get('variable_cost_per_unit'),stage.get('fixed_cost')]):continue
        variable=stage['volume']*stage['variable_cost_per_unit'];fixed=stage['fixed_cost']
        if not finite(variable) or abs(revenue-variable-fixed-extra-profit)>max(1,abs(revenue))*1e-9:continue
        result.append({'kind':'waterfall','title':title+'成本利润','currency':stage.get('currency') or '', 'period':stage.get('period') or '',
          'bars':[{'label':'净收入','start':0,'end':revenue,'value':revenue},
                  {'label':'现金变动成本','start':revenue,'end':revenue-variable,'value':-variable},
                  {'label':'现金固定费','start':revenue-variable,'end':revenue-variable-fixed,'value':-fixed},
                  {'label':'扩容经营费','start':revenue-variable-fixed,'end':profit,'value':-extra},
                  {'label':'现金经营利润','start':0,'end':profit,'value':profit}],
          'note':'同期间现金经营口径；不是净利润或FCFF，来源与可实现性仍待核验。'})
    cash=detail.get('cash_path') or {};rows=cash.get('rows') or []
    if any(finite(r.get('cash_balance')) for r in rows):
        result.append({'kind':'cash','title':'逐月现金路径（条件值）','currency':model.get('input',{}).get('operating_detail',{}).get('cash_path',{}).get('currency') or '',
          'rows':[{k:r.get(k) for k in ('month','cash_balance','cumulative_project_cash')} for r in rows],
          'note':'蓝：现金余额（含融资）；紫：累计项目现金（不含融资）。缺失处不连线；不是月内峰值。'})
    return result

def png(spec):
    """One offline raster used by HTML, Word and PDF; exact values remain in tables."""
    from PIL import Image,ImageDraw,ImageFont
    from report_fonts import FONT_PATH
    image=Image.new('RGB',(1500,680),'white');draw=ImageDraw.Draw(image)
    fonts={size:ImageFont.truetype(str(FONT_PATH),size) for size in (23,26,32)}
    def text(x,y,value,size=26,anchor='la',fill='#304361'):
        value=str(value)
        while draw.textlength(value,font=fonts[size])>1380:
            value=value[:-8]+'…'
        draw.text((x,y),value,font=fonts[size],fill=fill,anchor=anchor)
    def number(v):
        if abs(v)>=1e9:return format(v,'.4g')
        return format(0 if v==0 else v,',.2f').rstrip('0').rstrip('.')
    text(65,25,spec['title']+' · '+spec['currency']+' '+str(spec.get('period') or ''),32)
    if spec['kind']=='waterfall':
        bars=spec['bars'];values=[v for b in bars for v in (b['start'],b['end'])]
    elif spec['kind']=='trend':
        values=[v for s in spec['series'] for r in s['rows'] for v in (r['value'],r.get('low'),r.get('high')) if finite(v)]
    else:values=[r[k] for r in spec['rows'] for k in ('cash_balance','cumulative_project_cash') if finite(r.get(k))]
    lo=min(0,*values);hi=max(1,*values);y=lambda v:490-(v-lo)/(hi-lo)*340
    draw.line((100,y(0),1420,y(0)),fill='#bac8df',width=2)
    if spec['kind']=='waterfall':
        for i,b in enumerate(bars):
            x=155+i*260;top=min(y(b['start']),y(b['end']));bottom=max(top+2,max(y(b['start']),y(b['end'])))
            draw.rectangle((x,top,x+150,bottom),fill='#5479c9' if i==0 else '#8b6bb1' if i==4 else '#a5b9dd')
            text(x+75,top-35,number(b['value']),anchor='ma');text(x+75,520,b['label'],23,anchor='ma')
    elif spec['kind']=='trend':
        years=sorted({r['year'] for s in spec['series'] for r in s['rows']});x=lambda v:140+(v-years[0])*1240/max(1,years[-1]-years[0])
        colors=['#456bc1','#8b6bb1','#647b92','#b48135','#7093a8','#6572ae']
        text(65,95,number(hi),23);text(65,495,number(lo),23)
        for i,s in enumerate(spec['series']):
            color=colors[i%len(colors)];previous=None
            for r in s['rows']:
                if not finite(r['value']):
                    if finite(r.get('low')) and finite(r.get('high')):
                        at=x(r['year'])-10
                        draw.line((at,y(r['low']),at,y(r['high'])),fill=color,width=8)
                    previous=None
                    continue
                point=(x(r['year']),y(r['value']))
                if previous and not spec.get('discrete') and r['year']==previous[0]+1:
                    a=previous[1]
                    if s['dashed']:
                        for k in range(0,20,2):draw.line((a[0]+(point[0]-a[0])*k/20,a[1]+(point[1]-a[1])*k/20,a[0]+(point[0]-a[0])*(k+1)/20,a[1]+(point[1]-a[1])*(k+1)/20),fill=color,width=4)
                    else:draw.line((*a,*point),fill=color,width=4)
                draw.ellipse((point[0]-5,point[1]-5,point[0]+5,point[1]+5),fill=color);previous=(r['year'],point)
            if spec.get('discrete'):
                text(100+440*(i%3),550+32*(i//3),s['label'],23,fill=color)
            else:
                text(140+i*205,565,s['label'],23,fill=color)
        for year in years:text(x(year),525,spec.get('axis_labels',{}).get(year,str(year)),23,anchor='ma')
    else:
        rows=spec['rows'];x=lambda i:140+i*1240/max(1,len(rows)-1)
        text(65,95,number(hi),23);text(65,495,number(lo),23)
        for key,color in [('cash_balance','#456bc1'),('cumulative_project_cash','#8b6bb1')]:
            previous=None
            for i,row in enumerate(rows):
                if not finite(row.get(key)):previous=None;continue
                point=(x(i),y(row[key]))
                if previous is not None:draw.line((*previous,*point),fill=color,width=5)
                draw.ellipse((point[0]-6,point[1]-6,point[0]+6,point[1]+6),fill=color);previous=point
        if rows:text(140,530,rows[0]['month'],23);text(1380,530,rows[-1]['month'],23,anchor='ra')
    text(65,630 if spec.get('discrete') else 610,spec['note'],23)
    out=io.BytesIO();image.save(out,format='PNG');return out.getvalue()
