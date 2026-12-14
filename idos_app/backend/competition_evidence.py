"""Source-located pilot observations for horizontal and vertical competition."""
from research_data import _point


CATL_25H = 'https://www.catl.com/uploads/1/file/public/202507/20250730224404_1re4ofju1s.pdf'
CATL_26H = 'https://static.cninfo.com.cn/finalpage/2026-07-25/1225441586.PDF'
CATL_24 = 'https://static.cninfo.com.cn/finalpage/2025-03-15/1222806982.PDF'
CATL_25 = 'https://static.cninfo.com.cn/finalpage/2026-03-09/1225002666.PDF'
POP_25 = 'https://www1.hkexnews.hk/listedco/listconews/sehk/2025/0819/2025081900626.pdf'
POP_26 = 'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0820/2026082000353.pdf'
GANFENG = 'https://static.cninfo.com.cn/finalpage/2026-08-29/1225528829.PDF'
BYD = 'https://static.cninfo.com.cn/finalpage/2026-08-28/1225532750.PDF'
MARKET = '中国国内动力电池装车量'
BATTERY = '宁德时代电池系统，全球业务'
GROUP = '宁德时代合并报表'
POP_SCOPE = '泡泡玛特集团，全球业务'
CATL = '宁德时代'
ALLIANCE = '中国汽车动力电池产业创新联盟'


def _record(key, name, period, value, unit, scope, issuer, published, source, page, basis, formula=None):
    locator = ('PDF 第'+str(page)+'页 · ' if isinstance(page, int) else '') + name
    if isinstance(page, int):
        source += '#page='+str(page)
    elif page:
        locator = page
    return _point(key, name, period, value, unit, scope, 'derived' if formula else 'reported',
                  issuer, published, source, locator, basis, formula=formula,
                  keywords=('09992 泡泡玛特 竞争格局' if key.startswith('pop_') else
                            '300750 03750 宁德时代 动力电池 竞争格局'))


