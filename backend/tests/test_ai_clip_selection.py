import json

import clipper
from llm import AIConfig, LLMUnavailableError
from clipper import (
    ClipCandidate,
    TranscriptSegment,
    ai_rescore_candidates,
    build_long_form_story_sequence,
    candidate_is_high_information_extended_short,
    candidate_rank_score,
    channel_1k_pattern_profile,
    advertiser_suitability_profile,
    editorial_safety_profile,
    high_information_extended_short_profile,
    order_compilation_for_retention,
    select_candidates,
    select_and_repair_short_candidates,
    select_compilation_candidates,
    select_short_export_candidates,
    select_output_candidates,
    short_auto_expand_max_duration,
)


def make_candidate(index: int, start: float, score: int, text: str) -> ClipCandidate:
    return ClipCandidate(
        index=index,
        start=start,
        end=start + 60,
        duration=60,
        score=score,
        title=f"Candidate {index}",
        reason="heuristic",
        text=text,
        key_point_score=score,
        boundary_quality="kalimat_tuntas",
    )


def test_ai_ranked_candidate_beats_higher_heuristic_score(monkeypatch):
    generic = make_candidate(0, 0, 95, "Pembukaan biasa dan konteks umum.")
    fyp_point = make_candidate(
        0,
        90,
        62,
        "Ternyata cara ini salah. Masalahnya bukan di tools, tapi di keputusan pertama.",
    )

    def fake_chat_completion(config, messages):
        return json.dumps(
            {
                "clips": [
                    {
                        "id": 1,
                        "score": 92,
                        "title": "Kesalahan Pertama",
                        "reason": "Ada tension dan payoff yang jelas.",
                        "pov": "Penonton merasa sedang diingatkan sebelum rugi.",
                    }
                ]
            }
        )

    monkeypatch.setattr(clipper, "chat_completion", fake_chat_completion)

    rescored = ai_rescore_candidates(
        [generic, fyp_point],
        AIConfig(enabled=True, base_url="http://localhost:20128/v1", model="local-model"),
        target_count=1,
    )
    selected = select_candidates(rescored, 1)

    assert selected[0].title == "Kesalahan Pertama"
    assert selected[0].score == 84
    assert selected[0].fyp_label == "Layak"
    assert selected[0].pov == "Penonton merasa sedang diingatkan sebelum rugi."
    assert selected[0].reason.startswith("AI FYP:")
    assert generic.score < selected[0].score


def test_ai_rescore_keeps_heuristics_when_endpoint_is_missing():
    candidate = make_candidate(0, 0, 77, "Intinya ini contoh kandidat.")

    rescored = ai_rescore_candidates(
        [candidate],
        AIConfig(enabled=True, base_url="", model=""),
        target_count=1,
    )

    assert rescored == [candidate]
    assert candidate.score == 77


def test_ai_brief_requires_distinct_angles_and_specific_titles():
    assert "every clip must answer a different viewer question" in clipper.AI_SYSTEM_PROMPT
    assert "concrete subject or object" in clipper.AI_SYSTEM_PROMPT
    assert "uppercase emphasis phrase" in clipper.AI_SYSTEM_PROMPT
    assert "constructive lesson" in clipper.AI_SYSTEM_PROMPT
    assert "measured >=1K-view pattern only as a small tie-breaker" in clipper.AI_SYSTEM_PROMPT


def test_channel_1k_pattern_only_adds_a_bounded_tie_breaker():
    proven_pattern = ClipCandidate(
        index=0,
        start=0,
        end=36,
        duration=36,
        score=70,
        title="Kenapa Gaji 8 Juta Belum Cukup?",
        hook="Kok gaji segini belum cukup?",
        reason="heuristic",
        text="Kalau gaji delapan juta terlihat besar, tapi biaya sewanya mengubah hitungan.",
        key_point_score=70,
        boundary_quality="kalimat_tuntas",
    )
    generic = ClipCandidate(
        index=1,
        start=60,
        end=96,
        duration=36,
        score=70,
        title="Nasihat Penting Tentang Hal Ini",
        reason="heuristic",
        text="Ada nasihat penting yang bisa menjadi pelajaran untuk kita semua.",
        key_point_score=70,
        boundary_quality="kalimat_tuntas",
    )

    profile = channel_1k_pattern_profile(proven_pattern)

    assert profile == {
        "qualified": True,
        "bonus": 3.5,
        "duration_fit": True,
        "conversational": True,
        "contrast": True,
        "concrete": True,
    }
    assert channel_1k_pattern_profile(generic)["bonus"] == 0
    assert candidate_rank_score(proven_pattern) > candidate_rank_score(generic)


