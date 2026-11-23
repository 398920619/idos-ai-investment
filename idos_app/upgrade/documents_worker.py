"""Public report discovery and bounded PDF text extraction in a killable worker."""
import sys,json,re,hashlib,io,time
import os,tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import web_research as web

PDF_MAX_BYTES = 96 * 1024 * 1024
PDF_MAX_PAGES = 1500
DOCUMENT_WORKERS = 2
CACHE_ROOT = Path(__file__).resolve().parent / 'cache/public-disclosures'


def open_reader(raw):
    from pypdf import PdfReader
    from pypdf.constants import UserAccessPermissions
    reader = PdfReader(io.BytesIO(raw))
    if reader.is_encrypted:
        # Some public PDFs have an owner password but open normally without a
        # reader password. Respect the document's text-extraction permission.
        if not reader.decrypt(''):
            raise ValueError('PDF需要打开密码，未尝试猜测或绕过')
        if not (reader.user_access_permissions or 0) & UserAccessPermissions.EXTRACT:
            raise ValueError('PDF不允许提取正文，保留来源供人工阅读')
    if len(reader.pages) > PDF_MAX_PAGES:
        raise ValueError('PDF超过1500页读取上限，保留来源供分批核验')
    return reader


def _atomic_cache_write(path, raw):
    """Publish complete archives so concurrent readers never see a truncated PDF."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.archive-', delete=False) as file:
            temporary = Path(file.name)
            file.write(raw)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def extract_document(item):
    url=item['url'];raw=None;cache_used=False
    expected=item.get('expected_sha256')
    index=CACHE_ROOT/('url-'+hashlib.sha256(url.encode()).hexdigest()+'.json')
    if not expected and index.exists():
        try:
            entry=json.loads(index.read_text(encoding='utf-8'))
            if 0<=time.time()-entry['fetched_at']<86400:expected=entry['sha256']
        except (ValueError,KeyError,TypeError):pass
    cache=CACHE_ROOT/((expected or 'unverified')+'.pdf')
    if expected and re.fullmatch(r'[a-f0-9]{64}',expected) and cache.exists():
        if cache.stat().st_size<=PDF_MAX_BYTES:
            candidate=cache.read_bytes()
            if hashlib.sha256(candidate).hexdigest()==expected:raw=candidate;cache_used=True
    if raw is None:
        url,kind,raw=web.retrieve(url,limit=PDF_MAX_BYTES,allow_pdf=True)
        if expected:
            if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('官方文件内容发生变化，需重新核验指定年度补充数据')
            _atomic_cache_write(cache,raw)
    if not raw.startswith(b'%PDF'):raise ValueError('来源未返回PDF正文')
    digest=hashlib.sha256(raw).hexdigest()
    archive=CACHE_ROOT/(digest+'.pdf')
    if not cache_used:
        _atomic_cache_write(archive,raw)
    if not cache_used:index.write_text(json.dumps({'sha256':digest,'fetched_at':time.time()}),encoding='utf-8')
    reader=open_reader(raw)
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


def run(code, progress=None):
    from hk_disclosures import DOCUMENTS
    from free_research import directory as discover,select_reports
    candidates=list(DOCUMENTS.get(code,[]));failures=[];directory=[]
    try:
        directory=discover(code);candidates.extend(select_reports(directory))
        if not directory:failures.append({'source':'免费研报目录','reason':'本次未发现匹配记录，不代表没有研报'})
    except Exception as e:failures.append({'source':'券商研报目录','reason':type(e).__name__})
    if re.fullmatch(r'\d{6}',code):
        from a_share_disclosures import documents as company_documents
        try:
            filings=company_documents(code)
            candidates=filings+candidates
            if not filings:failures.append({'source':'公司财报目录','reason':'本次近期公告未发现匹配的年报或半年报全文，不代表没有披露'})
        except Exception as e:
            from official_materials import failure_reason
            failures.append({'source':'公司财报目录','reason':failure_reason(e)})
    docs=[];selected=candidates[:6]
    def snapshot():
        pending=[{**item,'text':'正文尚未读取，不得根据标题推断结论','metadata_only':True}
                 for item in selected[len(docs):]]
        return {'documents':docs+pending,'failures':list(failures),'directory':directory[:30],
                'pending_documents':[item['title'] for item in selected[len(docs):]]}
    if progress:progress(snapshot())
    def read(item):
        try:return extract_document(item),None
        except Exception as e:
            return ({**item,'text':'仅取得目录，正文读取失败；不得根据标题推断结论','metadata_only':True},
                    {'source':item['title'],'reason':str(e) if isinstance(e,ValueError) else type(e).__name__})
    # Fetch at most two PDFs concurrently. Consume in source order so final
    # material selection, failed-source order and durable checkpoints stay stable.
    with ThreadPoolExecutor(max_workers=DOCUMENT_WORKERS) as pool:
        for document,failure in pool.map(read,selected):
            docs.append(document)
            if failure:failures.append(failure)
            if progress:progress(snapshot())
    return snapshot()


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    from data_bridge import clean
    emit=lambda result:print(json.dumps(clean(result),ensure_ascii=False,default=str,allow_nan=False),flush=True)
    try:emit(run(sys.argv[1],emit if '--progress' in sys.argv[2:] else None))
    except Exception as e:
        print(json.dumps({'error':type(e).__name__}));sys.exit(1)
