"use client";

import dynamic from "next/dynamic";
import { StudioOverview } from "./_components/StudioOverview";
const ConnectionsPanel = dynamic(() => import("./_components/ConnectionsPanel").then(module => module.ConnectionsPanel), { loading: () => <div className="studioPanelLoading" role="status">Memuat panel…</div> });
const FacebookWorkspace = dynamic(() => import("./_components/FacebookWorkspace").then(module => module.FacebookWorkspace), { loading: () => <div className="studioPanelLoading" role="status">Memuat Facebook Studio…</div> });
const InspirationWorkspace = dynamic(() => import("./_components/InspirationWorkspace").then(module => module.InspirationWorkspace), { loading: () => <div className="studioPanelLoading" role="status">Memuat Studio Inspirasi…</div> });
import { studioViewFromHash, type StudioView } from "../lib/workspaceNavigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import {
  cancelJob,
  getAutoViralSchedule,
  getJob,
  getJobs,
  getTikTokConfig,
  getTikTokLogin,
  getTikTokUploads,
  getYouTubeConfig,
  getYouTubeUploads,
  setAutoViralScheduleEnabled,
} from "../lib/apiClient";
import {
  ACTIVE_JOB_POLL_INTERVAL_MS,
  JOB_POLL_INTERVAL_MS,
  RECENT_LOG_LIMIT,
  TAB_JOB_STORAGE_KEY,
} from "../lib/constants";
import { isActiveJob } from "../lib/utils";
import { createPollingTask } from "../lib/pollTask";
import type {
  AutoViralScheduleStatus,
  ClipJob,
  TikTokConfig,
  TikTokUploadJob,
  YouTubeConfig,
  YouTubeUploadJob,
} from "../types/clip.type";
const ControlPanel = dynamic(() => import("./_components/ControlPanel").then(module => module.ControlPanel), { loading: () => <div className="studioPanelLoading" role="status">Memuat panel…</div> });
import { BrowserTaskIndicator } from "./_components/BrowserTaskIndicator";
const HistorySection = dynamic(() => import("./_components/HistorySection").then(module => module.HistorySection), { loading: () => <div className="studioPanelLoading" role="status">Memuat panel…</div> });
import { QuickStartCard } from "./_components/QuickStartCard";
const ResultsSection = dynamic(() => import("./_components/ResultsSection").then(module => module.ResultsSection), { loading: () => <div className="studioPanelLoading" role="status">Memuat panel…</div> });
import { StatusPanel } from "./_components/StatusPanel";
import { Topbar } from "./_components/Topbar";
const ViralAnalysisResults = dynamic(() => import("./_components/ViralAnalysisResults").then(module => module.ViralAnalysisResults), { loading: () => <div className="studioPanelLoading" role="status">Memuat panel…</div> });
import { StudioPageHeading } from "./_components/StudioPageHeading";
import { CreateWorkspace } from "./_components/CreateWorkspace";
import { ResultsWorkspace } from "./_components/ResultsWorkspace";
import { AutomationWorkspace } from "./_components/AutomationWorkspace";
import { useCreateForm } from "./_hooks/useCreateForm";
import { useJobActions } from "./_hooks/useJobActions";
import { usePlatformActions } from "./_hooks/usePlatformActions";

const isProcessJob = (item: ClipJob | null) =>
  item?.status === "queued" || item?.status === "running" || item?.status === "failed" || item?.status === "cancelled";
const CLEANUP_SUCCESS_DISPLAY_MS = 6_000;

