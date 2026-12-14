"""Dated latest-vintage macro series. Explicitly not a real-time-vintage backtest."""
import csv
import io
import math
import re
import urllib.request
import requests
from datetime import datetime, timezone

FRED={'美国实际GDP（季调环比折年率）':('A191RL1Q225SBEA','quarterly','percent'),
      '美国总体CPI（未季调同比）':('CPIAUCNS','monthly','yoy'),
      '美国核心CPI（未季调同比）':('CPILFENS','monthly','yoy'),
      '美国总体CPI（季调环比）':('CPIAUCSL','monthly','mom'),
      '美国核心CPI（季调环比）':('CPILFESL','monthly','mom')}
# Levels are kept separately: an annual GDP growth rate is computed from
# comparable GDP levels, never an average of quarterly annualized rates.
FRED_LEVELS={'美国实际GDP水平（季调折年）':('GDPC1','quarterly','level')}

def next_period(period,horizon,frequency):
    if not period:return None
    if frequency=='quarterly':
        m=re.search(r'(\d{4})Q([1-4])',period)
        if not m:return None
        n=int(m[1])*4+int(m[2])-1+horizon
        return f'{n//4}Q{n%4+1}'
    if frequency=='monthly':
        m=re.search(r'(\d{4})\D+(\d{1,2})',period)
        if not m or not 1<=int(m[2])<=12:return None
        n=int(m[1])*12+int(m[2])-1+horizon
        return f'{n//12}-{n%12+1:02}'
    return '观察期后'+str(horizon)+'个交易日（交易日历未接入）'

def _fred_download(series_id,freq,transform):
    url='https://fred.stlouisfed.org/graph/?g=none' # source link only; request uses fixed export endpoint
    url='https://fred.stlouisfed.org/graph/?id='+series_id
    response=requests.get('https://fred.stlouisfed.org/graph/fredgraph.csv?id='+series_id,timeout=15)
    response.raise_for_status();raw=response.content
    if len(raw)>2000000:raise ValueError('宏观序列过大')
    rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))));values={}
    for r in rows:
        date=r.get('DATE') or r.get('observation_date')
        try:v=float(r[series_id]);d=datetime.strptime(date,'%Y-%m-%d')
        except (ValueError,TypeError,KeyError):continue
        if math.isfinite(v):values[(d.year,d.month)]=v
    out=[];levels=[]
    for (year,month),v in sorted(values.items()):
        levels.append({'period':f'{year}Q{(month-1)//3+1}' if freq=='quarterly' else f'{year}-{month:02}', 'value':v,'published_at':None})
        value=v
        if transform in ('yoy','mom'):
            previous=(year-1,month) if transform=='yoy' else ((year-1,12) if month==1 else (year,month-1))
            if previous not in values or values[previous]<=0:continue
            value=(v/values[previous]-1)*100
        out.append({'period':f'{year}Q{(month-1)//3+1}' if freq=='quarterly' else f'{year}-{month:02}', 'observation_date':f'{year}-{month:02}-01','value':value,'index_value':v if transform in ('yoy','mom') else None,'published_at':None})
    return {'rows':out[-180:],'level_rows':levels[-192:],'transform':transform,'series_id':series_id,'source':url,'frequency':freq,'vintage':'本次下载的最新修订历史；历史可见版本未接入','fetched_at':datetime.now(timezone.utc).isoformat()}


