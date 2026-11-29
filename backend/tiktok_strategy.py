from __future__ import annotations

import hashlib
import os
import re
from typing import Any

from islamic_text import repair_islamic_asr_text


TIKTOK_STRATEGY_VERSION = 3
VIRAL_MODE_VERSION = 1
# Threshold used only when observing public candidates. No clip is claimed to
# have reached it: structural patterns are experiments, not view predictions.
VIRAL_REFERENCE_MIN_VIEWS = 1_000_000

_SERIES: dict[str, dict[str, Any]] = {
    "tanya_jawab_islam": {
        "label": "Tanya Jawab Islam",
        "eyebrow": "TANYA JAWAB",
        "pillar": "tanya_jawab_agama",
        "cta": "Simpan video ini sebagai bahan belajar.",
        "hashtags": [
            "#TanyaJawabIslam",
            "#KajianIslam",
            "#BelajarIslam",
            "#Islam",
            "#MuslimIndonesia",
        ],
        "visuals": [
            "Buka dengan pertanyaan ringkas, lalu pertahankan close-up pembicara sampai inti jawaban.",
            "Gunakan kartu pertanyaan singkat dan reframe natural hanya pada kata kunci jawaban.",
            "Mulai dari potongan jawaban terkuat, kemudian beri konteks tanpa efek yang menutupi pembicara.",
        ],
    },
    "kesalahan_ibadah_sehari_hari": {
        "label": "Panduan Ibadah",
        "eyebrow": "PANDUAN IBADAH",
        "pillar": "koreksi_ibadah_berkonteks",
        "cta": "Simpan video ini sebagai pengingat untuk terus belajar.",
        "hashtags": [
            "#CekIbadah",
            "#FiqihHarian",
            "#KajianIslam",
            "#Islam",
            "#MuslimIndonesia",
        ],
        "visuals": [
            "Tampilkan satu istilah ibadah penting di awal; hindari ilustrasi yang tidak sesuai konteks.",
            "Pakai aksen peringatan yang tenang dan fokuskan frame pada penjelasan, bukan efek dramatis.",
            "Gunakan before/after hanya bila benar-benar dijelaskan sumber; selebihnya pertahankan wajah pembicara.",
        ],
    },
    "nasihat_sering_disalahpahami": {
        "label": "Nasihat & Hikmah",
        "eyebrow": "NASIHAT & HIKMAH",
        "pillar": "nasihat_dan_hikmah",
        "cta": "Pelajaran apa yang paling mengena bagi Anda?",
        "hashtags": [
            "#NasihatIslam",
            "#HikmahIslam",
            "#DakwahIslam",
            "#Islam",
            "#MuslimIndonesia",
        ],
        "visuals": [
            "Gunakan close-up natural dan jeda visual tenang agar inti nasihat mudah dicerna.",
            "Tampilkan frasa kunci dari ucapan sumber; B-roll hanya muncul bila benar-benar memperjelas makna.",
            "Awali dengan konflik pemahaman, lalu jaga visual sederhana sampai payoff nasihat selesai.",
        ],
    },
    "kajian_islam_ringkas": {
        "label": "Kajian Islam Ringkas",
        "eyebrow": "INTI KAJIAN",
        "pillar": "kajian_islam_umum",
        "cta": "Simpan video ini sebagai bahan belajar.",
        "hashtags": [
            "#KajianIslam",
            "#BelajarIslam",
            "#DakwahIslam",
            "#Islam",
            "#MuslimIndonesia",
        ],
        "visuals": [
            "Buka dengan inti pernyataan, lalu pertahankan fokus pada pembicara dan konteksnya.",
            "Tampilkan frasa kunci yang benar-benar diucapkan sumber tanpa menambah klaim baru.",
            "Gunakan visual sederhana yang mendukung inti kajian dan tidak mengalihkan perhatian.",
        ],
    },
}

