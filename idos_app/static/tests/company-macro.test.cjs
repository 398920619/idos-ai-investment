const {test}=require('node:test');
const assert=require('node:assert/strict');
const {trendCard}=require('../company-macro.js');

test('macro summary shows only an available finite change and its actual observation window',()=>{
 const card=trendCard({status:'available',direction:'下行',change_pp:-0.2,method:'相邻季度比较',rows:[{period:'2026Q1'},{period:'2026Q2'}]});
 assert.equal(card.arrow,'↓');assert.equal(card.change,'-0.2 个百分点');assert.equal(card.window,'2026Q1 → 2026Q2');
 assert.equal(trendCard({status:'available',direction:'横盘',change_pp:0}).change,'0 个百分点');
});

test('unavailable, stale or nonnumeric inputs never become a zero-change economic judgment',()=>{
 for(const trend of [{},{status:'unavailable',direction:'下行',change_pp:-1,reason:'来源过期'},{status:'stale_cache',change_pp:0},{status:'available',change_pp:'0'},{status:'available',change_pp:NaN}]){
  const card=trendCard(trend);assert.equal(card.available,false);assert.equal(card.arrow,'—');assert.equal(card.direction,'无法判断');assert.equal(card.change,'未取得有效变化');
 }
});
