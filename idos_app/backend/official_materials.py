"""Read bounded, dated IR release bodies, excluding site navigation."""
import datetime as dt
import hashlib
import re
from urllib.parse import urljoin,urlsplit
from bs4 import BeautifulSoup
import web_research as web


def failure_reason(exc):
    """Keep actionable public-source failures without exposing request secrets."""
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return '公开来源连接或读取超时；本轮未取得正文'
    message=str(exc)
    status=re.search(r'(?:状态\s*|status[=: ]+)(\d{3})',message,re.I)
    if status:
        code=status[1]
        return '公开来源返回 HTTP '+code+('（限流，本轮不重复请求）' if code=='429' else '；本轮未取得正文')
    if isinstance(exc,ValueError) and not re.search(r'https?://|token|key|password|secret',message,re.I):
        return message[:180]
    return type(exc).__name__+'：公开材料未成功读取'


# These links were followed from NVIDIA's official IR pages on 2026-10-05.
# They remain dated fallback material, never a claim to be the latest release.
NVIDIA_ANNUAL_INDEX='https://investor.nvidia.com/financial-info/annual-reports-and-proxies/default.aspx'
NVIDIA_RESULTS_INDEX='https://investor.nvidia.com/financial-info/financial-reports/default.aspx'
NVIDIA_KNOWN_ANNUAL='https://s201.q4cdn.com/141608511/files/doc_financials/2026/ar/2026-Annual-Report-Web.pdf'
NVIDIA_KNOWN_RELEASE='https://nvidianews.nvidia.com/news/nvidia-announces-financial-results-for-second-quarter-fiscal-2027'


def nvidia_links(raw,base):
    """Accept only actual links from official IR; never synthesize a report URL."""
    annual=[];releases=[]
    for anchor in BeautifulSoup(raw,'html.parser').find_all('a',href=True):
        url=urljoin(base,anchor['href']);parts=urlsplit(url)
        if parts.scheme!='https':continue
        if parts.hostname=='s201.q4cdn.com' and re.search(r'/141608511/files/doc_financials/\d{4}/ar/[^/]+\.pdf$',parts.path,re.I):
            annual.append(url)
        if parts.hostname=='nvidianews.nvidia.com' and re.fullmatch(r'/news/nvidia-announces-financial-results-for-[a-z0-9-]+',parts.path):
            releases.append(url)
    return {'annual':list(dict.fromkeys(annual)),'releases':list(dict.fromkeys(releases))}


def parse_nvidia_release(raw,url):
    soup=BeautifulSoup(raw,'html.parser')
    body=soup.select_one('.article-body');heading=soup.select_one('h1.article-title');date_node=soup.select_one('.article-date')
    if body is None or heading is None or date_node is None:raise ValueError('未定位英伟达公告正文或日期，拒绝把导航作为证据')
    title=heading.get_text(' ',strip=True)
    if 'NVIDIA Announces Financial Results' not in title:raise ValueError('页面不是英伟达业绩公告')
    match=re.search(r'([A-Z][a-z]+ \d{1,2}, \d{4})',date_node.get_text(' ',strip=True))
    if not match:raise ValueError('英伟达公告日期无法识别')
    date=dt.datetime.strptime(match[1],'%B %d, %Y').date().isoformat()
    for node in body.select('script,style,nav'):node.decompose()
    text=re.sub(r'\s+',' ',body.get_text(' ',strip=True))
    if len(text)<500:raise ValueError('英伟达公告正文不完整')
    return {'url':url,'title':title,'text':text[:90000],'published_at':date,
            'content_hash':hashlib.sha256(text.encode()).hexdigest(),'truncated':len(text)>90000,
            'provider':'NVIDIA 官方新闻室','kind':'公司业绩公告正文；公司陈述与前瞻指引需区分，不能作为独立验证'}


def nvidia_documents():
    from concurrent.futures import ThreadPoolExecutor
    from upgrade.documents_worker import extract_document
    failures=[];documents=[];links={}
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending={key:pool.submit(web.retrieve,url,limit=3000000) for key,url in [('annual',NVIDIA_ANNUAL_INDEX),('releases',NVIDIA_RESULTS_INDEX)]}
        for key,future in pending.items():
            try:
                final,_,raw=future.result();links[key]=nvidia_links(raw,final)[key]
            except Exception as exc:failures.append({'source':'英伟达官方目录 · '+key,'reason':failure_reason(exc)})
    annuals=sorted(links.get('annual',[]),reverse=True)
    items=[('annual',annuals[0] if annuals else NVIDIA_KNOWN_ANNUAL),('releases',(links.get('releases') or [NVIDIA_KNOWN_RELEASE])[0])]
    for key,url in items:
        fallback=not bool(links.get(key))
        try:
            if key=='annual':
                fiscal_year=re.search(r'/doc_financials/(\d{4})/',url)[1]
                doc=extract_document({'url':url,'title':'英伟达 FY'+fiscal_year+' 年报','published_at':None,
                    'reporting_fiscal_year':fiscal_year,'provider':'NVIDIA 官方IR链接的文件','kind':'公司年报；财年不等于发布日期，发布日期尚需核验'})
            else:
                final,_,raw=web.retrieve(url,limit=3000000);doc=parse_nvidia_release(raw,final)
            doc.update(discovery_source=NVIDIA_ANNUAL_INDEX if key=='annual' else NVIDIA_RESULTS_INDEX,
                       discovery_status='目录暂不可用，使用2026-10-05已核对的官方链接；不保证是最新资料' if fallback else '本轮从官方目录发现')
            documents.append(doc)
        except Exception as exc:failures.append({'source':'英伟达官方年报' if key=='annual' else '英伟达官方业绩公告','reason':failure_reason(exc)})
    return {'documents':documents,'failures':failures}


def parse_microsoft_release(raw,url):
    soup=BeautifulSoup(raw,'html.parser')
    body=soup.select_one('#pressreleasecontent')
    if body is None:raise ValueError('未定位微软公告正文，拒绝将导航当证据')
    text=re.sub(r'\s+',' ',body.get_text(' ',strip=True))
    match=re.search(r'([A-Z][a-z]+ \d{1,2}, \d{4})',text[:800])
    if not match:raise ValueError('公告日期未定位')
    date=dt.datetime.strptime(match[1],'%B %d, %Y').date().isoformat()
    if len(text)<500:raise ValueError('公告正文不完整')
    return {'url':url,'title':'微软官方业绩公告 · '+date,'text':text[:60000],
        'published_at':date,'truncated':len(text)>60000,
        'content_hash':hashlib.sha256(text.encode()).hexdigest(),
        'kind':'公司官网业绩公告主体；管理层表述不是独立第三方验证，季度与全年数据须分别引用'}


def microsoft_release():
    _,_,raw=web.retrieve('https://www.microsoft.com/investor/')
    soup=BeautifulSoup(raw,'html.parser');candidates=[]
    for a in soup.find_all('a',href=True):
        url=urljoin('https://www.microsoft.com',a['href']);parts=urlsplit(url)
        match=re.fullmatch(r'/en-us/investor/earnings/fy-(\d{4})-q([1-4])/press-release-webcast/?',parts.path,re.I)
        if parts.hostname=='www.microsoft.com' and match:
            candidates.append((int(match[1]),int(match[2]),url))
    if not candidates:raise ValueError('微软官网未提供可识别的业绩公告入口')
    url=max(candidates)[2]
    final,_,raw=web.retrieve(url,limit=3000000)
    return parse_microsoft_release(raw,final)