def _official_fallback(series_id, freq, transform):
    import requests
    if series_id=='A191RL1Q225SBEA':
        from bs4 import BeautifulSoup
        url='https://www.bea.gov/data/gdp/gross-domestic-product'
        response=requests.get(url,timeout=12);response.raise_for_status()
        soup=BeautifulSoup(response.text,'html.parser');rows=[]
        for tr in soup.select('tr.item-fact-row'):
            cells=tr.find_all('td')
            if len(cells)!=2:continue
            label=cells[0].get_text(' ',strip=True);value=cells[1].get_text(strip=True)
            match=re.fullmatch(r'Q([1-4]) (\d{4})(?: \([^)]*\))?',label)
            if match and re.fullmatch(r'[+-]?\d+(?:\.\d+)?%',value):
                rows.append({'period':match[2]+'Q'+match[1],'value':float(value[:-1]),'published_at':None})
        rows.sort(key=lambda r:r['period'])
        note='BEA官方最新季度摘要；历史不足时不生成预测或回测'
    elif series_id in ('CPIAUCNS','CPILFENS','CPIAUCSL','CPILFESL'):
        ids={'CPIAUCNS':'CUUR0000SA0','CPILFENS':'CUUR0000SA0L1E','CPIAUCSL':'CUSR0000SA0','CPILFESL':'CUSR0000SA0L1E'}
        url='https://api.bls.gov/publicAPI/v2/timeseries/data/'+ids[series_id]
        response=requests.get(url,timeout=12);response.raise_for_status();payload=response.json()
        if payload.get('status')!='REQUEST_SUCCEEDED':raise ValueError('BLS未返回成功状态')
        values={}
        for item in payload['Results']['series'][0]['data']:
            if not re.fullmatch(r'M(0[1-9]|1[0-2])',item['period']):continue
            try:value=float(item['value'])
            except (ValueError,TypeError):continue
            if math.isfinite(value):values[(int(item['year']),int(item['period'][1:]))]=value
        rows=[]
        for (year,month),value in sorted(values.items()):
            prev=(year-1,month) if transform=='yoy' else ((year-1,12) if month==1 else (year,month-1))
            if values.get(prev,0)>0:
                rows.append({'period':f'{year}-{month:02}','value':(value/values[prev]-1)*100,'index_value':value,'published_at':None})
        note='BLS官方指数按日历计算变化率；默认公开接口历史窗口有限'
    else:raise ValueError('该水平序列没有可替代的官方摘要接口')
    if not rows:raise ValueError('官方备用接口无可解析观察值')
    levels=[{'period':f'{y}-{m:02}','value':v,'published_at':None} for (y,m),v in sorted(values.items())] if series_id!='A191RL1Q225SBEA' else []
    return {'rows':rows,'level_rows':levels,'transform':transform,'series_id':series_id,'source':url,'frequency':freq,'vintage':note,'fetched_at':datetime.now(timezone.utc).isoformat(),'status':'official_fallback'}


def fred(series_id,freq,transform):
    import json
    from pathlib import Path
    path=MACRO_CACHE / (series_id+'-'+transform+'.json')
    failures=[]
    for name,loader in [('FRED',_fred_download),('官方备用',_official_fallback)]:
        try:
            result=loader(series_id,freq,transform)
            if not result.get('rows'):raise ValueError('观察值为空')
            result.setdefault('status','live');result['fetch_failures']=failures
            try:
                path.parent.mkdir(parents=True,exist_ok=True)
                temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8');temporary.replace(path)
            except OSError:pass
            return result
        except Exception as exc:failures.append(name+':'+type(exc).__name__)
    try:
        result=json.loads(path.read_text(encoding='utf-8'))
        if not result.get('rows'):raise ValueError('缓存为空')
        return {**result,'status':'stale_cache','fetch_failures':failures,'warning':'当前接口失败，显示上次成功数据；不是实时更新'}
    except (OSError,ValueError):raise ValueError('美国数据获取失败：'+'；'.join(failures))


from pathlib import Path
MACRO_CACHE=Path(__file__).resolve().parents[1]/'upgrade'/'cache'/'macro-series'

def china(kind):
    import akshare as ak
    if kind=='GDP':
        df=ak.macro_china_gdp();rows=[]
        for _,r in df.iterrows():
            label=str(r.get('季度',''));year=re.search(r'(\d{4})',label);q=re.search(r'第(?:1[-—])?([1-4])季度',label)
            if not year or not q:continue
            try:v=float(r['国内生产总值-同比增长'])
            except (ValueError,TypeError,KeyError):continue
            if math.isfinite(v):rows.append({'period':year[1]+'Q'+q[1]+'（累计同比）','value':v,'published_at':None})
        freq='quarterly';source='国家统计局，经 AKShare macro_china_gdp 聚合'
    else:
        df=ak.macro_china_cpi();rows=[]
        monthly_change = {}
        for _,r in df.iterrows():
            found=re.search(r'(\d{4})\D+(\d{1,2})',str(r.get('月份','')))
            if not found:continue
            period = f'{found[1]}-{int(found[2]):02}'
            try:
                change = float(r['全国-环比增长'])
                if math.isfinite(change):
                    monthly_change[period] = {'period': period, 'value': change, 'published_at': None}
            except (ValueError, TypeError, KeyError):
                pass
            try:v=float(r['全国-同比增长'])
            except (ValueError,TypeError,KeyError):continue
            if math.isfinite(v):rows.append({'period':period,'value':v,'published_at':None})
        freq='monthly';source='国家统计局，经 AKShare macro_china_cpi 聚合'
    unique={r['period']:r for r in rows}
    series = {'rows':[unique[k] for k in sorted(unique)][-180:],'source':source,'frequency':freq,'vintage':'本次下载历史；历史发布版本未核验','fetched_at':datetime.now(timezone.utc).isoformat()}
    if kind != 'GDP':
        series['monthly_change'] = [monthly_change[k] for k in sorted(monthly_change)][-180:]
    return series

