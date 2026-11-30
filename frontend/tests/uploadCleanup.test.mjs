import assert from 'node:assert/strict';
import test from 'node:test';
import { uploadCleanupHold, uploadCleanupCountdown } from '../lib/uploadCleanup.ts';

const now = Date.parse('2026-11-30T05:00:00Z');
const upload = { status: 'completed', clip_delete_after: '2026-11-30T04:00:00Z' };

test('legacy TikTok wait never displays an active cleanup countdown', () => {
  const row = { ...upload, clip_delete_error: 'File dipertahankan sampai upload TikTok nyata untuk clip yang sama terkonfirmasi selesai' };
  assert.match(uploadCleanupHold(row), /TikTok/);
  assert.equal(uploadCleanupCountdown(row, now), null);
  assert.equal(uploadCleanupCountdown({ ...upload, clip_cleanup_hold_reason: 'tiktok_confirmation' }, now), null);
});

test('retry countdown follows actual retry time and server clock', () => {
  const row = { ...upload, clip_cleanup_retry_at: '2026-11-30T05:02:00Z', backend_now: '2026-11-30T05:00:00Z' };
  assert.equal(uploadCleanupCountdown(row, now), 120);
  assert.equal(uploadCleanupCountdown(row, now + 5000, now), 115);
});

test('server countdown advances between snapshots and ends at zero', () => {
  const row = { ...upload, clip_delete_remaining_seconds: 30 };
  assert.equal(uploadCleanupCountdown(row, now + 5000, now), 25);
  assert.equal(uploadCleanupCountdown(row, now + 60000, now), 0);
  assert.equal(uploadCleanupCountdown({ ...row, clip_deleted_at: '2026-11-30T05:00:00Z' }, now), null);
  assert.equal(uploadCleanupHold({ ...row, clip_deleted_at: '2026-11-30T05:00:00Z', clip_cleanup_hold_reason: 'tiktok_confirmation' }), null);
});
