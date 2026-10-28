const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.textContent='';this.style={};this.attrs={};}
 append(...children){this.children.push(...children);}
 replaceChildren(){this.children=[];this.textContent='';}
 setAttribute(k,v){this.attrs[k]=v;}
 text(){return this.textContent+this.children.map(c=>c.text()).join(' ');}
 all(tag){return [...(this.tag===tag?[this]:[]),...this.children.flatMap(c=>c.all(tag))];}
}
function setup(){const window={};vm.runInNewContext(fs.readFileSync(require.resolve('../historical-view.js'),'utf8'),{window,document:{createElement:t=>new Element(t)},URL});return window;}
const row=()=>({year:2024,published_at:'2025-04-08',published_time_hk:'17:02',revenue:660257e6,net_income:194073e6,financial_currency:'CNY',issued_shares:9224914953,dps:4.5,dividend_currency:'HKD',ddm_scenarios:{悲观:50,中性:60,乐观:70,压力:30},fx:{status:'available',date:'2025-04-07',rate:1.2,source:'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml'},dividend_fx:{status:'identity',note:'原始每股金额已为港币，不进行汇率换算。'},source:'https://www.hkexnews.hk/report.pdf#page=206',content_hash:'a'.repeat(64)});
function render(r=row()){const box=new Element('div');setup().renderHkHistory(box,{code:'00700',operating_history:[r],coverage:{requested_years:8,issued_share_rows:1,historical_fx_rows:1,per_share_values:1},skipped_years:[{year:2020,missing:['没有原始披露']}],strategy_blockers:['实物分派尚未核验']});return box;}
test('separates original financial currency, HKD valuation, historical shares and date',()=>{
 const box=render(),text=box.text();assert.equal(box.all('table').length,2);assert.match(text,/CNY/);assert.match(text,/HKD／股/);assert.match(text,/9,224,914,953/);assert.match(text,/2025-04-08 17:02/);assert.match(text,/2025-04-07/);assert.match(text,/未覆盖年份/);assert.match(text,/交易收益回测仍未开放/);
});
test('missing converted values are not rendered as zero, NaN or original currency',()=>{
 const r=row();r.ddm_scenarios={悲观:null,中性:null,乐观:null,压力:null};r.original_ddm_scenarios={悲观:100,中性:200};r.fx={status:'unavailable',reason:'未获取历史汇率'};r.dividend_currency='USD';r.dividend_fx={status:'unavailable',reason:'未取得可靠历史汇率'};r.issued_shares=null;
 const box=render(r);assert.match(box.text(),/未取得可靠历史汇率/);assert.doesNotMatch(box.text(),/NaN|null|undefined/);assert.ok(box.all('td').filter(c=>c.textContent==='未取得').length>=5);
});
test('unsafe source schemes cannot become links and all narrative uses text nodes',()=>{
 const r=row();r.source='javascript:alert(1)';r.publication_source='data:text/html,bad';r.basis='<img src=x onerror=alert(1)>';const box=render(r);
 assert.equal(box.all('img').length,0);assert.ok(box.all('a').every(a=>a.href.startsWith('https://')));assert.match(box.text(),/<img src=x/);
});
test('empty verified source set gives an explicit explanation without an empty table',()=>{
 const box=new Element('div');setup().renderHkHistory(box,{operating_history:[],skipped_years:[]});assert.match(box.text(),/尚未取得可核验/);assert.equal(box.all('table').length,0);
});
test('US DCF renderer is retained',()=>{
 const box=new Element('div');setup().renderDcfHistory(box,{code:'AAPL',operating_history:[{year:2024,currency:'USD',fcff:10,shares:2,dcf_scenarios:{base:5}}]});assert.match(box.text(),/历史 DCF/);assert.match(box.text(),/USD/);
});

test('original dividend precision is retained and missing financial amounts are not zero',()=>{
 const r=row();r.dps=.2821;r.dividend_currency='CNY';r.revenue=null;r.net_income=null;const box=render(r);assert.match(box.text(),/0.2821 CNY/);assert.ok(box.all('td').filter(c=>c.textContent==='未取得 CNY').length===2);
});

test('share coverage wording follows verified rows for all HK companies',()=>{
 const box=new Element('div');setup().renderHkHistory(box,{code:'09992',operating_history:[row(),{...row(),year:2023,issued_shares:null}]});
 assert.match(box.text(),/2 个财年中，1 年已核验期末已发行股数/);
 assert.doesNotMatch(box.text(),/期末股数尚未核验/);
});

