'use strict';

const config = require('./mission-schedule.json');
const HOUR = 3600000;
const cronOffset = cron=>Number(cron.split(' ')[0])*60000;
const MINUTE = cronOffset(config.primary);
const GRACE = config.max_arrival_delay_minutes*60000;
const DEADLINE = cronOffset(config.fallback)+GRACE;
const RUN_PREFIX = 'Agent 698 mission reconciliation • ';
const DELAY = 15 * 60000;
// GitHub's creation timestamp for mission-monitor.yml on the default branch.
const MONITOR_CREATED = Date.parse('2026-12-08T09:39:04Z');
const running = new Set(['queued','in_progress','waiting','requested','pending']);
const HOUR_ARTIFACT = /^mission-hour-(\d{4}-\d{2}-\d{2}T\d{2}Z)$/;
const SHA = /^[0-9a-f]{40}$/;

function summarize(rows, artifacts, now = Date.now()) {
  const byRun = new Map();
  for (const artifact of artifacts) {
    const label = HOUR_ARTIFACT.exec(artifact?.name);
    const run = artifact?.workflow_run;
    if (!label || artifact.expired !== false || !Number.isSafeInteger(artifact.id) || artifact.id <= 0
        || !Number.isSafeInteger(artifact.size_in_bytes) || artifact.size_in_bytes <= 0
        || run?.head_branch !== 'main' || !Number.isSafeInteger(run.id) || !SHA.test(run.head_sha)) continue;
    const key = `${run.id}:${label[1]}:${run.head_sha}`;
    if (!byRun.has(key)) byRun.set(key,new Set());
    byRun.get(key).add(artifact.id);
  }
  const latestSlot = Math.floor((now - MINUTE) / HOUR);
  const cutoff = Math.floor((now - DEADLINE) / HOUR);
  const matched = new Map();
  let last = null, heartbeat = null;
  for (const row of rows) {
    const created = Date.parse(row.created_at);
    if (row.head_branch !== 'main' || row.event !== 'schedule' || !Number.isSafeInteger(row.id)
        || row.id <= 0 || !Number.isFinite(created) || created > now) continue;
    const tagged = row.display_title?.startsWith(RUN_PREFIX);
    const cron = tagged ? row.display_title.slice(RUN_PREFIX.length) : config.primary;
    if (![config.primary,config.fallback].includes(cron)) continue;
    const offset = cronOffset(cron);
    const slot = Math.floor((created-offset)/HOUR);
    const lateness = created-(slot*HOUR+offset);
    if (tagged && lateness > GRACE) continue;
    const hour = new Date(slot*HOUR).toISOString().slice(0,13)+'Z';
    const attested = byRun.get(`${row.id}:${hour}:${row.head_sha}`)?.size === 1;
    const state = row.conclusion === 'success' ? (attested ? 'success' : 'unconfirmed') :
      running.has(row.status) ? 'in_progress' : row.conclusion ? 'failed' : 'unknown';
    const record = {id:row.id, status:row.conclusion || row.status, created_at:new Date(created).toISOString()};
    if (!last || record.created_at > last.created_at) last=record;
    if (state === 'success' && (!heartbeat || record.created_at > heartbeat.created_at)) heartbeat=record;
    const previous = matched.get(slot);
    const rank = {unknown:0, failed:1, unconfirmed:2, in_progress:3, success:4};
    if (!previous || rank[state] > rank[previous.state] || (state === previous.state && record.created_at < previous.created_at)) {
      matched.set(slot,{...record,state,delay_minutes:Math.floor(lateness/60000),delayed:lateness>=DELAY,
        source:tagged ? (cron===config.primary ? 'primary' : 'fallback') : 'legacy'});
    }
  }
  const slotRecord = (slot, empty) => ({nominal_at:new Date(slot*HOUR+MINUTE).toISOString(),
    ...(matched.get(slot) || {state:empty})});
  const slots = Array.from({length:24},(_,index)=>{
    const slot=cutoff-23+index;
    return slotRecord(slot,slot*HOUR+MINUTE < MONITOR_CREATED ? 'before_activation' : 'missed');
  });
  const uninterrupted = slots.toReversed().findIndex(row=>row.state!=='success');
  return {last, last_success:heartbeat, next_nominal_at:new Date((latestSlot+1)*HOUR+MINUTE).toISOString(),
    successful_slots_24h:slots.filter(row=>row.state==='success').length,
    consecutive_successful_slots:uninterrupted === -1 ? slots.length : uninterrupted,
    expected_slots_24h:slots.filter(row=>row.state!=='before_activation').length, slots,
    current:latestSlot>cutoff ? slotRecord(latestSlot,'awaiting') : null};
}

async function readCoverage(read) {
  const [runs, first] = await Promise.all([
    read('workflows/mission-monitor.yml/runs?branch=main&event=schedule&per_page=60'),
    read('artifacts?per_page=100&page=1'),
  ]);
  if (!Array.isArray(runs.workflow_runs) || !Array.isArray(first.artifacts) || !Number.isSafeInteger(first.total_count)
      || first.total_count < 0) {
    throw Error('Invalid GitHub schedule evidence');
  }
  // Successful hours require an artifact from the same main-branch run.
  // Missing metadata remains unconfirmed when the bounded index is full.
  const pages = Math.min(3, Math.ceil(first.total_count/100));
  const rest = await Promise.all(Array.from({length:Math.max(0,pages-1)},
    (_,index)=>read(`artifacts?per_page=100&page=${index+2}`)));
  if (!rest.every(page=>Array.isArray(page.artifacts))) throw Error('Invalid GitHub artifact evidence');
  return summarize(runs.workflow_runs,[first,...rest].flatMap(page=>page.artifacts));
}

module.exports = {summarize,readCoverage};
