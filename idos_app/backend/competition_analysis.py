"""Competition and bargaining evidence as it was public at a report's cutoff."""
import math
import re
from collections import defaultdict
from datetime import date


def _route(code, stock):
    ticker = str(code or '').upper().strip().split('.')[0]
    if ticker in ('300750', '03750', '3750'):
        return 'battery', '宁德时代电池系统及国内动力电池装车市场'
    if ticker in ('09992', '9992'):
        return 'brand', '泡泡玛特、TOP TOY 及其披露的品牌和集团业务'
    industry = str(stock.get('industry') or stock.get('sector') or '')
    text = (industry + ' ' + str(stock.get('name') or '')).casefold()
    if stock.get('is_financial') or any(token in text for token in ('银行', '保险', 'bank', 'insurance')):
        return 'financial', industry or '金融机构'
    if ticker in ('MSFT', '00700', '700') or any(word in text for word in ('软件', '互联网', 'software')):
        return 'software', industry or '软件与平台服务'
    return 'other', industry or '待界定细分业务及地域'


def _number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _series(rows, cutoff):
    result = defaultdict(dict)
    for r in sorted(rows, key=lambda x: str(x.get('available_at', ''))):
        if (not r.get('source') or not r.get('id') or not r.get('period') or
                not r.get('available_at') or r['available_at'] > cutoff or
                r.get('kind') not in ('reported', 'derived', 'historical_estimate')):
            continue
        if _number(r.get('value')) or (_number(r.get('low')) and _number(r.get('high')) and r['low'] <= r['high']):
            result[r['series']][r['period']] = r
    return result


def _pair(points, period):
    if not re.fullmatch(r'\d{4}(?:H[12]|FY|Q[1-4]|M\d{2}YTD)?', period):
        return ()
    old = points.get(str(int(period[:4]) - 1) + period[4:])
    new = points.get(period)
    if not old or not new or not all(_number(r.get('value')) for r in (old, new)):
        return ()
    if (old['scope'], old['unit']) != (new['scope'], new['unit']):
        return ()
    return old, new


def _ids(*rows):
    return list(dict.fromkeys(r['id'] for r in rows if r))


def _fmt(value):
    return f'{value:,.4f}'.rstrip('0').rstrip('.') if value else '0'


def _value(r):
    if r.get('value') is None:
        return f"{_fmt(r['low'])}% 至 {_fmt(r['high'])}%" if r['unit'] == '%' else f"{_fmt(r['low'])} 至 {_fmt(r['high'])} {r['unit']}"
    return _fmt(r['value']) + ('%' if r['unit'] == '%' else ' ' + r['unit'])


def _row(label, value, note, ids=()):
    return {'label': label, 'value': value, 'note': note, 'observation_ids': list(ids)}


def _metric(book, key, label, period=None):
    series = book.get(key, {})
    if not series:
        return None
    period = period or max(series, key=lambda p: (series[p]['available_at'], p))
    new = series.get(period)
    if not new:
        return None
    pair = _pair(series, period)
    value, ids = _value(new), _ids(new)
    note = f"{period} · {new['scope']}"
    if pair:
        old = pair[0]
        delta = new['value'] - old['value']
        unit = ' 个百分点' if new['unit'] == '%' else ' ' + new['unit']
        sign = '+' if delta > 0 else '−' if delta < 0 else ''
        note += f"；{old['period']} 为 {_value(old)}，同比变化 {sign}{_fmt(abs(delta))}{unit}"
        ids = _ids(*pair)
    return _row(label, value, note, ids)


def _panel(title, conclusion, watch, counter):
    return {'title': title, 'conclusion': conclusion, 'status': '待补同口径证据',
            'watch': watch, 'counter': counter, 'rows': []}


def _metrics(panel, book, specs):
    for key, label in specs:
        row = _metric(book, key, label)
        if row:
            panel['rows'].append(row)


def _common(book, keys, suffix=None):
    periods = set.intersection(*(set(book.get(k, {})) for k in keys))
    return sorted(p for p in periods if suffix is None or p.endswith(suffix))


