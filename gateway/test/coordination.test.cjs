'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {generateKeyPairSync, sign} = require('node:crypto');
const net = require('node:net');
const coordinator = require('../lib/coordination');
const {ISSUER,AUDIENCE,authorize,finalized} = coordinator._test;
const wallet = '0x804d703372a070525a8a8c633e98a87e2b52e3b4';
const now = Math.floor(Date.now()/1000);
const verified = {iss:ISSUER,aud:AUDIENCE,repository:'pawansatoshi/GenLayer-Agent',repository_id:'1485421808',
  ref:'refs/heads/main',event_name:'push',run_attempt:'1',run_id:'23',exp:now+200,iat:now,nbf:now,
  workflow_ref:'pawansatoshi/GenLayer-Agent/.github/workflows/wizard-one-attempt.yml@refs/heads/main'};
const probe = {workflow:'coordination-check.yml',owner:'coordination-check.yml:1',chain:-1};
const op = '2a'.repeat(32), other = {workflow:probe.workflow,owner:'coordination-check.yml:2',chain:-1};
const h = '0x' + 'cd'.repeat(32);

function signFixture(claims, key) {
  const encode = value=>Buffer.from(JSON.stringify(value)).toString('base64url');
  const payload = `${encode({alg:'RS256',kid:'fixture'})}.${encode(claims)}`;
  return `Bearer ${payload}.${sign('RSA-SHA256',Buffer.from(payload),key).toString('base64url')}`;
}

test('OIDC requires exact main workflow identity, issuer, event and a valid signature', async()=>{
  const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
  const jwt=signFixture(verified,privateKey), resolve=async()=>publicKey.export({format:'jwk'});
  assert.equal((await coordinator.authenticate(jwt,resolve,now)).chain,61999);
  const parts = jwt.split('.');
  parts[2] = (parts[2][0] === 'a' ? 'b' : 'a') + parts[2].slice(1);
  await assert.rejects(coordinator.authenticate(parts.join('.'),resolve,now),coordinator.Denied);
  for (const claim of [{ref:'refs/heads/other'},{repository_id:'11'},{aud:'unrelated'},{event_name:'schedule'},
    {workflow_ref:'pawansatoshi/GenLayer-Agent/.github/workflows/other.yml@refs/heads/main'},
    {run_attempt:'2'},{exp:now-1}]) {
    assert.throws(()=>authorize({...verified,...claim},now),coordinator.Denied);
  }
});

test('finality is bound to reservation nonce, wallet, hash and network', async()=>{
  const txn={nonce:9,hash:h,status:'FINALIZED',from_address:wallet};
  const read = async (_chain, method)=>method==='eth_chainId'?'0xf22f':txn;
  assert.equal(await finalized({tx:h,nonce:9,chain:61999},read),h);
  assert.equal(await finalized({tx:h,nonce:8,chain:61999},read),null);
  txn.status='ACCEPTED';
  assert.equal(await finalized({tx:h,nonce:9,chain:61999},read),null);
});

function redis(...args) {
  const data=`*${args.length}\r\n`+args.map(value=>`$${Buffer.byteLength(String(value))}\r\n${value}\r\n`).join('');
  return new Promise((resolve,reject)=>{
    const connection=net.createConnection(Number(process.env.COORDINATION_REDIS_TEST_PORT),'127.0.0.1',()=>connection.write(data));
    let buffer='';
    connection.setTimeout(5000,()=>connection.destroy(new Error('Redis fixture timed out')));
    connection.on('error',reject);
    connection.on('data',chunk=>{
      buffer+=chunk;
      const end=buffer.indexOf('\r\n');
      if (end<0) return;
      const head=buffer.slice(0,end);
      if (head.startsWith('-')) {connection.end();reject(Error(head));return;}
      if (!head.startsWith('$')) {connection.end();resolve(head.slice(1));return;}
      const length=Number(head.slice(1));
      if (length!==-1 && Buffer.byteLength(buffer.slice(end+2))<length+2) return;
      connection.end();resolve(length===-1?null:buffer.slice(end+2,end+2+length));
    });
  });
}

