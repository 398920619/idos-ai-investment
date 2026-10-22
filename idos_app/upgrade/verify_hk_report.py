"""Generate one real, persisted company report from the accepted HK snapshot."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'backend')]
from dotenv import load_dotenv
load_dotenv(ROOT/'backend/.env')
from research_pack import build
from company_research import company_report
from ai_client import has_key

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    stock=json.loads((ROOT/'upgrade/cache/popmart-hk-acceptance.json').read_text(encoding='utf-8'))['stock']
    pack=build(stock)
    print('Collecting official report; AI enabled: '+str(has_key()),flush=True)
    report=company_report({'pack_id':pack['id'],'use_ai':has_key()})
    (ROOT/'upgrade/cache/popmart-hk-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    path=ROOT.parent/'output/泡泡玛特_IDOS港股整改报告.md'
    path.parent.mkdir(exist_ok=True)
    path.write_text(report['markdown'],encoding='utf-8')
    print(json.dumps({'record_id':report['record_id'],'documents':len(report['collection']['documents']),
      'failures':report['collection']['failures'],'sections':{s['title']:len(s['evidence']) for s in report['sections']}},ensure_ascii=False))
