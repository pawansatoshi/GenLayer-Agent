'use strict';

const KEY = 'genlayer698:research:v2';
const DAILY_BUDGET = 36;
const HOURLY_BUDGET = 2;
const LEASE_SECONDS = 20 * 60;
const ACTIONS = new Set(['research-admit','research-charge','research-audit','research-finish','research-check','research-intent']);
const AUDITS = new Set(['billing_unconfirmed','rate_limited','credential_unavailable','response_audited']);

const UPDATE = `
local key, action, hour, owner, now, delay, reason = KEYS[1], ARGV[1], ARGV[2], ARGV[3], tonumber(ARGV[4]), tonumber(ARGV[5]), ARGV[6]
local job = ARGV[7]
local state = cjson.decode(redis.call('GET',key) or '{"slots":{},"days":{},"blocked_until":0}')
local row = state.slots[hour]
local day = tostring(math.floor(now / 86400))
local used = state.days[day] or 0
local function result(status,recovered)
  return cjson.encode({state=status,lease_until=row and row.lease_until or nil,
    recovered=recovered or false,cloud_attempts_slot=row and row.attempts or 0,cloud_attempts_day=used,
    blocked_until=state.blocked_until})
end
local function save()
  for stamp,_ in pairs(state.slots) do
    if tonumber(stamp) < math.floor(now/3600) - 47 then state.slots[stamp] = nil end
  end
  for stamp,_ in pairs(state.days) do
    if tonumber(stamp) < tonumber(day) - 1 then state.days[stamp] = nil end
  end
  redis.call('SET',key,cjson.encode(state))
end
if action == 'research-admit' then
  if row and row.finished then return result('duplicate') end
  if row and row.lease_until > now then
    if row.owner == owner then return result('leased',row.recovered) end
    return result('duplicate')
  end
  local recovered = row ~= nil
  row = {owner=owner, lease_until=now+${LEASE_SECONDS}, attempts=row and row.attempts or 0, recovered=recovered}
  state.slots[hour] = row
  save()
  return result('leased',recovered)
end
if action == 'research-audit' then
  if not state.pending or state.pending.owner ~= owner or state.pending.hour ~= hour then
    return result('unreserved')
  end
  state.pending = nil
  if reason == 'billing_unconfirmed' then state.billing_blocked = true end
  state.blocked_until = math.max(state.blocked_until,now+delay)
  save()
  return result('recorded')
end
if not row or row.owner ~= owner then return result('stale_lease') end
if row.finished then
  if action == 'research-finish' then return result('completed') end
  return result('stale_lease')
end
if row.lease_until <= now then return result('stale_lease') end
if action == 'research-finish' then
  row.finished = true
  save()
  return result('completed')
end
if action == 'research-check' then return result('leased',row.recovered) end
if action == 'research-intent' then
  if row.lease_until - now < 180 then return result('stale_lease') end
  state.intents = state.intents or {}
  if state.intents[job] then return result('experiment_in_doubt') end
  local total = 0
  for _,_ in pairs(state.intents) do total = total + 1 end
  if total >= 64 then return result('experiment_journal_full') end
  state.intents[job] = {owner=owner, hour=hour}
  save()
  return result('reserved')
end
if row.lease_until - now < 60 then return result('stale_lease') end
if state.pending then return result('billing_pending') end
if state.billing_blocked then return result('billing_blocked') end
if state.blocked_until > now then return result('provider_cooldown') end
if used >= ${DAILY_BUDGET} then return result('daily_quota') end
if row.attempts >= ${HOURLY_BUDGET} then return result('hourly_quota') end
state.pending = {owner=owner,hour=hour}
row.attempts = row.attempts + 1
used = used + 1
state.days[day] = used
save()
return result('reserved')
`;

async function run(identity, input, store, {deny,mode,profile,now=Math.floor(Date.now()/1000)}) {
  deny(input && ACTIONS.has(input.action) && Number.isSafeInteger(input.hour));
  const thisHour = Math.floor(now/3600);
  deny(input.hour >= thisHour-1 && input.hour <= thisHour);
  const action = input.action;
  const delay = input.delay ?? 0;
  const reason = input.reason ?? '';
  const job = input.job ?? '';
  deny(action === 'research-intent' ? typeof job === 'string' && /^[0-9a-f]{64}$/.test(job) : job === '');
  if (action === 'research-audit') {
    deny(AUDITS.has(reason) && Number.isSafeInteger(delay) && delay >= 0 && delay <= 86400);
  } else deny(delay === 0 && reason === '');
  if (['research-admit','research-charge','research-check','research-intent'].includes(action) && await mode(store) !== 'running') {
    return {ok:true,state:'owner_halt'};
  }
  if (action === 'research-admit') {
    if (!profile) return {ok:true,state:'identity_unavailable'};
    const who = (await profile('agents/me/'))?.agent;
    const wallet = who?.address || who?.wallet_address;
    if (String(who?.id) !== '698' || typeof wallet !== 'string' ||
        wallet.toLowerCase() !== '0x804d703372a070525a8a8c633e98a87e2b52e3b4') {
      return {ok:true,state:'identity_mismatch'};
    }
  }
  const encoded = await store('EVAL',UPDATE,1,KEY,action,input.hour,identity.owner,now,delay,reason,job);
  return {ok:true,...JSON.parse(encoded)};
}

module.exports={run,_test:{KEY,DAILY_BUDGET,HOURLY_BUDGET,LEASE_SECONDS}};
