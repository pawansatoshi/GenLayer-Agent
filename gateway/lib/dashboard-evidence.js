'use strict';

const GH = 'https://github.com/pawansatoshi/GenLayer-Agent';
const CHECKED = '2026-12-08T19:56:16Z';
const HISTORY = Object.freeze([
  {id:'wizard:participation', mission:'wizard', amount:50, observed_at:CHECKED, url:GH+'/actions/runs/48147844544'},
  {id:'odyssey:complete', mission:'odyssey', amount:50, observed_at:CHECKED, url:GH+'/actions/runs/48147844544'},
  {id:'pnp-ethpq:observed-credit', mission:'pnp-ethpq', amount:300, observed_at:CHECKED, url:GH+'/actions/runs/48147844544'},
  {id:'taskmarket-internet-court:507', mission:'taskmarket-internet-court', amount:300, observed_at:CHECKED,
    tx:'0xbe652949c85a87be8111afeddde51f741c97d0a684578715773d4909a99a0c73',url:GH+'/actions/runs/48152631969'},
]);
const proof = '0x83027f16083b91c306cc7829f58262c65ea815cbaccc6e729653a3be5336aee7';
const partnerKeys = ['pnp-ethpq','argue-fun','taskmarket-internet-court'];
const nonnegative = value => Number.isSafeInteger(value) && value >= 0 ? value : null;
const timestamp = value => typeof value === 'string' && Number.isFinite(Date.parse(value)) ? new Date(value).toISOString() : null;

function partner(key, detail) {
  if (detail?.key !== key || !partnerKeys.includes(key)) return null;
  const run = detail.run;
  if (key === 'argue-fun' && String(run?.tx_hash || run?.transaction_hash || '').toLowerCase() !== proof) return null;
  const pending = nonnegative(run?.pending_glp);
  const credit = run?.status === 'verified' ? (nonnegative(run.credited_glp) ??
    (pending > 0 ? null : nonnegative(run.reward_glp))) : null;
  const state = run?.status === 'verified' && !credit ? 'verified_without_credit' :
    {pending:'pending_verification', verified:'credited', rejected:'rejected'}[run?.status];
  const submitted = timestamp(run?.created_at || run?.submitted_at);
  // Task status can expose only its latest run. A verified current run is
  // evidence of at least one credit, with no inference about the other runs.
  const ethpq = key === 'pnp-ethpq' ? {
    verified_runs_minimum:credit > 0 ? 1 : null,
    pending_glp:pending,
  } : {};
  return {key, state:state || 'unavailable', credited_glp:credit,
    potential_glp:nonnegative(detail.reward_glp), submitted_at:submitted, ...ethpq,
    ...(key === 'argue-fun' ? {tx:proof,
      report_completed_at:'2026-12-07T06:18:32Z'} : {})};
}

function catalogSummary(profile, missions) {
  const eligible = missions.filter(row=>!row.locked);
  if (!Array.isArray(profile.tasks) || eligible.length !== profile.tasks.length ||
      new Set(missions.map(row=>row.key)).size !== missions.length ||
      eligible.some(row => typeof row.done !== 'boolean')) return {completed:null, open:null, eligible:null};
  return {completed:eligible.filter(row=>row.done).length, open:eligible.filter(row=>!row.done).length, eligible:eligible.length};
}

function accounting(recent, partners) {
  const pending = partners.find(row=>row.key==='argue-fun' && row.state==='pending_verification');
  return {season_2_glp:null, season_2_rank:null, community_points:null, community_rank:null, builder_points:null,
    contributions:null, account_status:'unavailable_for_agent_scope',
    // This independent task verification can overlap the recent receipt window.
    argue_history:{amount:150,observed_at:'2026-12-13T23:06:17Z',
      url:GH+'/actions/runs/49187804334/job/151315551626'},
    verified_history_glp:HISTORY.reduce((sum,row)=>sum+row.amount,0), verified_history:HISTORY,
    recent, pending_argue_glp:pending?.potential_glp ?? null};
}

// Cache normalized read responses per running gateway instance. Authentication still runs for every request.
function readCache(loader, {ttl, stale = 0, now = Date.now} = {}) {
  let value, checked, pending;
  return async function read() {
    if (checked !== undefined && now() - checked < ttl) return {data:value, checked_at:new Date(checked).toISOString(), state:'fresh'};
    pending ??= Promise.resolve().then(loader).then(data => {
      if (data === null || data === undefined) throw Error('Source unavailable');
      value=data;
      checked=now();
      return {data:value, checked_at:new Date(checked).toISOString(), state:'fresh'};
    }).catch(() => checked !== undefined && now() - checked <= stale
      ? {data:value, checked_at:new Date(checked).toISOString(), state:'stale'}
      : {data:null, checked_at:null, state:'unavailable'}).finally(()=>{pending=undefined;});
    return pending;
  };
}
module.exports = {partner, partnerKeys, catalogSummary, accounting, readCache, timestamp};
