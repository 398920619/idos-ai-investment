import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import tencent_year_end_inputs as market
import tencent_historical_capital as capital
import hk_historical_dcf as history
from hk_historical_sources import TENCENT


class TencentYearEndInputsTests(unittest.TestCase):
    def document(self, year):
        return next(deepcopy(d) for d in TENCENT if d['year'] == year)

    def test_stock_price_is_year_end_hkd_underlying_not_option_or_other_year(self):
        self.assertIsNone(market.audit(2024)['stock_close'])
        reference=market.audit(2024)['stock_price_reference']
        self.assertEqual(reference['value'],417)
        self.assertEqual(reference['period'],'2024-12-31')
        self.assertEqual(reference['cross_check']['value'],417)
        self.assertEqual(reference['cross_check']['document_date'],'2025-01-02')
        self.assertIn('不是交易所',reference['basis'])
        result = market.audit(2025)
        self.assertEqual(result['stock_close']['value'], 599)
        self.assertEqual(result['stock_close']['period'], '2025-12-31')
        self.assertEqual(result['stock_close']['code'], '00700')
        self.assertEqual(result['stock_close']['unit'], 'HKD_per_share')
        self.assertIn('hkex.com.hk/', result['stock_close']['source'])
        self.assertIsNone(result['year_end_option_value'])

    def test_daily_reference_rates_preserve_percent_units_and_tenors(self):
        for year, short, three, five in [(2024, 3.389, 3.274, 3.485), (2025, 2.348, 2.441, 2.637)]:
            result = market.audit(year)
            rates = {r['key']:r for r in result['rate_observations']}
            self.assertEqual(len(rates), 13)
            self.assertEqual(rates['T050303_2年']['value'], short)
            self.assertEqual(rates['T10040301_3年']['value'], three)
            self.assertEqual(rates['T10040301_5年']['value'], five)
            self.assertIsNone(rates['T10040301_7年']['value'])
            for r in rates.values():
                self.assertEqual(r['period'], f'{year}-12-31')
                self.assertEqual(r['currency'], 'HKD')
                self.assertEqual(r['unit'], 'percent_per_annum')
                self.assertEqual(len(r['content_hash']), 64)
                self.assertIn('!', r['location'])
            for key in ['risk_free_rate','expected_volatility','expected_dividend_yield','expected_exercise_life']:
                self.assertIsNone(result[key])
            self.assertFalse(result['ready_for_valuation'])

    def test_corrupted_or_latest_date_ledger_cannot_silently_enter_history(self):
        original = json.loads(market.LEDGER_PATH.read_text())
        for mutation in ['date','price','unit']:
            bad = deepcopy(original)
            if mutation == 'date':bad['2025']['stock_close']['period'] = '2026-10-27'
            if mutation == 'price':bad['2025']['stock_close']['value'] = 999
            if mutation == 'unit':bad['2025']['rate_observations'][0]['unit'] = 'decimal'
            with tempfile.TemporaryDirectory() as temp:
                path = Path(temp)/'market.json';path.write_text(json.dumps(bad))
                with patch.object(market,'LEDGER_PATH',path):r=market.audit(2025)
            self.assertIsNone(r['stock_close']);self.assertEqual(r['rate_observations'],[])
            self.assertIn('未经复核',r['reason'])

    def test_source_failure_does_not_erase_share_audit_or_unlock_per_share(self):
        for exc in [OSError('missing'), ValueError('corrupt')]:
            with patch.object(market,'load_year',side_effect=exc):a=capital.audit(self.document(2025))
            self.assertEqual(a['basic_period_end_shares'],9032821385)
            self.assertIn('reason',a['year_end_pricing_inputs'])
            self.assertIsNone(a['common_equity_value']);self.assertFalse(a['ready_for_per_share'])

    def test_wrong_year_is_not_filled_with_nearest_or_latest(self):
        for year in [2023,2026,True,'2025',None,[]]:
            r=market.audit(year)
            self.assertIsNone(r['stock_close']);self.assertEqual(r['rate_observations'],[])

    def test_notes_adjustment_replaces_book_basis_never_adds_another_claim(self):
        for year, book, fair, delta, debt in [(2024,139209,119824,-19385,358112),(2025,136746,124117,-12629,406399)]:
            a=capital.audit(self.document(year));r=a['debt_basis_review']
            self.assertEqual(r['notes_book'],book*1e6)
            self.assertEqual(r['notes_fair_value'],fair*1e6)
            self.assertEqual(r['notes_fair_value_minus_book'],delta*1e6)
            self.assertEqual(a['debt_book_subtotal'],debt*1e6)
            self.assertIsNone(a['valuation_net_debt']);self.assertIsNone(r['complete_equity_adjustment'])
            self.assertFalse(r['ready_for_valuation'])

    def test_missing_or_wrong_unit_debt_input_suppresses_adjustment(self):
        for key in ['notes_current','notes_noncurrent','notes_fair_value']:
            for invalid in [None, 'HKD_per_share']:
                facts=deepcopy(capital.FACTS)
                if invalid is None:facts[2025].pop(key)
                else:facts[2025][key]['unit']=invalid
                with patch.object(capital,'FACTS',facts):a=capital.audit(self.document(2025))
                self.assertIsNone(a['debt_basis_review']['notes_fair_value_minus_book'])
                self.assertIsNone(a['valuation_net_debt'])

    def test_source_failure_leaves_existing_conditional_enterprise_values_intact(self):
        with patch.object(history,'verified_document',return_value=True), patch.object(history.historical_fx,'conversion',return_value={'status':'unavailable','reason':'test'}):
            before=history.reconstruct('00700',as_of='2026-10-27')
            with patch.object(market,'load_year',side_effect=OSError('missing')):
                after=history.reconstruct('00700',as_of='2026-10-27')
        self.assertEqual(after['coverage']['enterprise_values'],2)
        for a,b in zip(before['operating_history'],after['operating_history']):
            self.assertEqual(a['original_enterprise_scenarios'],b['original_enterprise_scenarios'])
            self.assertEqual(a['fcff'],b['fcff']);self.assertIsNone(b['shares'])
            self.assertTrue(all(v is None for v in b['dcf_scenarios'].values()))

    def test_results_do_not_mutate_the_reviewed_extract(self):
        a=market.audit(2025);a['stock_close']['value']=1;a['rate_observations'][0]['value']=99
        b=market.audit(2025)
        self.assertEqual(b['stock_close']['value'],599)
        self.assertEqual(b['rate_observations'][0]['value'],2.18)

    def test_semantic_price_validation_even_when_ledger_pin_is_updated(self):
        for key,value in [('period','2024-12-30'),('value',417.2),('value',True),
                          ('value',float('nan')),('unit','CNY_per_share'),('code','09988'),
                          ('currency','CNY'),('source','https://evil.test/price.pdf')]:
            with self.subTest(key=key,value=value):
                record=market.load_year(2024)
                record['stock_price_reference'][key]=value
                with patch.object(market,'load_year',return_value=record):result=market.audit(2024)
                self.assertIsNone(result['stock_price_reference'])
                self.assertFalse(result['ready_for_valuation'])
                self.assertIn('reason',result)

    def test_semantic_rate_checks_reject_newer_dates_wrong_units_and_false_zero(self):
        for key,value in [('period','2025-12-31'),('unit','decimal'),('currency','USD'),
                          ('value',False),('value',float('inf')),('value',None),('status','estimated')]:
            record=market.load_year(2024);record['rate_observations'][0][key]=value
            with patch.object(market,'load_year',return_value=record):result=market.audit(2024)
            self.assertEqual(result['rate_observations'],[])
            self.assertIsNone(result['risk_free_rate'])

    def test_evidence_cannot_override_valuation_readiness_or_pricing_assumptions(self):
        record=market.load_year(2024)
        record.update(ready_for_valuation=True,year_end_option_value=1,risk_free_rate=0,
                      expected_volatility=0,expected_dividend_yield=0,expected_exercise_life=7,status='complete')
        with patch.object(market,'load_year',return_value=record):result=market.audit(2024)
        self.assertEqual(result['stock_price_reference']['value'],417)
        self.assertFalse(result['ready_for_valuation']);self.assertEqual(result['status'],'incomplete')
        for key in ['year_end_option_value','risk_free_rate','expected_volatility','expected_dividend_yield','expected_exercise_life']:
            self.assertIsNone(result[key])

    def test_mixed_assets_notional_and_fair_values_remain_separate(self):
        for year,treasury,derivatives,total,notional,debt in [
                (2024,1520,4306,5826,15455,358112),(2025,1707,3821,5528,8411,406399)]:
            result=capital.audit(self.document(year));r=result['other_financial_assets_review']
            self.assertEqual(r['status'],'categories_reconciled')
            self.assertEqual(r['total'],total*1e6)
            self.assertEqual(r['treasury'],treasury*1e6)
            self.assertEqual(r['derivatives'],derivatives*1e6)
            self.assertEqual(r['current']+r['noncurrent'],r['total'])
            self.assertEqual(r['interest_swap_notional'],notional*1e6)
            self.assertIsNone(r['interest_swap_fair_value']);self.assertIsNone(r['net_hedge_adjustment'])
            self.assertEqual(result['debt_book_subtotal'],debt*1e6)
            self.assertIsNone(result['common_equity_value']);self.assertIsNone(result['valuation_net_debt'])

    def test_missing_conflicting_asset_classification_fails_closed_without_erasing_shares(self):
        for mode in ['missing','conflict','unit']:
            facts=deepcopy(capital.FACTS)
            if mode=='missing':facts[2024].pop('other_assets_total')
            elif mode=='conflict':facts[2024]['other_assets_current']['value']+=1
            else:facts[2024]['other_assets_derivatives']['unit']='HKD_per_share'
            with patch.object(capital,'FACTS',facts):result=capital.audit(self.document(2024))
            r=result['other_financial_assets_review']
            self.assertEqual(r['status'],'unavailable');self.assertIsNone(r['total'])
            self.assertIsNone(r['net_hedge_adjustment'])
            self.assertEqual(result['basic_period_end_shares'],9132925160)
            self.assertFalse(result['ready_for_per_share'])


if __name__ == '__main__':
    unittest.main()
