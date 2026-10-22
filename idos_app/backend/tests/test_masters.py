"""Company consultations must use original evidence, not model self-ratings."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import ai_client
import expert_graph as eg
import expert_prompts as ep

QUOTE = '客户留存和产品体验需要结合真实购买记录进行分析。'
DOC = {'id': 'd1', 'text': (QUOTE + ' 现金流、治理、竞争、供应商、资本配置。') * 40,
       'user_research': True, 'url': 'https://example.test/original', 'published_at': '2026-01-01'}
REPORT = {'company': {'code': 'TEST'}, 'version': 'report-v1', 'collection': {'documents': [DOC]}}
VALID = {'evidence_chain': [{'claim': '留存需要实际记录验证', 'claim_type': 'inference',
         'evidence_id': 'd1', 'supporting_quote': QUOTE, 'mechanism': '留存影响收入重复性，但此处没有实际留存数字',
         'variable': '收入增长持续性', 'counterargument': '短期促销也可能带来购买',
         'counterargument_kind': 'hypothesis', 'falsifier': '分群留存数据否定重复购买',
         'indicator': '下次财报核对留存披露', 'targets_claim_ids': []}], 'missing_questions': ['尚缺客户分群实际记录']}


class MasterTests(unittest.TestCase):
    def test_all_frameworks_use_original_citations_without_votes(self):
        def answer(system, user, validator):
            self.assertIn('不代表本人意见', system)
            self.assertNotIn('研究支持程度', system)
            output = validator(json.dumps(VALID, ensure_ascii=False))
            return {'output': output, 'provider': 'fixture'}
        with patch('industry_jury.latest', return_value=REPORT), patch('industry_jury.store.records', return_value=[]), \
             patch('industry_jury.store.add_record'), patch.object(ai_client, 'structured_chat', side_effect=answer):
            for key in ep.MASTER_PROMPTS:
                with self.subTest(key=key):
                    result = eg.run_single_master(key, {'basic': {'code': 'TEST'}})
                    self.assertTrue(result['llm_used'])
                    self.assertIsNone(result['output']['confidence'])
                    self.assertEqual(result['output']['evidence_chain'][0]['source'], DOC['url'])
                    self.assertNotIn(result['output']['verdict'], ('BUY', 'HOLD', 'SELL', 'AVOID'))

    def test_untrusted_sources_and_invented_quotes_rejected(self):
        self.assertIsNone(eg._validate_master_output(json.dumps(VALID)))
        for changed in ({'evidence_id': 'not-collected'}, {'supporting_quote': '这句话没有出现在原始资料里，也不能凭记忆填入。'},
                        {'claim': '留存达到百分之九十九99%'}):
            bad = {**VALID, 'evidence_chain': [{**VALID['evidence_chain'][0], **changed}], 'missing_questions': []}
            self.assertIsNone(eg._validate_master_output(json.dumps(bad), [DOC]))
        clean = eg._validate_master_output('```json\n' + json.dumps(VALID) + '\n```', [DOC])
        self.assertIsNone(clean['confidence'])

    def test_no_originals_skips_model_even_if_client_supplies_fake_proof(self):
        with patch('industry_jury.latest', return_value=None), patch.object(ai_client, 'structured_chat') as ai:
            result = eg.run_single_master('munger', {'basic': {'code': 'TEST'}, 'research_evidence': [{'source': 'fake'}]})
            ai.assert_not_called()
            self.assertFalse(result['llm_used'])
            self.assertIsNone(result['output']['confidence'])
            self.assertEqual(result['output']['evidence_chain'], [])

    def test_truncated_response_retried_with_same_strict_validator(self):
        validator = lambda raw: eg._validate_master_output(raw, [DOC])
        with patch.object(ai_client, '_providers', return_value=[{'api_key': 'test', 'base_url': 'http://localhost', 'model': 'test', 'name': 'test'}]), patch.object(ai_client, 'OpenAI') as cls:
            client = cls.return_value.__enter__.return_value
            first = MagicMock(); first.choices[0].finish_reason = 'length'
            second = MagicMock(); second.choices[0].finish_reason = 'stop'; second.choices[0].message.content = json.dumps(VALID)
            client.chat.completions.create.side_effect = [first, second]
            result = ai_client.structured_chat('system', 'user', validator)
            self.assertEqual(result['output']['evidence_chain'][0]['source'], DOC['url'])
            self.assertEqual([c.kwargs['max_tokens'] for c in client.chat.completions.create.call_args_list], [4096, 8192])

    def test_unconfigured_reason_remains_explicit(self):
        with patch.object(ai_client, '_providers', return_value=[]), patch('industry_jury.latest', return_value=REPORT), \
             patch('industry_jury.store.records', return_value=[]):
            result = eg.run_single_master('munger', {'basic': {'code': 'TEST'}})
            self.assertEqual(result['fallback_reason'], '未配置可用 AI 服务')
            self.assertFalse(result['llm_used'])
            self.assertEqual(result['output']['evidence_chain'], [])


if __name__ == '__main__':
    unittest.main()