_LEGACY_SERIES_IDS = {
    "jawaban_ustadz_30_detik": "tanya_jawab_islam",
}

_RELIGIOUS_TERMS = re.compile(r'\b(islam|muslim|allah|quran|alquran|hadis|hadits|ustadz|ustaz|fiqih|ibadah|wudhu|shalat|salat|doa|kajian|dakwah|sabar|ikhlas|tawakal|rezeki|hijrah)\b',re.I)
_STRONG_RELIGIOUS_TERMS = re.compile(r'\b(quran|alquran|hadis|hadits|ustadz|ustaz|fiqih|ibadah|wudhu|shalat|salat|kajian|dakwah)\b',re.I)
_TOPIC_MARKERS = (
    ('gaming',r'\b(roblox|minecraft|gameplay|inventory|mabar|obby|yuta|mio|game)\b'),
    ('komedi',r'\b(komedi|drummer|lelucon|ngakak|prank|meme|guyon|lucu)\b'),
    ('kuliner',r'\b(kuliner|warung|restoran|gurih|lezat|makanan|masakan)\b'),
    ('konteks_publik',r'\b(pemilu|pemerintah|kebijakan|berita|parlemen)\b'),
)
for _key,_label,_eyebrow,_tags in (
    ('gaming','Cerita Game','MOMEN GAME',['#GamingIndonesia','#CeritaGame']),
    ('komedi','Komedi & Reaksi','MOMEN LUCU',['#KomediIndonesia','#CeritaLucu']),
    ('kuliner','Cerita Kuliner','KULINER',['#KulinerIndonesia','#UlasanKuliner']),
    ('konteks_publik','Konteks Publik','CEK KONTEKS',['#KonteksPublik','#PembahasanIndonesia']),
    ('cerita_umum','Cerita & Penjelasan','POIN CERITA',['#CeritaIndonesia','#PenjelasanSingkat']),
):
    _SERIES[_key]=dict(label=_label,eyebrow=_eyebrow,pillar=_key,cta='Ikuti untuk klip dengan tema serupa.',hashtags=_tags,
        visuals=['Pertahankan subjek dan konteks asli; tekankan satu momen yang benar-benar ada.',
                 'Gunakan frasa sumber yang lengkap tanpa menambah klaim atau mengubah pertanyaan menjadi fakta.',
                 'Pertahankan pembuka, aksi atau penjelasan, dan payoff dari adegan yang sama.'])

_ERROR_MARKERS = (
    "batal", "haram", "dosa", "makruh",
)
_STRONG_ERROR_MARKERS = (
    "kesalahan", "salah", "keliru", "jangan lakukan", "tidak sah", "kurang tepat",
)
_MISUNDERSTANDING_MARKERS = (
    "nasihat", "hikmah", "sabar", "ikhlas", "tawakal", "rezeki", "ujian",
)
_STRONG_MISUNDERSTANDING_MARKERS = (
    "salah paham", "disalahpahami", "sering dianggap", "bukan berarti", "padahal",
)
_STRONG_QUESTION_PATTERN = re.compile(
    r"(?:^|[.!?]\s+)(?:apakah|bagaimana|kenapa|mengapa|bolehkah|benarkah|"
    r"apa\s+hukumnya|bagaimana\s+hukumnya)\b",
    flags=re.IGNORECASE,
)
_QUESTION_WITH_MARK_PATTERN = re.compile(
    r"\b(?:apa|apakah|bagaimana|kenapa|mengapa|bolehkah|benarkah|siapa|kapan|"
    r"di\s+mana|dimana)\b[^?]{0,180}\?",
    flags=re.IGNORECASE,
)


def _clean(value: str, limit: int = 160) -> str:
    return re.sub(r"\s+", " ", value or "").strip(" \t\r\n.,;:-")[:limit]


def _stable_variant(stable_key: str, series_id: str) -> int:
    digest = hashlib.sha256(f"{series_id}|{stable_key}".encode("utf-8")).digest()
    return digest[0] % 3