test('USD ordinary dividends keep precision, fiscal dates and actual dividend FX',()=>{
 const r={...row(),year:2025,report_date:'2025-03-31',dps:.13125,dividend_currency:'USD',dividend_kind:'已宣告常规年度现金股息',excluded_special_dps:.11875,
  dividend_fx:{status:'available',from_currency:'USD',rate:7.85,date:'2025-06-25',provider:'欧洲央行 ECB',formula:'1 USD = 7.85 HKD',note:'历史参考汇率'}};
 const box=render(r);assert.match(box.text(),/0.13125 USD/);assert.match(box.text(),/2025-03-31/);assert.match(box.text(),/1 USD = 7.850000 HKD/);assert.match(box.text(),/0.11875 USD\/普通股/);assert.match(box.text(),/不计入持续DDM/);
});

test('HK DCF distinguishes enterprise total from missing per-share value and links evidence',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{code:'00700',coverage:{enterprise_values:1,hkd_enterprise_values:1,per_share_values:0},operating_history:[{
  year:2024,report_date:'2024-12-31',published_at:'2025-04-08',status:'conditional_enterprise',inputs:{ocf:100e6},capex:20e6,fcff:50e6,
  enterprise_scenarios:{中性:1000e6},original_enterprise_scenarios:{中性:900e6},source:'https://www.hkexnews.hk/report.pdf',
  field_provenance:{ocf:{label:'经营现金流',value:100e6,page:133,original_unit:'人民币百万元'}},
  missing:['同期权益桥接未完成'],fx:{status:'available',date:'2025-04-07',rate:1.1},dcf_scenarios:{中性:null}
 }]});
 assert.match(box.text(),/百万 HKD，非每股价格/);assert.match(box.text(),/每股 DCF 0 年/);
 assert.match(box.text(),/同期权益桥接未完成/);assert.match(box.text(),/2025-04-07/);
 assert.ok(box.all('a').some(a=>a.href.endsWith('#page=133')));
});
test('HK DCF incomplete inputs and missing FX never become zero or a valuation',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{code:'09988',operating_history:[{
  report_date:'2026-03-31',published_at:'2026-06-18',status:'inputs_incomplete',inputs:{ocf:76e9},capex:126e9,fcff:null,
  source:'javascript:alert(1)',missing:['不能将混合项作为折旧'],field_provenance:{mixed:{label:'折旧与减值混合项',value:37067e6,page:190,original_unit:'人民币百万元'}},
  fx:{status:'unavailable',reason:'未取得可靠历史汇率'}
 }]});
 assert.match(box.text(),/FCFF口径未齐；未生成估值/);assert.match(box.text(),/不能将混合项作为折旧/);
 assert.match(box.text(),/未取得可靠历史汇率/);assert.equal(box.all('a').length,0);
 assert.doesNotMatch(box.text(),/NaN|null|undefined/);
 assert.ok(box.all('td').some(c=>c.textContent==='未取得'));
});

test('Tencent historic share audit preserves units and separates book subtotals from valuation',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{code:'00700',operating_history:[{
  report_date:'2024-12-31',published_at:'2025-04-08',capital_audit:{share_status:'reconciled_basic',basic_period_end_shares:9132925160,
   debt_book_subtotal:358112e6,cash_net_book_subtotal:225593e6,term_deposits_book:270578e6,
   checks:[{label:'已发行股数变动',status:'matched'}],rows:[
    {key:'issued',value:9224914953,unit:'股',label:'期末已发行',page:236,source:'https://www.hkexnews.hk/report.pdf#page=236'},
    {key:'treasury',value:9250000,unit:'股',label:'回购待注销'},
    {key:'award_held',value:82739793,unit:'股',label:'奖励计划持股'},
    {key:'redemption',value:8725e6,unit:'CNY',label:'少数股东赎回权负债',note:'须消除重叠'}]}
 }]});
 assert.match(box.text(),/9,132,925,160/);assert.match(box.text(),/9,250,000/);assert.match(box.text(),/82,739,793/);
 assert.match(box.text(),/225,593/);assert.match(box.text(),/8,725 百万元 CNY/);
 assert.match(box.text(),/不是完整估值净债务/);assert.match(box.text(),/不是披露日股数或EPS加权平均股数/);
 assert.match(box.text(),/每股估值仍待权益桥接/);assert.match(box.text(),/勾稽一致/);
 assert.ok(box.all('a').some(a=>a.href.endsWith('#page=236')));
 assert.doesNotMatch(box.text(),/undefined|NaN/);
});
test('missing capital audit components do not appear as zero or reconciled',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{year:2024,published_at:'2025-04-08',capital_audit:{status:'unavailable',rows:[],checks:[{label:'股数',status:'unavailable'}]}}]});
 assert.match(box.text(),/股数核验未通过/);assert.match(box.text(),/缺项，暂停使用/);assert.doesNotMatch(box.text(),/undefined|NaN/);
 assert.ok(box.all('td').filter(c=>c.textContent==='未取得').length>=6);
});

