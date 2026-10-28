import sys
import unittest
from pathlib import Path
import pandas as pd
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from hk_financials import components, exact
from hk_disclosures import supplement
from financial_derivation import derive
from upgrade.engine import evaluate
from upgrade.data_bridge import DEFAULTS


def table(values):
    return pd.DataFrame([{'STD_ITEM_NAME':k,'AMOUNT':v} for k,v in values.items()])


class HKCashflowTests(unittest.TestCase):
    def stock(self):
        pl=table({'经营溢利':1000,'除税前溢利':1200,'税项':240,'除税后溢利':960})
        cf=table({'加:折旧及摊销':150,'营运资金变动前经营溢利':1400,'经营产生现金':1200})
        bs=table({'现金及等价物(非流动)':9999,'现金及等价物':500,'借款合计':100,'融资租赁负债(流动)':20,'融资租赁负债(非流动)':80})
        return dict(components(pl,cf,bs),code='01234',sector='消费',capex=100,right_of_use_additions=50,shares=100,net_income=900,financial_currency='CNY',valuation_currency='CNY',currency='HKD',equity=2000,dps=2)

    def test_cashflow_includes_new_leases_and_exact_cash(self):
        s=derive(self.stock())
        self.assertEqual(s['cash'],500)
        self.assertEqual(s['net_debt'],-300)
        self.assertEqual(s['delta_nwc_cashflow'],200)
        self.assertEqual(s['ebitda'],1150)
        self.assertEqual(s['fcff_estimate'],600) # 1000*.8+150-100-50-200
        self.assertIsNone(s.get('fcff'))
        result=evaluate(s,dict(DEFAULTS,growth=0,terminal_growth=0,wacc=.1))
        dcf=next(m for m in result['models'] if m['model']=='DCF')
        self.assertEqual(dcf['value'],63)
        self.assertEqual(result['currency'],'CNY')
        self.assertFalse(result['price_comparable'])

    def test_lease_additions_missing_not_zero(self):
        s=self.stock();s.pop('right_of_use_additions')
        result=derive(s)
        self.assertIsNone(result.get('fcff_estimate'))
        self.assertIn('right_of_use_additions',result['calculations']['fcff_estimate']['missing'])

    def test_reference_never_leaks_to_other_period_or_issuer(self):
        for code,date in [('09992','2026-12-31'),('01234','2025-12-31')]:
            s={'report_date':date}
            self.assertEqual(supplement(code,s),s)

    def test_reference_rejects_conflicting_statement(self):
        s=supplement('09992',{'report_date':'2025-12-31','net_income':1})
        self.assertNotIn('bank_borrowings',s)
        self.assertIn('冲突',s['data_warnings'][0])

    def test_financial_dcf_explicitly_inapplicable(self):
        r=evaluate(dict(self.stock(),is_financial=True,sector='银行'),DEFAULTS)
        self.assertEqual(next(m for m in r['models'] if m['model']=='DCF')['status'],'not_applicable')
        self.assertIn('DDM',[m['model'] for m in r['models']])

    def test_equity_bridge_deducted_once(self):
        s=dict(derive(self.stock()),equity_bridge_adjustment=100)
        r=evaluate(s,dict(DEFAULTS,growth=0,terminal_growth=0,wacc=.1))
        self.assertEqual(next(m for m in r['models'] if m['model']=='DCF')['value'],62)
        self.assertEqual(next(m for m in r['models'] if m['model']=='EV/EBITDA')['value'],117)

    def test_all_generic_models_visible(self):
        r=evaluate(derive(self.stock()),DEFAULTS)
        self.assertTrue({'DCF','DDM','PE','PEG','PB','EV/EBITDA'} <= {m['model'] for m in r['models']})
        self.assertTrue(all(m.get('suitability_reason') for m in r['models']))

    def test_cross_currency_dividend_yield_is_not_computed(self):
        import data_provider as dp
        fund=dict(self.stock(),dps_currency='CNY')
        with patch('hk_fx.fetch',return_value={'status':'unavailable'}),patch.object(dp,'fetch_quote',return_value={'price':100,'currency':'HKD','name':'测试公司'}),patch.object(dp,'fetch_hk_fundamentals',return_value=fund):
            s=dp.get_stock_data('01234',force_mode='live')
        self.assertIsNone(s['dividend_yield'])

    def test_research_question_does_not_imply_absent_evidence(self):
        from research_report import build
        r=build({'stock':self.stock(),'assumptions':DEFAULTS,'evidence':[{'section':'商业模式与价值链','claim':'存在业务材料','source':'测试文档'}]})
        section=r['markdown'].split('## 商业模式与价值链')[1].split('## ')[0]
        self.assertIn('存在业务材料',section)
        self.assertNotIn('暂时无法判断',section)

if __name__=='__main__':unittest.main()