def _chart(section, title, scope, book, keys, period_pattern=None):
    series, periods, units = [], set(), set()
    for key, label in keys:
        points = []
        for period, r in sorted(book.get(key, {}).items()):
            if period_pattern and not re.fullmatch(period_pattern, period):
                continue
            points.append({'period': period, 'value': r['value'], 'low': r.get('low'),
                           'high': r.get('high'), 'observation_ids': _ids(r)})
            periods.add(period)
            units.add(r['unit'])
        if points:
            series.append({'label': label, 'points': points})
    if not series or len(units) != 1:
        return None
    if all(re.fullmatch(r'\d{4}Q[1-4]', p) for p in periods):
        indices = [4 * int(p[:4]) + int(p[-1]) - 1 for p in periods]
        periods = {f'{i // 4}Q{i % 4 + 1}' for i in range(min(indices), max(indices) + 1)}
    return {'section': section, 'title': title, 'scope': scope, 'unit': units.pop(),
            'periods': sorted(periods), 'series': series}


STAGES = (
    ('供不应求', '交期延长、利用率上升、库存下降', '核对终端需求及成交价格', '订单取消或实际交期缩短'),
    ('产能激增', '有效产能增长快于销量且库存增加', '对照项目投产日期及价格', '新增项目推迟或需求增长消化新增供给'),
    ('产能出清', '永久关闭增加、行业有效产能收缩', '核对退出产线的复产能力', '临时检修结束或闲置产能重启'),
    ('格局改善', '退出后利用率和单位盈利回升、库存下降', '以随后一期供需和利润复核', '新产能集中投放或盈利回落'),
)


def _capacity_stage(book):
    """Use industry-level evidence only. A company expansion cannot change the industry stage."""
    keys = ('market_utilization', 'market_delivery_days', 'market_inventory', 'market_capacity',
            'market_sales', 'market_permanent_exit', 'market_unit_profit')
    available = sorted({p for k in keys for p in book.get(k, {})}, reverse=True)
    if not available:
        return '待定位', []
    p = available[0]
    pairs = {k: pair for k in keys if (pair := _pair(book.get(k, {}), p))}
    # One product and geography for all signals. If scopes disagree do not combine them.
    if len({a['scope'] for a, b in pairs.values()}) != 1:
        return '待定位', []
    def direction(key):
        if key not in pairs:
            return None
        a, b = pairs[key]
        return (b['value'] > a['value']) - (b['value'] < a['value'])
    def growth(key):
        if key not in pairs or pairs[key][0]['value'] <= 0:
            return None
        a, b = pairs[key]
        return b['value'] / a['value'] - 1
    candidates = []
    def match(stage, *signals):
        if all(direction(k) == sign for k, sign in signals):
            candidates.append((stage, [k for k, sign in signals]))
    match('供不应求', ('market_utilization', 1), ('market_delivery_days', 1), ('market_inventory', -1))
    cap, sell = growth('market_capacity'), growth('market_sales')
    if cap is not None and sell is not None and cap > max(sell, 0) and direction('market_inventory') == 1:
        candidates.append(('产能激增', ['market_capacity', 'market_sales', 'market_inventory']))
    match('产能出清', ('market_permanent_exit', 1), ('market_capacity', -1))
    if 'market_permanent_exit' in pairs and pairs['market_permanent_exit'][0]['value'] > 0:
        match('格局改善', ('market_utilization', 1), ('market_inventory', -1), ('market_unit_profit', 1))
        if candidates and candidates[-1][0] == '格局改善':
            candidates[-1][1].append('market_permanent_exit')
    if not candidates:
        return '待定位', []
    ids = _ids(*(row for stage, used in candidates for key in used for row in pairs[key]))
    return (candidates[0][0] + '候选' if len(candidates) == 1 else '信号分化'), ids


