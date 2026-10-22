"""Bounded primary-source additions and question coverage; never inferred facts."""
import hashlib
import json
import time
from pathlib import Path
from bs4 import BeautifulSoup
import web_research
from research_methodology import TOPICS

CACHE=Path(__file__).resolve().parents[1]/'upgrade/cache/research_sources'
POPMART_SOURCES=[
 {'url':'https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/zfjcs/art/2023/art_e2facd76a7fb4e90b03912cffb5e7d53.html',
  'title':'盲盒经营行为规范指引（试行）','provider':'市场监管总局','published_at':'2023-06-15',
  'kind':'官方政策原文；需另核对适用业务、生效与后续修订，不能由标题推断盈利影响'},
 {'url':'https://www.bandainamco.co.jp/en/ir/library/toyhobby_unit2025.html',
  'title':'万代南梦宫2025玩具业务说明','provider':'万代南梦宫','published_at':None,
  'kind':'同行官方经营资料；历史年度与业务分部对照，不代表泡泡玛特事实，不直接混比集团利润率'},
 {'url':'https://www.sec.gov/Archives/edgar/data/1815846/000110465926048172/mnso-20251231x20f.htm',
  'title':'名创优品2025年20-F：TOP TOY业务与风险','provider':'SEC发行人申报','published_at':None,
  'kind':'同行申报原文；TOP TOY与集团业务须区分，需核对财年与会计口径'},
]


def collect_comparisons(stock):
    if stock.get('code')!='09992':return {'documents':[],'failures':[]}
    docs=[];failures=[];CACHE.mkdir(parents=True,exist_ok=True)
    for item in POPMART_SOURCES:
        path=CACHE/(hashlib.sha256(item['url'].encode()).hexdigest()+'.json')
        try:
            if path.exists() and time.time()-path.stat().st_mtime<7*86400:
                doc=json.loads(path.read_text(encoding='utf-8'));doc['cache_reused']=True
            else:
                final,_,raw=web_research.retrieve(item['url'],limit=6000000)
                soup=BeautifulSoup(raw,'html.parser')
                for node in soup.select('script,style,nav,footer'):node.decompose()
                text=soup.get_text(' ',strip=True)
                if len(text)<500:raise ValueError('未取得实质正文')
                if 'TOP TOY' in item['title']:
                    import re
                    starts=[m.start() for m in re.finditer('TOP TOY',text)][:16]
                    text='\n[…节选间隔…]\n'.join(text[max(0,i-300):i+1400] for i in starts)
                    if len(text)<500:raise ValueError('未定位可比业务')
                doc={**item,'url':final,'text':text[:40000],'content_hash':hashlib.sha256(text.encode()).hexdigest(),
                     'truncated':len(text)>40000,'retrieved_at_unix':time.time(),'cache_reused':False}
                path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf-8')
            docs.append(doc)
        except Exception as exc:
            from official_materials import failure_reason
            failures.append({'source':item['title'],'reason':failure_reason(exc)})
    return {'documents':docs,'failures':failures}


def question_coverage(collection):
    from free_research import chapter_materials
    result=[]
    for topic in TOPICS:
        chosen=chapter_materials(collection.get('documents',[]),topic['sections'],budget=9000)
        result.append({'topic':topic['title'],'question':topic['question'],'required':topic['required'],
            'documents':[{'id':d.get('id'),'title':d.get('title'),'source':d.get('url')} for d in chosen],
            'status':'已选取阅读材料；不代表问题已回答' if chosen else '尚无可读材料',
            'invalid_shortcut':topic['invalid_shortcut']})
    return result
