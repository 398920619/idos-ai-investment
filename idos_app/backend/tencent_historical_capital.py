"""Original Tencent annual capital ledgers; reviewed 2026-10-27.

Each vintage is pinned to its OWN original PDF. Money is RMB million in the
source; share counts are units. Reconciliation is evidence of arithmetic and
ownership counts, never evidence that carrying amounts equal equity value.
"""
import math
from tencent_option_terms import audit as audit_option_terms, diagnose_moneyness
from tencent_year_end_inputs import audit as audit_year_end_inputs
from tencent_investment_lookthrough import audit as audit_investment_lookthrough
from tencent_subsidiary_layers import audit as audit_subsidiary_layers

DOCUMENT_HASHES = {
    2024: '95b0652da8294527d150a56a9de293627b53e73b4a4c21202c153ea6eb4e9134',
    2025: '2a7547168077c3d9994af673125e77612e8656bc0f17ad189371d7e4088f4e98',
}
FACTS = {}
for year, asset_page, equity_page, liability_page, share_page, shares_note, payable_page, other_page, amounts in [
    (2024,126,127,128,236,238,252,252,
     (132519,3334,77601,192977,146521,52885,130586,8623,13897,5600,80348,
      290343,7072,204999,9568,302360,3345,10201,2560,1992,73,5576,
      4203,6336,8725,1176,638)),
    (2025,132,133,134,244,246,260,261,
     (141041,6977,70302,236801,208369,42618,126204,10542,13280,5386,86913,
      342409,6303,207157,35929,356640,8781,10544,541,4123,66,5814,
      2879,3992,5473,963,435)),
]:
    descriptors = [
        ('cash',asset_page,'现金及现金等价物','单列受限现金不包含在此项；仍须核验经营现金需求与可分配性'),
        ('restricted_cash',asset_page,'受限现金','单独披露；不加回，也不从现金及现金等价物中再次扣减'),
        ('term_noncurrent',asset_page,'非流动定期存款','与现金及现金等价物分开；未确认为可分配多余现金'),
        ('term_current',asset_page,'流动定期存款','与现金及现金等价物分开；未确认为可分配多余现金'),
        ('borrow_noncurrent',equity_page,'非流动借款','账面金额；纳入已核验融资项目小计'),
        ('borrow_current',liability_page,'流动借款','账面金额；纳入已核验融资项目小计'),
        ('notes_noncurrent',equity_page,'非流动应付票据','账面金额；公允价值另列，不重复相加'),
        ('notes_current',liability_page,'流动应付票据','账面金额；公允价值另列，不重复相加'),
        ('lease_noncurrent',equity_page,'非流动租赁负债','与现金流扣除新增使用权资产的融资处理对应'),
        ('lease_current',liability_page,'流动租赁负债','公司净现金指标未包含此项，历史DCF底稿单列'),
        ('nci_book',equity_page,'少数股东权益账面值','不是少数权益公允价值，不直接扣除；需核对赎回权重叠'),
        ('associates',asset_page,'联营公司投资账面值','不直接当作税后可分配投资价值加回'),
        ('joint_ventures',asset_page,'合营公司投资账面值','不直接当作税后可分配投资价值加回'),
        ('fvtpl_noncurrent',asset_page,'非流动以公允价值计入损益的金融资产','仍须拆分经营用途、所有权、税负及已含现金流'),
        ('fvtpl_current',asset_page,'流动以公允价值计入损益的金融资产','仍须拆分经营用途、所有权、税负及已含现金流'),
        ('fvoci_noncurrent',asset_page,'非流动以公允价值计入其他综合收益的金融资产','仍须核对税后归属及现金流重复，不全额直接加回'),
        ('fvoci_current',asset_page,'流动以公允价值计入其他综合收益的金融资产','仍须核对税后归属及现金流重复，不全额直接加回'),
        ('long_payables',payable_page,'长期应付款合计','包含下列明细，不可与明细重复扣除'),
        ('content_payables',payable_page,'长期媒体内容及游戏特许权应付款','须与营运资金和再投资匹配，不能重复扣减'),
        ('sbc_payables',payable_page,'长期现金结算股权激励应付款','须核对未来结算与现金流费用口径'),
        ('capital_payables',payable_page,'长期资本交易应付款','债务类候选项目，尚未完成估值口径分类'),
        ('other_long_payables',payable_page,'其他长期应付款','附注未完整拆分，不能当作零'),
        ('other_fin_noncurrent',other_page,'非流动其他金融负债','列报合计；包含赎回权等，不与明细重复累计'),
        ('other_fin_current',other_page,'流动其他金融负债','列报合计；包含赎回权等，不与明细重复累计'),
        ('redemption',other_page,'少数股东赎回权负债','须与少数权益估值统一，禁止机械重复扣减'),
        ('contingent',other_page,'或有对价（公允价值）','与收购、现金流及其他索偿权匹配后方可计入'),
        ('other_fin_detail',other_page,'其他金融负债明细：其他','附注未完整拆分，不能当作零'),
    ]
    FACTS[year] = {key: {'value':value, 'page':page, 'label':label, 'note':note, 'unit':'CNY_million'}
                   for (key,page,label,note),value in zip(descriptors,amounts)}

