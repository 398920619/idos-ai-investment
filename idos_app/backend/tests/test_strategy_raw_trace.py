import hashlib
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import ai_client


class StrategyRawTraceTests(unittest.TestCase):
    def invoke(self,content,finish_reason='stop',include_raw=True,validator=lambda raw:None):
        choice=SimpleNamespace(message=SimpleNamespace(content=content),finish_reason=finish_reason)
        client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs:SimpleNamespace(choices=[choice]))))
        context=SimpleNamespace(__enter__=lambda self:client,__exit__=lambda *args:None)
        # Magic methods are looked up on a type, rather than an instance.
        class Context:
            def __enter__(self):return client
            def __exit__(self,*args):return False
        with patch.object(ai_client,'_providers',return_value=[{'name':'fixture','model':'fixture','api_key':'fixture','base_url':'https://example.com'}]),patch.object(ai_client,'OpenAI',return_value=Context()):
            return ai_client.structured_chat('s','u',validator,max_requests=1,include_raw=include_raw)

    def test_validation_failure_retains_response_without_secrets(self):
        result=self.invoke('{"claims":')
        self.assertIsNone(result['output']);self.assertEqual(result['requests'],1)
        self.assertEqual(result['raw_output'],'{"claims":')
        self.assertEqual(result['raw_responses'][0]['finish_reason'],'stop')
        self.assertEqual(set(result['raw_responses'][0]),{'request_number','finish_reason','text','characters','truncated','sha256'})

    def test_length_limit_retains_bounded_text_and_full_response_hash(self):
        content='a'*60005;result=self.invoke(content,'length')
        trace=result['raw_responses'][0]
        self.assertEqual(len(trace['text']),60000);self.assertTrue(trace['truncated'])
        self.assertEqual(trace['characters'],60005)
        self.assertEqual(trace['sha256'],hashlib.sha256(content.encode()).hexdigest())

    def test_regular_structured_chat_contract_does_not_return_raw(self):
        result=self.invoke('{"claims":[]}',include_raw=False,validator=lambda raw:[])
        self.assertEqual(result['output'],[])
        self.assertNotIn('raw_output',result);self.assertNotIn('raw_responses',result)


if __name__=='__main__':unittest.main()
