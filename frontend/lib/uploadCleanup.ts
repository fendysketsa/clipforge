import type { YouTubeUploadJob } from "../types/clip.type";

export function uploadCleanupHold(upload?: YouTubeUploadJob): string | null {
  if (!upload || upload.status !== "completed" || upload.clip_deleted_at) return null;
  if (upload.clip_cleanup_hold_reason === "tiktok_confirmation"
    || /file dipertahankan.*tiktok/i.test(upload.clip_delete_error ?? "")) {
    return "File dipertahankan sampai posting TikTok terkonfirmasi. Selesaikan review atau pemulihan TikTok; cleanup dilanjutkan otomatis.";
  }
  return upload.clip_cleanup_hold_reason ? "File dipertahankan sampai syarat cleanup terpenuhi." : null;
}

export function uploadCleanupCountdown(upload: YouTubeUploadJob, now: number, receivedAt = now): number | null {
  if (uploadCleanupHold(upload) || !upload.clip_delete_after || upload.clip_deleted_at) return null;
  const target = Date.parse(upload.clip_cleanup_retry_at || upload.clip_delete_after);
  if (!Number.isFinite(target)) return null;
  // Use the server clock baseline while letting the countdown advance between polls.
  const serverNow = Date.parse(upload.backend_now ?? "");
  const remaining = upload.clip_cleanup_retry_at || upload.clip_delete_remaining_seconds == null
    ? (target - (Number.isFinite(serverNow) ? serverNow : receivedAt)) / 1000
    : upload.clip_delete_remaining_seconds;
  return Math.max(0, Math.ceil(remaining - Math.max(0, now - receivedAt) / 1000));
}