test('dilution evidence displays options, awards and HKD strike without scaling to CNY',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{year:2025,capital_audit:{
  dilution_status:'movements_reconciled',investment_status:'categories_reconciled',rows:[
   {key:'options_outstanding',value:77706770,unit:'份',label:'期末未行权期权'},
   {key:'options_average_strike',value:367.56,unit:'HKD／股',label:'加权平均行权价'},
   {key:'awards_outstanding',value:118038714,unit:'股',label:'期末已授出未转交奖励'},
   {key:'awards_vested_pending',value:4336,unit:'股',label:'已归属未转交'},
   {key:'listed_associates_fv',value:349313e6,unit:'CNY',label:'上市联营公允价值'}],
  subsidiary_awards_source:'https://static.www.tencent.com/annual.pdf#page=255'
 }}]});
 assert.match(box.text(),/77,706,770 份/);assert.match(box.text(),/367.56 HKD／股/);
 assert.match(box.text(),/118,038,714/);assert.match(box.text(),/4,336/);assert.match(box.text(),/349,313/);
 assert.match(box.text(),/尚非稀释分母/);assert.match(box.text(),/税后归属待核验/);
 assert.ok(box.all('a').some(a=>a.href.endsWith('#page=255')));
 assert.doesNotMatch(box.text(),/undefined|NaN/);
});
test('failed dilution and investment checks cannot show a successful reconciliation',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{year:2025,capital_audit:{
  dilution_status:'unavailable',investment_status:'unavailable',rows:[{unit:'unknown',value:123,label:'bad'}]
 }}]});
 assert.doesNotMatch(box.text(),/数量勾稽通过|分类勾稽通过|123 百万元/);
 assert.match(box.text(),/缺项或不一致，暂停采用/);assert.match(box.text(),/单位未核验/);
});

test('prepublication snapshot keeps zero treasury separate from pending cancellations and missing denominator',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{year:2024,published_at:'2025-04-08',capital_audit:{
  prepublication:{status:'snapshot_reconciled',observed_at:'2025-04-07',published_at:'2025-04-07',cutoff:'2025-04-08',
   opening_date:'2025-04-03',opening_issued:9202391012,option_net_issued:784603,issued_total:9203175615,treasury:0,
   pending_cancellation:10272000,issued_after_repurchase:9192903615,change_from_year_end:-21739338,
   pending_rows:[{date:'2025-04-07',shares:1350000}],source:'https://www.hkexnews.hk/report.pdf',policy_source:'https://www.hkexnews.hk/report.pdf#page=3',content_hash:'a'.repeat(64)}
 }}]});
 assert.match(box.text(),/年报公开前股本观察/);assert.match(box.text(),/2024 \/ 2025-04-07/);
 assert.match(box.text(),/10,272,000/);assert.match(box.text(),/9,192,903,615/);
 assert.ok(box.all('td').some(c=>c.textContent==='0'));assert.match(box.text(),/不是稀释股数/);
 assert.match(box.text(),/缺失的奖励计划持股未使用年末数字补齐/);
 assert.ok(box.all('a').some(a=>a.href.endsWith('#page=3')));
});
test('unavailable prepublication PDF does not produce zero-valued snapshot or success',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{year:2025,published_at:'2026-04-09',capital_audit:{
  prepublication:{status:'unavailable',reason:'原始公告指纹不符',issued_total:null,treasury:null,pending_cancellation:null}
 }}]});
 assert.match(box.text(),/原始公告指纹不符/);assert.match(box.text(),/公告未通过核验/);
 assert.doesNotMatch(box.text(),/公告核验通过/);assert.ok(box.all('td').filter(c=>c.textContent==='未取得').length>=5);
});

