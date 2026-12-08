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
