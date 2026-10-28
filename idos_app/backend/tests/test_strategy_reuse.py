import copy
import json
import unittest
from unittest.mock import patch
import local_store
import test_strategy_repair as fixtures
model_answer=fixtures.model_answer
from research_stages import Run
import strategy_research as strategy
from strategy_reuse import reusable_fragments
from research_report import build, analytical_rows

class StrategyReuseTests(unittest.TestCase):
    setUp=fixtures.StrategyRepairTests.setUp
    def save_report(self, rows, version='good', day='2026-01-01', audit=None):
        stock={**self.pack['stock'],'report_date':'2025-12-31','financial_currency':'CNY','net_income':10}
        r={'version':version,'created_at':day,'company':{'code':'TEST'},'snapshot':{'stock':stock},
           'collection':copy.deepcopy(self.collection),'sections':[{'title':'SWOT 与 TOWS','evidence':copy.deepcopy(rows)}],
           'ai':{'pipeline_version':'evidence/5'},'strategy_diagnostics':{'strategy_version':'strategy/8'},'strategy_audit':audit or []}
        local_store.add_record('report_candidate',r)
        return r
    def rows(self):
        with patch('ai_client.structured_chat',side_effect=model_answer):
            return strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection))[0]
    def test_candidate_fragments_reuse_and_exact_premise_mapping(self):
        rows=self.rows();r=self.save_report(rows)
        self.save_report([e for e in rows if e.get('tows_type')!='WO'],'partial','2026-01-02')
        documents=[{**self.doc,'id':'new-id'}];got=reusable_fragments('TEST',documents,r['snapshot']['stock'])
        self.assertEqual(len(got),8)
        self.assertEqual(next(e['reused_from'] for e in got if e.get('tows_type')=='WO'),'good')
        premises={e['strategy_ref']:e for e in got if e.get('swot_type')}
        for e in got:
            self.assertEqual(e['evidence_ids'],['new-id'])
            if e.get('tows_type'):self.assertEqual(e['premise_quotes'],{ref:premises[ref]['supporting_quote'] for ref in e['strategy_refs']})
        with patch('ai_client.structured_chat',side_effect=AssertionError('must not call AI')) as mock:
            result,_=strategy.draft_strategy(self.pack,{'documents':documents},Run(self.pack,{'documents':documents}),requested=(),existing=got)
        self.assertEqual(mock.call_count,0);self.assertEqual(len(result),8)
    def test_all_reviewed_premises_in_newest_record_are_preserved(self):
        rows=self.rows();extra=copy.deepcopy(next(e for e in rows if e.get('swot_type')=='S'))
        extra.update(claim='另一条已经审阅的能力观察',strategy_ref='S2');rows.insert(1,extra)
        r=self.save_report(rows);got=reusable_fragments('TEST',[self.doc],r['snapshot']['stock'])
        self.assertEqual(len([e for e in got if e.get('swot_type')=='S']),2)
        self.assertEqual(len(got),9)

    def test_changed_scope_and_source_cannot_reuse(self):
        r=self.save_report(self.rows());stock=r['snapshot']['stock']
        for delta in [{'report_date':'2026-03-31'},{'financial_currency':'HKD'},{'net_income':11}]:
            self.assertFalse(reusable_fragments('TEST',[self.doc],dict(stock,**delta)))
        self.assertFalse(reusable_fragments('TEST',[{**self.doc,'content_hash':'different'}],stock))
        self.assertFalse(reusable_fragments('TEST',[self.doc,{**self.doc,'id':'new','content_hash':'new'}],stock))
        self.assertEqual(len(reusable_fragments('TEST',[self.doc],dict(stock,price=99))),8)
    def test_newer_rejection_wins_over_older_acceptance(self):
        rows=self.rows();r=self.save_report(rows);rejected=next(e for e in rows if e.get('tows_type')=='WO')
        self.save_report([e for e in rows if e!=rejected],'rejected','2026-01-02',audit=[{**rejected,'decision':'reject','reason':'new rejection'}])
        self.assertFalse(any(e.get('tows_type')=='WO' for e in reusable_fragments('TEST',[self.doc],r['snapshot']['stock'])))
    def test_lost_review_fields_require_matching_audit(self):
        rows=self.rows();original=next(e for e in rows if e.get('tows_type')=='WO');damaged=copy.deepcopy(rows)
        for row in damaged:
            if row.get('tows_type')=='WO':
                for k in ['premise_quotes','final_review_decision','final_review_reason']:row.pop(k,None)
        r=self.save_report(damaged)
        self.assertFalse(any(e.get('tows_type')=='WO' for e in reusable_fragments('TEST',[self.doc],r['snapshot']['stock'])))
        self.save_report(damaged,'with-audit','2026-01-02',[{**original,'decision':'accepted','reason':'saved decision'}])
        wo=next(e for e in reusable_fragments('TEST',[self.doc],r['snapshot']['stock']) if e.get('tows_type')=='WO')
        self.assertTrue(wo['review_metadata_recovered_from_audit'])
    def test_resume_only_missing_strategy(self):
        rows=self.rows();existing=[e for e in rows if e.get('tows_type') not in ('SO','WT')];run=Run(self.pack,self.collection)
        def first(system,user,validator,**kw):
            data=json.loads(user)
            if 'allowed_pairs' in data:data['allowed_pairs']=['SO'];user=json.dumps(data)
            return model_answer(system,user,validator,**kw)
        with patch('ai_client.structured_chat',side_effect=first):
            accepted,_=strategy.draft_strategy(self.pack,self.collection,run,requested=(),existing=existing)
        calls=[]
        def second(system,user,validator,**kw):
            calls.append(json.loads(user));return model_answer(system,user,validator,**kw)
        with patch('ai_client.structured_chat',side_effect=second):
            completed,_=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection,run.id),requested=(),existing=existing)
        self.assertEqual(next(c['allowed_pairs'] for c in calls if 'allowed_pairs' in c),['WT']);self.assertEqual(len(completed),8)
        self.assertEqual(next(e['claim'] for e in accepted if e.get('tows_type')=='SO'),next(e['claim'] for e in completed if e.get('tows_type')=='SO'))
    def test_report_preserves_metadata_and_no_synthetic_wt(self):
        rows=self.rows();r=build({'stock':{'code':'TEST'},'evidence':rows})
        saved=next(e for s in r['sections'] for e in s['evidence'] if e.get('tows_type')=='WO')
        self.assertEqual(saved['final_review_decision'],'accepted')
        self.assertEqual(saved['premise_quotes'],next(e['premise_quotes'] for e in rows if e.get('tows_type')=='WO'))
        self.assertFalse(any(e.get('tows_type') for e in analytical_rows({'ocf':10,'capex':20,'financial_currency':'CNY'})))

    def test_bad_counter_evidence_invalidates_dependent_strategies(self):
        rows=self.rows()
        next(e for e in rows if e.get('swot_type')=='S').update(counterargument_kind='sourced_observation',counter_evidence_ids=['missing'],counter_quote='这个观察没有对应的已保存来源或连续引文')
        r=self.save_report(rows);got=reusable_fragments('TEST',[self.doc],r['snapshot']['stock'])
        self.assertFalse(any(e.get('swot_type')=='S' or e.get('tows_type') in ('SO','ST') for e in got))

    def test_catalog_distinguishes_latest_attempt_from_reviewable_candidate(self):
        import report_center,research_quality
        good=self.save_report(self.rows())
        good['version']='reviewable';good['created_at']='2026-01-02';good['quality_gate']={'schema':'research-quality/2','status':'ready_for_review'}
        local_store.add_record('report_candidate',good)
        bad={**good,'version':'failed','created_at':'2026-01-03','quality_gate':{'schema':'research-quality/2','status':'incomplete'},'display_notice':'WT缺少可靠传导依据'}
        local_store.add_record('report_candidate',bad)
        c=report_center.catalog()['companies'][0]
        self.assertEqual(c['latest_attempt_version'],'failed');self.assertEqual(c['latest_reviewable_version'],'reviewable')
        self.assertIn('WT缺少可靠',research_quality.latest('TEST','latest_attempt')['display_notice'])
        self.assertEqual(research_quality.latest('TEST','latest_reviewable')['version'],'reviewable')

    def test_existing_strategy_cannot_attach_to_a_different_quote_after_renumbering(self):
        rows=self.rows();wo=next(e for e in rows if e.get('tows_type')=='WO')
        wo['premise_quotes'][wo['strategy_refs'][0]]='与当前同编号前提不相同的原文'
        with patch('ai_client.structured_chat',return_value={'output':None,'reason':'fixture offline','requests':1}):
            got,diag=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection),requested=(),existing=rows)
        self.assertFalse(any(e.get('tows_type')=='WO' for e in got))
        self.assertTrue(any(e.get('stage')=='existing_dependency' for e in diag['audit']))