def _battery(book, h, c, v, charts):
    share = [('catl_share', '宁德时代装车份额'), ('catl_cr4', '前四家装车份额（CR4）')]
    peers = [('catl_peer_byd','比亚迪'), ('catl_peer_calb','中创新航'), ('catl_peer_gotion','国轩高科')]
    margin = [('catl_ev_margin', '动力电池毛利率'), ('catl_storage_margin', '储能电池毛利率')]
    _metrics(h, book, [*share, *peers, ('catl_market_installs', '国内装车总量'), ('catl_unit_gross', '每 Wh 毛利')])
    common = _common(book, [k for k, _ in share], 'H1')
    if common:
        p = common[-1]
        h['status'] = '已有装车量和份额披露'
        h['conclusion'] = f"{p} 国内动力电池装车市场，宁德时代占 {_value(book['catl_share'][p])}，前四家合计 {_value(book['catl_cr4'][p])}。"
        share_yoy, cr4_yoy = (_pair(book[key], p) for key, _ in share)
        if share_yoy and cr4_yoy:
            a, b = (pair[1]['value'] - pair[0]['value'] for pair in (share_yoy, cr4_yoy))
            h['conclusion'] += f'宁德时代份额同比{_direction(a)}，CR4 同比{_direction(b)}。'
    h['watch'] = '用同地区动力电池成交单价、单位毛利和竞品份额检验是否获得溢价。'
    h['counter'] = '国内装车份额与全球动力加储能业务的毛利覆盖范围不同；份额变动也可能来自让价。'
    _metrics(c, book, [('catl_utilization','电池系统产能利用率'), ('catl_capacity','报告期产能'), ('catl_output','实际产量'),
                       ('catl_in_construction','在建产能'), ('catl_sales','年度销量'), ('catl_inventory','期末实物库存'),
                       ('catl_capex','购建现金支出'), ('catl_net_capex','购建现金支出净额')])
    common = _common(book, ['catl_utilization', 'catl_in_construction'], 'H1')
    if common:
        p = common[-1]
        c['status'] = '公司产能可核对'
        c['conclusion'] = f"{p} 宁德时代电池系统利用率 {_value(book['catl_utilization'][p])}，期末在建 {_value(book['catl_in_construction'][p])}。在建项目的投产日期、量产进度决定供给释放速度。"
    c['watch'] = '跟踪在建项目投产、达产及退出日期，对照行业有效产能、终端销量和库存变化。'
    c['counter'] = '龙头逆势扩张可能替代同行供给。只有公司产量时，无法判断全行业已出现过剩。'
    chain = [('ganfeng_lithium_margin','上游样本 · 赣锋锂业锂产品'), *margin, ('byd_auto_margin','下游样本 · 比亚迪汽车相关业务')]
    terms = [('catl_dso','宁德时代收款天数'), ('catl_dpo','宁德时代付款天数'), ('catl_net_trade_pct','宁德时代净商业信用占收入比例')]
    _metrics(v, book, [*chain, *terms])
    same = _common(book, [k for k, _ in margin], 'H1')
    if same:
        p = same[-1]
        v['status'] = '已披露分部毛利'
        v['conclusion'] = f"{p} 动力电池毛利率 {_value(book['catl_ev_margin'][p])}，储能 {_value(book['catl_storage_margin'][p])}。上下游样本需分别核对产品、客户和地区。"
        if (upper := book.get('ganfeng_lithium_margin', {}).get(p)) and (lower := book.get('byd_auto_margin', {}).get(p)):
            v['conclusion'] += f"上游样本赣锋锂产品毛利率 {_value(upper)}，下游样本比亚迪汽车及相关业务 {_value(lower)}。"
    v['watch'] = '议价意愿看电池在整车成本中的比重和车企利润。议价能力看替代电芯认证时间、供应商集中度及锂价联动调价条款。'
    v['counter'] = '原料成本、会计分类和产品组合都能改变分部毛利。实际调价和按约回款才能进一步确认利润转移。'
    charts.extend([
        _chart('horizontal','国内动力电池装车份额','国内装车量排名口径，各年上半年',book,[*share,*peers],r'\d{4}H1'),
        _chart('horizontal','单位电池销售毛利','全球动力和储能合计；年度、每 Wh 毛利，含产品结构影响',book,[('catl_unit_gross','每 Wh 毛利')],r'\d{4}(?:FY)?'),
        _chart('capacity','产能与实际产量','宁德时代电池系统；各年上半年期间量',book,[('catl_capacity','产能'),('catl_output','产量')],r'\d{4}H1'),
        _chart('capacity','在建产能','期末项目规模；未计入已投产产能',book,[('catl_in_construction','在建')],r'\d{4}H1'),
        _chart('capacity','销量与库存','电池系统年度销量和年末库存；流量与存量分别读取',book,[('catl_sales','年度销量'),('catl_inventory','年末库存')],r'\d{4}(?:FY)?'),
        _chart('vertical','产业链分部毛利率','各环节代表公司独立口径；各线分别比较同比变动',book,chain,r'\d{4}H1'),
        _chart('vertical','收付款天数','宁德时代合并口径，见原始输入与分母',book,terms[:2],r'\d{4}H1')])


