import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import industry_jury as jury


def document(identifier, text):
    return {'id': identifier, 'user_research': True, 'text': text * 25,
            'url': 'https://example.test/' + identifier, 'published_at': '2026-02-01'}


DOCUMENTS = [
    document('product', '产品质量、品牌共鸣和客户复购需要消费者实际购买记录佐证。'),
    document('chain', '竞争、供应商、授权与制造成本须在同业和渠道之间按统一口径比较。'),
    document('management', '董事、薪酬、激励与治理披露应与并购回购决策的投入结果进行比较。'),
    document('finance', '现金、利润、资本开支、股息和负债须追溯期间、单位及现金流变动。'),
    document('risk', '风险、替代、集中和不确定披露表明仍需观察失效条件及反对证据。'),
]
REPORT = {'company': {'code': 'TEST'}, 'version': 'version-one', 'collection': {'documents': DOCUMENTS}}


def row(claim='研究判断', identifier='product', quote=DOCUMENTS[0]['text'][:30]):
    return {'claim': claim, 'claim_type': 'inference', 'evidence_id': identifier, 'supporting_quote': quote,
            'mechanism': '需要在实际业务与替代解释之间验证传导条件', 'variable': '经营持续性',
            'counterargument': '尚未验证的另一种解释可能更强', 'counterargument_kind': 'hypothesis',
            'falsifier': '下次实际经营结果否定假设', 'indicator': '下一次财报核对同口径经营结果', 'targets_claim_ids': []}


