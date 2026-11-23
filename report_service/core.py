"""Origin-aware public report discovery; a source match is not an investment conclusion."""
from __future__ import annotations
import hashlib,io,json,os,re,sqlite3,threading,time,uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urljoin,urlparse
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup
from opencc import OpenCC

CN='https://www.cninfo.com.cn';HK='https://www1.hkexnews.hk'
HOSTS={'www.cninfo.com.cn','static.cninfo.com.cn','www1.hkexnews.hk','www2.hkexnews.hk','www.hkexnews.hk','reportapi.eastmoney.com','pdf.dfcfw.com','www1.poems.com.hk','research.cyberquote.com.hk'}
SOURCES={'cninfo':'巨潮公司披露原文','hkex':'港交所公司披露原文','eastmoney':'东方财富券商研报目录/镜像','phillip':'辉立证券公开研究页面'}
MAX_BYTES=64*1024*1024
CONVERT=OpenCC('t2s')
def now():return datetime.now(timezone.utc).isoformat()
def today():return datetime.now(ZoneInfo('Asia/Shanghai')).date()
def clean(value):return BeautifulSoup(str(value or '').replace('\\u003c','<').replace('\\u003e','>'),'html.parser').get_text(' ',strip=True)
def norm(value):return re.sub(r'\s+','',CONVERT.convert(str(value))).casefold()
def digest(data):return hashlib.sha256(data).hexdigest()
def canonical(data):return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def checked_url(url):
 parsed=urlparse(url)
 if parsed.scheme!='https' or parsed.hostname not in HOSTS or parsed.username or parsed.password or parsed.port not in (None,443):raise ValueError('原文地址不在已登记的HTTPS来源范围内')
 return url

def request(url,*,data=None,limit=8*1024*1024):
 """No arbitrary URLs, cookies or credentials. Redirects are checked individually."""
 for _ in range(5):
  checked_url(url)
  with requests.request('POST' if data is not None else 'GET',url,data=data,timeout=(6,20),allow_redirects=False,stream=True,headers={'User-Agent':'IDOS-Report-Service/0.1 (local public-report research)','Referer':url}) as response:
   if response.status_code in (301,302,303,307,308):
    url=urljoin(url,response.headers.get('Location',''))
    if response.status_code in (301,302,303):data=None
    continue
   if response.status_code!=200:raise ValueError('来源返回HTTP '+str(response.status_code))
   if int(response.headers.get('Content-Length') or 0)>limit:raise ValueError('来源文件超过本次大小上限')
   parts=[];size=0
   for chunk in response.iter_content(65536):
    size+=len(chunk)
    if size>limit:raise ValueError('来源文件超过本次大小上限')
    parts.append(chunk)
   return b''.join(parts),url,response.headers.get('Content-Type','')
 raise ValueError('来源重定向次数过多')

