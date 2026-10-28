"""Reject known incompatible inputs; unknown metadata remains an explicit limitation."""
import re
from datetime import date


def report_date(value):
    """Normalize a provider's reporting date without inventing missing dates."""
    text = period(value)
    if not text:
        return ''
    candidate = text[:10]
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', candidate):
        raise ValueError('财报日期格式无效')
    return date.fromisoformat(candidate).isoformat()


def unknown_metadata(stock,keys):
    """Absence of a conflict is not evidence of compatible accounting scopes."""
    result=[]
    for key in dict.fromkeys(keys):
        if stock.get(key) is None or key in ('historical_tax_rate','normalized_tax_rate','ebit_unadjusted','delta_nwc_cashflow'):continue
        meta=(stock.get('field_provenance') or {}).get(key) or {}
        missing=[]
        if not (meta.get('observation_period') or meta.get('period')):missing.append('期间')
        if not (meta.get('currency') or meta.get('unit') in ('CNY','USD','HKD','EUR')):missing.append('币种')
        if not meta.get('unit'):missing.append('单位')
        if not meta.get('scope'):missing.append('报表范围')
        if missing:result.append({'field':key,'missing':missing})
    return result


def period(value):
    text=str(value or '').strip()
    if re.fullmatch(r'\d{8}',text):return text[:4]+'-'+text[4:6]+'-'+text[6:]
    return text.replace('/','-')


def conflicts(stock, keys):
    provenance=stock.get('field_provenance') or {}
    groups={'期间':{},'币种':{},'计量单位':{},'期间起点':{},'报表范围':{}}
    for key in keys:
        meta=provenance.get(key) or {}
        if stock.get(key) is None:continue
        values={'期间':period(meta.get('observation_period') or meta.get('period')),
                '期间起点':period(meta.get('start')),
                '币种':str(meta.get('currency') or (meta.get('unit') if meta.get('unit') in ('CNY','HKD','USD','EUR') else '') or ''),
                '计量单位':str(meta.get('unit') or ''),
                '报表范围':str(meta.get('scope') or '')}
        # SEC currency units and normalized monetary units all denote single units.
        if values['计量单位'] in ('CNY','HKD','USD','EUR','元','units'):values['计量单位']='single'
        if key in ('historical_tax_rate','normalized_tax_rate'):values['计量单位']='';values['币种']=''
        for dimension,value in values.items():
            if value:groups[dimension][key]=value
    return [dimension+'不一致：'+'、'.join(k+'='+v for k,v in rows.items())
            for dimension,rows in groups.items() if len(set(rows.values()))>1]
