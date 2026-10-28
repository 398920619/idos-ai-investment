"""Contract dates, grant-date marks and year-end claims are different inputs."""
import datetime as dt
import unittest
from copy import deepcopy
from unittest.mock import patch

import tencent_option_terms as terms
import tencent_historical_capital as capital
import hk_historical_dcf as history
from hk_historical_sources import TENCENT


class TencentOptionTermsTests(unittest.TestCase):
    def document(self,year=2025):
        return next(deepcopy(d) for d in TENCENT if d['year']==year)

    def audit(self,year=2025):
        return capital.audit(self.document(year))

    def test_all_original_rows_reconcile_to_note35_and_expiries(self):
        for year,count,active,total,first,last in [
            (2024,149,122,109221125,'2025-01-15','2031-08-14'),
            (2025,129,95,77706770,'2026-04-03','2032-11-13')]:
            a=self.audit(year);t=a['option_terms']
            self.assertEqual(t['status'],'terms_reconciled')
            self.assertEqual((t['reviewed_rows'],t['outstanding_rows'],t['outstanding']),(count,active,total))
            self.assertEqual((t['earliest_expiry'],t['latest_expiry']),(first,last))
            self.assertIsNone(t['year_end_fair_value']);self.assertFalse(t['ready_for_valuation'])
            for r in t['rows']:
                self.assertEqual(r['content_hash'],self.document(year)['hash'])
                self.assertEqual(r['period'],f'{year}-12-31')
                self.assertTrue(r['source'].endswith('#page='+str(r['page'])))
                self.assertEqual(r['strike_currency'],'HKD');self.assertEqual(r['unit'],'份')
            self.assertIsNone(a['valuation_shares']);self.assertIsNone(a['common_equity_value'])

    def test_remaining_life_uses_year_end_and_quantity_weights_not_seven_years(self):
        for year,expected in [(2024,2.9037135143961827),(2025,3.290033290146364)]:
            t=self.audit(year)['option_terms'];period=dt.date(year,12,31)
            total=sum(r['outstanding'] for r in t['rows'])
            days=sum(r['outstanding']*(dt.date.fromisoformat(r['expiry_date'])-period).days for r in t['rows'])
            self.assertAlmostEqual(t['weighted_remaining_years'],days/total/365.25)
            self.assertAlmostEqual(t['weighted_remaining_years'],expected)
            self.assertLess(t['weighted_remaining_years'],7)

    def test_first_exercise_date_is_not_full_vesting(self):
        t=self.audit(2024)['option_terms']
        r=next(r for r in t['rows'] if r['grant_date']=='2024-03-21' and r['outstanding']==984)
        self.assertEqual(r['exercise_start'],'2024-07-15');self.assertEqual(r['vesting_note'],8)
        self.assertIn('25%',r['vesting_terms'])
        self.assertNotIn('exercisable',r)
        self.assertIn('未将首次可行权日等同全数已归属',t['vesting_note'])

    def test_missing_duplicate_and_malformed_rows_fail_independently(self):
        original=terms.load_rows(2025)
        cases=[original[:-1],original+[original[0]],original[:-1]+[original[0]]]
        for key,value in [('opening',True),('outstanding',-1),('exercised',1.5),('lapsed',None),
                          ('strike_hkd',float('nan')),('strike_hkd','367.56'),('strike_hkd',0),
                          ('strike_hkd',387.161),('expiry_date','2033-01-15'),
                          ('grant_date','2026-01-01'),('exercise_start','2099-01-01'),
                          ('vesting_note',99),('page',True),('page',999),('id','2024-p32-r1')]:
            rows=deepcopy(original);rows[0][key]=value;cases.append(rows)
        for rows in cases:
            with self.subTest(row=rows[0]),patch.object(terms,'load_rows',return_value=rows):a=self.audit()
            self.assertEqual(a['option_terms']['status'],'unavailable')
            self.assertIsNone(a['option_terms']['weighted_remaining_years'])
            self.assertEqual(a['share_status'],'reconciled_basic')
            self.assertFalse(a['ready_for_per_share'])

    def test_sum_band_and_rounded_strike_crosschecks_detect_silent_corruption(self):
        for key,value in [('options_outstanding',1),('option_band_0',1),('options_average_strike',400)]:
            facts=deepcopy(capital.FACTS);facts[2025][key]['value']=value
            with patch.object(capital,'FACTS',facts):a=self.audit()
            self.assertEqual(a['option_terms']['status'],'unavailable')
        rows=deepcopy(terms.load_rows(2025));rows[-1]['strike_hkd']=620
        with patch.object(terms,'load_rows',return_value=rows):a=self.audit()
        self.assertEqual(a['option_terms']['status'],'unavailable')

    def test_wrong_vintage_and_unreadable_ledger_do_not_use_other_year(self):
        d=self.document(2024);d['hash']=self.document(2025)['hash']
        self.assertEqual(terms.audit(d,{},[])['status'],'unavailable')
        for exc in (OSError('unavailable'),ValueError('bad JSON')):
            with patch.object(terms,'load_rows',side_effect=exc):a=self.audit()
            self.assertEqual(a['option_terms']['status'],'unavailable')
            self.assertEqual(a['basic_period_end_shares'],9032821385)

    def test_cash_settled_liability_is_service_accrued_noncurrent_not_all_awards(self):
        for year,liability,option,award in [(2024,1992e6,104.71,330.66),(2025,4123e6,176.35,565.02)]:
            a=self.audit(year);v=a['rights_value_review']
            self.assertEqual(v['cash_settled_long_term_cny'],liability)
            self.assertEqual(v['option_grant_date_fv_hkd'],option)
            self.assertEqual(v['award_grant_date_fv_hkd'],award)
            self.assertIsNone(v['cash_settled_current_cny'])
            self.assertIsNone(v['option_year_end_fair_value']);self.assertIsNone(v['award_year_end_fair_value'])
            self.assertFalse(v['ready_for_valuation'])
            self.assertIsNone(a['valuation_net_debt'])
        facts=deepcopy(capital.FACTS);facts[2025].pop('sbc_payables')
        with patch.object(capital,'FACTS',facts):a=self.audit()
        self.assertIsNone(a['rights_value_review']['cash_settled_long_term_cny'])

    def test_current_claims_breakdown_reconciles_but_is_not_automatically_deducted(self):
        for year,total,acquisition,interest in [(2024,84032,2984,1409),(2025,96496,2844,1423)]:
            a=self.audit(year);f={r['key']:r['value'] for r in a['rows']}
            self.assertEqual(a['current_claims_status'],'categories_reconciled')
            self.assertEqual(f['accrued_total'],total*1e6)
            self.assertEqual(f['accrued_acquisitions'],acquisition*1e6)
            self.assertEqual(f['accrued_interest'],interest*1e6)
            self.assertIsNone(a['valuation_net_debt'])
        facts=deepcopy(capital.FACTS);facts[2025].pop('accrued_interest')
        with patch.object(capital,'FACTS',facts):a=self.audit()
        self.assertEqual(a['current_claims_status'],'unavailable')
        self.assertEqual(a['cash_net_book_subtotal'],265358e6)

    def test_grant_date_marks_and_schedule_failure_never_change_enterprise_value(self):
        with patch.object(history,'verified_document',return_value=True),\
             patch.object(history.historical_fx,'conversion',return_value={'status':'unavailable','reason':'test'}),\
             patch('backtest.get_stock_data',side_effect=AssertionError('no current snapshot')):
            baseline=history.reconstruct('00700',as_of='2026-10-27')
            facts=deepcopy(capital.FACTS);facts[2025]['options_grant_date_fv']['value']=9999
            with patch.object(capital,'FACTS',facts),patch.object(terms,'load_rows',side_effect=OSError('missing')):
                result=history.reconstruct('00700',as_of='2026-10-27')
        self.assertEqual(result['coverage']['enterprise_values'],2)
        for a,b in zip(result['operating_history'],baseline['operating_history']):
            self.assertEqual(a['original_enterprise_scenarios'],b['original_enterprise_scenarios'])
            self.assertEqual(a['fcff'],b['fcff']);self.assertIsNone(a['shares'])
            self.assertTrue(all(v is None for v in a['dcf_scenarios'].values()))

    def test_returned_rows_do_not_mutate_source(self):
        original=terms.load_rows(2025);a=self.audit();a['option_terms']['rows'][0]['strike_hkd']=0
        self.assertEqual(terms.load_rows(2025),original)
