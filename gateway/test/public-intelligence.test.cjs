'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {readMarker,readRuntime,researchEvidence} = require('../lib/public-intelligence');

const run = {id:698,head_branch:'main',event:'push',created_at:'2026-12-09T10:30:00Z',conclusion:'success'};
const artifact = {expired:false, name:'intelligence-v1.local.verified.r4-bottom.8192.1.4.0.disabled.9710.1940.timed_out',
  workflow_run:{head_branch:'main',id:698},owner_code:'secrets must never propagate'};

test('extracts only public fields and separates corpus measurements from formal verification',()=>{
  const data=readMarker(run,[artifact]);
  assert.equal(data.trigger,'push');
  assert.equal(data.model,'Qwen2.5 0.5B Instruct (local CPU)');
  assert.equal(data.corpus_gas,9710);
  assert.equal(data.full_proof,'timed_out');
  assert.equal(data.official_evm_equivalence,false);
  assert.equal(data.owner_code,undefined);
});

test('rejects untrusted sources, malformed summaries and ambiguous artifacts',()=>{
  assert.equal(readMarker({...run,head_branch:'other'},[artifact]),null);
  assert.equal(readMarker({...run,event:'pull_request'},[artifact]),null);
  assert.equal(readMarker(run,[{...artifact,workflow_run:{head_branch:'main',id:699}}]),null);
  assert.equal(readMarker(run,[artifact,artifact]),null);
  assert.equal(readMarker(run,[{...artifact,name:artifact.name.replace('1940.timed_out','3000.passed')}]),null);
});

test('retains an attributed result when the research queue is exhausted',async()=>{
  const data=await researchEvidence(async query=>{
    if (query.startsWith('workflows/')) return {workflow_runs:[run]};
    return {artifacts:[{...artifact,name:artifact.name.replace('verified','exhausted')}]};
  });
  assert.equal(data.latest.state,'exhausted');
  assert.equal(data.last_verified.design,'r4-bottom');
});

test('reports the finalized competitive cutoff and refuses malformed frontier evidence',()=>{
  const version2 = {...artifact,name:artifact.name.replace('-v1','-v2')+'.11740.1600.244.4.fewer_products'};
  const evidence=readMarker(run,[version2]);
  assert.deepEqual(evidence.frontier,{best_gas:11740,cutoff:10140,upstream_pr:244});
  assert.equal(evidence.remaining_designs,4);
  assert.equal(evidence.decision_reason,'fewer_products');
  assert.equal(readMarker(run,[{...version2,name:version2.name.replace('.1600.244','.15000.244')}]),null);
  assert.equal(readMarker(run,[{...version2,name:version2.name.replace('.11740.1600.244','.0.0.0')}]).frontier,null);
});

test('daily outcomes require one matching main-branch artifact on the exact successful revision',()=>{
  const {readOutcome}=require('../lib/public-intelligence');
  const head_sha='a'.repeat(40);
  const run={head_sha,id:698,head_branch:'main',event:'schedule',conclusion:'success',
    created_at:'2026-12-12T03:29:00Z'};
  const artifact={name:'outcomes-v1.checkpointed.13.4.0',expired:false,
    workflow_run:{id:run.id,head_branch:'main',head_sha}};
  assert.equal(readOutcome(run,[artifact]).queued,13);
  assert.equal(readOutcome(run,[artifact]).executed,4);
  assert.equal(readOutcome(run,[artifact,artifact]),null);
  assert.equal(readOutcome({...run,head_sha:'b'.repeat(40)},[artifact]),null);
  assert.equal(readOutcome(run,[{...artifact,name:'outcomes-v1.checkpointed.13.5.0'}]),null);
  assert.equal(readOutcome({...run,conclusion:'failure'},[artifact]),null);
});

