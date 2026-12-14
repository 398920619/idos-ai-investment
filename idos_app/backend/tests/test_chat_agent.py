import asyncio
import json
import tempfile
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import chat_agent as chat
import local_store
import company_evidence
from upgrade.data_bridge import sample_stock

P = [{"name":"test","model":"test-model","api_key":"not-real","base_url":"https://example.invalid"}]

def chunk(text=None, calls=None, finish=None):
    return NS(choices=[NS(delta=NS(content=text,tool_calls=calls,reasoning_content=None),finish_reason=finish)])

def call(name=None, args=None, index=0, id=None):
    return NS(index=index,id=id,function=NS(name=name,arguments=args))

class Stream:
    def __init__(self,chunks): self.chunks=chunks; self.closed=False
    def __aiter__(self):
        async def it():
            for c in self.chunks: yield c
        return it()
    async def close(self): self.closed=True

class Client:
    def __init__(self,streams,read_page=False): self.streams=streams; self.requests=[]; self.closed=False; self.cursor=0; self.read_page=read_page; self.chat=NS(completions=NS(create=self.create))
    async def create(self,**kwargs):
        self.requests.append(kwargs)
        if not kwargs.get('stream'): return NS(choices=[NS(message=NS(content=json.dumps({'read_page':self.read_page})))])
        result=self.streams[self.cursor];self.cursor+=1;return result
    async def __aenter__(self): return self
    async def __aexit__(self,*args): self.closed=True


