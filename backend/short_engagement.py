"""Honest repeat-view and discussion planning for short clips.

The plan only rearranges material that is already in the title or transcript.
It never invents a conflict, a trending claim, a number, or an audience
reaction, and it never promises views, rewatches, or retention. Reuse of a
hook at the end is a *semantic loop* (meaning returns), not duplicated footage.
"""
from __future__ import annotations

import re

import metadata_copy

VERSION = 1
HOOK_SECONDS = 2.0

_HYPE_CLAIM = re.compile(
    r"\b(?:pasti\s+viral|dijamin\s+viral|auto\s+(?:viral|viewer|views?|penonton)|"
    r"dijamin\s+(?:rame|ramai|cu|cuannya|tonton)|tanpa\s+risiko|langsung\s+fyp|"
    r"jaminan\s+(?:view|tonton)|pasti\s+rame|pasti\s+ramai)\b",
    re.I,
)
_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")
_WORDS = re.compile(r"[\w']+", re.UNICODE)
_STOP = {
    "yang", "dan", "atau", "dengan", "untuk", "dari", "pada", "ke", "di", "ini", "itu",
    "ada", "adalah", "juga", "saja", "sudah", "belum", "akan", "bisa", "bukan", "tidak",
    "tak", "lebih", "sangat", "para", "sebuah", "seorang", "biasa", "sering", "karena",
    "lalu", "setelah", "sebelum", "saat", "ketika", "bagi", "tentang", "menurut", "jakarta",
}


def _words(value: str) -> list[str]:
    return _WORDS.findall(str(value or "").casefold())


def _keywords(value: str) -> set[str]:
    return {word for word in _words(value) if len(word) > 2 and word not in _STOP}


def rejection_reason(title: str, transcript: str = "") -> str:
    """Block manufactured hype before it enters a hook or a caption."""
    text = f"{title} {transcript[:1500]}".casefold()
    if _HYPE_CLAIM.search(text):
        return "Klaim viral, FYP, atau jumlah tonton yang dijamin tidak boleh dipakai sebagai hook."
    if len(_words(title)) < 3:
        return "Judul terlalu pendek untuk menyusun hook yang jujur."
    return ""


def plan(title: str, transcript: str = "", *, duration: float = 30.0, theme: str = "") -> dict:
    """Build a repeat-worthy, source-faithful editorial plan."""
    reason = rejection_reason(title, transcript)
    clean = re.sub(r"\s+", " ", str(title or "")).strip()
    body = re.sub(r"\s+", " ", str(transcript or "")).strip()
    sentences = [row.strip() for row in _SENTENCES.split(clean) if row.strip()]
    hook = sentences[0] if sentences else clean
    if len(hook) > 140:
        hook = hook[:140].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"

    question = re.search(r"[^.!?\n]*\?", body[:800])
    open_loop = question.group(0).strip() if question else hook
    tail = body[-max(240, min(600, int(duration * 12))):]
    payoff_echo = bool(_keywords(hook) & _keywords(tail))
    discussion = metadata_copy.contextual_engagement_copy(
        title=clean, context=body[:1200]
    )[1]

    return {
        "version": VERSION,
        "hook_seconds": HOOK_SECONDS,
        "hook": hook,
        "open_loop": open_loop,
        "payoff_echo": payoff_echo,
        "discussion_prompt": discussion,
        "theme": str(theme or ""),
        "edit": {
            "front_load_hook": True,
            "protect_payoff": True,
            "natural_loop_without_repeated_footage": True,
            "no_fake_urgency": True,
        },
        "limits": {
            "views_guaranteed": False,
            "actual_retention_prediction": False,
            "fabricated_news": False,
            "engagement_bait": False,
        },
        "rejection_reason": reason,
    }


def with_discussion(caption: str, prompt: str) -> str:
    """Append one grounded question, keeping a trailing hashtag block last."""
    caption = str(caption or "").strip()
    prompt = str(prompt or "").strip()
    if not prompt or not caption or prompt.casefold() in caption.casefold():
        return caption
    parts = caption.split("\n\n")
    if parts and parts[-1].strip().startswith("#") and all(
        token.startswith("#") for token in parts[-1].split()
    ):
        parts.insert(len(parts) - 1, prompt)
        return "\n\n".join(parts)
    return f"{caption}\n\n{prompt}"
