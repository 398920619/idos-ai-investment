"""QA-only server: independent stores, candidate source tree and synthetic UI records."""
import os,sys,json
from pathlib import Path
root=Path(__file__).resolve().parents[2];tmp=Path('/tmp/idos-dialog-risk-20261029');tmp.mkdir(exist_ok=True)
sys.path[:0]=[str(root/'idos_app/backend'),str(root/'idos_app')]
os.environ.update(IDOS_PORT='8028',DB_PATH=str(tmp/'app.sqlite3'),IDOS_RESEARCH_DB=str(tmp/'research.sqlite3'))
import data_hub,local_store as store,candidate_manager as cm
data_hub.DB_PATH=str(tmp/'notes.db')
cm.APP=tmp/'candidate-app';cm.ROOT=tmp/'candidates'
f=cm.APP/'static/index.html';f.parent.mkdir(parents=True,exist_ok=True);f.write_text('<html><body>⑦ IDOS 五步分析报告</body></html>')
if not store.records('suggestion'):
 store.add_record('suggestion',{'schema':'idos-advice/2','title':'QA隔离测试：诊断意见入口','impact':'仅测试按钮与保存，不代表真实研究缺陷','priority':'P2','category':'research','observation_status':'detected','status':'待决定'})
 store.add_record('memory',{'text':'QA隔离测试：第一行\n第二行；不是用户个人资料','confirmed':True})
 candidate=cm.prepare('report_heading')
 # A separate enabled UI fixture exposes rollback confirmation; no source is enabled.
 enabled={**candidate,'id':'eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee','title':'QA隔离测试：回滚入口（仅取消）','status':'enabled'}
 store.add_record('candidate',enabled,rid=enabled['id'])
 store.add_record('forecast',{'thesis':'QA隔离复盘（仅测试弹窗）','target_period':'QA','due_at':'2000-01-01T00:00:00+00:00','prediction':5,'metric':'QA count','source':'QA fixture'})
 store.set_setting('inspection',{'enabled':False,'minutes':60})
import main,uvicorn
uvicorn.run(main.app,host='127.0.0.1',port=8028)
