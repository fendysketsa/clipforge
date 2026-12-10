import type {
  AutoViralRequest,
  AutoViralRun,
  ViralContentSearchRequest,
  ViralContentSource,
  ClipJob,
  CreateClipJobInput,
  SourceHistoryCheck,
  SourceUsageLogResponse,
  StoryboardPreview,
  TikTokConfig,
  TikTokSessionStatus,
  TikTokUploadJob,
  YouTubeConfig,
  YouTubeCdpRepairStatus,
  YouTubeCdpRefreshStatus,
  YouTubeLoginStatus,
  YouTubeUploadJob,
} from "../types/clip.type";
import { createQueueSubmitter, uploadApiBases } from "./queueSubmission";
import { createTikTokRetrier } from "./tiktokRetry";
import type { LongProductionSnapshot } from "./longAutomation";
import { createReadRequest } from "./readRequest";
import type { AIOfficeSnapshot } from "./aiOffice";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8010";
const CLIENT_API_BASE = API_BASE;
const readRequest = createReadRequest((...args) => fetch(...args));

export const getAIOffice = async (): Promise<AIOfficeSnapshot> => {
  const result = await readRequest<AIOfficeSnapshot>(`${CLIENT_API_BASE}/api/ai-office`, "Status Kantor AI belum tersedia", 10_000);
  if (result.version !== 1 || !Array.isArray(result.departments) || !Array.isArray(result.tasks)) {
    throw new Error("Status Kantor AI belum kompatibel dengan tampilan ini");
  }
  if (result.control_version === 2 && (!Array.isArray(result.incidents)
    || !Array.isArray(result.resolved_incidents) || typeof result.incident_observation_available !== "boolean"
    || !result.director || !result.incidents.every(row => row && typeof row.id === "string"
      && typeof row.title === "string" && typeof row.reason === "string"
      && ["history", "settings", "facebook"].includes(row.destination)))) {
    throw new Error("Data pusat kendala Kantor AI belum lengkap");
  }
  return result;
};

export const requestAIOfficeCheck = async (): Promise<{ accepted: boolean; message: string }> => {
  const response = await fetch(`${CLIENT_API_BASE}/api/ai-office/run`, { method: "POST", signal: AbortSignal.timeout(10_000) });
  if (!response.ok) throw new Error(await responseErrorMessage(response, "Koordinator belum dapat menerima pemeriksaan"));
  return response.json();
};

export type AIOfficeYouTubeDecision = {
  id: string;
  title: string;
  clip_url: string;
  visibility: "private" | "unlisted" | "public";
  publish_at: string | null;
  target_channel: string;
  dry_run: boolean;
  plan_key: string;
  review: {
    decision?: "PASS_UPLOAD" | "REPAIR_ONCE" | "DROP_SOURCE" | "hold";
    reason?: string;
    roles?: Record<"editorial" | "direksi" | "presdireksi", { decision: string; evidence: string; seconds: number }>;
  };
};

export function getAIOfficeYouTubeDecisions() {
  return readRequest<AIOfficeYouTubeDecision[]>(`${CLIENT_API_BASE}/api/ai-office/youtube-decisions`,
    "Keputusan YouTube belum tersedia", 10_000);
}