for year, page, values in [
    (2024,236,(9482992820,13355702,44384931,315818500,9224914953,
               17830000,307238500,9250000,91783469,10511962,63940569,82739793)),
    (2025,244,(9224914953,17751184,33912862,156343000,9120235999,
               9250000,153415000,6322000,82739793,10740394,46300435,81092614)),
]:
    items = [
        ('opening_issued',page,'期初已发行普通股'),('option_issued',page,'期权行权净发行股数'),
        ('award_allotted',page,'奖励计划配发股数'),('cancelled',page,'本年注销股数'),
        ('issued',page,'期末已发行普通股'),('opening_treasury',page+2,'期初回购待注销股数'),
        ('repurchased',page+2,'本年回购股数'),('treasury',page+2,'期末回购待注销股数'),
        ('opening_award',page+1,'期初奖励计划持股'),('award_purchased',page+2,'奖励计划购买及扣留股数'),
        ('award_transferred',page+2,'归属后转交受奖人股数'),('award_held',page+1,'期末奖励计划持股'),
    ]
    for (key,p,label),value in zip(items,values):
        FACTS[year][key]={'value':value,'page':p,'label':label,'unit':'shares',
            'note':'同一原始年报股本附注；不是EPS期间加权平均或最新股数'}
    value, fv_page = (119824,251) if year==2024 else (124117,260)
    FACTS[year]['notes_fair_value']={'value':value,'page':fv_page,'label':'全部应付票据的披露公允价值',
        'unit':'CNY_million','note':'与流动、非流动票据账面值是同一债项的不同计量，不可相加'}
    FACTS[year]['mainland_cash_pool']={'value':195191 if year==2024 else 164736,
        'page':264 if year==2024 else 272,'label':'境内现金、定期存款及受限现金合计（受跨境使用规定约束）',
        'unit':'CNY_million','note':'与上述现金及存款重叠，不能再次加减；披露使用限制不等同全部不可使用，也不证明全部可分配'}

# Note 35 is a separate obligation ledger, not the shares held by the trustee.
# Only the current-year column of each original filing is transcribed here.
OPTION_BANDS = {
    2024: [(276.01,348.04,70388222),(355.51,387.16,25335652),
           (433.25,511.83,8514761),(526.97,533.39,4982490)],
    2025: [(276.01,348.04,54083956),(357.86,387.16,4373867),
           (433.54,511.83,7043231),(526.90,649.30,12205716)],
}
for year, option_page, award_page, counts, strike in [
    (2024,243,246,(122611076,11632870,22893680,2129141,109221125,76942490,9537978,
                   132989249,62829798,6549432,63940569,125329046,4174),349.18),
    (2025,251,254,(109221125,7281034,38389585,405804,77706770,51112371,20638401,
                   125329046,43862442,4852339,46300435,118038714,4336),367.56),
]:
    descriptors = [
        ('options_open','期初未行权期权','options',option_page),
        ('options_granted','本年授予期权','options',option_page),
        ('options_exercised','本年行权期权','options',option_page),
        ('options_lapsed','本年失效／没收／放弃期权','options',option_page),
        ('options_outstanding','期末未行权期权','options',option_page),
        ('options_exercisable','其中：期末可行权期权','options',option_page),
        ('options_surrendered_shares','行权时抵付价款及个税而放弃收取的股份','shares',option_page+1),
        ('awards_open','期初已授出未转交奖励股份','shares',award_page),
        ('awards_granted','本年授予奖励股份','shares',award_page),
        ('awards_lapsed','本年失效／没收奖励股份','shares',award_page),
        ('awards_transferred','本年已归属并转交奖励股份','shares',award_page),
        ('awards_outstanding','期末已授出未转交奖励股份','shares',award_page),
        ('awards_vested_pending','其中：已归属未转交奖励股份','shares',award_page),
    ]
    for (key,label,unit,page),value in zip(descriptors,counts):
        FACTS[year][key]={'value':value,'page':page,'label':label,'unit':unit,'group':'dilution',
            'note':'母公司附注35；数量不是新增发行股数或稀释后DCF分母，奖励义务不等于信托计划持股'}
    FACTS[year]['options_average_strike']={'value':strike,'page':option_page,
        'label':'期末未行权期权加权平均行权价','unit':'HKD_per_share','group':'dilution',
        'note':'港币／股，未经换汇；不是期权公允价值，不用均价替代逐档价内判断'}
    for index,(lower,upper,count) in enumerate(OPTION_BANDS[year]):
        FACTS[year][f'option_band_{index}']={'value':count,'page':option_page+1,
            'label':f'未行权期权：行权价 {lower:.2f}–{upper:.2f} HKD／股',
            'unit':'options','group':'dilution','strike_low':lower,'strike_high':upper,
            'note':'原文按行权价区间汇总；自授予日起7年到期，不能按报告日起再给7年；未以区间中点假设逐笔价格'}

for year, page, values in [
    (2024,219,(280088,8655,178824,17520,285134,13963,3263)),
    (2025,227,(349313,7519,179553,20085,323116,22746,10778)),
]:
    descriptors = [
        ('listed_associates_fv',page,'持有上市联营公司权益的公允价值','包括直接及间接持有；与联营投资账面总额重叠，不能两者相加，也不代表税后归母价值'),
        ('fvtpl_listed',page+3,'非流动FVPL：上市实体投资','属于既有FVPL总额的明细，不再次与总额相加'),
        ('fvtpl_unlisted',page+3,'非流动FVPL：非上市实体投资','披露公允价值，不是公开市价；仍需税负、归属及现金流口径核验'),
        ('fvtpl_treasury',page+3,'非流动FVPL：资金管理投资及其他','包含其他项，不能全数视为多余现金'),
        ('fvoci_listed',page+5,'非流动FVOCI：上市股权投资','属于既有FVOCI总额的明细，不再次与总额相加'),
        ('fvoci_unlisted',page+5,'非流动FVOCI：非上市股权投资','披露公允价值，不是公开市价；仍需税负、归属及现金流口径核验'),
        ('fvoci_treasury',page+5,'非流动FVOCI：资金管理投资','不与资金管理总额或公司净现金重复累计'),
    ]
    for (key,p,label,note),value in zip(descriptors,values):
        FACTS[year][key]={'value':value,'page':p,'label':label,'unit':'CNY_million','group':'investments','note':note}

