"""Dated, reproducible rolling macro forecasts. No LLM, no trade decisions.

AR(1) and the last observed rate are evaluated at the horizon displayed.
Latest-vintage retrospective validation is kept separate from forecasts
actually saved before a subsequent observation became available locally.
"""
import calendar
import copy
import hashlib
import json
import math
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import local_store
from dated_macro import next_period

MODEL_VERSION = 'horizon-ar1-or-last/20261214.1'
MIN_PAIRS = 8
METHOD_LABELS = {'ar1': '阻尼 AR(1)', 'naive': '上期增速不变'}
FORECAST_KIND = 'macro_rolling_forecast'
OBSERVATION_KIND = 'macro_observation_vintage'
HORIZONS = {'quarterly': 12, 'monthly': 36}
STATUS_LABELS = {'observed': '已取得公布值', 'current_estimate': '当期估计',
                 'ended_estimate': '已结束、尚未取得公布值的估计',
                 'forecast': '预测', 'unavailable': '未取得，无法计算'}


def today():
    return datetime.now(ZoneInfo('Asia/Shanghai')).date()


def _number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def _canonical(period, frequency):
    import re
    pattern = r'^(\d{4})Q([1-4])' if frequency == 'quarterly' else r'^(\d{4})\D+(\d{1,2})'
    match = re.search(pattern, str(period))
    if not match:
        return None
    year, part = int(match[1]), int(match[2])
    if frequency == 'monthly' and not 1 <= part <= 12:
        return None
    return f'{year}Q{part}' if frequency == 'quarterly' else f'{year}-{part:02}'


def _bounds(period, frequency):
    if frequency == 'quarterly':
        year, quarter = int(period[:4]), int(period[-1])
        first, last = (quarter - 1) * 3 + 1, quarter * 3
    else:
        year, first = int(period[:4]), int(period[-2:])
        last = first
    return date(year, first, 1), date(year, last, calendar.monthrange(year, last)[1])


def _rows(data, frequency, as_of, levels=False):
    unique = {}
    raw = data.get('level_rows', []) if levels else data.get('rows', [])
    # Older source caches may carry the index beside the growth observation.
    if levels and not raw:
        raw = [{'period': r.get('period'), 'value': r.get('index_value'),
                'published_at': r.get('published_at')} for r in data.get('rows', [])]
    for row in raw:
        period = _canonical(row.get('period'), frequency)
        value = _number(row.get('value'))
        if row.get('published_at'):
            try:
                released = datetime.fromisoformat(str(row['published_at']).replace('Z', '+00:00'))
                if released.tzinfo:
                    released = released.astimezone(ZoneInfo('Asia/Shanghai'))
                if released.date() > as_of:
                    continue
            except ValueError:
                continue
        if period and value is not None and (not levels or value > 0) and _bounds(period, frequency)[1] <= as_of:
            unique[period] = {'period': period, 'value': value, 'published_at': row.get('published_at')}
    return [unique[p] for p in sorted(unique)]


def _contiguous_tail(rows, frequency):
    """A missing calendar period cannot be silently treated as the next lag."""
    start = 0
    for i in range(1, len(rows)):
        if next_period(rows[i-1]['period'], 1, frequency) != rows[i]['period']:
            start = i
    return rows[start:]


def _fit_path(values, steps, periods=None, frequency=None):
    """Fixed AR(1) with bounded persistence; no tune-on-test or model voting."""
    values = np.asarray(values[-60:], dtype=float)
    if len(values) < 12 or not np.isfinite(values).all():
        return None
    x, y = values[:-1], values[1:]
    if periods is not None:
        periods = periods[-60:]
        adjacent = np.asarray([next_period(a, 1, frequency) == b for a, b in zip(periods[:-1], periods[1:])])
        x, y = x[adjacent], y[adjacent]
        if len(x) < 10:return None
    denominator = float(np.sum((x - x.mean()) ** 2))
    fitted = float(np.sum((x - x.mean()) * (y - y.mean())) / denominator) if denominator > 1e-12 else 0.0
    phi = min(.95, max(0., fitted))
    anchor = float(values.mean())
    value = float(values[-1]); path = []
    for _ in range(steps):
        value = anchor + phi * (value - anchor)
        path.append(value)
    return {'values': path, 'parameters': {'persistence_raw': fitted, 'persistence_used': phi,
            'anchor_sample_mean': anchor, 'training_points': len(values), 'adjacent_training_pairs': len(x),
            'persistence_bound': [0., .95]},
            'method': '固定阻尼AR(1)：用最近最多60个观察中的日历相邻对估计持续性，限制为0—0.95，向同窗口样本均值回归；非经济结构模型'}


