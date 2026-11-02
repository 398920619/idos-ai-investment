"""Manually selected research topics and exact source windows; no AI or math."""
from pathlib import Path
import sys,json,re
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
import report_center,document_library
r=report_center.selected('09992','500f0df472c6c57324bd659206fcda5e4ac113480f800b14c0ec95437a66f85b')
annual='0900d931d40b535a81173fa4fa97c2b7e6509a438934039093c470f4f5cc58c1'
ms='f99a2642a1c0f61779550b7a5ee67908d82cde2cb3d98d33fd6b6acf0fa73e81'
dbs='e12660fedac613e1f8f3b771e5c03c1f42280816f9beb635c1e411852e64eef3'
ph='38c0720aa8843c04f0b5aef0e21da76a2d51ea9f97d16c1ce1e9dbc9d1860078'
rows=[]
def add(key,section,claim,page,start,mechanism,alternative,watch,*,digest=annual,length=230,period='2025财年实际；比较年度按原表列示',kind='disclosure'):
 archive=document_library.load(digest);text=archive['pages'][page-1]['text'];match=re.search(re.escape(start).replace(r'\ ',r'\s+'),text);assert match is not None,(key,start);position=match.start();quote=text[position:position+length].strip();ends=[m.end() for m in re.finditer(r'。|[.!?](?=\s|$)',quote)];quote=quote[:ends[-1]] if ends and ends[-1]>=15 else quote[:quote.rfind('\n')] if '\n' in quote and quote.rfind('\n')>=15 else quote
 rows.append(dict(key=key,section=section,claim=claim,document_hash=digest,page=page,printed_page=page-1 if digest==annual else None,quote=quote,observation_period=period,kind=kind,mechanism=mechanism,alternative=alternative,watch=watch,falsifier='当后续同口径披露与该观察不一致、来源被重述或经营范围发生变化时，重新核对该判断。'))
