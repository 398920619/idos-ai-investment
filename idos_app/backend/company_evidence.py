"""Read-only retrieval of previously collected company disclosures for chat."""
import json
import hashlib
import re
from pathlib import Path
import local_store


def search_company(query, question):
    from upgrade.data_bridge import resolve
    aliases={'泡泡玛特':'09992','泡泡瑪特':'09992','POP MART':'09992'}
    query=aliases.get(query.strip(),query.strip())
    try:code=resolve(query)
    except ValueError:code=query
    with local_store.connection() as db:
        saved=db.execute("SELECT payload FROM records WHERE kind='report' ORDER BY created_at DESC LIMIT 300").fetchall()
    report=None
    for row in saved:
        candidate=json.loads(row[0]);company=candidate.get('company',{})
        if code in (company.get('code'),company.get('name')):
            report=candidate;break
    if report is None:
        return {'status':'not_collected','company':query,'items':[],'note':'未找到该公司的已采集报告；可搜索官方披露，或先在公司档案采集资料。不能据此说公司没有披露。'}
    terms=set(re.findall(r'[A-Za-z]{3,}|[\u4e00-\u9fff]{2,}',question))
    groups=[('海外','境外','海内外','国际','international','overseas'),('收入','营收','销售','销量','收益','revenue','sales'),('管理层','董事','治理','management'),('风险','威胁','竞争','risk')]
    for group in groups:
        if any(t.lower() in question.lower() for t in group):terms.update(group)
    if any(t in question for t in ('海外','境外','海内外','国内')):terms.update(['中國','中国','海外','境外','港澳台','亞太','北美','歐洲','亚太','美洲'])
    hits=[]
    for doc in report.get('collection',{}).get('documents',[]):
        if doc.get('metadata_only'):continue
        pages=[(None,str(doc.get('text') or doc.get('snippet') or ''))]
        digest=doc.get('content_hash')
        if isinstance(digest,str) and re.fullmatch('[a-f0-9]{64}',digest):
            path=Path(__file__).resolve().parents[1]/'upgrade/cache/public-disclosures'/(digest+'.pdf')
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()==digest:
                try:
                    from pypdf import PdfReader
                    reader=PdfReader(path)
                    pages=[(i+1,page.extract_text() or '') for i,page in enumerate(reader.pages[:400])]
                except Exception:pass
        for page,text in pages:
            for start in range(0,len(text),2000):
                chunk=text[max(0,start-200):start+2400]
                score=sum(min(3,chunk.lower().count(term.lower())) for term in terms)
                if any(t in question for t in ('海外','境外','海内外','国内')):
                    score+=5*sum(min(2,chunk.count(t)) for t in ['中國內地','中国内地','港澳台','海外','美洲','亞太','歐洲'])
                if score:hits.append({'score':score,'source_id':doc.get('id'),'title':doc.get('title'),'url':doc.get('url'),'published_at':doc.get('published_at'),'pdf_page':page,'excerpt':chunk,'kind':doc.get('kind')})
    hits.sort(key=lambda x:x['score'],reverse=True)
    return {'status':'retrieved' if hits else 'no_matching_passage','company':report['company'],'report_created_at':report.get('created_at'),'items':hits[:8],
        'note':'既有披露资料程序检索，未经人工复核，可能不是最新期；引用须说明报告期及PDF页。收入金额不是销售件数；不同地区、币种、期间不能混比。未检索到不等于未披露。PDF表格提取可能错列，歧义时不擅自配对数值。'}
