import assert from 'node:assert/strict';
import test from 'node:test';
import { officeDirectives, officeEmotion, officeIncidents, officeMotion, officeRepairAction, officeStatus, officeTime, officeTodos } from '../lib/aiOffice.ts';

const now = Date.parse('2026-11-21T01:00:00Z');
const snapshot = overrides => ({version:1, enabled:true, worker_running:true, state:'working',
  label:'Koordinator sedang bekerja', detail:'Memeriksa hasil worker.', last_tick_at:'2026-11-21T00:59:50Z',
  next_tick_at:'2026-11-21T01:00:20Z', departments:[], tasks:[], ...overrides});

test('old or unavailable observations cannot present an active coordinator as currently working', () => {
  for (const [value, failed] of [[snapshot({last_tick_at:'2026-11-21T00:50:00Z'}),false],
    [snapshot({last_tick_at:'invalid'}),false], [snapshot({worker_running:false}),false], [snapshot({}),true]]) {
    const result = officeStatus(value,now,failed);
    assert.equal(result.state,'degraded');
    assert.equal(result.stale,true);
  }
  assert.equal(officeStatus(snapshot({}),now).state,'working');
});

test('an operator pause stays disabled through stale data or read failures', () => {
  const paused = snapshot({enabled:false, state:'disabled', label:'Dijeda operator', last_tick_at:'invalid'});
  const result = officeStatus(paused,now,true);
  assert.equal(result.state,'disabled');
  assert.equal(result.label,'Dijeda operator');
});

test('startup and an unavailable endpoint describe uncertainty without invented work', () => {
  assert.equal(officeStatus(null,now,false).state,'starting');
  assert.match(officeStatus(null,now,true).label,/belum tersedia/);
  assert.equal(officeStatus(snapshot({state:'starting',last_tick_at:null}),now).state,'starting');
});

test('to-dos persist on the snapshot and urgent work is marked angry', () => {
  const value = snapshot({todos:[
    {id:'a', department:'production', title:'Unggah menunggu verifikasi', detail:'verify_upload',
      urgency:'urgent', mood:'angry', source:'incident'},
    {id:'b', department:'quality', title:'Periksa reel', detail:'qc', urgency:'normal', mood:'busy', source:'work'},
  ], activity:{version:1, available:true, observed_at:'2026-11-21T00:59:55Z', departments:[
    {id:'quality', available:true, state:'running', running_count:1, queued_count:0, blocked_count:0, total_count:1,
      detail:'', work:[{id:'w1', state:'running', title:'Periksa reel', stage:'qc', stage_key:'qc', kind:'short',
        progress_percent:50, job_id:null, upload_id:null, platform:null, destination:'history'}]},
  ]}, incidents:[{id:'a', department:'production', title:'Unggah menunggu verifikasi', reason:'x',
    action:'verify_upload', automatic:false, state:'needs_operator', severity:'critical', destination:'settings'}]});
  assert.equal(officeTodos(value).length,2);
  assert.equal(officeTodos(value,'quality')[0].id,'b');
  const mood = officeEmotion(value,'production',now,false);
  assert.equal(mood.mood,'angry'); assert.equal(mood.urgent,true); assert.equal(mood.emoticon,'😠');
  assert.equal(officeEmotion(value,'quality',now,false).mood,'busy');
});

test('to-dos and emotion stay readable when live activity is stale', () => {
  const value = snapshot({last_tick_at:'2026-11-21T00:50:00Z', todos:[
    {id:'c', department:'distribution', title:'Pantau unggahan', detail:'', urgency:'normal', mood:'waiting', source:'work'}]});
  assert.equal(officeTodos(value)[0].id,'c');
  assert.equal(officeEmotion(value,'distribution',now,false).mood,'waiting');
});

test('office times consistently use the operating timezone and handle missing data', () => {
  assert.match(officeTime('2026-11-21T01:00:00Z'),/08\.00 WIB/);
  assert.equal(officeTime(null),'Belum tersedia');
  assert.equal(officeTime('bad'),'Belum tersedia');
});

test('worker motion requires actual working state and a positive activity count', () => {
  const value=snapshot({departments:[
    {id:'production',state:'working',active_count:1},
    {id:'quality',state:'waiting',active_count:2},
    {id:'cleanup',state:'working',active_count:0},
    {id:'facebook',state:'working',active_count:NaN},
  ]});
  const motion=officeMotion(value,now);
  assert.equal(motion.canAnimate,true);
  assert.deepEqual(motion.activeDepartments,['production']);
});

