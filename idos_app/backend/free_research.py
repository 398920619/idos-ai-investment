"""Public research discovery. Directory rows are never evidence of report contents."""
import json,re
from datetime import date,timedelta
from urllib.parse import urlencode
import web_research as web

def directory(code):
    if re.fullmatch(r'\d{5}',code):
        from bs4 import BeautifulSoup
        url='https://money.finance.sina.com.cn/hk/view/rating.php?'+urlencode({'symbol':code})
        final,_,raw=web.retrieve(url)
        soup=BeautifulSoup(raw,'html.parser',from_encoding='gb18030')
        rows=[]
        for tr in soup.select('tr'):
            cells=[td.get_text(' ',strip=True) for td in tr.find_all(['td','th'],recursive=False)]
            if len(cells)!=9 or cells[1]!=code:continue
            stamp=cells[7]
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',stamp) or stamp>date.today().isoformat():continue
            rows.append({'股票代码':code,'股票简称':cells[0],'报告名称':cells[0]+' · '+cells[2]+'研报目录记录',
                '机构':cells[2],'日期':stamp,'目录链接':final,'报告PDF链接':None,
                '状态':'仅评级目录，未提供可用正文；评级不能当作经营证据'})
        return rows[:30]
    if not re.fullmatch(r'\d{6}',code):return []
    # Same public endpoint as AKShare; one bounded recent page avoids unbounded
    # history pagination and requests without timeouts in the third-party helper.
    params={'code':code,'qType':0,'pageSize':100,'pageNo':1,
        'beginTime':(date.today()-timedelta(days=365)).isoformat(),'endTime':date.today().isoformat()}
    _,_,raw=web.retrieve('https://reportapi.eastmoney.com/report/list?'+urlencode(params))
    data=json.loads(raw);rows=[]
    for r in data.get('data',[]):
        if str(r.get('stockCode','')).zfill(6)!=code:continue
        stamp=str(r.get('publishDate',''))[:10];identifier=str(r.get('infoCode',''))
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',stamp) or stamp>date.today().isoformat():continue
        if not re.fullmatch(r'AP\d+',identifier):continue
        rows.append({'股票代码':code,'股票简称':r.get('stockName'),'报告名称':r.get('title'),
            '机构':r.get('orgSName') or r.get('orgName'),'日期':stamp,
            '报告PDF链接':'https://pdf.dfcfw.com/pdf/H3_'+identifier+'_1.pdf'})
    return sorted(rows,key=lambda r:r['日期'],reverse=True)[:30]

def select_reports(rows,limit=4,as_of=None):
    from research_freshness import recency
    at = as_of or date.today()
    chosen = []
    for tier in ('preferred','supplement'):
        eligible = sorted((r for r in rows if r.get('报告PDF链接') and recency(r.get('日期'), at) == tier),
                          key=lambda r:r['日期'], reverse=True)
        seen = {r.get('机构') for r in chosen}
        for row in eligible:
            if len(chosen) >= max(0, limit-1):
                break
            if row.get('机构') not in seen:
                chosen.append(row)
                seen.add(row.get('机构'))
        deep = next((r for r in eligible if '深度' in str(r.get('报告名称')) and r not in chosen), None)
        if deep and len(chosen) < limit:
            chosen.append(deep)
        chosen.extend([r for r in eligible if r not in chosen][:max(0, limit-len(chosen))])
    unique={r['报告PDF链接']:r for r in chosen[:limit]}
    return [{'title':r['报告名称'],'url':r['报告PDF链接'],'published_at':str(r['日期']),
        'provider':r.get('机构'),'kind':'券商研究观点，预测不等于已实现事实'} for r in unique.values()]

def coverage(collection):
    docs=collection.get('documents',[])
    rows=[]
    for d in sorted(docs,key=lambda d:not bool(d.get('content_hash'))):
        readable=bool(d.get('text','').strip()) and not d.get('metadata_only')
        status='已提取部分正文' if readable else '仅目录／正文未取得'
        if readable and d.get('pdf_file_complete'):
            status=('完整PDF已取得；逐页文字已提取' if d.get('text_extraction_complete') else '完整PDF已取得；部分页面仍需OCR或复核')+'；分析按需节选，不代表逐页人工审阅'
        if readable and '新闻' in str(d.get('kind')):status='新闻接口摘录，非研报正文'
        rows.append({'title':d.get('title'),'source':d.get('url'),'published_at':d.get('published_at'),
            'provider':d.get('provider'),'status':status,
            'pages':d.get('selected_pages',[]),'pages_total':d.get('pages_total'),'pages_parsed':d.get('pages_parsed'),
            'publication_note':d.get('publication_note'),'research_scope':d.get('research_scope'),
            'rights_note':d.get('rights_note'),'cache_reused':bool(d.get('cache_reused'))})
    linked={r.get('source') for r in rows}
    for d in collection.get('research_directory',[]):
        url=d.get('报告PDF链接')
        if url and url in linked:continue
        rows.append({'title':d.get('报告名称') or d.get('title'),'source':url or d.get('目录链接') or d.get('url'),
            'published_at':str(d.get('日期') or d.get('published_at') or ''),'provider':d.get('机构') or d.get('provider'),
            'status':d.get('状态') or '已发现，未选入本次正文读取'})
    return {'items':rows,'failures':collection.get('failures',[]),
        'access_requirements':collection.get('access_requirements',[]),
        'note':'免费公开来源；本次不新增数据订阅。AI 解读仍可能产生模型费用。目录和新闻线索不能冒充研报全文。'+
               (' 新增泡泡玛特研报来自2026-10-30核验的固定公开全文目录，非全市场扫描，不保证最新。' if any(d.get('catalog_verified_at') for d in docs) else '')}

