"""Resume the real frozen workflow with model and persistence isolated."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import ai_client
import company_research
import document_library
import local_store
import research_claims
import strategy_research
from research_stages import Run,restore_run
from test_strategy_repair import model_answer


class ResumeDispatchTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        for module,name,value in [(local_store,'DB',Path(temporary.name)/'research.db'),
                                  (document_library,'ROOT',Path(temporary.name)/'disclosures')]:
            mocked=patch.object(module,name,value);mocked.start();self.addCleanup(mocked.stop)
        quote='公司披露品牌设计与渠道能力，并说明授权成本依赖；市场需求变化及外部竞争监管风险需要跟踪。'
        self.collection={'documents':[{'id':'D-source','title':'测试年报','url':'https://example.com/annual',
            'published_at':'2025-12-31','content_hash':'f'*64,'text':quote*25,'kind':'公司年报原文'}],'failures':[]}
        self.pack={'id':'a'*64,'stock':{'code':'TEST'},'identity':{'code':'TEST'},'evidence':[]}
        self.source={'version':'original','company':{'code':'TEST','name':'Test'},'created_at':'2026-01-01',
            'snapshot':{'stock':{'code':'TEST'}},'research_pack_id':self.pack['id'],'collection':self.collection,
            'sections':[{'title':'管理层与公司治理','evidence':[{'claim':'保留原论点','source':'fixture'}]},
                        {'title':'SWOT 与 TOWS','evidence':[]}],'valuation':{'models':[]},'ai':{},'audit_markdown':'原核验附录'}
        local_store.add_record('report',self.source)
        self.calls=[]

    def answer(self,system,user,validator,**kwargs):
        data=json.loads(user)
        stage=next((name for key,name in [('source_cards','draft'),('candidates','review'),
                    ('allowed_pairs','tows'),('final_items','final')] if key in data),'full-report-analysis')
        self.calls.append(stage)
        if stage=='review' and self.calls.count('review')==1:
            return {'output':None,'reason':'fixture timeout','requests':1}
        return model_answer(system,user,validator,**kwargs)

    def save_run(self,run_id,data):
        with local_store.connection() as connection:
            connection.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(data,ensure_ascii=False),run_id))

    def check_strategy_resume(self,legacy=False):
        with patch.object(ai_client,'structured_chat',side_effect=self.answer):
            first=strategy_research.repair_strategy_report('TEST','original')
            run_id=first['ai']['research_run_id'];frozen=restore_run(run_id)
            self.assertTrue(first['ai']['can_resume'])
            if legacy:
                frozen.pop('task_kind');self.save_run(run_id,frozen)
            later={**self.collection['documents'][0],'id':'D-later','content_hash':'e'*64,'url':'https://example.com/later'}
            local_store.add_record('free_materials',{'code':'TEST','collection':{'documents':[later]}})
            resumed=company_research.resume_report(run_id,'TEST')
        self.assertEqual(self.calls,['draft','review','review','final','tows','final'])
        self.assertEqual(resumed['ai']['research_run_id'],run_id)
        self.assertEqual(resumed['ai']['task_kind'],'strategy_repair')
        self.assertFalse(resumed['ai']['can_resume'])
        self.assertEqual(resumed['ai']['ai_requests_this_run'],4)
        self.assertEqual(resumed['ai']['ai_requests_total'],6)
        self.assertTrue(next(s for s in resumed['ai']['stages'] if s['key']=='strategy_draft')['reused'])
        self.assertEqual(resumed['sections'][0],self.source['sections'][0])
        self.assertEqual(resumed['valuation'],self.source['valuation'])
        self.assertEqual(resumed['audit_markdown'],self.source['audit_markdown'])
        self.assertEqual(resumed['source_report_version'],'original')
        self.assertEqual(len(resumed['sections'][1]['evidence']),8)
        self.assertEqual(restore_run(run_id)['collection'],frozen['collection'])
        self.assertEqual(local_store.records('report')[0]['payload'],self.source)
        self.assertEqual(len(local_store.records('research_run')),1)
        self.assertEqual(len(local_store.records('report_candidate')),2)
        return first,resumed

    def test_generic_resume_dispatches_strategy_and_reuses_completed_stage_and_frozen_materials(self):
        self.check_strategy_resume()

    def test_legacy_strategy_task_resumes_by_frozen_source_binding(self):
        self.check_strategy_resume(legacy=True)

    def test_generic_resume_keeps_explicit_scope_instead_of_recomputing_missing_quadrants(self):
        with patch.object(ai_client,'structured_chat',side_effect=self.answer):
            first=strategy_research.repair_strategy_report('TEST','original',quadrants=['O'])
            resumed=company_research.resume_report(first['ai']['research_run_id'],'TEST')
        self.assertEqual(self.calls,['draft','review','review','final'])
        self.assertEqual(resumed['strategy_diagnostics']['requested_quadrants'],['O'])
        self.assertEqual({e.get('swot_type') for e in resumed['sections'][1]['evidence']},{'O'})

    def test_strategy_run_cannot_enter_full_report_draft_directly(self):
        first,_=self.check_strategy_resume()
        with patch.object(ai_client,'structured_chat') as model:
            with self.assertRaisesRegex(ValueError,'跨流程'):
                research_claims.draft(self.pack,copy.deepcopy(self.collection),resume_run_id=first['ai']['research_run_id'])
        model.assert_not_called()

    def test_company_task_cannot_enter_strategy_repair(self):
        run=Run(self.pack,self.collection)
        with patch.object(ai_client,'structured_chat') as model:
            with self.assertRaisesRegex(ValueError,'只能恢复策略专项'):
                strategy_research.repair_strategy_report('TEST','original',resume_run_id=run.id)
        model.assert_not_called()

    def test_wrong_company_or_inconsistent_task_binding_is_rejected_before_ai(self):
        first,_=self.check_strategy_resume();run_id=first['ai']['research_run_id']
        with patch.object(ai_client,'structured_chat') as model:
            with self.assertRaisesRegex(ValueError,'公司不一致'):company_research.resume_report(run_id,'OTHER')
            saved=restore_run(run_id);saved['task_kind']='company_report';self.save_run(run_id,saved)
            with self.assertRaisesRegex(ValueError,'类型与冻结记录不一致'):company_research.resume_report(run_id,'TEST')
        model.assert_not_called()

    def test_generic_company_resume_keeps_original_dispatch_and_frozen_request(self):
        collection={**self.collection,'_request':{'research_mode':'deep'}}
        run=Run(self.pack,collection)
        evidence=[{'claim':'fixture'}];ai={'research_run_id':run.id}
        with patch.object(research_claims,'draft',return_value=(evidence,ai)) as draft, \
             patch.object(company_research,'assemble_report',return_value={'version':'resumed'}) as assemble, \
             patch.object(strategy_research,'repair_strategy_report') as strategy:
            result=company_research.resume_report(run.id,'TEST')
        self.assertEqual(result,{'version':'resumed'})
        draft.assert_called_once_with(self.pack,collection,resume_run_id=run.id)
        assemble.assert_called_once_with(self.pack,collection['_request'],collection,evidence,ai)
        strategy.assert_not_called()


if __name__=='__main__':unittest.main()
