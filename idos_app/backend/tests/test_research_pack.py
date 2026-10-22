import sys,tempfile,unittest,copy
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import data_provider as dp,local_store as store,research_pack as packs,main
from fastapi.testclient import TestClient
from upgrade.engine import evaluate,route
from upgrade.data_bridge import sample_stock

class ResearchPackTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=patch.object(store,'DB',Path(self.tmp.name)/'research.sqlite3');self.db.start();self.client=TestClient(main.app)
    def tearDown(self):self.db.stop();self.tmp.cleanup()
    def test_canonical_exchange_suffixes(self):
        for raw,expected in [('600519.SH',('600519','A')),('300750.SZ',('300750','A')),('0700.HK',('00700','HK')),('9988.HK',('09988','HK')),('AAPL',('AAPL','US'))]:self.assertEqual(dp.normalize_code(raw),expected)
    def test_financials_survive_quote_failure(self):
        with patch.object(dp,'fetch_quote',return_value=None),patch.object(dp,'fetch_a_fundamentals',return_value={'revenue':123,'shares':100,'net_income':4}):
            s=dp.get_stock_data('600519.SH',force_mode='live')
        self.assertEqual(s['revenue'],123);self.assertIsNone(s['price']);self.assertEqual(s['data_source'],'live')
    def test_immutable_snapshot_and_company_guard(self):
        s=sample_stock('601939');p=packs.build(s);s['ordinary_bvps']=999
        self.assertEqual(packs.get(p['id'])['stock']['ordinary_bvps'],13.24)
        r=self.client.post('/api/stock/analyze',data={'code':'AAPL','research_pack_id':p['id'],'mode':'quick'})
        self.assertEqual(r.status_code,400)
        with patch.object(dp,'get_stock_data',side_effect=AssertionError('must reuse pack')):
            r=self.client.post('/api/stock/analyze',data={'code':'601939','research_pack_id':p['id'],'mode':'quick'})
        self.assertEqual(r.status_code,200,r.text)
    def test_real_scan_records_failures_without_sample_fallback(self):
        with patch('upgrade.data_bridge.load_stock',side_effect=ValueError('source offline')) as load:
            r=packs.scan(['600519.SH','600519'])
        self.assertEqual(r['requested'],1);self.assertEqual(r['success'],0);self.assertEqual(r['items'][0]['status'],'failed');self.assertEqual(load.call_args.args,('600519','live'))
    def test_unknown_currency_blocks_values(self):
        s={'code':'00700','sector':'软件','currency':'HKD','valuation_currency':'UNKNOWN','shares':100,'net_income':20,'revenue':100,'fcf':10,'net_debt':0}
        result=evaluate(s,{'peer_pe':20,'peer_ps':3})
        self.assertFalse(any(m['status']=='ok' for m in result['models']))
        self.assertEqual(s['net_income'],20)
        self.assertNotIn('EV/门店',route({'code':'09988','sector':'零售','net_income':10},{})[1])
    def test_report_collection_does_not_overwrite_snapshot(self):
        from company_research import company_report
        p=packs.build(sample_stock('601939'))
        with patch('company_research.collect',return_value={'documents':[],'failures':[{'source':'test','reason':'offline'}],'note':'test'}),patch('ai_client.structured_chat',side_effect=AssertionError('no evidence no model')):
            r=company_report({'pack_id':p['id'],'use_ai':True})
        self.assertEqual(r['research_pack_id'],p['id']);self.assertEqual(r['ai']['generation_status'],'needs_materials');self.assertTrue(any(s['title']=='管理层与公司治理' for s in r['sections']))
    def test_cross_origin_scan_rejected(self):
        self.assertEqual(self.client.post('/api/research/scan',json={'codes':['AAPL']},headers={'origin':'https://evil.example'}).status_code,403)

    def test_us_missing_debt_is_not_zero_and_eps_is_not_current_shares(self):
        main_rows=[{'REPORT_TYPE':'2025/FY','REPORT_DATE':'2025-09-27','PARENT_HOLDER_NETPROFIT':100,'BASIC_EPS':2,'ROE_AVG':20}]
        bs=[{'STD_ITEM_CODE':'004001001','AMOUNT':50},{'STD_ITEM_CODE':'004007007','AMOUNT':10},{'STD_ITEM_CODE':'004009005','AMOUNT':100}]
        with patch.object(dp,'_fetch_us_secucode',return_value={'secucode':'AAPL.O'}),patch.object(dp,'_dc_get',side_effect=[main_rows,[],bs,[]]),patch('raw_evidence.capture',return_value=[]):
            result=dp.fetch_us_financials('AAPL')
        self.assertIsNone(result['net_debt']);self.assertIsNone(result['shares']);self.assertIsNone(result['equity'])

    def test_ai_rejects_invented_reference_without_losing_valid_claim(self):
        import json
        from company_research import company_report
        p=packs.build(sample_stock('601939'))
        document={'id':'D-known','title':'source','text':'资料记载经营投入与资本配置情况'*40,'content_hash':'fixture','url':'https://example.com/filing'}
        def fake(system,user,validator,**kwargs):
            if '管理层与公司治理' not in json.loads(user).get('allowed_sections',[]):return {'output':[]}
            claims=[{'section':'管理层与公司治理','claim':'材料提示核验资本配置','evidence_ids':['D-known'],'supporting_quote':'资料记载经营投入与资本配置情况'},{'section':'管理层与公司治理','claim':'无来源断言','evidence_ids':['D-invented']}]
            return {'output':validator(json.dumps({'claims':claims})),'provider':'test'}
        with patch('company_research.collect',return_value={'documents':[document],'failures':[],'note':'test'}),patch('ai_client.structured_chat',side_effect=fake):
            r=company_report({'pack_id':p['id'],'use_ai':True})
        self.assertIn('材料提示核验资本配置',r['markdown']);self.assertNotIn('无来源断言',r['markdown']);self.assertEqual(len(r['ai']['validation_exclusions']),1)

if __name__=='__main__':unittest.main()
