"""Explicit live smoke check of the original API and upgraded valuations."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from data_bridge import load_stock
from engine import evaluate


def verify(code):
    stock = load_stock(code, mode="live", refresh=True)
    result = evaluate(stock, stock["default_assumptions"])
    path = Path(__file__).parent / "cache" / f"verified-{code}.json"
    path.write_text(json.dumps({"stock":stock,"result":result}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"code":code,"source":stock["data_source"],"price":stock.get("price"),"as_of":stock.get("as_of"),"report_date":stock.get("report_date"),"fcf":stock.get("fcf"),"dps":stock.get("dps"),"net_debt":stock.get("net_debt"),"models":[{"model":m["model"],"value":m["value"],"reason":m.get("reason")} for m in result["models"]]}


if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(verify, ["601939","600519"]):
            print(json.dumps(result, ensure_ascii=True), flush=True)
