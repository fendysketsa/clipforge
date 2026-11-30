import hashlib
import json
import importlib.util
import os
import subprocess
from datetime import date
from pathlib import Path

import clipper as clipper_module

from clipper import (
    AVAILABLE_FONTS,
    ActiveSpeakerSplitProfile,
    CameraAngleCue,
    CaptionStyle,
    ClipCandidate,
    CodexEditPlan,
    EmbeddedSplitProfile,
    MultiPersonProfile,
    ReactionCue,
    SoundEffectCue,
    SoundEffectTrack,
    TranscriptSegment,
    WatermarkRegion,
    _hex_to_ass_color,
    add_editorial_card_sound_cues,
    adaptive_text_backdrop_split_filter,
    attach_monetization_provenance,
    apply_codex_audio_cues,
    animated_3d_fallback_filter,
    animated_3d_look_filter,
    analyze_render_quality,
    analyze_source_cinematic_profile,
    analyze_embedded_split_frame,
    analyze_text_heavy_backdrop,
    apply_codex_structural_edit,
    auto_fyp_visual_plan,
    background_music_render_policy,
    build_candidate_pool,
    build_subtitle_style,
    candidate_fyp_analysis,
    candidate_story_metrics,
    clean_detail_edit_filter,
    channel_watermark_filter,
    claim_rebuttal_profile,
    contrast_banter_profile,
    cinematic_clean_finish_filter,
    cinematic_smoke_overlay_filter,
    cinematic_pov_windows,
    clip_has_islamic_context,
    clip_topic_hashtags,
    codex_edit_plan,
    codex_growth_blueprint,
    clean_transcript_text,
    configure_huggingface_environment,
    contextual_audio_mix_filter,
    contextual_background_asset,
    contextual_sound_effect_cues,
    content_edit_variation,
    creative_director_plan,
    creator_commentary_mix_filter,
    detect_visual_theme,
    editorial_motion_style,
    delayed_punchline_profile,
    designed_thumbnail_filter,
    detect_reaction_cues,
    detect_static_watermark_region,
    embedded_split_subject_filter,
    evidence_stage_overlay_filter,
    emphasis_timestamps,
    ensure_rendered_duration,
    editorial_card_text,
    editorial_transformation_profile,
    enhanced_edit_filter,
    extended_short_story_profile,
    fallback_social_caption,
    fendy_auditor_identity,
    ffmpeg_clean_metadata_args,
    ffmpeg_fendy_provenance_metadata_args,
    five_k_experiment_readiness,
    first_30_retention_profile,
    format_social_description,
    has_suspicious_public_copy,
    hook_banner_text,
    highlight_caption_keyword,
    intro_particle_burst_filters,
    islamic_story_radar_profile,
    islamic_editorial_lane,
    is_source_branding_segment,
    landscape_compilation_edit_filter,
    landscape_compilation_frame_filter,
    landscape_speaker_split_filter,
    load_background_music_catalog,
    load_sound_effect_catalog,
    long_form_subscribe_overlay_filter,
    localized_watermark_blur_filter,
    modern_blurred_video_frame_filter,
    modern_gradient_border_filters,
    micro_thesis_profile,
    one_k_experiment_readiness,
    one_k_long_form_readiness,
    payoff_banner_text,
    pov_banner_text,
    quran_outro_overlay_filter,
    remove_running_text_filter,
    retro_tv_look_filter,
    religious_context_integrity_profile,
    religious_claim_review_packet,
    retime_srt_for_playback_rate,
    refresh_candidate_export_context,
    resolve_codex_ideas,
    scale_watermark_region,
    score_window,
    watermark_probe_skip_reason,
    watermark_preview_filter,
    scheduled_social_card_layout_filter,
    scheduled_social_card_layout_profile,
    scheduled_reaction_avatar_layout_filter,
    scheduled_reaction_avatar_layout_profile,
    select_multi_person_profiles,
    select_background_music_track,
    select_local_sound_effect_tracks,
    select_split_companion_candidates,
    segments_for_clip,
    split_subtitle_text,
    visible_creator_perspective,
    subtitle_cues,
    shorts_cover_frame_timestamp,
    shorts_engagement_prompt,
    shorts_cta_overlay_filter,
    shorts_mid_subscribe_pulse_filter,
    shorts_cta_voiceover_mix_filter,
    shorts_cta_voiceover_text,
    shorts_policy_compliance,
    shorts_should_protect_payoff,
    short_narrative_arc_profile,
    social_anecdote_profile,
    smart_transcript_segments,
    subscribe_value_prompt,
    subscriber_intent_profile,
    structured_comparison_profile,
    thumbnail_story_copy,
    topic_motion_overlay_filters,
    truthful_payoff_teaser_filter,
    two_k_experiment_readiness,
    transcription_decode_options,
    viral_title_overlay_filter,
    virtual_camera_angle_cues,
    visual_theme_profile,
    vertical_clean_detail_crop_filter,
    vertical_active_speaker_split_filter,
    vertical_multi_person_context_filter,
    write_dynamic_ass,
    youtube_policy_snapshot,
)
from islamic_text import QURAN_OUTRO_QUOTES, select_quran_outro_quote


def test_hex_to_ass_color_basic():
    # ASS uses &HAABBGGRR. White stays white, alpha 00.
    assert _hex_to_ass_color("#FFFFFF") == "&H00FFFFFF"
    # Pure red -> BGR puts red last.
    assert _hex_to_ass_color("#FF0000") == "&H000000FF"
    # Pure blue -> blue first.
    assert _hex_to_ass_color("#0000FF") == "&H00FF0000"


def test_hex_to_ass_color_shorthand():
    assert _hex_to_ass_color("#FFF") == "&H00FFFFFF"


def test_hex_to_ass_color_invalid_falls_back():
    assert _hex_to_ass_color("nonsense") == "&H00FFFFFF"


def test_cinematic_smoke_uses_low_resolution_procedural_layer_for_shorts():
    value = cinematic_smoke_overlay_filter("vertical_short", variation=2)

    assert "nullsrc=size=270x480:rate=15" in value
    assert "geq=r='255':g='255':b='255':a='clip(" in value
    assert "scale=1080:1920:flags=bilinear" in value
    assert "[smoke_base][smoke_layer]overlay=0:0:shortest=1" in value


def test_cinematic_smoke_supports_landscape_long_form():
    value = cinematic_smoke_overlay_filter("landscape_compilation", variation=5)

    assert "nullsrc=size=480x270:rate=15" in value
    assert "gblur=sigma=4" in value
    assert "scale=1920:1080:flags=bilinear" in value


def test_creative_director_ai_plan_changes_executable_edit_controls(monkeypatch):
    clip = ClipCandidate(
        1,
        0,
        32,
        32,
        88,
        "Cerita dengan kejutan",
        "test",
        "Kenapa hasilnya berbeda? Awalnya biasa saja, tetapi ternyata jawabannya muncul di akhir.",
        hook="Kenapa hasilnya berbeda?",
        loop_score=60,
    )
    segments = [
        TranscriptSegment(0, 3, "Kenapa hasilnya berbeda?"),
        TranscriptSegment(12, 17, "Tetapi ternyata jawabannya muncul di akhir."),
    ]
    config = clipper_module.AIConfig(
        enabled=True,
        base_url="http://example.test/v1",
        model="director-test",
    )
    monkeypatch.setattr(
        clipper_module,
        "chat_completion",
        lambda *_args, **_kwargs: json.dumps(
            {
                "pacing": "dynamic",
                "hook_treatment": "direct_speech",
                "payoff_treatment": "semantic_loop",
                "reaction_policy": "contextual",
                "sound_style": "contextual",
                "surprise_treatment": "reveal_punch_in",
                "music_arc": "build_then_drop",
                "editorial_intent": "Menjaga setup lalu mempercepat reveal",
                "reason": "Pertanyaan membuka cerita dan jawaban baru muncul di akhir.",
            }
        ),
    )

    plan = creative_director_plan(clip, segments, "vertical_short", config)

    assert plan["creative_director"]["source"] == "ai"
    assert plan["creative_director"]["model"] == "director-test"
    assert plan["opening_context_seconds"] <= 1.15
    assert plan["visual_restraint"]["maximum_virtual_camera_cuts"] >= 5
    assert plan["visual_restraint"]["maximum_sound_effects"] == 3
    assert plan["creative_director"]["surprise_beat"]["source_grounded"] is True
    assert plan["creative_director"]["surprise_beat"]["start"] > 12
    assert plan["creative_director"]["music_arc"] == "build_then_drop"


def test_creative_director_cannot_sensationalize_reverent_content(monkeypatch):
    clip = ClipCandidate(
        1,
        0,
        35,
        35,
        91,
        "Makna ayat",
        "test",
        "Ayat Al-Qur'an ini mengajarkan doa dan kesabaran.",
        hook="Apa makna ayat ini?",
        loop_score=0,
    )
    config = clipper_module.AIConfig(True, "http://example.test/v1", "director-test")
    monkeypatch.setattr(
        clipper_module,
        "chat_completion",
        lambda *_args, **_kwargs: json.dumps(
            {
                "pacing": "dynamic",
                "hook_treatment": "direct_speech",
                "payoff_treatment": "semantic_loop",
                "reaction_policy": "contextual",
                "sound_style": "contextual",
                "surprise_treatment": "reaction_snap",
                "music_arc": "build_then_drop",
                "editorial_intent": "Buat ayat terasa dramatis",
                "reason": "Model meminta efek maksimal.",
            }
        ),
    )

    plan = creative_director_plan(
        clip,
        [TranscriptSegment(0, 8, clip.text)],
        "vertical_short",
        config,
    )
    direction = plan["creative_director"]

    assert direction["pacing"] == "measured"
    assert direction["reaction_policy"] == "none"
    assert direction["sound_style"] == "dialogue_only"
    assert direction["payoff_treatment"] == "natural_hold"
    assert direction["surprise_treatment"] == "none"
    assert direction["surprise_beat"] is None
    assert direction["music_arc"] == "none"
    assert direction["safety_override_applied"] is True
    assert plan["visual_restraint"]["maximum_virtual_camera_cuts"] <= 2
    assert plan["visual_restraint"]["maximum_sound_effects"] == 0
    assert plan["visual_restraint"]["cinematic_smoke_allowed"] is False


def test_creative_director_invalid_ai_response_uses_deterministic_fallback(monkeypatch):
    clip = ClipCandidate(
        1,
        0,
        30,
        30,
        80,
        "Tips",
        "test",
        "Tiga langkah praktis yang bisa dilakukan hari ini.",
    )
    config = clipper_module.AIConfig(True, "http://example.test/v1", "director-test")
    monkeypatch.setattr(
        clipper_module,
        "chat_completion",
        lambda *_args, **_kwargs: '{"pacing":"chaos"}',
    )

    plan = creative_director_plan(
        clip,
        [TranscriptSegment(0, 5, clip.text)],
        "vertical_short",
        config,
    )

    assert plan["creative_director"]["source"] == "heuristic_fallback"
    assert plan["creative_director"]["pacing"] in clipper_module.CREATIVE_DIRECTOR_PACING


def test_creative_director_drops_unsubstantiated_surprise_and_music_drop(monkeypatch):
    clip = ClipCandidate(
        1,
        0,
        30,
        30,
        80,
        "Penjelasan",
        "test",
        "Penjelasan berjalan tenang dari awal sampai akhir.",
    )
    config = clipper_module.AIConfig(True, "http://example.test/v1", "director-test")
    monkeypatch.setattr(
        clipper_module,
        "chat_completion",
        lambda *_args, **_kwargs: json.dumps(
            {
                "pacing": "balanced",
                "hook_treatment": "context_card",
                "payoff_treatment": "natural_hold",
                "reaction_policy": "authentic_only",
                "sound_style": "subtle_accents",
                "surprise_treatment": "reaction_snap",
                "music_arc": "build_then_drop",
                "editorial_intent": "Menjelaskan isi sumber dengan tenang",
                "reason": "Tidak ada pembalikan makna yang eksplisit.",
            }
        ),
    )

    plan = creative_director_plan(
        clip,
        [TranscriptSegment(8, 13, clip.text)],
        "vertical_short",
        config,
    )

    assert plan["creative_director"]["source"] == "ai"
    assert plan["creative_director"]["surprise_treatment"] == "none"
    assert plan["creative_director"]["surprise_beat"] is None
    assert plan["creative_director"]["music_arc"] == "steady_ducked"


def test_scheduled_human_editor_prompt_prioritizes_real_gameplay_story(monkeypatch):
    monkeypatch.setenv("SHORTS_SCHEDULED_HUMAN_EDITOR_ENABLED", "true")

    prompt = clipper_module.candidate_editor_system_prompt()

    assert "selective human editor" in prompt
    assert "gameplay alone is not a story" in prompt
    assert "random noise" in prompt


def test_scheduled_contextual_audio_adds_ducked_music_without_random_beats(monkeypatch):
    monkeypatch.setenv("SHORTS_SCHEDULED_CONTEXTUAL_AUDIO_ENABLED", "true")
    clip = ClipCandidate(
        1,
        0,
        30,
        30,
        86,
        "Roblox gagal lalu comeback",
        "test",
        "Kami gagal di obby, mengubah strategi, lalu berhasil bersama pada percobaan terakhir.",
        hook="Kenapa strategi pertama gagal?",
    )

    plan = creative_director_plan(
        clip,
        [TranscriptSegment(0, 8, clip.text)],
        "vertical_short",
        None,
    )
    direction = plan["creative_director"]

    assert direction["music_arc"] == "steady_ducked"
    assert direction["sound_style"] in {"subtle_accents", "contextual"}
    assert direction["surprise_beat"] is None


def test_huggingface_environment_supports_public_model_without_token(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("HUGGING_FACE_HUB_TOKEN", raising=False)
    monkeypatch.delenv("HF_HUB_VERBOSITY", raising=False)
    monkeypatch.delenv("HF_HUB_DISABLE_PROGRESS_BARS", raising=False)

    assert configure_huggingface_environment() is False
    assert "HF_TOKEN" not in os.environ
    assert os.environ["HF_HUB_VERBOSITY"] == "error"
    assert os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] == "1"


