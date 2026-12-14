"""Industry overview derived from saved evidence and explicitly reviewed supplements."""
import copy
import hashlib
import json

PHASES = ('导入', '成长', '成熟', '收缩／转型')
CHECKED = '2026-11-23'
COMPETITION_REVIEW = '2026-11-24'
COMPETITION_PILOTS = {'300750', '03750', '09992'}
INTERIM = 'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0820/2026082000353.pdf'
QUARTER = 'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1027/2026102700268.pdf'
POLICY = 'https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/zfjcs/art/2023/art_e2facd76a7fb4e90b03912cffb5e7d53.html'

TOPICS = (
    ('lifecycle', '行业周期', '核对多期渗透率、需求结构及行业进入退出。缺少可比指标时保留待定位状态。'),
    ('business', '商业模式', '核对付费方、产品与渠道收入、三种经营状态和单位经济。'),
    ('market', '市场规模', '需同地区、同品类和同金额口径的行业序列。区分历史估算、实际和预测。'),
    ('moat', '护城河', '核对权利或关系、竞争机制、同业差异、现金回报和侵蚀信号。'),
    ('competition', '竞争格局', '需同口径的份额、替代品与行业利润分布。'),
    ('valuation', '估值传导', '检验行业增长、份额、利润率和再投资如何改变现金流。'),
    ('external', '外部因素', '识别政策、金融条件及技术对业务的具体暴露。'),
    ('cycle', '短期景气', '通过可比期间的订单、销量、价格、库存或利用率变化验证。'),
)
CHAPTERS = {'business':'business', 'market':'competition', 'moat':'competition',
            'competition':'competition', 'valuation':'valuation', 'external':'policy', 'cycle':'growth'}


def _date(value):
    from research_freshness import day
    parsed = day(value)
    return parsed.isoformat() if parsed else ''


def _cutoff(report):
    dates = [_date(v) for v in (report.get('created_at'), (report.get('company') or {}).get('as_of'))]
    return min((v for v in dates if v), default='')


def _reference(label, url, date, period, extract='', page=None):
    return {'label':label, 'url':url+('#page='+str(page) if page else ''), 'date':date,
            'period':period, 'extract':extract, 'page':page}


def _file_evidence(chapter, cutoff):
    if not cutoff or not chapter:
        return []
    for item in chapter.get('items', []):
        if not item.get('observation'):
            continue
        links = []
        for src in item.get('source_details', []):
            date = _date(src.get('published_at'))
            if date and date <= cutoff and str(src.get('url') or '').startswith('https://'):
                pages = src.get('pages') or []
                links.append(_reference(src.get('title') or '报告原文',src['url'],date,
                    src.get('observation_period') or '原记录期间待核对',
                    item['observation'][:700],pages[0] if pages else None))
        if links:
            return [{'claim':item['claim'], 'refs':links[:2], 'counter':item.get('falsifier') or ''}]
    return []


def build(report, chapters=(), reviewed=False):
    company = report.get('company') or {}
    stock = (report.get('snapshot') or {}).get('stock') or {}
    cutoff = _cutoff(report)
    mapping = {c['key']:c for c in chapters}
    rows = []
    for key, label, gap in TOPICS:
        evidence = _file_evidence(mapping.get(CHAPTERS.get(key)),cutoff)
        rows.append({'key':key,'title':label,'summary':evidence[0]['claim'] if evidence else gap,
                     'status':'初步' if evidence else '证据不足','refs':evidence[0]['refs'] if evidence else [],
                     'counter':evidence[0]['counter'] if evidence else ''})
    card = {'schema':'industry-panorama/1','scope':company.get('industry') or stock.get('industry') or stock.get('sector') or '业务和地区待拆分',
            'cutoff':cutoff, 'long_stage':'待定位', 'selected_phases':[], 'short_cycle':'待核验',
            'stage_basis':'需同口径多期渗透率、真实需求与供给变化相互印证。',
            'counter':'公司收入、单款热度与行业阶段分别判断。',
            'valuation_effect':'优先检查份额、利润率和再投资，参数修订须与财务时点对齐。',
            'rows':rows,'segments':[], 'moats':[], 'revision':None,
            'review_available':str(company.get('code'))=='09992'}
    if str(company.get('code'))=='09992' and (reviewed or cutoff >= CHECKED):
        _pop_mart(card, report, reviewed)
    return card


