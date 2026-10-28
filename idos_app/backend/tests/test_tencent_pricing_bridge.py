"""Original-vintage hedge marks and grant-date parameters cannot unlock DCF."""
import unittest
from copy import deepcopy
from unittest.mock import patch
import tencent_historical_capital as capital
import tencent_option_terms as options
import hk_historical_dcf as history
from hk_historical_sources import TENCENT


class TencentPricingBridgeTests(unittest.TestCase):
    def doc(self,year):
        return deepcopy(next(d for d in TENCENT if d['year']==year))

    def test_original_2024_assets_are_recovered_without_later_zero_liability_backfill(self):
        r=capital.audit(self.doc(2024));h=r['interest_swap_review']
        self.assertEqual(h['status'],'disclosed_components')
        self.assertEqual(h['current_asset'],336e6);self.assertEqual(h['noncurrent_asset'],120e6)
        self.assertEqual(h['asset_fair_value'],456e6)
        self.assertEqual(h['other_mixed_asset_remainder'],3850e6)
        self.assertEqual(h['notional'],15455e6)
        self.assertIsNone(h['noncurrent_liability'])
        self.assertIsNone(h['disclosed_asset_less_noncurrent_liability'])
        self.assertIsNone(h['net_equity_adjustment'])
        self.assertIn('#page=170',h['source'])
        self.assertNotIn('irs_noncurrent_liability',capital.FACTS[2024])
        self.assertFalse(any('未单列利率互换公允价值' in b for b in r['blockers']))

    def test_2025_explicit_zero_and_liability_sign_and_no_double_count(self):
        r=capital.audit(self.doc(2025));h=r['interest_swap_review']
        self.assertEqual(h['status'],'disclosed_components')
        self.assertEqual(h['current_asset'],15e6);self.assertEqual(h['noncurrent_asset'],0)
        self.assertEqual(h['asset_fair_value'],15e6)
        self.assertEqual(h['noncurrent_liability'],48e6)
        self.assertEqual(h['disclosed_asset_less_noncurrent_liability'],-33e6)
        self.assertEqual(h['other_mixed_asset_remainder'],3806e6)
        self.assertEqual(r['other_financial_assets_review']['total'],5528e6)
        self.assertEqual(r['debt_book_subtotal'],406399e6)
        self.assertEqual(r['cash_net_book_subtotal'],265358e6)
        self.assertIsNone(r['valuation_net_debt']);self.assertIsNone(r['common_equity_value'])
        self.assertIsNone(h['net_equity_adjustment']);self.assertFalse(h['ready_for_valuation'])
        f=next(f for f in r['rows'] if f['key']=='irs_noncurrent_asset')
        self.assertIn('横线',f['note']);self.assertEqual(f['period'],'2025-12-31')
        self.assertIn('#page=177',f['source'])

    def test_missing_conflicting_or_wrong_unit_hedges_fail_closed_independently(self):
        for key,mode in [('irs_note4_notional','conflict'),('irs_current_asset','missing'),
                         ('irs_noncurrent_asset','unit'),('irs_noncurrent_liability','missing'),
                         ('irs_noncurrent_liability','oversized'),('irs_current_asset','oversized')]:
            with self.subTest(key=key,mode=mode):
                facts=deepcopy(capital.FACTS)
                if mode=='missing':facts[2025].pop(key)
                elif mode=='unit':facts[2025][key]['unit']='HKD_per_share'
                elif mode=='oversized':facts[2025][key]['value']=10000000
                else:facts[2025][key]['value']+=1
                with patch.object(capital,'FACTS',facts):r=capital.audit(self.doc(2025))
                h=r['interest_swap_review']
                self.assertEqual(h['status'],'unavailable');self.assertIsNone(h['asset_fair_value'])
                self.assertIsNone(h['disclosed_asset_less_noncurrent_liability'])
                self.assertEqual(r['basic_period_end_shares'],9032821385)
                self.assertIsNone(r['valuation_net_debt'])

    def test_grant_parameters_are_original_ranges_not_year_end_assumptions(self):
        for year,spot,rf,q in [(2024,297.53,[2.55,3.52],[.39,.39]),(2025,525.62,[2.51,3.19],[.48,.49])]:
            r=capital.audit(self.doc(year));g=r['grant_pricing_review'];y=r['year_end_pricing_inputs']
            self.assertEqual(g['status'],'grant_date_only');self.assertEqual(g['stock_price_hkd'],spot)
            self.assertEqual(g['risk_free_percent'],rf);self.assertEqual(g['dividend_yield_percent'],q)
            self.assertEqual(g['expected_volatility_percent'],[38,39])
            self.assertFalse(g['ready_for_year_end_valuation'])
            for key in ['risk_free_rate','expected_volatility','expected_dividend_yield','expected_exercise_life','year_end_option_value']:
                self.assertIsNone(y[key])
            self.assertFalse(r['ready_for_per_share'])

    def test_invalid_grant_range_or_unit_cannot_change_year_end_inputs(self):
        for key,value in [('grant_rf_low',99),('grant_volatility_high',float('nan')),('grant_dividend_low',True),('grant_stock_price',0)]:
            facts=deepcopy(capital.FACTS);facts[2024][key]['value']=value
            with patch.object(capital,'FACTS',facts):r=capital.audit(self.doc(2024))
            self.assertEqual(r['grant_pricing_review']['status'],'unavailable')
            self.assertIsNone(r['grant_pricing_review']['expected_volatility_percent'])
            self.assertEqual(r['year_end_pricing_inputs']['stock_price_reference']['value'],417)
            self.assertIsNone(r['year_end_pricing_inputs']['risk_free_rate'])
        facts=deepcopy(capital.FACTS);facts[2024]['grant_rf_low']['unit']='CNY_million'
        with patch.object(capital,'FACTS',facts):r=capital.audit(self.doc(2024))
        self.assertEqual(r['grant_pricing_review']['status'],'unavailable')

    def test_invalid_disclosure_identity_does_not_crash_or_use_nearest_year(self):
        for d in [None,{},[],{'year':[]},{'year':True},{'year':'2024'},self.doc(2024)|{'hash':self.doc(2025)['hash']}]:
            self.assertEqual(capital.audit(d)['status'],'unavailable')
            self.assertEqual(options.audit(d,{},[])['status'],'unavailable')

    def test_missing_hedge_evidence_cannot_erase_independent_fcff_or_create_per_share_value(self):
        with patch.object(history,'verified_document',return_value=True),patch.object(history.historical_fx,'conversion',return_value={'status':'unavailable','reason':'test'}):
            before=history.reconstruct('00700',as_of='2026-10-27')
            facts=deepcopy(capital.FACTS);facts[2024].pop('irs_current_asset');facts[2025].pop('irs_noncurrent_liability')
            with patch.object(capital,'FACTS',facts):after=history.reconstruct('00700',as_of='2026-10-27')
        for a,b in zip(before['operating_history'],after['operating_history']):
            self.assertEqual(a['fcff'],b['fcff']);self.assertEqual(a['original_enterprise_scenarios'],b['original_enterprise_scenarios'])
            self.assertTrue(all(v is None for v in b['dcf_scenarios'].values()))
            self.assertIsNone(b['shares'])

if __name__=='__main__':unittest.main()
