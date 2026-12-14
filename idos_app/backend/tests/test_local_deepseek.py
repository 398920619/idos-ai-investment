import os
import sys
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ai_client
import local_deepseek as ds


class LocalKeyTests(unittest.TestCase):
    def setUp(self):
        self.fake = "sk-" + uuid.uuid4().hex

    def test_bad_input_never_sent(self):
        with patch.object(httpx.Client, "get") as get, patch.object(ds, "_save") as save:
            for value in ("", "label", str(uuid.uuid4()), "sk-*****", self.fake + "\nextra"):
                self.assertFalse(ds.validate_and_save(value, ds.MODELS[0])[0])
            get.assert_not_called()
            save.assert_not_called()

    def test_validation(self):
        for code, ids, funded, ok in [(200, ds.MODELS, True, True), (200, [], True, False),
                                      (200, ds.MODELS, False, False), (401, [], False, False),
                                      (302, [], False, False), (429, [], False, False)]:
            with self.subTest(code=code, funded=funded, ids=ids):
                paths = []
                def send(client, request):
                    self.assertEqual(request.method, "GET")
                    self.assertEqual(request.url.host, "api.deepseek.com")
                    self.assertEqual(request.url.scheme, "https")
                    self.assertEqual(request.headers["authorization"], "Bearer " + self.fake)
                    paths.append(request.url.path)
                    return httpx.Response(code, json={"data": [{"id": i} for i in ids],
                                                      "is_available": funded}, request=request)
                with patch.object(httpx.Client, "_send_single_request", send), patch.object(ds, "_save") as save:
                    result, msg = ds.validate_and_save(self.fake, ds.MODELS[0])
                    self.assertEqual(result, ok)
                    self.assertNotIn(self.fake, msg)
                    self.assertEqual(paths, ["/models", "/user/balance"] if ids else ["/models"])
                    if ok:
                        save.assert_called_once_with(self.fake, ds.MODELS[0])
                    else:
                        save.assert_not_called()

    def test_live_override_and_restore(self):
        with patch.object(ai_client.config, "DEEPSEEK_API_KEY", "old"), \
                patch.object(ai_client.config, "DEEPSEEK_BASE_URL", "https://example.invalid"), \
                patch.object(ds, "read", side_effect=[None, (self.fake, ds.MODELS[1]), None]):
            self.assertEqual(ai_client._providers()[0]["api_key"], "old")
            self.assertEqual(ai_client._providers(), [{"name": "deepseek", "base_url": ds.BASE,
                                                       "model": ds.MODELS[1], "api_key": self.fake}])
            self.assertEqual(ai_client._providers()[0]["api_key"], "old")

    def test_vault_failure_no_silent_fallback(self):
        with patch.object(ds, "read", side_effect=OSError):
            self.assertEqual(ai_client._providers(), [])

    @unittest.skipUnless(os.name == "nt" and os.getenv("IDOS_TEST_WINDOWS_VAULT") == "1",
                         "requires interactive Windows credential storage")
    def test_disposable_windows_entry(self):
        with patch.object(ds, "TARGET", "IDOS/Test/" + uuid.uuid4().hex):
            self.assertIsNone(ds.read())
            try:
                ds._save(self.fake, ds.MODELS[1])
                self.assertEqual(ds.read(), (self.fake, ds.MODELS[1]))
            finally:
                ds.restore()
            self.assertIsNone(ds.read())