for year,page,listed,unlisted in [(2024,216,149557,140786),(2025,224,182757,159652)]:
    for key,label,value in [('listed_associates_book','上市联营投资账面金额',listed),
                            ('unlisted_associates_book','非上市联营投资账面金额',unlisted)]:
        FACTS[year][key]={'value':value,'page':page,'label':label,'unit':'CNY_million','group':'investments',
            'note':'与联营投资账面总额勾稽；账面金额不是税基，也不与同一权益公允价值重复加回'}

SUBSIDIARY_OWNERSHIP = {
    2024:[('riot','Riot Games',99.33,False),('literature','阅文集团',57.30,True),
          ('music','腾讯音乐',53.53,True),('supercell','Supercell',90.67,False)],
    2025:[('riot','Riot Games',100,True),('literature','阅文集团',57.46,True),
          ('music','腾讯音乐',53.26,True),('supercell','Supercell',93.48,True)],
}
for year,items in SUBSIDIARY_OWNERSHIP.items():
    for key,name,value,outstanding_basis in items:
        FACTS[year]['ownership_'+key]={'value':value,'page':263 if year==2024 else 271,
            'label':name+'：集团持有权益比例','unit':'percent','group':'ownership',
            'outstanding_basis':outstanding_basis,
            'note':'附注48原文集团权益比例，不是投票权、最终归母价值或稀释后比例；未套用于整个集团企业价值'}

# Annual EPS is a PERIOD measure. Keep it out of point-in-time share inputs.
for year, page, shares, profits in [
    (2024,200,(9269,139,9408),(194073,1343,192730)),
    (2025,208,(9085,159,9244),(224842,1572,223270)),
]:
    for key,label,value in zip(('eps_basic_weighted','eps_dilution_adjustment','eps_diluted_weighted'),
            ('基本EPS年度加权平均股数','母公司期权与奖励的年度EPS股数调整','稀释EPS年度加权平均股数'),shares):
        FACTS[year][key]={'value':value,'page':page,'label':label,'unit':'million_shares','group':'annual_eps',
            'note':'原文单位百万股，期间加权平均且为四舍五入披露；不是年末股数，不与年末未摊薄基数相加'}
    for key,label,value in zip(('eps_profit','eps_subsidiary_deduction','eps_adjusted_profit'),
            ('EPS归母利润','非全资子公司及联营奖励对年度EPS利润的扣减额','稀释EPS调整后归母利润'),profits):
        FACTS[year][key]={'value':value,'page':page,'label':label,'unit':'CNY_million','group':'annual_eps',
            'note':'年度EPS分子口径；扣减额以正数列示，不是少数权益价值或一次性DCF权益扣款'}

# Magnitudes of liabilities (original tables use parentheses). Classifications
# reconcile to gross/net BOOK DTL, not the cash tax of selling an investment.
for year, page, values in [
    (2024,230,(5303,8973,4592,1527,1799,2468,516,25178,6632,18546,131379)),
    (2025,238,(4856,7638,6840,1830,5971,2522,314,29971,8287,21684,202789)),
]:
    items=[
        ('dtl_acquired_intangibles',page,'递延税负债：收购无形资产'),
        ('dtl_withholding',page,'递延税负债：预计汇出利润的预提税'),
        ('dtl_investment_fv',page,'递延税负债：FVPL及FVOCI公允价值变化'),
        ('dtl_deemed_disposals',page,'递延税负债：被投企业视同处置'),
        ('dtl_depreciation',page,'递延税负债：加速税务折旧'),
        ('dtl_rou',page,'递延税负债：使用权资产'),
        ('dtl_other',page,'递延税负债：其他'),
        ('dtl_gross',page-3,'递延税负债：抵销前合计'),
        ('dtl_offset',page-3,'递延所得税资产负债抵销额'),
        ('dtl_net',page-3,'递延税负债：抵销后列报余额'),
        ('retained_earnings_without_withholding',page+1,'未计提预提税的境内子公司留存收益'),
    ]
    for (key,p,label),value in zip(items,values):
        note=('利润拟留境内用于资本支出及营运资金；留存收益不是现金，未计提不等于汇出免税'
              if key=='retained_earnings_without_withholding' else
              '负债／抵销额以正数列示；账面税负及其分类不是出售税款；分类、总额、净额不能重复扣除，也不对全部投资套用统一税率')
        FACTS[year][key]={'value':value,'page':p,'label':label,'unit':'CNY_million','group':'tax','note':note}

for year,page,values in [
    (2024,253,(33340,5291,4235,3900,2984,1409,1042,31831,84032)),
    (2025,262,(40579,6469,4367,4601,2844,1423,912,35301,96496)),
]:
    descriptors=[
        ('accrued_staff','流动应付款：员工成本与福利','未单列现金结算激励流动部分，不能视为全部激励或推定激励流动部分为零'),
        ('accrued_marketing','流动应付款：销售营销费用','须与经营营运资金口径对齐'),
        ('accrued_admin','流动应付款：一般行政费用','须与经营营运资金口径对齐'),
        ('accrued_capex','流动应付款：土地、楼宇及建设','须核对资本开支及现金流，不能再与营运资金重复扣减'),
        ('accrued_acquisitions','流动应付款：被投企业收购对价','与长期资本交易应付款及其他金融负债分开；不是新增收购现金支出'),
        ('accrued_interest','流动应付款：应付利息','须核对融资债项计量是否已含应计利息，避免重复扣减'),
        ('accrued_advances','流动应付款：客户及其他预收款','须与经营营运资金口径对齐'),
        ('accrued_other','流动应付款：其他','含第三方押金、平台服务储备和杂项；未全数认定为融资债务'),
        ('accrued_total','其他应付款及预提费用合计','下列明细归属此合计，不可将总额和明细重复扣减'),
    ]
    for (key,label,note),value in zip(descriptors,values):
        FACTS[year][key]={'value':value,'page':page,'label':label,'unit':'CNY_million','group':'current_claims','note':note}