def _pop_mart(card, report, reviewed):
    from research_data import toy_panorama
    from industry_growth import public_reference
    reference = public_reference('09992')
    points = reference['points']
    markets = [_reference('毕马威 · 中国潮玩市场',r['source']['source'],r['source']['date'],
               str(r['year'])+(' 历史估算' if r['kind']=='historical_estimate' else ' 原报告预测'),r['source']['quote'])
               for r in points]
    quarter = _reference('泡泡玛特三季度经营公告',QUARTER,'2026-10-27','2026Q3，同比、未经审计',
                         '集团下降45%–50%，中国业务下降25%–30%，美洲业务下降70%–75%。',1)
    interim = _reference('泡泡玛特中期业绩',INTERIM,'2026-08-20','2026H1，同比、未经审计',
                         '收入同比增长23.8%，经营利润同比增长11.3%。',1)
    policy = _reference('市场监管总局盲盒经营行为规范指引',POLICY,'2023-06-15','盲盒零售行为',
                         '跟踪抽取概率公示、明码标价与未成年人保护的落实。')
    card.update(scope='中国潮玩零售与泡泡玛特地区业务',short_cycle='公司 2026Q3 经营转弱',
                stage_basis='中国潮玩规模有机构估算。定位行业阶段还需同口径多年销量、渗透率与竞争资料。',
                counter='集团上半年收入增长23.8%，三季度下降45%–50%。增长分化要求区分时间、地区、渠道与IP。',
                valuation_effect='先复核各地区销量、渠道利润率和库存资金，再做现金流情景。')
    data = {
        'lifecycle':('中国潮玩长期阶段待定位。当前证据足以识别公司三季度转弱。',[quarter,*markets[:1]],'证据不足'),
        'business':('IP产品经线上和线下渠道变现。需复核地区店效、复购和渠道单位成本。',[interim,quarter],'初步'),
        'market':('2024年中国潮玩人民币587亿元为机构历史估算。2025年825亿元和2030年2,133亿元是原报告预测。两预测端点隐含年化约20.9%。',markets,'初步'),
        'moat':('独特IP和渠道是可能的优势来源。持续溢价、同类复购及可比渠道资本回报有待验证。',[interim,quarter],'初步'),
        'competition':('需按地区、客群和产品比较品牌份额、替代品、成交折扣和利润分配。集团收入与行业零售额口径待对齐。',markets[:1],'证据不足'),
        'valuation':('优先测试地区销量、折扣和库存对FCFF的影响。行业预测端点增速仅作外部情景参考。',[quarter,*markets[1:]],'初步'),
        'external':('国内盲盒规范影响渠道合规成本与消费者保护，公司的实际投入与需求变化仍需披露验证。',[policy],'初步'),
        'cycle':('三季度集团收入同比下降45%–50%。中国线下下降5%–10%、线上下降45%–50%。中国与美洲变化幅度不同。',[quarter,interim],'证据充分（披露期）'),
    }
    for row in card['rows']:
        row['summary'],row['refs'],row['status'] = data[row['key']]
        if row['key']=='cycle':
            row['counter']='跟踪下一期公告、促销后销售、库存和可比店表现，验证回落是否持续。'
    card['segments']=[
        {'scope':'中国潮玩行业','stage':'待定位','cycle':'缺同口径行业景气序列'},
        {'scope':'公司中国业务（公司披露口径）','stage':'待定位','cycle':'2026Q3 收入同比下降25%–30%'},
        {'scope':'公司美洲业务','stage':'待定位','cycle':'2026Q3 收入同比下降70%–75%'},
        {'scope':'单个IP','stage':'按品类和IP单独核对','cycle':'需分IP收入、折扣与复购数据'},
    ]
    card['moats']=[
        {'type':'无形资产 · IP与品牌','mechanism':'识别原创及授权权属、地区和期限，检验设计与情感价值带来的溢价。',
         'measure':'同价带成交价、复购和非头部IP收入', 'erosion':'授权到期、折扣扩大或爆款集中上升','status':'初步'},
        {'type':'渠道、成本与有效规模','mechanism':'覆盖率和物流效率可能降低购买与履约成本。',
         'measure':'同店产出、渠道获客与履约成本、增量资本回报','erosion':'促销依赖、店效下滑、新增店回报下降','status':'待核验'},
        {'type':'转换成本与网络效应','mechanism':'用户或创作者增加须能提升其他参与者的价值。个人偏好及购买便利分别观察。',
         'measure':'同档替代品迁移行为、复购、创作者与买家双边留存','erosion':'多品牌并用、低迁移成本或社区参与衰减','status':'待核验'},
    ]
    trends = toy_panorama(max(card['cutoff'],CHECKED) if reviewed else card['cutoff'])
    card['trends'] = trends
    card['observation_ids'] = [r['id'] for rows in trends.values() for r in rows]
    card['stage_basis'] = '同口径中国潮玩零售额显示 2020–2025 年扩张。长期阶段仍需销量、渗透率和竞争资料交叉验证。'
    card['short_cycle'] = '泡泡玛特和 TOP TOY 2026Q3 收入同比承压'
    market = next(r for r in card['rows'] if r['key']=='market')
    market['summary'] = '2025年协会口径估算676.9亿元、TOP TOY申请稿历史估算875亿元、毕马威原报告预测825亿元。各口径和证据见图表明细。'
    if reviewed:
        card['cutoff'] = max(card['cutoff'],CHECKED)
        card['revision'] = {'base_version':report.get('version'), 'reviewed_at':CHECKED,
            'before':'基础报告资料时点 '+(_cutoff(report) or '待核对')+'。行业与公司短期景气需分开复核。',
            'after':'补入行业年度估算、各口径原始页及 TOP TOY 同期经营披露。',
            'reason':'使用可复核的年度行业序列和独立的公司季度披露，原估值时点沿用基础报告。'}
    card['review_available']=False


