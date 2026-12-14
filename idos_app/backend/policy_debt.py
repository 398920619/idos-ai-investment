"""U.S. federal fiscal-year debt accounting and conditional stress paths."""
from statistics import mean

TREASURY = 'https://fiscaldata.treasury.gov/static-data/published-reports/'
BUDGET = TREASURY + 'mts/MonthlyTreasuryStatement_202609.pdf'
DEBT_2026 = TREASURY + 'mspd-entire/MonthlyStatementPublicDebt_Entire_202609.pdf'
SOURCES = [
    ('2026 财年联邦收支与赤字 · 表1', BUDGET+'#page=5'),
    ('净利息支出 · 表9', BUDGET+'#page=37'),
    ('2025 财年末债务 · 表1', TREASURY+'mspd-entire/MonthlyStatementPublicDebt_Entire_202509.pdf#page=1'),
    ('2026 财年末债务与证券类别 · 表1', DEBT_2026+'#page=1'),
    ('BEA 名义 GDP 季度水平', 'https://fred.stlouisfed.org/data/GDP'),
    ('BEA 实际 GDP 季度水平', 'https://fred.stlouisfed.org/data/GDPC1'),
    ('CBO 2026 财年回顾', 'https://www.cbo.gov/publication/61986'),
    ('IMF 各经济体一般政府财政口径', 'https://www.imf.org/external/datamapper/datasets/FM'),
]

# All monetary amounts are billions of U.S. dollars, except chained real GDP.
FISCAL_YEARS = (
    {'year': 2025, 'public_debt': 30277.766, 'gross_debt': 37637.553,
     'receipts': 5234.616, 'deficit': 1775.369, 'net_interest': 970.359,
     'nominal_quarters': (29929.552, 30171.979, 30630.174, 31180.493),
     'real_quarters': (23641.759, 23650.213, 23884.563, 24112.966)},
    {'year': 2026, 'public_debt': 32425.013, 'gross_debt': 40171.825,
     'receipts': 5403.327, 'deficit': 1992.473, 'net_interest': 1051.754,
     'nominal_quarters': (31462.523, 31906.274, 32563.030, 33010.036),
     'real_quarters': (24125.479, 24274.383, 24408.011, 24611.077)},
)


def decompose(old, new):
    """Net interest / opening public debt is an implicit budget-cost proxy."""
    year_gdp = mean(new['nominal_quarters'])
    old_gdp = mean(old['nominal_quarters'])
    real_growth = mean(new['real_quarters']) / mean(old['real_quarters']) - 1
    growth = year_gdp / old_gdp - 1
    interest = new['net_interest'] / old['public_debt']
    start = old['public_debt'] / old_gdp
    end = new['public_debt'] / year_gdp
    carry = (interest-growth)/(1+growth)*start
    primary = (new['deficit']-new['net_interest'])/year_gdp
    residual = (new['public_debt']-old['public_debt']-new['deficit'])/year_gdp
    return {
        'start': start, 'end': end, 'nominal_gdp': year_gdp,
        'public_debt_growth': new['public_debt']/old['public_debt']-1,
        'gross_debt_growth': new['gross_debt']/old['gross_debt']-1,
        'nominal_growth': growth, 'real_growth': real_growth,
        'deflator_growth': (1+growth)/(1+real_growth)-1,
        'effective_rate': interest, 'growth_spread': growth-interest,
        'carry': carry, 'primary_deficit': primary, 'residual': residual,
        'interest_to_revenue': new['net_interest']/new['receipts'],
        'stabilizing_primary_deficit': -carry-residual,
        'adjustment_needed': end-start,
    }


def stress_path(debt_ratio, growth, effective_rate, primary_deficit, refi_share, rate_shock, year):
    """Reprice a stated fraction annually. A sensitivity, not an issuance forecast."""
    path = []
    rate_increase = 0.0
    for offset in range(1, 4):
        rate_increase += (rate_shock-rate_increase)*refi_share
        rate = effective_rate + rate_increase
        carry = (rate-growth)/(1+growth)*debt_ratio
        debt_ratio += carry+primary_deficit
        path.append({'year': year+offset, 'ratio': debt_ratio, 'effective_rate': rate,
                     'carry': carry, 'primary_deficit': primary_deficit, 'nominal_growth': growth})
    return path


def snapshot():
    old, new = FISCAL_YEARS
    facts = decompose(old,new)
    # Short-term original-issue Treasury bills, not all bonds with <=12 months left.
    composition = {'bills': 7117.937, 'notes': 16277.939, 'bonds': 5538.540,
                   'tips': 2172.034, 'floating': 707.947}
    from policy_maturity import reviewed_maturity
    maturity = reviewed_maturity()
    refi = (maturity['buckets'][0]['amount'] / sum(x['amount'] for x in maturity['buckets'])
             if maturity else composition['bills']/new['public_debt'])
    scenarios = [
        ('延续财年参数', 0, 0, 0),
        ('名义增长慢 1 个百分点', -.01, 0, 0),
        ('再融资成本高 1 个百分点', 0, 0, .01),
        ('初级赤字扩大 1 个百分点', 0, .01, 0),
    ]
    return {'scope':'美国公众持有联邦债务', 'year':new['year'], 'verified_at':'2026-11-23',
            'facts':facts, 'years':list(FISCAL_YEARS), 'composition':composition, 'maturity':maturity,
            'sources':SOURCES, 'refi_share':refi,
            'refi_basis': ('逐券明细中未来12个月到期占该样本余额的比重' if maturity
                          else '国库券余额占公众持有债务比重的情景代理。仍缺全部逐券剩余期限分布'),
            'scenarios':[{'name':name,'rows':stress_path(facts['end'],facts['nominal_growth']+dg,
                         facts['effective_rate'],facts['primary_deficit']+dp,refi,dr,new['year'])}
                         for name,dg,dp,dr in scenarios],
            'inflation': {'period':'2026-09', 'cpi_yoy':336.298/324.245-1, 'pce_yoy':132.257/127.601-1,
                          'source':'https://fred.stlouisfed.org/data/CPIAUCSL',
                          'pce_source':'https://fred.stlouisfed.org/data/PCEPI'},
            'market_yield': {'period':'2026-11-19', 'ten_year':.0504, 'one_year':.0462,
                             'source':'https://www.federalreserve.gov/releases/h15/'},
            'ai_called':False}
