"""Year-specific ownership and investment bases cannot become assumed equity value."""
import json
import tempfile
import unittest
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
import tencent_historical_capital as capital
import tencent_option_terms as terms
import hk_historical_dcf as history
from hk_historical_sources import TENCENT

class TencentAttributionTests(unittest.TestCase):
    def doc(self,year):return deepcopy(next(d for d in TENCENT if d['year']==year))
    def test_listed_investment_basis_is_replaced_not_added_twice_or_taxed_at_assumed_rate(self):
        for year,book,fair,unlisted,delta in [(2024,149557,280088,140786,130531),(2025,182757,349313,159652,166556)]:
            a=capital.audit(self.doc(year));r=a['investment_bridge_review']
            self.assertEqual(r['status'],'pretax_basis_reconciled')
            self.assertEqual(r['listed_book'],book*1e6);self.assertEqual(r['listed_fair_value'],fair*1e6)
            self.assertEqual(r['listed_fair_value_minus_book'],delta*1e6);self.assertEqual(r['unlisted_book'],unlisted*1e6)
            for key in ['unlisted_fair_value','investment_disposal_tax','after_tax_parent_value']:self.assertIsNone(r[key])
            self.assertFalse(r['ready_for_valuation']);self.assertIsNone(a['common_equity_value'])
    def test_incomplete_or_conflicting_investment_basis_cannot_create_pretax_uplift(self):
        for key,mutation in [('listed_associates_book','missing'),('unlisted_associates_book','conflict'),('listed_associates_fv','unit')]:
            facts=deepcopy(capital.FACTS)
            if mutation=='missing':facts[2024].pop(key)
            elif mutation=='conflict':facts[2024][key]['value']+=1
            else:facts[2024][key]['unit']='HKD_per_share'
            with patch.object(capital,'FACTS',facts):a=capital.audit(self.doc(2024))
            self.assertEqual(a['investment_bridge_review']['status'],'unavailable')
            self.assertIsNone(a['investment_bridge_review']['listed_fair_value_minus_book'])
            self.assertEqual(a['basic_period_end_shares'],9132925160)
    def test_ownership_uses_original_year_not_latest_percentage_or_voting_rights(self):
        for year,expected in [(2024,[99.33,57.30,53.53,90.67]),(2025,[100,57.46,53.26,93.48])]:
            a=capital.audit(self.doc(year));r=a['ownership_review']
            self.assertEqual([row['group_equity_percent'] for row in r['rows']],expected)
            for row,percent in zip(r['rows'],expected):
                self.assertEqual(row['outside_reported_percent'],round(100-percent,2))
                self.assertEqual(row['period'],f'{year}-12-31');self.assertIsNone(row['outside_equity_value'])
                self.assertTrue(row['source'].startswith(self.doc(year)['url']))
            self.assertIsNone(r['total_noncontrolling_value']);self.assertFalse(r['ready_for_valuation'])
            self.assertIsNone(a['valuation_net_debt'])
        self.assertIn('未标注',capital.audit(self.doc(2024))['ownership_review']['rows'][0]['basis'])
        self.assertNotIn('未标注',capital.audit(self.doc(2025))['ownership_review']['rows'][0]['basis'])
    def test_invalid_ownership_does_not_turn_into_zero_nci(self):
        for value in [True,float('nan'),101,-1]:
            facts=deepcopy(capital.FACTS);facts[2024]['ownership_music']['value']=value
            with patch.object(capital,'FACTS',facts):a=capital.audit(self.doc(2024))
            r=a['ownership_review']['rows'][2]
            self.assertIsNone(r['group_equity_percent']);self.assertIsNone(r['outside_reported_percent'])
            self.assertIsNone(a['ownership_review']['total_noncontrolling_value'])
    def test_moneyness_uses_individual_strikes_and_preserves_price_evidence_grade(self):
        for year,expected,price_status in [(2024,'8484701552.19','cross_checked_reference'),(2025,'17985362276.79','observed')]:
            a=capital.audit(self.doc(year));r=a['option_moneyness_review']
            self.assertEqual(r['status'],'arithmetic_only');self.assertEqual(r['price_status'],price_status)
            self.assertEqual(Decimal(str(r['intrinsic_amount_hkd'])),Decimal(expected))
            self.assertEqual(sum(Decimal(str(x['intrinsic_amount_hkd'])) for x in r['rows']),Decimal(expected))
            self.assertEqual(r['covered_options'],a['option_terms']['outstanding'])
            self.assertIsNone(r['year_end_fair_value']);self.assertFalse(r['ready_for_valuation'])
            self.assertIsNone(a['valuation_shares']);self.assertIsNone(a['common_equity_value'])
            self.assertIn('不是期权估值或价值下限',r['note'])
    def test_wrong_date_currency_or_missing_price_cannot_make_a_diagnostic(self):
        a=capital.audit(self.doc(2025))
        cases=[]
        for key,value in [('period','2024-12-31'),('unit','CNY_per_share'),('currency','CNY'),('value',True),('value',float('nan'))]:
            m=deepcopy(a['year_end_pricing_inputs']);m['stock_close'][key]=value;cases.append(m)
        m=deepcopy(a['year_end_pricing_inputs']);m['stock_close']=None;cases.append(m)
        for m in cases:
            r=terms.diagnose_moneyness(a['option_terms'],m)
            self.assertEqual(r['status'],'unavailable');self.assertIsNone(r['intrinsic_amount_hkd'])
        bad=deepcopy(a['option_terms']);bad['rows'].pop()
        self.assertEqual(terms.diagnose_moneyness(bad,a['year_end_pricing_inputs'])['status'],'unavailable')
    def test_modified_option_extract_is_rejected_even_if_aggregates_would_still_match(self):
        ledger=json.loads(terms.LEDGER_PATH.read_text());ledger['2024'].reverse()
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'options.json';p.write_text(json.dumps(ledger))
            with patch.object(terms,'LEDGER_PATH',p):a=capital.audit(self.doc(2024))
        self.assertEqual(a['option_terms']['status'],'unavailable')
        self.assertIsNone(a['option_moneyness_review']['intrinsic_amount_hkd'])
        self.assertEqual(a['basic_period_end_shares'],9132925160)
    def test_original_cutoff_never_admits_later_year_ownership_and_diagnostics_do_not_unlock_dcf(self):
        with patch.object(history,'verified_document',return_value=True),patch.object(history.historical_fx,'conversion',return_value={'status':'unavailable','reason':'test'}):
            r=history.reconstruct('00700',as_of='2025-04-08')
        self.assertEqual([row['year'] for row in r['operating_history']],[2024])
        row=r['operating_history'][0];a=row['capital_audit']
        self.assertEqual(a['ownership_review']['rows'][2]['group_equity_percent'],53.53)
        self.assertEqual(a['option_moneyness_review']['underlying_price'],417)
        self.assertTrue(all(v is None for v in row['dcf_scenarios'].values()));self.assertIsNone(row['shares'])

if __name__=='__main__':unittest.main()
