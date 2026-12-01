"use client";

import { useState, type FormEvent } from "react";
import { getOutputUrl, verifyTikTokPost } from "../../lib/apiClient";
import type { UploadAttentionSnapshot } from "../../lib/studioQueue";
import { tiktokPostUrl } from "../../lib/tiktokRetry";
import type { TikTokUploadJob } from "../../types/clip.type";

const TIKTOK_CONTENT = "https://www.tiktok.com/tiktokstudio/content";
const TIKTOK_UPLOAD = "https://www.tiktok.com/tiktokstudio/upload";

export function TikTokPostReview({ upload, attention, localClipAvailable, canVerify, onVerified }: {
  upload: TikTokUploadJob;
  attention?: UploadAttentionSnapshot["items"][number];
  localClipAvailable: boolean;
  canVerify: boolean;
  onVerified: (upload: TikTokUploadJob) => void;
}) {
  const checkpoint = tiktokPostUrl(upload.profile_url, upload.target_handle);
  const verified = upload.status === "completed" && upload.upload_confirmed && Boolean(checkpoint);
  const postAccepted = upload.submission_accepted || upload.logs.some(line => line.startsWith("POST_API_ACCEPTED:"));
  const candidateUrls = [...new Set([checkpoint, ...(attention?.candidate_post_urls ?? [])
    .map(url => tiktokPostUrl(url, upload.target_handle))].filter(Boolean))];
  const [videoUrl, setVideoUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const verify = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (busy) return;
    const canonical = tiktokPostUrl(videoUrl, upload.target_handle);
    setMessage("");
    if (!canonical) {
      setError(`Masukkan tautan video lengkap dari akun @${upload.target_handle.replace(/^@/, "")}.`);
      return;
    }
    setError("");
    setBusy(true);
    try {
      const updated = await verifyTikTokPost(upload.id, canonical);
      setMessage("Posting TikTok terverifikasi.");
      onVerified(updated);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Posting TikTok belum terverifikasi.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <details className="jobPreviousFailure jobTikTokPostReview">
      <summary>{verified ? "TikTok · Sudah terupload" : "TikTok · Periksa posting"}</summary>
      {verified ? (
        <p>Posting terverifikasi. <a href={checkpoint} target="_blank" rel="noreferrer">Buka video TikTok</a>.</p>
      ) : (
        <>
          <p>{postAccepted ? "TikTok menerima permintaan Post; ID video belum terverifikasi."
            : "Percobaan ini mungkin sudah mencapai Post; ID video belum terverifikasi."}</p>
          {attention?.caption_collision ? <p>Beberapa posting memakai caption yang sama. Sistem mencocokkan isi video otomatis; tautan ini juga bisa dicek di TikTok.</p> : null}
          <p><strong>Caption:</strong> {upload.caption}</p>
          {candidateUrls.length > 0 ? <ul>
            {candidateUrls.map(url => (
              <li key={url}><a href={url} target="_blank" rel="noreferrer">Buka posting {url.split("/").pop()}</a>
                {canVerify ? <button type="button" disabled={busy} onClick={() => setVideoUrl(url)}>Pilih tautan</button> : null}
              </li>
            ))}
          </ul> : null}
          {canVerify ? (
            <form onSubmit={verify}>
              <label>Tautan video yang sudah dicek
                <input type="url" value={videoUrl} onChange={event => setVideoUrl(event.target.value)} required disabled={busy} />
              </label>
              <button type="submit" className="uiButton" disabled={busy}>{busy ? "Memverifikasi…" : "Verifikasi posting ini"}</button>
            </form>
          ) : null}
          {error ? <p role="alert">{error}</p> : null}
        </>
      )}
      {message ? <p role="status">{message}</p> : null}
      <div className="jobTikTokPostLinks">
        {localClipAvailable ? <a href={getOutputUrl(upload.clip_url)} target="_blank" rel="noreferrer">Buka klip lokal</a> : null}
        <a href={TIKTOK_CONTENT} target="_blank" rel="noreferrer">Kelola atau hapus posting di TikTok Studio</a>
      </div>
      {localClipAvailable ? <p>Jika setelah dicek kamu ingin mengirimnya lagi, <a href={TIKTOK_UPLOAD} target="_blank" rel="noreferrer">buka unggah manual di TikTok Studio</a>.</p> : null}
    </details>
  );
}
