"use client";

import { useCallback, useRef, type Dispatch, type SetStateAction } from "react";
import toast from "react-hot-toast";
import {
  autoLoginYouTubeCdp,
  captureYouTubeBrowserSession,
  checkTikTokSession,
  createTikTokUpload,
  createTikTokUploadBatch,
  createYouTubeUpload,
  createYouTubeUploadBatch,
  deleteYouTubeUpload,
  enableYouTubeDirectProfileUpload,
  importYouTubeCdpCookies,
  retryTikTokUpload,
  setupYouTubeOneTimeLogin,
  startTikTokLogin,
} from "../../lib/apiClient";
import { tiktokUploadForClip } from "../../lib/tiktokRetry";
import type {
  ClipFile,
  ClipJob,
  TikTokConfig,
  TikTokUploadJob,
  YouTubeConfig,
  YouTubeUploadJob,
} from "../../types/clip.type";

type UsePlatformActionsOptions = {
  job: ClipJob | null;
  tiktokConfig: TikTokConfig | null;
  youtubeConfig: YouTubeConfig | null;
  setYoutubeConfig: Dispatch<SetStateAction<YouTubeConfig | null>>;
  tiktokUploads: TikTokUploadJob[];
  setTiktokUploads: Dispatch<SetStateAction<TikTokUploadJob[]>>;
  setYoutubeUploads: Dispatch<SetStateAction<YouTubeUploadJob[]>>;
  loadTikTokUploads: () => Promise<TikTokUploadJob[]>;
  loadYouTubeUploads: () => Promise<YouTubeUploadJob[]>;
  setIsYouTubeLoginActive: Dispatch<SetStateAction<boolean>>;
  setIsTikTokLoginActive: Dispatch<SetStateAction<boolean>>;
};

