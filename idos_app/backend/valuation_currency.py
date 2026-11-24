"""Shared currency checks; no implicit foreign-exchange conversion."""
import math
import re


def currency_code(value):
    value = str(value or '').strip().upper()
    aliases = {'RMB': 'CNY', '人民币': 'CNY', '人民币元': 'CNY',
               '港元': 'HKD', '港币': 'HKD', '美元': 'USD'}
    value = aliases.get(value, value)
    return value if re.fullmatch(r'[A-Z]{3}', value) else None


def model_currency_context(stock, model):
    """DDM consumes per-share dividends, independently of statement currency.

    Preserve its explicitly declared original currency; never invent an FX rate.
    All enterprise/profit/book models continue to use financial currency.
    """
    if model == 'DDM' and 'dps_currency' in stock:
        stock = {**stock, 'financial_currency': stock['dps_currency'],
                 'valuation_currency': stock['dps_currency']}
    return currency_context(stock)


def currency_context(stock, valuation=None):
    """Keep historical unitless calculator calls usable, but never price-compare them."""
    valuation = valuation or {}
    # A result explicitly carries its conversion; validate it against the frozen
    # source snapshot instead of confusing display HKD with financial CNY.
    if valuation.get('fx_conversion',{}).get('status')=='converted':
        context=display_currency_context(stock,valuation.get('model'))
        if context.get('fx_conversion')==valuation['fx_conversion'] and context['currency']==valuation.get('currency'):
            if valuation.get('price_comparable') is False:context['price_comparable']=False
            return context
    if valuation.get("model") == "DDM" and "dps_currency" in stock:
        stock = {**stock, "financial_currency": stock["dps_currency"], "valuation_currency": stock["dps_currency"]}
    quote = currency_code(stock.get('currency') or valuation.get('quote_currency'))
    raw = stock.get('valuation_currency', stock.get('financial_currency', stock.get('currency')))
    if 'currency' in valuation:
        raw = valuation['currency']
    value_currency = currency_code(raw)
    financial = currency_code(stock.get('financial_currency'))
    declared = any(k in stock for k in ('currency', 'financial_currency', 'valuation_currency')) or 'currency' in valuation
    ready = bool(value_currency) or not declared
    reason = ''
    if declared and (not value_currency or ('financial_currency' in stock and not financial)):
        ready = False
        reason = '财报或估值币种未核验，暂停金额估值及现价比较。'
    elif financial and value_currency != financial:
        ready = False
        reason = '财报与估值币种不一致，尚未核验换汇，暂停金额估值。'
    price = stock.get('price')
    price_valid = isinstance(price, (int, float)) and not isinstance(price, bool) and math.isfinite(price) and price > 0
    comparable = ready and bool(value_currency and quote == value_currency) and price_valid
    if valuation.get('price_comparable') is False:
        comparable = False
    if not comparable and not reason:
        if not quote or not value_currency:
            reason = '报价或估值币种未核验，不能比较现价。'
        elif quote != value_currency:
            reason = f'估值为 {value_currency}、报价为 {quote}；未经核验换汇，不计算相对现价指标。'
        elif not price_valid:
            reason = '缺少有效现价，不能计算相对现价指标。'
        else:
            reason = '本次估值未确认可与现价比较。'
    return {'currency': value_currency or 'UNKNOWN', 'quote_currency': quote or 'UNKNOWN',
            'valuation_ready': ready, 'price_comparable': bool(comparable),
            'comparison_reason': reason}


def display_currency_context(stock, model=None):
    context=model_currency_context(stock,model) if model else currency_context(stock)
    original=context['currency']
    context={**context,'calculation_currency':original}
    if stock.get('market')!='HK' or context['quote_currency']!='HKD' or original=='HKD' or not context['valuation_ready']:
        return context
    from hk_fx import conversion
    fx=conversion(stock,original)
    context['fx_conversion']=fx
    if fx['status']=='converted':
        price=stock.get('price')
        comparable=isinstance(price,(int,float)) and not isinstance(price,bool) and math.isfinite(price) and price>0
        context.update(currency='HKD',price_comparable=comparable,
                       comparison_reason='' if comparable else '缺少有效现价，不能比较现价。')
    else:context.update(price_comparable=False,comparison_reason=fx['reason'])
    return context


def convert_model(stock, item):
    """Convert only final per-share outputs; detailed inputs remain original currency."""
    context=display_currency_context(stock,item.get('model'))
    item.update(context)
    fx=context.get('fx_conversion',{})
    if item.get('status')=='ok' and fx.get('status')=='converted':
        item['original_value']=item['value']
        item['value']=round(item['value']*fx['rate'],4)
        if item.get('unfloored_value') is not None:
            item['original_unfloored_value']=item['unfloored_value']
            item['unfloored_value']=round(item['unfloored_value']*fx['rate'],4)
        if item.get('baseline_value') is not None:
            item['original_baseline_value']=item['baseline_value']
            item['baseline_value']=round(item['baseline_value']*fx['rate'],4)
    return item
