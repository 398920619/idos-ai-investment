"""Bounded restart of the local API child. Windows login setup is separate."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from service_config import DEFAULT_PORT, parse_port

ROOT = Path(__file__).resolve().parent
STATE = ROOT / 'upgrade/cache/service-state.json'
STOP = ROOT / 'upgrade/cache/service-stop.request'
LOCK = ROOT / 'upgrade/cache/service-supervisor.lock'


def restart_delay(exits, now):
    recent = [stamp for stamp in exits if now - stamp < 600]
    if len(recent) >= 5:
        return None
    return min(30, 2 ** max(0, len(recent) - 1))


def state(status, port=DEFAULT_PORT, **extra):
    payload = {
        'status': status,
        'updated_at': datetime.now(timezone.utc).isoformat(),
        'supervisor_pid': os.getpid(),
        'port': port,
        'url': f'http://127.0.0.1:{port}',
        **extra,
    }
    temp = STATE.with_suffix('.tmp')
    try:
        temp.write_text(json.dumps(payload), encoding='utf-8')
        temp.replace(STATE)
    except OSError as exc:
        # A file reader or virus scanner can briefly block replacement on Windows.
        print(f'Could not write service status: {exc}', file=sys.stderr, flush=True)


@contextmanager
def service_lock():
    """One supervisor per checkout, released by the OS if the process exits."""
    with LOCK.open('a+b') as lock:
        if os.name == 'nt':
            import msvcrt
            # Windows forbids even reading a byte locked by a competing process.
            if lock.seek(0, 2) == 0:
                lock.write(b'0')
                lock.flush()
            lock.seek(0)
            acquire = lambda: msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            release = lambda: msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            acquire = lambda: fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            release = lambda: fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        try:
            acquire()
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            lock.seek(0)
            release()


def child_options():
    if os.name == 'nt':
        return {'creationflags': subprocess.CREATE_NO_WINDOW}
    # Cleanup must only target the group created for this API child.
    return {'start_new_session': True}


def stop_child(child, grace=15):
    """Allow the stop-file watcher to exit, then clean up only our own child."""
    if child.poll() is not None:
        return
    if grace:
        try:
            child.wait(timeout=grace)
            return
        except subprocess.TimeoutExpired:
            pass
    if os.name == 'nt':
        subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'],
                       capture_output=True)
    else:
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name == 'nt':
            child.kill()
        else:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        child.wait(timeout=5)


def wait_for_stop(timeout=30):
    """The lock is released only after the supervisor has reaped its child."""
    deadline = time.monotonic() + timeout
    while True:
        with service_lock() as acquired:
            if acquired:
                return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        time.sleep(min(.25, remaining))


def watch_child(child,port):
    """A live process can outlast its HTTP server while worker threads finish."""
    from start_background import healthy
    started=time.monotonic();next_probe=started+5;failures=0;next_heartbeat=started
    while child.poll() is None and not STOP.exists():
        time.sleep(1)
        current=time.monotonic()
        if current<next_probe:continue
        next_probe=current+10
        if healthy(port):
            if failures or current>=next_heartbeat:
                state('process_running',port=port,child_pid=child.pid,health_verified=True)
                next_heartbeat=current+60
            failures=0
        elif current-started>=30:
            failures+=1
            if failures>=3:
                state('unresponsive',port=port,child_pid=child.pid,health_verified=False,
                      reason='Three failed HTTP checks after startup grace; restarting managed child')
                stop_child(child,grace=0)
                return


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=parse_port,
                        default=os.environ.get('IDOS_PORT', str(DEFAULT_PORT)))
    parser.add_argument('--stop', action='store_true')
    args = parser.parse_args(argv)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    if args.stop:
        STOP.write_text('stop', encoding='utf-8')
        print('Local service stop requested.', flush=True)
        if wait_for_stop():
            print('Local service stopped.', flush=True)
            return 0
        print('The local service is still stopping. Check the service logs before restarting.',
              file=sys.stderr)
        return 1
    with service_lock() as acquired:
        if not acquired:
            print('IDOS supervisor already active.', flush=True)
            return 0
        STOP.unlink(missing_ok=True)
        exits = []
        child = None
        try:
            while not STOP.exists():
                try:
                    child = subprocess.Popen(
                        [sys.executable, '-u', str(ROOT / 'run_idos.py'),
                         '--supervised', '--port', str(args.port)],
                        cwd=ROOT, stdin=subprocess.DEVNULL, **child_options())
                except OSError as exc:
                    state('failed', port=args.port, reason=f'Cannot start API process: {exc}')
                    return 1
                state('process_running', port=args.port, child_pid=child.pid,
                      health_verified=False)
                print('IDOS child started: ' + str(child.pid), flush=True)
                watch_child(child,args.port)
                if STOP.exists():
                    stop_child(child)
                    state('stopped', port=args.port, child_pid=child.pid,
                          reason='Requested local stop')
                    return 0
                code = child.returncode
                now = time.monotonic()
                exits = [x for x in exits if now - x < 600] + [now]
                delay = restart_delay(exits, now)
                print(f'IDOS child exited: {code}; restart delay: {delay}', flush=True)
                if delay is None:
                    state('failed', port=args.port, exit_code=code,
                          reason='Five exits within ten minutes; restart stopped')
                    return 1
                state('restarting', port=args.port, exit_code=code,
                      restart_in_seconds=delay)
                deadline = time.monotonic() + delay
                while time.monotonic() < deadline and not STOP.exists():
                    time.sleep(.25)
            state('stopped', port=args.port, reason='Requested local stop')
            return 0
        finally:
            if child is not None:
                stop_child(child, grace=0)


if __name__ == '__main__':
    raise SystemExit(main())
