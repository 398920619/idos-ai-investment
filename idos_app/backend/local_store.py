"""Local-only durable research records. No credentials or external telemetry."""
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB = Path(os.environ.get('IDOS_RESEARCH_DB', Path(__file__).resolve().parents[1] / 'upgrade/cache/research.sqlite3'))

def now():
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def connection():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    c.executescript('''
    CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,title TEXT NOT NULL,created_at TEXT,updated_at TEXT);
    CREATE TABLE IF NOT EXISTS turns(id TEXT PRIMARY KEY,session_id TEXT REFERENCES sessions(id) ON DELETE CASCADE,payload TEXT NOT NULL,created_at TEXT);
    CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT,updated_at TEXT);
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,action TEXT,target TEXT,payload TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,payload TEXT);
    ''')
    try:
        yield c
        c.commit()
    finally:
        c.close()

def sessions():
    with connection() as c:
        return [dict(x) for x in c.execute('SELECT * FROM sessions ORDER BY updated_at DESC')]

def create_session(title='新对话'):
    sid=uuid.uuid4().hex
    with connection() as c:
        c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(sid,title[:120],now(),now()))
    return {'id':sid,'title':title[:120]}

def session(sid):
    with connection() as c:
        row=c.execute('SELECT * FROM sessions WHERE id=?',(sid,)).fetchone()
        if not row: raise ValueError('会话不存在')
        return {**dict(row),'turns':[json.loads(x['payload']) for x in c.execute('SELECT payload FROM turns WHERE session_id=? ORDER BY created_at,id',(sid,))]}

def change_session(sid,title=None,delete=False):
    session(sid)
    with connection() as c:
        if delete: c.execute('DELETE FROM sessions WHERE id=?',(sid,))
        else: c.execute('UPDATE sessions SET title=?,updated_at=? WHERE id=?',(str(title)[:120],now(),sid))

def save_turn(sid,p):
    session(sid)
    if not isinstance(p,dict) or p.get('status') not in ('complete','stopped','error'): raise ValueError('消息状态无效')
    for key,limit in [('message',8000),('answer',30000)]:
        if not isinstance(p.get(key),str) or len(p[key])>limit: raise ValueError('消息长度无效')
    tid=p.get('id') or uuid.uuid4().hex
    if not isinstance(tid,str) or len(tid)>100: raise ValueError('消息ID无效')
    p={k:p.get(k) for k in ('message','answer','status','tools','page','provider')}
    p.update(id=tid,saved_at=now())
    raw=json.dumps(p,ensure_ascii=False,allow_nan=False)
    if len(raw.encode())>220000: raise ValueError('消息快照过大')
    with connection() as c:
        existing=c.execute('SELECT session_id FROM turns WHERE id=?',(tid,)).fetchone()
        if existing and existing[0]!=sid: raise ValueError('消息所属会话不一致')
        c.execute('INSERT OR IGNORE INTO turns VALUES(?,?,?,?)',(tid,sid,raw,now()))
        c.execute('UPDATE sessions SET updated_at=? WHERE id=?',(now(),sid))
    return p

def records(kind):
    with connection() as c:
        return [{**dict(r),'payload':json.loads(r['payload'])} for r in c.execute('SELECT * FROM records WHERE kind=? ORDER BY created_at DESC',(kind,))]

def add_record(kind,payload,rid=None):
    rid=rid or uuid.uuid4().hex
    with connection() as c:
        c.execute('INSERT INTO records VALUES(?,?,?,?,?)',(rid,kind,json.dumps(payload,ensure_ascii=False,allow_nan=False),now(),now()))
    return rid

def update_record(rid,payload):
    with connection() as c:
        if c.execute('UPDATE records SET payload=?,updated_at=? WHERE id=?',(json.dumps(payload,ensure_ascii=False,allow_nan=False),now(),rid)).rowcount!=1: raise ValueError('记录不存在')

def settle_forecast(rid, original, updated):
    """Compare-and-swap keeps competing settlements from overwriting a result."""
    with connection() as c:
        old=json.dumps(original,ensure_ascii=False,allow_nan=False)
        new=json.dumps(updated,ensure_ascii=False,allow_nan=False)
        if c.execute("UPDATE records SET payload=?,updated_at=? WHERE id=? AND kind='forecast' AND payload=?",(new,now(),rid,old)).rowcount!=1:
            raise ValueError('预测已被结算或更改，请重新读取；不能覆盖原结果')
        c.execute('INSERT INTO audit(action,target,payload,created_at) VALUES(?,?,?,?)',('settle',rid,json.dumps(updated['outcome'],ensure_ascii=False),now()))

def audit(action,target,payload):
    with connection() as c:
        c.execute('INSERT INTO audit(action,target,payload,created_at) VALUES(?,?,?,?)',(action,target,json.dumps(payload,ensure_ascii=False),now()))

def setting(key,default=None):
    with connection() as c:
        r=c.execute('SELECT payload FROM settings WHERE key=?',(key,)).fetchone()
        return json.loads(r[0]) if r else default

def set_setting(key,value):
    with connection() as c:
        c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,json.dumps(value,ensure_ascii=False)))
