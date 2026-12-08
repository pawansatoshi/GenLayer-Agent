'use strict';

const HOUR = 3600000;
const MINUTE = 17 * 60000;

function summarize(rows, now = Date.now()) {
  const nominal = Math.floor(now / HOUR) * HOUR + MINUTE;
  const next = nominal > now ? nominal : nominal + HOUR;
  // Allow the latest slot 15 minutes to arrive before evaluating coverage.
  const cutoff = Math.floor((now - MINUTE - 15 * 60000) / HOUR);
  const successful = new Set();
  let last = null;
  for (const row of rows) {
    const created = Date.parse(row.created_at);
    if (row.head_branch !== 'main' || row.event !== 'schedule' || !Number.isSafeInteger(row.id)
        || row.id <= 0 || !Number.isFinite(created) || created > now) continue;
    if (!last || created > Date.parse(last.created_at)) {
      last = {id:row.id, status:row.conclusion || row.status, created_at:new Date(created).toISOString()};
    }
    const slot = Math.floor((created - MINUTE) / HOUR);
    if (row.conclusion === 'success' && slot > cutoff - 24 && slot <= cutoff) successful.add(slot);
  }
  return {last, next_nominal_at:new Date(next).toISOString(), successful_slots_24h:successful.size};
}

module.exports = {summarize};
