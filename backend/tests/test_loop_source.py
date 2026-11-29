"""Loop sources are chosen by rights and ambient fit, never by channel identity."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts"))
import loop_source  # noqa: E402


def source(**changes):
    row = dict(url="https://www.youtube.com/watch?v=abcdefghijk",
               title="Relaxing rain on forest leaves",
               rights_evidence="Izin tertulis dari pemilik untuk digunakan ulang sebagai loop.")
    row.update(changes)
    return row


def test_any_channel_is_eligible_with_rights_and_ambient_fit():
    assert loop_source.source_rejection_reason(source(channel="Channel A")) is None
    other = source(channel="Channel B", uploader="完全不同", description="sleep ambient")
    assert loop_source.source_rejection_reason(other) is None
    summary = loop_source.source_summary(other)
    assert summary["channel_is_requirement"] is False
    assert summary["rights_basis"] == "documented"


def test_channel_name_alone_never_grants_eligibility():
    row = source(channel="Relajate Ahora", rights_evidence="", title="Random gameplay")
    assert loop_source.source_rejection_reason(row)
    assert loop_source.ambient_score(row) == 0


def test_live_or_non_public_sources_are_rejected():
    assert loop_source.source_rejection_reason(source(live_status="is_live"))
    assert loop_source.source_rejection_reason(source(availability="unlisted"))
    assert loop_source.source_rejection_reason(source(url="https://example.test/video"))