export async function decideAIOfficeYouTube(row: AIOfficeYouTubeDecision, decision: "yes" | "no") {
  const response = await fetch(`${CLIENT_API_BASE}/api/ai-office/youtube-decisions/${encodeURIComponent(row.id)}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision, plan_key: row.plan_key }),
    signal: AbortSignal.timeout(20_000),
  });
  if (!response.ok) throw new Error(await responseErrorMessage(response, "Keputusan belum dicatat"));
}

export const setAIOfficeEnabled = async (enabled: boolean): Promise<{ enabled: boolean; message?: string }> => {
  const response = await fetch(`${CLIENT_API_BASE}/api/ai-office/enabled`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) throw new Error(await responseErrorMessage(response, "Kantor AI belum dapat diubah"));
  return response.json();
};

export const retryAIOfficeReview = async (jobId: string): Promise<{ status: string; message: string }> => {
  const response = await fetch(`${CLIENT_API_BASE}/api/ai-office/review/${encodeURIComponent(jobId)}/retry`,
    { method: "POST", signal: AbortSignal.timeout(20_000) });
  if (!response.ok) throw new Error(await responseErrorMessage(response, "Perbaikan ulang belum dapat dimulai"));
  return response.json();
};

export const deleteAIOfficeReview = async (jobId: string): Promise<{ status: string }> => {
  const response = await fetch(`${CLIENT_API_BASE}/api/ai-office/review/${encodeURIComponent(jobId)}`,
    { method: "DELETE", signal: AbortSignal.timeout(20_000) });
  if (!response.ok) throw new Error(await responseErrorMessage(response, "Pekerjaan belum dapat dihapus"));
  return response.json();
};

export const getLongProductionStatus = async (): Promise<LongProductionSnapshot> => {
  const response = await fetch(`${CLIENT_API_BASE}/api/automation/viral-cc/long-production`, {
    cache: "no-store", signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) throw new Error("Status cron Long belum tersedia");
  return response.json();
};

export type LocalLlmProvider = {
  label: string;
  base_url: string;
  models: string[];
};

export type ClipDeleteResult = {
  job: ClipJob | null;
  removed_job: boolean;
  removed_clips: number;
};

const responseErrorMessage = async (response: Response, fallback: string) => {
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    const payload = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    if (typeof payload?.detail === "string" && payload.detail.trim()) {
      return payload.detail;
    }
  }

  const detail = await response.text().catch(() => "");
  return detail || fallback;
};

type CacheSweep = { files: number; bytes: number; errors: number; deferred: boolean };
export type CacheCleanupResult = Omit<CacheSweep, "deferred"> & { categories: Record<string, CacheSweep> };
export type CacheMaintenanceStatus = {
  version: 1;
  automatic_enabled: boolean;
  worker_running: boolean;
  interval_seconds: number;
  preview: CacheCleanupResult;
  last_run: (CacheCleanupResult & { at: string; trigger: "manual" | "automatic" }) | null;
};

export const getCacheMaintenance = async (): Promise<CacheMaintenanceStatus> => {
  const status = await readRequest<CacheMaintenanceStatus>("/api/runtime/cache", "Status cache belum tersedia.", 15_000);
  if (status.version !== 1 || !status.preview?.categories) {
    throw new Error("Status cache belum kompatibel dengan tampilan ini.");
  }
  return status;
};

export const cleanRuntimeCache = async (): Promise<CacheCleanupResult> => {
  const response = await fetch("/api/runtime/cache/cleanup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirm: true }),
    signal: AbortSignal.timeout(45_000),
  });
  if (!response.ok) throw new Error(await responseErrorMessage(response, "Cache belum dapat dibersihkan."));
  return response.json();
};

export type ResourceManagerSettings = {
  enabled: boolean;
  cpu_soft_percent: number;
  pressure_percent: number;
  min_available_mb: number;
  max_heavy_jobs: number;
  poll_seconds: number;
  max_wait_seconds: number;
};

export type ResourceManagerStatus = {
  version: 1;
  enabled: boolean;
  limits: ResourceManagerSettings;
  snapshot: {
    at: string;
    cpu_percent: number | null;
    cpu_pressure: number;
    memory_pressure: number;
    available_mb: number;
    load1: number;
    active_heavy_jobs: number;
  };
  admission: {
    allowed: boolean;
    reasons: string[];
    soft: boolean;
    never_terminates_active_jobs: boolean;
  };
  active_job_ids: string[];
};

export const getResourceManager = async (): Promise<ResourceManagerStatus> => {
  const status = await readRequest<ResourceManagerStatus>(
    "/api/runtime/resource-manager",
    "Status Resource Manager belum tersedia.",
    10_000,
  );
  if (status.version !== 1 || !status.limits || !status.snapshot || !status.admission) {
    throw new Error("Status Resource Manager belum kompatibel dengan tampilan ini.");
  }
  return status;
};

export const updateResourceManager = async (
  updates: Partial<ResourceManagerSettings>,
): Promise<ResourceManagerStatus> => {
  const response = await fetch("/api/runtime/resource-manager", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(updates),
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Pengaturan Resource Manager belum dapat disimpan."));
  }
  return response.json();
};

const submitQueuedUpload = createQueueSubmitter(
  (...args) => fetch(...args),
  () => typeof window === "undefined" ? null : window.sessionStorage,
  responseErrorMessage,
);

export const uploadVideo = async (file: File) => {
  const form = new FormData();
  form.append("file", file);
  // Upload straight to the backend; the Next.js proxy corrupts binary bodies.
  const response = await fetch(`${API_BASE}/api/uploads`, {
    method: "POST",
    body: form,
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to upload video"));
  }
  return (await response.json()) as {
    source_file: string;
    original_name: string;
    duration: number | null;
  };
};

export const uploadCreatorCommentary = async (file: File) => {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch(`${API_BASE}/api/uploads/creator-commentary`, {
    method: "POST",
    body: form,
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal mengunggah rekaman kreator"));
  }
  return (await response.json()) as {
    creator_commentary_file: string;
    original_name: string;
    duration: number;
  };
};

export const fetchModels = async (baseUrl: string, apiKey: string) => {
  const response = await fetch(`${API_BASE}/api/models`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ base_url: baseUrl, api_key: apiKey }),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to load models"));
  }
  const data = (await response.json()) as { models: string[] };
  return data.models;
};

export const discoverLocalLlms = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/local-llm/discover`, {
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error("Failed to discover local LLMs");
  }
  return (await response.json()) as LocalLlmProvider[];
};

export type SourceProbe = {
  duration: number | null;
  title: string | null;
  uploader: string | null;
  channel_id: string | null;
  license: string | null;
  source_rights_trusted: boolean;
  source_rights_risk: boolean;
  source_rights_risk_reasons: string[];
  source_rights_review_reasons: string[];
  view_count: number | null;
  like_count: number | null;
  upload_date: string | null;
  source_age_days: number | null;
  views_per_day: number | null;
  momentum_score: number | null;
  momentum_label: string | null;
  quick_check_recommendation: "scan" | "skip" | "unknown";
  quick_check_reason: string | null;
};

export const probeUrlSource = async (url: string) => {
  const response = await fetch(`${API_BASE}/api/probe?url=${encodeURIComponent(url)}`, {
    cache: "no-store",
  });
  if (!response.ok) {
    return null;
  }
  return (await response.json()) as SourceProbe;
};

export const checkSourceHistory = async (url: string) => {
  const response = await fetch(
    `${CLIENT_API_BASE}/api/source-history?url=${encodeURIComponent(url)}`,
    { cache: "no-store" },
  );
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal memeriksa riwayat sumber"));
  }
  return (await response.json()) as SourceHistoryCheck;
};

