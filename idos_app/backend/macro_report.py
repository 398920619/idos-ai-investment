"""Saved macro research with distinct observation, reference and model vintages."""
from copy import deepcopy
from datetime import datetime, timezone
import local_store


def _cell(value):
    return str(value if value is not None else '未提供').replace('|', '／').replace('\n', ' ')


def _table(headers, rows):
    return '\n'.join(['| '+' | '.join(map(_cell, headers))+' |',
                      '| '+' | '.join('---' for _ in headers)+' |']+
                     ['| '+' | '.join(map(_cell, row))+' |' for row in rows])


def _number(value):
    return format(value, '.2f') if isinstance(value, (int, float)) else '本次未取得'


def build(snapshot=None, outlook=None):
    if snapshot is None:
        from dynamic_economy import dashboard
        snapshot = dashboard()
    snapshot = deepcopy(snapshot)
    if outlook is None:
        from macro_outlook import public_outlook
        outlook = public_outlook()
    outlook = deepcopy(outlook)
    rolling = snapshot.get('rolling_forecast', {})
    generated = datetime.now(timezone.utc).isoformat()
    lines = ['# 中美经济观察与年度展望', '报告生成时间：'+generated,
             '## 年度展望与判断状态', str(outlook.get('primary_note')),
             '机构预测不是已实现数据。本机固定AR路径仅为统计对照；年度能力尚未独立验证。',
             '机构来源版本：'+str(outlook.get('catalog_version'))+'；核对时间：'+str(outlook.get('checked_at')),
             str(outlook.get('refresh_policy')), str(outlook.get('missing_year_note'))]
    for sid, name in [('cn_gdp', '中国GDP'), ('us_gdp', '美国GDP'), ('cn_cpi', '中国CPI全年平均'), ('us_cpi', '美国CPI全年平均')]:
        series = next((s for s in rolling.get('series', []) if s['id'] == sid), {})
        rows = []
        for year in outlook.get('years', []):
            a = next((a for a in series.get('annual', []) if a['year'] == year), {})
            refs = [r for r in outlook.get('rows', []) if r['series_id'] == sid and r['target_year'] == year]
            cited = '；'.join(r['institution']+' '+_number(r['value'])+'%（发布 '+r['published_at']+('；较旧出版物，并非最新观点' if r.get('freshness')=='older_publication' else '')+'）' for r in refs)
            rows.append([str(year)+'年', cited or '本版未收录可核对机构原值',
                         _number(a.get('value'))+'%' if a.get('value') is not None else '不可计算',
                         a.get('basis', '观察口径待补齐')+('；另列十二月同比 '+_number(a['december_yoy'])+'%，不是全年平均' if a.get('december_yoy') is not None else '')])
        lines += ['### '+name, _table(['目标年份', '机构预测（非实际值）', '本机统计对照（非主判断）', '口径与缺口'], rows)]
    lines += ['## 机构出处与定位', str(outlook.get('note'))]
    seen = set()
    for ref in outlook.get('rows', []):
        identity = (ref['institution'], ref['series_id'], ref['locator'])
        if identity in seen:
            continue
        seen.add(identity)
        lines.append('- '+ref['country']+' '+ref['metric']+'：['+ref['publication']+']('+ref['source_url']+')；发布 '+ref['published_at']+'；'+ref['locator']+'；'+ref['basis']+('；'+ref['source_note'] if ref.get('source_note') else ''))

    lines += ['## 当前观察与适用范围',
              '基于本次取得的快照，不把趋势象限等同于衰退认定或买卖建议。不同指标观察期不同；最新修订历史不等于当时可见版本。']
    for country, values in snapshot.get('snapshot', {}).items():
        lines += ['### '+country]
        lines += ['- '+name+'：'+_number(value) for name, value in values.items()]
        clock = next((c for c in snapshot.get('clock', []) if c.get('region') in (country, {'中国':'CN','美国':'US'}.get(country, country))), None)
        if clock:
            lines += ['研究象限：'+str(clock.get('phase_label') or clock.get('phase')),
                      '判断依据：'+str(clock.get('logic')),
                      '增长变化 '+str(clock.get('growth_change_pp', '未计算'))+'，通胀变化 '+str(clock.get('inflation_change_pp', '未计算'))+' 个百分点。',
                      str(clock.get('method') or '历史不足，不作周期判断')]
            for title, evidence in clock.get('trend_evidence', {}).items():
                lines += ['#### '+title+'趋势依据', str(evidence.get('reason') or evidence.get('method')),
                          _table(['观察期', '数值'], [(r['period'], r['value']) for r in evidence.get('rows', [])])]
    policy = snapshot.get('us_policy', {})
    lines += ['## 美国政策事实', str(policy.get('published_at') or '日期未取得')+' · '+str(policy.get('action') or '待核对'),
              str(policy.get('statement') or policy.get('note') or '本快照未包含政策公告'),
              '[美联储原文]('+str(policy.get('source') or 'https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm')+')',
              '政策事实独立于增长与通胀趋势象限，不从象限自动推导加息或降息。',
              '## 传导路径与反对证据',
              '- 需求变化可能影响销量与产能利用率，需由公司分部和订单数据确认。',
              '- 通胀和利率可能影响成本、融资和折现率，不能直接套成公司利润或股价变化。',
              '- 汇率影响取决于收入、成本、融资币种及套期保值，不能仅按上市地点判断。',
              '- 行业β是未做历史回归的预设条件系数；不以其数值宣称未来收益。',
              '## 季度与月份统计对照、历史能力']
    if rolling:
        lines += ['统计快照版本：'+str(rolling.get('record_id'))+'；生成时间：'+str(rolling.get('generated_at')),
                  str(rolling.get('update_policy')), str(rolling.get('cost_note')), str(rolling.get('validation_note'))]
        for series in rolling.get('series', []):
            lines += ['### '+str(series['name']), str(series['basis']),
                      _table(['当年目标期间', '数值%', '状态'], [(p['period'], _number(p.get('value')), p.get('status_label')) for p in series.get('current_year', [])]),
                      _table(['未来目标期', '统计对照%', '状态'], [(p['period'], _number(p.get('value')), p.get('status_label')) for p in series.get('path', [])]),
                      _table(['历史预测跨度', '样本', '模型RMSE', '上一期不变RMSE', '本样本比较'],
                             [(str(v['horizon'])+('季' if series['frequency']=='quarterly' else '月'), v['points'], _number(v.get('rmse_model')), _number(v.get('rmse_naive')), '优于基准' if v.get('beat_naive') else '未优于基准或历史不足')
                              for v in series.get('validation', []) if v['horizon'] in (1, 2, 4, 8, 12, 24, 36)]),
                      '限制：'+'；'.join(series.get('limitations', []))]
    else:
        lines.append('本次未取得完整统计预测快照，不从机构预测回填本机历史预测。')
    lines += ['## 观察数据来源与时点', _table(['字段', '来源', '观察期', '发布时间', '获取时间', '状态'],
              [(key, item.get('source'), item.get('observation_period'), item.get('published_at'), item.get('fetched_at'), item.get('status')) for key, item in snapshot.get('field_provenance', {}).items()])]
    partial = not rolling or any(v.get('status') in ('fallback','unavailable','stale_cache') for v in snapshot.get('field_provenance', {}).values())
    report = {'created_at':generated, 'markdown':'\n\n'.join(lines), 'snapshot':snapshot,
              'public_outlook':outlook, 'kind':'macro-report/2', 'status':'partial' if partial else 'generated'}
    report['id'] = local_store.add_record('macro_report', report)
    return report
