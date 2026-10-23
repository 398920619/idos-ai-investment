"""Read-only adapter for the original provider; never modifies backend files."""
import copy
import json
import math
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent / "backend"))
from sample_data import SAMPLE_STOCKS

CCB_SOURCE = "https://ebank.ccb.com/chn/home/investor/summary/cwzy/index.shtml"
CCB_REPORT = "https://www.hkexnews.hk/listedco/listconews/sehk/2026/0327/2026032701092.pdf"
DEFAULTS = {"years": 5, "growth": .08, "terminal_growth": .02, "wacc": .09,
            "cost_equity": .10, "sustainable_roe": .12, "terminal_roe": .10,
            "peer_pe": 20, "peer_ps": 3, "peer_pb": 1, "target_peg": 1,
            "earnings_growth": .15, "peer_ev_ebitda": 10, "cashflow_basis": "derived"}


def resolve(query):
    value = str(query).strip()
    if value == '特变电工':
        return '600089'
    if value in ("建设银行", "建行", "建设银行A", "建设银行A股"):
        return "601939"
    if value in ("建设银行H", "建设银行H股", "建行港股"):
        return "00939"
    for code, item in SAMPLE_STOCKS.items():
        if value == item["name"]:
            return code
    import data_provider
    code, _ = data_provider.normalize_code(value)
    if not code or not re.fullmatch(r"[A-Z0-9.\-]{1,12}", code) or not re.search(r"[A-Z0-9]", code):
        raise ValueError("请输入股票代码，或选择列表中的公司名称；建设银行默认 A 股 601939，港股为 00939")
    return code


def supplement(stock):
    data = copy.deepcopy(stock)
    if re.sub(r'（[AH]股）$','',str(data.get('name',''))).endswith('银行') and '银行' not in str(data.get('sector','')):
        data['sector_original']=data.get('sector')
        data.update(sector='银行',is_financial=True,classification_note='名称识别的银行模型路由；行业接口缺失时避免套用企业FCFF，仍需复核业务性质')
    date=str(data.get('report_date') or '')
    if re.fullmatch(r'\d{8}',date):data['report_date']=f'{date[:4]}-{date[4:6]}-{date[6:]}'
    if data.get("code") in ("601939", "00939"):
        # Use directly disclosed ordinary BVPS, never infer it by NI / ROE.
        # CCB annual ordinary BVPS is RMB even for H shares.
        data.update(sector="银行", is_financial=True, ordinary_bvps=13.24,
                    valuation_currency="CNY", bank_model_roe=10.04,
                    bank_model_report_date="2025-12-31", bank_model_source=CCB_SOURCE,
                    bank_model_source_pdf=CCB_REPORT,
                    bank_model_note="银行模型使用已核验的 2025 年报普通股每股净资产 13.24 元、加权 ROE 10.04%；是固定年报基准，不声称为最新季报。H 股也先按人民币估值，不与港币股价直接比较。")
    data["default_assumptions"] = dict(DEFAULTS)
    if data.get("bank_model_roe") is not None:
        data["default_assumptions"]["sustainable_roe"] = round(data["bank_model_roe"] / 100, 6)
    elif data.get("roe") is not None and 0 < data["roe"] < 50:
        data["default_assumptions"]["sustainable_roe"] = data["roe"] / 100
    roe, payout = data.get("roe"), data.get("payout_ratio")
    if roe is not None and payout is not None:
        data["default_assumptions"]["growth"] = max(0, min(.20, roe / 100 * (1-min(1,max(0,payout)))))
    data["assumption_note"] = ("以披露 ROE 作可持续 ROE 起点，终期 ROE 10%、权益成本 10%、长期增长 2% 为研究假设，可修改。" if "银行" in data.get("sector", "") else "预测增长沿用旧版 ROE×留存率初值（可用时）；WACC 9%、权益成本 10%、永续增长 2%、参考 PE 20 倍为研究假设，可修改。")
    provenance=copy.deepcopy(data.get('field_provenance',{}))
    for key in ('price','shares','revenue','net_income','fcf','net_debt','equity','ebitda','roe','dps','payout_ratio','ordinary_bvps','bank_model_roe'):
        if key in provenance:continue
        bank=key in ('ordinary_bvps','bank_model_roe') and data.get('bank_model_source')
        provenance[key]={'value':data.get(key),'source':data.get('bank_model_source_pdf') if bank else data.get('data_source','来源未提供'),
                         'observation_period':data.get('bank_model_report_date') if bank else data.get('as_of') if key=='price' else data.get('report_date'),
                         'published_at':None,'fetched_at':data.get('fetched_at'),
                         'status':'missing' if data.get(key) is None else 'official_reference' if bank else 'sample' if data.get('data_source')=='sample' else 'retrieved_unverified'}
    data['field_provenance']=provenance
    return data


