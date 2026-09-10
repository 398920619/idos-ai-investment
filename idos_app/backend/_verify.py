import json, urllib.request, urllib.parse, sys

BASE = "http://127.0.0.1:8001"

def post(path, data=None, json_body=None, headers=None):
    if json_body is not None:
        req = urllib.request.Request(BASE+path, data=json.dumps(json_body).encode(),
                                     headers={"Content-Type":"application/json"}, method="POST")
    else:
        req = urllib.request.Request(BASE+path, data=urllib.parse.urlencode(data or {}).encode(),
                                     headers={"Content-Type":"application/x-www-form-urlencoded"}, method="POST")
    if headers:
        for k,v in headers.items(): req.add_header(k,v)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())

def check(name, cond, extra=""):
    print(f"[{'OK' if cond else 'FAIL'}] {name} {extra}")

# 1) A股 600519
print("=== A股 600519 ===")
a = post("/api/stock/analyze", {"code":"600519","mode":"full","include_ai":"false","include_prefailure":"true"})
check("analyze 200", isinstance(a, dict))
pf = a.get("prefailure") or {}
check("10 角角色==10", len(pf.get("roles",[]))==10, f"got {len(pf.get('roles',[]))}")
check("仲裁官存在", bool(pf.get("arbitrator")))
check("加权投票存在", bool(pf.get("weighted_vote")))
check("共识分布", bool((pf.get("arbitrator") or {}).get("consensus_distribution")))
learn = a.get("learning") or {}
check("learning.regime", bool(learn.get("regime")))
check("learning.recommended_strategy 或 null", "recommended_strategy" in learn)
check("learning.threshold_alerts", isinstance(learn.get("threshold_alerts"), list))
check("learning.strategies", isinstance(learn.get("strategies"), list) and len(learn["strategies"])>0)
ind = a.get("industry") or {}
check("industry.industry", bool(ind.get("industry")), ind.get("industry"))
check("industry.pe_band", bool(ind.get("pe_band")))
quiz = a.get("industry_quiz") or {}
check("industry_quiz 10题", len(quiz.get("questions",[]))>0, f"got {len(quiz.get('questions',[]))}")
check("数据指纹", bool((a.get('data_audit') or {}).get('fingerprint')), str((a.get('data_audit') or {}).get('fingerprint',{}).get('api_version')))

# 2) 港股 00700
print("\n=== 港股 00700 ===")
h = post("/api/stock/analyze", {"code":"00700","mode":"full","include_ai":"false","include_prefailure":"true"})
check("00700 prefailure 10角", len((h.get('prefailure') or {}).get("roles",[]))==10)
check("00700 learning", bool((h.get('learning') or {}).get('regime')))
check("00700 industry", bool((h.get('industry') or {}).get('industry')))

# 3) 美股 AAPL
print("\n=== 美股 AAPL ===")
u = post("/api/stock/analyze", {"code":"AAPL","mode":"full","include_ai":"false","include_prefailure":"true"})
check("AAPL 分析成功", isinstance(u, dict))
check("AAPL 市场=US", (u.get('data') or {}).get('market')=='US', (u.get('data') or {}).get('market'))
check("AAPL prefailure 10角", len((u.get('prefailure') or {}).get("roles",[]))==10)
check("AAPL learning", bool((u.get('learning') or {}).get('regime')))
check("AAPL industry", bool((u.get('industry') or {}).get('industry')))

# 4) 压力测试沙盘
print("\n=== 压力测试 /api/stock/stress ===")
s = post("/api/stock/stress", {"code":"600519","growth":"5","wacc":"9"})
check("stress 基线 P50", (s.get('baseline_scenarios') or {}).get('neutral_p50') is not None)
check("stress 压力 P50", (s.get('stressed_scenarios') or {}).get('neutral_p50') is not None)
check("stress delta", bool(s.get('delta')))
check("stress changed_inputs", "永续增速" in str(s.get('changed_inputs')))

# 5) 三维冲击
print("\n=== 三维冲击 /api/stock/shock ===")
k = post("/api/stock/shock", {"code":"600519","military":"9","climate":"6","economy":"8"})
check("shock rows", len(k.get('rows',[]))==3)
check("shock red_alert", k.get('red_alert') is True, f"total={k.get('total_discount_pct')}")
check("shock stressed_price", k.get('stressed_price') is not None)

# 6) 行业评分
print("\n=== 行业评分 /api/industry/grade ===")
g = post("/api/industry/grade", json_body={"sector":"新能源/电池","answers":{"0":1,"1":0,"2":1,"3":1,"4":0,"5":1,"6":1,"7":1,"8":0,"9":1}})
check("grade accuracy_pct", g.get('accuracy_pct') is not None, f"acc={g.get('accuracy_pct')}")
check("grade ability_circle_score", g.get('ability_circle_score') is not None)
check("grade blocked 字段", 'blocked_below_60' in g)

# 7) 学习闭环反馈
print("\n=== 学习闭环反馈 /api/learning/feedback ===")
fb = post("/api/learning/feedback", {"code":"600519","regime":"bear","expected":"bear","actual":"bull","pnl_pct":"-5.2","note":"测试"})
check("feedback ok", fb.get('ok') is True)
check("feedback stats", (fb.get('stats') or {}).get('total',0) >= 1)

# 8) 动态经济模型
print("\n=== 动态经济模型 /api/economy ===")
with urllib.request.urlopen(BASE+"/api/economy/dashboard", timeout=180) as r:
    eco = json.loads(r.read().decode())
