import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from unittest.mock import patch
import report_export
import research_quality
import learning_loop
import research_ops
import local_store
import tempfile
import json
from datetime import datetime,timedelta,timezone


class ReviewFixesTests(unittest.TestCase):
    def test_export_company_version_binding(self):
        with patch('research_quality.get_version', return_value=None) as get:
            with self.assertRaises(LookupError): report_export.resolve('MSFT', 'other-company-version')
            get.assert_called_once_with('MSFT', 'other-company-version')

    def test_export_reader_strategy_audit_same_snapshot(self):
        r={'company':{'code':'09992'},'version':'frozen-version','reader_markdown':'reader snapshot',
           'markdown':'legacy content','strategy_markdown':'strategy snapshot','audit_markdown':'audit snapshot'}
        text=report_export.markdown(r)
        for expected in ('frozen-version','reader snapshot','strategy snapshot','audit snapshot'):
            self.assertIn(expected,text)
        self.assertNotIn('legacy content',text)
        self.assertTrue(report_export.pdf(r).startswith(b'%PDF'))

    def test_eight_boxes_do_not_make_quality(self):
        report={'strategy_coverage':{k:{'count':1} for k in research_quality.KEYS}}
        gate=research_quality.readiness(report)
        self.assertEqual(gate['status'],'incomplete')
        self.assertIn('管理层与公司治理',gate['missing'])

    def test_matrix_gap_does_not_block_supported_research(self):
        titles=('商业模式与价值链','行业、竞争与市场边界','管理层与公司治理','财务质量与资本配置','失败路径与反对证据')
        evidence={k:'test evidence' for k in ('claim','source','mechanism','variable','falsifier','supporting_quote')}
        r={'company':{'as_of':'2026-10-13','report_date':'2025-12-31'},
           'sections':[{'title':t,'evidence':[evidence]} for t in titles],
           'valuation':{'models':[{'status':'missing','reason':'缺少已核验财务数据'}]}}
        r['quality_gate']=research_quality.readiness(r)
        self.assertFalse(research_quality.complete(r))
        self.assertEqual(r['quality_gate']['core_status'],'ready_for_review')
        self.assertEqual(len(r['quality_gate']['strategy_missing']),8)

    def test_rates_do_not_determine_stock_direction(self):
        for rates in ('up','down'):
            self.assertEqual(learning_loop.detect_regime({'rates':rates})['key'],'neutral')
        self.assertTrue(learning_loop.detect_regime({'rates':'up'},{'equity_multiplier':3})['leverage_risk_boost'])

    def test_report_forecast_requires_confirmation_and_binds_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(local_store,'DB',Path(tmp)/'test.db'):
            report={'company':{'code':'MSFT'},'version':'v1','snapshot':{'stock':{'revenue':100}}}
            local_store.add_record('report',report)
            p={'code':'MSFT','version':'v1','thesis':'收入假设','target_period':'2027FY','due_at':(datetime.now(timezone.utc)+timedelta(days=365)).isoformat(),
               'metric':'收入','source':'年报','evaluation':'同口径核对','prediction':120,'error_tolerance':5,'unit':'百万美元','falsifier':'收入低于110'}
            with self.assertRaises(ValueError):research_ops.freeze_report(p)
            for i in range(3):research_ops.freeze_report({**p,'confirmed':True,'submission_id':'quota-'+str(i)})
            with self.assertRaises(ValueError):research_ops.freeze_report({**p,'confirmed':True,'submission_id':'quota-fourth'})
            saved=local_store.records('forecast')[0]['payload']
            self.assertEqual(saved['data_snapshot'],report['snapshot'])
            self.assertEqual(saved['model_version'],'v1')

    def test_policy_requires_pricing_and_monitor_evidence_fields(self):
        import global_policy
        quote='This policy statement is a test fixture and contains no actual investment information.'
        raw=('<html><body>'+quote*3+'</body></html>').encode()
        document={'id':'test','url':'https://www.federalreserve.gov/test','title':'test'}
        def fake_ai(system,message,validate):
            schema=json.loads(message)['output_schema']
            row={k:'待核验' for k in schema['claims'][0]};row['quote']=quote
            self.assertIsNotNone(validate(json.dumps({'claims':[row]})))
            bad=dict(row);bad.pop('priced_expectations')
            self.assertIsNone(validate(json.dumps({'claims':[bad]})))
            return {'output':validate(json.dumps({'claims':[row]}))}
        with patch('global_policy.latest',return_value={'sources':[{'documents':[document]}]}),patch('web_research.retrieve',return_value=(document['url'],'text/html',raw)),patch('global_policy.store.records',return_value=[]),patch('global_policy.store.add_record'),patch('ai_client.structured_chat',side_effect=fake_ai):
            result=global_policy.analyze('test')
            self.assertEqual(result['schema'],'policy/4')
            self.assertEqual(len(result['claims']),1)
