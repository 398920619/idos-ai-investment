"""Original current-year columns reviewed 2026-10-27; PDF pages, RMB million.

Never use comparative columns to extend coverage. Publication and exact-file
fingerprints are shared with hk_historical_sources. Signed working-capital
items are CASH movements (an inflow reduces the NWC investment).
"""


def fact(value, page, label):
    return {'value': value, 'page': page, 'label': label}


TENCENT = {}
for year, income_page, cash_page, lease_page, note_page, amounts in [
    (2024, 124, 133, 210, 255,
     (208099, 241485, 45018, 258521, 304705, 62927, 26394, 6727, 4482,
      27332, 28881, -1048, 20, 2632, 10872, -6765, -363, 16533)),
    (2025, 130, 139, 218, 263,
     (241562, 277249, 47448, 303052, 347751, 87482, 25399, -6, 6839,
      32799, 33229, -1242, -89, 17007, 13741, -18745, -331, 6143)),
]:
    keys = [
        ('operating_ebit', income_page, '报表经营利润（尚未规范化一次性项目）'),
        ('pretax_profit', income_page, '税前利润'),
        ('income_tax_expense', income_page, '所得税费用'),
        ('ocf', cash_page, '经营活动现金净额'),
        ('cash_generated_operations', cash_page, '经营产生现金（税前）'),
        ('ppe_cash', cash_page, '购建物业设备、在建工程及投资物业（含预付）'),
        ('intangible_cash', cash_page, '购买无形资产（含预付）'),
        ('land_cash', cash_page, '土地使用权净付款（负数为退款）'),
        ('right_of_use_additions', lease_page, '新增使用权资产（不含土地及企业合并）'),
        ('depreciation', note_page, '物业设备、投资物业及使用权资产折旧'),
        ('amortization', note_page, '无形资产及土地使用权摊销'),
        ('wc_receivables', note_page, '应收账款变动对现金的影响'),
        ('wc_inventory', note_page, '存货变动对现金的影响'),
        ('wc_prepaid', note_page, '预付、押金及其他资产变动对现金的影响'),
        ('wc_payables', note_page, '应付账款变动对现金的影响'),
        ('wc_other_payables', note_page, '其他应付款及应计费用变动对现金的影响'),
        ('wc_other_tax', note_page, '其他税务负债变动对现金的影响'),
        ('wc_deferred', note_page, '递延收入变动对现金的影响'),
    ]
    TENCENT[year] = {key: fact(value, page, label)
                     for (key, page, label), value in zip(keys, amounts)}


ALIBABA = {}
for year, cash_page, capex_page, depreciation_page, values in [
    (2024, 261, 262, 309, (182593, 32087, 842, 26640, 23344, 17864)),
    (2025, 61, 61, 104, (163509, 85972, 0, 29260, 24515, 13199)),
    (2026, 190, 190, 238, (76213, 126063, 874, 37067, 34963, 10051)),
]:
    keys = [
        ('ocf', cash_page, '经营活动现金净额'),
        ('ppe_land_cash', capex_page, '土地使用权、物业及设备购置'),
        ('intangible_cash', capex_page, '无形资产购置（2025年原文为破折号）'),
        ('mixed_depreciation', cash_page, '折旧、物业设备减值及土地经营租赁费用合计（不能代替折旧）'),
        ('depreciation', depreciation_page, '物业及设备折旧（附注单独披露）'),
        ('amortization', cash_page, '无形资产及授权版权摊销'),
    ]
    ALIBABA[year] = {key: fact(value, page, label)
                    for (key, page, label), value in zip(keys, values)}