def test_editorial_safety_rejects_mockery_and_keeps_constructive_victim_context():
    mockery = editorial_safety_profile(
        "Dia itu goblok dan pantas dipermalukan. Rasain, biar kapok."
    )
    constructive = editorial_safety_profile(
        "Saya dihina waktu itu. Pelajarannya, kita jangan menghakimi dan harus saling menghormati."
    )

    assert mockery["safe_for_selection"] is False
    assert mockery["direct_ridicule_or_insult"] is True
    assert mockery["celebrates_harm"] is True
    assert constructive["safe_for_selection"] is True
    assert constructive["constructive_takeaway"] is True


def test_short_selection_blocks_negative_story_without_constructive_takeaway():
    unsafe = make_candidate(
        0,
        0,
        95,
        "Saya dihina dan diejek di depan orang banyak. Cerita selesai begitu saja.",
    )
    safe = make_candidate(
        0,
        90,
        85,
        "Saya dihina, tetapi pelajarannya kita jangan menghakimi dan saling menghormati.",
    )

    assert select_candidates([unsafe, safe], 2) == [safe]


def test_compilation_selection_uses_the_same_editorial_safety_gate():
    unsafe = make_candidate(
        0,
        0,
        95,
        "Mereka bodoh dan pantas dipermalukan supaya kapok.",
    )
    safe = make_candidate(
        0,
        90,
        85,
        "Pelajarannya, kita sebaiknya saling menghormati dan tidak menghakimi.",
    )

    assert select_compilation_candidates([unsafe, safe], target_duration=120) == [safe]


def test_ai_rescore_pool_covers_timeline_and_sends_story_metrics(monkeypatch):
    candidates = [
        make_candidate(index, index * 60, 100 - index, f"Poin penting bagian {index}.")
        for index in range(50)
    ]
    captured_items = []

    def fake_chat_completion(config, messages):
        nonlocal captured_items
        captured_items = json.loads(messages[-1]["content"].split("Candidates:\n", 1)[1])
        return '{"clips": []}'

    monkeypatch.setattr(clipper, "chat_completion", fake_chat_completion)

    ai_rescore_candidates(
        candidates,
        AIConfig(enabled=True, base_url="http://localhost:20128/v1", model="local-model"),
        target_count=10,
    )

    assert len(captured_items) == 40
    assert max(item["start"] for item in captured_items) >= 2700
    assert all(
        {"hook", "key_point_score", "loop_score", "boundary_quality"} <= item.keys()
        for item in captured_items
    )


def test_short_selection_deduplicates_the_same_main_point():
    first = make_candidate(
        0,
        0,
        95,
        "Masalah terbesar ada pada keputusan pertama dan solusinya memeriksa risiko.",
    )
    duplicate = make_candidate(
        0,
        90,
        94,
        "Masalah terbesar ada pada keputusan pertama, solusinya adalah memeriksa risiko.",
    )
    different = make_candidate(
        0,
        180,
        90,
        "Ternyata angka pertumbuhan menunjukkan peluang pasar yang baru.",
    )

    selected = select_candidates([first, duplicate, different], 2)

    assert different in selected
    assert sum(item is first or item is duplicate for item in selected) == 1


def test_short_selection_returns_fewer_outputs_instead_of_repeating_one_point():
    first = make_candidate(
        0,
        0,
        95,
        "Kesalahan pertama membuat biaya membesar karena risiko tidak diperiksa sejak awal.",
    )
    repeated = make_candidate(
        0,
        90,
        94,
        "Biaya membesar akibat kesalahan pertama saat risiko tidak diperiksa sejak awal.",
    )

    selected = select_candidates([first, repeated], 2)

    assert selected == [first]


