'use strict';

const {readCache, timestamp} = require('./dashboard-evidence');
const {readCoverage} = require('./schedule');

const REPOSITORY = 'pawansatoshi/GenLayer-Agent';
const GITHUB = 'https://api.github.com/repos/' + REPOSITORY + '/actions/';
const MODELS = {local:'Qwen2.5 0.5B Instruct (local CPU)', or0:'Gemma 4 26B (OpenRouter free)',
  or1:'LFM 3 1.7B (OpenRouter free)', det:'Deterministic ranking', none:null};
const LABEL = /^intelligence-v([12])\.(local|or0|or1|det|none)\.(verified|failed|exhausted|duplicate|deferred)\.(r4-bottom|r4-middle|r5|r6|r7|none)\.(8192|0)\.([0-5])\.([0-4])\.([0-6])\.(disabled|available|no_route|unavailable|unprobed)\.(\d{1,6})\.(\d{1,6})\.(passed|timed_out|failed|screened_out|frontier_unavailable|unmeasured)(?:\.(\d{1,6})\.(\d{1,6})\.(\d{1,6})\.([0-5])\.(none|fewer_products|carry_margin|wider_coverage|baseline_comparison))?$/;
const OUTCOME = /^outcomes-v1\.(checkpointed|proof_ready_for_review|reviewed_hypotheses_exhausted|daily_complete_or_in_progress|frontier_unavailable)\.(\d{1,3})\.([0-4])\.(\d{1,3})$/;
const ROUTER = /^research-router-v2\.([a-z][a-z0-9_]{0,54})\.([a-z][a-z0-9_]{0,54})\.([0-2])\.([0-3x])\.([0-3x])$/;
const HOUR = /^research-hour-(\d{4}-\d{2}-\d{2}T\d{2})Z$/;
const EXECUTION_INDEX = 'outcome-execution-v1';
const RESEARCH_WORKFLOW = 447895372;
// The first measured run predates the separate artifact index.
const FIRST_EXECUTION = 48932026750;
const EVENTS = new Set(['schedule','push','workflow_dispatch']);

async function official(path) {
  const response = await fetch(GITHUB + path, {redirect:'error', signal:AbortSignal.timeout(4500),
    headers:{Accept:'application/vnd.github+json'}});
  if (!response.ok) throw Error('Public GitHub evidence unavailable');
  return response.json();
}

function readMarker(run, artifacts) {
  if (run.head_branch !== 'main' || !EVENTS.has(run.event) || run.conclusion !== 'success'
      || !Number.isSafeInteger(run.id) || run.id <= 0 || !timestamp(run.created_at) || !Array.isArray(artifacts)) return null;
  const valid = [];
  for (const artifact of artifacts) {
    if (artifact.expired !== false || artifact.workflow_run?.id !== run.id || artifact.workflow_run?.head_branch !== 'main') continue;
    const match = typeof artifact.name === 'string' && LABEL.exec(artifact.name);
    if (!match) continue;
    const [,version,engine,state,design,monomials,verified,observed,attempts,router,gas,bytes,proof,best,delta,pr,remaining,reason] = match;
    const certified = monomials === '8192';
    const hasDesign = state === 'failed' || certified;
    const measured = proof !== 'unmeasured';
    const frontier = Number(best)>Number(delta) && Number(delta)>0 && Number(pr)>0
      ? {best_gas:Number(best),cutoff:Number(best)-Number(delta),upstream_pr:Number(pr)} : null;
    if ((version==='1') !== (best===undefined) || (version==='2' && !frontier && [best,delta,pr].some(value=>value!=='0'))
        || hasDesign !== (design !== 'none') || hasDesign !== (engine !== 'none')
        || (state === 'verified' && !certified) || (state === 'failed' && certified) || (certified && verified === '0')
        || (measured && !certified) || measured !== (Number(gas)>0 && Number(bytes)>0)
        || (proof === 'passed' && Number(bytes)>2048) || (version==='2' && Number(verified)+Number(remaining)>5)
        || (!hasDesign && reason!==undefined && reason!=='none')) continue;
    valid.push({engine,model:MODELS[engine],state,design:hasDesign?design:null,monomials:Number(monomials),
      verified_designs:Number(verified),observed_sources:Number(observed),cloud_attempts_today:Number(attempts),
      cloud_daily_cap:6,router,official_evm_equivalence:proof === 'passed',full_proof:proof,
      corpus_gas:measured?Number(gas):null,runtime_bytes:measured?Number(bytes):null,frontier,
      remaining_designs:remaining===undefined?null:Number(remaining),decision_reason:reason??null,trigger:run.event,
      run_id:run.id,created_at:timestamp(run.created_at)});
  }
  return valid.length === 1 ? valid[0] : null;
}

function readOutcome(run, artifacts) {
  if (run.conclusion !== 'success' || run.head_branch !== 'main' || !EVENTS.has(run.event) ||
      !/^[0-9a-f]{40}$/.test(run.head_sha || '') || !timestamp(run.created_at) || !Array.isArray(artifacts)) return null;
  const rows = [];
  for (const artifact of artifacts) {
    if (artifact.expired !== false || artifact.workflow_run?.id !== run.id ||
        artifact.workflow_run?.head_branch !== 'main' || artifact.workflow_run?.head_sha !== run.head_sha) continue;
    const marker = typeof artifact.name === 'string' && OUTCOME.exec(artifact.name);
    if (marker) {
      const [,state,queued,executed,ready] = marker;
      rows.push({state,queued:Number(queued),executed:Number(executed),ready:Number(ready),
        at:timestamp(run.created_at),run_id:run.id,trigger:run.event});
    }
  }
  return rows.length === 1 ? rows[0] : null;
}

