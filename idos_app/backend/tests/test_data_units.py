"""紫金矿业 2025 财报回归：来源为新浪原始行及公司 2025 业绩公告。
股本金额 2,658,973,314 元不同于 26,589,733,140 股。
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import data_provider as d
import valuation
import enhancements

class DataUnitTests(unittest.TestCase):
    def make_source(self):
        pl=pd.DataFrame([{'报告日':'20251231','净利润':63822189587,'归属于母公司所有者的净利润':51777327785,'基本每股收益':1.95,'营业收入':349079082852}])
        cf=pd.DataFrame([{'报告日':'20251231','经营活动产生的现金流量净额':75429516296,'购建固定资产、无形资产和其他长期资产所支付的现金':30982297763}])
        bs=pd.DataFrame([{'报告日':'20251231','流动负债合计':129480423573,'负债合计':263982621036,'实收资本(或股本)':2658973314,'归属于母公司股东权益合计':185541965085,'货币资金':65576737700,'短期借款':32353609318,'长期借款':58504325968,'应付债券':47362357176,'租赁负债':279947897,'一年内到期的非流动负债':25992525812}])
        ak=Mock()
        ak.stock_financial_report_sina.side_effect=lambda stock,symbol:{'利润表':pl,'现金流量表':cf,'资产负债表':bs}[symbol]
        ak.stock_zh_a_gbjg_em.return_value=pd.DataFrame([{'变更日期':'2025-12-18','总股本':26589733140}])
        self.enterContext(patch.object(d, '_a_share_table', side_effect=lambda code:ak.stock_zh_a_gbjg_em(symbol=code)))
        ak.stock_individual_info_em.return_value=pd.DataFrame()
        ak.stock_dividend_cninfo.return_value=pd.DataFrame([
            {'报告时间':'2025半年报','派息比例':2.2,'除权日':'2025-09-30'},
            {'报告时间':'2025年报','派息比例':3.8,'除权日':'2026-06-26'},
            {'报告时间':'2026一季报','派息比例':4.2,'除权日':'2026-08-21'}])
        return ak,cf

    def test_zijin_units_and_accounting(self):
        ak,_=self.make_source()
        with patch.object(d,'_lazy_akshare',return_value=ak):s=d.fetch_a_fundamentals('601899')
        self.assertEqual(s['shares'],26589733140)
        self.assertEqual(s['share_capital_cny'],2658973314)
        self.assertEqual(s['net_income'],51777327785)
        self.assertEqual(s['total_liab'],263982621036)
        self.assertEqual(s['fcf'],44447218533)
        self.assertAlmostEqual(s['fcf']/s['shares'],1.67159,places=4)
        self.assertEqual(s['net_debt'],103276634446)
        self.assertEqual(s['cash'],65576737700)
        self.assertEqual(s['cash_for_debt_bridge'],61216131725)
        self.assertAlmostEqual(s['dps'],.6)
        r=valuation.run_valuation({**s,'price':34.11})
        self.assertLess(r['dcf']['inputs']['fcf0_per_share'],2)

    def test_zijin_depreciation_total_reconciles_investment_property_without_double_counting(self):
        values={'REPORT_DATE':'2025-12-31','FA_IR_DEPR':12272132815,
                'OILGAS_BIOLOGY_DEPR':12211778512,'IR_DEPR':60354303,
                'IA_AMORTIZE':3731976200,'LPE_AMORTIZE':462020353,'USERIGHT_ASSET_AMORTIZE':211598222,
                'NETPROFIT':63822189587,'NETCASH_OPERATE':75429516296}
        for investment,expected in [(60354303,16677727590),(None,None),(10,None)]:
            with self.subTest(investment=investment):
                ak,_=self.make_source()
                ak.stock_cash_flow_sheet_by_yearly_em.return_value=pd.DataFrame([{**values,'IR_DEPR':investment}])
                with patch.object(d,'_lazy_akshare',return_value=ak):stock=d.fetch_a_fundamentals('601899')
                self.assertEqual(stock.get('depreciation_amortization'),expected)
                if expected:self.assertEqual(stock['depreciation_reconciliation']['total'],12272132815)

    def test_missing_share_source_never_uses_capital(self):
        ak,_=self.make_source();ak.stock_zh_a_gbjg_em.side_effect=RuntimeError('offline')
        with patch.object(d,'_lazy_akshare',return_value=ak):s=d.fetch_a_fundamentals('601899')
        self.assertNotIn('shares',s)
        self.assertIsNone(valuation.run_valuation({**s,'price':34.11})['dcf'])

    def test_missing_capex_is_not_free_cash_flow(self):
        ak,cf=self.make_source();cf.iloc[0,2]=float('nan')
        with patch.object(d,'_lazy_akshare',return_value=ak):s=d.fetch_a_fundamentals('601899')
        self.assertNotIn('fcf',s)

    def test_exact_columns_nonfinite_and_annual_dates(self):
        frame=pd.DataFrame({'流动负债合计':[10],'负债合计':[30]})
        self.assertEqual(d._gval(frame.iloc[0],frame,'负债合计'),30)
        self.assertIsNone(d._to_float(float('nan')))
        self.assertIsNone(d._to_float('inf'))
        frame=pd.DataFrame({'报告日':['2026-06-30','2025-12-31'],'v':[6,12]})
        self.assertEqual(d._latest_annual(frame,'报告日')['v'],12)

    def test_small_percent_roe_and_audit(self):
        self.assertAlmostEqual(valuation.derive_growth({'roe':.8,'payout_ratio':.5},.12)[0],.004)
        audit=enhancements.data_audit({'roe':.8,'net_income':8,'equity':1000})
        self.assertEqual(audit['verification_log'][0]['status'],'info')
