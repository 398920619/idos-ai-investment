"""Original EBITA must not be relabelled EBITDA or silently drop losses."""
import copy
import unittest
from test_ah_statements_batch4 import statement
from hk_reviewed_statements import supplement
from upgrade.research import advanced_value
from upgrade.engine import evaluate_base
from upgrade.data_bridge import DEFAULTS


class AlibabaSegmentsTests(unittest.TestCase):
    def reference(self):
        return supplement('09988',statement())['segment_disclosure_reference']

    def test_original_segment_values_reconcile_to_operating_income(self):
        ref=self.reference();rows=ref['rows'];recon=ref['reconciliation']
        self.assertEqual(ref['metric'],'ADJUSTED_EBITA')
        self.assertEqual(sum(r['amount'] for r in rows),recon[0]['amount'])
        self.assertEqual(sum(r['amount'] for r in recon[:3]),recon[3]['amount'])
        self.assertEqual(sum(r['amount'] for r in recon[3:7]),50150000000)
        self.assertEqual([r['amount'] for r in rows if r['amount']<0],[-2051000000,-35737000000])
        s=supplement('09988',statement())
        row=next(m for m in evaluate_base(s,DEFAULTS)['models'] if m['model']=='SOTP')
        self.assertIsNone(row['value']);self.assertEqual(row['status'],'missing')
        self.assertEqual(row['segment_reference'],ref)
        self.assertIsNone(s.get('net_debt'))
        self.assertNotIn('segments',s)

    def test_segment_reference_never_crosses_period_currency_or_source_anchors(self):
        for change in [{'report_date':'2025-03-31'},{'financial_currency':'HKD'},{'operating_ebit':1}]:
            self.assertNotIn('segment_disclosure_reference',supplement('09988',statement(**change)))

    def data(self):
        stock={'shares':100,'net_debt':30,'equity_bridge_adjustment':20,'currency':'CNY','financial_currency':'CNY','report_date':'2026-03-31'}
        part={'name':'Cloud','metric':'ADJUSTED_EBITA','amount':100,'multiple':10,'multiple_metric':'EV/ADJUSTED_EBITA',
              'multiple_source':'Explicit research assumption, not a peer market fact','years':0,'discount_rate':.1,'source':'annual',
              'period':'2026-03-31','currency':'CNY'}
        return stock,{'holding_discount':0,'corporate_cost_pv':10,'segments':[part]}

    def test_matching_ebita_multiple_is_a_separate_explicit_scenario(self):
        s,a=self.data();before=copy.deepcopy((s,a));r=advanced_value('SOTP',s,a)
        self.assertEqual(r['value'],9.4)
        self.assertEqual(r['effective_inputs'][0]['metric'],'ADJUSTED_EBITA')
        self.assertEqual((s,a),before)

    def test_wrong_multiple_period_currency_or_missing_loss_basis_is_rejected(self):
        for patch in [{'multiple_metric':'EV/EBITDA'},{'multiple_source':''},{'period':'2025-03-31'},
                      {'currency':'HKD'},{'amount':0},{'amount':-1}]:
            s,a=self.data();a['segments'][0].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):advanced_value('SOTP',s,a)

    def test_profit_only_and_duplicate_coverage_cannot_hide_loss_segments(self):
        s,a=self.data();s['segment_disclosure_reference']=self.reference()
        with self.assertRaisesRegex(ValueError,'全部分部'):advanced_value('SOTP',s,a)
        base=a['segments'][0]
        a['segments']=[dict(base,name=r['name'],reference_id=r['id'],amount=r['amount']) for r in self.reference()['rows']]
        with self.assertRaisesRegex(ValueError,'亏损'):advanced_value('SOTP',s,a)
        a['segments'][1]['amount']=1
        with self.assertRaisesRegex(ValueError,'原文不符'):advanced_value('SOTP',s,a)
        a['segments'][1].update(amount_basis='forecast',forecast_source='')
        with self.assertRaisesRegex(ValueError,'预测依据'):advanced_value('SOTP',s,a)
        a['segments'].append(dict(base,name='duplicate',reference_id='cloud'))
        with self.assertRaisesRegex(ValueError,'全部分部'):advanced_value('SOTP',s,a)

if __name__=='__main__':unittest.main()
