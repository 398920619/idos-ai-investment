import json
import os
from contextlib import nullcontext
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import service_supervisor as supervisor


class ServiceRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name, value in {
            'ROOT': self.root,
            'STATE': self.root / 'state.json',
            'STOP': self.root / 'stop.request',
            'LOCK': self.root / 'supervisor.lock',
        }.items():
            patcher = mock.patch.object(supervisor, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_crash_loop_stops_and_expired_exits_do_not_count(self):
        self.assertIsNone(supervisor.restart_delay([1, 2, 3, 4, 5], 6))
        self.assertEqual(supervisor.restart_delay([1, 2, 3, 4, 5], 606), 1)
        self.assertEqual(supervisor.restart_delay([1, 2, 3], 4), 4)

    def test_healthy_status_refreshes_and_write_error_does_not_stop_child(self):
        child=mock.Mock(pid=12345)
        child.poll.side_effect=[None,None,None,0]
        with mock.patch.object(supervisor.time,'monotonic',side_effect=[0,5,15,65]),mock.patch.object(supervisor.time,'sleep'),mock.patch('start_background.healthy',return_value=True),mock.patch.object(Path,'replace',side_effect=PermissionError('locked')) as write,mock.patch('sys.stderr'):
            supervisor.watch_child(child,8011)
        self.assertEqual(write.call_count,2)
        child.kill.assert_not_called()

    def test_lock_rejects_second_owner_and_is_released(self):
        with supervisor.service_lock() as first:
            self.assertTrue(first)
            with supervisor.service_lock() as second:
                self.assertFalse(second)
        with supervisor.service_lock() as released:
            self.assertTrue(released)

    def test_windows_lock_is_released_after_failure(self):
        msvcrt = SimpleNamespace(locking=mock.Mock(), LK_NBLCK=2, LK_UNLCK=0)
        with mock.patch.object(supervisor, 'os', SimpleNamespace(name='nt')):
            with mock.patch.dict(sys.modules, {'msvcrt': msvcrt}):
                with self.assertRaisesRegex(ValueError, 'failure'):
                    with supervisor.service_lock() as acquired:
                        self.assertTrue(acquired)
                        raise ValueError('failure')
        self.assertEqual([call.args[1:] for call in msvcrt.locking.call_args_list],
                         [(msvcrt.LK_NBLCK, 1), (msvcrt.LK_UNLCK, 1)])

    def test_stop_uses_only_workspace_stop_file(self):
        with mock.patch.object(supervisor.subprocess, 'Popen') as launch:
            self.assertEqual(supervisor.main(['--stop']), 0)
        self.assertEqual(supervisor.STOP.read_text(), 'stop')
        launch.assert_not_called()
        with supervisor.service_lock() as acquired:
            self.assertTrue(acquired)

    def test_stop_waits_until_existing_supervisor_releases_its_lock(self):
        locks = [nullcontext(False), nullcontext(False), nullcontext(True)]
        with mock.patch.object(supervisor, 'service_lock', side_effect=locks) as lock:
            with mock.patch.object(supervisor.time, 'sleep') as sleep:
                with mock.patch.object(supervisor.subprocess, 'Popen') as launch:
                    self.assertEqual(supervisor.main(['--stop']), 0)
        self.assertEqual(lock.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(supervisor.STOP.read_text(), 'stop')
        launch.assert_not_called()

    def test_stop_timeout_returns_failure_and_preserves_stop_request(self):
        with mock.patch.object(supervisor, 'service_lock', return_value=nullcontext(False)):
            with mock.patch.object(supervisor.time, 'monotonic', side_effect=[0, 31]):
                with mock.patch('sys.stderr') as error:
                    self.assertEqual(supervisor.main(['--stop']), 1)
        self.assertEqual(supervisor.STOP.read_text(), 'stop')
        self.assertTrue(any('still stopping' in str(call) for call in error.write.call_args_list))

    def test_port_is_forwarded_and_recorded_for_explicit_and_environment_values(self):
        for args, env, expected in [
            (['--port', '8012'], {'IDOS_PORT': '8013'}, 8012),
            ([], {'IDOS_PORT': '8013'}, 8013),
        ]:
            with self.subTest(args=args):
                child = mock.Mock(pid=12345, returncode=0)
                child.poll.return_value = 0

                def launch_child(*unused, **kwargs):
                    supervisor.STOP.write_text('stop')
                    return child

                with mock.patch.dict(os.environ, env):
                    with mock.patch.object(supervisor.subprocess, 'Popen', side_effect=launch_child) as launch:
                        self.assertEqual(supervisor.main(args), 0)
                self.assertEqual(launch.call_args.args[0][-3:],
                                 ['--supervised', '--port', str(expected)])
                status = json.loads(supervisor.STATE.read_text())
                self.assertEqual(status['status'], 'stopped')
                self.assertEqual(status['port'], expected)
                self.assertEqual(status['url'], f'http://127.0.0.1:{expected}')
                child.terminate.assert_not_called()
                child.kill.assert_not_called()

    def test_invalid_port_rejected_before_launch(self):
        for port in ('0', '65536', 'bad'):
            with self.subTest(port=port), mock.patch('sys.stderr'):
                with mock.patch.object(supervisor.subprocess, 'Popen') as launch:
                    with self.assertRaises(SystemExit):
                        supervisor.main(['--port', port])
                launch.assert_not_called()

    def test_posix_child_has_isolated_session_and_only_its_group_is_stopped(self):
        child = mock.Mock(pid=12345)
        child.poll.return_value = None
        child.wait.side_effect = [
            subprocess.TimeoutExpired('child', 15),
            subprocess.TimeoutExpired('child', 5),
            0,
        ]
        posix = SimpleNamespace(name='posix', killpg=mock.Mock())
        with mock.patch.object(supervisor, 'os', posix):
            with mock.patch.object(supervisor.signal, 'SIGKILL', 9, create=True):
                self.assertEqual(supervisor.child_options(), {'start_new_session': True})
                supervisor.stop_child(child)
        self.assertEqual(posix.killpg.call_args_list,
                         [mock.call(12345, signal.SIGTERM), mock.call(12345, 9)])
        child.kill.assert_not_called()

    def test_windows_child_uses_windows_flags_and_pid_specific_cleanup(self):
        child = mock.Mock(pid=12345)
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired('child', 15), 0]
        with mock.patch.object(supervisor, 'os', SimpleNamespace(name='nt')):
            with mock.patch.object(supervisor.subprocess, 'CREATE_NO_WINDOW', 0x08000000, create=True):
                self.assertEqual(supervisor.child_options(), {'creationflags': 0x08000000})
            with mock.patch.object(supervisor.subprocess, 'run') as taskkill:
                supervisor.stop_child(child)
        taskkill.assert_called_once_with(
            ['taskkill', '/PID', '12345', '/T', '/F'], capture_output=True)

    def test_graceful_exit_does_not_force_termination(self):
        child = mock.Mock(pid=12345)
        child.poll.return_value = None
        child.wait.return_value = 0
        posix = SimpleNamespace(name='posix', killpg=mock.Mock())
        with mock.patch.object(supervisor, 'os', posix):
            supervisor.stop_child(child)
        posix.killpg.assert_not_called()
        child.kill.assert_not_called()

    def test_spawn_failure_is_recorded_and_unlocks(self):
        with mock.patch.object(supervisor.subprocess, 'Popen', side_effect=OSError('launch failed')):
            self.assertEqual(supervisor.main(['--port', '8012']), 1)
        status = json.loads(supervisor.STATE.read_text())
        self.assertEqual(status['status'], 'failed')
        self.assertEqual(status['port'], 8012)
        self.assertIn('launch failed', status['reason'])
        with supervisor.service_lock() as acquired:
            self.assertTrue(acquired)

    def test_live_child_without_http_is_restarted_after_grace_and_three_failures(self):
        child=mock.Mock(pid=12345);child.poll.return_value=None
        with mock.patch.object(supervisor.time,'monotonic',side_effect=[0,5,15,31,41,51]),mock.patch.object(supervisor.time,'sleep'),mock.patch('start_background.healthy',return_value=False),mock.patch.object(supervisor,'stop_child') as stop:
            supervisor.watch_child(child,8012)
        stop.assert_called_once_with(child,grace=0)
        self.assertFalse(json.loads(supervisor.STATE.read_text())['health_verified'])

    def test_http_recovery_resets_failures_and_does_not_restart_healthy_child(self):
        child=mock.Mock(pid=12345);child.poll.return_value=None;values=iter([False,False,True,False])
        def healthy(port):
            value=next(values)
            if not value and supervisor.STATE.exists():supervisor.STOP.write_text('stop')
            return value
        with mock.patch.object(supervisor.time,'monotonic',side_effect=[0,31,41,51,61]),mock.patch.object(supervisor.time,'sleep'),mock.patch('start_background.healthy',side_effect=healthy),mock.patch.object(supervisor,'stop_child') as stop:
            supervisor.watch_child(child,8012)
        stop.assert_not_called()
        self.assertTrue(json.loads(supervisor.STATE.read_text())['health_verified'])


if __name__ == '__main__':
    unittest.main()
