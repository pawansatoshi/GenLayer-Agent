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

test('manual mission workflow is inspect-only and stale done cannot clear intent',async()=>{
  const workflow='mission-monitor.yml';
  const identity={workflow,owner:workflow+':23',chain:0,event:'workflow_dispatch'};
  const digest=value=>require('node:crypto').createHash('sha256').update(value).digest('hex');
  const op=digest('existing-portal-proof:taskmarket-internet-court');
  const row={operation:digest('settlement-proof:'+op),workflow,stage:'intent',chain:0};
  const store=async (...args)=>JSON.stringify({...row,stage:args[4]==='acknowledge'?'confirmed':'intent'});
  assert.equal((await coordinator.command(identity,{action:'inspect'},store)).stage,'intent');
  for (const action of ['reserve','intent','complete','reconcile'])
    await assert.rejects(coordinator.command(identity,{action,operation:op},store),coordinator.Denied);
  const task={key:'taskmarket-internet-court',done:true,proof:'taskmarket_purchase'};
  const agent={id:698,address:wallet,linked:true};
  const portal=async path=>path==='agents/me/'?{agent}:task;
  const run=()=>coordinator.command({...identity,event:'schedule'},{action:'reconcile'},store,undefined,portal);
  assert.equal((await run()).stage,'intent');
  task.run={id:507,status:'verified',credited_glp:300,pending_glp:0,tx_hash:h};
  assert.equal((await run()).stage,'intent');
  task.run.tx_hash='0xbe652949c85a87be8111afeddde51f741c97d0a684578715773d4909a99a0c73';
  for (const conflict of [{linked:false},{linked:undefined},{rewards_held:true},{wallet_address:'0x'+'11'.repeat(20)}]) {
    Object.assign(agent,conflict);
    assert.equal((await run()).stage,'intent');
    for (const key of Object.keys(conflict)) delete agent[key];
    agent.linked=true;
  }
  task.run.receipt_id=[507];
  assert.equal((await run()).stage,'intent');
  delete task.run.receipt_id;
  assert.equal((await run()).stage,'confirmed');
});

test('scheduled proof recovery across GitHub run IDs requires matching Portal evidence in real Redis',
  {skip:!process.env.COORDINATION_REDIS_TEST_PORT},async()=>{
    const workflow='mission-monitor.yml';
    const scheduled=run_id=>authorize({...verified,event_name:'schedule',run_id,
      workflow_ref:'pawansatoshi/GenLayer-Agent/.github/workflows/'+workflow+'@refs/heads/main'},now);
    const first=scheduled('203'), next=scheduled('204');
    const task='taskmarket-internet-court';
    const operation=require('node:crypto').createHash('sha256').update('existing-portal-proof:'+task).digest('hex');
    const run={id:507,status:'verified',credited_glp:300,pending_glp:0,tx_hash:h};
    const portal=async path=>path==='agents/me/' ? {agent:{id:698,address:wallet,linked:true}} :
      {key:task,done:true,proof:'taskmarket_purchase',run};
    const key=coordinator._test.namespace(0);
    const request=(actor,action,fields={})=>coordinator.command(actor,{action,operation,...fields},redis,undefined,portal);
    await redis('DEL',key);
    try {
      assert.equal((await request(first,'reserve')).stage,'reserved');
      assert.equal((await request(first,'intent')).stage,'intent');
      assert.equal((await request(next,'complete',{evidence:op})).error,'conflict');
      await assert.rejects(request(next,'acknowledge'),coordinator.Denied);
      assert.equal((await request(next,'reconcile')).stage,'intent');
      await coordinator.operationMode(redis,{expected:'running',mode:'halted'});
      run.tx_hash='0xbe652949c85a87be8111afeddde51f741c97d0a684578715773d4909a99a0c73';
      assert.equal((await request(next,'reconcile')).stage,'confirmed');
      assert.equal((await request(next,'inspect')).stage,'idle');
      assert.equal(await coordinator.operationMode(redis),'halted');
      await coordinator.operationMode(redis,{expected:'halted',mode:'running'});
      assert.equal((await request(next,'reserve')).error,'duplicate');
    } finally { await redis('DEL',key); }
  });
