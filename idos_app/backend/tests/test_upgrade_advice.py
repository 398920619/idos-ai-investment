import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import local_store as store
import research_ops as ops
import candidate_manager as cm


class UpgradeAdviceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.patches=[patch.object(store,'DB',Path(self.tmp.name)/'research.sqlite'),
                      patch.object(ops,'baseline',return_value='source-hash'),
                      patch.object(ops,'source_findings',return_value=[]),patch.object(cm,'findings',return_value=[])]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def report(self,code='TEST',missing=True):
        from research_quality import readiness
        titles=('商业模式与价值链','行业、竞争与市场边界','管理层与公司治理','财务质量与资本配置','失败路径与反对证据')
        e={'claim':'原文支持的观察','source':'https://example.test/report','mechanism':'假设机制','variable':'margin','falsifier':'相反趋势','supporting_quote':'可回原文的完整引文'}
        return {'company':{'code':code,'name':'测试公司','as_of':'2026-10-19','report_date':'2026-06-30'},'version':'test-'+str(missing),
                'sections':[{'title':t,'evidence':[] if missing else [e]} for t in titles],
                'strategy_coverage':{k:{'count':0 if missing else 1} for k in ('S','W','O','T','SO','ST','WO','WT')},
                'valuation':{'models':[{'model':'DCF','status':'missing','reason':'经营现金流期间不齐'}] if missing else [{'model':'DCF','status':'ok','value':10,'evidence':['计算依据']}]},
                'collection':{'documents':[],'failures':[{'source':'年报','reason':'解析失败'}] if missing else []}}
    def test_real_report_gaps_have_case_and_specific_plan(self):
        rid=store.add_record('report_candidate',self.report())
        result=ops.inspect();rows=store.records('suggestion')
        self.assertGreaterEqual(result['findings'],4)
        quality=next(r['payload'] for r in rows if r['payload']['key']=='report_quality_TEST')
        self.assertIn(rid,quality['evidence']);self.assertIn('管理层',quality['evidence'])
        self.assertIn('一个核心问题',quality['minimum_solution']);self.assertIn('未知',next(r['payload'] for r in rows if r['payload']['key']=='report_valuation_TEST')['cost'])
        self.assertEqual(result['ai_calls'],0);self.assertEqual(result['candidates_prepared'],[])
    def test_reinspection_deduplicates_and_retains_rejection(self):
        store.add_record('report_candidate',self.report());ops.inspect()
        row=next(r for r in store.records('suggestion') if r['payload']['key']=='report_quality_TEST')
        row['payload'].update(status='拒绝',user_note='先处理其他案例',decision_at='saved-decision');store.update_record(row['id'],row['payload'])
        count=len(store.records('suggestion'));again=ops.inspect()
        self.assertEqual(again['new_or_changed'],0);self.assertEqual(len(store.records('suggestion')),count)
        p=next(r['payload'] for r in store.records('suggestion') if r['id']==row['id'])
        self.assertEqual(p['status'],'拒绝');self.assertEqual(p['user_note'],'先处理其他案例')
        # A new attempt changes evidence, but does not revoke the user's decision.
        report=self.report();report['version']='second-attempt';store.add_record('report_candidate',report);ops.inspect()
        p=next(r['payload'] for r in store.records('suggestion') if r['id']==row['id'])
        self.assertEqual(p['status'],'拒绝');self.assertIn('second-attempt',p['evidence']);self.assertEqual(p['decision_at'],'saved-decision')
    def test_new_complete_snapshot_does_not_reopen_old_failure(self):
        store.add_record('report_candidate',self.report());ops.inspect()
        old_count=len(store.records('suggestion'))
        store.add_record('report',self.report(missing=False));ops.inspect()
        self.assertEqual(len(store.records('suggestion')),old_count)
        self.assertTrue(all(r['payload']['observation_status']=='not_detected' for r in store.records('suggestion')))
        self.assertEqual(ops.status()['top_suggestions'],[])
        self.assertTrue(all(r['payload']['status']=='待决定' for r in store.records('suggestion')))
    def test_legacy_auto_prepare_is_not_executed_or_destroyed(self):
        store.set_setting('candidate_settings',{'auto_prepare':True,'max_per_run':2})
        with patch.object(cm,'automatic_prepare',side_effect=AssertionError('Must not execute')):
            self.assertEqual(ops.inspect()['candidates_prepared'],[])
        self.assertTrue(store.setting('candidate_settings')['auto_prepare'])
        self.assertFalse(cm.policy()['settings']['auto_prepare']);self.assertTrue(cm.policy()['legacy_auto_prepare'])
    def test_top_three_prioritize_research_over_cosmetic(self):
        store.add_record('report_candidate',self.report())
        with patch.object(cm,'findings',return_value=[{'recipe':'report_heading','title':'标题','evidence':'旧标题','file':'static/index.html','proposal':'新标题','impact':'仅文字'}]):ops.inspect()
        state=ops.status();self.assertEqual(len(state['top_suggestions']),3)
        self.assertTrue(all(r['payload']['category']=='research' for r in state['top_suggestions']))
        self.assertTrue(all(r['payload']['priority']=='P1' for r in state['top_suggestions']))
    def test_forecast_worse_than_baseline_is_a_case_not_universal_claim(self):
        rid=store.add_record('macro_rolling_forecast',{'model_version':'test-model','series':[{'id':'US_GDP','name':'美国GDP','validation':[{'horizon':4,'points':8,'rmse_model':2.1,'rmse_naive':1.3}]}]})
        ops.inspect();p=next(r['payload'] for r in store.records('suggestion') if r['payload']['key']=='macro_baseline_US_GDP')
        self.assertIn(rid,p['evidence']);self.assertIn('复杂度',p['proposal']);self.assertIn('尚未证明',p['root_cause'])
    def test_suggestion_decision_does_not_publish(self):
        from fastapi.testclient import TestClient
        from fastapi import FastAPI
        from studio_api import router
        app=FastAPI();app.include_router(router)
        store.add_record('report_candidate',self.report());ops.inspect();rid=store.records('suggestion')[0]['id'];client=TestClient(app)
        self.assertEqual(client.post('/api/studio/suggestions/'+rid,json={'decision':'安排开发','note':'做最小方案'}).status_code,200)
        self.assertEqual(client.post('/api/studio/suggestions/'+rid,json={'decision':'验收通过，正式启用'}).status_code,409)
        self.assertEqual(client.post('/api/studio/candidate-settings',json={'auto_prepare':True}).status_code,409)
        self.assertEqual(store.records('candidate'),[])


if __name__=='__main__':unittest.main()
