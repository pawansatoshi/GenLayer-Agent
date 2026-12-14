'use strict';

const {createHash, createPublicKey, verify} = require('node:crypto');
const REPO = 'pawansatoshi/GenLayer-Agent';
const ISSUER = 'https://token.actions.githubusercontent.com';
const AUDIENCE = 'https://genlayer-698-gateway.vercel.app/transaction-coordination';
const WALLET = '0x804d703372a070525a8a8c633e98a87e2b52e3b4';
const HASH = /^0x[0-9a-f]{64}$/;
const DIGEST = /^[0-9a-f]{64}$/;
const POLICIES = Object.freeze({
  'wizard-one-attempt.yml':['push',61999],
  'odyssey-linked.yml':['push workflow_dispatch',61997],
  'link-agent-wallet.yml':['push workflow_dispatch',0],
  'ethpq-260-sign.yml':['push',0],
  'taskmarket-preflight.yml':['push',0],
  'argue-submit-proof.yml':['push',0],
  'partner-credit-check.yml':['push',0],
  'genlayer.yml':['push',0],
  'mission-monitor.yml':['schedule workflow_dispatch',0],
  'coordination-check.yml':['workflow_dispatch',-1],
});
const NETWORKS = Object.freeze({61999:'https://studio.genlayer.com/api',61997:'https://studio-dev.genlayer.com/api'});
const JWK_URL = ISSUER + '/.well-known/jwks';
let metadata;

class Denied extends Error {}

function requireInput(condition) {
  if (!condition) throw new Denied('coordination_denied');
}

function authorize(claims, now) {
  requireInput(claims.iss === ISSUER && claims.aud === AUDIENCE && claims.repository === REPO &&
    claims.repository_id === '1485421808' && claims.ref === 'refs/heads/main' && claims.run_attempt === '1' &&
    typeof claims.run_id === 'string' && /^\d{1,20}$/.test(claims.run_id) &&
    Number.isSafeInteger(claims.exp) && Number.isSafeInteger(claims.iat) && Number.isSafeInteger(claims.nbf) &&
    claims.exp > now && claims.nbf <= now + 15 && claims.iat <= now + 15 && now - claims.iat <= 360);
  requireInput(typeof claims.workflow_ref === 'string');
  const workflow = claims.workflow_ref.match(/^pawansatoshi\/GenLayer-Agent\/\.github\/workflows\/([a-z0-9-]+\.yml)@refs\/heads\/main$/)?.[1];
  requireInput(workflow && Object.hasOwn(POLICIES, workflow));
  const [events, chain] = POLICIES[workflow];
  requireInput(events.split(' ').includes(claims.event_name));
  return {workflow, chain, event:claims.event_name, owner:`${workflow}:${claims.run_id}`};
}

async function keyset(kid) {
  if (!metadata || Date.now() > metadata.expires || !metadata.keys.some(key => key.kid === kid)) {
    const response = await fetch(JWK_URL, {redirect:'error', signal:AbortSignal.timeout(5000)});
    if (!response.ok) throw Error('identity_keys_unavailable');
    const payload = await response.json();
    if (!Array.isArray(payload.keys)) throw Error('identity_keys_invalid');
    metadata = {keys:payload.keys, expires:Date.now()+60000};
  }
  return metadata.keys.find(key => key.kid === kid && key.kty === 'RSA' && key.use === 'sig' && key.alg === 'RS256');
}