def _choose(pairs):
    """Same target periods for both competitors. Ties favour persistence."""
    if len(pairs) < MIN_PAIRS:
        return 'naive', f'同跨度可比样本少于{MIN_PAIRS}期，暂用上期增速'
    ar_loss = sum((p['forecast']-p['actual'])**2 for p in pairs)
    last_loss = sum((p['naive']-p['actual'])**2 for p in pairs)
    if ar_loss < last_loss and not math.isclose(ar_loss, last_loss, abs_tol=1e-12):
        return 'ar1', '同跨度历史误差较小，采用阻尼 AR(1)'
    return 'naive', '同跨度 AR 误差未低于上期不变，采用简单基准'


def validate_horizons(rows, frequency, max_horizon=None, n_test=12):
    """Compare AR and persistence, replaying the rule without unresolved targets."""
    max_horizon = max_horizon or HORIZONS[frequency]
    minimum = 24 if frequency == 'quarterly' else 36
    out = []; values = [r['value'] for r in rows]
    periods = [r['period'] for r in rows]
    fits = {}
    target_lookup = {r['period']: r for r in rows}
    for horizon in range(1, max_horizon + 1):
        pairs = []
        for cutoff in range(len(rows)-1, minimum-1, -1):
            target_period = next_period(periods[cutoff-1], horizon, frequency)
            if target_period not in target_lookup:
                continue
            if cutoff not in fits:
                fits[cutoff] = _fit_path(values[:cutoff], max_horizon, periods[:cutoff], frequency)
            fit = fits[cutoff]
            if not fit:
                continue
            prediction, actual = fit['values'][horizon-1], target_lookup[target_period]['value']
            pairs.append({'training_last_period': periods[cutoff-1],
                'target_period': target_period, 'horizon': horizon,
                'forecast': prediction, 'actual': actual, 'naive': values[cutoff-1],
                'status': 'retrospective_latest_vintage'})
            if len(pairs) >= 2*n_test+horizon:
                break
        pairs.reverse()
        details = pairs[-n_test:]
        # A previous origin's outcome can still be unknown at this origin
        # for multi-step forecasts. Never score it until its target has passed.
        for point in details:
            known = [p for p in pairs if p['target_period'] <= point['training_last_period']][-n_test:]
            method, _ = _choose(known)
            point.update(replay_method=method,
                         replay_forecast=point['forecast' if method == 'ar1' else 'naive'],
                         selection_points=len(known),
                         selection_last_target=known[-1]['target_period'] if known else None)
        selected, reason = _choose(details)
        row = {'horizon': horizon, 'frequency': frequency, 'points': len(details), 'details': details,
               'selected_model': selected, 'method_label': METHOD_LABELS[selected],
               'selection_reason': reason, 'selection_min_points': MIN_PAIRS,
               'status': 'evaluated' if len(details) >= 3 else 'insufficient_history',
               'note': '按指标和跨度独立比较。回放逐期按当时已到期的样本选法，使用最新修订历史，仍可能有修订偏差。'}
        if details:
            errors = np.asarray([p['actual']-p['forecast'] for p in details])
            naive_errors = np.asarray([p['actual']-p['naive'] for p in details])
            replay_errors = np.asarray([p['actual']-p['replay_forecast'] for p in details])
            rmse = float(np.sqrt(np.mean(errors**2))); naive = float(np.sqrt(np.mean(naive_errors**2)))
            row.update(rmse_model=rmse, rmse_naive=naive, mae_model=float(np.mean(abs(errors))),
                       bias_model=-float(errors.mean()), bias_naive=-float(naive_errors.mean()),
                       high_count=int(np.sum(errors < -1e-10)), low_count=int(np.sum(errors > 1e-10)),
                       closer_count=int(np.sum(abs(errors)+1e-10 < abs(naive_errors))),
                       rmse_replay=float(np.sqrt(np.mean(replay_errors**2))), bias_replay=-float(replay_errors.mean()),
                       beat_naive=rmse < naive, skill_score=1-rmse/naive if naive > 1e-12 else None)
            if len(details) >= MIN_PAIRS:
                row['error_range'] = np.quantile(replay_errors, [.1, .9]).tolist()
                row['interval_note'] = '点值加同跨度逐期回放误差（实际减预测）的10%和90%分位，未校准覆盖率，不是置信区间'
        out.append(row)
    return out


