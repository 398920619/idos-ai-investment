"""Public report discovery and bounded PDF text extraction in a killable worker."""
import sys,json,re,hashlib,io,time
from pathlib import Path
from datetime import date,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import web_research as web


def extract_document(item):
    from pypdf import PdfReader
    url=item['url'];raw=None;cache_used=False
    expected=item.get('expected_sha256')
    index=Path(__file__).resolve().parent/'cache/public-disclosures'/('url-'+hashlib.sha256(url.encode()).hexdigest()+'.json')
    if not expected and index.exists():
        try:
            entry=json.loads(index.read_text(encoding='utf-8'))
            if 0<=time.time()-entry['fetched_at']<86400:expected=entry['sha256']
        except (ValueError,KeyError,TypeError):pass
    cache=Path(__file__).resolve().parent/'cache/public-disclosures'/((expected or 'unverified')+'.pdf')
    if expected and re.fullmatch(r'[a-f0-9]{64}',expected) and cache.exists():
        if cache.stat().st_size<=18000000:
            candidate=cache.read_bytes()
            if hashlib.sha256(candidate).hexdigest()==expected:raw=candidate;cache_used=True
    if raw is None:
        url,kind,raw=web.retrieve(url,limit=18000000,allow_pdf=True)
        if expected:
            if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('官方文件内容发生变化，需重新核验指定年度补充数据')
            cache.parent.mkdir(parents=True,exist_ok=True);cache.write_bytes(raw)
    if not raw.startswith(b'%PDF'):raise ValueError('来源未返回PDF正文')
    digest=hashlib.sha256(raw).hexdigest()
    archive=Path(__file__).resolve().parent/'cache/public-disclosures'/(digest+'.pdf')
    archive.parent.mkdir(parents=True,exist_ok=True);archive.write_bytes(raw)
    if not cache_used:index.write_text(json.dumps({'sha256':digest,'fetched_at':time.time()}),encoding='utf-8')
    reader=PdfReader(io.BytesIO(raw))
    if reader.is_encrypted:raise ValueError('PDF加密，未绕过访问限制')
    keywords=['管理层','董事','治理','主营','分行业','分产品','竞争','风险','折旧','摊销','现金流','资本','盈利预测','管理層','業務','風險','競爭','激勵','現金流','IP','revenue','governance','business','risk factors','competition','customer','supply','director','compensation','cash flow','stock-based','export']
    from document_library import archive
    library=archive(reader,digest)
    pages=[];readable_chars=0
    for entry in library['pages']:
        i=entry['page']-1
        text=entry['text']
        readable_chars+=len(text.strip())
        score=sum(word.lower() in text.lower() for word in keywords)
        if i<3 or score or i+1 in item.get('required_pages',[]):
            pages.append((score,i+1,text))
    # Reserve coverage for business and governance; a single financial keyword
    # score otherwise crowds out all narrative sections of long annual reports.
    chosen={n:(score,n,text) for score,n,text in pages if n in item.get('required_pages',[])}
    for words in [('主要业务','经营模式','主营业务','業務回顧','business','platform'),('核心竞争力','竞争优势','IP運營','competition','competitive'),('董事长','任职','激励','薪酬','股份獎勵','director','compensation'),('关联交易','公司治理','企業管治','governance','related party'),('分产品','分行业','分部','地區','segment','geograph','customer'),('折旧','摊销','租賃','depreciation','lease'),('风险','现金流','風險','risk factors','cash flow','export')]:
        ranked=sorted(pages,key=lambda x:(-sum(w.lower() in x[2].lower() for w in words),x[1]))
        for entry in [x for x in ranked if any(w.lower() in x[2].lower() for w in words)][:2]:chosen[entry[1]]=entry
    for entry in sorted(pages,key=lambda x:(-x[0],x[1])):
        if len(chosen)>=28:break
        chosen.setdefault(entry[1],entry)
    selected=sorted(chosen.values(),key=lambda x:x[1])
    per_page=max(1000,85000//max(1,len(selected))-40)
    text='\n\n'.join(f'[PDF页 {n}]\n{t[:per_page]}' for _,n,t in selected)
    if readable_chars<100:raise ValueError('PDF缺少可读文字，需OCR或人工核验')
    return {**item,'url':url,'text':text,'content_hash':hashlib.sha256(raw).hexdigest(),
            'cache_reused':cache_used,
            'pages_total':len(reader.pages),'selected_pages':[n for _,n,_ in selected],
            'pages_parsed':sum(p['status']=='parsed' for p in library['pages']),
            'pages_unread':[{'page':p['page'],'status':p['status']} for p in library['pages'] if p['status']!='parsed'],
            'full_page_index':True,
            'excerpted':True,'extraction_note':'已尝试逐页提取并保存完整文字索引；此处为摘要页，AI按问题检索，图片、表格和脚注需复核',
            'kind':item['kind']+'；PDF文字已提取，尚未独立核验'}


def run(code):
    from hk_disclosures import DOCUMENTS
    from free_research import directory as discover,select_reports
    candidates=list(DOCUMENTS.get(code,[]));failures=[];directory=[]
    today=date.today()
    try:
        directory=discover(code);candidates.extend(select_reports(directory))
        if not directory:failures.append({'source':'免费研报目录','reason':'本次未发现匹配记录，不代表没有研报'})
    except Exception as e:failures.append({'source':'券商研报目录','reason':type(e).__name__})
    if re.fullmatch(r'\d{6}',code):
        import akshare as ak
    else:ak=None
    try:
        rows=ak.stock_individual_notice_report(security=code,symbol='财务报告',
            begin_date=(today-timedelta(days=540)).strftime('%Y%m%d'),end_date=today.strftime('%Y%m%d')).sort_values('公告日期',ascending=False).to_dict('records')
        annual=0
        for r in rows:
            title=str(r.get('公告标题',''))
            if str(r.get('代码')).zfill(6)!=code or '摘要' in title or not re.search(r'(年度报告|半年度报告)',title):continue
            if any(w in title for w in ['取消','提示','英文']):continue
            match=re.search(r'/(AN\d+)\.html',r.get('网址',''))
            if not match:continue
            candidates.insert(annual,{'title':title,'url':'https://pdf.dfcfw.com/pdf/H2_'+match[1]+'_1.pdf',
                'published_at':str(r['公告日期']),'provider':'公司公告 / 东方财富公开镜像','kind':'公司披露文件镜像，需核对发行人及报告期'})
            annual+=1
            if annual>=2:break
    except Exception as e:
        if ak is not None:failures.append({'source':'公司财报目录','reason':type(e).__name__})
    docs=[]
    for item in candidates[:6]:
        try:docs.append(extract_document(item))
        except Exception as e:
            failures.append({'source':item['title'],'reason':str(e) if isinstance(e,ValueError) else type(e).__name__})
            docs.append({**item,'text':'仅取得目录，正文读取失败；不得根据标题推断结论','metadata_only':True})
    return {'documents':docs,'failures':failures,'directory':directory[:30]}


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    from data_bridge import clean
    try:print(json.dumps(clean(run(sys.argv[1])),ensure_ascii=False,default=str,allow_nan=False))
    except Exception as e:
        print(json.dumps({'error':type(e).__name__}));sys.exit(1)
