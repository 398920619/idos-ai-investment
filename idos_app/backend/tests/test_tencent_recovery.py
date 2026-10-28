"""Tencent regressions: source discovery, public DNS safety and dated FCFF input."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import pandas as pd

sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import web_research as web
import official_materials as official
from hk_financials import components
from hk_disclosures import supplement
from financial_derivation import derive
from upgrade.engine import evaluate
from upgrade.data_bridge import DEFAULTS


def frame(values):
    return pd.DataFrame([{'STD_ITEM_NAME':key,'AMOUNT':value} for key,value in values.items()])


class PublicDNSRecoveryTests(unittest.TestCase):
    def setUp(self):web._DNS_CACHE.clear()

    def resolve(self, ips, url='https://www.tencent.com/'):
        rows=[(2,1,6,'',(ip,443)) for ip in ips]
        with patch.object(web.socket,'getaddrinfo',return_value=rows):return web.public_target(url)

    def test_synthetic_domain_resolved_to_public_ip_before_connection(self):
        with patch.object(web,'public_dns_addresses',return_value={'43.174.196.199'}) as dns:
            self.assertEqual(self.resolve(['198.18.0.8'])[1],'43.174.196.199')
            dns.assert_called_once_with('www.tencent.com')

    def test_private_mixed_and_literal_targets_never_use_fallback(self):
        with patch.object(web,'public_dns_addresses') as dns:
            for ips,url in [(['127.0.0.1'],'https://localhost/'),(['10.0.0.1'],'https://a.test/'),
                            (['198.18.0.8'],'https://198.18.0.8/'),(['198.18.0.8'],'https://a.local/'),
                            (['198.18.0.8','10.0.0.1'],'https://www.tencent.com/')]:
                with self.subTest(ips=ips,url=url),self.assertRaises(ValueError):self.resolve(ips,url)
            dns.assert_not_called()

    def connection(self,answers):
        connection=Mock();response=connection.getresponse.return_value;response.status=200
        response.read.return_value=json.dumps({'Status':0,'Answer':[{'type':1,'data':ip} for ip in answers]}).encode()
        return connection

    def test_dns_uses_fixed_public_bootstrap_and_caches_valid_result(self):
        connection=self.connection(['43.174.196.199'])
        with patch.object(web,'PinnedHTTPS',return_value=connection) as constructor:
            self.assertEqual(web.public_dns_addresses('www.tencent.com'),{'43.174.196.199'})
            self.assertEqual(web.public_dns_addresses('www.tencent.com'),{'43.174.196.199'})
            constructor.assert_called_once_with('cloudflare-dns.com','1.1.1.1')
            connection.close.assert_called_once()

    def test_private_dns_answer_is_rejected(self):
        with patch.object(web,'PinnedHTTPS',return_value=self.connection(['43.174.196.199','127.0.0.1'])):
            with self.assertRaises(ValueError):web.public_dns_addresses('www.tencent.com')
        self.assertFalse(web._DNS_CACHE)


class TencentMaterialsTests(unittest.TestCase):
    def test_latest_annual_and_newer_interim_only_with_official_pdf_links(self):
        raw=''.join('<a href="'+url+'">'+label+'</a>' for label,url in [
            ('2025 Annual Report',official.TENCENT_KNOWN_ANNUAL),
            ('2026 Interim Report','https://www.tencent.com/wp-content/uploads/2026/08/E700_IR.pdf'),
            ('2024 Annual Report','https://static.www.tencent.com/uploads/2025/old.pdf'),
            ('2027 Annual Report','https://www.tencent.com.evil.test/report.pdf'),
            ('2028 Annual Report','http://static.www.tencent.com/report.pdf'),
            ('View',official.TENCENT_KNOWN_ANNUAL)])
        items=official.tencent_links(raw)
        self.assertEqual([d['reporting_period'] for d in items],['2025-12-31','2026-06-30'])
        self.assertTrue(all(d['published_at'] is None for d in items))

    def test_index_failure_uses_labelled_dated_official_fallback(self):
        with patch.object(web,'retrieve',side_effect=TimeoutError),patch('upgrade.documents_worker.extract_document',side_effect=lambda item:{**item,'text':'Tencent business financial report'}) as extract:
            result=official.tencent_documents()
        self.assertEqual(extract.call_count,1)
        self.assertIn('不保证最新',result['documents'][0]['discovery_status'])
        self.assertTrue(result['failures'])

    def test_unreadable_pdf_never_becomes_research_evidence(self):
        with patch.object(web,'retrieve',side_effect=TimeoutError),patch('upgrade.documents_worker.extract_document',return_value={'text':'亂碼'*1000}):
            result=official.tencent_documents()
        self.assertFalse(result['documents'])

    def test_no_materials_is_current_pipeline_not_legacy(self):
        from research_claims import _draft
        _,ai=_draft({}, {'documents':[]}, None)
        self.assertEqual(ai['generation_status'],'needs_materials')
        self.assertEqual(ai['pipeline_version'],'evidence/5')


class TencentCashflowTests(unittest.TestCase):
    def stock(self):
        pl=frame({'经营溢利':241562e6,'除税前溢利':277249e6,'税项':47448e6})
        cf=frame({'加:折旧及摊销':66028e6,'营运资金变动前经营溢利':100e9,'经营产生现金':116484e6})
        bs=frame({'短期贷款':42618e6,'长期贷款':208369e6,'应付票据':10542e6,'应付票据(非流动)':126204e6,
                  '融资租赁负债(流动)':5386e6,'融资租赁负债(非流动)':13280e6,'现金及等价物':141041e6,'少数股东权益':86913e6})
        return dict(components(pl,cf,bs),report_date='2025-12-31',net_income=224842e6,
            financial_currency='CNY',valuation_currency='CNY',currency='HKD',code='00700',sector='互联网',
            capex=112875e6,shares=9092644829)

    def test_reconciled_annex_and_split_debt_enable_dcf_without_fx_comparison(self):
        stock=derive(supplement('00700',self.stock()))
        self.assertEqual(stock['net_debt'],265358e6)
        self.assertEqual(stock['right_of_use_additions'],6839e6)
        self.assertAlmostEqual(stock['fcff_estimate'],241562e6*(1-47448/277249)+66028e6-112875e6-6839e6+16484e6)
        valuation=evaluate(stock,DEFAULTS)
        dcf=next(m for m in valuation['models'] if m['model']=='DCF')
        self.assertEqual(dcf['status'],'ok')
        self.assertGreater(dcf['value'],0)
        self.assertFalse(valuation['price_comparable'])

    def test_annex_does_not_leak_to_wrong_period_missing_core_or_conflicts(self):
        for updates in ({'report_date':'2026-12-31'},{'cash':None},{'net_income':1},{'financial_currency':'HKD'}):
            with self.subTest(updates=updates):
                result=supplement('00700',dict(self.stock(),**updates))
                self.assertNotIn('right_of_use_additions',result)

    def test_missing_debt_component_is_not_zero(self):
        bs=frame({'短期贷款':1,'长期贷款':2,'应付票据':3,'现金及等价物':5,'租赁负债(流动)':0,'租赁负债(非流动)':0})
        self.assertNotIn('net_debt',components(None,None,bs))

    def test_current_provider_annex_takes_precedence(self):
        self.assertEqual(supplement('00700',dict(self.stock(),right_of_use_additions=7))['right_of_use_additions'],7)


class TencentStrategyTests(unittest.TestCase):
    def test_opportunity_retrieval_does_not_confuse_subsidiaries_and_subsidies(self):
        from strategy_research import source_cards
        text=('The adoption of IFRS 18 has no impact on financial reporting by subsidiaries. '*8+
              '\n\nEnterprise demand for\ncloud services increased during the reporting period. '*8)
        doc={'id':'D-1','content_hash':'a'*64,'title':'annual','kind':'公司年报原文','text':text}
        with patch('document_library.full_text',return_value=text):cards=source_cards([doc],('O',))
        self.assertTrue(cards)
        self.assertTrue(all('Enterprise demand' in c['quote'] and 'IFRS' not in c['quote'] for c in cards))

    def test_accept_and_reject_ignore_empty_edit_slots_but_revision_does_not(self):
        from strategy_research import _review_validator
        parse=_review_validator([{'candidate_id':'C-1'}])
        for decision in ('accepted','reject'):
            row={'candidate_id':'C-1','decision':decision,'reason':'原文复核结果',
                 'claim':'','swot_type':'','mechanism':'','variable':'','indicator':'','falsifier':'','counterargument':''}
            result=parse(json.dumps({'reviews':[row]}))
            self.assertEqual(result['reviews'],[{'candidate_id':'C-1','decision':decision,'reason':'原文复核结果'}])
            self.assertFalse(result['missing'])
        row.update(decision='revise',claim='修订观点',swot_type='S')
        self.assertIsNone(parse(json.dumps({'reviews':[row]})))

    def test_business_evidence_not_displaced_by_accounting_keyword_density(self):
        from strategy_research import source_cards
        text=('Revenue recognition for product distribution relies on transaction price and performance obligations. '*8+
              '\n\nOur product distribution network serves customers through local channels and supports user engagement. '*8)
        doc={'id':'D-1','content_hash':'a'*64,'title':'annual','kind':'公司年报原文','text':text}
        with patch('document_library.full_text',return_value=text):cards=source_cards([doc],('S',))
        self.assertTrue(cards)
        self.assertTrue(all('Revenue recognition' not in card['quote'] for card in cards))


if __name__=='__main__':unittest.main()
