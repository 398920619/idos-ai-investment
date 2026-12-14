import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import ai_client
import local_store
import strategy_research as strategy
from research_stages import Run,restore_run
from company_research import numeric_tokens


def model_answer(system,user,validator,**kwargs):
    data=json.loads(user)
    if 'source_cards' in data:
        rows=[{'swot_type':k,'claim':'基于可定位原文的有限研究判断','evidence_card_ids':[data['source_cards'][0]['id']],
               'mechanism':'条件传导待检验','variable':'利润率','indicator':'经营跟踪','falsifier':'原文前提变化','counterargument':'存在另一种解释'} for k in data['requested_quadrants']]
        raw={'claims':rows}
    elif 'candidates' in data:
        raw={'reviews':[{'candidate_id':e['candidate_id'],'decision':'accepted','reason':'原文支持这个有限观察，但效果尚未验证'} for e in data['candidates']]}
    elif 'allowed_pairs' in data:
        raw={'claims':[{'tows_type':k,'strategy_refs':[k[0]+'1',k[1]+'1'],'claim':'策略假设：若前提持续，可考虑小范围验证。',
                        'mechanism':'连接两类前提','variable':'投入与利润率','indicator':'试验效果','falsifier':'验证未改善','counterargument':'投入增加且可能失败'} for k in data['allowed_pairs']]}
    elif 'final_items' in data:
        raw={'assessments':[{'audit_id':e['audit_id'],'decision':'accepted','reason':'支持这个有边界的测试论点'} for e in data['final_items']]}
    else:return {'output':[],'requests':1}
    return {'output':validator(json.dumps(raw,ensure_ascii=False)),'requests':1,'provider':'fixture'}


class StrategyRepairTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        p=patch.object(local_store,'DB',Path(folder.name)/'research.db');p.start();self.addCleanup(p.stop)
        self.quote='公司披露品牌设计与渠道能力，并说明授权成本依赖；市场需求变化及外部竞争监管风险需要跟踪。'
        self.doc={'id':'D-source','title':'测试年报','url':'https://example.com/annual','published_at':'2025-12-31',
                  'content_hash':'f'*64,'text':self.quote*25,'kind':'公司年报原文'}
        self.collection={'documents':[self.doc],'failures':[],'note':'fixture'}
        self.pack={'id':'a'*64,'stock':{'code':'TEST'},'identity':{'code':'TEST'},'evidence':[]}

    def test_partial_tows_is_resumable_and_missing_type_is_not_marked_complete(self):
        with patch.object(ai_client,'structured_chat',side_effect=model_answer):
            base,_=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection))
        existing=[e for e in base if e.get('tows_type') not in ('SO','WT')]
        run=Run(self.pack,self.collection)
        def omit_wt(system,user,validator,**kwargs):
            data=json.loads(user)
            if 'allowed_pairs' in data:
                data['allowed_pairs']=['SO']
                return model_answer(system,json.dumps(data),validator,**kwargs)
            return model_answer(system,user,validator,**kwargs)
        with patch.object(ai_client,'structured_chat',side_effect=omit_wt):
            rows,diag=strategy.draft_strategy(self.pack,self.collection,run,requested=(),existing=existing)
        self.assertTrue(any(e.get('tows_type')=='SO' for e in rows))
        self.assertFalse(any(e.get('tows_type')=='WT' for e in rows))
        self.assertEqual(diag['tows_validation']['missing_pairs'],['WT'])
        self.assertTrue(diag['can_resume'])
        self.assertEqual(run.data['stages']['strategy_tows']['status'],'needs_review')
        self.assertIn('未返回',diag['quadrants']['WT']['reason'])
        for e in existing:
            self.assertTrue(any(n['claim']==e['claim'] and n.get('tows_type')==e.get('tows_type') for n in rows))

    def test_terms_are_not_quantities_but_actual_amounts_remain(self):
        self.assertEqual(numeric_tokens('通过O2O与B2B渠道提供3D产品'),set())
        self.assertEqual(numeric_tokens('O2O收入2025年为19亿元'),numeric_tokens('2025年19亿元'))
        self.assertFalse(numeric_tokens('19').issubset(numeric_tokens('2019')))

    def test_english_retrieval_does_not_turn_independent_directors_into_dependency(self):
        self.assertFalse(strategy.term_matches('dependent','Independent non-executive directors'))
        self.assertFalse(strategy.term_matches('depend','Independent directors'))
        self.assertTrue(strategy.term_matches('dependent','Operations are dependent on one supplier.'))
        self.assertFalse(strategy.term_matches('subsid','The subsidiary owns these assets.'))
        self.assertTrue(strategy.term_matches('subsid','The industry receives subsidies.'))
        doc={**self.doc,'text':('[PDF页 2] Independent non-executive directors and corporate information. '*30)+
             '[PDF页 22] Included in operating cash flow were large AI-related prepayments for computing infrastructure.'}
        cards=strategy.source_cards([doc],('W',))
        self.assertTrue(any('prepayments' in c['quote'] for c in cards))
        self.assertFalse(any('Independent non-executive directors' in c['quote'] for c in cards))

    def test_semantic_repair_supplements_relevant_premises_and_passes_concrete_feedback(self):
        with patch.object(ai_client,'structured_chat',side_effect=model_answer):
            rows,_=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection))
        old=[e for e in rows if e.get('tows_type')!='ST']
        source={'version':'rejected-strategy','company':self.pack['identity'],'snapshot':{'stock':self.pack['stock']},
            'research_pack_id':self.pack['id'],'collection':self.collection,'sections':[{'title':'SWOT 与 TOWS','evidence':old}],
            'strategy_audit':[{'tows_type':'ST','decision':'reject','claim':'坏策略','strategy_refs':['S1','T1'],
                               'reason':'技术效率不能改变法律准入限制'}],'valuation':{'models':[]},'ai':{}}
        local_store.add_record('report_candidate',source);contexts=[]
        def answer(system,user,validator,**kwargs):
            contexts.append(json.loads(user));return model_answer(system,user,validator,**kwargs)
        with patch.object(ai_client,'structured_chat',side_effect=answer):
            result=strategy.repair_strategy_report('TEST',source['version'])
        draft=next(c for c in contexts if 'source_cards' in c)
        self.assertEqual(draft['requested_quadrants'],['S','T'])
        tows=next(c for c in contexts if 'allowed_pairs' in c)
        self.assertEqual(tows['allowed_pairs'],['ST'])
        self.assertEqual(tows['repair_context'][0]['reason'],'技术效率不能改变法律准入限制')
        saved=restore_run(result['ai']['research_run_id'])
        self.assertEqual(saved['strategy_repair_context'],tows['repair_context'])
        new=result['sections'][0]['evidence']
        for e in old:self.assertTrue(any(n['claim']==e['claim'] for n in new))
        self.assertEqual(local_store.records('report_candidate')[-1]['payload'],source)

    def test_server_resolves_card_and_ignores_model_quote_and_source(self):
        cards=strategy.source_cards([self.doc]);failed=[]
        row={'swot_type':'S','claim':'公司披露相关内部能力','evidence_card_ids':[cards[0]['id']],
             'supporting_quote':'恶意伪造原文','source':'https://wrong.example'}
        result=strategy._candidate_validator(cards,failed)(json.dumps({'claims':[row]},ensure_ascii=False))
        self.assertEqual(result[0]['supporting_quote'],cards[0]['quote'])
        self.assertEqual(result[0]['source'],self.doc['url'])
        self.assertEqual(result[0]['evidence_ids'],['D-source'])

    def test_unknown_card_and_unrequested_quadrant_are_rejected(self):
        cards=strategy.source_cards([self.doc]);failed=[]
        result=strategy._candidate_validator(cards,failed,('S',))(json.dumps({'claims':[
            {'swot_type':'S','claim':'假观点','evidence_card_ids':['SC-unknown']},
            {'swot_type':'T','claim':'错误象限','evidence_card_ids':[cards[0]['id']]}]}))
        self.assertEqual(result,[]);self.assertEqual(len(failed),2)

    def test_empty_review_retains_candidates_and_resume_only_repeats_review(self):
        calls=[]
        def answer(system,user,validator,**kwargs):
            data=json.loads(user)
            key='review' if 'candidates' in data else 'draft' if 'source_cards' in data else 'final' if 'final_items' in data else 'tows'
            calls.append(key)
            if key=='review' and calls.count('review')==1:
                return {'output':validator('{"reviews":[]}'),'requests':1}
            return model_answer(system,user,validator,**kwargs)
        with patch.object(ai_client,'structured_chat',side_effect=answer):
            run=Run(self.pack,self.collection);run.data['request_limit']=5
            rows,diag=strategy.draft_strategy(self.pack,self.collection,run)
            self.assertEqual(rows,[]);self.assertEqual(len(diag['candidate_claims']),4)
            self.assertTrue(diag['can_resume']);self.assertEqual(diag['quadrants']['S']['status'],'needs_review')
            resumed=Run(self.pack,self.collection,run.id);resumed.data['requests_this_run']=0
            rows,again=strategy.draft_strategy(self.pack,self.collection,resumed)
        self.assertEqual(calls,['draft','review','review','final','tows','final'])
        self.assertEqual(len(rows),8);self.assertFalse(again['can_resume'])
        self.assertEqual(again['ai_requests_this_run'],4)

    def test_rejection_reason_is_per_candidate_and_does_not_delete_other_candidates(self):
        def answer(system,user,validator,**kwargs):
            data=json.loads(user)
            if 'candidates' in data:
                return {'output':validator(json.dumps({'reviews':[{'candidate_id':e['candidate_id'],
                    'decision':'reject' if e['swot_type']=='O' else 'accepted','reason':'公司计划不是外部需求' if e['swot_type']=='O' else '支持有限观察'} for e in data['candidates']]},ensure_ascii=False)),'requests':1}
            return model_answer(system,user,validator,**kwargs)
        with patch.object(ai_client,'structured_chat',side_effect=answer):
            rows,diag=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection))
        self.assertEqual({e.get('swot_type') for e in rows if e.get('swot_type')},{'S','W','T'})
        self.assertEqual(diag['quadrants']['O']['status'],'semantic_rejected')
        self.assertEqual(diag['quadrants']['SO']['status'],'not_run')
        self.assertIn('公司计划',diag['quadrants']['O']['reason'])

    def test_rejected_premise_is_removed_before_tows_and_remaining_refs_are_rebound(self):
        contexts=[]
        def answer(system,user,validator,**kwargs):
            data=json.loads(user);contexts.append(data)
            if 'source_cards' in data:
                original=model_answer(system,user,validator,**kwargs)['output']
                w=next(e for e in original if e['swot_type']=='W')
                w['claim']='没有依据的资金压力'
                original.append({**w,'claim':'可定位的组织约束'})
                return {'output':validator(json.dumps({'claims':original},ensure_ascii=False)),'requests':1}
            if data.get('premises_only'):
                raw={'assessments':[{'audit_id':e['audit_id'],
                    'decision':'reject' if e['claim']=='没有依据的资金压力' else 'accepted',
                    'reason':'中性投入不能认定为弱点' if e['claim']=='没有依据的资金压力' else '原文支持'} for e in data['final_items']]}
                return {'output':validator(json.dumps(raw,ensure_ascii=False)),'requests':1}
            return model_answer(system,user,validator,**kwargs)
        with patch.object(ai_client,'structured_chat',side_effect=answer):
            rows,diag=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection))
        tows=next(c for c in contexts if 'allowed_pairs' in c)
        self.assertEqual(tows['swot']['W1']['claim'],'可定位的组织约束')
        self.assertNotIn('没有依据的资金压力',json.dumps(tows,ensure_ascii=False))
        self.assertTrue(any(e.get('tows_type')=='WT' for e in rows))
        self.assertTrue(any(e.get('stage')=='premise_final' and e.get('decision')=='reject' for e in diag['audit']))
        self.assertLess(next(i for i,c in enumerate(contexts) if c.get('premises_only')),contexts.index(tows))

    def test_request_budget_stops_before_next_model_call(self):
        run=Run(self.pack,self.collection);run.data.update(request_limit=1)
        with patch.object(ai_client,'structured_chat',side_effect=model_answer) as api:
            rows,diag=strategy.draft_strategy(self.pack,self.collection,run)
        self.assertEqual(api.call_count,1);self.assertTrue(diag['budget_exhausted'])
        self.assertTrue(diag['can_resume']);self.assertEqual(len(diag['candidate_claims']),4)

    def test_completing_at_budget_limit_is_not_a_budget_failure(self):
        run=Run(self.pack,self.collection);run.data['request_limit']=5
        with patch.object(ai_client,'structured_chat',side_effect=model_answer):
            rows,diag=strategy.draft_strategy(self.pack,self.collection,run)
        self.assertEqual(diag['ai_requests_this_run'],5);self.assertFalse(diag['can_resume'])
        self.assertFalse(diag['budget_exhausted']);self.assertEqual(len(rows),8)

    def test_pdf_bullets_keep_separate_business_facts_as_verbatim_cards(self):
        first='h By deploying AI in games, we accelerated content production and enhanced marketing efficiency.'
        second='h Cloud achieved profit at scale due to increased enterprise demand for AI workloads and optimised supply chain.'
        doc={**self.doc,'text':'[PDF页 6]\n'+first+'\n'+second+'\n'+('Report background. '*30)}
        cards=strategy.source_cards([doc],('S','O'))
        self.assertTrue(any(c['quote']==first for c in cards))
        self.assertTrue(any(c['quote']==second for c in cards))
        self.assertTrue(all(c['quote'] in doc['text'] for c in cards))

    def test_repair_appends_bound_version_preserves_base_and_other_sections(self):
        source={'version':'sourceversion','company':{'code':'TEST','name':'Test'},'created_at':'2026-01-01',
            'snapshot':{'stock':{'code':'TEST'}},'research_pack_id':self.pack['id'],'collection':self.collection,
            'sections':[{'title':'管理层与公司治理','evidence':[{'claim':'保留原论点','source':'fixture'}]},
                        {'title':'SWOT 与 TOWS','evidence':[]}],'valuation':{'models':[]},'ai':{},'audit_markdown':'原核验附录'}
        local_store.add_record('report',source)
        before=copy.deepcopy(source)
        with patch.object(ai_client,'structured_chat',side_effect=model_answer):
            result=strategy.repair_strategy_report('TEST','sourceversion')
        original=local_store.records('report')[0]['payload']
        self.assertEqual(original,before);self.assertNotEqual(result['version'],source['version'])
        self.assertEqual(result['source_report_version'],'sourceversion')
        self.assertEqual(result['sections'][0],source['sections'][0])
        self.assertEqual(result['valuation'],source['valuation'])
        self.assertEqual(len(local_store.records('report_candidate')),1)
        with self.assertRaises(ValueError):strategy.repair_strategy_report('TEST','sourceversion',resume_run_id=result['ai']['research_run_id']+'wrong')

    def test_core_reviewability_does_not_mislabel_empty_strategy_as_complete(self):
        import research_quality as quality
        titles=('商业模式与价值链','行业、竞争与市场边界','管理层与公司治理','财务质量与资本配置','失败路径与反对证据')
        evidence={k:'fixture' for k in ('claim','source','mechanism','variable','falsifier','supporting_quote')}
        report={'company':{'as_of':'2026-10-20','report_date':'2025-12-31'},
            'sections':[{'title':t,'evidence':[evidence]} for t in titles],
            'valuation':{'models':[{'status':'missing','reason':'输入缺失'}]}}
        gate=quality.readiness(report)
        self.assertEqual(gate['core_status'],'ready_for_review')
        self.assertEqual(gate['strategy_status'],'incomplete');self.assertEqual(gate['status'],'incomplete')

    def test_compliance_requirement_alone_cannot_fill_opportunity(self):
        rows=[{'swot_type':'O','claim':'指引要求公示抽取规则并保留记录','source':'https://www.samr.gov.cn/policy',
               'supporting_quote':'经营者应当公示抽取规则并保留相关记录，以保护消费者。'}]
        kept,audit=strategy.conservative_classification(rows)
        self.assertEqual(kept,[]);self.assertEqual(audit[0]['stage'],'classification_guard')

    def test_tows_only_does_not_generate_swot_and_keeps_existing(self):
        with patch.object(ai_client,'structured_chat',side_effect=model_answer):
            initial,_=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection))
        calls=[]
        def answer(system,user,validator,**kwargs):
            data=json.loads(user);calls.append(list(data))
            self.assertNotIn('source_cards',data);self.assertNotIn('candidates',data)
            return model_answer(system,user,validator,**kwargs)
        existing=[e for e in initial if e.get('swot_type')]
        with patch.object(ai_client,'structured_chat',side_effect=answer):
            repaired,diag=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection),requested=(),existing=existing)
        self.assertEqual(len(calls),2);self.assertEqual(len(repaired),8)
        self.assertEqual([e['claim'] for e in repaired if e.get('swot_type')],[e['claim'] for e in existing])

    def test_only_cross_business_options_do_not_consume_a_request(self):
        rows=[{'swot_type':k,'claim':quote,'supporting_quote':quote,'source':self.doc['url'],'evidence_ids':['D-source']}
              for k,quote in [('S','光伏产品渠道能力'),('W','集团现金流观察'),('O','半导体材料客户需求回升')]]
        rows[1]['strategy_read_only']=True
        with patch.object(ai_client,'structured_chat',side_effect=AssertionError('no viable premise pair')) as api:
            kept,diag=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection),requested=(),existing=rows)
        api.assert_not_called()
        self.assertEqual([e['claim'] for e in kept],[e['claim'] for e in rows])
        self.assertEqual(diag['quadrants']['W']['evidence_count'],0)
        self.assertEqual(diag['quadrants']['WO']['status'],'not_run')
        self.assertEqual(diag['quadrants']['SO']['status'],'semantic_rejected')
        self.assertIn('业务范围',diag['quadrants']['SO']['reason'])

    def test_local_material_merge_is_company_bound_and_metadata_not_substantive(self):
        local_store.add_record('free_materials',{'code':'OTHER','collection':{'documents':[{**self.doc,'id':'wrong'}]}})
        same={**self.doc,'id':'new','url':'https://example.com/new','content_hash':'new-hash'}
        local_store.add_record('free_materials',{'code':'TEST','collection':{'documents':[same,{**same,'id':'index','metadata_only':True}]}})
        merged=strategy.merge_saved_materials('TEST',self.collection)
        self.assertEqual([d['id'] for d in merged['documents']],['D-source','new'])
        self.assertEqual(merged['strategy_material_update']['added_document_ids'],['new'])
        self.assertEqual(len(self.collection['documents']),1)

    def test_default_repair_only_requests_missing_quadrant_and_keeps_existing(self):
        existing=[{'section':'SWOT 与 TOWS','swot_type':k,'claim':'原有'+k+'观点','source':self.doc['url'],
                   'evidence_ids':['D-source'],'supporting_quote':self.quote,'as_of':'2025-12-31'} for k in ('S','W','T')]
        source={'version':'partial','company':{'code':'TEST','name':'Test'},'created_at':'2026-01-01',
            'snapshot':{'stock':{'code':'TEST'}},'research_pack_id':self.pack['id'],'collection':self.collection,
            'sections':[{'title':'SWOT 与 TOWS','evidence':existing}],'valuation':{'models':[]},'ai':{},'audit_markdown':''}
        local_store.add_record('report_candidate',source)
        requested=[]
        def answer(system,user,validator,**kwargs):
            data=json.loads(user)
            if 'source_cards' in data:requested.extend(data['requested_quadrants'])
            return model_answer(system,user,validator,**kwargs)
        with patch.object(ai_client,'structured_chat',side_effect=answer):
            result=strategy.repair_strategy_report('TEST','partial')
        self.assertEqual(requested,['O'])
        rows=next(s['evidence'] for s in result['sections'] if s['title']=='SWOT 与 TOWS')
        self.assertTrue(all(any(r['claim']==e['claim'] for r in rows) for e in existing))

    def test_industry_quantitative_demand_sentence_is_not_displaced_by_policy(self):
        quote='Toy sales for adults ages 18+ grew +25%, making them the largest contributor to industry growth.'
        industry={'id':'D-industry','title':'美国上半年行业统计','kind':'原始行业统计发布','content_hash':'industry-fixture',
                  'url':'https://example.com/industry','text':quote+' '+('This paragraph provides background on the measured market. '*15),
                  'statistics_basis':'US H1 adult recipient toys, not the company'}
        policy={**self.doc,'id':'D-policy','url':'https://www.samr.gov.cn/policy','text':('盲盒经营者应当公示抽取规则，市场经营者不得误导消费者。'*30)}
        cards=strategy.source_cards([policy,industry],('O',))
        self.assertTrue(any(c['quote']==quote and c['statistics_basis'].startswith('US H1') for c in cards))
        self.assertFalse(any(c['document_id']=='D-policy' for c in cards))

    def test_final_rejection_remaps_numbered_refs_without_switching_premise(self):
        rows=[{'swot_type':'S','claim':'不成立的优势'},{'swot_type':'S','claim':'保留的优势'},
              {'swot_type':'T','claim':'外部威胁'},
              {'tows_type':'ST','claim':'策略假设：连接保留优势与外部威胁','strategy_refs':['S2','T1']}]
        def answer(system,user,validator,**kwargs):
            items=json.loads(user)['final_items']
            return {'output':validator(json.dumps({'assessments':[{'audit_id':e['audit_id'],
                'decision':'reject' if e['claim']=='不成立的优势' else 'accepted','reason':'逐条判定'} for e in items]},ensure_ascii=False)),'requests':1}
        with patch.object(ai_client,'structured_chat',side_effect=answer):
            kept,audit=strategy.final_strategy_audit(rows,Run(self.pack,self.collection))
        plan=next(e for e in kept if e.get('tows_type'))
        self.assertEqual(plan['strategy_refs'],['S1','T1']);self.assertEqual(plan['strategy_refs_original'],['S2','T1'])
        self.assertEqual(plan['final_review_decision'],'accepted')
        self.assertEqual(plan['final_review_reason'],'逐条判定')
        self.assertEqual(plan['review_status'],'reviewed_strategy_hypothesis')
        self.assertIn('已完成逐条模型终审',plan['semantic_check'])
        self.assertIn('执行与效果未证实',plan['semantic_check'])
        self.assertEqual(next(e['claim'] for e in kept if e.get('strategy_ref')=='S1'),'保留的优势')

    def test_resume_can_be_clicked_on_generated_candidate_without_rebinding_base(self):
        source={'version':'original','company':{'code':'TEST','name':'Test'},'created_at':'2026-01-01',
            'snapshot':{'stock':{'code':'TEST'}},'research_pack_id':self.pack['id'],'collection':self.collection,
            'sections':[{'title':'SWOT 与 TOWS','evidence':[]}],'valuation':{'models':[]},'ai':{},'audit_markdown':''}
        local_store.add_record('report_candidate',source)
        fail=True
        def answer(system,user,validator,**kwargs):
            nonlocal fail
            if 'candidates' in json.loads(user) and fail:
                fail=False;return {'output':None,'reason':'fixture outage','requests':1}
            return model_answer(system,user,validator,**kwargs)
        with patch.object(ai_client,'structured_chat',side_effect=answer):
            first=strategy.repair_strategy_report('TEST','original')
            self.assertTrue(first['ai']['can_resume'])
            recovered=strategy.repair_strategy_report('TEST',first['version'],resume_run_id=first['ai']['research_run_id'])
        self.assertEqual(recovered['source_report_version'],'original')
        self.assertEqual(recovered['previous_candidate_version'],first['version'])
        self.assertEqual(len([e for s in recovered['sections'] for e in s['evidence']]),8)
        self.assertEqual(local_store.records('report_candidate')[-1]['payload'],source)

    def tows_fixture(self):
        linked={k+'1':{'swot_type':k,'claim':'已存前提'+k,'supporting_quote':self.quote,
            'source':self.doc['url'],'evidence_ids':['D-source']} for k in strategy.SWOT}
        row={'tows_type':'SO','strategy_refs':['S1','O1'],'claim':'若两前提持续，可考虑小范围试验。',
            'mechanism':'借助内部能力响应外部需求；成败须通过试验检验','variable':'试验投入与增量需求',
            'indicator':'新增需求与投入成本的变化','falsifier':'试验没有增量需求或成本超过收益',
            'counterargument':'试验会占用资金，行业需求未必传导到本公司'}
        return linked,row

    def test_tows_hypothesis_needs_no_already_realized_action_or_effect(self):
        linked,row=self.tows_fixture();diagnostics={}
        result=strategy._tows_validator(linked,['SO'],diagnostics)(json.dumps({'claims':[row]},ensure_ascii=False))
        self.assertEqual(len(result),1)
        self.assertTrue(result[0]['claim'].startswith('策略假设：'))
        self.assertEqual(set(result[0]['premise_quotes']),{'S1','O1'})
        self.assertEqual(len(diagnostics['normalizations']),1)
        self.assertEqual(diagnostics['rejected_rows'],[])

    def test_tows_reports_each_invalid_field_reference_number_and_category(self):
        linked,row=self.tows_fixture();diagnostics={}
        rows=[{**row,'tows_type':'XX','swot_type':'S','strategy_refs':['S1'],'variable':''},
              {**row,'strategy_refs':['S1','O999']},
              {**row,'strategy_refs':['S1','T1']},
              {**row,'claim':'预计收入增长99%，公司已经完成。'},None]
        result=strategy._tows_validator(linked,['SO'],diagnostics)(json.dumps({'claims':rows},ensure_ascii=False))
        self.assertEqual(result,[]);self.assertEqual(diagnostics['raw_rows_count'],5)
        codes={i['code'] for e in diagnostics['rejected_rows'] for i in e['issues']}
        self.assertTrue({'invalid_classification','mixed_classification','invalid_refs_shape','missing_fields',
            'unknown_refs','refs_category_mismatch','missing_condition','unsupported_numbers','invalid_row'}.issubset(codes))
        self.assertIn('99',next(i for e in diagnostics['rejected_rows'] for i in e['issues'] if i['code']=='unsupported_numbers')['unsupported_numbers'])
        json.dumps(diagnostics,ensure_ascii=False,allow_nan=False)

    def test_tows_empty_array_and_malformed_response_are_distinct(self):
        linked,row=self.tows_fixture();diagnostics={};parse=strategy._tows_validator(linked,['SO'],diagnostics)
        self.assertEqual(parse('{"claims":[]}'),[]);self.assertEqual(diagnostics['raw_rows_count'],0)
        self.assertIsNone(parse('{"claims":'));self.assertIsNone(diagnostics['raw_rows_count'])
        self.assertEqual(diagnostics['response_error']['code'],'invalid_json')
        self.assertIsNone(parse('{"claims":{}}'))
        self.assertEqual(diagnostics['response_error']['code'],'invalid_claims')

    def test_swot_reference_numbers_are_not_rejected_as_invented_quantities(self):
        linked,row=self.tows_fixture();diagnostics={}
        row['claim']='策略假设：若S1和O1前提持续，可考虑小范围验证。'
        self.assertEqual(len(strategy._tows_validator(linked,['SO'],diagnostics)(json.dumps({'claims':[row]},ensure_ascii=False))),1)

    def test_existing_valid_tows_survives_without_paid_generation(self):
        with patch.object(ai_client,'structured_chat',side_effect=model_answer):
            initial,_=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection))
        with patch.object(ai_client,'structured_chat',side_effect=AssertionError('must not call')) as api:
            rows,diag=strategy.draft_strategy(self.pack,self.collection,Run(self.pack,self.collection),requested=(),existing=initial)
        self.assertEqual(api.call_count,0);self.assertEqual(len(rows),8)
        for key in strategy.TOWS:self.assertEqual(diag['quadrants'][key]['status'],'available')
        for original in initial:self.assertTrue(any(e['claim']==original['claim'] for e in rows))

    def test_strategy_stage_history_preserves_raw_and_request_context(self):
        run=Run(self.pack,self.collection)
        with patch.object(ai_client,'structured_chat',return_value={'output':[],'requests':1,'raw_output':'{"claims":[]}'}):
            run.call('strategy_tows','fixture','first system','first user',lambda raw:[])
            run.incomplete('strategy_tows','empty')
            run.call('strategy_tows','fixture','second system','second user',lambda raw:[])
        saved=restore_run(run.id)
        self.assertEqual(saved['stage_history']['strategy_tows'][0]['result']['raw_output'],'{"claims":[]}')
        self.assertEqual(saved['stage_history']['strategy_tows'][0]['request_context']['system'],'first system')
        self.assertNotIn('request_context',run.metadata()['stages'][0])

    def test_legacy_resume_recovers_scope_by_exact_prompt_fingerprint_only(self):
        import hashlib
        requested=('O',);cards=strategy.source_cards(self.collection['documents'],requested)
        user=json.dumps({'company':self.pack['identity'],'requested_quadrants':requested,'source_cards':cards},ensure_ascii=False)
        saved={'pack':self.pack,'collection':self.collection,'stages':{'strategy_draft':{'fingerprint':hashlib.sha256((strategy.SWOT_DRAFT_POLICY+'\n'+user).encode()).hexdigest()}}}
        self.assertEqual(strategy.frozen_strategy_quadrants(saved),requested)
        saved['stages']['strategy_draft']['fingerprint']='unknown'
        with self.assertRaises(ValueError):strategy.frozen_strategy_quadrants(saved)

    def test_resume_rejects_changed_explicit_scope(self):
        source={'version':'scope-base','company':{'code':'TEST','name':'Test'},'created_at':'2026-01-01',
            'snapshot':{'stock':{'code':'TEST'}},'research_pack_id':self.pack['id'],'collection':self.collection,
            'sections':[{'title':'SWOT 与 TOWS','evidence':[]}],'valuation':{'models':[]},'ai':{},'audit_markdown':''}
        local_store.add_record('report_candidate',source)
        with patch.object(ai_client,'structured_chat',side_effect=model_answer):
            result=strategy.repair_strategy_report('TEST','scope-base',quadrants=['O'])
        with patch.object(ai_client,'structured_chat',side_effect=AssertionError('must not call')):
            with self.assertRaises(ValueError):strategy.repair_strategy_report('TEST',result['version'],quadrants=[],resume_run_id=result['ai']['research_run_id'])


if __name__=='__main__':unittest.main()