check("economy 快照", bool(eco.get('snapshot',{}).get('中国')))
check("economy 美林时钟", len(eco.get('clock',[]))==2, " / ".join(c.get('phase','?') for c in eco.get('clock',[])))
check("economy 预测", len(eco.get('forecasts',[]))>=6, f"got {len(eco.get('forecasts',[]))}")
check("economy 三模型权重", any(f.get('weights') and len(f['weights'])>=2 for f in eco.get('forecasts',[])))
check("economy 因子暴露矩阵", len(eco.get('betas',{}))>=12, f"got {len(eco.get('betas',{}))}")
check("economy 冲击映射", len(eco.get('shock_map',[]))>=5)
sc = post("/api/economy/scenario", json_body={"preset":"滞胀","sector":"半导体产品","name":"英伟达"})
check("economy 情景推演", len(sc.get('industry_impacts',[]))>=12)
check("economy 跨资产信号", len(sc.get('cross_asset',[]))==5)
check("economy 个股映射", (sc.get('stock') or {}).get('matched')=="半导体/科技", str((sc.get('stock') or {}).get('matched')))
check("economy 预设情景", len(sc.get('presets',{}))>=4)

print("\n=== 专家流水线 /api/experts ===")
import urllib.request as _ur
m = json.loads(_ur.urlopen(BASE+"/api/experts/masters", timeout=30).read().decode())
check("masters 数≥9", len(m.get("masters",[]))>=9, f"got {len(m.get('masters',[]))}")
check("kb_stats.total>40", (m.get("kb_stats") or {}).get("total",0)>40, f"got {(m.get('kb_stats') or {}).get('total',0)}")
# 7 步流水线
sample_stock = {
    "basic": {"name":"英伟达","code":"NVDA","market":"US","industry":"半导体/科技","price":175.0,"currency":"USD","product":"GPU/AI 芯片"},
    "financials": {"roe":101.5,"pe_ttm":45,"pb":25,"div_yield":0.03,"gross_margin":75,"net_margin":50,"debt_ratio":30,"fcf":96700000000,"customer_concentration":"前四大云厂商占 40%+","capital_allocation_score":8.5},
    "valuation": {"method":"DCF","p50":220,"p10":110,"p90":380,"upside":25.7,"grade":"适度低估"},
    "prefailure": {"consensus":"买入","dissent":"","top_dissent":"AI 资本开支见顶"},
    "economy": {"phase_cn":"滞胀","phase_us":"过热","ind_impact":-2.84},
    "economy_snap": {
        "中国":{"GDP 同比%":4.7,"CPI 同比%":0.8,"制造业 PMI":49.4,"LPR 1Y%":3.0,"10Y 国债%":1.68},
        "美国":{"GDP%":3.3,"CPI 同比%":3.4,"10Y 国债%":4.80},
        "汇率":{"USDCNY":6.7065}
    },
}
c = post("/api/experts/council", json_body=sample_stock)
council = c.get("analysts", {})
check("council 6 分析师", len(council)==6, f"got {len(council)}: {list(council.keys())}")
first_a = list(council.values())[0] if council else {}
check("council 分析师 evidence_chain 非空", len(first_a.get("evidence_chain",[]))>0, f"got {len(first_a.get('evidence_chain',[]))}")
check("council 分析师 evidence_audit 存在", bool(first_a.get("evidence_audit")), f"got {first_a.get('evidence_audit')}")
check("council 分析师 confidence_derivation 存在", bool(first_a.get("confidence_derivation")), f"got {first_a.get('confidence_derivation')}")
check("council research_bull", bool(c.get("research_bull",{}).get("thesis")))
check("council research_bear", bool(c.get("research_bear",{}).get("thesis")))
check("council trader", bool(c.get("trader",{}).get("action")))
check("council 风控三派", all(k in (c.get("risk_debate") or {}) for k in ("aggressive","moderate","conservative")))
check("council decision verdict", (c.get("decision") or {}).get("verdict") in ("BUY","HOLD","SELL","AVOID"))
check("council decision 有 weight_derivation", bool((c.get("decision") or {}).get("weight_derivation")), f"got {(c.get('decision') or {}).get('weight_derivation')}")
check("council elapsed_ms<3s", c.get("elapsed_ms",99999)<3000, f"elapsed={c.get('elapsed_ms')}")
# 单大师快速咨询
single = post("/api/experts/master/buffett", json_body=sample_stock)
out = single.get("output", {})
check("单大师 verdict", out.get("verdict") in ("BUY","HOLD","SELL","AVOID"), f"got {out.get('verdict')}")
check("单大师 evidence_chain 非空", len(out.get("evidence_chain",[]))>0)
check("单大师 evidence_audit 存在", bool(out.get("evidence_audit")), f"got {out.get('evidence_audit')}")
check("单大师 RAG 检索≥3条", len(single.get("rag_hits",[]))>=3)
# 单大师无 LLM 路径
single_local = post("/api/experts/master/graham", json_body={**sample_stock, "use_llm":False})
check("单大师本地路径", (single_local.get("source") or "").startswith("本地"))
check("单大师本地 evidence_chain 非空", len(single_local.get("output",{}).get("evidence_chain",[]))>0)
# RAG 检索接口
rag = post("/api/experts/rag/search", json_body={"q":"护城河","k":5})
check("RAG 检索返回", len(rag.get("hits",[]))>=3, f"got {len(rag.get('hits',[]))}")

print("\nDONE")
