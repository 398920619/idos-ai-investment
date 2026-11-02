from pathlib import Path
import sys,json,re
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent;sys.path[:0]=[str(ROOT/'idos_app/backend'),str(ROOT/'idos_app')]
import report_center,document_library
base=report_center.selected('09992','b539537398c291ba2253c358edde04caa592fa6fc6031598a30b9b9fab4dc40c')
sources={x['key']:x for x in json.loads((OUT/'sources.json').read_text())}
for key,digest,period in [
 ('annual25','0900d931d40b535a81173fa4fa97c2b7e6509a438934039093c470f4f5cc58c1','2025年度；多年度比较按原表，不能当作2026当期表现'),
 ('q326','92234424087f455a786558f9a9c6c900573392160a63f4720371b07ee3197490','2026Q3较2025Q3，同比区间、未经审计'),
 ('cinda26','0a8b341d547bfae6ab791ec51377a1e2739520c6f589020d552ec26d079a8883','2026Q1观察与2026年5月机构判断，非Q3后观点'),
 ('phillip26','38c0720aa8843c04f0b5aef0e21da76a2d51ea9f97d16c1ce1e9dbc9d1860078','2025实际与2026年5月机构观点，非Q3后观点'),
 ('dbs25','e12660fedac613e1f8f3b771e5c03c1f42280816f9beb635c1e411852e64eef3','2025H1观察与2H25展望；历史行业观点'),
 ('minsheng24','f99a2642a1c0f61779550b7a5ee67908d82cde2cb3d98d33fd6b6acf0fa73e81','2023年实际与2024年8月历史渠道研究，不当作2026状态')]:
 d=next(d for d in base['collection']['documents'] if d.get('content_hash')==digest)
 sources[key]={**{k:d.get(k) for k in ('title','provider','published_at','url','content_hash','kind')},'format':'pdf','observation_period':period}
markers={'dbs26':('1H26 below; fix first, grow later','21 Aug 2026'), 'circana26us':('US Toy Industry Sales Accelerate in 2026','June 15, 2026'),'circana26global':('Circana Reveals Regional Toy Market Dynamics','August 10, 2026'),'opss25':('Counterfeit Pop Mart Labubu Plush Toys','18 August 2025'),'samr23':('盲盒经营行为规范指引','2023年06月15日')}
for key,source in sources.items():
 source['role']='research' if key in ('cinda26','phillip26','dbs25','minsheng24','dbs26','bocom26') else 'official' if key in ('annual25','interim26','interim_announcement26','q326','opss25','samr23') else 'industry'
 source['institution_group']='DBS' if key.startswith('dbs') else source['provider']
 if source['format']=='html':source.update(title_marker=markers[key][0],date_marker=markers[key][1])
E=[]
def quote(key,page,start,end=None,length=180):
 text=document_library.load(sources[key]['content_hash'])['pages'][page-1]['text'] if page else (OUT/(key+'.txt')).read_text()
 m=re.search(re.escape(start).replace(r'\ ',r'\s+'),text);assert m is not None,(key,start);p=m.start()
 if end:
  q=text.index(end,p)+len(end);result=text[p:q]
 else:
  result=text[p:p+length];cut=result.rfind('\n')
  if cut>20:result=result[:cut]
 return result.strip()
def ev(id,key,page,start,end=None,length=180,anchor=None):
 text=quote(key,page,start,end,length);assert len(text)<=800,(id,len(text));E.append({'id':id,'source_key':key,'page':page,'quote':text,**({'anchor':anchor or start} if not page else {})})
