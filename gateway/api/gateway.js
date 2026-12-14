'use strict';
const crypto = require('node:crypto');
const coordination = require('../lib/coordination');
const evidence = require('../lib/dashboard-evidence');
const publicIntelligence = require('../lib/public-intelligence');
const CLIENT = 'https://chatgpt.com/oauth/client.json';
const REDIRECT = 'https://chatgpt.com/connector_platform_oauth_redirect';
const SCOPE = 'genlayer:read';
const LOGIN_TTL = 900;
const UPSTREAM = 'https://portal-admin.genlayer.foundation/api/v1/';
const DASHBOARD_COOKIE = '__Host-agent698';
const DASHBOARD_TTL = 900;
const rand = () => crypto.randomBytes(32).toString('base64url');
const digest = s => crypto.createHash('sha256').update(s).digest('base64url');
const eq = (a,b) => typeof a === 'string' && typeof b === 'string' &&
  crypto.timingSafeEqual(Buffer.from(digest(a)),Buffer.from(digest(b)));
const safeToken = s => typeof s === 'string' && /^[A-Za-z0-9_-]{43}$/.test(s);
const pkceVerifier = s => typeof s === 'string' && /^[A-Za-z0-9._~-]{43,128}$/.test(s);
function configChecks(env=process.env) {
  const origin=(env.GATEWAY_ORIGIN||'').trim();
  const redis=(env.UPSTASH_REDIS_REST_URL||'').trim();
  let originOk=false, redisOk=false;
  try { const u=new URL(origin); originOk=u.protocol==='https:' && u.origin===origin; } catch {}
  try { const u=new URL(redis); redisOk=u.protocol==='https:' && u.hostname.endsWith('.upstash.io') && !u.username && !u.password && u.pathname==='/' && !u.search && !u.hash && !u.port; } catch {}
  return {origin_valid:originOk, redis_url_valid:redisOk,
    redis_token_present:!!(env.UPSTASH_REDIS_REST_TOKEN||'').trim(),
    portal_key_present:!!(env.GENLAYER_PORTAL_API_KEY||'').trim(),
    owner_code_valid:/^[A-Za-z0-9_-]{32,128}$/.test((env.GATEWAY_OWNER_CODE||'').trim())};
}
function config(env=process.env) {
  if(!Object.values(configChecks(env)).every(Boolean)) return null;
  const origin=env.GATEWAY_ORIGIN.trim(), redis=env.UPSTASH_REDIS_REST_URL.trim();
  return {origin,redis,redisToken:env.UPSTASH_REDIS_REST_TOKEN.trim(),
    portalKey:env.GENLAYER_PORTAL_API_KEY.trim(),owner:env.GATEWAY_OWNER_CODE.trim(),
    resource:origin+'/mcp'};
}
async function redis(c,...args) {
  const res=await fetch(c.redis,{method:'POST',redirect:'error',
    headers:{Authorization:'Bearer '+c.redisToken,'Content-Type':'application/json'},
    body:JSON.stringify(args),signal:AbortSignal.timeout(8000)});
  if(!res.ok) throw Error('storage');
  const body=await res.json(); if(body.error) throw Error('storage');
  return body.result;
}
const key=(kind,t)=>'genlayer698:oauth:v1:'+kind+':'+digest(t);
async function put(c,kind,t,obj,ttl) {
  if(await redis(c,'SET',key(kind,t),JSON.stringify(obj),'EX',ttl,'NX')!=='OK') throw Error('storage');
}
async function get(c,kind,t,consume=false) {
  const val=await redis(c,consume?'GETDEL':'GET',key(kind,t));
  return typeof val==='string'?JSON.parse(val):null;
}
async function rate(c,kind,max,seconds) {
  const n=await redis(c,'EVAL',"local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return n",1,'genlayer698:rate:'+kind,seconds);
  return Number.isInteger(n)&&n<=max;
}
function send(res,status,body) {
  res.status(status).setHeader('Content-Type','application/json; charset=utf-8');
  return res.end(JSON.stringify(body));
}
function bad(res,err,status=400){return send(res,status,{error:err});}
function body(req) {
  const raw=Buffer.isBuffer(req.body)?req.body.toString('utf8'):req.body;
  if(typeof raw==='string') {
    if(Buffer.byteLength(raw)>16000) throw Error('body');
    if(String(req.headers['content-type']).toLowerCase().includes('application/x-www-form-urlencoded')) {
      const params=new URLSearchParams(raw);
      const result=Object.create(null);
      for(const [k,v] of params) {
        if(Object.hasOwn(result,k)) throw Error('duplicate form field');
        result[k]=v;
      }
      return result;
    }
    return JSON.parse(raw);
  }
  if(raw instanceof URLSearchParams) return body({...req,body:raw.toString()});
  if(raw && typeof raw==='object' && !Array.isArray(raw) && JSON.stringify(raw).length<=16000) return raw;
  return {};
}
// A signed, short-lived form carries the original OAuth request across serverless
// instances. Redis is used for atomic replay prevention, not for loading the form.
function formSignature(c,payload) {
  const key=crypto.createHmac('sha256',c.portalKey).update('genlayer698:form:v2:'+c.owner).digest();
  return crypto.createHmac('sha256',key).update(payload).digest('base64url');
}
function issueForm(c,q,flow,now=Date.now()) {
  const payload=Buffer.from(JSON.stringify({v:2,flow,state:q.state,challenge:q.code_challenge,
    resource:c.resource,client:CLIENT,redirect:REDIRECT,scope:SCOPE,iat:now,exp:now+LOGIN_TTL*1000})).toString('base64url');
  return payload+'.'+formSignature(c,payload);
}
function readForm(c,q,now=Date.now()) {
  if(!safeToken(q.flow)||typeof q.form_token!=='string'||q.form_token.length>6000)return null;
  const parts=q.form_token.split('.');
  if(parts.length!==2||!/^[A-Za-z0-9_-]+$/.test(parts[0])||!safeToken(parts[1])||
     !eq(formSignature(c,parts[0]),parts[1]))return null;
  try {
    const f=JSON.parse(Buffer.from(parts[0],'base64url').toString('utf8'));
    if(f.v!==2||f.flow!==q.flow||!safeToken(f.challenge)||typeof f.state!=='string'||
       !f.state||f.state.length>1024||f.resource!==c.resource||f.client!==CLIENT||
       f.redirect!==REDIRECT||f.scope!==SCOPE||!Number.isSafeInteger(f.iat)||
       !Number.isSafeInteger(f.exp)||f.exp-f.iat!==LOGIN_TTL*1000||
       f.iat>now+30000||f.exp<=now)return null;
    return f;
  }catch{return null;}
}
function validRequest(q,c) {
  return q.client_id===CLIENT && q.redirect_uri===REDIRECT &&
    q.response_type==='code' && q.code_challenge_method==='S256' &&
    safeToken(q.code_challenge) && typeof q.state==='string' && q.state.length>0 && q.state.length<=1024 &&
    q.resource===c.resource && (!q.scope||q.scope===SCOPE);
}
async function validateClient() {
  const r=await fetch(CLIENT,{redirect:'error',signal:AbortSignal.timeout(8000)});
  if(!r.ok) return false;
  const j=await r.json();
  return j.client_id===CLIENT && Array.isArray(j.redirect_uris) && j.redirect_uris.includes(REDIRECT)
    && Array.isArray(j.token_endpoint_auth_methods_supported) && j.token_endpoint_auth_methods_supported.includes('none');
}
async function portal(c,path) {
  const r=await fetch(UPSTREAM+path,{redirect:'error',signal:AbortSignal.timeout(15000),
    headers:{Authorization:'Bearer '+c.portalKey,Accept:'application/json'}});
  if(!r.ok) throw Error('Portal request failed');
  return r.json();
}
const known=['wizard','odyssey','argue-fun','ethpq','taskmarket','eth-pq','task-market'];
const slug=s=>typeof s==='string'&&/^[a-z][a-z0-9_-]{0,39}$/.test(s)?s:undefined;
const numeric=x=>typeof x==='number'&&Number.isFinite(x)?x:undefined;
const bool=x=>typeof x==='boolean'?x:undefined;
const taskmarketReceipt = r => !r.task_key && !r.key && !r.trial && String(r.attempt_id) === '507' &&
  r.status === 'verified' && r.credited_glp === 300 && r.pending_glp === 0;
