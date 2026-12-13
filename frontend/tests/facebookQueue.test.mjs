import assert from 'node:assert/strict';
import test from 'node:test';
import {facebookClipKey,facebookUploadIndex,pendingFacebookProductions} from '../lib/facebookQueue.ts';

const upload=(changes={})=>({id:'one',job_id:'job',clip_url:'/outputs/a.mp4',sha256:'hash-a',
  status:'completed',upload_confirmed:true,video_url:'https://www.facebook.com/reel/123/',
  created_at:'2026-12-13T00:00:00Z',...changes});
const production=(changes={})=>({job:{id:'job',status:'completed',clips:[{url:'/outputs/a.mp4'}],...changes},results:[]});

test('confirmed publication outranks a newer failed duplicate and leaves no pending copy',()=>{
  const index=facebookUploadIndex([upload(),upload({id:'retry',status:'failed',upload_confirmed:false,
    video_url:null,created_at:'2026-12-13T01:00:00Z'})]);
  assert.equal(index.byClip.get(facebookClipKey('job','/outputs/a.mp4')).id,'one');
  assert.equal(index.rows.length,1);
  assert.equal(pendingFacebookProductions([production()],index).length,0);
});
test('the same file from different jobs shares strongest durable publication evidence',()=>{
  const index=facebookUploadIndex([upload(),upload({id:'other',job_id:'other-job',status:'queued',
    upload_confirmed:false,video_url:null})]);
  assert.equal(index.byClip.get(facebookClipKey('other-job','/outputs/a.mp4')).id,'one');
  assert.equal(index.rows.length,1);
  assert.equal(pendingFacebookProductions([production({id:'other-job'})],index).length,0);
});
test('an uncertain Post remains visible and outranks a new queued attempt',()=>{
  const index=facebookUploadIndex([upload({status:'needs_review',submission_started:true,
    upload_confirmed:false,video_url:null}),upload({id:'new',status:'queued',upload_confirmed:false,video_url:null})]);
  assert.equal(index.rows[0].id,'one');
  assert.equal(pendingFacebookProductions([production()],index).length,1);
});
test('two jobs sharing a pending upload render one action card',()=>{
  const index=facebookUploadIndex([upload({status:'needs_review',submission_started:true,
    upload_confirmed:false,video_url:null}),upload({id:'copy',job_id:'second',status:'queued',
    upload_confirmed:false,video_url:null})]);
  const visible=pendingFacebookProductions([production(),production({id:'second'})],index);
  assert.equal(visible.length,1);
  assert.equal(visible[0].job.id,'job');
});
test('equal titles do not merge different files or missing hashes',()=>{
  const rows=[upload({title:'Pocong',sha256:undefined}),upload({id:'other',title:'Pocong',
    job_id:'other-job',sha256:undefined})];
  assert.equal(facebookUploadIndex(rows).rows.length,2);
  assert.notEqual(facebookClipKey('a:b','c'),facebookClipKey('a','b:c'));
});
test('active work stays visible, while completed Story tombstones stay in the ledger only',()=>{
  const index=facebookUploadIndex([upload({kind:'story',status:'failed',upload_confirmed:false,
    video_url:null,recovery_status:'skipped'})]);
  assert.equal(pendingFacebookProductions([production()],index).length,0);
  assert.equal(pendingFacebookProductions([production({status:'running',clips:[]})],index).length,1);
  assert.equal(index.rows.length,1);
});