add('growth-profit','一页研究结论','公司收入、毛利与经营利润在年报中有多年并列表，研究主线应同时核对增长及其利润兑现，不能只以收入增长判断可持续性。',7,'Revenue 收入','从同一公司、同一报表的多年收入与利润对照建立经营起点；不能由历史增速外推未来增长。','待验证解释：短期爆款、基数与产品结构可能放大增速，并非稳定的长期增长。','后续同期间收入、毛利、经营利润及现金流。',length=370)
add('ip-concentration','一页研究结论','头部IP在收入中占有重要份额，增长持续性需要同时观察头部IP热度与其他IP的收入贡献。',28,'Artist IPs 藝術家IP','按IP收入表区分公司整体增长与单一IP贡献；份额可揭示依赖，但不能证明需求将下降。','待验证解释：其他IP和跨品类延展可能降低头部IP回落的影响。','THE MONSTERS与其他IP的同口径收入、占比与产品表现。',length=350)
add('model-chain','商业模式与价值链','公司把IP孵化运营、潮玩零售、乐园体验及数字娱乐纳入同一平台；各业务的投入、收入归属与回报仍须分别验证。',46,'IP 是我們業務','IP可通过商品、渠道及体验业务变现；业务连接关系是公司披露，不自动等于协同收益已经实现。','待验证解释：新业务可能增加投入，却未必形成可量化的交叉销售或回报。','各业务收入、投入、授权合同、关联结算与可归因的客户转化。',length=160)
add('region-mix','产品、地区、渠道与经营驱动','年报按中国、亚太、美洲及欧洲其他地区拆分收入；中国口径含港澳台，不能直接当作中国内地数据。',20,'The PRC 中國','地区增长影响收入组合、履约和汇兑风险；需匹配相同地区范围，不能把美洲等同美国。','待验证解释：地区增长可能同时包含新店、线上放量和价格变化，不能直接归为同店需求。','分地区收入、销售渠道、当地门店经营期和汇率影响。',length=320)
add('channels','产品、地区、渠道与经营驱动','中国业务的线下、线上和批发渠道均有独立收入披露，研究应区分零售店、机器人商店与各线上平台的驱动。',21,'Offline channels 線下渠道','渠道结构会影响费用、存货与现金回收；收入增速本身不能证明获客成本或单位利润改善。','待验证解释：线上增长可能包含渠道迁移、补货和营销，未必全部是新增终端需求。','按渠道收入、平台费用、净收入口径及同店和新增网点贡献。',length=480)
add('store-base','产品、地区、渠道与经营驱动','门店期末数量与全年渠道收入需要分别阅读，缺少门店加权营业期时不能直接推算单店UE。',22,'Total 合計','期末门店是存量时点，收入覆盖全年；两个指标直接相除不能代表成熟店或同店经济性。','待验证解释：门店开闭时间、地区组合与升级店占比可能改变表观店均值。','加权营业月数、同店口径、成熟店与新店的收入和现金成本。',length=135)
add('member-definition','产品、地区、渠道与经营驱动','年报披露中国内地注册会员、会员销售占比与会员复购指标，但注册会员不等于活跃付费客户，也不等于全球客群。',18,'截至 2025','客户规模与重复购买应按地域、活跃定义和观察窗口拆分，不能由注册总量推导LTV或CAC。','待验证解释：注册增长、活动和供给节奏可能影响重复购买；尚无客户批次留存与获客成本。','会员指标脚注、付费活跃数、同批次留存、复购窗口及获客成本。',length=220)
# Retain the footnote as a separate, continuous source window rather than stitching quotes.
add('member-footnote','商业模式与价值链','会员复购率有特定年度内购买次数定义，不能自动当作跨年留存率或长期复购概率。',18,'2 2025 年','按年报脚注解释年度指标；复购与留存的分母、窗口和客户集合不能混用。','待验证解释：同一年度内重复交易不证明下一年度仍继续购买。','年度脚注、分母口径与客户批次留存。',length=45)
add('product-mix','产品、地区、渠道与经营驱动','毛绒、手办、MEGA及衍生品在年报中分开列示，当前增长质量需要核对品类集中与IP集中是否叠加。',29,'Plush toys 毛絨','按品类表观察结构变化；品类与IP是交叉维度，不能把两套收入相加。','待验证解释：新品周期和供给能力可能改变结构，不能把一种产品的高增长外推到全品类。','同IP跨品类收入、新品总数、补货和退货，以及各品类毛利。',length=280)
add('leadership-scope','管理层与公司治理','年报列明董事长兼行政总裁的战略管理职责；职责和履历只是治理背景，不足以证明资本配置能力。',39,'王寧先生','先厘清谁负责决策，再用具体投入、过程与结果作归因。','待验证解释：公司业绩可能主要受IP热度或行业景气影响，而非某一管理者的贡献。','具体决策时间、投入、回报及承诺兑现。',length=95)
add('dividend-conditions','管理层与公司治理','年报中的末期股息属于带股东批准条件的分派安排，不能把当时拟派事项直接当作已经派付。',47,'董事會已決定宣派','分红需区分董事会建议、股东批准、登记与实际派付节点；不据拟派股息反推持续派息能力。','待验证解释：资金需求与后续经营情况可能改变未来分配政策。','股东大会结果、实际派付公告、现金投入和可分配利润。',length=220)
add('gross-margin-drivers','财务质量与资本配置','公司把毛利率变化与海外销售组合和采购供应链安排联系起来；这是管理层解释，仍需分部和成本数据验证贡献。',30,'本公司的毛利由','区分收入组合和成本控制的影响；不能将总体毛利率直接归因为品牌定价权。','待验证解释：产品结构、渠道组合或阶段性采购条件也可能推动毛利率变化。','按地区和品类毛利、采购价格、供应商集中度及库存。',length=255)
add('expense-classification','财务质量与资本配置','经销及销售开支中的物流费用与财报附注按性质列示的物流费用须区分，不能混合费用范围，也不能自动全部归为固定成本。',30,'－ 運輸及物流開支','费用归属、现金与权责发生制、固定和可变性质须分别确认；按性质与按功能披露不能重复求和。','待验证解释：不同列报范围和费用分配会造成数值差异，并不自动说明数据错误或成本刚性。','费用附注明细、分配口径、合同和销量变动下的成本行为。',length=220)
add('audited-income','财务质量与资本配置','合并损益表分别列示毛利、销售及行政开支和经营利润，应沿同一合并口径核对利润形成过程。',219,'Revenue 收益','损益表项目不能与未经对齐的分部、调整后利润或现金流混用。','待验证解释：损益改善不代表现金同步到账，亦不说明新增投入的回报。','合并损益、非经常性项目与利润到现金的桥接。',length=550)
add('cash-tax-investment','财务质量与资本配置','现金流量表把经营所得现金、利息和所得税，与购建固定及无形资产分别列示；现金质量需逐项桥接。',226,'Cash flows from operating activities','经营现金流与利润口径不同；购建支出和金融资产流动不应混作同一种再投资，也不能直接当作FCFF。','待验证解释：税款、营运资金和支付时点可能改变现金实现，需结合附注核对。','现金税、营运资金、维护和扩张投入、投资资产及租赁付款。',length=650)
add('historical-expansion','商业模式与价值链','民生的历史深度报告讨论了从展会批发、快闪试水到零售店的海外渠道演进，可作为历史路径研究，不能当作当前所有地区的经营状态。',1,'出海策略','这属于机构对历史扩张过程的分析；不同模式对投入、控制力和现金回收的影响须结合当期合同验证。','待验证解释：历史市场进入方式可能不再适用于新地区，渠道扩张也可能提高成本。','各市场当期经营模式、直营或加盟归属、开店投入及退出成本。',digest=ms,length=210,period='2023实际与2024年8月报告时点；报告内未来预测非实现值',kind='opinion')
add('historical-sector-view','市场预期与研究分歧','星展的历史行业报告把泡泡玛特放在消费子行业分化背景下讨论；行业观点不能替代本公司的实际经营结果。',1,'Divergent performance.','保留机构当时的行业判断与观察窗口；不能把行业报告中同行的业绩转记到本公司。','待验证解释：公司特殊IP周期可能与行业整体需求不同。','报告发布后的公司实际经营与当时预测分别复盘。',digest=dbs,length=360,period='2025年上半年观察与下半年展望；历史机构观点',kind='opinion')
add('broker-concentration','失败路径与反对证据','辉立在公司研究中同时讨论高毛利与头部IP集中风险；机构的风险判断需要与后续实际经营对照。',1,'In terms of IP structure','利润率与集中度应同时分析；机构对风险传导的判断不等于风险已发生。','待验证解释：新IP与品类扩展可能缓解依赖；需后续数据，不能仅凭报告结论确认。','各IP收入、毛利率、费用弹性与后续经营披露。',digest=ph,length=390,period='2025实际经营与2026年5月机构观点；非当前共识',kind='opinion')
quarter_meta=json.loads((Path(__file__).resolve().parent/'new-quarter-source.json').read_text())
quarter=quarter_meta['expected_sha256']
add('quarter-overall','一页研究结论','公司2026年第三季度自愿经营更新披露当季收入同比下降区间；这是未审计经营资料，不能当作全年业绩或直接年化。',1,'Overall revenue','先核对最新经营方向，再分别阅读2025年度基数；季度同比区间不是全年增长假设。','待验证解释：基数、渠道和产品周期都可能影响当季变化，公告未完成归因拆分。','后续正式财报、同季度可比基数及各地区和渠道。',digest=quarter,length=600,period='2026Q3对比2025Q3，同比区间、未经审计')
add('quarter-channels','产品、地区、渠道与经营驱动','最新季度公告分别披露中国业务线上与线下的同比变化区间；渠道差异需要后续订单、库存和费用资料解释。',1,'The revenue (unaudited)','线上与线下的经营变化不能由总收入概括，更不能直接据收入区间推算单位现金利润。','待验证解释：渠道迁移、库存和高基数可能共同影响结果，不能直接等同客户流失。','线上与线下的同季度收入、补货和退货，以及后续正式财报。',digest=quarter,length=400,period='2026Q3对比2025Q3，中国渠道、未经审计')
add('quarter-preliminary','失败路径与反对证据','季度更新来自董事会对管理账目的初步审阅，未获审计师审计或审阅，公告明确其资料可能调整。',2,'This announcement is based','暂定经营资料可作为跟踪信号，但应与正式财报复核，不能升级为经审计事实。','待验证解释：后续核数和结算可能改变披露区间或最终金额。','后续正式财报、修订公告与相同观察期间的对账。',digest=quarter,length=500,period='2026Q3经营更新的发布时点2026-10-27；未审计、可能调整')
for row in rows:
 if row['document_hash']==quarter:row['printed_page']=row['page']
