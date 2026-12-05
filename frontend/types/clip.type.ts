export type JobStatus = "queued" | "running" | "completed" | "failed" | "cancelled";
export type YouTubeVisibility = "private" | "unlisted" | "public";
export type CropMode = "center" | "person" | "streamer";
export type VideoQuality = "standard" | "high" | "max";
export type ClipMode = "short" | "highlight_5m" | "long_animate";
export type VisualMode = "auto_fyp" | "cinematic" | "speaker_split" | "animated_3d" | "retro_tv";
export type BackgroundMode = "auto_clean" | "keep" | "mosque";
export type CamCorner = "auto" | "br" | "bl" | "tr" | "tl";
export type CaptionPosition = "upper" | "center" | "bottom";
export type CaptionFont =
  | "DejaVu Sans"
  | "DejaVu Serif"
  | "Liberation Sans"
  | "Liberation Serif"
  | "Noto Sans";
export type SourceMode = "url" | "upload";

export type ClipFile = {
  name: string;
  url: string;
  size_bytes: number;
  long_format?: "story" | "compilation" | null;
  long_fallback_reasons?: string[];
  title?: string | null;
  thumbnail_url?: string | null;
  thumbnail_variants?: string[];
  thumbnail_prompt?: string | null;
  social_caption?: string | null;
  fyp_score?: number | null;
  fyp_label?: string | null;
  fyp_reason?: string | null;
  hook?: string | null;
  pov?: string | null;
  core_message?: string | null;
  strengths?: string[];
  weaknesses?: string[];
  improvement_ideas?: string[];
  applied_edits?: string[];
  key_point_score?: number | null;
  loop_score?: number | null;
  retention_score?: number | null;
  narrative_arc_score?: number | null;
  narrative_arc_complete?: boolean | null;
  religious_context_safe?: boolean | null;
  context_recut_required?: boolean;
  religious_review_required?: boolean | null;
  religious_review_risk?: string | null;
  religious_claim_count?: number | null;
  religious_review_checks?: string[];
  source_context_before?: string | null;
  source_context_after?: string | null;
  boundary_quality?: string | null;
  output_resolution?: string | null;
  auditor_name?: string | null;
  audit_id?: string | null;
  growth_series?: string | null;
  growth_target_views?: number | null;
  growth_target_subscribers?: number | null;
  subscriber_intent_score?: number | null;
  growth_status?: string | null;
  growth_quality_gate_passed?: boolean | null;
  growth_next_action?: string | null;
  growth_checkpoints?: number[];
  render_experiment_id?: string | null;
  render_experiment_variant?: string | null;
  render_recipe_hash?: string | null;
  render_qc_passed?: boolean | null;
  render_qc_blocking?: boolean | null;
  render_qc_status?: string | null;
  render_qc_warnings?: string[];
  production_team_status?: string | null;
  production_research_brief?: string | null;
  production_editor_brief?: string | null;
  production_distribution_brief?: string | null;
  production_qc_brief?: string | null;
  production_qc_checks?: string[];
  tiktok_series_id?: string | null;
  tiktok_series_label?: string | null;
  tiktok_opening_hook?: string | null;
  tiktok_visual_recipe?: string | null;
  tiktok_cta?: string | null;
  tiktok_experiment_id?: string | null;
  tiktok_caption?: string | null;
  tiktok_series_identity_embedded?: boolean;
  youtube_upload_ready?: boolean | null;
  youtube_upload_issue?: string | null;
  tiktok_upload_issue?: string | null;
  automatic_repair_available?: boolean;
  monetization_strategy?: string[];
  is_correct: boolean;
};

export type ClipCandidate = {
  index: number;
  start: number;
  end: number;
  duration: number;
  score: number;
  title: string;
  reason: string;
  text: string;
  hook?: string;
  pov?: string;
  fyp_label?: string;
  strengths?: string[];
  weaknesses?: string[];
  improvement_ideas?: string[];
  applied_edits?: string[];
  key_point_score?: number;
  loop_score?: number;
  retention_score?: number;
  narrative_arc_score?: number;
  narrative_arc_complete?: boolean;
  religious_context_safe?: boolean;
  boundary_quality?: string;
  viral_score?: number;
  viral_label?: string;
  viral_quality_gate_passed?: boolean;
  viral_score_breakdown?: {
    hook_immediacy: number;
    standalone_clarity: number;
    payoff_ending: number;
    retention_density: number;
    emotional_practical_value: number;
    specificity_novelty: number;
    editability: number;
    metadata_fit: number;
  };
};