def _brand(book, h, c, v, charts):
    sample = [('pop_yoy','泡泡玛特集团'), ('top_yoy','TOP TOY 品牌')]
    terms = [('pop_inventory_days','存货周转天数'), ('pop_dso','收款天数'), ('pop_dpo','付款天数'), ('pop_cash_cycle','现金转换周期')]
    _metrics(h, book, sample)
    common = _common(book, [k for k, _ in sample])
    if common:
        p = common[-1]
        h['status'] = '两家披露样本'
        h['conclusion'] = f"{p} 收入同比，泡泡玛特集团 {_value(book['pop_yoy'][p])}，TOP TOY 品牌 {_value(book['top_yoy'][p])}。行业集中度仍缺同市场分母及完整头部排名。"
    h['watch'] = '核对同地区同价带的零售额、品牌成交折扣和终端销量，以区分份额迁移和市场收缩。'
    h['counter'] = '集团和品牌收入混合了开店、渠道、地区及产品结构效应，无法直接得到市占率。'
    c['status'] = '品牌渠道指标适用'
    c['conclusion'] = '品牌零售优先追踪终端动销、折扣和库存。缺代工厂有效产能与永久退出记录，制造端阶段待核验。'
    c['watch'] = '对照同店销量、渠道库存及折扣，区分备货、渠道积压和真实需求。'
    c['counter'] = '爆款切换、新店铺货或新市场备货都可能先推高存货。'
    _metrics(c, book, terms[:1])
    _metrics(v, book, [('pop_margin','集团毛利率'), *terms[1:]])
    if v['rows']:
        v['status'] = '集团财务样本'
        v['conclusion'] = '集团毛利及回款反映品牌端的经营结果。代工、IP 授权及零售渠道各自的盈利仍待补证。'
        periods = _common(book, ['pop_inventory_days','pop_cash_cycle'], 'H1')
        if periods and (pair := _pair(book['pop_inventory_days'], periods[-1])):
            earlier, latest = pair
            v['conclusion'] = (f"{latest['period']} 泡泡玛特集团库存周转 {_value(latest)}，上年同期 {_value(earlier)}。"
                               f"现金转换周期近似 {_value(book['pop_cash_cycle'][latest['period']])}。"
                               '代工、IP 授权和各渠道利润仍待单独核验。')
    v['watch'] = '议价意愿看授权费及采购额占比。议价能力看热门 IP 授权续约、代工商可替代性和渠道账期。'
    v['counter'] = '直营比例或品类组合变化可改变集团毛利；若付款延迟源自逾期，账期拉长反映流动性压力。'
    charts.extend([_chart('horizontal','两家样本收入同比','全球集团与品牌各自披露；空缺季度保留',book,sample),
                   _chart('capacity','库存周转天数','泡泡玛特集团，各年上半年',book,terms[:1],r'\d{4}H1'),
                   _chart('vertical','收付款与现金转换周期','泡泡玛特集团，各年上半年',book,terms[1:],r'\d{4}H1')])


def _direction(delta):
    return ('上升 ' if delta > 0 else '下降 ') + _fmt(abs(delta)) + ' 个百分点' if delta else '持平'


