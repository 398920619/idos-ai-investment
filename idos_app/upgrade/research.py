"""Explicit research assumptions, loss routing and reproducible scenario analysis.

No forecast, peer multiple or probability in this module is market evidence.
"""
import copy
import random
from math import isfinite, sqrt

ADVANCED = {"路径DCF","Forward PE", "Forward PEG", "EV/Sales", "终值倒推", "SOTP", "rNPV", "重置成本"}
MODEL_KEYS = {
    "路径DCF": (["net_debt","shares"], ["fcff_path","wacc","terminal_growth","future_shares","funding_basis"]),
    "PE": (["net_income", "shares"], ["peer_pe"]),
    "PEG": (["net_income", "shares"], ["target_peg", "earnings_growth"]),
    "PS": (["revenue", "shares"], ["peer_ps"]),
    "PB": (["equity", "shares"], ["peer_pb"]),
    "EV/EBITDA": (["ebitda", "net_debt", "shares"], ["peer_ev_ebitda"]),
    "PB-ROE": (["ordinary_bvps", "equity", "shares"], ["sustainable_roe", "cost_equity", "terminal_growth"]),
    "RIM": (["ordinary_bvps", "equity", "shares"], ["sustainable_roe", "terminal_roe", "cost_equity", "terminal_growth", "years"]),
    "DCF": (["fcf", "net_debt", "shares"], ["fcff", "growth", "terminal_growth", "wacc", "years", "cashflow_factor", "cashflow_basis"]),
    "DDM": (["dps"], ["growth", "terminal_growth", "cost_equity", "years", "cashflow_factor"]),
    "Forward PE": (["shares"], ["forward_profit", "forward_years", "peer_pe", "cost_equity"]),
    "Forward PEG": (["shares"], ["forward_profit", "forward_years", "target_peg", "earnings_growth", "cost_equity"]),
    "EV/Sales": (["revenue", "net_debt", "shares"], ["peer_ev_sales"]),
    "终值倒推": (["shares"], ["terminal_market", "market_share", "net_margin", "peer_pe", "forward_years", "cost_equity", "future_shares"]),
    "SOTP": (["shares", "net_debt"], ["segments", "holding_discount", "corporate_cost_pv"]),
    "rNPV": (["net_debt", "shares"], ["pipelines", "wacc", "corporate_cost_pv"]),
    "重置成本": (["shares"], ["realizable_assets", "total_claims"]),
}
METHOD_SOURCE = "https://pages.stern.nyu.edu/~adamodar/pdfiles/papers/younggrowth.pdf"


def num(value, name, lo=None, hi=None):
    from upgrade.engine import number
    return number(value, name, lo, hi)


def special_route(s, a):
    profit = s.get("net_income")
    loss = profit is not None and num(profit, "归母净利润") <= 0
    pe = s.get("pe")
    if pe is None and profit is not None and num(profit, "净利润") > 0 and s.get("price") is not None and s.get("shares") is not None and s.get("valuation_currency", s.get("currency")) == s.get("currency"):
        pe = num(s["price"], "股价", 0) * num(s["shares"], "股数", .000001) / num(profit, "净利润")
    high = pe is not None and num(pe, "PE") > 200
    kind = a.get("company_type", "auto")
    allowed = {"auto", "SaaS", "高折旧制造", "生物科技", "早期科技", "转型", "资产型"}
    if kind not in allowed:
        raise ValueError("公司类型无效")
    if not (loss or high or kind != "auto"):
        return None
    sector = str(s.get("sector", ""))
    if kind == "auto":
        kind = next((k for words, k in [(('创新药', '生物'), '生物科技'), (('软件', '云计算', 'SaaS'), 'SaaS'), (('制造', '电池', '汽车', '新能源'), '高折旧制造'), (('房地产', '航运'), '资产型')] if any(w in sector for w in words)), "待确认类型")
    models = {"SaaS": ["PS", "EV/Sales"], "高折旧制造": ["EV/EBITDA", "Forward PE", "Forward PEG"], "生物科技": ["rNPV", "PS"], "早期科技": ["终值倒推", "PS"], "转型": ["SOTP", "Forward PE", "Forward PEG", "EV/EBITDA"], "资产型": ["重置成本", "PB"], "待确认类型": ["PS", "EV/EBITDA", "Forward PE", "SOTP"]}[kind]
    if a.get("fcff_path") is not None: models = [*models, "路径DCF"]
    return ("负利润" if loss else "高 PE" if high else "手动转型") + "路由 · " + kind, models


