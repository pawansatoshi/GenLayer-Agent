const {test}=require('node:test');
const assert=require('node:assert/strict');
const {config,validRequest,digest,pkceVerifier,eq,receipt,tools,body,flowCookie,flowCookieName,setFlowCookie}=require('../api/gateway')._test;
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
test('per-flow secure cookies survive parallel OAuth logins and reject malformed cookies',()=>{
 const f1='a'.repeat(43),f2='b'.repeat(43),v1='c'.repeat(43),v2='d'.repeat(43);
 const c1=flowCookieName(f1),c2=flowCookieName(f2);
 const req={headers:{cookie:c1+'='+v1+'; '+c2+'='+v2}};
 assert.equal(flowCookie(req,f1),v1);assert.equal(flowCookie(req,f2),v2);
 assert.equal(flowCookie(req,'e'.repeat(43)),null);
 assert.equal(flowCookie({headers:{cookie:c1+'=invalid'}},f1),null);
 assert.equal(flowCookie({headers:{cookie:c1+'='+v1+'; '+c1+'='+v2}},f1),null);
 let cookie;
 setFlowCookie({setHeader:(k,v)=>{cookie=v}},f1,v1,600);
 assert.match(cookie,/Secure; HttpOnly; SameSite=Lax; Path=\/; Max-Age=600/);
});
