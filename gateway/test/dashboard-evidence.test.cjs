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

test('a fallback received in the next hour fills its own slot exactly once',()=>{
  const base={head_branch:'main',event:'schedule',conclusion:'success'};
  const state=summarize([
    {...base,id:20,display_title:'Agent 698 mission reconciliation • 43 * * * *',created_at:'2026-12-09T01:08Z'},
    {...base,id:21,display_title:'Agent 698 mission reconciliation • 43 * * * *',created_at:'2026-12-09T01:10Z'},
    {...base,id:22,display_title:'Agent 698 mission reconciliation • 17 * * * *',created_at:'2026-12-09T01:55Z'},
  ],Date.parse('2026-12-09T02:14Z'));
  const recovered=state.slots.find(row=>row.state==='success');
  assert.equal(recovered.nominal_at,'2026-12-09T00:17:00.000Z');
  assert.equal(recovered.source,'fallback');
  assert.equal(recovered.id,20);
  assert.equal(state.successful_slots_24h,1);
  assert.equal(state.consecutive_successful_slots,0);
});

test('24 consecutive slots require 24 separate scheduled hours',()=>{
  const start=Date.parse('2026-12-09T00:00Z');
  const rows=Array.from({length:24},(_,id)=>({id:id+1,head_branch:'main',event:'schedule',conclusion:'success',
    display_title:'Agent 698 mission reconciliation • 43 * * * *',created_at:new Date(start+id*3600000+45*60000).toISOString()}));
  const at=Date.parse('2026-12-10T00:14Z');
  assert.equal(summarize(rows,at).consecutive_successful_slots,24);
  rows[5].event='workflow_dispatch';
  assert.equal(summarize(rows,at).consecutive_successful_slots,18);
});
