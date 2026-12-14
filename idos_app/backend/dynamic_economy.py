# -*- coding: utf-8 -*-
"""
IDOS 动态经济模型 —— 「可交互 · 可推演 · 可触发」的经济机器模拟器
架构（按《IDOS_动态经济模型与专家模型构建方案》）：
  数据与感知层：GDP/CPI/PMI/利率/汇率 实时接入（AKShare 宏观 + 腾讯汇率），失败回退内置快照
  分析与推演层：
    1) 周期定位模块（美林时钟：增长×通胀 → 复苏/过热/滞胀/衰退 + 跨资产轮动信号）
    2) 三模型集成预测（ARIMA baseline + RandomForest 主力 + GradientBoosting 核心，
       加权投票权重按 walk-forward 回测 RMSE 动态调整，输出 预测值+置信区间+分歧度）
    3) 宏观因子暴露矩阵（12 行业 × GDP/CPI/利率/汇率 β，动态权重按周期阶段调整）
    4) 情景推演器（四滑块 + 预设情景 + 政策乘数）
铁律：所有计算本地完成，不依赖 AI，可复现。
"""
import math
import re
import sqlite3
import time
import logging
import datetime
import warnings
from functools import lru_cache

import numpy as np

warnings.filterwarnings("ignore")
logger = logging.getLogger("idos.economy")

try:
    import pandas as pd
except Exception:  # pragma: no cover
    pd = None

# ---------------- 可选模型依赖（缺失时自动降级） ----------------
_HAS_SM = _HAS_SK = False
try:
    from statsmodels.tsa.arima.model import ARIMA as _ARIMA
    _HAS_SM = True
except Exception:
    pass
try:
    from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
    _HAS_SK = True
except Exception:
    pass

# =====================================================================
# 一、数据与感知层
# =====================================================================
# 内置兜底快照（2026-09-09 实测：AKShare 宏观 + 中美国债 + 腾讯汇率）
_BASELINE = {
    "as_of": "2026-09-09",
    "china": {
        "gdp_yoy": 5.2, "gdp_hist": [6.0, 5.9, 5.7, 5.4, 5.3, 5.2, 5.1, 5.2],
        "cpi_yoy": 0.4, "cpi_hist": [0.3, 0.2, 0.5, 0.4, 0.1, 0.3, 0.4, 0.4],
        "pmi": 49.4, "pmi_hist": [49.8, 49.5, 49.7, 49.3, 49.4],
        "lpr": 3.0, "bond10y": 1.68,
    },
    "usa": {
        "gdp": 3.3, "gdp_hist": [2.9, 3.1, 2.4, 2.8, 3.0, 3.3],
        "cpi_yoy": 3.4, "cpi_hist": [3.4, 3.5, 4.2, 3.8, 3.1, 3.4],
        "bond10y": 4.80, "bond10y_hist": [4.2, 4.5, 4.4, 4.7, 4.8, 4.8],
    },
    "fx": {"usdcny": 6.7065},
}

_CACHE = {"key": None, "data": None, "at": 0.0}
_CACHE_TTL = 6 * 3600  # 宏观数据 6 小时缓存

_GBK = "utf-8"


def _num(x):
    """安全转 float（NaN/None/空 → None）"""
    try:
        if x is None:
            return None
        f = float(x)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None


def _tail_vals(df, col, n=96, date_col=None):
    """DataFrame 取某列最近 n 个有效数值（按日期升序），返回 list[float]"""
    try:
        d = df.copy()
        if date_col and date_col in d.columns:
            d = d.sort_values(date_col)
        vals = [ _num(v) for v in d[col].tolist() ]
        vals = [v for v in vals if v is not None]
        return vals[-n:]
    except Exception:
        return []


def _fetch_china_gdp(ak):
    df = ak.macro_china_gdp()
    # 列「季度」形如 "2026年第1-2季度"，解析出可排序键
    rows = []
    for _, r in df.iterrows():
        q = str(r.get("季度", ""))
        y = _num(str(q)[:4])
        v = _num(r.get("国内生产总值-同比增长"))
        if y and v is not None:
            rows.append((int(y), q, v))
    rows.sort(key=lambda x: (x[0], len(x[1])))  # 同年内 累计季度越长越晚
    hist = [r[2] for r in rows][-24:]
    return hist


def _fetch_fx():
    """腾讯实时 USDCNY（实测最稳）"""
    import urllib.request
    url = "http://qt.gtimg.cn/q=whUSDCNY"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        txt = resp.read().decode(_GBK, errors="ignore")
    parts = txt.split("~")
    if len(parts) > 5 and _num(parts[3]):
        return _num(parts[3])
    return None


