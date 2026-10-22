"""Bounded restart of this launcher's own local API child; no Windows autostart."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parent
STATE=ROOT/'upgrade/cache/service-state.json'
STOP=ROOT/'upgrade/cache/service-stop.request'
LOCK=ROOT/'upgrade/cache/service-supervisor.lock'


def restart_delay(exits,now):
    recent=[stamp for stamp in exits if now-stamp<600]
    if len(recent)>=5:return None
    return min(30,2**max(0,len(recent)-1))


def state(status,**extra):
    payload={'status':status,'updated_at':datetime.now(timezone.utc).isoformat(),'supervisor_pid':os.getpid(),**extra}
    temp=STATE.with_suffix('.tmp');temp.write_text(json.dumps(payload),encoding='utf-8');temp.replace(STATE)


def main():
    STATE.parent.mkdir(parents=True,exist_ok=True)
    if '--stop' in sys.argv:
        STOP.write_text('stop',encoding='utf-8');print('Local service stop requested.');return 0
    import msvcrt
    with LOCK.open('a+b') as lock:
        lock.seek(0)
        if not lock.read(1):lock.write(b'0');lock.flush()
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            print('IDOS supervisor already active.',flush=True);return 0
        STOP.unlink(missing_ok=True)
        exits=[];child=None
        try:
            while not STOP.exists():
                child=subprocess.Popen([sys.executable,'-u',str(ROOT/'run_idos.py'),'--supervised'],cwd=ROOT,
                    stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
                state('process_running',child_pid=child.pid,health_verified=False)
                print('IDOS child started: '+str(child.pid),flush=True)
                while child.poll() is None and not STOP.exists():time.sleep(1)
                if STOP.exists():
                    try:child.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True)
                        child.wait(timeout=5)
                    state('stopped',child_pid=child.pid,reason='Requested local stop');return 0
                code=child.returncode;now=time.monotonic();exits=[x for x in exits if now-x<600]+[now]
                delay=restart_delay(exits,now)
                print('IDOS child exited: '+str(code)+'; restart delay: '+str(delay),flush=True)
                if delay is None:
                    state('failed',exit_code=code,reason='Five exits within ten minutes; restart stopped');return 1
                state('restarting',exit_code=code,restart_in_seconds=delay)
                deadline=time.monotonic()+delay
                while time.monotonic()<deadline and not STOP.exists():time.sleep(.25)
            state('stopped',reason='Requested local stop');return 0
        finally:
            if child is not None and child.poll() is None:child.terminate()
            lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


if __name__=='__main__':raise SystemExit(main())
