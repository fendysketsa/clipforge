"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type Dispatch, type SetStateAction } from "react";
import toast from "react-hot-toast";
import {
  checkSourceHistory,
  createJob,
  createStoryboardPreview,
  discoverLocalLlms,
  getJob,
  probeUrlSource,
  type LocalLlmProvider,
  type SourceProbe,
  type StoryboardProgress,
} from "../../lib/apiClient";
import {
  COMPILATION_MAX_SECONDS,
  COMPILATION_MIN_SECONDS,
  COMPILATION_TARGET_SECONDS,
  DEFAULT_AI_BASE_URL,
  DEFAULT_AI_ENABLED,
  DEFAULT_AI_MODEL,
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
  DEFAULT_REQUIRED_HASHTAGS,
  DEFAULT_VIDEO_QUALITY,
  MAX_REQUESTED_CLIPS,
  MAX_SHORT_DURATION,
  TAB_JOB_STORAGE_KEY,
} from "../../lib/constants";
import { isActiveJob } from "../../lib/utils";
import { serializeStoryboard } from "../../lib/storyboardScript";
import {
  articleFilmText,
  articleText,
  hypitStoryBody,
  isArticleFilmPrompt,
  isArticlePresenterPrompt,
  isHypitAutoPrompt,
  isHypitQuickPrompt,
  isHorrorCinemaPrompt,
  isProceduralStoryPreview,
  prepareStoryInput,
  promptDurationSeconds,
  type StoryInputFormat,
} from "../../lib/storyInput";
import type {
  BackgroundMode,
  CaptionFont,
  CaptionPosition,
  ClipJob,
  ClipMode,
  CropMode,
  SourceHistoryCheck,
  StoryboardPreview,
  VideoQuality,
  VisualMode,
} from "../../types/clip.type";

type UseCreateFormOptions = {
  jobs: ClipJob[];
  activeJob: ClipJob | null;
  setActiveJob: Dispatch<SetStateAction<ClipJob | null>>;
  setJob: Dispatch<SetStateAction<ClipJob | null>>;
  loadJobs: () => Promise<ClipJob[]>;
};

const sharesWorkerLane = (jobMode: ClipMode, requestedMode: ClipMode) =>
  (jobMode === "long_animate") === (requestedMode === "long_animate");

