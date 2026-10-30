from pathlib import Path
import json,re,csv,html,collections,hashlib,shutil,datetime
P=Path(__file__).resolve().parent
H=lambda x:html.escape(str(x if x is not None else ''))
R=json.loads((P/'runs.json').read_text())
D=json.loads((P/'inventory-logical.json').read_text())
C=json.loads((P/'inventory-conditional.json').read_text())
def nums(*a):
 out=[]
 for v in a:
  out.extend(range(v[0],v[1]+1) if isinstance(v,tuple) else [v])
 return [f'RUN-{v:04d}.txt' for v in out]
def evidence(*a):return nums(*a)
# Each mapping below is a reviewed action/terminal-result reference, not a DOM-presence assertion.
def setrow(x,status,ev,note,scope='8012 真实页面'):
 x.update(status=status,evidence=ev,note=note,verification_scope=scope)
for q in C['quiz']:
 D.append(dict(page='analysis',module='quiz',**q,data={},folds=['行业认知护照测试',q['group']],fieldContext=q['group'],section='行业认知',href=None,hidden=False,disabled=False,options=[],onclick=None,occurrences=[{'page':'analysis/quiz','ordinal':q['ordinal']}]))
# Keep only genuinely additional dynamic risk controls.
known={(x['page'],x['tag'],json.dumps(x.get('data',{}),sort_keys=True),x['label']) for x in D}
for q in C['risk']:
 k=('studio',q['tag'],json.dumps(q['data'],sort_keys=True),q['label'])
 if k in known:continue
 D.append(dict(page='studio',module='risk-dynamic',**q,folds=['组合风险预算/虚构演示动态行'],fieldContext='',section='risk',href=None,hidden=False,disabled=False,options=[],onclick=None,occurrences=[{'page':'studio/risk-demo','ordinal':q['ordinal']}]))
for due in [True,False]:
 D.append(dict(page='studio',module='forecast-dynamic',tag='button',id='',type='button',label='到期登记实际结果',data={},folds=['研究复盘', '已到期合成记录' if due else '未来合成记录'],fieldContext='已到期' if due else '未到期禁用',section='review',href=None,hidden=False,disabled=not due,options=[],onclick=None,occurrences=[{'page':'8027/studio/QA-forecast','ordinal':0 if due else 1}]))