export const getSourceUsageLog = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/source-usage-log`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal memuat log penggunaan sumber"));
  }
  return (await response.json()) as SourceUsageLogResponse;
};

export const getJobs = async () => {
  const jobs = await readRequest<ClipJob[]>(`${CLIENT_API_BASE}/api/jobs?dashboard=true`, "Riwayat produksi belum dapat dimuat.");
  return jobs.filter(job => job.request.target_platform !== "facebook");
};

export const deleteJobs = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/jobs`, { method: "DELETE" });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to delete jobs"));
  }
};

export const deleteFailedJobs = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/jobs/failed`, { method: "DELETE" });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to delete failed jobs"));
  }
};

export const deleteJob = async (jobId: string) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/jobs/${jobId}`, { method: "DELETE" });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to delete job"));
  }
};

export const deleteJobClip = async (jobId: string, clipUrl: string) => {
  const response = await fetch(
    `${CLIENT_API_BASE}/api/jobs/${jobId}/clips?clip_url=${encodeURIComponent(clipUrl)}`,
    { method: "DELETE" },
  );
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to delete clip"));
  }
  return (await response.json()) as ClipDeleteResult;
};

export const deleteAllJobClips = async (jobId: string) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/jobs/${jobId}/clips/all`, { method: "DELETE" });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to delete clips"));
  }
  return (await response.json()) as ClipDeleteResult;
};

export const deleteSelectedJobClips = async (jobId: string, clipUrls: string[]) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/jobs/${jobId}/clips/selected`, {
    method: "DELETE",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ urls: clipUrls }),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to delete selected clips"));
  }
  return (await response.json()) as ClipDeleteResult;
};

export const updateJobClipStatus = async (jobId: string, clipUrl: string, isCorrect: boolean) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/jobs/${jobId}/clips`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url: clipUrl, is_correct: isCorrect }),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to update clip"));
  }
  return (await response.json()) as ClipJob;
};

export const cancelJob = async (jobId: string) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/jobs/${jobId}/cancel`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error("Failed to cancel job");
  }
};

