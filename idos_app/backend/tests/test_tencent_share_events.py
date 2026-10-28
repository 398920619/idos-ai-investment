"""Historical observations cannot become latest or fully diluted DCF inputs."""
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import tencent_historical_share_events as events
import hk_historical_dcf as history
from hk_historical_sources import TENCENT


class PrepublicationSharesTests(unittest.TestCase):
    def document(self,year):
        return next(deepcopy(d) for d in TENCENT if d['year']==year)

    def audit(self,year=2024,verifier=None):
        return events.audit(self.document(year),verifier or Mock(return_value=True))

    def test_part_a_zero_treasury_does_not_erase_part_b_pending_cancellation(self):
        for year,total,pending,delta in [(2024,9203175615,10272000,-21739338),
                                         (2025,9125597636,5642000,5361637)]:
            r=self.audit(year)
            self.assertEqual(r['status'],'snapshot_reconciled')
            self.assertEqual(r['treasury'],0)
            self.assertEqual(r['pending_cancellation'],pending)
            self.assertEqual(r['issued_after_repurchase'],total-pending)
            self.assertEqual(r['change_from_year_end'],delta)
            self.assertEqual(sum(p['shares'] for p in r['pending_rows']),pending)
            self.assertLess(r['observed_at'],r['cutoff'])

    def test_no_year_end_trust_shares_or_dilution_or_cash_is_carried_forward(self):
        for year in (2024,2025):
            r=self.audit(year)
            for key in ['award_trust_shares','basic_shares','diluted_shares','valuation_shares']:
                self.assertIsNone(r[key])
            self.assertFalse(r['ready_for_per_share'])
            self.assertNotIn('cash',r)

    def test_original_pdf_is_verified_and_wrong_file_cannot_release_counts(self):
        verify=Mock(return_value=False);r=self.audit(verifier=verify)
        verify.assert_called_once_with(events.RETURNS[2024]['url'],events.RETURNS[2024]['hash'])
        self.assertEqual(r['status'],'unavailable')
        self.assertIsNone(r['issued_total']);self.assertIsNone(r['pending_cancellation'])
        self.assertEqual(r['pending_rows'],[])

    def test_same_day_future_and_inconsistent_dates_are_excluded_before_retrieval(self):
        for key,value in [('published_at','2025-04-08'),('published_at','2026-04-07'),
                          ('observed_at','2025-04-09'),('opening_date','2024-12-31'),
                          ('published_at','bad')]:
            records=deepcopy(events.RETURNS);records[2024][key]=value;verify=Mock()
            with patch.object(events,'RETURNS',records):r=self.audit(verifier=verify)
            self.assertEqual(r['status'],'unavailable');verify.assert_not_called()

    def test_annual_identity_mismatch_never_fetches_another_vintage(self):
        for key,value in [('hash',self.document(2025)['hash']),('published_at','2026-04-09'),
                          ('issued_shares',1),('report_date','2025-12-31')]:
            d=self.document(2024);d[key]=value;verify=Mock()
            self.assertEqual(events.audit(d,verify)['status'],'unavailable');verify.assert_not_called()

    def test_partial_or_duplicate_pending_rows_are_missing_not_zero(self):
        for mutate in [lambda r:r.pop('pending'),lambda r:r['pending'].pop(),
                       lambda r:r['pending'].__setitem__(1,r['pending'][0]),
                       lambda r:r['pending'].__setitem__(0,('2025-04-09',980000))]:
            records=deepcopy(events.RETURNS);mutate(records[2024])
            with patch.object(events,'RETURNS',records):r=self.audit()
            self.assertEqual(r['status'],'unavailable');self.assertIsNone(r['pending_cancellation'])

    def test_invalid_counts_units_security_and_inconsistent_totals_fail_closed(self):
        for key,value in [('treasury',True),('opening_issued',1.5),('unit','million_shares'),
                          ('code','09988'),('option_net_issued',784604),('issued_total',0)]:
            records=deepcopy(events.RETURNS);records[2024][key]=value
            with patch.object(events,'RETURNS',records):r=self.audit()
            self.assertEqual(r['status'],'unavailable');self.assertIsNone(r['issued_after_repurchase'])

    def test_optional_document_failure_retains_annual_enterprise_values(self):
        def verify(url,digest):
            if any(digest==r['hash'] for r in events.RETURNS.values()):raise OSError('offline')
            return True
        with patch.object(history,'verified_document',side_effect=verify),\
             patch.object(history.historical_fx,'conversion',return_value={'status':'unavailable','reason':'test'}):
            r=history.reconstruct('00700',as_of='2026-10-27')
        self.assertEqual(r['coverage']['enterprise_values'],2)
        for row in r['operating_history']:
            self.assertEqual(row['capital_audit']['prepublication']['status'],'unavailable')
            self.assertEqual(row['capital_audit']['share_status'],'reconciled_basic')
            self.assertGreater(row['original_enterprise_scenarios']['中性'],0)
            self.assertIsNone(row['shares'])

    def test_later_request_never_advances_annual_knowledge_cutoff(self):
        with patch.object(history,'verified_document',return_value=True),\
             patch.object(history.historical_fx,'conversion',return_value={'status':'unavailable','reason':'test'}),\
             patch('backtest.get_stock_data',side_effect=AssertionError('No latest data')):
            r=history.reconstruct('00700',as_of='2028-10-27')
        self.assertEqual([row['capital_audit']['prepublication']['observed_at'] for row in r['operating_history']],
                         ['2025-04-07','2026-04-08'])
        self.assertEqual(r['coverage']['per_share_values'],0)

    def test_output_does_not_mutate_source_ledger(self):
        before=deepcopy(events.RETURNS);r=self.audit();r['pending_rows'][0]['shares']=0
        self.assertEqual(events.RETURNS,before)