for x in D:
 x['status']='未测试';x['evidence']=[];x['note']='清单已发现此入口，但没有足以确认该入口终态的独立浏览器操作证据；不按同组件其他入口自动判通过。';x['verification_scope']='未执行完整验收'
 pg=x['page'];lab=x['label'];tid=x.get('id','');data=x.get('data',{});fold=' / '.join(x.get('folds',[]));fc=x.get('fieldContext','');tag=x['tag'];href=x.get('href') or ''
 x['condition']=('条件出现 / 当前为隐藏或禁用；'+fold if x.get('hidden') or x.get('disabled') else fold or x.get('section') or '页面加载后')
 x['steps']=(f'进入 {pg}；满足“{x["condition"]}”；'+('打开并关闭此折叠区域，观察内容与状态' if tag=='summary' else f'定位“{lab}”并实际'+('输入/选择，明确提交后检查对应结果' if tag in ['input','textarea','select'] else '点击/使用，检查最终结果和后续操作')))
 x['expected']='当前公司、期间、币种与参数一致；反馈明确；不误写旧版本；后续操作可继续。'
 if tag=='svg':
  x['note']='图形已发现；仅可访问标题/数值或截图不足以证明悬停、缩放、键盘等全部交互已验证。'
 # Snapshot readers contain an intentionally hidden analysis form; ordinary analysis gets separate entries.
 if pg=='reports' and tid not in ['authUser','authPwd','authTab'] and (tid or tag=='span' or x.get('onclick') or data.get('data-v') or data.get('data-idx')):
  setrow(x,'不适用',evidence(622,816),'保存报告阅读状态中的隐藏分析表单；交互应在公司研究页面执行，那里另列测试项。','保存报告阅读状态')
  continue
 # Reversible navigation, tested separately in these route contexts.
 navlabels=['发现与估值','公司研究','组合风险','研究复盘','问题反馈','已保存报告','经济预测','全球政策','问题诊断']
 if pg in ['home','studio','economy','policy'] and tag=='a' and lab in navlabels and href.startswith('/'):
  base={'home':21,'studio':32,'economy':41,'policy':50}[pg];ix=navlabels.index(lab)
  ev=evidence(base+ix)
  if pg=='economy' and lab=='全球政策':ev+=evidence(178)
  setrow(x,'通过',ev,'已点击后核对目标路径和页面内容；经济预测→政策的早期等待误判经独立复测排除。')
 if pg=='home' and lab in ['机会雷达','智能估值']:setrow(x,'通过',evidence(30 if lab=='机会雷达' else 31),'锚点导航与目标区域可见。')
 if tag=='summary':
  candidates=[r for r in R if (r['page']==pg or (pg=='report' and r['page']=='reports')) and (r['action'].startswith('展开：') or r['action'].startswith('展开报告折叠：')) and r['action'].split('：',1)[-1]==lab]
  if candidates:setrow(x,'通过',[z['evidence'] for z in candidates],'实际展开并观察内容；报告另逐项收起。仅证明折叠行为，不代表其财务结论获独立核验。')
 if pg=='home':
  mp={
   'query':(evidence(170,179,444,445,446),'失败','正常名称/代码可取数；空输入未即时校验并清空原结果、发起长请求，见 BUG-06。'),
   'search':(evidence(170,179,444,446),'失败','正常实时取数可用；稳定页面空查询会进入请求和清空结果。'),
   'dataMode':(evidence(179,315,316),'通过','实时与样品分别标注；失败不冒充样品。'),
   'exampleBank':(evidence(179,356),'通过','建设银行 A/H 实时入口与公司对应。'),
   'exampleLiquor':(evidence(170,847,848),'通过','茅台实时入口；其他公司独立保留。'),
   'forceRefresh':(evidence(290,291,292),'通过','实际检查披露/年度更新；未把中报混入年报。'),
   'buildReport':(evidence(255,418,421,422,424),'通过','提交研究报告、读取新保存版本；非 AI 尝试的资料不足与完整报告分开呈现。'),
   'reportAI':(evidence(255,418),'通过','非 AI 与完整研究流程分别执行；不把非 AI 不完整尝试当完整报告。'),
   'a_years':(evidence(172,420),'通过','零年边界最终由业务层明确拒绝；没有静默改成5年。'),
   'a_peer_pe':(evidence(173),'通过','输入18后重算，PE对应变化；随后恢复。'),
   'a_peer_pb':(evidence(402,409),'通过','银行PB=0.9明确重算，并带入深度页。'),
   'advancedParams':(evidence(171),'通过','非法JSON有错误提示；其余结果保持可继续。'),
   'advancedExample':(evidence(316,318,329,330),'通过','虚构公司演示标记清晰；不允许当真实公司继续深度研究。'),
   'companyType':(evidence((434,440)),'通过','七种类型逐项切换；使用隔离虚构DEMO，模型适用性有区别。'),
   'cashflowBasis':(evidence((441,443)),'通过','三种现金流口径逐项选择，显示口径/缺口。'),
   'simulateTail':(evidence(320),'通过','仅假设性肥尾实验，有非真实概率标识。'),
   'calculate':(evidence(171,173,311,312,402),'通过','重算、非法参数及阻断请求后重试均执行；反馈恢复。'),
   'reset':(evidence(175,370),'通过','恢复本次接口数据和已应用假设；保存报告不随之重写。'),
   'export':(evidence(321,400),'通过','核验JSON实际生成并解析，检查公司与快照。'),
   'legacy':(evidence(330,403,409,410),'通过','真实银行带参数进入深度页；虚构样品明确拦截；返回恢复。'),
   'peerCodes':(evidence(176,177,840,846,847,848),'通过','空、异业、金融机构及三家普通企业实际请求；实际有效仅2家，未提供带入按钮。'),
   'fetchPeers':(evidence(176,177,846,848),'通过','列出样本口径和排除原因；不足三家保护可用。均值带入成功路径仍未覆盖。'),
   'scanCodes':(evidence(249,263),'通过','自选A/H两公司完成；空输入校验。'),
   'refresh':(evidence(249,263),'通过','自选雷达扫描后公司卡片对应；空输入可恢复。'),
   'limit':(evidence(274),'通过','显示5家上限切换；不宣称机会评分。'),
   'onlySaved':(evidence((274,277)),'通过','关注、过滤、取消本轮关注分别执行。'),
   'liquorTier':(evidence((841,845)),'通过','高端/次高端/区域逐项切换，过期渠道资料被提示，最后复位。'),
  }
  for fid in ['c_wholesale_price','c_factory_price','c_inventory_days','c_contract_liability_yoy','c_source','c_observed_at']:
   mp[fid]=(evidence((841,845)),'通过','隔离白酒样品输入合成渠道假设，核对日期/来源和三档结果，最后恢复。')
  for fid in ['enablePath','pathFunding','pathShares']+[f'pathFlow{i}'for i in range(5)]+[f'pathSource{i}'for i in range(5)]:
   mp[fid]=(evidence(318,319),'通过','隔离DEMO五年先负后正路径与融资/稀释依据；缺依据明确拦截。')
  if tid in mp:
   ev,st,note=mp[tid];setrow(x,st,ev,note,'8027 隔离合成输入' if tid.startswith('c_') or tid in ['liquorTier','companyType','cashflowBasis','advancedExample','simulateTail','enablePath','pathFunding','pathShares'] or tid.startswith('path') else '8012 真实页面')
  if lab=='从A股市场筛选候选':setrow(x,'阻塞',evidence(278,848),'实际发起后真实股票池来源SSL失败；未回退样品。不能验收市场成功扫描路径。')
  if lab in ['加入关注','打开公司研究']:
   if lab=='加入关注':setrow(x,'通过',evidence((274,277)),'真实腾讯加入/取消本轮关注，过滤结果对应。')
  if lab=='重新检查披露':setrow(x,'通过',evidence(291),'实际重新检查，并显示所发现的披露。')
  if lab=='核对年度数据更新':setrow(x,'通过',evidence(292),'仅准备可核对的更新；缺少可靠年度资料不硬替换。')
 if pg=='analysis':
  if tag=='span' and x.get('onclick'):
   m=re.search(r"value='([^']+)'",x['onclick']); codes=['600519','000858','300750','600036','601318','00700','03690','00939','601006','AAPL','MSFT','TSLA']
   if m and m[1] in codes:setrow(x,'通过',evidence(605+codes.index(m[1])),'实际点击该快捷公司项，核对输入框代码；仅验证选择入口，不代表12家公司均完成全量研究。')
  if data.get('data-idx') is not None:setrow(x,'通过',evidence(1,2,3,4,5,6,7,8,(377,394)),'十步导航及18次前后切换有独立实际记录；行业页内容问题另列 BUG-04。')
  if data.get('data-v'):setrow(x,'通过',evidence(314,418,421),'快速与完整模式实际执行；公司及结果对应。')
  mp={
   'codeInput':('通过',evidence(261,314,418,421),'空输入校验、阿里快速及腾讯完整分析分别执行。'),
   'fileInput':('失败',evidence(260,617,618,620,623),'有效TXT重试成功；损坏PDF明确报错；损坏DOCX被静默忽略，见BUG-03。'),
   'analyzeBtn':('通过',evidence(261,314,418,421,623),'明确提交后等待最终结果并核对公司；附件解析问题另列。'),
   'pdfBtn':('通过',evidence(401),'当前分析PDF实际生成、解析公司与版本。'),
   'btBtn':('通过',evidence(211,232),'进入历史回测并实际运行。'),
   'btRunBtn':('通过',evidence(211,232),'历史结果按年度显示；缺权益桥接不编每股值。'),
   'btModel':('通过',evidence(211,232),'DDM/DCF分别运行；DCF只得到企业层现金流研究，普通股每股DCF仍阻塞。'),
   'expandAllBtn':('通过',evidence(371),'实际全部展开研究步骤，后续可导航。'),
   'sGrowthOverride':('通过',evidence(404),'明确覆盖为0后重算；不把0当未填写。'),
   'sGrowth':('通过',evidence(404),'零增长覆盖结果已生成，基准与受压分开显示。'),
   'sWaccOverride':('通过',evidence(405),'覆盖零贴现率被明确拒绝，不输出无效结果。'),
   'sWacc':('通过',evidence(405),'零贴现率边界参数超范围明确提示。'),
   'sTerminalOverride':('通过',evidence(405),'明确覆盖状态与错误恢复；未证明所有终值边界。'),
   'sTerminal':('通过',evidence(405),'输入0参与联合边界测试；WACC先被拒绝，不视为单独验证全部终值边界。'),
   'kMilitary':('通过',evidence(407,408),'键盘调整后推演并复位。'),
   'kClimate':('通过',evidence(407,408),'键盘调整后推演并复位。'),
   'kEconomy':('通过',evidence(407,408),'键盘调整后推演并复位。'),
   'kellyExample':('通过',evidence(180,181),'空输入与教学示例实际计算；未把模拟胜率当真实概率。'),
   'expLoadBtn':('通过',evidence(355,372),'多职责研究实际启动并读取最终论点/资料缺口；不是所有观点均获证实。'),
   'dhCollectBtn':('通过',evidence(258,423),'实际采集并观察新闻结果；来源分类BUG-05另列。'),
   'dhKind':('失败',evidence(256,428),'类型过滤能用，但缺可辨识表单标签，见BUG-08。'),
   'dhDays':('失败',evidence(257,428),'90天过滤能用，但缺可辨识表单标签，见BUG-08。'),
   'authUser':('阻塞',evidence(229,426,427),'只测空凭据/焦点；未提供专用已登录测试账号，不使用个人资料。'),
   'authPwd':('阻塞',evidence(229,426,427),'未执行真实凭据登录；空输入与焦点已测。'),
  }
  if tid in mp:st,ev,nt=mp[tid];setrow(x,st,ev,nt,'8027隔离附件 + 8012页面' if tid=='fileInput' else '8012 真实页面')
  if tid in ['dhTitle','dhContent','dhDate','dhSource','dhUrl','dhMetric','dhValue','dhUnit','dhMDate']:
   setrow(x,'失败' if tid in ['dhDate','dhMDate','dhSource','dhMetric','dhValue','dhUnit'] else '通过',evidence(253,254,428),'空表单错误提示已测；未给生产证据库添加虚构财务事实。字段标签问题见BUG-08。')
  ve=data.get('data-ve');param=data.get('data-ve-param')
  if ve in ['model','apply','reset']:setrow(x,'通过',evidence((281,288)),'七个模型实际切换并重算，最后恢复默认；不能由此断言估值本身已独立审计。')
  if param:setrow(x,'未测试',evidence((281,288)),'模型切换时观察到此动态参数，但未对该参数逐项执行独立修改/边界并核对结果。')
  if ve in ['field','field-value','field-source','field-period','field-currency','user-supplied','supplement','discard-field']:
   setrow(x,'通过',evidence((207,210),(317,323),(338,341),(395,398),604),'真实草稿切换/刷新/公司隔离；新快照保存仅在8027明确标注的合成夹具执行。跨期/币种/未来期间拒绝，保存A未删除B。','8012真实草稿 + 8027隔离提交')
  if ve=='retry-drafts':setrow(x,'通过',evidence((824,831)),'同一未经改动组件在8033隔离浏览器夹具中验证保存/读取失败及重试；不是生产浏览器权限禁用测试。','8033 独立组件故障模拟')
  if lab.startswith('🧓'):setrow(x,'通过',evidence(248),'实际读取巴菲特咨询结果（缓存）。')
  for name,ids in [('查理·芒格',[205]),('本杰明·格雷厄姆',[247]),('彼得·林奇',[262]),('霍华德·马克斯',[273]),('史蒂芬·苏世民',[310]),('乔治·索罗斯',[313])]:
   if name in lab:setrow(x,'通过',evidence(*ids),'实际咨询并读取最终结果；区分缓存与本次AI结果，观点仍需核验。')
  if '阿斯沃斯·达莫达兰' in lab or '瑞·达利欧' in lab:setrow(x,'阻塞',evidence(293,354),'已实际调用，但专项证据不足，没有可支持的新判断；没有用虚构规则填满。')
  if lab in ['运行压力重算','复位','运行三维冲击推演']:
   setrow(x,'通过',evidence(182,183,(404,408)),'实际运行/边界/复位；教学预设路径与真实参数重算分开标注。')
  if lab in ['📝 行业认知护照测试','✕ 关闭','提交并评分','关闭']:
   setrow(x,'通过',evidence(296,297,(298,309)),'空答卷、十题各四选项、评分与关闭实际执行；不是投资胜率。')
  if x.get('module')=='quiz':
   n=int(re.search(r'\d+',x['group']).group()) if re.search(r'\d+',x['group']) else 0
   # Radio groups are zero based q0..q9.
   setrow(x,'通过',evidence(298+n),'该题四个选项均真实选择并检查互斥状态，随后评分/关闭。')
  if lab in ['调整估值假设','核对数据与来源','阅读公司报告']:setrow(x,'通过',evidence({'调整估值假设':373,'核对数据与来源':374,'阅读公司报告':375}[lab]),'摘要快捷入口实际跳转，目标区域可继续使用。')
  if lab in ['上一步','下一步']:setrow(x,'通过',evidence((377,394)),'18次逐步前后切换均核对当前步骤。')
  if lab in ['按假设推导仓位','填入教学示例'] or (not tid and tag in ['input','select','textarea'] and ('凯利' in lab or lab in ['盈利概率 p (%)','盈利情景净收益 u (%)','亏损情景损失 l (%)','共同持有期（月）','单标的仓位上限 (%)','组合损失预算 (%)','输入依据'])):
   setrow(x,'通过',evidence(180,181),'教学示例p55%、上涨20%、下跌20%：完整凯利50%、四分之一目标12.5%，再受仓位/预算约束；不是经校准胜率。')
  if lab in ['登录','注册','提交','取消']:
   setrow(x,'失败' if lab in ['登录','注册'] else '通过',evidence((229,231),426,427),'弹窗打开/空凭据/取消实际测；Tab逃出弹窗、Escape不关闭见BUG-07。真实登录成功路径阻塞另列。')
  if '升级 / 支付' in lab:setrow(x,'通过',evidence(231),'仅打开演示支付弹窗并关闭；未付款。')
 if pg in ['home','analysis','reports'] and (lab in ['AI 对话','收起','新对话','新建空白对话','重命名','删除会话','导出','发送','停止生成','重试上一条','聊天问题','历史对话','工具数据模式','允许AI按需读取当前页面研究输入','本次回答使用我确认保存的长期记忆']):
  if pg=='home':
   if lab=='重命名':setrow(x,'失败',evidence(226),'内置浏览器不支持prompt，重命名失败，见BUG-02。')
   elif lab=='删除会话':setrow(x,'阻塞',evidence(226),'不可恢复删除的最终动作按用户要求不执行。')
   elif lab in ['AI 对话','收起','新对话','导出','发送','聊天问题']:setrow(x,'通过',evidence((222,228)),'空消息/明确无财务测试问题、最终回复、导出与新对话实际执行。')
  else:
   setrow(x,'未测试',[],'此共享对话组件在首页完成部分实操；本页面上下文尚未逐项验证，不把共享组件首页结果自动复制为通过。')
 if pg=='studio':
  mp={
   'inspect':(9,'通过','实际诊断，结果列表与无AI行为可见。'),
   'riskExample':(15,'通过','虚构组合明确标识，计算结果与独立预算约束一致；后退串值另列。'),
   'riskInput':(219,'通过','非法JSON有提示，演示恢复后可继续。'),
   'importRisk':(219,'通过','非法JSON与101%现金拒绝，恢复演示后可计算。'),
   'calculateRisk':(221,'通过','目标仓位预算约束独立复算；空组合/非法现金有反馈。'),
   'freeze':(344,'通过','过去日期拒绝，未来测试判断双击只存一条；到期结果登记按钮另列BUG-02。'),
   'fThesis':(280,'失败','导航后退时风险DEMO值串入研究复盘静态表单，见BUG-01。'),
   'fMetric':(280,'失败','后退后错误恢复其他模块值。'),
   'fPeriod':(280,'失败','后退后错误恢复其他模块值。'),
   'fPrediction':(280,'失败','后退后错误恢复权重等其他模块值。'),
   'fTolerance':(280,'失败','后退后错误恢复权重等其他模块值。'),
   'fSource':(280,'失败','后退后错误恢复风险情景标题。'),
   'fVersion':(280,'失败','后退后错误恢复风险假设说明。'),
   'fDue':(344,'通过','过去日期拒绝，未来合成判断只保存一次；仅8027合成记录。'),
   'fEvaluation':(344,'通过','合成预测评价标准随记录保存。'),
   'fSnapshot':(344,'通过','合成测试快照保存为复盘输入，非真实财务数据。'),
   'saveFeedback':(250,'通过','空文本拒绝，明确标注测试反馈实际保存。'),
   'feedbackCategory':(250,'通过','测试反馈选择并保存；未独立逐个类别遍历。'),
   'feedbackText':(250,'通过','QA复现说明保存；原财务不修改。'),
   'memoryText':(346,'通过','仅8027明确合成偏好，未触碰真实个人资料。'),
   'memoryConfirm':(345,'通过','未确认明确拒绝；确认后隔离保存。'),
   'saveMemory':(346,'通过','隔离确认保存后显示记录；真实长期记忆未改。'),
   'inspectionEnabled':(348,'通过','仅隔离巡检设置保存，原8012设置保持不变。'),
   'inspectionMinutes':(347,'通过','零值拒绝，5–10080分钟约束提示；随后保存有效隔离设置。'),
   'saveInspection':(348,'通过','隔离有效设置保存并显示；无AI自动写财务。'),
   'reportCode':(233,'通过','实际建设银行载入并生成研究证据报告。'),
   'reportMode':(233,'通过','使用实时载入，并区分隔离样品；未遍历所有异常。'),
   'loadReport':(233,'通过','实际载入银行并继续生成。'),
   'buildReport':(233,'通过','银行报告生成与已保存版本读取。'),
   'addEvidence':(349,'通过','空主张/来源拒绝；隔离合成待核验证据加入与移除，未写真实财务。'),
   'exportReport':(416,'通过','Markdown实际下载可读取，公司和版本对应。'),
   'exportSnapshot':(417,'通过','完整JSON实际下载解析，公司与快照对应。'),
   'printReport':(429,'阻塞','点击已唤起原生打印预览，但自动化无法完成预览及存PDF核验；原生下载PDF入口另测。'),
  }
  if tid in mp:
   n,st,note=mp[tid];setrow(x,st,evidence(n),note,'8027隔离 + 8012独立页面观察' if tid.startswith('f') or tid.startswith('memory') or tid.startswith('inspection') or tid in ['freeze','saveMemory','saveInspection','addEvidence'] else '8012 真实页面')
  if tid in ['eSection','eTopic','eClaim','eSource','eDate','eMechanism','eVariable','eIndicator','eFalsifier']:
   setrow(x,'通过',evidence(212,349,350),'空校验及隔离合成待核验证据表单填写、加入、移除已执行；不是对实际证据真实性背书。','8027 隔离合成证据')
  if data.get('data-field') or x.get('module')=='risk-dynamic':setrow(x,'通过',evidence(15,(216,221),855),'实际演示载入、增删行、JSON恢复及计算；未逐字段覆盖所有金融边界。')
  if lab in ['＋ 添加持仓','＋ 添加情景']:setrow(x,'通过',evidence(216,217,218),'动态增加/移除输入行并确认其余行仍保留。')
  if lab=='导出具体开发任务':setrow(x,'通过',evidence(412,414),'其中一条诊断任务实际下载，任务对应其案例；其他具体案例按钮未逐个下载。')
  if lab=='查看已保存版本':setrow(x,'通过',evidence(415),'读取保存报告且展示历史版本。')
  if lab in ['安排开发','继续修改','暂缓','拒绝','确认已解决'] or lab.startswith('准备候选：'):
   setrow(x,'阻塞',[],'会改变现有问题决策或准备代码/启用候选；本轮不修改已有功能或工程决策，最终动作未执行。')
 if pg=='economy':
  if data.get('data-macro-country') is not None or data.get('data-macro-metric') is not None or data.get('data-macro-tab'):
   setrow(x,'通过',evidence((185,200)),'中美×GDP/CPI×四视图16组合实际切换；各自期间和资料缺口可见。')
  if data.get('data-macro-history'):
   candidates=[r for r in R if r['page']=='economy' and r['action'].startswith('读取统计历史') and lab in r['action']]
   if candidates:setrow(x,'通过',[z['evidence']for z in candidates],'实际读取此保存历史统计版本；没有把最新数据覆盖进历史版本。')
  if tid=='reloadMacro':setrow(x,'通过',evidence(325),'读取已采集结果并观察资料时点；不是对来源实时性的承诺。')
  if lab in ['乐观复苏','温和衰退','滞胀','加息紧缩','宽松刺激']:
   setrow(x,'通过',evidence(16+['乐观复苏','温和衰退','滞胀','加息紧缩','宽松刺激'].index(lab)),'各教学情景实际应用并计算，传导是条件假设，不是因果预测。')
  if tid in ['macroGdp','macroCpi','macroRate','macroFx','macroScenarioRun','macroScenarioReset']:
   setrow(x,'通过',evidence((16,20),325),'五预设带入、计算及重置；GDP99%边界被拦截；未认证宏观传导系数。')
  if tid in ['macroReportBuild','macroReportRead','macroReportExport']:setrow(x,'通过',evidence(201,206),'报告生成、读取及Markdown实际下载，正文存在且来源/假设可见。')
 if pg=='policy':
  if tid=='refresh':setrow(x,'通过',evidence(259),'实际刷新官方目录，显示各来源/缺口。')
  if tid=='country' or data.get('data-kind'):
   setrow(x,'通过',evidence((565,603)),'13国家×3类别39组合实际选择，空目录如实显示；不证明所有国家均有资料。')
  if tid in ['question','previous-policy'] or lab in ['阅读正文并研究（AI）','读取两份原文并对照（AI）','打开已保存研究','打开已有研究','美国 · 已保存案例']:
   setrow(x,'通过',evidence(214,251,252,326),'美联储原文研究、保存阅读、两份原文对照实际执行。非美国其他目录没有逐份开展AI研究。')
 if pg=='report':
  rw=data.get('data-rw');bc=data.get('data-business-control')
  if rw in ['company','version','reload'] or data.get('data-rw-version-choice'):
   setrow(x,'通过',evidence(168,294,295,425,(814,816)),'腾讯/阿里/银行选择及刷新目录、最新尝试、最近可复核独立终态核对；旧版本未随新报告改变。')
  if rw=='export-scope' or data.get('data-rw-format'):
   setrow(x,'通过',evidence(169,174,224,(835,839)),'主/完整范围及HTML/PDF/Word实际下载；文件结构和公司/版本核对，PDF仅抽页目视。')
  if rw in ['wait-continue','wait-leave']:setrow(x,'未测试',[],'发现慢请求时条件按钮，但未独立执行该等待状态的两条分支。')
  if tag=='a' and href.startswith('#'):
   if lab.startswith(tuple(f'{n}.'for n in range(1,9))) or lab in ['经营模型','SWOT / TOWS','补充公开资料','来源与核验']:
    setrow(x,'通过',evidence((447,458)),'12目录逐项点击，核对命名空间后的实际目标节点可见；不以href字符串直接当DOM id。')
   if lab=='查看依据与反方':setrow(x,'通过',evidence((459,461)),'三个决定性问题链接实际点击，打开相应依据区域。')
  if lab.startswith('查看 ') and lab.endswith(' 的原始论证') and tag=='button':
   # Only Tencent-specific strategy premise links were individually executed.
   if any('策略假设' in f and any(k in f for k in ['腾讯','PaaS','组织与人才','核心游戏','跨界竞争者'])for f in x.get('folds',[])):
    setrow(x,'通过',evidence((462,469)),'腾讯八个交叉引用逐项点击并核对正确SWOT原始论证。')
  if re.match(r'^(S|W|O|T|SO|WO|ST|WT) 已有可审阅观点',lab):setrow(x,'通过',evidence((265,272)),'腾讯八类策略概览实际打开并阅读；其他公司的每条策略仍须独立核验。')
  if bc=='businessVersions':setrow(x,'通过',evidence(555),'隔离经营版本选择/刷新恢复，保存版本ID一致。','8027 隔离合成经营模型')
  if bc in ['businessCalculate','businessSave'] or data.get('data-business-export'):
   setrow(x,'通过',evidence(528,549,550,551,555,(835,837),856),'独立合成期望值核算；缺原文拒绝；双击保存只有一个新增版本；导出包含所选经营版本。','8027 隔离合成经营模型')
  if lab=='按当前成本反推盈亏平衡状态':setrow(x,'通过',evidence(849,856),'反推后旧结果失效，明确重算得盈亏平衡量50、利润0，不自动提高成熟利润。','8027 隔离合成经营模型')
  if '经营模型' in fold and tag in ['input','textarea','select'] and bc!='businessVersions':
   # Every business numeric provenance field and nine canvas fields was filled before save+reload.
   setrow(x,'通过',evidence((470,555),556,560),'此字段在隔离完整经营夹具中实际填写；三状态/批次/市场来源逐项输入，保存并恢复。只证明UI与合成条件算例，不代表腾讯真实单位经济。','8027 隔离合成经营模型')
  if lab in ['增加一个经营批次','移除此批次']:
   setrow(x,'通过' if lab=='增加一个经营批次' or '成熟状态' in fold else '未测试',evidence(529,535,541,547,548),'三个状态均增加批次；只实际移除第二个成熟批次并确认第一批保留，其他状态移除不自动视为覆盖。','8027 隔离合成经营模型')
  if tag=='select' and lab=='敏感性模型':setrow(x,'通过',evidence((850,854)),'阿里PE/PS/DDM/PEG/PB逐项切换；选择模型与HKD差额图一致。')
  if tag=='svg':setrow(x,'未测试',evidence(528,856),'图表数值、币种与截图已核对；没有逐项验收所有悬停/缩放/键盘交互，不按图表全交互通过。')
 # Additional individual browser replays after coverage reconciliation.
 if tag=='summary':
  matches=[r for r in R if r['page']==pg and (r['action']=='补测折叠 '+lab or (r['action'].startswith('逐项折叠 ') and r['action'].endswith(' / '+lab))) and r['status']=='通过']
  if matches:setrow(x,'通过',[r['evidence'] for r in matches],'逐项真实展开后检查内容可读；仅证明展开行为，金融内容未自动独立核验。')
 if pg=='analysis' and lab in ['调整本次假设','核对原始数据']:
  model_name=re.match(r'([A-Z/]+)', next((f for f in x.get('folds',[]) if re.match(r'^[A-Z/]+[0-9]',f)),''))
  if model_name:
   m=model_name[1]
   if lab=='调整本次假设':ev=[r['evidence']for r in R if r['action']=='概览卡片点估值复核 '+m and r['status']=='通过']
   else:ev=[r['evidence']for r in R if r['action'].startswith('概览卡片 '+m) and r['action'].endswith(' / 核对原始数据')]
   if ev:setrow(x,'通过',ev,'实际操作此卡片：点估值编辑标题/字段对应目标模型；分布模型按设计可以保持不变，有明确提示。' if lab=='调整本次假设' else '此卡片的数据按钮实际打开当前快照审计字段与来源。')
 if pg=='analysis' and (re.match(r'^调整 .* 假设$',lab) or lab in ['查看数据来源','查看可用模型']):
  m=lab[3:-3].strip()
  ev=[r['evidence']for r in R if (r['action']=='缺口区点估值复核 '+m or r['action']=='缺口区快捷操作 '+lab) and r['status']=='通过']
  if ev:setrow(x,'通过',ev,'实际点击；快捷编辑点估值模型与分布选择分开，不能用分布选择不变误判按钮失败。')
 if pg=='analysis' and tid in ['recomputeBtn','resetParamsBtn']:
  setrow(x,'不适用',evidence(421),'当前新估值编辑器挂载后隐藏旧按钮；新组件apply/reset已经独立测试。旧降级渲染兼容分支未执行。')
 if pg=='analysis' and lab in ['＋ 存入证据库','＋ 记录']:
  setrow(x,'通过',evidence(253 if lab=='＋ 存入证据库' else 254),'实际空表单提交校验；有效新增真实公司证据未用合成财务事实冒填，因此成功保存内容路径另属未覆盖。')
 if pg=='studio' and x.get('module')=='forecast-dynamic':
  setrow(x,'失败' if not x['disabled'] else '通过',evidence(564 if not x['disabled'] else 344),'已到期记录点击后prompt不受支持，无法录入。' if not x['disabled'] else '未到期的实际结果登记保持禁用；没有提前登记未来结果。','8027 隔离合成复盘记录')
 if pg=='report' and '经营模型' in fold and tag in ['input','textarea','select'] and bc!='businessVersions':
  values=['期间交易量','每笔净收入','每笔变动成本','期间固定费用','初始现金投入','每年经营期间数','每期维护投入','每期税费','每期营运资金占用','期间交易容量上限','扩容前交易量上限','每次扩容增加交易容量','每次扩容增加固定费']
  canvas=['客户细分','价值主张','渠道','客户关系','收入来源','关键资源','关键活动','关键合作伙伴','成本结构']
  market=['目标客户数量','每客户在测算期间购买次数','每次净收入','可服务比例（0至1）','目标市场份额（0至1）','渠道或产能收入上限']
  ev=[]
  if fc in canvas:ev=evidence(512+canvas.index(fc),555)
  elif '三 · TAM' in fold:
   ev=evidence(521+market.index(fc),528,555) if fc in market else evidence(527,528,555)
  else:
   stage=0 if '当前状态' in fold else 1 if '盈亏平衡条件' in fold else 2 if '成熟状态' in fold else None
   if stage is not None:
    cohort='分批次跟踪' in fold
    if fc in values:
     index=values.index(fc)
     ev=evidence(([530,536,542][stage]+index) if cohort and index<5 else ([471,484,498][stage]+index),555)
    else:ev=evidence([535,541,547][stage] if cohort else [470,497,511][stage],555)
   else:ev=evidence(470,528,555)
  x['evidence']=ev
 # Specific non-interactive anchors and blocked conditions are left explicit.
 if tag=='a' and href.startswith(('http://','https://')) and x['status']=='未测试':
  x['note']='未逐个在浏览器打开此具体目标链接，也未独立核对全部原文/页码；不能把链接存在当作来源验证通过。'
