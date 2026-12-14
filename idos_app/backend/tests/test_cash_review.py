import copy
import sys
import unittest
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from cash_review import review


def saved(code='002129',cutoff='2026-11-30',**stock):
    return {'created_at':cutoff,'company':{'code':code},'snapshot':{'stock':{'code':code,**stock}}}


class CashReviewTests(unittest.TestCase):
    def test_tcl_uses_original_precise_numbers_and_preserves_input(self):
        report=saved()
        before=copy.deepcopy(report)
        out=review(report)
        self.assertEqual(report,before)
        self.assertEqual(out['rows'][-1]['raw'],['-3863399949.18','-3550539756.03'])
        self.assertEqual(out['rows'][-1]['change'],'3.13')
        self.assertIn('购建支出减少',out['why'])
        self.assertIn('调整后',out['basis'])
        for draft in out['drafts'].values():
            self.assertIn('#page=17',draft)
            self.assertIn('FCFF',draft)

    def test_no_future_disclosures_no_other_company_no_financials(self):
        self.assertIsNone(review(saved(cutoff='2026-10-29')))
        r=saved();r['snapshot']['stock']['code']='00700'
        self.assertIsNone(review(r))
        self.assertIsNone(review(saved(is_financial=True)))
        self.assertIsNone(review(saved(data_source='sample')))
        self.assertIsNone(review(saved('09992','2025-04-22')))
        self.assertEqual(review(saved('09992','2025-04-23'))['current'],'2024年')

    def test_no_mixed_or_duplicate_financial_years(self):
        rows=[dict(currency='CNY',report_date=str(y)+'1231',ocf=2e8,capex=3e8) for y in (2024,2025)]
        r=saved('TEST',market='A',report_date='20251231',history=rows)
        self.assertEqual(review(r)['rows'][0]['now'],'2.00')
        rows[0]['currency']='USD'
        self.assertIsNone(review(r))
        rows[0]['currency']='CNY';rows.append(rows[1])
        self.assertIsNone(review(r))
