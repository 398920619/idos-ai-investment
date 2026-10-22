"""Bounded subprocess target for the unchanged legacy data provider."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import data_provider
from data_bridge import clean

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        result = clean(data_provider.get_stock_data(sys.argv[1], force_mode="live"))
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    except Exception as exc:
        print(json.dumps({'error':str(exc) if isinstance(exc,ValueError) else type(exc).__name__,'stage':'原数据供应器','retryable':True},ensure_ascii=False))
        sys.exit(1)
