import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import local_store as store
import research_ops as ops
import web_research as web
import portfolio_risk
from upgrade.data_bridge import sample_stock
from upgrade.engine import evaluate
from fastapi.testclient import TestClient
import main

class StudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.patch=patch.object(store,'DB',Path(self.tmp.name)/'test.sqlite3');self.patch.start();self.client=TestClient(main.app)
        import candidate_manager
        self.candidate_patch=patch.object(candidate_manager,'ROOT',Path(self.tmp.name)/'candidates');self.candidate_patch.start()
    def tearDown(self):self.candidate_patch.stop();self.patch.stop();self.tmp.cleanup()
    def test_sessions_durable_idempotent_and_delete(self):
        s=store.create_session('测试');p={'id':'one','message':'问题','answer':'回答','status':'complete','tools':[]}
        store.save_turn(s['id'],p);store.save_turn(s['id'],p)
        self.assertEqual(len(store.session(s['id'])['turns']),1)
        s2=store.create_session()
        with self.assertRaises(ValueError):store.save_turn(s2['id'],p)
        store.change_session(s['id'],title='新名称');self.assertEqual(store.session(s['id'])['title'],'新名称')
        store.change_session(s['id'],delete=True)
        with self.assertRaises(ValueError):store.session(s['id'])
    def test_memory_requires_confirmation_and_local_origin(self):
        self.assertEqual(self.client.post('/api/studio/records/memory',json={'text':'偏好'}).status_code,400)
        self.assertEqual(self.client.post('/api/studio/records/memory',json={'text':'偏好','confirmed':True},headers={'Origin':'https://evil.example'}).status_code,403)
        r=self.client.post('/api/studio/records/memory',json={'text':'偏好','confirmed':True});self.assertEqual(r.status_code,200)
    def test_freeze_future_and_settle_once(self):
        p={'thesis':'测试','target_period':'2027Q1','due_at':(datetime.now(timezone.utc)+timedelta(days=2)).isoformat(),'prediction':12,'error_tolerance':1,'metric':'ROE','source':'虚构测试','model_version':'test','evaluation':'差值','data_snapshot':{'x':1}}
        rid=ops.freeze(p)
        with self.assertRaises(ValueError):ops.settle(rid,{'actual':10,'source':'test','vintage':'v1'})
        # Advance wall clock through a patched module, without changing frozen content.
        class Later(datetime):
            @classmethod
            def now(cls,tz=None):return datetime.now(timezone.utc)+timedelta(days=3)
        with patch.object(ops,'datetime',Later):
            out=ops.settle(rid,{'actual':10,'source':'test','vintage':'v1'})
            self.assertEqual(out['outcome']['abs_error'],2)
            with self.assertRaises(ValueError):ops.settle(rid,{'actual':12,'source':'test','vintage':'v2'})
        self.assertEqual(out['prediction'],12)
    def test_inspection_deduplicates_and_cannot_publish(self):
        with patch.object(web,'info',return_value={'configured':False}),patch.object(ops,'baseline',return_value='test-hash'):
            ops.inspect();count=len(store.records('suggestion'));again=ops.inspect();self.assertEqual(again['new_or_changed'],0);self.assertEqual(len(store.records('suggestion')),count)
            rid=store.records('suggestion')[0]['id'];self.assertFalse(ops.task_package(rid)['publish_available'])
            self.assertEqual(self.client.post('/api/studio/suggestions/'+rid,json={'decision':'验收通过'}).status_code,409)
    def test_web_private_dns_and_protocol_rejected(self):
        for url in ('http://example.com','file:///etc/passwd','https://a:b@example.com','https://example.com:444'):
            with self.assertRaises(ValueError):web.public_target(url)
        with patch.object(web.socket,'getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]):
            with self.assertRaises(ValueError):web.public_target('https://example.com')
        with patch.dict(web.os.environ,{'BRAVE_SEARCH_API_KEY':''}):self.assertFalse(web.search('test')['configured'])
    def test_portfolio_joint_losses_and_binding(self):
        p={'capital':1000000,'currency':'CNY','horizon':'12月','basis':'test','cash_weight':.6,'cash_reserve':.2,'loss_budget':.1,'company_cap':.15,'sector_cap':.5,'country_cap':1,'liquidity_cap':.1,'holdings':[{'code':'A','sector':'消费','country':'中国','weight':.4}],'target':{'code':'B','sector':'消费','country':'中国'},'scenarios':[{'name':'down','source':'test','losses':{'A':.2},'target_loss':.4}]}
        r=portfolio_risk.calculate(p);self.assertAlmostEqual(r['additional_weight_range'][1],.05);self.assertAlmostEqual(r['scenarios'][0]['loss_after_addition'],.1)
        p['scenarios'][0]['losses']['A']=.5;r=portfolio_risk.calculate(p);self.assertEqual(r['status'],'existing_breach');self.assertEqual(r['additional_weight_range'][1],0)
        p['scenarios'][0]['losses']={}
        with self.assertRaises(ValueError):portfolio_risk.calculate(p)
    def test_output_reproducible_reverse_and_sensitivity(self):
        s=sample_stock('600519');a=s['default_assumptions'];r=evaluate(s,a);self.assertEqual(r,evaluate(s,a));m=next(m for m in r['models'] if m['model']=='PE');sens=m['sensitivity'][0];self.assertAlmostEqual(sens['delta']/m['value'],.01,places=5);self.assertIn('implied_net_income',m['reverse_valuation'])
    def test_diagnostics_follow_overridden_base(self):
        s=sample_stock('600519');a=copy.deepcopy(s['default_assumptions'])
        a['scenarios']={'base':{'assumptions':{'peer_pe':15},'stock':{'price':1000}}}
        r=evaluate(s,a);m=next(m for m in r['models'] if m['model']=='PE')
        self.assertEqual(m['reverse_valuation']['fixed_pe'],15)
        self.assertEqual(m['sensitivity'][0]['before'],15)
        self.assertAlmostEqual(m['sensitivity'][0]['delta']/m['value'],.01,places=5)
    def test_report_management_unknown_and_same_valuation(self):
        from research_report import build,MANAGEMENT
        s=sample_stock('601939');p={'stock':s,'assumptions':s['default_assumptions']};r=build(p)
        self.assertEqual(r['valuation'],evaluate(s,s['default_assumptions']))
        for q in MANAGEMENT:self.assertIn(q,r['markdown'])
        self.assertIn('无法判断',r['markdown'])
    def test_negative_profit_allows_explicit_path_dcf(self):
        s={'code':'DEMO','sector':'制造','currency':'CNY','net_income':-10,'shares':100,'net_debt':20,'revenue':200,'ebitda':20}
        a={'wacc':.1,'terminal_growth':.02,'future_shares':110,'funding_basis':'虚构测试融资','fcff_path':[{'year':1,'fcff':-10,'source':'test'},{'year':2,'fcff':30,'source':'test'}]}
        r=evaluate(s,a);m=next(m for m in r['models'] if m['model']=='路径DCF');self.assertEqual(m['status'],'ok')
        del a['funding_basis'];m=next(m for m in evaluate(s,a)['models'] if m['model']=='路径DCF');self.assertEqual(m['status'],'missing')
    def test_strategy_migration_does_not_treat_exposures_as_outcomes(self):
        import learning_loop as ll
        with patch.object(ll,'DB_PATH',str(Path(self.tmp.name)/'legacy.sqlite3')):
            ll.init_db();r=ll.list_strategies()[0];self.assertIsNone(r['win_rate']);ll.recommend_strategy('any');ll.record_outcome(r['id'],True);r=ll.list_strategies()[0];self.assertEqual(r['settled_count'],1);self.assertEqual(r['win_rate'],1)

if __name__=='__main__':unittest.main()
