"""One service for discovery, industry models and the original analysis tools."""
import argparse
import os
import sys
from pathlib import Path
from service_config import DEFAULT_PORT, parse_port, port_available, service_url
sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=parse_port, default=os.environ.get('IDOS_PORT', str(DEFAULT_PORT)))
    parser.add_argument('--supervised', action='store_true')
    args = parser.parse_args(argv)
    if not port_available(args.port):
        print(f'Port {args.port} is occupied. Use --port with a free port, or run start_background.py to select one automatically.', file=sys.stderr)
        return 1
    # Set this before importing the app so its CORS/origin policy uses this port.
    os.environ['IDOS_PORT'] = str(args.port)
    os.environ['IDOS_SUPERVISED'] = '1' if args.supervised else '0'
    import uvicorn
    from main import app
    print(f"Starting IDOS: {service_url(args.port)}/analysis", flush=True)
    server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=args.port))
    if args.supervised:
        import threading,time
        stop=Path(__file__).resolve().parent/'upgrade/cache/service-stop.request'
        def watch_stop():
            while not server.should_exit:
                if stop.exists():server.should_exit=True;return
                time.sleep(1)
        threading.Thread(target=watch_stop,daemon=True).start()
    server.run()


if __name__ == "__main__":
    raise SystemExit(main())
