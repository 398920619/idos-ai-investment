import sys,unittest,json
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import free_research as f

class FreeResearchTests(unittest.TestCase):
    def test_material_endpoint_never_calls_ai_and_rejects_invalid_requests(self):
        from fastapi.testclient import TestClient
        from main import app
        with patch('rolling_forecast.start_scheduler'), TestClient(app) as client, patch('company_research.collect',return_value={'documents':[],'collected_at':'2026-09-30'}) as collect, patch('local_store.add_record',return_value='test'), patch('ai_client.structured_chat') as ai:
            response=client.post('/api/research/free-materials',json={'code':'09992'})
            self.assertEqual(response.status_code,200);self.assertFalse(response.json()['ai_called']);ai.assert_not_called();collect.assert_called_once()
            self.assertEqual(client.post('/api/research/free-materials',json=[]).status_code,400)
            self.assertEqual(client.post('/api/research/free-materials',json={'code':'AAPL'}).status_code,200)
            self.assertEqual(client.post('/api/research/free-materials',json={'code':'../../secret'}).status_code,400)
            ai.assert_not_called()
            self.assertEqual(client.post('/api/research/free-materials',json={'code':'09992'},headers={'Origin':'https://example.com'}).status_code,403)
    def test_directory_excludes_wrong_company_future_and_invalid_pdf(self):
        rows=[{'stockCode':'600089','publishDate':'2025-01-01','infoCode':'AP123','title':'研究'},
            {'stockCode':'601939','publishDate':'2025-01-01','infoCode':'AP124'},
            {'stockCode':'600089','publishDate':'2999-01-01','infoCode':'AP125'},
            {'stockCode':'600089','publishDate':'2025-01-01','infoCode':'../../file'}]
        with patch.object(f.web,'retrieve',return_value=('', '',json.dumps({'data':rows}).encode())):
            found=f.directory('600089')
        self.assertEqual(len(found),1);self.assertIn('H3_AP123_1.pdf',found[0]['报告PDF链接'])
    def test_hk_directory_never_becomes_full_report(self):
        html='<table><tr>'+''.join('<th>'+s+'</th>' for s in ['泡泡玛特','09992','某机构','买入','--','--','--','2025-01-01','查看'])+'</tr></table>'
        with patch.object(f.web,'retrieve',return_value=('https://example.com','',''.join(html).encode('gb18030'))):
            rows=f.directory('09992')
        self.assertEqual(len(rows),1);self.assertEqual(f.select_reports(rows),[])
        self.assertIn('仅评级目录',rows[0]['状态'])
    def test_selection_diversifies_and_preserves_deep_report(self):
        from datetime import date
        rows=[{'机构':org,'日期':day,'报告名称':title,'报告PDF链接':'https://example.com/'+str(i)} for i,(org,day,title) in enumerate([
            ('A','2025-03-01','点评'),('A','2025-02-28','点评'),('B','2025-02-20','点评'),('C','2025-02-10','点评'),('A','2025-01-01','深度报告')])]
        out=f.select_reports(rows, as_of=date(2025, 3, 10))
        self.assertEqual(len(out),4);self.assertEqual(len({d['provider'] for d in out}),3);self.assertIn('深度报告',[d['title'] for d in out])
    def test_material_status_does_not_claim_directory_was_read(self):
        c=f.coverage({'documents':[{'title':'失败PDF','metadata_only':True,'text':'读取失败'}], 'research_directory':[{'报告名称':'另一条','状态':'仅目录'}]})
        self.assertIn('未取得',c['items'][0]['status']);self.assertEqual(c['items'][1]['status'],'仅目录')
    def test_chapter_windows_are_verbatim_and_budgeted(self):
        text=('一般说明。'*4000)+'董事薪酬治理激励的具体原文。'
        docs=f.chapter_materials([{'id':'a','text':text,'content_hash':'hash'},{'metadata_only':True,'text':'不应读取'}],['管理层与公司治理'],budget=5000)
        self.assertEqual(len(docs),1);self.assertIn('董事薪酬',docs[0]['text']);self.assertLessEqual(len(docs[0]['text']),5000)
        for part in docs[0]['text'].split('\n[…节选间隔…]\n'):self.assertIn(part,text)

if __name__=='__main__':unittest.main()