async function authenticate(header, resolveKey=keyset, now=Math.floor(Date.now()/1000)) {
  requireInput(typeof header === 'string' && header.length <= 12000);
  const match = /^Bearer ([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)$/.exec(header);
  requireInput(match);
  let jwtHeader, claims;
  try {
    jwtHeader = JSON.parse(Buffer.from(match[1],'base64url'));
    claims = JSON.parse(Buffer.from(match[2],'base64url'));
  } catch { throw new Denied('coordination_denied'); }
  requireInput(jwtHeader && jwtHeader.alg === 'RS256' && typeof jwtHeader.kid === 'string' &&
    /^[A-Za-z0-9_-]{1,100}$/.test(jwtHeader.kid) && claims && typeof claims === 'object');
  // Reject unrelated audiences and repos before making a key lookup. Trust claims only after signature verification.
  const identity = authorize(claims, now);
  const jwk = await resolveKey(jwtHeader.kid);
  requireInput(jwk && verify('RSA-SHA256', Buffer.from(`${match[1]}.${match[2]}`),
    createPublicKey({key:jwk,format:'jwk'}), Buffer.from(match[3],'base64url')));
  return identity;
}

// Both the current lock and its operation records reside in one Redis hash.
// An interrupted operation never releases the lock simply because time elapsed.
const UPDATE = `
local key, verb, id, owner, workflow, chain, value, now = KEYS[1], ARGV[1], ARGV[2], ARGV[3], ARGV[4], tonumber(ARGV[5]), ARGV[6], ARGV[7]
local active = redis.call('HGET', key, 'active')
if verb == 'inspect' then
  if not active then return '{}' end
  return redis.call('HGET',key,active)
end
local mode = redis.call('HGET',key,'mode') or 'running'
if (verb == 'reserve' and mode ~= 'running') or
   ((verb == 'intent' or verb == 'broadcast') and mode ~= 'running' and mode ~= 'paused') then
  return 'operations_disabled'
end
local raw = redis.call('HGET',key,id)
if verb == 'reserve' then
  if raw then return 'duplicate' end
  if active then return 'busy' end
  if redis.call('HLEN',key) >= 10000 then return 'capacity' end
  local row = cjson.encode({operation=id, owner=owner, workflow=workflow, chain=chain, nonce=tonumber(value), stage='reserved', updated=now})
  redis.call('HSET',key,'active',id,id,row)
  return row
end
if not raw or active ~= id then return 'conflict' end
local row = cjson.decode(raw)
-- Only the server can issue acknowledge after an independent Portal read.
-- A new scheduled monitor may reconcile the old intent, never complete it directly.
local proof_readback = verb == 'acknowledge' and workflow == 'mission-monitor.yml' and
  row.workflow == workflow and row.chain == 0 and row.stage == 'intent' and value == id
if verb ~= 'reconcile' and verb ~= 'expire' and not proof_readback and row.owner ~= owner then
  return 'conflict'
end
if verb == 'intent' and row.stage == 'reserved' then
  row.stage = 'intent'
elseif verb == 'broadcast' and row.stage == 'intent' and row.chain > 0 then
  row.stage = 'broadcast'
  row.tx = value
elseif verb == 'associate' and row.stage == 'broadcast' and not row.protocol_tx then
  row.protocol_tx = value
elseif verb == 'complete' and row.stage == 'intent' and row.chain <= 0 then
  row.stage = 'confirmed'
  row.evidence = value
elseif verb == 'reconcile' and row.stage == 'broadcast' and (row.tx == value or row.protocol_tx == value) then
  row.stage = 'confirmed'
elseif verb == 'acknowledge' and row.stage == 'intent' and row.chain == 0 and value == id then
  row.stage = 'confirmed'
  row.evidence = value
elseif verb == 'expire' and row.stage == 'reserved' and row.updated <= value then
  row.stage = 'expired_unused'
else return 'conflict' end
row.updated = now
local result=cjson.encode(row)
redis.call('HSET',key,id,result)
if row.stage == 'confirmed' or row.stage == 'expired_unused' then redis.call('HDEL',key,'active') end
return result
`;

async function studio(chain, method, params) {
  const response = await fetch(NETWORKS[chain], {method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({jsonrpc:'2.0',id:698,method,params}),signal:AbortSignal.timeout(8000),redirect:'error'});
  if (!response.ok) throw Error('studio_read_unavailable');
  const out = await response.json();
  if (out.error || out.id !== 698 || !Object.hasOwn(out,'result')) throw Error('studio_read_unavailable');
  return out.result;
}

function nonce(value) {
  if (typeof value === 'number' && Number.isSafeInteger(value) && value >= 0) return value;
  if (typeof value === 'string' && /^0x[0-9a-f]{1,14}$/i.test(value)) {
    const result = Number(value);
    if (Number.isSafeInteger(result)) return result;
  }
  throw Error('nonce_unavailable');
}

async function finalized(row, read) {
  if (!row.tx || !HASH.test(row.tx) || !Object.hasOwn(NETWORKS,row.chain)) return null;
  if (nonce(await read(row.chain,'eth_chainId',[])) !== row.chain) return null;
  for (const hash of new Set([row.protocol_tx,row.tx].filter(value => HASH.test(value || '')))) {
    const tx = await read(row.chain,'eth_getTransactionByHash',[hash]);
    if (tx?.hash?.toLowerCase() === hash && tx.from_address?.toLowerCase() === WALLET &&
        nonce(tx.nonce) === row.nonce && tx.status === 'FINALIZED') return hash;
  }
  return null;
}

function namespace(chain) {
  return 'genlayer698:coordination:v1:'+ (chain === -1 ? 'probe' : 'wallet');
}

function safeStatus(row) {
  if (!row.operation) return {stage:'idle'};
  return {operation:row.operation,workflow:row.workflow,chain:row.chain,nonce:row.nonce,
    stage:row.stage,updated:row.updated,tx:row.protocol_tx || row.tx};
}

const digest = value=>createHash('sha256').update(value).digest('hex');
const settlement = digest('existing-portal-proof:taskmarket-internet-court');
const operationId = (workflow,operation)=>digest(`${operation===settlement?'settlement-proof':workflow}:${operation}`);

// Require all supplied aliases to agree. Older read-only responses can
// omit link flags, but cannot contradict the linked profile or wallet.
function matchesProfile(profile) {
  const agent=profile?.agent;
  if (agent?.id!==698 && agent?.id!=='698') return false;
  const keys=['address','wallet_address'].filter(k=>Object.hasOwn(agent,k));
  return keys.length>0 && keys.every(k=>typeof agent[k]==='string' && agent[k].toLowerCase()===WALLET) &&
    [profile,agent].every(row=>['linked','wallet_linked'].every(k=>!Object.hasOwn(row,k) || row[k]===true) &&
      (!Object.hasOwn(row,'rewards_held') || row.rewards_held===false));
}

async function acknowledged(row, portal) {
  if (!portal || row.stage !== 'intent' || row.chain !== 0) return false;
  const profile=await portal('agents/me/');
  if (!matchesProfile(profile)) return false;
  const matches = (workflow,name)=>row.operation===operationId(workflow,digest(name));
  if (matches('link-agent-wallet.yml','link-existing-agent-698-wallet')) return true;
  if (row.operation === operationId('mission-monitor.yml',settlement)) {
    if (profile.linked!==true && profile.agent.linked!==true) return false;
    const task=await portal('agents/tasks/taskmarket-internet-court/');
    const run=task?.run;
    const id=run && (Object.hasOwn(run,'receipt_id') ? run.receipt_id : run.id);
    const hashes=[run?.tx_hash,run?.transaction_hash,run?.settlement_tx_hash].filter(v=>v!==undefined);
    return task?.key==='taskmarket-internet-court' && task.proof==='taskmarket_purchase' &&
      task.done===true && run?.status==='verified' && run?.credited_glp===300 && run?.pending_glp===0 &&
      (typeof id==='string' || Number.isSafeInteger(id)) && /^[1-9][0-9]{0,19}$/.test(String(id)) &&
      hashes.length>0 &&
      hashes.every(v=>typeof v==='string' && v.toLowerCase()==='0xbe652949c85a87be8111afeddde51f741c97d0a684578715773d4909a99a0c73');
  }
  if (matches('partner-credit-check.yml','existing-portal-proof:pnp-ethpq')) {
    return (await portal('agents/tasks/pnp-ethpq/')).done === true;
  }
  const argue = '0x83027f16083b91c306cc7829f58262c65ea815cbaccc6e729653a3be5336aee7';
  if (matches('argue-submit-proof.yml','argue-existing-proof:'+argue)) {
    const status = await portal('agents/tasks/argue-fun/');
    const tx = status.run?.tx_hash || status.run?.transaction_hash || status.tx_hash;
    return typeof tx==='string' && tx.toLowerCase()===argue;
  }
  return false;
}

async function command(identity, input, store, read=studio, portal) {
  requireInput(input && typeof input === 'object' && !Array.isArray(input));
  const verb = input.action;
  if (identity.workflow==='mission-monitor.yml' && identity.event!=='schedule') requireInput(verb==='inspect');
  const run = (action,id='',value='') => store('EVAL',UPDATE,1,namespace(identity.chain),action,id,identity.owner,
    identity.workflow,String(identity.chain ?? 0),String(value),new Date().toISOString());
  if (verb === 'inspect' || verb === 'reconcile') {
    const row = JSON.parse(await run('inspect'));
    if (verb === 'reconcile' && row.stage === 'reserved' && Date.parse(row.updated) <= Date.now()-120000) {
      const expired = await run('expire',row.operation,new Date(Date.now()-120000).toISOString());
      return expired === 'conflict' ? {ok:false,error:expired} : {ok:true,...safeStatus(JSON.parse(expired))};
    }
    if (verb === 'reconcile' && await acknowledged(row,portal)) {
      const result = await run('acknowledge',row.operation,row.operation);
      return result === 'conflict' ? {ok:false,error:result} : {ok:true,...safeStatus(JSON.parse(result))};
    }
    const hash = verb === 'reconcile' ? await finalized(row,read) : null;
    if (!hash) return {ok:true,...safeStatus(row)};
    const result = await run('reconcile',row.operation,hash);
    return result === 'conflict' ? {ok:false,error:result} : {ok:true,...safeStatus(JSON.parse(result))};
  }
  requireInput(identity.chain !== null && typeof input.operation === 'string' && DIGEST.test(input.operation));
  if (identity.workflow === 'mission-monitor.yml') requireInput(input.operation === settlement);
  const id = operationId(identity.workflow,input.operation);
  let value = '';
  if (verb === 'reserve' && identity.chain > 0) {
    requireInput(Number.isSafeInteger(input.nonce) && input.nonce >= 0);
    if (nonce(await read(identity.chain,'eth_chainId',[])) !== identity.chain) throw Error('chain_mismatch');
    const [latest,pending] = await Promise.all(['latest','pending'].map(tag => read(identity.chain,'eth_getTransactionCount',[WALLET,tag])));
    if (nonce(latest) !== input.nonce || nonce(pending) !== input.nonce) return {ok:false,error:'nonce_conflict'};
    value = input.nonce;
  } else if (verb === 'broadcast' || verb === 'associate') {
    requireInput(identity.chain > 0 && typeof input.tx === 'string' && HASH.test(input.tx));
    value = input.tx;
  } else if (verb === 'complete') {
    requireInput(identity.chain <= 0 && typeof input.evidence === 'string' && DIGEST.test(input.evidence));
    value = input.evidence;
  } else requireInput(verb === 'reserve' || verb === 'intent');
  const result = await run(verb,id,value);
  if (['busy','duplicate','conflict','capacity','operations_disabled'].includes(result)) return {ok:false,error:result};
  return {ok:true,...safeStatus(JSON.parse(result))};
}

async function inspect(store) {
  const row = await store('EVAL',UPDATE,1,namespace(null),'inspect','','','','0','','');
  return safeStatus(JSON.parse(row));
}

const MODES = new Set(['running','paused','halted']);
const CONTROL = `
local current = redis.call('HGET',KEYS[1],'mode') or 'running'
if ARGV[1] ~= current or (current == 'halted' and ARGV[2] == 'paused') then return 'conflict' end
redis.call('HSET',KEYS[1],'mode',ARGV[2])
return ARGV[2]
`;

async function operationMode(store, change) {
  const key = namespace(null);
  if (change) {
    requireInput(MODES.has(change.expected) && MODES.has(change.mode));
    return store('EVAL', CONTROL, 1, key, change.expected, change.mode);
  }
  const mode = (await store('HGET',key,'mode')) ?? 'running';
  if (!MODES.has(mode)) throw Error('operations_mode_unavailable');
  return mode;
}

module.exports = {authenticate, matchesProfile, command, inspect, operationMode, Denied, _test:{AUDIENCE,ISSUER,UPDATE,authorize,finalized,namespace}};