def backtest(n_test=8,min_train=24):
    from dynamic_economy import forecast_indicator
    import numpy as np
    n_test=max(3,min(int(n_test),24));out=[];errors=[]
    specs=[('中国GDP累计同比',lambda:china('GDP')),('中国CPI同比',lambda:china('CPI'))]+[(name,lambda spec=spec:fred(*spec)) for name,spec in FRED.items()]
    for name,loader in specs:
        try:
            data=loader();rows=data['rows']
            if len(rows)<min_train+3:raise ValueError('带日期历史不足')
            actual=[];pred=[];naive=[];dates=[];points=[];covered=[]
            for i in range(max(min_train,len(rows)-n_test),len(rows)):
                train=[r['value'] for r in rows[:i]]
                f=forecast_indicator(train,horizon=1,name=name)
                if not f or f.get('forecast') is None:
                    points.append({'target_period':rows[i]['period'],'status':'failed','error':'模型未输出；没有伪装降级成功'});continue
                v=rows[i]['value'];a=f['forecast'];last=train[-1]
                actual.append(v);pred.append(a);naive.append(last);dates.append(rows[i]['period'])
                lo,hi=f.get('lo'),f.get('hi')
                if lo is not None and hi is not None:covered.append(lo<=v<=hi)
                points.append({'target_period':rows[i]['period'],'training_last_period':rows[i-1]['period'],'prediction_generated_at':datetime.now(timezone.utc).isoformat(),'historical_information_cutoff':None,'actual_published_at':rows[i].get('published_at'),'actual_vintage':data['vintage'],'forecast':a,'actual':v,'naive':last,'lo':lo,'hi':hi,'status':'retrospective_latest_vintage','input_periods':[r['period'] for r in rows[:i]],'input_values':train})
            if len(actual)<3:raise ValueError('有效预测不足3点')
            a=np.array(actual);p=np.array(pred);nv=np.array(naive)
            rm=float(np.sqrt(np.mean((p-a)**2)));rn=float(np.sqrt(np.mean((nv-a)**2)))
            changed=np.abs(a-nv)>1e-9
            def direction(x):return float(np.mean(np.sign((x-nv)[changed])==np.sign((a-nv)[changed]))) if changed.any() else None
            out.append({'name':name,'dates':dates,'actual':actual,'pred':pred,'naive':naive,'points':len(actual),'details':points,'rmse_model':rm,'rmse_naive':rn,'mae_model':float(np.mean(abs(p-a))),'mae_naive':float(np.mean(abs(nv-a))),'dir_hit_model':direction(p),'dir_hit_naive':direction(nv),'beat_naive':rm<rn,'skill_score':1-rm/rn if rn else None,'interval_coverage':sum(covered)/len(covered) if covered else None,'interval_note':'模型区间包络，未校准；覆盖率仅描述本次样本','source':data['source'],'frequency':data['frequency'],'vintage':data['vintage'],'fetched_at':data['fetched_at']})
        except Exception as e:errors.append({'name':name,'error':str(e) if isinstance(e,ValueError) else type(e).__name__,'status':'unavailable'})
    return {'as_of':datetime.now(timezone.utc).isoformat(),'indicators':out,'errors':errors,'note':'基于最新修订历史数据的探索性滚动回测；不是历史信息集回测。每次模型仅使用切片之前的观察值，但发布时间与历史修订版本尚未接入，不声称无前视偏差。目标为下一观察期；区间未经校准。美国数据来自FRED（BEA/BLS），失败明确列出。'}