export type JobTelemetryPoint = {
  sequence: number;
  sampled_at: string;
  stage: string;
  operation?: string;
  clip_index: number | null;
  clip_total: number | null;
  job_cpu_percent: number;
  server_cpu_percent: number;
  job_memory_mb: number;
  gpu_utilization_percent: number | null;
  gpu_job_memory_mb: number;
  read_mb_s: number;
  write_mb_s: number;
  network_mb_s: number;
};

export type TelemetryAlert = {
  sequence: number;
  sampled_at: string;
  code: string;
  severity: "warning" | "critical";
  message: string;
  value: number;
  unit: string;
};

export type GpuTelemetry = {
  available: boolean;
  provider: string | null;
  reason: string | null;
  device_count: number;
  index: number | null;
  name: string | null;
  utilization_percent: number | null;
  memory_utilization_percent: number | null;
  memory_used_mb: number | null;
  memory_total_mb: number | null;
  memory_percent: number | null;
  temperature_c: number | null;
  power_w: number | null;
  driver_version: string | null;
  job_memory_mb: number;
  job_process_count: number;
  job_attributed: boolean;
};

export type JobTelemetry = {
  available: boolean;
  source: string;
  sampled_at: string;
  sequence: number;
  interval_seconds: number;
  active: boolean;
  root_pid: number | null;
  process_count: number;
  thread_count: number;
  cpu_capacity_cores: number;
  job_cpu_percent: number;
  job_cpu_core_percent: number;
  server_cpu_percent: number;
  load_1m: number;
  load_5m: number;
  load_15m: number;
  job_memory_mb: number;
  job_memory_percent: number;
  server_memory_used_mb: number;
  server_memory_total_mb: number;
  server_memory_percent: number;
  read_mb_s: number;
  write_mb_s: number;
  network_rx_mb_s: number;
  network_tx_mb_s: number;
  disk_free_gb: number;
  disk_used_percent: number;
  cpu_frequency_mhz: number | null;
  cpu_temperature_c: number | null;
  battery: {
    available: boolean;
    percent: number | null;
    plugged: boolean | null;
    seconds_left: number | null;
    source: string | null;
  };
  gpu: GpuTelemetry;
  peaks: {
    job_cpu_percent: number;
    server_cpu_percent: number;
    job_memory_mb: number;
    gpu_utilization_percent: number;
    io_mb_s: number;
    network_mb_s: number;
  };
  alerts: TelemetryAlert[];
  history: JobTelemetryPoint[];
};

export type JobProgressEvent = {
  stage: string;
  detail: string;
  percent: number;
  at: string;
};

export type AutomaticHandling = {
  state: "processing" | "waiting" | "archiving" | "archived" | "urgent" | "blocked";
  action: string;
  reason: string;
  next_check_at: string | null;
  urgent: boolean;
};

export type ClipJob = {
  id: string;
  status: JobStatus;
  created_at: string;
  updated_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  duration_seconds?: number | null;
  progress_percent?: number;
  progress_stage?: string | null;
  progress_detail?: string | null;
  progress_step?: number;
  progress_total_steps?: number;
  progress_clip_index?: number | null;
  progress_clip_total?: number | null;
  progress_history?: JobProgressEvent[];
  source_title?: string | null;
  source_url?: string | null;
  source_uploader?: string | null;
  download_diagnostics?: { version: number; category: string; transport_failure: boolean; recovered: boolean; evidence_retained: boolean; event_count: number } | null;
  repair_source_job_id?: string | null;
  repair_source_clip_url?: string | null;
  director_recovery?: {
    outcome?: string;
    summary?: string;
    attempted?: boolean;
    next_job_id?: string;
    next_source_title?: string;
  } | null;
  logs: string[];
  clips: ClipFile[];
  candidates: ClipCandidate[];
  error: string | null;
  automatic_handling?: AutomaticHandling | null;
  telemetry?: JobTelemetry | null;
  request: {
    target_platform?: "standard" | "facebook";
    facebook_niche?: "tech_daily" | "digital_simple" | "life_story";
    facebook_autopilot_key?: string;
    publication_review_required?: boolean;
    scheduled_original_story?: boolean;
    scheduled_theme_key?: string;
    url: string;
    source_file: string;
    script_text: string;
    creator_perspective: string;
    creator_commentary_file: string;
    source_rights_evidence: string;
    provider_rights_evidence: string;
    top: number | null;
    min_duration: number;
    max_duration: number;
    clip_mode: ClipMode;
    compilation_target_seconds: number;
    story_aspect_ratio?: "9:16" | "16:9";
    model: string;
    language: string;
    analyze_seconds: number | null;
    video_quality: VideoQuality;
    visual_mode: VisualMode;
    background_mode: BackgroundMode;
    burn_subtitles: boolean;
    slow_motion_no_voice: boolean;
    enhanced_edit: boolean;
    remove_running_text: boolean;
    auto_blur_watermarks: boolean;
    crop_mode: CropMode;
    cam_corner: CamCorner;
    caption_font_size: number;
    caption_position: CaptionPosition;
    caption_color: string;
    caption_font: CaptionFont;
    caption_outline: number;
    caption_outline_color: string;
    require_creative_commons: boolean;
    confirm_source_rights: boolean;
    confirm_long_animate_rights: boolean;
    automatic_topic_rebuild?: boolean;
    auto_upload_youtube: boolean;
    allow_reprocess_source?: boolean;
    review_only?: boolean;
    ai_enabled: boolean;
    ai_base_url: string;
    ai_model: string;
  };
};

