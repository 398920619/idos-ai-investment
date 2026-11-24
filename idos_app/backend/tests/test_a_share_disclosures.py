import json
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import a_share_disclosures as filings


def row(identifier='AN1', code='601899', title='紫金矿业:2025年年度报告', stamp='2026-03-20'):
    return {'art_code': identifier, 'codes': [{'stock_code': code}], 'title': title, 'notice_date': stamp+' 00:00:00'}


class FilingDiscoveryTests(unittest.TestCase):
    def fetch(self, rows):
        return patch.object(filings.web, 'retrieve', return_value=('url', 'text/plain', json.dumps({'data': {'list': rows}}).encode()))

    def test_selects_latest_full_periods_with_verified_issuer_and_date(self):
        with self.fetch([row(), row('AN2', title='紫金矿业:2026年半年度报告', stamp='2026-08-22'), row('AN3', title='紫金矿业:2025年年度报告（修订版）', stamp='2026-04-02')]) as retrieve:
            result=filings.documents('601899', date(2026,10,28))
        self.assertEqual([x['url'] for x in result], ['https://pdf.dfcfw.com/pdf/H2_AN2_1.pdf','https://pdf.dfcfw.com/pdf/H2_AN3_1.pdf'])
        self.assertEqual(result[0]['issuer_code'],'601899')
        self.assertEqual(result[0]['published_at'],'2026-08-22')
        query=parse_qs(urlsplit(retrieve.call_args.args[0]).query)
        self.assertEqual(query['stock_list'],['601899']);self.assertEqual(query['page_size'],['100'])
        self.assertEqual(retrieve.call_count,1)

    def test_rejects_wrong_company_summaries_future_and_malformed_rows(self):
        rows=[row(code='600519'),row(title='2025年年度报告摘要'),row(title='关于审议2025年年度报告'),
              row(title='关于取消2025年年度报告'),row(title='2025年年度报告英文版'),
              row(stamp='2027-01-01'),row(stamp='2024-01-01'),row(stamp='2026-02-30'),
              row(identifier='../../private'),row(title='2027年年度报告'),{},None]
        with self.fetch(rows):self.assertEqual(filings.documents('601899',date(2026,10,28)),[])

    def test_non_a_share_does_not_fetch(self):
        with patch.object(filings.web,'retrieve') as retrieve:
            self.assertEqual(filings.documents('00700'),[])
            self.assertEqual(filings.documents('../601899'),[])
            retrieve.assert_not_called()

    def test_invalid_payload_is_explicit_failure(self):
        for payload in ({'data':None}, {'data':{}}, []):
            with patch.object(filings.web,'retrieve',return_value=('url','json',json.dumps(payload).encode())):
                with self.assertRaisesRegex(ValueError,'有效列表'):filings.documents('601899')

    def test_worker_reads_a_share_pdf_without_optional_akshare_function(self):
        from upgrade import documents_worker as worker
        import free_research
        document={'title':'年报','url':'https://pdf.dfcfw.com/pdf/H2_AN1_1.pdf','kind':'公司披露'}
        with patch.object(free_research,'directory',return_value=[]), patch.object(filings,'documents',return_value=[document]), patch.object(worker,'extract_document',return_value={**document,'text':'真实正文','content_hash':'verified'}) as extract:
            result=worker.run('601899')
        extract.assert_called_once_with(document)
        self.assertEqual(result['documents'][0]['text'],'真实正文')
        self.assertFalse(any(f['source']=='公司财报目录' for f in result['failures']))

    def test_filing_failure_does_not_discard_other_material(self):
        from upgrade import documents_worker as worker
        import free_research
        with patch.object(free_research,'directory',return_value=[{'报告名称':'研报','报告PDF链接':'https://example.com/report.pdf','日期':'2026-01-01','机构':'研究机构'}]), patch.object(filings,'documents',side_effect=ValueError('上游列表失效')), patch.object(worker,'extract_document',side_effect=lambda item:{**item,'text':'正文'}):
            result=worker.run('601899')
        self.assertEqual(len(result['documents']),1)
        self.assertTrue(any(f['source']=='公司财报目录' and '上游列表失效' in f['reason'] for f in result['failures']))

if __name__=='__main__':unittest.main()