function readRuntime(run, artifacts) {
  if (run.workflow_id !== RESEARCH_WORKFLOW || run.head_repository?.full_name !== REPOSITORY ||
      run.conclusion !== 'success' || run.head_branch !== 'main' || !EVENTS.has(run.event) ||
      !/^[0-9a-f]{40}$/.test(run.head_sha || '') || !timestamp(run.created_at) || !Array.isArray(artifacts)) return {};
  const routes = [], hours = [];
  for (const row of artifacts) {
    if (row.expired !== false || row.workflow_run?.id !== run.id ||
        row.workflow_run?.head_branch !== 'main' || row.workflow_run?.head_sha !== run.head_sha ||
        typeof row.name !== 'string') continue;
    const score = value => value === 'x' ? null : Number(value);
    const route = ROUTER.exec(row.name);
    if (route) routes.push({cloud:route[1],local:route[2],attempts:Number(route[3]),
      cloud_score:score(route[4]),local_score:score(route[5]),run_id:run.id,at:timestamp(run.created_at)});
    const hour = HOUR.exec(row.name);
    const start = hour && timestamp(hour[1]+':00:00Z');
    if (start && Date.parse(start) <= Date.parse(run.created_at) &&
        Date.parse(run.created_at) - Date.parse(start) < 90*60000) {
      hours.push({at:start,event:run.event,native:run.event==='schedule',run_id:run.id});
    }
  }
  return {router:routes.length===1 ? routes[0] : null, hour:hours.length===1 ? hours[0] : null};
}

async function previousExecution(read) {
  const index = await read(`artifacts?name=${EXECUTION_INDEX}&per_page=12`).catch(()=>null);
  const ids = (Array.isArray(index?.artifacts) ? index.artifacts : [])
    .filter(row=>row.name===EXECUTION_INDEX && row.expired===false &&
      row.workflow_run?.head_branch==='main' && Number.isSafeInteger(row.workflow_run.id) && row.workflow_run.id>0 &&
      timestamp(row.created_at))
    .sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at))
    .map(row=>row.workflow_run.id);
  const candidates = [...new Set(ids)].slice(0,3);
  candidates.push(FIRST_EXECUTION);
  for (const id of candidates) {
    try {
      const run = await read(`runs/${id}`);
      if (run.id!==id || run.workflow_id!==RESEARCH_WORKFLOW || run.head_repository?.full_name!==REPOSITORY) continue;
      const {artifacts}=await read(`runs/${id}/artifacts?per_page=10`);
      const execution=readOutcome(run,artifacts);
      if (execution?.executed>0) return execution;
    } catch {
      // Continue to another retained, independently attributed run.
    }
  }
  return null;
}

async function researchEvidence(read=official) {
  const result = await read('workflows/intelligence.yml/runs?branch=main&status=success&per_page=4');
  if (!Array.isArray(result.workflow_runs)) throw Error('Invalid research workflow results');
  const runs = result.workflow_runs.filter(row=>row.head_branch==='main' && EVENTS.has(row.event)
    && Number.isSafeInteger(row.id) && row.id > 0);
  const observations = await Promise.allSettled(runs.map(async run=>{
    const {artifacts} = await read(`runs/${run.id}/artifacts?per_page=10`);
    return {marker:readMarker(run,artifacts),outcome:readOutcome(run,artifacts), runtime:readRuntime(run,artifacts)};
  }));
  const observed = observations.flatMap(row=>row.status==='fulfilled' ? [row.value] : []);
  const evidence = observed.flatMap(row=>row.marker ? [row.marker] : []);
  if (runs.length && !evidence.length && !observed.some(row=>row.runtime.hour)) throw Error('Research evidence is missing');
  const outcomes = observed.flatMap(row=>row.outcome ? [row.outcome] : []);
  return {latest:evidence[0] ?? null, last_verified:evidence.find(row=>row.monomials===8192) ?? null,
    daily:outcomes[0] ?? null,
    router:observed.find(row=>row.runtime.router)?.runtime.router ?? null,
    last_research_hour:observed.find(row=>row.runtime.hour)?.runtime.hour ?? null,
    last_native_research_hour:observed.find(row=>row.runtime.hour?.native)?.runtime.hour ?? null,
    last_daily_execution:outcomes.find(row=>row.executed > 0) ?? await previousExecution(read)};
}

const research = readCache(researchEvidence,{ttl:5*60000,stale:30*60000});
const missions = readCache(()=>readCoverage(official),{ttl:5*60000,stale:30*60000});

async function snapshot() {
  const [intelligence, schedule] = await Promise.all([research(), missions()]);
  return {agent:698,intelligence,schedule};
}

module.exports = {snapshot,readMarker,readOutcome,readRuntime,researchEvidence,missions};