for year,option_page,option_fv,award_fv in [(2024,245,104.71,330.66),(2025,253,176.35,565.02)]:
    for key,label,value,page in [
        ('options_grant_date_fv','当年新授期权的授予日加权公允价值',option_fv,option_page),
        ('awards_grant_date_fv','当年新授奖励的授予日加权公允价值',award_fv,option_page+1),
    ]:
        FACTS[year][key]={'value':value,'page':page,'label':label,'unit':'HKD_per_share','group':'grant_measurement',
            'measurement_basis':'grant_date_weighted_average',
            'note':'仅为当年新授工具的授予日计量，不是年末全部存续权利价值；不乘期末存量、不用于DCF扣减'}
    FACTS[year]['sbc_payables']['measurement_basis']='year_end_fair_value_for_services_received'
    FACTS[year]['sbc_payables']['note']='长期列报部分；按报告期末公允价值、已取得服务比例确认。不是母公司全部期权／奖励价值，也不证明流动部分为零；须消除费用、结算现金流与权益扣款重叠'

# Note 35 explicitly measures these inputs at the respective GRANT dates.
# Preserve ranges in percentage points; they cannot populate year-end pricing.
for year,page,inputs in [(2024,245,(297.53,2.55,3.52,.39,.39,38,39)),
                         (2025,253,(525.62,2.51,3.19,.48,.49,38,39))]:
    for (key,label),value in zip([
        ('grant_stock_price','授予日加权平均普通股价格'),
        ('grant_rf_low','授予日期权参数：无风险利率下限'),('grant_rf_high','授予日期权参数：无风险利率上限'),
        ('grant_dividend_low','授予日期权参数：股息率下限'),('grant_dividend_high','授予日期权参数：股息率上限'),
        ('grant_volatility_low','授予日期权参数：预期波动率下限'),('grant_volatility_high','授予日期权参数：预期波动率上限'),
    ],inputs):
        FACTS[year][key]={'value':value,'page':page,'label':label,
            'unit':'HKD_per_share' if key=='grant_stock_price' else 'percent',
            'group':'grant_pricing','measurement_basis':'grant_date',
            'note':'附注35的当年新授工具参数，保留原范围；不是年末存续工具参数，不取中点或直接用于年末DCF'}

# Note 4.1 separately discloses IRS marks; Note 28 is the wider mixed asset line.
# 2024's original table has NO liability row. Do not backfill the dash in 2025's
# comparative column. 2025's own non-current asset dash is a disclosed zero.
for year,page,amounts in [(2024,170,(336,120,15455)),(2025,177,(15,0,8411))]:
    for (key,label),value in zip([
        ('irs_current_asset','利率互换：流动资产公允价值'),
        ('irs_noncurrent_asset','利率互换：非流动资产公允价值'),
        ('irs_note4_notional','附注4.1利率互换名义本金（交叉核验）'),
    ],amounts):
        FACTS[year][key]={'value':value,'page':page,'label':label,'unit':'CNY_million','group':'interest_swaps',
            'note':('原文当年栏为横线，按报表零余额列示；不是缺失值默认零' if year==2025 and key=='irs_noncurrent_asset'
                    else '附注4.1当年栏；名义本金不是公允价值，资产已包含在其他金融资产中，不重复加回')}
FACTS[2025]['irs_noncurrent_liability']={'value':48,'page':177,'label':'利率互换：非流动负债公允价值（金额正列）',
    'unit':'CNY_million','group':'interest_swaps','note':'原文为(48)百万元人民币，负债以正数存储；属于其他金融负债明细，不能再次叠加扣减'}

# Note 28 contains a mixed derivative/other asset line, NOT a pure IRS mark.
# Notional amounts are disclosed in RMB as well; never re-convert or net them.
for year, page, amounts in [
    (2024,226,(1520,4306,5826,1076,4750,15455)),
    (2025,234,(1707,3821,5528,1327,4201,8411)),
]:
    for (key,label,note),value in zip([
        ('other_assets_treasury','其他金融资产：按摊余成本计量的资金投资','不能与其他金融资产合计重复加回；仍需核对用途与可分配性'),
        ('other_assets_derivatives','其他金融资产：衍生工具及其他（公允价值）','包含附注4.1单列的利率互换资产，不与互换资产重复加回；混合项不能全当作对冲价值'),
        ('other_assets_total','其他金融资产合计','与明细及流动性分类是同一组资产，不重复加回'),
        ('other_assets_noncurrent','非流动其他金融资产','流动性分类，不是另一项新增资产'),
        ('other_assets_current','流动其他金融资产','流动性分类，不是另一项新增资产'),
        ('interest_swap_notional','利率互换名义本金（年报披露人民币金额）','名义本金不是公允价值，禁止作为资产或负债加减'),
    ],amounts):
        FACTS[year][key]={'value':value,'page':page,'label':label,'note':note,'unit':'CNY_million'}

# A valid unit for another field is still a unit error for this field.
EXPECTED_UNITS = {year:{key:fact['unit'] for key,fact in facts.items()} for year,facts in FACTS.items()}
UNIT_LABELS = {'shares':'股','million_shares':'股','options':'份','CNY_million':'CNY','HKD_per_share':'HKD／股','percent':'%'}

