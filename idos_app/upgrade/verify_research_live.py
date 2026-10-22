"""Explicit live checks, separate from mocked regression tests."""
import json,sys,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root),str(root/'backend')]
from upgrade.data_bridge import load_stock
from upgrade.engine import evaluate
from research_pack import build
def one(code):
    started=time.time()
    try:
        s=load_stock(code,'live',True);p=build(s);r=evaluate(s,s['default_assumptions'])
        return {'code':code,'status':'retrieved','elapsed':round(time.time()-started,2),'pack_id':p['id'],'currency':s.get('currency'),'financial_currency':s.get('financial_currency'),'report_date':s.get('report_date'),'price':s.get('price'),'shares':s.get('shares'),'revenue':s.get('revenue'),'missing':p['missing_fields'],'raw_tables':len(s.get('raw_reports',[])),'models':[{'model':m['model'],'status':m['status'],'value':m.get('value'),'reason':m.get('reason')} for m in r['models']]}
    except Exception as e:return {'code':code,'status':'failed','reason':str(e),'elapsed':round(time.time()-started,2)}
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(one,['600519.SH','300750.SZ','0700.HK','9988.HK','AAPL','NVDA']))
    path=root/'upgrade/cache/live-research-acceptance.json';path.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(rows,ensure_ascii=True))
