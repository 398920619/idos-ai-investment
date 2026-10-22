"""Real A-share universe prefilter. No AI, no substitute demo stocks."""
import json,sys
import requests
from concurrent.futures import ThreadPoolExecutor

def market_pool(limit):
    url='https://proxy.finance.qq.com/cgi/cgi-bin/rank/hs/getBoardRankList'
    def page(offset):
        response=requests.get(url,params={'_appver':'11.17.0','board_code':'aStock','sort_type':'price','direct':'down','offset':str(offset),'count':'200'},timeout=12)
        response.raise_for_status();response.encoding='gbk';body=response.json()
        if body.get('code')!=0:raise ValueError('腾讯股票池返回错误')
        return body['data']
    first=page(0);total=int(first['total'])
    if not 1<=total<=20000:raise ValueError('股票池总数异常')
    rows=first['rank_list']
    with ThreadPoolExecutor(max_workers=8) as pool:
        for data in pool.map(page,range(200,total,200)):rows.extend(data['rank_list'])
    unique={r['code']:r for r in rows}
    def eligible(r):
        try:return float(r['pe_ttm'])>0 and float(r['pn'])>0 and float(r['zsz'])>0
        except (ValueError,TypeError,KeyError):return False
    candidates=sorted([r for r in unique.values() if eligible(r)],key=lambda r:float(r['zsz']),reverse=True)
    return {'codes':[r['code'][-6:] for r in candidates[:limit]],'universe_size':len(unique),'provider_total':total,'eligible_size':len(candidates),
        'scope':'腾讯A股市场快照初筛，再逐家核验','rule':'PE-TTM、PB、市值均为正；按市值降序选择深查公司，不代表机会评分。分页期间行情可能变化。',
        'source':url,'coverage_complete':len(unique)>=total,'data_status':'live'}

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        limit=max(1,min(int(sys.argv[1]),30))
        print(json.dumps(market_pool(limit),ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({'error':type(exc).__name__+'：市场股票池读取失败，未使用样例替代'},ensure_ascii=False));sys.exit(1)