test('a same-day replay preserves the most recent actual daily execution',async()=>{
  const head_sha='a'.repeat(40);
  const run={head_sha,head_branch:'main',conclusion:'success',created_at:'2026-12-12T04:41:00Z'};
  const runs=[{...run,id:26,event:'workflow_dispatch'},{...run,id:25,event:'push'}];
  const result=await researchEvidence(async path=>{
    if (path.startsWith('workflows/')) return {workflow_runs:runs};
    const row=path.startsWith('runs/26/') ? runs[0] : runs[1];
    const workflow_run={id:row.id,head_branch:'main',head_sha};
    return {artifacts:[
      {expired:false,name:'intelligence-v2.none.exhausted.none.0.5.4.0.disabled.0.0.unmeasured.0.0.0.0.none',workflow_run},
      {expired:false,name:row.id===25 ? 'outcomes-v1.checkpointed.2.4.0' :
        'outcomes-v1.daily_complete_or_in_progress.2.0.0',workflow_run},
    ]};
  });
  assert.equal(result.daily.run_id,26);
  assert.equal(result.daily.executed,0);
  assert.equal(result.last_daily_execution.run_id,25);
  assert.equal(result.last_daily_execution.executed,4);
});

test('measured runs survive four newer zero-work runs through the bounded artifact index',async()=>{
  const head_sha='a'.repeat(40);
  const recent={head_sha,head_branch:'main',conclusion:'success',event:'workflow_dispatch',
    created_at:'2026-12-12T04:44:00Z'};
  const measured={...recent,id:693,event:'push',workflow_id:447895372,
    head_repository:{full_name:'pawansatoshi/GenLayer-Agent'}};
  const runs=[697,696,695,694].map(id=>({...recent,id}));
  const idsRead=[];
  const result=await researchEvidence(async path=>{
    if (path.startsWith('workflows/')) return {workflow_runs:runs};
    if (path.startsWith('artifacts?')) return {artifacts:[698,693].map(id=>({name:'outcome-execution-v1',expired:false,
      created_at:recent.created_at,workflow_run:{id,head_branch:'main',head_sha}}))};
    const id=Number(path.split('/')[1]);
    if (!path.includes('/artifacts')) {
      idsRead.push(id);
      return id===698 ? {...measured,id,workflow_id:10} : measured;
    }
    const workflow_run={id,head_branch:'main',head_sha};
    return {artifacts:[
      {expired:false,name:'intelligence-v2.none.exhausted.none.0.5.4.0.disabled.0.0.unmeasured.0.0.0.0.none',workflow_run},
      {expired:false,name:id===693?'outcomes-v1.checkpointed.2.4.0':
        'outcomes-v1.daily_complete_or_in_progress.2.0.0',workflow_run},
    ]};
  });
  assert.deepEqual(idsRead,[698,693]);
  assert.equal(result.daily.run_id,697);
  assert.equal(result.last_daily_execution.run_id,693);
});

test('research hours are attributed to exact trusted runs and manual dispatch never counts as native',()=>{
  const production={...run,head_sha:'a'.repeat(40),workflow_id:447895372,
    head_repository:{full_name:'pawansatoshi/GenLayer-Agent'}};
  const item={expired:false,workflow_run:{id:698,head_sha:production.head_sha,head_branch:'main'}};
  const hour={...item,name:'research-hour-2026-12-09T10Z'};
  const router={...item,name:'research-router-v2.byok_exclusion_unverified.benchmark_below_gate.0.x.0'};
  const scheduled=readRuntime({...production,event:'schedule'},[hour,router]);
  assert.equal(scheduled.hour.native,true);
  assert.equal(scheduled.router.local_score,0);
  assert.equal(scheduled.router.attempts,0);
  assert.equal(readRuntime({...production,event:'workflow_dispatch'},[hour]).hour.native,false);
  assert.equal(readRuntime(production,[hour,hour]).hour,null);
  assert.equal(readRuntime(production,[{...hour,workflow_run:{...item.workflow_run,head_sha:'b'.repeat(40)}}]).hour,null);
});