export type CreateClipJobInput = {
  url?: string;
  source_file?: string;
  script_text?: string;
  creator_perspective?: string;
  creator_commentary_file?: string;
  source_rights_evidence?: string;
  provider_rights_evidence?: string;
  top?: number;
  min_duration: number;
  max_duration: number;
  clip_mode?: ClipMode;
  compilation_target_seconds?: number;
  story_aspect_ratio?: "9:16" | "16:9";
  model: string;
  language: string;
  analyze_seconds?: number | null;
  video_quality?: VideoQuality;
  visual_mode?: VisualMode;
  background_mode?: BackgroundMode;
  burn_subtitles: boolean;
  slow_motion_no_voice?: boolean;
  enhanced_edit?: boolean;
  remove_running_text?: boolean;
  auto_blur_watermarks?: boolean;
  crop_mode: CropMode;
  cam_corner?: CamCorner;
  caption_font_size?: number;
  caption_position?: CaptionPosition;
  caption_color?: string;
  caption_font?: CaptionFont;
  caption_outline?: number;
  caption_outline_color?: string;
  required_hashtags?: string[];
  require_creative_commons?: boolean;
  confirm_source_rights?: boolean;
  confirm_long_animate_rights?: boolean;
  auto_upload_youtube?: boolean;
  allow_reprocess_source?: boolean;
  review_only?: boolean;
  ai_enabled?: boolean;
  ai_base_url?: string;
  ai_model?: string;
  ai_api_key?: string;
};

export type StoryboardPreviewScene = {
  index: number;
  title: string;
  narration: string;
  visual_prompt: string;
  image_prompt: string;
  shots: string[];
  shot_plan: Array<{
    index: number;
    visual_prompt: string;
    image_prompt: string;
    framing: string;
    subject_placement: string;
    camera_angle: string;
    camera_motion: string;
    director_direction: string;
    property_direction: string;
  }>;
  camera_motion: string;
  color_mood: string;
  narrative_role: string;
  director_direction: string;
  property_direction: string;
  on_screen_text: string;
  dialogue_turns: Array<{
    speaker: string;
    gender: "male" | "female" | "neutral";
    text: string;
  }>;
  keyframe_file: string;
  image_url: string;
  image_status: "ready" | "pending" | "error";
  image_error: string;
};

export type StoryboardPreview = {
  storyboard_id: string;
  story_aspect_ratio?: "9:16" | "16:9";
  title: string;
  hook: string;
  core_message: string;
  art_bible: string;
  character_bible: string;
  location_bible: string;
  director_bible: string;
  property_bible: string;
  production_script: string;
  scenes: StoryboardPreviewScene[];
  expansion: Record<string, unknown>;
  image_provider: {
    ready: boolean;
    provider: string;
    model: string;
    message: string;
  };
  animation_mode: string;
};

export type SourceHistoryJob = {
  job_id: string;
  status: JobStatus;
  created_at: string;
  source_title?: string | null;
  clip_mode: ClipMode;
  clip_count: number;
};

export type SourceHistoryCheck = {
  input_url: string;
  normalized_url?: string | null;
  valid_youtube_url: boolean;
  found: boolean;
  archived: boolean;
  last_processed_at?: string | null;
  usage_count?: number;
  has_short_clips: boolean;
  has_highlight_5m: boolean;
  attempted_modes: ClipMode[];
  matches: SourceHistoryJob[];
};

