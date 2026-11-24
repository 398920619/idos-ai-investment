"""Local-only HTTP boundary; deliberately independent of IDOS's database and models."""
import hashlib
import os
from pathlib import Path
from urllib.parse import urlparse
from fastapi import FastAPI,Request,Query
from fastapi.responses import JSONResponse,FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from .core import Service,SOURCES,today,digest
ROOT=Path(__file__).resolve().parent
service=Service(Path(os.environ.get('IDOS_REPORT_SERVICE_DATA_DIR',ROOT/'.data')))
app=FastAPI(title='IDOS 报告基础服务',version='0.1.0')
@app.exception_handler(ValueError)
async def invalid(request,error):return JSONResponse({'detail':str(error)},status_code=400)
@app.middleware('http')
async def local_mutations(request,call_next):
 if request.method=='POST' and request.headers.get('origin'):
  origin=urlparse(request.headers['origin']);expected=urlparse(str(request.base_url))
  if origin.scheme not in ('http','https') or origin.hostname not in ('127.0.0.1','localhost') or origin.port!=expected.port:return JSONResponse({'detail':'仅接受本地页面提交'},status_code=403)
 response=await call_next(request);response.headers['X-Content-Type-Options']='nosniff';return response
@app.get('/api/health')
def health():return {'status':'ok','version':'0.1.0','today':today().isoformat(),'scope':'A股/港股公司披露及有限公开券商研究；不接入估值、不调用AI'}
@app.get('/api/companies')
def companies(q:str=Query(min_length=1,max_length=80),market:str|None=None):return service.companies(q,market)
@app.get('/api/reports')
def reports(company_id:str,kind:str='all',start:str|None=None,end:str|None=None,page:int=1):return service.search(company_id,kind,start,end,page)
@app.post('/api/reports/{identity}/fetch')
async def fetch_report(identity:str):return await run_in_threadpool(service.fetch_report,identity)
@app.get('/api/fetches/{identity}')
def fetch_result(identity:str):return service.fetch_result(identity)
@app.get('/api/fetches/{identity}/file')
def cached_file(identity:str):
 result=service.fetch_result(identity)
 if result['file_state']!='complete_pdf':raise ValueError('该版本尚未确认为完整可读PDF，请打开原来源核对')
 file=service.root/(result['sha256']+'.pdf')
 if not file.exists():raise ValueError('本地原文件缺失或指纹变化，请重新核对；不静默替换旧版')
 with file.open('rb') as stream:
  actual=hashlib.file_digest(stream,'sha256').hexdigest()
 if actual!=result['sha256']:raise ValueError('本地原文件缺失或指纹变化，请重新核对；不静默替换旧版')
 return FileResponse(file,media_type='application/pdf',filename='report-'+result['sha256'][:12]+'.pdf',headers={'Cache-Control':'private, no-store'})
@app.get('/api/sources')
def sources():
 return {'items':[{'id':key,'name':label,'role':'官方公司披露' if key in ('cninfo','hkex') else '第三方目录/镜像' if key=='eastmoney' else '公开机构页面及其原文链接'} for key,label in SOURCES.items()],
         'limits':['当前证券官方目录不等于历史实体库，退市、更名和多地上市实体关系尚未完整覆盖。','港股公开研报目前仅验证辉立按股票代码的公开入口，覆盖有限。','高盛等客户研究、慧博及萝卜投研授权API未接入、未采购。','文件可访问、封面匹配及机构观点正确是不同问题；本轮所有材料默认待审阅，不自动进入IDOS。']}
@app.get('/')
def index():return FileResponse(ROOT/'static/index.html')
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
