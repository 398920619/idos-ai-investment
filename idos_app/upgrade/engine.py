"""Isolated, deterministic valuation preview. Rates use fractions; ROE uses percent.

Financial inputs retain their statement currency and reporting basis.
Quote and dividend currencies remain explicit; valuation conversion uses sourced FX.
No inferred book equity, peer multiples, channel observations or clinical probabilities.
"""
from math import isfinite
import sys
from pathlib import Path
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.valuation_currency import currency_context, model_currency_context, display_currency_context, convert_model

LABELS = {"equity": "归母净资产", "shares": "总股数", "net_income": "归母净利润", "revenue": "收入", "ebitda": "EBITDA", "net_debt": "净债务", "dps": "每股股利", "fcff": "规范 FCFF", "years": "预测年数", "growth": "预测期增长", "terminal_growth": "永续增长", "wacc": "WACC", "cost_equity": "权益成本", "sustainable_roe": "可持续 ROE", "terminal_roe": "期末 ROE", "peer_pe": "参考 PE", "peer_ps": "参考 PS", "peer_pb": "参考 PB", "target_peg": "目标 PEG", "earnings_growth": "盈利增长", "peer_ev_ebitda": "参考 EV/EBITDA", "cashflow_factor": "现金流比例", "wholesale_price": "同规格批价", "factory_price": "同规格出厂价", "inventory_days": "渠道库存天数", "contract_liability_yoy": "合同负债同比", "source": "渠道数据来源", "observed_at": "核验日期"}