def corrected(report, chapters):
    code = (report.get('company') or {}).get('code')
    if code not in COMPETITION_PILOTS:
        raise ValueError('当前行业补正覆盖宁德时代和泡泡玛特。')
    prior = report.get('industry_panorama') or {}
    if prior.get('competition', {}).get('as_of', '') >= COMPETITION_REVIEW:
        return report
    card = copy.deepcopy(prior) if prior and (code != '09992' or prior.get('trends')) else build(report, chapters, reviewed=True)
    at = max(card.get('cutoff') or '', COMPETITION_REVIEW)
    card['revision'] = {'base_version':report.get('version'), 'reviewed_at':at,
        'before':'基础版行业资料截止 '+(prior.get('cutoff') or _cutoff(report) or '未记录')+'。',
        'after':'补入截至 '+at+' 公开的同行、经营和产业链证据，保留各指标原始期间。',
        'reason':'公司财务、估值与研究结论保留各自原有时点。'}
    card['cutoff'] = at
    attach_competition(card, report)
    version = hashlib.sha256(json.dumps(card,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    from local_store import now
    output = copy.deepcopy(report)
    for field in ('record_kind','record_id'):
        output.pop(field,None)
    output.update(version=version, created_at=now(), industry_panorama=card)
    return output


def attach_competition(card, report):
    """Freeze the same dated observations into the reader, exports and source index."""
    from competition_analysis import build as competition_build
    stock = (report.get('snapshot') or {}).get('stock') or {}
    code = (report.get('company') or {}).get('code') or stock.get('code')
    if not code or not card['cutoff']:
        return card
    competition = competition_build(code, card['cutoff'], stock)
    card['competition'] = competition
    card['observation_ids'] = sorted(set(card.get('observation_ids', ())) | set(competition['observation_ids']))
    if competition['observation_ids']:
        row = next(r for r in card['rows'] if r['key'] == 'competition')
        row.update(summary=competition['summary'], status='已核对披露样本',
                   counter=competition['horizontal']['counter'], refs=[])
    card['review_available'] = code in COMPETITION_PILOTS and card['cutoff'] < COMPETITION_REVIEW
    return card


def markdown(card):
    lines=['## 行业全景图', '范围：'+str(card['scope'])+'。资料截止 '+(card['cutoff'] or '未记录')+'。',
           '导入 → 成长 → 成熟 → 收缩／转型。行业长期阶段：'+card['long_stage']+'。',
           '短期景气：'+card['short_cycle'], card['stage_basis'], card['counter'], card['valuation_effect']]
    if competition := card.get('competition'):
        from competition_analysis import markdown as competition_markdown
        lines.extend(competition_markdown(competition))
    for segment in card['segments']:
        lines.append('- '+segment['scope']+' · '+segment['stage']+' · '+segment['cycle'])
    if trends := card.get('trends'):
        for key,title in [('market','中国潮玩零售额 · 行业规模'),('peers','季度收入同比 · 企业观察')]:
            lines += ['### '+title, '| 期间 | 指标 | 数值 | 口径及性质 | 发布 | 原文 |',
                      '| --- | --- | --- | --- | --- | --- |']
            for r in trends[key]:
                value = str(r['value']) if r['value'] is not None else f"{r['low']} 至 {r['high']}"
                lines.append('| '+' | '.join((r['period'],r['name'],value+' '+r['unit'],
                    r['scope']+' · '+r['kind_label'],r['published_at'],'['+r['locator']+']('+r['source']+')'))+' |')
    for row in card['rows']:
        if row['key'] == 'competition' and competition:
            continue
        lines += ['### '+row['title'], row['status']+'。'+row['summary']]
        if row['counter']:
            lines.append('复核条件：'+row['counter'])
        for ref in row['refs']:
            lines.append('- ['+ref['label']+']('+ref['url']+') · '+ref['date']+' · '+ref['period'])
            if ref['extract']:
                lines.append('  证据：'+ref['extract'])
    for moat in card['moats']:
        lines.append('- '+moat['type']+' · '+moat['status']+'。'+moat['mechanism']+' 验证 '+moat['measure']+'。侵蚀信号 '+moat['erosion']+'。')
    if revision:=card['revision']:
        lines += ['### 数据补正记录', '基础版本 '+str(revision['base_version']), revision['before'], revision['after'], revision['reason']]
    return lines


def trend_specs(card):
    trends = card.get('trends') or {}
    market = []
    for series, kind, label in (
        ('toy_frost','historical_estimate','申请稿历史估算'),
        ('toy_frost','forecast','申请稿预测'),
        ('toy_cta','historical_estimate','中国玩协估算'),
        ('toy_kpmg','historical_estimate','毕马威历史值'),
        ('toy_kpmg','forecast','毕马威预测'),
    ):
        points = [{'year':int(r['period']), 'value':r['value']} for r in trends.get('market', [])
                  if r['series']==series and r['kind']==kind]
        if points:
            market.append({'label':label,'rows':points,'dashed':kind=='forecast'})
    if market:
        yield {'kind':'trend','title':'中国潮玩零售额','currency':'亿元人民币','series':market,
               'note':'按机构口径绘制。不跨缺年连线。实线历史估算，虚线预测。'}
    peers = []
    for series, label in [('pop_yoy','泡泡玛特集团'), ('top_yoy','TOP TOY 品牌')]:
        points = [{'year':int(r['period'][-1]), 'value':r['value'], 'low':r['low'], 'high':r['high']}
                  for r in trends.get('peers', []) if r['series']==series]
        if points:
            peers.append({'label':label,'rows':points,'dashed':False})
    if peers:
        yield {'kind':'trend','title':'2026 年季度收入同比','currency':'%','series':peers,
               'axis_labels':{n:f'Q{n}' for n in (1,2,3)},
               'note':'泡泡玛特为集团收入公告区间，TOP TOY 为品牌对外收入。'}
    competition = card.get('competition') or {}
    for chart in competition.get('charts', []):
        series = chart.get('series') or []
        periods = sorted({point['period'] for line in series for point in line['points']})
        if not periods:
            continue
        # These are discrete reporting periods. Plot individual observations and
        # ranges without interpolating between quarters, half-years or years.
        positions = {period: i for i, period in enumerate(periods)}
        tracks = []
        for line in series:
            points = [{'year':positions[p['period']], 'value':p.get('value'),
                       'low':p.get('low'), 'high':p.get('high')} for p in line['points']
                      if any(isinstance(p.get(k),(int,float)) for k in ('value','low','high'))]
            if points:
                tracks.append({'label':line['label'], 'rows':points,'dashed':False})
        if tracks:
            yield {'kind':'trend','title':chart['title'],'currency':chart['unit'],'series':tracks,
                   'axis_labels':{i:p for p,i in positions.items()}, 'discrete':True,
                   'note':chart['scope']+'。各期数值和原始披露见竞争格局正文。'}


def figure(card):
    """Compact eight-part visual for frozen reports. Evidence stays in text."""
    import io
    from PIL import Image, ImageDraw, ImageFont
    from report_fonts import FONT_PATH
    image=Image.new('RGB',(1200,425),'#f6f8fc')
    draw=ImageDraw.Draw(image)
    title=ImageFont.truetype(str(FONT_PATH),32)
    label=ImageFont.truetype(str(FONT_PATH),25)
    body=ImageFont.truetype(str(FONT_PATH),21)
    draw.text((30,22),'行业全景图 · '+card['long_stage'],font=title,fill='#283e62')
    draw.text((30,70),'短期景气 · '+card['short_cycle'],font=body,fill='#4c627d')
    for n,phase in enumerate(PHASES):
        left=30+288*n
        color='#e6def8' if phase in card['selected_phases'] else '#eaf0f9'
        draw.rounded_rectangle((left,113,left+274,179),radius=9,fill=color,outline='#ccd8e9')
        draw.text((left+137,146),phase,font=label,fill='#283e62',anchor='mm')
    for n,row in enumerate(card['rows']):
        left=30+288*(n%4)
        top=198+94*(n//4)
        draw.rounded_rectangle((left,top,left+274,top+80),radius=8,fill='white',outline='#ccd8e9')
        draw.text((left+12,top+10),row['title'],font=label,fill='#283e62')
        draw.text((left+12,top+46),row['status'],font=body,fill='#596c86')
    draw.text((30,390),'证据及覆盖范围见本节正文 · 资料截止 '+(card['cutoff'] or '未记录'),font=body,fill='#4c627d')
    output=io.BytesIO()
    image.save(output,format='PNG')
    return output.getvalue()
