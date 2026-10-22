import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import us_cashflow_materials as material
import us_disclosures as sec
from financial_derivation import derive
import data_provider as dp

class CashflowTests(unittest.TestCase):
    def test_sec_attempted_when_primary_financial_source_empty(self):
        with patch.object(dp,'_fetch_us_eastmoney_quote',return_value=None),patch.object(dp,'_fetch_us_tencent_quote',return_value=None),patch.object(dp,'fetch_us_financials',return_value=None),patch.object(sec,'supplement',return_value={'report_date':'2026-01-25','ocf':100}) as supplement:
            out=dp.fetch_us_fundamentals('NVDA')
        supplement.assert_called_once_with({},'NVDA')
        self.assertEqual(out['ocf'],100)

    def test_unknown_historical_principal_not_replaced_by_latest(self):
        with patch.object(material.web_research,'retrieve') as fetch:
            out=material.supplement_nvidia({'report_date':'2024-01-28'})
        fetch.assert_not_called();self.assertNotIn('equipment_principal',out)

    def test_cash_basis_and_missing_principal(self):
        stock={'cashflow_derivation_method':'us_equipment_cash_basis','ocf':100,'interest_expense':5,'pretax_profit':100,'income_tax_expense':20,'capex':10,'stock_compensation':3,'equipment_principal':2}
        self.assertEqual(derive(stock)['fcff_estimate'],89)
        del stock['equipment_principal']
        self.assertIsNone(derive(stock).get('fcff_estimate'))

    def test_current_aggregate_not_double_counted(self):
        out=sec.debt_bridge({'debt_current':10,'short_debt':2,'long_debt_current':10,'long_debt_noncurrent':20,'cash':5,'finance_lease_liability':3})
        self.assertEqual(out['net_debt'],28)

if __name__=='__main__':unittest.main()
