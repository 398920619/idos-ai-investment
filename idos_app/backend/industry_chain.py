"""产业链深度分析（主营业务拆解 + 未来高发展业务及领袖 + 上中下游产业链）。

设计要点：
- 对少数「已建知识库」的旗舰公司（优先腾讯 00700，用户明确点名），输出经过人工梳理的
  主营业务拆解、未来高增长业务及业务领袖、上中下游产业链结构。
- 对任意被分析标的，按行业关键词套用「通用产业链骨架」，给出上中下游与典型玩家，
  并明确标注这是框架性提示（非实时数据、需个股调研补充）。
- 所有内容均为结构性知识，前瞻性判断标注为「判断/推测」，不构成买卖建议。

WARNING：以下业务占比、负责人等为公开资料整理的近似框架，可能随时间变化，
请以下方标注的「核对来源」（年报分部报告、官方新闻稿、IR 材料）为准。
"""
import re

# ---------------------------------------------------------------------------
# 旗舰公司知识库（curated）
# ---------------------------------------------------------------------------
CHAIN_DB = {
    "00700": {
        "company": "腾讯控股",
        "ticker": "00700.HK",
        "summary": "以微信/QQ 社交关系链为底盘，游戏+广告+金融科技与企业服务三轮驱动的平台型公司。",
        "business_lines": [
            {"name": "本土游戏", "share": "约 22% 营收", "note": "《王者荣耀》《和平精英》等长青 IP，受版号节奏与新游上线影响。"},
            {"name": "国际游戏", "share": "约 9% 营收", "note": "Level Infinite 发行；《PUBG Mobile》、Supercell、Riot 股权与分成；海外是高增长方向。"},
            {"name": "社交网络", "share": "约 19% 营收", "note": "微信/QQ 虚拟道具、音乐（TME）、文学（阅文）、视频会员等。"},
            {"name": "网络广告", "share": "约 17% 营收", "note": "微信朋友圈、视频号、小程序、腾讯广告联盟；视频号加载率提升是关键增量。"},
            {"name": "金融科技及企业服务", "share": "约 32% 营收", "note": "微信支付/理财通 + 腾讯云（IaaS/PaaS）+ 企业微信/腾讯会议/腾讯文档。"},
            {"name": "投资组合（其他收益）", "share": "波动项", "note": "持有美团、京东、拼多多、Sea、Epic 等股权，公允价值变动与分红影响利润。"},
        ],
        "growth_engines": [
            {"name": "视频号（短视频+直播电商）", "leader": "微信事业群（张小龙团队）", "why": "广告库存与电商闭环加载率仍低，是未来 2-3 年最确定的变现增量；判断货币化率提升将直接增厚利润。"},
            {"name": "混元大模型 + AI 应用", "leader": "AI Lab / 腾讯云智能（张正友等研究体系）", "why": "以「元宝」App 与内部提效（广告投放、游戏美术、客服）切入；判断 AI 是未来 3-5 年核心杠杆，先增效后增收。"},
            {"name": "国际游戏（品类扩展）", "leader": "IEG 国际 + Level Infinite", "why": "《三角洲行动》《暗区突围》海外、射击品类突破；海外游戏增速显著高于本土，是第二曲线。"},
            {"name": "小程序与微信生态商业化", "leader": "微信事业群", "why": "交易佣金、广告、SaaS 订阅随商家渗透率提升而稳定增长，护城河来自关系链。"},
            {"name": "云与产业互联网", "leader": "腾讯云", "why": "混元大模型赋能政企客户，行业云（金融、医疗、政务）稳增；受资本开支与价格战影响利润率。"},
            {"name": "金融科技（理财通/保险代销）", "leader": "FiT 金融科技线", "why": "支付笔数稳健、财富管理 AUM 增长；监管合规是主要约束而非需求。"},
        ],
        "upstream": [
            "内容/IP：自研工作室（天美/光子/魔方）、代理与股权 IP（Riot、Supercell、拳头）、音乐版权（TME）、文学（阅文）",
            "算力与云基础设施：自建数据中心、GPU（高端 GPU 受出口管制，依赖国产替代/租赁）、CDN 网络",
            "渠道与分发：应用宝、微信/QQ 流量入口、苹果/安卓应用商店（抽成议价）",
            "支付清算网络：银联/网联、银行通道、备付金合规体系",
        ],
        "midstream": [
            "微信/QQ 社交平台（13 亿+ 月活，关系链护城河）",
            "游戏发行与运营（Level Infinite、国内发行体系）",
            "广告平台（腾讯广告，覆盖朋友圈/视频号/联盟）",
            "金融科技平台（财付通/微信支付）",
            "云与企业服务（腾讯云 IaaS/PaaS、企业微信、腾讯会议）",
        ],
        "downstream": [
            "C 端用户（微信/游戏/视频/音乐/阅读 13 亿级月活）",
            "广告主（品牌广告 + 效果广告主）",
            "开发者/ISV（小程序、腾讯云客户、微信生态商家）",
            "商家与电商（视频号小店、小程序交易商家）",
            "投资者（投资组合被投企业、分红与回购受益方）",
        ],
        "chain_note": "护城河 = 微信社交关系链 + 游戏 IP 储备 + 微信支付网络，三者互相强化。\n主要风险：游戏版号与内容监管、金融科技合规与反垄断、宏观广告景气波动、高端算力获取受限。\n未来高发展看「视频号商业化 + 混元 AI 增效 + 国际游戏」三条线；建议核对来源：腾讯年报「分部收入」、微信公开课、腾讯云官网与 IR 材料。",
        "verify": "腾讯控股年报（分部收入：增值服务/网络广告/金融科技及企业服务）、微信公开课 PRO、腾讯 IR 官网、Level Infinite 官网。",
    },
    "09988": {
        "company": "阿里巴巴",
        "ticker": "09988.HK / BABA.US",
        "summary": "电商底盘 + 云计算第二曲线 + 国际/菜鸟物流的平台型公司。",
        "business_lines": [
            {"name": "中国商业（淘宝天猫）", "share": "约 50% 营收", "note": "核心电商 GMV 与广告/佣金，受拼多多/抖音电商竞争。"},
            {"name": "阿里云（云计算）", "share": "约 11% 营收", "note": "国内 IaaS 领先，AI 算力需求驱动复苏；是估值重估关键。"},
            {"name": "国际数字商业（AIDC）", "share": "约 10% 营收", "note": "Lazada、AliExpress、Trendyol，增速高于本土。"},
            {"name": "菜鸟物流", "share": "约 7% 营收", "note": "供应链与跨境履约。"},
            {"name": "本地生活（高德/饿了么）", "share": "约 6% 营收", "note": "到店+到家，与美团竞争。"},
        ],
        "growth_engines": [
            {"name": "阿里云 + AI 算力", "leader": "阿里云（吴泳铭兼管）", "why": "AI 训练/推理需求拉动云复苏，是未来核心重估逻辑。"},
            {"name": "国际数字商业", "leader": "AIDC（蒋凡）", "why": "海外电商增速显著高于本土，第二曲线。"},
            {"name": "通义千问大模型", "leader": "阿里达摩院/通义实验室", "why": "开源大模型赋能云与客户，构建生态。"},
        ],
        "upstream": ["品牌与白牌商家供应链", "云算力（GPU/IDC）", "菜鸟仓配与跨境网络", "支付（支付宝/蚂蚁）"],
        "midstream": ["淘宝天猫交易平台", "阿里云 IaaS/PaaS", "菜鸟履约网络", "高德/饿了么本地生活平台"],
        "downstream": ["C 端消费者", "品牌/中小商家", "云客户（政企/开发者）", "跨境买家", "投资者"],
        "chain_note": "护城河在电商交易网络效应 + 云规模效应；风险在竞争（拼多多/抖音）、云价格战、监管。重估看云+AI 与国际。",
        "verify": "阿里巴巴年报（淘天/云/国际/AIDC 分部）、阿里云官网、IR 材料。",
    },
    "03690": {
        "company": "美团",
        "ticker": "03690.HK",
        "summary": "本地生活超级平台：外卖 + 到店 + 即时零售 + 出行。",
        "business_lines": [
            {"name": "核心本地商业（外卖/到店/闪购）", "share": "约 70% 营收", "note": "外卖履约网络是核心壁垒。"},
            {"name": "新业务（美团优选/买菜/出行）", "share": "约 30% 营收", "note": "社区团购与出行业务仍在优化盈利。"},
        ],
        "growth_engines": [
            {"name": "即时零售（闪购/小象）", "leader": "王莆中（核心本地商业）", "why": "万物到家趋势，客单与频次提升。"},
            {"name": "到店酒旅复苏", "leader": "到店事业群", "why": "到店广告与佣金随线下消费恢复。"},
            {"name": "无人机/自动配送", "leader": "无人机团队", "why": "降本增效的长期杠杆。"},
        ],
        "upstream": ["餐饮/零售商家供应链", "骑手运力网络", "云与配送算法", "支付"],
        "midstream": ["美团外卖平台", "到店交易平台", "闪购/即时零售履约", "出行业务"],
        "downstream": ["C 端消费者", "餐饮/零售商家", "品牌广告主", "投资者"],
        "chain_note": "护城河在外卖履约网络与商户密度；风险在抖音到店竞争、骑手成本与监管、新业务亏损。",
        "verify": "美团年报（核心本地商业/新业务分部）、公司公告。",
    },
    "AAPL": {
        "company": "苹果",
        "ticker": "AAPL.US",
        "summary": "硬件（iPhone 等）+ 服务（App Store/订阅）双轮，高粘性生态。",
        "business_lines": [
            {"name": "iPhone", "share": "约 48% 营收", "note": "旗舰硬件，换机周期与 ASP 决定节奏。"},
            {"name": "服务（Services）", "share": "约 22% 营收", "note": "App Store、iCloud、Apple Music、Apple Care，高毛利、强粘性。"},
            {"name": "穿戴与配件（Watch/AirPods）", "share": "约 10% 营收", "note": "健康生态延展。"},
            {"name": "Mac/iPad", "share": "约 18% 营收", "note": "生产力硬件。"},
        ],
        "growth_engines": [
            {"name": "服务业务", "leader": "Eddy Cue（服务与软件）", "why": "高毛利、可循环订阅，是利润率与估值锚。"},
            {"name": "Apple Intelligence（端侧 AI）", "leader": "ML 与软件工程（Craig Federighi）", "why": "驱动换机与生态增值，判断为下一轮硬件周期催化剂。"},
            {"name": "印度制造与新兴市场经济", "leader": "运营（Sabih Khan）", "why": "供应链多元化 + 新兴市场渗透。"},
        ],
        "upstream": ["芯片（自研 A/M 系列，台积电代工）", "元器件与代工（富士康/立讯等）", "操作系统与开发工具"],
        "midstream": ["硬件设计与集成", "App Store 分发平台", "iCloud 服务"],
        "downstream": ["C 端消费者", "开发者（App Store）", "企业采购", "投资者（回购）"],
        "chain_note": "护城河在 iOS 生态粘性 + 服务高毛利；风险在 iPhone 换机周期、对华依赖的供应链地缘、监管（App Store 抽成）。",
        "verify": "Apple 10-K（产品/服务分部）、供应链报告。",
    },
}

