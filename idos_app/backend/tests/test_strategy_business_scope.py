import json
import unittest
from strategy_research import _tows_validator, source_cards, same_business_pairs


class StrategyBusinessScopeTests(unittest.TestCase):
    def parse(self, opportunity):
        linked={k:{'swot_type':k[0],'claim':'有限前提','supporting_quote':quote,
                   'evidence_ids':['D1'],'source':'https://example.com/report','as_of':'2026-03-31'}
                for k,quote in [('W1','Long-term licensed copyrights consume cash.'),('O1',opportunity)]}
        row={'tows_type':'WO','strategy_refs':['W1','O1'],'claim':'若先验证适配，可考虑短期版权合作改善内容供给。',
             'mechanism':'减少长期版权资金占用','variable':'现金','indicator':'回收期','falsifier':'资金占用不改善','counterargument':'成本提高'}
        diagnostics={};result=_tows_validator(linked,['WO'],diagnostics)(json.dumps({'claims':[row]},ensure_ascii=False))
        return result,diagnostics

    def test_conditional_language_cannot_turn_tmall_goods_into_copyright_demand(self):
        rows,diag=self.parse('Tmall caters to consumers’ demand for high-quality products and premium shopping experience.')
        self.assertEqual(rows,[])
        self.assertIn('business_scope_mismatch',[i['code'] for i in diag['rejected_rows'][0]['issues']])

    def test_actual_content_demand_still_enters_semantic_review(self):
        rows,diag=self.parse('Customers demand licensed content and premium viewing experiences.')
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['review_status'],'strategy_hypothesis')

    def test_investment_profit_tradeoff_is_not_crowded_out_by_prepayment_cards(self):
        quote='Cloud Intelligence Group adjusted EBITA increased due to revenue growth, partly offset by the increasing investments in customer growth and technology innovation.'
        doc={'id':'D1','content_hash':'a'*64,'title':'Annual report','url':'https://example.com/report',
             'text':'[PDF页 78] '+quote+'\n\n'+'\n\n'.join(f'Cash flow included prepayments and inventory changes for item {i}.' for i in range(15)),'kind':'公司年报'}
        cards=source_cards([doc],('W',))
        self.assertTrue(any(c['quote']==quote and c['page']==78 for c in cards))

    def test_same_business_hints_keep_original_ids_and_do_not_promote_group_aggregates(self):
        linked={'W1':{'supporting_quote':'Group prepayments and licensed copyrights increased.'},
                'W3':{'supporting_quote':'Cloud Intelligence Group profit growth was partly offset by investments.'},
                'O2':{'supporting_quote':'Driven by AI demand, Cloud Intelligence Group revenue accelerated.'}}
        hints=same_business_pairs(linked,['WO'])
        self.assertEqual(len(hints),1)
        self.assertEqual(hints[0]['strategy_refs'],['W3','O2'])

    def test_solar_and_chip_scope_compared_before_model_review(self):
        linked={k:{'swot_type':k[0],'claim':claim,'supporting_quote':quote,
                   'evidence_ids':['D1'],'source':'https://example.com/report'}
                for k,claim,quote in [('S1','光伏渠道','光伏组件业务客户开拓与品牌能力提升。'),
                                      ('S2','半导体配套','半导体材料客户认证通过。'),
                                      ('O1','芯片需求','算力带动芯片需求增长，光\n伏储能需求拉动半导\n体行业结构性复苏。')]}
        row={'tows_type':'SO','strategy_refs':['S1','O1'],'claim':'若有相关能力，可考虑试销。',
             'mechanism':'交叉销售','variable':'收入','indicator':'订单','falsifier':'验证未改善','counterargument':'费用增加'}
        diag={};parse=_tows_validator(linked,['SO'],diag)
        self.assertEqual(parse(json.dumps({'claims':[row]})),[])
        self.assertIn('business_scope_mismatch',[i['code'] for i in diag['rejected_rows'][0]['issues']])
        self.assertEqual([o['strategy_refs'] for o in same_business_pairs(linked,['SO'])],[['S2','O1']])
        row['strategy_refs']=['S2','O1']
        self.assertEqual(len(parse(json.dumps({'claims':[row]}))),1)

    def test_unsourced_local_observation_is_rejected_without_raising_or_faking_llm_failure(self):
        linked={'W1':{'swot_type':'W','claim':'Local calculation'},
                'O1':{'swot_type':'O','supporting_quote':'Customers demand cloud services.','evidence_ids':['D1'],'source':'annual'}}
        row={'tows_type':'WO','strategy_refs':['W1','O1'],'claim':'若验证可考虑小规模试验',
             'mechanism':'测试资源约束','variable':'现金','indicator':'回收期','falsifier':'无改善','counterargument':'成本'}
        diag={};rows=_tows_validator(linked,['WO'],diag)(json.dumps({'claims':[row]},ensure_ascii=False))
        self.assertEqual(rows,[])
        self.assertIn('missing_premise_evidence',[v['code'] for v in diag['rejected_rows'][0]['issues']])

    def test_ai_demand_phrase_is_retrieved_without_changing_its_verbatim_scope(self):
        quote='Driven by robust AI demand, our Cloud Intelligence Group external revenue accelerated.'
        doc={'id':'D1','content_hash':'a'*64,'title':'Annual report','url':'https://example.com/report',
             'text':'[PDF页 4] '+quote+'\n'+('Background information. '*30),'kind':'公司年报'}
        cards=source_cards([doc],('O',))
        self.assertTrue(any(c['quote']==quote and c['page']==4 for c in cards))


if __name__=='__main__':unittest.main()