def chapter_materials(documents,sections,budget=48000):
    """Select verbatim windows for the current questions, not the whole library."""
    topics={
        '一页研究结论':['business','results','outlook','risk','业务','業務','风险'],
        '商业模式与价值链':['business','platform','customers','products','sales','manufactur','business model','业务','業務','经营模式'],
        '管理层与公司治理':['董事','管理层','管理層','薪酬','激励','激勵','回购','回購','关联','關聯','治理','管治'],
        '产品、地区、渠道与经营驱动':['收入','销售','銷售','渠道','海外','地區','地区','产品','產品'],
        '行业、竞争与市场边界':['競爭','竞争','行业','行業','份额','市場','市场'],
        '财务质量与资本配置':['现金','現金','资本','資本','利润','利潤','股息','負債'],
        '市场预期与研究分歧':['预测','預測','估值','假设','假設','目标','目標','盈利'],
        '失败路径与反对证据':['风险','風險','不确定','不確定','下降','集中'],
    }
    english={
        '管理层与公司治理':['board','director','compensation','repurchase','governance','executive','capital allocation','related party'],
        '产品、地区、渠道与经营驱动':['revenue','segment','geograph','product','customer','data center','cloud','gaming','channel'],
        '行业、竞争与市场边界':['competition','competitive','market','competitor','intellectual property','ecosystem'],
        '财务质量与资本配置':['cash flow','capital expenditure','dividend','repurchase','stock-based','debt','lease'],
        '市场预期与研究分歧':['forecast','guidance','outlook','expected','estimate','assumption'],
        '失败路径与反对证据':['risk','uncertainty','export','concentrat','supply','competition','restriction'],
        'SWOT 与 TOWS':['business','platform','competition','risk','supply','customer','demand','export','governance','优势','竞争','需求','集中','风险'],
        '跟踪指标与下一步研究':['outlook','risk','guidance','customer','supply','预期','风险','指引'],
    }
    for topic,terms in english.items():topics.setdefault(topic,[]).extend(terms)
    topics.update({
        'SWOT-S':['产品','產品','设计','設計','品牌','渠道','研发','研发','能力','platform','product','distribution'],
        'SWOT-W':['集中','依赖','依賴','存货','存貨','供应商','供應商','人才','concentration','depend','inventory'],
        'SWOT-O':['海外','市場需求','市场需求','新市场','新市場','渗透','滲透','消费趋势','demand','opportunit'],
        'SWOT-T':['竞争','競爭','替代','监管','監管','关税','關稅','出口','competition','regulat','tariff'],
        '市场、政策与业务传导':['政策','监管','監管','关税','關稅','生效','未成年人','policy','regulation','effective','tariff'],
    })
    sections=[x for section in sections for x in (['SWOT-S','SWOT-W','SWOT-O','SWOT-T'] if section=='SWOT 与 TOWS' else [section])]
    words=list(dict.fromkeys(w for s in sections for w in topics.get(s,[]))) or ['业务','業務','收入','风险','風險','竞争','競爭']
    output=[];remaining=budget
    # Original disclosures/research before short news. Full texts remain stored.
    ordered=sorted(documents,key=lambda d:(not bool(d.get('content_hash')),d.get('kind','').startswith('新闻')))
    for d in ordered:
        if d.get('metadata_only') or remaining<500:continue
        from document_library import full_text
        text=full_text(d)
        if not text:continue
        windows=[(sum(w.lower() in text[i:i+1600].lower() for w in words),i,text[i:i+1600]) for i in range(0,len(text),1400)]
        # Select across requested topics so a dense risk page cannot displace all governance evidence.
        chosen={}
        for section in sections:
            terms=topics.get(section,[])
            ranked=sorted(windows,key=lambda v:(-sum(w.lower() in v[2].lower() for w in terms),v[1]))
            for window in [v for v in ranked if any(w.lower() in v[2].lower() for w in terms)][:2]:chosen[window[1]]=window
        for window in sorted(windows,key=lambda v:(-v[0],v[1])):
            if len(chosen)>=8:break
            chosen.setdefault(window[1],window)
        # Allocate the budget by relevance before restoring original reading order.
        ranked=sorted(chosen.values(),key=lambda v:(-v[0],v[1]))
        quota=max(1,min(8,remaining//1620));balanced={}
        for section in sections:
            terms=topics.get(section,[])
            candidates=sorted(chosen.values(),key=lambda v:-sum(w.lower() in v[2].lower() for w in terms))
            for v in candidates:
                if any(w.lower() in v[2].lower() for w in terms):
                    balanced.setdefault(v[1],v);break
            if len(balanced)>=quota:break
        for v in ranked:
            if len(balanced)>=quota:break
            balanced.setdefault(v[1],v)
        selected=sorted(balanced.values(),key=lambda v:v[1])
        excerpt='\n[…节选间隔…]\n'.join(x[2] for x in selected)[:remaining]
        import re
        page_numbers=set()
        for _,offset,window in selected:
            preceding=re.findall(r'\[PDF页 (\d+)\]',text[:offset])
            if preceding:page_numbers.add(int(preceding[-1]))
            page_numbers.update(int(n) for n in re.findall(r'\[PDF页 (\d+)\]',window))
        d['pages_supplied']=sorted(set(d.get('pages_supplied',[]))|page_numbers)
        output.append({k:v for k,v in {**d,'text':excerpt,'selection_note':'为本批问题选取原文窗口；不代表全文阅读'}.items() if k not in ('snippet',)})
        remaining-=len(excerpt)
    return output
