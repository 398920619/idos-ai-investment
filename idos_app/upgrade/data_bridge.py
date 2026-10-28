"""Read-only adapter for the original provider; never modifies backend files."""
import copy
import json
import math
import re
import sqlite3
import subprocess
import sys
import time
import threading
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
    if value in ('腾讯', '腾讯股份', '腾讯控股', '腾讯控股有限公司'):
        return '00700'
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
    from input_alignment import report_date
    if data.get('report_date'):
        try: data['report_date']=report_date(data['report_date'])
        except ValueError: pass  # Keep unverified metadata; date-dependent actions validate it separately.
    if data.get("code") in ("601939", "00939"):
        data.update(sector="银行", is_financial=True)
    if (data.get("code") in ("601939", "00939")
            and data.get('report_date') == '2025-12-31'
            and data.get('financial_currency', 'CNY') == 'CNY'):
        # A dated reference is not a replacement for newer statements or user inputs.
        proof = data.setdefault('field_provenance', {})
        added = []
        for key, value in [('ordinary_bvps', 13.24), ('bank_model_roe', 10.04)]:
            if data.get(key) is not None or key in data.get('user_overrides', []) or (proof.get(key) or {}).get('user_supplied'):
                continue
            data[key] = value
            proof[key] = {'value':value, 'source':CCB_REPORT, 'observation_period':'2025-12-31',
                          'published_at':'2026-03-27', 'currency':'CNY' if key=='ordinary_bvps' else None,
                          'unit':'元/股' if key=='ordinary_bvps' else '%', 'status':'official_reference'}
            added.append(key)
        if added:
            data.update(financial_currency="CNY", valuation_currency="CNY",
                    bank_model_report_date="2025-12-31", bank_model_source=CCB_SOURCE,
                    bank_model_source_pdf=CCB_REPORT,
                    bank_model_note="仅对匹配 2025 年报的缺失普通股参数补充原文参考；已有值及用户输入保留，具体采用值见字段来源。不用于其他年度。H 股仅在汇率可靠时换算港币。")
    data["default_assumptions"] = dict(DEFAULTS)
    if data.get("bank_model_roe") is not None:
        data["default_assumptions"]["sustainable_roe"] = round(data["bank_model_roe"] / 100, 6)
    from valuation_review import GROWTH_NOTE, assumptions as assumption_basis
    data['assumption_basis']=assumption_basis(data)
    data['assumption_note']=GROWTH_NOTE
    if data.get('bank_model_roe') is not None:
        data['assumption_note']+=' 可持续 ROE 起点采用已标注年度的普通股 ROE，仍是未来研究假设。'
    provenance=copy.deepcopy(data.get('field_provenance',{}))
    for key in ('price','shares','revenue','net_income','fcf','net_debt','equity','ebitda','roe','dps','payout_ratio','ordinary_bvps','bank_model_roe'):
        if key in provenance:continue
        bank=key in ('ordinary_bvps','bank_model_roe') and data.get('bank_model_source')
        provenance[key]={'value':data.get(key),'source':data.get('bank_model_source_pdf') if bank else data.get('data_source','来源未提供'),
                         'observation_period':data.get('bank_model_report_date') if bank else (data.get('shares_as_of') or data.get('shares_reported_as_of')) if key=='shares' else data.get('as_of') if key=='price' else data.get('roe_period') if key=='roe' else data.get('payout_period') if key=='payout_ratio' else data.get('dps_period') if key=='dps' else data.get('report_date'),
                         'published_at':None,'fetched_at':data.get('fetched_at'),
                         'status':'missing' if data.get(key) is None else 'official_reference' if bank else 'sample' if data.get('data_source')=='sample' else 'retrieved_unverified'}
    data['field_provenance']=provenance
    return data


def sample_stock(code):
    if code in ("601939", "00939"):
        data = {"code":code,"name":"建设银行（A股）" if code=='601939' else '建设银行（H股）',
                "market":"A" if code=='601939' else 'HK',"currency":"CNY" if code=='601939' else 'HKD',"price":None,
                "report_date":"2025-12-31", "data_source":"official_reference", "notes":["官方年报参考，不含实时股价"]}
    elif code in SAMPLE_STOCKS:
        data = dict(SAMPLE_STOCKS[code], data_source="sample", notes=["原项目静态样例，非实时行情；财务字段未经本次核验"])
    else:
        raise ValueError("该公司没有离线样品，请选择实时模式")
    return supplement(data)