ev('E-IP','interim26',7,'In the first half of 2026','IP Incubation and Operation',length=650)
# Use the actual per-IP financial table rather than inventing a relative strength.
ev('E-IP-REVENUE','interim26',7,'Among them, THE MONSTERS,','Reporting Period.')
ev('E-US','interim26',12,'In the Americas market','30 June 2026.')
ev('E-STOCK','interim26',33,'Our inventories comprise finished goods.','six months ended 30 June 2026.')
ev('E-CASH','interim26',33,'Our cash and cash equivalents primarily','to RMB12,442.1 million as of 30 June 2026,')
ev('E-COST','interim26',29,'Our distribution and selling expenses','significant part.')
ev('E-PROFIT','interim_announcement26',2,'Distribution and selling expenses','Operating profit 6,724,746 6,043,741')
ev('E-ANNOUNCE','interim_announcement26',2,'Distribution and selling expenses','General and administrative expenses 4 (926,526) (770,405)')
ev('E-Q3','q326',1,'Overall revenue','50%-55%.')
ev('E-BOCOM','bocom26',1,'我们认为这一放缓是阶段性的','我们认为这一放缓是阶段性的')
ev('E-PHILLIP','phillip26',1,'IP Concentration and Heavy-Asset Expansion Pose','Risks')
ev('E-CINDA','cinda26',1,'IP 方面持续推出爆款系列','星星人势能强劲。')
ev('E-DBS25','dbs25',1,'value-focused sectors are decisively','consumer spending.')
ev('E-MS24','minsheng24',1,'出海策略：','由试到铺。')
ev('E-DBS-OPINION','dbs26',None,'traffic-normalisation story rather than a demand collapse','traffic-normalisation story rather than a demand collapse')
ev('E-DBS-CONFLICT','dbs26',None,'distribution & selling expenses jumped 35.2%','RMB3.9bn')
ev('E-INDUSTRY-US','circana26us',None,'Unit sales increased by +5%','ASP) grew by +7%.')
ev('E-INDUSTRY-REGIONS','circana26global',None,'North America: U.S. and Canada;','Spain, UK')
ev('E-INDUSTRY-CN','circana26global',None,'In China, adult consumers','important growth cohort,')
ev('E-FAKE','opss25',None,'Product: Counterfeit Pop Mart Labubu Plush Toys','Product: Counterfeit Pop Mart Labubu Plush Toys')
ev('E-RULE','samr23',None,'第二条 在中华人民共和国境内开展盲盒经营，适用本指引。','第二条 在中华人民共和国境内开展盲盒经营，适用本指引。')
# Brand-protection capability was separately cited in the original version.
s3=next(row for s in base['sections'] for row in s.get('evidence',[]) if row.get('swot_type')=='S' and '专职海外品牌保护' in row.get('claim',''))
page=s3['page_anchors'][next(iter(s3['page_anchors']))][0]
ev('E-PROTECTION','annual25',page,'For overseas intellectual property protection','severity of infringement.')
P=[]
def premise(id,claim,refs,scope,mechanism,alternative,indicator,falsifier):
 P.append(dict(id=id,swot_type=id[0],claim=claim,evidence_refs=refs,scope=scope,mechanism=mechanism,alternative=alternative,indicator=indicator,falsifier=falsifier))