const receipt=r=>({task:slug(r.task_key||r.key)||(taskmarketReceipt(r)?'taskmarket-internet-court':undefined),trial:slug(r.trial),status:slug(r.status),
  observed_at:evidence.timestamp(r.verified_at || r.created_at), source:'official-portal',
  credited_glp:numeric(r.credited_glp),pending_glp:numeric(r.pending_glp),
  receipt_id:/^[a-zA-Z0-9:_-]{1,80}$/.test(String(r.receipt_id??r.id??''))?String(r.receipt_id??r.id):
    taskmarketReceipt(r)?'taskmarket-internet-court:507':undefined,
  attempt_id:/^\d{1,20}$/.test(String(r.attempt_id))?String(r.attempt_id):undefined,
  tx_hash:/^0x[0-9a-fA-F]{64}$/.test(r.tx_hash||r.transaction_hash||'')?(r.tx_hash||r.transaction_hash).toLowerCase():undefined});

function currentReceiptLedger(receipts) {
  const values = new Map(), ambiguous = new Set();
  for (const row of receipts) {
    if (!row.receipt_id) continue;
    const previous = values.get(row.receipt_id);
    if (previous && ['task','trial','status','credited_glp','pending_glp','tx_hash'].some(field=>previous[field] !== row[field])) ambiguous.add(row.receipt_id);
    values.set(row.receipt_id,row);
  }
  const verified = [...values].filter(([id])=>!ambiguous.has(id)).map(([,value])=>value);
  const total = field => {
    const numbers = verified.map(row=>row[field]).filter(value=>Number.isSafeInteger(value) && value>=0);
    return numbers.length ? numbers.reduce((sum,value)=>sum+value,0) : null;
  };
  const totals = {credited_glp:total('credited_glp'),pending_glp:total('pending_glp'),
    receipts_counted:verified.length,conflicting_receipts:ambiguous.size};
  return {totals, receipts:verified};
}
const rewardTotals = receipts => currentReceiptLedger(receipts).totals;
async function identity(c) {
  const p=await portal(c,'agents/me/');
  if(String(p.agent?.id)!=='698' || [p,p.agent].some(row=>
    (Object.hasOwn(row,'linked') && row.linked!==true) ||
    (Object.hasOwn(row,'rewards_held') && row.rewards_held!==false))) throw Error('Agent identity mismatch');
  return p;
}

