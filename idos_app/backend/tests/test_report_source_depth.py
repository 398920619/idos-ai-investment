import copy
import hashlib
import io
import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import document_library
import local_store
import report_enrichment as depth
import research_channels
from upgrade import documents_worker
from report_reader import frozen_view, frozen_markdown


class DepthTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.patches = [patch.object(local_store, 'DB', self.root / 'store.sqlite3'),
                        patch.object(document_library, 'ROOT', self.root),
                        patch.object(documents_worker, 'CACHE_ROOT', self.root),
                        patch('discovery_api.local_origins', return_value=['http://127.0.0.1:8012'])]
        for p in self.patches: p.start()
        from reportlab.pdfgen.canvas import Canvas
        buffer = io.BytesIO(); canvas = Canvas(buffer)
        self.quote = 'Revenue for FY2025 is reported separately from any future forecast.'
        canvas.drawString(40, 740, self.quote); canvas.showPage()
        canvas.drawString(40, 740, 'A separate page has a different cost reporting scope.'); canvas.save()
        data = buffer.getvalue(); self.digest = hashlib.sha256(data).hexdigest()
        (self.root / (self.digest + '.pdf')).write_bytes(data)
        document_library.archive(documents_worker.open_reader(data), self.digest)
        self.document = {'id':'original', 'title':'Original disclosure', 'provider':'Issuer', 'published_at':'2026-04-21',
                         'url':'https://example.com/annual.pdf', 'content_hash':self.digest, 'pages_total':2, 'pages_parsed':2}
        from research_report import SECTIONS
        self.report = {'company':{'code':'09992', 'name':'Test only', 'report_date':'2025-12-31', 'as_of':'2026/10/30 14:00:43'},
                       'version':'base', 'created_at':'2026-10-30', 'sections':[{'title':s, 'evidence':[], 'questions':[]} for s in SECTIONS],
                       'snapshot':{'stock':{'financial_currency':'CNY'}, 'assumptions':{'unchanged':True}},
                       'valuation':{'models':[], 'currency':'HKD'}, 'collection':{'documents':[self.document], 'failures':[]},
                       'ai':{}, 'audit_markdown':'UNCHANGED ORIGINAL AUDIT'}
        self.configuration = {'company_code':'09992', 'financial_period':'2025-12-31', 'financial_currency':'CNY', 'verified_at':'2026-11-01',
            'sources':{self.digest:self.document}, 'items':[{'key':'sample', 'section':'一页研究结论', 'claim':'有来源的观察', 'document_hash':self.digest,
            'page':1, 'quote':self.quote, 'kind':'disclosure', 'observation_period':'FY2025 actual',
            'mechanism':'有限解释', 'alternative':'待验证解释', 'watch':'同口径观察', 'falsifier':'条件改变时重核'}]}
        self.catalog_patch = patch.object(depth, 'catalog', return_value=self.configuration); self.catalog_patch.start()

    def tearDown(self):
        self.catalog_patch.stop()
        for p in reversed(self.patches): p.stop()
        self.directory.cleanup()

    def test_versioned_enrichment_preserves_financials_original_and_page_provenance(self):
        self.configuration['items'][0]['measurement_scope'] = 'Test unit scope; no conversion'
        before = copy.deepcopy(self.report)
        result = depth.enrich(self.report)
        self.assertEqual(self.report, before)
        self.assertEqual(result['snapshot'], before['snapshot']); self.assertEqual(result['valuation'], before['valuation'])
        view = frozen_view(result); item = view['chapters'][0]['items'][0]
        self.assertEqual(item['source_details'][0]['pages'], [1])
        self.assertEqual(item['source_details'][0]['observation_period'], 'FY2025 actual')
        self.assertEqual(item['source_details'][0]['measurement_scope'], 'Test unit scope; no conversion')
        self.assertIn('Test unit scope; no conversion', frozen_markdown(view))
        self.assertIn('Issuer', frozen_markdown(view)); self.assertIn(self.digest, frozen_markdown(view))
        self.assertFalse(result['source_enrichment']['ai_called'])

    def test_retry_and_concurrent_requests_create_one_record_and_audit(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            outputs = list(pool.map(lambda _: depth.enrich(self.report), range(3)))
        self.assertEqual(len({r['version'] for r in outputs}), 1)
        self.assertEqual(len(local_store.records('report_candidate')), 1)
        with local_store.connection() as connection:
            self.assertEqual(connection.execute('SELECT count(*) FROM audit').fetchone()[0], 1)
        self.assertEqual(depth.enrich(outputs[0])['created_at'], outputs[0]['created_at'])

    def test_changed_catalogue_replaces_its_rows_only_in_a_new_version(self):
        old = depth.enrich(self.report); before = copy.deepcopy(old)
        self.configuration['items'][0]['claim'] = '新版目录对应的原文观察'
        new = depth.enrich(old)
        self.assertNotEqual(new['version'], old['version']); self.assertEqual(old, before)
        rows = [e for s in new['sections'] for e in s['evidence'] if e.get('curated_observation_id')]
        self.assertEqual([row['claim'] for row in rows], ['新版目录对应的原文观察'])
        self.assertEqual(new['source_enrichment']['base_version'], 'base')

    def test_wrong_company_period_or_currency_never_receives_the_pack(self):
        for field,value in [('code','00700'), ('report_date','2026-06-30')]:
            report = copy.deepcopy(self.report); report['company'][field] = value
            with self.assertRaises(ValueError): depth.enrich(report)
        report = copy.deepcopy(self.report); report['snapshot']['stock']['financial_currency'] = 'HKD'
        with self.assertRaises(ValueError): depth.enrich(report)
        self.assertEqual(local_store.records('report_candidate'), [])

    def test_known_original_can_be_added_to_new_version_only(self):
        self.report['collection']['documents'] = []
        self.configuration['sources'][self.digest] = {**self.document, 'acquire': True}
        with patch.object(documents_worker, 'extract_document', return_value=copy.deepcopy(self.document)) as extract:
            result = depth.enrich(self.report)
        extract.assert_called_once()
        self.assertEqual(self.report['collection']['documents'], [])
        self.assertEqual(result['snapshot'], self.report['snapshot'])
        self.assertEqual(result['source_enrichment']['observations'], 1)
        self.assertTrue(result['collection']['documents'][0]['pdf_file_complete'])

    def test_future_original_is_never_fetched_or_backfilled(self):
        self.report['collection']['documents'] = []
        self.configuration['sources'][self.digest] = {**self.document, 'acquire': True, 'published_at': '2026-11-01'}
        with patch.object(documents_worker, 'extract_document') as extract:
            with self.assertRaises(ValueError): depth.enrich(self.report)
        extract.assert_not_called()
        self.assertEqual(local_store.records('report_candidate'), [])

    def test_failed_acquisition_is_not_labelled_complete(self):
        self.report['collection']['documents'] = []
        self.configuration['sources'][self.digest] = {**self.document, 'acquire': True}
        with patch.object(documents_worker, 'extract_document', return_value={'metadata_only': True, 'error': 'network failed'}):
            with self.assertRaises(ValueError): depth.enrich(self.report)
        self.assertEqual(local_store.records('report_candidate'), [])

    def test_curated_numeric_headlines_match_their_source_windows(self):
        import re
        from decimal import Decimal, ROUND_HALF_UP
        configuration = json.loads(depth.CATALOG.read_text())
        rows = {item['key']: item for item in configuration['items']}
        for row in rows.values():
            quoted = set(re.findall(r'(?<![0-9.])\d+(?:\.\d+)?%', row['quote']))
            for value in re.findall(r'(?<![0-9.])\d+(?:\.\d+)?%', row['claim']):
                self.assertIn(value, quoted, row['key'])
        for key, raw, display in [('growth-profit','37120052','371.20'),
                ('growth-profit','16890474','168.90'), ('channels','11421362','114.21'),
                ('channels','8522321','85.22'), ('cash-tax-investment','10865152','108.65'),
                ('cash-tax-investment','4077256','40.77')]:
            self.assertIn(raw, ''.join(rows[key]['quote'].split()).replace(',', ''))
            self.assertEqual(str((Decimal(raw)/100000).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)), display)
            self.assertIn(display+'亿元', rows[key]['claim'])

    def test_missing_or_tampered_pdf_is_not_used(self):
        path = self.root / (self.digest + '.pdf'); path.write_bytes(b'changed')
        rows, gaps = depth.observations(self.report)
        self.assertEqual(rows, []); self.assertIn('指纹', gaps[0]['reason'])
        path.unlink()
        with self.assertRaises(ValueError): depth.enrich(self.report)

    def test_quote_on_wrong_page_and_missing_source_are_excluded(self):
        self.configuration['items'][0]['page'] = 2
        self.assertEqual(depth.observations(self.report)[0], [])
        self.report['collection']['documents'] = []
        self.assertIn('未保存', depth.observations(self.report)[1][0]['reason'])

    def test_date_identity_and_historical_cutoff_are_required(self):
        self.report['company']['as_of'] = '2026-01-01'
        self.assertIn('晚于', depth.observations(self.report)[1][0]['reason'])
        self.report['company']['as_of'] = '2026-10-30'; self.document['provider'] = 'Spoofed'
        self.configuration['sources'][self.digest] = {**self.document, 'provider':'Issuer'}
        self.assertIn('不一致', depth.observations(self.report)[1][0]['reason'])

    def test_secondary_quote_must_also_match_its_own_page(self):
        self.configuration['items'][0]['additional_quotes'] = [{'page':2, 'quote':self.quote}]
        self.assertEqual(depth.observations(self.report)[0], [])

    def test_reader_retains_all_arguments_and_does_not_mutate_old_version(self):
        section = next(s for s in self.report['sections'] if s['title'] == '一页研究结论')
        section['evidence'] = [{'claim':'fact-'+str(i), 'kind':'研究', 'source':'https://example.com'} for i in range(9)]
        before = copy.deepcopy(self.report); view = frozen_view(self.report)
        self.assertEqual(len(view['chapters'][0]['items']), 9); self.assertEqual(self.report, before)
        self.assertIn('fact-8', frozen_markdown(view))

    def test_api_requires_explicit_version_and_local_origin(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import report_center
        app = FastAPI(); app.include_router(report_center.router)
        with TestClient(app, base_url='http://127.0.0.1:8012') as client:
            headers = {'origin':'http://127.0.0.1:8012'}
            for endpoint in ('source-depth', 'source-check'):
                path = '/api/report-center/' + endpoint
                self.assertEqual(client.post(path, json={'code':'09992'}, headers=headers).status_code, 400)
                self.assertEqual(client.post(path, content='{bad', headers=headers).status_code, 400)
                self.assertEqual(client.post(path, content='x'*4097, headers=headers).status_code, 413)
                self.assertEqual(client.post(path, json={'code':'09992','version':'base'}, headers={'origin':'https://unrelated.example'}).status_code, 403)

    def test_api_selection_is_company_bound_and_does_not_fall_back_to_latest(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import report_center
        local_store.add_record('report', self.report)
        app = FastAPI(); app.include_router(report_center.router)
        with TestClient(app, base_url='http://127.0.0.1:8012') as client:
            headers = {'origin':'http://127.0.0.1:8012'}
            wrong = client.post('/api/report-center/source-depth', json={'code':'00700','version':'base'}, headers=headers)
            self.assertEqual(wrong.status_code, 404)
            good = client.post('/api/report-center/source-depth', json={'code':'09992','version':'base'}, headers=headers)
            self.assertEqual(good.status_code, 200); self.assertFalse(good.json()['ai_called'])
            self.assertEqual(good.json()['report']['source_enrichment']['base_version'], 'base')


class ChannelTests(unittest.TestCase):
    def probe(self, raw=b'%PDF-original', archive=None):
        item = {'url':'https://example.com/report.pdf', 'provider':'Issuer', 'title':'Original',
                'expected_sha256':hashlib.sha256(b'%PDF-original').hexdigest()}
        with patch('public_research.POPMART_REPORTS', (item,)), patch('document_library.load', return_value=archive), patch('web_research.retrieve', return_value=(item['url'],'application/pdf',raw)):
            return research_channels.check('09992')['items'][0]

    def test_verified_file_not_labeled_latest_or_independently_proven(self):
        item = self.probe(archive={'pages_total':4})
        self.assertEqual(item['status'],'verified_file'); self.assertEqual(item['cached_pages'],4)
        self.assertFalse(item['independent_evidence']); self.assertIn('不代表',item['reason'])

    def test_changed_pdf_and_html_never_inherit_verified_metadata(self):
        self.assertEqual(self.probe(b'%PDF-replaced')['status'],'changed')
        self.assertEqual(self.probe(b'<html>access denied</html>')['status'],'not_pdf')

    def test_network_failure_and_cache_failure_are_explicit(self):
        with patch('document_library.load', side_effect=ValueError('corrupt')), patch('web_research.retrieve', side_effect=TimeoutError()):
            items = research_channels.check('09992')['items']
        self.assertTrue(all(item['status']=='unavailable' and item['cached_pages'] is None for item in items))

    def test_other_company_is_not_checked_against_popmart_catalog(self):
        with patch('web_research.retrieve') as network:
            result = research_channels.check('00700')
            network.assert_not_called(); self.assertEqual(result['items'], [])


if __name__ == '__main__': unittest.main()