class SpecialistTests(unittest.TestCase):
    def test_free_original_archive_fallback_is_company_bound_and_not_report_mutation(self):
        report = {'company': {'code': 'TEST'}, 'version': 'old-report', 'collection': {'documents': []}}
        before = copy.deepcopy(report)
        records = [{'id': 'other-company', 'payload': {'code': 'OTHER', 'collection': {'documents': DOCUMENTS}}},
                   {'id': 'originals-one', 'payload': {'code': 'TEST', 'collection': {'collected_at': '2026-10-14', 'documents': DOCUMENTS}}}]
        with patch.object(jury, 'latest', return_value=report), patch.object(jury.store, 'records', return_value=records):
            _, context_report, originals = jury._saved_context({'basic': {'code': 'TEST'}})
        self.assertEqual(report, before)
        self.assertEqual(context_report['version'], 'old-report')
        self.assertEqual(context_report['_expert_material_context']['materials_record_id'], 'originals-one')
        self.assertTrue(context_report['_expert_material_context']['materials_after_report_snapshot'])
        self.assertEqual(len(originals), len(DOCUMENTS))

    def test_archive_directories_news_and_other_company_never_become_evidence(self):
        excluded = [{**DOCUMENTS[0], 'metadata_only': True}, {**DOCUMENTS[1], 'kind': '新闻线索'},
                    {**DOCUMENTS[1], 'kind': '新闻正文'}, {**DOCUMENTS[1], 'kind': '券商评级目录'},
                    {**DOCUMENTS[2], 'kind': 'XBRL接口财务'}, {'id': 'directory', 'text': '目录' * 300}]
        records = [{'id': 'wrong-company', 'payload': {'code': 'OTHER', 'collection': {'documents': DOCUMENTS}}},
                   {'id': 'same-company-index', 'payload': {'code': 'TEST', 'collection': {'documents': excluded}}}]
        with patch.object(jury, 'latest', return_value=None), patch.object(jury.store, 'records', return_value=records), \
             patch('ai_client.structured_chat') as ai:
            result = jury.run({'basic': {'code': 'TEST'}})
            ai.assert_not_called()
            self.assertEqual(result['jury_meta']['calls'], 0)

    def test_existing_report_originals_are_kept_when_no_archive_exists(self):
        with patch.object(jury, 'latest', return_value=REPORT), patch.object(jury.store, 'records', return_value=[]) as records:
            _, report, originals = jury._saved_context({'basic': {'code': 'TEST'}})
            records.assert_called_once_with('free_materials')
            self.assertFalse(report['_expert_material_context']['materials_after_report_snapshot'])
            self.assertEqual(len(originals), len(DOCUMENTS))

    def test_server_completes_years_only_from_supplied_same_table_header(self):
        header = 'Year ended 31 December\n2025 2024\nRMB thousand.'
        fact = 'Cash generated from operations amounted to 1000.'
        material = {'id': 'f', 'text': '[PDF页 12]\n' + header + '\n' + fact, 'url': 'https://example.test/original'}
        item = row('2025年现金为1000', 'f', fact)
        clean = jury.validate_output(json.dumps({'evidence_chain': [item]}), [material], 'finance_valuation', originals=[material])
        evidence = clean['evidence_chain'][0]
        self.assertEqual(evidence['period_page_anchors'], [12])
        self.assertIn('2025 2024', evidence['period_quote'])
        self.assertIn('同一表格', evidence['period_quote_origin'])

    def test_year_in_another_table_or_page_cannot_fill_missing_period(self):
        header = 'Year ended 31 December\n2025 2024\nRMB thousand.'
        fact = 'Cash generated from operations amounted to 1000.'
        item = row('2025年现金为1000', 'f', fact)
        for separator in ('\n[PDF页 13]\n', '\nTABLE B\n'):
            material = {'id': 'f', 'text': '[PDF页 12]\n' + header + '\nFirst table has other facts.' + separator + fact}
            self.assertIsNone(jury.validate_output(json.dumps({'evidence_chain': [item]}), [material], 'finance_valuation', originals=[material]))

    def test_identical_other_table_header_cannot_substitute_unsupplied_header(self):
        header = 'Year ended 31 December\n2025 2024\nRMB thousand.'
        fact = 'Cash generated from operations amounted to 1000.'
        original = {'id': 'f', 'text': '[PDF页 12]\n' + header + '\nOther facts.\n[PDF页 13]\n' + header + '\n' + fact}
        supplied = {'id': 'f', 'text': '[PDF页 12]\n' + header + '\nOther facts.\n[PDF页 13]\n' + fact}
        item = row('2025年现金为1000', 'f', fact)
        self.assertIsNone(jury.validate_output(json.dumps({'evidence_chain': [item]}), [supplied], 'finance_valuation', originals=[original]))
        item['period_quote'] = header
        self.assertIsNone(jury.validate_output(json.dumps({'evidence_chain': [item]}), [supplied], 'finance_valuation', originals=[original]))

    def test_period_header_must_be_a_real_continuous_quote(self):
        header = 'Year ended 31 December 2025 RMB thousand.'
        fact = 'Cash generated from operations amounted to 1000.'
        material = {'id': 'f', 'text': header + '\n' + fact, 'url': 'https://example.test/original'}
        item = row('2025年现金为1000', 'f', fact)
        item['period_quote'] = header
        clean = jury.validate_output(json.dumps({'evidence_chain': [item]}), [material], 'finance_valuation')
        self.assertEqual(clean['evidence_chain'][0]['period_quote'], header)
        item['period_quote'] = 'Year ended 31 December 2024 RMB thousand.'
        self.assertIsNone(jury.validate_output(json.dumps({'evidence_chain': [item]}), [material], 'finance_valuation'))

    def test_bank_and_cloud_profiles_have_business_specific_questions(self):
        self.assertEqual(jury.profile({'basic': {'name': '建设银行'}})[0], '银行')
        industry, questions = jury.profile({'basic': {'code': 'MSFT'}})
        self.assertEqual(industry, '软件与云计算')
        self.assertIn('企业客户留存', questions[0])

    def test_role_packs_are_different_and_exclude_irrelevant_originals(self):
        before = copy.deepcopy(DOCUMENTS)
        packs = {k: jury.select_materials(DOCUMENTS, k) for k in jury.ROLES}
        self.assertEqual([d['id'] for d in packs['product_customer']], ['product'])
        self.assertEqual([d['id'] for d in packs['management_capital']], ['management'])
        self.assertEqual([d['id'] for d in packs['finance_valuation']], ['finance'])
        self.assertNotEqual(packs['product_customer'], packs['competition_chain'])
        self.assertEqual(before, DOCUMENTS)

    def test_challenger_receives_only_real_prior_claims_and_must_target_them(self):
        seen = []
        def answer(system, user, validator):
            payload = json.loads(user); seen.append(payload)
            material = payload['materials'][0]
            item = row(payload['role'] + '的专项判断', material['id'], material['text'][:30])
            if payload['role'] == jury.ROLES['challenger']['label']:
                self.assertEqual(len(payload['prior_claims']), 4)
                item['targets_claim_ids'] = [payload['prior_claims'][0]['claim_id']]
            return {'output': validator(json.dumps({'evidence_chain': [item], 'missing_questions': []}, ensure_ascii=False))}
        with patch.object(jury, 'latest', return_value=REPORT), patch.object(jury.store, 'records', return_value=[]), \
             patch.object(jury.store, 'add_record'), patch('ai_client.structured_chat', side_effect=answer):
            result = jury.run({'basic': {'code': 'TEST'}})
        self.assertEqual(len(seen), 5)
        self.assertEqual(result['jury_meta']['challenge_count'], 1)
        disagreement = result['jury_meta']['unresolved_disagreements'][0]
        self.assertIn(disagreement['claim_id'], [c['claim_id'] for c in seen[-1]['prior_claims']])
        self.assertTrue(all(a['confidence'] is None for a in result['output'].values()))

    def test_no_prior_claims_skips_challenger(self):
        with patch.object(jury, 'latest', return_value=REPORT), patch.object(jury.store, 'records', return_value=[]), \
             patch.object(jury.store, 'add_record'), patch('ai_client.structured_chat', return_value={'output': None, 'reason': 'invalid'}) as ai:
            result = jury.run({'basic': {'code': 'TEST'}})
            self.assertEqual(ai.call_count, 4)
            self.assertIn('没有可质询', result['jury_meta']['stage_status']['challenger']['reason'])

    def test_challenger_rejects_missing_or_invented_target(self):
        materials = jury.select_materials(DOCUMENTS, 'challenger')
        item = row('反方判断', materials[0]['id'], materials[0]['text'][:30])
        for targets in ([], ['nonexistent:claim']):
            item['targets_claim_ids'] = targets
            self.assertIsNone(jury.validate_output(json.dumps({'evidence_chain': [item]}), materials, 'challenger', []))

    def test_cross_role_repetition_is_not_counted_as_independent_evidence(self):
        materials = jury.select_materials(DOCUMENTS, 'product_customer')
        raw = json.dumps({'evidence_chain': [row('同一句研究判断')], 'missing_questions': []}, ensure_ascii=False)
        first = jury.validate_output(raw, materials, 'product_customer')
        duplicate = jury.validate_output(raw, materials, 'competition_chain')
        clean = jury.deduplicate(duplicate, first['evidence_chain'])
        self.assertEqual(clean['evidence_chain'], [])
        self.assertEqual(clean['duplicate_claims'][0]['duplicate_of'], first['evidence_chain'][0]['claim_id'])

    def test_quote_outside_supplied_role_window_and_sourced_counter_without_proof_rejected(self):
        materials = [{**DOCUMENTS[0], 'text': DOCUMENTS[0]['text'][:40]}]
        invalid_quote = row(); invalid_quote['supporting_quote'] = '另一段未向当前角色提供的原始报告正文不能随意引用。'
        self.assertIsNone(jury.validate_output(json.dumps({'evidence_chain': [invalid_quote]}), materials, 'product_customer'))
        invalid_counter = row(); invalid_counter['counterargument_kind'] = 'sourced_observation'
        self.assertIsNone(jury.validate_output(json.dumps({'evidence_chain': [invalid_counter]}), materials, 'product_customer'))

    def test_cache_key_changes_for_prompt_material_prior_and_report_version(self):
        base = jury._fingerprint('TEST', 'product_customer', [DOCUMENTS[0]], [], 'v1')
        self.assertNotEqual(base, jury._fingerprint('TEST', 'management_capital', [DOCUMENTS[0]], [], 'v1'))
        self.assertNotEqual(base, jury._fingerprint('TEST', 'product_customer', [DOCUMENTS[1]], [], 'v1'))
        self.assertNotEqual(base, jury._fingerprint('TEST', 'product_customer', [DOCUMENTS[0]], [{'claim_id': 'new'}], 'v1'))
        self.assertNotEqual(base, jury._fingerprint('TEST', 'product_customer', [DOCUMENTS[0]], [], 'v2'))
        with patch.object(jury, 'PROMPT_VERSION', 'new'):
            self.assertNotEqual(base, jury._fingerprint('TEST', 'product_customer', [DOCUMENTS[0]], [], 'v1'))

    def test_cache_reuse_revalidates_citations_and_does_not_call_model(self):
        saved = []
        def answer(system, user, validator):
            p = json.loads(user); m = p['materials'][0]
            item = row(p['role'] + '的专项判断', m['id'], m['text'][:30])
            if p['role'] == jury.ROLES['challenger']['label']:
                item['targets_claim_ids'] = [p['prior_claims'][0]['claim_id']]
            return {'output': validator(json.dumps({'evidence_chain': [item], 'missing_questions': []}, ensure_ascii=False))}
        with patch.object(jury, 'latest', return_value=REPORT), \
             patch.object(jury.store, 'records', side_effect=lambda kind: list(saved)), \
             patch.object(jury.store, 'add_record', side_effect=lambda kind, payload: saved.append({'payload': payload})), \
             patch('ai_client.structured_chat', side_effect=answer) as ai:
            jury.run({'basic': {'code': 'TEST'}})
            self.assertEqual(ai.call_count, 5)
            reused = jury.run({'basic': {'code': 'TEST'}})
            self.assertEqual(ai.call_count, 5)
            self.assertEqual(reused['jury_meta']['calls'], 0)
            self.assertTrue(reused['jury_meta']['cache_reused'])


if __name__ == '__main__':
    unittest.main()