def _status(period, frequency, as_of, observed=False):
    if observed:
        return 'observed'
    first, last = _bounds(period, frequency)
    return 'ended_estimate' if last < as_of else 'current_estimate' if first <= as_of else 'forecast'


def _sources(snap, as_of):
    cn = snap.get('dated_china', {})
    # Compatibility with older dashboard snapshots, while keeping dates explicit.
    def china_source(kind, key):
        if cn.get(kind):
            return cn[kind]
        p = snap.get('field_provenance', {}).get('china.'+key, {})
        hist_key = 'gdp' if kind == 'GDP' else 'cpi'
        region = snap.get('china', {})
        return {'rows': [{'period': p0, 'value': v} for p0, v in zip(region.get(hist_key+'_periods', []), region.get(hist_key+'_hist', []))],
                'source': p.get('source'), 'fetched_at': p.get('fetched_at'), 'status': p.get('status', 'unavailable'),
                'frequency': 'quarterly' if kind == 'GDP' else 'monthly'}
    us = snap.get('dated_us', {})
    return [
        ('cn_gdp', '中国GDP累计同比', '中国', 'GDP', 'quarterly', '累计实际同比%；Q4累计同比即全年同比，其他季度不代表单季同比', china_source('GDP', 'gdp_yoy'), False),
        ('us_gdp', '美国实际GDP', '美国', 'GDP', 'quarterly', '季调环比折年率%；由GDPC1可比实际GDP水平重算', us.get('美国实际GDP水平（季调折年）', {}), True),
        ('cn_cpi', '中国CPI同比', '中国', 'CPI', 'monthly', '全国CPI月度同比%；没有指数时不计算全年平均涨幅', china_source('CPI', 'cpi_yoy'), False),
        ('us_cpi', '美国总体CPI同比', '美国', 'CPI', 'monthly', 'CPIAUCNS未季调指数的月度同比%；全年用全年平均指数比较', us.get('美国总体CPI（未季调同比）', {}), True)
    ]


def _prepare(snap, as_of):
    out = []
    for sid, name, country, metric, frequency, basis, source, use_levels in _sources(snap, as_of):
        levels = _rows(source, frequency, as_of, levels=True) if use_levels else []
        level_map = {r['period']: r['value'] for r in levels}
        rows = _rows(source, frequency, as_of)
        if sid == 'us_gdp':
            rows = []
            for r in levels:
                prev = level_map.get(next_period(r['period'], -1, frequency))
                if prev and prev > 0 and r['value'] > 0:
                    rows.append({'period': r['period'], 'value': ((r['value']/prev)**4-1)*100, 'published_at': r.get('published_at')})
        elif sid == 'us_cpi' and levels:
            rows = []
            for r in levels:
                prev = level_map.get(next_period(r['period'], -12, frequency))
                if prev and prev > 0 and r['value'] > 0:
                    rows.append({'period': r['period'], 'value': (r['value']/prev-1)*100, 'published_at': r.get('published_at')})
        contiguous = _contiguous_tail(rows, frequency)
        status = source.get('status', 'retrieved_unverified' if rows else 'unavailable')
        if rows and (as_of-_bounds(rows[-1]['period'], frequency)[1]).days > (180 if frequency == 'quarterly' else 120):
            status = 'stale_cache'
        out.append({'id': sid, 'name': name, 'country': country, 'metric': metric, 'frequency': frequency,
                    'basis': basis, 'source': source.get('source'), 'fetched_at': source.get('fetched_at'),
                    'source_vintage': source.get('vintage'), 'data_status': status,
                    'input_rows': rows, 'training_rows': rows, 'level_rows': levels,
                    'gap_note': '历史存在缺期：只用日历相邻的有效观察对估计持续性，不填补原始观察值、不把缺期压缩为一步；验证按真实日历目标配对' if len(contiguous) != len(rows) else None,
                    'last_observation': rows[-1]['period'] if rows else None})
    return out


