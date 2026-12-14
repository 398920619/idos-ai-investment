"""Start the local service in the background on Windows, macOS or Linux."""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from urllib.request import build_opener, ProxyHandler

from service_config import DEFAULT_PORT, ROOT, parse_port, port_available, service_url

OPENER = build_opener(ProxyHandler({}))
STATE = ROOT / 'upgrade/cache/service-state.json'
STOP = ROOT / 'upgrade/cache/service-stop.request'


def healthy(port):
    url = service_url(port)
    try:
        with OPENER.open(url + '/api/health', timeout=2) as response:
            status = json.load(response)
        with OPENER.open(url + '/analysis', timeout=2) as response:
            page = response.read().decode('utf-8')
        return status.get('status') == 'ok' and 'IDOS' in page
    except Exception:
        return False


def running_port():
    """Reuse this checkout's service, including a previously selected fallback port."""
    try:
        port = parse_port(json.loads(STATE.read_text(encoding='utf-8'))['port'])
        return port if healthy(port) else None
    except (OSError, ValueError, KeyError, TypeError, argparse.ArgumentTypeError):
        return None


def choose_port(requested=None):
    active = running_port()
    if active is not None and STOP.exists():
        raise RuntimeError('IDOS is still stopping. Wait for the stop command to finish, then launch again.')
    if requested is not None:
        if active is not None and active != requested:
            raise RuntimeError(f'IDOS is already running at {service_url(active)}/analysis. Stop it before changing the port.')
        if healthy(requested) or port_available(requested):
            return requested
        raise RuntimeError(f'Port {requested} is occupied. Choose another --port, or omit --port for automatic selection.')
    if active is not None:
        return active
    for port in range(DEFAULT_PORT, DEFAULT_PORT + 10):
        if healthy(port) or port_available(port):
            return port
    raise RuntimeError(f'Ports {DEFAULT_PORT}-{DEFAULT_PORT + 9} are occupied. Choose a free port with --port.')


def background_options():
    if os.name == 'nt':
        return {'creationflags': subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_BREAKAWAY_FROM_JOB}
    return {'start_new_session': True}


def show_ready(port, open_browser=False):
    url = service_url(port) + '/analysis'
    print('IDOS is running in the background: ' + url)
    print('You can close this window. Running this launcher again reuses the active service.')
    if open_browser:
        import webbrowser
        webbrowser.open(url)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=parse_port, default=os.environ.get('IDOS_PORT'))
    parser.add_argument('--open', action='store_true', help='Open the analysis page after the health check succeeds')
    parser.add_argument('--status', action='store_true', help='Check the local API and page without starting anything')
    args = parser.parse_args(argv)
    if args.status:
        port = args.port or running_port() or DEFAULT_PORT
        ok = healthy(port)
        print(json.dumps({'reachable': ok, 'url': service_url(port) + '/analysis'}))
        return 0 if ok else 1
    try:
        port = choose_port(args.port)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.port is None and port != DEFAULT_PORT:
        print(f'Using port {port}; the default port {DEFAULT_PORT} is unavailable or an existing IDOS service was found.')
    if healthy(port):
        show_ready(port, args.open)
        return 0
    logs = ROOT / 'upgrade/cache/service-logs'
    logs.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    error_log = logs / (stamp + '.stderr.log')
    with (logs / (stamp + '.stdout.log')).open('ab') as out, error_log.open('ab') as err:
        process = subprocess.Popen(
            [sys.executable, '-u', str(ROOT / 'service_supervisor.py'), '--port', str(port)], cwd=ROOT,
            stdin=subprocess.DEVNULL, stdout=out, stderr=err, close_fds=True,
            **background_options())
    for _ in range(60):
        if healthy(port):
            show_ready(port, args.open)
            return 0
        # A concurrent launcher can lose the single-instance lock and exit 0;
        # keep waiting for the winning supervisor to finish starting the app.
        if process.poll() not in (None, 0):
            break
        time.sleep(.5)
    print('Service did not become ready. Check: ' + str(error_log), file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