test('annual EPS and book taxes remain distinct from year-end valuation inputs',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{year:2025,capital_audit:{
  period_note:'财年末基准，年报公开后才可知',annual_eps_status:'reconciled_period_measure',tax_status:'reconciled_book_tax',
  annual_eps_note:'年度利润扣减不代表期末权利公允价值',tax_note:'留存收益不能作为额外现金加回',rows:[
   {key:'eps_diluted_weighted',label:'稀释EPS年度加权平均股数',value:9244e6,unit:'股'},
   {key:'dtl_net',label:'抵销后递延税负债',value:21684e6,unit:'CNY'}]
 }}]});
 assert.match(box.text(),/财年末基准，年报公开后才可知/);
 assert.match(box.text(),/9,244,000,000 股/);assert.match(box.text(),/21,684 百万元 CNY/);
 assert.match(box.text(),/年度加权平均股数不是年末稀释股数/);
 assert.match(box.text(),/账面税负不是投资出售税款/);
 assert.match(box.text(),/股数及利润调整勾稽通过/);assert.match(box.text(),/分类与抵销勾稽通过/);
 assert.match(box.text(),/留存收益不能作为额外现金加回/);
});
test('missing annual EPS or tax evidence cannot claim reconciliation',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{year:2025,capital_audit:{
  annual_eps_status:'unavailable',tax_status:'unavailable',rows:[]
 }}]});
 assert.doesNotMatch(box.text(),/股数及利润调整勾稽通过|分类与抵销勾稽通过|undefined|NaN/);
 assert.match(box.text(),/缺项或不一致/);
});

test('option contract duration and grant-date marks never imply year-end fair value',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{year:2025,capital_audit:{
  dilution_status:'movements_reconciled',current_claims_status:'categories_reconciled',annual_eps_status:'reconciled_period_measure',rows:[],
  option_terms:{status:'terms_reconciled',reviewed_rows:129,outstanding_rows:95,weighted_remaining_years:3.290033,
   note:'实际天数除以365.25，不是预期行权年限',remaining:'年末定价输入尚未齐全',vesting_note:'首次可行权日不等于全数归属',
   rows:[{grant_date:'2025-03-20',exercise_start:'2026-03-15',expiry_date:'2032-03-19',outstanding:6275690,strike_hkd:526.9,
    vesting_terms:'每年25%，共4批',page:37,source:'https://www.hkexnews.hk/report.pdf#page=37',vesting_source:'https://www.hkexnews.hk/report.pdf#page=38'}]},
  rights_value_review:{option_grant_date_fv_hkd:176.35,award_grant_date_fv_hkd:565.02,cash_settled_long_term_cny:4123e6,
   note:'现金结算负债只确认已取得服务部分',cash_settled_policy_source:'https://www.hkexnews.hk/report.pdf#page=164'}
 }}]});
 assert.match(box.text(),/3.29 年/);assert.match(box.text(),/129/);assert.match(box.text(),/95/);
 assert.match(box.text(),/2032-03-19/);assert.match(box.text(),/6,275,690/);assert.match(box.text(),/526.9/);
 assert.match(box.text(),/176.35 HKD／股/);assert.match(box.text(),/565.02 HKD／股/);assert.match(box.text(),/4,123 百万元 CNY/);
 assert.match(box.text(),/不是年末存续期权价值/);assert.match(box.text(),/保留未知，不按零计算/);
 assert.match(box.text(),/未取得；未计入每股DCF/);assert.match(box.text(),/明细合计核对通过/);
 assert.ok(box.all('a').some(a=>a.href.endsWith('#page=164')));
 assert.ok(box.all('a').some(a=>a.href.endsWith('#page=38')));
 assert.doesNotMatch(box.text(),/undefined|NaN/);
});
test('missing option schedule cannot display a computed contract term',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{year:2025,capital_audit:{
  dilution_status:'movements_reconciled',option_terms:{status:'unavailable',reason:'期权批次日期不一致',rows:[],weighted_remaining_years:null},
  rights_value_review:{cash_settled_long_term_cny:null,option_grant_date_fv_hkd:null,award_grant_date_fv_hkd:null}
 }}]});
 assert.match(box.text(),/核验未通过/);assert.match(box.text(),/期权批次日期不一致/);
 assert.ok(!box.all('td').some(c=>/^(0 年|0 百万元 CNY|0 HKD／股)$/.test(c.textContent)));
 assert.doesNotMatch(box.text(),/undefined|NaN/);
});

