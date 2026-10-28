"""Immutable company snapshots shared by research, valuation and reports."""
import hashlib
import json
import math
from datetime import datetime,timezone
import local_store as store

FIELDS={'ordinary_income_adjustment':'普通股利润归属调整','minority_equity':'少数股东权益','other_equity_instruments':'其他权益工具合计','equity_bridge_adjustment':'其他权益扣减','cash_for_debt_bridge':'附注核对现金','right_of_use_additions':'新增使用权资产','other_equity_distributions':'其他权益工具利润分配','price':'股价','shares':'普通股股数','revenue':'营业收入','net_income':'净利润','equity':'净资产','ocf':'经营现金流','capex':'资本支出','fcf':'自由现金流','net_debt':'净债务','roe':'ROE','dps':'每股股利','ebitda':'EBITDA'}

def applicable_fields(stock):
    if '银行' in str(stock.get('sector','')):
        return {**{k:v for k,v in FIELDS.items() if k in ('price','shares','revenue','net_income','equity','roe','dps')},'ordinary_bvps':'普通股每股净资产'}
    return FIELDS

def build(stock, *, staged=False):
    identity={k:stock.get(k) for k in ('code','name','market','currency','financial_currency','report_date','as_of')}
    evidence=[]
    for metric,label in applicable_fields(stock).items():
        value=stock.get(metric);p=stock.get('field_provenance',{}).get(metric,{})
        available=isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)
        unit='%' if metric=='roe' else '股' if metric=='shares' else '每股' if metric in ('price','dps','ordinary_bvps') else '货币金额'
        e={'metric':metric,'label':label,'value':value if available else None,'unit':unit,'currency':None if metric in ('roe','shares') else stock.get('financial_currency',stock.get('currency')) if metric!='price' else stock.get('currency'),
           'period':p.get('observation_period') or p.get('period') or (stock.get('as_of') if metric=='price' else stock.get('shares_as_of') or stock.get('shares_reported_as_of') if metric=='shares' else stock.get('dps_period') if metric=='dps' else stock.get('report_date')),
           'provider':p.get('source') or stock.get('data_source'),'original_source':p.get('original_source'),
           'source_url':p.get('source_url'),'published_at':p.get('published_at'),'retrieved_at':stock.get('fetched_at'),
           'status':'缺失' if not available else '用户修改，未核验' if metric in stock.get('user_overrides',[]) else '离线样例' if stock.get('data_source')=='sample' else '财报推导，口径待核验' if p.get('kind')=='DERIVED_UNVERIFIED' else '接口值，尚未独立核验',
           'raw_reference':p.get('raw_reference'),'raw_tables':stock.get('raw_reports',[]),'kind':'FACT_CANDIDATE','note':'原始表可查，但字段定位、币种及来源冲突仍需核验'}
        if metric=='dps':e['currency']=stock.get('dps_currency') or e['currency']
        if metric=='roe':
            from overview_metrics import ratio_context
            context=ratio_context(stock,metric)
            e.update(label=context['label'],period=context['period'],note=context['note'],provider=context['source'])
        e['id']='E-'+hashlib.sha256(json.dumps(e,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()[:20];evidence.append(e)
    payload={'schema':'idos-research-pack/1','identity':identity,'stock':stock,'evidence':evidence,'available_fields':[e['metric'] for e in evidence if e['value'] is not None],'missing_fields':[e['metric'] for e in evidence if e['value'] is None],
             'conflicted_fields':[],'conflict_check':'尚未完成同口径多来源核验，空列表不代表没有冲突','coverage_note':'仅统计上列核心字段，不是研究质量或预测可信度','created_at':stock.get('fetched_at') or datetime.now(timezone.utc).isoformat()}
    raw=json.dumps(payload,sort_keys=True,ensure_ascii=False,default=str).encode()
    rid=hashlib.sha256((b'candidate\0' if staged else b'')+raw).hexdigest()
    with store.connection() as c:
        if not staged:
            existing=c.execute('SELECT kind FROM records WHERE id=?',(rid,)).fetchone()
            if existing and existing['kind']=='research_pack_candidate':
                # Pre-namespace candidates remain isolated after upgrading.
                rid=hashlib.sha256(b'official\0'+raw).hexdigest()
        c.execute('INSERT OR IGNORE INTO records VALUES(?,?,?,?,?)',(rid,'research_pack_candidate' if staged else 'research_pack',json.dumps(payload,ensure_ascii=False,allow_nan=False),store.now(),store.now()))
    return {**payload,'id':rid}

def get(rid, *, include_staged=False):
    with store.connection() as c:
        r=c.execute("SELECT payload FROM records WHERE id=? AND (kind='research_pack' OR (? AND kind='research_pack_candidate'))",(rid,int(include_staged))).fetchone()
    if not r:raise ValueError('研究快照不存在，请重新载入公司')
    return {**json.loads(r[0]),'id':rid}

def scan(codes):
    from upgrade.data_bridge import load_stock,resolve
    from upgrade.engine import evaluate
    from concurrent.futures import ThreadPoolExecutor
    if not isinstance(codes,list) or not 1<=len(codes)<=30:raise ValueError('请选择1–30只真实自选股票')
    codes=list(dict.fromkeys(resolve(c) for c in codes))
    def one(code):
        try:
            stock=load_stock(code,'live');pack=build(stock);v=evaluate(stock,stock.get('default_assumptions',{}));rules=[]
            if (stock.get('fcf') or 0)>0:rules.append('自由现金流为正（当前取得的报告期）')
            if (stock.get('net_income') or 0)>0:rules.append('净利润为正（当前取得的报告期）')
            if stock.get('net_debt') is not None and stock['net_debt']<0:rules.append('净现金状态')
            return {'code':code,'name':stock.get('name'),'status':'retrieved','pack_id':pack['id'],'price':stock.get('price'),'currency':stock.get('currency'),'as_of':stock.get('as_of'),'report_date':stock.get('report_date'),'matched_rules':rules,'missing_fields':pack['missing_fields'],'models':[{'model':m['model'],'status':m['status'],'value':m.get('value'),'reason':m.get('reason'),'currency':m.get('currency') or v['currency']} for m in v['models']],'note':'规则命中不是买入推荐，未计算未经校准的综合分数'}
        except Exception as e:return {'code':code,'status':'failed','error':str(e) if isinstance(e,ValueError) else type(e).__name__}
    with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(one,codes))
    result={'scope':'用户指定的真实自选池','requested':len(codes),'success':sum(r['status']=='retrieved' for r in rows),'items':rows,'scanned_at':store.now(),'limitations':'当前扫描基础财务条件；无历史口径时不计算历史分位、增长加速或事件超预期。不是全市场扫描。'}
    store.add_record('radar_scan',result);return result
