const {test}=require('node:test');
const assert=require('node:assert/strict');
const {config,validRequest,digest,pkceVerifier,eq,receipt,tools,body,issueForm,readForm}=require('../api/gateway')._test;
const env={GATEWAY_ORIGIN:'https://gateway.example.com',UPSTASH_REDIS_REST_URL:'https://example.upstash.io',UPSTASH_REDIS_REST_TOKEN:'dummy',GENLAYER_PORTAL_API_KEY:'dummy',GATEWAY_OWNER_CODE:'a'.repeat(43)};
test('missing or unsafe config fails closed',()=>{assert.equal(config({}),null);assert.equal(config({...env,UPSTASH_REDIS_REST_URL:'https://other.example.com'}),null);assert.equal(config({...env,GATEWAY_OWNER_CODE:'short'}),null);assert.ok(config(env))});
test('OAuth binds client, redirect, PKCE, resource and scope',()=>{const c=config(env);const q={client_id:'https://chatgpt.com/oauth/client.json',redirect_uri:'https://chatgpt.com/connector_platform_oauth_redirect',response_type:'code',code_challenge_method:'S256',code_challenge:digest('a'.repeat(43)),state:'x',resource:c.resource,scope:'genlayer:read'};assert.ok(validRequest(q,c));for(const k of Object.keys(q).filter(x=>x!=='state'&&x!=='code_challenge'))assert.equal(validRequest({...q,[k]:'bad'},c),false);assert.equal(validRequest({...q,code_challenge:'short'},c),false)});
test('PKCE verifier and equality',()=>{assert.ok(pkceVerifier('a'.repeat(43)));assert.equal(pkceVerifier('short'),false);assert.ok(eq('abc','abc'));assert.equal(eq('abc','def'),false)});
test('read-only tools and receipt allowlist',()=>{assert.equal(tools.length,2);assert.ok(tools.every(t=>t.annotations.readOnlyHint));assert.equal(receipt({status:'failed',credited_glp:0,pending_glp:0,api_key:'secret'}).api_key,undefined);assert.equal(receipt({status:'failed',credited_glp:0}).credited_glp,0)});

test('OAuth form parses strings, buffers and parsed objects without losing flow',()=>{
 const flow='a'.repeat(43),owner_code='b'.repeat(48);
 const headers={'content-type':'application/x-www-form-urlencoded'};
 const raw='flow='+flow+'&owner_code='+owner_code;
 for(const input of [raw,Buffer.from(raw),{flow,owner_code},new URLSearchParams(raw)]){
  const p=body({headers,body:input});assert.equal(p.flow,flow);assert.equal(p.owner_code,owner_code);
 }
 assert.throws(()=>body({headers,body:raw+'&flow=other'}));
});

