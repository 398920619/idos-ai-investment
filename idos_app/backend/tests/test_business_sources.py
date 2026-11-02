import copy
import unittest
from business_sources import for_report

class BusinessSourceTests(unittest.TestCase):
    def report(self):return {'company':{'code':'09992','report_date':'2025-12-31'},'snapshot':{'stock':{'financial_currency':'CNY'}}}
    def test_disclosures_are_separate_leads_with_original_unit_and_page(self):
        p=self.report();before=copy.deepcopy(p);rows=for_report(p)
        self.assertEqual(len(rows),5);self.assertEqual(rows[1]['display'],'10,075,432 千元 CNY')
        self.assertEqual(rows[1]['pdf_page'],22);self.assertEqual(rows[1]['printed_page'],21)
        self.assertTrue(all(r['published_at'] is None and r['checked_at']=='2026-11-01' for r in rows));self.assertEqual(p,before)
    def test_other_company_period_or_currency_is_never_backfilled(self):
        for field,value in [('code','00700'),('report_date','2026-06-30')]:
            p=self.report();p['company'][field]=value;self.assertEqual(for_report(p),[])
        p=self.report();p['snapshot']['stock']['financial_currency']='HKD';self.assertEqual(for_report(p),[])
    def test_returned_source_rows_are_not_shared_mutable_state(self):
        a=for_report(self.report());a[0]['display']='不能污染';self.assertEqual(for_report(self.report())[0]['display'],'445 家')