export default function HomePage() {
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
  const [isRefreshingData, setIsRefreshingData] = useState(false);
  const trackedJobId = useRef<string | undefined>(undefined);
  const cleanupConfirmationTimer = useRef<number | null>(null);
  const reportedFailureIds = useRef(new Set<string>());

  const activeJobId = activeJob?.id;
  useEffect(() => { trackedJobId.current = activeJobId; }, [activeJobId]);
  const isTrackedJobBusy = isActiveJob(activeJob);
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

  const {
    clipMode,
    isSubmitting,
    isBusy,
    hasSourceInput,
    quickStartProps,
    controlProps,
    applyJobToForm,
    handleClipModeChange,
  } = useCreateForm({ jobs, activeJob, setActiveJob, setJob, loadJobs });

  const {
    handleDeleteAll,
    handleDeleteFailed,
    handleDeleteHistoryJob,
    handleDeleteSelected,
    handleToggleHistoryJobSelection,
    handleSelectHistoryJob,
    handleDeleteClip,
    handleDeleteAllClips,
    handleDeleteSelectedClips,
    handleToggleClipSelection,
    handleToggleAllClipSelection,
    handleToggleClipCorrect,
  } = useJobActions({
    job,
    jobs,
    setJob,
    setActiveJob,
    loadJobs,
    applyJobToForm,
    selectedHistoryJobIds,
    setSelectedHistoryJobIds,
    selectedClipUrls,
    setSelectedClipUrls,
  });

  useEffect(() => {
    if (studioView !== "results" || job?.clips.length) return;
    const latestResult = resultJobs[0];
    if (latestResult) setJob(latestResult);
  }, [studioView, job?.clips.length, resultJobs]);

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

  const {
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
  } = usePlatformActions({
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
  });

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

  const hasResults = Boolean(job?.clips.length || resultJobs.length);
  const hasUploads = youtubeUploads.length > 0 || tiktokUploads.length > 0;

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

      {studioView !== "facebook" ? <StudioPageHeading view={studioView} /> : null}

      {studioView === "overview" ? <StudioOverview jobs={jobs} youtube={youtubeUploads} tiktok={tiktokUploads}
        schedule={cronSchedule} ready={overviewReady} dataReady={dataReady} error={dataError}
        onSelectJob={item => { handleSelectHistoryJob(item); window.location.hash = item.clips.length ? "results" : "history"; }}
        onCreate={mode => { handleClipModeChange(mode); window.location.hash = "quick-start-title"; }} /> : null}

      {studioView === "automation" ? <AutomationWorkspace
        schedule={cronSchedule}
        receivedAt={cronReceivedAt}
        refreshFailed={cronRefreshFailed}
        youtube={youtubeUploads}
        tiktok={tiktokUploads}
      /> : null}

      {studioView === "facebook" ? <FacebookWorkspace /> : null}

      {studioView === "inspiration" ? <InspirationWorkspace /> : null}

      {studioView === "settings" ? <ConnectionsPanel
        youtubeEnabled={Boolean(youtubeConfig?.enabled)} tiktokEnabled={Boolean(tiktokConfig?.enabled)}
        youtubeMessage={youtubeConfig?.auth_status_message || ""} tiktokMessage={tiktokConfig?.auth_status_message || ""}
        tiktokHandle={tiktokConfig?.target_handle || ""} youtubeBusy={isYouTubeLoginActive} tiktokBusy={isTikTokLoginActive}
        onYouTubeLogin={handleSetupYouTubeOneTimeLogin} onTikTokLogin={handleStartTikTokLogin} onTikTokCheck={handleCheckTikTokSession}
        onCapture={handleCaptureYouTubeSession} onImport={handleImportYouTubeCdpCookies} onNoCdp={handleEnableNoCdpMode}
      /> : null}


      {hasOpenedCreate || studioView === "create" ? <CreateWorkspace
        hidden={studioView !== "create"}
        flow={{
          sourceReady: hasSourceInput,
          processing: isSubmitting || isBusy,
          resultsReady: hasResults,
          uploadsReady: hasUploads,
        }}
        source={<QuickStartCard {...quickStartProps} />}
        status={<StatusPanel
          job={activityJob}
          latestLogs={latestLogs}
          onCancelJob={handleCancelJob}
        />}
        settings={<ControlPanel {...controlProps} />}
      /> : null}


      {studioView === "create" && job?.request.review_only && job.candidates.length ? (
        <ViralAnalysisResults
          candidates={job.candidates}
          sourceTitle={job.source_title}
        />
      ) : null}

      {studioView === "results" || studioView === "history" ? <ResultsWorkspace
        studioView={studioView}
        latestActiveHistoryJob={latestActiveHistoryJob}
        cronSchedule={cronSchedule}
        jobsRefreshFailed={jobsRefreshFailed}
        jobsLoaded={dataReady.jobs}
        resultJobs={resultJobs}
        job={job}
        onSelectJob={handleSelectHistoryJob}
        results={<ResultsSection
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
        />}
        history={<HistorySection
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
        />}
      /> : null}
    </main>
  );
}