premise('S1','公司已商业化运营多个IP；这是多IP经营基础，不能仅凭历史收入认定长期护城河。',['E-IP','E-IP-REVENUE','E-CINDA'],'2026H1公司披露，2026年5月机构观点单列','多IP产品和渠道为试验不同内容提供基础；新品能否替代头部贡献仍需持续验证。','爆款仍有偶然性，多个IP有收入不等于每个IP能持续盈利。','分IP同期间收入、毛利和研发投入；新品批次表现','新IP贡献不能持续或新增投入回报低于预期时收窄判断。')
premise('S2','公司披露以美国为核心的美洲渠道布局，已有当地线下经营基础；美洲门店数不能全部当作美国门店数。',['E-US','E-MS24'],'2026H1渠道事实；2024历史路径仅作背景','现有渠道可作为限定地区的小规模需求验证载体，不能把网络扩张直接当作回报。','当地门店经营效率与单位现金回报可能不足，历史进入路径不证明当前效率。','当地同店、成熟店现金成本、加权营业月数及退货','当地渠道不具备目标品类或新增投入不能覆盖成本时不适用。')
premise('S3','年报披露的海外品牌保护团队为应对仿冒提供组织基础；不能据此认定维权效果已实现。',['E-PROTECTION'],'2025年报披露的组织能力，当前执行效果待补','组织与当地团队协作可以支持线索核验和正品鉴别；效果须以具体案件和渠道结果验证。','仿冒可能持续，执行成本可能高于收益。','公司公开维权进展、渠道治理及可核对成本','团队资源或授权不足、执行无法减少相关问题时重新评价。')
premise('W1','2026H1仍有头部IP收入暴露；同时已有多个IP贡献，不能把集中暴露直接写成孵化失败。',['E-IP-REVENUE','E-PHILLIP'],'2026H1收入结构；辉立2026年5月风险判断单列','若头部IP需求下降而其他IP不能替代，收入可能受影响；Q3总收入下降不能直接归因为某个IP。','新IP与跨品类经营可能分散风险，仍缺同期间IP变化与利润贡献。','分IP同期间收入、组合利润、退货与库存','当同期间资料显示其他IP已形成可持续替代，集中风险判断应收窄。')
premise('W2','中报披露库存余额增加及周转指标变化，需关注资金占用；半年与全年周转天数不直接计算恶化百分比。',['E-STOCK','E-CASH','E-DBS-OPINION'],'存量2026-06-30对比2025-12-31；周转天数半年与全年分列','备货占用资金，是否过量取决于地区、SKU、销售与库龄匹配。','公司解释为海外扩张备货；现金缓冲仍在，不能据此推断流动性危机或所有库存滞销。','同期间库存、库龄、减值、经营现金流与地区SKU消化','如果可比期间库存健康消化且未靠大幅折价，压力判断应减弱。')
premise('O1','美国玩具零售追踪显示2026年前四个月销量与均价增长，可研究当地收藏需求；不等于公司订单增长。',['E-INDUSTRY-US','E-INDUSTRY-REGIONS'],'2026年1—4月美国样本；地区定义单列','外部需求为已覆盖美国的相关产品提供待检验机会，但品类、渠道和客户匹配不能省略。','行业样本可能主要由其他品类或授权品牌驱动。','美国相关品类终端销售、可比客群与公司当地渠道表现','目标品类、客群或渠道不匹配时不能传导到本公司。')
premise('O2','行业机构指出中国成人客群是重要增长群体；是否对应本公司的具体品类和付费客户仍待核对。',['E-INDUSTRY-CN'],'2026年8月公开行业说明；逐项趋势期间与样本须核对','成人收藏需求可作为检验公司中国业务机会的方向，不能由注册会员总量推导获客成本或留存。','成人消费偏好可能流向其他IP与品类。','同品类消费调研、付费活跃、同批次留存和订单频次','行业需求不能匹配公司品类或实际购买时不能保留机会推论。')
premise('T1','英国监管曾召回仿冒Labubu毛绒玩具；它是仿冒渠道风险线索，不是正版产品召回或公司损失。',['E-FAKE'],'2025年英国个案；不能改写为2026新事件','仿冒可能混淆正品识别，但传导至公司收入、声誉或成本需要独立资料。','事件对象是仿冒品，正品影响可能有限。','公司维权、消费者识别、当地正品渠道投诉与成本','缺乏公司暴露或影响证据时不得宣称损失已经发生。')
premise('T2','盲盒规范对境内相关经营施加约束；不能把2023指引写成2026新增监管，也不能泛化到全部产品。',['E-RULE'],'2023发布的境内盲盒经营指引；具体SKU适用和后续修订待核对','只有受定义覆盖的随机销售业务，才应逐项核对公示与消费者保护义务。','不同产品和销售方式的适用性不同，合规支出未量化。','规则适用SKU、概率公示、消费者投诉及后续正式修订','不属于规则覆盖范围的SKU不能据此认定受限。')
A=[]
def action(kind,claim,refs,evrefs,status,company_action,investor_action,cost,missing,mechanism,indicator,falsifier,alternative):
 A.append(dict(tows_type=kind,claim=claim,strategy_refs=refs,evidence_refs=evrefs,status=status,scope='按前提的地区、业务及期间分别核对；未来行动及效果均非已实现事实',company_action=company_action,investor_action=investor_action,cost=cost,missing=missing,mechanism=mechanism,indicator=indicator,falsifier=falsifier,alternative=alternative))
