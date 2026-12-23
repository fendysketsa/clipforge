import { CheckCircle2, Clock3, Loader2, XCircle, type LucideIcon } from "lucide-react";
import type { ClipMode, JobStatus, VideoQuality } from "../types/clip.type";

export const DEFAULT_MIN_DURATION = 25;
export const DEFAULT_MAX_DURATION = 45;
export const MAX_SHORT_DURATION = 180;
export const VIRAL_QUALITY_FLOOR = 80;
export const DEFAULT_MODEL = "Systran/faster-whisper-medium";
export const DEFAULT_LANGUAGE = "id";
// Favor detail preservation for generated imagery and text-heavy social video.
export const DEFAULT_VIDEO_QUALITY: VideoQuality = "high";
export const DEFAULT_CLIP_MODE: ClipMode = "short";
export const COMPILATION_MIN_SECONDS = 300;
export const COMPILATION_MAX_SECONDS = 600;
export const COMPILATION_TARGET_SECONDS = COMPILATION_MIN_SECONDS;
export const DEFAULT_AI_ENABLED = true;
export const DEFAULT_AI_BASE_URL = "http://localhost:11434/v1";
export const DEFAULT_AI_MODEL = "llama3.2-id:latest";
export const DEFAULT_REQUIRED_HASHTAGS = "viralindonesia, trendingindonesia, kontenpilihan";
export const DEFAULT_CAPTION_FONT_SIZE = 8;
export const DEFAULT_CAPTION_POSITION = "bottom";
export const DEFAULT_CAPTION_COLOR = "#FFFFFF";
export const CAPTION_FONT_SIZE_MIN = 8;
export const CAPTION_FONT_SIZE_MAX = 24;
export const DEFAULT_CAPTION_FONT = "DejaVu Sans";
export const DEFAULT_CAPTION_OUTLINE = 0.5;
export const DEFAULT_CAPTION_OUTLINE_COLOR = "#000000";
// Maps backend font family -> a CSS stack for the live preview.
export const CAPTION_FONTS = [
  { value: "DejaVu Sans", label: "DejaVu Sans", css: '"DejaVu Sans", system-ui, sans-serif' },
  { value: "DejaVu Serif", label: "DejaVu Serif", css: '"DejaVu Serif", Georgia, serif' },
  { value: "Liberation Sans", label: "Liberation Sans", css: '"Liberation Sans", Arial, sans-serif' },
  { value: "Liberation Serif", label: "Liberation Serif", css: '"Liberation Serif", "Times New Roman", serif' },
  { value: "Noto Sans", label: "Noto Sans", css: '"Noto Sans", system-ui, sans-serif' },
] as const;
export const JOB_POLL_INTERVAL_MS = 2200;
export const ACTIVE_JOB_POLL_INTERVAL_MS = 1000;
export const RECENT_LOG_LIMIT = 10;
export const MAX_REQUESTED_CLIPS = 12;
export const VIDEO_QUALITY_OPTIONS: { value: VideoQuality; label: string; help: string }[] = [
  { value: "standard", label: "Standar", help: "Lebih cepat, ukuran file lebih kecil." },
  { value: "high", label: "Jernih", help: "Detail lebih tajam untuk Reels/Shorts." },
  { value: "max", label: "Maksimal", help: "Paling jernih, proses dan file lebih besar." },
];
export const LOCAL_LLM_PRESETS = [
  { label: "Ollama", baseUrl: "http://localhost:11434/v1" },
  { label: "LM Studio", baseUrl: "http://localhost:1234/v1" },
  { label: "Jan", baseUrl: "http://localhost:1337/v1" },
  { label: "LocalAI", baseUrl: "http://localhost:8080/v1" },
  { label: "Custom", baseUrl: "http://localhost:20128/v1" },
] as const;

export const statusCopy: Record<JobStatus, string> = {
  awaiting_approval: "Kantor AI",
  queued: "Queued",
  running: "Processing",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Dibatalkan",
};

export const statusIcon: Record<JobStatus, LucideIcon> = {
  awaiting_approval: Clock3,
  queued: Clock3,
  running: Loader2,
  completed: CheckCircle2,
  failed: XCircle,
  cancelled: XCircle,
};

export const TAB_JOB_STORAGE_KEY = "fendy-clipper.activeJobId.v1";
