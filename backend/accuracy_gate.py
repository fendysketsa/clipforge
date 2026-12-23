"""Conservative validation of religious claims before publication.

Rules:
* A Qur'an quotation needs a complete, structurally valid reference.
* A hadith attribution is refused unless it names a source and number.
* Wording that cannot be verified offline is never presented as verified.
* Every religious quotation stays marked for human review before publishing.
"""
from __future__ import annotations

from datetime import datetime, timezone
import os
import re
from typing import Any, Iterable

from islamic_text import QURAN_OUTRO_QUOTES
from religious_review import RELIGIOUS_ATTRIBUTION_MARKERS, religious_ruling_terms

VERSION = 1

# Canonical number of ayahs for surahs 1..114. Used to reject impossible
# references such as QS 115:1 or QS 2:287 without needing network access.
QURAN_AYAH_COUNTS: tuple[int, ...] = (
    7, 286, 200, 176, 120, 165, 206, 75, 129, 109, 123, 111, 43, 52, 99, 128,
    111, 110, 98, 135, 112, 78, 118, 64, 77, 227, 93, 88, 69, 60, 34, 30, 73,
    54, 45, 83, 182, 88, 75, 85, 54, 53, 89, 59, 37, 35, 38, 29, 18, 45, 60,
    49, 62, 55, 78, 96, 29, 22, 24, 13, 14, 11, 11, 18, 12, 12, 30, 52, 52,
    44, 28, 28, 20, 56, 40, 31, 50, 40, 46, 42, 29, 19, 36, 25, 22, 17, 19,
    26, 30, 20, 15, 21, 11, 8, 9, 19, 5, 8, 8, 11, 11, 8, 3, 9, 5, 4, 7, 3,
    6, 3, 5, 4, 5, 6,
)

_QURAN_REFERENCE = re.compile(
    r"\bQS\.?\s*(?:[A-Za-zÀ-ÿ'’\- ]{2,40}?)?\s*[\[(]?\s*(\d{1,3})\s*[\])]?\s*[:.]\s*(\d{1,3})",
    re.IGNORECASE,
)
_QURAN_WORDS = re.compile(r"\bQS\.?\b|\bSurah\s+\d{1,3}\b|\bAl-?Qur'?an\b", re.IGNORECASE)
_HADITH_WORDS = re.compile(
    r"\bhadis\b|\bhadits\b|\bHR\.?\b|\bNabi\s+bersabda\b|\bRasulullah\s+bersabda\b",
    re.IGNORECASE,
)
_HADITH_REFERENCE = re.compile(
    r"\b(?:HR|H\.R\.?|hadis|hadits|riwayat)\b[^\n.]{0,70}?(?:no\.?|nomor|#)?\s*(\d{1,6})",
    re.IGNORECASE,
)
_QUOTED = re.compile(r"[“\"']([^”\"']{3,400})[”\"']")


class AccuracyGateError(RuntimeError):
    """A religious claim is not safe to publish."""


def strict_mode() -> bool:
    raw = os.environ.get("INSPIRATION_ISLAMIC_REVIEW_STRICT", "true").strip().casefold()
    return raw not in {"0", "false", "no", "off"}


def human_review_required_by_default() -> bool:
    raw = os.environ.get("INSPIRATION_REQUIRE_HUMAN_REVIEW", "true").strip().casefold()
    return raw not in {"0", "false", "no", "off"}


def _tokens(value: str) -> list[str]:
    return re.findall(r"[\w]+", str(value or "").casefold(), flags=re.UNICODE)


def _similarity(left: str, right: str) -> float:
    a, b = set(_tokens(left)), set(_tokens(right))
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def quran_reference_valid(surah: int, ayah: int) -> bool:
    return 1 <= surah <= len(QURAN_AYAH_COUNTS) and 1 <= ayah <= QURAN_AYAH_COUNTS[surah - 1]


def _catalogue_quote(surah: int, ayah: int) -> str:
    pattern = re.compile(rf"\[{surah}\][^\d]*\b{ayah}\b")
    for quote in QURAN_OUTRO_QUOTES:
        if pattern.search(quote.source):
            return quote.text
    return ""


def _quoted_near(text: str, start: int, end: int) -> str:
    window = text[max(0, start - 80):min(len(text), end + 260)]
    match = _QUOTED.search(window)
    return match.group(1).strip() if match else window.strip()


def _dedupe_claims(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str]] = set()
    rows = []
    for claim in claims:
        key = (claim.get("type", ""), re.sub(r"\s+", " ", claim.get("text", "")).casefold())
        if key in seen:
            continue
        seen.add(key)
        rows.append(claim)
    return rows