def test_huggingface_environment_accepts_legacy_token_without_logging_it(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setenv("HUGGING_FACE_HUB_TOKEN", "hf_test_secret")

    assert configure_huggingface_environment() is True
    assert os.environ["HF_TOKEN"] == "hf_test_secret"


def test_build_subtitle_style_upper():
    style = build_subtitle_style(CaptionStyle(position="upper"))
    assert "Alignment=6" in style
    assert "FontName=DejaVu Sans" in style
    assert "FontSize=8" in style
    assert "MarginL=36" in style
    assert "MarginR=36" in style
    assert "MarginV=70" in style
    assert "BackColour=&HC8000000" in style
    assert "BorderStyle=1" in style
    assert "Outline=0.5" in style
    assert "Shadow=0.35" in style
    assert "Blur=0.35" in style
    assert "WrapStyle=0" in style


def test_build_subtitle_style_center():
    style = build_subtitle_style(CaptionStyle(position="center"))
    assert "Alignment=10" in style
    assert "MarginV=0" in style


def test_build_subtitle_style_bottom():
    style = build_subtitle_style(CaptionStyle(position="bottom"))
    assert "Alignment=2" in style
    assert "MarginV=50" in style


def test_build_subtitle_style_defaults_to_face_safe_bottom():
    style = build_subtitle_style(CaptionStyle())

    assert "Alignment=2" in style
    assert "MarginV=50" in style


def test_build_subtitle_style_font_whitelist():
    style = build_subtitle_style(CaptionStyle(font_family="Liberation Serif"))
    assert "FontName=Liberation Serif" in style
    # Unknown font falls back to default.
    bad = build_subtitle_style(CaptionStyle(font_family="Comic Sans; rm -rf"))
    assert "FontName=DejaVu Sans" in bad


def test_build_subtitle_style_outline_clamped():
    style = build_subtitle_style(CaptionStyle(outline_width=999))
    assert "Outline=8" in style
    style_zero = build_subtitle_style(CaptionStyle(outline_width=-5))
    assert "Outline=0" in style_zero


def test_build_subtitle_style_font_size_clamped():
    assert "FontSize=6" in build_subtitle_style(CaptionStyle(font_size=2))
    assert "FontSize=120" in build_subtitle_style(CaptionStyle(font_size=500))


def test_channel_watermark_uses_the_real_channel_emblem_without_a_box():
    vertical = channel_watermark_filter("vertical_short")
    landscape = channel_watermark_filter("landscape_compilation")

    assert "ryuundy-watermark-v2.svg" in vertical
    assert "FENDY" not in vertical
    assert "FND-" not in vertical
    assert "drawbox" not in vertical
    assert "scale=208:208" in vertical
    assert "scale=216:216" in landscape
    assert "x='(main_w-overlay_w)/2':y='(main_h-overlay_h)*0.46'" in vertical


def test_fendy_auditor_identity_is_stable_unique_and_transparent():
    first = ClipCandidate(1, 0, 30, 30, 90, "Hikmah Sabar", "test", "Sabar itu perlu dilatih.")
    second = ClipCandidate(2, 30, 60, 30, 90, "Hikmah Syukur", "test", "Syukur mengubah cara pandang.")

    first_audit = fendy_auditor_identity(first, "vertical_short")
    repeated_audit = fendy_auditor_identity(first, "vertical_short")
    second_audit = fendy_auditor_identity(second, "vertical_short")

    assert first_audit == repeated_audit
    assert first_audit["name"] == "Fendy"
    assert first_audit["brand"] == "Fendy Clipper"
    assert first_audit["display_signature"] == "FENDY AUDIT"
    assert first_audit["manual_human_review_claimed"] is False
    assert first_audit["source_content_ownership_claimed"] is False
    assert first_audit["claim_scope"] == "editorial_transformations_only"
    assert first_audit["audit_id"].startswith("FND-")
    assert first_audit["audit_id"] != second_audit["audit_id"]


def test_fendy_mp4_provenance_claims_only_editorial_contributions():
    clip = ClipCandidate(1, 0, 30, 30, 90, "Hikmah Sabar", "test", "Sabar itu perlu dilatih.")
    auditor = fendy_auditor_identity(clip, "vertical_short")

    args = ffmpeg_fendy_provenance_metadata_args(clip.title, auditor)
    metadata = "\n".join(args)

    assert "artist=Fendy Clipper" in metadata
    assert f"audit_id={auditor['audit_id']}" in metadata
    assert "claim_scope=editorial_transformations_only" in metadata
    assert "source_content_ownership_claimed=false" in metadata
    assert "source rights excluded" in metadata


def test_codex_growth_blueprint_links_short_and_long_form_into_a_series():
    clip = ClipCandidate(
        1,
        0,
        35,
        35,
        92,
        "Hikmah Menjaga Salat",
        "test",
        "Allah mengajarkan pentingnya menjaga salat dan mengambil hikmah.",
        hook="Kenapa salat harus dijaga?",
    )

    short = codex_growth_blueprint(clip, "vertical_short")
    long_form = codex_growth_blueprint(clip, "landscape_compilation")

    assert short["series"]["name"] == "Hikmah Praktis"
    assert short["conversion"]["short_to_related_long_form"] is True
    assert short["retention"]["hook_window_seconds"] == 3
    assert long_form["acquisition"]["long_form_ab_test_title_thumbnail"] is True
    assert long_form["retention"]["hook_window_seconds"] == 30
    assert long_form["view_or_subscriber_guarantee"] is False


def test_split_subtitle_text_keeps_default_lines_compact():
    chunks = split_subtitle_text("Di bagi kuahnya bagi tetangga supaya tidak melebar")
    assert chunks
    assert all(len(line) <= 24 for chunk in chunks for line in chunk.splitlines())
    assert all(len(chunk.splitlines()) <= 2 for chunk in chunks)


def test_subtitle_timing_follows_chunk_word_count():
    segments = [
        TranscriptSegment(
            0,
            8,
            "Ternyata ini penting sekali dan jawabannya ada pada keputusan pertama",
        )
    ]

    cues = subtitle_cues(segments, 0, 8)

    assert len(cues) >= 2
    durations = [end - start for start, end, _ in cues]
    word_counts = [len(text.replace("\n", " ").split()) for _, _, text in cues]
    assert durations.index(max(durations)) == word_counts.index(max(word_counts))


def test_dynamic_ass_highlights_truthful_keyword_and_uses_safe_margins(tmp_path):
    path = tmp_path / "clip.dynamic.ass"
    segments = [TranscriptSegment(0, 3, "Ternyata jawaban ini sangat penting.")]

    count = write_dynamic_ass(
        path,
        segments,
        0,
        3,
        CaptionStyle(position="bottom"),
        accent="#FACC15",
    )
    value = path.read_text(encoding="utf-8")

    assert count == 1
    assert "PlayResX: 1080" in value
    assert "Style: Caption" in value
    assert "Style: Caption,DejaVu Sans,53," in value
    assert ",110,230,365,1" in value
    assert r"\fscx108\fscy108" in value
    assert "Ternyata" in value


def test_dynamic_ass_keeps_outline_readable_when_operator_lowers_it(tmp_path):
    path = tmp_path / "thin-outline.dynamic.ass"
    write_dynamic_ass(
        path,
        [TranscriptSegment(0, 3, "Ternyata jawaban ini sangat penting.")],
        0,
        3,
        CaptionStyle(position="bottom", outline_width=0.1),
    )
    value = path.read_text(encoding="utf-8")
    assert "1,3.0,1.2,2,110,230,365,1" in value


def test_dynamic_ass_caps_large_user_font_at_proportional_size(tmp_path):
    path = tmp_path / "large.dynamic.ass"

    write_dynamic_ass(
        path,
        [TranscriptSegment(0, 3, "Pelajaran matematika tetap mudah dibaca.")],
        0,
        3,
        CaptionStyle(font_size=36),
    )

    assert "Style: Caption,DejaVu Sans,72," in path.read_text(encoding="utf-8")


def test_retime_srt_for_slow_motion_stretches_caption_timestamps(tmp_path):
    path = tmp_path / "clip.srt"
    path.write_text(
        "1\n00:00:01,300 --> 00:00:02,600\nContoh\n",
        encoding="utf-8",
    )

    retime_srt_for_playback_rate(path, 0.65)

    assert "00:00:02,000 --> 00:00:04,000" in path.read_text(encoding="utf-8")


def test_caption_keyword_highlight_does_not_invent_copy():
    source = "Solusinya tetap periksa 3 langkah penting"
    rendered = highlight_caption_keyword(source)
    plain = __import__("re").sub(r"\{[^}]+\}", "", rendered)

    assert plain == source


def test_content_edit_variation_is_stable_and_story_derived():
    left = ClipCandidate(1, 0, 30, 30, 80, "Judul A", "test", "Isi A", hook="Hook A")
    rerender = ClipCandidate(9, 0, 30, 30, 80, "Judul A", "test", "Isi A", hook="Hook A")

    assert content_edit_variation(left) == content_edit_variation(rerender)
    assert 0 <= content_edit_variation(left) < 6


def test_available_fonts_has_defaults():
    assert "DejaVu Sans" in AVAILABLE_FONTS
    assert "Noto Sans" in AVAILABLE_FONTS


def test_running_text_cleanup_naturally_blurs_footer_without_changing_framing():
    value = remove_running_text_filter()

    assert value.startswith("split=2[footer_base][footer_blur_src]")
    assert "crop=1080:280:0:1640" in value
    assert "gblur=sigma=44:sigmaV=20:steps=3" in value
    assert "geq=" in value
    assert "overlay=0:1640" in value
    assert "scale=" not in value
    assert "setsar=1" in value


def test_detected_watermark_blur_is_local_and_preserves_the_canvas():
    region = WatermarkRegion(
        x=402,
        y=1184,
        width=286,
        height=74,
        source_width=1080,
        source_height=1920,
        confidence=0.84,
        persistence=0.78,
    )

    value = localized_watermark_blur_filter(region)

    assert value.startswith("split=2[wm_base][wm_blur_src]")
    assert "crop=286:74:402:1184" in value
    assert "gblur=sigma=17:sigmaV=13:steps=3" in value
    assert "format=rgba,geq=" in value
    assert "a='255*clip(min(min(X,W-1-X),min(Y,H-1-Y))/12,0,1)'" in value
    assert "drawbox=color=black" not in value
    assert "overlay=402:1184" in value
    assert "scale=" not in value


def test_detected_watermark_delogo_restores_source_before_camera_zoom():
    region = WatermarkRegion(
        x=402,
        y=1184,
        width=286,
        height=74,
        source_width=1080,
        source_height=1920,
        confidence=0.84,
        persistence=0.78,
    )

    cleanup = localized_watermark_blur_filter(region, use_delogo=True)
    camera = clean_detail_edit_filter(
        20,
        "clip.hook.txt",
        show_text_overlays=False,
        show_progress=False,
        camera_angle_cues=[
            CameraAngleCue("close_center", 5, 7, 48, 0, -8, "beat"),
        ],
    )
    value = f"scale=1080:1920,{cleanup},{camera}"

    assert "delogo=x=402:y=1184:w=286:h=74:show=0" in cleanup
    assert "gblur=sigma=3:sigmaV=2:steps=2" in cleanup
    assert value.index("delogo=") < value.index("scale=w='trunc((1080+")
    assert "if(between(t,5.000,7.000),48+3*" in camera


def test_preview_watermark_region_scales_to_final_short_canvas():
    preview = WatermarkRegion(
        x=201,
        y=592,
        width=143,
        height=37,
        source_width=540,
        source_height=960,
        confidence=0.84,
        persistence=0.78,
    )

    result = scale_watermark_region(preview, 1080, 1920)

    assert (result.x, result.y, result.width, result.height) == (402, 1184, 286, 74)
    assert result.confidence == 0.84


def test_watermark_probe_skips_reaction_avatar_composite():
    reason = watermark_probe_skip_reason(
        auto_blur_watermarks=True,
        multi_clip_split=False,
        reaction_avatar_selected=True,
        social_card_selected=False,
    )

    assert reason == "reaction_avatar_composite_changes_source_coordinates"


def test_watermark_probe_keeps_plain_single_source_layout_enabled():
    reason = watermark_probe_skip_reason(
        auto_blur_watermarks=True,
        multi_clip_split=False,
        reaction_avatar_selected=False,
        social_card_selected=False,
    )

    assert reason is None


def test_watermark_probe_samples_before_expensive_layout_without_changing_its_coordinates():
    layout = 'scale=1920:1080,gblur=sigma=36,crop=1800:1000:60:40'
    value = watermark_preview_filter(layout, 640)
    assert value == f'fps=1,{layout},scale=640:-2:flags=area'


def test_bounded_media_command_converts_timeout_to_render_fallback(monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(clipper_module.subprocess, "run", fake_run)

    try:
        clipper_module.run(["ffmpeg", "-i", "source.mp4"], timeout_seconds=12)
    except RuntimeError as exc:
        assert "timed out after 12 seconds" in str(exc)
    else:
        raise AssertionError("bounded command must convert TimeoutExpired")

    assert captured["kwargs"]["timeout"] == 12
    assert captured["kwargs"]["text"] is True


def test_rendered_duration_gate_rejects_truncated_mp4(monkeypatch, tmp_path):
    output = tmp_path / "truncated.mp4"
    output.write_bytes(b"mp4")
    monkeypatch.setattr(
        clipper_module,
        "probe_media_duration_seconds",
        lambda _path: 0.021,
    )

    try:
        ensure_rendered_duration(output, 38.891)
    except RuntimeError as exc:
        assert "hasil 0.021 detik, target 38.891 detik" in str(exc)
    else:
        raise AssertionError("truncated render must not pass finalization")


def test_rendered_duration_gate_rejects_below_product_minimum(monkeypatch, tmp_path):
    output = tmp_path / "too-short.mp4"
    output.write_bytes(b"mp4")
    monkeypatch.setattr(
        clipper_module,
        "probe_media_duration_seconds",
        lambda _path: 2.866667,
    )

    try:
        ensure_rendered_duration(output, 2.866667, minimum_seconds=25)
    except RuntimeError as exc:
        assert "hasil 2.867 detik, minimum 25.000 detik" in str(exc)
    else:
        raise AssertionError("short render must fail even when its sidecar target is also wrong")


def test_rendered_duration_gate_rejects_excess_timeline(monkeypatch, tmp_path):
    output = tmp_path / "too-long.mp4"
    output.write_bytes(b"mp4")
    monkeypatch.setattr(
        clipper_module,
        "probe_media_duration_seconds",
        lambda _path: 45.0,
    )

    try:
        ensure_rendered_duration(output, 30.0, minimum_seconds=25)
    except RuntimeError as exc:
        assert "hasil 45.000 detik, target 30.000 detik" in str(exc)
    else:
        raise AssertionError("overlong render must not pass finalization")


def test_watermark_detector_hugs_persistent_logo_without_morphology_halo(tmp_path):
    import cv2
    import numpy as np

    preview_path = tmp_path / "moving-scene-with-watermark.mp4"
    width, height = 360, 640
    writer = cv2.VideoWriter(
        str(preview_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        5,
        (width, height),
    )
    assert writer.isOpened()
    yy, xx = np.mgrid[0:height, 0:width]
    for frame_index in range(30):
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        frame[..., 0] = ((xx + frame_index * 13) % 180 + 30).astype(np.uint8)
        frame[..., 1] = ((yy // 3 + frame_index * 7) % 160 + 35).astype(np.uint8)
        frame[..., 2] = ((xx // 2 + yy // 4 + frame_index * 11) % 150 + 45).astype(
            np.uint8
        )
        cv2.circle(
            frame,
            (40 + (frame_index * 17) % 280, 250 + (frame_index % 5) * 12),
            48,
            (20, 220, 160),
            -1,
        )
        cv2.putText(
            frame,
            "SOURCE",
            (226, 72),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.58,
            (0, 0, 0),
            3,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            "SOURCE",
            (226, 72),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.58,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        writer.write(frame)
    writer.release()

    region = detect_static_watermark_region(preview_path)

    assert region is not None
    assert 218 <= region.x <= 228
    assert 48 <= region.y <= 56
    assert 76 <= region.width <= 90
    assert 27 <= region.height <= 35
    assert region.persistence >= 0.90
    assert type(region.x) is int
    assert type(region.confidence) is float


def test_watermark_detector_does_not_blur_changing_lower_center_subtitles(tmp_path):
    import cv2
    import numpy as np

    preview_path = tmp_path / "moving-scene-with-changing-subtitles.mp4"
    width, height = 360, 640
    writer = cv2.VideoWriter(
        str(preview_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        5,
        (width, height),
    )
    assert writer.isOpened()
    yy, xx = np.mgrid[0:height, 0:width]
    captions = (
        "PESAN PERTAMA",
        "HIKMAH BERIKUTNYA",
        "JANGAN MENYERAH",
        "COBA RENUNGKAN",
        "INI JAWABANNYA",
    )
    for frame_index in range(30):
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        frame[..., 0] = ((xx + frame_index * 9) % 150 + 35).astype(np.uint8)
        frame[..., 1] = ((yy // 4 + frame_index * 5) % 145 + 40).astype(np.uint8)
        frame[..., 2] = ((xx // 3 + yy // 5 + frame_index * 7) % 135 + 50).astype(
            np.uint8
        )
        caption = captions[(frame_index // 6) % len(captions)]
        text_width = cv2.getTextSize(
            caption,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            2,
        )[0][0]
        origin = (max(8, (width - text_width) // 2), 540)
        cv2.putText(
            frame,
            caption,
            origin,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 0, 0),
            4,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            caption,
            origin,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        writer.write(frame)
    writer.release()

    assert detect_static_watermark_region(preview_path) is None


def test_text_backdrop_split_uses_a_speaker_dominant_congregation_panel():
    value = adaptive_text_backdrop_split_filter(40)

    assert "mosque-congregation-v1.png" in value
    assert "zoompan=" in value
    assert "gblur=sigma=1.2:sigmaV=0.8:steps=1" in value
    assert "s=1080x760" in value
    assert "pad=1080:1920:0:1160:color=black@0" in value
    assert "a='255*min(1,max(0,(H-Y)/180))'" in value
    assert "a='255*min(1,max(0,Y/160))'" in value
    assert "fade=t=in" not in value
    assert "fade=t=out" not in value


def test_auto_background_uses_mosque_only_for_islamic_context():
    islamic = ClipCandidate(
        1, 0, 30, 30, 85, "Menjaga Hati", "test",
        "Shalat dan doa mengajarkan seorang muslim menjaga hati.",
    )
    general = ClipCandidate(
        2, 0, 30, 30, 85, "Anggaran Proyek", "test",
        "Cara menyusun anggaran proyek agar biaya tetap terkendali.",
    )

    assert contextual_background_asset(islamic, "auto_clean") == clipper_module.MOSQUE_BACKGROUND_PATH
    assert contextual_background_asset(general, "auto_clean") is None
    assert contextual_background_asset(general, "mosque") == clipper_module.MOSQUE_BACKGROUND_PATH


def test_embedded_speaker_banner_frame_is_detected_for_mandatory_auto_split():
    import cv2
    import numpy as np

    frame = np.full((360, 640, 3), (176, 170, 164), dtype=np.uint8)
    cv2.rectangle(frame, (0, 214), (639, 359), (170, 92, 34), -1)
    for x in range(0, 640, 24):
        cv2.line(frame, (x, 214), (max(0, x - 70), 359), (210, 142, 70), 3)
    cv2.ellipse(frame, (445, 116), (44, 62), 0, 0, 360, (205, 220, 232), -1)
    cv2.putText(
        frame,
        "CERAMAH LUCU",
        (96, 282),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.05,
        (255, 255, 255),
        4,
        cv2.LINE_AA,
    )
    cv2.putText(
        frame,
        "USTADZ PILIHAN",
        (78, 332),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.05,
        (255, 255, 255),
        4,
        cv2.LINE_AA,
    )

    profile = analyze_embedded_split_frame(frame)

    assert profile is not None
    assert 0.56 <= profile.boundary_ratio <= 0.62
    assert profile.lower_text_component_count >= 7


def test_normal_horizon_without_lower_title_does_not_trigger_embedded_split():
    import cv2
    import numpy as np

    frame = np.full((360, 640, 3), (205, 184, 148), dtype=np.uint8)
    cv2.rectangle(frame, (0, 215), (639, 359), (70, 118, 74), -1)
    for x in range(0, 640, 40):
        cv2.line(frame, (x, 250), (min(639, x + 18), 359), (52, 92, 58), 2)
    cv2.ellipse(frame, (320, 140), (42, 60), 0, 0, 360, (170, 190, 210), -1)

    assert analyze_embedded_split_frame(frame) is None


def test_embedded_split_subject_filter_removes_lower_panel_without_extreme_zoom(monkeypatch):
    import clipper as clipper_module

    monkeypatch.setattr(
        clipper_module,
        "detect_person_focus_x",
        lambda *_args, **_kwargs: (0.72, (640, 360)),
    )
    profile = EmbeddedSplitProfile(
        boundary_ratio=0.6,
        confidence=0.88,
        lower_text_component_count=18,
        source_width=640,
        source_height=360,
    )
    clip = ClipCandidate(1, 0, 30, 30, 90, "Poin", "test", "test")

    value = embedded_split_subject_filter(Path("source.mp4"), clip, profile)

    assert value.startswith("crop=640:216:0:0")
    assert "split=2[embedded_bg_src][embedded_fg_src]" in value
    assert "scale=3496:1180" in value
    assert "crop=1080:1180:" in value
    assert "a='255*min(1,max(0,(H-Y)/140))'" in value
    assert "pad=1080:1320:0:0:color=black@0" in value
    assert "pad=1080:1920:0:0:color=#061512" in value


def test_landscape_compilation_frame_is_full_hd_and_preserves_source_aspect():
    value = landscape_compilation_frame_filter("#FACC15", "#22D3EE")

    assert "crop=iw:trunc(ih*0.92/2)*2" not in value
    assert "scale=1920:1080:force_original_aspect_ratio=increase" in value
    assert "scale=1840:1000:force_original_aspect_ratio=decrease" in value
    assert "[wide_canvas][wide_fg]overlay=(W-w)/2:(H-h)/2" in value


def test_landscape_compilation_footer_cleanup_remains_explicitly_available():
    value = landscape_compilation_frame_filter(
        "#FACC15",
        "#22D3EE",
        remove_running_text=True,
    )

    assert "crop=iw:trunc(ih*0.92/2)*2" in value


def test_landscape_speaker_split_has_two_bordered_panels_and_active_pulses():
    value = landscape_speaker_split_filter(
        1920,
        1080,
        (0.27, 0.74),
        "#FACC15",
        "#22D3EE",
        emphasis_times=[12.0, 24.0],
    )

    assert "split=3[split_bg_src][split_left_src][split_right_src]" in value
    assert "[split_bg][split_left]overlay=60:70" in value
    assert "[split_stage_1][split_right]overlay=1010:70" in value
    assert "x=55:y=65:w=860:h=950" in value
    assert "x=1005:y=65:w=860:h=950" in value
    assert "between(t,12.000,12.720)" in value
    assert "between(t,24.000,24.720)" in value


def test_vertical_active_split_uses_two_independent_companion_inputs():
    profile = ActiveSpeakerSplitProfile(
        face_focus_xs=[0.15, 0.50, 0.85],
        face_focus_ys=[0.44, 0.40, 0.46],
        face_sizes=[8000, 18000, 9000],
        person_count=3,
        simultaneous_frame_ratio=0.72,
        source_width=1920,
        source_height=1080,
    )

    value = vertical_active_speaker_split_filter(
        profile,
        emphasis_times=[4.0],
        companion_focus_xs=[0.15, 0.85],
    )

    assert "[0:v]split=2[asplit_bg_src][asplit_top_src]" in value
    assert "[asplit_top_src]crop=1020:1080:450:0" in value
    assert "[1:v]setpts=PTS-STARTPTS,crop=788:1080:0:0" in value
    assert "[2:v]setpts=PTS-STARTPTS,crop=788:1080:1132:0" in value
    assert "split=4" not in value
    assert "asplit_bot2" not in value


def test_vertical_two_person_profile_still_renders_two_other_clips():
    profile = ActiveSpeakerSplitProfile(
        face_focus_xs=[0.25, 0.75],
        face_focus_ys=[0.42, 0.43],
        face_sizes=[16000, 9000],
        person_count=2,
        simultaneous_frame_ratio=0.68,
        source_width=1920,
        source_height=1080,
    )

    value = vertical_active_speaker_split_filter(
        profile,
        companion_focus_xs=[0.25, 0.75],
    )

    assert "[0:v]split=2[asplit_bg_src][asplit_top_src]" in value
    assert "[1:v]setpts=PTS-STARTPTS" in value
    assert "[2:v]setpts=PTS-STARTPTS" in value
    assert "scale=496:680" in value


def test_vertical_active_split_rejects_same_input_crop_fallback():
    profile = ActiveSpeakerSplitProfile(
        face_focus_xs=[0.25, 0.75],
        face_focus_ys=[0.42, 0.43],
        face_sizes=[16000, 9000],
        person_count=2,
        simultaneous_frame_ratio=0.68,
        source_width=1920,
        source_height=1080,
    )

    try:
        vertical_active_speaker_split_filter(profile)
    except ValueError as exc:
        assert "exactly two companion clips" in str(exc)
    else:
        raise AssertionError("same-frame companion fallback must be rejected")


def test_companion_focus_extractor_unpacks_detector_tuple(monkeypatch):
    clip = ClipCandidate(2, 30, 50, 20, 82, "Other", "test", "other")
    monkeypatch.setattr(
        clipper_module,
        "detect_person_focus_x",
        lambda _path, _clip: (0.73, (1920, 1080)),
    )

    focus_x = clipper_module.detect_person_focus_x_value(Path("source.mp4"), clip)

    assert focus_x == 0.73


def test_split_companions_are_distinct_and_spread_across_timeline():
    candidates = [
        ClipCandidate(1, 0, 20, 20, 90, "Main", "test", "main"),
        ClipCandidate(2, 30, 50, 20, 82, "Near", "test", "near"),
        ClipCandidate(3, 120, 140, 20, 88, "Middle", "test", "middle"),
        ClipCandidate(4, 260, 280, 20, 86, "Far", "test", "far"),
    ]

    selected = select_split_companion_candidates(candidates[0], candidates)

    assert [item.index for item in selected] == [4, 3]
    assert len({candidates[0].index, *(item.index for item in selected)}) == 3


def test_split_companions_require_two_other_candidates():
    candidates = [
        ClipCandidate(1, 0, 20, 20, 90, "Main", "test", "main"),
        ClipCandidate(2, 30, 50, 20, 82, "Other", "test", "other"),
    ]

    assert select_split_companion_candidates(candidates[0], candidates) == []


def test_split_companions_do_not_treat_duplicate_index_as_another_clip():
    main = ClipCandidate(1, 0, 20, 20, 90, "Main", "test", "main")
    candidates = [
        main,
        ClipCandidate(1, 100, 120, 20, 99, "Duplicate", "test", "duplicate"),
        ClipCandidate(2, 200, 220, 20, 80, "Other", "test", "other"),
    ]

    assert select_split_companion_candidates(main, candidates) == []


def test_split_companions_reject_different_timestamps_with_the_same_visual_angle(monkeypatch):
    candidates = [
        ClipCandidate(1, 0, 20, 20, 90, "Main", "test", "main"),
        ClipCandidate(2, 80, 100, 20, 88, "Same A", "test", "same-a"),
        ClipCandidate(3, 180, 200, 20, 86, "Same B", "test", "same-b"),
    ]
    same_signature = ([0.25] * (32 * 18), [0.0] * 31 + [1.0])
    monkeypatch.setattr(
        clipper_module,
        "sample_candidate_visual_signature",
        lambda _path, _candidate: same_signature,
    )

    selected = select_split_companion_candidates(
        candidates[0],
        candidates,
        video_path=Path("source.mp4"),
    )

    assert selected == []


def test_split_companions_keep_only_genuinely_different_visuals(monkeypatch):
    candidates = [
        ClipCandidate(1, 0, 20, 20, 90, "Main", "test", "main"),
        ClipCandidate(2, 80, 100, 20, 88, "Angle B", "test", "angle-b"),
        ClipCandidate(3, 180, 200, 20, 86, "Angle C", "test", "angle-c"),
    ]
    signatures = {
        1: ([0.05] * (32 * 18), [1.0] + [0.0] * 31),
        2: ([0.45] * (32 * 18), [0.0, 1.0] + [0.0] * 30),
        3: ([0.85] * (32 * 18), [0.0, 0.0, 1.0] + [0.0] * 29),
    }
    monkeypatch.setattr(
        clipper_module,
        "sample_candidate_visual_signature",
        lambda _path, item: signatures[item.index],
    )

    selected = select_split_companion_candidates(
        candidates[0],
        candidates,
        video_path=Path("source.mp4"),
    )

    assert [item.index for item in selected] == [3, 2]


def test_vertical_multi_person_context_uses_an_independent_companion_input():
    profile = MultiPersonProfile(
        primary_focus_x=0.31,
        secondary_focus_x=0.74,
        simultaneous_frame_ratio=0.71,
        average_visible_faces=2.6,
        source_width=1920,
        source_height=1080,
    )

    value = vertical_multi_person_context_filter(profile)

    assert "[0:v]split=2[group_bg_src][group_main_src]" in value
    assert "[1:v]setpts=PTS-STARTPTS" in value
    assert "scale=1000:560:force_original_aspect_ratio=decrease" in value
    assert "overlay=40:70" in value
    assert "overlay=40:1216" in value
    assert "crop=974:1080:" in value


def test_multi_person_layout_is_limited_to_one_or_two_best_eligible_clips(monkeypatch):
    candidates = [
        ClipCandidate(index, 0, 30, 30, 95 - index, f"Clip {index}", "test", "isi")
        for index in range(1, 8)
    ]
    profile = MultiPersonProfile(0.3, 0.7, 0.6, 2.3, 1920, 1080)
    monkeypatch.setattr(
        "clipper.detect_multi_person_profile",
        lambda _path, clip: profile if clip.index in {1, 2, 3} else None,
    )

    selected = select_multi_person_profiles(Path("source.mp4"), candidates)

    assert list(selected) == [1, 2]
    assert all(item is profile for item in selected.values())


def test_auto_background_detects_uniform_event_banner_with_text():
    import cv2
    import numpy as np

    frame = np.full((720, 1280, 3), (126, 82, 62), dtype=np.uint8)
    for index, text in enumerate(
        ("UNIVERSITAS DAN PESANTREN", "KAJIAN ISLAM TERBUKA", "23 DZULQADAH 1441 H"),
    ):
        cv2.putText(
            frame,
            text,
            (55, 120 + index * 95),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.45,
            (235, 238, 205),
            5,
            cv2.LINE_AA,
        )
    cv2.ellipse(frame, (690, 350), (125, 170), 0, 0, 360, (170, 190, 220), -1)

    profile = analyze_text_heavy_backdrop(frame)

    assert profile is not None
    assert profile.dominant_ratio >= 0.30
    assert profile.aligned_component_count >= 5


def test_landscape_compilation_edit_uses_chapters_and_sparse_emphasis():
    value = landscape_compilation_edit_filter(
        60,
        "part.hook.txt",
        section_number=2,
        section_count=5,
        emphasis_times=[12.0],
        editorial_text_filename="part.editorial.txt",
    )

    assert "text='POIN 02'" in value
    assert "text='BAGIAN 02 / 05'" in value
    assert "textfile='part.hook.txt'" in value
    assert "between(t,12.000" in value
    assert "y=1072" in value
    assert "text='CATATAN EDITOR'" in value
    assert "textfile='part.editorial.txt'" in value
    assert "drawbox=x=98:y=620:w=1030:h=184" in value
    assert "x=132:y=680" in value


def test_editorial_card_copy_is_wrapped_inside_landscape_safe_width():
    value = editorial_card_text(
        "Kebaikan perlu disampaikan dengan lembut agar kita saling mengingatkan tanpa "
        "menghakimi identitas orang lain dalam percakapan.",
        "landscape_compilation",
    )

    lines = value.splitlines()
    assert len(lines) == 3
    assert all(len(line) <= 52 for line in lines)
    assert "\n" in value


def test_visible_creator_perspective_does_not_leak_auto_viral_workflow_copy():
    value = visible_creator_perspective(
        "Kebaikan perlu disampaikan dengan lembut agar kita saling mengingatkan tanpa "
        "menghakimi. Identitas editorial RYUUNDY: menginspirasi tanpa menggurui. "
        "Peran Long dalam pasangan konten: lengkapi proses bangkit."
    )

    assert value == (
        "Kebaikan perlu disampaikan dengan lembut agar kita saling mengingatkan "
        "tanpa menghakimi"
    )
    assert "RYUUNDY" not in value
    assert "Peran Long" not in value


def test_editorial_card_sound_uses_quiet_local_kind_without_covering_dialogue():
    cues = add_editorial_card_sound_cues(
        [],
        30,
        "landscape_compilation",
        "warning",
        limit=3,
        dialogue_first=True,
    )

    assert [(cue.kind, cue.start) for cue in cues] == [("warning", 5.2)]
    assert cues[0].volume <= 0.11
    assert cues[0].trigger == "editorial card reveal"


def test_landscape_compilation_opening_uses_truthful_blinking_attention_dot():
    value = landscape_compilation_edit_filter(
        60,
        "part.hook.txt",
        section_number=1,
        section_count=5,
    )

    assert "text='WAJIB TAHU'" in value
    assert "text='●'" in value
    assert "fontcolor=#FF3158" in value
    assert "lt(mod(t,1.10),0.48)" in value
    assert "text='LIVE'" not in value
    assert "text='REC'" not in value


def test_landscape_compilation_story_role_changes_chapter_badge():
    cold_open = landscape_compilation_edit_filter(
        20,
        "part.hook.txt",
        section_number=1,
        section_count=5,
        narrative_role="cold_open",
    )
    conclusion = landscape_compilation_edit_filter(
        20,
        "part.hook.txt",
        section_number=5,
        section_count=5,
        narrative_role="payoff_conclusion",
    )

    assert "text='COLD OPEN'" in cold_open
    assert "text='KESIMPULAN'" in conclusion


def test_monetization_provenance_records_rights_and_originality(tmp_path):
    video = tmp_path / "clip_01.mp4"
    video.write_bytes(b"video")
    video.with_suffix(".json").write_text(
        '{"output_format":"vertical_short","enhanced_edit":true,'
        '"hook":"Hook","pov":"Sudut pandang","core_message":"Inti",'
        '"thumbnail_strategy":"embedded_shorts_cover_frame",'
        '"auto_fyp_visual_plan":{"content_derived":true},'
        '"editorial_framing":{"enabled":true,"content_derived":true,'
        '"editorial_angle":"Mengapa konteksnya penting",'
        '"takeaway":"Langkah yang dapat diuji","distinct_timed_windows":2,'
        '"transformation_contract":{"passed":true,"adds_interpretive_value":true,'
        '"takeaway_grounded_in_source":true,"distinct_timed_windows":2,'
        '"cosmetic_changes_not_counted":["crop","blur"]}},'
        '"virtual_camera_angles":[{"start":4,"end":6}],'
        '"applied_edits":["a","b","c"]}',
        encoding="utf-8",
    )

    attach_monetization_provenance(
        [video],
        {
            "title": "Sumber",
            "uploader": "Kreator",
            "webpage_url": "https://youtu.be/source",
            "license": "Creative Commons Attribution license",
        },
        uploaded_source=False,
        source_rights_confirmed=True,
    )

    import json

    payload = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))
    assert payload["source_provenance"]["rights_verified"] is False
    assert payload["source_provenance"]["rights_confirmed_by_user"] is True
    assert payload["source_provenance"]["license_metadata_verified"] is True
    assert payload["source_provenance"]["attribution_required"] is True
    assert payload["monetization_readiness"]["eligible_for_private_upload_review"] is True
    assert payload["monetization_readiness"]["transformation_ready_for_private_review"] is True
    assert payload["monetization_readiness"]["signals"]["visible_editorial_interpretation"] is True
    assert payload["monetization_readiness"]["automated_editorial_interpretation_present"] is True
    assert payload["monetization_readiness"]["guarantee"] is False
    team = payload["production_team_handoff"]
    assert team["operating_model"] == "one_person_virtual_production_desk"
    assert team["ready_for_private_human_review"] is True
    assert team["controversial_hook_required"] is False
    assert team["roles"]["distribution_specialist"]["platforms"] == [
        "youtube_shorts",
        "tiktok",
        "instagram_reels",
    ]
    assert team["roles"]["quality_control_coordinator"]["publication_mode"] == "private_first"


def test_production_team_handoff_maps_grounded_peak_and_keeps_human_boundary():
    team = clipper_module.production_team_handoff(
        {
            "title": "Jawaban yang tidak diduga",
            "hook": "Kenapa jawabannya berbeda?",
            "text": "Awalnya biasa, tetapi ternyata ada alasan penting.",
            "core_message": "Periksa alasan sebelum menyimpulkan.",
            "enhanced_edit": True,
            "output_format": "vertical_short",
            "creative_director_plan": {
                "pacing": "dynamic",
                "surprise_treatment": "reveal_punch_in",
                "surprise_beat": {
                    "source_grounded": True,
                    "treatment": "reveal_punch_in",
                    "start": 12.4,
                },
            },
            "auto_fyp_visual_plan": {"accent": "payoff_teaser"},
            "dynamic_captions": {"enabled": True},
            "evidence_direction": {
                "enabled": True,
                "manual_context_review_required": True,
                "unresolved_reference_ids": ["article-1"],
                "overlays_rendered": True,
                "beats": [{"id": "article-1", "status": "unresolved", "source": None}],
            },
            "render_quality_qc": {"quality_gate_passed": True},
            "religious_context_integrity": {"safe_for_automatic_export": True},
        },
        {
            "rights_basis": "operator_trusted_channel_with_documented_commercial_permission",
            "rights_verified": False,
            "rights_confirmed_by_user": True,
        },
        {
            "eligible_for_private_upload_review": True,
            "substantive_transformation": True,
        },
    )

    researcher = team["roles"]["content_researcher_curator"]
    editor = team["roles"]["clipper_video_editor"]
    assert researcher["hook_type"] == "question"
    assert researcher["peak_moment_seconds"] == 12.4
    assert editor["surprise_treatment"] == "reveal_punch_in"
    assert team["roles"]["truth_researcher"]["status"] == "needs_source_review"
    assert team["roles"]["creative_team"]["unresolved_references"] == 1
    assert team["roles"]["director"]["source_panels_rendered"] is True
    assert team["overall_status"] == "ready_for_private_human_review"
    assert team["automation_boundary"]["human_must_approve_publication"] is True
    assert team["automation_boundary"]["views_or_monetization_guaranteed"] is False


def test_monetization_provenance_accepts_confirmed_operator_trusted_channel(monkeypatch, tmp_path):
    video = tmp_path / "trusted-channel-short.mp4"
    video.write_bytes(b"video")
    video.with_suffix(".json").write_text(
        '{"output_format":"vertical_short","enhanced_edit":true,'
        '"hook":"Hook","pov":"Sudut pandang","core_message":"Inti",'
        '"auto_fyp_visual_plan":{"content_derived":true},'
        '"editorial_framing":{"enabled":true,"content_derived":true,'
        '"editorial_angle":"Konteks spesifik","takeaway":"Makna spesifik",'
        '"distinct_timed_windows":2,"transformation_contract":{"passed":true,'
        '"adds_interpretive_value":true,"takeaway_grounded_in_source":true,'
        '"distinct_timed_windows":2,"cosmetic_changes_not_counted":["crop"]}},'
        '"virtual_camera_angles":[{"start":4,"end":6}],'
        '"applied_edits":["a","b","c"]}',
        encoding="utf-8",
    )
    monkeypatch.setenv("YOUTUBE_TRUSTED_SOURCE_CHANNEL_IDS", "UC-owned-studio")

    attach_monetization_provenance(
        [video],
        {
            "channel_id": "UC-owned-studio",
            "license": "Standard YouTube License",
        },
        uploaded_source=False,
        source_rights_confirmed=True,
    )

    import json

    payload = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))
    assert payload["source_provenance"]["operator_trusted_channel"] is True
    assert payload["monetization_readiness"]["eligible_for_private_upload_review"] is True


def test_compilation_requires_chapter_specific_editorial_transformation(tmp_path):
    video = tmp_path / "resume.mp4"
    video.write_bytes(b"video")
    video.with_suffix(".json").write_text(
        '{"output_format":"landscape_compilation","enhanced_edit":true,'
        '"hook":"Hook","pov":"Sudut pandang","core_message":"Alur inti",'
        '"thumbnail_strategy":"custom_long_form_upload",'
        '"auto_fyp_visual_system":{"chapter_accents_are_content_derived":true},'
        '"story_arc":[{"index":1},{"index":2},{"index":3}],'
        '"chapter_edit_evidence":['
        '{"hook":"Hook 1","pov":"POV 1","content_timed_editing":true},'
        '{"hook":"Hook 2","pov":"POV 2","content_timed_editing":true},'
        '{"hook":"Hook 3","pov":"POV 3","content_timed_editing":true}],'
        '"applied_edits":["pembuka dipangkas"]}',
        encoding="utf-8",
    )

    attach_monetization_provenance(
        [video],
        {
            "title": "Sumber",
            "uploader": "Kreator",
            "webpage_url": "https://youtu.be/source",
            "license": "Creative Commons Attribution license",
        },
        uploaded_source=False,
        source_rights_confirmed=True,
    )

    import json

    payload = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))
    readiness = payload["monetization_readiness"]
    assert readiness["signals"]["substantive_visual_edits"] is False
    assert readiness["signals"]["structured_story_arc"] is True
    assert readiness["signals"]["chapter_specific_editorial_framing"] is True
    assert readiness["substantive_transformation"] is True
    assert readiness["eligible_for_private_upload_review"] is True


def test_compilation_story_arc_alone_is_not_enough_for_monetization_review(tmp_path):
    video = tmp_path / "template-resume.mp4"
    video.write_bytes(b"video")
    video.with_suffix(".json").write_text(
        '{"output_format":"landscape_compilation","enhanced_edit":true,'
        '"hook":"Hook","pov":"Sudut pandang","core_message":"Alur inti",'
        '"auto_fyp_visual_system":{"chapter_accents_are_content_derived":true},'
        '"story_arc":[{"index":1},{"index":2},{"index":3}],'
        '"applied_edits":["template umum"]}',
        encoding="utf-8",
    )

    attach_monetization_provenance(
        [video],
        {"license": "Creative Commons Attribution license"},
        uploaded_source=False,
    )

    import json

    readiness = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))[
        "monetization_readiness"
    ]
    assert readiness["signals"]["structured_story_arc"] is True
    assert readiness["signals"]["chapter_specific_editorial_framing"] is False
    assert readiness["substantive_transformation"] is False
    assert readiness["eligible_for_private_upload_review"] is False


def test_short_still_requires_substantive_visual_edits(tmp_path):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"video")
    video.with_suffix(".json").write_text(
        '{"output_format":"vertical_short","enhanced_edit":true,'
        '"hook":"Hook","pov":"Sudut pandang","core_message":"Inti",'
        '"thumbnail_strategy":"embedded_shorts_cover_frame",'
        '"applied_edits":["satu edit"]}',
        encoding="utf-8",
    )

    attach_monetization_provenance(
        [video],
        {"license": "Creative Commons Attribution license"},
        uploaded_source=False,
    )

    import json

    payload = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))
    assert payload["monetization_readiness"]["eligible_for_private_upload_review"] is False


def test_short_with_visual_edits_still_requires_visible_editorial_interpretation(tmp_path):
    video = tmp_path / "short-without-editorial-framing.mp4"
    video.write_bytes(b"video")
    video.with_suffix(".json").write_text(
        '{"output_format":"vertical_short","enhanced_edit":true,'
        '"hook":"Hook","pov":"Sudut pandang","core_message":"Inti",'
        '"thumbnail_strategy":"embedded_shorts_cover_frame",'
        '"auto_fyp_visual_plan":{"content_derived":true},'
        '"virtual_camera_angles":[{"start":4,"end":6}],'
        '"applied_edits":["a","b","c"]}',
        encoding="utf-8",
    )

    attach_monetization_provenance(
        [video],
        {"license": "Creative Commons Attribution license"},
        uploaded_source=False,
        source_rights_confirmed=True,
    )

    import json

    readiness = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))[
        "monetization_readiness"
    ]
    assert readiness["signals"]["substantive_visual_edits"] is True
    assert readiness["signals"]["visible_editorial_interpretation"] is False
    assert readiness["substantive_transformation"] is False
    assert readiness["eligible_for_private_upload_review"] is False


def test_enhanced_edit_filter_adds_motion_hook_transition_and_progress():
    value = enhanced_edit_filter(60, "clip.hook.txt", pov_text_filename="clip.pov.txt")

    assert "scale=w='trunc((1120+70*max(0,1-t/0.72))/2)*2'" in value
    assert "crop=1080:1920:x='(iw-ow)/2" in value
    assert "setsar=1" in value
    assert "vignette=PI/9" in value
    assert "fade=t=in" not in value
    assert "textfile='clip.hook.txt'" in value
    assert "textfile='clip.pov.txt'" in value
    assert "text='POV'" in value
    assert "drawbox=x=56:y=1150:w=844" in value
    assert ":y=1192:" in value
    assert "between(t,12.000,12.320)" in value
    assert "between(t,24.000,24.320)" in value
    assert "iw*t/60.000" in value
    assert "gblur=sigma=18" in value
    assert "[modern_bg][modern_fg]overlay=40:71" in value
    assert "#22D3EE@0.24" in value


def test_clean_detail_edit_keeps_faces_clear_and_motion_sparse():
    cue = CameraAngleCue(
        kind="close_left",
        start=5.0,
        end=7.2,
        zoom_pixels=42,
        x_offset=-12,
        y_offset=-6,
        trigger="Ternyata keputusan pertama itu salah.",
    )

    value = clean_detail_edit_filter(
        30,
        "clip.hook.txt",
        cover_text_filename="clip.cover.txt",
        emphasis_times=[5.0, 12.0, 20.0],
        camera_angle_cues=[cue],
        detail_filter="cas=strength=0.18",
    )

    assert "1080+30*pow(max(0,1-t/0.78),2)" in value
    assert "if(between(t,5.000,7.200),42+3*sin" in value
    assert "x='(iw-ow)/2+-12*between(t,5.000,7.200)'" in value
    assert "cas=strength=0.18" in value
    assert "textfile='clip.cover.txt'" in value
    assert "h=4:color=" in value
    assert "between(t,20.000" not in value
    assert "gblur=" not in value
    assert "vignette=" not in value
    assert "gradient" not in value
    assert "text='POV'" not in value
    assert "text='INTISARI'" not in value


def test_cinematic_clean_finish_adds_film_tone_without_heavy_blur():
    value = cinematic_clean_finish_filter(
        "islamic",
        with_curves=True,
        with_colorbalance=True,
        with_deband=True,
        with_grain=True,
        grain_strength=0.85,
    )

    assert value.startswith("eq=contrast=1.038")
    assert "curves=master=" in value
    assert "colorbalance=" in value
    assert "deband=1thr=0.010" in value
    assert "noise=alls=0.85:allf=t+u" in value
    assert "gblur=" not in value
    assert "vignette=" not in value


def test_cinematic_clean_finish_falls_back_to_portable_base_grade():
    value = cinematic_clean_finish_filter(
        "knowledge",
        with_curves=False,
        with_colorbalance=False,
        with_deband=False,
        with_grain=False,
    )

    assert value == "eq=contrast=1.042:brightness=0.002:saturation=1.025:gamma=1.002"


def test_cinematic_clean_finish_applies_bounded_adaptive_exposure_and_white_balance():
    value = cinematic_clean_finish_filter(
        "islamic",
        with_curves=False,
        with_colorbalance=False,
        with_deband=False,
        with_grain=False,
        exposure_brightness=0.02,
        gamma_multiplier=1.03,
        white_balance_gains=(0.98, 1.0, 1.02),
    )

    assert value.startswith(
        "eq=contrast=1.038:brightness=0.024:saturation=1.045:gamma=1.036"
    )
    assert "colorchannelmixer=rr=0.980:gg=1.000:bb=1.020" in value


def test_frame_analysis_falls_back_cleanly_for_missing_media(tmp_path):
    clip = ClipCandidate(1, 0, 30, 30, 88, "Judul", "Alasan", "Isi")
    missing = tmp_path / "missing.mp4"

    source = analyze_source_cinematic_profile(missing, clip)
    output = analyze_render_quality(
        missing,
        output_format="vertical_short",
        subtitles_rendered=True,
        caption_position="bottom",
    )

    assert source["available"] is False
    assert source["exposure_brightness"] == 0.0
    assert output["available"] is False
    assert output["quality_gate_passed"] is None
    assert output["blocking"] is False


def test_clean_detail_uses_supplied_cinematic_finish_before_camera_motion():
    finish = cinematic_clean_finish_filter(
        "inspiring",
        with_deband=False,
        with_grain=False,
    )
    value = clean_detail_edit_filter(
        30,
        "clip.hook.txt",
        cinematic_finish=finish,
        intro_push_in_pixels=30,
        intro_push_in_seconds=0.78,
    )

    assert value.startswith(finish + ",scale=")
    assert "1080+30*pow(max(0,1-t/0.78),2)" in value


def test_clean_detail_edit_adds_two_clip_specific_editorial_windows():
    value = clean_detail_edit_filter(
        30,
        "clip.hook.txt",
        editorial_text_filename="clip.editorial.txt",
        takeaway_text_filename="clip.takeaway.txt",
    )

    assert "text='SUDUT EDITORIAL'" in value
    assert "textfile='clip.editorial.txt'" in value
    assert "text='MAKNA UTAMA'" in value
    assert "textfile='clip.takeaway.txt'" in value
    assert "between(t,8.100,11.700)" in value
    assert "between(t,20.400,23.700)" in value


def test_scheduled_social_card_layout_is_cron_only_and_topic_limited(monkeypatch):
    islamic = ClipCandidate(
        1,
        0,
        30,
        30,
        88,
        "Nasihat tentang salat",
        "test",
        "Pembicara menjelaskan hikmah salat dan doa dengan konteks lengkap.",
    )
    football = ClipCandidate(
        2,
        0,
        30,
        30,
        88,
        "Striker mencetak gol penentu",
        "test",
        "Pemain membaca arah kiper lalu menuntaskan penalti.",
    )
    generic = ClipCandidate(3, 0, 30, 30, 88, "Tips memasak", "test", "Cara menumis sayur.")

    monkeypatch.delenv("SHORTS_SCHEDULED_SOCIAL_CARD_ENABLED", raising=False)
    assert scheduled_social_card_layout_profile(islamic)["selected"] is False

    monkeypatch.setenv("SHORTS_SCHEDULED_SOCIAL_CARD_ENABLED", "true")
    monkeypatch.setenv("SHORTS_SCHEDULED_SOCIAL_CARD_PERCENT", "100")
    islamic_profile = scheduled_social_card_layout_profile(islamic)
    football_profile = scheduled_social_card_layout_profile(football)
    generic_profile = scheduled_social_card_layout_profile(generic)

    assert islamic_profile["selected"] is True
    assert islamic_profile["subject_label"] == "PEMBICARA SUMBER"
    assert football_profile["selected"] is True
    assert football_profile["subject_label"] == "MOMEN PEMAIN"
    assert generic_profile["eligible"] is False
    assert generic_profile["selected"] is False
    assert islamic_profile["fabricated_comments"] is False


def test_scheduled_social_card_filter_uses_only_source_frames():
    value = scheduled_social_card_layout_filter(
        30,
        subject_label="MOMEN PEMAIN",
    )

    assert value.startswith("setpts=PTS-STARTPTS,split=3")
    assert "tpad=stop_mode=clone:stop_duration=30.000" in value
    assert "text='MOMEN PEMAIN'" in value
    assert "movie=" not in value
    assert "comment" not in value.casefold()


def test_clean_detail_social_card_places_grounded_copy_in_lower_panels():
    value = clean_detail_edit_filter(
        30,
        "clip.hook.txt",
        editorial_text_filename="clip.editorial.txt",
        takeaway_text_filename="clip.takeaway.txt",
        social_card_mode=True,
    )

    assert "scale=w='trunc((" not in value
    assert "drawbox=x=74:y=1035:w=932:h=260" in value
    assert "drawbox=x=350:y=1385:w=656:h=380" in value
    assert "textfile='clip.editorial.txt'" in value
    assert "textfile='clip.takeaway.txt'" in value


def test_scheduled_reaction_avatar_is_cron_only_and_avoids_reverent_topics(monkeypatch):
    gaming = ClipCandidate(
        1,
        0,
        30,
        30,
        88,
        "Roblox gagal lalu comeback",
        "test",
        "Pemain kaget karena strategi mabar ternyata berhasil.",
    )
    islamic = ClipCandidate(
        2,
        0,
        30,
        30,
        88,
        "Hikmah salat",
        "test",
        "Ustad menjelaskan doa dan salat dengan tenang.",
    )

    monkeypatch.delenv("SHORTS_SCHEDULED_REACTION_AVATAR_ENABLED", raising=False)
    assert scheduled_reaction_avatar_layout_profile(gaming)["selected"] is False

    monkeypatch.setenv("SHORTS_SCHEDULED_REACTION_AVATAR_ENABLED", "true")
    monkeypatch.setenv("SHORTS_SCHEDULED_REACTION_AVATAR_PERCENT", "100")
    gaming_profile = scheduled_reaction_avatar_layout_profile(gaming)
    islamic_profile = scheduled_reaction_avatar_layout_profile(islamic)

    assert gaming_profile["version"] == 3
    assert gaming_profile["selected"] is True
    assert gaming_profile["assets_ready"] is True
    assert gaming_profile["synthetic_avatar_disclosed"] is True
    assert gaming_profile["listener_performance"] is True
    assert gaming_profile["transcript_grounded_body_language"] is True
    assert gaming_profile["speech_window_driven_mouth"] is False
    assert gaming_profile["reaction_cue_driven_expression_states"] is True
    assert gaming_profile["cinematic_performance_motion"] is True
    assert gaming_profile["photorealistic_synthetic_host"] is True
    assert gaming_profile["expression_crossfades"] is True
    assert islamic_profile["selected"] is False
    assert islamic_profile["religious_or_reverent_topic_excluded"] is True


def test_scheduled_reaction_avatar_filter_uses_contextual_listener_body_language():
    value = scheduled_reaction_avatar_layout_filter(
        30,
        performance_cues=[
            ReactionCue("shock", 5.2, 7.05, "right", "ternyata"),
            ReactionCue("important", 12.0, 13.85, "left", "penting"),
        ],
    )

    assert value.startswith("setpts=PTS-STARTPTS,split=2")
    assert "HOST VIRTUAL • REACTION" in value
    assert "between(t,5.200,7.050)" in value
    assert "between(t,12.000,13.850)" in value
    assert "-26*between(t,5.200,7.050)" in value
    assert "9*between(t,12.000,13.850)" in value
    assert "between(t,5.020,5.200)" in value
    assert "between(t,1.850,1.955)" in value
    assert "0.004*sin(0.70*t)" in value
    assert "exp(-4*(t-5.200))" in value
    assert "between(t,5.110,5.218)" in value
    assert "fade=t=in:st=5.200:d=0.055:alpha=1" in value
    assert "fendy-reaction-avatar-real-neutral-v3.png" in value
    assert "fendy-reaction-avatar-real-blink-v3.png" in value
    assert "fendy-reaction-avatar-real-shock-v3.png" in value
    assert "fendy-reaction-avatar-real-laugh-v3.png" in value
    assert "fendy-reaction-avatar-real-skeptical-v3.png" in value
    assert "fendy-reaction-avatar-real-warm-v3.png" in value
    # Every static avatar stream spans the full timeline. Do not depend on
    # overlay EOF behavior for even the one-frame blink asset.
    assert value.count("loop=loop=-1:size=1:start=0") == 6
    assert "vignette=PI/9" in value
    assert value.count("shortest=1") >= 6
    assert "trim=duration=30.000" in value
    assert "generate-audio" not in value


def test_reaction_avatar_can_respond_to_an_early_hook():
    clip = ClipCandidate(
        1,
        100,
        130,
        30,
        90,
        "Ternyata pemain kaget",
        "test",
        "Ternyata bolanya masuk dan semua kaget.",
    )
    cues = detect_reaction_cues(
        clip,
        [TranscriptSegment(100.0, 102.0, "Ternyata bolanya masuk, kaget!")],
        earliest_start=0.2,
    )

    assert len(cues) == 1
    assert cues[0].kind == "shock"
    assert 0.2 <= cues[0].start < 3.45


def test_cron_subscribe_pulse_is_brief_mid_video_and_caption_safe():
    value = shorts_mid_subscribe_pulse_filter(30.0)

    assert "SUBSCRIBE" in value
    assert "LANJUTKAN SERI INI" in value
    assert "between(t,11.400,12.850)" in value
    assert "y=286" in value
    assert "t-11.400" in value
    assert "t-12.690" in value


def test_editorial_transformation_contract_requires_new_grounded_analysis():
    clip = ClipCandidate(
        1,
        0,
        30,
        30,
        88,
        "Dampak menunda keputusan",
        "alur lengkap",
        "Keputusan menunda pembayaran membuat keluarga kehilangan kesempatan.",
    )

    generic = editorial_transformation_profile(
        clip,
        "POV viral yang wajib ditonton.",
        "Konten menarik untuk semua orang.",
        30,
    )
    grounded = editorial_transformation_profile(
        clip,
        "Nilai dampak keputusan ini terhadap keluarga.",
        "Menunda pembayaran membuat keluarga kehilangan kesempatan.",
        30,
    )
    fallback_grounded = editorial_transformation_profile(
        clip,
        pov_banner_text(clip),
        "Menunda pembayaran membuat keluarga kehilangan kesempatan.",
        30,
    )

    assert generic["passed"] is False
    assert generic["adds_interpretive_value"] is False
    assert grounded["passed"] is True
    assert grounded["takeaway_grounded_in_source"] is True
    assert grounded["distinct_timed_windows"] == 2
    assert "crop" in grounded["cosmetic_changes_not_counted"]
    assert fallback_grounded["passed"] is True


def test_islamic_fallback_pov_adds_two_new_concepts_when_source_already_says_syarat():
    text = (
        "Kalau rukiah kita tahu, orang minta dirukiah dengan syarat harus bisa "
        "membaca Al-Quran agar kemudian bisa rukiah sendiri."
    )
    clip = ClipCandidate(
        1,
        0,
        35,
        35,
        91,
        "Syarat rukiah mandiri",
        "alur lengkap",
        text,
    )

    angle = pov_banner_text(clip)
    profile = editorial_transformation_profile(
        clip,
        angle,
        "BISA RUKIAH SENDIRI",
        35,
    )

    assert profile["new_editorial_concept_count"] >= 2
    assert profile["adds_interpretive_value"] is True
    assert profile["passed"] is True


def test_clean_detail_crop_avoids_extreme_landscape_upscale(monkeypatch, tmp_path):
    monkeypatch.setattr("clipper.get_video_size", lambda _path: (1920, 1080))
    clip = ClipCandidate(1, 0, 30, 30, 85, "Judul", "test", "Isi")

    value, detail = vertical_clean_detail_crop_filter(
        tmp_path / "source.mp4",
        clip,
        "center",
    )

    assert "crop=810:1080:554:0" in value
    assert "scale=1080:1440:flags=lanczos" in value
    assert "pad=1080:1920:0:240:color=#050B0A" in value
    assert "gblur=" not in value
    assert detail["layout"] == "clean_solid_canvas"
    assert detail["extreme_upscale_avoided"] is True


def test_shorts_cover_moment_uses_adaptive_reference_style_card():
    value = enhanced_edit_filter(
        60,
        "clip.hook.txt",
        pov_text_filename="clip.pov.txt",
        cover_text_filename="clip.cover.txt",
    )

    assert "textfile='clip.cover.txt'" in value
    assert "color=white@0.97" in value
    assert "color=#FACC15@1.0" in value
    assert "fontcolor=black:fontsize=58" in value
    assert "x=96:y=1114" in value
    assert "between(t,0,3.200)" in value
    assert "text='FAKTA / PELAJARAN'" in value
    assert "text='@ryuundy'" not in value
    assert "text='LIHAT PENJELASANNYA'" not in value
    assert "textfile='clip.hook.txt'" not in value


def test_viral_title_overlay_clamps_window_to_short_clip_duration():
    value = viral_title_overlay_filter("clip.cover.txt", 1.4)

    assert "textfile='clip.cover.txt'" in value
    assert "between(t,0,1.400)" in value
    assert "color=white@0.97" in value
    assert "text='●'" in value
    assert "lt(mod(t,1.05),0.46)" in value


def test_shorts_cta_is_brief_contextual_overlay_at_end():
    value = shorts_cta_overlay_filter(
        30,
        "clip.engagement.txt",
        "clip.subscribe.txt",
    )

    assert "textfile='clip.engagement.txt'" in value
    assert "textfile='clip.subscribe.txt'" in value
    assert "color=#FF1744@0.94" in value
    assert "between(t,28.150,29.960)" in value
    assert "fade=" not in value


def test_shorts_engagement_prompt_follows_content_theme():
    islamic = ClipCandidate(
        1, 0, 30, 30, 90, "Hikmah Salat", "test", "Allah mengajarkan hikmah salat."
    )
    mystery = ClipCandidate(
        2, 0, 30, 30, 90, "Misteri Lama", "test", "Kisah mitos dan misteri ini belum terbukti."
    )

    assert shorts_engagement_prompt(islamic) == "HIKMAH MANA YANG PALING NGENA?"
    assert shorts_engagement_prompt(mystery) == "MITOS ATAU FAKTA MENURUTMU?"
    assert subscribe_value_prompt(islamic) == "SUBSCRIBE UNTUK HIKMAH BERIKUTNYA"
    assert subscribe_value_prompt(mystery) == "SUBSCRIBE UNTUK CERITA & CEK FAKTA BERIKUTNYA"


def test_subscriber_intent_rewards_complete_repeatable_clip():
    clip = ClipCandidate(
        1,
        0,
        30,
        30,
        90,
        "Hikmah Menjaga Hati",
        "test",
        "Allah mengajarkan hikmah yang dapat diterapkan dalam kehidupan sehari-hari.",
        hook="Kenapa hati mudah berubah?",
        key_point_score=82,
        loop_score=52,
        boundary_quality="payoff_tuntas",
    )

    profile = subscriber_intent_profile(clip)

    assert profile["score"] == 100
    assert profile["label"] == "kuat"
    assert profile["requires_post_publish_calibration"] is True


def test_long_form_subscribe_cta_only_needs_a_compact_final_window():
    value = long_form_subscribe_overlay_filter(60, "part.subscribe.txt")

    assert "text='LANJUTKAN SERI INI'" in value
    assert "textfile='part.subscribe.txt'" in value
    assert "between(t,54.800,59.880)" in value
    assert "fade=" not in value


def test_shorts_cta_voiceover_ducks_dialog_and_stays_inside_card_window():
    value = shorts_cta_voiceover_mix_filter(30)

    assert "between(t,28.150,30.000),0.34,1" in value
    assert "atrim=start=0:end=1.690" in value
    assert "adelay=delays=28270:all=1" in value
    assert "loudnorm=I=-14:TP=-1.2:LRA=7" in value
    assert "[cta_audio_out]" in value


def test_creator_commentary_uses_real_voice_window_and_ducks_only_that_window():
    value = creator_commentary_mix_filter(35, 8, 9.5)

    assert "between(t,9.500,17.500),0.20,1" in value
    assert "atrim=start=0:end=8.000" in value
    assert "adelay=delays=9500:all=1" in value
    assert "loudnorm=I=-15:TP=-1.2:LRA=7" in value
    assert value.endswith("[creator_audio_out]")


def test_shorts_cta_voiceover_copy_is_configurable_and_bounded(monkeypatch):
    monkeypatch.setenv("CTA_VOICEOVER_TEXT", "  Ikuti akun ini   untuk kajian berikutnya!  ")
    assert shorts_cta_voiceover_text() == "Ikuti akun ini untuk kajian berikutnya!"

    monkeypatch.setenv("CTA_VOICEOVER_TEXT", "x" * 160)
    assert len(shorts_cta_voiceover_text()) == 120


def test_compact_short_protects_payoff_from_end_cta():
    compact = ClipCandidate(1, 0, 30, 30, 88, "Jawaban", "test", "Jawabannya jelas.")
    longer = ClipCandidate(1, 0, 48, 48, 88, "Jawaban", "test", "Jawabannya jelas.")

    assert shorts_should_protect_payoff(compact) is True
    assert shorts_should_protect_payoff(longer) is False


def test_shorts_policy_compliance_records_three_minute_official_and_local_limits():
    compliance = shorts_policy_compliance(44.8, embedded_cover=True)
    longer_compliance = shorts_policy_compliance(120.0, embedded_cover=True)
    outside_growth_window = shorts_policy_compliance(180.8, embedded_cover=True)

    assert compliance["official_max_seconds"] == 180
    assert compliance["fendy_clipper_min_seconds"] == 25
    assert compliance["fendy_clipper_max_seconds"] == 180
    assert compliance["duration_within_official_limit"] is True
    assert compliance["duration_within_growth_window"] is True
    assert compliance["duration_within_fendy_clipper_limit"] is True
    assert longer_compliance["duration_within_growth_window"] is True
    assert outside_growth_window["duration_within_official_limit"] is False
    assert outside_growth_window["duration_within_growth_window"] is False
    assert compliance["engaged_views_retained_as_quality_metric"] is True
    assert compliance["custom_thumbnail_upload_supported"] is True
    assert compliance["custom_thumbnail_requires_verified_account"] is True
    assert compliance["thumbnail_strategy"] == "custom_upload_with_embedded_frame_fallback"
    assert compliance["embedded_cover_frame_retained_as_fallback"] is True
    assert compliance["inauthentic_content_policy_reviewed"] is True
    assert compliance["claimed_content_over_one_minute_block_risk"] is False
    assert compliance["recommendation_or_monetization_guarantee"] is False
    assert compliance["content_specific_subscribe_value_proposition"] is True
    assert compliance["subscription_incentive_or_reward_offered"] is False
    assert compliance["same_source_series_requires_distinct_viewer_questions"] is True
    assert compliance["fresh_conversation_pattern_is_editorial_signal_only"] is True
    assert compliance["direct_reupload_pattern_treated_as_monetization_strategy"] is False


def test_youtube_policy_snapshot_marks_future_rules_for_review_without_assuming_them():
    current = youtube_policy_snapshot(as_of=date(2026, 8, 21))
    future = youtube_policy_snapshot(as_of=date(2027, 8, 21))

    assert current["review_required"] is False
    assert future["review_required"] is True
    assert future["future_year_assumed_unchanged"] is False
    assert future["rules_are_runtime_guarantee"] is False
    assert len(future["official_sources"]) == 14


def test_youtube_policy_snapshot_tracks_september_2026_claim_transition():
    before = youtube_policy_snapshot(as_of=date(2026, 9, 23))
    effective = youtube_policy_snapshot(as_of=date(2026, 9, 24))

    assert before["claimed_short_over_one_minute_automatic_block_currently_applies"] is True
    assert effective["claimed_short_over_one_minute_automatic_block_currently_applies"] is False
    assert effective["zero_active_claim_workflow_is_stricter_than_youtube"] is True


def test_twenty_k_readiness_is_a_stability_experiment_not_a_view_guarantee():
    clip = ClipCandidate(
        1,
        0,
        35,
        35,
        89,
        "Satu Pelajaran Penting",
        "test",
        "Masalah ini punya satu jawaban yang bisa diterapkan.",
        hook="Kenapa hasilnya selalu berbeda?",
        key_point_score=86,
        loop_score=61,
        boundary_quality="payoff_tuntas",
    )

    readiness = five_k_experiment_readiness(clip, "vertical_short")

    assert readiness["experiment_name"] == "sustainable_20k_20_subscriber_growth"
    assert readiness["target_views"] == 20000
    assert readiness["target_subscribers"] == 20
    assert readiness["target_subscribers_per_1000_views"] == 1.0
    assert readiness["stretch_target_views"] == 50000
    assert readiness["quality_metric"] == "engaged_views"
    assert readiness["minimum_short_export_score"] == 80
    assert readiness["quality_gate_passed"] is True
    assert readiness["status"] == "ready_to_test"
    assert readiness["guarantee"] is False
    assert "viewed_vs_swiped" in readiness["measure_after_publish"]
    assert "engaged_views" in readiness["measure_after_publish"]
    assert "subscribers_gained" in readiness["measure_after_publish"]
    assert readiness["review_checkpoints"] == [1000, 5000, 10000, 20000]
    assert [step["after_hours"] for step in readiness["youtube_studio_review_flow"]] == [
        6,
        48,
        168,
        672,
    ]
    assert "how_many_chose_to_view" in readiness["youtube_studio_review_flow"][0]["focus"]
    assert "engaged_views" in readiness["youtube_studio_review_flow"][1]["focus"]
    assert "subscribers_gained" in readiness["youtube_studio_review_flow"][2]["focus"]
    assert readiness["stability_definition"]["success_rule"] == "at_least_3_reach_20000_views_and_20_subscribers"
    assert readiness["iteration_guardrails"]["delete_and_reupload_to_reset_distribution"] is False
    assert two_k_experiment_readiness(clip, "vertical_short") == readiness
    assert one_k_experiment_readiness(clip, "vertical_short") == readiness


def test_micro_thesis_rewards_dilemma_nuance_safety_and_nonjudgmental_payoff():
    segments = [
        TranscriptSegment(0, 5, "Marah memang manusiawi, tapi keputusan saat emosi perlu ditunda"),
        TranscriptSegment(5, 11, "kalau ucapan kita mulai menyakiti atau membahayakan orang lain"),
        TranscriptSegment(11, 18, "ambil jarak, tenangkan tubuh, lalu cari bantuan dan titik temu"),
        TranscriptSegment(18, 25, "memilih jeda bukan berarti lemah, bisa jadi itu cara paling aman"),
    ]
    text = " ".join(item.text for item in segments)

    profile = micro_thesis_profile(text, 25)
    metrics = candidate_story_metrics(segments, 25)
    score, reasons = score_window(segments, 25)

    assert profile["qualified"] is True
    assert profile["structure_score"] >= 90
    assert profile["speech_density_fit"] is True
    assert profile["copied_reference_assets"] is False
    assert metrics["micro_thesis_qualified"] is True
    assert metrics["boundary_quality"] == "payoff_tuntas"
    assert score >= 78
    assert "micro-thesis bernuansa tuntas dalam 20–32 detik" in reasons


def test_kajian_short_requires_complete_five_beat_narrative_and_safe_context():
    segments = [
        TranscriptSegment(0, 2, "Tahukah kalian ada satu dosa yang menghabiskan pahala?"),
        TranscriptSegment(2, 7, "Kita rajin sholat dan sedekah, tetapi lisan masih menyakiti orang lain."),
        TranscriptSegment(7, 16, "Masalahnya, kezaliman kepada manusia tidak selesai dengan mengabaikan haknya."),
        TranscriptSegment(16, 28, "Karena itu kita perlu mengakui kesalahan dan mengembalikan hak orang yang dizalimi."),
        TranscriptSegment(28, 38, "Maka mintalah maaf sebelum terlambat. Jangan sampai pahala habis karena lisan kita."),
    ]

    arc = short_narrative_arc_profile(segments, 38)
    religious = religious_context_integrity_profile(segments, 38)
    metrics = candidate_story_metrics(segments, 38)
    score, reasons = score_window(segments, 38)

    assert arc["qualified"] is True
    assert all(arc["beats"].values())
    assert arc["duration_priority_25_45_seconds"] is True
    assert religious["safe_for_automatic_export"] is True
    assert religious["manual_source_and_claim_review_required"] is True
    assert metrics["narrative_arc_complete"] is True
    assert metrics["religious_context_safe"] is True
    assert score >= 78
    assert "hook, konteks, konflik, jawaban, dan ending terbentuk utuh" in reasons


def test_narrative_arc_recognizes_spoken_adversity_without_connector_word():
    segments = [
        TranscriptSegment(0, 3, "Real Madrid dan Barcelona? Itulah Andalusia."),
        TranscriptSegment(3, 8, "Andalusia nama Islamnya ketika datang Ratu Isabela."),
        TranscriptSegment(8, 17, "Habis umat Islam rata dengan tanah dan lari pontang panting."),
        TranscriptSegment(17, 28, "Makanya kalau kita lemah kita harus menjaga masjid kita."),
        TranscriptSegment(28, 35, "Jangan sampai diambil apa pun."),
    ]

    arc = short_narrative_arc_profile(segments, 35)

    assert arc["beats"]["tension"] is True
    assert arc["qualified"] is True


def test_candidate_pool_skips_kajian_greeting_and_starts_on_spoken_hook():
    segments = [
        TranscriptSegment(0, 3, "Assalamualaikum warahmatullahi wabarakatuh, pada kesempatan kali ini."),
        TranscriptSegment(3, 5, "Tahukah kalian ada satu dosa yang menghabiskan pahala?"),
        TranscriptSegment(5, 10, "Kita rajin sholat dan sedekah, tetapi lisan masih menyakiti orang lain."),
        TranscriptSegment(10, 19, "Masalahnya, kezaliman kepada manusia tidak selesai dengan mengabaikan haknya."),
        TranscriptSegment(19, 31, "Karena itu kita perlu mengakui kesalahan dan mengembalikan hak orang yang dizalimi."),
        TranscriptSegment(31, 41, "Maka mintalah maaf sebelum terlambat. Jangan sampai pahala habis karena lisan kita."),
    ]

    pool = build_candidate_pool(segments, 25, 45)

    assert pool
    assert min(candidate.start for candidate in pool) >= 3.1
    assert any(candidate.narrative_arc_complete for candidate in pool)
    assert any(candidate.score >= 78 for candidate in pool)


def test_kajian_short_rejects_dangling_hadith_quote_even_with_hook():
    segments = [
        TranscriptSegment(0, 3, "Tahukah kalian hadis yang sangat penting?"),
        TranscriptSegment(3, 12, "Dalam hadits Rasulullah bersabda bahwa"),
    ]

    profile = religious_context_integrity_profile(segments, 12)

    assert profile["is_religious_content"] is True
    assert profile["quoted_claim_incomplete"] is True
    assert profile["safe_for_automatic_export"] is False
    assert profile["theological_accuracy_guaranteed"] is False


def test_religious_claim_review_packet_preserves_timestamped_source_context():
    transcript = [
        TranscriptSegment(0, 4, "Sebelumnya ustaz menjelaskan bahwa pendapat harus dilihat bersama dalil dan keadaan."),
        TranscriptSegment(4, 8, "Tahukah kalian mengapa perkara ini penting?"),
        TranscriptSegment(8, 15, "Dalam hadits Rasulullah bersabda bahwa amal dinilai dari niatnya."),
        TranscriptSegment(15, 23, "Karena itu hukum dan penerapannya perlu dijelaskan dengan syarat yang lengkap."),
        TranscriptSegment(23, 31, "Maka jangan memotong ucapan sebelum penjelasan ulama selesai."),
        TranscriptSegment(31, 36, "Sesudahnya beliau membahas perbedaan keadaan setiap orang."),
    ]
    clip = ClipCandidate(
        1,
        4,
        31,
        27,
        90,
        "Jangan Memotong Penjelasan",
        "kajian lengkap",
        " ".join(item.text for item in transcript[1:5]),
    )

    packet = religious_claim_review_packet(clip, transcript[1:5], transcript)

    assert packet["review_required"] is True
    assert packet["risk_level"] == "high"
    assert packet["automatic_theological_approval"] is False
    assert packet["before_context"][0]["start"] == 0
    assert packet["after_context"][0]["start"] == 31
    assert any("hadith_attribution" in claim["types"] for claim in packet["claims"])
    assert "verify_quran_or_hadith_reference_and_wording" in packet["required_checks"]
    assert len(packet["clip_transcript_sha256"]) == 64
    assert packet["legacy_pipeline_changed"] is False


def test_micro_thesis_uses_restrained_authority_visuals_without_copying_reference():
    clip = ClipCandidate(
        index=1,
        start=0,
        end=25,
        duration=25,
        score=90,
        title="Cara Aman Menghadapi Marah",
        reason="alur bernuansa",
        text=(
            "Marah memang manusiawi, tapi keputusan saat emosi perlu ditunda kalau ucapan "
            "mulai menyakiti orang lain. Ambil jarak dan cari titik temu. Memilih jeda bukan "
            "berarti lemah, bisa jadi itu cara paling aman untuk semua sebelum menentukan "
            "langkah berikutnya dengan kepala jernih."
        ),
        hook="Marah itu manusiawi, tapi kapan harus berhenti?",
        boundary_quality="payoff_tuntas",
    )

    plan = auto_fyp_visual_plan(clip, "vertical_short")
    readiness = five_k_experiment_readiness(clip, "vertical_short")

    assert plan["accent"] == "restrained_authority"
    assert plan["visual_restraint"]["maximum_virtual_camera_cuts"] == 2
    assert plan["visual_restraint"]["reaction_stickers_allowed"] is False
    assert plan["visual_restraint"]["cinematic_smoke_allowed"] is False
    assert plan["micro_thesis"]["copied_reference_assets"] is False
    assert readiness["signals"]["micro_thesis_20_32_seconds"] is True
    assert readiness["iteration_guardrails"]["treat_single_viral_reference_as_outlier_not_baseline"] is True


def test_social_anecdote_rewards_first_person_setup_comparison_and_safe_punchline():
    segments = [
        TranscriptSegment(0, 4, "Saya tadi baru turun dari mobil lalu ada orang bilang"),
        TranscriptSegment(4, 9, "kok kamu kelihatan masih kecil, saya langsung kaget"),
        TranscriptSegment(9, 15, "Memang orang yang belum pernah ketemu saya sering salah kira"),
        TranscriptSegment(15, 20, "di HP badan saya terlihat tinggi besar"),
        TranscriptSegment(20, 23, "ternyata pas dilihat aslinya kecil, saya cuma bisa tertawa"),
    ]
    text = " ".join(item.text for item in segments)

    profile = social_anecdote_profile(text, 23)
    metrics = candidate_story_metrics(segments, 23)
    score, reasons = score_window(segments, 23)

    assert profile["qualified"] is True
    assert profile["structure_score"] >= 90
    assert profile["self_directed_payoff"] is True
    assert profile["synthetic_outrage_or_harassment_added"] is False
    assert metrics["social_anecdote_qualified"] is True
    assert metrics["boundary_quality"] == "payoff_tuntas"
    assert metrics["loop_score"] >= 45
    assert score >= 78
    assert "anekdot sosial punya setup, pembanding, dan punchline aman" in reasons


def test_social_anecdote_uses_brief_story_card_and_fast_face_safe_reframes():
    segments = [
        TranscriptSegment(0, 4, "Saya tadi baru turun dari mobil lalu ada orang bilang"),
        TranscriptSegment(4, 9, "kok kamu kelihatan masih kecil, saya langsung kaget"),
        TranscriptSegment(9, 15, "Memang orang yang belum pernah ketemu saya sering salah kira"),
        TranscriptSegment(15, 20, "di HP badan saya terlihat tinggi besar"),
        TranscriptSegment(20, 23, "ternyata pas dilihat aslinya kecil, saya cuma bisa tertawa"),
    ]
    text = " ".join(item.text for item in segments)
    clip = ClipCandidate(
        index=1,
        start=0,
        end=23,
        duration=23,
        score=92,
        title="Salah Dikira Saat Baru Datang",
        reason="anekdot lengkap",
        text=text,
        hook="Baru turun dari mobil langsung salah dikira",
        boundary_quality="payoff_tuntas",
    )

    plan = auto_fyp_visual_plan(clip, "vertical_short")
    cues = virtual_camera_angle_cues(
        clip,
        segments,
        limit=7,
        min_gap=2.2,
        target_cadence=2.8,
    )
    title_filter = viral_title_overlay_filter(
        "story.txt",
        clip.duration,
        overlay_seconds=float(plan["opening_context_seconds"]),
    )
    readiness = five_k_experiment_readiness(clip, "vertical_short")
    growth = codex_growth_blueprint(clip, "vertical_short")

    assert plan["accent"] == "story_punchline"
    assert plan["opening_context_seconds"] == 1.9
    assert plan["visual_restraint"]["maximum_virtual_camera_cuts"] == 7
    assert plan["visual_restraint"]["reaction_stickers_allowed"] is False
    assert plan["visual_restraint"]["authentic_source_reaction_priority"] is True
    assert len(cues) >= 4
    assert "between(t,0,1.900)" in title_filter
    assert readiness["signals"]["social_anecdote_18_32_seconds"] is True
    assert growth["conversion"]["visible_end_card"] is False
    assert growth["conversion"]["protect_story_punchline_and_natural_loop"] is True


def test_social_anecdote_does_not_reward_a_punchline_targeting_someone_else():
    text = (
        "Saya tadi datang lalu ada orang bilang sesuatu dan saya kaget. "
        "Setelah dilihat di HP ternyata dia memang bodoh dan jelek sekali."
    )

    profile = social_anecdote_profile(text, 22)

    assert profile["self_directed_payoff"] is False
    assert profile["qualified"] is False


def test_delayed_punchline_rewards_truthful_question_answer_and_late_self_payoff():
    segments = [
        TranscriptSegment(0, 4, "Ketika ditanya kenapa pintu rumah perlu dikunci, semua penasaran"),
        TranscriptSegment(4, 9, "Jadi sebenarnya tidak ada aturan yang memaksa jawaban tertentu"),
        TranscriptSegment(9, 15, "Yang penting jawab sesuai keadaan dan jangan mengarang"),
        TranscriptSegment(15, 20, "Ngapunten, saya cuma belum cukup umur untuk menjawabnya"),
    ]
    text = " ".join(item.text for item in segments)

    profile = delayed_punchline_profile(text, 20)
    metrics = candidate_story_metrics(segments, 20)
    score, reasons = score_window(segments, 20)

    assert profile["qualified"] is True
    assert profile["truthful_teaser_eligible"] is True
    assert profile["self_directed_payoff"] is True
    assert profile["attacks_someone_else"] is False
    assert metrics["delayed_punchline_qualified"] is True
    assert metrics["boundary_quality"] == "payoff_tuntas"
    assert metrics["loop_score"] >= 45
    assert score >= 78
    assert "tanya-jawab punya jawaban nyata dan punchline akhir yang aman" in reasons


def test_delayed_punchline_uses_truthful_teaser_and_clears_before_spoken_payoff():
    text = (
        "Ketika ditanya kenapa pintu rumah perlu dikunci semua penasaran. "
        "Jadi sebenarnya tidak ada aturan yang memaksa jawaban tertentu. "
        "Yang penting jawab sesuai keadaan dan jangan mengarang. "
        "Ngapunten, saya cuma belum cukup umur untuk menjawabnya."
    )
    clip = ClipCandidate(
        index=1,
        start=0,
        end=20,
        duration=20,
        score=92,
        title="Kenapa Pintu Rumah Dikunci",
        reason="tanya-jawab dan punchline tuntas",
        text=text,
        hook="Kenapa pintu rumah perlu dikunci?",
        loop_score=70,
        boundary_quality="payoff_tuntas",
    )

    plan = auto_fyp_visual_plan(clip, "vertical_short")
    teaser_filter = truthful_payoff_teaser_filter(
        "payoff.txt",
        clip.duration,
        start_seconds=1.65,
    )
    clean_filter = clean_detail_edit_filter(
        clip.duration,
        "hook.txt",
        payoff_teaser_text_filename="payoff.txt",
        payoff_teaser_start_seconds=1.65,
    )
    readiness = five_k_experiment_readiness(clip, "vertical_short")
    growth = codex_growth_blueprint(clip, "vertical_short")

    assert plan["accent"] == "payoff_teaser"
    assert plan["opening_context_seconds"] == 1.65
    assert plan["persistent_truthful_payoff_teaser"] is True
    assert plan["visual_restraint"]["reaction_stickers_allowed"] is False
    assert plan["visual_restraint"]["authentic_source_reaction_priority"] is True
    assert "between(t,1.650,17.650)" in teaser_filter
    assert "textfile='payoff.txt'" in clean_filter
    assert readiness["signals"]["delayed_punchline_16_26_seconds"] is True
    assert readiness["iteration_guardrails"]["payoff_teaser_must_quote_late_transcript"] is True
    assert growth["conversion"]["visible_end_card"] is False
    assert growth["reference_learning"]["teaser_quotes_transcript_and_clears_before_payoff"] is True


def test_delayed_punchline_rejects_attack_on_someone_else():
    text = (
        "Ketika ditanya kenapa dia datang semua penasaran. Jadi sebenarnya saya sudah tahu. "
        "Ternyata saya cuma ingin bilang dia bodoh dan jelek."
    )

    profile = delayed_punchline_profile(text, 20)

    assert profile["attacks_someone_else"] is True
    assert profile["qualified"] is False


def test_contrast_banter_rewards_setup_contrast_and_authentic_reaction():
    segments = [
        TranscriptSegment(0, 7, "Katanya ada beda gaya artis yang sudah sukses dan yang masih merintis, memang apa bedanya?"),
        TranscriptSegment(7, 15, "Host lalu bertanya supaya contohnya jelas dan tidak cuma menjadi anggapan umum."),
        TranscriptSegment(15, 24, "Kalau yang sudah sukses menaruh satu bungkus rokok di meja, sedangkan yang belum sukses masih minta satu batang."),
        TranscriptSegment(24, 34, "Tapi itu cuma candaan dari obrolan mereka. Nah itu bedanya, semua langsung tertawa hahaha."),
    ]
    text = " ".join(item.text for item in segments)

    profile = contrast_banter_profile(text, 34)
    metrics = candidate_story_metrics(segments, 34)
    score, reasons = score_window(segments, 34)

    assert profile["qualified"] is True
    assert profile["contrast_beat_count"] >= 2
    assert profile["authentic_source_reaction"] is True
    assert profile["health_sensitive_topic"] is True
    assert profile["manual_health_context_review_required"] is True
    assert profile["harmful_product_promotion"] is False
    assert metrics["contrast_banter_qualified"] is True
    assert metrics["boundary_quality"] == "payoff_tuntas"
    assert score >= 78
    assert "banter podcast punya setup, kontras, dan reaksi/payoff autentik" in reasons


def test_contrast_banter_uses_original_restrained_visual_treatment():
    text = (
        "Katanya ada beda gaya artis yang sudah sukses dan yang masih merintis, memang apa bedanya? "
        "Host lalu bertanya supaya contohnya jelas dan tidak cuma menjadi anggapan umum. "
        "Kalau yang sudah sukses menaruh satu bungkus rokok di meja, sedangkan yang belum sukses masih minta satu batang. "
        "Tapi itu cuma candaan dari obrolan mereka. Nah itu bedanya, semua langsung tertawa hahaha."
    )
    clip = ClipCandidate(
        index=1,
        start=0,
        end=34,
        duration=34,
        score=92,
        title="Apa Bedanya Gaya Mereka",
        reason="setup, kontras, dan reaksi tuntas",
        text=text,
        hook="Memang apa bedanya?",
        loop_score=64,
        boundary_quality="payoff_tuntas",
    )

    plan = auto_fyp_visual_plan(clip, "vertical_short")
    readiness = five_k_experiment_readiness(clip, "vertical_short")
    growth = codex_growth_blueprint(clip, "vertical_short")

    assert plan["accent"] == "banter_payoff"
    assert plan["opening_context_seconds"] == 1.2
    assert plan["visual_restraint"]["maximum_virtual_camera_cuts"] == 4
    assert plan["visual_restraint"]["reaction_stickers_allowed"] is False
    assert plan["visual_restraint"]["authentic_source_reaction_priority"] is True
    assert plan["visual_restraint"]["dialogue_first_audio"] is True
    assert readiness["signals"]["contrast_banter_22_50_seconds"] is True
    assert readiness["signals"]["manual_claim_and_context_review_required"] is True
    assert growth["conversion"]["visible_end_card"] is False
    assert growth["reference_learning"]["reference_channel_used_for_ideas_not_source_media"] is True


def test_contrast_banter_rejects_harmful_product_promotion():
    text = (
        "Katanya ada beda antara dua pembicara, memang apa bedanya? Host bertanya lalu mereka menjawab. "
        "Kalau yang satu biasa saja, sedangkan yang lain bilang rokok bikin sukses dan semua orang harus merokok. "
        "Tapi itulah bedanya, lalu semua tertawa hahaha setelah jawaban tersebut."
    )

    profile = contrast_banter_profile(text, 32)

    assert profile["harmful_product_promotion"] is True
    assert profile["qualified"] is False


def test_structured_comparison_rewards_question_evidence_and_fair_resolution():
    segments = [
        TranscriptSegment(0, 7, "Mengapa praktik agama di beberapa daerah bisa terlihat berbeda?"),
        TranscriptSegment(7, 17, "Pertama, contohnya aturan setempat memengaruhi bentuk acara tetapi bukan tujuan ibadahnya"),
        TranscriptSegment(17, 28, "Sedangkan di daerah lain bahasa dan kebiasaannya berbeda dengan contoh pertama"),
        TranscriptSegment(28, 39, "Kedua, misalnya sumber sejarah juga perlu dibandingkan sebelum membuat klaim umum"),
        TranscriptSegment(39, 47, "Namun perbedaan praktik tidak otomatis membuktikan kelompok lain lebih rendah"),
        TranscriptSegment(47, 55, "Jadi yang penting kita memeriksa sumber, konteks, dan kesimpulannya dengan adil serta membedakan pendapat dari data yang terverifikasi"),
    ]
    text = " ".join(item.text for item in segments)

    profile = structured_comparison_profile(text, 55)
    metrics = candidate_story_metrics(segments, 55)
    score, reasons = score_window(segments, 55)

    assert profile["qualified"] is True
    assert profile["comparison_beat_count"] >= 2
    assert profile["evidence_beat_count"] >= 2
    assert profile["qualified_resolution"] is True
    assert profile["sensitive_religious_comparison"] is True
    assert profile["manual_claim_and_context_review_required"] is True
    assert profile["attacks_protected_group"] is False
    assert metrics["structured_comparison_qualified"] is True
    assert metrics["boundary_quality"] == "payoff_tuntas"
    assert score >= 78
    assert "perbandingan punya pertanyaan, bukti bertahap, dan kesimpulan adil" in reasons


def test_structured_comparison_uses_fresh_evidence_stage_without_reference_branding():
    text = (
        "Mengapa praktik agama di beberapa daerah bisa terlihat berbeda? Pertama, "
        "contohnya aturan setempat memengaruhi bentuk acara tetapi bukan tujuan ibadahnya. "
        "Sedangkan di daerah lain bahasa dan kebiasaannya berbeda dengan contoh pertama. "
        "Kedua, misalnya sumber sejarah perlu dibandingkan sebelum membuat klaim umum. "
        "Namun perbedaan praktik tidak otomatis membuktikan kelompok lain lebih rendah. "
        "Jadi yang penting kita memeriksa sumber, konteks, dan kesimpulannya dengan adil "
        "serta membedakan pendapat dari data yang terverifikasi."
    )
    clip = ClipCandidate(
        index=1,
        start=0,
        end=55,
        duration=55,
        score=93,
        title="Mengapa Praktik Bisa Berbeda",
        reason="bukti bertahap dan kesimpulan adil",
        text=text,
        hook="Mengapa praktik agama bisa berbeda?",
        loop_score=58,
        boundary_quality="payoff_tuntas",
    )

    plan = auto_fyp_visual_plan(clip, "vertical_short")
    stage_filter = evidence_stage_overlay_filter("headline.txt", clip.duration)
    clean_filter = clean_detail_edit_filter(
        clip.duration,
        "hook.txt",
        cover_text_filename="headline.txt",
        title_overlay_seconds=2.4,
        evidence_stage_mode=True,
    )
    readiness = five_k_experiment_readiness(clip, "vertical_short")
    growth = codex_growth_blueprint(clip, "vertical_short")

    assert plan["accent"] == "evidence_stage"
    assert plan["opening_context_seconds"] == 2.4
    assert plan["three_beat_evidence_rail"] is True
    assert plan["visual_restraint"]["reaction_stickers_allowed"] is False
    assert "ARGUMEN / KONTEKS" in stage_filter
    assert "BUKTI 1 / 3" in stage_filter
    assert "BUKTI 2 / 3" in clean_filter
    assert "textfile='headline.txt'" in clean_filter
    assert readiness["signals"]["structured_comparison_38_60_seconds"] is True
    assert readiness["signals"]["manual_claim_and_context_review_required"] is True
    assert readiness["iteration_guardrails"]["duplicate_cold_open_excerpt"] is False
    assert growth["conversion"]["visible_end_card"] is False
    assert growth["reference_learning"][
        "sensitive_religious_comparison_requires_manual_claim_review"
    ] is True


def test_structured_comparison_rejects_protected_group_attack():
    text = (
        "Mengapa agama ini berbeda? Pertama, contohnya ada dua aturan. Kedua, misalnya "
        "ada tiga kebiasaan. Sedangkan kelompok lain berbeda dengan kami. Jadi mereka bodoh "
        "dan agama palsu, sementara kita paling benar tanpa perlu memeriksa sumber lagi."
    )

    profile = structured_comparison_profile(text, 48)

    assert profile["attacks_protected_group"] is True
    assert profile["qualified"] is False


def test_claim_rebuttal_rewards_direct_answer_evidence_stake_and_fair_principle():
    segments = [
        TranscriptSegment(0, 7, "Apakah proses ini settingan dan pemenangnya sudah ditentukan? Tidak, itu tidak benar."),
        TranscriptSegment(7, 17, "Saya tidak pernah menerima arahan untuk memenangkan siapa pun dan keputusan harus bisa dijelaskan."),
        TranscriptSegment(17, 29, "Kalau saya menerima sogokan 1 miliar atau 2 miliar, mengapa saya mempertaruhkan karier dan kepercayaan yang sudah dibangun?"),
        TranscriptSegment(29, 40, "Saya bekerja sejak tahun 2001, jadi pengalaman dan rekam jejak itu menjadi bukti yang harus ikut diperiksa."),
        TranscriptSegment(40, 50, "Di mata saya semua peserta dinilai dari hasil kerjanya, bukan asal suku atau etnisnya, supaya keputusan tetap adil."),
    ]
    text = " ".join(item.text for item in segments)

    profile = claim_rebuttal_profile(text, 50)
    metrics = candidate_story_metrics(segments, 50)
    score, reasons = score_window(segments, 50)

    assert profile["qualified"] is True
    assert profile["structure_score"] >= 90
    assert profile["allegation_or_challenge_in_opening"] is True
    assert profile["direct_denial"] is True
    assert profile["evidence_marker_count"] >= 2
    assert profile["personal_stake"] is True
    assert profile["impartial_closing"] is True
    assert profile["sensitive_identity_claim"] is True
    assert profile["manual_claim_and_context_review_required"] is True
    assert profile["copied_reference_assets"] is False
    assert metrics["claim_rebuttal_qualified"] is True
    assert metrics["boundary_quality"] == "payoff_tuntas"
    assert score >= 78
    assert "tuduhan dijawab langsung dengan bukti, risiko pribadi, dan prinsip adil" in reasons


def test_claim_rebuttal_uses_brief_original_card_and_speaker_led_visuals():
    text = (
        "Apakah proses ini settingan dan pemenangnya sudah ditentukan? Tidak, itu tidak benar. "
        "Saya tidak pernah menerima arahan untuk memenangkan siapa pun dan keputusan harus bisa dijelaskan. "
        "Kalau saya menerima sogokan 1 miliar atau 2 miliar, mengapa saya mempertaruhkan karier dan kepercayaan? "
        "Saya bekerja sejak tahun 2001, jadi pengalaman dan rekam jejak menjadi bukti yang harus diperiksa. "
        "Di mata saya semua peserta dinilai dari hasil kerjanya supaya keputusan tetap adil dan profesional."
    )
    clip = ClipCandidate(
        index=1,
        start=0,
        end=50,
        duration=50,
        score=92,
        title="Benarkah Prosesnya Sudah Diatur",
        reason="klarifikasi lengkap",
        text=text,
        hook="Benarkah pemenangnya sudah ditentukan?",
        loop_score=58,
        boundary_quality="payoff_tuntas",
    )

    plan = auto_fyp_visual_plan(clip, "vertical_short")
    title_filter = viral_title_overlay_filter(
        "claim.txt",
        clip.duration,
        overlay_seconds=float(plan["opening_context_seconds"]),
    )
    readiness = five_k_experiment_readiness(clip, "vertical_short")
    growth = codex_growth_blueprint(clip, "vertical_short")

    assert plan["accent"] == "claim_rebuttal"
    assert plan["opening_context_seconds"] == 1.05
    assert plan["visual_restraint"]["stable_speaker_priority"] is True
    assert plan["visual_restraint"]["maximum_virtual_camera_cuts"] == 4
    assert plan["visual_restraint"]["reaction_stickers_allowed"] is False
    assert plan["visual_restraint"]["cinematic_smoke_allowed"] is False
    assert plan["visual_restraint"]["dialogue_first_audio"] is True
    assert "between(t,0,1.050)" in title_filter
    assert "SHARE" not in title_filter
    assert readiness["signals"]["claim_rebuttal_36_58_seconds"] is True
    assert readiness["signals"]["manual_claim_and_context_review_required"] is True
    assert growth["conversion"]["visible_end_card"] is False
    assert growth["reference_learning"]["claim_rebuttal_requires_manual_claim_review"] is True
    assert growth["reference_learning"]["intrusive_share_overlay_or_mixed_source_branding_copied"] is False


def test_claim_rebuttal_rejects_bare_denial_without_evidence_or_fair_resolution():
    text = (
        "Apakah ini settingan? Tidak, itu tidak benar. Saya tidak pernah melakukannya. "
        "Pokoknya percaya saja karena saya sudah menjawab dan pembicaraan ini selesai sekarang."
    )

    profile = claim_rebuttal_profile(text, 45)

    assert profile["evidence_marker_count"] == 0
    assert profile["personal_stake"] is False
    assert profile["impartial_closing"] is False
    assert profile["qualified"] is False


def test_extended_short_requires_sustained_progress_and_complete_payoff():
    segments = [
        TranscriptSegment(0, 20, "Mengapa masalah ini penting dan apa risiko yang sering tidak disadari oleh banyak orang sejak awal pembahasan?"),
        TranscriptSegment(20, 40, "Pertama, kita perlu melihat konteks kejadian dan data utama supaya kesimpulan tidak dibuat terlalu cepat atau menyesatkan."),
        TranscriptSegment(40, 60, "Kemudian contoh pertama menunjukkan sebab yang berbeda, sementara bukti berikutnya menjelaskan dampaknya bagi kehidupan sehari-hari."),
        TranscriptSegment(60, 80, "Kedua, ada langkah yang bisa diperiksa sendiri agar informasi tersebut tidak hanya dipercaya tanpa sumber dan penjelasan."),
        TranscriptSegment(80, 100, "Namun kita juga perlu membedakan pendapat pembicara, fakta yang terverifikasi, dan bagian yang masih membutuhkan pemeriksaan lanjutan."),
        TranscriptSegment(100, 120, "Jadi intinya, langkah paling penting adalah memeriksa konteks dan bukti sebelum mengambil keputusan; itulah jawaban yang bermanfaat."),
    ]

    profile = extended_short_story_profile(segments, 120)
    metrics = candidate_story_metrics(segments, 120)
    score, reasons = score_window(segments, 120)

    assert profile["qualified"] is True
    assert profile["active_beat_coverage_ratio"] == 1.0
    assert profile["forced_to_three_minutes"] is False
    assert metrics["extended_short_qualified"] is True
    assert metrics["boundary_quality"] == "payoff_tuntas"
    assert score >= 78
    assert "alur panjang layak sampai payoff" in reasons
    assert "setiap blok 30 detik menambah informasi baru" in reasons


def test_extended_short_rejects_stretched_sparse_content():
    segments = [
        TranscriptSegment(0, 8, "Baik kita mulai pembahasannya."),
        TranscriptSegment(70, 78, "Ada hal lain yang ingin disampaikan."),
        TranscriptSegment(150, 158, "Sampai di sini dahulu."),
    ]

    profile = extended_short_story_profile(segments, 158)
    _score, reasons = score_window(segments, 158)

    assert profile["qualified"] is False
    assert profile["active_beat_coverage_ratio"] < 0.70
    assert "durasi panjang perlu perkembangan kuat" in reasons


def test_five_k_long_form_readiness_uses_story_gate_and_long_form_metrics():
    clip = ClipCandidate(
        1,
        0,
        540,
        540,
        89,
        "Satu Masalah dan Jawabannya",
        "alur utuh",
        "Konteks, perkembangan, bukti, dan kesimpulan tersusun lengkap.",
        hook="Mengapa masalah ini terus berulang?",
        boundary_quality="payoff_tuntas",
    )

    readiness = one_k_long_form_readiness(clip, {"quality_gate_passed": True})

    assert readiness["target_views"] == 5000
    assert readiness["target_subscribers"] == 20
    assert readiness["experiment_name"] == "5k_long_form_growth"
    assert readiness["review_checkpoints"] == [100, 500, 1000, 5000]
    assert readiness["quality_metric"] == "watch_time"
    assert readiness["quality_gate_passed"] is True
    assert readiness["guarantee"] is False
    assert "home_and_suggested_ctr" in readiness["measure_after_publish"]
    assert "audience_retention_dips_and_spikes" in readiness["measure_after_publish"]


def test_auto_fyp_visual_plan_uses_archival_accent_only_when_story_supports_it():
    clip = ClipCandidate(
        index=1,
        start=0,
        end=45,
        duration=45,
        score=90,
        title="Sejarah Peradaban Islam",
        reason="alur kuat",
        text="Arsip dokumenter ini membahas khalifah dan pelajaran dari masa lalu.",
        hook="Apa yang terlupakan dari sejarah ini?",
        pov="Melihat hikmah sejarah untuk hari ini",
    )

    plan = auto_fyp_visual_plan(clip, "vertical_short")

    assert plan["base"] == "cinematic_clean_detail"
    assert plan["accent"] == "retro_archive"
    assert plan["content_derived"] is True
    assert plan["stack_all_effects"] is False


def test_auto_fyp_uses_topic_specific_motion_for_politics_podcast_and_quran():
    politics = ClipCandidate(
        1, 0, 36, 36, 88, "Politik Umat", "konteks", "Kebijakan pemerintah dan politik umat perlu dibahas dengan adil."
    )
    podcast = ClipCandidate(
        2, 0, 36, 36, 88, "Podcast Islam", "dialog", "Host dan narasumber berdiskusi tentang kehidupan Muslim."
    )
    quran = ClipCandidate(
        3, 0, 36, 36, 88, "Tadabbur Al-Qur'an", "renungan", "Ayat ini dijelaskan bersama tafsir dan konteks riwayatnya."
    )

    assert editorial_motion_style(politics) == "civic_context"
    assert auto_fyp_visual_plan(politics, "vertical_short")["accent"] == "context_briefing"
    assert visual_theme_profile(politics)["badge"] == "KONTEKS / UMAT"

    assert editorial_motion_style(podcast) == "conversation_pulse"
    assert auto_fyp_visual_plan(podcast, "vertical_short")["accent"] == "dialogue_focus"
    podcast_filters = topic_motion_overlay_filters(36, visual_theme_profile(podcast), [8.0])
    assert any("abs(sin" in item for item in podcast_filters)

    assert editorial_motion_style(quran) == "reverent_reference"
    assert auto_fyp_visual_plan(quran, "vertical_short")["accent"] == "reverent_focus"
    assert visual_theme_profile(quran)["badge"] == "DALIL / RENUNGAN"


def test_auto_fyp_turns_practical_islam_into_guided_steps_with_adaptive_cards():
    clip = ClipCandidate(
        4,
        0,
        34,
        34,
        90,
        "Cara Memperbaiki Shalat yang Terburu-buru",
        "panduan utuh",
        "Dalam Islam, perbaiki shalat dengan memahami prinsipnya lalu lakukan langkah yang benar.",
        hook="Apa yang harus diperbaiki lebih dulu?",
        pov="Perhatikan sebab langkah ini sering terlewat",
        boundary_quality="payoff_tuntas",
    )

    plan = auto_fyp_visual_plan(clip, "vertical_short")
    profile = visual_theme_profile(clip)
    rendered_filter = clean_detail_edit_filter(
        34,
        "hook.txt",
        editorial_text_filename="editorial.txt",
        takeaway_text_filename="takeaway.txt",
        theme_profile=profile,
    )

    assert islamic_editorial_lane(clip) == "practical_guidance"
    assert editorial_motion_style(clip) == "practical_guidance"
    assert plan["accent"] == "guided_steps"
    assert plan["transformation_recipe"]["layers"] == ["problem", "principle", "next_step"]
    assert plan["transformation_recipe"]["synthetic_claims_allowed"] is False
    assert "PRINSIPNYA" in rendered_filter
    assert "LANGKAH PRAKTIS" in rendered_filter
    assert "x=986:y=590" in rendered_filter


def test_music_policy_requires_double_opt_in_for_third_party_recordings(monkeypatch):
    monkeypatch.setenv("SHORTS_BACKGROUND_MUSIC_ENABLED", "true")
    monkeypatch.delenv("SHORTS_ALLOW_THIRD_PARTY_MUSIC", raising=False)
    monkeypatch.delenv("SHORTS_PROCEDURAL_MUSIC_ENABLED", raising=False)

    safe_default = background_music_render_policy("vertical_short")

    assert safe_default["library_music_enabled"] is True
    assert safe_default["library_music_requested"] is False
    assert safe_default["procedural_music_requested"] is False

    monkeypatch.setenv("SHORTS_ALLOW_THIRD_PARTY_MUSIC", "true")
    explicit_opt_in = background_music_render_policy("vertical_short")
    assert explicit_opt_in["library_music_requested"] is True


def test_thumbnail_story_copy_is_compact_and_truthful():
    clip = ClipCandidate(
        1,
        0,
        30,
        30,
        91,
        "Ucapan yang Mengubah Cara Pandang",
        "test",
        "Nasihat ini menjelaskan dampak merendahkan orang lain.",
        hook="Jangan Pernah Meremehkan Orang",
        pov="POV: Kamu baru sadar ucapan kecil bisa melukai orang lain selamanya",
    )

    copy = thumbnail_story_copy(clip)

    assert copy["eyebrow"] == "JANGAN ABAIKAN"
    assert "POV:" not in copy["headline"]
    assert len(copy["headline"].splitlines()) <= 2
    assert copy["headline"] == "JANGAN PERNAH\nMEREMEHKAN ORANG"
    assert copy["support"] == "KAMU BARU SADAR UCAPAN\nKECIL BISA MELUKAI ORANG"


def test_shorts_thumbnail_copy_drops_dangling_punctuation_after_compaction():
    clip = ClipCandidate(
        1,
        0,
        46,
        46,
        91,
        "Salah Langkah, Salah Pandang: Hati-hati Sebelum Kena Korban",
        "test",
        "Kesalahan kecil bisa berujung pada masalah.",
        hook="Salah Langkah, Salah Pandang: Hati-hati Sebelum Kena Korban",
        pov="Hati-hati sebelum mengambil keputusan",
    )

    copy = thumbnail_story_copy(clip)

    assert copy["headline"] == "SALAH LANGKAH,\nSALAH PANDANG"
    assert len(copy["headline"].splitlines()) == 2
    assert len(copy["headline"].replace("\n", " ").split()) <= 6


def test_thumbnail_filter_uses_vertical_and_landscape_upload_shapes():
    vertical = designed_thumbnail_filter(
        "headline.txt",
        "support.txt",
        long_form=False,
        accent="#FACC15",
        accent_secondary="#22D3EE",
    )
    landscape = designed_thumbnail_filter(
        "headline.txt",
        "support.txt",
        long_form=True,
        accent="#FACC15",
        accent_secondary="#22D3EE",
    )

    assert "scale=1080:1920" in vertical
    assert "color=white@0.97" in vertical
    assert "fontcolor=black:fontsize=58" in vertical
    assert "x=96:y=1114" in vertical
    assert "text='WAJIB TAHU'" in vertical
    assert "text='LIHAT PENJELASANNYA'" not in vertical
    assert "scale=1280:720" in landscape
    assert "text='WAJIB TAHU'" in landscape
    assert "text='●'" in landscape
    assert "text='RESUME CERITA'" not in landscape
    assert shorts_cover_frame_timestamp(60) == 0.78
    assert shorts_cover_frame_timestamp(0.12) == 0.1


def test_long_form_thumbnail_variants_change_layout_materially():
    variants = [
        designed_thumbnail_filter(
            "headline.txt",
            "support.txt",
            long_form=True,
            accent="#FACC15",
            accent_secondary="#22D3EE",
            variation=index,
        )
        for index in range(3)
    ]

    assert len(set(variants)) == 3
    assert "drawbox=x=0:y=0:w=760:h=720" in variants[0]
    assert "drawbox=x=0:y=382:w=1280:h=338" in variants[1]
    assert "drawbox=x=362:y=82:w=556:h=556" in variants[2]


def test_shorts_context_card_varies_label_color_and_geometry_from_story():
    value = viral_title_overlay_filter(
        "headline.txt",
        30,
        eyebrow="RENUNGAN / HIKMAH",
        accent="#22C55E",
        variation=2,
    )

    assert "text='RENUNGAN / HIKMAH'" in value
    assert "color=#22C55E@1.0" in value
    assert "x=72:y=1010:w=796:h=9" in value
    assert "x=88:y=1120" in value
    assert "color=#0B3D2E@0.72" in value
    assert "color=#D4A017@0.48" in value
    assert "text='◆'" in value


def test_non_islamic_context_card_does_not_add_islamic_carving():
    value = viral_title_overlay_filter(
        "headline.txt",
        30,
        eyebrow="FAKTA / PELAJARAN",
        accent="#FACC15",
    )

    assert "color=#0B3D2E@0.72" not in value
    assert "color=#D4A017@0.48" not in value


def test_long_form_cold_open_uses_content_theme_badge():
    value = landscape_compilation_edit_filter(
        45,
        "hook.txt",
        section_number=1,
        section_count=4,
        theme_profile={
            "accent": "#22C55E",
            "accent_secondary": "#FACC15",
            "badge": "RENUNGAN / HIKMAH",
            "emphasis_label": "AMBIL HIKMAH",
            "grade": "eq=contrast=1.0",
        },
    )

    assert "text='RENUNGAN / HIKMAH'" in value
    assert "text='WAJIB TAHU'" not in value


def test_fyp_analysis_explains_hook_first_30_seconds_and_codex_ideas():
    segments = [
        TranscriptSegment(0, 3, "Tahukah kamu kenapa cara ini berbahaya?"),
        TranscriptSegment(3, 12, "Masalahnya ternyata ada pada keputusan pertama."),
        TranscriptSegment(12, 24, "Intinya ada satu kunci yang wajib diingat."),
        TranscriptSegment(24, 32, "Solusinya sederhana dan ini kesimpulannya."),
    ]

    analysis = candidate_fyp_analysis(segments, 32, 89)

    assert analysis["fyp_label"] == "Sangat kuat"
    assert "3 detik awal punya pemicu rasa penasaran" in analysis["strengths"]
    assert any("30 detik awal" in item for item in analysis["strengths"])
    assert analysis["pov"]
    assert analysis["improvement_ideas"]
    assert all(" — " in item for item in analysis["improvement_ideas"])


def test_codex_ideas_are_contextual_and_do_not_repeat_ending_fixes():
    segments = [
        TranscriptSegment(0, 8, "Nah jadi sebelumnya kita membahas hal lainnya."),
        TranscriptSegment(8, 18, "Masalah terbesar ternyata ada pada keputusan pertama."),
        TranscriptSegment(18, 28, "Kemudian pembahasannya masih berlanjut tanpa jawaban"),
    ]

    analysis = candidate_fyp_analysis(segments, 28, 58)
    ideas = analysis["improvement_ideas"]

    assert any(
        item.startswith("Hook —") and "Masalah terbesar ternyata" in item
        for item in ideas
    )
    assert sum(item.startswith("Ending —") for item in ideas) == 1
    assert not any(item.startswith("Loop —") for item in ideas)
    assert len(ideas) <= 3


def test_codex_structural_edit_trims_weak_intro_and_completes_ending():
    transcript = [
        TranscriptSegment(0, 4, "Nah jadi sebelumnya ada konteks panjang."),
        TranscriptSegment(4, 10, "Masalah terbesar ternyata ada pada keputusan pertama."),
        TranscriptSegment(10, 18, "Penjelasan ini masih berjalan tanpa penutup"),
        TranscriptSegment(18, 24, "Jawabannya akhirnya jelas dan bisa langsung diterapkan."),
    ]
    clip = ClipCandidate(
        1,
        0,
        18,
        18,
        62,
        "Keputusan Pertama",
        "test",
        " ".join(item.text for item in transcript[:3]),
        weaknesses=[
            "3 detik awal belum cukup menghentikan scroll",
            "payoff dan ending belum terasa tuntas",
        ],
        improvement_ideas=[
            "Hook — pindahkan potongan terkuat ke awal.",
            "Ending — lanjutkan sampai jawaban tuntas.",
        ],
    )

    apply_codex_structural_edit(
        clip,
        transcript,
        min_duration=10,
        max_duration=30,
    )

    assert 3.8 <= clip.start <= 4
    assert clip.end > 24
    assert any("Pembuka lemah dipangkas" in item for item in clip.applied_edits)
    assert any("Ending diperpanjang" in item for item in clip.applied_edits)
    assert clip.text.startswith("Masalah terbesar ternyata")
    assert clip.text.endswith("diterapkan.")


def test_codex_intro_trim_creates_room_for_payoff_without_exceeding_max_duration():
    transcript = [
        TranscriptSegment(0, 4, "Nah jadi sebelumnya ada konteks panjang."),
        TranscriptSegment(4, 10, "Masalah terbesar ternyata ada pada keputusan pertama."),
        TranscriptSegment(10, 20, "Penjelasan ini masih berjalan tanpa jawaban"),
        TranscriptSegment(20, 23.5, "Jawabannya jelas dan inilah kesimpulannya."),
    ]
    clip = ClipCandidate(
        1,
        0,
        20,
        20,
        62,
        "Keputusan Pertama",
        "test",
        " ".join(item.text for item in transcript[:3]),
        weaknesses=[
            "3 detik awal belum cukup menghentikan scroll",
            "payoff dan ending belum terasa tuntas",
        ],
        improvement_ideas=[
            "Hook — pindahkan klaim terkuat ke awal.",
            "Ending — lanjutkan sampai jawaban tuntas.",
        ],
    )

    apply_codex_structural_edit(
        clip,
        transcript,
        min_duration=10,
        max_duration=20,
    )

    assert clip.start >= 3.8
    assert clip.end >= 23.5
    assert clip.duration <= 20
    assert clip.text.endswith("kesimpulannya.")


def test_codex_structural_edit_automatically_extends_candidate_below_minimum_duration():
    transcript = [
        TranscriptSegment(
            0,
            12,
            "Tahukah kamu mengapa keputusan ini penting? Konteksnya harus dibaca dengan utuh.",
        ),
        TranscriptSegment(
            12,
            24,
            "Masalah dan jawabannya sudah jelas, tetapi interval media masih sedikit pendek.",
        ),
        TranscriptSegment(
            24,
            30,
            "Jadi kesimpulannya, ikuti bukti agar keputusan tetap aman.",
        ),
    ]
    clip = ClipCandidate(
        1,
        0,
        24.2,
        24.2,
        86,
        "Keputusan Aman",
        "test",
        " ".join(item.text for item in transcript[:2]),
        boundary_quality="kalimat_tuntas",
    )

    apply_codex_structural_edit(
        clip,
        transcript,
        min_duration=25,
        max_duration=45,
    )

    assert clip.duration >= 25
    assert clip.end >= 30
    assert clip.text.endswith("tetap aman.")
    assert any("Durasi kandidat diperpanjang otomatis" in item for item in clip.applied_edits)


def test_codex_render_plan_drives_hook_tempo_payoff_and_audio():
    clip = ClipCandidate(
        1,
        0,
        30,
        30,
        65,
        "Poin Utama",
        "test",
        "test",
        weaknesses=[
            "3 detik awal belum cukup menghentikan scroll",
            "tempo informasi awal berisiko terasa lambat",
            "payoff akhir belum terasa tegas",
        ],
    )
    plan = codex_edit_plan(clip)

    value = enhanced_edit_filter(
        30,
        "clip.hook.txt",
        payoff_text_filename="clip.payoff.txt",
        codex_plan=plan,
    )
    sounds = apply_codex_audio_cues([], 30, plan)

    assert plan.hook_boost and plan.tempo_boost and plan.ending_boost
    assert "between(t,0.05,0.58)" in value
    assert "between(t,7.000,7.320)" in value
    assert "text='INTISARI'" in value
    assert "textfile='clip.payoff.txt'" in value
    assert [cue.trigger for cue in sounds] == ["hook Codex", "payoff Codex"]


def test_codex_render_plan_always_hooks_and_closes_with_a_seamless_loop():
    clip = ClipCandidate(
        1,
        0,
        30,
        30,
        90,
        "Hook Utama",
        "test",
        "Kenapa langkah ini penting? Jawabannya karena hasilnya berubah.",
        loop_score=65,
        boundary_quality="payoff_tuntas",
    )
    plan = codex_edit_plan(clip)

    value = enhanced_edit_filter(
        30,
        "clip.hook.txt",
        payoff_text_filename="clip.payoff.txt",
        codex_plan=plan,
    )
    sounds = apply_codex_audio_cues([], 30, plan)

    assert plan.hook_boost is True
    assert plan.loop_boost is True
    assert "MASIH INGAT INI?" not in value
    assert "between(t,29.720,29.970)" in value
    assert "fade=t=out" not in value
    assert [cue.kind for cue in sounds] == ["emphasis", "loop"]


def test_codex_render_plan_does_not_force_an_unrelated_loop():
    clip = ClipCandidate(
        1,
        0,
        30,
        30,
        78,
        "Penjelasan Umum",
        "test",
        "Pembahasan selesai tetapi tidak kembali ke pembuka.",
        loop_score=12,
        boundary_quality="kalimat_tuntas",
    )

    plan = codex_edit_plan(clip)
    sounds = apply_codex_audio_cues([], 30, plan)

    assert plan.loop_boost is False
    assert [cue.kind for cue in sounds] == ["emphasis"]


def test_codex_ideas_move_to_applied_feedback_after_render_treatments():
    ideas = [
        "Hook — pindahkan klaim terkuat ke detik 0.",
        "Alur — ringkas konteks sebelum konflik.",
        "Ending — jadikan pelajaran sebagai kalimat terakhir.",
        "Loop — kembalikan jawaban ke pertanyaan awal.",
        "Visual — beri emphasis pada poin utama.",
        "Audio — beri accent pada payoff.",
    ]

    remaining, applied = resolve_codex_ideas(
        ideas,
        CodexEditPlan(
            hook_boost=True,
            tempo_boost=True,
            ending_boost=True,
            loop_boost=False,
        ),
        enhanced_edit=True,
        output_format="vertical_short",
        drawtext_supported=True,
    )

    assert remaining == ["Loop — kembalikan jawaban ke pertanyaan awal."]
    assert len(applied) == 5
    assert not any("loop diterapkan" in item.casefold() for item in applied)


def test_codex_ideas_stay_manual_when_enhanced_edit_is_disabled():
    ideas = ["Ending — lanjutkan sampai payoff tuntas."]

    remaining, applied = resolve_codex_ideas(
        ideas,
        CodexEditPlan(ending_boost=True),
        enhanced_edit=False,
        output_format="vertical_short",
        drawtext_supported=True,
    )

    assert remaining == ideas
    assert applied == []


def test_story_metrics_reward_a_key_point_with_question_to_payoff_loop():
    strong = [
        TranscriptSegment(0, 4, "Kenapa keputusan pertama ini sangat penting?"),
        TranscriptSegment(4, 16, "Masalahnya satu kesalahan kecil membuat semua langkah berikutnya gagal."),
        TranscriptSegment(16, 26, "Jawabannya, periksa keputusan pertama agar hasilnya berhasil."),
    ]
    filler = [
        TranscriptSegment(0, 10, "Pada kesempatan kali ini kita akan membahas beberapa hal."),
        TranscriptSegment(10, 26, "Dan lain sebagainya masih akan dijelaskan pada bagian berikutnya"),
    ]

    strong_metrics = candidate_story_metrics(strong, 26)
    filler_metrics = candidate_story_metrics(filler, 26)

    assert strong_metrics["key_point_score"] > filler_metrics["key_point_score"]
    assert strong_metrics["loop_score"] >= 45
    assert strong_metrics["boundary_quality"] == "payoff_tuntas"


def test_story_metrics_do_not_claim_loop_for_unrelated_question_and_payoff():
    unrelated = [
        TranscriptSegment(0, 4, "Kenapa keputusan pertama ini penting?"),
        TranscriptSegment(4, 16, "Pembahasan lalu berpindah ke tema lain."),
        TranscriptSegment(16, 26, "Kesimpulannya, menjaga salat adalah solusi terbaik."),
    ]

    metrics = candidate_story_metrics(unrelated, 26)

    assert metrics["loop_score"] < 45


def test_story_metrics_ignore_generic_overlap_when_claiming_a_loop():
    unrelated = [
        TranscriptSegment(0, 4, "Kenapa keputusan ini penting?"),
        TranscriptSegment(4, 16, "Pembahasan lalu berpindah ke tema lain."),
        TranscriptSegment(16, 26, "Kesimpulannya, menjaga salat itu penting."),
    ]

    metrics = candidate_story_metrics(unrelated, 26)

    assert metrics["loop_score"] < 45


def test_candidate_pool_skips_arbitrary_mid_sentence_end():
    segments = [
        TranscriptSegment(0, 8, "Kenapa keputusan ini berbahaya?"),
        TranscriptSegment(8, 20, "Masalahnya terjadi ketika langkah pertama dibiarkan tanpa"),
        TranscriptSegment(20, 31, "Jawabannya adalah memeriksa risiko sampai hasilnya jelas."),
    ]

    candidates = build_candidate_pool(segments, min_duration=15, max_duration=40)

    assert candidates
    assert all(not (19.5 <= candidate.end <= 20.5) for candidate in candidates)
    assert any(candidate.boundary_quality == "payoff_tuntas" for candidate in candidates)


def test_candidate_pool_does_not_cross_a_long_silence_or_topic_change():
    segments = [
        TranscriptSegment(0, 4, "Kenapa keputusan pertama ini penting?"),
        TranscriptSegment(4, 12, "Masalahnya ada risiko yang sering tidak disadari."),
        TranscriptSegment(12, 21, "Jawabannya adalah memeriksa bukti sampai kesimpulannya jelas."),
        TranscriptSegment(24, 29, "Pertanyaan berikutnya membahas masalah yang berbeda."),
        TranscriptSegment(29, 39, "Faktanya topik kedua memiliki konteks dan jawaban tersendiri."),
        TranscriptSegment(39, 47, "Intinya kedua pembahasan tidak boleh dicampurkan."),
    ]

    candidates = build_candidate_pool(segments, min_duration=15, max_duration=50)

    assert candidates
    assert all(candidate.end <= 21.25 or candidate.start >= 23.65 for candidate in candidates)
    assert all(not candidate.text.startswith("Pertanyaan berikutnya") for candidate in candidates)


def test_ffmpeg_output_metadata_is_explicitly_sanitized():
    args = ffmpeg_clean_metadata_args()

    assert args[:2] == ["-map_metadata", "-1"]
    assert "-map_metadata:s:v" in args
    assert "-map_metadata:s:a" in args
    assert "handler_name=" in args
    assert "license=" in args
    assert "copyright=" in args


def test_fyp_score_rewards_strong_opening_and_first_30_second_arc():
    strong = [
        TranscriptSegment(0, 3, "Tahukah kamu kenapa keputusan ini berbahaya?"),
        TranscriptSegment(3, 12, "Masalahnya ternyata bukan pada alat, tetapi langkah pertama."),
        TranscriptSegment(12, 22, "Intinya ada kunci penting yang wajib dipahami sebelum terlambat."),
        TranscriptSegment(22, 30, "Solusinya adalah memeriksa risiko lalu mengambil keputusan."),
        TranscriptSegment(30, 55, "Dengan cara itu masalah selesai dan hasilnya bisa dijelaskan dengan jelas."),
    ]
    weak = [
        TranscriptSegment(0, 12, "Nah jadi sebelumnya kita akan membahas beberapa hal terlebih dahulu."),
        TranscriptSegment(12, 28, "Kemudian ada bagian lain yang masih akan kita jelaskan nanti."),
        TranscriptSegment(28, 55, "Lalu pembicaraan berlanjut dengan konteks umum lainnya tanpa kesimpulan"),
    ]

    strong_score, _ = score_window(strong, 55)
    weak_score, _ = score_window(weak, 55)

    assert strong_score >= weak_score + 20
    assert strong_score < 100


def test_first_30_retention_profile_rewards_fresh_beats_without_dead_air():
    strong = [
        TranscriptSegment(0, 3, "Kenapa keputusan ini bisa berbahaya?"),
        TranscriptSegment(3.2, 8, "Masalahnya ternyata ada pada langkah pertama."),
        TranscriptSegment(8.2, 15, "Buktinya risiko naik ketika tanda ini diabaikan."),
        TranscriptSegment(15.1, 22, "Karena itu periksa satu hal penting sebelum memilih."),
        TranscriptSegment(22.2, 30, "Jawabannya, hentikan dulu lalu ambil keputusan yang aman."),
    ]
    weak = [
        TranscriptSegment(0, 5, "Nah jadi sebelumnya kita akan membahas beberapa hal."),
        TranscriptSegment(11, 15, "Kemudian penjelasannya masih berlanjut."),
        TranscriptSegment(24, 29, "Lalu ada konteks umum yang lainnya."),
    ]

    strong_profile = first_30_retention_profile(strong, 30)
    weak_profile = first_30_retention_profile(weak, 30)

    assert strong_profile["retention_readiness_score"] >= 78
    assert strong_profile["covered_beats"] == 5
    assert strong_profile["actual_retention_prediction"] is False
    assert weak_profile["longest_silence_seconds"] >= 9
    assert strong_profile["retention_readiness_score"] >= weak_profile["retention_readiness_score"] + 25


def test_retention_profile_marks_context_dependent_opening():
    segments = [
        TranscriptSegment(0, 3, "Dia kemudian melakukan hal tersebut."),
        TranscriptSegment(3, 9, "Penjelasan baru muncul setelah pembuka."),
    ]

    profile = first_30_retention_profile(segments, 9)

    assert profile["context_dependent_opening"] is True
    assert profile["hook_score"] < 50


def test_pov_banner_is_compact_and_uses_candidate_angle():
    clip = ClipCandidate(
        1,
        0,
        60,
        60,
        85,
        "Judul",
        "test",
        "Isi",
        pov="POV: Kamu baru sadar keputusan kecil ini punya dampak yang sangat besar.",
    )

    value = pov_banner_text(clip)

    assert "POV:" not in value
    assert len(value.split()) <= 12


def test_cinematic_pov_windows_only_select_direct_viewpoint_moments():
    clip = ClipCandidate(1, 10, 35, 25, 85, "Judul", "test", "Isi")
    segments = [
        TranscriptSegment(10, 12, "Pembahasan ini dimulai dari sebuah kejadian."),
        TranscriptSegment(14, 16, "Bayangkan kamu berada di posisi tersebut."),
        TranscriptSegment(18, 20, "Lalu pembahasan kembali menjadi umum."),
        TranscriptSegment(23, 25, "Menurut saya keputusan itu mengubah semuanya."),
        TranscriptSegment(33, 35, "Kamu harus ingat penutup ini."),
    ]

    assert cinematic_pov_windows(clip, segments) == [(4, 5.55), (13, 14.55)]


def test_animated_3d_cinematic_motion_reframes_only_inside_pov_windows():
    value = enhanced_edit_filter(
        30,
        "clip.hook.txt",
        variation=1,
        cinematic_pov_windows=[(5.0, 6.4), (14.0, 15.2)],
    )

    assert "if(between(t,5.000,6.400),28*sin(PI*(t-5.000)/1.400),0)" in value
    assert "if(between(t,14.000,15.200),32*sin(PI*(t-14.000)/1.200),0)" in value
    assert "x='(iw-ow)/2+-10*sin(PI*(t-5.000)/1.400)" in value
    assert "sin(2*PI*t/6)" not in value


def test_virtual_camera_angles_follow_spoken_beats_and_stay_sparse():
    clip = ClipCandidate(2, 10, 42, 32, 88, "Judul", "test", "Isi")
    segments = [
        TranscriptSegment(10, 12, "Pembuka singkat untuk topik ini."),
        TranscriptSegment(14, 16, "Ternyata keputusan pertama itu salah."),
        TranscriptSegment(18, 20, "Konteks berikutnya dijelaskan dengan tenang."),
        TranscriptSegment(23, 25, "Bayangkan kamu mengalami masalah yang sama."),
        TranscriptSegment(29, 31, "Solusinya harus dimulai dari langkah sederhana."),
        TranscriptSegment(36, 39, "Akhirnya hasilnya berubah dan jawabannya jelas."),
    ]

    cues = virtual_camera_angle_cues(clip, segments)

    assert len(cues) == 3
    assert [cue.start for cue in cues] == sorted(cue.start for cue in cues)
    assert all(right.start - left.start >= 5.2 for left, right in zip(cues, cues[1:]))
    assert len({cue.kind for cue in cues}) >= 3
    assert all(28 <= cue.zoom_pixels <= 48 for cue in cues)
    assert any("Ternyata" in cue.trigger for cue in cues)


def test_virtual_camera_filter_uses_deliberate_cut_instead_of_random_drift():
    cue = CameraAngleCue(
        kind="close_left",
        start=5.0,
        end=7.2,
        zoom_pixels=118,
        x_offset=-28,
        y_offset=-10,
        trigger="Ternyata keputusan pertama itu salah.",
    )

    value = enhanced_edit_filter(
        30,
        "clip.hook.txt",
        variation=1,
        camera_angle_cues=[cue],
    )

    assert "if(between(t,5.000,7.200),118+6*sin(PI*(t-5.000)/2.200),0)" in value
    assert "x='(iw-ow)/2+-28*between(t,5.000,7.200)'" in value
    assert "y='(ih-oh)/2+-10*between(t,5.000,7.200)'" in value
    assert "sin(2*PI*t/6)" not in value


def test_modern_blurred_frame_keeps_sharp_inset_over_moving_background():
    value = modern_blurred_video_frame_filter("#22C55E", "#FACC15")

    assert "split=2[modern_bg_src][modern_fg_src]" in value
    assert "scale=360:640" in value
    assert "gblur=sigma=18" in value
    assert "scale=1000:1778" in value
    assert "#FACC15@0.24" in value
    assert "#22C55E@0.34" in value
    assert "overlay=40:71" in value


def test_animated_3d_look_has_smoothing_depth_color_and_outline():
    value = animated_3d_look_filter()

    assert "hqdn3d=" in value
    assert "curves=master=" in value
    assert "colorbalance=" in value
    assert "edgedetect=" in value
    assert "blend=all_mode=multiply" in value
    assert "vignette=" in value


def test_animated_3d_look_has_safe_color_grade_fallback():
    value = animated_3d_look_filter(with_outline=False)

    assert "hqdn3d=" in value
    assert "curves=master=" in value
    assert "edgedetect=" not in value
    assert "blend=" not in value


def test_animated_3d_look_can_add_adaptive_clarity():
    value = animated_3d_look_filter(with_adaptive_sharpen=True)

    assert "hqdn3d=0:0:0.45:0.35" in value
    assert "blend=all_mode=multiply:all_opacity=0.07" in value
    assert value.endswith("cas=strength=0.30")


def test_accuracy_first_transcription_decode_uses_beam_search_and_word_timestamps(monkeypatch):
    monkeypatch.setenv("FENDY_CLIPPER_TRANSCRIPTION_HOTWORDS", "Ustaz Abdul Somad, Al-Qur'an")

    options = transcription_decode_options("id")

    assert options["language"] == "id"
    assert options["beam_size"] == 5
    assert options["best_of"] == 5
    assert options["word_timestamps"] is True
    assert options["condition_on_previous_text"] is True
    assert "beragam logat daerah" in options["initial_prompt"]
    assert "sia-siakan" in options["hotwords"]
    assert "Jamaah Tablig" in options["hotwords"]
    assert "Ustaz Abdul Somad, Al-Qur'an" in options["hotwords"]


def test_smart_transcript_segments_use_word_timestamps_and_sentence_boundaries():
    class Word:
        def __init__(self, start, end, word):
            self.start = start
            self.end = end
            self.word = word

    class Segment:
        start = 0.0
        end = 8.0
        text = "Mengapa hal ini penting? Karena jawabannya mengubah keputusan."
        words = [
            Word(0.1, 0.8, "Mengapa"),
            Word(0.8, 1.2, "hal"),
            Word(1.2, 1.5, "ini"),
            Word(1.5, 2.1, "penting?"),
            Word(3.0, 3.5, "Karena"),
            Word(3.5, 4.2, "jawabannya"),
            Word(4.2, 4.8, "mengubah"),
            Word(4.8, 5.5, "keputusan."),
        ]

    rows = smart_transcript_segments(Segment())

    assert [(row.start, row.end, row.text) for row in rows] == [
        (0.1, 2.1, "Mengapa hal ini penting?"),
        (3.0, 5.5, "Karena jawabannya mengubah keputusan."),
    ]


def test_animated_3d_basic_fallback_uses_widely_available_filters():
    value = animated_3d_fallback_filter()

    assert value.startswith("eq=")
    assert "unsharp=" in value
    assert "vignette=" in value
    assert "hqdn3d=" not in value
    assert "curves=" not in value


def test_retro_tv_look_has_monochrome_grain_scanlines_flicker_and_scratches():
    value = retro_tv_look_filter()

    assert "saturation=0.08" in value
    assert "sin(2*PI*t*7)" in value
    assert "noise=alls=8:allf=t+u" in value
    assert "drawgrid=" in value
    assert value.count("drawbox=") == 2
    assert "enable='lt(mod(t+" in value
    assert "vignette=PI/4.8" in value
    assert "curves=master=" in value


def test_retro_tv_look_has_safe_fallback_without_curves():
    value = retro_tv_look_filter(with_curves=False)

    assert "curves=" not in value
    assert "noise=alls=8:allf=t+u" in value


def test_modern_gradient_border_uses_dual_tone_glow_layers():
    filters = modern_gradient_border_filters("#22C55E", "#FACC15")
    value = ",".join(filters)

    assert "#22C55E@0.62" in value
    assert "#FACC15@0.20" in value
    assert "color=white@0.22" in value
    assert "x='35+775*mod(t,4.8)/1.2'" in value
    assert "between(mod(t,4.8),3.6,4.8)" in value


def test_intro_particle_burst_stays_brief_and_near_the_frame_edges():
    filters = intro_particle_burst_filters("#22C55E", "#FACC15")
    value = ",".join(filters)

    assert len(filters) == 8
    assert "between(t,0.04,0.72)" in value
    assert "between(t,0.22,0.84)" in value
    assert "#22C55E@0.92" in value
    assert "#FACC15@0.88" in value


def test_enhanced_edit_filter_falls_back_without_drawtext():
    value = enhanced_edit_filter(
        60,
        "clip.hook.txt",
        emphasis_times=[10],
        show_text_overlays=False,
    )

    assert "drawtext=" not in value
    assert "textfile=" not in value
    assert "drawbox=x=30:y=61" in value
    assert "iw*t/60.000" in value


def test_mystery_islamic_theme_adds_context_badge_and_emphasis():
    clip = ClipCandidate(
        index=2,
        start=10,
        end=30,
        duration=20,
        score=95,
        title="Misteri Jin dan Hikmah Dalam Islam",
        reason="test",
        text="Ternyata tidak semua mitos boleh dipercaya menurut Islam.",
    )
    segments = [
        TranscriptSegment(10, 13, "Kisah ini bermula."),
        TranscriptSegment(15, 18, "Ternyata tidak semua mitos boleh dipercaya."),
        TranscriptSegment(22, 26, "Namun ada hikmah penting dalam Islam."),
    ]

    assert detect_visual_theme(clip) == "mystery"
    profile = visual_theme_profile(clip)
    assert profile["badge"] == "MISTERI / HIKMAH"
    times = emphasis_timestamps(clip, segments)
    assert times == [5, 12]

    value = enhanced_edit_filter(
        20,
        "clip.hook.txt",
        theme_profile=profile,
        emphasis_times=times,
        variation=1,
    )

    assert "scale=w='trunc((1140+78*max(0,1-t/0.72))/2)*2'" in value
    assert "MISTERI / HIKMAH" in value
    assert "CEK FAKTANYA" in value
    assert "between(t,5.000,5.420)" in value
    assert "#A855F7" in value


def test_islamic_story_radar_rewards_complete_mentor_transformation():
    text = (
        "Ketika saya berada di titik terendah, saya takut dan hampir putus asa. "
        "Guru saya memberi nasihat agar kembali berdoa kepada Allah. "
        "Ternyata pesan guru itu membuat saya sadar. "
        "Akhirnya saya mendapat hidayah dan hidup saya berubah."
    )

    profile = islamic_story_radar_profile(
        text,
        38,
        opening_text="Ketika saya berada di titik terendah.",
        closing_text="Akhirnya saya mendapat hidayah dan hidup saya berubah.",
    )

    assert profile["qualified"] is True
    assert profile["archetype"] == "mentor_message"
    assert profile["score_bonus"] == 10
    assert profile["controversy_alone_is_quality_signal"] is False


def test_islamic_story_radar_does_not_reward_generic_topic_or_controversy():
    generic = islamic_story_radar_profile(
        "Islam adalah topik penting untuk dibahas dalam kajian hari ini.",
        32,
    )
    controversy = islamic_story_radar_profile(
        "Perdebatan agama ini viral dan membuat banyak orang marah.",
        32,
    )

    assert generic["qualified"] is False
    assert generic["score_bonus"] == 0
    assert controversy["qualified"] is False
    assert controversy["score_bonus"] == 0


def test_islamic_story_radar_surfaces_in_score_reason_and_visual_badge():
    segments = [
        TranscriptSegment(0, 8, "Ketika saya berada di titik terendah, saya takut dan putus asa."),
        TranscriptSegment(8, 18, "Guru saya memberi nasihat agar kembali berdoa kepada Allah."),
        TranscriptSegment(18, 28, "Ternyata pesan guru itu membuat saya sadar."),
        TranscriptSegment(28, 38, "Akhirnya saya mendapat hidayah dan hidup saya berubah."),
    ]
    score, reasons = score_window(segments, 38)
    clip = ClipCandidate(
        index=1,
        start=0,
        end=38,
        duration=38,
        score=score,
        title="Pesan Guru yang Mengubah Hidup",
        reason="test",
        text=" ".join(item.text for item in segments),
    )

    assert any("Islamic Story Radar: mentor message" in reason for reason in reasons)
    assert visual_theme_profile(clip)["badge"] == "PESAN YANG MENGUBAH"
    assert visual_theme_profile(clip)["emphasis_label"] == "INGAT PESANNYA"


def test_islamic_context_is_detected_even_when_mystery_is_the_visual_theme():
    clip = ClipCandidate(
        index=1,
        start=0,
        end=30,
        duration=30,
        score=90,
        title="Misteri Jin dalam Islam",
        reason="test",
        text="Kajian ini mengajak muslim mengambil hikmah.",
    )

    assert detect_visual_theme(clip) == "mystery"
    assert clip_has_islamic_context(clip)


def test_non_islamic_motivation_does_not_request_islamic_music():
    clip = ClipCandidate(
        index=1,
        start=0,
        end=30,
        duration=30,
        score=90,
        title="Motivasi Bangkit Lagi",
        reason="test",
        text="Tetap semangat mengejar sukses.",
    )

    assert not clip_has_islamic_context(clip)

    clip.title = "Motivasi Islami untuk Bangkit Lagi"
    assert clip_has_islamic_context(clip)


def test_seram_podcast_terms_use_mystery_theme_and_horror_hashtag():
    clip = ClipCandidate(
        index=1,
        start=0,
        end=60,
        duration=60,
        score=82,
        title="Podcast Cerita Seram Pendakian",
        reason="test",
        text="Penampakan pocong membuat suasana mencekam, tetapi ini adalah pengalaman narasumber.",
    )

    assert detect_visual_theme(clip) == "mystery"
    assert "#Misteri" in clip_topic_hashtags(clip)
    assert "#HororIndonesia" in clip_topic_hashtags(clip)


def test_reaction_cues_follow_conversation_and_stay_sparse():
    clip = ClipCandidate(
        index=1,
        start=100,
        end=140,
        duration=40,
        score=95,
        title="Obrolan Lucu dan Penuh Hikmah",
        reason="test",
        text="Percakapan lucu lalu ada kejutan dan rasa syukur.",
    )
    segments = [
        TranscriptSegment(101, 103, "Pembukaan dulu."),
        TranscriptSegment(105, 108, "Hahaha ini lucu banget sampai ngakak."),
        TranscriptSegment(109, 112, "Ternyata serius juga."),
        TranscriptSegment(114, 117, "Wow ternyata mengejutkan."),
        TranscriptSegment(124, 127, "Alhamdulillah ada hikmahnya."),
        TranscriptSegment(133, 136, "Kenapa bisa begitu?"),
    ]

    cues = detect_reaction_cues(clip, segments)

    assert [cue.kind for cue in cues] == ["laugh", "shock", "pray", "think"]
    assert cues[0].side == "right"
    assert cues[1].side == "left"
    assert all(b.start - a.start >= 5.5 for a, b in zip(cues, cues[1:]))


def test_reaction_svg_overlay_is_added_to_filter():
    cue = ReactionCue("laugh", 5, 6.85, "right", "lucu")

    value = enhanced_edit_filter(20, "clip.hook.txt", reaction_cues=[cue])

    assert "laugh.svg" in value
    assert "movie=" in value
    assert "overlay=" in value
    assert "rotate=" in value
    assert "between(t,5.000,6.850)" in value


def test_important_words_get_notice_sticker_and_matching_sound():
    clip = ClipCandidate(1, 0, 30, 30, 95, "Kunci Utama", "test", "Intinya ini penting.")
    segments = [
        TranscriptSegment(5, 8, "Intinya ini adalah kunci yang penting."),
    ]

    reactions = detect_reaction_cues(clip, segments)
    sounds = contextual_sound_effect_cues(30, reactions, emphasis_times=[])
    value = enhanced_edit_filter(30, "clip.hook.txt", reaction_cues=reactions)

    assert [cue.kind for cue in reactions] == ["important"]
    assert [cue.kind for cue in sounds] == ["important"]
    assert "important.svg" in value
    assert "text='NOTICE'" in value
    assert "text='!'" in value


def test_contextual_sound_effects_follow_reactions_and_avoid_duplicate_emphasis():
    reactions = [
        ReactionCue("laugh", 5, 6.85, "right", "lucu"),
        ReactionCue("shock", 12, 13.85, "left", "wow"),
        ReactionCue("pray", 20, 21.85, "right", "alhamdulillah"),
    ]

    cues = contextual_sound_effect_cues(
        30,
        reactions,
        emphasis_times=[5.5, 8.5, 16.0],
    )

    assert [cue.kind for cue in cues] == ["laugh", "emphasis", "shock", "emphasis", "pray"]
    assert all(right.start - left.start >= 3 for left, right in zip(cues, cues[1:]))
    assert all(0 < cue.volume <= 0.18 for cue in cues)


def test_contextual_audio_filter_mixes_sfx_under_voice_with_limiter():
    cues = [
        SoundEffectCue("shock", 4.5, 0.34, 105, 0.18, "wow"),
        SoundEffectCue("pray", 11, 0.38, 840, 0.065, "alhamdulillah"),
    ]

    value = contextual_audio_mix_filter("highpass=f=70,aresample=48000", cues)

    assert "[0:a:0]highpass=f=70" in value
    assert "sine=frequency=105" in value
    assert "adelay=delays=4500:all=1" in value
    assert "aecho=" in value
    assert "amix=inputs=3" in value
    assert "alimiter=limit=0.95" in value
    assert value.endswith("[audio_out]")


def test_local_cc0_sound_effect_catalog_is_hash_verified_and_kind_matched(tmp_path):
    asset = tmp_path / "laugh.ogg"
    asset.write_bytes(b"OggS-local-laugh")
    digest = hashlib.sha256(asset.read_bytes()).hexdigest()
    (tmp_path / "catalog.json").write_text(
        json.dumps(
            {
                "runtime_downloads": False,
                "effects": [
                    {
                        "file": "laugh.ogg",
                        "title": "Local Laugh",
                        "artist": "CC0 Artist",
                        "kind": "sound_effect",
                        "kinds": ["laugh"],
                        "trim_start": 0.2,
                        "max_duration": 0.8,
                        "mix_gain": 0.1,
                        "license": "CC0-1.0",
                        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                        "attribution_required": False,
                        "source_url": "https://opengameart.org/content/test-laugh",
                        "sha256": digest,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    tracks = load_sound_effect_catalog(tmp_path)
    cues = [SoundEffectCue("laugh", 5, 0.85, 920, 0.1, "hahaha")]

    assert len(tracks) == 1
    assert tracks[0].kinds == ("laugh",)
    assert select_local_sound_effect_tracks(cues, tmp_path) == tracks

    asset.write_bytes(b"tampered")
    assert load_sound_effect_catalog(tmp_path) == []


def test_contextual_audio_filter_prefers_local_effect_asset_over_sine(tmp_path):
    track = SoundEffectTrack(
        path=tmp_path / "laugh.ogg",
        title="Local Laugh",
        artist="CC0 Artist",
        kinds=("laugh",),
        license="CC0-1.0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        source_url="https://opengameart.org/content/test-laugh",
        sha256="a" * 64,
        trim_start=0.693,
        max_duration=0.85,
        mix_gain=0.1,
    )
    cue = SoundEffectCue("laugh", 5, 0.85, 920, 0.1, "hahaha")

    value = contextual_audio_mix_filter(
        "highpass=f=70,aresample=48000",
        [cue],
        local_sound_effect_tracks=[track],
        sound_effect_input_indices={0: 1},
    )

    assert "[1:a:0]atrim=start=0.693:end=1.543" in value
    assert "adelay=delays=5000:all=1" in value
    assert "sine=frequency=920" not in value


def test_islamic_background_music_is_original_ducked_and_mixed_under_voice():
    value = contextual_audio_mix_filter(
        "highpass=f=70,aresample=48000",
        [],
        background_music=True,
        duration=30,
        music_ducking=True,
    )

    assert "asplit=2[voice][voice_sidechain]" in value
    assert "sine=frequency=220.00" in value
    assert "music_motif_4" in value
    assert "sidechaincompress=threshold=0.025" in value
    assert "[voice][music_bed]amix=inputs=2" in value
    assert "alimiter=limit=0.95" in value
    assert value.endswith("[audio_out]")


def test_music_arc_drops_bed_briefly_at_grounded_surprise():
    value = contextual_audio_mix_filter(
        "highpass=f=70,aresample=48000",
        [],
        background_music=True,
        duration=30,
        music_ducking=True,
        music_drop_at=12.5,
    )

    assert (
        "[music_bed_raw]volume='if(between(t,12.320,12.920),0.180,1)'"
        ":eval=frame[music_bed_shaped]" in value
    )
    assert "[music_bed_shaped][voice_sidechain]sidechaincompress=" in value


def test_creative_surprise_sound_cue_is_quiet_and_payoff_silence_stays_silent():
    cue = clipper_module.creative_surprise_sound_cue(
        {
            "source_grounded": True,
            "treatment": "reaction_snap",
            "start": 8.25,
        }
    )

    assert cue is not None
    assert cue.kind == "shock"
    assert cue.start == 8.25
    assert cue.volume <= 0.13
    assert (
        clipper_module.creative_surprise_sound_cue(
            {
                "source_grounded": True,
                "treatment": "payoff_silence",
                "start": 18.0,
            }
        )
        is None
    )


def test_external_local_music_uses_80_20_gain_and_dialogue_ducking():
    value = contextual_audio_mix_filter(
        "highpass=f=70,aresample=48000",
        [],
        external_background_music=True,
        duration=30,
        music_ducking=True,
        dialogue_gain=0.8,
        music_gain=0.2,
    )

    assert "[0:a:0]highpass=f=70" in value
    assert "volume=0.800,asplit=2[voice][voice_sidechain]" in value
    assert "[1:a:0]aformat=" in value
    assert "volume=0.200" in value
    assert "atrim=start=0:end=30.000" in value
    assert "sidechaincompress=threshold=0.025" in value
    assert "[voice][music_bed]amix=inputs=2" in value
    assert value.endswith("[audio_out]")


def test_background_music_catalog_selects_theme_and_rejects_unverified_tracks(tmp_path):
    for name in (
        "mystery.mp3",
        "uplifting.mp3",
        "credit-required.mp3",
        "unknown.mp3",
        "tampered.mp3",
    ):
        (tmp_path / name).write_bytes(b"audio")
    asset_sha256 = clipper_module.file_sha256(tmp_path / "mystery.mp3")
    (tmp_path / "catalog.json").write_text(
        json.dumps(
            {
                "runtime_downloads": False,
                "tracks": [
                    {
                        "file": "mystery.mp3",
                        "title": "Dark Investigation",
                        "artist": "Library Artist",
                        "kind": "music",
                        "instrumental": True,
                        "themes": ["mystery"],
                        "moods": ["dark", "suspense"],
                        "genres": ["cinematic"],
                        "license": "CC0-1.0",
                        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                        "attribution_required": False,
                        "source_url": "https://opengameart.org/content/dark-investigation",
                        "sha256": asset_sha256,
                    },
                    {
                        "file": "uplifting.mp3",
                        "title": "Bright Future",
                        "artist": "Library Artist",
                        "kind": "music",
                        "instrumental": True,
                        "themes": ["inspiring"],
                        "moods": ["uplifting"],
                        "genres": ["ambient"],
                        "license": "CC0-1.0",
                        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                        "attribution_required": False,
                        "source_url": "https://opengameart.org/content/bright-future",
                        "sha256": asset_sha256,
                    },
                    {
                        "file": "credit-required.mp3",
                        "title": "Creative Commons Track",
                        "artist": "CC Artist",
                        "kind": "music",
                        "instrumental": True,
                        "themes": ["mystery"],
                        "moods": ["dark"],
                        "license": "CC0-1.0",
                        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                        "attribution_required": True,
                        "source_url": "https://opengameart.org/content/credit-required",
                        "sha256": asset_sha256,
                    },
                    {
                        "file": "unknown.mp3",
                        "title": "Unknown Download",
                        "artist": "Unknown",
                        "kind": "music",
                        "instrumental": True,
                        "themes": ["mystery"],
                        "moods": ["dark"],
                        "license": "royalty free",
                        "license_url": "https://example.com/license",
                        "attribution_required": False,
                        "source_url": "https://example.com/music",
                        "sha256": asset_sha256,
                    },
                    {
                        "file": "tampered.mp3",
                        "title": "Tampered Track",
                        "artist": "Library Artist",
                        "kind": "music",
                        "instrumental": True,
                        "themes": ["mystery"],
                        "moods": ["dark"],
                        "license": "CC0-1.0",
                        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                        "attribution_required": False,
                        "source_url": "https://opengameart.org/content/tampered",
                        "sha256": "0" * 64,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    clip = ClipCandidate(
        index=1,
        start=0,
        end=45,
        duration=45,
        score=90,
        title="Misteri Jejak Gelap",
        reason="test",
        text="Penyelidikan menemukan petunjuk misterius dalam suasana menegangkan.",
    )

    catalog = load_background_music_catalog(tmp_path)
    selected, evidence = select_background_music_track(clip, tmp_path)

    assert [track.title for track in catalog] == ["Dark Investigation", "Bright Future"]
    assert selected is not None
    assert selected.title == "Dark Investigation"
    assert selected.attribution_required is False
    assert evidence["theme"] == "mystery"
    assert evidence["score"] >= 12


def load_background_music_sync_module():
    script_path = Path(__file__).resolve().parents[2] / "scripts" / "sync-background-music-library.py"
    spec = importlib.util.spec_from_file_location("background_music_sync_script", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_background_music_sync_uses_valid_cache_without_network(monkeypatch, tmp_path):
    module = load_background_music_sync_module()
    audio = tmp_path / "safe.ogg"
    audio.write_bytes(b"OggS" + b"verified local music")
    digest = clipper_module.file_sha256(audio)
    (tmp_path / "catalog.json").write_text(
        json.dumps(
            {
                "version": 2,
                "runtime_downloads": False,
                "tracks": [
                    {
                        "file": "safe.ogg",
                        "title": "Safe",
                        "artist": "Artist",
                        "kind": "music",
                        "instrumental": True,
                        "themes": ["knowledge"],
                        "moods": ["calm"],
                        "license": "CC0-1.0",
                        "license_url": module.CC0_LICENSE_URL,
                        "attribution_required": False,
                        "source_url": "https://opengameart.org/content/safe",
                        "download_url": "https://opengameart.org/sites/default/files/safe.ogg",
                        "sha256": digest,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        module,
        "download_entry",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("network called")),
    )

    assert module.sync_library(tmp_path) == (1, 0)


def test_background_music_sync_downloads_to_cache_and_verifies_hash(monkeypatch, tmp_path):
    module = load_background_music_sync_module()
    payload = b"OggS" + b"new verified music"
    digest = hashlib.sha256(payload).hexdigest()
    (tmp_path / "catalog.json").write_text(
        json.dumps(
            {
                "version": 2,
                "runtime_downloads": False,
                "tracks": [
                    {
                        "file": "new.ogg",
                        "title": "New",
                        "artist": "Artist",
                        "kind": "music",
                        "instrumental": True,
                        "themes": ["knowledge"],
                        "moods": ["calm"],
                        "license": "CC0-1.0",
                        "license_url": module.CC0_LICENSE_URL,
                        "attribution_required": False,
                        "source_url": "https://opengameart.org/content/new",
                        "download_url": "https://opengameart.org/sites/default/files/new.ogg",
                        "sha256": digest,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    class FakeResponse:
        headers = {"Content-Length": str(len(payload))}

        def __init__(self):
            self.offset = 0

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def geturl(self):
            return "https://opengameart.org/sites/default/files/new.ogg"

        def read(self, _size):
            if self.offset:
                return b""
            self.offset = len(payload)
            return payload

    class FakeOpener:
        def open(self, _request, timeout):
            assert timeout == 90
            return FakeResponse()

    monkeypatch.setattr(module.urllib.request, "build_opener", lambda *_args: FakeOpener())

    assert module.sync_library(tmp_path) == (1, 1)
    assert (tmp_path / "new.ogg").read_bytes() == payload


def test_bundled_cc0_background_music_is_verified_and_covers_all_themes():
    root = Path(__file__).resolve().parents[1] / "assets" / "background_music"
    tracks = load_background_music_catalog(root)
    module = load_background_music_sync_module()

    assert module.sync_library(root, verify_only=True) == (3, 0)
    assert {track.title for track in tracks} == {"Calm Theme", "Happy Moments", "Suspense"}
    assert set().union(*(set(track.themes) for track in tracks)) == {
        "mystery",
        "islamic",
        "warning",
        "inspiring",
        "knowledge",
    }
    assert all(track.license == "CC0-1.0" for track in tracks)
    assert all(track.attribution_required is False for track in tracks)


def test_social_caption_has_safe_relevant_fallback_without_ai():
    clip = ClipCandidate(
        index=1,
        start=0,
        end=60,
        duration=60,
        score=90,
        title="Mitos Jin yang Sering Dipercaya",
        reason="test",
        text="Kisah misteri jin dalam Islam ini perlu dilihat konteksnya.",
    )

    caption = fallback_social_caption(clip, ["Dakwah"])

    assert "Bedakan dalil, penafsiran, dan cerita" in caption
    assert "Coba telaah:" in caption
    assert "dalil, penafsiran, dan cerita" in caption
    assert "RINGKASAN" not in caption
    assert "POIN PENTING" not in caption
    assert "UNTUK DIDISKUSIKAN" not in caption
    assert "DUKUNG CHANNEL INI" not in caption
    assert not any(
        icon in caption
        for icon in ("📌", "🔎", "💬", "🔥", "✅", "👍", "↗️", "🔔")
    )
    assert "📱 CHANNEL" not in caption
    assert "⚠️ CATATAN KONTEN" not in caption
    assert "#Dakwah" in caption
    assert "#Misteri" in caption
    assert "#MitosAtauFakta" in caption
    summary = caption.split("\n\nCoba telaah:", 1)[0]
    assert summary.count("\n\n") == 1


def test_public_copy_typo_gate_is_conservative():
    assert has_suspicious_public_copy("Pesantren tidak lakhsparan diri sendiri.")
    assert not has_suspicious_public_copy(
        "Transkrip dan instruksi pesantren diperiksa dalam perspektif pendidikan."
    )


def test_confirmed_asr_typo_is_repaired_before_public_copy():
    assert clean_transcript_text(
        "Bagaimana kita mencerasikan pendidikan keluarga dan masyarakat?"
    ) == "Bagaimana kita menyelaraskan pendidikan keluarga dan masyarakat?"
    assert clean_transcript_text(
        "Jangan kesanah ke mari, pentingnya dapat di mengertos Bahasa Sunda."
    ) == "Jangan ke sana ke mari, pentingnya dapat memahami Bahasa Sunda."
    assert clean_transcript_text(
        "Jamaat Tablek menyampaikan dakwah."
    ) == "Jamaah Tablig menyampaikan dakwah."
    assert clean_transcript_text(
        "Karena itu jangan siasihakan harta."
    ) == "Karena itu jangan sia-siakan harta."
    assert clean_transcript_text(
        "Kita diajarkan untuk tidak siasiakan harta."
    ) == "Kita diajarkan untuk tidak menyia-nyiakan harta."


def test_social_description_removes_icons_from_ai_summary():
    clip = ClipCandidate(
        index=1,
        start=0,
        end=60,
        duration=60,
        score=90,
        title="Hikmah Menjaga Hati",
        reason="test",
        text="Menjaga hati membutuhkan ilmu dan kebiasaan yang baik.",
    )

    caption = format_social_description(
        clip,
        "💡 Pelajaran penting → menjaga hati dengan baik. 🤲",
        ["Hikmah"],
        long_form=False,
    )

    assert "Pelajaran penting menjaga hati dengan baik." in caption
    assert not any(icon in caption for icon in ("💡", "→", "🤲"))


def test_landscape_compilation_caption_is_not_tagged_as_short():
    clip = ClipCandidate(
        index=1,
        start=0,
        end=300,
        duration=300,
        score=90,
        title="Lima Pelajaran Penting",
        reason="test",
        text="Rangkuman pembahasan yang memiliki konteks lengkap.",
    )

    caption = fallback_social_caption(clip, ["Hikmah"], long_form=True)

    assert "#Hikmah" in caption
    assert "#Shorts" not in caption
    assert caption.count("\n- ") == 3
    assert "Yang dibahas dalam video ini:" in caption


def test_source_channel_promos_are_boundaries_not_clip_content():
    segments = [
        TranscriptSegment(0, 20, "Ini penjelasan penting yang punya konteks lengkap."),
        TranscriptSegment(20, 40, "Ternyata jawabannya memberi pelajaran yang jelas."),
        TranscriptSegment(40, 44, "Terima kasih kepada LDTV dan jangan lupa subscribe."),
        TranscriptSegment(44, 65, "Sekarang masuk ke pembahasan berbeda yang bermanfaat."),
        TranscriptSegment(65, 86, "Intinya kita perlu memeriksa fakta sebelum percaya."),
    ]

    candidates = build_candidate_pool(segments, min_duration=18, max_duration=50)

    assert candidates
    assert is_source_branding_segment(segments[2])
    assert not is_source_branding_segment("Ikuti langkah berikut agar hasilnya benar.")
    assert all("LDTV" not in candidate.text for candidate in candidates)
    assert all(candidate.end <= 40 or candidate.start >= 44 for candidate in candidates)


def test_candidate_guard_frames_never_push_a_short_past_one_minute():
    segments = [
        TranscriptSegment(0, 30, "Tahukah kamu kenapa poin pertama ini penting?"),
        TranscriptSegment(30, 60, "Jawabannya memberi payoff yang jelas dan bermanfaat."),
    ]

    candidates = build_candidate_pool(segments, min_duration=15, max_duration=60)

    assert candidates
    assert all(candidate.duration <= 60 for candidate in candidates)


def test_candidate_guard_frames_never_push_an_extended_short_past_three_minutes():
    segments = [
        TranscriptSegment(0, 60, "Mengapa masalah ini penting? Pertama kita perlu melihat konteks dan bukti yang tersedia sebelum mengambil kesimpulan."),
        TranscriptSegment(60, 120, "Kemudian fakta berikutnya menjelaskan akibat dan pilihan yang bisa diperiksa agar pembahasan terus berkembang."),
        TranscriptSegment(120, 180, "Jadi intinya keputusan yang bermanfaat harus mengikuti sumber, konteks, dan jawaban yang sudah terverifikasi."),
    ]

    candidates = build_candidate_pool(segments, min_duration=60, max_duration=180)

    assert candidates
    assert all(candidate.duration <= 180 for candidate in candidates)


def test_source_channel_promos_are_removed_from_export_subtitles():
    segments = [
        TranscriptSegment(0, 5, "Poin utama yang bermanfaat."),
        TranscriptSegment(5, 8, "Silakan follow channel kami."),
        TranscriptSegment(8, 14, "Penjelasan dilanjutkan."),
    ]
    clip = ClipCandidate(1, 0, 14, 14, 90, "Poin Utama", "test", "test")

    clean = segments_for_clip(segments, clip)

    assert [segment.text for segment in clean] == [
        "Poin utama yang bermanfaat.",
        "Penjelasan dilanjutkan.",
    ]


def test_final_export_context_catches_short_neighbor_bleed_after_safe_candidate():
    transcript = [
        TranscriptSegment(10, 20, "Menurut ulama, hukum ini perlu dijelaskan dengan syarat yang lengkap."),
        TranscriptSegment(20, 20.5, "dan"),
    ]
    clip = ClipCandidate(
        1,
        9.7,
        20.25,
        10.55,
        90,
        "Hukum Dengan Syarat Lengkap",
        "test",
        transcript[0].text,
        religious_context_safe=True,
    )

    safe = refresh_candidate_export_context(clip, transcript)

    assert [item.text for item in segments_for_clip(transcript, clip)] == [
        transcript[0].text,
        transcript[1].text,
    ]
    assert safe is False
    assert clip.religious_context_safe is False


def test_hook_banner_text_is_short_uppercase_and_wrapped():
    clip = ClipCandidate(
        index=1,
        start=0,
        end=60,
        duration=60,
        score=90,
        title="Inilah alasan penting kenapa keputusan pertama harus benar",
        reason="test",
        text="test",
    )

    value = hook_banner_text(clip)

    assert value == value.upper()
    assert len(value.splitlines()) <= 2
    assert all(len(line) <= 24 for line in value.splitlines())


def test_intisari_prefers_explicit_key_message_from_spoken_transcript():
    clip = ClipCandidate(1, 0, 20, 20, 90, "Judul", "test", "test")
    segments = [
        TranscriptSegment(0, 5, "Ada banyak cerita yang dibahas."),
        TranscriptSegment(5, 12, "Intinya kita harus memeriksa informasi sebelum percaya."),
        TranscriptSegment(12, 20, "Terima kasih semuanya."),
    ]

    value = payoff_banner_text(clip, segments)

    assert "MEMERIKSA\nINFORMASI" in value
    assert "TERIMA KASIH" not in value


def test_intisari_skips_trailing_acknowledgement_for_source_grounded_line():
    clip = ClipCandidate(
        1,
        0,
        35,
        35,
        90,
        "Buah untuk lokasi syuting",
        "test",
        "Makanan yang tersedia dibahas sebelum memilih anggur untuk syuting.",
    )
    segments = [
        TranscriptSegment(0, 8, "Makanan yang ada hari ini cuma yang tersedia."),
        TranscriptSegment(8, 17, "Buahnya ada, tapi belum ada anggur."),
        TranscriptSegment(17, 28, "Masa minta anggur di lokasi syuting tidak cocok, kan?"),
        TranscriptSegment(28, 34, "Oke."),
    ]

    value = payoff_banner_text(clip, segments)

    assert "MINTA ANGGUR" in value
    assert value != "OKE"
    assert clipper_module._content_words(value).intersection(
        clipper_module._content_words(clip.text)
    )


def test_intisari_card_is_rendered_even_without_an_ending_boost():
    value = enhanced_edit_filter(
        30,
        "clip.hook.txt",
        payoff_text_filename="clip.payoff.txt",
        codex_plan=CodexEditPlan(),
    )

    assert "text='INTISARI'" in value
    assert "textfile='clip.payoff.txt'" in value


def test_quran_outro_selects_parent_verse_for_mother_topic():
    quote = select_quran_outro_quote(
        "Berbakti kepada ibu dan ayah adalah tanggung jawab anak.",
        seed="clip-ibu",
    )

    assert quote.source == "QS. Al-Isra' [17]: 23"
    assert quote.source_url.startswith("https://quran.kemenag.go.id/")


def test_quran_outro_follows_topic_instead_of_default_parent_verse():
    sabar = select_quran_outro_quote(
        "Kajian: memohon pertolongan dengan sabar dan salat.", seed="cron-islam-1")
    assert sabar.source == "QS. Al-Baqarah [2]: 45"

    adil = select_quran_outro_quote(
        "Nasihat: berlaku adil dan berbuat kebajikan.", seed="cron-islam-2")
    assert adil.source == "QS. An-Nahl [16]: 90"

    ukhuwah = select_quran_outro_quote(
        "Orang beriman itu bersaudara, damaikan perselisihan.", seed="cron-islam-3")
    assert ukhuwah.source == "QS. Al-Hujurat [49]: 10"


def test_quran_outro_generic_clip_never_lands_on_unrelated_specific_verse():
    generic = select_quran_outro_quote("Kumpulan kisah sehari-hari di lingkungan rumah", seed="clip-7")
    assert generic.source != "QS. Al-Isra' [17]: 23"
    assert generic in [row for row in QURAN_OUTRO_QUOTES if row.fallback]
    assert all(":" in row.source and "[" in row.source for row in QURAN_OUTRO_QUOTES)
    assert all(row.source_url.startswith("https://quran.kemenag.go.id/") for row in QURAN_OUTRO_QUOTES)


def test_quran_outro_selection_is_stable_and_always_has_reference():
    first = select_quran_outro_quote("Nasihat umum untuk kehidupan", seed="clip-7")
    second = select_quran_outro_quote("Nasihat umum untuk kehidupan", seed="clip-7")

    assert first == second
    assert all(quote.text and quote.source and quote.source_url for quote in QURAN_OUTRO_QUOTES)


def test_quran_outro_filter_appends_after_source_and_supports_landscape():
    vertical = quran_outro_overlay_filter(
        30.0,
        2.8,
        "quote.txt",
        "source.txt",
    )
    landscape = quran_outro_overlay_filter(
        120.0,
        2.8,
        "quote.txt",
        "source.txt",
        "landscape_compilation",
    )

    assert "tpad=stop_mode=clone:stop_duration=2.800" in vertical
    assert "between(t,30.000,32.800)" in vertical
    assert "textfile='quote.txt'" in vertical
    assert "textfile='source.txt'" in vertical
    assert "between(t,120.000,122.800)" in landscape
    assert "fontsize=54" in landscape
