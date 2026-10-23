/* Shared display units. Values remain in their original units in API payloads. */
(function(global){'use strict';
 const valid=v=>typeof v==='number'&&Number.isFinite(v);
 const number=(v,digits=2)=>valid(v)?v.toLocaleString('zh-CN',{maximumFractionDigits:digits}):'—';
 const scaled=v=>{if(!valid(v))return '—';const n=Math.abs(v);return n>=1e12?number(v/1e12)+'万亿':n>=1e8?number(v/1e8)+'亿':n>=1e4?number(v/1e4)+'万':number(v);};
 const money=(v,currency,options={})=>valid(v)?(options.perShare?number(v):scaled(v))+' '+(/^[A-Z]{3}$/.test(currency||'')?currency:'币种待核验')+(options.perShare?'/股':''):'—';
 const percent=(v,digits=2)=>valid(v)?number(v*100,digits)+'%':'—';
 const percentages=new Set('growth terminal_growth wacc cost_equity sustainable_roe terminal_roe earnings_growth normalized_tax_rate market_share net_margin holding_discount payout_ratio tax_rate operating_margin capex_ratio depreciation_ratio nwc_ratio'.split(' '));
 const perShare=new Set('price eps dps ordinary_bvps fcf_per_share net_debt_per_share'.split(' '));
 const amounts=new Set('market_cap net_income net_income_consolidated shares_reported_value revenue equity total_assets operating_ebit ocf capex depreciation_amortization delta_operating_nwc fcf fcff fcff_estimate net_debt ebitda forward_profit terminal_market corporate_cost_pv realizable_assets total_claims interest_bearing_debt cash lease_reinvestment share_capital_cny'.split(' '));
 const labels={price:'股价',shares:'普通股股数',revenue:'营业收入',net_income:'归母净利润',equity:'归母净资产',total_assets:'总资产',ocf:'经营现金流',capex:'资本支出',fcf:'经营现金流减资本支出',fcff:'企业自由现金流',net_debt:'净债务',roe:'净资产收益率 ROE',dps:'每股股息',eps:'每股收益',ebitda:'息税折旧摊销前利润',fcf_per_share:'每股现金流',interest_bearing_debt:'有息负债',share_capital_cny:'股本账面金额',ordinary_bvps:'普通股每股净资产',depreciation_amortization:'折旧摊销',delta_operating_nwc:'经营营运资本增加额'};
 function field(key,v,currency){if(!valid(v))return v==null?'—':typeof v==='object'?JSON.stringify(v):String(v);if(percentages.has(key))return percent(v);if(key==='roe'||key==='dividend_yield')return number(v)+'%';if(key==='shares'||key==='future_shares')return scaled(v)+'股';if(perShare.has(key))return money(v,currency,{perShare:true});if(amounts.has(key))return money(v,currency);return number(v);}
 const api={number,money,percent,field,labels,scaled};global.IDOSDisplay=api;if(typeof module!=='undefined')module.exports=api;
})(typeof window!=='undefined'?window:globalThis);
