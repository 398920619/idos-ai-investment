"""Isolated, bounded-by-parent public news retrieval; no financial-field writes."""
import json,sys
sys.stdout.reconfigure(encoding='utf-8')
try:
    import akshare as ak
    rows=ak.stock_news_em(symbol=sys.argv[1]).head(10).to_dict('records')
    print(json.dumps(rows,ensure_ascii=False,default=str))
except Exception as exc:
    print(json.dumps({'error':type(exc).__name__}));sys.exit(1)