test('year-end market evidence keeps rates as observations and gaps explicit',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{code:'00700',operating_history:[{report_date:'2025-12-31',capital_audit:{
  year_end_pricing_inputs:{stock_close:{period:'2025-12-31',value:599,source:'https://www.hkex.com.hk/eng/stat/dmstat/dayrpt/dqe251231.htm'},rate_observations:[
   {period:'2025-12-31',tenor:'2年',value:2.348,basis:'指示收益率',source:'https://www.hkma.gov.hk/rates.xls'},
   {period:'2025-12-31',tenor:'7年',value:null,basis:'收市参考收益率',source:'https://www.hkma.gov.hk/rates.xls'}],remaining:['预期波动率仍缺'],timing_note:'不是年末当时可交易预测'},
  debt_basis_review:{notes_book:136746e6,notes_fair_value:124117e6,notes_fair_value_minus_book:-12629e6,notes_source:'https://www.tencent.com/report.pdf#page=260',borrowings_source:'https://www.tencent.com/report.pdf#page=258'}
 }}]});
 assert.match(box.text(),/599(?:\.00)? HKD／股/);assert.match(box.text(),/2.348/);assert.match(box.text(),/原表未披露/);
 assert.match(box.text(),/期限匹配零息利率/);assert.match(box.text(),/尚未形成/);assert.match(box.text(),/-12,629/);
 assert.ok(box.all('a').some(a=>a.href.includes('dqe251231')));
 assert.equal(box.all('a').filter(a=>a.href==='https://www.hkma.gov.hk/rates.xls').length,1);
 assert.doesNotMatch(box.text(),/NaN|null|undefined/);
});
test('missing market source and notes adjustment show unknown instead of zero',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{capital_audit:{
  year_end_pricing_inputs:{stock_close:null,rate_observations:[],reason:'原始底稿未核验',remaining:['未取得年末股价']},
  debt_basis_review:{notes_book:null,notes_fair_value:null,notes_fair_value_minus_book:null}
 }}]});
 assert.match(box.text(),/未取得原始行情核验/);assert.match(box.text(),/原始底稿未核验/);
 assert.ok(box.all('td').filter(c=>c.textContent==='未取得').length>=3);
 assert.doesNotMatch(box.text(),/NaN|null|undefined/);
});

test('institutional year-end reference is not relabeled as exchange closing price',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{report_date:'2024-12-31',capital_audit:{
  year_end_pricing_inputs:{stock_close:null,stock_price_reference:{value:417,period:'2024-12-31',
   basis:'基金年末持仓本币价格；不是交易所原始收盘记录',source:'https://www.troweprice.com/fund.pdf',
   cross_check:{value:417,document_date:'2025-01-02',source:'https://files.bocomgroup.com/morning.pdf',note:'晨报仅用于交叉核验'},note:'保留原始证据等级'}}
 }}]});
 assert.match(box.text(),/2024-12-31 · 417 HKD／股/);assert.match(box.text(),/机构年末参考价格/);
 assert.match(box.text(),/未取得原始行情核验/);assert.doesNotMatch(box.text(),/港交所当日收盘价原文/);
 assert.ok(box.all('a').some(a=>a.href==='https://www.troweprice.com/fund.pdf#page=6'));
 assert.ok(box.all('a').some(a=>a.href==='https://files.bocomgroup.com/morning.pdf#page=3'));
 assert.doesNotMatch(box.text(),/undefined|NaN/);
});
test('mixed financial asset summary does not label notional as fair value or missing hedge as zero',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{report_date:'2024-12-31',capital_audit:{
  other_financial_assets_review:{status:'categories_reconciled',treasury:1520e6,derivatives:4306e6,total:5826e6,
   noncurrent:1076e6,current:4750e6,interest_swap_notional:15455e6,interest_swap_fair_value:null,net_hedge_adjustment:null,
   source:'https://www.hkexnews.hk/2024.pdf#page=226'}
 }}]});
 assert.match(box.text(),/5,826/);assert.match(box.text(),/15,455/);assert.match(box.text(),/混合项，不等于利率互换价值/);
 assert.match(box.text(),/对冲净调整仍未确定/);assert.match(box.text(),/合同规模，不能加减权益/);
 assert.ok(box.all('td').filter(c=>c.textContent==='未取得').length>=1);
 assert.doesNotMatch(box.text(),/undefined|NaN/);
});

