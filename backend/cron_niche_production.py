"""Production admission for a scheduled niche experiment."""
from __future__ import annotations

import re
from pathlib import Path

import channel_safety
import source_rights
from source_download import source_id


# These themes can be expressed as independent fiction without claiming to
# explain a real event, quote a speaker, or recreate an existing work.
FICTION_TOPICS = {
    "self_growth_reflection": "Seseorang membandingkan dirinya dengan teman, lalu mencoba satu kebiasaan realistis.",
    "life_comeback": "Seseorang mengatasi rencana kerja yang gagal lewat satu tindakan kecil yang masuk akal.",
    "podcast_kisah_hidup": "Dua sahabat berselisih karena pesan yang disalahpahami, lalu bicara langsung.",
    "family_conflict": "Satu keluarga salah paham tentang pembagian tugas dan mencoba kesepakatan baru.",
    "friendship_twist": "Seseorang salah membaca niat temannya menolak bantuan, lalu mengetahui alasannya lewat percakapan.",
    "moral_animation_story": "Seorang pedagang menemukan barang pelanggan yang tertinggal dan memilih mengembalikannya.",
    "islamic_animation_kids": "Cerita ramah anak tentang seorang penjaga perpustakaan yang menepati janji dan mengajak anak merawat buku.",
    "islamic_animation_general": "Kisah keseharian tentang memegang amanah ketika mencatat pesanan yang salah.",
    "humor_inspiration": "Dua tetangga membawa barang yang salah ke acara bersama dan menemukan cara memperbaikinya.",
    "humor_interlude": "Seorang relawan menukar dua kotak perlengkapan dan menyelesaikan kekeliruan bersama temannya.",
}
CC_BY_URL = re.compile(r"https://creativecommons\.org/licenses/by/(?:2\.0|2\.5|3\.0|4\.0)/")
HOLD = "Izin edit, publikasi komersial audio dan visual, atau pengambilan rekaman ini belum terverifikasi."


def source_plan(source: dict) -> tuple[str, dict, Path | None] | None:
    """The public license field is a discovery signal. The ledger grants admission."""
    url = str(source.get("url") or source.get("webpage_url") or "")
    if (
        channel_safety.strike_guard_active()
        or source_rights.source_media_reuse_rejection_reason(source)
        or source_rights.is_reference_only_source_channel(source)
    ):
        return None
    entry = source_rights.youtube_source_rights_record(url)
    retrieval_reference = entry.get("youtube_download_evidence_reference") if entry else None
    if (
        not entry or entry.get("allow_derivatives") is not True
        or entry["channel_id"] != source.get("channel_id")
    ):
        return None
    local_path = None
    if re.fullmatch(r"[a-f0-9]{64}", str(entry.get("local_media_sha256") or "")):
        root = (source_rights.YOUTUBE_RIGHTS_RECORDS.parent / "niche_source_media").resolve()
        candidate = (root / f"{source_id(url)}.mp4").resolve()
        if candidate.parent == root and candidate.is_file():
            local_path = candidate
    if local_path is None and (not isinstance(retrieval_reference, str) or not retrieval_reference.strip()):
        return None
    if entry["basis"] == "verified_license":
        reported_license = str(source.get("license") or "").casefold()
        if (
            not CC_BY_URL.fullmatch(str(entry.get("license_url") or ""))
            or re.search(r"(?i)\b(?:non[ -]?commercial|no[ -]?derivatives|share[ -]?alike|by[ -](?:nc|nd|sa))\b", reported_license)
        ):
            return None
        return "cc_by", entry, local_path
    return entry["basis"], entry, local_path


def reuse_basis(source: dict) -> str:
    plan = source_plan(source)
    return plan[0] if plan else ""


def attribution(source: dict) -> str:
    plan = source_plan(source)
    if not plan or plan[0] != "cc_by":
        return ""
    video_id = source_id(str(source.get("url") or source.get("webpage_url") or ""))
    url = f"https://www.youtube.com/watch?v={video_id}"
    entry = plan[1]
    title = " ".join(str(entry.get("credit_title") or source.get("title") or "").split())[:180]
    creator = " ".join(str(entry.get("credit_creator") or source.get("uploader") or source.get("channel") or "").split())[:120]
    if not title or not creator:
        return ""
    return (
        f"Atribusi CC BY\nJudul: {title}\nKreator: {creator}\n"
        f"Sumber: {url}\nLisensi: {entry['license_url']}\n"
        "Perubahan: rekaman dipotong dan diberi narasi serta penjelasan visual orisinal RYUUNDY."
    )


def permission_draft(source: dict, topic: str) -> dict:
    video_id = source_id(str(source.get("url") or ""))
    channel_id = str(source.get("channel_id") or "")
    if (
        not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id)
        or not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", channel_id)
        or source_rights.source_media_reuse_rejection_reason(source)
        or source_rights.is_reference_only_source_channel(source)
    ):
        return {}
    url = f"https://www.youtube.com/watch?v={video_id}"
    return {
        "status": "draft",
        "source_url": url,
        "channel_id": channel_id,
        "channel_contact_page": f"https://www.youtube.com/channel/{channel_id}/about",
        "subject": f"Permohonan izin cuplikan untuk RYUUNDY ({video_id})",
        "body": (
            f"Halo, kami dari RYUUNDY. Kami ingin memakai cuplikan dari {url} "
            f"untuk Short YouTube tentang {topic[:160] or 'topik yang dibahas dalam video'}. "
            "Kami akan menyunting cuplikan dan menambahkan narasi analisis serta ilustrasi sendiri. "
            "Apakah Anda memegang atau berwenang memberi izin atas bagian video dan audionya, "
            "termasuk musik, materi tamu, dan unsur pihak ketiga? Mohon konfirmasi tertulis "
            "apakah RYUUNDY boleh mengedit, memublikasikan, dan memonetisasi cuplikan di YouTube. "
            "Jika tersedia, mohon sertakan file asli atau tautan unduhan yang Anda izinkan. "
            "Mohon cantumkan bagian yang diizinkan, atribusi, batas wilayah dan masa izin jika ada, "
            "serta materi yang perlu dihapus. Terima kasih."
        ),
    }
