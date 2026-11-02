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

# Published in 2026, observing 2025: never substitute the publication year for
# the observation period or combine the US subset with its overlapping G12 set.
POPMART_PRIMARY_2025=[
 {'url':'https://www.circana.com/post/global-toy-industry-rebounds-in-2025-as-sales-rise-7-fueled-by-pop-culture-collectibles-and-kidu',
  'title':'Circana：2025年G12玩具与收藏玩具零售统计公开说明', 'provider':'Circana', 'published_at':'2026-01-27',
  'observation_period':'2025-01-01/2025-12-31', 'article_selector':'[data-hook="post-description"]',
  'required_text':['January 27, 2026','12 global markets','Collectibles grew'],
  'kind':'统计机构公开说明原文；2025年G12玩具与收藏玩具，非付费数据库或个股研报全文',
  'research_scope':'2025年G12零售样本；包含美国、不含中国；收藏玩具不等于全部盲盒或本公司产品，不能据此推算公司订单或份额。',
  'source_notice':'美国统计与G12范围重叠，不可相加或作为两次独立验证；外部品类需求不等于泡泡玛特销售。',
  'retrieval_terms':{'O':['collectibles grew','collectible figures','consumers aged 12','adult']}},
 {'url':'https://www.circana.com/post/u-s-toy-industry-returns-to-growth-in-2025-circana-reports',
  'title':'Circana：2025年美国玩具零售、品类分化与收藏需求公开说明', 'provider':'Circana', 'published_at':'2026-02-03',
  'observation_period':'2025-01-01/2025-12-31', 'article_selector':'[data-hook="post-description"]',
  'required_text':['February 3, 2026','Plush','steepest decliners'],
  'kind':'统计机构公开说明原文；2025年美国玩具零售，非完整数据库报告',
  'research_scope':'2025年美国零售跟踪样本；美国为G12子集，不能等同公司美洲收入；Plush与收藏品分类不完全对应公司搪胶毛绒。',
  'source_notice':'必须保留品类分化反证；不能将总体增长或Plush下降直接写成本公司产品的需求增减。',
  'retrieval_terms':{'O':['demand for premium','collectible products','consumer demand'], 'T':['steepest decliners','Plush','meaningful uncertainties']}},
 {'url':'https://www.gov.uk/product-safety-alerts-reports-recalls/product-recall-counterfeit-pop-mart-labubu-plush-toys-2507-0062',
  'title':'英国OPSS：仿冒Pop Mart Labubu毛绒玩具召回通告2507-0062', 'provider':'英国 Office for Product Safety and Standards', 'published_at':'2025-08-18',
  'observation_period':'2025-08-18', 'article_selector':'main#content',
  'required_text':['18 August 2025','Counterfeit Pop Mart Labubu Plush Toys','2507-0062'],
  'kind':'监管机构公开原文；2025年英国仿冒Labubu玩具个案，不是正版产品召回结论',
  'research_scope':'2025年英国指定零售商售出的仿冒Labubu个案；不得归为正版产品违法或推断公司已发生损失。',
  'source_notice':'对象为Counterfeit仿冒品；并非正版Pop Mart被召回，监管警示也不证明公司已发生收入或利润损失。',
  'retrieval_terms':{'T':['Counterfeit','risk of choking','seized']}}
]


def retrieval_terms(document):
    """Literal search hints for verified company/period sources, not acceptance."""
    if document.get('metadata_only'):
        return {}
    for item in POPMART_PRIMARY_2025:
        if document.get('url')==item['url'] and document.get('published_at')==item['published_at']:
            return item['retrieval_terms']
    if (document.get('url')=='https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0421/2026042100395_c.pdf'
            and document.get('content_hash')=='0900d931d40b535a81173fa4fa97c2b7e6509a438934039093c470f4f5cc58c1'):
        return {'S':['overseas intellectual property protection','overseas brand protection','counterfeit sales','infringement reporting procedures']}
    return {}


def primary_article(raw, item):
    soup=BeautifulSoup(raw,'html.parser')
    article=soup.select_one(item['article_selector'])
    if article is None:
        raise ValueError('未定位官方文章正文，未用导航或摘要替代')
    for node in article.select('script,style,nav,footer,form'):
        node.decompose()
    text=article.get_text(' ',strip=True)
    if not 500<=len(text)<=40000 or any(marker not in text for marker in item['required_text']):
        raise ValueError('官方正文日期、范围或内容标识不符，须重新核对')
    return text


def collect_comparisons(stock):
    if stock.get('code')!='09992':return {'documents':[],'failures':[]}
    docs=[];failures=[];CACHE.mkdir(parents=True,exist_ok=True)
    for item in POPMART_SOURCES+POPMART_PRIMARY_2025:
        path=CACHE/(hashlib.sha256(item['url'].encode()).hexdigest()+'.json')
        try:
            if path.exists() and time.time()-path.stat().st_mtime<7*86400:
                doc=json.loads(path.read_text(encoding='utf-8'));doc['cache_reused']=True
            else:
                final,_,raw=web_research.retrieve(item['url'],limit=6000000)
                if item.get('article_selector'):
                    text=primary_article(raw,item)
                else:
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
