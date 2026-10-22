import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import data_provider as d
import valuation

class HKShareTests(unittest.TestCase):
    def test_total_issued_shares_not_h_shares(self):
        ak=Mock()
        ak.stock_financial_hk_report_em.return_value=pd.DataFrame()
        ak.stock_hk_financial_indicator_em.return_value=pd.DataFrame([{
            '已发行股本(股)':9103161440,'已发行股本-H股(股)':4000000000,
            '每股股息TTM(港元)':5.3,'派息比率(%)':18.07,
            '股东权益回报率(%)':9.97,'每股经营现金流(元)':16.94}])
        ak.stock_hk_dividend_payout_em.return_value=pd.DataFrame()
        ak.stock_hk_company_profile_em.return_value=pd.DataFrame()
        with patch.object(d,'_lazy_akshare',return_value=ak),patch.object(d,'_dc_get',return_value=[]):
            stock=d.fetch_hk_fundamentals('00700')
        self.assertEqual(stock['shares'],9103161440)
        self.assertIsNone(stock.get('fcf'))  # Operating cash flow cannot replace FCF.
        self.assertEqual(stock['financial_currency'],'UNKNOWN')

    def test_missing_shares_explained(self):
        result=valuation.run_valuation({'price':400,'fcf':1000000,'shares':0,'payout_ratio':.18})
        self.assertEqual(result['selection']['missing_fields'],['shares'])
        self.assertIn('股数',result['selection']['reasons'][0])
