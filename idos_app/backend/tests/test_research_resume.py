import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import local_store
import research_claims
import ai_client
from sample_data import get_sample
from upgrade.data_bridge import supplement


class ResumeTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        p=patch.object(local_store,'DB',Path(folder.name)/'test.sqlite');p.start();self.addCleanup(p.stop)

    def test_failed_review_retains_candidates_and_resume_skips_completed_calls(self):
        stock=supplement(get_sample('600519'))
        pack={'id':'a'*64,'stock':stock,'identity':{'code':stock['code']},'evidence':[]}
        quote='原文明确描述公司经营条件以及可能面临的市场风险。'
        doc={'id':'D-test','text':quote*40,'title':'测试年报','url':'https://example.com/report','content_hash':'b'*64}
        collection={'documents':[doc],'failures':[],'note':'fixture'}
        calls=[]
        def answer(system,user,validator,**kwargs):
            from test_strategy_repair import model_answer
            data=json.loads(user)
            if 'candidates' in data:
                calls.append('review')
                if calls.count('review')==1:return {'output':None,'reason':'fixture timeout'}
            elif 'allowed_pairs' in data:calls.append('tows')
            elif 'source_cards' in data:calls.append('swot')
            elif 'final_items' in data:calls.append('final')
            else:calls.append('analysis');return {'output':[]}
            return model_answer(system,user,validator,**kwargs)
        with patch.object(ai_client,'structured_chat',side_effect=answer):
            evidence,ai=research_claims.draft(pack,collection)
            self.assertTrue(ai['can_resume']);self.assertEqual(len(ai['candidate_claims']),4)
            self.assertFalse(any(e.get('swot_type') for e in evidence))
            self.assertNotIn('tows',calls)
            from research_stages import restore_run
            saved=restore_run(ai['research_run_id'])
            fresh=saved['collection']
            evidence,again=research_claims.draft(pack,fresh,resume_run_id=ai['research_run_id'])
        self.assertEqual(calls,['analysis','analysis','swot','review','review','final','tows','final'])
        self.assertFalse(again['can_resume']);self.assertEqual(len(evidence),8)
        self.assertTrue(any(d['id'].startswith('F-') for d in fresh['documents']))
        self.assertFalse(any(d['id'].startswith('F-') for d in restore_run(ai['research_run_id'])['collection']['documents']))
        with self.assertRaises(ValueError):
            from research_stages import Run
            Run({**pack,'stock':{**stock,'code':'09992'}},fresh,ai['research_run_id'])

    def test_history_keeps_incomplete_attempt_and_company_bound_versions(self):
        from research_quality import latest,get_version,KEYS
        complete={'company':{'code':'09992'},'version':'old','created_at':'2026-01-01',
            'strategy_coverage':{k:{'count':1} for k in KEYS},'ai':{'pipeline_version':'evidence/5'}}
        local_store.add_record('report',complete)
        local_store.add_record('report_candidate',{**complete,'version':'new','created_at':'2026-02-01',
            'strategy_coverage':{},'ai':{'can_resume':True}})
        self.assertEqual(latest('09992','latest_attempt')['version'],'new')
        self.assertEqual(latest('09992','latest_reviewable')['version'],'old')
        self.assertIsNone(get_version('MSFT','old'))

if __name__=='__main__':unittest.main()