def _battery():
    for period, source, stamp, values in (
        ('2025H1', CATL_25H, '2025-07-31', (345,310,235,89.86,22.41,25.52)),
        ('2026H1', CATL_26H, '2026-07-25', (525,498,764,94.86,20.63,23.96)),
    ):
        fields = (
            ('capacity','电池系统报告期产能','GWh',BATTERY,17,'报告期产能。'),
            ('output','电池系统报告期实际产量','GWh',BATTERY,17,'报告期实际产量。'),
            ('in_construction','电池系统期末在建产能','GWh',BATTERY,17,'在建项目规模。'),
            ('utilization','电池系统产能利用率','%',BATTERY,17,'沿用报告披露的有效产能口径。'),
            ('ev_margin','动力电池系统分产品毛利率','%','宁德时代全球动力电池系统',16,'按公司分产品收入及营业成本计算的毛利率。'),
            ('storage_margin','储能电池系统分产品毛利率','%','宁德时代全球储能电池系统',16,'按公司分产品收入及营业成本计算的毛利率。'),
        )
        for (key, name, unit, scope, page, basis), value in zip(fields, values):
            yield _record('catl_'+key,name,period,value,unit,scope,CATL,stamp,source,page,basis)

    for period, sales, inventory, parts, source, stamp, gross_page, sales_page, stock_page in (
        ('2024FY',475,106,(253_041_337,192_461_282,57_290_460,41_914_003),CATL_24,'2025-03-15',20,21,21),
        ('2025FY',661,186,(316_506_369,241_064_397,62_439_820,45_763_689),CATL_25,'2026-03-10',25,26,27),
    ):
        for key, name, value, page in (
            ('sales','电池系统销售量',sales,sales_page),
            ('inventory','电池系统期末库存量',inventory,stock_page),
        ):
            yield _record('catl_'+key,name,period,value,'GWh',BATTERY,CATL,stamp,source,page,
                          '管理层讨论与分析 · 实物销售、生产与库存表。')
        a,b,c,d = parts
        yield _record('catl_unit_gross','电池系统每 Wh 毛利近似',period,round((a-b+c-d)/sales/1e6,5),
                      '元/Wh',BATTERY,CATL,stamp,source,gross_page,
                      '两类电池系统分部毛利合计除以电池系统披露销量。包含动力、储能及地区组合变化。另见实物销量表。',
                      f'({a:,} − {b:,} + {c:,} − {d:,}) 千元 ÷ {sales} GWh ÷ 1,000,000')

    for period, stamp, ranking, totals, quotas in (
        ('2025H1','2025-07-10','https://file.jgvogel.cn/125/upload/resources/file/610289.pdf',299.6,
         (('宁德时代',43.05),('比亚迪',23.55),('中创新航',6.52),('国轩高科',5.18))),
        ('2026H1','2026-07-16','https://cdn.itdcw.com/uploads/image/20260716/1784182550846089.jpg',335.6,
         (('宁德时代',46.04),('比亚迪',17.14),('国轩高科',6.19),('中创新航',6.18))),
    ):
        note = '联盟排名表发布的装车量占比。沿用榜单分母和统计范围。'
        page = '各年 6 月联盟月度信息 · 1–6 月国内动力电池企业装车量排名'
        yield _record('catl_share','宁德时代国内动力电池装车份额',period,quotas[0][1],'%',MARKET,
                      ALLIANCE,stamp,ranking,page,note)
        yield _record('catl_cr4','国内动力电池装车份额 CR4',period,round(sum(v for _,v in quotas),2),'%',MARKET,
                      ALLIANCE,stamp,ranking,page,note,
                      ' + '.join(f'{name} {val:.2f}%' for name,val in quotas))
        for key, name in (('byd','比亚迪'),('calb','中创新航'),('gotion','国轩高科')):
            yield _record('catl_peer_'+key,name+'国内动力电池装车份额',period,dict(quotas)[name],'%',MARKET,
                          ALLIANCE,stamp,ranking,page,note)
        total_source = ranking if period == '2025H1' else 'https://static.cninfo.com.cn/finalpage/2026-08-06/1225462263.PDF'
        total_notice = stamp if period == '2025H1' else '2026-08-06'
        yield _record('catl_market_installs','国内动力电池装车总量',period,totals,'GWh',MARKET,ALLIANCE,
                      total_notice,total_source,'报告正文 · 上半年国内动力电池累计装车量',
                      '以联盟发布的行业汇总为准。排名表统计口径可能有排除项，榜单份额沿用榜单原值。')

    for period, rev, cogs, ar, ap, prepay, contract_a, contract_l, capex, disposals, source, stamp, page in (
        ('2025H1',178_886_253,134_123_603,(64_135_510,63_800_375),(130_977_408,133_420_147),
            9_752_799,346_467,36_641_662,20_212_919,51_763,CATL_25H,'2025-07-31',63),
        ('2026H1',276_916_580,210_654_890,(76_403_264,88_417_984),(160_328_962,202_508_781),
         22_793_180,338_742,36_482_664,25_072_772,187_534,CATL_26H,'2026-07-25',72),
    ):
        for key, label, balance, total, balance_page in (
            ('dso','应收账款周转天数近似',ar,rev,page),
            ('dpo','应付账款周转天数近似',ap,cogs,page+1),
        ):
            yield _record('catl_'+key,label,period,round(sum(balance)/2/total*181,2),'天',GROUP,CATL,stamp,source,balance_page,
                          '以期初、期末账款均值估算。账面周转天数，实际合同账期待核对。',
                          f'({balance[0]:,} + {balance[1]:,}) ÷ 2 ÷ {total:,} × 181 天')
        net = ap[-1]+contract_l-ar[-1]-prepay-contract_a
        yield _record('catl_net_trade_pct','期末净商业信用余额占同期收入',period,round(net/rev*100,2),'%',GROUP,CATL,
                      stamp,source,page,'合并表期末余额；贸易票据和应收款项融资单列，预收款与合同负债避免重复。',
                      f'({ap[-1]:,} + {contract_l:,} − {ar[-1]:,} − {prepay:,} − {contract_a:,}) ÷ {rev:,} × 100')
        for key, label, numerator, formula in (
            ('capex','购建长期资产现金支出',capex,None),
            ('net_capex','净购建长期资产现金支出',capex-disposals,f'({capex:,} − {disposals:,}) 千元 ÷ 100,000'),
        ):
            yield _record('catl_'+key,label,period,round(numerator/100000,4),'亿元人民币',GROUP,CATL,stamp,source,
                          72 if period=='2025H1' else 81,'合并现金流量表。涵盖维护、扩产与部分无形资产。',
                          formula or f'{capex:,} 千元 ÷ 100,000')

    for key, name, issuer, source, stamp, latest, delta, scope in (
        ('ganfeng_lithium_margin','赣锋锂系列产品毛利率','赣锋锂业',GANFENG,'2026-08-29',42.44,34.08,'赣锋锂业锂系列产品'),
        ('byd_auto_margin','比亚迪汽车及相关产品毛利率','比亚迪',BYD,'2026-08-28',22.33,1.98,'比亚迪汽车、汽车相关产品及其他产品'),
    ):
        for period, value, formula in (('2025H1',round(latest-delta,2),f'{latest}% − {delta} 个百分点'),
                                       ('2026H1',latest,None)):
            yield _record(key,name,period,value,'%',scope,issuer,stamp,source,27 if issuer=='比亚迪' else None,
                          '管理层讨论与分析 · 分产品经营数据。产业链代表样本，使用各公司自身分产品范围。',formula)