test('separate swap disclosure removes the obsolete missing-mark message without inventing an equity adjustment',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{report_date:'2025-12-31',capital_audit:{
  other_financial_assets_review:{status:'categories_reconciled',treasury:1707e6,derivatives:3821e6,total:5528e6,noncurrent:1327e6,current:4201e6,interest_swap_notional:8411e6,net_hedge_adjustment:null},
  interest_swap_review:{status:'disclosed_components',current_asset:15e6,noncurrent_asset:0,asset_fair_value:15e6,
   noncurrent_liability:48e6,disclosed_asset_less_noncurrent_liability:-33e6,other_mixed_asset_remainder:3806e6,
   source:'https://www.tencent.com/2025.pdf#page=177',liability_note:'缺失不自动转为零',note:'名义本金不是期末价值'}
 }}]});
 assert.match(box.text(),/利率互换已披露金额/);assert.match(box.text(),/-33/);assert.match(box.text(),/3,806/);
 assert.ok(box.all('td').some(c=>c.textContent==='0'));assert.match(box.text(),/不是完整权益调整/);
 assert.doesNotMatch(box.text(),/利率互换单项公允价值|未单列利率互换公允价值/);
 assert.ok(box.all('a').some(a=>a.href.endsWith('#page=177')));
});
test('2024 absent liability stays unknown and grant ranges stay percentages not decimal or year-end inputs',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{report_date:'2024-12-31',capital_audit:{
  interest_swap_review:{status:'disclosed_components',current_asset:336e6,noncurrent_asset:120e6,asset_fair_value:456e6,
   noncurrent_liability:null,disclosed_asset_less_noncurrent_liability:null,other_mixed_asset_remainder:3850e6,liability_note:'不采用后一年比较栏回填零'},
  grant_pricing_review:{status:'grant_date_only',stock_price_hkd:297.53,risk_free_percent:[2.55,3.52],dividend_yield_percent:[.39,.39],expected_volatility_percent:[38,39],source:'https://www.tencent.com/2024.pdf#page=245'},
  rows:[{unit:'%',value:38,label:'授予日波动率下限',note:'授予日'}]
 }}]});
 assert.match(box.text(),/456/);assert.match(box.text(),/2.55–3.52%/);assert.match(box.text(),/0.39%/);assert.match(box.text(),/38–39%/);
 assert.match(box.text(),/不能替代年末参数/);assert.match(box.text(),/38%/);
 assert.ok(box.all('td').filter(c=>c.textContent==='未取得').length>=2);
 assert.doesNotMatch(box.text(),/undefined|NaN|0.0039%/);
});
test('invalid grant evidence shows missing without emitting a fake parameter table',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{capital_audit:{
  grant_pricing_review:{status:'unavailable',stock_price_hkd:null,risk_free_percent:null,dividend_yield_percent:null,expected_volatility_percent:null}
 }}]});
 assert.match(box.text(),/授予日期权参数未通过核验/);assert.doesNotMatch(box.text(),/0%|null|NaN|undefined/);
});

test('investment basis and ownership percentages do not imply after-tax parent or NCI valuation',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{report_date:'2024-12-31',capital_audit:{
  investment_bridge_review:{status:'pretax_basis_reconciled',listed_book:149557e6,listed_fair_value:280088e6,
   listed_fair_value_minus_book:130531e6,unlisted_book:140786e6,investment_disposal_tax:null,after_tax_parent_value:null,
   book_source:'https://www.hkexnews.hk/annual.pdf#page=216',fair_value_source:'https://www.hkexnews.hk/annual.pdf#page=219'},
  ownership_review:{rows:[{entity:'腾讯音乐',group_equity_percent:53.53,outside_reported_percent:46.47,basis:'在外股份',source:'https://www.hkexnews.hk/annual.pdf#page=263'},
   {entity:'未知实体',group_equity_percent:null,outside_reported_percent:null,basis:'未知'}],note:'不是全部非全资实体；不能乘集团DCF'}
 }}]});
 assert.match(box.text(),/130,531/);assert.match(box.text(),/不是投资税基/);assert.match(box.text(),/53.53%/);assert.match(box.text(),/46.47%/);
 assert.match(box.text(),/非少数权益估值/);assert.match(box.text(),/归属链及少数权益调整未齐/);
 assert.ok(box.all('td').filter(c=>c.textContent==='未取得').length>=4);
 assert.ok(box.all('a').some(a=>a.href.endsWith('#page=263')));assert.doesNotMatch(box.text(),/undefined|NaN/);
});
test('moneyness is hidden under explicitly nonvaluation detail and retains source quality',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{report_date:'2024-12-31',capital_audit:{
  option_moneyness_review:{status:'arithmetic_only',period:'2024-12-31',underlying_price:417,covered_options:109221125,
   in_the_money_options:95723874,intrinsic_amount_hkd:8484701552.19,price_basis:'机构年末参考价',note:'不是期权估值或价值下限',
   formula:'逐批价差乘期末份数',price_source:'https://www.troweprice.com/fund.pdf'}
 }}]});
 assert.match(box.text(),/8,484.7 百万元 HKD/);assert.match(box.text(),/109,221,125 份/);
 assert.match(box.text(),/机构年末参考价/);assert.match(box.text(),/不是估值或价值下限/);
 assert.match(box.text(),/仍未取得，未用于每股DCF/);
});
test('unavailable moneyness cannot display zero or a false option valuation',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{capital_audit:{
  option_moneyness_review:{status:'unavailable',intrinsic_amount_hkd:null,reason:'价格与批次年度不匹配'}
 }}]});
 assert.match(box.text(),/价格与批次年度不匹配/);assert.doesNotMatch(box.text(),/0 百万元|NaN|undefined|null/);
});