# ---------------------------------------------------------------------------
# 行业 → 通用产业链骨架（generic，未建旗舰库时套用）
# ---------------------------------------------------------------------------
SECTOR_CHAIN = [
    ("互联网/平台", {
        "upstream": ["内容/IP 与版权", "算力与云基础设施（IDC/GPU）", "商家与供应链", "支付清算网络"],
        "midstream": ["流量平台（社交/内容/交易）", "广告与撮合平台", "支付与履约中台"],
        "downstream": ["C 端用户", "广告主", "商家/开发者/ISV", "投资者"],
    }),
    ("半导体/科技", {
        "upstream": ["EDA 与 IP 核", "设备与材料（光刻/刻蚀）", "晶圆代工", "封装测试"],
        "midstream": ["芯片设计（Fabless）", "晶圆制造（Foundry）", "模组与组件"],
        "downstream": ["终端品牌（手机/PC/汽车/服务器）", "方案商", "消费者"],
    }),
    ("新能源/电池", {
        "upstream": ["锂/镍/钴等矿产", "正极/负极/隔膜/电解液", "设备"],
        "midstream": ["电芯制造", "电池包（PACK）", "BMS"],
        "downstream": ["整车厂", "储能电站", "3C 与工具厂商"],
    }),
    ("汽车/新能源", {
        "upstream": ["钢材/铝/橡胶", "电池与电驱", "芯片与电子件", "零部件 Tier1/2"],
        "midstream": ["整车制造（OEM）", "经销与渠道"],
        "downstream": ["个人消费者", "出行/B 端 fleet", "二手车与后市场"],
    }),
    ("白酒/消费", {
        "upstream": ["粮食/包装/窖池", "基酒与酒曲"],
        "midstream": ["酿造与品牌运营", "渠道经销体系"],
        "downstream": ["经销商/终端", "个人消费者（送礼/自饮）", "电商"],
    }),
    ("医药", {
        "upstream": ["原料药/中间体", "CRO/CDMO", "设备"],
        "midstream": ["药品与器械研发制造", "商业化体系"],
        "downstream": ["医院/药店/集采平台", "患者", "支付方（医保/商保）"],
    }),
    ("银行", {
        "upstream": ["存款与同业负债", "央行流动性"],
        "midstream": ["信贷投放", "财富管理与投行"],
        "downstream": ["企业客户", "个人客户", "同业与金融市场"],
    }),
    ("保险", {
        "upstream": ["保费负债", "再保与资管"],
        "midstream": ["承保与精算", "投资端（固收/权益）"],
        "downstream": ["个人/企业投保人", "机构客户"],
    }),
    ("能源/石油", {
        "upstream": ["勘探开采", "油服与设备"],
        "midstream": ["炼化与管道", "销售网络"],
        "downstream": ["化工/交通/工业用户", "终端加油（车主）"],
    }),
    ("软件/云计算", {
        "upstream": ["算力/IDC", "开源与第三方库", "数据"],
        "midstream": ["SaaS/PaaS/IaaS", "实施与交付"],
        "downstream": ["企业客户", "开发者", "政企"],
    }),
    ("公用事业", {
        "upstream": ["燃料/来水/风光资源", "电网设备"],
        "midstream": ["发电与输配电", "调度"],
        "downstream": ["工商业与居民用电", "电网公司"],
    }),
    ("潮玩/盲盒", {
        "upstream": ["IP 设计与授权", "代工与模具", "原材料"],
        "midstream": ["产品设计与零售运营", "渠道（线下店/抽盒机/电商）"],
        "downstream": ["Z 世代消费者", "二手收藏与交易平台", "联名品牌"],
    }),
]