test('Redis persists active operations across clients and makes reserve, replay and recovery atomic',
  {skip:!process.env.COORDINATION_REDIS_TEST_PORT},async()=>{
    const key=coordinator._test.namespace(-1);
    await redis('DEL',key);
    const replies=await Promise.all([coordinator.command(probe,{action:'reserve',operation:op},redis),
      coordinator.command(other,{action:'reserve',operation:'9f'.repeat(32)},redis)]);
    const first=replies[0].ok;
    assert.equal(replies.filter(row=>row.ok).length,1);
    const owner=first?probe:other, loser=first?other:probe, id=first?op:'9f'.repeat(32);
    const action=(identity,name,fields={})=>coordinator.command(identity,{action:name,operation:id,...fields},redis);
    assert.equal((await action(loser,'intent')).error,'conflict');
    const entered=await action(owner,'intent');
    assert.equal(entered.stage,'intent');
    assert.equal((await action(loser,'reconcile')).stage,'intent');
    assert.equal((await action(owner,'complete',{evidence:'4c'.repeat(32)})).stage,'confirmed');
    assert.equal((await action(owner,'reserve')).error,'duplicate');
    assert.equal((await action(owner,'inspect')).stage,'idle');
    await redis('DEL',key);
  });

test('on-chain writes cannot enter a busy nonce or publish without an intent',async()=>{
  const identity=authorize(verified,now);
  const read=async (_chain, method, params)=>method==='eth_chainId'?'0xf22f':params[1]==='pending'?'0x6':'0x5';
  const fail=()=>{throw Error('Redis called despite unsafe nonce');};
  assert.deepEqual(await coordinator.command(identity,{action:'reserve',operation:op,nonce:5},fail,read),{ok:false,error:'nonce_conflict'});
  await assert.rejects(coordinator.command(identity,{action:'complete',operation:op,evidence:'4c'.repeat(32)},fail,read),coordinator.Denied);
});

test('only an expired unused reservation can be cleared without external evidence',
  {skip:!process.env.COORDINATION_REDIS_TEST_PORT},async()=>{
    const key=coordinator._test.namespace(-1);
    await redis('DEL',key);
    const start=await coordinator.command(probe,{action:'reserve',operation:op},redis);
    const row=JSON.parse(await redis('HGET',key,start.operation));
    row.updated='2001-01-01T00:00:00.000Z';
    await redis('HSET',key,start.operation,JSON.stringify(row));
    assert.equal((await coordinator.command(other,{action:'reconcile'},redis)).stage,'expired_unused');
    assert.equal((await coordinator.command(probe,{action:'intent',operation:op},redis)).error,'conflict');
    assert.equal((await coordinator.command(probe,{action:'reserve',operation:op},redis)).error,'duplicate');
    await redis('DEL',key);
  });

test('emergency halt is atomic with write gates and still permits reconciliation',
  {skip:!process.env.COORDINATION_REDIS_TEST_PORT},async()=>{
    const key = coordinator._test.namespace(61999);
    await redis('DEL',key);
    try {
      const identity=authorize(verified,now);
      const read=async (_chain,method)=>method==='eth_chainId'?'0xf22f':'0x5';
      const command=(action,fields={})=>coordinator.command(identity,{action,operation:op,...fields},redis,read);
      assert.equal(await coordinator.operationMode(redis),'running');
      assert.equal((await command('reserve',{nonce:5})).stage,'reserved');
      assert.equal(await coordinator.operationMode(redis,{expected:'running',mode:'paused'}),'paused');
      assert.equal((await command('reserve',{nonce:5})).error,'operations_disabled');
      assert.equal((await command('intent')).stage,'intent');
      assert.equal(await coordinator.operationMode(redis,{expected:'paused',mode:'halted'}),'halted');
      assert.equal((await command('broadcast',{tx:h})).error,'operations_disabled');
      assert.equal((await command('reconcile')).stage,'intent');
      assert.equal(await coordinator.operationMode(redis,{expected:'paused',mode:'running'}),'conflict');
      assert.equal(await coordinator.operationMode(redis,{expected:'halted',mode:'paused'}),'conflict');
      assert.equal(await coordinator.operationMode(redis,{expected:'halted',mode:'running'}),'running');
    } finally { await redis('DEL',key); }
  });

test('research OIDC can manage hourly research but cannot enter the wallet writer', async()=>{
  const identity=authorize({...verified,event_name:'schedule',
    workflow_ref:'pawansatoshi/GenLayer-Agent/.github/workflows/intelligence.yml@refs/heads/main'},now);
  assert.equal(identity.chain,null);
  await assert.rejects(coordinator.command(identity,{action:'reserve',operation:op},async()=>{throw Error('write');}),
    coordinator.Denied);
});

