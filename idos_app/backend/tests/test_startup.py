"""Launch regressions: occupied ports, detached processes and custom-port origins."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import service_config as settings
import start_background as launcher
import run_idos


class StartupTests(unittest.TestCase):
    @unittest.skipUnless(os.name=='nt','Windows venv launcher')
    def test_windows_venv_redirector_only_trusted_by_supervised_server(self):
        from datetime import datetime,timezone
        with tempfile.TemporaryDirectory() as temp,patch.object(settings,'ROOT',Path(temp)):
            file=Path(temp)/'upgrade/cache/service-state.json'
            file.parent.mkdir(parents=True)
            file.write_text(json.dumps({'updated_at':datetime.now(timezone.utc).isoformat(),
                                        'child_pid':os.getppid(),'health_verified':True}))
            for value,expected in [('1','active'),('0','unconfirmed')]:
                with patch.dict(os.environ,IDOS_SUPERVISED=value):
                    self.assertEqual(settings.service_status()['monitor'],expected)

    def test_status_never_uses_an_old_process_or_stale_heartbeat(self):
        from datetime import datetime,timezone,timedelta
        with tempfile.TemporaryDirectory() as temp,patch.object(settings,'ROOT',Path(temp)):
            file=Path(temp)/'upgrade/cache/service-state.json'
            file.parent.mkdir(parents=True)
            for pid,age,expected in [(os.getpid()+1,1,'unconfirmed'),(os.getpid(),101,'stale'),(os.getpid(),5,'active')]:
                file.write_text(json.dumps({'updated_at':(datetime.now(timezone.utc)-timedelta(seconds=age)).isoformat(),
                                            'child_pid':pid,'health_verified':True}))
                self.assertEqual(settings.service_status()['monitor'],expected)

    def test_status_never_starts_a_process(self):
        with patch.object(launcher,'healthy',return_value=False),patch.object(launcher.subprocess,'Popen') as launch:
            self.assertEqual(launcher.main(['--port','8011','--status']),1)
            launch.assert_not_called()

    def test_port_validation(self):
        for value in ('0', '-1', '65536', 'foo', '8012.5'):
            with self.assertRaises(argparse.ArgumentTypeError):
                settings.parse_port(value)
        self.assertEqual(settings.parse_port('8012'), 8012)

    def test_listening_port_is_unavailable(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen()
            self.assertFalse(settings.port_available(listener.getsockname()[1]))

    def test_wildcard_listener_cannot_be_shadowed_on_macos(self):
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(('0.0.0.0', 0))
            listener.listen()
            self.assertFalse(settings.port_available(listener.getsockname()[1]))

    def test_auto_port_skips_other_application(self):
        with patch.object(launcher, 'running_port', return_value=None), \
             patch.object(launcher, 'healthy', return_value=False), \
             patch.object(launcher, 'port_available', side_effect=lambda port: port == 8012):
            self.assertEqual(launcher.choose_port(), 8012)
            with self.assertRaisesRegex(RuntimeError, '8011 is occupied'):
                launcher.choose_port(8011)

    def test_auto_port_exhaustion_is_explicit(self):
        with patch.object(launcher, 'running_port', return_value=None), \
             patch.object(launcher, 'healthy', return_value=False), \
             patch.object(launcher, 'port_available', return_value=False):
            with self.assertRaisesRegex(RuntimeError, '8011-8020'):
                launcher.choose_port()

    def test_repeated_launch_reuses_existing_port(self):
        with patch.object(launcher, 'running_port', return_value=8012), \
             patch.object(launcher, 'STOP') as stop:
            stop.exists.return_value = False
            self.assertEqual(launcher.choose_port(), 8012)
            with self.assertRaisesRegex(RuntimeError, 'already running'):
                launcher.choose_port(8013)

    def test_stopping_service_is_not_reported_as_ready(self):
        with patch.object(launcher, 'running_port', return_value=8012), \
             patch.object(launcher, 'STOP') as stop:
            stop.exists.return_value = True
            with self.assertRaisesRegex(RuntimeError, 'still stopping'):
                launcher.choose_port()

    def test_saved_port_requires_successful_health_check(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / 'state.json'
            state.write_text(json.dumps({'port': 8012}))
            with patch.object(launcher, 'STATE', state), patch.object(launcher, 'healthy', return_value=True):
                self.assertEqual(launcher.running_port(), 8012)
            with patch.object(launcher, 'STATE', state), patch.object(launcher, 'healthy', return_value=False):
                self.assertIsNone(launcher.running_port())
            state.write_text('invalid json')
            with patch.object(launcher, 'STATE', state):
                self.assertIsNone(launcher.running_port())

    @unittest.skipIf(os.name == 'nt', 'POSIX launch flags')
    def test_posix_background_does_not_use_windows_constants(self):
        self.assertEqual(launcher.background_options(), {'start_new_session': True})

    def test_windows_background_keeps_detached_flags(self):
        with patch.object(launcher.os, 'name', 'nt'), \
             patch.object(launcher.subprocess, 'DETACHED_PROCESS', 8, create=True), \
             patch.object(launcher.subprocess, 'CREATE_NEW_PROCESS_GROUP', 512, create=True), \
             patch.object(launcher.subprocess, 'CREATE_BREAKAWAY_FROM_JOB', 16777216, create=True):
            self.assertEqual(launcher.background_options(), {'creationflags': 8 | 512 | 16777216})

    def test_foreground_refuses_occupied_port_before_app_import(self):
        with patch.object(run_idos, 'port_available', return_value=False), contextlib.redirect_stderr(io.StringIO()) as output:
            self.assertEqual(run_idos.main(['--port', '8011']), 1)
        self.assertIn('8011 is occupied', output.getvalue())

    def test_explicit_env_port_is_forwarded(self):
        with patch.dict(os.environ, {'IDOS_PORT': '8012'}), \
             patch.object(launcher, 'choose_port', return_value=8012) as select, \
             patch.object(launcher, 'healthy', return_value=True), \
             patch.object(launcher, 'show_ready'):
            self.assertEqual(launcher.main([]), 0)
            select.assert_called_once_with(8012)

    def test_configured_origin_is_allowed_and_unrelated_origins_rejected(self):
        from fastapi import HTTPException
        from starlette.requests import Request
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from discovery_api import require_local_origin
        def request(origin):
            return Request({'type': 'http', 'headers': [(b'origin', origin.encode())]})
        with patch.dict(os.environ, {'IDOS_PORT': '8012'}):
            for origin in ('http://127.0.0.1:8012', 'http://localhost:8012'):
                self.assertIn(origin, settings.local_origins())
                require_local_origin(request(origin))
            for origin in ('https://evil.example', 'http://localhost:9999', 'http://127.0.0.1.evil.example:8012'):
                with self.assertRaises(HTTPException):
                    require_local_origin(request(origin))


if __name__ == '__main__':
    unittest.main()