test('investment lookthrough separates registered capital, votes and unknown ultimate tax/NCI values',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{report_date:'2025-12-31',capital_audit:{investment_lookthrough_review:{
  status:'partial_evidence',note:'登记比例不代表最终经济权益',rows:[{entity:'环球音乐 UMG',period:'2025-12-31',published_at:'2026-03-26',knowledge_cutoff:'2026-04-09',notification_date:'2025-05-21',notifying_holder:'Tencent Holdings Limited',holding_entities:['Tencent Mobility Limited','Tencent Music Entertainment Hong Kong Limited'],registered_capital_percent:11.45,registered_voting_percent:39.9,structure_event:{date:'2025-03-26',note:'分派'},ownership_gap:'不能直接归母',tax_gap:'税基未取得',nci_gap:'少数权益未核验',source:'https://example.com/annual.pdf#page=80',publication_source:'https://example.com/release'}]}}}]});
 const text=box.text();for(const expected of ['11.45%','39.9%','登记资本权益','登记投票权','腾讯股东最终经济权益','未核验','2026-03-26','2025-05-21','Tencent Music Entertainment Hong Kong Limited'])assert.ok(text.includes(expected),expected);
 assert.doesNotMatch(text,/NaN|null|undefined/);assert.ok(box.all('a').some(a=>a.href==='https://example.com/release'));
});
test('unverified investment source cannot expose stale numbers or unsafe links',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{capital_audit:{investment_lookthrough_review:{status:'unavailable',reason:'文件核验失败',rows:[{registered_capital_percent:11.45,source:'javascript:alert(1)'}]}}}]});
 assert.match(box.text(),/文件核验失败/);assert.doesNotMatch(box.text(),/11.45/);assert.ok(box.all('a').every(a=>a.href.startsWith('https://')));
});

test('TME layered equity uses subgroup labels, RMB millions and unaudited status without deriving fair NCI',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{report_date:'2025-12-31',capital_audit:{subsidiary_layer_review:{status:'partial_evidence',entity:'腾讯音乐集团',period:'2025-12-31',published_at:'2026-03-17',knowledge_cutoff:'2026-04-09',equity_status:'book_reconciled',tax_status:'book_only',holder_equity:80287e6,nested_nci:2763e6,total_equity:83050e6,deferred_tax_liability:504e6,source:'https://www.hkexnews.hk/original.pdf#page=18',distribution:{status:'event_only',month:'2025-03',received_percent:2,reported_gain_billion_cny:2.37,note:'事件不是年末持股',source:'https://www.hkexnews.hk/original.pdf#page=9'}}}}]});
 const text=box.text();for(const t of ['未经审计','百万元 CNY','80,287','2,763','83,050','504','腾讯音乐全体股东','下属公司的非控股权益','未核验','23.7 亿元 CNY','2%','事件不是年末持股'])assert.ok(text.includes(t),t);
 assert.doesNotMatch(text,/NaN|null|undefined/);
});
test('failed subgroup checks hide rejected values and failed source hides the whole set',()=>{
 for(const status of ['partial_evidence','unavailable']){
  const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{capital_audit:{subsidiary_layer_review:{status,equity_status:'unavailable',tax_status:'unavailable',holder_equity:80287e6,nested_nci:2763e6,deferred_tax_liability:504e6,reason:'公告文件校验失败',entity:'腾讯音乐',period:'2025-12-31',published_at:'2026-03-17',knowledge_cutoff:'2026-04-09'}}}]});
  assert.doesNotMatch(box.text(),/80,287|2,763|504|NaN|null|undefined/);
  assert.match(box.text(),status==='unavailable'?/公告文件校验失败/:/未取得/);
 }
});

test('reverse holding shows EUR separately and never labels investment value as Tencent ownership or zero tax basis',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{report_date:'2025-12-31',capital_audit:{investment_lookthrough_review:{status:'partial_evidence',rows:[{entity:'UMG',period:'2025-12-31',published_at:'2026-03-26',knowledge_cutoff:'2026-04-09',notification_date:'2025-05-21',registered_capital_percent:11.45,registered_voting_percent:39.9,reverse_holding_review:{status:'original_year_disclosure',interest_percent:.8,carrying_value_eur:183e6,unrealized_gain_eur:183e6,source:'https://example.com/umg2025.pdf#page=235',note:'不能简单连乘比例；未推导零税基'}}]}}}]});
 const text=box.text();for(const t of ['反向持股','0.8%','183 百万 EUR','不适用（原文 na）','最终归母份额／少数权益净调整','未核验','不能简单连乘比例'])assert.ok(text.includes(t),t);
 assert.doesNotMatch(text,/183 百万 CNY|183 百万 HKD|NaN|null|undefined/);
});
test('unverified reverse holding cannot show cached values or remove other registered evidence',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{capital_audit:{investment_lookthrough_review:{status:'partial_evidence',rows:[{entity:'UMG',period:'2024-12-31',published_at:'2025-03-27',knowledge_cutoff:'2025-04-08',notification_date:'2023-06-30',registered_capital_percent:19.92,registered_voting_percent:48.33,reverse_holding_review:{status:'unavailable',carrying_value_eur:134e6,interest_percent:.79,reason:'反向持股口径未通过核验'}}]}}}]});
 const text=box.text();assert.match(text,/19.92%/);assert.match(text,/反向持股口径未通过核验/);assert.doesNotMatch(text,/134|0.79%|NaN|null|undefined/);
});

