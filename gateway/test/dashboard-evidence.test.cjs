'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {accounting,catalogSummary,partner,readCache}=require('../lib/dashboard-evidence');
const {summarize}=require('../lib/schedule');

const proof='0x83027f16083b91c306cc7829f58262c65ea815cbaccc6e729653a3be5336aee7';

test('scope-qualified Portal data separates verified history, recent receipts and pending proof',()=>{
  const detail={key:'argue-fun',reward_glp:150,run:{tx_hash:proof,status:'pending',created_at:'2026-12-08T12:00:00Z',reward_glp:0}};
  const current=partner('argue-fun',detail);
  assert.equal(current.state,'pending_verification');
  assert.equal(current.credited_glp,null);
  assert.equal(partner('argue-fun',{...detail,run:{...detail.run,tx_hash:'other'}}),null);
  assert.equal(partner('argue-fun',{...detail,run:{...detail.run,status:'rejected'}}).state,'rejected');
  assert.equal(partner('argue-fun',{...detail,run:{...detail.run,status:'verified'}}).state,'verified_without_credit');
  const scope=accounting({credited_glp:600},[current]);
  assert.equal(scope.season_2_glp,null);
  assert.equal(scope.verified_history_glp,700);
  assert.equal(scope.recent.credited_glp,600);
  assert.equal(scope.pending_argue_glp,150);
  assert.equal(new Set(scope.verified_history.map(row=>row.id)).size,4);
});

test('eligible agent counts require unique complete catalog evidence',()=>{
  const one={key:'wizard',done:true,locked:false};
  const two={key:'odyssey',done:false,locked:false};
  assert.deepEqual(catalogSummary({tasks:[{},{}]},[one,two]),{completed:1,open:1,eligible:2});
  assert.deepEqual(catalogSummary({tasks:[{},{}]},[one,one]),{completed:null,open:null,eligible:null});
});

test('bounded cache coalesces reads and labels stale and unavailable data',async()=>{
  let calls=0, clock=9000, fail=false;
  const read=readCache(async()=>{ calls++; if (fail) throw Error('upstream'); return {value:4}; },{ttl:100,stale:1000,now:()=>clock});
  const first=await Promise.all([read(),read()]);
  assert.equal(calls,1);
  assert.deepEqual(first[0],first[1]);
  assert.equal((await read()).state,'fresh');
  fail=true;
  clock+=120;
  assert.deepEqual(await read(),{...first[0],state:'stale'});
  clock+=1000;
  assert.deepEqual(await read(),{data:null,checked_at:null,state:'unavailable'});
});

test('schedule counts delayed arrivals, in-progress runs and the open grace slot',()=>{
  const base={head_branch:'main',event:'schedule'};
  const rows=[{...base,id:48198207482,created_at:'2026-12-09T00:41:05Z',conclusion:'success'},
    {...base,id:2,created_at:'2026-12-09T01:22Z',status:'in_progress'},
    {...base,id:3,created_at:'2026-12-09T02:18Z',event:'workflow_dispatch',conclusion:'success'}];
  const state=summarize(rows,Date.parse('2026-12-09T02:23Z'));
  const successful=state.slots.find(row=>row.state==='success');
  assert.equal(successful.delay_minutes,24);
  assert.equal(successful.delayed,true);
  assert.equal(successful.nominal_at,'2026-12-09T00:17:00.000Z');
  assert.equal(state.slots.at(-1).state,'in_progress');
  assert.equal(state.current.state,'awaiting');
  assert.equal(state.last_success.id,48198207482);
  assert.ok(state.slots.some(row=>row.state==='before_activation'));
});