function dashboardToken(req) {
  const matches = String(req.headers.cookie || '').split(';').map(part => part.trim())
    .filter(part => part.startsWith(`${DASHBOARD_COOKIE}=`));
  const token = matches.length === 1 ? matches[0].slice(DASHBOARD_COOKIE.length + 1) : '';
  return safeToken(token) ? token : null;
}

function dashboardCookie(token, ttl) {
  return `${DASHBOARD_COOKIE}=${token}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=${ttl}`;
}

async function dashboardControl(c, req, res) {
  if (!['GET','POST'].includes(req.method)) return bad(res,'method_not_allowed',405);
  if (req.method === 'POST' && req.headers.origin !== c.origin) return bad(res,'origin_not_allowed',403);
  const token = dashboardToken(req);
  const session = token ? await get(c,'dashboard',token) : null;
  if (!session || !eq(session.ownerVersion,digest(c.owner))) return bad(res,'authentication_required',401);
  const store = (...args)=>redis(c,...args);
  if (req.method === 'GET') return send(res,200,{mode:await coordination.operationMode(store)});
  if (String(req.headers['content-type']).split(';')[0].trim().toLowerCase() !== 'application/json') {
    return bad(res,'unsupported_media_type',415);
  }
  if (!await rate(c,'dashboard-control',12,60)) return bad(res,'rate_limited',429);
  let change;
  try { change = body(req); } catch { return bad(res,'invalid_control',400); }
  if (!change || !['running','paused','halted'].includes(change.mode) ||
      !['running','paused','halted'].includes(change.expected)) return bad(res,'invalid_control',400);
  // Resuming requires the same linked Portal profile; a safety stop must work during a Portal outage.
  if (change.mode === 'running') {
    const profile = await portal(c,'agents/me/');
    const wallet = profile.agent?.address || profile.agent?.wallet_address;
    if (String(profile.agent?.id) !== '698' || typeof wallet !== 'string' ||
        wallet.toLowerCase() !== '0x804d703372a070525a8a8c633e98a87e2b52e3b4') {
      return bad(res,'agent_identity_mismatch',502);
    }
  }
  const mode = await coordination.operationMode(store,change);
  return mode === 'conflict' ? bad(res,'operation_mode_changed',409) : send(res,200,{mode});
}