def _select_series(content: str, headline: str) -> tuple[str, str]:
    lowered = f" {content.casefold()} "
    if not _STRONG_RELIGIOUS_TERMS.search(content):
        for topic,pattern in _TOPIC_MARKERS:
            if re.search(pattern,content,re.I):
                return topic,'Tema dipilih dari isi sumber; tidak memakai label agama untuk sumber umum.'
    if not _RELIGIOUS_TERMS.search(content):
        return 'cerita_umum','Tidak ada bukti konteks agama; memakai kategori umum.'
    if any(marker in lowered for marker in _STRONG_MISUNDERSTANDING_MARKERS):
        return "nasihat_sering_disalahpahami", "Isi clip secara eksplisit meluruskan pemahaman nasihat."
    if any(marker in lowered for marker in _STRONG_ERROR_MARKERS):
        return "kesalahan_ibadah_sehari_hari", "Ada istilah koreksi atau praktik ibadah pada isi clip."
    if _STRONG_QUESTION_PATTERN.search(headline) or _QUESTION_WITH_MARK_PATTERN.search(headline):
        return "tanya_jawab_islam", "Judul atau hook clip berbentuk pertanyaan agama."
    if any(marker in lowered for marker in _ERROR_MARKERS):
        return "kesalahan_ibadah_sehari_hari", "Ada istilah hukum atau peringatan pada isi clip."
    if any(marker in lowered for marker in _MISUNDERSTANDING_MARKERS):
        return "nasihat_sering_disalahpahami", "Isi clip berupa nasihat atau pelurusan pemahaman."
    return "kajian_islam_ringkas", "Isi tidak memaksakan format tanya-jawab, koreksi, atau nasihat tertentu."


