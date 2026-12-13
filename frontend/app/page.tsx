"use client";

import dynamic from "next/dynamic";
import { StudioOverview } from "./_components/StudioOverview";
import { CronActivity } from "./_components/CronActivity";
const ConnectionsPanel = dynamic(() => import("./_components/ConnectionsPanel").then(module => module.ConnectionsPanel), { loading: () => <div className="studioPanelLoading" role="status">Memuat panel…</div> });
const AIOfficePanel = dynamic(() => import("./_components/AIOfficePanel").then(module => module.AIOfficePanel), { loading: () => <div className="studioPanelLoading" role="status">Memuat Kantor AI…</div> });
const FacebookWorkspace = dynamic(() => import("./_components/FacebookWorkspace").then(module => module.FacebookWorkspace), { loading: () => <div className="studioPanelLoading" role="status">Memuat Facebook Studio…</div> });
import { UploadQueuePanel } from "./_components/UploadQueuePanel";
import { STUDIO_VIEWS, studioViewFromHash, type StudioView } from "../lib/workspaceNavigation";
import { ArrowRight, Clapperboard } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import {
  autoLoginYouTubeCdp,
  cancelJob,
  captureYouTubeBrowserSession,
  checkSourceHistory,
  checkTikTokSession,
  createJob,
  createStoryboardPreview,
  createTikTokUpload,
  createTikTokUploadBatch,
  createYouTubeUpload,
  createYouTubeUploadBatch,
  deleteAllJobClips,
  deleteFailedJobs,
  deleteJob,
  deleteJobClip,
  deleteSelectedJobClips,
  deleteYouTubeUpload,
  deleteJobs,
  discoverLocalLlms,
  enableYouTubeDirectProfileUpload,
  getAutoViralSchedule,
  getJob,
  getJobs,
  getTikTokConfig,
  getTikTokLogin,
  getTikTokUploads,
  getYouTubeConfig,
  getYouTubeUploads,
  importYouTubeCdpCookies,
  probeUrlSource,
  retryTikTokUpload,
  setupYouTubeOneTimeLogin,
  setAutoViralScheduleEnabled,
  startTikTokLogin,
  updateJobClipStatus,
  type ClipDeleteResult,
  type LocalLlmProvider,
  type SourceProbe,
  type StoryboardProgress,
} from "../lib/apiClient";
import {
  DEFAULT_AI_BASE_URL,
  DEFAULT_AI_ENABLED,
  DEFAULT_AI_MODEL,
  DEFAULT_REQUIRED_HASHTAGS,
  DEFAULT_CAPTION_COLOR,
  DEFAULT_CAPTION_FONT,
  DEFAULT_CAPTION_FONT_SIZE,
  DEFAULT_CAPTION_OUTLINE,
  DEFAULT_CAPTION_OUTLINE_COLOR,
  DEFAULT_CAPTION_POSITION,
  DEFAULT_CLIP_MODE,
  DEFAULT_LANGUAGE,
  DEFAULT_MAX_DURATION,
  DEFAULT_MIN_DURATION,
  DEFAULT_MODEL,
  DEFAULT_VIDEO_QUALITY,
  ACTIVE_JOB_POLL_INTERVAL_MS,
  COMPILATION_MAX_SECONDS,
  COMPILATION_MIN_SECONDS,
  COMPILATION_TARGET_SECONDS,
  JOB_POLL_INTERVAL_MS,
  MAX_SHORT_DURATION,
  MAX_REQUESTED_CLIPS,
  RECENT_LOG_LIMIT,
} from "../lib/constants";
import { isActiveJob } from "../lib/utils";
import { createPollingTask } from "../lib/pollTask";
import { tiktokUploadForClip } from "../lib/tiktokRetry";
import type {
  BackgroundMode,
  AutoViralScheduleStatus,
  CamCorner,
  CaptionFont,
  CaptionPosition,
  ClipMode,
  ClipFile,
  ClipJob,
  CropMode,
  SourceMode,
  SourceHistoryCheck,
  StoryboardPreview,
  TikTokConfig,
  TikTokUploadJob,
  VideoQuality,
  VisualMode,
  YouTubeConfig,
  YouTubeUploadJob,
} from "../types/clip.type";
const ControlPanel = dynamic(() => import("./_components/ControlPanel").then(module => module.ControlPanel), { loading: () => <div className="studioPanelLoading" role="status">Memuat panel…</div> });
import { BrowserTaskIndicator } from "./_components/BrowserTaskIndicator";
import { DeleteAllToast } from "./_components/DeleteAllToast";
const HistorySection = dynamic(() => import("./_components/HistorySection").then(module => module.HistorySection), { loading: () => <div className="studioPanelLoading" role="status">Memuat panel…</div> });
import { OutputWorkspace } from "./_components/OutputWorkspace";
import { QuickStartCard } from "./_components/QuickStartCard";
const ResultsSection = dynamic(() => import("./_components/ResultsSection").then(module => module.ResultsSection), { loading: () => <div className="studioPanelLoading" role="status">Memuat panel…</div> });
import { StatusPanel } from "./_components/StatusPanel";
import { Topbar } from "./_components/Topbar";
const ViralAnalysisResults = dynamic(() => import("./_components/ViralAnalysisResults").then(module => module.ViralAnalysisResults), { loading: () => <div className="studioPanelLoading" role="status">Memuat panel…</div> });
import {articleText, articleFilmText, hypitStoryBody, isArticleFilmPrompt, isArticlePresenterPrompt, isHypitAutoPrompt, isHypitQuickPrompt, isHorrorCinemaPrompt, isProceduralStoryPreview, prepareStoryInput, promptDurationSeconds, type StoryInputFormat} from "../lib/storyInput";

const isProcessJob = (item: ClipJob | null) =>
  item?.status === "queued" || item?.status === "running" || item?.status === "failed" || item?.status === "cancelled";
const sharesWorkerLane = (jobMode: ClipMode, requestedMode: ClipMode) =>
  (jobMode === "long_animate") === (requestedMode === "long_animate");