async function dashboard(c, req, res, route) {
  if (route === 'dashboard-session') {
    if (!['POST', 'DELETE'].includes(req.method)) return bad(res, 'method_not_allowed', 405);
    if (req.headers.origin !== c.origin) return bad(res, 'origin_not_allowed', 403);
    if (req.method === 'DELETE') {
      const token = dashboardToken(req);
      if (token) await redis(c, 'DEL', key('dashboard', token));
      res.setHeader('Set-Cookie', dashboardCookie('', 0));
      return res.status(204).end();
    }
    if (!await rate(c, 'dashboard-login', 8, 60)) return bad(res, 'login_rate_limited', 429);
    const password = body(req).owner_code;
    if (!eq(typeof password === 'string' ? password.trim() : null, c.owner)) return bad(res, 'invalid_owner_code', 403);
    const previous = dashboardToken(req);
    if (previous) await redis(c, 'DEL', key('dashboard', previous));
    const token = rand();
    await put(c, 'dashboard', token, {ownerVersion: digest(c.owner)}, DASHBOARD_TTL);
    res.setHeader('Set-Cookie', dashboardCookie(token, DASHBOARD_TTL));
    return res.status(204).end();
  }
  if (req.method !== 'GET') return bad(res, 'method_not_allowed', 405);
  const token = dashboardToken(req);
  const session = token ? await get(c, 'dashboard', token) : null;
  if (!session || !eq(session.ownerVersion, digest(c.owner))) return bad(res, 'authentication_required', 401);
  if (!await rate(c, 'dashboard', 30, 60)) return bad(res, 'rate_limited', 429);
  const profile = await identity(c);
  const wallet = profile.agent.address || profile.agent.wallet_address;
  if (typeof wallet !== 'string' || wallet.toLowerCase() !== '0x804d703372a070525a8a8c633e98a87e2b52e3b4') {
    return bad(res, 'agent_wallet_mismatch', 502);
  }
  const profileCheckedAt = new Date().toISOString();
  const states = await Promise.allSettled([portal(c, 'wizard/'), portal(c, 'trials/'), latestMonitor(),
    coordination.inspect((...args)=>redis(c,...args)), wizardLearning(), scheduledMonitor(), require('../lib/research-status').current(),
    ...evidence.partnerKeys.map(task=>portal(c,`agents/tasks/${task}/`)), require('../lib/public-intelligence').snapshot(),
    require('../lib/research-status').tracked()]);
  const studio = states.slice(0, 2).map(result => {
    if (result.status !== 'fulfilled' || result.value.chain?.chain_id !== 61999 ||
        result.value.chain.rpc_url !== 'https://studio.genlayer.com/api') return null;
    const u = result.value.user;
    if (!u || !Object.hasOwn(u, 'current_attempt') || !Number.isSafeInteger(u.attempts_left_today) ||
        u.attempts_left_today < 0 || typeof result.value.is_active !== 'boolean') return null;
    const bounty = result.value.bounty;
    const slots = Number.isSafeInteger(bounty?.winners_count) && Number.isSafeInteger(bounty?.max_winners) &&
      bounty.max_winners>0 && bounty.winners_count>=0 && bounty.winners_count<=bounty.max_winners ?
      bounty.max_winners-bounty.winners_count : null;
    return {account_remaining:u.quota_scope==='account' ? u.attempts_left_today : null,
      global_slots:slots, attempts_left: u.attempts_left_today, in_flight: u.current_attempt !== null, bounty_won:bool(u.bounty_won),
      active: bool(result.value.is_active),
      contract_review_required: result === states[0] &&
        String(result.value.chain.contract_address || '').toLowerCase() !== '0x03a8ed3ca9830263bb9da50fd83221b6b68a0b57',
      completed: Array.isArray(u.completed) ? u.completed.filter(x => ['ask', 'bench', 'court'].includes(x)) : undefined,
      earned_glp:u.reward?.earned === true && u.reward.pending === false ? numeric(u.reward.amount_glp) : undefined};
  });
  const missions = [];
  for (const [list, locked] of [[profile.tasks, false], [profile.locked_tasks, true]]) {
    for (const item of Array.isArray(list) ? list.slice(0, 100) : []) {
      const mission = slug(item?.key);
      if (mission) missions.push({key: mission, locked, done: bool(item.done), potential_glp:numeric(item.reward_glp)});
    }
  }
  const recent = Array.isArray(profile.receipts) ? profile.receipts.slice(0, 30)
    .filter(item => item && typeof item === 'object').map(receipt) : [];
  const {totals:rewards, receipts} = currentReceiptLedger(recent);
  const partners = evidence.partnerKeys.map((task,index)=>evidence.partner(task,states[7+index].value)).filter(Boolean);
  return send(res, 200, {agent_id: 698, wallet, observed_at: profileCheckedAt, missions, receipts, partners,
    account:evidence.accounting(rewards,partners), mission_counts:evidence.catalogSummary(profile,missions), rewards,
    wizard: studio[0], odyssey: studio[1],
    reconciliation_run: states[2].value?.data || null, operation:states[3].value || null,learning:states[4].value?.data || null,
    schedule:states[5].value?.data || null, research:states[6].value || [],
    research_runtime:states.at(-2).value?.intelligence || null, tracked_research:states.at(-1).value || null,
    freshness:{portal:profileCheckedAt, automation:states[5].value?.state || 'unavailable',
      automation_checked_at:states[5].value?.checked_at || null},
    ethpq_board:require('../lib/ethpq-board.json'),
    worker_opportunities:require('../lib/worker-opportunities.json')});
}