test('signed form binds flow, request, secrets and expiry without Redis',()=>{
 const c=config(env),flow='a'.repeat(43),now=1700000000000;
 const q={state:'test',code_challenge:'b'.repeat(43)};
 const token=issueForm(c,q,flow,now);
 assert.equal(readForm(c,{flow,form_token:token},now).state,'test');
 assert.equal(readForm(c,{flow:'c'.repeat(43),form_token:token},now),null);
 assert.equal(readForm(c,{flow,form_token:token+'x'},now),null);
 assert.equal(readForm(c,{flow,form_token:token},now+900001),null);
 assert.equal(readForm({...c,owner:'z'.repeat(43)},{flow,form_token:token},now),null);
 assert.equal(readForm(c,{flow},now),null);
});
test('cookie-free login preserves origin, owner password, single-use grant and PKCE checks',async()=>{
 const handler=require('../api/gateway');
 const before={...process.env}, oldFetch=global.fetch, db=new Map();
 Object.assign(process.env,env);
 global.fetch=async(url,opts)=>{
  if(url==='https://chatgpt.com/oauth/client.json') return {ok:true,json:async()=>({client_id:url,redirect_uris:['https://chatgpt.com/connector_platform_oauth_redirect'],token_endpoint_auth_methods_supported:['none']})};
  assert.equal(url,env.UPSTASH_REDIS_REST_URL);
  const [cmd,k,v]=JSON.parse(opts.body);
  let result;
  if(cmd==='EVAL')result=1;
  else if(cmd==='SET'){if(db.has(k))result=null;else{db.set(k,v);result='OK'}}
  else if(cmd==='GET')result=db.get(k)??null;
  else if(cmd==='GETDEL'){result=db.get(k)??null;db.delete(k)}
  else throw Error('unexpected operation');
  return {ok:true,json:async()=>({result})};
 };
 const req=async(method,route,query={},body={},headers={})=>{
  const r={code:200,headers:{},body:'',status(n){this.code=n;return this},setHeader(k,v){this.headers[k.toLowerCase()]=v;return this},end(v=''){this.body=v;return this}};
  await handler({method,query:{route,...query},body,headers},r);return r;
 };
 try{
 const origin=env.GATEWAY_ORIGIN,resource=origin+'/mcp', verifier='v'.repeat(43);
 const oauth={client_id:'https://chatgpt.com/oauth/client.json',redirect_uri:'https://chatgpt.com/connector_platform_oauth_redirect',response_type:'code',code_challenge_method:'S256',code_challenge:digest(verifier),state:'test-state',resource,scope:'genlayer:read'};
 const login=await req('GET','authorize',oauth);assert.equal(login.code,200);assert.equal(login.headers['set-cookie'],undefined);
 const hidden=name=>login.body.match(new RegExp('name="'+name+'" value="([^"]+)"'))[1];
 const form={flow:hidden('flow'),form_token:hidden('form_token'),owner_code:env.GATEWAY_OWNER_CODE};
 assert.equal(db.size,0,'no Redis login session needed');
 assert.equal((await req('POST','authorize',{},form,{origin:'https://evil.example'})).code,403);
 assert.equal((await req('POST','authorize',{}, {...form,form_token:'x'.repeat(43)},{origin})).code,403);
 assert.equal((await req('POST','authorize',{}, {...form,owner_code:'wrong'},{origin})).code,403);
 const auth=await req('POST','authorize',{},form,{origin});assert.equal(auth.code,303);
 assert.equal((await req('POST','authorize',{},form,{origin})).code,403);
 const redirect=new URL(auth.headers.location);assert.equal(redirect.origin,'https://chatgpt.com');assert.equal(redirect.searchParams.get('state'),'test-state');
 const tokenForm={grant_type:'authorization_code',client_id:oauth.client_id,redirect_uri:oauth.redirect_uri,resource,code:redirect.searchParams.get('code'),code_verifier:verifier};
 assert.equal((await req('POST','token',{}, {...tokenForm,code_verifier:'w'.repeat(43)})).code,400);
 const token=await req('POST','token',{},tokenForm);assert.equal(token.code,200);
 assert.equal((await req('POST','token',{},tokenForm)).code,400);
 const access=JSON.parse(token.body).access_token;
 assert.equal((await req('POST','mcp',{}, {jsonrpc:'2.0',id:1,method:'tools/list'},{})).code,401);
 const list=await req('POST','mcp',{}, {jsonrpc:'2.0',id:1,method:'tools/list'},{authorization:'Bearer '+access});
 assert.equal(list.code,200);assert.equal(JSON.parse(list.body).result.tools.length,2);
 }finally{global.fetch=oldFetch;for(const k of Object.keys(process.env))if(!(k in before))delete process.env[k];Object.assign(process.env,before)}
});