export type SourceUsageLogEntry = {
  job_id: string;
  source_url: string;
  source_title?: string | null;
  source_uploader?: string | null;
  clip_mode: ClipMode;
  processed_at: string;
  clip_count: number;
  output_names: string[];
  processing_duration_seconds?: number | null;
  compilation_target_seconds?: number | null;
  auto_upload_youtube: boolean;
  source_views?: number | null;
  source_views_per_day?: number | null;
  source_age_days?: number | null;
  source_viral_score?: number | null;
};

export type SourceUsageLogResponse = {
  items: SourceUsageLogEntry[];
  folders: SourceUsageFolder[];
  total: number;
  unique_sources: number;
};

export type SourceUsageFolder = {
  key: string;
  year: number;
  month: number;
  total: number;
  unique_sources: number;
  short_count: number;
  long_count: number;
};

export type YouTubeConfig = {
  enabled: boolean;
  playwright_installed: boolean;
  auth_state_exists: boolean;
  auth_state_path: string;
  auth_status_message?: string | null;
  upload_uses_cdp?: boolean;
  direct_profile_upload?: boolean;
  chromium_profile_ready?: boolean;
  chromium_profile_path?: string;
  default_visibility: YouTubeVisibility;
  default_made_for_kids: boolean;
  default_tags: string[];
  default_playlist: string;
  target_channel: string;
  target_email: string;
  auto_upload_count: number;
  upload_all_above_fyp_target: boolean;
  public_daily_limit: number;
  public_min_gap_hours: number;
  public_cadence_message: string;
  active_upload_id?: string | null;
};

export type DailyBoostAction = {
  kind: "remix" | "repair";
  video_id: string;
  url?: string;
  title?: string;
  reason?: string;
  status?: string;
  job_status?: string;
  job_id?: string;
  manifest?: string;
  artifacts?: string[];
  error?: string;
  signals?: Record<string, unknown>;
};

export type DailyBoostSnapshot = {
  enabled: boolean;
  day: string;
  timezone: string;
  per_day: number;
  hard_max_per_day: number;
  remaining: number;
  start_hour_wib: number;
  channel_id: string;
  actions: DailyBoostAction[];
  plan: DailyBoostAction[];
  candidate_count: number;
  channel_median_views_per_day: number;
  channel_videos: number;
  remix_duration_seconds: [number, number];
  error: string;
  note: string;
  status?: string;
  executed?: Array<{ kind: string; video_id: string; status: string }>;
};

export type YouTubeUploadJob = {
  attention_archived_at?: string | null;
  attention_disposition?: string;
  attention_archive_reason?: string;
  publish_at?: string | null;
  file_selection_started?: boolean;
  id: string;
  source_job_id: string;
  clip_url: string;
  clip_name: string;
  status: JobStatus;
  created_at: string;
  updated_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  duration_seconds?: number | null;
  title: string;
  description: string;
  thumbnail_url?: string | null;
  thumbnail_attached?: boolean;
  altered_content?: boolean;
  visibility: YouTubeVisibility;
  made_for_kids: boolean;
  tags: string[];
  playlist: string;
  playlist_confirmed?: boolean;
  target_channel: string;
  dry_run: boolean;
  video_url?: string | null;
  upload_confirmed?: boolean;
  clip_sha256?: string | null;
  queue_position?: number | null;
  queue_total?: number | null;
  clip_delete_after?: string | null;
  clip_deleted_at?: string | null;
  clip_delete_error?: string | null;
  clip_cleanup_hold_reason?: string | null;
  clip_cleanup_retry_at?: string | null;
  clip_cleanup_started_at?: string | null;
  clip_cleanup_current_step?: string | null;
  clip_cleanup_completed_steps?: string[];
  clip_cleanup_step_details?: Record<string, {
    started_at: string;
    completed_at?: string | null;
    duration_ms?: number | null;
    removed_items: number;
  }>;
  growth_series?: string;
  render_experiment_id?: string;
  render_experiment_variant?: string;
  render_recipe_hash?: string;
  render_qc_passed?: boolean | null;
  render_qc_status?: string;
  render_qc_warnings?: string[];
  growth_target_views: number;
  growth_target_subscribers: number;
  performance_status: "not_measured" | "learning" | "views_target_met" | "target_met";
  performance_diagnosis: string[];
  performance_snapshots: Array<{
    captured_at: string;
    source: "youtube_analytics" | "youtube_public" | "manual";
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
  }>;
  backend_now?: string | null;
  clip_delete_remaining_seconds?: number | null;
  logs: string[];
  error?: string | null;
};

