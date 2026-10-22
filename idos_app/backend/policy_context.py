"""Official policy statements, independent of descriptive growth/inflation quadrants."""
import re
import time
from datetime import date,datetime,timezone
from functools import lru_cache
import requests
from web_research import Text

def parse_statement(html,url):
    parser=Text();parser.feed(html);text=' '.join(parser.parts)
    match=re.search(r'The Committee decided to (raise|lower|maintain).*?target range for the federal funds rate.*?percent\b',text,re.I)
    if not match:match=re.search(r'(?:decided|voted) to (raise|lower|maintain).*?federal funds rate.*?percent\b',text,re.I)
    if not match:return {'status':'unparsed','source':url,'note':'已取得公告但未可靠提取政策决定，请打开原文。'}
    action={'raise':'加息','lower':'降息','maintain':'维持'}[match[1].lower()]
    stamp=re.search(r'monetary(\d{8})a',url)
    return {'status':'official_statement','action':action,'statement':match[0],'published_at':datetime.strptime(stamp[1],'%Y%m%d').date().isoformat() if stamp else None,'source':url,'fetched_at':datetime.now(timezone.utc).isoformat(),'note':'央行实际决定，不是模型推测；政策与通胀趋势可能不同向。'}

@lru_cache(maxsize=4)
def _load(day,refresh_bucket=0):
    try:
        response=requests.get('https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm',timeout=8);response.raise_for_status()
        dates=sorted(set(re.findall(r'monetary(\d{8})a\.htm',response.text)),reverse=True)
        dates=[d for d in dates if d<=day.replace('-','')]
        if not dates:raise ValueError('未找到本年度已发布的政策声明')
        url='https://www.federalreserve.gov/newsevents/pressreleases/monetary'+dates[0]+'a.htm'
        r=requests.get(url,timeout=8);r.raise_for_status();return parse_statement(r.text,url)
    except Exception as exc:return {'status':'unavailable','source':'https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm','note':'政策公告读取未完成：'+type(exc).__name__+'；不得由趋势象限替代政策事实。'}
def current():return dict(_load(date.today().isoformat(),int(time.time()//600)))
