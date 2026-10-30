"""QA-only source server. No production databases or simulated company facts."""
import os,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2];tmp=Path('/tmp/idos-review-draft-20261029')
sys.path[:0]=[str(root/'idos_app/backend'),str(root/'idos_app')]
os.environ.update(IDOS_PORT='8029',DB_PATH=str(tmp/'app.sqlite3'),IDOS_RESEARCH_DB=str(tmp/'research.sqlite3'))
import data_hub,local_store as store,candidate_manager as cm
data_hub.DB_PATH=str(tmp/'notes.db');cm.ROOT=tmp/'candidates'
store.set_setting('inspection',{'enabled':False,'minutes':60})
import main,uvicorn,asyncio
from starlette.responses import JSONResponse
@main.app.middleware('http')
async def qa_faults(request,call_next):
 if request.url.path=='/api/studio/records/forecast':
  if request.method=='POST' and (tmp/'delay-freeze').exists():await asyncio.sleep(1.5)
  if request.method=='GET' and (tmp/'fail-forecast-list').exists():return JSONResponse({'detail':'QA隔离列表刷新失败'},status_code=503)
 return await call_next(request)
uvicorn.run(main.app,host='127.0.0.1',port=8029)
