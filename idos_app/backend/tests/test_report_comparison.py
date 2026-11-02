import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from report_comparison import compare_reports
import report_center
from fastapi import HTTPException


def fixture(version,claims,code='09992'):
    return {'company':{'code':code,'report_date':'2025-12-31'},'version':version,
            'snapshot':{'stock':{'financial_currency':'CNY','fcf':0}},
            'valuation':{'currency':'HKD','models':[{'model':'DCF','value':None}]},
            'sections':[{'title':'SWOT 与 TOWS','evidence':[{'tows_type':k,'claim':v} for k,v in claims]}]}


class ReportComparisonTests(unittest.TestCase):
    def test_loss_and_wording_change_do_not_mutate_or_promote_claims(self):
        old=fixture('old',[('WT','旧版条件假设'),('ST','原始措辞')])
        new=fixture('new',[('ST','修改措辞')]);before=copy.deepcopy([new,old])
        result=compare_reports(new,old);rows={r['key']:r for r in result['strategy']}
        self.assertEqual(rows['WT']['not_listed'],['旧版条件假设'])
        self.assertEqual(rows['WT']['current_count'],0)
        self.assertEqual(rows['ST']['added'],['修改措辞'])
        self.assertEqual(result['current_covered'],1)
        self.assertEqual([new,old],before)
        self.assertIn('不再列出不等于被证伪',result['note'])
        self.assertTrue(all(r['status']=='same' for r in result['basis'] if r['label'] in ('财报币种','保存的财务输入与假设')))

    def test_missing_basis_is_unknown_not_same(self):
        a={'company':{'code':'X'},'version':'a'};b={'company':{'code':'X'},'version':'b'}
        self.assertTrue(all(r['status']=='unknown' for r in compare_reports(a,b)['basis']))

    def test_period_currency_and_financial_change_are_visible(self):
        a=fixture('a',[]);b=fixture('b',[])
        b['company']['report_date']='2024-12-31';b['snapshot']['stock']['financial_currency']='HKD'
        result=compare_reports(a,b)
        self.assertEqual({r['label'] for r in result['basis'] if r['status']=='different'}, {'财报期间','财报币种','保存的财务输入与假设'})

    def test_other_company_or_unversioned_input_rejected(self):
        with self.assertRaises(ValueError):compare_reports(fixture('a',[]),fixture('b',[],code='00700'))
        with self.assertRaises(ValueError):compare_reports(fixture('',[]),fixture('b',[]))

    def test_endpoint_reads_only_the_two_requested_versions(self):
        with patch.object(report_center,'selected',side_effect=[fixture('new',[]),fixture('old',[])]) as read,patch.object(report_center.local_store,'add_record') as write:
            result=report_center.compare_saved('09992','new','old')
            self.assertEqual([c.args for c in read.call_args_list],[('09992','new'),('09992','old')])
            write.assert_not_called();self.assertEqual(result['current']['version'],'new')

    def test_missing_version_does_not_fall_back(self):
        with patch.object(report_center,'selected',side_effect=LookupError('指定版本不存在')):
            with self.assertRaises(HTTPException) as error:report_center.compare_saved('09992','missing','old')
            self.assertEqual(error.exception.status_code,404)

    def test_empty_version_never_selects_latest(self):
        with patch.object(report_center,'selected') as read:
            for version, baseline in [('', 'old'), ('new', '')]:
                with self.assertRaises(HTTPException) as error:report_center.compare_saved('09992',version,baseline)
                self.assertEqual(error.exception.status_code,400)
            read.assert_not_called()
