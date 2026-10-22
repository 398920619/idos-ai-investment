import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from service_supervisor import restart_delay


class ServiceRecoveryTests(unittest.TestCase):
    def test_crash_loop_stops_and_expired_exits_do_not_count(self):
        self.assertIsNone(restart_delay([1,2,3,4,5],6))
        self.assertEqual(restart_delay([1,2,3,4,5],606),1)
        self.assertEqual(restart_delay([1,2,3],4),4)


if __name__=='__main__':unittest.main()
