"""One service for discovery, industry models and the original analysis tools."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))


def main():
    import uvicorn
    from main import app
    print("IDOS http://127.0.0.1:8011/ | analysis: /analysis", flush=True)
    server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8011))
    if '--supervised' in sys.argv:
        import threading,time
        stop=Path(__file__).resolve().parent/'upgrade/cache/service-stop.request'
        def watch_stop():
            while not server.should_exit:
                if stop.exists():server.should_exit=True;return
                time.sleep(1)
        threading.Thread(target=watch_stop,daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
