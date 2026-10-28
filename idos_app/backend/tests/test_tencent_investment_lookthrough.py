"""Registered control, economic ownership and tax basis are different quantities."""
import unittest
from copy import deepcopy
from unittest.mock import patch
import tencent_investment_lookthrough as look
import tencent_historical_capital as capital
from hk_historical_sources import TENCENT

class LookthroughTests(unittest.TestCase):
    def doc(self,year=2024):return deepcopy(next(d for d in TENCENT if d['year']==year))
    def run_audit(self,doc=None):
        with patch.object(look,'verified_document',return_value=True):return look.audit(doc or self.doc())
    def test_original_year_holder_and_registration_are_not_ultimate_ownership(self):
        for year,holder,interest,votes in [(2024,'Concerto Partners LLC',19.92,48.33),(2025,'Tencent Holdings Limited',11.45,39.90)]:
            result=self.run_audit(self.doc(year));r=result['rows'][0]
            self.assertEqual(result['status'],'partial_evidence');self.assertEqual(r['notifying_holder'],holder)
            self.assertEqual(r['registered_capital_percent'],interest);self.assertEqual(r['registered_voting_percent'],votes)
            self.assertEqual(r['period'],f'{year}-12-31')
            for key in ('actual_year_end_parent_percent','tax_basis','disposal_tax','after_tax_parent_value','noncontrolling_value'):
                self.assertIsNone(r[key])
            self.assertFalse(r['ready_for_valuation']);self.assertFalse(result['ready_for_valuation'])
    def test_distribution_never_backfills_prior_year(self):
        self.assertIsNone(self.run_audit()['rows'][0]['structure_event'])
        row=self.run_audit(self.doc(2025))['rows'][0]
        self.assertEqual(row['structure_event']['date'],'2025-03-26')
        self.assertIn('Tencent Music Entertainment Hong Kong Limited',row['holding_entities'])
    def test_not_yet_published_original_report_is_excluded(self):
        d=self.doc();d['published_at']='2025-03-26'
        r=self.run_audit(d);self.assertEqual(r['status'],'unavailable');self.assertEqual(r['rows'],[])
    def test_wrong_vintage_or_future_registration_is_excluded(self):
        for key,value in [('period','2025-12-31'),('notification_date','2025-01-01'),('published_at','2026-03-26'),('structure_event',{'date':'2025-03-26','note':'future'})]:
            records=deepcopy(look.RECORDS);records[2024][key]=value
            with patch.object(look,'RECORDS',records):
                self.assertEqual(self.run_audit()['status'],'unavailable')
    def test_invalid_percentages_are_not_exposed(self):
        for key in ('registered_capital_percent','registered_voting_percent'):
            for value in (True,float('nan'),float('inf'),-1,101,'11.45'):
                records=deepcopy(look.RECORDS);records[2024][key]=value
                with patch.object(look,'RECORDS',records):self.assertEqual(self.run_audit()['rows'],[])
    def test_modified_or_missing_original_is_not_silently_replaced(self):
        for outcome in (False,RuntimeError('source failure')):
            args={'return_value':False} if outcome is False else {'side_effect':outcome}
            with patch.object(look,'verified_document',**args):
                result=look.audit(self.doc());self.assertEqual(result['rows'],[])
                a=capital.audit(self.doc());self.assertEqual(a['basic_period_end_shares'],9132925160)
                self.assertIsNone(a['common_equity_value']);self.assertFalse(a['ready_for_per_share'])
    def test_new_context_cannot_unlock_bridge_even_if_registered_interest_is_100(self):
        records=deepcopy(look.RECORDS);records[2024]['registered_capital_percent']=100
        with patch.object(look,'RECORDS',records),patch.object(look,'verified_document',return_value=True):a=capital.audit(self.doc())
        self.assertIsNone(a['valuation_net_debt']);self.assertIsNone(a['valuation_shares']);self.assertIsNone(a['common_equity_value'])
        self.assertEqual(a['investment_lookthrough_review']['rows'][0]['registered_capital_percent'],100)
    def test_unsupported_and_malformed_input_fails_locally(self):
        for d in (None,[],{}, {'year':True},{'year':'2024'},{'year':2023},{'year':2024,'published_at':'bad'}):
            self.assertEqual(look.audit(d)['status'],'unavailable')
    def test_reverse_investment_has_its_own_direction_currency_and_current_year_source(self):
        for year,percent,value,page in [(2024,.79,134,224),(2025,.80,183,235)]:
            r=self.run_audit(self.doc(year))['rows'][0]['reverse_holding_review']
            self.assertEqual(r['status'],'original_year_disclosure')
            self.assertEqual((r['holder'],r['investee']),('UMG','TME'))
            self.assertEqual(r['interest_percent'],percent);self.assertEqual(r['carrying_value_eur'],value*1e6)
            self.assertEqual(r['unrealized_gain_eur'],value*1e6)
            self.assertEqual(r['currency'],'EUR');self.assertEqual(r['original_unit'],'EUR_million')
            self.assertTrue(r['source'].endswith(f'#page={page}'))
            self.assertEqual(r['average_purchase_price_status'],'not_applicable')
            for key in ('average_purchase_price','tax_basis','ultimate_tencent_percent','nci_value','net_equity_adjustment'):self.assertIsNone(r[key])
            self.assertFalse(r['ready_for_valuation'])
    def test_reverse_metadata_failure_is_local_not_loss_of_verified_register(self):
        for key,value in [('period','2025-12-31'),('holder','TME'),('investee','UMG'),('currency','CNY'),('unit','billion'),('page',235),('average_purchase_price_status','zero')]:
            records=deepcopy(look.RECORDS);records[2024]['reverse_holding'][key]=value
            with patch.object(look,'RECORDS',records):r=self.run_audit()['rows'][0]
            self.assertEqual(r['registered_capital_percent'],19.92)
            self.assertEqual(r['reverse_holding_review']['status'],'unavailable')
            self.assertIsNone(r['reverse_holding_review']['carrying_value_eur'])
    def test_reverse_nonfinite_missing_and_overflow_values_are_not_shown(self):
        for key in ('interest_percent','carrying_value','unrealized_gain'):
            for value in (None,True,float('nan'),float('inf'),-1,'134',1e308,10**400):
                records=deepcopy(look.RECORDS);records[2024]['reverse_holding'][key]=value
                with patch.object(look,'RECORDS',records):r=self.run_audit()['rows'][0]
                self.assertEqual(r['reverse_holding_review']['status'],'unavailable')
                self.assertEqual(r['registered_capital_percent'],19.92)
    def test_missing_reverse_disclosure_cannot_be_treated_as_absence_of_cross_holdings(self):
        for value in (None,[],{},'missing'):
            records=deepcopy(look.RECORDS);records[2024]['reverse_holding']=value
            with patch.object(look,'RECORDS',records):r=self.run_audit()['rows'][0]['reverse_holding_review']
            self.assertEqual(r['status'],'unavailable');self.assertIsNone(r['interest_percent'])
            self.assertIsNone(r['net_equity_adjustment'])
    def test_reverse_evidence_cannot_escape_original_publication_or_file_gate(self):
        d=self.doc(2025);d['published_at']='2026-03-25'
        self.assertEqual(self.run_audit(d)['rows'],[])
        with patch.object(look,'verified_document',return_value=False):r=look.audit(self.doc(2025))
        self.assertEqual(r['rows'],[])
    def test_cross_holdings_do_not_change_or_unlock_tencent_equity_valuation(self):
        with patch.object(look,'verified_document',return_value=True):a=capital.audit(self.doc(2025))
        r=a['investment_lookthrough_review']['rows'][0]
        self.assertEqual(r['registered_capital_percent'],11.45);self.assertEqual(r['reverse_holding_review']['interest_percent'],.8)
        self.assertIsNone(r['actual_year_end_parent_percent']);self.assertIsNone(r['tax_basis'])
        for key in ('valuation_net_debt','valuation_shares','common_equity_value'):self.assertIsNone(a[key])
        self.assertFalse(a['ready_for_per_share'])

    def test_approximate_year_end_statement_does_not_prove_exact_or_ultimate_ownership(self):
        row=self.run_audit(self.doc(2025))['rows'][0]
        r=row['year_end_statement_review']
        self.assertEqual(r['status'],'approximate_year_end_statement')
        self.assertEqual(r['approximate_group_percent'],11.45)
        self.assertTrue(r['source'].endswith('#page=163'))
        for key in ('exact_year_end_shares','actual_year_end_parent_percent','tax_basis','noncontrolling_value'):
            self.assertIsNone(r[key])
        self.assertFalse(r['ready_for_valuation'])
        self.assertEqual(row['registration_review']['registered_shares'],209514822)
        self.assertNotIn('year_end_statement_review',self.run_audit(self.doc(2024))['rows'][0])

    def test_wrong_year_precision_or_holder_rejects_only_year_end_statement(self):
        for key,value in [('period','2024-12-31'),('page',80),('holder','Tencent Music'),
                          ('precision','exact'),('basis','ultimate_parent'),('interest_percent',None),
                          ('interest_percent',True),('interest_percent',float('nan'))]:
            records=deepcopy(look.RECORDS);records[2025]['year_end_statement'][key]=value
            with patch.object(look,'RECORDS',records):row=self.run_audit(self.doc(2025))['rows'][0]
            self.assertEqual(row['year_end_statement_review']['status'],'unavailable')
            self.assertIsNone(row['year_end_statement_review']['approximate_group_percent'])
            self.assertNotIn('11.45',row['year_end_statement_review']['note'])
            self.assertEqual(row['registration_review']['registered_shares'],209514822)
            self.assertEqual(row['reverse_holding_review']['interest_percent'],.8)

    def test_year_end_narrative_still_requires_annual_publication_and_original_file(self):
        d=self.doc(2025);d['published_at']='2026-03-25'
        self.assertEqual(self.run_audit(d)['rows'],[])
        with patch.object(look,'verified_document',return_value=False):
            self.assertEqual(look.audit(self.doc(2025))['rows'],[])

    def test_missing_narrative_does_not_imply_zero_group_holding(self):
        for value in (None,{},[],0):
            records=deepcopy(look.RECORDS);records[2025]['year_end_statement']=value
            with patch.object(look,'RECORDS',records):row=self.run_audit(self.doc(2025))['rows'][0]
            self.assertEqual(row['year_end_statement_review']['status'],'unavailable')
            self.assertIsNone(row['year_end_statement_review']['approximate_group_percent'])