BLOCKERS = [
    '非经营投资及可分配现金：已补上市联营权益公允价值及FVPL／FVOCI分类；仍缺逐项税后归属、经营所需现金及与FCFF收益重复的排除，明细不能与原账面总额重复加回',
    '少数权益与赎回权：已补附注48主要子公司持股比例；该表不是完整外部权益估值，不能按其比例或利润占比分摊集团企业价值。仍须核对各层权益价值、归属链及与赎回负债的重叠',
    '其他索偿权：已补流动应付款分类及长期现金结算激励的年末计量依据；收购对价、应付利息、资本支出应付款仍须与营运资金／融资口径对齐，现金结算激励流动部分未单列，不能假定为零',
    '年末稀释处理：母公司期权、奖励及子公司激励的年末权利价值尚未形成完整桥接；当年新授工具的授予日估值、年度EPS加权股数及利润扣减均不能直接代入年末DCF',
    '权益税负：已补账面递延税负债分类；仍需逐项核验投资税基、归属和处置／汇出路径，不能将账面税负等同出售税款，也不能将未计提预提税的留存收益当作免税现金',
    '对冲及其他金融资产：已补附注4.1互换资产负债并与附注28核对；完整调整仍须核对债项、其他衍生工具、归属及税负。互换金额已在相关金融资产负债中，不能重复加减，名义本金也不是价值',
]


