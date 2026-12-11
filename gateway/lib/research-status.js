'use strict';

const UPSTREAM = 'https://api.github.com/repos/MuncleUscles/pq-ratchets';
const revisions = [
  {pr:107, title:'leanPCS sumcheck', head:'795c0f0922700b07357eb94f8c77d65ab3db48b7', check:147540551525,
    superseded_by:152, candidate_gas:197403, frontier_gas:25710, next_limit:22960},
  {pr:108, title:'leanSPHINCS WOTS+C', head:'950a035df6bc3a2987f77bc038266f9992689d8d', check:147543266662,
    superseded_by:183, candidate_gas:11111, frontier_gas:5716, next_limit:4956},
];
const checked = '2026-12-10T05:07:00Z';

async function publicRecord(path) {
  const response = await fetch(UPSTREAM + path, {redirect:'error', signal:AbortSignal.timeout(4500),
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

module.exports = {current, review};
