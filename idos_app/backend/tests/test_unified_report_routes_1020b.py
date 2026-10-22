import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fastapi import FastAPI
from fastapi.testclient import TestClient
import local_store
import report_center
from report_reader import frozen_view, frozen_markdown


class UnifiedReportRoutes(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = patch.object(local_store, 'DB', Path(self.temp.name)/'test.db')
        self.database.start()
        self.app = FastAPI()
        self.app.include_router(report_center.router)
        self.client = TestClient(self.app)
        self.base = {'company': {'code':'09992', 'name':'路由测试公司'}, 'version':'base-1',
                     'sections':[], 'created_at':'2026-10-20T12:00:00+08:00', 'ai':{}}
        local_store.add_record('report', self.base)

    def tearDown(self):
        self.client.close()
        self.database.stop()
        self.temp.cleanup()

    def test_old_url_redirects_exact_company_version_without_loading_report(self):
        with patch('report_center.selected', side_effect=AssertionError('redirect must be read-only')):
            result = self.client.get('/reports?code=09992&version=base-1&business_version='+'a'*32,
                                     follow_redirects=False)
        self.assertEqual(result.status_code,307)
        url = urlsplit(result.headers['location'])
        self.assertEqual(url.path,'/analysis')
        self.assertEqual(parse_qs(url.query), {'tab':['report'],'code':['09992'],'version':['base-1'],
                                             'business_version':['a'*32]})
        self.assertFalse(url.fragment, 'old browser fragment must be inherited, not overwritten')

    def test_repair_is_explicit_local_and_names_base_version(self):
        candidate = copy.deepcopy(self.base)
        candidate['version'] = 'candidate-2'
        before = local_store.records('report')
        with patch('strategy_research.repair_strategy_report',return_value=candidate) as repair:
            result = self.client.post('/api/report-center/strategy-repair',
                                      json={'code':'09992','version':'base-1','quadrants':[]})
        self.assertEqual(result.status_code,200,result.text)
        repair.assert_called_once_with('09992','base-1',quadrants=[],resume_run_id=None)
        self.assertEqual(result.json()['report']['version'],'candidate-2')
        self.assertEqual(result.json()['view']['report_version'],'candidate-2')
        self.assertEqual(before,local_store.records('report'))
        with patch('strategy_research.repair_strategy_report') as repair:
            denied = self.client.post('/api/report-center/strategy-repair',
                headers={'origin':'https://foreign.example'},json={'code':'09992','version':'base-1'})
            missing_version = self.client.post('/api/report-center/strategy-repair',json={'code':'09992'})
            wrong_company = self.client.post('/api/report-center/strategy-repair',json={'code':'MSFT','version':'base-1'})
            invalid = self.client.post('/api/report-center/strategy-repair',json={'code':'09992','version':'base-1','quadrants':['BAD']})
        self.assertEqual([denied.status_code,missing_version.status_code,wrong_company.status_code,invalid.status_code],
                         [403,400,404,400])
        repair.assert_not_called()

    def test_new_diagnostics_export_and_old_view_remains_unchanged(self):
        before = copy.deepcopy(self.base)
        old = frozen_view(self.base)
        self.assertNotIn('strategy_diagnostics',old)
        candidate = copy.deepcopy(self.base)
        candidate.update(version='candidate-2',strategy_diagnostics={
            'note':'逐条复核不是独立核验', 'quadrants':{'S':{'status':'needs_review','reason':'候选原文仍在'}}},
            strategy_audit=[{'swot_type':'S','claim':'待核验论点','decision':'pending','reason':'复核未返回决定'}])
        new = frozen_view(candidate)
        self.assertEqual(self.base,before)
        self.assertEqual(old['view_hash'],frozen_view(self.base)['view_hash'])
        self.assertIn('候选原文仍在',frozen_markdown(new,False))
        self.assertIn('复核未返回决定',frozen_markdown(new,True))
        new['strategy_diagnostics']['note']='view mutation'
        self.assertEqual(candidate['strategy_diagnostics']['note'],'逐条复核不是独立核验')

    def test_chat_can_read_frozen_report_without_reestimating_value(self):
        import chat_agent
        request = chat_agent.validate_request({'message':'报告里的观点是什么', 'page':{
            'surface':'saved_report', 'stock':{'code':'09992','price':100},
            'dirty':True, 'revision':'base-1', 'error':'冻结历史报告不可当实时重估',
            'legacy':{'report_version':'base-1','sections':[]}}})
        with patch('chat_agent.evaluate',side_effect=AssertionError('history read cannot value company')):
            result = chat_agent.execute_tool('current_page',{},request)
            blocked = chat_agent.execute_tool('value_stock',{'current':True},request)
        self.assertEqual(result['report_version'],'base-1')
        self.assertEqual(result['stock']['code'],'09992')
        self.assertIsNone(result['result'])
        self.assertIn('实时',blocked['error'])

    def test_empty_strategy_uses_recorded_pipeline_reason_instead_of_claiming_missing_data(self):
        candidate=copy.deepcopy(self.base)
        candidate['strategy_diagnostics']={'quadrants':{
            key:{'status':'needs_review','reason':'前提已具备，历史模型原文未保存，不能追溯具体留空原因。'}
            for key in ('S','W','O','T','SO','ST','WO','WT')}}
        text=frozen_markdown(frozen_view(candidate),True)
        self.assertIn('前提已具备，历史模型原文未保存',text)
        self.assertNotIn('尚未取得足够材料。',text)
        self.assertNotIn('前提不足，尚未执行',text)


if __name__ == '__main__':
    unittest.main()