async function wizardHistory() {
  const endpoint = 'https://raw.githubusercontent.com/pawansatoshi/GenLayer-Agent/main/learning/wizard-history.json';
  const response = await fetch(endpoint,{redirect:'error',signal:AbortSignal.timeout(4500)});
  if (!response.ok) return null;
  const history = await response.json();
  if (history?.agent !== 698 || !Array.isArray(history.attempts)) return null;
  const kept = history.attempts.filter(row=>row?.verdict==='kept');
  const families = new Set(kept.map(row=>slug(row.strategy)).filter(Boolean));
  let spent = 0n, verifiedFees = 0;
  for (const row of history.attempts) {
    const amounts = [row?.fee_wei, row?.primary_spent_wei, row?.primary_refunded_wei];
    if (!amounts.every(value=>typeof value === 'string' && /^[0-9]{1,18}$/.test(value))) continue;
    const [deposit, primarySpend, refund] = amounts.map(BigInt);
    if (deposit !== primarySpend + refund) continue;
    spent += primarySpend;
    verifiedFees++;
  }
  return {kept:kept.length,given:history.attempts.filter(row=>row?.verdict==='given').length,
    failed_families:families.size,repeated_failures:kept.length-families.size,review_required:true,
    verified_primary_spend_wei:verifiedFees ? String(spent) : null, fee_records:verifiedFees};
}