test('archived registry separates shares from agreement votes and labels the observation date',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{capital_audit:{investment_lookthrough_review:{status:'partial_evidence',rows:[{entity:'UMG',period:'2025-12-31',published_at:'2026-03-26',knowledge_cutoff:'2026-04-09',notification_date:'2025-05-21',registration_review:{status:'archived_notification_only',notification_date:'2025-05-21',archived_at:'2025-05-25',registered_shares:209514822,registered_votes:730051563,rows:[{holder:'Tencent Mobility Limited',shares:173483443,votes:173483443},{holder:'Tencent Music Entertainment Hong Kong Limited',shares:36031379,votes:36031379},{holder:'Relationship agreement',shares:0,votes:520536741}],source:'https://archief21.archiefweb.eu/archives/20250525/afm',note:'协议投票权不计入股份合计'}}]}}}]});
 const text=box.text();for(const t of ['申报时点，非年末持股','2025-05-25','173,483,443','36,031,379','520,536,741','209,514,822','730,051,563','不是最终归母数量','UMG普通股（股）','投票权（票）'])assert.ok(text.includes(t),t);
 const cells=box.all('tr').find(r=>r.text().includes('Relationship agreement')).all('td');assert.equal(cells[1].textContent,'0');
 assert.doesNotMatch(text,/NaN|null|undefined/);
});
test('failed archive capture cannot display stale registered counts',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{capital_audit:{investment_lookthrough_review:{status:'partial_evidence',rows:[{entity:'UMG',period:'2025-12-31',published_at:'2026-03-26',knowledge_cutoff:'2026-04-09',notification_date:'2025-05-21',registered_capital_percent:11.45,registration_review:{status:'unavailable',reason:'历史页面留存校验失败',registered_shares:209514822,rows:[{holder:'stale',shares:173483443,votes:173483443}]}}]}}}]});
 assert.match(box.text(),/11.45%|历史页面留存校验失败/);assert.doesNotMatch(box.text(),/173,483,443|209,514,822|stale|NaN|null|undefined/);
});

test('year-end governance statement stays approximate and does not promote registered shares to year-end facts',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{capital_audit:{investment_lookthrough_review:{status:'partial_evidence',rows:[{entity:'UMG',period:'2025-12-31',published_at:'2026-03-26',knowledge_cutoff:'2026-04-09',notification_date:'2025-05-21',year_end_statement_review:{status:'approximate_year_end_statement',period:'2025-12-31',approximate_group_percent:11.45,source:'https://example.com/2025.pdf#page=163',tax_scope_source:'https://example.com/2025.pdf#page=218',note:'集团约数不是最终归母比例'}}]}}}]});
 const text=box.text();for(const t of ['公司治理披露，约数','约 11.45%','不沿用5月申报数量','未用于每股DCF','集团约数不是最终归母比例'])assert.ok(text.includes(t),t);
 assert.ok(box.all('a').some(a=>a.href.endsWith('#page=163')));assert.doesNotMatch(text,/NaN|null|undefined/);
});
test('failed year-end statement hides rejected percentages while retaining registered evidence',()=>{
 const box=new Element('div');setup().renderHkDcfHistory(box,{operating_history:[{capital_audit:{investment_lookthrough_review:{status:'partial_evidence',rows:[{entity:'UMG',period:'2025-12-31',published_at:'2026-03-26',knowledge_cutoff:'2026-04-09',notification_date:'2025-05-21',registered_capital_percent:11.45,year_end_statement_review:{status:'unavailable',approximate_group_percent:99,reason:'口径未通过核验',note:'失效的旧说明仍声称持有约99%',source:'https://example.com/rejected.pdf#page=163'}}]}}}]});
 assert.match(box.text(),/11.45%/);assert.match(box.text(),/口径未通过核验/);assert.doesNotMatch(box.text(),/99%|NaN|null|undefined/);
 assert.ok(!box.all('a').some(a=>a.href.includes('rejected.pdf')));
});
