'use strict';

const {test} = require('node:test');
const assert = require('node:assert/strict');
const {review} = require('../lib/research-status');

test('research preflight is bound to the verified revision and GitHub Actions check', async()=>{
  const revision = {pr:107,title:'leanPCS',head:'a'.repeat(40),check:456,superseded_by:111};
  const pull = {number:107,base:{ref:'research'},user:{login:'pawansatoshi'},head:{sha:revision.head},state:'open'};
  const check = {id:456,head_sha:revision.head,app:{slug:'github-actions'},name:'open-mathematics/preflight',
    status:'completed',conclusion:'success'};
  const read = async path=>path==='/pulls/107'?pull:check;
  assert.deepEqual(await review(revision,read),{pr:107,title:'leanPCS',status:'open',preflight:true,superseded_by:111});
  check.app.slug = 'another-app';
  assert.equal((await review(revision,read)).preflight,false);
  pull.head.sha = 'b'.repeat(40);
  assert.deepEqual(await review(revision,read),{pr:107,title:'leanPCS',status:'revision_changed'});
});

test('tracked open experiments and upstream PRs do not trust mismatched repository evidence',async()=>{
  const {trackedResearch}=require('../lib/research-status');
  const scan=await trackedResearch(async (path,repo)=>{
    if (path.startsWith('/pulls/')) return {number:Number(path.split('/').at(-1)),merged:path.endsWith('284'),state:'open'};
    const branch=new URL(repo+path).searchParams.get('branch');
    const workflow_id=Number(path.split('/')[3]);
    return {workflow_runs:[{id:698,workflow_id,head_branch:branch,head_sha:'a'.repeat(40),created_at:'2026-12-12T03:29:00Z',
      head_repository:{full_name:branch.endsWith('repair') ? 'other/foreign' : 'pawansatoshi/GenLayer-Agent'},
      status:'completed',conclusion:'success'}]};
  });
  assert.deepEqual(scan.experiments.map(x=>x.status),['success','unavailable','success']);
  assert.deepEqual(scan.upstream,[{pr:280,status:'open'},{pr:284,status:'merged'}]);
});
