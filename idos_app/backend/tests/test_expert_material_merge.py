"""Supplemental original evidence joins the frozen report without rewriting it."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import document_library
import industry_jury as jury
import local_store


def document(identifier, text, **extra):
    return {'id':identifier,'user_research':True,'text':text*30,'kind':'公司原始披露',
            'url':'https://example.test/'+str(identifier),'published_at':'2026-02-01',**extra}


class ExpertMaterialMergeTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        for module,name,value in [(local_store,'DB',Path(temporary.name)/'research.db'),
                                  (document_library,'ROOT',Path(temporary.name)/'documents')]:
            mocked=patch.object(module,name,value);mocked.start();self.addCleanup(mocked.stop)
        self.original=document('D-shared','产品质量与客户复购需要从实际购买行为、品牌投入以及消费记录逐项核对。')
        self.report={'company':{'code':'TEST'},'version':'frozen-report','collection':{'documents':[self.original]},
                     'snapshot':{'price':100},'created_at':'2026-02-01'}
        self.before=copy.deepcopy(self.report)
        mocked=patch.object(jury,'latest',return_value=self.report);mocked.start();self.addCleanup(mocked.stop)

    def archive(self,documents,code='TEST'):
        return local_store.add_record('free_materials',{'code':code,'collection':{'documents':documents,'collected_at':'2026-10-22'}})

    def context(self):
        return jury._saved_context({'basic':{'code':'TEST'}})

    def test_merge_deduplicates_content_and_keeps_both_sources_when_ids_collide(self):
        duplicate={**self.original,'id':'another-id','url':'https://example.test/copy','text':'\n'+self.original['text']+'\n'}
        supplement=document('D-shared','产品设计和客户投诉披露了新的质量问题，需要与原有购买记录分别核对。')
        self.archive([document('old','只应采用最新有效档案中的补充材料，旧档案不混入当前来源集合。')])
        archive_id=self.archive([duplicate,supplement,document('index','目录线索不足以作为真实研究依据。',metadata_only=True)])
        self.archive([document('other','客户购买行为与产品需求来自另一家公司，不能混入。')],code='OTHER')
        _,report,documents=self.context()
        self.assertEqual(len(documents),2)
        self.assertEqual(documents[0]['id'],'D-shared')
        self.assertNotEqual(documents[1]['id'],'D-shared')
        self.assertEqual(documents[1]['text'],supplement['text'])
        context=report['_expert_material_context']
        self.assertEqual(context['materials_record_id'],archive_id)
        self.assertEqual(context['materials_added_count'],1)
        self.assertEqual(context['report_document_count'],1)
        self.assertEqual(context['material_document_count'],2)
        self.assertEqual(context['material_sources'][1]['original_id'],'D-shared')
        self.assertEqual(self.report,self.before)
        self.assertEqual(report['collection'],self.before['collection'])
        self.assertEqual(report['snapshot'],self.before['snapshot'])
        self.assertEqual(self.context()[2],documents)

    def test_invalid_and_duplicate_source_ids_cannot_shadow_original_evidence(self):
        self.archive([document(['invalid'],'客户对新增产品的质量反映需要与原始披露逐项核对，不能代替已证实结论。'),
                      document('D-shared','客户提出不同的产品质量观察，需要按期间核对。')])
        _,_,documents=self.context()
        ids=[d['id'] for d in documents]
        self.assertEqual(len(set(ids)),3)
        self.assertTrue(all(isinstance(value,str) for value in ids))
        materials=jury.select_materials(documents,'product_customer')
        selected=next(d for d in materials if d['id']!=self.original['id'])
        raw={'evidence_chain':[self.claim(selected)]}
        output=jury.validate_output(json.dumps(raw,ensure_ascii=False),materials,'product_customer',originals=documents)
        self.assertEqual(output['evidence_chain'][0]['source'],selected['url'])
        self.assertEqual(output['evidence_chain'][0]['evidence_id'],selected['id'])
        raw['evidence_chain'][0]['evidence_id']=self.original['id']
        self.assertIsNone(jury.validate_output(json.dumps(raw,ensure_ascii=False),materials,'product_customer',originals=documents))

    @staticmethod
    def claim(material):
        return {'claim':'原始材料提供了待进一步核对的经营观察','claim_type':'inference','evidence_id':material['id'],
                'supporting_quote':material['text'][:30],'mechanism':'传导条件需核对','variable':'持续性',
                'counterargument':'存在不同解释','counterargument_kind':'hypothesis','falsifier':'后续观察不支持',
                'indicator':'下一期间原始披露','targets_claim_ids':[]}

    def test_changed_material_corpus_invalidates_cached_stage_even_when_selected_windows_match(self):
        calls=[]
        def answer(system,user,validator):
            payload=json.loads(user);calls.append(payload)
            return {'output':validator(json.dumps({'evidence_chain':[self.claim(payload['materials'][0])]},ensure_ascii=False)),
                    'provider':'fixture','requests':1}
        with patch('ai_client.structured_chat',side_effect=answer):
            first=jury.run_framework('buffett',{'basic':{'code':'TEST'}},'fixture policy')
            cached=jury.run_framework('buffett',{'basic':{'code':'TEST'}},'fixture policy')
            self.assertTrue(cached['cache_reused']);self.assertEqual(len(calls),1)
            self.archive([document('risk-only','监管风险与外部不确定条件需要复查，行业限制可能带来替代风险。')])
            updated=jury.run_framework('buffett',{'basic':{'code':'TEST'}},'fixture policy')
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0]['materials'],calls[1]['materials'])
        self.assertNotEqual(first['fingerprint'],updated['fingerprint'])
        self.assertNotEqual(first['materials_fingerprint'],updated['materials_fingerprint'])
        self.assertFalse(updated['cache_reused'])
        self.assertEqual(self.report,self.before)

    def test_duplicate_only_archive_does_not_invalidate_material_fingerprint(self):
        _,before,_=self.context()
        self.archive([{**self.original,'id':'duplicate','url':'https://example.test/copy'}])
        _,after,documents=self.context()
        self.assertEqual(len(documents),1)
        self.assertEqual(before['_expert_material_context']['materials_fingerprint'],after['_expert_material_context']['materials_fingerprint'])
        self.assertEqual(after['_expert_material_context']['materials_added_count'],0)
        self.assertIsNone(after['_expert_material_context']['materials_record_id'])

    def test_news_or_metadata_archive_never_displaces_valid_original_supplement(self):
        added=document('new','客户复购的新增原始披露应当加入资料集合并维持自身期间。')
        archive_id=self.archive([added])
        self.archive([document('news','产品新闻并不是公司原始披露。',kind='新闻正文'),
                      document('index','资料目录仍缺少正文，不构成实质材料。',metadata_only=True)])
        _,report,documents=self.context()
        self.assertEqual([d['id'] for d in documents],['D-shared','new'])
        self.assertEqual(report['_expert_material_context']['materials_record_id'],archive_id)


if __name__=='__main__':unittest.main()
