import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import public_research as public
from free_research import coverage, chapter_materials
from research_quality import evidence_cards


def extracted(item):
    return {**item, 'content_hash': item['expected_sha256'], 'text': '[PDF页 1]\n原文关于业务竞争风险与需求的有限观点，仅供研究核对。',
            'pages_total': 6, 'pages_parsed': 6, 'pages_unread': [], 'selected_pages': [1]}


class PublicResearchTests(unittest.TestCase):
    def test_company_pipeline_keeps_public_docs_and_access_requirements_when_another_source_fails(self):
        import company_research as company
        doc=extracted(public.POPMART_REPORTS[0])
        result={'documents':[doc],'failures':[],'access_requirements':[dict(public.ACCESS_REQUIREMENTS[0])]}
        with patch.object(company,'news',side_effect=ValueError('offline')), patch.object(company,'filings',return_value={'documents':[]}), patch.object(company,'official',return_value={'documents':[]}), patch('research_dossier.collect_comparisons',return_value={'documents':[]}), patch.object(public,'collect',return_value=result), patch.object(company.web,'info',return_value={'configured':False}):
            collection=company.collect({'code':'09992','name':'泡泡玛特'})
        self.assertEqual(len(collection['documents']),1)
        self.assertTrue(collection['documents'][0]['id'].startswith('D-'))
        self.assertEqual(collection['documents'][0]['provider'],'信达证券')
        self.assertEqual(collection['access_requirements'],result['access_requirements'])
        self.assertTrue(any(f['source']=='新闻线索' for f in collection['failures']))

    def test_other_companies_keep_existing_collection_without_extra_requests(self):
        with patch('upgrade.documents_worker.extract_document') as read:
            for code in ['00700', '601939', 'AAPL', '', '9992.HK']:
                self.assertEqual(public.collect({'code': code}), {'documents': [], 'failures': []})
            read.assert_not_called()

    def test_bounded_routes_preserve_dates_publishers_and_original_stock(self):
        stock = {'code': '09992', 'currency': 'HKD', 'net_income': None}
        original = copy.deepcopy(stock)
        with patch('upgrade.documents_worker.extract_document', side_effect=extracted) as read:
            result = public.collect(stock)
        self.assertEqual(read.call_count, len(public.POPMART_REPORTS))
        self.assertEqual(stock, original)
        self.assertEqual(len({d['provider'] for d in result['documents']}), len(public.POPMART_REPORTS))
        self.assertTrue(all(d['pdf_file_complete'] and d['text_extraction_complete'] for d in result['documents']))
        self.assertEqual(result['failures'], [])
        self.assertTrue(all(d['expected_sha256'] == d['content_hash'] for d in result['documents']))
        self.assertEqual({d['language'] for d in result['documents']}, {'zh', 'en'})

    def test_date_difference_is_retained_not_inferred_from_webpage(self):
        item = public.POPMART_REPORTS[1]
        self.assertEqual(item['published_at'], '2026-05-13')
        self.assertIn('2026-05-14', item['publication_note'])
        self.assertIn('PDF封面', item['publication_note'])

    def test_sector_and_historical_reports_are_not_labelled_latest_company_facts(self):
        self.assertIn('行业研究', public.POPMART_REPORTS[2]['research_scope'])
        self.assertIn('历史', public.POPMART_REPORTS[3]['research_scope'])
        with patch('upgrade.documents_worker.extract_document', side_effect=extracted):
            result = public.collect({'code': '09992'})
        self.assertTrue(all('不替代当前财务数据' in d['kind'] for d in result['documents']))

    def test_one_unavailable_source_does_not_erase_other_full_documents(self):
        def read(item):
            if item['provider'] == '信达证券':
                raise ValueError('网页服务返回状态 403')
            return extracted(item)
        with patch('upgrade.documents_worker.extract_document', side_effect=read):
            result = public.collect({'code': '09992'})
        self.assertEqual(len(result['failures']), 1)
        missing = result['documents'][0]
        self.assertTrue(missing['metadata_only'])
        self.assertFalse(missing['pdf_file_complete'])
        self.assertEqual(missing['text'], '')
        self.assertEqual(sum(d.get('text_extraction_complete', False) for d in result['documents']), len(public.POPMART_REPORTS)-1)
        self.assertEqual(evidence_cards([missing]), [])
        self.assertEqual(chapter_materials([missing], ['SWOT 与 TOWS']), [])

    def test_scanned_pages_never_claim_complete_text_extraction(self):
        def read(item):
            doc = extracted(item)
            doc.update(pages_parsed=5, pages_unread=[{'page': 6, 'status': 'needs_ocr'}])
            return doc
        with patch('upgrade.documents_worker.extract_document', side_effect=read):
            result = public.collect({'code': '09992'})
        self.assertTrue(all(d['pdf_file_complete'] and not d['text_extraction_complete'] for d in result['documents']))
        self.assertTrue(all('OCR' in r['status'] for r in coverage(result)['items']))

    def test_collection_returns_copies_not_mutable_catalog_entries(self):
        before = json.dumps(public.POPMART_REPORTS, sort_keys=True)
        with patch('upgrade.documents_worker.extract_document', side_effect=extracted):
            result = public.collect({'code': '09992'})
        result['documents'][0]['title'] = 'edited'
        result['access_requirements'][0]['status'] = 'edited'
        self.assertEqual(json.dumps(public.POPMART_REPORTS, sort_keys=True), before)
        self.assertNotEqual(public.ACCESS_REQUIREMENTS[0]['status'], 'edited')

    def test_complete_file_and_partial_analysis_are_separate_statuses(self):
        with patch('upgrade.documents_worker.extract_document', side_effect=extracted):
            result = public.collect({'code': '09992'})
        rows = coverage(result)['items']
        self.assertTrue(all('完整PDF已取得' in r['status'] and '按需节选' in r['status'] for r in rows))
        self.assertEqual(rows[0]['pages_total'], 6)
        self.assertEqual(rows[0]['pages_parsed'], 6)
        self.assertIn('网页标注', rows[1]['publication_note'])

    def test_metadata_flags_never_upgrade_summary_or_directory_to_full_text(self):
        rows = coverage({'documents': [{'provider': 'test', 'metadata_only': True, 'text': '只有摘要', 'pdf_file_complete': True}]})['items']
        self.assertNotIn('完整PDF已取得', rows[0]['status'])

    def test_legacy_documents_retain_existing_partial_text_status(self):
        row = coverage({'documents': [{'text': '原有正文', 'content_hash': 'old'}]})['items'][0]
        self.assertEqual(row['status'], '已提取部分正文')

    def test_evidence_cards_keep_institution_date_page_and_verbatim_quote(self):
        doc = {**extracted(public.POPMART_REPORTS[1]), 'id': 'public-test'}
        card = evidence_cards([doc])[0]
        self.assertEqual(card['provider'], doc['provider'])
        self.assertEqual(card['published_at'], '2026-05-13')
        self.assertEqual(card['pdf_page'], 1)
        self.assertIn(card['excerpt'], doc['text'])
        self.assertIn('待核验', card['status'])

    def test_paid_sources_remain_explicitly_unconnected(self):
        with patch('upgrade.documents_worker.extract_document', side_effect=extracted):
            result = public.collect({'code': '09992'})
        self.assertEqual(len(result['access_requirements']), 5)
        self.assertTrue(all(r['source'].startswith('https:') for r in result['access_requirements']))
        self.assertTrue(all('pdf.dfcfw.com' in d['url'] or 'cyberquote.com.hk' in d['url'] or 'dbs.com' in d['url'] for d in result['documents']))

    def test_server_source_cards_fit_the_existing_quote_validator_without_changing_text(self):
        from strategy_research import source_cards
        from research_claims import continuous_quote
        body='依赖供应商构成内部资源约束，成本与存货需要持续核对。'*90
        doc={'id':'long','text':'[PDF页 2]\n'+body,'content_hash':'unit-test-not-an-archive','url':'https://example.com/report.pdf','provider':'QA'}
        cards=source_cards([doc],['W'])
        self.assertTrue(cards)
        for card in cards:
            self.assertLessEqual(len(card['quote']),700)
            self.assertTrue(continuous_quote(card['quote'],[doc]))
            self.assertEqual(card['page'],2)

    def test_long_unpunctuated_table_cannot_create_an_unquotable_1100_character_card(self):
        from strategy_research import source_cards
        from research_claims import continuous_quote
        doc={'id':'table','text':'[PDF页 1]\n'+'inventory dependence supplier cost '*80,'content_hash':'qa-no-archive','url':'https://example.com/table.pdf'}
        cards=source_cards([doc],['W']);self.assertTrue(cards)
        self.assertTrue(all(continuous_quote(c['quote'],[doc]) for c in cards))

    def test_full_reports_get_source_slots_without_losing_every_disclosure_source(self):
        from strategy_research import source_cards
        docs=[{'id':str(i),'title':'QA','text':('[PDF页 1]\n'+f'QA机构{i}的内部依赖、集中度、存货与成本约束需要核对。'*30),'content_hash':'qa-'+str(i),'url':'https://example.com/'+str(i),'pdf_file_complete':i>=5,'provider':str(i)} for i in range(7)]
        cards=source_cards(docs,['W']);ids={c['document_id'] for c in cards}
        self.assertTrue({'5','6'}.issubset(ids))
        self.assertTrue(any(x in ids for x in ['0','1','2','3','4']))
        self.assertLessEqual(len(cards),6)


if __name__ == '__main__':
    unittest.main()