export const getJob = async (jobId: string) => {
  return readRequest<ClipJob>(`${CLIENT_API_BASE}/api/jobs/${jobId}`, "Failed to load job");
};

export const getYouTubeConfig = async () => {
  return readRequest<YouTubeConfig>(`${CLIENT_API_BASE}/api/youtube/config`, "Failed to load YouTube config");
};

export const getTikTokConfig = async () => {
  return readRequest<TikTokConfig>(`${CLIENT_API_BASE}/api/tiktok/config`, "Gagal memuat konfigurasi TikTok");
};

export const getTikTokUploads = async () => {
  return readRequest<TikTokUploadJob[]>(`${CLIENT_API_BASE}/api/tiktok/uploads?dashboard=true`, "Gagal memuat upload TikTok");
};

export const updateTikTokUploadPerformance = async (
  uploadId: string,
  metrics: {
    views: number;
    watched_full_percentage?: number | null;
    average_watch_time_seconds?: number | null;
    likes?: number | null;
    comments?: number | null;
    shares?: number | null;
    saves?: number | null;
    followers_gained?: number | null;
  },
) => {
  const response = await fetch(
    `${CLIENT_API_BASE}/api/tiktok/uploads/${encodeURIComponent(uploadId)}/performance`,
    {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(metrics),
    },
  );
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal menyimpan metrik TikTok"));
  }
  return (await response.json()) as TikTokUploadJob;
};

export const checkTikTokSession = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/tiktok/session/check`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal memeriksa session TikTok"));
  }
  return (await response.json()) as TikTokSessionStatus;
};

export const getTikTokLogin = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/tiktok/login`, { cache: "no-store" });
  if (!response.ok) throw new Error("Gagal membaca status login TikTok");
  return (await response.json()) as YouTubeLoginStatus;
};

export const startTikTokLogin = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/tiktok/login/start`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal membuka login TikTok"));
  }
  return (await response.json()) as YouTubeLoginStatus;
};

export const enableYouTubeDirectProfileUpload = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/youtube/upload-mode/direct-profile`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to enable direct profile upload"));
  }
  return (await response.json()) as YouTubeConfig;
};

export const getYouTubeUploads = async () => {
  return readRequest<YouTubeUploadJob[]>(`${CLIENT_API_BASE}/api/youtube/uploads?dashboard=true`, "Failed to load YouTube uploads");
};

export const deleteYouTubeUpload = async (uploadId: string) => {
  const response = await fetch(
    `${CLIENT_API_BASE}/api/youtube/uploads/${encodeURIComponent(uploadId)}`,
    { method: "DELETE", cache: "no-store" },
  );
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal menghapus catatan upload YouTube"));
  }
  return (await response.json()) as { status: string; removed_upload_id: string };
};

export const refreshYouTubeUploadPerformance = async (uploadId: string) => {
  const response = await fetch(
    `${CLIENT_API_BASE}/api/youtube/uploads/${encodeURIComponent(uploadId)}/performance/refresh`,
    { method: "POST", cache: "no-store" },
  );
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal memperbarui performa YouTube"));
  }
  return (await response.json()) as YouTubeUploadJob;
};

export const updateYouTubeUploadPerformance = async (
  uploadId: string,
  metrics: {
    views: number;
    engaged_views?: number | null;
    shown_in_feed?: number | null;
    stayed_to_watch_percentage?: number | null;
    average_view_duration?: number | null;
    average_view_percentage?: number | null;
    likes?: number | null;
    comments?: number | null;
    shares?: number | null;
    subscribers_gained?: number | null;
    subscribers_lost?: number | null;
  },
) => {
  const response = await fetch(
    `${CLIENT_API_BASE}/api/youtube/uploads/${encodeURIComponent(uploadId)}/performance`,
    {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(metrics),
    },
  );
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal menyimpan metrik Studio"));
  }
  return (await response.json()) as YouTubeUploadJob;
};

export const getYouTubeLoginStatus = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/youtube/login`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to load YouTube login status"));
  }
  return (await response.json()) as YouTubeLoginStatus;
};

export const startYouTubeLogin = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/youtube/login/start`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to start YouTube login"));
  }
  return (await response.json()) as YouTubeLoginStatus;
};