def _battery_summary(book):
    keys = ['catl_utilization', 'catl_ev_margin', 'catl_storage_margin']
    for period in reversed(_common(book, keys, 'H1')):
        pairs = [_pair(book[key], period) for key in keys]
        if all(pairs):
            changes = [_direction(b['value'] - a['value']) for a, b in pairs]
            return (f'{period} 公司电池系统利用率同比{changes[0]}；'
                    f'动力电池毛利率同比{changes[1]}，储能同比{changes[2]}。'
                    '需要用分产品成交价、单位成本和销量解释盈利变化。')
    return ''


def _bridge(route, book):
    if route == 'financial':
        return {'applicable': False, 'scope': '银行、保险的负债直接参与经营，仓储产能与工业 FCFF 缺乏可比性。',
                'drivers': []}
    if route == 'battery':
        mappings = [('售价','测算电池售价变化对收入和单位盈利的影响。','catl_unit_gross'),
                    ('销量','用可交付订单和达产进度约束销量。','catl_sales'),
                    ('经营利润率','分产品毛利先扣除经营费用，再形成 EBIT 情景。','catl_ev_margin'),
                    ('资本开支','结合在建项目区分维护与扩张，按付款、投产时点分期。','catl_net_capex'),
                    ('营运资金','以存货、回款及付款周期检验扩张占用的现金。','catl_dso')]
    elif route == 'brand':
        mappings = [('售价','分别测试折扣和品类组合变化。','pop_margin'),
                    ('销量','将同店动销与新增渠道拆开。','pop_yoy'),
                    ('经营利润率','用渠道毛利和经营费用估算折扣后 EBIT。','pop_margin'),
                    ('资本开支','用开店批次、装修投入测试回收期。',''),
                    ('营运资金','用库存周转与回款天数测算备货、促销及回款影响。','pop_inventory_days')]
    else:
        mappings = [('售价','取得同产品净成交价、折扣或续约价格。',''), ('销量','核对终端销量或付费单位数。',''),
                    ('经营利润率','核对分部成本和费用，分解经营杠杆。',''), ('资本开支','核对投入承诺、付款进度与项目回收。',''),
                    ('营运资金','以可比期间采购、回款与存货周转推导。','')]
    drivers = []
    for label, impact, key in mappings:
        row = _metric(book, key, label) if key else None
        if row:
            evidence = book[key][max(book[key], key=lambda p: (book[key][p]['available_at'], p))]['name']
            evidence += ' ' + row['value'] + '，' + row['note']
        else:
            evidence = '待补可比经营披露'
        drivers.append({'label': label, 'impact': impact, 'evidence': evidence,
                        'observation_ids': row['observation_ids'] if row else []})
    return {'applicable': True, 'scope': '情景依据。售价、销量影响收入，经营利润率影响税后经营利润，资本开支与营运资金影响自由现金流。情景假设须与公司财务期间、单位和币种对齐。', 'drivers': drivers}