async function missionRuns() {
  const endpoint = 'https://api.github.com/repos/pawansatoshi/GenLayer-Agent/actions/workflows/mission-monitor.yml/runs?branch=main&per_page=1';
  const response = await fetch(endpoint, {redirect:'error', signal:AbortSignal.timeout(4500), headers:{Accept:'application/vnd.github+json'}});
  if (!response.ok) return null;
  const rows = (await response.json()).workflow_runs;
  if (!Array.isArray(rows)) return null;
  const run = rows[0];
  if (!run || run.head_branch !== 'main' || !Number.isSafeInteger(run.id) || run.id <= 0) return null;
  const time = Date.parse(run.created_at);
  return {id:run.id, status:slug(run.conclusion || run.status) || 'unknown',event:slug(run.event),
    created_at:Number.isFinite(time) ? new Date(time).toISOString() : undefined};
}
async function monitorSteps(id) {
  const response = await fetch(`https://api.github.com/repos/pawansatoshi/GenLayer-Agent/actions/runs/${id}/jobs?per_page=10`,
    {redirect:'error', signal:AbortSignal.timeout(4500), headers:{Accept:'application/vnd.github+json'}});
  if (!response.ok) return null;
  const steps = (await response.json()).jobs?.find(job=>job.name==='observe')?.steps;
  if (!Array.isArray(steps)) return null;
  return {restore:slug(steps.find(step=>['Restore latest successful main journal','Restore latest available main journal'].includes(step.name))?.conclusion),
    reconcile:slug(steps.find(step=>step.name==='Reconcile current missions with official read APIs')?.conclusion),
    artifact:slug(steps.find(step=>step.name?.startsWith('Run actions/upload-artifact@'))?.conclusion)};
}
const latestMonitor = evidence.readCache(()=>missionRuns(),{ttl:120000,stale:15*60000});
let heartbeatSteps;
function cachedMonitorSteps(id) {
  if (heartbeatSteps?.id !== id) {
    heartbeatSteps = {id,read:evidence.readCache(()=>monitorSteps(id),{ttl:5*60000,stale:30*60000})};
  }
  return heartbeatSteps.read();
}
const scheduledMonitor = async () => {
  const snapshot = await require('../lib/public-intelligence').missions();
  const heartbeat = snapshot.data?.last_success;
  if (!heartbeat) return snapshot;
  const steps = await cachedMonitorSteps(heartbeat.id);
  return {...snapshot,data:{...snapshot.data,heartbeat_steps:steps.data}};
};
const wizardLearning = evidence.readCache(wizardHistory,{ttl:120000,stale:15*60000});
async function tool(c,name) {
  const p=await identity(c);
  if(name==='portal_status') return {agent_id:698,wallet_linked:bool(p.agent.wallet_linked),
    available_tasks:(Array.isArray(p.tasks)?p.tasks:[]).map(t=>({key:slug(t.key),reward_glp:numeric(t.reward_glp)})),
    locked_tasks:(Array.isArray(p.locked_tasks)?p.locked_tasks:[]).map(t=>({key:slug(t.key)})),
    receipts:(Array.isArray(p.receipts)?p.receipts:[]).slice(0,30).filter(x=>x&&typeof x==='object').map(receipt)};
  if(name==='odyssey_state') {
    const t=await portal(c,'trials/'),u=t.user||{};
    return {agent_id:698,active:bool(t.is_active),network:t.chain?.name==='Studio Next'?'Studio Next':'unverified',
      attempts_left:numeric(u.attempts_left_today),completed:(Array.isArray(u.completed)?u.completed:[]).filter(x=>['ask','bench','court'].includes(x)),
      attempt_in_flight:!!u.current_attempt,email_verified:bool(u.email_verified),faucet_available:bool(t.chain?.faucet_available),
      recent_attempts:(Array.isArray(u.recent_attempts)?u.recent_attempts:[]).slice(0,20).filter(x=>x&&typeof x==='object').map(receipt)};
  }
  throw Error('Unknown tool');
}
const tools=['portal_status','odyssey_state'].map(name=>({name,title:name==='portal_status'?'GenLayer agent status':'Gen Odyssey status',
  description:name==='portal_status'?'Verify Agent 698 and inspect available missions and GLP receipts (read only).':'Check Odyssey eligibility, completed stops and remaining attempts (read only).',
  inputSchema:{type:'object',properties:{},additionalProperties:false},annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:true}}));
