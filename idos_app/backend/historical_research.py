"""Dated official disclosure reconstruction, kept separate from trading returns."""
import hashlib
import datetime as dt
from pathlib import Path
from upgrade.engine import evaluate_base

DISCLOSURES=[
 {'year':2023,'published_at':'2024-04-25','dps':.2821,'page':42,'revenue':6301002000,'net_income':1082344000,'hash':'ca4125d06142fb8407233b0f6a5a29eda45c09cdb994d86cffbe66e7f95ea0dc','url':'https://www.hkexnews.hk/listedco/listconews/sehk/2024/0425/2024042500731_c.pdf'},
 {'year':2024,'published_at':'2025-04-23','dps':.8146,'page':47,'revenue':13037749000,'net_income':3125473000,'hash':'1166e6d8f80ef93f9a227225b638a7d95697faf426bb409c9f6eaf54c7bff0d2','url':'https://www1.hkexnews.hk/listedco/listconews/sehk/2025/0423/2025042300688_c.pdf'},
]

def reconstruct(code,years=8):
    if code!='09992':return None
    assumptions={'years':5,'growth':.05,'terminal_growth':.02,'cost_equity':.1}
    rows=[];missing=[]
    today=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    for d in DISCLOSURES:
        if d['year']<today.year-years or d['published_at']>today.isoformat():continue
        path=Path(__file__).resolve().parents[1]/'upgrade/cache/public-disclosures'/(d['hash']+'.pdf')
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest()!=d['hash']:
            missing.append({'year':d['year'],'missing':['指定年度官方文件尚未缓存或指纹变化']});continue
        stock={'code':code,'sector':'潮玩','dps':d['dps'],'valuation_currency':'CNY','currency':'CNY','report_date':str(d['year'])+'-12-31'}
        values={}
        for name,growth,rate in [('悲观',.03,.11),('中性',.05,.1),('乐观',.07,.09),('压力',-.01,.13)]:
            result=evaluate_base(stock,{**assumptions,'growth':growth,'cost_equity':rate},locked_route=('一般企业',['DDM']))
            values[name]=result['models'][0].get('value')
        rows.append({**{k:d[k] for k in ('year','published_at','revenue','net_income','dps')},'currency':'CNY','ddm_scenarios':values,
            'source':d['url']+'#page='+str(d['page']),'financial_summary_source':d['url']+'#page=7',
            'basis':'年报披露的拟派末期股息，尚待股东批准；不是已支付全年股息。采用年报发布日期保守确定可知时点。',
            'model_role':'条件性DDM研究实验，不代表当时市场预测；高再投资企业需DCF交叉核验'})
    return {'status':'historical_reconstruction','reconstruction_model':'DDM','code':code,'operating_history':rows,'skipped_years':missing,'assumptions':assumptions,
        'coverage':{'requested_years':years,'financial_rows':len(rows),'per_share_values':len(rows),'strategy_eligible_years':0},
        'note':'先展示已核验年度财务与拟派股息的DDM重建。四种假设是本次预先声明的研究规则，不是当年投资者预期；没有收益、胜率或买卖结论。',
        'strategy_blockers':['尚缺逐年完整FCFF及普通股权益桥接核验','尚未完成历史汇率、拆股及分红的总回报对齐','尚未完成成交时点、交易成本和持仓规则验证']}
