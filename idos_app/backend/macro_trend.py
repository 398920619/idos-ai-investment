"""Dated descriptive trends. No policy forecast or recession classification."""
import calendar
import datetime as dt
import math
import re


def period_index(period, frequency):
    text=str(period).replace('（累计同比）','')
    pattern=r'(\d{4})Q([1-4])' if frequency=='quarterly' else r'(\d{4})-(\d{2})'
    m=re.fullmatch(pattern,text)
    if not m: raise ValueError('观察期格式无效')
    year,part=map(int,m.groups())
    size=4 if frequency=='quarterly' else 12
    if not 1<=part<=size: raise ValueError('观察期无效')
    month=part*3 if size==4 else part
    return year*size+part,dt.date(year,month,calendar.monthrange(year,month)[1])


def trend(series, today=None, threshold=.1):
    today=today or dt.date.today()
    frequency=series.get('frequency')
    # Two adjacent quarters or two adjacent three-month windows: six months total.
    width=1 if frequency=='quarterly' else 3
    out={'status':'unavailable','direction':'无法判断','frequency':frequency,
         'source':series.get('source'),'fetched_at':series.get('fetched_at'),
         'vintage':series.get('vintage'),'threshold_pp':threshold,
         'method':'相邻季度比较' if width==1 else '最近3个月均值减此前3个月均值',
         'threshold_note':'±0.1个百分点为描述性横盘阈值，非统计显著性或官方标准'}
    try:
        if frequency not in ('monthly','quarterly'):raise ValueError('频率未识别')
        if series.get('status') in ('stale','stale_cache','fallback','unavailable'):raise ValueError('来源过期或为参考值')
        rows=series.get('rows',[])[-2*width:]
        if len(rows)!=2*width:raise ValueError('日期完整的历史不足')
        indices=[]
        for row in rows:
            index,end=period_index(row['period'],frequency);indices.append(index)
            value=row['value']
            if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value):raise ValueError('数值无效')
        if any(b-a!=1 for a,b in zip(indices,indices[1:])):raise ValueError('观察期重复、乱序或断档')
        age=(today-end).days
        if age<0:raise ValueError('观察期尚未结束')
        if age>(150 if width==1 else 75):raise ValueError('最新观察期过旧')
        before=sum(r['value'] for r in rows[:width])/width
        after=sum(r['value'] for r in rows[width:])/width
        delta=after-before
        out.update(status='available',direction='上行' if delta>threshold else '下行' if delta<-threshold else '横盘',
                   previous_mean=before,recent_mean=after,change_pp=delta,rows=rows,
                   previous_periods=[r['period'] for r in rows[:width]],recent_periods=[r['period'] for r in rows[width:]])
    except (ValueError,TypeError,KeyError) as exc:out['reason']=str(exc)
    return out


def clock(snap,region):
    country='usa' if region=='US' else 'china'
    data=snap[country];provenance=snap.get('field_provenance',{})
    evidence={}
    for prefix,field,freq in [('gdp','gdp' if region=='US' else 'gdp_yoy','quarterly'),('cpi','cpi_yoy','monthly')]:
        meta=provenance.get(country+'.'+field,{})
        values=data.get(prefix+'_hist') or [];periods=data.get(prefix+'_periods') or []
        series={**meta,'frequency':freq,'rows':[{'period':p,'value':v} for p,v in zip(periods,values)] if len(values)==len(periods) else []}
        evidence[prefix]=trend(series)
    if region=='US':
        for name,series in snap.get('dated_us',{}).items():evidence[name]=trend(series)
    g,i=evidence['gdp'],evidence['cpi']
    if region!='US':g['method']='相邻披露季度的累计同比比较；累计窗口不同，不代表单季增速变化'
    valid=g['status']==i['status']=='available'
    label='增长'+g['direction']+'／通胀'+i['direction'] if valid else '数据不足或过期'
    inflation_directions={v['direction'] for k,v in evidence.items() if 'CPI' in k and v['status']=='available'}
    if len(inflation_directions)>1:label+=' · 通胀信号分化'
    return {'region':'美国' if region=='US' else '中国','growth':data.get('gdp' if region=='US' else 'gdp_yoy'),
        'inflation':data.get('cpi_yoy'),'growth_z':None,'inflation_z':None,
        'growth_change_pp':g.get('change_pp'),'inflation_change_pp':i.get('change_pp'),
        'phase':label,'phase_label':label,'overweight':'不由趋势单独推导','underweight':'不由趋势单独推导',
        'logic':'水平、动量和政策分别判断；不同通胀口径冲突时不输出统一下降结论。',
        'method':'GDP比较相邻季度，CPI比较相邻3个月均值；均展示六个月观察窗口，截止期可能不同。不是衰退认定或政策预测。',
        'trend_evidence':evidence}