def _annual(series, values, levels, actual_periods, year):
    sid = series['id']; frequency = series['frequency']
    row = {'year': year, 'value': None, 'status': 'unavailable', 'basis': '', 'note': ''}
    if sid == 'cn_gdp':
        period = f'{year}Q4'; row['value'] = values.get(period)
        row.update(basis='全年实际GDP同比%=当年Q4累计同比；没有平均四个累计同比',
                   status='observed' if period in actual_periods else 'forecast' if row['value'] is not None else 'unavailable')
        return row
    count = 4 if sid == 'us_gdp' else 12
    periods = [f'{year}Q{i}' if frequency == 'quarterly' else f'{year}-{i:02}' for i in range(1, count+1)]
    previous = [next_period(p, -count, frequency) for p in periods]
    complete = all(p in levels and levels[p] > 0 for p in periods+previous)
    if sid == 'us_gdp':
        row['basis'] = '全年实际GDP同比%=当年四季可比GDP水平均值/上年四季水平均值−1；未平均折年增速'
    else:
        row['basis'] = '全年CPI平均涨幅%=当年12个月指数均值/上年12个月指数均值−1；不是12月同比'
    if complete:
        current_average = sum(levels[p] for p in periods)/count
        prior_average = sum(levels[p] for p in previous)/count
        row.update(value=(current_average/prior_average-1)*100,
                   status='observed' if all(p in actual_periods for p in periods) else 'forecast',
                   current_average_level=current_average, prior_average_level=prior_average,
                   input_periods=periods+previous,
                   note='实际值与预测水平混合汇总' if not all(p in actual_periods for p in periods) else '全部期间已取得观察值')
    else:
        row['note'] = '缺少完整的当年与上年可比水平/价格指数，未用同比或折年率平均冒充全年增速'
    if series['metric'] == 'CPI':
        row.update(december_yoy=values.get(f'{year}-12'), december_basis='12月同比，独立于全年平均涨幅')
    return row