def build(code, cutoff, stock=None):
    from competition_evidence import observations, project_events
    at = date.fromisoformat(str(cutoff)).isoformat()
    route, scope = _route(code, stock or {})
    evidence_code = {'battery': '300750', 'brand': '09992'}.get(route, code)
    book = _series(observations(evidence_code, at), at)
    h = _panel('同行份额与盈利', '缺少同一产品、地区和期间的头部公司份额。',
               '先界定相关市场，收集销量或销售额分母及头部公司排名。',
               'CR4 上升期间，龙头也可能主动降价或承担更高成本。')
    c = _panel('供给、需求与库存', '行业供需阶段待定位。',
               '依次核对项目公告、在建、投产、稳定达产，以及同业退出。',
               '临时检修、季节性备货或需求波动都可能短暂改变利用率。')
    v = _panel('产业链利润与账期', '缺少可比环节的分部盈利及交易条款。',
               '核对投入品在下游的成本占比、替代供应商、合同调价、交货周期和实际收付款。',
               '逾期和供应链融资也会延长应付款天数，需与合同账期及经营现金流交叉检验。')
    charts = []
    if route == 'battery':
        _battery(book, h, c, v, charts)
    elif route == 'brand':
        _brand(book, h, c, v, charts)
    elif route == 'financial':
        c.update(status='采用金融业指标', conclusion='根据存贷款定价、资产质量、资本充足率或保险承保与投资收益判断经营环境。')
        v['watch'] = '银行区分资金来源和资产收益，保险区分保险服务结果与投资结果。'
    elif route == 'software':
        c.update(status='需按业务拆分', conclusion='订阅业务核对续约和净留存，云基础设施另行核对服务器交付、数据中心投产、电力和客户用量。')
        v['watch'] = '分别核对算力采购承诺、云服务价格、渠道分成及预付订阅款。'
    stage, stage_ids = _capacity_stage(book)
    c['stage'] = stage if route not in ('brand','financial') else '制造端待核验' if route == 'brand' else '不适用'
    if stage_ids:
        c['rows'].append(_row('行业产能周期',stage,'同产品和地区的多项行业指标交叉判断，需下一期验证。',stage_ids))
    c['framework'] = [dict(zip(('stage','signal','confirm','counter'), fields)) for fields in STAGES] if route not in ('brand','financial','software') else []
    c['lifecycle_basis'] = '长期生命周期依据多年渗透率和替代需求；短期产能阶段依据实际供给、需求和盈利。同一行业可同时处于长期成长与短期过剩。'
    if route == 'battery':
        c['projects'] = project_events(at)
        c['rows'].append(_row('资本开支核验','按项目核对','现金购建支出含维护、扩张及部分无形资产；资产净增和折旧另受处置、并购与汇率影响。'))
    if route in ('battery','brand') and book:
        v['rows'].append(_row('议价与流动性','合同条款待核验','需排查逾期、供应链融资及经营现金流。分部毛利率可比较各自变化，合计数无法代表全链利润分成。'))
    summary = (_battery_summary(book) if route == 'battery' else '') or h['conclusion']
    sources = sorted((r for periods in book.values() for r in periods.values()), key=lambda r: (r['series'],r['period']))
    headline = [{'question':'同行里谁拿份额？', 'answer':h['conclusion']},
                {'question':'利润留在哪个环节？','answer':v['conclusion']},
                {'question':'下一期核对什么？','answer':c['watch']}]
    return {'schema_version':'competition/1','as_of':at,'code':str(code),'scope':scope,
            'summary':summary,'headline':headline,'horizontal':h,'capacity':c,'vertical':v,
            'valuation':_bridge(route,book),'charts':[ch for ch in charts if ch],
            'sources':sources,'observation_ids':_ids(*sources)}


def markdown(card):
    lines = ['### 竞争格局与产业链利润', f"{card['scope']} · 截止 {card['as_of']}", card['summary']]
    by_id = {r['id']:r for r in card.get('sources', [])}
    for key in ('horizontal','capacity','vertical'):
        panel = card[key]
        lines.extend(['#### '+panel['title'], panel['status']+'。'+panel['conclusion']])
        if key == 'capacity':
            lines.extend(['产能周期：'+panel['stage'], panel['lifecycle_basis']])
        for row in panel['rows']:
            refs = []
            for rid in row['observation_ids']:
                if r := by_id.get(rid):
                    refs.append(f"[{r['period']} · {r['locator']}]({r['source']})")
            lines.append('- '+row['label']+'：'+row['value']+'。'+row['note']+' '+'、'.join(dict.fromkeys(refs)))
        for event in panel.get('projects', []):
            lines.append('- '+event['date']+' '+event['status']+' · '+event['title']+'。'+event['note']+' [公司公告]('+event['source']+')')
        lines.extend(['下期核对：'+panel['watch'], '反证：'+panel['counter']])
    lines.extend(['#### 估值传导', card['valuation']['scope']])
    for d in card['valuation']['drivers']:
        refs = [f"[{by_id[rid]['period']} · 原文]({by_id[rid]['source']})"
                for rid in d['observation_ids'] if rid in by_id]
        lines.append('- '+d['label']+'。'+d['impact']+' '+d['evidence']+' '+'、'.join(dict.fromkeys(refs)))
    return lines