def _match_sector(sector):
    if not sector:
        return None
    s = str(sector)
    for kw, chain in SECTOR_CHAIN:
        if kw in s:
            return chain
    # 模糊兜底
    if "科技" in s or "电子" in s:
        return dict(SECTOR_CHAIN)[("半导体/科技")]
    if "消费" in s:
        return dict(SECTOR_CHAIN)[("白酒/消费")]
    return None


def get_chain_analysis(data):
    """输入标准化 data dict，返回产业链分析（curated 或 generic）。"""
    code = (data.get("code") or "").upper()
    name = data.get("name") or ""
    sector = data.get("sector") or (data.get("basic") or {}).get("industry") or ""

    if code in CHAIN_DB:
        c = CHAIN_DB[code]
        return {
            "type": "curated",
            "company": c["company"],
            "ticker": c.get("ticker", ""),
            "summary": c["summary"],
            "business_lines": c["business_lines"],
            "growth_engines": c["growth_engines"],
            "upstream": c["upstream"],
            "midstream": c["midstream"],
            "downstream": c["downstream"],
            "chain_note": c["chain_note"],
            "verify": c.get("verify", ""),
        }

    chain = _match_sector(sector)
    if chain:
        return {
            "type": "generic",
            "company": name or code,
            "sector": sector,
            "summary": "按行业框架梳理的上中下游产业链（通用骨架，非该公司定制）。",
            "business_lines": None,
            "growth_engines": None,
            "upstream": chain["upstream"],
            "midstream": chain["midstream"],
            "downstream": chain["downstream"],
            "chain_note": "以上为「%s」行业的通用产业链骨架，仅用于建立分析框架。具体到「%s」需补充其真实分部收入、核心客户与供应商、产能布局后再下结论。" % (sector, name or code),
            "verify": "建议核对：该公司年报「主营业务/分部收入」、招股书「业务与技术」、上下游龙头公告。",
        }

    # 已知行业但无模板：给一个通用三列骨架，避免卡片空白
    if sector:
        return {
            "type": "generic",
            "company": name or code,
            "sector": sector,
            "summary": "未匹配到「%s」的精细产业链模板，仅给出通用三列骨架。" % sector,
            "business_lines": None,
            "growth_engines": None,
            "upstream": ["上游供应商 / 原材料与设备", "关键技术、专利或牌照", "资金与融资渠道"],
            "midstream": ["公司自身（研发制造 / 平台运营）", "渠道与分销体系"],
            "downstream": ["下游客户与渠道", "终端消费者 / 用户", "投资者"],
            "chain_note": "未匹配到「%s」的精细模板。建议补充该公司真实分部收入、核心客户与供应商、产能布局后再下结论。" % sector,
            "verify": "建议核对：该公司年报「主营业务/分部收入」、招股书「业务与技术」。",
        }

    return {
        "type": "unknown",
        "company": name or code,
        "sector": sector,
        "summary": "未能识别行业，无法生成产业链骨架。",
        "upstream": [],
        "midstream": [],
        "downstream": [],
        "chain_note": "未匹配到行业模板，请在分析时补充该公司主营业务描述，或在其所属行业知识库中扩展。",
        "verify": "",
    }


if __name__ == "__main__":
    import json
    sample = {"code": "00700", "name": "腾讯控股", "sector": "互联网/平台"}
    print(json.dumps(get_chain_analysis(sample), ensure_ascii=False, indent=2)[:1500])
