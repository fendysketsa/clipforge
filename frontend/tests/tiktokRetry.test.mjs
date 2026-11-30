import assert from 'node:assert/strict';
import test from 'node:test';
import { createTikTokRetrier } from '../lib/tiktokRetry.ts';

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