test('dashboard requires a same-origin owner session and returns only approved status fields', async () => {
  const handler = require('../api/gateway');
  const oldEnv = {...process.env}, oldFetch = global.fetch, db = new Map();
  const wallet = '0x804d703372a070525a8a8c633e98a87e2b52e3b4';
  let identity = {id:698, wallet_address:wallet};
  let reads = 0, mode = 'running';
  Object.assign(process.env, env);
  global.fetch = async (url, opts) => {
    if (url === env.UPSTASH_REDIS_REST_URL) {
      const [cmd, item, value, namespace, expected, next] = JSON.parse(opts.body);
      let result;
      if (cmd === 'EVAL' && namespace === 'genlayer698:coordination:v1:wallet' && next !== undefined) {
        result = expected === mode ? (mode=next) : 'conflict';
      } else {
        result = cmd === 'EVAL' ? 1 : cmd === 'HGET' ? mode : cmd === 'SET' ? (db.set(item, value), 'OK') :
          cmd === 'DEL' ? Number(db.delete(item)) : db.get(item) ?? null;
      }
      return {ok:true, json:async () => ({result})};
    }
    if (url === 'https://raw.githubusercontent.com/pawansatoshi/GenLayer-Agent/main/learning/wizard-history.json') {
      const attempts = [{verdict:'kept',strategy:'verse',fee_wei:'350',primary_spent_wei:'100',primary_refunded_wei:'250'},
        {verdict:'kept',strategy:'verse',fee_wei:'550',primary_spent_wei:'100',primary_refunded_wei:'340'},
        {verdict:'kept',strategy:'humor',fee_wei:'200'}];
      return {ok:true,json:async () => ({agent:698,attempts})};
    }
    if (url.startsWith('https://api.github.com/')) {
      assert.equal(opts.headers.Authorization, undefined);
      return {ok:true,json:async () => ({workflow_runs:[{id:27,head_branch:'main',conclusion:'success',html_url:'https://untrusted.invalid'}]})};
    }
    assert.ok(url.startsWith('https://portal-admin.genlayer.foundation/api/v1/'));
    assert.equal(opts.method, undefined);
    reads++;
    const result = url.endsWith('agents/me/') ? {agent:identity, tasks:[{key:'wizard',done:false,raw:'private'}],
      receipts:[{id:'wizard:participation',task_key:'wizard',credited_glp:10,pending_glp:0,secret:'private'},
        {id:'wizard:participation',task_key:'wizard',credited_glp:10,pending_glp:0,secret:'private'}]} :
      {chain:{chain_id:61999,rpc_url:'https://studio.genlayer.com/api'},is_active:true,
        user:{attempts_left_today:1,current_attempt:null,completed:['ask']}};
    return {ok:true,json:async () => result};
  };
  async function req(method, route, headers={}, requestBody={}) {
    const response = {code:200, headers:{}, status(n){this.code=n;return this;},
      setHeader(k,v){this.headers[k.toLowerCase()]=v;return this;},end(value=''){this.value=value;return this;}};
    return handler({method,query:{route},headers,body:requestBody},response);
  }
  try {
    assert.equal((await req('GET','dashboard-data')).code,401);
    assert.equal((await req('POST','dashboard-session',{origin:'https://other.invalid'},{owner_code:env.GATEWAY_OWNER_CODE})).code,403);
    assert.equal(reads,0);
    const origin = env.GATEWAY_ORIGIN;
    assert.equal((await req('POST','dashboard-session',{origin},{owner_code:'incorrect'})).code,403);
    const login = await req('POST','dashboard-session',{origin},{owner_code:env.GATEWAY_OWNER_CODE});
    assert.equal(login.code,204);
    assert.match(login.headers['set-cookie'], /^__Host-agent698=.*; Path=\/; Secure; HttpOnly; SameSite=Strict; Max-Age=900$/);
    const cookie = login.headers['set-cookie'].split(';')[0];
    const change = {expected:'running',mode:'halted'};
    const control = {origin,cookie,'content-type':'application/json'};
    assert.equal((await req('GET','dashboard-control')).code,401);
    assert.equal((await req('POST','dashboard-control',{origin,'content-type':'application/json'},change)).code,401);
    assert.equal((await req('POST','dashboard-control',{...control,origin:'https://other.invalid'},change)).code,403);
    assert.equal((await req('POST','dashboard-control',{...control,'content-type':'text/plain'},change)).code,415);
    assert.equal((await req('POST','dashboard-control',control,change)).code,200);
    assert.equal((await req('POST','dashboard-control',control,change)).code,409);
    assert.equal(JSON.parse((await req('GET','dashboard-control',{cookie})).value).mode,'halted');
    identity = {id:699,wallet_address:wallet};
    assert.equal((await req('POST','dashboard-control',control,{expected:'halted',mode:'running'})).code,502);
    assert.equal(mode,'halted');
    for (const conflict of [{address:'0x'+'12'.repeat(20)},{linked:false},{rewards_held:true},{wallet_linked:false}]) {
      identity={id:698,wallet_address:wallet,...conflict};
      assert.equal((await req('POST','dashboard-control',control,{expected:'halted',mode:'running'})).code,502);
      assert.equal((await req('GET','dashboard-data',{cookie})).code,502);
      assert.equal(mode,'halted');
    }
    identity = {id:698,wallet_address:wallet};
    assert.equal((await req('POST','dashboard-control',control,{expected:'halted',mode:'running'})).code,200);
    const status = await req('GET','dashboard-data',{cookie});
    assert.equal(status.code,200);
    assert.equal(status.headers['cache-control'],'no-store');
    assert.doesNotMatch(status.value,/private|untrusted\.invalid/);
    const snapshot = JSON.parse(status.value);
    assert.equal(snapshot.wizard.attempts_left,1);
    assert.equal(snapshot.receipts[0].credited_glp,10);
    assert.equal(snapshot.receipts.length,1);
    assert.deepEqual(snapshot.reconciliation_run,{id:27,status:'success'});
    assert.equal(snapshot.learning.verified_primary_spend_wei,'100');
    assert.equal(snapshot.learning.fee_records,1);
    identity = {id:698, wallet_address:'0x'+'77'.repeat(20)};
    assert.equal((await req('GET','dashboard-data',{cookie})).code,502);
    assert.equal((await req('DELETE','dashboard-session',{origin:'https://other.invalid',cookie})).code,403);
    assert.equal((await req('DELETE','dashboard-session',{origin,cookie})).code,204);
    assert.equal((await req('GET','dashboard-data',{cookie})).code,401);
  } finally {
    global.fetch = oldFetch;
    Object.assign(process.env, oldEnv);
    for (const name of Object.keys(env)) if (!(name in oldEnv)) delete process.env[name];
  }
});

