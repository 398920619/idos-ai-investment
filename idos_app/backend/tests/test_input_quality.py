"""Known conflicts must fail closed; explicit assumptions and history remain frozen."""
import copy
import sys
import unittest
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
from financial_derivation import derive
from input_alignment import conflicts
from valuation_review import bridge, report_review
from upgrade.data_bridge import supplement, DEFAULTS
from upgrade.engine import evaluate_base
from test_currency_stress_regressions import stock


class InputQualityTests(unittest.TestCase):
    def inputs(self):
        values=dict(operating_ebit=100,normalized_tax_rate=.2,depreciation_amortization=10,
                    capex=20,delta_operating_nwc=5)
        return {**stock(),**values,'fcff':None,'report_date':'2025-12-31',
                'field_provenance':{k:{'observation_period':'2025-12-31','currency':'CNY','unit':'元',
                                        'scope':'consolidated','start':'2025-01-01'} for k in values}}

    def test_growth_never_derived_from_roe_and_retention(self):
        for roe,payout in [(100,0),(12,100),(None,None)]:
            s=stock(roe=roe,payout_ratio=payout);before=copy.deepcopy(s)
            r=supplement(s)
            self.assertEqual(r['default_assumptions']['growth'],.08)
            self.assertEqual(r['default_assumptions']['sustainable_roe'],.12)
            self.assertIsNone(r['field_provenance']['roe']['observation_period'])
            self.assertEqual(s,before)

    def test_explicit_frozen_assumptions_replay_same_result(self):
        s=stock();a={**DEFAULTS,'growth':.123,'sustainable_roe':.19}
        before=copy.deepcopy((s,a))
        expected=evaluate_base(s,a)
        actual=evaluate_base(supplement(s),a)
        self.assertEqual([(m['model'],m['value']) for m in expected['models']],
                         [(m['model'],m['value']) for m in actual['models']])
        self.assertEqual((s,a),before)

    def test_matching_inputs_calculate_and_do_not_mutate(self):
        s=self.inputs();before=copy.deepcopy(s)
        self.assertEqual(derive(s)['fcff'],65)
        self.assertEqual(s,before)
        s['field_provenance']['capex']['observation_period']='20251231'
        self.assertEqual(derive(s)['fcff'],65)

    def test_known_conflicts_clear_stale_calculations(self):
        for dimension,value in [('observation_period','2024-12-31'),('start','2025-07-01'),
                                ('currency','HKD'),('unit','百万元'),('scope','parent')]:
            with self.subTest(dimension=dimension):
                s=derive(self.inputs());s['field_provenance']['capex'][dimension]=value
                result=derive(s)
                self.assertIsNone(result['fcff'])
                self.assertTrue(result['calculations']['fcff']['alignment_issues'])
                self.assertIn('冲突',result['calculations']['fcff']['status'])

    def test_unknown_metadata_not_fabricated_and_explicit_override_retained(self):
        self.assertEqual(conflicts({'ocf':1,'capex':2},['ocf','capex']),[])
        s=self.inputs();s['fcff']=123;s['user_overrides']=['fcff']
        s['field_provenance']['capex']['currency']='HKD'
        r=derive(s)
        self.assertEqual(r['fcff'],123)
        self.assertIsNone(r['calculations']['fcff']['calculated_value'])

    def test_intermediate_tax_dependency_conflict_blocks_cashflow_bridge(self):
        s=dict(cashflow_derivation_method='us_cashflow_bridge',ocf=100,interest_expense=10,
               pretax_profit=80,income_tax_expense=20,capex=15,stock_compensation=5,finance_lease_additions=0,
               field_provenance={'ocf':{'observation_period':'2025'},'income_tax_expense':{'observation_period':'2024'}})
        r=derive(s)
        self.assertIsNone(r.get('fcff_estimate'))
        self.assertTrue(r['calculations']['fcff_estimate']['alignment_issues'])

    def test_bridge_unknown_claims_are_not_verified_zero(self):
        s=stock();before=copy.deepcopy(s);r=bridge(s,'DCF')
        self.assertEqual(r['status'],'conditional')
        self.assertIsNone(r['rows'][1]['value'])
        self.assertIn('不代表',r['rows'][1]['status'])
        self.assertEqual(s,before);self.assertIsNone(bridge(s,'PE'))

    def test_report_quality_counts_gaps_without_editing_saved_evidence(self):
        r={'collection':{'documents':[{'published_at':'2025-01-01'},{},{'metadata_only':True}]},
           'sections':[{'evidence':[{'claim':'A','counterargument':'B','falsifier':'C'},
                                    {'claim':'D'}]}]}
        before=copy.deepcopy(r);review=report_review(r)
        self.assertTrue(review['items'][0].startswith('1 份'))
        self.assertTrue(review['items'][1].startswith('1 条'))
        self.assertEqual(r,before)

    def test_parameter_evidence_preserves_field_date_and_explains_defaults(self):
        from upgrade.research import evidence
        s=supplement(stock(as_of='2026-10-26',report_date='2025-12-31'))
        s['field_provenance']['shares'].update(source='报价股数来源',observation_period='2026-10-23')
        rows={r['key']:r for r in evidence(s,DEFAULTS,'DCF')}
        self.assertEqual(rows['shares']['as_of'],'2026-10-23')
        self.assertEqual(rows['shares']['source'],'报价股数来源')
        self.assertIn('不以 ROE',rows['growth']['reason'])
        self.assertNotIn('留存率初值',rows['growth']['reason'])

if __name__=='__main__':unittest.main()
