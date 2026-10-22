"""Store provider-returned tables without making independent verification claims."""
import json,hashlib
import local_store as store

def capture(code,provider,tables):
    refs=[]
    for name,table in tables.items():
        if table is None:continue
        if hasattr(table,'to_json'):
            if table.empty:continue
            rows=json.loads(table.to_json(orient='records',date_format='iso',force_ascii=False))
        else:rows=table
        if not rows:continue
        payload={'code':code,'provider':provider,'table':name,'rows':rows,'retrieved_at':store.now(),'status':'provider_raw_unverified'}
        raw=json.dumps(payload,ensure_ascii=False,allow_nan=False);rid=hashlib.sha256(raw.encode()).hexdigest()
        with store.connection() as c:c.execute('INSERT OR IGNORE INTO records VALUES(?,?,?,?,?)',(rid,'raw_evidence',raw,store.now(),store.now()))
        refs.append({'id':rid,'provider':provider,'table':name,'rows':len(rows),'retrieved_at':payload['retrieved_at']})
    return refs

def get(rid):
    with store.connection() as c:r=c.execute("SELECT payload FROM records WHERE id=? AND kind='raw_evidence'",(rid,)).fetchone()
    if not r:raise ValueError('原始数据不存在')
    return json.loads(r[0])
