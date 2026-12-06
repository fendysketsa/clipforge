import assert from 'node:assert/strict';
import test from 'node:test';
import { createTikTokRetrier, tiktokDraftRecoveryState } from '../lib/tiktokRetry.ts';

const draft = {
  status: 'failed', dry_run: false, logs: ['POST_BASELINE_VISIBLE_IDS:5'], auto_retry_count: 0,
  error: 'TikTok memulihkan draft yang belum dapat dicocokkan dengan file job ini. Draft tidak dibuang dan upload baru tidak dimulai; periksa editor TikTok agar tidak duplikat.',
};

test('draft mismatch offers one draft-only recovery, then directs inspection', () => {
  assert.equal(tiktokDraftRecoveryState(draft), 'retry');
  for (const change of [
    { resume_existing_draft_only: true }, { logs: ['DRAFT_IDENTITY_REPAIR_RESERVED'] },
    { auto_retry_count: 3 }, { submission_started: true }, { submission_accepted: true },
    { profile_url: 'https://www.tiktok.com/@owner/video/7706778926332251393' },
    { logs: ['POST_SUBMIT_INTENT: attempted'] }, { logs: ['POST_API_ACCEPTED: accepted'] },
  ]) assert.equal(tiktokDraftRecoveryState({ ...draft, ...change }), 'inspect');
  assert.equal(tiktokDraftRecoveryState({ ...draft, status: 'queued' }), null);
  assert.equal(tiktokDraftRecoveryState({ ...draft, error: 'Unknown error' }), null);
  assert.equal(tiktokDraftRecoveryState({ ...draft, resume_existing_draft_only: true, error: 'Draf file yang sama tidak tersedia' }), 'inspect');
});

test('concurrent retries share one request and preserve the original ID and privacy', async () => {
  const calls = [];
  let finish;
  const retry = createTikTokRetrier((...args) => {
    calls.push(args);
    return new Promise(resolve => { finish = resolve; });
  }, '/backend', async () => 'held');
  const first = retry('original');
  const second = retry('original');
  assert.equal(first, second);
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], '/backend/api/tiktok/uploads/original/retry');
  assert.equal(calls[0][1].method, 'POST');
  assert.equal(calls[0][1].body, undefined);
  finish(Response.json({ id: 'original', visibility: 'public', status: 'queued' }));
  assert.deepEqual(await first, { id: 'original', visibility: 'public', status: 'queued' });
});

test('QC rejection reports the server reason without creating another attempt', async () => {
  let calls = 0;
  const retry = createTikTokRetrier(async () => {
    calls++;
    return Response.json({ detail: 'Review atau QC Short belum lolos.' }, { status: 409 });
  }, '', async response => (await response.json()).detail);
  await assert.rejects(retry('held'), /QC Short belum lolos/);
  assert.equal(calls, 1);
});

test('lost retry response never triggers a fallback upload or another POST', async () => {
  let calls = 0;
  const retry = createTikTokRetrier(async () => { calls++; throw new Error('connection lost'); }, '', async () => 'held');
  await assert.rejects(retry('original'), /connection lost/);
  assert.equal(calls, 1);
});