def audit(disclosure):
    """Caller first verifies exact original PDF bytes; this adds vintage binding.

    Returned book subtotals are never exposed as the model's net_debt/shares.
    Unknown valuation adjustments stay None even when all reconciliations pass.
    """
    year=disclosure.get('year') if isinstance(disclosure,dict) else None
    if (type(year) is not int or disclosure.get('hash') != DOCUMENT_HASHES.get(year) or year not in FACTS
            or disclosure.get('report_date',f'{year}-12-31') != f'{year}-12-31'):
        return {'status':'unavailable','share_status':'unavailable','rows':[],
                'blockers':['资本底稿与指定原始年度文件不匹配；不使用其他年度数据']}
    rows, values, errors = [], {}, []
    period=f'{year}-12-31'
    for key,fact in FACTS[year].items():
        value=fact.get('value');unit=fact.get('unit');page=fact.get('page')
        valid=isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) and value>=0
        if valid and key.startswith('ownership_') and value>100:valid=False
        if not valid or unit not in UNIT_LABELS or unit != EXPECTED_UNITS[year].get(key) or not isinstance(page,int) or isinstance(page,bool) or page<1 or (unit in ('shares','options','million_shares') and not isinstance(value,int)):
            errors.append('原始字段无效：'+key);continue
        value=value*1_000_000 if unit in ('CNY_million','million_shares') else value
        values[key]=value
        rows.append({**fact,'key':key,'value':value,'unit':UNIT_LABELS[unit],
            'original_value':fact['value'],'original_unit':unit,'period':period,'published_at':disclosure['published_at'],
            'source':disclosure['url']+'#page='+str(page),'content_hash':disclosure['hash']})
    checks=[]
    def check(label,components,total):
        needed=[*components,total]
        if not all(k in values for k in needed):
            checks.append({'label':label,'status':'unavailable','difference':None});return False
        delta=sum(values[k]*sign for k,sign in components.items())-values[total]
        checks.append({'label':label,'status':'matched' if delta==0 else 'conflict','difference':delta})
        if delta!=0:errors.append(label+'不一致，停止使用相关合计')
        return delta==0
    share_checks=[
        check('已发行股数变动',{'opening_issued':1,'option_issued':1,'award_allotted':1,'cancelled':-1},'issued'),
        check('回购待注销股数变动',{'opening_treasury':1,'repurchased':1,'cancelled':-1},'treasury'),
        check('奖励计划持股变动',{'opening_award':1,'award_purchased':1,'award_allotted':1,'award_transferred':-1},'award_held'),
    ]
    dilution_checks=[
        check('未行权期权变动',{'options_open':1,'options_granted':1,'options_exercised':-1,'options_lapsed':-1},'options_outstanding'),
        check('期权行权与净发行股数',{'options_exercised':1,'options_surrendered_shares':-1},'option_issued'),
        check('期权行权价区间数量合计',{f'option_band_{i}':1 for i in range(4)},'options_outstanding'),
        check('已授出未转交奖励变动',{'awards_open':1,'awards_granted':1,'awards_lapsed':-1,'awards_transferred':-1},'awards_outstanding'),
        check('奖励转交与信托计划转交交叉核验',{'awards_transferred':1},'award_transferred'),
    ]
    for part,total,label in [('options_exercisable','options_outstanding','可行权期权不超过未行权总数'),
                             ('awards_vested_pending','awards_outstanding','已归属未转交奖励不超过未转交总数')]:
        present=part in values and total in values
        valid=present and values[part]<=values[total]
        checks.append({'label':label,'status':'matched' if valid else 'conflict' if present else 'unavailable','difference':None})
        dilution_checks.append(valid)
        if present and not valid:errors.append(label+'核验失败')
    investment_checks=[
        check('非流动FVPL投资分类合计',{'fvtpl_listed':1,'fvtpl_unlisted':1,'fvtpl_treasury':1},'fvtpl_noncurrent'),
        check('非流动FVOCI投资分类合计',{'fvoci_listed':1,'fvoci_unlisted':1,'fvoci_treasury':1},'fvoci_noncurrent'),
        check('上市与非上市联营账面分类合计',{'listed_associates_book':1,'unlisted_associates_book':1},'associates'),
    ]
    other_asset_checks=[
        check('其他金融资产计量分类合计',{'other_assets_treasury':1,'other_assets_derivatives':1},'other_assets_total'),
        check('其他金融资产流动性分类合计',{'other_assets_noncurrent':1,'other_assets_current':1},'other_assets_total'),
    ]
    swap_checks=[check('利率互换名义本金：附注4.1与28一致',{'irs_note4_notional':1},'interest_swap_notional')]
    containment=[('irs_current_asset','other_assets_current','互换流动资产不超过其他金融流动资产'),
                 ('irs_noncurrent_asset','other_assets_noncurrent','互换非流动资产不超过其他金融非流动资产')]
    if year==2025:containment.append(('irs_noncurrent_liability','other_fin_noncurrent','互换非流动负债不超过其他金融非流动负债'))
    for part,total,label in containment:
        present=part in values and total in values
        valid=present and values[part]<=values[total]
        checks.append({'label':label,'status':'matched' if valid else 'conflict' if present else 'unavailable','difference':None})
        swap_checks.append(valid)
    swap_assets=(values['irs_current_asset']+values['irs_noncurrent_asset']
                 if all(k in values for k in ('irs_current_asset','irs_noncurrent_asset')) else None)
    mixed=values.get('other_assets_derivatives')
    swap_contained=swap_assets is not None and mixed is not None and swap_assets<=mixed
    checks.append({'label':'互换资产包含于衍生工具及其他资产','status':'matched' if swap_contained else 'conflict' if swap_assets is not None and mixed is not None else 'unavailable','difference':None})
    swap_checks.append(swap_contained)
    swap_ok=all(swap_checks) and all(other_asset_checks)
    if not swap_ok:errors.append('互换分类或跨附注核验未通过，停止采用互换资产汇总')
    eps_checks=[
        check('年度EPS加权股数调整',{'eps_basic_weighted':1,'eps_dilution_adjustment':1},'eps_diluted_weighted'),
        check('年度EPS归母利润调整',{'eps_profit':1,'eps_subsidiary_deduction':-1},'eps_adjusted_profit'),
    ]
    tax_checks=[
        check('递延税负债分类合计',{key:1 for key in ('dtl_acquired_intangibles','dtl_withholding','dtl_investment_fv',
              'dtl_deemed_disposals','dtl_depreciation','dtl_rou','dtl_other')},'dtl_gross'),
        check('递延税负债抵销后列报',{'dtl_gross':1,'dtl_offset':-1},'dtl_net'),
    ]
    accrued_ok=check('其他应付款及预提费用分类合计',{key:1 for key in (
        'accrued_staff','accrued_marketing','accrued_admin','accrued_capex','accrued_acquisitions',
        'accrued_interest','accrued_advances','accrued_other')},'accrued_total')
    long_ok=check('长期应付款明细合计',{'content_payables':1,'sbc_payables':1,'capital_payables':1,'other_long_payables':1},'long_payables')
    finance_keys=('other_fin_noncurrent','other_fin_current','redemption','contingent','other_fin_detail')
    other_ok=False
    if all(k in values for k in finance_keys):
        delta=values['other_fin_noncurrent']+values['other_fin_current']-values['redemption']-values['contingent']-values['other_fin_detail']
        other_ok=delta==0;checks.append({'label':'其他金融负债明细合计','status':'matched' if other_ok else 'conflict','difference':delta})
        if not other_ok:errors.append('其他金融负债明细合计不一致')
    else:checks.append({'label':'其他金融负债明细合计','status':'unavailable','difference':None})
    share_ok=all(share_checks) and values.get('issued')==disclosure.get('issued_shares')
    basic=None;ex_treasury=None
    if share_ok:
        ex_treasury=values['issued']-values['treasury'];basic=ex_treasury-values['award_held']
        if basic<=0:
            share_ok=False;basic=ex_treasury=None;errors.append('股数扣减后非正数')
    elif all(share_checks):errors.append('股数与原始年度登记记录不一致')
    debt_keys=('borrow_noncurrent','borrow_current','notes_noncurrent','notes_current','lease_noncurrent','lease_current')
    debt=sum(values[k] for k in debt_keys) if all(k in values for k in debt_keys) else None
    net=debt-values['cash'] if debt is not None and 'cash' in values else None
    term=sum(values[k] for k in ('term_current','term_noncurrent')) if all(k in values for k in ('term_current','term_noncurrent')) else None
    blockers=list(BLOCKERS)
    if not share_ok:blockers.insert(0,'期末股数底稿不完整或勾稽不一致，暂停推导未摊薄基数')
    dilution_ok=all(dilution_checks) and 'options_average_strike' in values
    investment_ok=all(investment_checks) and 'listed_associates_fv' in values
    if not dilution_ok:blockers.insert(0,'期权或奖励底稿缺失／不一致，潜在稀释核验未通过；不能视为零稀释')
    if not investment_ok:blockers.insert(0,'投资分类底稿缺失／不一致，暂停采用投资分类汇总')
    if not all(other_asset_checks):blockers.insert(0,'其他金融资产分类缺失或不一致，暂停采用汇总；未假定对冲价值为零')
    if not all(eps_checks):blockers.insert(0,'年度EPS稀释底稿缺失或不一致，不能用缺项推定零稀释')
    if not all(tax_checks):blockers.insert(0,'递延税负债底稿缺失或不一致，不能用零税负代替')
    if not accrued_ok:blockers.insert(0,'流动应付款分类缺失或不一致，不能将缺失的其他索偿权视为零')
    if not long_ok or not other_ok:blockers.insert(0,'部分负债分类明细缺失或不一致，不能完成权益桥接')
    option_terms=audit_option_terms(disclosure,values,OPTION_BANDS[year])
    if option_terms['status']!='terms_reconciled':blockers.insert(0,option_terms['reason'])
    market_inputs=audit_year_end_inputs(year)
    moneyness=diagnose_moneyness(option_terms,market_inputs)
    ownership_rows=[]
    for key,name,_,outstanding_basis in SUBSIDIARY_OWNERSHIP[year]:
        value=values.get('ownership_'+key)
        valid=value is not None and 0<=value<=100
        ownership_rows.append({'entity':name,'group_equity_percent':value if valid else None,
            'outside_reported_percent':round(100-value,2) if valid else None,
            'basis':'原文标注按在外股份口径' if outstanding_basis else '原文集团权益比例，未标注在外股份脚注',
            'period':period,'source':disclosure['url']+'#page='+str(263 if year==2024 else 271),
            'status':'disclosed' if valid else 'unavailable','outside_equity_value':None})
    ownership_review={'status':'disclosed_subset' if all(r['status']=='disclosed' for r in ownership_rows) else 'partial',
        'rows':ownership_rows,'ready_for_valuation':False,
        'total_noncontrolling_value':None,
        'note':'仅列本轮核验的四家主要子公司，不是全部非全资实体。集团外比例＝100%－原文集团比例，精度沿用披露；不等于穿透到腾讯股东的最终经济比例。各公司比例不可相加，不乘集团DCF、净利润或账面少数权益推算价值。子公司持有的投资须与投资加回及外部权益扣款协调，防止重复计算；赎回权和未归属激励还须另行核对。',
        'limitations_source':disclosure['url']+'#page='+str(264 if year==2024 else 272)}
    associate_ok=investment_checks[-1] and 'listed_associates_fv' in values
    investment_bridge_review={
        'status':'pretax_basis_reconciled' if associate_ok else 'unavailable','currency':'CNY','period':period,
        'listed_book':values.get('listed_associates_book') if associate_ok else None,
        'listed_fair_value':values.get('listed_associates_fv') if associate_ok else None,
        'listed_fair_value_minus_book':values['listed_associates_fv']-values['listed_associates_book'] if associate_ok else None,
        'unlisted_book':values.get('unlisted_associates_book') if associate_ok else None,
        'unlisted_fair_value':None,'investment_disposal_tax':None,'after_tax_parent_value':None,'ready_for_valuation':False,
        'book_source':disclosure['url']+'#page='+str(216 if year==2024 else 224),
        'fair_value_source':disclosure['url']+'#page='+str(219 if year==2024 else 227),
        'tax_source':disclosure['url']+'#page='+str(230 if year==2024 else 238),
        'note':'上市联营公允价值与账面金额描述同一组直接及间接权益，差额只替换计量基础，不是新增投资。非上市账面值不是公允价值。账面金额不是投资税基，合并递延税也不能按比例分给这些投资；仍缺逐项持有主体、税基、处置／汇出路径及归母归属，不采用统一税率或假设免税。',
    }
    grant_keys=('grant_stock_price','grant_rf_low','grant_rf_high','grant_dividend_low','grant_dividend_high','grant_volatility_low','grant_volatility_high')
    grant_ok=all(k in values for k in grant_keys) and values.get('grant_stock_price',0)>0
    if grant_ok:
        grant_ok=all(0<=values['grant_'+name+'_low']<=values['grant_'+name+'_high']<=100
                     for name in ('rf','dividend','volatility'))
    grant_review={
        'status':'grant_date_only' if grant_ok else 'unavailable','measurement_basis':'grant_date',
        'stock_price_hkd':values.get('grant_stock_price') if grant_ok else None,
        **{name+'_percent':[values['grant_'+key+'_low'],values['grant_'+key+'_high']] if grant_ok else None
           for name,key in [('risk_free','rf'),('dividend_yield','dividend'),('expected_volatility','volatility')]},
        'ready_for_year_end_valuation':False,'source':disclosure['url']+'#page='+str(245 if year==2024 else 253),
        'note':'原文明确采用二项式模型，在各授予日计量。波动率参考公司股票平均每日交易价格波动；未披露可重建的样本窗口、年末更新值或逐批提前行权参数。以上不是年末参数，不取区间中点，不用于补齐年末估值。',
    }
    swap_liability=values.get('irs_noncurrent_liability') if year==2025 else None
    hedge_review={
        'status':'disclosed_components' if swap_ok else 'unavailable','period':period,'currency':'CNY',
        'current_asset':values.get('irs_current_asset') if swap_ok else None,
        'noncurrent_asset':values.get('irs_noncurrent_asset') if swap_ok else None,
        'asset_fair_value':swap_assets if swap_ok else None,
        'noncurrent_liability':swap_liability if swap_ok else None,
        'disclosed_asset_less_noncurrent_liability':swap_assets-swap_liability if swap_ok and swap_liability is not None else None,
        'other_mixed_asset_remainder':mixed-swap_assets if swap_ok else None,
        'notional':values.get('irs_note4_notional') if swap_ok else None,
        'net_equity_adjustment':None,'ready_for_valuation':False,
        'source':disclosure['url']+'#page='+str(170 if year==2024 else 177),
        'liability_note':('原2024年报此表未列负债行，保留未知；未拿2025年报比较栏回填零。' if year==2024
                          else '原2025年报单列非流动负债，非流动资产原文横线表示零；字段未通过核验时仍保留缺失。流动负债未单列，已披露项目差额不是完整对冲净调整。'),
        'note':'互换资产已包含于附注28衍生工具及其他，负债属于相关金融负债；明细不与合计重复加减。资产减已披露非流动负债仅核对已披露项目，不表示全部对冲、税后归母价值或估值净债务。名义本金及全年公允价值变动不是期末价值，加权对冲利率也不是员工期权无风险利率。',
    }
    other_assets_review={
        'status':'categories_reconciled' if all(other_asset_checks) else 'unavailable',
        'period':period,'currency':'CNY','ready_for_valuation':False,
        **{key:values.get('other_assets_'+key) if all(other_asset_checks) else None
           for key in ('treasury','derivatives','total','noncurrent','current')},
        'interest_swap_notional':values.get('interest_swap_notional'),
        'interest_swap_fair_value':None,'net_hedge_adjustment':None,
        'source':disclosure['url']+'#page='+str(226 if year==2024 else 234),
        'note':'计量分类和流动性分类描述同一组资产，不重复累计。附注4.1已单列互换资产负债，见下表；衍生工具及其他仍是更大范围的混合项。名义本金只说明合同规模，不能作为资产加回或债务扣除。未自动改变已有企业价值或融资小计。',
    }
    # Notes' carrying and fair values refer to the SAME outstanding obligations.
    # This signed difference replaces a basis, never creates another liability.
    notes_keys=('notes_current','notes_noncurrent','notes_fair_value')
    notes_book=sum(values[k] for k in notes_keys[:2]) if all(k in values for k in notes_keys[:2]) else None
    notes_delta=values['notes_fair_value']-notes_book if all(k in values for k in notes_keys) else None
    debt_basis_review={
        'status':'disclosed_adjustment' if notes_delta is not None else 'unavailable',
        'period':period,'currency':'CNY','notes_book':notes_book,
        'notes_fair_value':values.get('notes_fair_value'),'notes_fair_value_minus_book':notes_delta,
        'complete_equity_adjustment':None,'ready_for_valuation':False,
        'borrowings_basis':'原年报披露：借款账面金额近似公允价值；不是另行取得的逐笔报价',
        'borrowings_source':disclosure['url']+'#page='+str(250 if year==2024 else 258),
        'notes_source':disclosure['url']+'#page='+str(251 if year==2024 else 260),
        'note':'票据调整＝披露公允价值－账面金额；若采用公允价值，应用差额替换账面口径，不能把两项相加。此处仅核对该债项，不代表完整净债务或已完成普通股权益桥接。租赁、对冲资产负债、其他索偿权及与现金流的重叠仍需协调，未自动改动估值。',
    }
    rights_review={
        'option_year_end_fair_value':None,'award_year_end_fair_value':None,'ready_for_valuation':False,
        'option_grant_date_fv_hkd':values.get('options_grant_date_fv'),
        'award_grant_date_fv_hkd':values.get('awards_grant_date_fv'),
        'cash_settled_long_term_cny':values.get('sbc_payables') if long_ok else None,
        'cash_settled_current_cny':None,
        'cash_settled_policy_source':disclosure['url']+'#page='+str(157 if year==2024 else 164),
        'note':'权益结算工具披露的是授予日估值；现金结算负债采用报告期末公允价值，但只确认已取得服务对应的部分。长期现金结算余额属于长期应付款明细，不能再与该合计相加；其他应付款未单列其流动部分，保留未知。',
    }
    return {'status':'partial','period':period,'published_at':disclosure['published_at'],
        'content_hash':disclosure['hash'],'rows':rows,'checks':checks,'errors':errors,
        'share_status':'reconciled_basic' if share_ok else 'unavailable',
        'dilution_status':'movements_reconciled' if dilution_ok else 'unavailable',
        'investment_status':'categories_reconciled' if investment_ok else 'unavailable',
        'annual_eps_status':'reconciled_period_measure' if all(eps_checks) else 'unavailable',
        'tax_status':'reconciled_book_tax' if all(tax_checks) else 'unavailable',
        'current_claims_status':'categories_reconciled' if accrued_ok else 'unavailable',
        'option_terms':option_terms,'rights_value_review':rights_review,
        'year_end_pricing_inputs':market_inputs,'debt_basis_review':debt_basis_review,
        'other_financial_assets_review':other_assets_review,
        'grant_pricing_review':grant_review,'interest_swap_review':hedge_review,
        'investment_lookthrough_review':audit_investment_lookthrough(disclosure),
        'subsidiary_layer_review':audit_subsidiary_layers(disclosure),
        'option_moneyness_review':moneyness,'investment_bridge_review':investment_bridge_review,'ownership_review':ownership_review,
        'valuation_basis_date':period,'knowledge_cutoff':disclosure['published_at'],
        'needs_publication_date_shares':False,
        'period_note':'本项是以财年末为财务与股本基准、在年报公开后才可知的条件性重建；不是财年末当时即可交易的预测。披露前股本公告单独观察，不替换年末数据，也不作为年末DCF的额外前置条件。',
        'annual_eps_note':'母公司期权和奖励影响年度EPS加权分母，非全资子公司及联营奖励还影响归母利润分子；两种影响分开核验。年度利润扣减不代表期末权利公允价值，加权分母不代表年末实际稀释股数。',
        'tax_note':'已列示的递延税负债是账面分类及抵销关系，未推导统一税后投资价值。须核对具体投资税基、归属、处置／汇出路径和现金流重复；留存收益不能作为额外现金加回。',
        'dilution_note':('母公司期权与奖励变动已分别核验。' if dilution_ok else '期权或奖励数量核验未通过。')+'已授出未转交奖励含已归属未转交部分；信托持股不能再当成另一份奖励义务加总。原FCFF保留股权激励费用；须协调未来费用、现存权利及股份结算，不能既扣权利价值又重复增加稀释股数。授予日公允价值不代表期末未行权权利价值。',
        'subsidiary_awards_source':disclosure['url']+'#page='+str(247 if year==2024 else 255),
        'issued_ex_treasury':ex_treasury,'basic_period_end_shares':basic,'diluted_shares':None,
        'share_formula':'期末已发行股数 − 期末回购待注销股数 − 期末奖励计划持股；各项变动先独立勾稽，已注销股份不再扣一次',
        'share_note':'按年报基本EPS排除库存股和奖励计划持股的类别推导期末未摊薄基数；年末奖励持股已有证据，未使用EPS加权平均股数。仍待年末权利稀释及普通股权益价值核验，暂不作为DCF分母。',
        'share_policy_source':disclosure['url']+'#page='+str(199 if year==2024 else 207),
        'limitations_source':disclosure['url']+'#page='+str(264 if year==2024 else 272),
        'debt_book_subtotal':debt,'cash_net_book_subtotal':net,'term_deposits_book':term,
        'subtotal_note':'融资项目小计仅含流动及非流动借款、票据、租赁的账面金额；减现金小计仅减现金及现金等价物，不另减单列受限现金。未纳入其他索偿权，不是完整估值净债务。定期存款与票据公允价值另列，不自动加回或混合计量。',
        'valuation_net_debt':None,'common_equity_value':None,'valuation_shares':None,
        'ready_for_per_share':False,'blockers':list(dict.fromkeys(errors+blockers))}
