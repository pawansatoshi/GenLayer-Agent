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

function summarize(rows, now = Date.now()) {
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
    const state = row.conclusion === 'success' ? 'success' : running.has(row.status) ? 'in_progress' : row.conclusion ? 'failed' : 'unknown';
    const record = {id:row.id, status:row.conclusion || row.status, created_at:new Date(created).toISOString()};
    if (!last || record.created_at > last.created_at) last=record;
    if (state === 'success' && (!heartbeat || record.created_at > heartbeat.created_at)) heartbeat=record;
    const previous = matched.get(slot);
    const rank = {unknown:0, failed:1, in_progress:2, success:3};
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

module.exports = {summarize};