def viral_active(stable_key: str = "") -> bool:
    """Pick a bounded share of TikTok clips for the viral-structure treatment.

    ``off`` keeps the previous behaviour everywhere; ``always`` applies it to
    every clip; ``rotating`` (default) applies it to roughly one in N clips so
    the normal mode keeps running alongside it.
    """
    mode = os.environ.get("TIKTOK_VIRAL_MODE", "rotating").strip().casefold()
    if mode == "off":
        return False
    if mode == "always":
        return True
    try:
        every = max(2, min(12, int(os.environ.get("TIKTOK_VIRAL_EVERY_N", "3"))))
    except (TypeError, ValueError):
        every = 3
    digest = hashlib.sha256(f"{stable_key}:tiktok-viral".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % every == 0


def _viral_opening(source_hook: str, headline: str, variant: int) -> str:
    subject = _clean(headline or source_hook, 70)
    if variant == 0:
        return _clean(f"{source_hook} — cek sampai akhir.", 150)
    if variant == 1:
        return _clean(f"Apa yang paling sering terlewat dari {subject}?", 150)
    return _clean(f"Sebelum menjawab: {source_hook}", 150)


def build_tiktok_strategy(
    *,
    title: str = "",
    hook: str = "",
    text: str = "",
    stable_key: str = "",
    viral: bool = False,
) -> dict[str, Any]:
    """Create a stable, source-grounded TikTok package without inventing religious claims."""
    clean_title = _clean(title, 120)
    clean_hook = _clean(hook, 140)
    headline = _clean(". ".join(part for part in (title, hook) if part), 320)
    content = _clean(" ".join(part for part in (title, hook, text) if part), 4000)
    series_id, selection_reason = _select_series(content, headline)
    profile = _SERIES[series_id]
    variant = _stable_variant(stable_key or content, series_id)
    source_hook = clean_hook or clean_title or "Simak penjelasan lengkapnya"
    if variant == 0:
        opening_hook = source_hook
    elif variant == 1:
        opening_hook = f"Jangan berhenti di potongan awal: {source_hook}"
    else:
        opening_hook = f"Poin penting dari penjelasan ini: {source_hook}"
    opening_hook = _clean(opening_hook, 150)
    visual_recipe = profile["visuals"][variant]
    cta = profile["cta"]
    mode = "viral_structure" if viral else "normal"
    if viral:
        # Structural treatment only: a faster, grounded open loop and a
        # content-derived question. Nothing here claims a view count.
        opening_hook = _viral_opening(source_hook, headline, variant)
        visual_recipe = ("Kartu konteks 1,9 detik dari kata kunci sumber, lalu close-up pembicara; "
                         "reframe hanya saat poin baru, teks tidak menutupi wajah.")
        cta = f"Bagian dari {_clean(headline or source_hook, 60)} yang mana yang paling mengena?"
    experiment_id = hashlib.sha256(
        f"{series_id}|{stable_key}|{opening_hook}|{mode}".encode("utf-8")
    ).hexdigest()[:12]
    return {
        "version": TIKTOK_STRATEGY_VERSION,
        "series_id": series_id,
        "series_label": profile["label"],
        "series_eyebrow": profile["eyebrow"],
        "content_pillar": profile["pillar"],
        "selection_reason": selection_reason,
        "hook_variant": variant + 1,
        "mode": mode,
        "viral_mode_version": VIRAL_MODE_VERSION if viral else 0,
        "viral_reference_min_views": VIRAL_REFERENCE_MIN_VIEWS if viral else None,
        "views_guaranteed": False,
        "opening_hook": opening_hook,
        "hook_window_seconds": 2 if viral else 3,
        "visual_recipe": visual_recipe,
        "cta": cta,
        "hashtags": list(profile["hashtags"]),
        "experiment_id": experiment_id,
        "measure": [
            "views",
            "watched_full_percentage",
            "average_watch_time_seconds",
            "shares",
            "saves",
            "comments",
            "followers_gained",
        ],
        "guardrails": [
            "Tidak menambah dalil, hukum, atau klaim yang tidak diucapkan sumber.",
            "Variasi visual harus memperjelas isi dan tidak menutupi pembicara.",
            "Performa adalah eksperimen terukur, bukan jaminan FYP atau monetisasi.",
        ] + (["Pola viral hanyalah struktur eksperimen; tidak ada klaim views atau followers."] if viral else []),
    }


def tiktok_caption_from_strategy(base_caption: str, strategy: dict[str, Any]) -> str:
    religious = str(strategy.get('series_id') or '') in {'tanya_jawab_islam','kesalahan_ibadah_sehari_hari','nasihat_sering_disalahpahami','kajian_islam_ringkas','jawaban_ustadz_30_detik'}
    generic_tags = {
        "#shorts", "#fyp", "#fypシ", "#viral", "#trending", "#viralindonesia",
        "#trendingindonesia", "#kontenpilihan",
    }
    engagement_prefixes = (
        "untuk direnungkan", "hikmah mana", "bagikan", "share", "simpan", "save",
        "tulis pertanyaan", "tulis di komentar", "komen", "komentar", "follow", "ikuti",
        "seri:",
    )

    casual_fillers = re.compile(
        r"(?i)(?:[.!?]\s+|^)(?:wah|eh|anu|nih|dong|wkwk|udah|gak|nggak)\b.*$"
    )

    def formalize(text: str) -> str:
        text = re.sub(
            r"(?i)^(?:poin penting dari penjelasan ini|jangan berhenti di potongan awal)\s*:\s*",
            "",
            text,
        ).strip()
        if religious:
            text = casual_fillers.sub(".", text).strip()
            text = repair_islamic_asr_text(text)
        text = re.sub(r"@ryuundyofficial\b", "@ryuundy.studio", text, flags=re.IGNORECASE)
        text = re.sub(r"(?i)\borang islam\b", "orang Islam", text)
        text = re.sub(r"(?i)\bngena\b", "mengena", text)
        if re.fullmatch(
            r"kalau orang Islam seperti ini[,.]?\s*apa yang terjadi dengan mereka\?",
            text,
            flags=re.IGNORECASE,
        ):
            return "Apa yang terjadi ketika seorang Muslim berada dalam kondisi seperti ini?"
        return text

    def clean_public_copy(value: str) -> list[str]:
        original = value or ""
        without_tags = re.sub(r"#[\w\d_]+", " ", original, flags=re.UNICODE)
        paragraphs = re.split(r"\n\s*\n", without_tags)
        kept: list[str] = []
        for paragraph in paragraphs:
            text = formalize(
                re.sub(r"\s+", " ", paragraph).strip().strip("-–—|").strip()
            )
            if not text or text.casefold().startswith(engagement_prefixes):
                continue
            fingerprint = re.sub(r"\W+", "", text, flags=re.UNICODE).casefold()
            if fingerprint and fingerprint not in {
                re.sub(r"\W+", "", item, flags=re.UNICODE).casefold() for item in kept
            }:
                kept.append(text)
        return kept

    base_candidates = clean_public_copy(base_caption)
    opening_candidates = clean_public_copy(str(strategy.get("opening_hook") or ""))

    def lead_score(text: str) -> tuple[int, int]:
        score = 4 if text.endswith("?") else 0
        if 6 <= len(text.split()) <= 24:
            score += 2
        if re.search(r"(?i)\b(?:seperti ini|hal ini)\.$", text):
            score -= 3
        return score, -len(text)

    candidates = base_candidates or opening_candidates
    lead = max(candidates, key=lead_score) if candidates else "Simak penjelasan lengkapnya."
    lead = formalize(lead)

    series_id = str(strategy.get("series_id") or "")
    series_id = _LEGACY_SERIES_IDS.get(series_id, series_id)
    profile = _SERIES.get(series_id, {})
    context_by_series = {
        'gaming':'Cuplikan ini menampilkan adegan di dalam game.',
        'komedi':'Satu adegan komedi dengan konteks dan reaksi aslinya.',
        'kuliner':'Ulasan mengikuti makanan dan pengalaman yang ditampilkan sumber.',
        'konteks_publik':'Klaim, konteks, dan sumber perlu dibaca bersama.',
        'cerita_umum':'Simak konteks dan akhir penjelasannya.',
        "tanya_jawab_islam": (
            "Penjelasan lengkapnya penting agar pertanyaan dan jawaban tidak dipahami "
            "di luar konteks."
        ),
        "kesalahan_ibadah_sehari_hari": (
            "Pahami penjelasan lengkapnya agar praktik ibadah tidak dinilai hanya dari "
            "potongan video."
        ),
        "nasihat_sering_disalahpahami": (
            "Pahami penjelasan lengkapnya agar pesan yang disampaikan tidak terlepas dari konteks."
        ),
        "kajian_islam_ringkas": (
            "Pahami penjelasan lengkapnya agar inti kajian tidak terlepas dari konteks."
        ),
    }
    context = context_by_series.get(
        series_id,
        "Pahami penjelasan lengkapnya agar pesan tidak terlepas dari konteks.",
    )

    tags: list[str] = []
    hashtag_source = profile.get("hashtags") or strategy.get("hashtags", [])
    for raw in hashtag_source:
        tag = str(raw).strip()
        normalized = tag.casefold()
        if not tag or normalized in generic_tags or normalized in {item.casefold() for item in tags}:
            continue
        tags.append(tag)

    # Prefer the canonical series CTA so stale clip metadata cannot restore an
    # older multi-action CTA during a retry.
    cta = re.sub(
        r"\s+",
        " ",
        str(profile.get("cta") or strategy.get("cta") or ""),
    ).strip()
    parts = [lead, context, cta, " ".join(tags[:5])]
    return "\n\n".join(part for part in parts if part).strip()[:600].rstrip()