action('SO','若已核实美国现有渠道覆盖相关收藏品类，可在现有渠道做有限需求验证，再决定增量投入。',['S2','O1'],['E-US','E-INDUSTRY-US'],'reviewable_candidate','限定现有渠道及匹配SKU，小批量测试，先设预算与退出条件。','核对美国相关品类及可比渠道表现；不以全行业增速直接上调公司预测。','测试、履约和机会成本；阈值须另经预算确认，不编具体数值。','','现有渠道与当地需求匹配是必要条件；单次试验不能证明可规模化。','同渠道净增订单、退货、贡献利润及新增投入','需求无法匹配SKU或增量贡献不能覆盖成本时停止。','观察到的购买可能来自促销或渠道转移，而不是新增需求。')
action('ST','若仿冒事件在当地造成识别混淆，可用已有品牌保护团队做线索分级和正品鉴别的小规模行动。',['S3','T1'],['E-PROTECTION','E-FAKE'],'reviewable_candidate','先核实当地授权及事件，再做渠道鉴别和维权试验。','跟踪公司公开案件与正品渠道反馈，不能把仿冒召回记成正版质量事故。','法律、人员与渠道协作成本，效果不可预设。','','组织能力直接对应仿冒识别问题；收入改善仍需单独证明。','可核对案件处理、正品误认与相关成本','事件与公司无实际暴露或行动成本超过效果时收窄。','仿冒治理可能不改变真实正品需求。')
action('WO','待核实库存中存在美国相关收藏SKU及可执行调拨后，才可研究以现有需求窗口消化库存的有限试验。',['W2','O1'],['E-STOCK','E-INDUSTRY-US'],'bridge_pending','先取得SKU、地区与库龄匹配，再评估调拨和采购节奏；资料未齐不启动。','等待地区与品类库存披露，不能用美国行业增长解释集团全部库存。','调拨、运输、折价、渠道冲突与错失销售。','缺少同地区、同品类的库存与终端需求对应关系，以及可用调拨和履约成本。','集团库存与美国玩具样本尚不能直接相接，保留可检验候选，不计为已形成策略。','匹配SKU库存去化、净售价、贡献现金与运输成本','库存地区/品类不匹配或成本不可覆盖时放弃。','库存增加可能是合理备货，行业增长也可能不涉及本公司商品。')
action('WT','待核实头部IP相关SKU确属规则覆盖的随机销售业务后，再研究合规核查与该业务集中暴露控制。',['W1','T2'],['E-IP-REVENUE','E-RULE'],'bridge_pending','核清受约束SKU和渠道，评估采购与产品组合调整的代价；不把全部头部IP收入视为盲盒收入。','跟踪具体SKU规则适用与相关收入占比，避免把头部IP集中度和监管暴露直接等同。','审核、组合调整、库存及潜在销售损失。','缺少头部IP收入中受规则覆盖SKU的占比、对应库存和可替代贡献；仅有集团IP收入和原则性规则不足。','必须先建立同一业务暴露，不能以通用合规措施声称已降低IP依赖。','规则覆盖收入、同业务库存和其他IP可替代贡献','SKU不受该规则覆盖，或调整没有降低相应暴露时放弃。','监管可能只影响部分销售形式，IP集中本身也不证明发生违规。')
T=[]
def topic(id,title,verdict,facts,support,counter,judgment,conditions,watch,fr,sr,cr):
 T.append(dict(id=id,title=title,verdict=verdict,facts=facts,support=support,counter=counter,judgment=judgment,conditions=conditions,watch=watch,fact_refs=fr,support_refs=sr,counter_refs=cr))
