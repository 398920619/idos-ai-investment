"""Source-backed AI policy research, with implications explicitly marked as hypotheses."""

WARSH = 'https://www.federalreserve.gov/newsevents/speech/files/warsh20261116a.pdf'
JEFFERSON = 'https://www.federalreserve.gov/newsevents/speech/jefferson20261113a.htm'
BTOS = 'https://www.census.gov/newsroom/press-releases/2026/btos-june-18.html'
ENERGY = 'https://www.iea.org/reports/key-questions-on-energy-and-ai/executive-summary'
BLS = 'https://www.bls.gov/productivity/'

SCENARIOS = [
    ('生产率提升，收益广泛分享', '真实产出增长持续加快，劳动市场仍接近充分就业。',
     '跟踪生产率能否在多个行业持续改善，以及实际工资和就业能否同步受益。', WARSH+'#page=6'),
    ('产出增加，就业调整滞后', '部分岗位被替代，就业摩擦可能推高失业率，尽管实际 GDP 增长仍较强。',
     '同时跟踪行业产出、招聘、职业转换和失业持续时间。', WARSH+'#page=7'),
    ('投入回报落空', '前期资本开支和资产估值上升后，回报落空可能拖累需求、投资和就业。',
     '跟踪企业削减预算、订单撤回、利用率和现金回收。', WARSH+'#page=7'),
]

INDUSTRIES = [
    ('算力与半导体','芯片与内存随实际部署受益','供给释放、客户自研和降价可能压制毛利',
     '已交付算力、利用率、同类芯片成交价、库存与客户集中度','销量、价格、库存资金',ENERGY),
    ('云与数据中心','训练和推理增长推动可计费需求','并网拖延、闲置设备及折旧影响回报',
     '已投产容量、已签约负荷、利用率、增量收入／资本开支','资本开支、折旧、营运利润率',ENERGY),
    ('电力与电网设备','供电、变压器及输配电建设可能获新增需求','容量合同取消、限价和无法回收的投入',
     '并网进度、实际负荷、合同期限、受监管资本回收','销量、资本开支、资本回报',ENERGY),
    ('企业软件与专业服务','自动化提高每工时产出，付费应用可能扩大','席位压缩、捆绑降价、推理与审查成本',
     '付费用户、留存、质量调整后每任务成本、推理成本','净留存、价格、毛利率',BTOS),
    ('金融及保险','文档处理、反欺诈与辅助服务可能降低单位成本','错误损失、合规与数据治理成本可能抵消节约',
     '每笔作业成本、坏账或误报率、内控事件、实际节约','费用率、风险成本、资本占用',BTOS),
    ('制造与物流','质检、排产和维护可能提升良率和设备利用率','试点难推广，需改造产线并承担组织成本',
     '良率、停机时间、单位能耗、部署后总成本','单位成本、资本开支、库存',BTOS),
    ('医疗与生命科学','资料整理、影像辅助和研发筛选可能节省工时','临床验证、合规、责任和集成成本',
     '实际部署、经验证的准确率、工作流节约和支付覆盖','费用、研发投入、商业化时点',BTOS),
    ('消费、零售与媒体','需求预测、客服和内容制作可能提高效率','内容同质化、流量入口变化、获客与版权成本',
     '促销后单位毛利、转化、获客成本、版权投诉与重复购买','收入增速、销售费用率、复购',BTOS),
]


def briefing():
    return {
        'title':'AI 对增长、就业和行业利润的影响',
        'as_of':'2026-11-23',
        'speech': {'date':'2026-11-16','speaker':'美联储主席 Kevin Warsh',
                   'type':'主席讲话 · 情景讨论',
                   'summary':'近期生产率表现较强，结构性突破尚待数据确认。讲话用不同路径讨论未来几年 AI 对生产率、增长和就业的影响。',
                   'source':WARSH},
        'scenarios':[{'name':n,'mechanism':m,'check':c,'source':s} for n,m,c,s in SCENARIOS],
        'macro': [
            {'title':'短期投资和供给约束','body':'数据中心投资提高部分设备及电力需求。杰斐逊在11月13日讲话中提到，新增科技需求已推高部分依赖同类投入的产品成本。跟踪设备价格、电力交付与核心PCE。','source':JEFFERSON},
            {'title':'中长期生产率与就业','body':'跟踪单位工时产出、单位劳动成本、实际工资和行业就业。使用不同年份及行业验证生产率改善的广度，区分劳动生产率和全要素生产率。','source':BLS},
            {'title':'名义增长、利率与偿债','body':'实际增长和物价共同决定名义GDP。若投资需求先升、生产率后到，资金成本与成本压力可能先上行。若供给改善，则分开检验降价、税基扩大和再融资成本。','source':WARSH},
        ],
        'observations':[
            {'title':'企业采用','body':'美国人口普查局 2026-06-18 发布企业 AI 补充调查，涵盖行业、企业规模和应用任务。实际使用与计划采用分开看，问法变化处标注断点。','source':BTOS},
            {'title':'电力与算力','body':'IEA 报告把并网、设备供给和融资列为数据中心扩张的条件。项目管线和机构情景需与实际投产和用电分开。','source':ENERGY},
        ],
        'industry':[{'name':n,'upside':u,'risk':r,'watch':w,'dcf':d,'source':s}
                    for n,u,r,w,d,s in INDUSTRIES],
        'company': '按公司和分部登记证据。核对已实现 AI 收入、经质量调整的实际节约、推理与人工审查成本、部署投入及增量现金流。确认可比口径前，保留为估值情景变量。',
        'examples': [
            {'name':'英伟达 · 算力收入', 'period':'FY2027 Q3 · 截至 2026-10-25',
             'fact':'公司披露数据中心收入 1,076 亿美元，同比增长 110%。',
             'check':'分部增长支持当前需求较强的观察。情景同时检验客户自研、量价回落及供给增加。单一供应商收入的增速不作为全行业预测。',
             'source':'https://nvidianews.nvidia.com/news/nvidia-announces-financial-results-for-third-quarter-fiscal-2027/'},
            {'name':'微软 · 投入及现金回收', 'period':'FY2027 Q1 · 2026-10-28 披露',
             'fact':'业绩电话会披露资本开支 452 亿美元，并提到部分第三方容量交付延迟。',
             'check':'这是公司披露的资本开支口径。检查租赁与现金资本开支的差异、投产节奏及云收入兑现，测算增量自由现金流。',
             'source':'https://www.microsoft.com/en-us/investor/events/fy-2027/earnings-fy-2027-q1'},
        ],
        'decision_source':'https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm',
        'ai_called':False,
    }