def _series_forecast(series, as_of):
    result = {k: copy.deepcopy(v) for k, v in series.items() if k not in ('training_rows',)}
    frequency = series['frequency']; horizon = HORIZONS[frequency]
    rows = series['training_rows']; actual = {r['period']: r['value'] for r in series['input_rows']}
    values = dict(actual); levels = {r['period']: r['value'] for r in series['level_rows']}
    actual_periods = set(levels) if series['id'] in ('us_gdp','us_cpi') else set(actual)
    fit = None
    reasons = []
    if series['data_status'] in ('stale_cache', 'fallback', 'unavailable'):
        reasons.append('当前数据不可用、已过期或仅为内置回退；保留观察值，暂停新预测')
    elif len(rows) < (24 if frequency == 'monthly' else 12):
        reasons.append('带日期有效历史不足；月度至少24期、季度至少12期，另须至少10对日历相邻观察')
    else:
        fit = _fit_path([r['value'] for r in rows], horizon, [r['period'] for r in rows], frequency)
        if not fit:reasons.append('日历相邻的有效训练对不足，未跨越缺期伪造滞后关系')
    validation = validate_horizons(rows, frequency) if fit else []
    path = []
    # A level may be published even when its growth rate is unknowable.
    # Retain this explanation even after later observations arrive or a
    # source becomes stale, and never overwrite a published level with a fit.
    missing_rates = {}
    if levels and series['id'] in ('us_cpi', 'us_gdp'):
        lag = -12 if series['id'] == 'us_cpi' else -1
        metric = '同比' if series['id']=='us_cpi' else '环比折年率'
        subject = '指数' if series['id']=='us_cpi' else 'GDP 水平'
        for period in levels:
            if period in actual or int(period[:4]) != as_of.year:
                continue
            prior = next_period(period, lag, frequency)
            missing_rates[period] = f'{subject}已取得，缺少{prior}基期，无法计算{metric}'
            reasons.append(period+' '+missing_rates[period])
    if fit:
        last = rows[-1]['period']
        for h, raw in enumerate(fit['values'], 1):
            score = validation[h-1]
            use_ar = score['selected_model'] == 'ar1'
            prediction = raw if use_ar else rows[-1]['value']
            period = next_period(last, h, frequency); v = prediction
            if period in levels:
                continue
            if series['id'] == 'us_gdp':
                base = levels.get(next_period(period, -1, frequency))
                if base and base > 0 and prediction > -100:
                    levels[period] = base*(1+prediction/100)**.25
                else:
                    reasons.append('实际GDP水平衔接不完整，停止水平外推'); break
            elif series['id'] == 'us_cpi':
                prior = next_period(period, -12, frequency)
                base = levels.get(prior)
                if levels and not base and _bounds(period,frequency)[1] <= as_of:
                    missing_rates[period] = f'缺少{prior}基期，已结束月份不再生成同比估计'
                    reasons.append(period+' '+missing_rates[period])
                    continue
                if base and base > 0 and prediction > -100:
                    levels[period] = base*(1+prediction/100)
                elif '上年同月指数缺失：继续同比路径，但该月指数和依赖它的年度平均不可计算' not in reasons:
                    reasons.append('上年同月指数缺失：继续同比路径，但该月指数和依赖它的年度平均不可计算')
            values[period] = v
            point = {'period': period, 'value': v, 'horizon': h, 'status': _status(period, frequency, as_of),
                     'status_label': STATUS_LABELS[_status(period, frequency, as_of)]}
            if period in levels:
                point['level'] = levels[period]
            point.update(raw_forecast=raw, naive_forecast=rows[-1]['value'],
                         selected_model=score['selected_model'], method_label=score['method_label'],
                         selection_reason=score['selection_reason'],
                         validation_points=score['points'], validation_rmse=score.get('rmse_model' if use_ar else 'rmse_naive'),
                         replay_rmse=score.get('rmse_replay'),
                         validation_naive_rmse=score.get('rmse_naive'), validation_status=score.get('status', 'insufficient_history'))
            if score.get('error_range'):
                point.update(lo=v+score['error_range'][0], hi=v+score['error_range'][1], interval_note=score['interval_note'])
            path.append(point)
    current_year = []
    by_period = {p['period']: p for p in path}
    count = 4 if frequency == 'quarterly' else 12
    for i in range(1, count+1):
        period = f'{as_of.year}Q{i}' if frequency == 'quarterly' else f'{as_of.year}-{i:02}'
        status = _status(period, frequency, as_of, period in actual) if period in values else 'unavailable'
        current_year.append({'period': period, 'value': values.get(period), 'status': status, 'status_label': missing_rates.get(period, STATUS_LABELS[status]),
                             'method_label': by_period.get(period, {}).get('method_label')})
    annual = [_annual(series, values, levels, actual_periods, y) for y in range(as_of.year, as_of.year+3)]
    for row in annual:
        if row['status'] != 'forecast':
            continue
        periods = [f"{row['year']}Q4"] if series['id'] == 'cn_gdp' else row.get('input_periods', [])
        row['forecast_inputs'] = [{'period': p, 'method_label': by_period[p]['method_label']}
                                  for p in periods if p in by_period]
        row['method_label'] = '、'.join(dict.fromkeys(p['method_label'] for p in row['forecast_inputs']))
    # Conditional sensitivity is explicit, fixed and separate from validation.
    # It does not pretend a hand-set shock is an optimistic/pessimistic probability.
    shock = 1.0 if series['metric'] == 'GDP' else .5
    if path:
        for direction, multiplier in [('lower', -1), ('higher', 1)]:
            scenario_values = dict(actual)
            scenario_levels = {r['period']: r['value'] for r in series['level_rows']}
            for point in path:
                period = point['period']; rate = point['value']+shock*multiplier
                scenario_values[period] = rate
                if series['id'] == 'us_gdp':
                    base = scenario_levels.get(next_period(period, -1, frequency))
                    if base and rate > -100:scenario_levels[period] = base*(1+rate/100)**.25
                elif series['id'] == 'us_cpi':
                    base = scenario_levels.get(next_period(period, -12, frequency))
                    if base and rate > -100:scenario_levels[period] = base*(1+rate/100)
            for annual_row in annual:
                sensitivity = annual_row.setdefault('sensitivity', {'unit': '百分点', 'shock_pp': shock,
                    'assumption': ('每个未来季度GDP增速' if series['metric']=='GDP' else '每个未来月份CPI同比')+f'在基准上±{shock}个百分点；固定研究假设，不代表概率或校准区间'})
                recomputed = _annual(series, scenario_values, scenario_levels, actual_periods, annual_row['year'])
                sensitivity[direction] = recomputed['value']
                if 'december_yoy' in recomputed:sensitivity[direction+'_december_yoy'] = recomputed['december_yoy']
    result.update(current_year=current_year, path=path, annual=annual,
                  validation=validation, parameters=fit['parameters'] if fit else None,
                  method=(f'每个指标按跨度分别比较最近最多12个同目标期的均方根误差。至少{MIN_PAIRS}组且 AR 严格胜出才采用，否则维持最近一期增速。'+fit['method']) if fit else None,
                  limitations=reasons+['单变量统计对照。上期不变指增速不变，水平仍可变化。不同跨度可能采用不同方法，路径转折不代表经济拐点。',
                    '回测使用本次可取得的最新修订历史，原始历史发布版本尚未接入；不能声称没有修订前视偏差。',
                    '不将模型范围称为置信区间，不将一年期回测成绩用于证明三年期预测可靠。'])
    if series['id'] == 'cn_gdp':
        result['limitations'].append('中国GDP为累计同比，各季度口径不同；此基准没有单季实际GDP水平，不能拆出单季增长或需求贡献。')
    return result


