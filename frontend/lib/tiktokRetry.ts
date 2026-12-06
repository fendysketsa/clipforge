import type { TikTokUploadJob } from "../types/clip.type";

export function tiktokDraftRecoveryState(upload?: TikTokUploadJob): "retry" | "inspect" | null {
  if (!upload || upload.status !== "failed" || upload.dry_run) return null;
  const identityConflict = upload.error === "TikTok memulihkan draft yang belum dapat dicocokkan dengan file job ini. Draft tidak dibuang dan upload baru tidak dimulai; periksa editor TikTok agar tidak duplikat.";
  if (!identityConflict && !upload.resume_existing_draft_only) return null;
  return identityConflict && !upload.resume_existing_draft_only
    && !upload.logs.includes("DRAFT_IDENTITY_REPAIR_RESERVED")
    && (upload.auto_retry_count ?? 0) < 3
    && !upload.submission_started && !upload.submission_accepted
    && !upload.upload_confirmed && !upload.profile_url
    && !upload.logs.some(line => (line.startsWith("POST_") && !line.startsWith("POST_BASELINE_"))
      || line.startsWith("UPLOAD_CONFIRMED:") || line.startsWith("VIDEO_URL:")
      || line.toLowerCase().includes("tombol post diklik")) ? "retry" : "inspect";
}

/** Retry only the persisted attempt; never recreate its caption or privacy. */
export function createTikTokRetrier(fetcher: typeof fetch, baseUrl: string,
  errorMessage: (response: Response, fallback: string) => Promise<string>) {
  const active = new Map<string, Promise<TikTokUploadJob>>();
  return (uploadId: string): Promise<TikTokUploadJob> => {
    const pending = active.get(uploadId);
    if (pending) return pending;
    const request = (async () => {
      const response = await fetcher(`${baseUrl}/api/tiktok/uploads/${encodeURIComponent(uploadId)}/retry`, {
        method: "POST", signal: AbortSignal.timeout(120_000),
      });
      if (!response.ok) throw new Error(await errorMessage(response, "Pemulihan TikTok masih ditahan"));
      return response.json() as Promise<TikTokUploadJob>;
    })();
    active.set(uploadId, request);
    void request.finally(() => active.delete(uploadId)).catch(() => undefined);
    return request;
  };
}

export function tiktokUploadForClip(uploads: TikTokUploadJob[], clipUrl: string) {
  const rows = uploads.filter((row) => row.clip_url === clipUrl && !row.dry_run)
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
  const newest = rows[0];
  if (!newest) return { latest: undefined, pendingPost: undefined, uncertain: false };
  const account = newest.target_handle.toLowerCase().replace(/^@/, "");
  const related = rows.filter((row) => row.target_handle.toLowerCase().replace(/^@/, "") === account);
  const confirmed = related.find((row) => row.status === "completed" && row.upload_confirmed && tiktokPostUrl(row.profile_url, row.target_handle)
    && (row.id === newest.id || Boolean(newest.clip_sha256 && row.clip_sha256 === newest.clip_sha256)));
  const pendingPost = confirmed ? undefined : related.find(tiktokPostNeedsVerification);
  return { latest: confirmed ?? newest, pendingPost, uncertain: Boolean(pendingPost) };
}

export function tiktokPostUrl(value: string | null | undefined, handle: string) {
  const match = value?.trim().match(/^https:\/\/www\.tiktok\.com\/@([\w.]+)\/video\/(\d{10,25})(?:[?#].*)?$/);
  return match && match[1].toLowerCase() === handle.toLowerCase().replace(/^@/, "")
    ? `https://www.tiktok.com/@${match[1]}/video/${match[2]}` : "";
}

export function tiktokPostNeedsVerification(row: TikTokUploadJob) {
  return !row.dry_run && !row.attention_archived_at && row.status !== "queued" && row.status !== "running"
    && !(row.status === "completed" && row.upload_confirmed && tiktokPostUrl(row.profile_url, row.target_handle))
    && Boolean(row.submission_started || row.submission_accepted || row.profile_url
      || row.logs.some(line => line.startsWith("POST_SUBMIT_INTENT:") || line.startsWith("POST_API_ACCEPTED:")));
}

export function tiktokPostReviewsByJob(uploads: TikTokUploadJob[]) {
  const grouped = new Map<string, TikTokUploadJob[]>();
  for (const upload of uploads) {
    if (upload.attention_archived_at || upload.dry_run) continue;
    const rows = grouped.get(upload.source_job_id) ?? [];
    rows.push(upload);
    grouped.set(upload.source_job_id, rows);
  }
  return new Map([...grouped].map(([jobId, rows]) => {
    const posts = [...new Set(rows.map(row => row.clip_url))].flatMap(url => {
      const { latest, pendingPost } = tiktokUploadForClip(rows, url);
      if (pendingPost) return [{ upload: pendingPost, pending: true }];
      return latest?.status === "completed" && latest.upload_confirmed && tiktokPostUrl(latest.profile_url, latest.target_handle)
        ? [{ upload: latest, pending: false }] : [];
    });
    return [jobId, posts] as const;
  }));
}

export function tiktokAutomaticRetryLabel(upload?: TikTokUploadJob): string | null {
  if (!upload || upload.status !== "failed" || !upload.auto_retry_at
    || upload.submission_started || upload.submission_accepted
    || upload.upload_confirmed || upload.profile_url
    || (upload.auto_retry_count ?? 0) >= 3) return null;
  const date = new Date(upload.auto_retry_at);
  if (!Number.isFinite(date.getTime())) return null;
  const time = date.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Jakarta" });
  return `Ulang otomatis ${time} WIB · percobaan ${(upload.auto_retry_count ?? 0) + 1}/3`;
}
