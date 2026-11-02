from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent;sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
import web_research as web
from upgrade.documents_worker import extract_document,CACHE_ROOT
from bs4 import BeautifulSoup
sources=[
 {'key':'interim26','title':'泡泡玛特2026中期报告','provider':'泡泡玛特（港交所披露）','published_at':'2026-09-24','observation_period':'2026H1；存量指标2026-06-30与2025-12-31，周转天数半年与全年口径须分列','format':'pdf','kind':'公司正式中期报告；未经审计中期财务资料','url':'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0924/2026092400544.pdf'},
 {'key':'bocom26','title':'泡泡玛特：1季度中国市场增长亮眼，海外市场调整；下调目标价，维持买入','provider':'交银国际','published_at':'2026-05-13','observation_period':'2026Q1及报告时点的预测；历史机构观点，不是Q3后的结论','format':'pdf','kind':'券商公司研究全文；历史观点与预测','url':'https://tdt.bocomgroup.com/BOCOM_TD_TRACK/external/download?q=262edab58aee45b7c28b3dd58d5d945549280fd6cFsD9Z9HxCfG5XCkrPqG0p3Q_F7iSgnhy7bw4QmZJlUBAzIOivUae2lXVStvSGh8j1WCLsSh7hjz6Lk8EGTCziidnNHgfHQyWn2qB7TtixJedyLdxnDPVSzpxiNkbvr_O-C00SSUNy7aI0y4QSosGGp70Wxoy2X25XJjAnw6n9N5ysbWe5ktu_y4OAc1mt7rHyNAK72Blqt_KGlk9r5uWNg%2C%2C'},
 {'key':'dbs26','title':'Pop Mart International Group Ltd - 1H26 below; fix first, grow later','provider':'DBS Bank (Hong Kong) / Mavis Hui','published_at':'2026-08-21','observation_period':'2026H1评论与2026/2027预测；早于Q3经营公告','format':'html','kind':'机构官网公开研究文章；不是已取得完整PDF个股研报','url':'https://www.dbs.com.hk/treasures/aics/templatedata/article/recentdevelopment/data/en/DBSV/082026/9992_HK_08212026.xml'},
 {'key':'circana26us','title':'US Toy Industry Sales Accelerate in 2026, Circana Reports','provider':'Circana','published_at':'2026-06-15','observation_period':'美国玩具零售追踪样本；2026年1—4月对比2025年同期；非公司订单','format':'html','kind':'统计机构官网公开说明；不是完整付费数据库','url':'https://www.circana.com/post/us-toy-industry-sales-accelerate-in-2026-circana-reports'},
 {'key':'circana26global','title':'Circana Reveals Regional Toy Market Dynamics Across Europe, The Americas, and Asia-Pacific','provider':'Circana','published_at':'2026-08-10','observation_period':'2026H1及截至2026年6月的12个月；地区与样本范围按原说明，不是公司份额','format':'html','kind':'统计机构官网公开说明；同机构多文不构成多项独立验证','url':'https://www.circana.com/post/circana-reveals-regional-toy-market-dynamics-across-europe-the-americas-and-asia-pacific'}]
records=[]
for item in sources:
 if item['format']=='pdf':
  doc=extract_document(item);item['content_hash']=doc['content_hash'];item['pages_total']=doc['pages_total'];item['pages_parsed']=doc['pages_parsed'];item['url']=doc['url']
 else:
  url,kind,raw=web.retrieve(item['url'],limit=3000000);digest=hashlib.sha256(raw).hexdigest();CACHE_ROOT.mkdir(parents=True,exist_ok=True);(CACHE_ROOT/(digest+'.html')).write_bytes(raw)
  soup=BeautifulSoup(raw,'html.parser')
  for node in soup(['script','style','noscript']):node.decompose()
  text=soup.get_text(' ',strip=True);(OUT/(item['key']+'.txt')).write_text(text)
  item.update(content_hash=digest,url=url)
 item['id']='SY-'+item['content_hash'][:24];records.append(item);print(item['key'],item['content_hash'],item.get('pages_total','网页无PDF页码'),flush=True)
(OUT/'sources.json').write_text(json.dumps(records,ensure_ascii=False,indent=2))