export type TikTokConfig = {
  enabled: boolean;
  playwright_installed: boolean;
  auth_state_exists: boolean;
  auth_state_path: string;
  auth_status_message: string;
  chromium_profile_ready: boolean;
  chromium_profile_path: string;
  chromium_profile_directory: string;
  target_handle: string;
  target_email: string;
  default_visibility: "only_you" | "public";
  auto_upload_count: number;
  active_upload_id?: string | null;
};

export type TikTokUploadJob = {
  attention_archived_at?: string | null;
  attention_disposition?: string;
  attention_archive_reason?: string;
  queued_at?: string | null;
  auto_retry_count?: number;
  auto_retry_at?: string | null;
  auto_retry_reason?: string;
  submission_started?: boolean;
  submission_accepted?: boolean;
  id: string;
  source_job_id: string;
  clip_url: string;
  clip_name: string;
  status: JobStatus;
  created_at: string;
  updated_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  duration_seconds?: number | null;
  caption: string;
  visibility: "only_you" | "public";
  target_handle: string;
  target_email: string;
  dry_run: boolean;
  profile_url?: string | null;
  upload_confirmed: boolean;
  clip_sha256?: string | null;
  series_id: string;
  series_label: string;
  opening_hook: string;
  visual_recipe: string;
  cta: string;
  experiment_id: string;
  metrics_to_track: string[];
  performance_snapshots: Array<{
    captured_at: string;
    source: "manual";
    views: number;
    watched_full_percentage?: number | null;
    average_watch_time_seconds?: number | null;
    likes?: number | null;
    comments?: number | null;
    shares?: number | null;
    saves?: number | null;
    followers_gained?: number | null;
  }>;
  queue_position?: number | null;
  queue_total?: number | null;
  logs: string[];
  error?: string | null;
};

export type TikTokSessionStatus = {
  ok: boolean;
  target_handle: string;
  state_path: string;
  message: string;
  logs: string[];
  error?: string | null;
};

export type YouTubeLoginStatus = {
  active: boolean;
  started_at?: string | null;
  finished_at?: string | null;
  error?: string | null;
  logs: string[];
};

export type YouTubeCdpRefreshStatus = {
  started: boolean;
  cdp_ready: boolean;
  started_at: string;
  command: string[];
  log_path: string;
  message: string;
  logs: string[];
};

export type YouTubeCdpRepairStatus = {
  ok: boolean;
  cdp_ready: boolean;
  session_ready: boolean;
  hydrated: boolean;
  profile_sync_requested?: boolean;
  source_profile_ready?: boolean;
  source_profile_path?: string;
  cookies_imported?: boolean;
  cookie_count?: number;
  youtube_cookie_count?: number;
  storage_state_path?: string;
  login_required?: boolean;
  started_at: string;
  message: string;
  refresh?: YouTubeCdpRefreshStatus | null;
  error?: string | null;
  logs: string[];
};

export type IslamicContentNiche =
  | "auto"
  | "faith_prophets_converts"
  | "islamic_practical_life"
  | "islamic_current_viral"
  | "islamic_politics_society"
  | "islamic_podcast_dialogue"
  | "quran_hadith_spirituality"
  | "muslim_family_lifestyle"
  | "religion_culture_interfaith"
  | "islamic_mental_health"
  | "kindness_social_good"
  | "halal_wealth"
  | "fiqih_harian"
  | "islamic_history";

export type ViralContentSource = {
  rank: number;
  url: string;
  title: string;
  uploader: string;
  duration?: number | null;
  definition?: string;
  height?: number | null;
  views: number;
  views_per_day: number;
  engagement_rate: number;
  age_days?: number | null;
  likes?: number | null;
  license?: string | null;
  rights_verified: boolean;
  license_metadata_verified?: boolean;
  source_preflight?: "passed" | "review" | "blocked";
  content_id_risk?: "review" | "high";
  content_id_risk_reasons?: string[];
  source_rights_review_reasons?: string[];
  score: number;
  viral_score: number;
  momentum_score: number;
  information_score: number;
  niche: IslamicContentNiche;
  niche_label: string;
  niche_score: number;
  language_score: number;
  search_provider?: "youtube_data_api" | "yt_dlp_fallback";
  search_elapsed_ms?: number;
  trend_signal_score?: number;
  trend_matches?: string[];
  filter_match?: "exact" | "adaptive";
  relaxed_filters?: string[];
  ranking_reason: string;
};