def test_short_selection_treats_fyp_score_as_ranking_not_safety_gate():
    weak_point = make_candidate(0, 0, 99, "Hook kuat tetapi isi utamanya belum cukup jelas.")
    weak_point.key_point_score = 54
    hanging = make_candidate(0, 90, 98, "Poin kuat tetapi kalimatnya masih menggantung.")
    hanging.boundary_quality = "menggantung"
    low_fyp = make_candidate(0, 150, 77, "Poin lengkap tetapi daya tariknya masih lemah.")
    ready = make_candidate(0, 240, 80, "Poin utama dan penutupnya sudah lengkap.")

    selected = select_candidates([weak_point, hanging, low_fyp, ready], 4)

    assert selected == [low_fyp, ready]


def test_short_selection_rejects_timing_audited_candidate_with_drop_off_risk():
    keyword_bait = make_candidate(
        0,
        0,
        96,
        "Ternyata rahasia penting ini punya jawaban yang mengejutkan.",
    )
    keyword_bait.retention_score = 57
    paced_story = make_candidate(
        0,
        90,
        82,
        "Masalah, bukti, dan jawabannya tersusun tanpa jeda panjang.",
    )
    paced_story.retention_score = 74

    selected = select_candidates([keyword_bait, paced_story], 2)

    assert selected == [paced_story]


def test_manual_review_fallback_accepts_safe_quality_only_failure():
    candidate = make_candidate(
        0,
        0,
        90,
        "Pertanyaan, konteks, jawaban, dan penutup sudah aman untuk direview.",
    )
    candidate.retention_score = 42
    candidate.narrative_arc_score = 90
    candidate.narrative_arc_complete = True

    assert select_candidates([candidate], 1) == []
    assert select_candidates(
        [candidate],
        1,
        allow_manual_review_quality=True,
    ) == [candidate]

    selected, review_fallback = select_short_export_candidates(
        [candidate],
        1,
        allow_manual_review_quality=True,
    )

    assert selected == [candidate]
    assert review_fallback is True


def test_manual_review_fallback_never_renders_incomplete_narrative_arc():
    candidate = make_candidate(
        0,
        0,
        91,
        "Potongan ini punya hook dan jawaban, tetapi penutupnya belum tuntas.",
    )
    candidate.retention_score = 74
    candidate.narrative_arc_score = 62
    candidate.narrative_arc_complete = False

    # Neither the automatic gate nor the manual-review fallback may emit a
    # Short that the upload preflight would always reject.
    assert select_candidates([candidate], 1) == []
    assert select_candidates(
        [candidate],
        1,
        allow_manual_review_quality=True,
    ) == []
    selected, review_fallback = select_short_export_candidates(
        [candidate],
        1,
        allow_manual_review_quality=True,
    )
    assert selected == []
    assert review_fallback is False

    # The repair pool may inspect it, but the final gate still drops it when
    # the transcript cannot complete the missing beats.
    assert select_and_repair_short_candidates(
        [candidate],
        [TranscriptSegment(0, 60, candidate.text)],
        limit=1,
        min_duration=25,
        max_duration=45,
        allow_manual_review_quality=True,
    ) == []


def test_manual_review_fallback_still_rejects_structurally_unsafe_candidate():
    candidate = make_candidate(
        0,
        0,
        92,
        "Potongan ini belum memiliki cukup susunan cerita untuk direview.",
    )
    candidate.key_point_score = 54
    candidate.retention_score = 74
    candidate.narrative_arc_score = 100
    candidate.narrative_arc_complete = False

    assert select_candidates(
        [candidate],
        1,
        allow_manual_review_quality=True,
    ) == []


def test_short_selection_can_include_low_score_when_structural_gates_pass():
    candidate = make_candidate(0, 0, 58, "Poin lengkap yang masih perlu auto-repair.")

    assert select_candidates([candidate], 1) == [candidate]
    assert select_candidates([candidate], 1, minimum_score=1) == [candidate]