def _hash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def _input_identity(series):
    return [{k: r.get(k) for k in ('id','basis','frequency','data_status','input_rows','level_rows')} for r in series]


def _save_once(kind, payload, rid):
    # INSERT OR IGNORE in a transaction makes concurrent dashboard requests
    # deterministic without overwriting historical forecasts/observations.
    timestamp = local_store.now()
    with local_store.connection() as connection:
        connection.execute('INSERT OR IGNORE INTO records VALUES(?,?,?,?,?)',
            (rid, kind, json.dumps(payload, ensure_ascii=False, allow_nan=False), timestamp, timestamp))


def _observation_record(series, input_hash, generated_at):
    payload = {'schema': 'macro-observation/1', 'input_hash': input_hash, 'first_seen_at': generated_at,
               'note': 'first_seen指本机首次取得；不是官方初值发布日期。旧历史不能回填成曾经预测。',
               'series': [{k: r.get(k) for k in ('id','name','basis','frequency','source','fetched_at','source_vintage','input_rows','level_rows')} for r in series]}
    _save_once(OBSERVATION_KIND, payload, 'macroobs-'+input_hash)


def _evaluate_saved(current, old_forecasts, observation_records):
    first_seen = {}; revisions = []
    for record in reversed(observation_records):
        payload = record['payload']
        for series in payload.get('series', []):
            for row in series.get('input_rows', []):
                key = (series['id'], row['period'])
                entry = {'value': row['value'], 'seen_at': payload.get('first_seen_at'), 'source': series.get('source')}
                first_seen.setdefault(key, entry)
    latest = {(s['id'], r['period']): r['value'] for s in current for r in s['input_rows']}
    for key, entry in first_seen.items():
        if key in latest and abs(latest[key]-entry['value']) > 1e-10:
            revisions.append({'series_id': key[0], 'period': key[1], 'first_seen_value': entry['value'],
                              'latest_value': latest[key], 'revision': latest[key]-entry['value'], 'first_seen_at': entry['seen_at']})
    evaluated = []
    for record in old_forecasts:
        payload = record['payload']
        for series in payload.get('series', []):
            for point in series.get('path', []):
                key = (series['id'], point['period']); actual = first_seen.get(key)
                if not actual or payload.get('generated_at', '') >= (actual.get('seen_at') or ''):
                    continue
                latest_value = latest.get(key)
                evaluated.append({'forecast_id': record['id'], 'generated_at': payload['generated_at'],
                    'model_version': payload.get('model_version'),
                    'series_id': series['id'], 'period': point['period'], 'horizon': point['horizon'],
                    'forecast': point['value'], 'first_seen_actual': actual['value'], 'first_seen_at': actual['seen_at'],
                    'error_first_seen': point['value']-actual['value'], 'latest_actual': latest_value,
                    'error_latest': point['value']-latest_value if latest_value is not None else None,
                    'note': '真实已保存预测对本机后续首见值；首次取得值未核验是否为官方初值'})
    return {'points': evaluated[:120], 'point_count': len(evaluated), 'revisions': revisions,
            'note': '只评价新观察值进入本机以前已保存的预测；首次运行没有可结算记录。官方首次公布版本未接入，不能把本机首见值称为官方初值。'}