def extract_claims(text: str) -> list[dict[str, Any]]:
    """Find religious attributions and rulings in free script text."""
    claims: list[dict[str, Any]] = []
    for match in _QURAN_REFERENCE.finditer(text):
        surah, ayah = int(match.group(1)), int(match.group(2))
        claims.append({
            "type": "quran",
            "text": _quoted_near(text, match.start(), match.end()),
            "reference": match.group(0).strip(),
            "surah": surah,
            "ayah": ayah,
        })
    for match in _HADITH_REFERENCE.finditer(text):
        claims.append({
            "type": "hadith",
            "text": _quoted_near(text, match.start(), match.end()),
            "reference": match.group(0).strip(),
            "number": int(match.group(1)),
        })
    for sentence in re.split(r"(?<=[.!?\n])\s+", text):
        lower = sentence.casefold()
        has_quran_attribution = any(marker in lower for marker in ("allah berfirman", "dalam alquran", "dalam al-quran"))
        has_hadith_attribution = any(
            marker in lower for marker in ("nabi bersabda", "rasulullah bersabda", "dalam hadis", "dalam hadits")
        ) or bool(_HADITH_WORDS.search(sentence))
        if has_quran_attribution and not _QURAN_REFERENCE.search(sentence):
            claims.append({"type": "quran", "text": sentence.strip(), "reference": ""})
        if has_hadith_attribution and not _HADITH_REFERENCE.search(sentence):
            claims.append({"type": "hadith", "text": sentence.strip(), "reference": ""})
        if religious_ruling_terms(sentence):
            claims.append({"type": "ruling", "text": sentence.strip(), "reference": ""})
    return _dedupe_claims(claims)


def _assess_claim(claim: dict[str, Any], *, strict: bool) -> dict[str, Any]:
    kind = str(claim.get("type") or "").strip()
    text = re.sub(r"\s+", " ", str(claim.get("text") or "")).strip()
    reference = re.sub(r"\s+", " ", str(claim.get("reference") or "")).strip()
    row: dict[str, Any] = {
        "type": kind,
        "text": text,
        "reference": reference,
        "reference_valid": False,
        "verified": False,
        "blocked": False,
        "requires_human_review": False,
        "reason": "",
    }
    if kind == "hadith":
        row["requires_human_review"] = True
        if not reference:
            row.update(blocked=True, reason="Hadis tanpa sumber kitab/nomor tidak boleh ditayangkan.")
        else:
            row.update(reason="Rujukan hadis harus dicocokkan manusia ke kitab aslinya sebelum publikasi.")
        return row
    if kind == "quran":
        row["requires_human_review"] = True
        surah = claim.get("surah")
        ayah = claim.get("ayah")
        if not reference:
            row.update(blocked=True, reason="Kutipan Al-Qur'an tanpa rujukan surah dan ayat tidak boleh ditayangkan.")
            return row
        if not isinstance(surah, int) or not isinstance(ayah, int):
            match = _QURAN_REFERENCE.search(reference)
            surah = int(match.group(1)) if match else 0
            ayah = int(match.group(2)) if match else 0
        row["surah"], row["ayah"] = surah, ayah
        row["reference_valid"] = quran_reference_valid(surah, ayah)
        if not row["reference_valid"]:
            row.update(blocked=True, reason="Rujukan Al-Qur'an tidak valid (surah/ayat di luar batas).")
            return row
        catalogue = _catalogue_quote(surah, ayah)
        if catalogue and _similarity(text, catalogue) >= 0.75:
            row.update(verified=True, reason="Rujukan valid dan redaksi cocok dengan katalog yang ditinjau.")
        else:
            row["reason"] = "Rujukan valid secara struktur, tetapi redaksi kutipan belum terverifikasi otomatis."
            if strict:
                row["blocked"] = True
                row["reason"] += " Mode ketat menahan sampai manusia mencocokkan teks."
        return row
    row["requires_human_review"] = True
    row["reason"] = "Pernyataan hukum/akidah perlu ditinjau manusia."
    return row


def evaluate_claims(
    script_text: str,
    *,
    claims: Iterable[dict[str, Any]] | None = None,
    strict: bool | None = None,
    human_review_approved: bool = False,
) -> dict[str, Any]:
    strict_mode_active = strict_mode() if strict is None else bool(strict)
    extracted = extract_claims(script_text or "")
    supplied = []
    for claim in claims or []:
        if isinstance(claim, dict):
            supplied.append(dict(claim))
    assessed = [_assess_claim(claim, strict=strict_mode_active) for claim in _dedupe_claims(extracted + supplied)]
    blocked = [row for row in assessed if row["blocked"]]
    review = [row for row in assessed if row["requires_human_review"] and not row["blocked"]]
    verified = [row for row in assessed if row["verified"]]
    review_required = bool(review) and human_review_required_by_default()
    reasons = [row["reason"] for row in blocked if row["reason"]]
    if review and review_required and not human_review_approved:
        reasons.append(f"{len(review)} klaim keagamaan menunggu review manusia.")
    publishable = not blocked and (not review_required or human_review_approved)
    return {
        "version": VERSION,
        "strict": strict_mode_active,
        "claims": assessed,
        "blocked_claims": blocked,
        "review_claims": review,
        "verified_claims": verified,
        "blocked": bool(blocked),
        "review_required": review_required,
        "human_review_approved": bool(human_review_approved),
        "publishable": publishable,
        "reasons": list(dict.fromkeys(reasons)),
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def require_publishable(result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("publishable"):
        raise AccuracyGateError(" ".join(result.get("reasons") or ["Klaim keagamaan belum lolos gate."]))
    return result


def attribution_markers_in(text: str) -> list[str]:
    lowered = (text or "").casefold()
    return [marker for marker in RELIGIOUS_ATTRIBUTION_MARKERS if marker in lowered]