test('stale, unavailable, paused or missing managers never authorize process motion', () => {
  for(const value of [null,snapshot({enabled:false}),snapshot({worker_running:false}),
    snapshot({last_tick_at:'2026-11-21T00:50:00Z'}),snapshot({state:'starting',last_tick_at:null})]) {
    const motion=officeMotion(value,now);
    assert.equal(motion.canAnimate,false);
    assert.equal(motion.monitoring,false);
  }
  assert.equal(officeMotion(snapshot({}),now,true).canAnimate,false);
});

test('healthy idle monitoring has a heartbeat without inventing worker progress', () => {
  const motion=officeMotion(snapshot({state:'waiting'}),now);
  assert.equal(motion.monitoring,true);
  assert.deepEqual(motion.activeDepartments,[]);
});

test('a hidden or manually paused view stops motion while retaining observed worker state', () => {
  const value=snapshot({departments:[{id:'production',state:'working',active_count:1}]});
  const motion=officeMotion(value,now,false,false);
  assert.equal(motion.canAnimate,false);
  assert.equal(motion.monitoring,false);
  assert.deepEqual(motion.activeDepartments,['production']);
});

test('digital leader directives are read-only and never authorize publication',()=>{
  const directive=(id,status)=>({id,key:id,department:'facebook',title:id,reason:'arahan',action:'recover_facebook',
    priority:'high',automatic:status==='active',status,destination:'facebook',evidence:{jobs:0}});
  const value=snapshot({director:{name:'Pimpinan Digital RYUUNDY',role:'Penentu arah',active_jobs:0,
    active_uploads:0,open_incidents:0,needs_operator:0,model:'digital_leader',
    strategy:{version:1,name:'Pimpinan Digital RYUUNDY',role:'Penentu arah',mission:'Cerita moral anak sekolah',
      audience:'Anak sekolah dan keluarga',focus:['pendidikan_moral'],priority_platforms:['facebook','youtube','tiktok'],
      content_standard:[],model:'supervised_existing_workers'},
    directives:[directive('a','active'),directive('b','blocked')]}});
  assert.deepEqual(officeDirectives(value).map(row=>row.id),['a','b']);
  assert.deepEqual(officeDirectives(value,'active').map(row=>row.id),['a']);
  assert.deepEqual(officeDirectives(null),[]);
  assert.equal(value.director.strategy.priority_platforms.length,3);
  assert.equal('publish' in value.director.strategy,false);
});

test('repair receipts stay read-only and name the real owner action',()=>{
  const repair={id:'r1',incident_action:'verify_upload',department:'recovery',action:'Koordinasi: verifikasi',
    status:'completed',summary:'Worker mencocokkan identitas remote',started_at:'2026-11-25T00:00:00Z',finished_at:'2026-11-25T00:00:01Z'};
  const value=snapshot({director:{name:'Pimpinan',role:'Direktur',active_jobs:0,active_uploads:0,
    open_incidents:0,needs_operator:0,autonomous_repair:true,repairs:[repair],active_repair:null}});
  assert.equal(value.director.autonomous_repair,true);
  assert.deepEqual(value.director.repairs,[repair]);
  assert.equal(officeRepairAction.verify_upload,'Mencocokkan bukti pengiriman');
  assert.equal('publish' in value.director,false);
});

test('incident views keep automatic, operator and department ownership distinct',()=>{
  const value=snapshot({incidents:[
    {id:'a',department:'recovery',state:'waiting',automatic:true},
    {id:'b',department:'quality',state:'needs_operator',automatic:false},
    {id:'c',department:'recovery',state:'resolved',automatic:true},
  ]});
  assert.deepEqual(officeIncidents(value).map(row=>row.id),['a','b']);
  assert.deepEqual(officeIncidents(value,'automatic').map(row=>row.id),['a']);
  assert.deepEqual(officeIncidents(value,'operator').map(row=>row.id),['b']);
  assert.deepEqual(officeIncidents(value,'all','quality').map(row=>row.id),['b']);
  assert.deepEqual(officeIncidents(null),[]);
});