def _brand():
    for period, stamp, source, page, numbers in (
        ('2025H1','2025-08-19',POP_25,32,(83,10,73,70.3)),
        ('2026H1','2026-08-20',POP_26,35,(201,8,48,69.7)),
    ):
        inventory, receivable, payable, margin = numbers
        for key,name,value in (
            ('inventory_days','存货周转天数',inventory),('dso','应收贸易款周转天数',receivable),
            ('dpo','应付贸易款周转天数',payable),
        ):
            yield _record('pop_'+key,'泡泡玛特'+name,period,value,'天',POP_SCOPE,'泡泡玛特',stamp,source,page,
                          '集团披露的周转数据。库存、应收和应付各按公司披露口径。')
        yield _record('pop_cash_cycle','泡泡玛特现金转换周期近似',period,inventory+receivable-payable,'天',POP_SCOPE,
                      '泡泡玛特',stamp,source,page,'基于公司披露周转天数，部分账款及付款方式可能另列。',
                      f'{inventory} + {receivable} − {payable}')
        yield _record('pop_margin','泡泡玛特集团毛利率',period,margin,'%',POP_SCOPE,'泡泡玛特',
                      '2026-08-20',POP_26,32,'两期可比，沿用 2026 年中期业绩公告毛利讨论。')


def seed():
    return [*_battery(), *_brand()]


def project_events(cutoff):
    events = (
        ('2022-08-12','已公告','匈牙利德布勒森工厂','全项目规划 100 GWh。',
         'https://www.catl.com/news/6487.html'),
        ('2026-05-12','开始组装','德布勒森模组生产线','披露模组线年产能 5 GWh，按模组环节跟踪。',
         'https://www.catl.com/en/hungarynews/6810.html?lang=hu&type=1'),
        ('2026-07-25','建设中','匈牙利电芯厂及其他生产基地','公司半年报列示匈牙利、印尼和西班牙等建设项目。',
         CATL_26H+'#page=13'),
        ('2026-09-22','试运行','德布勒森新电芯厂房','试运行进度已披露，商业量产和稳定达产时间待跟踪。',
         'https://www.catl.com/en/news/7000.html'),
    )
    return [dict(zip(('date','status','title','note','source'), event)) for event in events if event[0] <= cutoff]


def observations(code, cutoff):
    from research_data import search
    if code == '300750':
        return search('300750 竞争格局', as_of=cutoff)
    if code == '09992':
        return [row for row in search(as_of=cutoff) if row['series'] in ('pop_yoy','top_yoy') or
                (row['series'].startswith('pop_') and '竞争格局' in row['keywords'])]
    return []
