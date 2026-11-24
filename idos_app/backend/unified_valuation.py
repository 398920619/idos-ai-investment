"""Simulation and point valuation call the same industry calculator."""
import math
import random
import copy
import hashlib
import json
import numpy as np
from upgrade.engine import evaluate_base, preferred_route
from upgrade.data_bridge import supplement


def snapshot_hash(stock):
    return hashlib.sha256(json.dumps(stock, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def simulate(stock, assumptions=None, channel=None, runs=1000, seed=20260928, dispersion=1, model=None):
    if isinstance(runs,bool) or not isinstance(runs,int) or not 1<=runs<=10000:
        raise ValueError('模拟次数必须为1至10000的整数')
    if isinstance(dispersion,bool) or not isinstance(dispersion,(int,float)) or not math.isfinite(dispersion) or not 0<=dispersion<=3:
        raise ValueError('扰动幅度必须为0至3')
    if isinstance(seed, bool) or not isinstance(seed, int) or not -(2**63) <= seed < 2**63:
        raise ValueError('模拟种子必须为64位整数')
    supported={'路径DCF','DCF','PB-ROE','RIM','DDM','PE','PS','PB','PEG','EV/EBITDA'}
    if model is not None and model not in supported:
        raise ValueError('指定模拟模型不受支持')
    s=supplement(stock);a={**s['default_assumptions'],**(assumptions or {})}
    center=a.get('scenarios',{}).get('base',{})
    s={**s,**center.get('stock',{})};a={**a,**center.get('assumptions',{})}
    category = preferred_route(s, a)[0]
    base=evaluate_base(s,a,channel,locked_route=(category,[model]) if model else None)
    candidates=[m for m in base['models'] if m['status']=='ok']
    preferred=next((m for m in candidates if m['model'] in supported and m.get('role')=='主要方法候选'),None)
    if preferred is None:preferred=next((m for m in candidates if m['model'] in supported),None)
    comparison=preferred or base
    out={'model':preferred['model'] if preferred else (model or 'NONE'),'requested_model':model,'currency':comparison['currency'],'price':s.get('price'),
         'quote_currency':s.get('currency'),'price_comparable':comparison['price_comparable'],
         'comparison_reason':comparison['comparison_reason'],
         'selection':{'model':preferred['model'] if preferred else 'NONE','applicable':[m['model'] for m in base['models']],
                      'reasons':['统一计算器；分布为未校准的参数实验，不是投资胜率']},
         'dcf':None,'ddm':None,'scenarios':None,'histogram':{'bins':[],'counts':[]},'unified':True,
         'assumptions':a,'deterministic_value':preferred['value'] if preferred else None,
         'channel':copy.deepcopy(channel or {}),'source_snapshot_hash':snapshot_hash(stock),
         'simulation':{'runs':runs,'valid':0,'invalid':0,'seed':seed,'dispersion':dispersion},
         'simulation_note':'固定种子；增长/ROE标准差2个百分点，折现率1个百分点，倍数相对标准差10%；独立正态参数扰动，未经校准。未假装为肥尾分布。'}
    for key in ('calculation_currency','fx_conversion','original_value'):
        if key in comparison:out[key]=copy.deepcopy(comparison[key])
    if not preferred:
        out['selection']['reasons']=[m.get('reason','缺计算条件') for m in base['models']]
        return out
    rng=random.Random(seed);values=[]
    for _ in range(runs):
        aa=dict(a)
        for key,sd in [('growth',.02),('sustainable_roe',.02),('wacc',.01),('cost_equity',.01),('peer_pe',(a.get('peer_pe') or 20)*.1)]:
            if aa.get(key) is not None:aa[key]+=rng.gauss(0,sd)*dispersion
        for key in {'PS':['peer_ps'],'PB':['peer_pb'],'PEG':['target_peg','earnings_growth'],
                    'EV/EBITDA':['peer_ev_ebitda']}.get(preferred['model'],[]):
            if aa.get(key) is not None:aa[key]+=rng.gauss(0,abs(a[key])*.1)*dispersion
        item=evaluate_base(s,aa,channel,locked_route=(base['category'],[preferred['model']]))['models'][0]
        if item['status']=='ok':values.append(item['value'])
    out['simulation']={'runs':runs,'valid':len(values),'invalid':runs-len(values),'seed':seed,'dispersion':dispersion}
    # Excluding invalid draws silently creates survivor bias.
    if len(values)!=runs:
        out['selection']['reasons'].append('存在无效模拟样本，暂停分位数；请检查参数分布边界')
        return out
    q=np.percentile(values,[5,10,50,90,95]);price=s.get('price') if comparison['price_comparable'] else None
    sc=dict(zip(['p5','p10','p50','p90','p95'],map(float,q)))
    sc.update(mean=float(np.mean(values)),optimistic_p90=sc['p90'],neutral_p50=sc['p50'],pessimistic_p10=sc['p10'],fat_tail_p5=sc['p5'],
              current_price=price,implied_upside_p50=(sc['p50']/price-1)*100 if price else None,
              prob_value_above_price=float(np.mean(np.array(values)>price)*100) if price else None,
              margin_of_safety_p50=(1-price/sc['p50'])*100 if price and sc['p50']>0 else None)
    counts,edges=np.histogram(values,bins=min(40,runs))
    out.update(scenarios=sc,histogram={'bins':((edges[:-1]+edges[1:])/2).tolist(),'counts':counts.tolist()})
    return out