def test_short_duration_fallback_recovers_complete_answer_beyond_normal_window():
    transcript = [
        TranscriptSegment(0, 3, "Tahukah kamu mengapa langkah awal ini keliru?"),
        TranscriptSegment(
            3,
            15,
            "Dalam pemeriksaan sehari-hari, orang biasanya mengikuti urutan yang sudah lama dipakai.",
        ),
        TranscriptSegment(
            15,
            34,
            "Akan tetapi, urutan tersebut meninggalkan bagian yang belum dibaca dan penjelasan masih berlanjut",
        ),
        TranscriptSegment(
            34,
            50,
            "Uraian berikut menghubungkan setiap bagian secara bertahap sambil menunggu penutup",
        ),
        TranscriptSegment(
            50,
            62,
            "Jawabannya adalah memeriksa bukti satu per satu lalu membandingkan dampaknya sebelum memutuskan.",
        ),
        TranscriptSegment(
            62,
            72,
            "Jadi ingatlah, keputusan harus mengikuti bukti agar kesimpulannya benar-benar jelas.",
        ),
    ]
    normal_pool = clipper.build_candidate_pool(transcript, 25, 45)

    assert select_and_repair_short_candidates(
        normal_pool,
        transcript,
        limit=3,
        min_duration=25,
        max_duration=45,
    ) == []

    expanded_max = short_auto_expand_max_duration(45)
    expanded_pool = clipper.build_candidate_pool(transcript, 25, expanded_max)
    recovered = select_and_repair_short_candidates(
        expanded_pool,
        transcript,
        limit=3,
        min_duration=25,
        max_duration=expanded_max,
    )

    assert expanded_max == 105
    assert recovered
    assert recovered[0].duration > 45
    assert recovered[0].narrative_arc_complete is True
    assert recovered[0].text.endswith("benar-benar jelas.")


def test_short_repair_drops_candidate_that_cannot_reach_minimum_duration():
    transcript = [
        TranscriptSegment(
            0,
            24,
            "Tahukah kamu jawabannya? Masalah ini selesai dengan bukti yang jelas.",
        )
    ]
    candidate = make_candidate(
        0,
        0,
        88,
        transcript[0].text,
    )
    candidate.end = 24
    candidate.duration = 24

    assert select_and_repair_short_candidates(
        [candidate],
        transcript,
        limit=1,
        min_duration=25,
        max_duration=45,
    ) == []


def test_final_short_quality_gate_discards_result_below_fyp_80():
    below_target = make_candidate(0, 0, 77, "Poin lengkap tetapi belum cukup kuat.")
    ready = make_candidate(1, 90, 80, "Hook, isi, dan payoff sudah kuat.")

    assert select_candidates(
        [below_target, ready],
        2,
        minimum_score=clipper.SHORT_EXPORT_MIN_FYP_SCORE,
    ) == [ready]


def test_short_export_prefers_candidates_at_quality_target():
    review_only = make_candidate(
        0,
        0,
        79,
        "Poin aman dan lengkap tetapi prediksi FYP belum mencapai target.",
    )
    ready = make_candidate(
        1,
        90,
        87,
        "Hook kuat menjelaskan masalah berbeda lalu memberi jawaban tuntas.",
    )

    selected, review_fallback = select_short_export_candidates(
        [review_only, ready],
        2,
    )

    assert selected == [ready]
    assert review_fallback is False


def test_short_export_preserves_safe_below_target_candidates_for_review():
    candidates = [
        make_candidate(index, index * 90, 79 - index, f"Poin aman berbeda nomor {index} dengan jawaban tuntas.")
        for index in range(5)
    ]

    selected, review_fallback = select_short_export_candidates(candidates, 8)

    assert selected
    assert len(selected) <= clipper.SHORT_REVIEW_FALLBACK_LIMIT
    assert review_fallback is True