export function usePlatformActions({
  job,
  tiktokConfig,
  youtubeConfig,
  setYoutubeConfig,
  tiktokUploads,
  setTiktokUploads,
  setYoutubeUploads,
  loadTikTokUploads,
  loadYouTubeUploads,
  setIsYouTubeLoginActive,
  setIsTikTokLoginActive,
}: UsePlatformActionsOptions) {
  const tiktokSessionCheckInFlight = useRef(false);
  const tiktokLoginStartInFlight = useRef(false);

  const requireValidYouTubeSession = useCallback(<T extends { ok: boolean; error?: string | null; message?: string | null }>(result: T) => {
    if (!result.ok) throw new Error(result.error || result.message || "Session YouTube belum valid");
    return result;
  }, []);

  const usesChromeDebugging = useCallback(
    () => Boolean(youtubeConfig?.upload_uses_cdp ?? /remote debugging|cdp/i.test(youtubeConfig?.auth_status_message ?? "")),
    [youtubeConfig?.auth_status_message, youtubeConfig?.upload_uses_cdp],
  );

  const handleCheckTikTokSession = useCallback(async () => {
    if (tiktokSessionCheckInFlight.current) return;
    tiktokSessionCheckInFlight.current = true;
    try {
      await toast.promise(checkTikTokSession().then((status) => {
        if (!status.ok) throw new Error(status.error || status.message);
        return status;
      }), {
        loading: "Memeriksa akun TikTok tanpa mengunggah file...",
        success: (status) => `Session @${status.target_handle} valid.`,
        error: (sessionError) => sessionError instanceof Error ? sessionError.message : "Gagal memeriksa TikTok",
      }, { id: "tiktok-session" });
    } catch {
      // toast.promise already renders the request or validation error once.
    } finally {
      tiktokSessionCheckInFlight.current = false;
    }
    await loadTikTokUploads().catch(() => undefined);
  }, [loadTikTokUploads]);

  const handleStartTikTokLogin = useCallback(async () => {
    if (tiktokLoginStartInFlight.current || tiktokSessionCheckInFlight.current) return;
    tiktokLoginStartInFlight.current = true;
    try {
      const status = await startTikTokLogin();
      setIsTikTokLoginActive(status.active);
      toast.success(
        status.active
          ? `Chrome TikTok sedang dibuka. Pilih Continue with Google, gunakan ${tiktokConfig?.target_email ?? "akun Google target"}, lalu pastikan akun @${tiktokConfig?.target_handle ?? "titikbalikislami"} yang aktif.`
          : status.logs.at(-1) ?? "Session TikTok masih aktif; login tidak perlu diulang.",
        { id: "tiktok-session" },
      );
      if (!status.active) await loadTikTokUploads();
    } catch (loginError) {
      toast.error(loginError instanceof Error ? loginError.message : "Gagal membuka login TikTok", { id: "tiktok-session" });
    } finally {
      tiktokLoginStartInFlight.current = false;
    }
  }, [loadTikTokUploads, setIsTikTokLoginActive, tiktokConfig?.target_email, tiktokConfig?.target_handle]);

  const handleUploadClipToTikTok = useCallback(async (clip: ClipFile) => {
    if (!job) return;
    const previous = tiktokUploadForClip(tiktokUploads, clip.url).latest;
    const retry = previous?.status === "failed";
    try {
      const upload = await toast.promise(retry ? retryTikTokUpload(previous.id) : createTikTokUpload(job.id, clip.url), {
        loading: retry ? "Memeriksa sesi, QC, dan percobaan TikTok sebelumnya..." : "Memasukkan clip ke antrean TikTok Only you...",
        success: (item) => item.status === "completed"
          ? "Clip identik sudah ada di TikTok; duplikat dilewati."
          : `Upload TikTok @${item.target_handle} masuk antrean sebagai ${item.visibility === "public" ? "Everyone" : "Only you"}.`,
        error: (uploadError) => uploadError instanceof Error ? uploadError.message : "Gagal upload TikTok",
      });
      setTiktokUploads((current) => [upload, ...current.filter((item) => item.id !== upload.id)]);
      loadTikTokUploads().catch(() => undefined);
    } catch {
      // Status sudah ditampilkan oleh toast.
      await loadTikTokUploads().catch(() => undefined);
    }
  }, [job, loadTikTokUploads, setTiktokUploads, tiktokUploads]);

  const handleUploadAllToTikTok = useCallback(async () => {
    if (!job?.clips.length) return;
    const bestCount = tiktokConfig?.auto_upload_count ?? 2;
    try {
      const uploads = await toast.promise(createTikTokUploadBatch(job.id, [], bestCount), {
        loading: `Memilih ${Math.min(bestCount, job.clips.length)} clip terbaik untuk TikTok...`,
        success: (items) => `${items.length} clip masuk antrean TikTok Only you.`,
        error: (uploadError) => uploadError instanceof Error ? uploadError.message : "Gagal membuat batch TikTok",
      });
      setTiktokUploads((current) => {
        const ids = new Set(uploads.map((item) => item.id));
        return [...uploads, ...current.filter((item) => !ids.has(item.id))];
      });
      loadTikTokUploads().catch(() => undefined);
    } catch {
      // Status sudah ditampilkan oleh toast.
    }
  }, [job, loadTikTokUploads, setTiktokUploads, tiktokConfig?.auto_upload_count]);

  const handleUploadClipToYouTube = useCallback(
    async (clip: ClipFile) => {
      if (!job) return;
      const includesAutomaticThumbnail = clip.name.toLowerCase().startsWith("highlight_5menit_")
        || clip.name.toLowerCase().startsWith("resume_cerita_")
        || clip.name.toLowerCase().startsWith("long_animate_");
      const includesOptionalShortThumbnail = !includesAutomaticThumbnail && Boolean(clip.thumbnail_url);
      try {
        const upload = await toast.promise(createYouTubeUpload(job.id, clip.url), {
          loading: includesAutomaticThumbnail
            ? "Memvalidasi video landscape dan thumbnail 16:9..."
            : includesOptionalShortThumbnail
              ? "Mengantrekan video dan thumbnail Shorts opsional..."
              : "Memasukkan upload YouTube ke antrean...",
          success: (upload) =>
            upload.status === "completed" && upload.video_url
              ? "Klip ini sudah terupload. Upload duplikat dilewati."
              : includesAutomaticThumbnail
                ? "Video dan thumbnail otomatis masuk antrean YouTube."
                : includesOptionalShortThumbnail
                  ? "Upload masuk antrean; thumbnail dipasang jika Studio menyediakan Upload file."
                  : "Upload masuk antrean. Session akan disinkronkan otomatis bila diperlukan.",
          error: (error) => error instanceof Error ? error.message : "Gagal membuat upload YouTube",
        });
        setYoutubeUploads((current) => [upload, ...current.filter((item) => item.id !== upload.id)]);
        loadYouTubeUploads().catch(() => undefined);
      } catch {
        // toast.promise already displayed the actionable status.
      }
    },
    [job, loadYouTubeUploads, setYoutubeUploads],
  );

  const handleDeleteYouTubeUpload = useCallback(async (upload: YouTubeUploadJob) => {
    try {
      await toast.promise(deleteYouTubeUpload(upload.id), {
        loading: "Menghapus catatan upload gagal...",
        success: "Catatan upload gagal sudah dihapus.",
        error: (error) => error instanceof Error ? error.message : "Gagal menghapus catatan upload",
      });
      setYoutubeUploads((current) => current.filter((item) => item.id !== upload.id));
    } catch {
      // toast.promise already displayed the actionable status.
    }
  }, [setYoutubeUploads]);

  const handleUploadAllToYouTube = useCallback(async () => {
    if (!job || !job.clips.length) return;
    const bestCount = youtubeConfig?.auto_upload_count ?? 2;
    const uploadAllAboveTarget = youtubeConfig?.upload_all_above_fyp_target ?? false;
    try {
      const uploads = await toast.promise(createYouTubeUploadBatch(job.id, [], bestCount), {
        loading: uploadAllAboveTarget
          ? "Memilih semua klip dengan skor FYP ≥80 dan memasukkannya ke antrean YouTube Private..."
          : `Memasukkan ${Math.min(bestCount, job.clips.length)} klip terbaik ke antrean YouTube...`,
        success: (uploads) => {
          const activeCount = uploads.filter(
            (upload) => upload.status === "queued" || upload.status === "running",
          ).length;
          const skippedCount = uploads.filter(
            (upload) => upload.status === "completed" && Boolean(upload.video_url),
          ).length;
          if (!activeCount) {
            return `${skippedCount || uploads.length} klip sudah terupload; semua duplikat dilewati.`;
          }
          return `${activeCount} klip diproses/masuk antrean${skippedCount ? `, ${skippedCount} duplikat dilewati` : ""}.`;
        },
        error: (error) => error instanceof Error ? error.message : "Gagal membuat batch upload YouTube",
      });
      setYoutubeUploads((current) => {
        const nextIds = new Set(uploads.map((upload) => upload.id));
        return [...uploads, ...current.filter((item) => !nextIds.has(item.id))];
      });
      loadYouTubeUploads().catch(() => undefined);
    } catch {
      // toast.promise already displayed the actionable status.
    }
  }, [job, loadYouTubeUploads, setYoutubeUploads, youtubeConfig?.auto_upload_count, youtubeConfig?.upload_all_above_fyp_target]);

  const handleCaptureYouTubeSession = useCallback(async () => {
    if (usesChromeDebugging()) {
      try {
        await toast.promise(autoLoginYouTubeCdp().then(requireValidYouTubeSession), {
          loading: "Auto-login Chrome CDP...",
          success: "Chrome CDP login otomatis dan akun target valid. Aman untuk Retry YouTube.",
          error: (error) => error instanceof Error ? error.message : "CDP belum siap",
        });
      } catch {
        // toast.promise already displayed the backend error.
      }
      loadYouTubeUploads().catch(() => undefined);
      return;
    }
    try {
      await toast.promise(captureYouTubeBrowserSession(), {
        loading: "Menyinkronkan session dari browser...",
        success: "Session YouTube tersimpan. Klik Retry YouTube.",
        error: "Gagal sync session browser",
      });
      loadYouTubeUploads().catch(() => undefined);
    } catch (captureError) {
      toast.error(captureError instanceof Error ? captureError.message : "Gagal sync session browser", {
        duration: 9000,
      });
    }
  }, [loadYouTubeUploads, requireValidYouTubeSession, usesChromeDebugging]);

  const handleImportYouTubeCdpCookies = useCallback(async () => {
    try {
      await toast.promise(importYouTubeCdpCookies().then(requireValidYouTubeSession), {
        loading: "Mengambil cookies dari Chrome CDP...",
        success: (result) =>
          `Cookies Chrome tersimpan (${result.youtube_cookie_count ?? 0} cookies YouTube/Google).`,
        error: (error) => error instanceof Error ? error.message : "Gagal mengambil cookies Chrome CDP",
      });
      loadYouTubeUploads().catch(() => undefined);
    } catch {
      // toast.promise already displayed the backend error.
    }
  }, [loadYouTubeUploads, requireValidYouTubeSession]);

  const handleSetupYouTubeOneTimeLogin = useCallback(async () => {
    try {
      const result = await toast.promise(setupYouTubeOneTimeLogin(), {
        loading: "Menyiapkan login sekali...",
        success: (result) =>
          result.login_required
            ? result.message
            : `Login sekali aktif (${result.youtube_cookie_count ?? 0} cookies YouTube/Google). Upload berikutnya otomatis.`,
        error: (error) => error instanceof Error ? error.message : "Gagal menyiapkan login sekali",
      });
      if (!result.login_required) requireValidYouTubeSession(result);
      setIsYouTubeLoginActive(Boolean(result.login_required));
      loadYouTubeUploads().catch(() => undefined);
    } catch {
      // toast.promise already displayed the backend error.
    }
  }, [loadYouTubeUploads, requireValidYouTubeSession, setIsYouTubeLoginActive]);

  const handleEnableNoCdpMode = useCallback(async () => {
    try {
      const config = await toast.promise(enableYouTubeDirectProfileUpload(), {
        loading: "Mengaktifkan mode tanpa CDP...",
        success: (config) =>
          config.enabled
            ? "Mode tanpa CDP aktif. Upload akan memakai browser/profile backend."
            : "Mode tanpa CDP aktif, tapi profile belum terdeteksi.",
        error: (error) => error instanceof Error ? error.message : "Gagal mengaktifkan mode tanpa CDP",
      });
      setYoutubeConfig(config);
      loadYouTubeUploads().catch(() => undefined);
    } catch {
      // toast.promise already displayed the backend error.
    }
  }, [loadYouTubeUploads, setYoutubeConfig]);

  return {
    handleCheckTikTokSession,
    handleStartTikTokLogin,
    handleUploadClipToTikTok,
    handleUploadAllToTikTok,
    handleUploadClipToYouTube,
    handleDeleteYouTubeUpload,
    handleUploadAllToYouTube,
    handleCaptureYouTubeSession,
    handleImportYouTubeCdpCookies,
    handleSetupYouTubeOneTimeLogin,
    handleEnableNoCdpMode,
  };
}
