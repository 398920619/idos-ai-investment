"""Upload and display metadata fixes; fixed fixtures, no network or market fabrication."""
import copy
import datetime
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from fastapi import HTTPException
from fastapi.testclient import TestClient
from docx import Document
import main,industry,data_hub,local_store,hk_fx
from unified_valuation import simulate


def upload(data,name='QA.docx'):
 return SimpleNamespace(file=io.BytesIO(data),filename=name)
def word(paragraph=None,table=False):
 d=Document()
 if paragraph:d.add_paragraph(paragraph)
 if table:
  row=d.add_table(rows=1,cols=2).rows[0];row.cells[0].text='QA纯表格测试';row.cells[1].text='非真实财务数据'
 b=io.BytesIO();d.save(b);return b.getvalue()

class WordInputTests(unittest.TestCase):
 def test_corrupt_and_empty_word_are_explicit_errors(self):
  for data,reason in [(b'not-a-zip','Word附件正文读取失败'),(word(),'Word附件没有可提取正文')]:
   with self.subTest(reason=reason),self.assertRaises(HTTPException)as error:main._read_upload_text(upload(data))
   self.assertEqual(error.exception.status_code,400);self.assertIn(reason,error.exception.detail)
 def test_valid_paragraph_and_table_only_documents_keep_text(self):
  self.assertEqual(main._read_upload_text(upload(word('QA唯一正文'))),'QA唯一正文')
  self.assertIn('QA纯表格测试\t非真实财务数据',main._read_upload_text(upload(word(table=True),'QA.DOCX')))
 def test_text_and_bad_pdf_keep_existing_handling(self):
  self.assertEqual(main._read_upload_text(upload('QA笔记'.encode(),'QA.txt')),'QA笔记')
  with self.assertRaises(HTTPException):main._read_upload_text(upload(b'invalid','QA.pdf'))
 def test_bad_word_blocks_both_modes_before_provider_or_ai(self):
  client=TestClient(main.app)
  with patch.object(main.data_provider,'get_stock_data')as provider:
   for mode in ['quick','full']:
    r=client.post('/api/stock/analyze',data={'code':'00700','mode':mode},files={'file':('QA.docx',b'bad zip','application/vnd.openxmlformats-officedocument.wordprocessingml.document')})
    self.assertEqual(r.status_code,400,r.text);self.assertIn('Word附件正文读取失败',r.json()['detail'])
   provider.assert_not_called()
 def test_valid_word_is_parsed_once_and_passed_to_research_once(self):
  from sample_data import get_sample
  with tempfile.TemporaryDirectory()as tmp,patch.object(local_store,'DB',Path(tmp)/'records.sqlite3'),patch.object(main.data_provider,'get_stock_data',return_value=get_sample('600519')),patch('company_research.company_report',return_value={'markdown':'QA'})as report,patch.object(main.ll,'build_learning_context',return_value={}),patch.object(main,'_read_upload_text',wraps=main._read_upload_text)as reader:
   r=TestClient(main.app).post('/api/stock/analyze',data={'code':'600519','include_prefailure':'false'},files={'file':('QA.docx',word('QA唯一正文'), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')})
   self.assertEqual(r.status_code,200,r.text);reader.assert_called_once();report.assert_called_once();self.assertEqual(report.call_args.args[0]['supplemental_text'].count('QA唯一正文'),1)


def hk_stock():
 return {'code':'QA-HK','name':'QA合成公司','sector':'科技','market':'HK','currency':'HKD','financial_currency':'CNY','valuation_currency':'CNY','price':36,'eps':2,'shares':10,'net_income':20,'equity':100,'revenue':100,'fcff':15,'net_debt':0,'as_of':'2026-10-29','valuation_fx':{'status':'available','source':hk_fx.SOURCE,'provider':'欧洲央行 ECB','base':'EUR','date':'2026-10-28','reference_date':'2026-10-29','rates':{'CNY':7,'HKD':8.4}}}
class IndustryDisplayTests(unittest.TestCase):
 def test_hk_uses_frozen_fx_and_preserves_model_and_stock(self):
  s=hk_stock();original=copy.deepcopy(s);valuation=simulate(s,runs=3,dispersion=0);before=copy.deepcopy(valuation)
  with patch.object(hk_fx,'fetch',side_effect=AssertionError('must not fetch current FX')):
   card=industry.industry_card(s,valuation)
  self.assertEqual(card['current_pe'],15);self.assertIn('1.200000',card['band_note']);self.assertIn('2026-10-28',card['band_note']);self.assertIn('ECB',card['band_note']);self.assertNotIn('未经核验换汇',card['band_note']);self.assertEqual(s,original);self.assertEqual(valuation,before)
 def test_no_unreliable_or_unrelated_fx_for_eps_even_with_hkd_ddm(self):
  for mode in ['missing','stale','wrong-source']:
   s=hk_stock()
   if mode=='missing':s.pop('valuation_fx')
   elif mode=='stale':s['valuation_fx']['date']='2025-01-01'
   else:s['valuation_fx']['source']='https://example.invalid/fx'
   card=industry.industry_card(s,{'model':'DDM','currency':'HKD','price_comparable':True})
   self.assertIsNone(card['current_pe']);self.assertIn('汇率',card['band_note'])
 def test_ddm_currency_does_not_relabel_financial_eps(self):
  card=industry.industry_card(hk_stock(),{'model':'DDM','currency':'HKD','price_comparable':True})
  self.assertEqual(card['current_pe'],15)
 def test_same_currency_and_provider_fallback_still_work(self):
  s=hk_stock();s.update(financial_currency='HKD',valuation_currency='HKD');self.assertEqual(industry.industry_card(s,{})['current_pe'],18)
  s=hk_stock();s.update(eps=None,pe_ttm=22.5);card=industry.industry_card(s,{})
  self.assertEqual(card['current_pe'],22.5);self.assertIn('接口PE-TTM',card['current_pe_basis']);self.assertIn('未用财报EPS',card['band_note'])

class NewsSourceTests(unittest.TestCase):
 def test_media_precedes_broker_name_and_generic_words_do_not_prove_broker(self):
  for source in ['证券时报网','上海证券报','中国证券报','第一财经']:
   self.assertEqual(data_hub._credibility(source,'news'),'权威媒体')
  for source in ['国际金融报','研究所资讯','Capital News','证券之星']:
   self.assertNotEqual(data_hub._credibility(source,'news'),'券商')
  for source,kind in [('中信证券','news'),('ABC Securities','news'),('中金公司','report')]:
   self.assertEqual(data_hub._credibility(source,kind),'券商')
  self.assertEqual(data_hub._credibility('证券时报','manual'),'用户录入')
 def test_old_labels_fixed_in_read_view_without_rewriting_notes_or_user_labels(self):
  with tempfile.TemporaryDirectory()as tmp,patch.object(data_hub,'DB_PATH',str(Path(tmp)/'notes.db')):
   data_hub.init_db()
   with data_hub._conn()as c:
    for kind,cred,title in [('news','券商','QA自动新闻'),('news','用户录入','QA手动标记'),('report','券商','QA研报')]:
     c.execute('INSERT INTO notes(code,kind,date,title,source,url,credibility,content) VALUES(?,?,?,?,?,?,?,?)',('QA',kind,data_hub._today(),title,'证券时报网','https://example.invalid/qa',cred,'QA合成非财务文字'))
   result=data_hub.list_records('QA');rows={n['title']:n for n in result['notes']}
   self.assertEqual(rows['QA自动新闻']['credibility'],'权威媒体');self.assertEqual(rows['QA手动标记']['credibility'],'用户录入');self.assertEqual(rows['QA研报']['credibility'],'券商')
   self.assertEqual(next(n for n in data_hub.summary('QA')['top_links']if n['title']=='QA自动新闻')['credibility'],'权威媒体')
   with data_hub._conn()as c:self.assertEqual(c.execute('SELECT credibility FROM notes WHERE title=?',('QA自动新闻',)).fetchone()[0],'券商')
if __name__=='__main__':unittest.main()
