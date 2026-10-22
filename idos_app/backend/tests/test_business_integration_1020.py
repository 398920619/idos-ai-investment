import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import business_research
import local_store
import report_center
import report_export
from report_reader import frozen_view


class BusinessSupplementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = patch.object(local_store, 'DB', Path(self.temp.name)/'test.db')
        self.db.start()
        self.report = {'company': {'code':'DEMO', 'name':'虚构测试公司'},
                       'version':'base-v1', 'created_at':'2026-10-20T00:00:00Z',
                       'sections':[], 'markdown':'虚构基础报告'}

    def tearDown(self):
        self.db.stop()
        self.temp.cleanup()

    def model(self, code='DEMO', report_version='base-v1'):
        data = business_research.default_input(code)
        data['company'].update(code=code, report_version=report_version, name='虚构测试公司')
        return business_research.build(data)

    def test_supplement_is_explicit_and_never_overwrites_base(self):
        before=copy.deepcopy(self.report)
        record=local_store.add_record('business_research', self.model())
        combined=report_center.supplement(self.report, record)
        self.assertEqual(self.report,before)
        self.assertNotIn('business_research',report_center.supplement(self.report))
        self.assertEqual(combined['business_research']['id'],record)
        self.assertNotEqual(frozen_view(self.report)['view_hash'],frozen_view(combined)['view_hash'])
        for scope in ('main','full'):
            text=report_export.markdown(combined,scope)
            self.assertIn(record,text)
            self.assertIn('商业模式九格画布',text)
            self.assertIn('三阶段单位经济',text)
            self.assertIn('TAM / SAM / SOM',text)
        self.assertIn(record,report_export.html(combined).decode())
        self.assertIn('<table>',report_export.html(combined,scope='main').decode())

    def test_company_and_base_version_must_both_match(self):
        for model in (self.model('OTHER'),self.model(report_version='base-v2')):
            record=local_store.add_record('business_research',model)
            with self.assertRaises(ValueError):report_center.supplement(self.report,record)
        with self.assertRaises(ValueError):report_center.supplement(self.report,'../file')
        with self.assertRaises(LookupError):report_center.supplement(self.report,'a'*32)

    def test_saved_model_read_is_frozen_and_unsafe_text_is_inert(self):
        model=self.model()
        model['canvas'][0]['claim']='<img src=x onerror=alert(1)>'
        record=local_store.add_record('business_research',model)
        before=local_store.records('business_research')
        with patch('business_research.build',side_effect=AssertionError('read must not recalculate')):
            combined=report_center.supplement(self.report,record)
            text=report_export.html(combined).decode()
        self.assertNotIn('<img ',text)
        self.assertIn('&lt;img',text)
        self.assertEqual(before,local_store.records('business_research'))

    def test_cash_quality_cannot_be_seeded_as_customer_value_proposition(self):
        source=copy.deepcopy(self.report)
        source['sections']=[{'title':'财务质量与资本配置','evidence':[{
            'claim':'存货账面价值和现金质量需要核对', 'source':'https://example.com/annual',
            'supporting_quote':'存货减值和经营现金差额'}]},
            {'title':'商业模式与价值链','evidence':[{'claim':'产品差异化仍需核对消费者购买动机',
            'source':'https://example.com/product', 'supporting_quote':'产品差异化介绍'}]}]
        seed=business_research.default_input('DEMO',source)
        self.assertNotIn('存货',seed['canvas']['value_proposition']['claim'])
        self.assertIn('差异化',seed['canvas']['value_proposition']['claim'])


if __name__=='__main__':unittest.main()
