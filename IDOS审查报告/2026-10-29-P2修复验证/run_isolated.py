"""QA-only launcher: use the normal source with independent research/news stores."""
import os,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(root/'idos_app/backend'),str(root/'idos_app')]
os.environ.update(IDOS_PORT='8027',DB_PATH='/tmp/idos-p2-20261029/app.sqlite3',IDOS_RESEARCH_DB='/tmp/idos-p2-20261029/research.sqlite3')
import data_hub
data_hub.DB_PATH='/tmp/idos-p2-20261029/notes.db'
import main,uvicorn
uvicorn.run(main.app,host='127.0.0.1',port=8027)
