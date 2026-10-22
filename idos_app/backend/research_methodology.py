"""Shared research questions and argument contract, without inventing company facts."""
from financial_quality import build_financial_quality

TOPICS = [
    {'id': 'management', 'title': '管理层与资本配置', 'sections': ['管理层与公司治理'],
     'question': '关键人物的决策是否创造持续回报，哪些结果不能归功于他？',
     'required': ['人物实际职责和任期', '具体决策的背景、投入、目标与结果', '失败决策、代价及纠错', '承诺兑现与行业景气的归因区分', '激励、稀释、关联交易与接班组织'],
     'invalid_shortcut': '职位、奖项、身家或利润增长都不能单独证明管理能力。'},
    {'id': 'competition', 'title': '客户与竞争', 'sections': ['商业模式与价值链', '行业、竞争与市场边界'],
     'question': '客户为何选择它，替代品在什么条件下会赢？',
     'required': ['按产品和能力选择可比同行', '质量、成交价、促销、复购及情感共鸣的直接证据', '同地区、同期间、同产品和同分部口径', '渠道和供应链的单位经济', '短期热度与持续优势的反证'],
     'invalid_shortcut': '高标价、收入增长或粉丝数不自动证明定价权、壁垒或粘性；不能混用集团与分部数据。'},
    {'id': 'growth', 'title': '增长驱动', 'sections': ['产品、地区、渠道与经营驱动'],
     'question': '增长来自何处，哪些部分能够重复？',
     'required': ['销量、价格、结构、同店、新店、地区、汇率与并购贡献', '分部增量利润与投入', '新产品成功率的分母与成熟产品生命周期', '前瞻指引与已实现结果分开'],
     'invalid_shortcut': '收入不等于销量，管理层预期不等于事实，增长不能未经论证线性外推。'},
    {'id': 'financial', 'title': '盈利与现金质量', 'sections': ['财务质量与资本配置'],
     'question': '利润如何形成并转为现金，增长付出了什么代价？',
     'required': ['收入到毛利再到经营利润、税率与归母利润的桥接', '合并净利润到经营现金流的调整项', '存货、应收、应付和预收的变化原因', '一次性损益、租赁、股权激励及稀释', '项目回报与资本成本的可比依据'],
     'invalid_shortcut': '经营现金流大于净利润不能单独证明高质量；未取得的费用不视为零，金额比率不能代替现金流调节表。'},
    {'id': 'market_policy', 'title': '市场、政策与预期', 'sections': ['市场预期与研究分歧', '市场、政策与业务传导'],
     'question': '外部变化通过什么业务环节影响价值，市场价格已经要求了什么？',
     'required': ['产品需求、供给、替代与价格周期', '政策文件、发布主体、司法辖区、状态、生效日期', '公司实际业务暴露及销量、价格、成本、渠道传导', '公司响应、代价和观察指标', '固定其他参数的市场隐含预期及研究分歧'],
     'invalid_shortcut': '讨论、征求意见、发布、生效与执行不是同一状态；政策标题不直接证明盈利变动，新闻转述不替代官方原文。'},
]


def methodology_prompt(sections=None):
    topics = [t for t in TOPICS if not sections or any(s in sections for s in t['sections'])]
    lines = ['研究正文要解释原因、比较替代解释并联系价值；原文只作证据，不以改写摘录代替分析。',
             '运用矛盾分析：从需求、供给、组织和价格中选出可能决定价值的主要矛盾；给出支持与反对证据，不能预设矛盾双方重要性相同。运用实践检验：明确观察指标、期限和推翻条件，区分经营验证与股价涨跌；本轮没检索到不等于公司未披露。',
             '每条保留可定位的原始事实和 claim_type；mechanism/valuation_impact 是条件推论，不把推论写成已证实事实。',
             '可附 argument={question,mechanism,alternative_explanation,valuation_impact,watch,falsifier,fact_refs,importance}。',
             'fact_refs 仅引用本批已提供的证据编号。importance 为 decision_critical/material/context：按影响公司价值和改变判断的程度排序，不能按字段是否填满排序。',
             'argument 各项只解释该条已有证据；新增人物事件、同行数字或政策事实必须另写有独立引文的主张。未取得时写清可核实的研究缺口。',
             '区分支持证据、已发生反证和待验证的替代解释；不为正反平衡编造负面事实。']
    for topic in topics:
        lines += [topic['title'] + '：' + topic['question'], '需要：' + '；'.join(topic['required']), '禁用捷径：' + topic['invalid_shortcut']]
    return '\n'.join(lines)


def methodology_context(stock):
    return {'schema': 'research-methodology/1',
            'company': {k: stock.get(k) for k in ('code', 'name', 'report_date', 'financial_currency', 'is_financial')},
            'five_topics': TOPICS, 'financial_facts': build_financial_quality(stock),
            'rule': '计算卡是可复算的接口事实，不是已审计结果；因果结论需要原文及同口径同行/历史比较。'}
