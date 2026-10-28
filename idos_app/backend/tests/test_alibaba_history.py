"""Original fiscal disclosures, ordinary-share dividends and dated USD FX."""
import datetime as dt
from unittest.mock import patch
import unittest
from test_hk_historical import archive
import historical_research as h
import historical_fx as fx
import backtest

class AlibabaHistoryTests(unittest.TestCase):
    def original_rows(self, as_of=dt.date(2026,10,27), missing_usd=False):
        data=archive(('2024-05-22','2025-06-25','2026-06-17'))
        if not missing_usd:
            for rates in data['observations'].values(): rates['USD']=1.125
        with patch.object(h,'verified_document',return_value=True),patch.object(fx,'fetch',return_value=data),\
             patch('hk_fx.fetch',side_effect=AssertionError('no current FX')),\
             patch.object(backtest,'get_stock_data',side_effect=AssertionError('no latest snapshot')):
            return h.reconstruct('09988',years=4,as_of=as_of)

    def test_original_fiscal_year_shares_regular_dividends_and_income(self):
        r=self.original_rows();rows=r['operating_history']
        self.assertEqual([x['report_date'] for x in rows],['2024-03-31','2025-03-31','2026-03-31'])
        self.assertEqual([x['issued_shares'] for x in rows],[19469126956,18474235708,18580374278])
        self.assertEqual([x['net_income'] for x in rows],[80009e6,130109e6,103592e6])
        self.assertEqual([x['dps'] for x in rows],[.125,.13125,.13125])
        self.assertEqual([x['excluded_special_dps'] for x in rows],[.0825,.11875,None])
        self.assertEqual(r['coverage']['per_share_values'],3)
        for row in rows:
            self.assertEqual(row['currency'],'CNY');self.assertEqual(row['dividend_currency'],'USD')
            self.assertEqual(row['shares_as_of'],row['report_date'])
            self.assertLess(row['dividend_fx']['date'],row['published_at'])
            for key,value in row['ddm_scenarios'].items():
                self.assertAlmostEqual(value,row['original_ddm_scenarios'][key]*8,places=3)
        self.assertEqual(r['coverage']['strategy_eligible_years'],0);self.assertNotIn('metrics',r)

    def test_disclosure_gate_and_completed_fiscal_year_window(self):
        for day,expected in [(dt.date(2024,5,22),[]),(dt.date(2024,5,23),[2024]),
                             (dt.date(2026,3,30),[2024,2025]),(dt.date(2026,6,17),[2024,2025]),
                             (dt.date(2026,6,18),[2024,2025,2026])]:
            self.assertEqual([x['year'] for x in self.original_rows(day)['operating_history']],expected)

    def test_missing_usd_rate_never_uses_cny_rate_or_fixed_peg(self):
        r=self.original_rows(missing_usd=True)
        self.assertEqual(r['coverage']['per_share_values'],0)
        for row in r['operating_history']:
            self.assertEqual(row['fx']['status'],'available')
            self.assertEqual(row['dividend_fx']['status'],'unavailable')
            self.assertTrue(row['gaps']);self.assertTrue(all(x is None for x in row['ddm_scenarios'].values()))
            self.assertTrue(all(x is not None for x in row['original_ddm_scenarios'].values()))

    def test_official_path_avoids_failed_provider_and_dcf_does_not_become_ddm(self):
        with patch.object(h,'reconstruct',return_value={'status':'historical_reconstruction'}) as reconstruct,\
             patch.object(backtest,'_hk_monthly',side_effect=AssertionError('no provider history')):
            result=backtest.run_backtest('09988',market='HK',years=4)
            self.assertEqual(result['status'],'historical_reconstruction')
            reconstruct.assert_called_once()

        with patch('hk_historical_dcf.reconstruct',return_value={'reconstruction_model':'DCF'}) as call:
            self.assertEqual(backtest.run_backtest('09988',market='HK',model='DCF')['reconstruction_model'],'DCF')
            call.assert_called_once_with('09988',years=8)