def test_complete_high_information_84_second_short_is_not_penalized_for_length():
    extended = make_candidate(
        0,
        0,
        86,
        "Kenapa biaya politik ini begitu besar dan siapa yang akhirnya menanggung risikonya? "
        "Pertama, ongkos pencalonan membuat kandidat mencari dukungan modal sebelum program dibahas. "
        "Kemudian, data pengeluaran dan sumber dana perlu diperiksa agar tuduhan tidak berdiri tanpa bukti. "
        "Kedua, janji kampanye harus dibandingkan dengan keputusan anggaran setelah kandidat terpilih. "
        "Namun hubungan itu belum otomatis membuktikan pelanggaran karena setiap klaim memerlukan dokumen, konteks, dan hak jawab. "
        "Karena itu publik bisa memeriksa laporan dana, rekam keputusan, serta pihak yang menerima manfaat. "
        "Akhirnya, keputusan yang adil adalah menilai bukti dan dampaknya, bukan hanya mengulang tuduhan yang paling keras.",
    )
    extended.end = 84
    extended.duration = 84
    extended.key_point_score = 82
    extended.retention_score = 78
    extended.narrative_arc_score = 92
    extended.narrative_arc_complete = True
    extended.boundary_quality = "payoff_tuntas"

    short = make_candidate(
        1,
        120,
        86,
        "Kenapa biaya ini besar? Karena ada risiko. Jadi periksa dampaknya.",
    )
    short.end = 158
    short.duration = 38
    short.key_point_score = 82
    short.retention_score = 78
    short.narrative_arc_score = 92
    short.narrative_arc_complete = True
    short.boundary_quality = "payoff_tuntas"

    assert candidate_is_high_information_extended_short(extended) is True
    assert high_information_extended_short_profile(extended)[
        "transcript_progression_ready"
    ] is True
    assert candidate_rank_score(extended) > candidate_rank_score(short)


def test_long_short_with_weak_progression_keeps_duration_penalty():
    candidate = make_candidate(0, 0, 90, "Konteks umum yang terus diulang tanpa payoff.")
    candidate.end = 84
    candidate.duration = 84
    candidate.key_point_score = 82
    candidate.retention_score = 62
    candidate.narrative_arc_score = 72
    candidate.narrative_arc_complete = False
    candidate.boundary_quality = "kalimat_tuntas"

    assert candidate_is_high_information_extended_short(candidate) is False


def test_long_short_repetition_fails_even_when_timing_scores_are_high():
    candidate = make_candidate(
        0,
        0,
        90,
        "Kenapa ini penting? Ini penting sekali. Karena ini penting, kita harus tahu ini penting. "
        "Kemudian hal penting itu tetap penting. Jadi ini penting dan akhirnya tetap penting.",
    )
    candidate.end = 84
    candidate.duration = 84
    candidate.key_point_score = 90
    candidate.retention_score = 90
    candidate.narrative_arc_score = 90
    candidate.narrative_arc_complete = True
    candidate.boundary_quality = "payoff_tuntas"

    profile = high_information_extended_short_profile(candidate)

    assert profile["timing_audit_ready"] is True
    assert profile["transcript_progression_ready"] is False
    assert candidate_is_high_information_extended_short(candidate) is False


def test_advertiser_suitability_routes_political_allegations_to_human_review():
    profile = advertiser_suitability_profile(
        "Presiden membantah tuduhan korupsi. Pertama kita periksa bukti dan hak jawabnya."
    )

    assert profile["risk_tier"] == "manual_review"
    assert profile["political_claim_or_allegation"] is True
    assert profile["high_risk_for_full_ads"] is False
    assert profile["manual_self_certification_review_required"] is True


def test_advertiser_suitability_rejects_direct_public_figure_insult():
    profile = advertiser_suitability_profile("Presiden itu goblok dan pantas dihina.")

    assert profile["risk_tier"] == "high_risk"
    assert profile["high_risk_for_full_ads"] is True
    assert profile["automatic_selection_allowed"] is False
    assert profile["publication_disposition"] == "reject_or_recut"