def advanced_value(model, s, a):
    from equity_bridge import claims, validate_shares, EV_MODELS
    validate_shares(s)
    other_claims=claims(s) if model in EV_MODELS else 0
    def p(k, lo=None, hi=None): return num(a.get(k), k, lo, hi)
    def st(k, lo=None): return num(s.get(k), k, lo)
    shares = st("shares", .000001)
    detail = []
    if model == "路径DCF":
        path=a.get('fcff_path')
        if not isinstance(path,list) or not 1<=len(path)<=30:raise ValueError('fcff_path需连续1–30年现金流，含year、fcff、source')
        if not a.get('funding_basis'):raise ValueError('必须解释现金消耗、融资可得性及稀释假设 funding_basis')
        r,g=p('wacc',.001,1),p('terminal_growth',-.5,.2)
        if r<=g:raise ValueError('WACC必须大于永续增长')
        total=0
        for year,row in enumerate(path,1):
            if not isinstance(row,dict) or row.get('year')!=year or not row.get('source'):raise ValueError('路径年份必须从1连续且每年有来源/假设依据')
            flow=num(row.get('fcff'),'FCFF')
            pv=flow/(1+r)**year;total+=pv;detail.append({'year':year,'fcff':flow,'pv':pv,'source':row['source']})
        if flow<=0:raise ValueError('终期必须有正的规范FCFF，不能用负终值伪装稳定经营')
        terminal=flow*(1+g)/(r-g)/(1+r)**len(path)
        future=p('future_shares',.000001)
        bridge=other_claims
        burn_pv=sum(-row['pv'] for row in detail if row['pv']<0)
        if a.get('equity_issuance_pv') is not None:
            issuance_pv=p('equity_issuance_pv',0)
        elif future>shares and burn_pv>0:
            # Per Damodaran post-money dilution: when early negative FCFF is funded by
            # issuing new shares (future_shares > shares), equity-issuance proceeds offset
            # early cash burn before dividing post-money equity by diluted shares.
            issuance_pv=burn_pv
        else:
            issuance_pv=0
        value=(total+terminal+issuance_pv-st('net_debt')-bridge)/future
        formula='(逐年FCFF现值 + 终值现值 + 增发融资覆盖现金消耗现值 − 当前净债务 − 其他权益扣减) / 目标股数；支持股权摊薄或回购假设，避免对股权融资覆盖的前期负现金流重复扣减。'
        detail={'years':detail,'terminal_pv':terminal,'equity_issuance_pv':issuance_pv,'net_debt':s.get('net_debt'),'diluted_shares':future,'funding_basis':a['funding_basis']}
    elif model in ("Forward PE", "Forward PEG", "终值倒推"):
        n, r = p("forward_years", 1, 15), p("cost_equity", .001, 1)
        if n != int(n): raise ValueError("前瞻年数必须为整数")
        multiple = p("target_peg", .001, 10) * p("earnings_growth", .000001, 1) * 100 if model == "Forward PEG" else p("peer_pe", .001, 500)
        if model == "终值倒推":
            profit = p("terminal_market", .000001) * p("market_share", .000001, 1) * p("net_margin", .000001, 1)
            shares = p("future_shares", shares)  # explicit dilution, never silently zero
        else: profit = p("forward_profit", .000001)
        value = profit / shares * multiple / (1+r)**n
        formula = "未来归母净利润 / 对应股数 × 未来 PE / (1+权益成本)^年数；未计中间股利。PEG 先反推 PE，终值倒推用市场规模×份额×净利率。"
        detail = {"未来净利润": profit, "采用PE": multiple, "对应股数": shares, "折现年数": n, "权益成本": r}
    elif model == "EV/Sales":
        value = (st("revenue", .000001)*p("peer_ev_sales", .001, 100)-st("net_debt")-other_claims)/shares
        formula = "(收入 × EV/Sales − 净债务 − 已提供的其他权益扣减) / 股数；租赁口径仍需核验"
    elif model == "重置成本":
        value = (p("realizable_assets", 0)-p("total_claims", 0))/shares
        formula = "(逐项核验的可变现资产 − 全部优先索偿额) / 股数；这是资产回收情景，不是账面资产直接保底"
    elif model == "SOTP":
        parts = a.get("segments")
        if not isinstance(parts, list) or not 1 <= len(parts) <= 20:
            raise ValueError("需要 1–20 个不重叠分部 segments，含 name、metric、amount、multiple、years、discount_rate、source")
        total, names = 0, set()
        for part in parts:
            if not isinstance(part, dict) or not part.get("name") or part["name"] in names or not part.get("source"):
                raise ValueError("分部名称必须唯一，且提供来源")
            names.add(part["name"])
            metric=part.get('metric')
            if metric not in ('EBITDA','ADJUSTED_EBITA'):
                raise ValueError('SOTP 需明确 EBITDA 或 ADJUSTED_EBITA 企业价值口径，不能混入 PE 股权价值')
            if metric=='ADJUSTED_EBITA':
                if part.get('multiple_metric')!='EV/ADJUSTED_EBITA' or not str(part.get('multiple_source') or '').strip():
                    raise ValueError('经调整 EBITA 必须配套 EV/ADJUSTED_EBITA 倍数及单独取值依据，不能复用 EV/EBITDA')
                if part.get('currency') != (s.get('financial_currency') or s.get('currency')) or part.get('period') != s.get('report_date'):
                    raise ValueError('分部经调整 EBITA 必须注明与当前财报一致的期间和原币')
                ref=s.get('segment_disclosure_reference') or {}
                required={row['id'] for row in ref.get('rows',[])}
                if required and (len(parts)!=len(required) or {row.get('reference_id') for row in parts} != required):
                    raise ValueError('SOTP 必须覆盖原文全部分部，不能只保留盈利业务而省略亏损业务')
                original=next((row for row in ref.get('rows',[]) if row['id']==part.get('reference_id')),None)
                if original:
                    if part.get('amount_basis')=='forecast':
                        if num(part.get('years'),'分部预测年数',0,15)<=0 or not str(part.get('forecast_source') or '').strip():
                            raise ValueError('分部前瞻盈利须注明未来年数与预测依据，不得覆盖原文亏损')
                    elif part.get('amount')!=original['amount']:
                        raise ValueError('分部当期经调整 EBITA 与原文不符；预测必须单独注明，不得改写已披露金额')
            amount = num(part.get('amount'), '分部'+metric)
            if metric=='ADJUSTED_EBITA' and amount<=0:
                raise ValueError('零或亏损分部不能用正利润倍数硬算或归零；需有依据的未来盈利或独立估值方法')
            if amount<0:raise ValueError('分部EBITDA不能为负数')
            m = num(part.get('multiple'), '分部EV/'+metric, .001, 200)
            n = num(part.get("years"), "分部折现年数", 0, 15)
            r = num(part.get("discount_rate"), "分部WACC", .001, 1)
            pv = amount*m/(1+r)**n
            detail.append({"name": part["name"], "enterprise_value_pv": pv, "source": part["source"],
                           "metric":metric,"amount":amount,"multiple":m,"multiple_source":part.get('multiple_source'),
                           "period":part.get('period'),"currency":part.get('currency')})
            total += pv
        value = (total*(1-p("holding_discount", 0, .9))-p("corporate_cost_pv", 0)-st("net_debt")-other_claims)/shares
        formula = "[各分部 EV 现值之和 × (1−控股折价) − 总部成本现值 − 集团净债务 − 已提供的其他权益扣减] / 股数；各项扣一次，未计期间分配"
    elif model == "rNPV":
        pipes = a.get("pipelines")
        if not isinstance(pipes, list) or not 1 <= len(pipes) <= 20:
            raise ValueError("需要 pipelines：每条管线含 name、success_probability、cashflows、source；逐年列 year、success_fcff、expected_cost")
        total, names = 0, set()
        r = p("wacc", .001, 1)
        for pipe in pipes:
            if not isinstance(pipe, dict) or not pipe.get("name") or pipe["name"] in names or not pipe.get("source"):
                raise ValueError("管线名称必须唯一，且提供来源")
            names.add(pipe["name"])
            prob = num(pipe.get("success_probability"), "管线成功率", 0, 1)
            flows = pipe.get("cashflows")
            if not isinstance(flows, list) or not 1 <= len(flows) <= 40: raise ValueError("管线需逐年现金流，不能仅用峰值销售替代")
            pv, seen = 0, set()
            for row in flows:
                if not isinstance(row, dict): raise ValueError("逐年现金流必须是对象")
                t = num(row.get("year"), "管线年份", 1, 40)
                if t != int(t) or t in seen: raise ValueError("管线年份须为不重复整数")
                seen.add(t)
                pv += (prob*num(row.get("success_fcff"), "成功条件下FCFF")-num(row.get("expected_cost"), "概率加权预期研发成本", 0))/(1+r)**t
            total += pv
            detail.append({"name": pipe["name"], "pipeline_pv": pv, "success_probability": prob, "source": pipe["source"]})
        value = (total-p("corporate_cost_pv", 0)-st("net_debt")-other_claims)/shares
        formula = "Σ逐年(成功概率×成功条件下FCFF − 已概率加权研发成本)/(1+WACC)^t，减总部成本、净债务和已提供的其他权益扣减后除股数；各项扣一次，不另加峰值销售或未列终值"
    if not isfinite(value): raise ValueError("模型计算溢出")
    return {"status": "ok", "value": round(max(0, value), 4), "unfloored_value": round(value, 4), "formula": formula, "effective_inputs": detail, "basis": "前瞻输入由用户提供，非已核验机构共识；权益负值按有限责任下限 0 展示，负的桥接结果另列"}


