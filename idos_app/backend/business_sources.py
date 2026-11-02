"""Manually checked disclosure leads, never calculator inputs or past snapshots."""
import copy

URL='https://prod-out-res.popmart.com/cms/ANNUAL_REPORT_2025_bd4e173872.pdf'

def for_report(report):
    report=report or {};c=report.get('company') or {};stock=(report.get('snapshot') or {}).get('stock') or {}
    if c.get('code')!='09992' or c.get('report_date')!='2025-12-31' or (stock.get('financial_currency') or stock.get('reporting_currency'))!='CNY':return []
    rows=[
      ('中国业务零售店期末数量','445 家',21,22,'Total 合計','期末店数不是加权营业月数，不能直接据此计算年化单店收入。'),
      ('中国业务零售渠道年度收入','10,075,432 千元 CNY',21,22,'Total 合計','收入包含中国内地和港澳台；缺少订单数、同店与新店营业月数，不替代每笔收入。'),
      ('计入销售成本的存货成本','8,507,015 千元 CNY',284,285,'EXPENSES BY NATURE','集团年度会计费用，未拆分渠道、现金支付及固定/变动属性，不是单位现金变动成本。'),
      ('集团员工福利费用','2,252,340 千元 CNY',284,285,'EXPENSES BY NATURE','集团费用不能全部摊给单店，也不能全部视为固定现金费。'),
      ('集团运输及物流费用','2,043,181 千元 CNY',284,285,'EXPENSES BY NATURE','缺少同渠道订单量及分摊；不得与按功能披露的费用重复相加。'),
    ]
    return copy.deepcopy([{'label':label,'display':display,'period':'2025-01-01 至 2025-12-31','source':URL+'#page='+str(pdf_page),
      'printed_page':printed,'pdf_page':pdf_page,'quote':quote,'limitation':limitation,'checked_at':'2026-11-01',
      'published_at':None,'classification':'本次人工核对的公开披露线索，非单位输入；不回填所选历史报告'} for label,display,printed,pdf_page,quote,limitation in rows])