test('Redis fences an hourly recovery, shares quota and preserves billing halt',
  {skip:!process.env.COORDINATION_REDIS_TEST_PORT},async()=>{
    const {run,_test}=require('../lib/research-control');
    const hour=Math.floor(now/3600), start=hour*3600+100;
    const identity=owner=>({owner,workflow:'intelligence.yml'});
    const provision={deny:condition=>assert.ok(condition),mode:async()=> 'running',
      profile:async()=>({agent:{id:698,address:wallet}})};
    const act=(owner,action,when=start,fields={})=>run(identity(owner),{action,hour,...fields},redis,{...provision,now:when});
    await redis('DEL',_test.KEY);
    try {
      const denied=await run(identity('a'),{action:'research-admit',hour},redis,
        {...provision,profile:async()=>({agent:{id:699,address:wallet}}),now:start});
      assert.equal(denied.state,'identity_mismatch');
      const [left,right]=await Promise.all([act('a','research-admit'),act('b','research-admit')]);
      const owner=left.state==='leased'?'a':'b';
      const other=owner==='a'?'b':'a';
      assert.equal([left,right].filter(row=>row.state==='leased').length,1);
      const spend=await Promise.all(Array.from({length:4},()=>act(owner,'research-charge')));
      assert.equal(spend.filter(row=>row.state==='reserved').length,1);
      assert.equal(spend.filter(row=>row.state==='billing_pending').length,3);
      assert.equal((await act(owner,'research-audit',start,{reason:'response_audited'})).state,'recorded');
      assert.equal((await act(owner,'research-charge')).state,'reserved');
      const job='a'.repeat(64);
      assert.equal((await act(owner,'research-intent',start,{job})).state,'reserved');
      assert.equal((await act(other,'research-charge')).state,'stale_lease');
      assert.equal((await act(owner,'research-audit',start,{reason:'rate_limited',delay:1500})).state,'recorded');
      const resumed=await act(other,'research-admit',start+1201);
      assert.equal(resumed.recovered,true);
      assert.equal(resumed.cloud_attempts_slot,2);
      assert.equal((await act(other,'research-charge',start+1202)).state,'provider_cooldown');
      assert.equal((await act(owner,'research-finish',start+1202)).state,'stale_lease');
      assert.equal((await act(other,'research-intent',start+1202,{job})).state,'experiment_in_doubt');
      assert.equal((await act(other,'research-audit',start+1202,{reason:'billing_unconfirmed',delay:0})).state,'unreserved');
      assert.equal((await act(other,'research-charge',start+1501)).state,'hourly_quota');
      const later=start+3600;
      const next=(action,fields={})=>run(identity('c'),{action,hour:hour+1,...fields},redis,{...provision,now:later});
      assert.equal((await next('research-admit')).state,'leased');
      assert.equal((await next('research-charge')).state,'reserved');
      assert.equal((await next('research-audit',{reason:'billing_unconfirmed'})).state,'recorded');
      assert.equal((await next('research-charge')).state,'billing_blocked');
      assert.equal((await act(other,'research-finish',start+1501)).state,'completed');
      assert.equal((await act('c','research-admit',start+1502)).state,'duplicate');
      const halted=await run(identity('d'),{action:'research-admit',hour},redis,
        {...provision,mode:async()=> 'halted',now:start});
      assert.equal(halted.state,'owner_halt');
    } finally { await redis('DEL',_test.KEY); }
  });

test('a thirty-six attempt rolling UTC-day budget survives separate hourly workers',
  {skip:!process.env.COORDINATION_REDIS_TEST_PORT},async()=>{
    const {run,_test}=require('../lib/research-control');
    const midnight=Math.floor(now/86400)*86400;
    const cfg={deny:condition=>assert.ok(condition),mode:async()=> 'running',
      profile:async()=>({agent:{id:698,address:wallet}})};
    const act=(i,action,fields={})=>run({owner:String(i),workflow:'intelligence.yml'},
      {action,hour:midnight/3600+i,...fields},redis,{...cfg,now:midnight+i*3600+200});
    await redis('DEL',_test.KEY);
    try {
      for(let i=0;i<18;i++){
        assert.equal((await act(i,'research-admit')).state,'leased');
        for(let n=0;n<2;n++) {
          assert.equal((await act(i,'research-charge')).state,'reserved');
          assert.equal((await act(i,'research-audit',{reason:'response_audited'})).state,'recorded');
        }
      }
      await act(18,'research-admit');
      assert.equal((await act(18,'research-charge')).state,'daily_quota');
      await act(24,'research-admit');
      assert.equal((await act(24,'research-charge')).cloud_attempts_day,1);
    } finally { await redis('DEL',_test.KEY); }
  });