topic('ip','IP竞争力与集中暴露','有限支持，持续性待检验','H1报告有多个IP收入贡献；同时保留头部IP暴露。','信达5月关注新品与IP推进，交银5月仍支持平台化路径。','辉立5月提示集中与扩张成本风险；这些都不是Q3后的最新评级。','已有多IP经营基础，但还不能认定它足以抵消头部波动；Q3收入下行不直接归因某个IP。','比较同期间分IP收入与利润，核对投入和新品批次。','分IP同期间贡献、产品回报与现金兑现',['E-IP','E-IP-REVENUE'],['E-CINDA','E-BOCOM'],['E-PHILLIP','E-Q3'])
topic('overseas','海外渠道与真实需求','解释存在分歧','公司披露以美国为核心的美洲布局；Q3整体及多个地区收入同比下降。','星展8月文章倾向于流量正常化解释；民生2024报告只提供历史进入路径。','Q3更新晚于上述研究；更早行业增长与公司后来下行并非同期间同品类证据。','保留需求、渠道和基数等解释，不以单一机构观点确认需求健康或需求坍塌。','必须补足同季度、同地区、同渠道的可比数据。','当地终端、同店、退货、库存和门店经营期',['E-US','E-Q3'],['E-DBS-OPINION','E-MS24'],['E-INDUSTRY-US'])
topic('cost','成本、库存与来源冲突','口径冲突未解，数值不采纳','公司8月公告及9月中报列示H1销售费用3,931,123千元、上年3,192,590千元；中报说明同比23.1%。','星展文章的流量正常化解释可作为待验证的另一种解释。','星展官网文章将销售费用增幅写为35.2%；尚未找到能解释此差异的明确重分类或调整口径。','该冲突字段不采纳为财务事实；经营利润变化还需拆分毛利组合、费用及其他损益，不能全部归因为门店固定成本。','同期间、同合并范围、同列报基础对账；半年与全年周转天数分列。','公司报表、库龄、存货减值、现金流和费用性质',['E-COST','E-PROFIT','E-ANNOUNCE','E-STOCK'],['E-DBS-OPINION'],['E-DBS-CONFLICT'])
topic('customers','客户与外部需求','行业机会有背景，传导待补','Circana美国样本显示年初销量及均价上升；8月公开说明提及中国成人增长客群。','独立行业背景可帮助设计地区与品类需求验证。','行业样本不是公司订单，注册会员不是付费活跃或跨年留存；2025行业展望也不能当作2026结果。','O类保留有限外部需求方向，不能据此计算公司份额、客户终身价值或直接外推收入。','地域、品类、观察窗口和付费客户集合一致。','同品类购买频次、订单、付费活跃及批次留存',['E-INDUSTRY-US','E-INDUSTRY-CN'],['E-INDUSTRY-REGIONS'],['E-DBS25'])
topic('newbusiness','新业务、竞争与治理边界','回报证据仍不足','公司仍在扩展渠道与IP相关业务，但新增业务收入不等于回报。','交银历史研究支持平台化经营路径。','辉立提示扩张成本风险；合规与仿冒材料各有特定适用范围。','新业务需要单列投入、经营贡献和资本回收；不由集团毛利率替代门店或项目UE。','先取得项目或同业务口径的收入、现金成本、资本支出和经营期。','项目现金流、投入回报、退出成本及执行记录',['E-US','E-COST'],['E-BOCOM'],['E-PHILLIP','E-RULE','E-FAKE'])
configuration={'schema':'strategy-synthesis/1','company_code':'09992','financial_period':'2025-12-31','financial_currency':'CNY','prepared_at':'2026-11-01','sources':sources,'evidence':E,'premises':P,'actions':A,'topics':T,'source_limits':[
 '本轮为固定、已逐项核对的泡泡玛特资料包，不是全市场或全机构实时研报发现；不按机构数量投票。',
 '券商研究资料6份、研究机构去重5家：5份PDF与1篇官网公开研究文章；星展两篇不算两家，转载与中英文同报告不重复计数。',
 '公司8月业绩公告与9月中报为同一H1事实来源；多个机构复述同一财报不构成多项独立事实证明。',
 '星展2026网页部分费用数值与公司同期披露有未解释差异，冲突字段不采纳；未认定其全部观点失效。',
 '2024/2025历史研究保留用于背景，与2026Q1、H1、Q3分列，旧预测不伪装成当前共识或已实现值。',
 '慧博/迈博交银2026-08-21报告本轮只核到目录摘要，未取得全文，不纳入证据；高盛等受限完整研报未接入、未采购。',
 '原文与指纹可核对不代表研究推论或行动效果已经独立证实；WO、WT桥接未齐，不计入可审阅策略。']}
(ROOT/'idos_app/backend/data/popmart_strategy_2026.json').write_text(json.dumps(configuration,ensure_ascii=False,indent=2));print('Prepared',len(sources),'sources,',len(E),'independent excerpts,',len(P),'premises,',len(T),'topics')