# Add scenario-only coverage not represented by stable controls. All five statuses are explicit.
SC=[]
def scenario(title,status,ev,result,scope='8012 真实页面'):
 SC.append(dict(id=f'SC-{len(SC)+1:03d}',title=title,status=status,evidence=evidence(*ev),result=result,scope=scope))
scenario('核心流程：腾讯完整真实研究→保存报告→导出→旧版本恢复','通过',[418,421,422,424,425],'新报告30512288…与旧1e2…分开；真实财务未填合成值。')
scenario('补充字段→保存新快照（零值）→来源追溯→其他草稿保留','通过',[(338,341)],'故障后重试，A提交后B保留；仅隔离非真实财务字段。','8027 隔离合成提交')
scenario('草稿跨字段、公司切换和刷新恢复','通过',[207,208,209,317,322,604],'真实页面未经提交草稿不参与估值，其他字段不被删除。')
scenario('草稿跨期间、财报币种、报价币种及来源类型隔离','通过',[(817,823)],'明确的A25/A24/B25/CNY/HKD/source范围相互隔离。','8033 未修改组件独立浏览器夹具')
scenario('草稿本地保存、读取、删除失败及重试','通过',[(824,834)],'写失败保留内存、重试持久化；清A保留B；已有值7不被草稿99覆盖。','8033 未修改组件独立浏览器夹具')
scenario('直接禁用生产浏览器存储权限','阻塞',[324],'用户禁止权限变更；CDP前置脚本接口不支持，改用独立组件夹具；不冒充生产整页实测。')
scenario('补充负值、跨期、未来期及币种不一致','通过',[(395,398)],'均明确拒绝，不将输入混入计算。','8027 隔离')
scenario('真实财务已有字段不被补充覆盖','通过',[832],'后来的快照已有FCFF7，草稿99未应用。','8033 合成夹具')
scenario('加载中切换公司及错误请求后恢复','通过',[430,445,446,311,312],'最后页面显示最后输入的腾讯，阻断请求后可继续；不是穷举全部竞态。')
scenario('浏览器后退保持模块表单隔离','失败',[215,279,280],'新载入不串值；风险演示→首页→后退，复盘表单串值。BUG-01')
scenario('登录弹窗Tab与Escape','失败',[426,427],'Tab逃到背景链接；Escape不关闭。BUG-07')
scenario('证据库表单标签可辨识性','失败',[428],'日期/筛选/指标等缺可关联label。BUG-08')
scenario('损坏DOCX解析反馈','失败',[617,618],'静默忽略，仍显示估值完成；未说明附件正文未解析。BUG-03','8027 隔离损坏文件')
scenario('损坏PDF失败后有效TXT重试','通过',[619,620,623],'明确保留上次结果及失败提示，换有效TXT后完成。','8027 隔离附件')
scenario('空公司输入不破坏当前研究','失败',[444,433],'未即时校验，清空结果进入网络请求；此前“默认建行”假说已撤回。BUG-06')
scenario('腾讯行业认知币种提示一致','失败',[2],'已有ECB换汇与HKD模型，行业卡仍称CNY估值/未经核验换汇。BUG-04')
scenario('证券时报来源类型','失败',[423],'新闻来源证券时报网被标为券商。BUG-05')
scenario('聊天重命名、到期复盘登记','失败',[226,563,564],'两入口均调用不受支持prompt；到期记录已在隔离环境构造。BUG-02')
scenario('未来复盘双击防重复、过去日期拒绝','通过',[343,344],'明确合成判断；双击只新增一条，未来实际结果按钮禁用。','8027 隔离')
scenario('组合风险约束独立算例','通过',[15,219,220,221],'预算2%/损失40%=5%仓位上限；非法JSON和101%现金拒绝。')
scenario('经营三状态独立算例与保存恢复','通过',[528,549,551,555,856],'利润2000/0/5000，贡献40，现金近似1700/-300/4700；市场SOM80万。','8027 明示合成数据')
scenario('跨年度市场规模不硬连','通过',[527,528],'2026市场与2028目标不直接拼；明确同年度2026才生成受供给约束SOM。','8027 明示合成数据')
scenario('银行模型适用性及报告阅读','通过',[179,399,409,621,622],'普通FCFF/EV不适用，PB-ROE/RIM/PB可用；通用经营UE不适用。')
scenario('阿里模型有缺口时其他功能可用','通过',[314,815,816,850,854],'5模型及报告/敏感性/导出可用，DCF/EVEBITDA/SOTP缺口明确。')
scenario('腾讯历史DDM研究','通过',[211,232],'按期展示历史研究，不冒称策略收益率或投资胜率。')
scenario('腾讯历史普通股每股DCF','阻塞',[232],'权益桥接、税基/归属/少数权益与稀释口径仍不完整；未硬算，不用最新数回填。')
scenario('阿里DCF、EV/EBITDA、SOTP可靠口径','阻塞',[815,816],'营运资本/租赁/少数权益等桥接未完整；能显示缺口不等于模型可计算。')
scenario('达利欧、达莫达兰独立研究新判断','阻塞',[293,354],'实际请求终态专项证据不足；没有把本地规则当模型成功。')
scenario('真实A股市场池扫描成功路径','阻塞',[278],'上游SSL错误；自选扫描另外通过。')
scenario('至少3有效同行的均值/中位数带入','阻塞',[847,848],'3个白酒代码实际仅2个合格；带入按钮没有出现，未造第3个样本。')
scenario('六页面1440及768实际窗口布局','通过',[(357,368)],'12截图使用实际内宽确认，无全页横向溢出；不包含全部弹窗的窄屏穷举。')
scenario('HTML/PDF/Word主/完整范围实际下载','通过',[169,174,224,(835,839)],'文件可解析，公司/版本对应；PDF54页与32页各抽首/中/末目视。')
scenario('PDF每页排版及Word办公软件渲染','未测试',[],'PDF只抽页；Word仅结构与文字/表格解析，未在Microsoft Word逐页打开。')
scenario('原生打印→PDF最终落盘','阻塞',[429],'已唤起原生预览，当前自动化无法操作最终保存。')
scenario('登录成功及登录后账户专属操作','阻塞',[229],'无专用测试账号；未读取个人资料或修改账号权限。')
scenario('真实支付、不可恢复删除、外发和权限变更','阻塞',[231],'按用户要求只检查入口和提示，不执行最终动作。')
scenario('诊断候选准备/激活/回滚和问题决策写入','阻塞',[162,412,414],'会改已有功能或现有决策，本轮不执行；任务导出已实测。')
scenario('中美宏观16组合与5情景','通过',[(16,20),(185,200),201,206,325],'切换与计算完整；报告实际生成、读取、导出，来源时点可见。')
scenario('政策39过滤与美联储原文/对照研究','通过',[251,252,326,(565,603)],'国家/类型过滤全部执行；AI原文研究仅实测美国，不把其他国家空目录算数据已覆盖。')
scenario('策略补全AI按钮的全部勾选分支','未测试',[],'未逐项执行S/W/O/T勾选和所有重新生成分支；已保存策略阅读与交叉引用单独验证。')
scenario('全部外部来源、页码与财务数值独立审计','未测试',[374,413],'只核对部分原始接口记录和来源展示；完整独立审计、估值真值、全部页码定位无法据此确认。')
scenario('其他桌面浏览器、手机真机与屏幕阅读器','未测试',[],'当前内置浏览器和两种窗口宽度；没有独立Chrome/Safari、真手机与读屏实测。')
scenario('源码完整性与补充回归','通过',[],'266业务文件测试前后哈希不变；288前端+775后端+28升级=1091测试通过；不替代浏览器覆盖。','代码哈希与自动化补充')
# IDs and statistics are finalized only after all inventory rows have a status.
for i,x in enumerate(D,1):x['test_id']=f'UI-{i:04d}'
counts=collections.Counter(x['status']for x in D)
scount=collections.Counter(x['status']for x in SC)
(P/'coverage-matrix.json').write_text(json.dumps(D,ensure_ascii=False,indent=2))
(P/'scenario-matrix.json').write_text(json.dumps(SC,ensure_ascii=False,indent=2))
with (P/'coverage-matrix.csv').open('w',encoding='utf-8-sig',newline='')as f:
 w=csv.writer(f);w.writerow(['编号','页面/模块','元素','入口名称','元素ID/绑定','父区域/条件','字段上下文','隐藏','禁用','测试步骤','预期结果','状态','验证环境','实际结果/限制','证据','出现位置'])
 for x in D:w.writerow([x['test_id'],x['page'],x['tag'],x['label'],x['id'] or json.dumps(x.get('data',{}),ensure_ascii=False),x['condition'],x.get('fieldContext',''),x.get('hidden',False),x.get('disabled',False),x['steps'],x['expected'],x['status'],x['verification_scope'],x['note'],';'.join(x['evidence']),json.dumps(x['occurrences'],ensure_ascii=False)])