def evidence(s, a, model):
    sk, ak = MODEL_KEYS.get(model, ([], []))
    if model in ("PB-ROE", "RIM") and s.get("ordinary_bvps") is not None: sk = ["ordinary_bvps"]
    if model == "DCF" and a.get("fcff") is not None: sk = ["shares", "net_debt"]
    elif model == 'DCF' and s.get('fcff') is not None: sk = ['fcff', 'shares', 'net_debt']
    elif model == 'DCF' and a.get('cashflow_basis')=='derived': sk = ['fcff_estimate', 'shares', 'net_debt']
    if model in ('PB','PB-ROE','RIM') and s.get('ordinary_bvps') is None and s.get('other_equity_instruments') is not None:
        sk = ['equity','other_equity_instruments','shares']
    if model in ('PE','PEG'):
        sk = [*sk, *[key for key in ('ordinary_income_adjustment','other_equity_distributions') if s.get(key) is not None]]
    if model in ('DCF','EV/EBITDA'):
        sk = list(dict.fromkeys([*sk, 'equity_bridge_adjustment']))
    rows = []
    for k in sk:
        bank = k == "ordinary_bvps" and s.get("bank_model_source")
        changed = k in s.get("user_overrides", [])
        rows.append({"key": k, "value": s.get(k), "kind": "用户改写，未核验" if changed else "官方固定年报" if bank else ("演示样例" if s.get("data_source")=="sample" else s.get("data_source", "来源未标注")), "source": "工作台输入" if changed else s.get("bank_model_source") if bank else "静态或虚构样例，不是本次接口取得的市场事实" if s.get("data_source")=="sample" else "原 data_provider 接口；不等于逐字段已核验", "as_of": s.get("bank_model_report_date") if bank and not changed else s.get("report_date"), "reason": "本模型财务输入；金额、周期、归属及币种必须一致"})
        meta=(s.get('field_provenance') or {}).get(k) or {}
        if meta.get('source') and s.get('data_source')!='sample':rows[-1]['source']=meta['source']
        rows[-1]['as_of']=meta.get('observation_period') or meta.get('period') or (s.get('as_of') if k=='shares' else rows[-1]['as_of'])
        if k=='shares':rows[-1]['reason']='该字段日期对应的股数；需区分期末已发行、当前快照与加权平均，不默认与利润表同期间。'
    supplied = a.get("evidence", {})
    if not isinstance(supplied, dict): raise ValueError("evidence 必须为对象")
    for k in ak:
        note = supplied.get(k, {})
        if not isinstance(note, dict): raise ValueError("参数证据必须为对象")
        default = s.get("default_assumptions", {}).get(k)
        origin = "默认研究假设" if k in s.get("default_assumptions", {}) and a.get(k) == default else "用户输入假设"
        reason = "未取得同行样本、统计日期与口径，不能称为行业均值或合理倍数"
        if k == "sustainable_roe" and a.get(k) == default:
            reason = "以标注年度普通股 ROE 为研究起点；历史 ROE 不保证未来可持续" if s.get('bank_model_source') else "未校准的研究假设；不自动使用期间不明的接口 ROE"
        elif k == "growth" and a.get(k) == default: reason = "默认研究情景，未经公司预测校准；不以 ROE×留存率替代企业现金流增长，需核验再投资和资本回报"
        elif not k.startswith("peer_"): reason = "研究者假设；需以财报、预测或资本成本估计单独论证"
        historical_bank_roe = k == "sustainable_roe" and a.get(k) == default and s.get("bank_model_source")
        rows.append({"key": k, "value": a.get(k), "kind": origin, "source": str(note.get("source") or (s["bank_model_source"]+"；仅支持历史ROE，不证明未来可持续" if historical_bank_roe else "无外部取值证据")), "as_of": str(note.get("as_of") or (s.get("bank_model_report_date") if historical_bank_roe else "未提供")), "reason": str(note.get("reason") or reason), "verification": "用户填写来源仅作记录，系统未独立核验" if note else "unverified"})
    return rows


