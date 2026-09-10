import sys
import unittest
import json
from pathlib import Path
from unittest.mock import patch, MagicMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import expert_graph as eg
import expert_prompts as ep
import ai_client

VALID = {'verdict':'HOLD','confidence':60,'thesis':'证据有限，继续观察','evidence_chain':[{'claim':'观察现金流'}]}

class MasterTests(unittest.TestCase):
    def test_all_masters_use_structured_response(self):
        with patch.object(eg.er,'search',return_value=[]), patch.object(ai_client,'structured_chat',return_value={'output':VALID,'provider':'deepseek'}):
            for key in ep.MASTER_PROMPTS:
                with self.subTest(key=key):
                    result=eg.run_single_master(key,{})
                    self.assertTrue(result['llm_used'])
                    self.assertEqual(result['output'],VALID)

    def test_invalid_responses_are_rejected(self):
        for obj in ({},[],{**VALID,'evidence_chain':'bad'},{**VALID,'confidence':float('nan')},{**VALID,'risks':'bad'}):
            self.assertIsNone(eg._validate_master_output(json.dumps(obj)))
        self.assertEqual(eg._validate_master_output('```json\n'+json.dumps(VALID)+'\n```'),VALID)

    def test_truncated_response_retried(self):
        with patch.object(ai_client,'_providers',return_value=[{'api_key':'test','base_url':'http://localhost','model':'test','name':'test'}]), patch.object(ai_client,'OpenAI') as cls:
            client=cls.return_value.__enter__.return_value
            first=MagicMock();first.choices[0].finish_reason='length'
            second=MagicMock();second.choices[0].finish_reason='stop';second.choices[0].message.content=json.dumps(VALID)
            client.chat.completions.create.side_effect=[first,second]
            result=ai_client.structured_chat('system','user',eg._validate_master_output)
            self.assertEqual(result['output'],VALID)
            self.assertEqual([c.kwargs['max_tokens'] for c in client.chat.completions.create.call_args_list],[4096,8192])

    def test_unconfigured_reason(self):
        with patch.object(ai_client,'_providers',return_value=[]), patch.object(eg.er,'search',return_value=[]):
            result=eg.run_single_master('munger',{})
            self.assertFalse(result['llm_used'])
            self.assertEqual(result['fallback_reason'],'未配置可用 AI 服务')
