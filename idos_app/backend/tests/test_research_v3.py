import sys,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import local_store,company_evidence,macro_report,dynamic_economy
from research_report import build
from sample_data import get_sample
from upgrade.data_bridge import supplement

class ResearchV3Tests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        p=patch.object(local_store,'DB',Path(folder.name)/'test.sqlite');p.start();self.addCleanup(p.stop)
    def test_company_retrieval_is_company_scoped_and_retains_source(self):
        for code,name in [('09992','泡泡玛特'),('601939','建设银行')]:
            local_store.add_record('report',{'company':{'code':code,'name':name},'created_at':'2026-01-01','collection':{'documents':[{'id':code,'title':name+'年报','text':name+' 海外销售收入人民币100元，销量件数没有提供。','url':'https://example.com/'+code,'published_at':'2025-04-01'}]}})
        r=company_evidence.search_company('泡泡玛特','海外销量如何')
        self.assertEqual(r['status'],'retrieved');self.assertEqual(r['items'][0]['source_id'],'09992')
        self.assertIn('不是销售件数',r['note'])
    def test_swot_tows_gaps_visible_and_audit_separate(self):
        stock=supplement(get_sample('600519'))
        report=build({'stock':stock,'assumptions':stock['default_assumptions'],'evidence':[{'section':'SWOT 与 TOWS','claim':'测试优势','source':'fixture','swot_type':'S'}]})
        self.assertEqual(report['strategy_coverage']['T']['count'],0)
        self.assertIn('### T · 外部威胁',report['strategy_markdown'])
        for x in ['SO','ST','WO','WT']:self.assertIn('### '+x,report['strategy_markdown'])
        self.assertIn('audit_markdown',report)
    def test_structured_quadrants_and_strategy_links_survive_assembly(self):
        import company_research as cr,ai_client
        stock=supplement(get_sample('600519'));pack={'id':'a'*64,'stock':stock,'identity':{'code':stock['code']},'evidence':[]}
        doc={'id':'D-test','text':'原文明确描述公司经营条件以及可能面临的市场风险。'*30,'url':'https://example.com/report','title':'测试','published_at':'2025-01-01','content_hash':'b'*64}
        calls=[]
        def ai(system,user,validator,**kwargs):
            from test_strategy_repair import model_answer
            if not any(k in json.loads(user) for k in ('source_cards','candidates','allowed_pairs','final_items')):return {'output':[]}
            calls.append('strategy')
            return model_answer(system,user,validator,**kwargs)
        with patch.object(cr,'get',return_value=pack),patch.object(cr,'collect',return_value={'documents':[doc],'failures':[],'note':'fixture'}),patch.object(ai_client,'structured_chat',side_effect=ai):
            r=cr.company_report({'pack_id':pack['id'],'use_ai':True})
        self.assertEqual(len(calls),5)
        self.assertTrue(all(v['count']>=1 for v in r['strategy_coverage'].values()))
        self.assertIn('S1 × O1',r['strategy_markdown'])
        self.assertIn('本次资料采集',r['audit_markdown'])

    def test_cycle_uses_direction_instead_of_above_average(self):
        from datetime import date
        today=date.today()
        months=[]
        y,m=today.year,today.month
        for _ in range(6):
            m-=1
            if m==0:m=12;y-=1
            months.append(f'{y}-{m:02d}')
        months.reverse()
        q=(today.month-1)//3+1;qy=today.year;quarters=[]
        for _ in range(6):
            q-=1
            if q==0:q=4;qy-=1
            quarters.append(f'{qy}Q{q}')
        quarters.reverse()
        snap={'usa':{'gdp':5,'gdp_hist':[10,9,8,7,6,5],'gdp_periods':quarters,'cpi_yoy':3,'cpi_hist':[1,1,1,2,2,3],'cpi_periods':months}}
        r=dynamic_economy.clock_position(snap,'US')
        self.assertLess(r['growth_change_pp'],0);self.assertGreater(r['inflation_change_pp'],0)
        self.assertEqual(r['phase_label'],'增长下行／通胀上行')
    def test_macro_report_persists_partial_and_does_not_invent(self):
        r=macro_report.build({'snapshot':{'美国':{'GDP':None}},'field_provenance':{'usa.gdp':{'status':'unavailable'}}})
        self.assertEqual(r['status'],'partial');self.assertIn('本次未取得',r['markdown'])
        self.assertEqual(local_store.records('macro_report')[0]['payload']['markdown'],r['markdown'])
    def test_macro_clock_accepts_display_and_code_regions(self):
        for region in ('美国','US'):
            r=macro_report.build({'snapshot':{'美国':{'GDP':1}},'clock':[{'region':region,'phase':'测试象限','logic':'测试依据'}]})
            self.assertIn('测试象限',r['markdown'])
    def test_history_requires_exact_official_file_and_never_returns_performance(self):
        import historical_research as h
        with patch.object(h,'verified_document',return_value=False):
            r=h.reconstruct('09992')
        self.assertFalse(r['operating_history']);self.assertEqual(len(r['skipped_years']),8)
        self.assertNotIn('metrics',r);self.assertIsNone(h.reconstruct('601939'))

if __name__=='__main__':unittest.main()
