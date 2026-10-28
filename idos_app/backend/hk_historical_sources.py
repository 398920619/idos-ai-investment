"""Manually checked ORIGINAL annual filings, never later comparative columns.

Page numbers are PDF (one-based). Amounts below are units, not millions. Tencent
financial summaries are RMB million; issued-share tables explicitly use shares.
Publication dates come from HKEX publication letters / release-time records, not
board dates, year-end dates or the upload path. Reviewed 2026-10-26.
"""
TENCENT = [
    dict(year=2022, published_at='2023-04-06', dps=2.40, page=214,
         revenue=554552000000, net_income=188243000000, issued_shares=9568738935, shares_page=245,
         hash='ea8beff1ed60f54eb4cd9981e37ed299ef9aeac1a0b4c476d736a15a02d3932b',
         url='https://static.www.tencent.com/uploads/2023/04/06/214dce4c5312264800b20cfab64861ba.pdf',
         publication_source='https://www1.hkexnews.hk/listedco/listconews/sehk/2023/0406/2023040601880.pdf',
         publication_hash='3b7f9b6d825b7773536833821e2e310c58bd52fb5da0203ebcc461939fcb67d2'),
    dict(year=2023, published_at='2024-04-08', dps=3.40, page=213,
         revenue=609015000000, net_income=115216000000, issued_shares=9482992820, shares_page=243,
         hash='d0b8d92df84a2b71ec1b9c86aaa3453775366bd791e3e52820d405f6c28d307d',
         url='https://www1.hkexnews.hk/listedco/listconews/sehk/2024/0408/2024040801822.pdf',
         publication_source='https://www1.hkexnews.hk/listedco/listconews/sehk/2024/0408/2024040801854.pdf',
         publication_hash='850f6f6d0e37b9237d35bae0695bd9338a3d386930bcaf16d4074913e8157a73'),
    dict(year=2024, published_at='2025-04-08', published_time_hk='17:02', dps=4.50, page=206,
         revenue=660257000000, net_income=194073000000, issued_shares=9224914953, shares_page=236,
         hash='95b0652da8294527d150a56a9de293627b53e73b4a4c21202c153ea6eb4e9134',
         url='https://www.hkexnews.hk/listedco/listconews/sehk/2025/0408/2025040800667.pdf',
         publication_source='https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=EN&market=SEHK&stockId=1000194659&category=0&from=20250401&to=20250430&searchType=0'),
    dict(year=2025, published_at='2026-04-09', published_time_hk='17:21', dps=5.30, page=214,
         revenue=751766000000, net_income=224842000000, issued_shares=9120235999, shares_page=244,
         hash='2a7547168077c3d9994af673125e77612e8656bc0f17ad189371d7e4088f4e98',
         url='https://static.www.tencent.com/uploads/2026/04/09/62d786fcf3d3c8cb7e54791ee95439ac.pdf',
         publication_source='https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=EN&market=SEHK&stockId=1000194659&category=0&from=20260401&to=20260430&searchType=0'),
]


# Fiscal years end in March. Current-year columns of each ORIGINAL report.
# Ordinary-share regular USD dividends only; ADS and one-off distributions are
# recorded separately and never used as recurring DDM cash flows. Reviewed 2026-10-27.
ALIBABA = [
    dict(year=2024, report_date='2024-03-31', published_at='2024-05-23',
         revenue=941168000000, net_income=80009000000, financial_summary_page=254,
         issued_shares=19469126956, shares_page=257, dps=.125, special_dps=.0825, page=329,
         hash='ba12844dd05ffa6e8fd26d978e059528b0f55c3935fff66139803b26e4749c51',
         url='https://www.hkexnews.hk/listedco/listconews/sehk/2024/0523/2024052301569.pdf',
         publication_source='https://www.sec.gov/Archives/edgar/data/1577552/000119312524145954/d842337d6k.htm'),
    dict(year=2025, report_date='2025-03-31', published_at='2025-06-26',
         revenue=996347000000, net_income=130109000000, financial_summary_page=54,
         issued_shares=18474235708, shares_page=57, dps=.13125, special_dps=.11875, page=121,
         hash='c3d80fc23a5d036f629168f71dc1f3ae04e1aed9b95cd4b03d55d5e45bab361c',
         url='https://www.hkexnews.hk/listedco/listconews/sehk/2025/0626/2025062601784.pdf'),
    dict(year=2026, report_date='2026-03-31', published_at='2026-06-18',
         revenue=1023670000000, net_income=103592000000, financial_summary_page=183,
         issued_shares=18580374278, shares_page=186, dps=.13125, page=258,
         hash='cfd546af210e57bbf687c4c34eba6826fa61b6cf2c4c54638a703c1d74ed4cc7',
         url='https://www.hkexnews.hk/listedco/listconews/sehk/2026/0618/2026061800844.pdf',
         publication_source='https://www.sec.gov/Archives/edgar/data/1577552/000119312526274928/d133513d6k.htm'),
]
for disclosure in ALIBABA:
    disclosure.update(dividend_currency='USD', dividend_kind='已宣告常规年度现金股息',
        basis='原始年度披露的常规现金股息，单位为美元/普通股；每ADS代表8股，未使用ADS金额。一次性特别股息不纳入持续DDM。以本份完整年度文件的公开日保守确定可知时点，不提前到股息宣告日。')
