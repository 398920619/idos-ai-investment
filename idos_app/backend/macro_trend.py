"""Dated descriptive trends. No policy forecast or recession classification."""
import calendar
import datetime as dt
import math
import re

US_GDP_LEVEL = '美国实际GDP水平（季调折年）'
US_CPI_YOY = '美国总体CPI（未季调同比）'
US_CPI_MOM = '美国总体CPI（季调环比）'
US_CORE_MOM = '美国核心CPI（季调环比）'
CN_CPI_MOM = '中国总体CPI（环比）'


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
        direction = '横盘'
        if abs(delta) > threshold and not math.isclose(abs(delta), threshold, abs_tol=1e-9):
            direction = '上行' if delta > 0 else '下行'
        out.update(status='available',direction=direction,
                   previous_mean=before,recent_mean=after,change_pp=delta,rows=rows,
                   previous_periods=[r['period'] for r in rows[:width]],recent_periods=[r['period'] for r in rows[width:]])
    except (ValueError,TypeError,KeyError) as exc:out['reason']=str(exc)
    return out


def _observation(label, series, digits=2):
    rows = series.get('rows') or []
    last = rows[-1] if rows else {}
    previous = rows[-2] if len(rows) >= 2 else {}
    return {'label': label, 'value': last.get('value'), 'period': last.get('period'),
            'previous_value': previous.get('value'), 'previous_period': previous.get('period'),
            'source': series.get('source'), 'published_at': last.get('published_at'),
            'status': series.get('status'), 'digits': digits}


def _us_gdp_comparisons(series):
    rows = series.get('level_rows') or series.get('rows') or []
    levels = {r['period']: r['value'] for r in rows if r['value'] > 0}
    results = []
    for label, shift in [('实际GDP单季同比', 4), ('实际GDP季调季度环比（未折年）', 1)]:
        rates = []
        for period, value in sorted(levels.items()):
            index, _ = period_index(period, 'quarterly')
            year, quarter = divmod(index-shift-1, 4)
            base = levels.get(f'{year}Q{quarter+1}')
            if base:
                rates.append({'period': period, 'value': (value/base-1)*100})
        results.append(_observation(label, {**series, 'rows': rates}))
    return results


def _china_gdp_comparisons(period):
    # Point-in-time official release supplements the cumulative series used by the axis.
    from pathlib import Path
    import json
    checks = json.loads(Path(__file__).with_name('macro_release_checks.json').read_text(encoding='utf-8'))['checks']
    labels = {'china.gdp_single_yoy': '实际GDP单季同比', 'china.gdp_qoq': '实际GDP季调季度环比'}
    quarter = (period or '').removesuffix('（累计同比）')
    return [_observation(labels[r['field']], {'rows': [r], 'source': r['source_url'],
                                             'status': 'official_checked'}, digits=1)
            for r in checks if r['field'] in labels and r['period'] == quarter]


def _us_cpi_gap(yoy):
    level_rows = yoy.get('level_rows') or []
    rate_rows = yoy.get('rows') or []
    if not level_rows:
        return None
    latest = level_rows[-1]['period']
    if rate_rows and latest <= rate_rows[-1]['period']:
        return None
    year, month = latest.split('-')
    base = f'{int(year)-1}-{month}'
    if any(row['period'] == base and row['value'] > 0 for row in level_rows):
        return None
    official_gap = latest == '2026-10'
    source = 'https://www.bls.gov/news.release/archives/cpi_11102026.htm' if official_gap else yoy.get('source')
    status = '官方未发布，' if official_gap else '暂无法计算，'
    return {'period': latest, 'base_period': base, 'source': source,
            'reason': f'{latest} 总体 CPI 同比{status}缺少 {base} 基期指数'}


def clock(snap,region):
    country='usa' if region=='US' else 'china'
    data=snap[country];provenance=snap.get('field_provenance',{})
    evidence={}
    axis_series = {}
    for prefix,field,freq in [('gdp','gdp' if region=='US' else 'gdp_yoy','quarterly'),('cpi','cpi_yoy','monthly')]:
        meta=provenance.get(country+'.'+field,{})
        values=data.get(prefix+'_hist') or [];periods=data.get(prefix+'_periods') or []
        series={**meta,'frequency':freq,'rows':[{'period':p,'value':v} for p,v in zip(periods,values)] if len(values)==len(periods) else []}
        axis_series[prefix] = series
        evidence[prefix]=trend(series)
    growth_basis = '实际GDP季调环比折年率' if region == 'US' else '实际GDP累计同比'
    price_basis = '总体CPI未季调同比' if region == 'US' else '总体CPI同比'
    evidence['gdp']['label'] = growth_basis
    evidence['cpi']['label'] = price_basis
    metrics = [_observation(growth_basis, axis_series['gdp'])]
    price_details = []
    gap = None
    if region=='US':
        us = snap.get('dated_us',{})
        for name,series in us.items():
            if series.get('transform') != 'level':
                evidence[name] = {**trend(series), 'label': name}
        us_yoy = us.get(US_CPI_YOY) or {}
        mom = us.get(US_CPI_MOM) or {}
        mom_key = US_CPI_MOM
        metrics += _us_gdp_comparisons(us.get(US_GDP_LEVEL) or {})
        gap = _us_cpi_gap(us_yoy)
        price_details = [
            _observation('总体CPI指数（未季调）', {**us_yoy, 'rows': us_yoy.get('level_rows', [])}, digits=3),
            _observation('核心CPI季调环比', us.get(US_CORE_MOM) or {}, digits=1),
        ]
    else:
        metrics += _china_gdp_comparisons(metrics[0]['period'])
        cpi = snap.get('dated_china', {}).get('CPI') or {}
        mom = {**cpi, 'rows': cpi.get('monthly_change', [])}
        mom_key = CN_CPI_MOM
        evidence[mom_key] = {**trend(mom), 'label': mom_key}
    metrics.append(_observation(price_basis, axis_series['cpi']))
    metrics.append(_observation('总体CPI季调环比' if region == 'US' else '总体CPI环比（官方发布口径）', mom, digits=1))
    metrics.extend(price_details)
    g,i=evidence['gdp'],evidence['cpi']
    if region!='US':g['method']='相邻披露季度的累计同比比较；累计窗口不同，不代表单季增速变化'
    monthly = evidence.get(mom_key, {})
    divergent = (i['status'] == monthly.get('status') == 'available'
                 and i['direction'] != monthly['direction'])
    label = ' · '.join([
        growth_basis+'动量'+g['direction'],
        'CPI同比／环比动量分化' if divergent else price_basis+'动量'+i['direction'],
    ])
    return {'region':'美国' if region=='US' else '中国','growth':data.get('gdp' if region=='US' else 'gdp_yoy'),
        'inflation':data.get('cpi_yoy'),'growth_z':None,'inflation_z':None,
        'growth_change_pp':g.get('change_pp'),'inflation_change_pp':i.get('change_pp'),
        'phase':label,'phase_label':label,'overweight':'不由趋势单独推导','underweight':'不由趋势单独推导',
        'growth_basis':growth_basis,'inflation_basis':price_basis,'observations':metrics,
        'inflation_yoy_gap':gap,'inflation_mom_key':mom_key,
        'logic':'同比比较去年同期，环比比较上一期。增速的两次读数相减，以百分点计。',
        'method':'横轴比较相邻两季的GDP增速，纵轴比较相邻两个三月窗口的CPI同比均值。环比动量作为辅助读数。',
        'trend_evidence':evidence}