def shifted(s, a, z):
    """One common stress factor, NOT independent calibrated risk factors."""
    s, a = copy.deepcopy(s), copy.deepcopy(a)
    scale = max(.05, 1+.2*z)
    for k in ("peer_pe", "peer_ps", "peer_pb", "peer_ev_ebitda", "peer_ev_sales", "target_peg", "forward_profit", "terminal_market", "realizable_assets", "fcff"):
        if a.get(k) is not None: a[k] = max(.00000001, num(a[k], k)*scale)
    for k in ("net_income", "revenue", "ebitda", "fcf", "fcff", "fcff_estimate", "dps"):
        if s.get(k) is not None and num(s[k], k) > 0: s[k] *= scale
    for row in a.get('fcff_path',[]) or []:
        if isinstance(row,dict) and row.get('fcff') is not None:
            flow=num(row['fcff'],'FCFF')
            row['fcff']=flow*(scale if flow>=0 else max(.05,1-.2*z))
    for k in ("wacc", "cost_equity"):
        if a.get(k) is not None: a[k] = min(1, max(.001, num(a[k], k)-.01*z))
    for k in ("growth", "sustainable_roe", "terminal_roe"):
        if a.get(k) is not None: a[k] = min(1, max(-.5, num(a[k], k)+.02*z))
    for part in a.get("segments", []):
        try:
            # Reported ADJUSTED_EBITA must stay anchored to disclosed figures; stress multiple only.
            if not (part.get("metric") == "ADJUSTED_EBITA" and part.get("amount_basis") != "forecast"):
                part["amount"] = num(part.get("amount"), "分部EBITDA", 0)*scale
            part["multiple"] = num(part.get("multiple"), "分部倍数", .001)*max(.01, scale)
        except ValueError:
            pass
    for pipe in a.get("pipelines", []):
        try:
            pipe["success_probability"] = min(1, max(0, num(pipe.get("success_probability"), "成功率", 0, 1)+.1*z))
        except ValueError:
            pass
    return s, a