def stock_list():
    return [sample_stock("601939")] + [sample_stock(code) for code in SAMPLE_STOCKS]


def load_stock(query, mode="auto", refresh=False, *, cache_write=True):
    code = resolve(query)
    if mode == "sample":
        return sample_stock(code)
    if mode not in ("auto", "live"):
        raise ValueError("数据模式必须为 auto、live 或 sample")
    # Older HK snapshots predate the frozen, sourced FX observation.
    cache_version = 'v17' if code.isdigit() and len(code) == 5 else 'v14' if code.isdigit() and len(code) == 6 else 'v11'
    cache = BASE / "cache" / f"research-{cache_version}-{code}.json"
    from data_provider import snapshot_availability
    from recent_snapshot import has_statements, recover
    ah = code.isdigit() and len(code) in (5, 6)
    def previous(reason, current=None):
        try:
            recovered = recover(code, reason, current) if ah else None
            return supplement(recovered) if recovered else None
        except (ValueError, OSError, sqlite3.Error):
            return None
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
            # A/H critical-field failures must be retried on the next analysis,
            # rather than replayed as a successful 15-minute snapshot.
            if ah:
                available=data['data_availability']
                if not available['quote'] or not has_statements(data):
                    raise ValueError('A股/港股缓存缺关键字段，重新读取')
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
        if ah and not has_statements(data):
            reason = '本次接口未取得完整财报、股数或财报币种'
            recovered = previous(reason, data)
            if recovered:return recovered
            data['data_status']='partial'
            data['fetch_warning']=reason+'；仅保留实际取得的数据，不使用其他年度或样例补齐。'
        if cache_write:publish_stock(data)
        return supplement(data)
    except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
        reason = "原数据接口超过 65 秒未返回" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
        recovered = previous(reason)
        if recovered:return recovered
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


def publish_stock(stock, *, require_timestamp=False):
    """Publish only approved snapshots; never roll a newer source fetch backward."""
    import os,tempfile
    code=resolve(stock.get('code',''))
    if stock.get('data_source')!='live' or stock.get('snapshot_recovery'):
        raise ValueError('只能发布完整的实时接口快照')
    version='v17' if code.isdigit() and len(code)==5 else 'v14' if code.isdigit() and len(code)==6 else 'v11'
    cache=BASE/'cache'/f'research-{version}-{code}.json'
    cache.parent.mkdir(exist_ok=True)
    with _publication_lock:
        def timestamp(value):
            try:
                parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
                if parsed.tzinfo is None:raise ValueError('取数时间缺少时区')
                return parsed.astimezone(timezone.utc)
            except (ValueError,TypeError,AttributeError):raise ValueError('快照取数时间缺失或无效，请重新取数') from None
        before=after=None
        old={}
        if stock.get('fetched_at') or require_timestamp:after=timestamp(stock.get('fetched_at'))
        if cache.exists():
            try:
                old=json.loads(cache.read_text())
                if not isinstance(old,dict):old={}
                before=timestamp(old.get('fetched_at'))
            except (TypeError,ValueError):pass
        if before is not None and after is None:raise ValueError('新快照缺少可靠取数时间，不能覆盖已有快照')
        if before is not None and after is not None and before>after:
            raise ValueError('已有更新的正式快照，请重新预览')
        if cache.exists():
            from input_alignment import report_date
            try:old_period=report_date(old.get('report_date'))
            except (ValueError,AttributeError):old_period=''
            try:new_period=report_date(stock.get('report_date'))
            except ValueError:new_period=''
            if old_period and (not new_period or new_period<old_period):
                raise ValueError('新取数的财报期间较早或未知，保留已有正式财报')
        fd,tmp=tempfile.mkstemp(dir=cache.parent,suffix='.tmp')
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as out:out.write(json.dumps(stock,ensure_ascii=False,allow_nan=False))
            os.replace(tmp,cache)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)

_publication_lock=threading.Lock()
