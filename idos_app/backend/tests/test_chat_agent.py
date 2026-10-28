import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import chat_agent as chat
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
