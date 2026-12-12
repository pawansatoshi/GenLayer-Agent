'use strict';

const {readCache,timestamp}=require('./dashboard-evidence');
const UPSTREAM = 'https://api.github.com/repos/MuncleUscles/pq-ratchets';
const OWN = 'https://api.github.com/repos/pawansatoshi/GenLayer-Agent';
const EXPERIMENTS = [
  ['research/agent698-radix16-carry',449542223],
  ['research/agent698-falcon-compiler-repair',449742759],
  ['research/agent698-mldsa-unpackz-third',450277969]
];
const LINKED_PRS = [280,284];
const revisions = [
  {pr:107, title:'leanPCS sumcheck', head:'795c0f0922700b07357eb94f8c77d65ab3db48b7', check:147540551525,
    superseded_by:152, candidate_gas:197403, frontier_gas:25710, next_limit:22960},
  {pr:108, title:'leanSPHINCS WOTS+C', head:'950a035df6bc3a2987f77bc038266f9992689d8d', check:147543266662,
    superseded_by:183, candidate_gas:11111, frontier_gas:5716, next_limit:4956},
];
const checked = '2026-12-10T05:07:00Z';

async function publicRecord(path, repo=UPSTREAM) {
  const response = await fetch(repo + path, {redirect:'error', signal:AbortSignal.timeout(4500),
    headers:{Accept:'application/vnd.github+json'}});
  return response.ok ? response.json() : null;
}

async function review(revision, read = publicRecord) {
  const {pr,title,head,check,superseded_by} = revision;
  const out = {pr,title,status:'unavailable'};
  const pull = await read(`/pulls/${pr}`);
  if (pull?.number !== pr || pull.base?.ref !== 'research' || pull.user?.login !== 'pawansatoshi') return out;
  if (pull.head?.sha !== head) return {...out,status:'revision_changed'};
  const result = await read(`/check-runs/${check}`);
  const passed = result?.id === check && result.head_sha === head && result.app?.slug === 'github-actions'
    && result.name === 'open-mathematics/preflight' && result.status === 'completed' && result.conclusion === 'success';
  return {...out, status:pull.merged === true ? 'merged' : pull.state === 'open' ? 'open' : 'closed', preflight:passed,
    ...(superseded_by ? {superseded_by} : {}), ...(revision.candidate_gas ? {
      candidate_gas:revision.candidate_gas, frontier_gas:revision.frontier_gas, next_limit:revision.next_limit,
      frontier_checked_at:checked,
    } : {})};
}

let cached, inFlight;
async function current() {
  if (cached && cached.until > Date.now()) return cached.rows;
  inFlight ??= Promise.all(revisions.map(revision=>review(revision).catch(()=>({pr:revision.pr,title:revision.title,status:'unavailable'}))))
    .then(rows=>{
      cached = {rows,until:Date.now() + 15 * 60 * 1000};
      return rows;
    }).finally(()=>{inFlight = null;});
  return inFlight;
}

async function trackedResearch(read=publicRecord) {
  const experiments = EXPERIMENTS.map(async ([branch,workflow])=>{
    const result=await read(`/actions/workflows/${workflow}/runs?branch=${encodeURIComponent(branch)}&per_page=1`,OWN);
    const run=result?.workflow_runs?.[0];
    if (run?.head_branch !== branch || run.workflow_id !== workflow || run.head_repository?.full_name !== 'pawansatoshi/GenLayer-Agent' ||
        !/^[0-9a-f]{40}$/.test(run.head_sha || '') || !Number.isSafeInteger(run.id) || run.id <= 0 ||
        !timestamp(run.created_at)) return {branch,status:'unavailable'};
    const status = run.status !== 'completed' ? 'in_progress' :
      ['failure','success','cancelled','skipped'].includes(run.conclusion) ? run.conclusion : 'unavailable';
    return {branch,status,commit:run.head_sha,run_id:run.id,at:timestamp(run.created_at)};
  });
  const upstream = LINKED_PRS.map(async pr=>{
    const result=await read('/pulls/'+pr,UPSTREAM);
    if (result?.number !== pr) return {pr,status:'unavailable'};
    return {pr,status:result.merged === true ? 'merged' :
      ['open','closed'].includes(result.state) ? result.state : 'unavailable'};
  });
  const readings=await Promise.allSettled([...experiments,...upstream]);
  if (readings.every(row=>row.status==='rejected')) throw Error('Tracked research unavailable');
  return {experiments:readings.slice(0,EXPERIMENTS.length).map((row,i)=>row.value ?? {branch:EXPERIMENTS[i][0],status:'unavailable'}),
    upstream:readings.slice(EXPERIMENTS.length).map((row,i)=>row.value ?? {pr:LINKED_PRS[i],status:'unavailable'})};
}

const tracked = readCache(trackedResearch,{ttl:15*60000,stale:60*60000});

module.exports = {current,review,tracked,trackedResearch};
