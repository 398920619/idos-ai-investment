const test = require('node:test');
const assert = require('node:assert/strict');
require('../competition-dcf.js');
const {project}=globalThis.IDOSCompetitionDCF;
const base={price:0,volume:0,baseMargin:10,margin:0,tax:25,da:0,capex:0,nwc:0};
test('incremental FCFF retains the sign of capex, working capital, and depreciation',()=>{
  assert.equal(project(base).change,0);
  assert.equal(project({...base,margin:-1,da:1,capex:2,nwc:3}).change,-4.75);
});
test('volume and price multiply and crossing into losses does not create a tax refund',()=>{
  const r=project({...base,price:10,volume:-50,margin:-20});
  assert.ok(Math.abs(r.change+13)<1e-9);
  assert.ok(Math.abs(r.revenue-55)<1e-9);
});
test('a missing tax rate and infeasible volume changes cannot silently become assumptions',()=>{
  assert.ok(project({...base,tax:null}).error);
  assert.ok(project({...base,volume:-101}).error);
});