export const captureYouTubeBrowserSession = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/youtube/session/capture`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to sync YouTube browser session"));
  }
  return (await response.json()) as YouTubeLoginStatus;
};

export const refreshYouTubeCdpChrome = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/youtube/cdp/refresh`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to refresh YouTube CDP Chrome"));
  }
  return (await response.json()) as YouTubeCdpRefreshStatus;
};

export const repairYouTubeCdpSession = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/youtube/cdp/repair`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to repair YouTube CDP session"));
  }
  return (await response.json()) as YouTubeCdpRepairStatus;
};

export const autoLoginYouTubeCdp = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/youtube/cdp/auto-login`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to auto-login YouTube CDP"));
  }
  return (await response.json()) as YouTubeCdpRepairStatus;
};

export const importYouTubeCdpCookies = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/youtube/cdp/import-cookies`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to import YouTube CDP cookies"));
  }
  return (await response.json()) as YouTubeCdpRepairStatus;
};

export const setupYouTubeOneTimeLogin = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/youtube/login/once`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to setup one-time YouTube login"));
  }
  return (await response.json()) as YouTubeCdpRepairStatus;
};

export const syncYouTubeCdpSession = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/youtube/cdp/sync`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to sync YouTube CDP session"));
  }
  return (await response.json()) as YouTubeCdpRepairStatus;
};

export const createYouTubeUpload = async (jobId: string, clipUrl: string) => {
  const [baseUrl, ...fallbackBaseUrls] = uploadApiBases(CLIENT_API_BASE);
  return submitQueuedUpload<YouTubeUploadJob>({ platform: "youtube", jobId, clipUrl, baseUrl, fallbackBaseUrls });
};

export const createYouTubeUploadBatch = async (jobId: string, clipUrls: string[] = [], bestCount = 3) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/jobs/${jobId}/youtube-uploads/batch`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ clip_urls: clipUrls, best_count: bestCount }),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to queue YouTube uploads"));
  }
  return (await response.json()) as YouTubeUploadJob[];
};

export const createTikTokUpload = async (jobId: string, clipUrl: string) => {
  const [baseUrl, ...fallbackBaseUrls] = uploadApiBases(CLIENT_API_BASE);
  return submitQueuedUpload<TikTokUploadJob>({ platform: "tiktok", jobId, clipUrl, baseUrl, fallbackBaseUrls });
};

export const retryTikTokUpload = createTikTokRetrier((...args) => fetch(...args), CLIENT_API_BASE, responseErrorMessage);

export const verifyTikTokPost = async (uploadId: string, videoUrl: string): Promise<TikTokUploadJob> => {
  const response = await fetch(`${CLIENT_API_BASE}/api/tiktok/uploads/${encodeURIComponent(uploadId)}/verify-remote`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ video_url: videoUrl }),
    signal: AbortSignal.timeout(190_000),
  });
  if (!response.ok) throw new Error(await responseErrorMessage(response, "Posting TikTok belum terverifikasi."));
  return response.json();
};

export const createTikTokUploadBatch = async (jobId: string, clipUrls: string[] = [], bestCount = 2) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/jobs/${jobId}/tiktok-uploads/batch`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ clip_urls: clipUrls, best_count: bestCount, visibility: "only_you" }),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal memasukkan batch TikTok"));
  }
  return (await response.json()) as TikTokUploadJob[];
};

export const startAutoViralCampaign = async (input: AutoViralRequest = {}) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/automation/viral-cc`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to start auto viral campaign"));
  }
  return (await response.json()) as AutoViralRun;
};

export const searchViralContentSources = async (input: ViralContentSearchRequest) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/automation/viral-cc/sources`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to search viral content sources"));
  }
  return (await response.json()) as ViralContentSource[];
};

export const getAutoViralCampaign = async (runId: string) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/automation/viral-cc/${runId}`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to load auto viral campaign"));
  }
  return (await response.json()) as AutoViralRun;
};

export const getAutoViralCampaigns = async () => {
  const response = await fetch(`${CLIENT_API_BASE}/api/automation/viral-cc`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to load auto viral history"));
  }
  return (await response.json()) as AutoViralRun[];
};

export const getAutoViralSchedule = async () => {
  return readRequest<import("../types/clip.type").AutoViralScheduleStatus>(
    `${CLIENT_API_BASE}/api/automation/viral-cc/schedule`, "Failed to load auto viral schedule", 10_000);
};