for row in rows:
 if row['key']=='dividend-conditions':row['observation_period']='2025年度拟派股息；2026年4月年报刊载的有条件安排，非已派结果'
 if row['key']=='leadership-scope':row['observation_period']='2026年4月年报刊载时点；履历含历史事件，不作能力测评'
extra={'region-mix':(22,'Chinese mainland 中國內地',250),'member-definition':(18,'2 2025 年',45),'expense-classification':(285,'Transportation and logistics',150)}
for row in rows:
 if row['key'] in extra:
  page,anchor,length=extra[row['key']];text=document_library.load(annual)['pages'][page-1]['text'];position=text.index(anchor)
  row['additional_quotes']=[{'page':page,'quote':text[position:position+length].strip()}]
notes={
 'growth-profit':'原表列序为2025、2024、2023、2022、2021年度；金额均为人民币千元，未另行换算。',
 'ip-concentration':'原表比较2025与2024年度；收入为人民币千元，占比为百分比；IP与品类是交叉维度。',
 'region-mix':'原表比较2025与2024年度；收入为人民币千元，占比和增幅为百分比；中国含港澳台，美洲不等于美国。',
 'channels':'原表比较2025与2024年度；收入为人民币千元，占比和增幅为百分比；各渠道存在层级，不可重复求和。',
 'product-mix':'原表比较2025与2024年度；收入为人民币千元，占比为百分比；品类不能与IP收入叠加。',
 'audited-income':'原表2025、2024年度；金额为人民币千元，附注号不属于金额列，括号表示减项。',
 'cash-tax-investment':'原表2025、2024年度；金额为人民币千元，附注号不属于金额列，括号表示现金流出。',
 'expense-classification':'管理层讨论段金额为人民币百万元；附注按性质表金额为人民币千元，费用范围不同，不能混算或重复相加。',
 'quarter-overall':'同比比较2026Q3与2025Q3，单位为百分比区间；不是环比、全年增长或经审计金额。',
 'quarter-channels':'同比比较2026Q3与2025Q3中国业务，单位为百分比区间；不是客流、订单或单位利润。'}