def test_ad_suitability_risk_is_kept_for_private_human_review():
    candidate = make_candidate(
        0,
        0,
        88,
        (
            "Istilah kontol disebut dalam pembahasan bahasa. Intinya, pahami konteks "
            "sebelum mengutip kata kasar itu kembali."
        ),
    )

    profile = advertiser_suitability_profile(candidate.text)

    assert profile["high_risk_for_full_ads"] is True
    assert profile["automatic_selection_allowed"] is True
    assert profile["publication_disposition"] == "private_human_review"
    assert select_candidates([candidate], 1) == [candidate]


def test_ai_rescore_accepts_common_alternate_candidate_key(monkeypatch):
    candidate = make_candidate(0, 0, 70, "Masalah dan jawabannya dijelaskan sampai tuntas.")
    config = AIConfig(
        enabled=True,
        base_url="http://127.0.0.1:11434/v1",
        model="llama-local",
    )
    monkeypatch.setattr(
        clipper,
        "chat_completion",
        lambda *args, **kwargs: '{"selected_clips":[{"id":0,"score":84,"title":"Jawaban yang Sering Terlewat"}]}',
    )

    rescored = ai_rescore_candidates([candidate], config, target_count=1)

    assert rescored[0].score > 70
    assert rescored[0].title == "Jawaban yang Sering Terlewat"


def test_ai_rescore_disables_offline_provider_for_rest_of_job(monkeypatch, capsys):
    candidate = make_candidate(0, 0, 77, "Intinya ini contoh kandidat.")
    config = AIConfig(
        enabled=True,
        base_url="http://127.0.0.1:11434/v1",
        model="missing-model",
    )
    monkeypatch.setattr(clipper, "_AI_UNAVAILABLE_NOTICE_PRINTED", False)
    monkeypatch.setattr(
        clipper,
        "chat_completion",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            LLMUnavailableError("offline")
        ),
    )

    rescored = ai_rescore_candidates([candidate], config, target_count=1)

    assert rescored == [candidate]
    assert config.enabled is False
    output = capsys.readouterr().out
    assert "fallback lokal" in output
    assert "AI agent failed" not in output


def test_compilation_selection_reaches_five_minutes_without_overlap():
    candidates = [
        make_candidate(0, start, 95 - index, f"Poin penting {index}")
        for index, start in enumerate((0, 70, 140, 210, 280, 350))
    ]

    selected = select_compilation_candidates(candidates, target_duration=300)

    assert sum(item.duration for item in selected) == 300
    assert len(selected) == 5
    assert selected == sorted(selected, key=lambda item: item.start)
    assert all(
        left.end <= right.start
        for left, right in zip(selected, selected[1:])
    )


def test_compilation_selection_pins_the_companion_short_range():
    candidates = [
        make_candidate(1, 0, 99, "Pembuka kuat"),
        make_candidate(2, 90, 15, "Nasihat utama yang dipakai Short"),
        make_candidate(3, 200, 98, "Konteks lanjutan"),
        make_candidate(4, 310, 97, "Payoff cerita"),
    ]

    selected = select_compilation_candidates(
        candidates,
        target_duration=120,
        max_parts=2,
        anchor_ranges=[(100, 140)],
    )

    assert len(selected) == 2
    assert any(item.start == 90 for item in selected)
    assert any(
        max(0, min(item.end, 140) - max(item.start, 100)) / 40 >= 0.5
        for item in selected
    )


def test_short_mode_does_not_build_a_compilation_selection():
    candidates = [
        make_candidate(0, start, 95 - index, f"Poin penting {index}")
        for index, start in enumerate((0, 70, 140, 210, 280, 350))
    ]

    shorts, compilation = select_output_candidates(
        candidates,
        clip_mode="short",
        short_limit=3,
        compilation_target=300,
    )

    assert len(shorts) == 3
    assert compilation == []


