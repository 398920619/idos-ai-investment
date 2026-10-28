import unittest
from copy import deepcopy
from unittest.mock import patch
import tencent_subsidiary_layers as layers
import tencent_historical_capital as capital
from hk_historical_sources import TENCENT

class SubsidiaryLayersTests(unittest.TestCase):
    def doc(self,year=2024):return deepcopy(next(d for d in TENCENT if d['year']==year))
    def audit(self,year=2024):
        with patch.object(layers,'verified_document',return_value=True):return layers.audit(self.doc(year))
    def test_equity_reconciles_with_correct_entity_unit_and_audit_state(self):
        for year,holder,nci,total,tax in [(2024,67863,1863,69726,198),(2025,80287,2763,83050,504)]:
            r=self.audit(year)
            self.assertEqual(r['equity_status'],'book_reconciled');self.assertEqual(r['audit_status'],'unaudited')
            self.assertEqual(r['currency'],'CNY');self.assertEqual(r['period'],f'{year}-12-31')
            for key,value in [('holder_equity',holder),('nested_nci',nci),('total_equity',total),('deferred_tax_liability',tax)]:self.assertEqual(r[key],value*1e6)
            self.assertTrue(all(c['status']=='matched' for c in r['checks']))
            for key in ('investment_tax_basis','disposal_tax','ultimate_tencent_percent','nci_fair_value'):self.assertIsNone(r[key])
            self.assertFalse(r['ready_for_valuation'])
    def test_year_end_2024_uses_2025_original_not_2026_comparative(self):
        r=self.audit();self.assertIn('/2025/0318/',r['source']);self.assertEqual(r['published_at'],'2025-03-18')
        self.assertIsNone(r['distribution'])
        records=deepcopy(layers.RECORDS);records[2024]=deepcopy(records[2025])
        with patch.object(layers,'RECORDS',records):self.assertEqual(self.audit()['status'],'unavailable')
    def test_published_after_cutoff_is_excluded(self):
        d=self.doc();d['published_at']='2025-03-17'
        with patch.object(layers,'verified_document',return_value=True):r=layers.audit(d)
        self.assertEqual(r['status'],'unavailable');self.assertIsNone(r['nested_nci'])
    def test_invalid_unit_or_audit_grade_cannot_relabel_values(self):
        for key,value in [('currency','USD'),('unit','billion'),('audit_status','audited'),('period','2023-12-31')]:
            records=deepcopy(layers.RECORDS);records[2024][key]=value
            with patch.object(layers,'RECORDS',records):r=self.audit()
            self.assertEqual(r['status'],'unavailable');self.assertIsNone(r['total_equity'])
    def test_bad_equity_components_fail_locally_without_erasing_independent_tax_disclosure(self):
        for key,value in [('holder_equity',67864),('nested_nci',None),('total_equity',True),('holder_components',[1]),('nested_nci',float('nan'))]:
            records=deepcopy(layers.RECORDS);records[2024][key]=value
            with patch.object(layers,'RECORDS',records):r=self.audit()
            self.assertEqual(r['equity_status'],'unavailable');self.assertIsNone(r['holder_equity']);self.assertIsNone(r['nested_nci'])
            self.assertEqual(r['deferred_tax_liability'],198e6);self.assertIsNone(r['investment_tax_basis'])
    def test_missing_tax_is_not_zero_and_does_not_erase_equity(self):
        for value in (None,True,float('nan'),-1):
            records=deepcopy(layers.RECORDS);records[2024]['deferred_tax_liability']=value
            with patch.object(layers,'RECORDS',records):r=self.audit()
            self.assertIsNone(r['deferred_tax_liability']);self.assertEqual(r['holder_equity'],67863e6)
    def test_distribution_is_event_only_and_gain_is_not_tax_basis_or_closing_holding(self):
        r=self.audit(2025);e=r['distribution']
        self.assertEqual(e['month'],'2025-03');self.assertEqual(e['received_percent'],2);self.assertEqual(e['reported_gain_billion_cny'],2.37)
        self.assertEqual(e['measurement_basis'],'distribution_event')
        for key in ('year_end_tme_percent','ultimate_tencent_percent','tax_basis'):self.assertIsNone(e[key])
        self.assertIsNone(r['nci_fair_value'])
    def test_future_or_changed_event_cannot_affect_equity_or_be_backfilled(self):
        records=deepcopy(layers.RECORDS);records[2024]['distribution']=deepcopy(records[2025]['distribution'])
        with patch.object(layers,'RECORDS',records):r=self.audit()
        self.assertIsNone(r['distribution']);self.assertEqual(r['equity_status'],'book_reconciled')
        for key,value in [('received_percent',True),('month','2026-03'),('reported_gain_billion_cny',2370)]:
            records=deepcopy(layers.RECORDS);records[2025]['distribution'][key]=value
            with patch.object(layers,'RECORDS',records):r=self.audit(2025)
            self.assertIsNone(r['distribution']);self.assertEqual(r['equity_status'],'book_reconciled')
    def test_failed_document_cannot_break_parent_capital_or_unlock_dcf(self):
        for args in ({'return_value':False},{'side_effect':RuntimeError('failed')}):
            with patch.object(layers,'verified_document',**args):a=capital.audit(self.doc())
            self.assertEqual(a['subsidiary_layer_review']['status'],'unavailable')
            self.assertEqual(a['basic_period_end_shares'],9132925160);self.assertIsNone(a['valuation_shares'])
            self.assertIsNone(a['common_equity_value']);self.assertFalse(a['ready_for_per_share'])
        with patch.object(layers,'verified_document',return_value=True):a=capital.audit(self.doc(2025))
        self.assertEqual(a['subsidiary_layer_review']['nested_nci'],2763e6)
        self.assertIsNone(a['valuation_net_debt']);self.assertIsNone(a['common_equity_value'])
    def test_malformed_inputs_fail_closed(self):
        for d in (None,[],{}, {'year':True},{'year':'2024'},{'year':2023},{'year':2024,'published_at':'bad'}):
            self.assertEqual(layers.audit(d)['status'],'unavailable')