for row in rows:
 if row['key'] in notes:row['measurement_scope']=notes[row['key']]
 if row['key']=='historical-sector-view':
  text=document_library.load(dbs)['pages'][0]['text'];start=text.index('value-focused sectors');end=text.index('consumer spending.',start)+len('consumer spending.');row['quote']=text[start:end]
 if row['key']=='broker-concentration':
  text=document_library.load(ph)['pages'][0]['text'];start=text.index('artist IPs generated');end=text.index('total revenue.',start)+len('total revenue.');row['quote']=text[start:end]
  row['claim']='辉立的公司研究列示头部IP收入份额；集中度与后续经营的联系仍须用后续数据验证。'
headlines={
 'quarter-overall':'公司披露2026年第三季度整体收入同比下降45%—50%；这是未经审计的经营更新，不能当作全年业绩或直接年化。',
 'growth-profit':'2025年收入371.20亿元、经营利润168.90亿元（人民币，原表千元换算）；年度利润增长需要与最新季度变化及现金兑现分别核对。',
 'ip-concentration':'2025年THE MONSTERS占收入38.1%，艺术家IP合计占90.0%；头部IP的持续性与其他IP贡献需要同时观察。',
 'region-mix':'2025年中国、亚太、美洲分别贡献56.2%、21.6%、18.3%的收入；中国含港澳台，美洲不等于美国。',
 'channels':'2025年中国业务线下收入114.21亿元、线上85.22亿元（人民币）；零售店和机器人商店属于线下子项，不能与线下总额重复相加。',
 'product-mix':'2025年毛绒玩具贡献50.4%的收入，手办贡献32.4%；品类和IP是交叉维度，不能把两套收入相加。',
 'gross-margin-drivers':'2025年毛利率为72.1%，2024年为66.8%；公司将变化解释为海外组合及采购供应链安排，具体贡献仍需分部和成本资料验证。',
 'cash-tax-investment':'2025年经营活动现金净额108.65亿元、现金所得税支出40.77亿元（人民币）；经营现金流不能直接当作FCFF，税款与再投资需逐项桥接。',
 'quarter-channels':'公司披露2026Q3中国业务线下收入同比下降5%—10%，线上下降45%—50%；这是未审计同比区间，不能直接推算客户流失或单位利润。'}
for row in rows:
 if row['key'] in headlines:row['claim']=headlines[row['key']]
# Deterministic display-unit checks against the archived raw-table values.
from decimal import Decimal,ROUND_HALF_UP
for raw,display in [('37120052','371.20'),('16890474','168.90'),('11421362','114.21'),('8522321','85.22'),('10865152','108.65'),('4077256','40.77')]:
 assert str((Decimal(raw)/Decimal(100000)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))==display
for row in rows:
 if row['key'] in headlines:
  original_tokens=set(re.findall(r'(?<![0-9.])\d+(?:\.\d+)?%',row['quote']))
  for token in re.findall(r'(?<![0-9.])\d+(?:\.\d+)?%',row['claim']):
   assert token in original_tokens,(row['key'],token)
for key,raw,display in [('growth-profit','37120052','371.20'),('growth-profit','16890474','168.90'),('channels','11421362','114.21'),('channels','8522321','85.22'),('cash-tax-investment','10865152','108.65'),('cash-tax-investment','4077256','40.77')]:
 row=next(row for row in rows if row['key']==key)
 assert raw in ''.join(row['quote'].split()).replace(',','') and display in row['claim'],key
package={'schema':'source-depth/1','company_code':'09992','financial_period':'2025-12-31','financial_currency':'CNY','verified_at':'2026-11-01','method':'人工选择研究问题与连续原文，逐页定位；不调用AI，不改写计算输入，不等于研究推论已独立证实','items':rows,'sources':{d['content_hash']:{k:d.get(k) for k in ('title','provider','published_at','url')} for d in r['collection']['documents'] if d.get('content_hash') in {annual,ms,dbs,ph}}}
package['sources'][quarter]=quarter_meta
path=ROOT/'idos_app/backend/data/popmart_depth_2025.json';path.write_text(json.dumps(package,ensure_ascii=False,indent=2));print('Prepared',len(rows),'source-bound observations and bounded interpretations')
