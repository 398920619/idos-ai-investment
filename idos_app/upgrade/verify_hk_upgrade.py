"""Real-provider smoke check. No AI calls or mocked financial inputs."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'backend')]
from upgrade.data_bridge import load_stock,clean
from upgrade.engine import evaluate

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    stock=load_stock('09992','live',True)
    result=evaluate(stock,stock['default_assumptions'])
    payload=clean({'stock':stock,'valuation':result})
    (ROOT/'upgrade/cache/popmart-hk-acceptance.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({'financials':{k:stock.get(k) for k in ['name','report_date','financial_currency','currency','shares','fcff_estimate','ebitda','net_debt','dps']},'models':[{k:m.get(k) for k in ['model','status','value','role','reason']} for m in result['models']]},ensure_ascii=False))