export const setAutoViralScheduleEnabled = async (enabled: boolean) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/automation/viral-cc/schedule`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal mengubah status cron"));
  }
  return (await response.json()) as import("../types/clip.type").AutoViralScheduleStatus;
};

export const createJob = async (input: CreateClipJobInput) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });

  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Failed to create job"));
  }

  return (await response.json()) as ClipJob;
};

export type StoryboardProgress = {
  stage: string;
  detail: string;
  completed?: number;
  current?: number;
  total?: number;
  preview?: StoryboardPreview;
};

export const createStoryboardPreview = async (input: {
  story_text: string;
  target_duration_seconds: number;
  story_aspect_ratio?: "9:16" | "16:9";
  procedural_story?: boolean;
  ai_enabled: boolean;
  ai_base_url: string;
  ai_model: string;
  ai_api_key?: string;
}, onProgress?: (progress: StoryboardProgress) => void) => {
  const controller = new AbortController();
  let response = await fetch(`${CLIENT_API_BASE}/api/storyboards/preview/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
    signal: controller.signal,
  });
  // A frontend rollout may precede its backend. Only fall back when the new
  // route is absent; never resubmit work after a stream has already started.
  if (response.status === 404) {
    onProgress?.({ stage: "legacy", detail: "Backend sedang menyusun naskah dan seluruh gambar. Progres per adegan memerlukan backend terbaru." });
    response = await fetch(`${CLIENT_API_BASE}/api/storyboards/preview`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
    });
    if (!response.ok) throw new Error(await responseErrorMessage(response, "Gagal membuat storyboard"));
    return (await response.json()) as StoryboardPreview;
  }
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal membuat storyboard"));
  }
  if (!response.body) throw new Error("Koneksi progres storyboard tidak tersedia.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let watchdog: ReturnType<typeof setTimeout> | undefined;
  try {
    while (true) {
      // The backend sends a heartbeat every ten seconds, even while a single
      // image is taking minutes. Detect a lost connection without a fake ETA.
      watchdog = setTimeout(() => controller.abort(), 45_000);
      const { done, value } = await reader.read();
      clearTimeout(watchdog);
      buffer += decoder.decode(value, { stream: !done });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      if (done && buffer.trim()) lines.push(buffer);
      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line) as StoryboardProgress & { type: string; preview?: StoryboardPreview };
        if (event.type === "error") throw new Error(event.detail || "Gagal membuat storyboard");
        if (event.type === "result" && event.preview) return event.preview;
        if (event.type === "progress") onProgress?.(event);
      }
      if (done) break;
    }
    throw new Error("Koneksi storyboard terputus sebelum selesai. Gambar yang sudah dibuat tetap tersimpan di server.");
  } catch (error) {
    if (controller.signal.aborted) {
      throw new Error("Koneksi progres tidak merespons selama 45 detik. Gambar di server tetap disimpan; jangan memulai ulang berulang kali.");
    }
    throw error;
  } finally {
    clearTimeout(watchdog);
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
};

export const regenerateStoryboardKeyframe = async (input: {
  storyboard_id: string;
  story_aspect_ratio?: "9:16" | "16:9";
  scene: StoryboardPreview["scenes"][number];
  art_bible: string;
  character_bible: string;
  location_bible: string;
  director_bible: string;
  property_bible: string;
}) => {
  const response = await fetch(`${CLIENT_API_BASE}/api/storyboards/keyframe`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "Gagal membuat ulang keyframe"));
  }
  return (await response.json()) as Pick<
    StoryboardPreview["scenes"][number],
    "keyframe_file" | "image_url" | "image_status" | "image_error"
  >;
};

export const getOutputUrl = (path: string) => `${API_BASE}${path}`;


export const getUploadAttention = () => readRequest<import("./studioQueue").UploadAttentionSnapshot>(
  `${CLIENT_API_BASE}/api/uploads/attention`, "Status penanganan otomatis belum dapat dimuat");

export const requestUploadAttentionCheck = async (): Promise<{ accepted: boolean; message: string }> => {
  const response = await fetch(`${CLIENT_API_BASE}/api/uploads/attention/run`, { method: "POST" });
  if (!response.ok) throw new Error("Pemeriksaan otomatis belum dapat diminta. Coba sinkronkan kembali.");
  return response.json();
};
