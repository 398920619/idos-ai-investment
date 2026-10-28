"""Native failures cannot be caught in the API process: test in a fresh child."""
import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path


class ProviderRuntimeTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('py_mini_racer'), 'optional provider runtime unavailable')
    def test_concurrent_cold_requests_initialize_once_without_native_crash(self):
        script = '''
from concurrent.futures import ThreadPoolExecutor
from provider_runtime import warmup
from py_mini_racer import MiniRacer
def request(_):
    warmup()
    with MiniRacer() as context:
        return context.eval('20 + 22')
with ThreadPoolExecutor(max_workers=8) as pool:
    values = list(pool.map(request, range(32)))
assert values == [42] * 32
print('native concurrent cold-start verified')
'''
        result = subprocess.run([sys.executable, '-c', script],
                                cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertIn('verified', result.stdout)


if __name__ == '__main__':unittest.main()