export type ViralSearchFilters = {
  duration_filter: "any" | "under_3" | "between_3_20" | "over_20";
  upload_date_filter: "today" | "this_week" | "this_month" | "this_year";
  definition_filter: "any" | "hd";
  sort_order: "popularity" | "relevance" | "newest";
};

export type ViralContentSearchRequest = ViralSearchFilters & {
  niche: IslamicContentNiche;
  video_count?: number;
  max_age_days?: number;
  min_views?: number;
  exclude_urls?: string[];
};

export type AutoViralRequest = {
  niche?: IslamicContentNiche;
  video_count?: number;
  clips_per_video?: number;
  search_limit_per_query?: number;
  min_source_duration?: number;
  max_source_duration?: number;
  min_views?: number;
  max_age_days?: number;
  duration_filter?: ViralSearchFilters["duration_filter"];
  upload_date_filter?: ViralSearchFilters["upload_date_filter"];
  definition_filter?: ViralSearchFilters["definition_filter"];
  sort_order?: ViralSearchFilters["sort_order"];
  top?: number | null;
  min_duration?: number;
  max_duration?: number;
  video_quality?: VideoQuality;
  visual_mode?: VisualMode;
  background_mode?: BackgroundMode;
  crop_mode?: CropMode;
  burn_subtitles?: boolean;
  slow_motion_no_voice?: boolean;
  ai_enabled?: boolean;
  ai_base_url?: string;
  ai_model?: string;
  ai_api_key?: string;
  source_urls?: string[];
  auto_upload_youtube?: boolean;
  source_rights_confirmed?: boolean;
  source_rights_evidence?: string;
  creator_perspective?: string;
  create_paired_long_video?: boolean;
  paired_long_duration?: number;
  auto_publish_paired_long_video?: boolean;
};

export type AutoViralRun = {
  id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  created_at: string;
  updated_at: string;
  finished_at?: string | null;
  trigger: "manual" | "schedule" | "search";
  request: AutoViralRequest;
  message: string;
  progress_percent: number;
  progress_stage: string;
  progress_current: number;
  progress_total: number;
  search_provider?: string | null;
  selected_sources: ViralContentSource[];
  processed: Record<string, unknown>[];
  retry_count: number;
  errors: string[];
  logs: string[];
};

export type AutoViralScheduleStatus = {
  short_schedule_policy_version?: number;
  short_schedule_daily_limit?: number;
  short_schedule_timezone?: string;
  daily_plan_version?: number;
  daily_plan?: {
    enabled: boolean;
    day: string;
    timezone: string;
    total_target: number;
    total_uploaded: number;
    total_used: number;
    long_production_enabled?: boolean;
    long_rejected_today?: number;
    lanes: Record<"scheduled_short" | "private_short" | "long", {
      label: string; target: number; uploaded: number; active: number;
      ready: number; held: number; used: number; remaining: number;
    }>;
  };
  activity_version?: number;
  reported_at?: string;
  activity?: {
    state: string;
    label: string;
    detail: string;
    progress_percent: number | null;
    stage?: string | null;
    updated_at?: string | null;
    source_title?: string | null;
  };
  scheduler_health?: {
    last_tick_at: string | null;
    last_checked_at: string | null;
    phase: string;
    last_error: string | null;
    long_production_status?: string;
  };
  capacity?: {
    enabled: boolean;
    daily_mode?: boolean;
    scheduled_count: number;
    scheduled_limit: number;
    private_count: number;
    private_limit: number;
  };
  upload_queue?: Record<"youtube" | "tiktok", { queued: number; running: number }>;
  last_run_status?: string | null;
  last_run_message?: string | null;
  enabled: boolean;
  interval_hours: number;
  run_on_startup: boolean;
  once_per_boot: boolean;
  scheduler_running: boolean;
  boot_delay_minutes: number;
  post_clip_upload_delay_minutes: number;
  background_upload_enabled: boolean;
  paired_long_video_enabled: boolean;
  paired_long_duration: number;
  paired_long_auto_public_enabled: boolean;
  active_run_id?: string | null;
  last_run_id?: string | null;
  last_started_at?: string | null;
  last_finished_at?: string | null;
  next_run_at?: string | null;
  message: string;
};