def enrich(s, a, channel, calculate):
    s = copy.deepcopy(s)
    a = copy.deepcopy(a)
    configs = a.get("scenarios", {})
    if not isinstance(configs, dict) or set(configs)-{"bear", "base", "bull", "tail"}: raise ValueError("scenarios 只接受 bear/base/bull/tail 对象")
    for override in configs.values():
        if not isinstance(override, dict) or set(override)-{"stock", "assumptions"} or any(not isinstance(override.get(k, {}), dict) for k in ("stock", "assumptions")):
            raise ValueError("情景覆盖需 stock/assumptions 对象")
        if set(override.get("assumptions", {})) & {"scenarios", "scenario_probabilities", "simulate_tail"}: raise ValueError("情景不能递归定义情景或概率")
    center = configs.get("base", {})
    s.update(center.get("stock", {})); a.update(center.get("assumptions", {}))
    a.setdefault("cashflow_factor", 1)
    a.setdefault("cashflow_basis", "strict")
    if "simulate_tail" in a and not isinstance(a["simulate_tail"], bool): raise ValueError("simulate_tail 必须为布尔值")
    for key in ("segments", "pipelines"):
        if key in a and (not isinstance(a[key], list) or len(a[key]) > 20 or any(not isinstance(x, dict) for x in a[key])):
            raise ValueError(key+" 必须为最多20项的对象列表")
    if not isinstance(s.get("user_overrides", []), list): raise ValueError("user_overrides 必须为列表")
    base = calculate(s, a, channel)
    outcomes = []
    for key, label, z in [("bear", "悲观", -1), ("base", "基准", 0), ("bull", "乐观", 1), ("tail", "极端压力", -3)]:
        ss, aa = shifted(s, a, z) if z else (copy.deepcopy(s), copy.deepcopy(a))
        override = configs.get(key, {})
        if not isinstance(override, dict) or any(not isinstance(override.get(k, {}), dict) for k in ("stock", "assumptions")): raise ValueError("情景覆盖需 stock/assumptions 对象")
        ss.update(override.get("stock", {})); aa.update(override.get("assumptions", {}))
        # Lock financial classification and route so loss/profit changes do not silently switch models.
        result = calculate(ss, aa, channel, locked_route=(base["category"], [m["model"] for m in base["models"]]))
        outcomes.append((key, label, result, ss, aa))
    weights = a.get("scenario_probabilities")
    if weights is not None:
        if not isinstance(weights, dict) or set(weights) != {"bear", "base", "bull"}: raise ValueError("概率需 bear/base/bull 三项")
        weights = {k: num(v, "情景概率", 0, 1) for k, v in weights.items()}
        if abs(sum(weights.values())-1) > 1e-8: raise ValueError("情景概率之和必须等于 1")
        if not a.get("probability_basis"): raise ValueError("概率加权必须记录 probability_basis，不能默认为真实胜率")
    for m in base["models"]:
        m["evidence"] = evidence(s, a, m["model"])
        m["scenarios"] = []
        for key, label, result, ss, aa in outcomes:
            item = next((x for x in result["models"] if x["model"] == m["model"]), {})
            m["scenarios"].append({"key": key, "label": label, "currency": item.get("currency"), "calculation_currency":item.get("calculation_currency"), "fx_conversion":item.get("fx_conversion"), "original_value":item.get("original_value"), "value": item.get("value"), "status": item.get("status", "missing"), "reason": item.get("reason"), "effective_inputs": item.get("effective_inputs"), "probability": weights.get(key) if weights else None, "inputs": evidence(ss, aa, m["model"])})
        regular = m["scenarios"][:3]
        if all(x["status"] == "ok" for x in regular) and not regular[0]["value"] <= regular[1]["value"] <= regular[2]["value"]:
            base["warnings"].append(m["model"]+" 情景值未按悲观≤中性≤乐观排列：请检查联动假设；系统保留真实计算值，不强行排序标签")
        m["weighted_value"] = round(sum(x["value"]*weights[x["key"]] for x in regular), 4) if weights and all(x["status"] == "ok" and x.get("currency")==m.get("currency") for x in regular) else None
        m["distribution"] = {"status": "not_calibrated", "note": "尚无经校准的参数分布；极端压力值不是分位数，也不是发生概率"}
    base["scenario_note"] = "默认联合压力：悲观/乐观将正利润、收入、现金流和倍数各变动−/+20%，增长与ROE−/+2个百分点，折现率+/−1个百分点；极端下行取3倍冲击。净债务、股数及永续增长固定。不是统计置信区间；可在高级参数覆盖每个情景。"
    base["probability_basis"] = a.get("probability_basis") or "未提供概率，不计算加权期望；三情景并不自动各占三分之一"
    base["method_source"] = METHOD_SOURCE
    if "路由" in base["category"]:
        base["warnings"].append("亏损或 PE>200 仅触发模型复核，不证明低估；单期外推不适用时需多年现金流及融资路径。可在高级参数提供fcff_path、future_shares、funding_basis运行路径DCF，不能仅因亏损机械禁用DCF。实物期权及用户价值框架尚未接入，不以缺省参数伪造结果。")
    if a.get("simulate_tail"):
        # A hypothetical Student-t common-factor experiment, never calibrated probabilities.
        rng = random.Random(20260916)
        samples = {m["model"]: [] for m in base["models"]}
        for _ in range(300):
            z = rng.gauss(0, 1)/sqrt(rng.gammavariate(2, 2)/4)
            ss, aa = shifted(s, a, z)
            try: result = calculate(ss, aa, channel, locked_route=(base["category"], [m["model"] for m in base["models"]]))
            except (ValueError, OverflowError): continue
            for row in result["models"]:
                if row["model"] in samples and row["status"] == "ok": samples[row["model"]].append(row["value"])
        for m in base["models"]:
            v = sorted(samples[m["model"]]); n = len(v)
            m["distribution"] = {"status": "hypothetical", "draws": 300, "valid": n, "invalid": 300-n, "quantiles": {q: v[round((n-1)*p)] for q, p in [("P05", .05), ("P50", .5), ("P95", .95)]} if n == 300 else None, "note": "人为 Student-t(df=4)共同冲击，固定种子20260916；压力规则同三情景且有边界截断，输出并非必然肥尾。未校准，不能用于凯利胜率；有无效样本则不公布分位数。"}
    return base