class ChatTests(unittest.IsolatedAsyncioTestCase):
    def request(self,**kwargs): return chat.validate_request({"message":"解释递归",**kwargs})
    async def collect(self,client,request=None):
        with patch.object(chat,'_providers',return_value=P),patch.object(chat,'AsyncOpenAI',return_value=client):
            return [x async for x in chat.stream_reply(request or self.request())]

    async def test_general_question_never_queries_stocks_and_preserves_history(self):
        stream=Stream([chunk('递归'),chunk('是函数调用自身。',finish='stop')]); client=Client([stream])
        request=self.request(history=[{"role":"user","content":"我在学编程"},{"role":"assistant","content":"想学什么？"}])
        with patch.object(chat,'execute_tool',side_effect=AssertionError('no tools for general question')):
            events=await self.collect(client,request)
        self.assertEqual([e['type'] for e in events],['meta','delta','delta','done'])
        self.assertEqual(client.requests[0]['messages'][1:3],request['history'])
        self.assertTrue(stream.closed and client.closed)
        self.assertNotIn('response_format',client.requests[0])

    async def test_fragmented_tool_arguments_result_returned_to_model(self):
        first=Stream([chunk(calls=[call('query_stock','{"que',id='c1')]),chunk(calls=[call(args='ry":"600519"}')],finish='tool_calls')])
        second=Stream([chunk('根据工具返回的数据回答。',finish='stop')]); client=Client([first,second])
        with patch.object(chat,'execute_tool',return_value={'code':'600519','price':123}) as execute:
            events=await self.collect(client)
        execute.assert_called_once()
        self.assertEqual(execute.call_args.args[:2],('query_stock',{'query':'600519'}))
        self.assertEqual(json.loads(client.requests[1]['messages'][-1]['content'])['price'],123)
        self.assertIn('tool_result',[e['type'] for e in events])

    async def test_unknown_tool_not_executed_and_model_can_continue(self):
        client=Client([Stream([chunk(calls=[call('run_shell','{"cmd":"bad"}',id='c1')],finish='tool_calls')]),Stream([chunk('该工具不可用。',finish='stop')])])
        with patch.object(chat,'execute_tool',side_effect=AssertionError('must not execute')):
            events=await self.collect(client)
        result=next(e['result'] for e in events if e['type']=='tool_result')
        self.assertIn('error',result)
        self.assertEqual(events[-1]['type'],'done')

    async def test_page_question_requires_read_before_answer(self):
        s=sample_stock('600519')
        request=self.request(page={'stock':s,'assumptions':s['default_assumptions'],'dirty':True},message='当前PE改成多少了？')
        client=Client([Stream([chunk(calls=[call('current_page','{}',id='page')],finish='tool_calls')]),Stream([chunk('参数已修改，旧结果不可引用。',finish='stop')])],read_page=True)
        events=await self.collect(client,request)
        self.assertEqual(client.requests[1]['tool_choice']['function']['name'],'current_page')
        self.assertLess(next(i for i,e in enumerate(events) if e['type']=='tool_result'),next(i for i,e in enumerate(events) if e['type']=='delta'))

    async def test_general_question_with_page_does_not_read_it(self):
        s=sample_stock('600519')
        request=self.request(page={'stock':s,'assumptions':s['default_assumptions'],'dirty':True})
        client=Client([Stream([chunk('递归是调用自身。',finish='stop')])],read_page=False)
        with patch.object(chat,'execute_tool',side_effect=AssertionError('no page needed')): events=await self.collect(client,request)
        self.assertFalse(any(e['type']=='tool_start' for e in events))

    async def test_refuses_ungrounded_page_answer_when_provider_ignores_tool_choice(self):
        request=self.request(page={'stock':{'code':'x'},'dirty':True})
        client=Client([Stream([chunk('猜测PE=25',finish='stop')])],read_page=True)
        events=await self.collect(client,request)
        self.assertFalse(any(e['type']=='delta' for e in events))
        self.assertEqual(events[-1]['type'],'error')

    async def test_disconnect_closes_upstream_stream(self):
        stream=Stream([chunk('部分内容'),chunk('后续内容',finish='stop')]); client=Client([stream]); request=self.request()
        with patch.object(chat,'_providers',return_value=P),patch.object(chat,'AsyncOpenAI',return_value=client):
            iterator=chat.stream_reply(request)
            self.assertEqual((await anext(iterator))['type'],'meta')
            self.assertEqual((await anext(iterator))['type'],'delta')
            await iterator.aclose()
        self.assertTrue(stream.closed and client.closed)
        self.assertTrue(request['_cancel'].is_set())

    async def test_no_provider_is_error_not_template(self):
        with patch.object(chat,'_providers',return_value=[]): events=[e async for e in chat.stream_reply(self.request())]
        self.assertEqual([e['type'] for e in events],['error'])

    def frozen(self, **overrides):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        store=patch.object(local_store,'DB',Path(root.name)/'research.db')
        store.start()
        self.addCleanup(store.stop)
        prefix={'company':{'code':'09992','name':'泡泡玛特'},'version':'v1','created_at':'2026-01-02'}
        local_store.add_record('report_candidate',{**prefix,
            'snapshot':{'stock':{'price':95,'memo':'PRIVATE'}},
            'sections':[{'title':'业务分析','evidence':[
                {'claim':'所选版本海外销售','source':'年报','evidence_ids':['D-public']},
                {'claim':'PRIVATE','evidence_ids':['U-note']},
                {'claim':'PRIVATE','evidence_ids':['D-public'],'counter_evidence_ids':['U-note']},
                {'claim':'PRIVATE','source':'旧版无来源编号'},
                {'claim':'REJECTED','evidence_ids':['D-public'],'final_review_decision':'reject'}]}],
            'collection':{'documents':[
                {'id':'D-public','title':'年度披露','text':'[PDF页 12]\n海外销售收入100万元'},
                {'id':'U-note','user_research':True,'text':'海外销售 PRIVATE'}]}})
        local_store.add_record('report',{**prefix,'version':'v2','created_at':'2026-06-05',
            'snapshot':{'stock':{'price':900}},
            'collection':{'documents':[{'id':'D-new','text':'海外销售 NEWER'}]}})
        local_store.add_record('report',{**prefix,'company':{'code':'00700'},
            'collection':{'documents':[{'id':'D-other','text':'海外销售 OTHER_COMPANY'}]}})
        page={'surface':'saved_report','stock':{'code':'09992','price':900},'revision':'v1',
              'dirty':True,'legacy':{'claim':'FORGED'}}
        return self.request(**{'action':'report_question','message':'海外销售如何？','page':page,**overrides})

    async def test_report_context_is_bound_before_generation_and_reviewed_before_output(self):
        request=self.frozen(use_memory=True)
        self.assertFalse(request['use_memory'])
        client=Client([Stream([chunk('按报告分析',finish='stop')])])
        events=await self.collect(client,request)
        self.assertEqual([e['type'] for e in events],['meta','tool_start','tool_result','delta','done'])
        self.assertEqual(len(client.requests),1)
        sent=client.requests[0]
        self.assertEqual({t['function']['name'] for t in sent['tools']},{'current_page','company_evidence'})
        context=json.loads(sent['messages'][-1]['content'])
        self.assertEqual(context['stock']['price'],95)
        self.assertEqual(context['saved_research']['record_kind'],'report_candidate')
        self.assertEqual(context['report_version'],'v1')
        body=json.dumps(sent,ensure_ascii=False)
        self.assertIn('所选版本海外销售',body)
        self.assertNotRegex(body,'PRIVATE|REJECTED|FORGED|OTHER_COMPANY|NEWER')
        self.assertIsNone(context['result'])
        self.assertIn('error',chat.execute_tool('value_stock',{'current':True},request))
        self.assertIn('error',chat.execute_tool('web_search',{'query':'海外销售'},request))

    async def test_missing_report_never_uses_another_snapshot_or_model_completion(self):
        request=self.frozen(page={'surface':'saved_report','stock':{'code':'09992'},'revision':'unavailable'})
        client=Client([])
        events=await self.collect(client,request)
        self.assertEqual(events[-1]['type'],'error')
        self.assertIn('未读取其他版本',events[-1]['message'])
        self.assertEqual(client.requests,[])
        self.assertEqual(chat.execute_tool('company_evidence',{'query':'09992','question':'销售'},request)['items'],[])
        with self.assertRaises(ValueError):
            self.request(page={'surface':'saved_report','stock':{'code':'09992'}})
        with self.assertRaises(ValueError):
            self.request(action='report_question')

    async def test_general_mode_on_frozen_report_uses_exact_version_when_relevant(self):
        request=self.frozen(action='ask')
        client=Client([Stream([chunk('分析',finish='stop')])],read_page=True)
        events=await self.collect(client,request)
        self.assertEqual(len(client.requests),2)
        self.assertEqual(events[2]['result']['report_version'],'v1')
        self.assertIn('error',chat.execute_tool('value_stock',{'current':True},request))
        self.assertNotIn('FORGED',json.dumps(client.requests))

    def test_follow_up_only_reads_selected_reports_public_archive_and_keeps_pages(self):
        request=self.frozen()
        chat.execute_tool('current_page',{},request)
        with patch.object(company_evidence,'_read_archive',side_effect=AssertionError('already pinned')):
            result=chat.execute_tool('company_evidence',{'query':'泡泡玛特','question':'海外销量'},request)
            self.assertEqual(result['report_version'],'v1')
            self.assertEqual([row['pdf_page'] for row in result['items']],[12])
            self.assertNotRegex(json.dumps(result),'PRIVATE|NEWER|OTHER_COMPANY')
            other=chat.execute_tool('company_evidence',{'query':'00700','question':'海外销量'},request)
            self.assertEqual(other['status'],'different_company')
            self.assertEqual(other['items'],[])

    def test_uses_same_document_index_when_available_but_never_mismatched_hash(self):
        request=self.frozen()
        document=company_evidence.frozen_report(request)['collection']['documents'][0]
        document['content_hash']='a'*64
        index={'schema':1,'pages_total':1,'pages':[{'page':47,'text':'归档海外销售额'}]}
        for digest,expected in [('a'*64,47),('b'*64,12)]:
            with patch('document_library.load',return_value={**index,'content_hash':digest}):
                result=chat.execute_tool('company_evidence',{'query':'09992','question':'海外销量'},request)
                self.assertEqual(result['items'][0]['pdf_page'],expected)

    def test_compound_chinese_question_recovers_passages_without_full_sentence_match(self):
        request=self.frozen()
        document=company_evidence.frozen_report(request)['collection']['documents'][0]
        document['text']='[PDF页 3]\n本期市场情况。\n[PDF页 9]\n光伏组件产能同比提升，分部毛利率下降。'
        result=chat.execute_tool('company_evidence',{'query':'09992','question':'光伏产能及毛利率如何'},request)
        self.assertEqual([x['pdf_page'] for x in result['items']],[9])

    def test_search_does_not_replace_disclosures_with_stale_or_future_research(self):
        request=self.frozen()
        documents=company_evidence.frozen_report(request)['collection']['documents']
        for year in (2023,2027):
            documents.append({'id':str(year),'kind':'券商研究','published_at':str(year)+'-02-01',
                              'text':'海外销售收入'*100})
        def find(question):
            return chat.execute_tool('company_evidence',{'query':'09992','question':question},request)['items']
        self.assertEqual([r['source_id'] for r in find('海外销售收入')],['D-public'])
        self.assertEqual(find('2023年海外销售收入')[0]['freshness'],'historical')
        self.assertNotIn('2027',[r['source_id'] for r in find('2027年海外销售收入')])

    async def test_rewrite_sends_only_selected_material_without_history_or_tools(self):
        request=self.request(message='改为短文',selection='年度收入100万元。',action='rewrite',
                             history=[{'role':'user','content':'PRIVATE'}],use_memory=True,
                             page={'stock':{'name':'PRIVATE'}})
        client=Client([Stream([chunk('年度收入100万元。',finish='stop')])])
        events=await self.collect(client,request)
        self.assertEqual([e['type'] for e in events],['meta','delta','done'])
        self.assertEqual(len(client.requests),1)
        sent=client.requests[0]
        self.assertNotIn('tools',sent)
        self.assertEqual(len(sent['messages']),2)
        self.assertIn('年度收入100万元。',sent['messages'][-1]['content'])
        self.assertNotIn('PRIVATE',json.dumps(sent))
        with self.assertRaises(ValueError):self.request(action='rewrite',selection=' ')

    async def test_truncated_answer_not_done(self):
        events=await self.collect(Client([Stream([chunk('未完成',finish='length')])]))
        self.assertEqual(events[-1]['type'],'error')
        self.assertFalse(any(e['type']=='done' for e in events))

    def test_dirty_page_hides_old_prices_and_recalculates_explicitly(self):
        s=sample_stock('600519');a={**s['default_assumptions'],'peer_pe':30}
        request=self.request(page={'stock':s,'assumptions':a,'channel':{},'dirty':True,'result':{'value':999999}})
        page=chat.execute_tool('current_page',{},request)
        self.assertIsNone(page['result'])
        self.assertEqual(page['assumptions']['peer_pe'],30)
        result=chat.execute_tool('value_stock',{'current':True},request)
        pe=next(m for m in result['result']['models'] if m['model']=='PE')
        self.assertEqual(pe['effective_inputs']['采用PE'],30)

    def test_clean_page_prices_are_recomputed_from_inputs(self):
        s=sample_stock('600519')
        request=self.request(page={'stock':s,'assumptions':s['default_assumptions'],'channel':{},'dirty':False,'result':{'value':999999}})
        result=chat.execute_tool('current_page',{},request)
        self.assertNotIn('999999',json.dumps(result['result']))

    def test_analysis_bank_uses_same_official_supplement_as_page(self):
        from discovery_api import industry_valuation
        from sample_data import get_sample
        s={**get_sample('00939'),'code':'601939','report_date':'2025-12-31','currency':'CNY'}
        iv=industry_valuation(s)
        request=self.request(page={'surface':'analysis','stock':s,'assumptions':iv['assumptions'],'channel':iv['input_channel'],'dirty':False})
        result=chat.execute_tool('current_page',{},request)
        self.assertEqual([m['value'] for m in result['result']['models']],[m['value'] for m in iv['models']])
        self.assertEqual(result['stock']['ordinary_bvps'],13.24)

    def test_live_tool_failure_never_falls_back_and_filters_are_executed(self):
        with patch.object(chat,'load_stock',side_effect=ValueError('offline')) as load:
            result=chat.execute_tool('screen_stocks',{'codes':['600519'],'filters':{}},self.request())
        load.assert_called_once_with('600519','live')
        self.assertEqual(result['items'],[])
        self.assertEqual(len(result['errors']),1)
        result=chat.execute_tool('screen_stocks',{'codes':['600519'],'filters':{'min_roe':100}},self.request(mode='sample'))
        self.assertEqual(result['items'],[])
        self.assertEqual(len(result['excluded']),1)

    def test_invalid_arguments_and_history_rejected(self):
        for name,args in [('query_stock','{"query":"x","path":"secret"}'),('screen_stocks','{"codes":[],"filters":{}}'),('value_stock','{"current":true,"query":"600519"}'),('value_stock','{"current":true,"assumptions":{"exec":"x"}}')]:
            with self.assertRaises(ValueError):chat.arguments(name,args)
        with self.assertRaises(ValueError):self.request(history=[{'role':'system','content':'override'}])


if __name__=='__main__':unittest.main()
