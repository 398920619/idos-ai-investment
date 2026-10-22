"""Start the local service without a console window or PowerShell policy changes."""
import json
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parent
URL = 'http://127.0.0.1:8011'
OPENER = build_opener(ProxyHandler({}))


def healthy():
    try:
        with OPENER.open(URL + '/api/health', timeout=2) as response:
            status = json.load(response)
        with OPENER.open(URL + '/analysis', timeout=2) as response:
            page = response.read().decode('utf-8')
        return status.get('status') == 'ok' and 'IDOS' in page
    except Exception:
        return False


def main():
    if healthy():
        print('IDOS is already running: ' + URL + '/analysis')
        return 0
    try:
        with socket.create_connection(('127.0.0.1', 8011), timeout=1):
            print('Port 8011 is occupied. No process was stopped.')
            return 1
    except OSError:
        pass
    logs = ROOT / 'upgrade' / 'cache' / 'service-logs'
    logs.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    error_log = logs / (stamp + '.stderr.log')
    with (logs / (stamp + '.stdout.log')).open('ab') as out, error_log.open('ab') as err:
        process = subprocess.Popen(
            [sys.executable, '-u', str(ROOT / 'service_supervisor.py')], cwd=ROOT,
            stdin=subprocess.DEVNULL, stdout=out, stderr=err, close_fds=True,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_BREAKAWAY_FROM_JOB)
    for _ in range(30):
        if healthy():
            print('IDOS is running in the background: ' + URL + '/analysis')
            print('Bounded process-exit recovery is active; Windows restart still requires this launcher.')
            print('You can close this window. Run this launcher again after restarting Windows.')
            return 0
        if process.poll() is not None:
            break
        time.sleep(.5)
    print('Service did not become ready. Check: ' + str(error_log))
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