class Service:
 def __init__(self,root,fetch=request):
  self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.fetch=fetch;self.master_lock=threading.Lock();self.net_limit=threading.BoundedSemaphore(4)
  with self.db() as c:c.executescript('''CREATE TABLE IF NOT EXISTS companies(id TEXT PRIMARY KEY,payload TEXT NOT NULL);CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY,company_id TEXT NOT NULL,payload TEXT NOT NULL);CREATE TABLE IF NOT EXISTS searches(id TEXT PRIMARY KEY,payload TEXT NOT NULL,at TEXT NOT NULL);CREATE TABLE IF NOT EXISTS fetches(id TEXT PRIMARY KEY,report_id TEXT NOT NULL,payload TEXT NOT NULL,at TEXT NOT NULL);CREATE INDEX IF NOT EXISTS report_company ON reports(company_id);CREATE INDEX IF NOT EXISTS fetch_report ON fetches(report_id);''')
 @contextmanager
 def db(self):
  c=sqlite3.connect(self.root/'catalog.sqlite3',timeout=15);c.row_factory=sqlite3.Row
  try:yield c;c.commit()
  finally:c.close()
 def get(self,url,**kwargs):
  checked_url(url)
  with self.net_limit:
   try:return self.fetch(url,**kwargs)
   except requests.Timeout:raise ValueError('来源连接或读取超时，可重试；未用摘要替代原文件') from None
   except requests.RequestException as error:raise ValueError('来源网络请求失败（'+type(error).__name__+'），可重试') from None
 def master(self,refresh=False):
  with self.master_lock:
   file=self.root/'companies.json'
   if not refresh and file.exists():
    cached=json.loads(file.read_text())
    if 0<=time.time()-cached['timestamp']<cached.get('cache_ttl',86400):return cached
   companies=[];states=[]
   def load(item):
    key,url=item
    try:
     raw,final,_=self.get(url);rows=json.loads(raw);result=[]
     if key=='cninfo':
      for row in rows['stockList']:
       if row.get('category')=='A股' and re.fullmatch(r'\d{6}',row.get('code','')):
        result.append({'id':'A:'+row['code'],'market':'A','code':row['code'],'name':row['zwjc'],'names':[row['zwjc']],'org_id':row['orgId'],'identity_source':final,'identity_source_hash':digest(raw)})
     else:
      for row in rows:
       if not re.fullmatch(r'\d{5}',str(row.get('c',''))):continue
       result.append({'id':'HK:'+row['c'],'market':'HK','code':row['c'],'name':row['n'],'names':[row['n']],'stock_id':row['i'],'identity_source':final,'identity_source_hash':digest(raw)})
     return result,{'source':key,'status':'ok','items':len(result),'checked_at':now()}
    except (ValueError,KeyError,TypeError,requests.RequestException,OSError) as error:return [],{'source':key,'status':'unavailable','reason':(str(error) if isinstance(error,ValueError) else type(error).__name__)[:200],'checked_at':now()}
   with ThreadPoolExecutor(max_workers=2) as pool:
    for rows,state in pool.map(load,[('cninfo',CN+'/new/data/szse_stock.json'),('hkex',HK+'/ncms/script/eds/activestock_sehk_c.json'),('hkex_en',HK+'/ncms/script/eds/activestock_sehk_e.json')]):companies+=rows;states.append(state)
   if not companies:raise ValueError('公司官方目录暂不可用，未用猜测代码或旧名单替代')
   unique={}
   for company in companies:
    previous=unique.get(company['id'])
    if previous and previous.get('stock_id')==company.get('stock_id'):
     previous['names']=list(dict.fromkeys(previous['names']+company['names']))
    elif not previous:unique[company['id']]=company
   companies=list(unique.values())
   cached={'timestamp':time.time(),'retrieved_at':now(),'sources':states,'companies':companies}
   # Never cache a partial directory as healthy for the next day.
   if all(s['status']=='ok' for s in states):
    temporary=file.with_suffix('.'+uuid.uuid4().hex+'.tmp');temporary.write_text(canonical(cached));os.replace(temporary,file)
   with self.db() as c:
    for company in companies:c.execute('INSERT OR REPLACE INTO companies VALUES(?,?)',(company['id'],canonical(company)))
   return cached
 def companies(self,query,market=None):
  query=query.strip()
  if not 1<=len(query)<=80:raise ValueError('请输入1—80字的公司代码或名称')
  if market not in (None,'A','HK'):raise ValueError('第一版公司范围为A股和港股')
  q=query.upper();forced=None
  m=re.fullmatch(r'(\d{1,6})\.(HK|SH|SZ|BJ)',q)
  if m:q=m[1];forced='HK' if m[2]=='HK' else 'A'
  m=re.fullmatch(r'(HK|SH|SZ|BJ)(\d{1,6})',q)
  if m:q=m[2];forced='HK' if m[1]=='HK' else 'A'
  if market and forced and market!=forced:raise ValueError('代码后缀与所选市场冲突')
  market=market or forced
  if q.isdigit() and not market and len(q) in (5,6):market='HK' if len(q)==5 else 'A'
  data=self.master();needle=norm(q);matches=[]
  for company in data['companies']:
   if market and company['market']!=market:continue
   numeric=q.isdigit() and company['code']==q.zfill(5 if company['market']=='HK' else 6)
   names=[norm(s) for s in company['names']]
   if numeric or any(needle in name or (len(name)>=3 and name in needle) for name in names):matches.append((0 if numeric or needle in names else 1,company))
  matches.sort(key=lambda pair:(pair[0],pair[1]['market'],pair[1]['code']))
  return {'items':[c for _,c in matches[:30]],'matched_count':len(matches),'truncated':len(matches)>30,'sources':data['sources'],'identity_as_of':data['retrieved_at'],'note':'名称和短代码可能对应多家或多个市场，请明确选择；第一版仅当前A股/港股官方目录，未覆盖全部历史更名及退市证券。'}
 def company(self,identity):
  if not re.fullmatch(r'(?:A:\d{6}|HK:\d{5})',identity):raise ValueError('公司标识无效，请从官方候选目录选择')
  directory=self.master()
  company=next((x for x in directory['companies'] if x['id']==identity),None)
  if not company:
   source='cninfo' if identity.startswith('A:') else 'hkex'
   if any(s['source']==source and s['status']!='ok' for s in directory['sources']):raise ValueError('当前市场的官方身份目录不可用，请稍后重试')
   raise ValueError('当前官方目录中未确认该公司；未使用猜测或过期身份替代')
  return {**company,'identity_as_of':directory['retrieved_at']}
 def record(self,company,source,key,title,published,url,discovery,**extra):
  checked_url(url);checked_url(discovery)
  metadata={'company_id':company['id'],'company_name':company['name'],'market':company['market'],'code':company['code'],'source':source,'source_name':SOURCES[source],'source_document_key':str(key),'title':clean(title),'published_at':published,'file_url':url,'discovery_url':discovery,'material_type':'company_disclosure' if source in ('cninfo','hkex') else 'broker_research','origin':'official_disclosure' if source in ('cninfo','hkex') else 'publisher_linked' if source=='phillip' else 'mirror','summary':bool(re.search('摘要|summary',title,re.I)),**extra}
  metadata['family_id']=digest((company['id']+'|'+source+'|'+str(key)).encode())
  identity=digest(canonical({k:v for k,v in metadata.items() if k not in ('directory_hash','discovery_url')}).encode());metadata['id']=identity
  with self.db() as c:c.execute('INSERT OR IGNORE INTO reports VALUES(?,?,?)',(identity,company['id'],canonical(metadata)))
  return metadata
 def search(self,identity,kind='all',start=None,end=None,page=1):
  if kind not in ('all','filing','research'):raise ValueError('材料类型无效')
  end=date.fromisoformat(end) if end else today();start=date.fromisoformat(start) if start else end-timedelta(days=365)
  if start>end or end>today() or (end-start).days>5*366:raise ValueError('查询日期需有效、不能在未来，单次跨度最多5年')
  if not 1<=page<=20:raise ValueError('页码范围为1—20')
  company=self.company(identity);tasks=[]
  if kind!='research':tasks.append(('cninfo' if company['market']=='A' else 'hkex',lambda:self.filings(company,start,end,page)))
  if kind!='filing':tasks.append(('eastmoney' if company['market']=='A' else 'phillip',lambda:self.research(company,start,end,page)))
  items=[];states=[]
  def run(task):
   source,fn=task
   try:
    rows,coverage=fn();return rows,{'source':source,'name':SOURCES[source],'status':'ok','items':len(rows),'checked_at':now(),**coverage}
   except (ValueError,KeyError,TypeError,requests.RequestException,OSError) as error:return [],{'source':source,'name':SOURCES[source],'status':'unavailable','reason':(str(error) if isinstance(error,ValueError) else type(error).__name__)[:250],'checked_at':now(),'coverage_complete':False}
  with ThreadPoolExecutor(max_workers=2) as pool:
   for rows,state in pool.map(run,tasks):items+=rows;states.append(state)
  with self.db() as c:
   for item in items:
    row=c.execute('SELECT payload FROM fetches WHERE report_id=? ORDER BY at DESC LIMIT 1',(item['id'],)).fetchone()
    if row:
     saved=json.loads(row[0]);item['saved_fetch']={k:saved.get(k) for k in ('id','downloaded_at','sha256','file_state','pages_total')}
  items.sort(key=lambda item:(item['published_at'] or '',item['id']),reverse=True)
  status='ok' if all(s['status']=='ok' for s in states) else 'blocked' if all(s['status']!='ok' for s in states) else 'partial'
  result={'company':company,'items':items,'sources':states,'status':status,'query':{'kind':kind,'from':start.isoformat(),'to':end.isoformat(),'page':page},'searched_at':now(),'coverage_complete':all(s.get('coverage_complete',False) for s in states),'note':'目录记录尚未取得正文，不代表来源或观点已核验。摘要、镜像、机构文章与报告全文分列；无结果可能是渠道未覆盖或不可用。'}
  result['search_id']=uuid.uuid4().hex
  with self.db() as c:c.execute('INSERT INTO searches VALUES(?,?,?)',(result['search_id'],canonical(result),now()))
  return result
 def filings(self,company,start,end,page):
  if company['market']=='A':
   url=CN+'/new/hisAnnouncement/query';raw,final,_=self.get(url,data={'pageNum':page,'pageSize':30,'column':'sse' if company['code'].startswith('6') else 'szse','tabName':'fulltext','stock':company['code']+','+company['org_id'],'searchkey':'','secid':'','plate':'','category':'','trade':'','seDate':start.isoformat()+'~'+end.isoformat(),'sortName':'time','sortType':'desc','isHLtitle':'false'})
   data=json.loads(raw)
   if data.get('announcements') is None and data.get('totalAnnouncement')==0:data['announcements']=[]
   if not isinstance(data.get('announcements'),list):raise ValueError('公告目录结构已变化，需核对适配器')
   rows=[]
   for r in data['announcements']:
    if str(r.get('secCode','')).zfill(6)!=company['code']:continue
    published=datetime.fromtimestamp(int(r['announcementTime'])/1000,ZoneInfo('Asia/Shanghai')).date().isoformat()
    if not start.isoformat()<=published<=end.isoformat():continue
    rows.append(self.record(company,'cninfo',r['announcementId'],r['announcementTitle'],published,urljoin('https://static.cninfo.com.cn/',r['adjunctUrl']),final,publisher=company['name'],directory_hash=digest(raw),language='en' if '英文' in r['announcementTitle'] else 'unknown'))
   rejected=len(data['announcements'])-len(rows)
   return rows,{'returned_page':page,'total_reported':data.get('totalAnnouncement'),'has_more':bool(data.get('hasMore')),'rejected_records':rejected,'coverage_complete':page==1 and not rejected and not data.get('hasMore',True)}
  from urllib.parse import urlencode
  if page>17:raise ValueError('港交所目录最多返回500条，请缩小日期范围后从第1页检索')
  count=min(page*30,500);params={'sortDir':0,'sortByOptions':'DateTime','category':0,'market':'SEHK','stockId':company['stock_id'],'documentType':-1,'fromDate':start.strftime('%Y%m%d'),'toDate':end.strftime('%Y%m%d'),'title':'','searchType':0,'t1code':-2,'t2Gcode':-2,'t2code':-2,'rowRange':count,'lang':'ZH'}
  raw,final,_=self.get(HK+'/search/titleSearchServlet.do?'+urlencode(params));data=json.loads(raw);all_rows=json.loads(data['result']) if isinstance(data.get('result'),str) else data.get('result')
  if not isinstance(all_rows,list):raise ValueError('港交所目录结构已变化，需核对适配器')
  rows=[]
  for r in all_rows[(page-1)*30:page*30]:
   if company['code'] not in re.findall(r'\b\d{5}\b',clean(r.get('STOCK_CODE'))):continue
   published=datetime.strptime(clean(r['DATE_TIME']),'%d/%m/%Y %H:%M').date().isoformat()
   if not start.isoformat()<=published<=end.isoformat():continue
   rows.append(self.record(company,'hkex',r['NEWS_ID'],r['TITLE'],published,urljoin(HK,r['FILE_LINK']),final,publisher=company['name'],directory_hash=digest(raw),publication_time=clean(r['DATE_TIME']),file_type=r.get('FILE_TYPE')))
  total=int(all_rows[0].get('TOTAL_COUNT') or len(all_rows)) if all_rows else 0
  rejected=len(all_rows[(page-1)*30:page*30])-len(rows)
  return rows,{'returned_page':page,'total_reported':total,'has_more':total>count and count<500,'rejected_records':rejected,'requires_narrower_window':total>500,'coverage_complete':page==1 and not rejected and total<=len(all_rows),'limit_note':'港交所每次最多返回500条；需用日期窗口细分查询，不能宣称已覆盖全部历史。'}
 def research(self,company,start,end,page):
  from urllib.parse import urlencode
  if company['market']=='A':
   url='https://reportapi.eastmoney.com/report/list?'+urlencode({'code':company['code'],'qType':0,'pageSize':30,'pageNo':page,'beginTime':start.isoformat(),'endTime':end.isoformat()});raw,final,_=self.get(url);data=json.loads(raw)
   if not isinstance(data.get('data'),list):raise ValueError('研报目录结构已变化，需核对适配器')
   rows=[]
   for r in data['data']:
    published=str(r.get('publishDate',''))[:10];key=str(r.get('infoCode',''))
    if str(r.get('stockCode','')).zfill(6)!=company['code'] or not re.fullmatch(r'AP\d+',key) or not start.isoformat()<=published<=end.isoformat():continue
    date.fromisoformat(published)
    rows.append(self.record(company,'eastmoney',key,r['title'],published,'https://pdf.dfcfw.com/pdf/H3_'+key+'_1.pdf',final,publisher=r.get('orgSName') or r.get('orgName') or None,directory_hash=digest(raw),file_url_basis='按目录infoCode生成的镜像地址；待实际获取和封面核对'))
   total=int(data.get('hits') or 0)
   rejected=len(data['data'])-len(rows)
   return rows,{'returned_page':page,'total_reported':total,'has_more':int(data.get('TotalPage') or 0)>page,'rejected_records':rejected,'coverage_complete':page==1 and not rejected and data.get('TotalPage') is not None and int(data['TotalPage'])<=1,'origin_note':'第三方目录及文件镜像，非券商官网背书。'}
  url='https://www1.poems.com.hk/en-us/research-and-analysis/research-report/?'+urlencode({'codeval':int(company['code'])});raw,final,_=self.get(url);soup=BeautifulSoup(raw,'html.parser');heading=soup.select_one('.document-title');stamp=soup.select_one('.document-date');rows=[]
  if heading and stamp and page==1:
   title=heading.get_text(' ',strip=True);codes=re.findall(r'\b(\d{1,5})\.HK\b',title,re.I)
   if any(c.zfill(5)==company['code'] for c in codes):
    published=datetime.strptime(stamp.get_text(' ',strip=True),'%A, %B %d, %Y').date().isoformat()
    for a in soup.select('.box-inner a[href]'):
     link=urljoin(final,a['href'])
     if urlparse(link).hostname=='research.cyberquote.com.hk' and urlparse(link).path.lower().endswith('.pdf') and start.isoformat()<=published<=end.isoformat():
      link=link.replace('http://','https://',1);rows.append(self.record(company,'phillip',link,title,published,link,final,publisher='Phillip Securities / 辉立证券',directory_hash=digest(raw),publication_basis='官网文章日期，尚未核对PDF封面；不是按文件名推定'))
  return rows,{'returned_page':page,'has_more':False,'coverage_complete':False,'limit_note':'仅辉立官网按公司代码返回的当前公开文章与PDF；非全部港股研报、非全部历史、非高盛等授权研究。'}
 def report(self,identity):
  with self.db() as c:row=c.execute('SELECT payload FROM reports WHERE id=?',(identity,)).fetchone()
  if not row:raise ValueError('报告记录不存在，请先检索目录')
  return json.loads(row[0])
 def fetch_report(self,identity):
  metadata=self.report(identity);raw,final,kind=self.get(metadata['file_url'],limit=MAX_BYTES);stamp=now();content_hash=digest(raw)
  result={'id':uuid.uuid4().hex,'report_id':identity,'metadata_snapshot':metadata,'downloaded_at':stamp,'final_url':final,'sha256':content_hash,'bytes':len(raw),'file_state':'not_verified','content_type':kind,'pages':[],'issues':[],'review_status':'unreviewed','eligible_for_analysis':False,'notice':'文件与元信息核对不代表财务事实、研报观点或预测已经独立证实。本服务未接入IDOS计算或报告生成。'}
  if not raw.startswith(b'%PDF'):
   result['issues'].append('来源未返回PDF原文；没有用HTML错误页或摘要冒充全文')
  elif b'%%EOF' not in raw[-4096:]:result['issues'].append('PDF缺少完整结束标记，未认定完整文件')
  else:
   from pypdf import PdfReader
   from pypdf.constants import UserAccessPermissions
   try:
    reader=PdfReader(io.BytesIO(raw))
    if reader.is_encrypted:
     if not reader.decrypt('') or not (reader.user_access_permissions or 0)&UserAccessPermissions.EXTRACT:raise ValueError('PDF需要密码或不允许提取，保留原文入口，不绕过权限')
    total=len(reader.pages)
    if total>1500:raise ValueError('PDF超过1500页，未执行提取')
    result.update(file_state='complete_pdf',pages_total=total,extraction_state='仅提取前3个PDF物理页用于封面核对；未宣称全文已解析')
    for n in range(min(3,total)):
     text=reader.pages[n].extract_text() or '';result['pages'].append({'pdf_page':n+1,'text':text,'status':'extracted' if text.strip() else 'needs_ocr'})
    cover=result['pages'][0]['text'] if result['pages'] else '';text=norm(cover);code=metadata['code'];matches=re.search(r'(?<!\d)0*'+re.escape(code.lstrip('0') or '0')+r'(?!\d)',cover)
    result['issuer_check']='cover_code_candidate' if matches else 'not_confirmed'
    if metadata['origin']=='official_disclosure':result['issuer_check']='official_listing_bound'+('_cover_code_matches' if matches else '_cover_not_confirmed')
    result['company_name_on_cover']=norm(metadata['company_name']) in text
    dates=[]
    for match in re.finditer(r'\b(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})日?',cover):
     try:dates.append({'date':date(*map(int,match.groups())).isoformat(),'quote':match.group(),'pdf_page':1})
     except ValueError:pass
    months={'Jan':1,'Feb':2,'Mar':3,'Apr':4,'May':5,'Jun':6,'Jul':7,'Aug':8,'Sep':9,'Oct':10,'Nov':11,'Dec':12}
    for match in re.finditer(r'\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(20\d{2})\b',cover,re.I):
     try:dates.append({'date':date(int(match[3]),months[match[2][:3].title()],int(match[1])).isoformat(),'quote':match.group(),'pdf_page':1})
     except ValueError:pass
    result['cover_date_candidates']=dates
    if not dates:result['date_check']='not_stated_or_not_extracted'
    elif metadata['published_at'] in [d['date'] for d in dates]:result['date_check']='has_matching_cover_date_candidate'
    else:result['date_check']='conflict_or_different_date_basis';result['issues'].append('目录/官网日期与封面日期候选不同；保留两者，需人工核对，不自动选择其一')
    if metadata['origin']=='mirror':result['issues'].append('仅取得转载镜像；机构署名与原始发布链仍待独立核对')
    if metadata['summary']:result['issues'].append('目录明确为摘要文件，不当作完整报告')
    if not matches:result['issues'].append('封面未定位股票代码，不能仅凭目录认定正文主体')
   except Exception as error:result['issues'].append('PDF未完成核对：'+str(error)[:200])
  # Content-addressed versions and metadata snapshots are append-only.
  if raw.startswith(b'%PDF'):
   file=self.root/(content_hash+'.pdf')
   if not file.exists():
    temporary=file.with_suffix('.'+uuid.uuid4().hex+'.tmp');temporary.write_bytes(raw);os.replace(temporary,file)
  with self.db() as c:c.execute('INSERT INTO fetches VALUES(?,?,?,?)',(result['id'],identity,canonical(result),stamp))
  return result
 def fetch_result(self,identity):
  with self.db() as c:row=c.execute('SELECT payload FROM fetches WHERE id=?',(identity,)).fetchone()
  if not row:raise ValueError('核对版本不存在')
  return json.loads(row[0])