export function useCreateForm({ jobs, activeJob, setActiveJob, setJob, loadJobs }: UseCreateFormOptions) {
  const [url, setUrl] = useState("");
  const [storyText, setStoryText] = useState("");
  const [storyFormat, setStoryFormat] = useState<StoryInputFormat>("story");
  const [storyAspectRatio, setStoryAspectRatio] = useState<"9:16" | "16:9">("9:16");
  const [storyFps, setStoryFps] = useState<30 | 60>(30);
  const [storyboardPreview, setStoryboardPreview] = useState<StoryboardPreview | null>(null);
  const [isGeneratingStoryboard, setIsGeneratingStoryboard] = useState(false);
  const [storyboardProgress, setStoryboardProgress] = useState<StoryboardProgress | null>(null);
  const [storyboardError, setStoryboardError] = useState("");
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
  const [confirmSourceRights, setConfirmSourceRights] = useState(false);
  const [autoUploadYoutube, setAutoUploadYoutube] = useState(false);
  const [localLlmProviders, setLocalLlmProviders] = useState<LocalLlmProvider[]>([]);
  const [isDiscoveringLlms, setIsDiscoveringLlms] = useState(false);
  const [hasAutoDiscoveredLlms, setHasAutoDiscoveredLlms] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");
  const restoredTabJob = useRef(false);

  const uploadToken = "";
  const camCorner = "auto" as const;
  const aiApiKey = "";
  const requiredHashtags = DEFAULT_REQUIRED_HASHTAGS;
  const requireCreativeCommons = true;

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
  const isBusy = Boolean(selectedLaneActiveJob);

  // min_duration * target_clips must fit within 80% of the video length.
  const maxClips = useMemo(() => {
    if (!videoDuration || minDuration <= 0) return MAX_REQUESTED_CLIPS;
    return Math.min(MAX_REQUESTED_CLIPS, Math.max(1, Math.floor((videoDuration * 0.8) / minDuration)));
  }, [videoDuration, minDuration]);

  useEffect(() => {
    if (targetClips > maxClips) setTargetClips(maxClips);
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

  const handleUrlChange = useCallback((value: string) => {
    setUrl(value);
    setSourceHistory(null);
    setSourceProbe(null);
    setIsCheckingSourceHistory(Boolean(value.trim()));
    setAllowReprocessSource(false);
    setConfirmSourceRights(false);
  }, []);

  useEffect(() => {
    if (clipMode === "long_animate") {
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
  }, [url, clipMode]);

  const handleDiscoverLocalLlms = useCallback(async (silent = false) => {
    setIsDiscoveringLlms(true);
    try {
      const providers = await discoverLocalLlms();
      setLocalLlmProviders(providers);
      if (!providers.length) {
        if (!silent) toast.error("Belum menemukan LLM lokal. Pastikan Ollama/LM Studio/Jan sedang berjalan.");
        return;
      }
      const selected =
        providers.find((provider) => provider.base_url.includes(":11434") && provider.models.includes(DEFAULT_AI_MODEL)) ??
        providers.find((provider) => provider.base_url.includes(":11434")) ??
        providers[0];
      setAiBaseUrl(selected.base_url);
      if (selected.models.length) {
        setAiModel(selected.models.includes(DEFAULT_AI_MODEL) ? DEFAULT_AI_MODEL : selected.models[0]);
      }
      if (!silent) toast.success(`${providers.length} provider LLM lokal ditemukan`);
    } catch (discoverError) {
      if (!silent) toast.error(discoverError instanceof Error ? discoverError.message : "Gagal mencari LLM lokal");
    } finally {
      setIsDiscoveringLlms(false);
    }
  }, []);

  useEffect(() => {
    if (!aiEnabled || hasAutoDiscoveredLlms || localLlmProviders.length || isDiscoveringLlms) return;
    setHasAutoDiscoveredLlms(true);
    handleDiscoverLocalLlms(true).catch(() => undefined);
  }, [aiEnabled, handleDiscoverLocalLlms, hasAutoDiscoveredLlms, isDiscoveringLlms, localLlmProviders.length]);

  const handleAiEnabledChange = useCallback((value: boolean) => {
    setAiEnabled(value);
    if (value && !localLlmProviders.length && !isDiscoveringLlms) {
      handleDiscoverLocalLlms().catch(() => undefined);
    }
  }, [handleDiscoverLocalLlms, isDiscoveringLlms, localLlmProviders.length]);

  const handleTargetClipsChange = useCallback((value: number) => {
    setTargetClips(Math.max(0, Math.min(MAX_REQUESTED_CLIPS, maxClips, value)));
  }, [maxClips]);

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
  }, [aiBaseUrl, aiEnabled, aiModel, compilationTargetSeconds, storyText, storyFormat, storyAspectRatio]);

  const handleStartJob = useCallback(async (storyOverride?: string) => {
    const requestedMode: ClipMode = clipMode;
    const isStoryMode = requestedMode === "long_animate";
    const trimmedUrl = url.trim();
    const trimmedStory = prepareStoryInput(storyOverride ?? storyText, storyFormat);
    const isPresenter = isStoryMode && isArticlePresenterPrompt(trimmedStory);
    const isHypitQuick = isStoryMode && isHypitQuickPrompt(trimmedStory);
    const isHypitAuto = isStoryMode && isHypitAutoPrompt(trimmedStory);
    const effectiveStory = isStoryMode && !isHypitQuick ? hypitStoryBody(trimmedStory) : trimmedStory;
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
    if (!isStoryMode && !trimmedUrl) {
      setError("Link YouTube tidak boleh kosong.");
      return;
    }
    if (!isStoryMode && !confirmSourceRights) {
      setError("Konfirmasikan bahwa Anda memiliki hak/izin komersial atas audio dan visual sumber. Label Creative Commons saja tidak cukup.");
      return;
    }
    if (!isStoryMode && sourceProbe?.source_rights_risk) {
      setError("Sumber ini terindikasi rekaman broadcaster/media/studio. Edit biasa tidak menghapus hak cipta atau Content ID. Gunakan rekaman milik sendiri atau sumber lain dengan izin komersial audio dan visual yang dapat dibuktikan.");
      return;
    }
    if (!isStoryMode && effectiveMaxDuration <= minDuration) {
      setError(requestedMode === "short" ? `Durasi minimum Short harus di bawah ${MAX_SHORT_DURATION} detik.` : "Rentang segmen Long Highlight belum valid.");
      return;
    }

    setIsSubmitting(true);

    try {
      const nextJob = await toast.promise(
        createJob({
          url: !isStoryMode ? trimmedUrl : "",
          source_file: "",
          script_text: isStoryMode ? (isHypitQuick ? trimmedStory : effectiveStory) : "",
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
                ? isDirectedStoryboard ? compilationTargetSeconds : promptDurationSeconds(effectiveStory, compilationTargetSeconds)
                : Math.max(COMPILATION_MIN_SECONDS, Math.min(COMPILATION_MAX_SECONDS, compilationTargetSeconds)),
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
          required_hashtags: requiredHashtags.split(",").map((tag) => tag.trim()).filter(Boolean),
          require_creative_commons: !isStoryMode && requireCreativeCommons,
          confirm_source_rights: !isStoryMode && confirmSourceRights,
          confirm_long_animate_rights: isStoryMode && !isHypitQuick && confirmSourceRights,
          source_rights_evidence: "",
          provider_rights_evidence: isStoryMode && !isHypitQuick
            ? "Hak cerita dan ketentuan komersial provider AI telah ditinjau pengguna"
            : "",
          creator_perspective: "",
          creator_commentary_file: "",
          auto_upload_youtube: autoUploadYoutube,
          allow_reprocess_source: !isStoryMode && allowReprocessSource,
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
    activeJob, aiBaseUrl, aiEnabled, aiModel, allowReprocessSource, autoUploadYoutube, backgroundMode,
    burnSubtitles, camCorner, captionColor, captionFont, captionFontSize, captionOutline,
    captionOutlineColor, captionPosition, clipMode, compilationTargetSeconds, confirmSourceRights,
    cropMode, jobs, loadJobs, maxDuration, minDuration, setActiveJob, setJob, slowMotionNoVoice,
    sourceProbe, storyAspectRatio, storyFps, storyFormat, storyText, targetClips, url, videoQuality,
    visualMode,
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
          setUrl(restoredJob.request.url);
          setConfirmSourceRights(Boolean(restoredJob.request.confirm_source_rights));
        }
      })
      .catch(() => {
        window.sessionStorage.removeItem(TAB_JOB_STORAGE_KEY);
      });
  }, [setActiveJob, setJob]);

  const applyJobToForm = useCallback((selectedJob: ClipJob) => {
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
  }, []);

  const storyMode = useMemo(() => {
    const input = prepareStoryInput(storyText, storyFormat);
    return {
      horror: isHorrorCinemaPrompt(input),
      hypitQuick: isHypitQuickPrompt(input),
      presenter: isArticlePresenterPrompt(input),
    };
  }, [storyText, storyFormat]);

  return {
    isSubmitting,
    isBusy,
    hasSourceInput: Boolean(url.trim() || storyText.trim()),
    applyJobToForm,
    handleClipModeChange,
    quickStartProps: {
      url,
      storyText,
      storyFormat,
      storyAspectRatio,
      storyFps,
      onStoryFpsChange: setStoryFps,
      onStoryAspectRatioChange: (aspect: "9:16" | "16:9") => { setStoryAspectRatio(aspect); setStoryboardPreview(null); setStoryboardError(""); },
      onStoryFormatChange: (format: StoryInputFormat) => {
        setStoryFormat(format); setStoryboardPreview(null); setStoryboardError("");
        if (format === "horror") { setCompilationTargetSeconds(600); setStoryAspectRatio("16:9"); }
      },
      storyboardPreview,
      isGeneratingStoryboard,
      storyboardProgress,
      storyboardError,
      clipMode,
      videoDuration,
      sourceHistory,
      sourceProbe,
      isCheckingSourceHistory,
      allowReprocessSource,
      confirmSourceRights,
      isBusy,
      isSubmitting,
      error,
      onUrlChange: handleUrlChange,
      onStoryTextChange: handleStoryTextChange,
      onStoryboardChange: setStoryboardPreview,
      onGenerateStoryboard: () => { void handleGenerateStoryboard(); },
      onRenderStoryboard: handleRenderStoryboard,
      onClipModeChange: handleClipModeChange,
      onAllowReprocessSourceChange: setAllowReprocessSource,
      onConfirmSourceRightsChange: setConfirmSourceRights,
      onStart: () => { void handleStartJob(); },
    },
    controlProps: {
      storyAspectRatio: storyMode.horror ? "16:9" : storyMode.hypitQuick ? "9:16" : storyAspectRatio,
      clipMode,
      presentationMode: clipMode === "long_animate" && storyMode.presenter,
      fixedStoryDuration: clipMode === "long_animate" && storyMode.horror,
      cropMode,
      isBusy,
      isSubmitting,
      maxDuration,
      minDuration,
      compilationTargetSeconds: storyMode.horror ? 600 : compilationTargetSeconds,
      onCompilationTargetSecondsChange: setCompilationTargetSeconds,
      targetClips,
      maxClips: maxClips as number | null,
      videoDuration,
      videoQuality,
      onVideoQualityChange: setVideoQuality,
      onTargetClipsChange: handleTargetClipsChange,
      burnSubtitles,
      slowMotionNoVoice,
      captionFontSize,
      captionPosition,
      captionColor,
      captionFont,
      captionOutline,
      captionOutlineColor,
      onCaptionFontChange: setCaptionFont,
      onCaptionOutlineChange: setCaptionOutline,
      onCaptionOutlineColorChange: setCaptionOutlineColor,
      aiEnabled,
      autoUploadYoutube,
      onAutoUploadYoutubeChange: setAutoUploadYoutube,
      onCropModeChange: setCropMode,
      onMaxDurationChange: setMaxDuration,
      onMinDurationChange: setMinDuration,
      onBurnSubtitlesChange: setBurnSubtitles,
      onSlowMotionNoVoiceChange: setSlowMotionNoVoice,
      onCaptionFontSizeChange: setCaptionFontSize,
      onCaptionPositionChange: setCaptionPosition,
      onCaptionColorChange: setCaptionColor,
      onAiEnabledChange: handleAiEnabledChange,
    },
  };
}