def _compare(new_series, previous):
    if not previous:
        return {'previous_id': None, 'changes': [], 'note': '首次保存，没有上轮预测可比较'}
    old = {(s['id'], p['period']): p['value'] for s in previous['payload'].get('series', []) for p in s.get('path', [])}
    changes = []
    for series in new_series:
        for point in series['path']:
            key = (series['id'], point['period'])
            if key in old:
                changes.append({'series_id': key[0], 'period': key[1], 'previous': old[key], 'latest': point['value'],
                                'change_pp': point['value']-old[key]})
    old_version = previous['payload'].get('model_version')
    return {'previous_id': previous['id'], 'previous_generated_at': previous['payload'].get('generated_at'),
            'previous_model_version': old_version, 'model_changed': old_version != MODEL_VERSION,
            'changes': changes, 'note': ('预测规则已变更，变化可能同时来自选法和数据更新。' if old_version != MODEL_VERSION else
                '同一规则下比较同目标期，差异可能来自修订或新增观察。')+'未做消费、投资等因果归因。'}


def build(snap, persist=True, as_of=None):
    as_of = as_of or today()
    if isinstance(as_of, str):
        as_of = date.fromisoformat(as_of)
    inputs = _prepare(snap, as_of); input_hash = _hash(_input_identity(inputs))
    rid = 'macrof-'+_hash({'inputs': input_hash, 'model': MODEL_VERSION, 'display_year': as_of.year})
    previous_records = local_store.records(FORECAST_KIND) if persist else []
    existing = next((r for r in previous_records if r['id'] == rid), None)
    if existing:
        saved = copy.deepcopy(existing['payload'])
        saved.update(record_id=rid, reused=True, viewed_at=datetime.now(timezone.utc).isoformat())
        # A calendar boundary changes a displayed label, not the previously
        # generated numerical prediction or its durable historical record.
        saved['display_status_as_of'] = as_of.isoformat()
        for series in saved.get('series', []):
            for point in series.get('path', [])+series.get('current_year', []):
                if point.get('status') == 'observed' or point.get('value') is None:continue
                status = _status(point['period'], series['frequency'], as_of)
                point.update(status=status, status_label=STATUS_LABELS[status])
        saved['history'] = [{'id': r['id'], 'generated_at': r['payload'].get('generated_at'), 'model_version': r['payload'].get('model_version')} for r in previous_records[:24]]
        return saved
    generated = datetime.now(timezone.utc).isoformat()
    series = [_series_forecast(s, as_of) for s in inputs]
    result = {'schema': 'macro-rolling/1', 'model_version': MODEL_VERSION, 'generated_at': generated,
              'as_of_date': as_of.isoformat(), 'display_status_as_of': as_of.isoformat(), 'display_year': as_of.year, 'input_hash': input_hash,
              'series': series, 'reused': False, 'record_id': rid if persist else None,
              'history_comparison': _compare(series, previous_records[0] if previous_records else None),
              'update_policy': '沿用6小时采集缓存；加载或巡检取得新增/修订数据后保存新一轮。相同输入和模型不重复保存。仅本地服务运行时执行，电脑关闭时不会更新。',
              'cost_note': '采集、重算、验证与保存均为本地规则和数学计算，不调用AI；更换模型规则需另行验收。',
              'validation_note': '按指标和跨度比较阻尼 AR 与上期增速不变。逐期选法回放只使用各起点已到期的样本。年度误差尚未独立回测，不继承季度模型的准确率。'}
    if persist:
        _observation_record(inputs, input_hash, generated)
        result['realized_evaluation'] = _evaluate_saved(inputs, previous_records, local_store.records(OBSERVATION_KIND))
        _save_once(FORECAST_KIND, result, rid)
        result['history'] = [{'id': rid, 'generated_at': generated, 'model_version': MODEL_VERSION}]+[
            {'id': r['id'], 'generated_at': r['payload'].get('generated_at'), 'model_version': r['payload'].get('model_version')} for r in previous_records[:23]]
    else:
        result['realized_evaluation'] = {'points': [], 'point_count': 0, 'revisions': [], 'note': '预览不保存，也不回填历史成绩'}
        result['history'] = []
    return result


def history():
    return [{'id': r['id'], 'generated_at': r['payload'].get('generated_at'),
             'model_version': r['payload'].get('model_version'), 'input_hash': r['payload'].get('input_hash')}
            for r in local_store.records(FORECAST_KIND)]


def get_record(rid):
    record = next((r for r in local_store.records(FORECAST_KIND) if r['id'] == rid), None)
    if not record:
        raise ValueError('预测版本不存在')
    return {**copy.deepcopy(record['payload']), 'record_id': rid}