const CLEANUP_SUCCESS_DISPLAY_MS = 6_000;
const TAB_JOB_STORAGE_KEY = "fendy-clipper.activeJobId.v1";
const compactStoryboardField = (value: string, maximum: number) => value
  .replace(/^\s*#{1,6}\s*ADEGAN\b.*$/gim, "")
  .replace(/^\s*(?:VISUAL|NARASI|ARAHAN SUTRADARA|PROPERTI ADEGAN|TEKS LAYAR)\s*:/gim, "")
  .replace(/\s+/g, " ")
  .trim()
  .slice(0, maximum);

const compactDialogueTurns = (scene: StoryboardPreview["scenes"][number]) => scene.dialogue_turns
  .map((turn) => ({
    speaker: compactStoryboardField(turn.speaker, 48),
    gender: turn.gender,
    text: compactStoryboardField(turn.text, 900),
    ...(turn.register ? { register: turn.register } : {}),
    ...(turn.delivery ? { delivery: turn.delivery } : {}),
    ...(turn.shot ? { shot: turn.shot } : {}),
    ...(typeof turn.pause_ms === "number" ? { pause_ms: turn.pause_ms } : {}),
    ...(turn.spoken_text?.trim() ? { spoken_text: compactStoryboardField(turn.spoken_text, 900) } : {}),
  }))
  .filter((turn) => turn.speaker && turn.text)
  .slice(0, 24);

const serializeStoryboard = (storyboard: StoryboardPreview) => {
  const procedural = isProceduralStoryPreview(storyboard.animation_mode);
  const blocks = [
    ...(storyboard.animation_mode === "local_procedural_2d_article" ? ["/film-artikel"] : []),
    ...(["local_procedural_2d_horror", "local_wan_vace_horror_3d"].includes(storyboard.animation_mode) ? ["PROFIL PRODUKSI: horor_sinematik_lokal_v1"] : []),
    `JUDUL: ${compactStoryboardField(storyboard.title, 100)}`,
    `GAYA VISUAL: ${compactStoryboardField(storyboard.art_bible, 600)}`,
    `KARAKTER KONSISTEN: ${compactStoryboardField(storyboard.character_bible, 900)}`,
    `LOKASI KONSISTEN: ${compactStoryboardField(storyboard.location_bible, 700)}`,
    `SUTRADARA: ${compactStoryboardField(storyboard.director_bible, 900)}`,
    `PROPERTI KONSISTEN: ${compactStoryboardField(storyboard.property_bible, 1000)}`,
  ];
  storyboard.scenes.forEach((scene, position) => {
    const camera = compactStoryboardField(scene.camera_motion, 80);
    const direction = compactStoryboardField(scene.director_direction, 900);
    const filmDirection = `move=${camera || "push_in"}; ${direction.replace(/(^|;)\s*move\s*=[^;]*;?/gi, "$1").trim()}`;
    blocks.push([
      `### ADEGAN ${position + 1} — ${compactStoryboardField(scene.title, 64) || `Bagian ${position + 1}`}`,
      `VISUAL: ${compactStoryboardField(scene.visual_prompt, 900)}`,
      `ARAHAN SUTRADARA: ${procedural ? filmDirection : [camera ? `Gerak kamera ${camera}.` : "", direction].filter(Boolean).join(" ")}`,
      `PROPERTI ADEGAN: ${compactStoryboardField(scene.property_direction, 1100)}`,
      `NARASI: ${compactStoryboardField(scene.narration, 5000)}`,
      `DIALOG JSON: ${JSON.stringify(compactDialogueTurns(scene))}`,
      ...(procedural ? [] : [`KEYFRAME: ${scene.keyframe_file}`]),
      `TEKS LAYAR: ${compactStoryboardField(scene.on_screen_text, 64)}`,
    ].join("\n"));
  });
  return blocks.join("\n\n").trim();
};

export default function HomePage() {
  const [url, setUrl] = useState("");
  const [storyText, setStoryText] = useState("");
  const [storyFormat, setStoryFormat] = useState<StoryInputFormat>("story");
  const [storyAspectRatio, setStoryAspectRatio] = useState<"9:16" | "16:9">("9:16");
  const [storyFps, setStoryFps] = useState<30 | 60>(30);
  const [storyboardPreview, setStoryboardPreview] = useState<StoryboardPreview | null>(null);
  const [isGeneratingStoryboard, setIsGeneratingStoryboard] = useState(false);
  const [storyboardProgress, setStoryboardProgress] = useState<StoryboardProgress | null>(null);
  const [storyboardError, setStoryboardError] = useState("");
  const [sourceMode, setSourceMode] = useState<SourceMode>("url");
  const uploadToken = "";
  const [minDuration, setMinDuration] = useState(DEFAULT_MIN_DURATION);
  const [maxDuration, setMaxDuration] = useState(DEFAULT_MAX_DURATION);
  const [targetClips, setTargetClips] = useState(0);
  const [videoDuration, setVideoDuration] = useState<number | null>(null);
  const [sourceProbe, setSourceProbe] = useState<SourceProbe | null>(null);
  const [sourceHistory, setSourceHistory] = useState<SourceHistoryCheck | null>(null);
  const [isCheckingSourceHistory, setIsCheckingSourceHistory] = useState(false);
  const [allowReprocessSource, setAllowReprocessSource] = useState(false);
  const [videoQuality, setVideoQuality] = useState<VideoQuality>(DEFAULT_VIDEO_QUALITY);
  const [visualMode, setVisualMode] = useState<VisualMode>("auto_fyp");
  const [backgroundMode, setBackgroundMode] = useState<BackgroundMode>("keep");
  const [clipMode, setClipMode] = useState<ClipMode>(DEFAULT_CLIP_MODE);
  const [compilationTargetSeconds, setCompilationTargetSeconds] = useState(COMPILATION_TARGET_SECONDS);
  const [cropMode, setCropMode] = useState<CropMode>("person");
  const camCorner: CamCorner = "auto";
  const [burnSubtitles, setBurnSubtitles] = useState(true);
  const [slowMotionNoVoice, setSlowMotionNoVoice] = useState(false);
  const [captionFontSize, setCaptionFontSize] = useState(DEFAULT_CAPTION_FONT_SIZE);
  const [captionPosition, setCaptionPosition] = useState<CaptionPosition>(DEFAULT_CAPTION_POSITION);
  const [captionColor, setCaptionColor] = useState(DEFAULT_CAPTION_COLOR);
  const [captionFont, setCaptionFont] = useState<CaptionFont>(DEFAULT_CAPTION_FONT);
  const [captionOutline, setCaptionOutline] = useState(DEFAULT_CAPTION_OUTLINE);
  const [captionOutlineColor, setCaptionOutlineColor] = useState(DEFAULT_CAPTION_OUTLINE_COLOR);
  const [aiEnabled, setAiEnabled] = useState(DEFAULT_AI_ENABLED);
  const [aiBaseUrl, setAiBaseUrl] = useState(DEFAULT_AI_BASE_URL);
  const [aiModel, setAiModel] = useState(DEFAULT_AI_MODEL);
  const aiApiKey = "";
  const requiredHashtags = DEFAULT_REQUIRED_HASHTAGS;
  const requireCreativeCommons = true;
  const [confirmSourceRights, setConfirmSourceRights] = useState(false);
  const [autoUploadYoutube, setAutoUploadYoutube] = useState(false);
  const [localLlmProviders, setLocalLlmProviders] = useState<LocalLlmProvider[]>([]);
  const [isDiscoveringLlms, setIsDiscoveringLlms] = useState(false);
  const [hasAutoDiscoveredLlms, setHasAutoDiscoveredLlms] = useState(false);
  const [activeJob, setActiveJob] = useState<ClipJob | null>(null);
  const [job, setJob] = useState<ClipJob | null>(null);
  const [jobs, setJobs] = useState<ClipJob[]>([]);
  const [hasOpenedCreate, setHasOpenedCreate] = useState(false);
  const [dataReady, setDataReady] = useState({ jobs: false, youtube: false, tiktok: false });
  const [jobsRefreshFailed, setJobsRefreshFailed] = useState(false);
  const [overviewReady, setOverviewReady] = useState(false);
  const [dataError, setDataError] = useState("");
  const [studioView, setStudioView] = useState<StudioView>("overview");
  useEffect(() => {
    const syncView = () => {
      setStudioView(studioViewFromHash(window.location.hash));
      window.scrollTo({ top: 0, behavior: "instant" });
    };
    const openResults = () => {
      window.history.replaceState(null, "", "#results");
      syncView();
    };
    syncView();
    window.addEventListener("hashchange", syncView);
    window.addEventListener("popstate", syncView);
    window.addEventListener("clipforge:open-results", openResults);
    return () => {
      window.removeEventListener("hashchange", syncView);
      window.removeEventListener("popstate", syncView);
      window.removeEventListener("clipforge:open-results", openResults);
    };
  }, []);
  useEffect(() => { if (studioView === "create") setHasOpenedCreate(true); }, [studioView]);
  const [youtubeConfig, setYoutubeConfig] = useState<YouTubeConfig | null>(null);
  const [youtubeUploads, setYoutubeUploads] = useState<YouTubeUploadJob[]>([]);
  const [tiktokConfig, setTiktokConfig] = useState<TikTokConfig | null>(null);
  const [tiktokUploads, setTiktokUploads] = useState<TikTokUploadJob[]>([]);
  const [cronSchedule, setCronSchedule] = useState<AutoViralScheduleStatus | null>(null);
  const [cronReceivedAt, setCronReceivedAt] = useState<number | null>(null);
  const [cronRefreshFailed, setCronRefreshFailed] = useState(false);
  const [isTogglingCron, setIsTogglingCron] = useState(false);
  const [isYouTubeLoginActive, setIsYouTubeLoginActive] = useState(false);
  const [isTikTokLoginActive, setIsTikTokLoginActive] = useState(false);
  const [selectedHistoryJobIds, setSelectedHistoryJobIds] = useState<string[]>([]);
  const [selectedClipUrls, setSelectedClipUrls] = useState<string[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRefreshingData, setIsRefreshingData] = useState(false);
  const [error, setError] = useState("");
  const restoredTabJob = useRef(false);
  const trackedJobId = useRef<string | undefined>(undefined);
  const cleanupConfirmationTimer = useRef<number | null>(null);
  const reportedFailureIds = useRef(new Set<string>());
  const tiktokSessionCheckInFlight = useRef(false);
  const tiktokLoginStartInFlight = useRef(false);

  const activeJobId = activeJob?.id;
  useEffect(() => { trackedJobId.current = activeJobId; }, [activeJobId]);
  const isTrackedJobBusy = isActiveJob(activeJob);
  const selectedLaneActiveJob = useMemo(() => {
    const candidates = [
      ...(activeJob && isActiveJob(activeJob) ? [activeJob] : []),
      ...jobs.filter(isActiveJob),
    ].filter((item) => sharesWorkerLane(item.request.clip_mode, clipMode));
    return candidates
      .filter((item, index, items) => items.findIndex((candidate) => candidate.id === item.id) === index)
      .sort((left, right) => right.updated_at.localeCompare(left.updated_at))[0] ?? null;
  }, [activeJob, clipMode, jobs]);
  // The backend has separate capacity lanes for source clipping and text-to-video.
  // Only lock the composer when the lane currently selected by the user is busy.
  const isBusy = Boolean(selectedLaneActiveJob);
  const hasActiveHistoryJobs = jobs.some(isActiveJob);
  const latestActiveHistoryJob = useMemo(
    () => {
      const active = jobs.filter(isActiveJob);
      if (activeJob && isActiveJob(activeJob)) {
        const snapshot = jobs.find(item => item.id === activeJob.id);
        if (!snapshot) active.push(activeJob);
        else if (activeJob.updated_at > snapshot.updated_at) {
          const index = active.indexOf(snapshot);
          if (index !== -1) active[index] = activeJob;
        }
      }
      const recent = active.sort((left, right) => right.updated_at.localeCompare(left.updated_at));
      return recent.find(item => item.status === "running") ?? recent[0] ?? null;
    }, [activeJob, jobs],
  );
  const activityJob = latestActiveHistoryJob ?? job;
  const resultJobs = useMemo(() => jobs.filter(item => item.clips.length > 0)
    .sort((left, right) => (right.finished_at || right.updated_at).localeCompare(left.finished_at || left.updated_at)), [jobs]);
  const latestLogs = useMemo(() => activityJob?.logs.slice(-RECENT_LOG_LIMIT) ?? [], [activityJob]);
  const hasActiveYouTubeUpload = youtubeUploads.some(
    (upload) =>
      upload.status === "queued"
      || upload.status === "running"
      || Boolean(upload.clip_delete_after && !upload.clip_deleted_at),
  );
  const hasActiveTikTokUpload = tiktokUploads.some(
    (upload) => upload.status === "queued" || upload.status === "running",
  );

  // min_duration * target_clips must fit within 80% of the video length.
  const maxClips = useMemo(() => {
    if (!videoDuration || minDuration <= 0) return MAX_REQUESTED_CLIPS;
    return Math.min(MAX_REQUESTED_CLIPS, Math.max(1, Math.floor((videoDuration * 0.8) / minDuration)));
  }, [videoDuration, minDuration]);

  useEffect(() => {
    if (targetClips > maxClips) {
      setTargetClips(maxClips);
    }
  }, [maxClips, targetClips]);

  const handleClipModeChange = useCallback((value: ClipMode) => {
    const nextMode: ClipMode = value === "highlight_5m" || value === "long_animate" ? value : "short";
    setClipMode(nextMode);
    setTargetClips(0);
    setVisualMode("auto_fyp");
    setBackgroundMode("keep");
    setBurnSubtitles(true);
    setAiEnabled(true);
    setConfirmSourceRights(false);
    setStoryboardPreview(null);
    setStoryboardError("");
    if (nextMode === "highlight_5m" || nextMode === "long_animate") {
      setMinDuration(30);
      setMaxDuration(90);
      setCompilationTargetSeconds(COMPILATION_TARGET_SECONDS);
      setVideoQuality("high");
    } else {
      setMinDuration(DEFAULT_MIN_DURATION);
      setMaxDuration(DEFAULT_MAX_DURATION);
      setVideoQuality(DEFAULT_VIDEO_QUALITY);
    }
  }, []);

  const handleStoryTextChange = useCallback((value: string) => {
    setStoryText(value);
    setStoryboardPreview(null);
    setStoryboardError("");
    setError("");
  }, []);

  const handleCompilationTargetSecondsChange = useCallback((value: number) => {
    setCompilationTargetSeconds(value);
  }, []);

  const handleUrlChange = useCallback((value: string) => {
    setSourceMode("url");
    setUrl(value);
    setSourceHistory(null);
    setSourceProbe(null);
    setIsCheckingSourceHistory(Boolean(value.trim()));
    setAllowReprocessSource(false);
    setConfirmSourceRights(false);
  }, []);

  useEffect(() => {
    if (sourceMode !== "url" || clipMode === "long_animate") {
      setSourceProbe(null);
      setSourceHistory(null);
      setIsCheckingSourceHistory(false);
      setAllowReprocessSource(false);
      return;
    }
    const trimmed = url.trim();
    if (!trimmed) {
      setVideoDuration(null);
      setSourceProbe(null);
      setSourceHistory(null);
      setIsCheckingSourceHistory(false);
      setAllowReprocessSource(false);
      return;
    }
    let cancelled = false;
    setIsCheckingSourceHistory(true);
    const timer = window.setTimeout(() => {
      Promise.all([
        checkSourceHistory(trimmed).catch(() => null),
        probeUrlSource(trimmed).catch(() => null),
      ]).then(([history, probe]) => {
        if (cancelled) return;
        setSourceHistory(history);
        setSourceProbe(probe);
        setVideoDuration(probe?.duration ?? null);
      }).finally(() => {
        if (!cancelled) setIsCheckingSourceHistory(false);
      });
    }, 700);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [url, sourceMode, clipMode]);

  const loadJobs = useCallback(async () => {
    const nextJobs = await getJobs().catch((error: unknown) => {
      setJobsRefreshFailed(true);
      throw error;
    });
    const failedJobs = nextJobs.filter(
      (item) => item.status === "failed" || item.status === "cancelled",
    );
    const unreportedFailures = failedJobs.filter(
      (item) => !reportedFailureIds.current.has(item.id),
    );
    // Historical failures remain on their cards. A background job must not
    // replace the current job's error or re-toast on every page visit.
    const currentFailure = unreportedFailures.find((item) => item.id === trackedJobId.current);
    if (currentFailure) {
      const message = currentFailure.status === "cancelled" ? "Proses dibatalkan." : "Sumber belum menghasilkan klip layak. Detail tersedia di Riwayat.";
      toast.error(message, { id: `job-failure-${currentFailure.id}` });
    }
    unreportedFailures.forEach((item) => reportedFailureIds.current.add(item.id));
    setJobs(nextJobs);
    setJobsRefreshFailed(false);
    setDataReady(current => ({ ...current, jobs: true }));
    return nextJobs;
  }, []);

  const loadYouTubeUploads = useCallback(async () => {
    const [, uploads] = await Promise.all([
      getYouTubeConfig().then(config => { setYoutubeConfig(config); }),
      getYouTubeUploads().then(uploads => {
        setYoutubeUploads(uploads);
        setDataReady(current => ({ ...current, youtube: true }));
        return uploads;
      }),
    ]);
    return uploads;
  }, []);

  const loadTikTokUploads = useCallback(async () => {
    const [, uploads] = await Promise.all([
      getTikTokConfig().then(config => { setTiktokConfig(config); }),
      getTikTokUploads().then(uploads => {
        setTiktokUploads(uploads);
        setDataReady(current => ({ ...current, tiktok: true }));
        return uploads;
      }),
    ]);
    return uploads;
  }, []);

  const loadCronSchedule = useCallback(async () => {
    try {
      const schedule = await getAutoViralSchedule();
      setCronSchedule(schedule);
      setCronReceivedAt(Date.now());
      setCronRefreshFailed(false);
      return schedule;
    } catch (error) {
      setCronRefreshFailed(true);
      throw error;
    }
  }, []);

  const handleSyncData = useCallback(async () => {
    if (isRefreshingData) return;
    setIsRefreshingData(true);
    try {
      await Promise.all([loadJobs(), loadYouTubeUploads(), loadTikTokUploads(), loadCronSchedule()]);
      setDataError(""); setOverviewReady(true);
      if (activeJobId) {
        const nextJob = await getJob(activeJobId).catch(() => null);
        if (nextJob) {
          setActiveJob(nextJob);
          setJob((current) => (current?.id === nextJob.id || current === null ? nextJob : current));
        }
      }
      toast.success("Data job, riwayat, dan klip sudah disinkronkan");
    } catch (syncError) {
      setDataError("Sebagian status belum dapat diperbarui.");
      toast.error(syncError instanceof Error ? syncError.message : "Gagal sinkronisasi data");
    } finally {
      setIsRefreshingData(false);
    }
  }, [activeJobId, isRefreshingData, loadCronSchedule, loadJobs, loadTikTokUploads, loadYouTubeUploads]);

  useEffect(() => {
    let current = true;
    const loadInitialState = async () => {
      const productionResults = await Promise.allSettled([loadJobs(), loadCronSchedule()]);
      if (!current) return;
      const uploadResults = await Promise.allSettled([loadYouTubeUploads(), loadTikTokUploads()]);
      if (!current) return;
      setOverviewReady(true);
      const failed = [...productionResults, ...uploadResults].some(result => result.status === "rejected");
      setDataError(failed ? "Sebagian status belum dapat dimuat." : "");
    };
    void loadInitialState();
    return () => { current = false; };
  }, [loadCronSchedule, loadJobs, loadTikTokUploads, loadYouTubeUploads]);

  useEffect(() => {
    let refreshing = false;
    let cancelled = false;
    if (studioView === "facebook") return;
    const refreshServerState = async () => {
      if (refreshing || document.hidden) return;
      refreshing = true;
      try {
        const [jobResult, uploadResult, tiktokResult, cronResult] = await Promise.allSettled([
          loadJobs(), loadYouTubeUploads(), loadTikTokUploads(), loadCronSchedule(),
        ]);
        if (cancelled) return;
        setDataError([jobResult, uploadResult, tiktokResult, cronResult].some(result => result.status === "rejected") ? "Sebagian status belum dapat diperbarui." : "");
        if (jobResult.status !== "fulfilled") return;
        const nextJobs = jobResult.value;
        const nextUploads = uploadResult.status === "fulfilled" ? uploadResult.value : [];
        setJob((current) => {
          if (!current || isActiveJob(current)) return current;
          const next = nextJobs.find((item) => item.id === current.id);
          if (next) return next;
          const recentCleanup = nextUploads.some((upload) => (
            upload.source_job_id === current.id && upload.clip_deleted_at
            && Date.now() - Date.parse(upload.clip_deleted_at) < CLEANUP_SUCCESS_DISPLAY_MS
          ));
          return recentCleanup ? current : null;
        });
      } finally {
        refreshing = false;
      }
    };
    // Cron and other tabs can enqueue/finish work while this tab looks idle.
    // Keep discovering those changes instead of polling only known active rows.
    const interval = window.setInterval(refreshServerState, 15_000);
    window.addEventListener("focus", refreshServerState);
    document.addEventListener("visibilitychange", refreshServerState);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
      window.removeEventListener("focus", refreshServerState);
      document.removeEventListener("visibilitychange", refreshServerState);
    };
  }, [studioView, loadCronSchedule, loadJobs, loadTikTokUploads, loadYouTubeUploads]);

  useEffect(() => {
    if (studioView === "facebook" || !hasActiveHistoryJobs) return;
    const poll = createPollingTask(async () => { await loadJobs(); }, () => !document.hidden);
    const interval = window.setInterval(poll.run, 4_000);
    return () => {
      poll.stop();
      window.clearInterval(interval);
    };
  }, [studioView, hasActiveHistoryJobs, loadJobs]);

  useEffect(() => {
    if (studioView === "facebook" || !hasActiveTikTokUpload) return;
    const poll = createPollingTask(async () => { await loadTikTokUploads(); }, () => !document.hidden);
    const interval = window.setInterval(poll.run, 1500);
    return () => { poll.stop(); window.clearInterval(interval); };
  }, [studioView, hasActiveTikTokUpload, loadTikTokUploads]);

  useEffect(() => {
    if (!isTikTokLoginActive) return;
    let cancelled = false;
    let requestInFlight = false;
    let finished = false;
    const interval = window.setInterval(async () => {
      if (requestInFlight || finished) return;
      requestInFlight = true;
      const status = await getTikTokLogin().catch(() => null);
      requestInFlight = false;
      if (cancelled || !status) return;
      setIsTikTokLoginActive(status.active);
      if (!status.active) {
        finished = true;
        window.clearInterval(interval);
        loadTikTokUploads().catch(() => undefined);
        if (status.error) toast.error(status.error, { id: "tiktok-session" });
        else toast.success("Login TikTok tersimpan dan siap dipakai.", { id: "tiktok-session" });
      }
    }, 1500);
    return () => { cancelled = true; window.clearInterval(interval); };
  }, [isTikTokLoginActive, loadTikTokUploads]);

  useEffect(() => {
    if (restoredTabJob.current) return;
    restoredTabJob.current = true;
    const storedJobId = window.sessionStorage.getItem(TAB_JOB_STORAGE_KEY);
    if (!storedJobId) return;

    getJob(storedJobId)
      .then((restoredJob) => {
        if (!(["short", "highlight_5m", "long_animate"] as ClipMode[]).includes(restoredJob.request.clip_mode)) {
          window.sessionStorage.removeItem(TAB_JOB_STORAGE_KEY);
          return;
        }
        setActiveJob(restoredJob);
        setJob(restoredJob);
        setClipMode(restoredJob.request.clip_mode);
        setCropMode(restoredJob.request.crop_mode);
        setMinDuration(restoredJob.request.min_duration);
        setMaxDuration(restoredJob.request.max_duration);
        setCompilationTargetSeconds(restoredJob.request.compilation_target_seconds);
        setStoryAspectRatio(restoredJob.request.story_aspect_ratio || "9:16");
        setStoryFps(restoredJob.request.story_fps ?? 30);
        setVideoQuality(restoredJob.request.video_quality);
        setSlowMotionNoVoice(Boolean(restoredJob.request.slow_motion_no_voice));
        setStoryText(isArticlePresenterPrompt(restoredJob.request.script_text || "") ? articleText(restoredJob.request.script_text) : isArticleFilmPrompt(restoredJob.request.script_text || "") ? articleFilmText(restoredJob.request.script_text) : restoredJob.request.script_text || "");
        setStoryFormat(isHorrorCinemaPrompt(restoredJob.request.script_text || "") ? "horror" : isArticlePresenterPrompt(restoredJob.request.script_text || "") ? "article" : isArticleFilmPrompt(restoredJob.request.script_text || "") ? "article_story" : "story");
        if (restoredJob.request.clip_mode === "long_animate") {
          setConfirmSourceRights(Boolean(restoredJob.request.confirm_long_animate_rights));
        }
        if (restoredJob.request.url) {
          setSourceMode("url");
          setUrl(restoredJob.request.url);
          setConfirmSourceRights(Boolean(restoredJob.request.confirm_source_rights));
        }
      })
      .catch(() => {
        window.sessionStorage.removeItem(TAB_JOB_STORAGE_KEY);
      });
  }, []);

  useEffect(() => {
    if (!activeJobId) return;
    window.sessionStorage.setItem(TAB_JOB_STORAGE_KEY, activeJobId);
  }, [activeJobId]);

  useEffect(() => {
    if (activeJob || !jobs.length) return;
    const resumableJob = [...jobs]
      .filter(isActiveJob)
      .sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0];
    if (!resumableJob) return;
    setActiveJob(resumableJob);
    setJob((current) => current ?? resumableJob);
    window.sessionStorage.setItem(TAB_JOB_STORAGE_KEY, resumableJob.id);
  }, [activeJob, jobs]);

  useEffect(() => {
    if (studioView === "facebook" || !hasActiveYouTubeUpload) return;
    const poll = createPollingTask(async (isCurrent) => {
      const result = await Promise.all([loadYouTubeUploads(), loadJobs()]).catch(() => null);
      if (!result || !isCurrent()) return;
      const [nextUploads, nextJobs] = result;
      const selectedJobId = job?.id;
      if (!selectedJobId) return;
      const nextJob = nextJobs.find((item) => item.id === selectedJobId) ?? null;
      const now = Date.now();
      const recentCleanup = nextUploads
        .filter((upload) => upload.source_job_id === selectedJobId && upload.clip_deleted_at)
        .map((upload) => ({
          upload,
          deletedAt: Date.parse(upload.clip_deleted_at || ""),
        }))
        .filter(({ deletedAt }) => !Number.isNaN(deletedAt) && now - deletedAt < CLEANUP_SUCCESS_DISPLAY_MS)
        .sort((left, right) => right.deletedAt - left.deletedAt)[0];
      const removedClipIsAwaitingConfirmation = Boolean(
        recentCleanup
        && job.clips.some((clip) => clip.url === recentCleanup.upload.clip_url)
        && !nextJob?.clips.some((clip) => clip.url === recentCleanup.upload.clip_url),
      );

      if (removedClipIsAwaitingConfirmation && recentCleanup) {
        if (cleanupConfirmationTimer.current !== null) {
          window.clearTimeout(cleanupConfirmationTimer.current);
        }
        cleanupConfirmationTimer.current = window.setTimeout(async () => {
          const refreshedJobs = await loadJobs().catch(() => null);
          if (!refreshedJobs) return;
          setJob((current) => (
            current?.id === selectedJobId
              ? refreshedJobs.find((item) => item.id === selectedJobId) ?? null
              : current
          ));
          cleanupConfirmationTimer.current = null;
        }, Math.max(250, recentCleanup.deletedAt + CLEANUP_SUCCESS_DISPLAY_MS - now));
        return;
      }
      setJob((current) => (current?.id === selectedJobId ? nextJob : current));
    }, () => !document.hidden);
    const interval = window.setInterval(poll.run, JOB_POLL_INTERVAL_MS);
    return () => { poll.stop(); window.clearInterval(interval); };
  }, [studioView, hasActiveYouTubeUpload, job?.id, loadJobs, loadYouTubeUploads]);

  useEffect(() => () => {
    if (cleanupConfirmationTimer.current !== null) {
      window.clearTimeout(cleanupConfirmationTimer.current);
    }
  }, []);

  useEffect(() => {
    setSelectedHistoryJobIds((current) =>
      current.filter((id) =>
        jobs.some((item) => item.id === id && item.status !== "queued" && item.status !== "running"),
      ),
    );
  }, [jobs]);

  useEffect(() => {
    setSelectedClipUrls((current) => current.filter((url) => job?.clips.some((clip) => clip.url === url)));
  }, [job]);

  useEffect(() => {
    if (studioView === "facebook" || !activeJobId || !isTrackedJobBusy) return;

    const poll = createPollingTask(async (isCurrent) => {
      const nextJob = await getJob(activeJobId);
      if (!isCurrent()) return;
      setActiveJob(nextJob);

      if (nextJob.status === "completed" || nextJob.status === "failed" || nextJob.status === "cancelled") {
        setJob((current) => (current?.id === nextJob.id || current === null ? nextJob : current));
        loadJobs().catch(() => undefined);
      }
    }, () => !document.hidden);
    const interval = window.setInterval(poll.run, ACTIVE_JOB_POLL_INTERVAL_MS);

    return () => { poll.stop(); window.clearInterval(interval); };
  }, [studioView, activeJobId, isTrackedJobBusy, loadJobs]);

  useEffect(() => {
    if (!activeJobId || !isTrackedJobBusy) return;

    const message = "Proses masih berjalan. Hindari refresh jika tidak perlu; jika dilanjutkan, backend tetap bekerja dan tab ini akan menyambung kembali ke task yang sama.";
    const warnBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = message;
      return message;
    };

    window.addEventListener("beforeunload", warnBeforeUnload);
    return () => {
      window.removeEventListener("beforeunload", warnBeforeUnload);
    };
  }, [activeJobId, isTrackedJobBusy]);

  const handleDiscoverLocalLlms = useCallback(async (silent = false) => {
    setIsDiscoveringLlms(true);
    try {
      const providers = await discoverLocalLlms();
      setLocalLlmProviders(providers);
      if (!providers.length) {
        if (!silent) {
          toast.error("Belum menemukan LLM lokal. Pastikan Ollama/LM Studio/Jan sedang berjalan.");
        }
        return;
      }

      const selected =
        providers.find(
          (provider) =>
            provider.base_url.includes(":11434") && provider.models.includes(DEFAULT_AI_MODEL),
        ) ??
        providers.find((provider) => provider.base_url.includes(":11434")) ??
        providers[0];
      setAiBaseUrl(selected.base_url);
      if (selected.models.length) {
        setAiModel(
          selected.models.includes(DEFAULT_AI_MODEL) ? DEFAULT_AI_MODEL : selected.models[0],
        );
      }
      if (!silent) {
        toast.success(`${providers.length} provider LLM lokal ditemukan`);
      }
    } catch (discoverError) {
      if (!silent) {
        toast.error(discoverError instanceof Error ? discoverError.message : "Gagal mencari LLM lokal");
      }
    } finally {
      setIsDiscoveringLlms(false);
    }
  }, []);

  useEffect(() => {
    if (!aiEnabled || hasAutoDiscoveredLlms || localLlmProviders.length || isDiscoveringLlms) return;
    setHasAutoDiscoveredLlms(true);
    handleDiscoverLocalLlms(true).catch(() => undefined);
  }, [
    aiEnabled,
    handleDiscoverLocalLlms,
    hasAutoDiscoveredLlms,
    isDiscoveringLlms,
    localLlmProviders.length,
  ]);

  const handleAiEnabledChange = useCallback(
    (value: boolean) => {
      setAiEnabled(value);
      if (value && !localLlmProviders.length && !isDiscoveringLlms) {
        handleDiscoverLocalLlms().catch(() => undefined);
      }
    },
    [handleDiscoverLocalLlms, isDiscoveringLlms, localLlmProviders.length],
  );

  const handleTargetClipsChange = useCallback(
    (value: number) => {
      setTargetClips(Math.max(0, Math.min(MAX_REQUESTED_CLIPS, maxClips, value)));
    },
    [maxClips],
  );

  const handleGenerateStoryboard = useCallback(async () => {
    const source = hypitStoryBody(prepareStoryInput(storyText, storyFormat)).trim();
    if (source.length < 6 || source.split(/\s+/).filter(Boolean).length < 2) {
      setStoryboardError("Masukkan minimal judul dua kata. Deskripsi yang lebih lengkap membuat adegan lebih spesifik.");
      return;
    }
    if (!aiEnabled || !aiBaseUrl.trim() || !aiModel.trim()) {
      setStoryboardError("Storyboard membutuhkan AI aktif, base URL, dan model yang valid.");
      return;
    }
    setStoryboardError("");
    setIsGeneratingStoryboard(true);
    setStoryboardPreview(null);
    setStoryboardProgress({ stage: "connecting", detail: "Menghubungkan ke generator storyboard…" });
    try {
      const targetSeconds = isHorrorCinemaPrompt(source) ? 600 : promptDurationSeconds(source, compilationTargetSeconds);
      const preview = await toast.promise(
        createStoryboardPreview({
          story_text: source,
          target_duration_seconds: targetSeconds,
          story_aspect_ratio: isHorrorCinemaPrompt(source) ? "16:9" : storyAspectRatio,
          ai_enabled: aiEnabled,
          ai_base_url: aiBaseUrl.trim(),
          ai_model: aiModel.trim(),
          ai_api_key: aiApiKey.trim(),
        }, (progress) => {
          setStoryboardProgress(progress);
          if (progress.preview) setStoryboardPreview(progress.preview);
        }),
        {
          loading: "Menyusun naskah dan giliran dialog…",
          success: "Naskah siap direvisi.",
          error: "Gagal membuat storyboard",
        },
      );
      setCompilationTargetSeconds(targetSeconds);
      setStoryboardPreview(preview);
    } catch (previewError) {
      setStoryboardError(previewError instanceof Error ? previewError.message : "Gagal membuat storyboard.");
    } finally {
      setIsGeneratingStoryboard(false);
    }
  }, [aiApiKey, aiBaseUrl, aiEnabled, aiModel, compilationTargetSeconds, storyText, storyFormat, storyAspectRatio]);

  const handleStartJob = useCallback(async (storyOverride?: string) => {
    const requestedMode: ClipMode = clipMode;
    const isStoryMode = requestedMode === "long_animate";
    const requestedSourceMode = sourceMode;
    const trimmedUrl = url.trim();
    const trimmedStory = prepareStoryInput(storyOverride ?? storyText, storyFormat);
    const isPresenter = isStoryMode && isArticlePresenterPrompt(trimmedStory);
    const isHypitQuick = isStoryMode && isHypitQuickPrompt(trimmedStory);
    const isHypitAuto = isStoryMode && isHypitAutoPrompt(trimmedStory);
    const effectiveStory = isStoryMode && !isHypitQuick
      ? hypitStoryBody(trimmedStory)
      : trimmedStory;
    const isDirectedStoryboard = isStoryMode && /^###\s*ADEGAN\b/im.test(effectiveStory);
    const effectiveMaxDuration = requestedMode === "short" ? Math.min(MAX_SHORT_DURATION, maxDuration) : maxDuration;
    setError("");

    const existingActiveJob = [
      ...(activeJob && isActiveJob(activeJob) ? [activeJob] : []),
      ...jobs.filter(isActiveJob),
    ]
      .filter((item) => sharesWorkerLane(item.request.clip_mode, requestedMode))
      .sort((left, right) => right.updated_at.localeCompare(left.updated_at))[0] ?? null;
    if (existingActiveJob) {
      setActiveJob(existingActiveJob);
      setJob(existingActiveJob);
      window.sessionStorage.setItem(TAB_JOB_STORAGE_KEY, existingActiveJob.id);
      setError(
        requestedMode === "long_animate"
          ? "Generator Video sebelumnya masih berjalan dan sudah ditampilkan kembali. Job clipper di lane lain tidak mengunci form ini."
          : "Proses Short/Long Highlight sebelumnya masih berjalan dan sudah ditampilkan kembali. Generator Video memakai lane lain.",
      );
      return;
    }
    if (isStoryMode && (effectiveStory.length < 6 || effectiveStory.split(/\s+/).filter(Boolean).length < 2)) {
      setError("Jelaskan video dengan minimal dua kata.");
      return;
    }
    if (isPresenter && articleText(trimmedStory).split(/\s+/).filter(Boolean).length < 12) {
      setError("Tempel artikel minimal dua belas kata agar dapat dijelaskan dengan animasi.");
      return;
    }
    if (isHypitQuick && trimmedStory.replace(/^\s*\/hypit\s*/i, "").split(/\s+/).filter(Boolean).length < 4) {
      setError("Jelaskan video setelah /hypit dengan minimal empat kata.");
      return;
    }
    if (isStoryMode && !isHypitQuick && !confirmSourceRights) {
      setError("Konfirmasikan hak atas cerita dan izin komersial provider AI sebelum produksi.");
      return;
    }
    if (isStoryMode && !isHypitQuick && (!aiEnabled || !aiBaseUrl.trim() || !aiModel.trim())) {
      setError("Generator Cerita membutuhkan AI aktif, base URL, dan model yang valid.");
      return;
    }
    if (!isStoryMode && requestedSourceMode === "url" && !trimmedUrl) {
      setError("Link YouTube tidak boleh kosong.");
      return;
    }
    if (!isStoryMode && requestedSourceMode === "url" && !confirmSourceRights) {
      setError("Konfirmasikan bahwa Anda memiliki hak/izin komersial atas audio dan visual sumber. Label Creative Commons saja tidak cukup.");
      return;
    }
    if (!isStoryMode && requestedSourceMode === "url" && sourceProbe?.source_rights_risk) {
      setError(
        "Sumber ini terindikasi rekaman broadcaster/media/studio. Edit biasa tidak menghapus hak cipta atau Content ID. Gunakan rekaman milik sendiri atau sumber lain dengan izin komersial audio dan visual yang dapat dibuktikan.",
      );
      return;
    }
    if (!isStoryMode && requestedSourceMode === "upload" && !uploadToken) {
      setError("Unggah file video terlebih dahulu.");
      return;
    }
    if (!isStoryMode && effectiveMaxDuration <= minDuration) {
      setError(
        requestedMode === "short"
          ? `Durasi minimum Short harus di bawah ${MAX_SHORT_DURATION} detik.`
          : "Rentang segmen Long Highlight belum valid.",
      );
      return;
    }

    setIsSubmitting(true);

    try {
      const nextJob = await toast.promise(
        createJob({
          url: !isStoryMode && requestedSourceMode === "url" ? trimmedUrl : "",
          source_file: !isStoryMode && requestedSourceMode === "upload" ? uploadToken : "",
          script_text: isStoryMode
            ? isHypitQuick ? trimmedStory : effectiveStory
            : "",
          top: requestedMode === "short" && targetClips > 0 ? targetClips : undefined,
          min_duration: minDuration,
          max_duration: effectiveMaxDuration,
          clip_mode: requestedMode,
          story_aspect_ratio: isHorrorCinemaPrompt(trimmedStory) ? "16:9" : isHypitQuick ? "9:16" : storyAspectRatio,
          story_fps: isStoryMode && !isHypitQuick ? storyFps : 30,
          compilation_target_seconds: isHorrorCinemaPrompt(trimmedStory) ? 600 : isPresenter ? 300 : isHypitAuto
            ? promptDurationSeconds(trimmedStory, 40)
            : isHypitQuick
            ? 26
            : isStoryMode
              ? isDirectedStoryboard
                ? compilationTargetSeconds
                : promptDurationSeconds(effectiveStory, compilationTargetSeconds)
            : Math.max(
                COMPILATION_MIN_SECONDS,
                Math.min(COMPILATION_MAX_SECONDS, compilationTargetSeconds),
              ),
          model: DEFAULT_MODEL,
          language: DEFAULT_LANGUAGE,
          video_quality: videoQuality,
          visual_mode: visualMode,
          background_mode: backgroundMode,
          burn_subtitles: burnSubtitles,
          slow_motion_no_voice: !isStoryMode && slowMotionNoVoice,
          remove_running_text: false,
          auto_blur_watermarks: true,
          crop_mode: cropMode,
          cam_corner: camCorner,
          caption_font_size: captionFontSize,
          caption_position: captionPosition,
          caption_color: captionColor,
          caption_font: captionFont,
          caption_outline: captionOutline,
          caption_outline_color: captionOutlineColor,
          required_hashtags: requiredHashtags
            .split(",")
            .map((tag) => tag.trim())
            .filter(Boolean),
          require_creative_commons: !isStoryMode && requireCreativeCommons,
          confirm_source_rights: !isStoryMode && requestedSourceMode === "url" && confirmSourceRights,
          confirm_long_animate_rights: isStoryMode && !isHypitQuick && confirmSourceRights,
          source_rights_evidence: "",
          provider_rights_evidence: isStoryMode && !isHypitQuick
            ? "Hak cerita dan ketentuan komersial provider AI telah ditinjau pengguna"
            : "",
          creator_perspective: "",
          creator_commentary_file: "",
          auto_upload_youtube: autoUploadYoutube,
          allow_reprocess_source: !isStoryMode && requestedSourceMode === "url" && allowReprocessSource,
          ai_enabled: isHypitAuto ? aiEnabled : isHypitQuick ? false : aiEnabled,
          ai_base_url: aiBaseUrl.trim(),
          ai_model: aiModel.trim(),
          ai_api_key: aiApiKey.trim(),
        }),
        {
          loading: isHypitAuto ? "Menyutradarai ilustrasi animasi 39 detik dari teks sumber..." : isHypitQuick ? "Hypit menyusun adegan ilustrasi dan memulai render..." : isStoryMode ? "Memulai produksi storyboard lewat Scene Cinema..." : requestedMode === "short" ? "Memulai scan dan render Short..." : "Memulai scan dan susun Long Highlight...",
          success: isHypitAuto ? "Produksi 39 detik dimulai — fallback lokal siap jika AI tidak valid." : isHypitQuick ? "Render Hypit dimulai — hasil akan muncul otomatis di workspace." : isStoryMode ? "Produksi dimulai — ImageGen dan Remotion merakit setiap adegan." : requestedMode === "short" ? "Scan dimulai — kandidat terbaik akan langsung dirender." : "Scan dimulai — chapter terbaik akan langsung disusun.",
          error: isHypitAuto ? "Gagal memulai Infographic Auto" : isHypitQuick ? "Gagal memulai Hypit Quick" : isStoryMode ? "Gagal memulai Generator Cerita" : "Gagal memulai proses pemotongan",
        },
      );

      setActiveJob(nextJob);
      setJob(nextJob);
      window.sessionStorage.setItem(TAB_JOB_STORAGE_KEY, nextJob.id);
      await loadJobs();
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "Gagal memulai proses.");
    } finally {
      setIsSubmitting(false);
    }
  }, [
    aiApiKey,
    aiBaseUrl,
    aiEnabled,
    aiModel,
    activeJob,
    allowReprocessSource,
    autoUploadYoutube,
    burnSubtitles,
    backgroundMode,
    camCorner,
    captionColor,
    captionFont,
    captionFontSize,
    captionOutline,
    captionOutlineColor,
    captionPosition,
    clipMode,
    compilationTargetSeconds,
    confirmSourceRights,
    cropMode,
    loadJobs,
    maxDuration,
    minDuration,
    requireCreativeCommons,
    requiredHashtags,
    slowMotionNoVoice,
    sourceMode,
    sourceProbe,
    storyText,
    storyFormat,
    storyAspectRatio,
    storyFps,
    targetClips,
    uploadToken,
    url,
    videoQuality,
    visualMode,
    jobs,
  ]);

  const handleRenderStoryboard = useCallback(() => {
    if (!storyboardPreview || storyboardPreview.scenes.length < 3) {
      setStoryboardError("Storyboard minimal memiliki tiga adegan sebelum dirender.");
      return;
    }
    if (!confirmSourceRights) {
      setStoryboardError("Konfirmasikan hak cerita dan izin komersial provider AI sebelum render.");
      return;
    }
    if (!storyboardPreview.image_provider.ready) {
      setStoryboardError(storyboardPreview.image_provider.message);
      return;
    }
    if (!isProceduralStoryPreview(storyboardPreview.animation_mode)
        && storyboardPreview.scenes.some((scene) => scene.image_status !== "ready" || !scene.keyframe_file)) {
      setStoryboardError("Semua keyframe storyboard harus siap sebelum video dianimasikan. Susun ulang storyboard bila ada visual yang berubah.");
      return;
    }
    const directedScript = serializeStoryboard(storyboardPreview);
    if (directedScript.length > 30000) {
      setStoryboardError("Storyboard hasil revisi terlalu panjang. Ringkas narasi atau visual beberapa adegan.");
      return;
    }
    setStoryboardError("");
    setStoryText(directedScript);
    void handleStartJob(directedScript);
  }, [confirmSourceRights, handleStartJob, storyboardPreview]);

  const handleDeleteAllConfirmed = useCallback(async () => {
    await toast.promise(deleteJobs(), {
      loading: "Membatalkan job aktif dan menghapus catatan proses...",
      success: "Catatan job proses berhasil dihapus. Clips tetap aman.",
      error: "Gagal menghapus job proses",
    });

    setActiveJob(null);
    setJob((current) => (isProcessJob(current) ? null : current));
    window.sessionStorage.removeItem(TAB_JOB_STORAGE_KEY);
    setSelectedHistoryJobIds([]);
    await loadJobs();
  }, [loadJobs]);

  const handleSelectHistoryJob = useCallback((selectedJob: ClipJob) => {
    setJob(selectedJob);
    setClipMode(selectedJob.request.clip_mode);
    setStoryText(isArticlePresenterPrompt(selectedJob.request.script_text || "") ? articleText(selectedJob.request.script_text) : isArticleFilmPrompt(selectedJob.request.script_text || "") ? articleFilmText(selectedJob.request.script_text) : selectedJob.request.script_text || "");
    setStoryFormat(isHorrorCinemaPrompt(selectedJob.request.script_text || "") ? "horror" : isArticlePresenterPrompt(selectedJob.request.script_text || "") ? "article" : isArticleFilmPrompt(selectedJob.request.script_text || "") ? "article_story" : "story");
    setStoryboardPreview(null);
    setStoryboardError("");
    setConfirmSourceRights(
      selectedJob.request.clip_mode === "long_animate"
        ? Boolean(selectedJob.request.confirm_long_animate_rights)
        : Boolean(selectedJob.request.confirm_source_rights),
    );
    setCropMode(selectedJob.request.crop_mode);
    setMinDuration(selectedJob.request.min_duration);
    setMaxDuration(selectedJob.request.max_duration);
    setCompilationTargetSeconds(selectedJob.request.compilation_target_seconds);
    setStoryAspectRatio(selectedJob.request.story_aspect_ratio || "9:16");
    setStoryFps(selectedJob.request.story_fps ?? 30);
    setVideoQuality(selectedJob.request.video_quality);
    setSlowMotionNoVoice(Boolean(selectedJob.request.slow_motion_no_voice));
    window.dispatchEvent(new Event("clipforge:open-results"));
  }, []);

  useEffect(() => {
    if (studioView !== "results" || job?.clips.length) return;
    const latestResult = resultJobs[0];
    if (latestResult) setJob(latestResult);
  }, [studioView, job?.clips.length, resultJobs]);

  const handleDeleteAll = useCallback(() => {
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title="Hapus job proses?"
        description="Catatan job queued, running, failed, dan cancelled akan dihapus. Job completed, clips, dan file hasil video tidak akan dihapus."
        confirmLabel="Hapus Job Proses"
        onConfirm={handleDeleteAllConfirmed}
      />
    ), {
      duration: Infinity,
    });
  }, [handleDeleteAllConfirmed]);

  const handleToggleHistoryJobSelection = useCallback((jobId: string) => {
    setSelectedHistoryJobIds((current) =>
      current.includes(jobId) ? current.filter((id) => id !== jobId) : [...current, jobId],
    );
  }, []);

  const handleDeleteSelectedConfirmed = useCallback(async () => {
    const ids = selectedHistoryJobIds;
    if (!ids.length) return;

    await toast.promise(Promise.all(ids.map((id) => deleteJob(id))), {
      loading: "Menghapus riwayat terpilih...",
      success: `${ids.length} riwayat berhasil dihapus.`,
      error: "Gagal menghapus riwayat terpilih",
    });

    setSelectedHistoryJobIds([]);
    setActiveJob((current) => (current && ids.includes(current.id) ? null : current));
    setJob((current) => (current && ids.includes(current.id) ? null : current));
    await loadJobs();
  }, [loadJobs, selectedHistoryJobIds]);

  const handleDeleteSelected = useCallback(() => {
    if (!selectedHistoryJobIds.length) return;
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title={`Hapus ${selectedHistoryJobIds.length} riwayat terpilih?`}
        description="Riwayat yang dicentang akan dihapus dari daftar beserta file output yang terkait."
        confirmLabel="Hapus Terpilih"
        onConfirm={handleDeleteSelectedConfirmed}
      />
    ), { duration: Infinity });
  }, [handleDeleteSelectedConfirmed, selectedHistoryJobIds.length]);

  const handleDeleteHistoryJobConfirmed = useCallback(async (jobId: string) => {
    await toast.promise(deleteJob(jobId), {
      loading: "Menghapus kartu riwayat...",
      success: "Kartu riwayat berhasil dihapus.",
      error: (error) => error instanceof Error ? error.message : "Gagal menghapus kartu riwayat",
    });

    setSelectedHistoryJobIds((current) => current.filter((id) => id !== jobId));
    setActiveJob((current) => (current?.id === jobId ? null : current));
    setJob((current) => (current?.id === jobId ? null : current));
    await loadJobs();
  }, [loadJobs]);

  const handleDeleteHistoryJob = useCallback((jobId: string) => {
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title="Hapus kartu riwayat ini?"
        description="Ini menghapus kartu dan file lokal. Posting di TikTok atau YouTube tetap ada. Jika upload sedang berjalan, penghapusan ditahan."
        confirmLabel="Hapus Kartu"
        onConfirm={() => handleDeleteHistoryJobConfirmed(jobId)}
      />
    ), { duration: Infinity });
  }, [handleDeleteHistoryJobConfirmed]);

  const handleDeleteFailedConfirmed = useCallback(async () => {
    await toast.promise(deleteFailedJobs(), {
      loading: "Membersihkan riwayat gagal...",
      success: "Riwayat gagal berhasil dibersihkan.",
      error: "Gagal membersihkan riwayat gagal",
    });

    setSelectedHistoryJobIds([]);
    setActiveJob((current) =>
      current && (current.status === "failed" || current.status === "cancelled") ? null : current,
    );
    setJob((current) =>
      current && (current.status === "failed" || current.status === "cancelled") ? null : current,
    );
    await loadJobs();
  }, [loadJobs]);

  const handleDeleteFailed = useCallback(() => {
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title="Hapus semua riwayat gagal?"
        description="Semua proses failed dan dibatalkan akan dihapus supaya riwayat tetap bersih."
        confirmLabel="Hapus Gagal"
        onConfirm={handleDeleteFailedConfirmed}
      />
    ), { duration: Infinity });
  }, [handleDeleteFailedConfirmed]);

  const applyClipDeleteResult = useCallback(
    async (jobId: string, result: ClipDeleteResult) => {
      setActiveJob((current) => (current?.id === jobId ? result.job : current));
      setJob((current) => (current?.id === jobId ? result.job : current));
      setSelectedClipUrls((current) =>
        result.job ? current.filter((url) => result.job?.clips.some((clip) => clip.url === url)) : [],
      );
      await loadJobs();
    },
    [loadJobs],
  );

  const handleDeleteClipConfirmed = useCallback(
    async (jobId: string, clip: ClipFile) => {
      const result = await toast.promise(deleteJobClip(jobId, clip.url), {
        loading: "Menghapus file output...",
        success: "File output berhasil dihapus.",
        error: "Gagal menghapus file output",
      });

      await applyClipDeleteResult(jobId, result);
    },
    [applyClipDeleteResult],
  );

  const handleDeleteClip = useCallback(
    (clip: ClipFile) => {
      if (!job) return;
      const jobId = job.id;
      toast((item) => (
        <DeleteAllToast
          toastId={item.id}
          title={`Hapus ${clip.name}?`}
          description="File clip dan file pendukungnya di folder outputs akan dihapus."
          confirmLabel="Hapus File"
          onConfirm={() => handleDeleteClipConfirmed(jobId, clip)}
        />
      ), { duration: Infinity });
    },
    [handleDeleteClipConfirmed, job],
  );

  const handleDeleteAllClipsConfirmed = useCallback(
    async (jobId: string, clipCount: number) => {
      const result = await toast.promise(deleteAllJobClips(jobId), {
        loading: "Menghapus semua klip sukses...",
        success: `${clipCount} klip sukses dan riwayatnya berhasil dihapus.`,
        error: "Gagal menghapus semua klip sukses",
      });

      await applyClipDeleteResult(jobId, result);
    },
    [applyClipDeleteResult],
  );

  const handleDeleteAllClips = useCallback(() => {
    if (!job || !job.clips.length) return;

    const jobId = job.id;
    const clipCount = job.clips.length;
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title={`Hapus ${clipCount} klip sukses?`}
        description="Semua file clip di hasil job ini beserta thumbnail, prompt, dan caption pendukungnya akan dihapus dari outputs."
        confirmLabel="Hapus Semua Klip"
        onConfirm={() => handleDeleteAllClipsConfirmed(jobId, clipCount)}
      />
    ), { duration: Infinity });
  }, [handleDeleteAllClipsConfirmed, job]);

  const handleToggleClipSelection = useCallback((clipUrl: string) => {
    setSelectedClipUrls((current) =>
      current.includes(clipUrl) ? current.filter((url) => url !== clipUrl) : [...current, clipUrl],
    );
  }, []);

  const handleToggleAllClipSelection = useCallback(() => {
    setSelectedClipUrls((current) => {
      const clipUrls = job?.clips.map((clip) => clip.url) ?? [];
      if (clipUrls.length > 0 && current.length === clipUrls.length) {
        return [];
      }
      return clipUrls;
    });
  }, [job]);

  const handleDeleteSelectedClipsConfirmed = useCallback(
    async (jobId: string, clipUrls: string[]) => {
      const result = await toast.promise(deleteSelectedJobClips(jobId, clipUrls), {
        loading: "Menghapus klip terpilih...",
        success: `${clipUrls.length} klip terpilih berhasil dihapus.`,
        error: "Gagal menghapus klip terpilih",
      });

      await applyClipDeleteResult(jobId, result);
    },
    [applyClipDeleteResult],
  );

  const handleDeleteSelectedClips = useCallback(() => {
    if (!job || !selectedClipUrls.length) return;

    const jobId = job.id;
    const clipUrls = selectedClipUrls;
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title={`Hapus ${clipUrls.length} klip terpilih?`}
        description="Klip yang dicentang beserta file thumbnail, prompt, dan caption pendukungnya akan dihapus dari outputs. Jika semua klip job ini habis, riwayatnya ikut dihapus."
        confirmLabel="Hapus Terpilih"
        onConfirm={() => handleDeleteSelectedClipsConfirmed(jobId, clipUrls)}
      />
    ), { duration: Infinity });
  }, [handleDeleteSelectedClipsConfirmed, job, selectedClipUrls]);

  const handleToggleClipCorrect = useCallback(
    async (clip: ClipFile, isCorrect: boolean) => {
      if (!job) return;

      const previousJob = job;
      setJob((current) => {
        if (!current) return current;
        return {
          ...current,
          clips: current.clips.map((item) =>
            item.url === clip.url ? { ...item, is_correct: isCorrect } : item,
          ),
        };
      });

      try {
        const nextJob = await updateJobClipStatus(job.id, clip.url, isCorrect);
        setJob((current) => (current?.id === nextJob.id ? nextJob : current));
        await loadJobs();
      } catch (updateError) {
        setJob(previousJob);
        toast.error(updateError instanceof Error ? updateError.message : "Gagal menyimpan status clip");
      }
    },
    [job, loadJobs],
  );

  const requireValidYouTubeSession = useCallback(<T extends { ok: boolean; error?: string | null; message?: string | null }>(result: T) => {
    if (!result.ok) {
      throw new Error(result.error || result.message || "Session YouTube belum valid");
    }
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
      await loadTikTokUploads().catch(() => undefined);
    }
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
  }, [loadTikTokUploads, tiktokConfig?.target_handle]);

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
  }, [job, loadTikTokUploads, tiktokUploads]);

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
  }, [job, loadTikTokUploads, tiktokConfig?.auto_upload_count]);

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
    [job, loadYouTubeUploads],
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
  }, []);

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
  }, [
    job,
    loadYouTubeUploads,
    youtubeConfig?.auto_upload_count,
    youtubeConfig?.upload_all_above_fyp_target,
  ]);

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
  }, [loadYouTubeUploads, requireValidYouTubeSession]);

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
  }, [loadYouTubeUploads]);

  const handleCancelJob = useCallback(async (jobId = activeJobId ?? "") => {
    if (!jobId) return;
    const targetJob = jobs.find((item) => item.id === jobId);
    if (targetJob && !isActiveJob(targetJob)) return;

    await toast.promise(cancelJob(jobId), {
      loading: "Membatalkan proses...",
      success: "Proses distop. Clip yang sudah selesai tetap aman.",
      error: "Gagal membatalkan proses",
    });
    const nextJob = await getJob(jobId).catch(() => null);
    if (nextJob) {
      setActiveJob(nextJob);
      setJob((current) => (current?.id === nextJob.id || current === null ? nextJob : current));
    }
    await loadJobs();
  }, [activeJobId, jobs, loadJobs]);

  const handleToggleCron = useCallback(async () => {
    if (!cronSchedule || isTogglingCron) return;
    const nextEnabled = !cronSchedule.enabled;
    setIsTogglingCron(true);
    try {
      const nextSchedule = await setAutoViralScheduleEnabled(nextEnabled);
      setCronSchedule(nextSchedule);
      setCronReceivedAt(Date.now());
      setCronRefreshFailed(false);
      toast.success(
        nextEnabled
          ? "Cron aktif. Scheduler akan menjalankan siklus berikutnya sesuai jadwal."
          : "Cron nonaktif. Job yang sedang berjalan tetap diselesaikan.",
      );
    } catch (toggleError) {
      toast.error(toggleError instanceof Error ? toggleError.message : "Gagal mengubah status cron");
    } finally {
      setIsTogglingCron(false);
    }
  }, [cronSchedule, isTogglingCron]);

  return (
    <main className="shell" id="workspace-content" tabIndex={-1}>
      <BrowserTaskIndicator
        job={activityJob}
      />
      <Topbar
        activeView={studioView}
        isRefreshing={isRefreshingData}
        onRefresh={handleSyncData}
        cronSchedule={cronSchedule}
        isTogglingCron={isTogglingCron}
        onToggleCron={handleToggleCron}
      />

      {studioView !== "facebook" && studioView !== "automation" ? <header className="studioPageHeading">
        <div><span>RUANG PRODUKSI ANDA</span><h1>{STUDIO_VIEWS[studioView].title}</h1><p>{STUDIO_VIEWS[studioView].description}</p></div>
        {studioView !== "create" ? <a className="studioNewVideo" href="/#quick-start-title"><Clapperboard size={16} /> Buat video <ArrowRight size={15} /></a> : null}
      </header> : null}

      {studioView === "overview" ? <StudioOverview jobs={jobs} youtube={youtubeUploads} tiktok={tiktokUploads}
        schedule={cronSchedule} ready={overviewReady} dataReady={dataReady} error={dataError}
        onSelectJob={item => { handleSelectHistoryJob(item); window.location.hash = item.clips.length ? "results" : "history"; }}
        onCreate={mode => { handleClipModeChange(mode); window.location.hash = "quick-start-title"; }} /> : null}

      {studioView === "automation" ? <div className="studioAutomation">
        <AIOfficePanel />
        <details className="officeSystemDetails"><summary>Jadwal produksi & antrean platform</summary>
        <CronActivity schedule={cronSchedule} receivedAt={cronReceivedAt} refreshFailed={cronRefreshFailed} />
        <UploadQueuePanel youtube={youtubeUploads} tiktok={tiktokUploads} />
        </details>
      </div> : null}

      {studioView === "facebook" ? <FacebookWorkspace /> : null}

      {studioView === "settings" ? <ConnectionsPanel
        youtubeEnabled={Boolean(youtubeConfig?.enabled)} tiktokEnabled={Boolean(tiktokConfig?.enabled)}
        youtubeMessage={youtubeConfig?.auth_status_message || ""} tiktokMessage={tiktokConfig?.auth_status_message || ""}
        tiktokHandle={tiktokConfig?.target_handle || ""} youtubeBusy={isYouTubeLoginActive} tiktokBusy={isTikTokLoginActive}
        onYouTubeLogin={handleSetupYouTubeOneTimeLogin} onTikTokLogin={handleStartTikTokLogin} onTikTokCheck={handleCheckTikTokSession}
        onCapture={handleCaptureYouTubeSession} onImport={handleImportYouTubeCdpCookies} onNoCdp={handleEnableNoCdpMode}
      /> : null}


      {hasOpenedCreate || studioView === "create" ? <div className="studioCreateColumns" hidden={studioView !== "create"}>
        <div className="studioCreateMain">
      <QuickStartCard
        url={url}
        storyText={storyText}
        storyFormat={storyFormat}
        storyAspectRatio={storyAspectRatio}
        storyFps={storyFps}
        onStoryFpsChange={setStoryFps}
        onStoryAspectRatioChange={(aspect) => { setStoryAspectRatio(aspect); setStoryboardPreview(null); setStoryboardError(""); }}
        onStoryFormatChange={(format) => {
          setStoryFormat(format); setStoryboardPreview(null); setStoryboardError("");
          if (format === "horror") { setCompilationTargetSeconds(600); setStoryAspectRatio("16:9"); }
        }}
        storyboardPreview={storyboardPreview}
        isGeneratingStoryboard={isGeneratingStoryboard}
        storyboardProgress={storyboardProgress}
        storyboardError={storyboardError}
        clipMode={clipMode}
        videoDuration={videoDuration}
        sourceHistory={sourceHistory}
        sourceProbe={sourceProbe}
        isCheckingSourceHistory={isCheckingSourceHistory}
        allowReprocessSource={allowReprocessSource}
        confirmSourceRights={confirmSourceRights}
        isBusy={isBusy}
        isSubmitting={isSubmitting}
        error={error}
        onUrlChange={handleUrlChange}
        onStoryTextChange={handleStoryTextChange}
        onStoryboardChange={setStoryboardPreview}
        onGenerateStoryboard={() => { void handleGenerateStoryboard(); }}
        onRenderStoryboard={handleRenderStoryboard}
        onClipModeChange={handleClipModeChange}
        onAllowReprocessSourceChange={setAllowReprocessSource}
        onConfirmSourceRightsChange={setConfirmSourceRights}
        onStart={() => { void handleStartJob(); }}
      />

        </div>
        <aside className="studioCreateAside">
        <StatusPanel
          job={activityJob}
          latestLogs={latestLogs}
          onCancelJob={handleCancelJob}
        />
        <ControlPanel
          storyAspectRatio={isHorrorCinemaPrompt(prepareStoryInput(storyText, storyFormat)) ? "16:9" : isHypitQuickPrompt(prepareStoryInput(storyText, storyFormat)) ? "9:16" : storyAspectRatio}
          clipMode={clipMode}
          presentationMode={clipMode === "long_animate" && isArticlePresenterPrompt(prepareStoryInput(storyText, storyFormat))}
          fixedStoryDuration={clipMode === "long_animate" && isHorrorCinemaPrompt(prepareStoryInput(storyText, storyFormat))}
          cropMode={cropMode}
          isBusy={isBusy}
          isSubmitting={isSubmitting}
          maxDuration={maxDuration}
          minDuration={minDuration}
          compilationTargetSeconds={isHorrorCinemaPrompt(prepareStoryInput(storyText, storyFormat)) ? 600 : compilationTargetSeconds}
          onCompilationTargetSecondsChange={handleCompilationTargetSecondsChange}
          targetClips={targetClips}
          maxClips={maxClips}
          videoDuration={videoDuration}
          videoQuality={videoQuality}
          onVideoQualityChange={setVideoQuality}
          onTargetClipsChange={handleTargetClipsChange}
          burnSubtitles={burnSubtitles}
          slowMotionNoVoice={slowMotionNoVoice}
          captionFontSize={captionFontSize}
          captionPosition={captionPosition}
          captionColor={captionColor}
          captionFont={captionFont}
          captionOutline={captionOutline}
          captionOutlineColor={captionOutlineColor}
          onCaptionFontChange={setCaptionFont}
          onCaptionOutlineChange={setCaptionOutline}
          onCaptionOutlineColorChange={setCaptionOutlineColor}
          aiEnabled={aiEnabled}
          autoUploadYoutube={autoUploadYoutube}
          onAutoUploadYoutubeChange={setAutoUploadYoutube}
          onCropModeChange={setCropMode}
          onMaxDurationChange={setMaxDuration}
          onMinDurationChange={setMinDuration}
          onBurnSubtitlesChange={setBurnSubtitles}
          onSlowMotionNoVoiceChange={setSlowMotionNoVoice}
          onCaptionFontSizeChange={setCaptionFontSize}
          onCaptionPositionChange={setCaptionPosition}
          onCaptionColorChange={setCaptionColor}
          onAiEnabledChange={handleAiEnabledChange}
        />
        </aside>
      </div> : null}


      {studioView === "create" && job?.request.review_only && job.candidates.length ? (
        <ViralAnalysisResults
          candidates={job.candidates}
          sourceTitle={job.source_title}
        />
      ) : null}

      {studioView === "results" || studioView === "history" ? <div>
      {latestActiveHistoryJob ? (
        <p className="studioProductionStatus" role="status">
          <strong>{latestActiveHistoryJob.status === "running" ? `Produksi berjalan · ${latestActiveHistoryJob.progress_percent ?? 0}%` : "Produksi mengantre"}</strong>
          {latestActiveHistoryJob.progress_detail ? <span>{latestActiveHistoryJob.progress_detail}</span> : null}
          {studioView === "results" ? <a href="/#history">Lihat riwayat</a> : null}
        </p>
      ) : cronSchedule?.activity?.state === "running" ? (
        <p className="studioProductionStatus" role="status">
          <strong>{cronSchedule.activity.label}</strong><span>{cronSchedule.activity.detail}</span>
        </p>
      ) : null}
      {jobsRefreshFailed && dataReady.jobs ? <p className="studioProductionStatus" role="status">Pembaruan riwayat tertunda. Menampilkan data terakhir.</p> : null}
      {!dataReady.jobs ? (
        <div className="studioPanelLoading" role="status">
          {jobsRefreshFailed ? "Riwayat produksi belum dapat dimuat. Sistem akan mencoba lagi." : "Memuat status produksi dan hasil…"}
        </div>
      ) : <>
      {studioView === "results" && resultJobs.length ? <label className="studioResultPicker"><span>Hasil dari produksi</span><select aria-label="Pilih hasil produksi" value={job?.clips.length ? job.id : ""} onChange={event => {const selected = resultJobs.find(item => item.id === event.target.value);if (selected) handleSelectHistoryJob(selected);}}>{resultJobs.map(item => <option key={item.id} value={item.id}>{item.source_title || `Produksi ${item.id.slice(0,8)}`} · {item.clips.length} video</option>)}</select></label> : null}
      <OutputWorkspace activeView={studioView === "history" ? "history" : "results"}>
        <ResultsSection
          clips={job?.clips ?? []}
          jobs={jobs}
          selectedClipUrls={selectedClipUrls}
          youtubeEnabled={Boolean(youtubeConfig?.enabled)}
          youtubeStatusMessage={[
            youtubeConfig?.auth_status_message ?? "Login YouTube Playwright belum siap",
            youtubeConfig?.public_cadence_message,
          ].filter(Boolean).join(" · ")}
          youtubeAutoUploadCount={youtubeConfig?.auto_upload_count ?? 2}
          youtubeUploadAllAboveTarget={youtubeConfig?.upload_all_above_fyp_target ?? false}
          youtubeUploads={youtubeUploads}
          tiktokEnabled={Boolean(tiktokConfig?.enabled)}
          tiktokStatusMessage={tiktokConfig?.auth_status_message ?? "Session TikTok belum siap"}
          tiktokTargetHandle={tiktokConfig?.target_handle ?? "titikbalikislami"}
          tiktokAutoUploadCount={tiktokConfig?.auto_upload_count ?? 2}
          tiktokUploads={tiktokUploads}
          isTikTokLoginActive={isTikTokLoginActive}
          isYouTubeLoginActive={isYouTubeLoginActive}
          onDeleteAllClips={handleDeleteAllClips}
          onDeleteClip={handleDeleteClip}
          onDeleteSelectedClips={handleDeleteSelectedClips}
          onDeleteYouTubeUpload={handleDeleteYouTubeUpload}
          onCaptureYouTubeSession={handleCaptureYouTubeSession}
          onEnableNoCdpMode={handleEnableNoCdpMode}
          onImportYouTubeCdpCookies={handleImportYouTubeCdpCookies}
          onSetupYouTubeOneTimeLogin={handleSetupYouTubeOneTimeLogin}
          onCheckTikTokSession={handleCheckTikTokSession}
          onStartTikTokLogin={handleStartTikTokLogin}
          onUploadAllToYouTube={handleUploadAllToYouTube}
          onUploadAllToTikTok={handleUploadAllToTikTok}
          onUploadClipToYouTube={handleUploadClipToYouTube}
          onUploadClipToTikTok={handleUploadClipToTikTok}
          onToggleAllClipSelection={handleToggleAllClipSelection}
          onToggleClipSelection={handleToggleClipSelection}
          onToggleClipCorrect={handleToggleClipCorrect}
        />
        <HistorySection
          jobs={jobs.filter((item) => ["short", "highlight_5m", "long_animate"].includes(item.request.clip_mode))}
          youtubeUploads={youtubeUploads}
          tiktokUploads={tiktokUploads}
          selectedJobIds={selectedHistoryJobIds}
          onDeleteAll={handleDeleteAll}
          onDeleteFailed={handleDeleteFailed}
          onDeleteJob={handleDeleteHistoryJob}
          onDeleteSelected={handleDeleteSelected}
          onSelectJob={handleSelectHistoryJob}
          onTikTokUploadVerified={upload => setTiktokUploads(current => current.map(row => row.id === upload.id ? upload : row))}
          onStopJob={handleCancelJob}
          onToggleJobSelection={handleToggleHistoryJobSelection}
        />
      </OutputWorkspace>
      </>}
      </div> : null}
    </main>
  );
}
