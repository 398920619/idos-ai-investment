"""Local preview, standard library only. Run: python server.py; open / ."""
import json
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent / "backend"))
from sample_data import SAMPLE_STOCKS
from engine import evaluate, radar
from data_bridge import stock_list, load_stock


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, content_type="application/json; charset=utf-8"):
        content = json.dumps(body, ensure_ascii=False, allow_nan=False).encode() if isinstance(body, (dict, list)) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/radar":
            result = radar(list(SAMPLE_STOCKS.values()), limit=30)
            result["generated_at"] = datetime.now(timezone.utc).isoformat()
            return self.send(200, result)
        if path == "/api/stocks":
            return self.send(200, stock_list())
        if path == "/api/stock":
            query = parse_qs(urlparse(self.path).query)
            try:
                return self.send(200, load_stock(query.get("query", ["601939"])[0], query.get("mode", ["auto"])[0], query.get("refresh", ["0"])[0] == "1"))
            except ValueError as exc:
                return self.send(400, {"error": str(exc)})
        files = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in files:
            filename, mime = files[path]
            return self.send(200, (BASE / filename).read_bytes(), mime)
        self.send(404, {"error": "页面不存在"})

    def do_POST(self):
        if self.path != "/api/valuation":
            return self.send(404, {"error": "接口不存在"})
        # Calculations never write into the original application.
        origin = self.headers.get("Origin")
        if origin and origin not in ("http://127.0.0.1:8011", "http://localhost:8011"):
            return self.send(403, {"error": "仅允许本地预览页面请求"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise ValueError("请求大小须为 1–65536 字节")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict) or not isinstance(body.get("stock"), dict):
                raise ValueError("需要 stock 对象")
            for key in ("assumptions", "channel"):
                if key in body and not isinstance(body[key], dict):
                    raise ValueError(f"{key} 必须为对象")
            return self.send(200, evaluate(body["stock"], body.get("assumptions"), body.get("channel")))
        except (ValueError, TypeError, OverflowError) as exc:
            return self.send(400, {"error": str(exc)})


if __name__ == "__main__":
    sys.path.insert(0, str(BASE.parent))
    from run_idos import main
    main()