def test_highlight_mode_builds_only_the_compilation_selection():
    candidates = [
        make_candidate(0, start, 95 - index, f"Poin penting {index}")
        for index, start in enumerate((0, 70, 140, 210, 280, 350))
    ]

    selected, compilation = select_output_candidates(
        candidates,
        clip_mode="highlight_5m",
        short_limit=3,
        compilation_target=300,
    )

    assert selected is compilation
    assert sum(item.duration for item in compilation) == 300


def test_compilation_selection_supports_ten_minute_story_resume():
    candidates = [
        make_candidate(0, start, 95 - (index % 8), f"Bab cerita {index}")
        for index, start in enumerate(range(0, 1200, 70))
    ]

    selected = select_compilation_candidates(candidates, target_duration=600)

    assert sum(item.duration for item in selected) == 600
    assert len(selected) == 10
    assert selected == sorted(selected, key=lambda item: item.start)


def test_compilation_selection_covers_late_story_payoff():
    candidates = [
        make_candidate(0, start, 99 - index, f"Perkembangan awal {index}")
        for index, start in enumerate(range(0, 700, 70))
    ]
    candidates.extend(
        [
            make_candidate(0, 1400, 74, "Konflik berkembang menuju jawaban."),
            make_candidate(0, 1960, 72, "Kesimpulan dan payoff utama cerita."),
        ]
    )

    selected = select_compilation_candidates(candidates, target_duration=600)

    assert any(item.start >= 1900 for item in selected)


def test_compilation_export_order_moves_strongest_segment_to_opening():
    candidates = [
        make_candidate(1, 0, 72, "Konteks awal"),
        make_candidate(2, 120, 96, "Jawaban yang paling kuat"),
        make_candidate(3, 240, 80, "Kesimpulan"),
    ]

    ordered = order_compilation_for_retention(candidates)

    assert ordered[0] is candidates[1]
    assert [item.start for item in ordered[1:]] == [0, 240]
    assert [item.start for item in candidates] == [0, 120, 240]


def test_long_story_director_uses_short_teaser_then_restores_chronology():
    candidates = [
        make_candidate(1, 0, 78, "Konteks awal masalah"),
        make_candidate(2, 120, 96, "Jawaban paling kuat"),
        make_candidate(3, 240, 84, "Penjelasan dan contoh"),
        make_candidate(4, 360, 88, "Kesimpulan dan payoff"),
    ]
    transcript = [
        TranscriptSegment(start=start, end=start + 5, text=f"Kalimat {start}.")
        for start in range(0, 420, 5)
    ]

    sequence, roles, plan = build_long_form_story_sequence(candidates, transcript)

    assert sequence[0].start == 120
    assert [item.index for item in candidates] == [1, 2, 3, 4]
    assert 10 <= sequence[0].duration <= 22
    assert [item.start for item in sequence[1:]] == sorted(item.start for item in sequence[1:])
    assert sum(item.duration for item in sequence) == sum(item.duration for item in candidates)
    assert sequence[2].start == sequence[0].end
    assert "Kalimat 120" in sequence[0].text
    assert "Kalimat 135" not in sequence[0].text
    assert "Kalimat 135" in sequence[2].text
    assert "Kalimat 120" not in sequence[2].text
    assert roles == [
        "cold_open",
        "context",
        "development",
        "evidence_and_answer",
        "payoff_conclusion",
    ]
    assert plan["quality_gate_passed"] is True
    assert plan["filler_padding_added"] is False
    assert plan["duplicated_teaser_content"] is False


def test_long_story_director_never_makes_an_arbitrary_partial_teaser():
    candidates = [
        make_candidate(1, 0, 82, "Konteks lengkap"),
        make_candidate(2, 120, 96, "Jawaban terkuat"),
        make_candidate(3, 240, 88, "Kesimpulan lengkap"),
    ]
    transcript = [
        TranscriptSegment(start=start, end=start + 5, text=f"fragmen {start}")
        for start in range(0, 300, 5)
    ]

    sequence, _roles, plan = build_long_form_story_sequence(candidates, transcript)

    assert sequence[0].start == 120
    assert sequence[0].duration == candidates[1].duration
    assert len(sequence) == len(candidates)
    assert plan["cold_open_boundary"] == "complete_selected_beat"