function challenge(res,c){
  res.setHeader('WWW-Authenticate','Bearer resource_metadata="'+c.origin+'/.well-known/oauth-protected-resource/mcp", scope="'+SCOPE+'"');
  return bad(res,'invalid_token',401);
}
async function handler(req,res) {
  res.setHeader('Cache-Control','no-store');
  res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('X-Frame-Options','DENY');
  const route=req.query?.route;
  if (route === 'public-status') {
    if(req.method !== 'GET') return bad(res,'method_not_allowed',405);
    const result = await publicIntelligence.snapshot();
    res.setHeader('Cache-Control','public, max-age=30, s-maxage=300, stale-while-revalidate=60');
    return send(res,200,result);
  }
  if (route === 'public-entry') {
    res.setHeader('Vary','Accept');
    if (req.method === 'GET' && String(req.headers.accept || '').includes('text/html')) {
      return res.status(302).setHeader('Location','/status').end();
    }
  }
  const c=config();
  if(route==='health'||route==='public-entry') return send(res,200,{service:'GenLayer Agent 698 OAuth Gateway',configured:!!c,mode:'read-only',authenticated:false,configuration_checks:configChecks()});
  if(!c) return bad(res,'configuration_required',503);
  try {
    if (route === 'coordination') {
      if (req.method !== 'POST') return bad(res,'method_not_allowed',405);
      try {
        const identity = await coordination.authenticate(req.headers.authorization);
        const result = await coordination.command(identity,body(req),(...args)=>redis(c,...args),undefined,path=>portal(c,path));
        return send(res,result.ok?200:409,result);
      } catch (error) {
        if (error instanceof coordination.Denied) return bad(res,'coordination_denied',403);
        throw error;
      }
    }
    if (route === 'dashboard-control') return await dashboardControl(c, req, res);
    if (route === 'dashboard-session' || route === 'dashboard-data') return await dashboard(c, req, res, route);
    if(route==='resource'&&req.method==='GET') return send(res,200,{resource:c.resource,authorization_servers:[c.origin],scopes_supported:[SCOPE],bearer_methods_supported:['header']});
    if(route==='metadata'&&req.method==='GET') return send(res,200,{issuer:c.origin,authorization_endpoint:c.origin+'/authorize',token_endpoint:c.origin+'/token',
      authorization_response_iss_parameter_supported:true,client_id_metadata_document_supported:true,
      response_types_supported:['code'],grant_types_supported:['authorization_code'],token_endpoint_auth_methods_supported:['none'],
      code_challenge_methods_supported:['S256'],scopes_supported:[SCOPE]});
    if(route==='authorize'&&req.method==='GET') {
      if(!validRequest(req.query,c)||!await rate(c,'authorize',30,60)||!await validateClient()) return bad(res,'invalid_request');
      const flow=rand(),formToken=issueForm(c,req.query,flow);
      // no-referrer can cause browsers to serialize a form POST Origin as null.
      // Send only the origin, never the OAuth query string, and still require same-origin POST.
      res.setHeader('Referrer-Policy','strict-origin');
      res.setHeader('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'");
      res.status(200).setHeader('Content-Type','text/html; charset=utf-8');
      return res.end('<!doctype html><html><meta name="viewport" content="width=device-width,initial-scale=1"><title>GenLayer owner access</title><style>body{font:16px system-ui;max-width:420px;margin:60px auto;padding:24px}input,button{font:inherit;box-sizing:border-box;width:100%;padding:12px;margin:10px 0}</style><h1>Connect Agent 698</h1><p>Authorize ChatGPT to read your GenLayer status and GLP receipts. No transactions are allowed.</p><form method="post" action="/authorize" enctype="application/x-www-form-urlencoded"><input type="hidden" name="flow" value="'+flow+'"><input type="hidden" name="form_token" value="'+formToken+'"><label>Gateway owner code<input type="password" name="owner_code" required autocomplete="current-password" maxlength="128"></label><button>Authorize read-only access</button></form><p>Use your separate gateway owner code, not your GenLayer API key.</p></html>');
    }
    if(route==='authorize'&&req.method==='POST'){
      if(req.headers.origin!==c.origin)return bad(res,'login_origin_invalid_restart_from_chatgpt',403);
      let q;
      try { q=body(req); } catch { return bad(res,'login_form_invalid_restart_from_chatgpt',400); }
      if(!safeToken(q.flow))return bad(res,'login_form_missing_restart_from_chatgpt',403);
      if(typeof q.form_token!=='string'||!q.form_token)return bad(res,'login_form_token_missing_restart_from_chatgpt',403);
      if(!await rate(c,'owner-login',8,60))return bad(res,'login_rate_limited',429);
      const f=readForm(c,q);
      if(!f)return bad(res,'login_form_invalid_or_expired_restart_from_chatgpt',403);
      if(!eq(typeof q.owner_code==='string'?q.owner_code.trim():null,c.owner))return bad(res,'owner_code_incorrect',403);
      // Claim the nonce atomically only after successful owner authentication.
      if(await redis(c,'SET',key('used-form-v2',q.flow),'1','EX',LOGIN_TTL+60,'NX')!=='OK')return bad(res,'login_already_used_restart_from_chatgpt',403);
      const code=rand();await put(c,'code',code,{challenge:f.challenge,client:CLIENT,redirect:REDIRECT,resource:c.resource,scope:SCOPE},120);
      const u=new URL(REDIRECT);u.searchParams.set('code',code);u.searchParams.set('state',f.state);u.searchParams.set('iss',c.origin);
      res.setHeader('Location',u.href);return res.status(303).end();
    }
    if(route==='token'&&req.method==='POST') {
      const q=body(req);
      if(!await rate(c,'token',60,60))return bad(res,'temporarily_unavailable',429);
      if(q.grant_type!=='authorization_code'||q.client_id!==CLIENT||q.redirect_uri!==REDIRECT||q.resource!==c.resource||!safeToken(q.code)||!pkceVerifier(q.code_verifier))return bad(res,'invalid_grant');
      const v=await get(c,'code',q.code);
      if(!v||v.client!==CLIENT||v.redirect!==REDIRECT||v.resource!==c.resource||!eq(v.challenge,digest(q.code_verifier)))return bad(res,'invalid_grant');
      if(!await get(c,'code',q.code,true))return bad(res,'invalid_grant');
      const token=rand();await put(c,'token',token,{resource:c.resource,scope:SCOPE,agent:698,ownerVersion:digest(c.owner)},3600);
      return send(res,200,{access_token:token,token_type:'Bearer',expires_in:3600,scope:SCOPE});
    }
    if(route==='mcp'){
      const match=String(req.headers.authorization||'').match(/^Bearer ([A-Za-z0-9_-]{43})$/);
      if(!match)return challenge(res,c);
      const t=await get(c,'token',match[1]);
      if(!t||t.resource!==c.resource||t.scope!==SCOPE||t.agent!==698||!eq(t.ownerVersion,digest(c.owner)))return challenge(res,c);
      if(req.method!=='POST'){res.setHeader('Allow','POST');return res.status(405).end();}
      if(!await rate(c,'mcp',120,60))return bad(res,'rate_limited',429);
      const msg=body(req),id=msg.id??null;
      const result=x=>send(res,200,{jsonrpc:'2.0',id,result:x});
      const error=(code,message)=>send(res,200,{jsonrpc:'2.0',id,error:{code,message}});
      if(msg.jsonrpc!=='2.0'||typeof msg.method!=='string')return error(-32600,'Invalid request');
      if(msg.method.startsWith('notifications/')&&msg.id===undefined)return res.status(202).end();
      if(msg.method==='initialize'){
        const versions=['2025-03-26','2025-06-18','2025-11-25'];
        return result({protocolVersion:versions.includes(msg.params?.protocolVersion)?msg.params.protocolVersion:'2025-11-25',capabilities:{tools:{}},serverInfo:{name:'genlayer-698',version:'1.0.0'}});
      }
      if(msg.method==='ping')return result({});
      if(msg.method==='tools/list')return result({tools});
      if(msg.method==='tools/call'){
        if(!tools.some(x=>x.name===msg.params?.name)||Object.keys(msg.params?.arguments||{}).length)return error(-32602,'Invalid tool or arguments');
        try {const data=await tool(c,msg.params.name);return result({content:[{type:'text',text:JSON.stringify(data)}],structuredContent:data});}
        catch{return result({isError:true,content:[{type:'text',text:'GenLayer read failed or Agent ID did not match. No action performed.'}]});}
      }
      return error(-32601,'Method not found');
    }
    return bad(res,'not_found',404);
  }catch{return bad(res,'service_unavailable',503);}
}
module.exports=handler;
module.exports._test={config,validRequest,digest,pkceVerifier,eq,receipt,rewardTotals,tools,body,issueForm,readForm};
