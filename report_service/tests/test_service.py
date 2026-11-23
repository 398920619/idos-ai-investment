import copy,io,json,tempfile,unittest
from datetime import date,datetime,timezone
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from report_service import core

class ServiceTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.calls=[];self.fail=set();self.bad=None
  self.clock=patch.object(core,'today',return_value=date(2026,11,2));self.clock.start();self.addCleanup(self.clock.stop)
  self.service=core.Service(self.temp.name,self.fake)
 def fake(self,url,**kw):
  self.calls.append((url,kw))
  if any(x in url for x in self.fail):raise ValueError('Isolated unavailable source')
  if url.endswith('szse_stock.json'):data={'stockList':[{'code':code,'category':'A股','orgId':'org'+code,'zwjc':name} for code,name in [('600519','贵州茅台'),('000700','模塑科技'),('300750','宁德时代')]]}
  elif url.endswith(('activestock_sehk_c.json','activestock_sehk_e.json')):data=[{'i':7609,'c':'00700','n':'騰訊控股'},{'i':123,'c':'09992','n':'泡泡瑪特'}]
  elif 'hisAnnouncement' in url:
   data={'announcements':[{'secCode':'600519','secName':'贵州茅台','announcementId':'one','announcementTitle':'2026年第三季度报告','announcementTime':1793491200000,'adjunctUrl':self.bad or 'finalpage/2026-11-01/one.PDF'},{'secCode':'600000','announcementId':'wrong'}],'totalAnnouncement':1,'hasMore':False}
  elif 'reportapi.eastmoney' in url:data={'data':[{'stockCode':'600519','title':'公司研究','publishDate':'2026-11-01','infoCode':'AP12345','orgSName':'测试证券'}],'hits':1,'TotalPage':1}
  elif 'titleSearchServlet' in url:data={'result':json.dumps([{'STOCK_CODE':'00700<br/>80700','DATE_TIME':'01/11/2026 16:00','NEWS_ID':'hkone','TITLE':'中期報告','FILE_LINK':'/listedco/listconews/sehk/2026/1101/one.pdf','FILE_TYPE':'PDF','TOTAL_COUNT':'1'}])}
  elif 'poems.com.hk' in url:
   raw=b'<div class="box-inner"><h1 class="document-title">TENCENT (700.HK) - Company review</h1><span class="document-date">Sunday, November 01, 2026</span><a href="http://research.cyberquote.com.hk/report.pdf">PDF</a></div>';return raw,url,'text/html'
  elif '.PDF' in url or '.pdf' in url:return self.pdf,url,'application/pdf'
  else:raise AssertionError(url)
  return json.dumps(data,ensure_ascii=False).encode(),url,'application/json'
 def pdf_fixture(self,code='600519',text='Company report 13 May 2026'):
  from reportlab.pdfgen.canvas import Canvas
  output=io.BytesIO();canvas=Canvas(output);canvas.drawString(30,740,code+' '+text);canvas.showPage();canvas.drawString(30,740,'Second physical page');canvas.save();return output.getvalue()
 def search(self,identity='A:600519',kind='all',**kw):return self.service.search(identity,kind,'2026-01-01','2026-11-02',**kw)
 def test_official_simplified_traditional_name_and_explicit_market(self):
  r=self.service.companies('腾讯控股');self.assertEqual(r['items'][0]['id'],'HK:00700');self.assertEqual(self.service.companies('600519.SH')['items'][0]['id'],'A:600519')
  with self.assertRaises(ValueError):self.service.companies('00700.HK','A')
 def test_long_company_name_is_only_a_candidate_not_a_guessed_entity(self):
  self.assertEqual(self.service.companies('腾讯控股有限公司')['items'][0]['id'],'HK:00700')
 def test_short_numeric_query_keeps_market_ambiguity(self):self.assertEqual({x['id'] for x in self.service.companies('700')['items']},{'A:000700','HK:00700'})
 def test_unknown_company_does_not_create_a_guess(self):self.assertEqual(self.service.companies('不存在的公司')['items'],[])
 def test_master_cache_is_dated_and_no_duplicate_network_fetch(self):
  first=self.service.companies('600519');n=len(self.calls);second=self.service.companies('00700');self.assertEqual(len(self.calls),n);self.assertEqual(first['identity_as_of'],second['identity_as_of'])
 def test_partial_identity_directory_does_not_pretend_complete(self):
  self.fail={'activestock'};r=self.service.companies('600519');self.assertTrue(any(s['status']=='unavailable' for s in r['sources']));self.assertFalse((Path(self.temp.name)/'companies.json').exists())
 def test_expired_identity_does_not_fall_back_silently(self):
  self.service.companies('00700');p=Path(self.temp.name)/'companies.json';d=json.loads(p.read_text());d['timestamp']=0;p.write_text(json.dumps(d));self.fail={'activestock'}
  with self.assertRaisesRegex(ValueError,'身份目录不可用'):self.service.company('HK:00700')
 def test_only_current_supported_markets(self):
  with self.assertRaises(ValueError):self.service.companies('AAPL','US')
 def test_empty_and_oversized_queries_rejected(self):
  for q in ('','x'*81):
   with self.assertRaises(ValueError):self.service.companies(q)
 def test_a_share_company_and_broker_are_separate_materials(self):
  r=self.search();self.assertEqual(len(r['items']),2);self.assertEqual({x['origin'] for x in r['items']},{'official_disclosure','mirror'});self.assertTrue(all(x['code']=='600519' for x in r['items']));self.assertFalse(r['coverage_complete']);self.assertEqual(r['sources'][0]['rejected_records'],1)
 def test_other_issuer_row_cannot_enter_results(self):self.assertTrue(all(x['company_id']=='A:600519' for x in self.search()['items']))
 def test_wrong_file_host_is_not_registered_or_fetched(self):
  self.bad='https://evil.example/data.pdf';r=self.search();self.assertEqual(r['status'],'partial');self.assertTrue(all('evil.example' not in u for u,_ in self.calls))
 def test_hk_company_binding_and_limited_research_coverage(self):
  r=self.search('HK:00700');self.assertEqual(len(r['items']),2);self.assertFalse(r['coverage_complete']);self.assertTrue(all(x['code']=='00700' for x in r['items']));self.assertTrue(next(s for s in r['sources'] if s['source']=='phillip')['limit_note'])
 def test_poems_wrong_company_never_accepted(self):self.assertEqual(len(self.search('HK:09992','research')['items']),0)
 def test_one_source_failure_keeps_other_results(self):
  self.fail={'reportapi.eastmoney'};r=self.search();self.assertEqual(r['status'],'partial');self.assertEqual(len(r['items']),1);self.assertFalse(r['coverage_complete'])
 def test_all_source_failures_are_blocked_not_no_reports(self):
  self.fail={'reportapi.eastmoney','hisAnnouncement'};r=self.search();self.assertEqual(r['status'],'blocked');self.assertEqual(r['items'],[])
 def test_requested_material_type_restricts_source_calls(self):
  r=self.search(kind='filing');self.assertEqual(len(r['sources']),1);self.assertFalse(any('eastmoney' in u for u,_ in self.calls))
 def test_dates_pages_kind_and_company_are_validated(self):
  for options in ({'start':'2027-01-01'},{'start':'2026-10-01','end':'2026-09-01'},{'end':'2099-01-01'},{'start':'1900-01-01'},{'page':21},{'kind':'arbitrary'}):
   with self.assertRaises(ValueError):self.service.search('A:600519',**options)
  with self.assertRaises(ValueError):self.service.search('https://evil.example')
 def test_same_file_metadata_does_not_duplicate_for_new_query_window(self):
  a=self.search();b=self.service.search('A:600519','all','2026-02-01','2026-11-02');self.assertEqual({x['id'] for x in a['items']},{x['id'] for x in b['items']})
 def test_url_policy_blocks_downgrade_private_hosts_credentials_and_ports(self):
  for url in ('http://www.cninfo.com.cn/a','https://127.0.0.1/a','https://www.cninfo.com.cn.evil/a','https://user:secret@www.cninfo.com.cn/a','https://www.cninfo.com.cn:444/a'):
   with self.assertRaises(ValueError):core.checked_url(url)
 def test_fetch_requires_a_registered_document(self):
  with self.assertRaises(ValueError):self.service.fetch_report('https://www.cninfo.com.cn/random.pdf')
 def test_pdf_copy_and_dates_are_separately_recorded_without_auto_approval(self):
  doc=self.search(kind='filing')['items'][0];self.pdf=self.pdf_fixture();r=self.service.fetch_report(doc['id']);self.assertEqual(r['file_state'],'complete_pdf');self.assertEqual(r['pages_total'],2);self.assertEqual(r['date_check'],'conflict_or_different_date_basis');self.assertFalse(r['eligible_for_analysis']);self.assertEqual(r['review_status'],'unreviewed');self.assertEqual(self.service.fetch_result(r['id']),r)
 def test_html_error_page_is_not_full_report(self):
  doc=self.search(kind='filing')['items'][0];self.pdf=b'<html>Access denied</html>';r=self.service.fetch_report(doc['id']);self.assertNotEqual(r['file_state'],'complete_pdf');self.assertTrue(r['issues']);self.assertEqual(r['pages'],[])
 def test_incomplete_pdf_not_claimed_complete(self):
  doc=self.search(kind='filing')['items'][0];self.pdf=b'%PDF-incomplete';r=self.service.fetch_report(doc['id']);self.assertNotEqual(r['file_state'],'complete_pdf')
 def test_file_versions_and_old_metadata_remain_immutable(self):
  doc=self.search(kind='filing')['items'][0];self.pdf=self.pdf_fixture(text='First 1 November 2026');a=self.service.fetch_report(doc['id']);self.pdf=self.pdf_fixture(text='Second 1 November 2026');b=self.service.fetch_report(doc['id']);self.assertNotEqual(a['sha256'],b['sha256']);self.assertEqual(self.service.fetch_result(a['id']),a);self.assertTrue((Path(self.temp.name)/(a['sha256']+'.pdf')).exists())
 def test_pdf_page_limit_and_password_are_not_bypassed(self):
  from types import SimpleNamespace
  doc=self.search(kind='filing')['items'][0];self.pdf=self.pdf_fixture()
  for reader in (SimpleNamespace(is_encrypted=False,pages=[None]*1501),SimpleNamespace(is_encrypted=True,decrypt=lambda p:0)):
   with patch('pypdf.PdfReader',return_value=reader):r=self.service.fetch_report(doc['id'])
   self.assertNotEqual(r['file_state'],'complete_pdf');self.assertFalse(r['eligible_for_analysis'])
 def test_api_company_search_and_cross_origin_fetch(self):
  from report_service import api
  with patch.object(api,'service',self.service):
   client=TestClient(api.app,base_url='http://127.0.0.1:8045');self.assertEqual(client.get('/api/companies',params={'q':'腾讯'}).json()['items'][0]['code'],'00700');self.assertEqual(client.post('/api/reports/unknown/fetch',headers={'Origin':'https://external.example'}).status_code,403);self.assertEqual(client.get('/api/reports',params={'company_id':'A:600519','start':'invalid'}).status_code,400)
 def test_returning_to_search_shows_saved_pdf_as_a_dated_prior_fetch(self):
  doc=self.search(kind='filing')['items'][0];self.pdf=self.pdf_fixture();saved=self.service.fetch_report(doc['id']);again=self.search(kind='filing')['items'][0];self.assertEqual(again['id'],doc['id']);self.assertEqual(again['saved_fetch']['id'],saved['id']);self.assertEqual(again['saved_fetch']['file_state'],'complete_pdf')
 def test_cached_original_download_is_bound_to_hash_and_detects_tampering(self):
  from report_service import api
  doc=self.search(kind='filing')['items'][0];self.pdf=self.pdf_fixture();saved=self.service.fetch_report(doc['id'])
  with patch.object(api,'service',self.service):
   client=TestClient(api.app);self.assertEqual(client.get('/api/fetches/'+saved['id']+'/file').content,self.pdf);(Path(self.temp.name)/(saved['sha256']+'.pdf')).write_bytes(b'%PDF-tampered');self.assertEqual(client.get('/api/fetches/'+saved['id']+'/file').status_code,400)
 def test_date_candidates_keep_the_original_quote_and_pdf_page(self):
  doc=self.search(kind='filing')['items'][0];self.pdf=self.pdf_fixture(text='Report issued 1 November 2026');saved=self.service.fetch_report(doc['id']);self.assertEqual(saved['cover_date_candidates'][0],{'date':'2026-11-01','quote':'1 November 2026','pdf_page':1});self.assertEqual(saved['date_check'],'has_matching_cover_date_candidate');self.assertFalse(saved['eligible_for_analysis'])

 def test_canonical_five_and_six_digit_codes_do_not_cross_markets(self):
  self.assertEqual([x['id'] for x in self.service.companies('00700')['items']],['HK:00700'])
  self.assertEqual([x['id'] for x in self.service.companies('000700')['items']],['A:000700'])

 def test_official_empty_directory_is_a_valid_empty_result(self):
  original=self.service.fetch
  def empty(url,**kw):
   if 'hisAnnouncement' in url:return b'{"announcements":null,"totalAnnouncement":0,"hasMore":false}',url,'application/json'
   return original(url,**kw)
  self.service.fetch=empty;result=self.search(kind='filing');self.assertEqual(result['status'],'ok');self.assertEqual(result['items'],[]);self.assertTrue(result['coverage_complete'])
 def test_hk_pagination_stops_at_source_cap_and_requires_smaller_window(self):
  original=self.service.fetch
  def many(url,**kw):
   raw,final,kind=original(url,**kw)
   if 'titleSearchServlet' in url:
    data=json.loads(raw);rows=json.loads(data['result']);rows[0]['TOTAL_COUNT']='900';data['result']=json.dumps(rows);raw=json.dumps(data).encode()
   return raw,final,kind
  self.service.fetch=many;result=self.search('HK:00700','filing',page=17);source=result['sources'][0];self.assertFalse(source['has_more']);self.assertTrue(source['requires_narrower_window']);self.assertFalse(source['coverage_complete'])
  result=self.search('HK:00700','filing',page=18);self.assertEqual(result['status'],'blocked');self.assertIn('缩小日期范围',result['sources'][0]['reason'])
 def test_original_network_timeout_is_explicit_and_does_not_erase_saved_version(self):
  import requests
  from report_service import api
  doc=self.search(kind='filing')['items'][0];self.pdf=self.pdf_fixture();saved=self.service.fetch_report(doc['id'])
  def timeout(url,**kw):raise requests.ReadTimeout('isolated failure')
  self.service.fetch=timeout
  with patch.object(api,'service',self.service):
   response=TestClient(api.app).post('/api/reports/'+doc['id']+'/fetch');self.assertEqual(response.status_code,400);self.assertIn('超时',response.json()['detail'])
  self.assertEqual(self.service.fetch_result(saved['id']),saved)