test('dashboard totals deduplicate stable receipt IDs and exclude conflicting or unidentified amounts',()=>{
  const {rewardTotals}=require('../api/gateway')._test;
  const receipt={receipt_id:'odyssey:complete',credited_glp:350,pending_glp:0};
  assert.deepEqual(rewardTotals([receipt,receipt,{credited_glp:500},
    {receipt_id:'ambiguous',credited_glp:7},{receipt_id:'ambiguous',credited_glp:8}]),
    {credited_glp:350,pending_glp:0,receipts_counted:1,conflicting_receipts:1});
  assert.equal(rewardTotals([{credited_glp:500}]).credited_glp,null);
});

test('scheduled coverage ignores dispatches, failures and duplicate starts in a single hour',()=>{
  const {summarize}=require('../lib/schedule');
  const head_sha='a'.repeat(40);
  const run={id:1,event:'schedule',head_branch:'main',head_sha,conclusion:'success',created_at:'2026-12-08T12:19:00Z'};
  const artifacts=[1,2,3].map(id=>({id,name:'mission-hour-2026-12-08T12Z',expired:false,size_in_bytes:200,
    workflow_run:{id,head_branch:'main',head_sha}}));
  const snapshot=summarize([run,{...run,id:2},{...run,id:3,event:'workflow_dispatch',created_at:'2026-12-08T14:00:00Z'},
    {...run,id:4,conclusion:'failure',created_at:'2026-12-08T13:18:00Z'}],artifacts,Date.parse('2026-12-08T14:14:00Z'));
  assert.deepEqual(snapshot.last,{id:4,status:'failure',created_at:'2026-12-08T13:18:00.000Z'});
  assert.equal(snapshot.next_nominal_at,'2026-12-08T14:17:00.000Z');
  assert.equal(snapshot.successful_slots_24h,1);
  assert.equal(snapshot.slots.length,24);
  assert.equal(snapshot.expected_slots_24h,4);
  assert.equal(snapshot.slots.filter(row=>row.state==='missed').length,2);
  assert.equal(snapshot.last_success.id,1);
});
