"""离线样例数据（当 AKShare / yfinance 网络不可用时使用，便于演示与本地联调）。
数据为近似真实值的静态样本，仅用于研究演示，非实时行情。
单位：A股为人民币(CNY)，港股为港币(HKD)，美股为美元(USD)。
"""

SAMPLE_STOCKS = {
    # ---------------- A 股 ----------------
    "600519": {
        "code": "600519", "name": "贵州茅台", "market": "A", "currency": "CNY",
        "financial_currency": "CNY", "report_date": "2025-12-31",
        "price": 1680.0, "shares": 1.256e9, "fcf": 70.0e9, "fcff": 70.0e9, "dps": 30.0,
        "payout_ratio": 0.52, "roe": 30.0, "net_debt": -50.0e9,  # 净现金
        "sector": "白酒/消费", "is_financial": False,
        "revenue": 150.0e9, "net_income": 75.0e9, "ebitda": 103.0e9,
        "equity": 250.0e9, "total_assets": 295.0e9, "total_liab": 45.0e9,
        "eps": 59.7134,
        "note": "高ROE、高分红、净现金，DDM/DCF皆适用",
    },
    "000858": {
        "code": "000858", "name": "五粮液", "market": "A", "currency": "CNY",
        "price": 145.0, "shares": 3.88e9, "fcf": 28.0e9, "dps": 4.6,
        "payout_ratio": 0.50, "roe": 22.0, "net_debt": -10.0e9,
        "sector": "白酒/消费", "is_financial": False,
        "revenue": 83.0e9, "net_income": 30.0e9,
        "note": "消费龙头，分红稳定",
    },
    "300750": {
        "code": "300750", "name": "宁德时代", "market": "A", "currency": "CNY",
        "price": 210.0, "shares": 4.40e9, "fcf": 35.0e9, "dps": 5.0,
        "payout_ratio": 0.20, "roe": 18.0, "net_debt": 20.0e9,
        "sector": "新能源/电池", "is_financial": False,
        "revenue": 380.0e9, "net_income": 45.0e9,
        "note": "高成长低分红，适用DCF",
    },
    "600036": {
        "code": "600036", "name": "招商银行", "market": "A", "currency": "CNY",
        "price": 38.0, "shares": 25.2e9, "fcf": None, "dps": 1.97,
        "payout_ratio": 0.33, "roe": 15.0, "net_debt": None,
        "sector": "银行", "is_financial": True,
        "revenue": 340.0e9, "net_income": 150.0e9,
        "note": "金融机构，DCF/DDM不适用，建议用PB/分红率框架",
    },
    "601318": {
        "code": "601318", "name": "中国平安", "market": "A", "currency": "CNY",
        "price": 52.0, "shares": 18.2e9, "fcf": None, "dps": 2.43,
        "payout_ratio": 0.40, "roe": 11.0, "net_debt": None,
        "sector": "保险", "is_financial": True,
        "revenue": 1100.0e9, "net_income": 110.0e9,
        "note": "金融机构，DCF/DDM不适用，建议用内含价值/EV框架",
    },
    # ---------------- 港股 ----------------
    "00700": {
        "code": "00700", "name": "腾讯控股", "market": "HK", "currency": "HKD",
        "price": 420.0, "shares": 9.20e9, "fcf": 180.0e9, "dps": 4.0,
        "payout_ratio": 0.25, "roe": 16.0, "net_debt": 30.0e9,
        "sector": "互联网/平台", "is_financial": False,
        "revenue": 660.0e9, "net_income": 190.0e9,
        "note": "高FCF低分红成长型，适用DCF",
    },
    "03690": {
        "code": "03690", "name": "美团-W", "market": "HK", "currency": "HKD",
        "price": 130.0, "shares": 6.10e9, "fcf": 25.0e9, "dps": 0.0,
        "payout_ratio": 0.0, "roe": 12.0, "net_debt": -20.0e9,
        "sector": "互联网/本地生活", "is_financial": False,
        "revenue": 280.0e9, "net_income": 25.0e9,
        "note": "不分红，纯DCF；当前分红率为0",
    },
    "00939": {
        "code": "00939", "name": "建设银行", "market": "HK", "currency": "HKD",
        "price": 7.2, "shares": 250.0e9, "fcf": None, "dps": 0.45,
        "payout_ratio": 0.30, "roe": 11.0, "net_debt": None,
        "sector": "银行", "is_financial": True,
        "revenue": 800.0e9, "net_income": 330.0e9,
        "note": "金融机构，DCF/DDM不适用，建议用PB/股息率框架",
    },
    "601006": {
        "code": "601006", "name": "大秦铁路", "market": "A", "currency": "CNY",
        "price": 6.5, "shares": 14.8e9, "fcf": 12.0e9, "dps": 0.48,
        "payout_ratio": 0.60, "roe": 10.0, "net_debt": 5.0e9,
        "sector": "公用事业/铁路", "is_financial": False,
        "revenue": 75.0e9, "net_income": 12.0e9,
        "note": "高股息率(≈7%) defensive，DDM 适用，演示低估(绿)情形",
    },

    # ---------------- 美股（演示样本，USD）----------------
    "AAPL": {
        "code": "AAPL", "name": "苹果公司 Apple", "market": "US", "currency": "USD",
        "price": 190.0, "shares": 15.4e9, "fcf": 100.0e9, "dps": 1.0,
        "payout_ratio": 0.15, "roe": 150.0, "net_debt": 50.0e9,
        "sector": "消费电子/科技", "is_financial": False,
        "revenue": 385.0e9, "net_income": 95.0e9,
        "note": "高 FCF、低分红、超高 ROE（回购推高），适用 DCF",
    },
    "MSFT": {
        "code": "MSFT", "name": "微软 Microsoft", "market": "US", "currency": "USD",
        "price": 420.0, "shares": 7.4e9, "fcf": 65.0e9, "dps": 3.0,
        "payout_ratio": 0.25, "roe": 35.0, "net_debt": -20.0e9,
        "sector": "软件/云计算", "is_financial": False,
        "revenue": 240.0e9, "net_income": 85.0e9,
        "note": "净现金、高 FCF 成长，适用 DCF",
    },
    "TSLA": {
        "code": "TSLA", "name": "特斯拉 Tesla", "market": "US", "currency": "USD",
        "price": 250.0, "shares": 3.2e9, "fcf": 5.0e9, "dps": 0.0,
        "payout_ratio": 0.0, "roe": 10.0, "net_debt": 5.0e9,
        "sector": "汽车/新能源", "is_financial": False,
        "revenue": 95.0e9, "net_income": 10.0e9,
        "note": "不分红、周期性强，纯 DCF；演示高波动情形",
    },
}


def get_sample(code: str):
    return SAMPLE_STOCKS.get(code)


def list_samples():
    return [{"code": k, "name": v["name"], "market": v["market"]} for k, v in SAMPLE_STOCKS.items()]