def number(value, name, minimum=None, maximum=None):
    name = LABELS.get(name, name)
    if isinstance(value, bool):
        raise ValueError(f"{name} 不能是布尔值")
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"缺少或无效参数：{name}") from None
    if not isfinite(value) or (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        raise ValueError(f"参数超出范围：{name}")
    return value


def preferred_route(stock, assumptions):
    sector = str(stock.get("sector", ""))
    profit = stock.get("net_income")
    loss = profit is not None and number(profit, "net_income") <= 0
    if "银行" in sector:
        return "银行", ["PB-ROE", "RIM"]
    if "保险" in sector:
        return "保险", ["EV/NBV"]
    if assumptions.get('fcff_path') is not None and not stock.get('is_financial'):
        return '逐年现金流研究', ['路径DCF', 'PE', 'EV/EBITDA']
    if stock.get('code') in ('09988','BABA'):
        return '平台与云业务（分部待核验）',['PE','PS','DCF','SOTP']
    if not stock.get("is_financial"):
        from upgrade.research import special_route
        special = special_route(stock, assumptions)
        if special:
            return special
    if "白酒" in sector:
        tier = assumptions.get("liquor_tier", "高端")
        if tier not in ("高端", "次高端", "区域"):
            raise ValueError("白酒类型必须为高端、次高端或区域")
        return "白酒", (["PS", "重置成本"] if loss else {"高端": ["DCF", "DDM", "PE"], "次高端": ["PEG", "DCF", "PE"], "区域": ["PE", "PEG"]}[tier])
    for keyword, models in (("创新药", ["rNPV", "PS"]), ("生物", ["rNPV", "PS"]), ("房地产", ["RNAV", "PB"]), ("航空", ["EV/EBITDAR"]), ("航运", ["PB", "重置成本"]), ("矿", ["资源折现"]), ("零售", ["EV/门店", "PS"])):
        if keyword in sector:
            return keyword, models
    if stock.get("is_financial"):
        return "其他金融", ["专用金融模型"]
    if any(word in sector for word in ("科技", "互联网", "软件", "云计算")):
        return "科技", ["PS"] if loss else ["PE", "PS", "DCF"]
    if any(word in sector for word in ("制造", "新能源", "电池", "汽车")):
        return "成长制造", ["PS", "SOTP"] if loss else ["PEG", "EV/EBITDA", "SOTP"]
    return "一般企业", ["DCF", "DDM", "PE"] + (["EV/EBITDA"] if stock.get('ebitda') is not None else [])


def route(stock, assumptions):
    category, preferred = preferred_route(stock, assumptions)
    # Selection ranks methods; it must not prevent otherwise feasible calculations.
    return category, list(dict.fromkeys([*preferred, 'DCF','DDM','PE','PEG','PB','EV/EBITDA']))


def suitability(model, stock, assumptions):
    category, preferred = preferred_route(stock, assumptions)
    financial = stock.get('is_financial') or category in ('银行','保险','其他金融')
    if financial and model in ('DCF','EV/EBITDA'):
        return '不适用', '金融机构的负债与现金流属于经营活动，通用企业FCFF及EV/EBITDA不适用；优先权益模型'
    if model in ('PE','PEG') and stock.get('net_income') is not None and stock['net_income'] <= 0:
        return '不适用', '本期归母利润不为正；请使用有依据的前瞻盈利、资产或逐年现金流模型'
    if model == 'DDM':
        return '条件性参考', '需有可持续分红及未来派息率依据；留存再投资较多时，股息不能充分代表可分配能力'
    if model == 'PB':
        return '辅助比较', '账面资产对品牌、IP及轻资产业务表达有限；资产型及金融企业更需结合ROE和资产质量'
    if model == 'PEG':
        return '辅助比较', '目标PEG及盈利增长期需有依据；短期爆发增长不能直接外推为长期增长'
    if '潮玩' in str(stock.get('sector','')) or stock.get('code') == '09992':
        return ('主要方法候选' if model in ('DCF','路径DCF','PE') else '辅助比较',
                'IP与消费业务：DCF需拆解地区、IP、利润率和再投资，PE交叉验证；固定增长起点尚非完整经营预测')
    return ('主要方法候选' if model in preferred else '辅助比较', '根据业务类型初选；数据是否充分及参数依据仍需逐项检查')


def channel_check(channel):
    names = ("wholesale_price", "factory_price", "inventory_days", "contract_liability_yoy")
    missing = [key for key in (*names, "source", "observed_at") if channel.get(key) in (None, "")]
    if missing:
        return {"complete": False, "missing": missing, "warnings": ["渠道数据不完整：展示财报基础估值，未进行渠道校正"], "growth_delta": 0, "terminal_delta": 0}
    from datetime import date
    try:
        observed = date.fromisoformat(channel["observed_at"])
    except (TypeError, ValueError):
        raise ValueError("渠道观察日期格式为 YYYY-MM-DD") from None
    if observed > date.today():
        raise ValueError("渠道观察日期不能在未来")
    wholesale = number(channel["wholesale_price"], "批价", .001)
    factory = number(channel["factory_price"], "出厂价", .001)
    inventory = number(channel["inventory_days"], "库存天数", 0, 3650)
    change = number(channel["contract_liability_yoy"], "合同负债同比", -1, 10)
    warnings, growth, terminal = [], 0, 0
    if wholesale < factory:
        warnings.append("批价倒挂：按方案情景将永续增长下调 2 个百分点")
        terminal -= .02
    if inventory > 90:
        warnings.append("库存超过 90 天：按方案情景将永续增长下调 1 个百分点")
        terminal -= .01
    if change < -.20:
        warnings.append("合同负债同比下降超过 20%：按方案情景将预测期增长下调 3 个百分点")
        growth -= .03
    stale = (date.today() - observed).days > 31
    if stale:
        warnings.append("渠道观察超过 31 天：仅显示未经渠道校正的基础估值")
    return {"complete": not stale, "missing": [], "warnings": warnings, "growth_delta": growth, "terminal_delta": terminal, "source": str(channel["source"]), "observed_at": str(observed), "note": "调整幅度来自产品方案，为研究情景；未做历史校准。批价与出厂价须为同一产品规格。"}


def evaluate_base(stock, assumptions=None, channel=None, locked_route=None):
    a = dict(assumptions or {})
    currency = currency_context(stock)
    if currency['currency'] != 'UNKNOWN':
        stock = {**stock, 'valuation_currency': currency['currency']}
    category, models = locked_route or route(stock, a)
    try:
        check = channel_check(channel or {}) if category == "白酒" else None
    except ValueError as exc:
        check = {"complete": False, "missing": [], "warnings": [str(exc) + "；本次只计算财报基础估值"], "growth_delta": 0, "terminal_delta": 0}
    results = []
    def s(key, lo=None, hi=None):
        return number(stock.get(key), key, lo, hi)
    def p(key, lo=None, hi=None):
        return number(a.get(key), key, lo, hi)
    def years():
        value = p("years", 1, 30)
        if value != int(value):
            raise ValueError("years 必须为整数")
        return int(value)
    for model in models:
        role, rationale = suitability(model, stock, a)
        model_currency = model_currency_context(stock, model)
        item = {"model": model, "status": "missing", "value": None, 'role':role, 'suitability_reason':rationale, **model_currency}
        from valuation_review import bridge as bridge_review
        review=bridge_review(stock,model)
        if review:item['bridge_review']=review
        if model in ('PE','PEG'):
            item['share_basis_note']='归母净利润 / 当前快照股数为每股研究基准，不是披露 EPS；需核验普通股利润归属、库存股和潜在稀释。'
        if not model_currency['valuation_ready']:
            item['reason'] = model_currency['comparison_reason']
            results.append(item)
            continue
        if role == '不适用':
            item.update(status='not_applicable',reason=rationale)
            results.append(item)
            continue
        try:
            if (stock.get('valuation_model_blockers') or {}).get(model):
                raise ValueError(stock['valuation_model_blockers'][model])
            from equity_bridge import validate_shares, claims, EV_MODELS
            if model != 'DDM':validate_shares(stock)
            if model in EV_MODELS:claims(stock)
            from upgrade.research import advanced_value, ADVANCED
            if model in ADVANCED:
                item.update(advanced_value(model, stock, a))
                convert_model(stock,item)
                results.append(item)
                continue
            if model not in ("PB-ROE", "RIM", "PE", "PEG", "PS", "PB", "EV/EBITDA", "DCF", "DDM"):
                item.update(status="planned", reason="已识别适用框架，专用数据与计算器待接入")
                results.append(item)
                continue
            if model in ("PB-ROE", "RIM"):
                from equity_bridge import ordinary_book
                bv, bv_basis, book_calculation = ordinary_book(stock)
                if bv <= 0: raise ValueError('普通股净资产必须为正，不能进行正市净率估值')
                if book_calculation: item['ordinary_equity_calculation'] = book_calculation
                roe, r, g = p("sustainable_roe", -.5, 1), p("cost_equity", .001, 1), p("terminal_growth", -.5, .2)
                if r <= g:
                    raise ValueError("权益成本必须大于永续增长率")
                if model == "PB-ROE":
                    value = bv * (roe - g) / (r - g)
                    formula = "每股净资产 × (可持续 ROE − g) / (权益成本 − g)"
                else:
                    n, fade = years(), p("terminal_roe", -.5, 1)
                    book, value = bv, bv
                    schedule = []
                    for t in range(1, n + 1):
                        current_roe = roe + (fade - roe) * t / n
                        pv = (current_roe - r) * book / (1 + r) ** t
                        schedule.append({"year": t, "opening_book": round(book, 4), "roe": current_roe, "residual_pv": round(pv, 4)})
                        value += pv
                        book *= 1 + g
                    value += (fade - r) * book / (r - g) / (1 + r) ** n
                    item["schedule"] = schedule
                    formula = "每股净资产 + 逐年 ROE 衰减后的剩余收益现值 + 终值；账面净资产按 g 增长"
                item["effective_inputs"] = {"每股净资产": bv, "可持续ROE": roe, "权益成本": r, "长期增长": g}
                item["basis"] = bv_basis
                item["implied_pb"] = value / bv
            elif model in ("PE", "PEG"):
                from equity_bridge import ordinary_income
                income, income_note = ordinary_income(stock)
                if income <= 0: raise ValueError('普通股盈利必须为正，不能进行正市盈率估值')
                eps = income / s("shares", .000001)
                item['share_basis_note'] = income_note
                item['ordinary_income'] = income
                multiple = p("peer_pe", .001, 500) if model == "PE" else p("target_peg", .001, 10) * p("earnings_growth", .000001, 1) * 100
                item["effective_inputs"] = {"每股盈利": eps, "采用PE": multiple}
                value = eps * multiple
                formula = "每股盈利 × 参考 PE" if model == "PE" else "每股盈利 × 目标 PEG × 盈利增长率（工作台按百分比输入，如 20% 填 20；JSON/API 口径为小数 0.20）"
            elif model == "PS":
                item["effective_inputs"] = {"每股收入": s("revenue", .000001)/s("shares", .000001), "采用PS": p("peer_ps", .001, 100)}
                value = s("revenue", .000001) / s("shares", .000001) * p("peer_ps", .001, 100)
                formula = "每股收入 × 参考 PS（市值口径）"
            elif model == "PB":
                from equity_bridge import ordinary_book
                bv, bv_basis, book_calculation = ordinary_book(stock)
                if bv <= 0: raise ValueError('普通股净资产必须为正，不能进行正市净率估值')
                if book_calculation: item['ordinary_equity_calculation'] = book_calculation
                item["effective_inputs"] = {"每股净资产": bv, "采用PB": p("peer_pb", .001, 100)}
                item['basis']=bv_basis
                value = bv * p("peer_pb", .001, 100)
                formula = "每股净资产 × 参考 PB"
            elif model == "EV/EBITDA":
                item["effective_inputs"] = {"EBITDA": s("ebitda", .000001), "采用EV/EBITDA": p("peer_ev_ebitda", .001, 200), "净债务": s("net_debt"), "股数": s("shares", .000001)}
                bridge=claims(stock)
                value = (s("ebitda", .000001) * p("peer_ev_ebitda", .001, 200) - s("net_debt")-bridge) / s("shares", .000001)
                item['effective_inputs']['其他权益扣减']=bridge
                formula = "(EBITDA × 参考 EV/EBITDA − 净债务 − 已提供其他权益扣减) / 股数；未提供不代表已核实为零"
                item['basis']='集团合并EBITDA；少数股东权益、租赁及非经营资产未完整桥接时，仅作研究情景，不是最终普通股公允价值'
                item['cashflow_calculation']=stock.get('calculations',{}).get('ebitda')
            else:
                n = years()
                adjusted = bool(check and check["complete"])
                g = p("growth", -.8, 1) + (check["growth_delta"] if adjusted else 0)
                gt = p("terminal_growth", -.5, .2) + (check["terminal_delta"] if adjusted else 0)
                r = p("wacc" if model == "DCF" else "cost_equity", .001, 1)
                if r <= gt or g <= -1 or gt <= -1:
                    raise ValueError("折现率必须大于调整后的永续增长率，增长率必须大于 -100%")
                if model == "DCF":
                    if stock.get("dcf_blocked_reason"):
                        raise ValueError(str(stock["dcf_blocked_reason"]))
                    if a.get("fcff") is not None:
                        base = p("fcff", .000001)
                        item["basis"] = "用户录入 FCFF，需核查来源及口径"
                    elif stock.get('fcff') is not None:
                        base = s('fcff', .000001)
                        item['basis'] = '财报明细推导 FCFF；规范税率及经营项目分类待核验'
                        item['cashflow_calculation'] = stock.get('calculations', {}).get('fcff')
                    elif a.get('cashflow_basis')=='derived' and stock.get('fcff_estimate') is not None:
                        if s('fcff_estimate')<=0:
                            raise ValueError('财报推导FCFF研究起点为负；请在逐年现金流预测填写有依据的转正路径、融资和稀释，不能用固定增长率硬推转正。')
                        base=s('fcff_estimate',.000001)
                        item['basis']='财报推导FCFF研究起点；税率、一次性项目与营运资本待规范化，不是已核验的未来现金流预测'
                        item['cashflow_calculation']=stock.get('calculations',{}).get('fcff_estimate')
                    elif a.get("cashflow_basis", "strict") == "legacy":
                        base = s("fcf", .000001)
                        item["basis"] = "沿用旧版 FCF 近似口径；尚未完成 FCFF 校准"
                    else:
                        calc_key='fcff_estimate' if a.get('cashflow_basis')=='derived' else 'fcff'
                        missing=stock.get('calculations',{}).get(calc_key,{}).get('missing',[])
                        from financial_derivation import LABELS as input_labels
                        missing=[input_labels.get(k,k) for k in missing]
                        alignment=stock.get('calculations',{}).get(calc_key,{}).get('alignment_issues',[])
                        if alignment:raise ValueError('FCFF输入口径冲突：'+'；'.join(alignment))
                        raise ValueError("FCFF待补："+('、'.join(missing) or '经营EBIT、税率及营运资本变动')+"。负现金流可提供逐年fcff_path与融资依据，不应按固定增长率硬推转正。")
                else:
                    base = s("dps", .000001)
                    item["basis"] = stock.get("dividend_basis") or "数据接口提供的每股股利"
                factor = p("cashflow_factor", 0, 1) if "cashflow_factor" in a else 1
                base *= factor
                explicit = sum(base * (1 + g) ** t / (1 + r) ** t for t in range(1, n + 1))
                terminal = base * (1 + g) ** n * (1 + gt) / (r - gt) / (1 + r) ** n
                if model=='DCF':
                    item['enterprise_value']=explicit+terminal
                    item['terminal_share']=terminal/(explicit+terminal) if explicit+terminal else None
                    item['forecast_cashflows']=[{'year':t,'cashflow':base*(1+g)**t,'present_value':base*(1+g)**t/(1+r)**t} for t in range(1,n+1)]
                    item['equity_bridge']={'enterprise_value':explicit+terminal,'net_debt':stock.get('net_debt'),'other_claims':stock.get('equity_bridge_adjustment') or 0,'shares':stock.get('shares'),'note':'净债务或股数未核验时仅展示假设下的企业价值，不将其冒充每股价值。'}
                bridge=claims(stock) if model=='DCF' else 0
                value = (explicit + terminal - s("net_debt")-bridge) / s("shares", .000001) if model == "DCF" else explicit + terminal
                if check:
                    item["channel_status"] = "已按情景校正" if adjusted else "财报基础值，未作渠道校正"
                if adjusted:
                    bg, bt = p("growth", -.8, 1), p("terminal_growth", -.5, .2)
                    if r <= bt:
                        raise ValueError("折现率必须大于校正前的永续增长率")
                    bpv = sum(base * (1 + bg) ** t / (1 + r) ** t for t in range(1, n + 1))
                    bpv += base * (1 + bg) ** n * (1 + bt) / (r - bt) / (1 + r) ** n
                    item["baseline_value"] = round((bpv-s("net_debt")-bridge)/s("shares", .000001) if model=="DCF" else bpv, 4)
                item["effective_inputs"] = {"base_cashflow": base, "growth": g, "terminal_growth": gt, "discount_rate": r, "years": n, "cashflow_factor": factor}
                if model=='DCF':item['effective_inputs'].update(net_debt=stock.get('net_debt'),equity_bridge_adjustment=bridge,shares=stock.get('shares'))
                item["terminal_share"] = terminal / (explicit + terminal) if explicit + terminal else None
                formula = ("两阶段现金流折现减净债务及已提供的其他权益扣减，再除股数（现金流口径见下方）" if model == "DCF" else "两阶段每股股利折现")
            if not isfinite(value) or value <= 0:
                raise ValueError("模型未产生有效的正权益价值，不能用于估值比较")
            item.update(status="ok", value=round(value, 4), formula=formula)
        except ValueError as exc:
            item["reason"] = str(exc)
            from valuation_progress import enterprise_stage, missing_conditions
            item['missing_conditions']=missing_conditions(model,stock,a,str(exc))
            if model=='SOTP' and stock.get('segment_disclosure_reference'):
                item['segment_reference']=stock['segment_disclosure_reference']
            if model=='EV/EBITDA':
                progress=enterprise_stage(stock,a)
                if progress:item['enterprise_stage']=progress
        convert_model(stock,item)
        results.append(item)
    currency=display_currency_context(stock)
    valid = [item["value"] for item in results if item["status"] == "ok" and item.get('role')=='主要方法候选' and item['currency']==currency['currency']]
    divergence = (max(valid) - min(valid)) / min(valid) if len(valid) >= 2 and min(valid) > 0 else None
    warnings = list(check["warnings"]) if check else []
    warnings.append('增长、折现率和参考倍数均为研究假设；默认增长不从 ROE×留存率推导，企业现金流增长须核对再投资及资本回报。')
    warnings.extend(stock.get('data_issues') or [])
    from equity_bridge import EV_MODELS
    if any(m['model'] in EV_MODELS and m.get('role') != '不适用' for m in results):
        if stock.get('net_debt_note'): warnings.append(stock['net_debt_note'])
        if stock.get('equity_bridge_note'): warnings.append(stock['equity_bridge_note'])
        if stock.get('net_debt_unconfirmed_components'):
            prefix = '净债务采用已取得项目的条件性小计，尚未确认：' if stock.get('net_debt') is not None else '净债务尚无法计算，待核验：'
            warnings.append(prefix+'、'.join(stock['net_debt_unconfirmed_components'])+'；缺项没有证明为零，企业价值转股权价值需进一步核验。')
    if valid and min(valid) == 0:
        warnings.append("存在零权益情景，不计算以最小值为分母的模型分歧")
    if divergence is not None and divergence > (.3 if category == "白酒" else .5):
        warnings.append("估值不确定性极高：模型分歧超阈值，需核查增长、折现率和参考倍数；分歧本身不能证明渠道风险")
    if len(valid) < 2:
        warnings.append("有效模型不足两个，尚未完成交叉验证")
    if category == "银行":
        warnings.append("PB-ROE 与 RIM 同属剩余收益框架，相同假设下可能等价，不能视为独立证据")
    if any("旧版 FCF" in item.get("basis", "") for item in results):
        warnings.append("DCF 沿用原数据接口的 FCF 近似口径，可与旧流程对照；它不等同于已核验的 FCFF。严格口径可手动录入 FCFF。")
    if any((item.get("terminal_share") or 0) > .8 for item in results):
        warnings.append("终值占比超过 80%，结果对长期假设高度敏感")
    if not currency['valuation_ready']:
        warnings.append(currency['comparison_reason'])
    return {"category": category, "models": results, "channel": check, "divergence": divergence, "warnings": warnings, "assumptions": a, **currency, "note": "每股模型情景值；增长、折现率与参考倍数是可调整假设，非 API 给出的公允价值。", "price": stock.get("price")}


def radar(stocks, sector="", limit=10):
    """Transparent research triage, never a return prediction or AI consensus."""
    rows = []
    for stock in stocks:
        if sector and sector not in str(stock.get("sector", "")):
            continue
        score, reasons = 0, []
        for key, predicate, points, text in (
            ("net_income", lambda x: x > 0, 25, "样本净利润为正"),
            ("roe", lambda x: 10 <= x <= 40, 25, "样本 ROE 位于 10%–40%"),
            ("fcf", lambda x: x > 0, 25, "样本自由现金流为正"),
            ("net_debt", lambda x: x <= 0, 15, "样本为净现金或无净债务"),
            ("dps", lambda x: x > 0, 10, "样本有每股股利"),
        ):
            value = stock.get(key)
            if value is not None and predicate(number(value, key)):
                score += points
                reasons.append(text)
        category, models = route(stock, {})
        financial = bool(stock.get("is_financial")) or category in ("银行", "保险", "其他金融")
        rows.append({**{key: stock.get(key) for key in ("code", "name", "sector", "currency", "price")}, "score": None if financial else score, "reasons": reasons, "models": models, "data_source": "sample", "data_as_of": None, "risk": "渠道数据待核验" if category == "白酒" else "金融公司进入单独观察区，不与一般企业评分比较" if financial else "尚未核验前瞻增长与估值", "category": category})
    rows.sort(key=lambda row: (-(row["score"] if row["score"] is not None else -1), row["code"]))
    return {"items": rows[:limit], "pool_size": len(stocks), "matched": len(rows), "mode": "sample", "note": "仅扫描现有静态样例池，评分为研究排序规则，非全市场发现、实时推荐或投资胜率。金融公司不参与通用评分。"}


def evaluate(stock, assumptions=None, channel=None):
    from upgrade.research import enrich
    from upgrade.output_contract import attach
    return attach(enrich(stock, assumptions or {}, channel, evaluate_base), stock, assumptions or {}, channel, evaluate_base)