def sample_stock(code):
    if code == "601939":
        data = {"code":code,"name":"建设银行（A股）","market":"A","currency":"CNY","price":None,
                "report_date":"2025-12-31", "data_source":"official_reference", "notes":["官方年报参考，不含实时股价"]}
    elif code in SAMPLE_STOCKS:
        data = dict(SAMPLE_STOCKS[code], data_source="sample", notes=["原项目静态样例，非实时行情；财务字段未经本次核验"])
    else:
        raise ValueError("该公司没有离线样品，请选择实时模式")
    return supplement(data)


def stock_list():
    return [sample_stock("601939")] + [sample_stock(code) for code in SAMPLE_STOCKS]


def load_stock(query, mode="auto", refresh=False):
    code = resolve(query)
    if mode == "sample":
        return sample_stock(code)
    if mode not in ("auto", "live"):
        raise ValueError("数据模式必须为 auto、live 或 sample")
    cache = BASE / "cache" / f"research-v7-{code}.json"
    from data_provider import snapshot_availability
    def validated(data):
        if not isinstance(data, dict) or data.get('data_source') != 'live' or data.get('code') != code:
            raise ValueError('原接口或缓存未返回匹配公司的实时数据')
        availability = snapshot_availability(data)
        if not availability['usable']:
            raise ValueError('报价和有效财务数据均为空，不作为成功结果缓存')
        data['data_availability'] = availability
        data['data_status'] = 'available' if availability['quote'] and availability['financials'] else 'partial'
        return data
    if not refresh and cache.exists() and time.time() - cache.stat().st_mtime < 900:
        try:
            data = validated(json.loads(cache.read_text(encoding="utf-8")))
            data["cache_note"] = "最近 15 分钟内取得的原接口数据；部分缺失见数据可用性，行情时间见来源卡"
            return supplement(data)
        except (ValueError, OSError):
            pass  # Invalid or obsolete success records must be refreshed, not replayed.
    executable = BASE / ".venv" / "Scripts" / "python.exe"
    try:
        process = subprocess.run([str(executable) if executable.exists() else sys.executable,
                                  str(BASE / "provider_worker.py"), code],
                                 capture_output=True, text=True, encoding="utf-8", timeout=65)
        if process.returncode:
            try:detail=json.loads(process.stdout).get('error','原数据供应器失败')
            except (ValueError,AttributeError):detail='原数据供应器启动失败，检查本地运行日志'
            if '10013' in process.stderr:detail='运行环境禁止网络连接；请使用本机启动器启动服务，不是缺少AI密钥'
            raise ValueError(detail)
        data = validated(json.loads(process.stdout))
        cache.parent.mkdir(exist_ok=True)
        import os,tempfile
        fd,temp=tempfile.mkstemp(dir=cache.parent,suffix='.tmp')
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as out:out.write(json.dumps(data,ensure_ascii=False,allow_nan=False))
            os.replace(temp,cache)
        finally:
            if os.path.exists(temp):os.unlink(temp)
        return supplement(data)
    except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
        reason = "原数据接口超过 65 秒未返回" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
        if mode == "live":
            raise ValueError(reason) from None
        data = sample_stock(code)
        data["fetch_warning"] = reason + "；已明确切换到离线参考，请勿视为实时分析"
        return data


def clean(value):
    if isinstance(value, dict):
        return {str(k):clean(v) for k,v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if hasattr(value,"item"):
        return clean(value.item())
    if isinstance(value,float) and not math.isfinite(value):
        return None
    return value