def fetch_macro(force=False):
    """
    拉取宏观数据快照（带 6h 缓存 + 逐项兜底）。
    返回结构：
    {as_of, china:{gdp_yoy,gdp_hist,cpi_yoy,cpi_hist,pmi,pmi_hist,lpr,bond10y,bond10y_hist},
     usa:{gdp,gdp_hist,cpi_yoy,cpi_hist,bond10y,bond10y_hist}, fx:{usdcny}, source}
    """
    now = time.time()
    if (not force) and _CACHE["data"] and (now - _CACHE["at"]) < _CACHE_TTL:
        return _CACHE["data"]

    snap = {"china": {}, "usa": {}, "fx": {}, "source": [], 'dated_china': {}}
    provenance={}
    def marked(country,key,source,period=None):
        provenance[country+'.'+key]={'source':source,'status':'retrieved_unverified','observation_period':period,'published_at':None,'fetched_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    def last_date(df,column):
        # Keep the provider label; never substitute today's retrieval date.
        return str(df[column].dropna().astype(str).sort_values().iloc[-1]) if column in df and not df[column].dropna().empty else None
    ak = None
    try:
        import akshare
        ak = akshare
    except Exception:
        pass

    # --- 中国 ---
    c = dict(_BASELINE["china"])
    if ak:
        try:
            from dated_macro import china
            dated=china('GDP');hist=[r['value'] for r in dated['rows']]
            snap['dated_china']['GDP']=dated
            if len(hist) >= 4:
                c["gdp_hist"], c["gdp_yoy"] = hist, hist[-1]
                c['gdp_periods']=[r['period'] for r in dated['rows']]
                marked('china','gdp_yoy',dated['source'],c['gdp_periods'][-1])
                snap["source"].append("中国GDP:AKShare/统计局")
        except Exception as e:
            logger.warning("china gdp fail: %s", e)
        try:
            from dated_macro import china
            dated = china("CPI")
            snap['dated_china']['CPI']=dated
            hist = [r["value"] for r in dated["rows"]]
            if len(hist) >= 6:
                c["cpi_hist"], c["cpi_yoy"] = hist, hist[-1]
                c['cpi_periods']=[r['period'] for r in dated['rows']]
                marked('china','cpi_yoy',dated['source'],c['cpi_periods'][-1])
                snap["source"].append("中国CPI:AKShare")
        except Exception as e:
            logger.warning("china cpi fail: %s", e)
        try:
            df = ak.macro_china_pmi_yearly()
            hist = _tail_vals(df, "今值", 96, date_col="日期")
            if len(hist) >= 6:
                c["pmi_hist"], c["pmi"] = hist, hist[-1]
                marked('china','pmi','AKShare macro_china_pmi_yearly',last_date(df,'日期'))
                snap["source"].append("中国PMI:AKShare")
        except Exception as e:
            logger.warning("china pmi fail: %s", e)
        try:
            df = ak.macro_china_lpr()
            hist = _tail_vals(df, "LPR1Y", 48, date_col="TRADE_DATE")
            if hist:
                c["lpr"] = hist[-1]
                marked('china','lpr','AKShare macro_china_lpr',last_date(df,'TRADE_DATE'))
        except Exception as e:
            logger.warning("lpr fail: %s", e)
        # 中美国债收益率（同源日频，含 10Y-2Y 期限利差）
        try:
            df = ak.bond_zh_us_rate()
            cn10 = _tail_vals(df, "中国国债收益率10年", 260, date_col="日期")
            us10 = _tail_vals(df, "美国国债收益率10年", 260, date_col="日期")
            if cn10:
                c["bond10y_hist"] = cn10[-120:]
                c["bond10y"] = cn10[-1]
                marked('china','bond10y','AKShare bond_zh_us_rate',last_date(df,'日期'))
            if us10:
                snap["usa"].setdefault("bond10y_hist", us10[-120:])
                snap["usa"]["bond10y"] = us10[-1]
                marked('usa','bond10y','AKShare bond_zh_us_rate',last_date(df,'日期'))
                snap["source"].append("中美国债:AKShare")
        except Exception as e:
            logger.warning("bond rate fail: %s", e)
    # --- 美国 ---
    u = dict(_BASELINE["usa"])
    if "bond10y_hist" in snap["usa"]:
        u["bond10y_hist"] = snap["usa"]["bond10y_hist"]
        u["bond10y"] = snap["usa"]["bond10y"]
    if not snap["source"]:
        snap["source"].append("内置快照（网络不可用，数据截至 2026-09-09）")

    # --- 汇率 ---
    try:
        fx = _fetch_fx()
        if fx:
            snap["fx"]["usdcny"] = fx
            marked('fx','usdcny','腾讯汇率；报价时间未保留')
            snap["source"].append("USDCNY:腾讯")
    except Exception as e:
        logger.warning("fx fail: %s", e)
    if "usdcny" not in snap["fx"]:
        snap["fx"]["usdcny"] = _BASELINE["fx"]["usdcny"]

    # Observation periods, not individual GDP release events. Independent
    # fixed public series are fetched concurrently to bound network waiting.
    from dated_macro import fred, FRED, FRED_LEVELS
    from concurrent.futures import ThreadPoolExecutor
    snap['dated_us']={}
    all_specs={**FRED, **FRED_LEVELS}
    with ThreadPoolExecutor(max_workers=6) as pool:
        pending={label:pool.submit(fred,*spec) for label,spec in all_specs.items()}
        for label,future in pending.items():
            prefix='gdp' if label=='美国实际GDP（季调环比折年率）' else 'cpi' if label=='美国总体CPI（未季调同比）' else None
            try:
                series=future.result()
                if not series['rows']:raise ValueError('观察值为空')
                snap['dated_us'][label]=series
                if prefix:
                    u[prefix+'_hist']=[r['value'] for r in series['rows']]
                    u['gdp' if prefix=='gdp' else 'cpi_yoy']=series['rows'][-1]['value']
                    u[prefix+'_periods']=[r['period'] for r in series['rows']]
                    marked('usa','gdp' if prefix=='gdp' else 'cpi_yoy',series['source'],u[prefix+'_periods'][-1])
                    provenance['usa.'+('gdp' if prefix=='gdp' else 'cpi_yoy')].update(status=series.get('status','live'),fetched_at=series.get('fetched_at'),warning=series.get('warning'),fetch_failures=series.get('fetch_failures',[]))
                snap['source'].append(label+':'+series['source']+' ['+series.get('status','live')+']')
            except Exception as exc:
                snap['dated_us'][label]={'rows':[],'error':type(exc).__name__,'source':'FRED/BEA/BLS','frequency':all_specs[label][1]}
                if prefix:
                    u[prefix+'_hist']=[]
                    u['gdp' if prefix=='gdp' else 'cpi_yoy']=None
    snap['field_provenance']={}
    for country, values in [('china',c),('usa',u),('fx',snap['fx'])]:
        baseline_values=_BASELINE.get(country,{})
        for key,value in values.items():
            if key.endswith(('_hist','_periods')):continue
            record=provenance.get(country+'.'+key,{'source':'内置参考，未核验原始发布日期','status':'fallback' if value is not None else 'unavailable','observation_period':None,'published_at':None,'fetched_at':None})
            snap['field_provenance'][country+'.'+key]={**record,'value':value}
    snap["china"] = c
    snap["usa"] = u
    snap["as_of"] = datetime.date.today().isoformat()
    try:
        from research_data import ingest_us_cpi
        ingest_us_cpi(snap)
    except (ValueError, OSError, KeyError, TypeError, sqlite3.Error) as exc:
        logger.warning("macro research index unavailable: %s", exc)
    _CACHE["data"] = snap
    _CACHE["at"] = now
    return snap


# =====================================================================
# 二、周期定位模块（美林时钟）
# =====================================================================
_CLOCK_ASSETS = {
    # 阶段: (建议超配, 建议低配, 逻辑)
    "复苏": ("股票", "现金/防御债", "增长回升+通胀回落 → 盈利分子端驱动，股票弹性最大"),
    "过热": ("商品", "长久期债券", "增长与通胀双升 → 实物资产跑赢，债券受折现率压制"),
    "滞胀": ("现金/短债", "股票", "增长回落+通胀高企 → 股债双杀，现金为王"),
    "衰退": ("债券", "周期股/商品", "增长通胀双落 → 宽松预期升温，长久期债券受益"),
}


def _zscore(latest, hist):
    if not hist or len(hist) < 6:
        return 0.0
    arr = np.asarray(hist[-36:] if len(hist) > 36 else hist, dtype=float)
    mu, sd = float(arr.mean()), float(arr.std(ddof=1)) if len(arr) > 1 else 1.0
    if sd < 1e-9:
        return 0.0
    return (latest - mu) / sd


def clock_position(snap, region="CN"):
    from macro_trend import clock
    return clock(snap, region)


# =====================================================================
# 三、三模型集成预测（ARIMA baseline + RF 主力 + GBM 核心）
# =====================================================================
def _arima_forecast(series, h=12):
    """ARIMA 基准：小网格按 AIC 选阶"""
    if not _HAS_SM or len(series) < 12:
        arr = np.asarray(series[-8:] or [0], dtype=float)
        return float(arr.mean()), float(arr.mean() - arr.std() - 1e-6), float(arr.mean() + arr.std() + 1e-6)
    y = np.asarray(series, dtype=float)
    best = None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for order in [(1, 0, 0), (2, 0, 0), (0, 1, 1), (1, 1, 1), (2, 1, 1)]:
            try:
                m = _ARIMA(y, order=order).fit()
                if (best is None) or (m.aic < best[0]):
                    best = (m.aic, m)
            except Exception:
                continue
    if best is None:
        mu = float(y.mean())
        return mu, mu - float(y.std()), mu + float(y.std())
    m = best[1]
    try:
        fc = m.get_forecast(steps=h)
        mu = float(np.asarray(fc.predicted_mean)[-1])
        ci = np.asarray(fc.conf_int(alpha=0.2))
        return mu, float(ci[-1][0]), float(ci[-1][1])
    except Exception:
        mu = float(y.mean())
        return mu, mu - float(y.std()), mu + float(y.std())


def _ml_forecast(series, h=12, kind="rf"):
    """机器学习主力：滞后特征 + 递归多步预测（RF / GBM）"""
    if not _HAS_SK or len(series) < 18:
        return None
    y = np.asarray(series, dtype=float)
    lags = 6
    X, yy = [], []
    for t in range(lags, len(y)):
        feats = list(y[t - lags:t])
        w3 = float(np.mean(y[t - 3:t])) if t >= 3 else float(y[t - 1])
        w6 = float(np.mean(y[t - 6:t])) if t >= 6 else w3
        feats += [w3, w6, float(np.diff(y[t - 6:t]).mean()) if t >= 7 else 0.0]
        X.append(feats)
        yy.append(float(y[t]))
    X, yy = np.asarray(X), np.asarray(yy)
    if len(X) < 10:
        return None
    if kind == "rf":
        m = RandomForestRegressor(n_estimators=150, max_depth=5, random_state=42, n_jobs=1)
    else:
        m = GradientBoostingRegressor(n_estimators=120, max_depth=2, learning_rate=0.06, random_state=42)
    m.fit(X, yy)
    # 残差 σ（用于区间）
    resid = yy - m.predict(X)
    sig = float(np.std(resid)) if len(resid) > 2 else 0.5
    hist = list(y[-lags:])
    cur = list(y[-6:])
    for _ in range(h):
        feats = list(hist[-lags:])
        w3 = float(np.mean(cur[-3:])) if len(cur) >= 3 else cur[-1]
        w6 = float(np.mean(cur[-6:])) if len(cur) >= 6 else w3
        d = float(np.mean(np.diff(cur[-6:]))) if len(cur) >= 7 else 0.0
        nxt = float(m.predict(np.asarray([feats + [w3, w6, d]]))[0])
        hist.append(nxt)
        cur.append(nxt)
    pred = hist[-1]
    return pred, pred - 1.28 * sig, pred + 1.28 * sig


def _walk_rmse(series, forecaster, n_test=8):
    """walk-forward 回测 → 权重依据"""
    y = list(series)
    if len(y) < n_test + 12:
        return None
    errs = []
    for k in range(n_test, 0, -1):
        train = y[:-k]
        try:
            out = forecaster(train, h=1)
            if out is None:
                return None
            errs.append(abs(out[0] - y[-k]))
        except Exception:
            return None
    return float(np.sqrt(np.mean(np.square(errs))))


def forecast_indicator(series, horizon=12, name=""):
    """
    三模型集成：ARIMA + RF + GBM
    权重 ∝ 1/walk-forward RMSE；输出预测值 + 置信区间 + 分歧度
    """
    series = [v for v in (series or []) if v is not None]
    if len(series) < 8:
        return None
    models = {"arima": None, "rf": None, "gbm": None}
    weights = {}
    try:
        models["arima"] = _arima_forecast(series, horizon)
    except Exception as e:
        logger.warning("arima fail %s: %s", name, e)
    try:
        models["rf"] = _ml_forecast(series, horizon, "rf")
    except Exception as e:
        logger.warning("rf fail %s: %s", name, e)
    try:
        models["gbm"] = _ml_forecast(series, horizon, "gbm")
    except Exception as e:
        logger.warning("gbm fail %s: %s", name, e)
    # walk-forward 权重（ARIMA 用轻量 AR(1) 估算权重，避免全网格重复拟合拖慢）
    def _fast_ar(s, h=1):
        arr = np.asarray(s, dtype=float)
        if len(arr) < 3:
            return None
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                m = _ARIMA(arr, order=(1, 0, 0)).fit()
                return (float(np.asarray(m.forecast(steps=h))[-1]),)
            except Exception:
                return None
    fc_map = {"arima": _fast_ar}
    if _HAS_SK:
        fc_map["rf"] = lambda s, h=1: _ml_forecast(s, h, "rf")
        fc_map["gbm"] = lambda s, h=1: _ml_forecast(s, h, "gbm")
    for k, fn in fc_map.items():
        if models.get(k) is None:
            continue
        try:
            rmse = _walk_rmse(series, fn)
            if rmse is not None and rmse > 1e-9:
                weights[k] = 1.0 / rmse
        except Exception:
            pass
    alive = {k: v for k, v in models.items() if v is not None}
    if not alive:
        return None
    if not weights:
        weights = {k: 1.0 for k in alive}
    wsum = sum(weights.get(k, 0.0) for k in alive) or 1.0
    preds = {k: v[0] for k, v in alive.items()}
    en = sum(preds[k] * (weights.get(k, 0.0) / wsum) for k in alive)
    los = min(v[1] for v in alive.values())
    his = max(v[2] for v in alive.values())
    spread = float(np.std(list(preds.values()))) if len(preds) > 1 else 0.0
    disagreement = round(spread / (abs(en) + 1e-9), 4)
    return {
        "forecast": round(float(en), 2),
        "lo": round(float(los), 2), "hi": round(float(his), 2),
        "models": {k: round(v[0], 2) for k, v in alive.items()},
        "weights": {k: round(weights.get(k, 0.0) / wsum, 3) for k in alive},
        "disagreement": disagreement,  # 分歧越大 → 不确定性越高
        "horizon": horizon, "interval_note":"模型区间包络，未校准覆盖率；不是统计置信区间",
    }


def _fx_forecast(snap, horizon=12):
    """USDCNY：中美 10Y 利差动量视角（简化利率平价）"""
    fx = snap["fx"]["usdcny"]
    cn = snap["china"].get("bond10y_hist") or []
    us = snap["usa"].get("bond10y_hist") or []
    drift = 0.0
    if cn and us:
        n = min(len(cn), len(us), 60)
        spread = [us[-n + i] - cn[-n + i] for i in range(n)] if n > 2 else []
        if len(spread) >= 12:
            # 近3月利差均值 - 前9月均值 → 美元相对人民币吸引力变化
            drift = (float(np.mean(spread[-3:])) - float(np.mean(spread[:-3]))) * 0.004
    f = fx * (1.0 + drift)
    vol = 0.025  # 年化波动 ~2.5%
    return {"forecast": round(f, 4), "lo": round(f * (1 - vol), 4), "hi": round(f * (1 + vol), 4),
            "models": {"利差动量": round(f, 4)}, "weights": {"利差动量": 1.0},
            "disagreement": 0.0, "horizon": horizon,
            "note": "基于中美10Y利差动量的简化利率平价；极端波动期汇率近乎不可预测（文档结论）"}


def build_forecasts(snap, rolling=None):
    """Dated forecasts; fallback snapshots cannot impersonate current forecasts."""
    from dated_macro import next_period, FRED
    out=[]
    # Compatibility summary now points to the NEXT period of the new saved
    # path. Auxiliary old models also use a one-period horizon matching their
    # weighting validation, rather than an unexplained 12-period endpoint.
    if rolling is None:
        from rolling_forecast import build
        rolling=build(snap)
    for series in rolling.get('series',[]):
        point=next(iter(series.get('path',[])),{})
        out.append({'name':series['name'],'current':series['input_rows'][-1]['value'] if series.get('input_rows') else None,
            'observation_period':series.get('last_observation'),'target_period':point.get('period'),
            'forecast':point.get('value'),'lo':point.get('lo'),'hi':point.get('hi'),
            'horizon':point.get('horizon',1),'freq':'季度' if series['frequency']=='quarterly' else '月','basis':series['basis'],
            'source':series.get('source'),'data_status':series.get('data_status'),
            'family':point.get('method_label','固定阻尼AR(1)' if point else '暂停预测')+' · 完整期限路径见年度预测',
            'note':'。'.join(filter(None,[point.get('selection_reason'),*series.get('limitations',[])[:1]])),
            'interval_note':point.get('interval_note','同期限误差样本不足时不显示范围')})
    specs=[('中国 PMI','china','pmi','pmi_hist',1,'monthly'),
           ('中国 10Y 国债%','china','bond10y','bond10y_hist',1,'trading_day'),
           ('美国 10Y 国债%','usa','bond10y','bond10y_hist',1,'trading_day')]
    def append(name,hist,h,freq,period,source,status,error=None):
        if freq=='monthly' and period:
            date_parts=re.match(r'(\d{4})\D+(\d{1,2})',period)
            if date_parts:
                observed=datetime.date(int(date_parts[1]),int(date_parts[2]),1)
                if (datetime.date.today()-observed).days>120:
                    status='stale_cache';error='最新取得的月度观察值已超过120天，保留历史值，暂停当前预测'
        row={'name':name,'current':hist[-1] if hist else None,'horizon':h,'freq':{'quarterly':'季度','monthly':'月','trading_day':'交易日'}[freq],
             'observation_period':period,'target_period':next_period(period,h,freq),'source':source,'data_status':status,'forecast':None}
        if status=='retrieved_unverified' and len(hist)>=10:
            predicted=forecast_indicator(hist,h,name)
            if predicted:row.update(predicted)
            else:row['note']='模型失败，未伪装降级成功'
        else:row['note']=error or '数据不足或使用内置回退值，停止当前预测'
        row['family']='本次实际模型：'+('、'.join(row.get('models',{})) or '无')
        out.append(row)
    for name,country,key,history,h,freq in specs:
        p=snap.get('field_provenance',{}).get(country+'.'+key,{})
        append(name,snap.get(country,{}).get(history) or [],h,freq,p.get('observation_period'),p.get('source'),p.get('status'))
    for name,spec in FRED.items():
        if name in ('美国实际GDP（季调环比折年率）','美国总体CPI（未季调同比）'):continue
        d=snap.get('dated_us',{}).get(name,{});rows=d.get('rows',[])
        status='stale_cache' if d.get('status')=='stale_cache' else 'retrieved_unverified' if rows else 'unavailable'
        append(name+'%', [r['value'] for r in rows],1,spec[1],rows[-1]['period'] if rows else None,d.get('source','FRED/BEA/BLS'),status,d.get('warning') or d.get('error'))
    fxp=snap.get('field_provenance',{}).get('fx.usdcny',{})
    fx = snap.get('fx',{}).get('usdcny')
    if (fx is not None and all(snap.get(country,{}).get('bond10y_hist') for country in ('china','usa'))
            and all(snap.get('field_provenance',{}).get(k,{}).get('status')=='retrieved_unverified' for k in ('fx.usdcny','china.bond10y','usa.bond10y'))):
        fxr=_fx_forecast(snap)
    else:fxr={'forecast':None,'note':'汇率或利差缺失或包含回退数据，不计算当前预测'}
    fxr.update(name='USDCNY',freq='月',family='利差情景规则（非LSTM/XGBoost）',current=fx,observation_period=fxp.get('observation_period'),target_period=None,interval_note='人为波动假设，未经概率校准')
    out.append(fxr)
    return out


# =====================================================================
# 四、宏观因子暴露矩阵 + 冲击传导 + 情景推演
# =====================================================================
# β 语义：该因子每 +1 单位（GDP/CPI 为 +1pp，利率为 +100bp，汇率为人民币贬值 +1%）
# 行业未来 12 个月预期超额收益变化（pp）。来源：方案文档 Table 7 扩展至 12 行业。
INDUSTRY_BETAS = {
    "银行":        {"gdp": +0.8, "cpi": -0.2, "rate": +1.2, "fx": -0.1, "sens": "高"},
    "保险":        {"gdp": +0.6, "cpi": +0.1, "rate": +0.8, "fx": -0.2, "sens": "高"},
    "房地产":      {"gdp": +0.5, "cpi": -0.3, "rate": -1.0, "fx": +0.1, "sens": "高"},
    "白酒/消费":   {"gdp": +0.6, "cpi": -0.9, "rate": -0.3, "fx": -0.2, "sens": "中"},
    "半导体/科技": {"gdp": +1.2, "cpi": -0.5, "rate": -0.8, "fx": +0.6, "sens": "高"},
    "软件/云计算": {"gdp": +1.0, "cpi": -0.6, "rate": -1.1, "fx": +0.3, "sens": "高"},
    "互联网/平台": {"gdp": +1.1, "cpi": -0.4, "rate": -0.7, "fx": +0.2, "sens": "高"},
    "新能源/电池": {"gdp": +1.3, "cpi": -0.6, "rate": -0.9, "fx": +0.5, "sens": "高"},
    "汽车/新能源": {"gdp": +1.4, "cpi": -0.5, "rate": -0.6, "fx": +0.7, "sens": "高"},
    "医药":        {"gdp": +0.5, "cpi": -0.1, "rate": -0.4, "fx": +0.1, "sens": "中"},
    "公用事业/铁路": {"gdp": +0.3, "cpi": +0.2, "rate": -0.5, "fx": -0.3, "sens": "中"},
    "能源/石油":   {"gdp": +0.4, "cpi": +0.9, "rate": +0.2, "fx": +0.3, "sens": "高"},
    # 潮玩/盲盒：可选消费属性（GDP↑利好），高估值情绪消费对折现率敏感（rate 负β大），
    # 海外收入占比高 → 人民币贬值反而增厚港币/美元收入（fx 正β）
    "潮玩/盲盒/Z世代": {"gdp": +1.0, "cpi": -0.7, "rate": -1.2, "fx": +0.8, "sens": "高"},
}

# 宏观冲击 → 资产价格映射（方案文档 Table 5）
SHOCK_MAP = [
    {"event": "GDP 超预期", "good": ["周期品", "工业", "可选消费", "汽车/新能源", "半导体/科技"],
     "bad": ["公用事业/铁路", "白酒/消费(防御型)"],
     "logic": "经济扩张 → 周期股盈利弹性大"},
    {"event": "CPI 超预期", "good": ["能源/石油", "公用事业(转嫁成本)"],
     "bad": ["消费品(成本压力)", "高估值成长(半导体/软件/互联网)"],
     "logic": "通胀 → 折现率上升 → 成长股估值受压"},
    {"event": "加息", "good": ["银行", "保险"],
     "bad": ["高负债行业", "房地产", "科技成长"],
     "logic": "净息差扩大 vs 融资成本上升"},
    {"event": "本币贬值(人民币)", "good": ["出口导向(汽车/机械/家电)", "能源/石油"],
     "bad": ["进口依赖(航空/造纸)", "公用事业/铁路"],
     "logic": "汇率传导至竞争力与成本"},
    {"event": "PMI 超预期", "good": ["制造业全链条", "新能源/电池", "汽车/新能源"],
     "bad": [],
     "logic": "景气度先行指标 → 盈利预期上调"},
]

PRESETS = {
    "乐观复苏": {"gdp_delta": +1.0, "cpi_delta": 0.0, "rate_bp": 0, "fx_pct": 0.0,
               "desc": "增长上行、通胀温和、政策按兵不动"},
    "温和衰退": {"gdp_delta": -1.5, "cpi_delta": -0.5, "rate_bp": -100, "fx_pct": 0.0,
               "desc": "需求走弱 → 央行降息 100bp 对冲"},
    "滞胀": {"gdp_delta": -1.0, "cpi_delta": +2.0, "rate_bp": +50, "fx_pct": +1.0,
             "desc": "供给冲击推升通胀，央行被迫紧缩，人民币承压"},
    "加息紧缩": {"gdp_delta": -0.3, "cpi_delta": +0.5, "rate_bp": +100, "fx_pct": -0.5,
               "desc": "通胀反弹 → 政策利率 +100bp，人民币走强"},
    "宽松刺激": {"gdp_delta": +0.8, "cpi_delta": +0.3, "rate_bp": -100, "fx_pct": +1.5,
               "desc": "降息+财政发力，信用扩张，人民币温和贬值"},
}

# 政策乘数（经验规则，展示用）
_POLICY_MULT = {
    "rate_gdp": -0.45,   # 每 +100bp → 4 个季度后 GDP 同比 -0.45pp
    "rate_cpi": -0.25,   # 每 +100bp → CPI -0.25pp
    "fiscal_gdp": +0.80, # 财政支出 +1% GDP → GDP +0.8pp
}


def _phase_weights(phase):
    """动态权重：各因子权重按当前周期阶段调整（文档：衰退期 GDP 权重高，通胀期 CPI 权重高）"""
    base = {"gdp": 1.0, "cpi": 1.0, "rate": 1.0, "fx": 1.0}
    if phase == "衰退":
        base.update({"gdp": 1.6, "cpi": 0.6})
    elif phase == "滞胀":
        base.update({"cpi": 1.6, "gdp": 1.2})
    elif phase == "过热":
        base.update({"cpi": 1.4, "rate": 1.3})
    elif phase == "复苏":
        base.update({"gdp": 1.4, "rate": 0.8})
    return base


def industry_impacts(gdp_delta, cpi_delta, rate_bp, fx_pct, phase="复苏"):
    """因子暴露矩阵 → 各行业 12 个月预期超额收益变化（pp），按周期动态加权"""
    w = _phase_weights(phase)
    r_unit = rate_bp / 100.0  # β 单位 = 100bp
    rows = []
    for ind, b in INDUSTRY_BETAS.items():
        contrib = {
            "gdp": round(b["gdp"] * w["gdp"] * gdp_delta, 2),
            "cpi": round(b["cpi"] * w["cpi"] * cpi_delta, 2),
            "rate": round(b["rate"] * w["rate"] * r_unit, 2),
            "fx": round(b["fx"] * w["fx"] * fx_pct, 2),
        }
        total = round(sum(contrib.values()), 2)
        rows.append({"industry": ind, "betas": b, "contribution": contrib, "impact": total})
    rows.sort(key=lambda r: r["impact"], reverse=True)
    return rows


def _cross_asset(gdp_delta, cpi_delta, rate_bp, fx_pct, phase):
    """跨资产信号：股票/债券/商品/黄金/现金（相对当前阶段的增量判断）"""
    s = []
    s.append({"asset": "股票", "delta": round(gdp_delta * 1.2 - cpi_delta * 0.6 - rate_bp / 100 * 0.8, 2),
              "logic": "盈利分子 vs 折现率分母的博弈"})
    s.append({"asset": "债券", "delta": round(-cpi_delta * 0.5 - rate_bp / 100 * 1.5 + max(0, -gdp_delta) * 0.5, 2),
              "logic": "通胀与政策利率主导，衰退避险加分"})
    s.append({"asset": "商品", "delta": round(cpi_delta * 1.1 + gdp_delta * 0.5, 2),
              "logic": "通胀对冲+实体需求"})
    s.append({"asset": "黄金", "delta": round(cpi_delta * 0.6 + fx_pct * 0.4 - rate_bp / 100 * 0.5, 2),
              "logic": "实际利率与汇率对冲"})
    s.append({"asset": "现金", "delta": round(rate_bp / 100 * 0.6 - abs(gdp_delta) * 0.2, 2),
              "logic": "持有成本与避险价值"})
    for x in s:
        x["signal"] = "利好" if x["delta"] > 0.2 else ("利空" if x["delta"] < -0.2 else "中性")
    return s


def run_scenario(gdp_delta=0.0, cpi_delta=0.0, rate_bp=0, fx_pct=0.0,
                 preset=None, sector=None, name=None):
    """
    情景推演器（四滑块 + 预设情景）。
    sector: 个股所属行业文本（用 industry.match_industry 匹配到 β 行）
    返回：预设列表、行业影响矩阵（排序）、跨资产信号、政策乘数解读、个股影响（可选）
    """
    snap = fetch_macro()
    clock_cn = clock_position(snap, "CN")
    baseline_phase = clock_cn["phase"]
    if preset and preset in PRESETS:
        p = PRESETS[preset]
        gdp_delta, cpi_delta = p["gdp_delta"], p["cpi_delta"]
        rate_bp, fx_pct = p["rate_bp"], p["fx_pct"]
    if gdp_delta < 0 and cpi_delta > 0:
        phase = "滞胀"
    elif gdp_delta > 0 and cpi_delta > 0:
        phase = "过热"
    elif gdp_delta > 0 and cpi_delta <= 0:
        phase = "复苏"
    elif gdp_delta < 0 and cpi_delta <= 0:
        phase = "衰退"
    elif cpi_delta > 0:
        phase = "滞胀" if baseline_phase in ("衰退", "滞胀") else "过热"
    elif cpi_delta < 0:
        phase = "衰退" if baseline_phase in ("衰退", "滞胀") else "复苏"
    else:
        phase = baseline_phase
    impacts = industry_impacts(gdp_delta, cpi_delta, rate_bp, fx_pct, phase)
    winners = [r["industry"] for r in impacts[:3]]
    losers = [r["industry"] for r in impacts[-3:]][::-1]
    res = {
        "preset": preset,
        "inputs": {"gdp_delta": gdp_delta, "cpi_delta": cpi_delta,
                   "rate_bp": rate_bp, "fx_pct": fx_pct},
        "baseline_phase": baseline_phase,
        "phase": phase,
        "phase_label":{"复苏":"增长升／通胀降","过热":"增长升／通胀升","滞胀":"增长降／通胀升","衰退":"增长降／通胀降"}.get(phase,phase), "phase_weights": _phase_weights(phase),
        "industry_impacts": impacts,
        "winners": winners, "losers": losers,
        "cross_asset": _cross_asset(gdp_delta, cpi_delta, rate_bp, fx_pct, phase),
        "policy": {
            "rate_gdp_pp": round(rate_bp / 100 * _POLICY_MULT["rate_gdp"], 2),
            "rate_cpi_pp": round(rate_bp / 100 * _POLICY_MULT["rate_cpi"], 2),
            "note": "经验乘数：政策利率每 ±100bp，约4个季度后 GDP 同比 %s%.2fpp、CPI %s%.2fpp；财政乘数约 %.1f"
                    % ("+" if rate_bp <= 0 else "-", abs(rate_bp / 100 * _POLICY_MULT["rate_gdp"]),
                       "+" if rate_bp <= 0 else "-", abs(rate_bp / 100 * _POLICY_MULT["rate_cpi"]),
                       _POLICY_MULT["fiscal_gdp"]),
        },
        "presets": {k: {"desc": v["desc"], "inputs": {kk: vv for kk, vv in v.items() if kk != "desc"}}
                    for k, v in PRESETS.items()},
        "as_of": snap["as_of"],
    }
    # 个股映射（可选）
    if sector:
        try:
            import industry as _ind
            db = _ind.match_industry(sector)
            key = next((k for k, v in _ind.INDUSTRY_DB.items() if v is db), None)
            if key in INDUSTRY_BETAS:
                b = INDUSTRY_BETAS[key]
                w = _phase_weights(phase)
                r_unit = rate_bp / 100.0
                contrib = {
                    "gdp": round(b["gdp"] * w["gdp"] * gdp_delta, 2),
                    "cpi": round(b["cpi"] * w["cpi"] * cpi_delta, 2),
                    "rate": round(b["rate"] * w["rate"] * r_unit, 2),
                    "fx": round(b["fx"] * w["fx"] * fx_pct, 2),
                }
                impact = round(sum(contrib.values()), 2)
                wacc_delta = round(rate_bp / 100 * 0.4, 2)  # 折现率联动（利率上行抬升 WACC，久期近似）
                res["stock"] = {
                    "name": name, "sector": sector, "matched": key,
                    "betas": b, "contribution": contrib,
                    "impact_pct": impact,
                    "wacc_delta_pp": wacc_delta,
                    "interpret": "情景下未来12个月预期超额收益约 %+.1fpp（行业β口径）；"
                                 "折现率联动约 %+.2fpp，估值端与盈利端叠加观察" % (impact, wacc_delta),
                }
        except Exception as e:
            logger.warning("stock mapping fail: %s", e)
    return res


def _legacy_forecast_backtest(n_test=12, min_train=16):
    """
    经济预测历史回测（诚实评估预测能力）

    做法：对每个核心宏观指标，用「只用当时已知数据」的 walk-forward 方式，
    逐点滚动预测下一期，再与真实值对比。任何用未来数据回看的做法都是自欺欺人。

    输出：每个指标的实际值序列 / 集成预测序列 / 基线(朴素: 上一期不变)序列
          + RMSE / MAE / 方向命中率 / 是否优于朴素基线。
    """
    snap = fetch_macro()
    # 从宏观数据源中挑出有历史序列的指标
    cands = []
    try:
        import akshare as ak
        raw = {}

        def _event_series(fn, label, n=160):
            """事件型宏观数据（商品/日期/今值）：按日期升序取最近 n 期的「今值」"""
            try:
                df = getattr(ak, fn)()
            except Exception as e:
                logger.debug("%s hist fail: %s", label, e)
                return
            if df is None or not len(df) or "今值" not in df.columns:
                return
            d = df.copy()
            d["_v"] = d["今值"].apply(_num)
            if "日期" in d.columns:
                d["_d"] = d["日期"].astype(str)
                d = d.sort_values("_d")
            # 同时剔除 None 与 NaN（宏观历史常含空档，NaN 会让 RMSE 变成 nan）
            vals = [x for x in d["_v"].tolist()
                    if x is not None and not (isinstance(x, float) and math.isnan(x))]
            if len(vals) >= min_train + 4:
                raw[label] = vals[-n:]

        _event_series("macro_china_gdp_yearly", "中国GDP同比")
        _event_series("macro_china_cpi_monthly", "中国CPI同比")
        _event_series("macro_china_pmi_yearly", "中国PMI")
        for k, v in raw.items():
            s = [x for x in (v or []) if x is not None]
            if len(s) >= min_train + 4:
                cands.append((k, s))
    except Exception as e:
        logger.warning("forecast backtest data fail: %s", e)

    out = {"as_of": snap.get("as_of"), "indicators": [], "note": ""}
    if not cands:
        out["note"] = "未取到足够长的宏观历史序列，无法做预测回测。"
        return out

    for name, series in cands:
        y = [float(v) for v in series]
        n = len(y)
        k = min(n_test, n - min_train)
        if k <= 2:
            continue
        actual, pred, naive = [], [], []
        for i in range(n - k, n):
            train = y[:i]
            try:
                f = forecast_indicator(train, horizon=1, name=name)
            except Exception:
                f = None
            p1 = None
            if f and f.get("forecast") is not None:
                fc = f["forecast"]
                p1 = _num(fc[0]) if isinstance(fc, (list, tuple)) else _num(fc)
            if p1 is None:
                # 集成失败时退化为 AR(1)：向均值回归
                try:
                    mu = float(np.mean(train))
                    p1 = float(0.7 * train[-1] + 0.3 * mu)
                except Exception:
                    continue
            actual.append(y[i])
            pred.append(p1)
            naive.append(train[-1])          # 朴素基线：下一期等于本期
        if len(actual) < 2:
            continue
        a = np.array(actual, dtype=float)
        p = np.array(pred, dtype=float)
        nv = np.array(naive, dtype=float)
        rmse_m = float(np.sqrt(np.mean((p - a) ** 2)))
        rmse_n = float(np.sqrt(np.mean((nv - a) ** 2)))
        # 方向命中率（预测的变化方向是否与真实一致）
        def _dir_hit(pred_arr):
            base = nv  # 以"上期实际值"为参照判断方向
            hit = tot = 0
            for j in range(len(a)):
                dp, da = pred_arr[j] - base[j], a[j] - base[j]
                if abs(da) < 1e-9:
                    continue
                tot += 1
                if (dp >= 0) == (da >= 0):
                    hit += 1
            return (hit / tot) if tot else None
        out["indicators"].append({
            "name": name,
            "points": len(a),
            "actual": [round(float(x), 3) for x in a],
            "pred": [round(float(x), 3) for x in p],
            "naive": [round(float(x), 3) for x in nv],
            "rmse_model": round(rmse_m, 4),
            "rmse_naive": round(rmse_n, 4),
            "mae_model": round(float(np.mean(np.abs(p - a))), 4),
            "mae_naive": round(float(np.mean(np.abs(nv - a))), 4),
            "dir_hit_model": _dir_hit(p),
            "dir_hit_naive": _dir_hit(nv),
            "beat_naive": bool(rmse_m < rmse_n),
            "skill_score": round(1 - rmse_m / rmse_n, 4) if rmse_n else None,
        })
    beat = sum(1 for i in out["indicators"] if i["beat_naive"])
    out["note"] = (
        "回测方法：逐点滚动、只用当时已知数据预测下一期（walk-forward），不存在未来函数。"
        "朴素基线=「下一期等于本期」。模型只有在 RMSE 低于基线时才算真有预测能力。"
        f"本次 {beat}/{len(out['indicators'])} 个指标跑赢基线。"
        "宏观数据发布滞后且频繁修订，短期预测本就困难——这里的目的不是证明模型多准，"
        "而是让你知道它什么时候不该被相信。"
    )
    return out


def dashboard():
    """经济观测表总入口：实时面板 + 周期时钟 + 预测 + 暴露矩阵 + 冲击映射"""
    snap = fetch_macro()
    from policy_context import current
    policy=current()
    from rolling_forecast import build as rolling_build, scheduler_status
    rolling=rolling_build(snap)
    return {
        "as_of": snap["as_of"],
        "source": snap["source"],
        "field_provenance":snap.get("field_provenance",{}),
        "us_policy":policy,
        # 官方来源链接（用户可自行点开查证，防"舆论糊弄"）
        "source_urls": {
            "中国GDP(国家统计局)": "https://data.stats.gov.cn/easyquery.htm?cn=B01",
            "中国CPI(国家统计局)": "https://data.stats.gov.cn/easyquery.htm?cn=B01",
            "中国PMI(国家统计局)": "http://www.stats.gov.cn/",
            "LPR(全国银行间同业拆借中心)": "https://www.chinamoney.com.cn/",
            "中美国债收益率": "https://yield.chinamoney.com.cn/",
            "美国GDP/CPI(BEA/BLS)": "https://www.bea.gov/data/gdp/gross-domestic-product",
            "USDCNY即期汇率": "https://qt.gtimg.cn/q=whUSDCNY",
            "数据接口": "AKShare(东方财富/新浪聚合) + 腾讯行情",
        },
        "snapshot": {
            "中国": {
                "GDP 同比%": snap["china"]["gdp_yoy"],
                "CPI 同比%": snap["china"]["cpi_yoy"],
                "制造业 PMI": snap["china"]["pmi"],
                "LPR 1Y%": snap["china"].get("lpr"),
                "10Y 国债%": snap["china"].get("bond10y"),
            },
            "美国": {
                "实际GDP 季调环比折年率%": snap["usa"]["gdp"],
                "CPI 同比%": snap["usa"]["cpi_yoy"],
                "10Y 国债%": snap["usa"].get("bond10y"),
            },
            "汇率": {"USDCNY": snap.get("fx",{}).get("usdcny")},
        },
        "clock": [clock_position(snap, "CN"), clock_position(snap, "US")],
        "forecasts": build_forecasts(snap, rolling),
        "rolling_forecast":rolling,
        "forecast_refresh":scheduler_status(),
        "betas": INDUSTRY_BETAS,
        "shock_map": SHOCK_MAP,
        "presets": {k: {"desc": v["desc"], "inputs": {kk: vv for kk, vv in v.items() if kk != "desc"}}
                    for k, v in PRESETS.items()},
        "baseline_note": "宏观β为研究性映射，非统计回归值。GDP/CPI 按指标与跨度比较阻尼 AR(1) 和上期增速不变，另列逐期回放误差。辅助指标单独估算。",
    }


if __name__ == "__main__":
    import json
    d = dashboard()
    print(json.dumps(d, ensure_ascii=False, indent=1)[:4000])


def forecast_backtest(n_test=8, min_train=24):
    from dated_macro import backtest
    return backtest(n_test, min_train)