ST=['通过','失败','阻塞','不适用','未测试']
assert all(x['status']in ST for x in D+SC)
assert all((P/e).exists()for x in D+SC for e in x['evidence'])
summary={'logical_controls':len(D),'actual_browser_tested_controls':counts['通过']+counts['失败'],'control_status_counts':dict(counts),'scenario_cases':len(SC),'scenario_status_counts':dict(scount),'browser_observation_records':len(R),'automated_tests':{'frontend':288,'backend':775,'upgrade':28,'total':1091},'confirmed_issue_groups':8,'business_files_compared':266,'business_files_changed':0}
(P/'test-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
CSS='''body{margin:0;background:#f4f7fc;color:#17243a;font:15px/1.7 system-ui,-apple-system,sans-serif}main{max-width:1240px;margin:32px auto;padding:30px;background:white;border:1px solid #dfe5ee;border-radius:16px}h1{font-size:29px}h2{margin-top:32px;font-size:21px;color:#11213a}h3{margin-top:25px;font-size:17px}a{color:#245fe5}table{border-collapse:collapse;width:100%;margin:14px 0;font-size:13px}th,td{border:1px solid #dce4ee;padding:9px;vertical-align:top;text-align:left}th{background:#edf2f9;position:sticky;top:0}td{overflow-wrap:anywhere}.muted{color:#66758a}.note{background:#eff5ff;border-left:4px solid #2461eb;padding:14px}.warn{background:#fff5e9;border-left:4px solid #dc8e18;padding:14px}.bad{color:#bd2440}.ok{color:#087d50}.stats{display:flex;gap:10px;flex-wrap:wrap}.stats span{padding:12px;border:1px solid #dce4ee;border-radius:10px;background:#f7f9fc}input,select,button{font:inherit;padding:8px;border:1px solid #bbc9dd;border-radius:7px}img{max-width:100%;border:1px solid #dce4ee}details{margin:10px 0;border:1px solid #dce4ee;padding:12px;border-radius:8px}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap}nav a{margin-right:18px}@media(max-width:800px){main{margin:8px;padding:14px}table{font-size:12px}.scroll{overflow:auto}h1{font-size:23px}}'''
def elinks(es):return ' '.join(f'<a href="{H(e)}">{H(e)}</a>'for e in es)
# Searchable full control inventory, includes untested rather than hiding them.
rows=''.join(f'''<tr data-status="{H(x['status'])}"><td>{x['test_id']}<br>{H(x['page'])}<br>{H(x['tag'])}</td><td><b>{H(x['label'])}</b><br>{H(x.get('fieldContext',''))}<br><small>{H(x['id'] or x.get('data',{}))}</small></td><td>{H(x['condition'])}<br>隐藏:{H(x.get('hidden',False))} / 禁用:{H(x.get('disabled',False))}</td><td>{H(x['steps'])}<br><i>预期：{H(x['expected'])}</i></td><td><b>{x['status']}</b><br>{H(x['verification_scope'])}<br>{H(x['note'])}</td><td>{elinks(x['evidence']) or '无终态实操证据'}<details><summary>出现位置</summary>{H(x['occurrences'])}</details></td></tr>'''for x in D)
(P/'coverage-matrix.html').write_text(f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>IDOS 全功能覆盖矩阵</title><style>{CSS}main{{max-width:1800px}}</style><main><h1>IDOS 功能与按钮覆盖矩阵</h1><p><a href="report.html">返回测试报告</a> · <a href="coverage-matrix.csv">下载CSV</a> · <a href="coverage-matrix.json">完整JSON及选择器/出现位置</a></p><p class="warn">这是发现清单与验收状态，不是“全部测完”的声明。<b>{len(D)}项</b>，通过{counts['通过']}、失败{counts['失败']}、阻塞{counts['阻塞']}、不适用{counts['不适用']}、未测试{counts['未测试']}。同一处理逻辑和字段上下文跨快照去重，具体出现位置全部保留；不同阶段/字段/父区域分别列项。共享模块只记录实际验证的公司/环境，不能自动推为全部场景通过。</p><p><label>搜索 <input id="q" placeholder="编号、按钮、公司、字段、证据"></label> <label>状态 <select id="status"><option value="">全部</option>{''.join(f'<option>{s}</option>'for s in ST)}</select></label> <span id="shown"></span></p><div class="scroll"><table><thead><tr><th>编号/页面</th><th>入口/绑定</th><th>出现条件</th><th>步骤/预期</th><th>结论/边界</th><th>证据</th></tr></thead><tbody>{rows}</tbody></table></div></main><script>const q=document.getElementById('q'),s=document.getElementById('status'),r=Array.from(document.querySelectorAll('tbody tr'));function filter(){{let n=0;for(const t of r){{const ok=(!s.value||t.dataset.status===s.value)&&(!q.value||t.textContent.toLowerCase().includes(q.value.toLowerCase()));t.hidden=!ok;if(ok)n++;}}document.getElementById('shown').textContent='显示 '+n+' / '+r.length+' 项';}}q.addEventListener('input',filter);s.addEventListener('change',filter);filter();</script></html>''')
# The issue register has evidence and precise replay instructions, no code mutations.
issues=[
 dict(id='BUG-01',severity='P1',category='状态异常 / 潜在错误结果',title='浏览器后退把风险演示值恢复进研究复盘表单',impact='研究与升级中心；复盘论点、指标、目标期、预测值、容忍误差、来源、版本字段',steps='全新进入/studio → 载入虚构组合演示 → 点击顶部发现与估值 → 浏览器后退 → 查看研究复盘表单；重复一次。',expected='风险输入只回到风险表单；未填写的复盘字段保持空白。',actual='论点出现DEMO-A、指标消费、目标期中国、预测/误差40、来源消费共同下行等风险模块值。全新加载不会串；后退稳定复现两次。刷新可清除。',repro='2次稳定复现；独立新加载对照不复现',ev=evidence(213,215,279,280)+['risk-back-review-crossfill.png'],suggest='优先排查动态表单与浏览器历史自动恢复的字段匹配；使用稳定表单名称/身份并显式限定恢复范围。先加后退隔离验收再改实现，计算公式不需变化。'),
 dict(id='BUG-02',severity='P1',category='阻断使用',title='内置浏览器不支持prompt，复盘到期登记和聊天重命名失败',impact='研究复盘登记实际结果；AI对话历史重命名',steps='聊天生成QA测试回复后点击重命名；在8027隔离库加载明确标注的到期合成复盘记录，点击到期登记实际结果。',expected='出现可操作输入界面，输入与取消均有反馈；已有记录不受影响。',actual='均抛出prompt() is not supported；到期登记不能完成。IAB已确认；没有推断Chrome/Safari同样失败。',repro='两个入口分别复现',ev=evidence(226,563,564)+['chat-rename-error.png'],suggest='将原生prompt替换为项目风格一致的可访问输入弹窗，保留原保存逻辑与取消行为；测试空值、取消、重复点击、失败重试。'),
 dict(id='BUG-03',severity='P2',category='错误输入未反馈',title='损坏的DOCX附件被静默忽略，仍显示分析完成',impact='公司分析的Word补充附件；已实测快速分析',steps='8027隔离分析页输入601939，上传测试专用损坏DOCX，点击快速分析，等待终态；对照损坏PDF及有效TXT重试。',expected='明确说明Word正文解析失败，允许换文件重试；不能让用户误以为附件被用于研究。',actual='页面保留文件名并显示估值完成，没有解析失败提示；响应只有upload_note文件名。源码DOCX读取异常返回空串，与PDF错误处理不同。PDF损坏会明确提示，TXT重试成功。',repro='隔离快速流程复现1次，源码路径佐证；完整分析损坏Word未另测',ev=evidence(617,618,619,620,623),suggest='附件解析结果应区分空正文、格式错误和成功；保留前一结果并显示附件状态，不能静默吞掉解析错误。'),
 dict(id='BUG-04',severity='P2',category='展示错误',title='腾讯行业认知页仍显示旧币种/汇率提示',impact='深度分析第4步，当前PE与估值带定位',steps='00700完整分析 → 摘要核对CNY财报/HKD估值及ECB换汇 → 第4步行业认知。',expected='各模块使用同一快照币种与已核对汇率状态；不能同时宣称已换汇和未经换汇。',actual='摘要显示1CNY=1.176806HKD、来源ECB、日期2026-10-28；行业页仍说估值为CNY、报价HKD、未经核验换汇，并隐藏当前PE。',repro='旧版本与本轮新完整分析均观察到',ev=evidence(2,421)+['issue-industry-currency.png'],suggest='行业展示读取统一快照币种/汇率元数据，移除过时判断；只修展示上下文，不改估值公式。'),
 dict(id='BUG-05',severity='P2',category='来源标识错误',title='证券时报网被归入券商来源',impact='数据记录新闻/研报的可信度来源类别',steps='00700 → 数据记录 → 采集/读取证券时报网来源新闻 → 查看可信度标记。',expected='媒体类型与券商研究分开，保留真实来源名；来源类型不等于内容已获证实。',actual='证券时报网显示可信度：券商。data_hub.py先匹配泛词“证券”，使后面的证券时报媒体名单无法命中。',repro='保存记录及新页面稳定可见',ev=evidence(423)+['issue-news-credibility.png'],suggest='优先精确匹配机构/媒体名单，再使用保守兜底；未知保持未知，不把名称包含证券当券商。'),
 dict(id='BUG-06',severity='P2',category='状态异常 / 输入校验',title='首页空查询清空原结果并发起长请求',impact='发现与估值搜索、研究连续性',steps='载入并等待明确DEMO/真实结果完成 → 清空公司输入 → 点击获取数据并估值或回车。',expected='立即显示公司必填提示，保留当前研究，按钮可继续使用。',actual='清空结果并进入长网络加载，最终来源失败才提示；没有即时必填校验。早期“自动默认为建行”观察受初始加载影响，已撤回，不作为缺陷。',repro='稳定页面独立复现；非初始化状态',ev=evidence(163,433,444),suggest='在发请求/清空结果前做空输入校验；与深度分析现有空输入提示一致。'),
 dict(id='BUG-07',severity='P2',category='体验 / 可访问性',title='登录弹窗焦点可逃到背景，Escape无法关闭',impact='键盘用户、登录与注册弹窗',steps='打开登录 → 从用户名开始连续Tab → 密码、提交、取消后再次Tab；按Escape。',expected='焦点留在弹窗，Escape关闭并回到触发按钮。',actual='Tab进入背景研究与升级中心链接；Escape后弹窗仍在。未用真实账号登录。',repro='一次焦点轨迹及Escape独立检查',ev=evidence(426,427),suggest='增加弹窗语义、焦点约束、Escape及关闭后焦点恢复，保留原账号逻辑。'),
 dict(id='BUG-08',severity='P2',category='体验 / 可访问性',title='证据记录筛选、日期及指标字段缺关联标签',impact='数据记录表单键盘及辅助技术可辨识性',steps='第10步数据记录 → 观察筛选、日期、指标/数值/单位输入的可访问名称及label关联。',expected='每一项有明确、持续可读的标签，不能只依靠占位符或内部ID。',actual='dhKind、dhDays、dhDate、dhMDate缺关联label；指标/来源/单位多依赖placeholder，数值名泛化。',repro='DOM与实际键盘/可访问快照可稳定检查',ev=evidence(428),suggest='补充可见label与for/id关联，明确日期与数值口径；不改变数据字段或业务行为。'),
]
(P/'issues.json').write_text(json.dumps(issues,ensure_ascii=False,indent=2))
issuehtml=''.join(f'''<section id="{i['id']}"><h3>{i['id']} · {i['severity']} · {H(i['title'])}</h3><p><b>类别：</b>{H(i['category'])}；<b>影响：</b>{H(i['impact'])}</p><table><tr><th>复现步骤</th><td>{H(i['steps'])}</td></tr><tr><th>预期</th><td>{H(i['expected'])}</td></tr><tr><th>实际</th><td>{H(i['actual'])}</td></tr><tr><th>稳定性</th><td>{H(i['repro'])}</td></tr><tr><th>证据</th><td>{elinks(i['ev'])}</td></tr><tr><th>建议</th><td>{H(i['suggest'])}</td></tr></table></section>'''for i in sorted(issues,key=lambda z:({'阻断使用':0}.get(z['category'],1 if '错误' in z['category'] else 2 if '状态' in z['category']else 3),z['id'])))
scenariohtml=''.join(f'<tr><td>{x["id"]}</td><td>{H(x["title"])}</td><td>{x["status"]}</td><td>{H(x["scope"])}<br>{H(x["result"])}</td><td>{elinks(x["evidence"])}</td></tr>'for x in SC)
perpage=collections.defaultdict(collections.Counter)
for x in D:perpage[x['page']][x['status']]+=1
pagehtml=''.join(f'<tr><td>{H(pg)}</td><td>{sum(c.values())}</td>'+''.join(f'<td>{c[s]}</td>'for s in ST)+'</tr>'for pg,c in perpage.items())
report=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>IDOS 全功能实际使用测试报告 · 2026-10-29</title><style>{CSS}</style><main><h1>IDOS 全功能实际使用测试报告</h1><p class="muted">测试日：2026-10-29 · 本地Mac / 内置浏览器 · 分支HomeBoy · 报告版本1</p><nav><a href="#result">结论与数字</a><a href="#issues">问题清单</a><a href="#flows">流程结果</a><a href="#limits">未覆盖与阻塞</a><a href="coverage-matrix.html">完整覆盖矩阵</a></nav>
<h2 id="result">结果与验收边界</h2><p class="warn"><b>发现8组可复现产品问题，其中2组P1、6组P2。本轮未修改业务代码、公式、默认参数或已有功能。</b>主要真实研究流程可用，但不是全量验收通过：仍有明确未测试和被阻塞入口。不能把这份报告理解成“所有按钮都已验证”。</p><div class="stats"><span>发现入口 {len(D)}</span><span>实际验收 {counts['通过']+counts['失败']}</span>{''.join(f'<span>{s} {counts[s]}</span>'for s in ST)}<span>原始浏览器记录 {len(R)}</span></div><p>“实际验收”=有操作与结果判断的通过+失败条目；阻塞单列，即使曾点击尝试也不计成功覆盖。不适用和未测试不计通过。入口数量是按页面/处理逻辑/字段上下文归一后的清单条目，并非独立业务模块数；同一原生折叠与动态数值来源重复较多，不能用条目通过率代替核心风险判断。{len(SC)}个跨入口场景另见下表，不与UI入口相加。{len(R)}条记录含输入、等待、终态、复测和重复开合，不冒称{len(R)}个独立功能。</p><p>完整逐项步骤、条件、预期、环境、状态和证据：<a href="coverage-matrix.html">可搜索覆盖矩阵</a> / <a href="coverage-matrix.csv">CSV</a> / <a href="coverage-matrix.json">JSON</a>。初始静态214项见<a href="inventory-initial.json">起始清单</a>；运行中新增条件入口，全部保留于<a href="inventory-final-structured.json">结构化DOM清单</a>、<a href="inventory-conditional.json">条件清单</a>，不是凭印象补按钮。</p><div class="scroll"><table><thead><tr><th>模块</th><th>总数</th>{''.join(f'<th>{s}</th>'for s in ST)}</tr></thead><tbody>{pagehtml}</tbody></table></div>
<h2>测试环境和数据</h2><ul><li>正常服务8012：原进程与配置保持。A股：601939建设银行、600519贵州茅台；H股：00939建设银行、00700腾讯、09988阿里。12个快捷公司按钮全部点击核对代码，但不代表12家公司均完成全量研究。</li><li>真实来源：页面实际取得的AKShare/东方财富接口、公开年报/中报与ECB汇率元数据。测试日行情可能随后改变，报告证据使用各次快照时间。腾讯财报2025-12-31原币CNY，估值HKD；本轮快照ECB日期2026-10-28。阿里采用2026-03-31财年，不与腾讯财年混合。</li><li>固定快照：已保存腾讯1e2…、阿里e376…及其他历史版本。新完整腾讯报告30512288e859793657441f0cb4680ef65dca3f6cce04eaf3bba1c9d947782f0f在本轮生成；旧报告重新读取未被新报告覆盖。报告行情时间与当前行情分开。</li><li>8027隔离环境：同一业务源码，独立SQLite研究库；只复制一份公开研究报告作为页面壳。所有经营数值、预测、记忆、附件异常均明确QA合成，不写入8012真实财务；保存的合成经营版本80257a24b60a4d0189e3fcac612e9387。未生成任何腾讯真实单位经济结论。</li><li>8033独立组件夹具：<a href="fixtures/draft-storage.html">草稿存储测试页</a>使用未改动的草稿组件，通过依赖注入模拟本地存储失败；与生产整页验证分开。没有变更浏览器权限。</li><li>测试附件：无财务事实的TXT、刻意损坏DOCX/PDF；上传仅8027隔离运行。未读取无关个人资料、密码、个人财务或执行外发。</li></ul>
<h2>测试产生的记录与环境清理</h2><p>正常8012服务保留本轮从公开数据生成的新腾讯研究报告（305…及较早不完整尝试）、银行证据报告、宏观报告、美联储原文研究/对照、明确标注的QA反馈与聊天记录，以及一份没有填造财务值的阿里空经营版本（0343f4ba…）。这是功能测试产生的新记录，不会重写原报告。未执行不可恢复删除；如后续需要清理，应只针对本轮明确标记记录。真实公司的未提交测试草稿已检查/清理，没有把QA草稿当已核验财务。</p><p>8027隔离应用与8033组件测试服务在测试后关闭；其证据和独立脚本保留。8012原服务保持运行。8035仅用于本机查看这份测试报告，文件也可脱离服务直接打开。</p><h2 id="issues">问题清单与修复优先级</h2><p>顺序按阻断使用→错误结果/标识→状态异常→体验；P1优先做最小兼容修复，回归本文案例。已知历史DCF数据缺口单独列为阻塞，不冒充可以靠改公式修复的Bug。</p>{issuehtml}
<h2 id="flows">核心流程和跨入口场景</h2><p>真实路径：输入腾讯→取数→七个模型分别切换重算→来源/币种→完整研究→保存305…→HTML/PDF导出→重新读取旧版1e2…。补充数据保存使用8027隔离流程，真实页面只测试未经提交草稿，避免为了测试修改真实财务。不能把这两条路径合并宣称“生产财务已补齐”。</p><div class="scroll"><table><thead><tr><th>编号</th><th>场景</th><th>状态</th><th>结果/环境</th><th>证据</th></tr></thead><tbody>{scenariohtml}</tbody></table></div>
<h2>金融专家视角：尚未解决的可靠性问题</h2><p>本轮没有发现足够证据支持修改估值公式。当前主要风险在证据完备性与跨模块语义一致，而非“能出数字就正确”。</p><ul><li><b>企业价值与普通股价值：</b>当前腾讯DCF/EV结果仍为有条件研究，净债务、非经营投资税后归属、少数权益和稀释未完全审计；历史普通股每股DCF继续保留缺口。阿里DCF、EV/EBITDA、SOTP同理，不能将缺项按零扣减。</li><li><b>样本倍数：</b>实际白酒三候选只有两家符合标签/时点条件，禁止带入是正确保护。即便凑齐三家，也要核对会计范围、普通股分母和TTM/全年，不能把样本均值叫行业合理倍数。</li><li><b>金融企业：</b>银行现金与负债有经营属性，通用现金转化/OCF减资本开支指标应保持低权重或明确不适用；虽然专用模型入口已区分，报告通用财务质量栏目仍容易被误读，建议后续做金融机构专用解释。</li><li><b>概率表达：</b>已观察到模拟分位数与投资胜率分开；凯利教学输入明确未经校准。没有对未来回报概率、历史收益回测或宏观传导系数做独立统计认证。</li><li><b>披露与行情时点：</b>报告保留生成时数据是必要行为；财报更新发现不等于新财务已整合。界面应继续突出“已发现/已提取/已核验/已应用”的区别。</li></ul>
<h2>布局、导出和验证证据</h2><p>六页面各1440px及768px实际内宽截图共12张；主报告/完整报告均做实际下载。Word检查ZIP结构、段落和表格，尚未在办公软件逐页验排版；PDF抽取正文并各检查首/中/末页，不宣称所有页均已检查。</p><p><a href="verified-narrow.jpg">窄屏页面联系图</a> · <a href="export-pdf-samples.jpg">PDF抽页联系图</a> · <a href="download-validation.json">旧报告导出核验</a> · <a href="full-export-and-fixture-validation.json">完整导出和组件副本哈希核验</a> · <a href="business-export-validation.json">合成经营版本导出核验</a></p><details><summary>查看PDF抽页样张</summary><img src="export-pdf-samples.jpg" alt="腾讯隔离合成报告与阿里报告的首中末页抽查"></details><p>合成经营导出文件均有QA-only前缀，只供测试，不能当腾讯投资报告。宏观Markdown导出文本、银行JSON、当前分析PDF等均保留在本目录。正式报告本身没有拷贝个人资料。</p>
<h2 id="limits">未测试、被阻塞及无法独立核验</h2><ul><li><b>全部未测试入口已在矩阵逐项保留：</b>包括具体外链原文、逐字段边界、共享聊天组件在其他页面的状态、停止/重试聊天、策略重新生成勾选分支、报告慢请求继续/离开等。不能因其他入口正常就默认这些通过。</li><li><b>账户和破坏性动作：</b>没有专用已登录测试账号；真实支付、永久删除、外发、权限修改、候选激活/回滚不执行最终动作。这些入口不按通过统计。</li><li><b>数据源：</b>A股真实市场池扫描SSL失败；腾讯历史普通股DCF、阿里若干模型、两位专家专项研究受可靠资料缺口限制；未造数据或跨年回填。</li><li><b>独立核验边界：</b>页面数值/单位/版本一致性检查不等于财报审计。尚未逐个打开所有来源、核验全部页码、最终归母份额/税基、公司真正单位经济、历史成交和回报。没有可靠参照的项目明确保留无法独立核验。</li><li><b>环境：</b>原生打印预览无法完成自动保存；没有真手机、独立Safari/Chrome、读屏器、浏览器存储权限禁用整页测试。两种宽度不能替代所有设备兼容性。</li></ul><p class="note">本轮交付的是有证据的测试报告和完整发现清单的状态归档。由于仍有{counts['未测试']}个UI入口未测试，不能给出“全量功能验收通过”。建议修复8组缺陷后，优先续测这些未覆盖入口，而不是重复已通过的折叠开合来提高数字。</p>
<h2>补充回归与完整性</h2><p>前端288、后端775、升级28，共<b>1091项自动化测试通过</b>，与浏览器覆盖独立统计。首次后端命令少PYTHONPATH导致一个导入失败，按项目路径修正后775通过，记录全部保留；不是用后端测试替代UI验收。业务266文件前后哈希无变化，未做Git提交/推送。</p><p><a href="business-code-integrity.json">业务文件完整性</a> · <a href="logs/frontend-tests.log">前端测试日志</a> · <a href="logs/backend-tests-path.log">后端测试日志</a> · <a href="logs/upgrade-tests.log">升级测试日志</a> · <a href="test-summary.json">机器可读统计</a></p><h2>复现记录索引</h2><p><a href="execution-ledger.html">{len(R)}条浏览器原始观察索引</a>包含阶段观察及终态；原采集时“未测试”表示尚未审核，不作为本报告结论，最终以覆盖矩阵和场景矩阵为准。启动等待、节点定位/打印工具限制、错误自动化选择器已与真实缺陷分开。RUN-0969等早期快捷模型断言错误地期待分布选择随点估值编辑变化，已按明确的点估值/分布分离设计逐项复核（RUN-0991至1004），撤回这些误判，未把它们都记成产品错误。</p><p class="muted">报告与独立脚本仅写入IDOS审查报告/2026-10-29-全功能测试。当前工作区原本有未提交修改；“未改业务文件”只指本轮测试前后对比，不表示Git工作区干净。</p></main></html>'''
(P/'report.html').write_text(report)
rawrows=''.join(f'<tr><td>{r["id"]}</td><td>{H(r["page"])}</td><td>{H(r["action"])}</td><td>{H(r["expected"])}</td><td><a href="{r["evidence"]}">打开原始观察</a></td></tr>'for r in R)
(P/'execution-ledger.html').write_text(f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>浏览器观察索引</title><style>{CSS}</style><main><h1>{len(R)}条浏览器观察索引</h1><p><a href="report.html">返回报告</a>。阶段观察不等于独立测试用例；实际结论以覆盖矩阵为准。</p><table><thead><tr><th>记录</th><th>页面</th><th>操作</th><th>当时预期</th><th>证据</th></tr></thead><tbody>{rawrows}</tbody></table></main></html>')
(P/'logs').mkdir(exist_ok=True)
for f in ['frontend-tests.log','backend-tests.log','backend-tests-path.log','upgrade-tests.log']:
 src=Path('/tmp/idos-fullqa-20261029')/f
 if src.exists():shutil.copy2(src,P/'logs'/f)
if (P/'macro-report-export.html').exists():(P/'macro-report-export.html').rename(P/'macro-report-export.md')
print(json.dumps(summary,ensure_ascii=False,indent=2))