def current_validation(snap=None):
    """No repeated heavy ML training; validates every displayed horizon."""
    if snap is None:
        from dynamic_economy import fetch_macro
        snap = fetch_macro()
    result = build(snap)
    indicators = []
    for series in result['series']:
        for score in series['validation']:
            if score['horizon'] not in (1, 2, 4, 8, 12, 24, 36):
                continue
            details = score['details']
            if len(details) < 3:
                continue
            target = next((p['period'] for p in series['path'] if p['horizon'] == score['horizon']), None)
            indicators.append({**score, 'name': series['name']+' · '+(target or '历史检验')+' · 提前'+str(score['horizon'])+('季' if series['frequency']=='quarterly' else '个月'),
                'dates': [p['target_period'] for p in details], 'actual': [p['actual'] for p in details],
                'target_period': target, 'replay_pred': [p['replay_forecast'] for p in details],
                'pred': [p['forecast'] for p in details], 'naive': [p['naive'] for p in details],
                'source': series['source'], 'vintage': series['source_vintage'], 'model_version': MODEL_VERSION})
    return {'as_of': result['generated_at'], 'indicators': indicators,
            'errors': [{'name': s['name'], 'error': '；'.join(s['limitations'][:1]), 'status': s['data_status']} for s in result['series'] if not s['path']],
            'note': result['validation_note']+' 全部成绩基于最新修订历史；首次公布版本未接入。',
            'realized_evaluation': result['realized_evaluation'], 'forecast_id': result.get('record_id')}


_SCHEDULER_TASK = None
_SCHEDULER_STATE = {'enabled': False, 'running': False, 'interval_seconds': 6*3600,
                    'last_started_at': None, 'last_success_at': None, 'next_run_at': None,
                    'last_error': None, 'last_record_id': None,
                    'note': '仅本地服务运行时检查；不调用AI。电脑或服务关闭时无法运行。'}


def scheduler_status():
    return copy.deepcopy(_SCHEDULER_STATE)


def refresh_once(force=False):
    """Public bounded collector for the scheduler/explicit local refresh."""
    from dynamic_economy import fetch_macro
    result = build(fetch_macro(force=force))
    return {'record_id': result.get('record_id'), 'reused': result['reused'],
            'generated_at': result['generated_at'],
            'available_series': sum(bool(s['path']) for s in result['series']),
            'series_count': len(result['series'])}


async def _refresh_loop():
    import asyncio
    from datetime import timedelta
    while True:
        _SCHEDULER_STATE.update(running=True, last_started_at=local_store.now(), next_run_at=None)
        try:
            result = await asyncio.to_thread(refresh_once, False)
            unavailable = 'available_series' in result and result['available_series'] == 0
            _SCHEDULER_STATE.update(last_error='采集检查已完成，但核心数据均不可用于新预测；请查看各来源状态' if unavailable else None,
                                    last_record_id=result.get('record_id'), last_result=result)
            if not unavailable:_SCHEDULER_STATE['last_success_at'] = local_store.now()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _SCHEDULER_STATE['last_error'] = type(exc).__name__+': '+str(exc)[:240]
        finally:
            _SCHEDULER_STATE['running'] = False
        _SCHEDULER_STATE['next_run_at'] = (datetime.now(timezone.utc)+timedelta(seconds=_SCHEDULER_STATE['interval_seconds'])).isoformat()
        await asyncio.sleep(_SCHEDULER_STATE['interval_seconds'])


def start_scheduler():
    """Called in FastAPI's running event loop; no OS task or startup mutation."""
    import asyncio
    global _SCHEDULER_TASK
    if _SCHEDULER_TASK is None or _SCHEDULER_TASK.done():
        _SCHEDULER_STATE.update(enabled=True, last_error=None)
        _SCHEDULER_TASK = asyncio.create_task(_refresh_loop(), name='idos-macro-refresh')
    return scheduler_status()


async def stop_scheduler():
    import asyncio
    global _SCHEDULER_TASK
    if _SCHEDULER_TASK and not _SCHEDULER_TASK.done():
        _SCHEDULER_TASK.cancel()
        try:
            await _SCHEDULER_TASK
        except asyncio.CancelledError:
            pass
    _SCHEDULER_TASK = None
    _SCHEDULER_STATE.update(enabled=False, running=False, next_run_at=None)
