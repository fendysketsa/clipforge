"""Detect copied expression between a generated script and a source transcript.

Ideas may be reused; wording may not. The guard compares overlapping n-grams,
checks an operator-maintained forbidden-phrase list, and reports concrete spans
so an editor can see exactly what has to be rewritten.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Iterable

VERSION = 1
DEFAULT_NGRAM = 5
DEFAULT_THRESHOLD = 0.18
MAX_REPORTED_SPANS = 12
FORBIDDEN_PHRASES_PATH = Path(__file__).resolve().parent / "data" / "inspiration" / "forbidden_phrases.txt"


class OriginalityError(RuntimeError):
    """A script reused protected expression from its source."""


def _env_float(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, "").strip())
    except ValueError:
        return default
    return value if 0 <= value <= 1 else default


def similarity_threshold() -> float:
    return _env_float("INSPIRATION_SIMILARITY_MAX", DEFAULT_THRESHOLD)


def normalize_tokens(text: str) -> list[str]:
    """Case-fold words while keeping Indonesian letters and digits."""
    return re.findall(r"[\w]+", str(text or "").casefold(), flags=re.UNICODE)


def _normalized_phrase(value: str) -> str:
    return " ".join(normalize_tokens(value))


def ngrams(tokens: list[str], size: int) -> list[tuple[str, ...]]:
    if size <= 0 or len(tokens) < size:
        return []
    return [tuple(tokens[index:index + size]) for index in range(len(tokens) - size + 1)]


def _matched_runs(candidate: list[tuple[str, ...]], source: set[tuple[str, ...]]) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    current: list[tuple[str, ...]] = []
    for gram in candidate:
        if gram in source:
            current.append(gram)
        elif current:
            runs.append(_run_record(current))
            current = []
    if current:
        runs.append(_run_record(current))
    return sorted(runs, key=lambda row: (-row["words"], row["text"]))[:MAX_REPORTED_SPANS]


def _run_record(grams: list[tuple[str, ...]]) -> dict[str, Any]:
    words: list[str] = list(grams[0])
    for gram in grams[1:]:
        words.append(gram[-1])
    return {"words": len(words), "text": " ".join(words)}


def forbidden_phrase_list(
    explicit: Iterable[str] | None = None,
    *,
    path: Path | None = None,
) -> list[str]:
    phrases: list[str] = []
    configured_path = Path(
        os.environ.get("INSPIRATION_FORBIDDEN_PHRASES_FILE", "").strip()
        or path
        or FORBIDDEN_PHRASES_PATH
    )
    if configured_path.is_file():
        try:
            phrases.extend(configured_path.read_text(encoding="utf-8").splitlines())
        except OSError:
            pass
    phrases.extend(os.environ.get("INSPIRATION_FORBIDDEN_PHRASES", "").split(","))
    if explicit:
        phrases.extend(explicit)
    cleaned = []
    for phrase in phrases:
        normalized = _normalized_phrase(phrase)
        if normalized and normalized not in cleaned:
            cleaned.append(normalized)
    return cleaned


def _forbidden_hits(candidate_text: str, phrases: list[str]) -> list[dict[str, Any]]:
    normalized = f" {_normalized_phrase(candidate_text)} "
    hits = []
    for phrase in phrases:
        if f" {phrase} " in normalized:
            hits.append({"phrase": phrase, "words": len(phrase.split())})
    return hits


def overlap_report(
    candidate_text: str,
    source_text: str,
    *,
    ngram: int = DEFAULT_NGRAM,
    max_similarity: float | None = None,
    forbidden_phrases: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Measure expression overlap and decide whether the candidate is usable."""
    if ngram < 3:
        raise ValueError("n-gram minimal 3 agar kemiripan frasa pendek tidak lolos.")
    threshold = similarity_threshold() if max_similarity is None else float(max_similarity)
    if not 0 <= threshold <= 1:
        raise ValueError("Ambang kemiripan harus antara 0 dan 1.")
    candidate_tokens = normalize_tokens(candidate_text)
    source_tokens = normalize_tokens(source_text)
    candidate_grams = ngrams(candidate_tokens, ngram)
    source_grams = set(ngrams(source_tokens, ngram))
    matched = [gram for gram in candidate_grams if gram in source_grams]
    similarity = (len(matched) / len(candidate_grams)) if candidate_grams else 0.0
    runs = _matched_runs(candidate_grams, source_grams)
    phrases = forbidden_phrase_list(forbidden_phrases)
    hits = _forbidden_hits(candidate_text, phrases)
    reasons = []
    if similarity > threshold:
        reasons.append(
            f"Kemiripan {ngram}-gram {similarity:.1%} melewati ambang {threshold:.1%}."
        )
    if hits:
        reasons.append("Naskah memuat frasa terlarang: " + "; ".join(row["phrase"] for row in hits[:5]))
    return {
        "version": VERSION,
        "ngram": ngram,
        "threshold": threshold,
        "similarity": round(similarity, 4),
        "candidate_ngrams": len(candidate_grams),
        "matched_ngrams": len(matched),
        "source_words": len(source_tokens),
        "candidate_words": len(candidate_tokens),
        "longest_match_words": runs[0]["words"] if runs else 0,
        "matched_spans": runs,
        "forbidden_phrases_checked": len(phrases),
        "forbidden_hits": hits,
        "passed": not reasons,
        "reasons": reasons,
    }


def guard_script(
    script_text: str,
    source_transcript: str,
    *,
    ngram: int = DEFAULT_NGRAM,
    max_similarity: float | None = None,
    forbidden_phrases: Iterable[str] | None = None,
) -> dict[str, Any]:
    if not str(script_text or "").strip():
        raise OriginalityError("Naskah kosong tidak dapat diperiksa orisinalitasnya.")
    return overlap_report(
        script_text,
        source_transcript,
        ngram=ngram,
        max_similarity=max_similarity,
        forbidden_phrases=forbidden_phrases,
    )


def require_original(report: dict[str, Any]) -> dict[str, Any]:
    if not report.get("passed"):
        raise OriginalityError(" ".join(report.get("reasons") or ["Naskah tidak lolos pemeriksaan orisinalitas."]))
    return report
