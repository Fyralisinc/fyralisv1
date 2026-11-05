from __future__ import annotations

from fyralis.connectors import (
    adapt_fireflies_analysis_v1,
    adapt_fireflies_meeting_v1,
    fireflies_authority_digest_v1,
    normalize_fireflies_transcript_capture_v1,
)
from tests.connectors.test_fireflies_document_adapter import _configuration
from tests.connectors.test_fireflies_normalization import _capture, _provider


def _dossier(provider: dict[str, object] | None = None):  # type: ignore[no-untyped-def]
    configuration = _configuration()
    return normalize_fireflies_transcript_capture_v1(
        _capture(_provider() if provider is None else provider)
    ).model_copy(update={"authority_digest": fireflies_authority_digest_v1(configuration)})


def test_provider_analysis_is_a_separate_attributed_document_bound_to_transcript() -> None:
    dossier = _dossier()
    adapted = adapt_fireflies_analysis_v1(dossier, _configuration(), revision_order=1)

    assert adapted is not None
    assert adapted.occurrence.document_key == "fireflies:analysis:meeting-synthetic-001"
    assert adapted.occurrence.raw_content_digest == dossier.analysis_revision_digest
    attributes = dict(adapted.occurrence.attributes)
    assert attributes["fireflies_content_authority"] == "provider_generated_analysis"
    assert attributes["fireflies_generated_by"] == "fireflies"
    assert attributes["fireflies_derived_from_transcript_revision_digest"] == (
        dossier.transcript_revision_digest
    )
    text = "\n".join(block.text for block in adapted.occurrence.blocks)
    assert "not human speech" in text
    assert dossier.provider_analysis is not None
    assert dossier.provider_analysis.overview in text
    assert all(block.kind.value != "quote" for block in adapted.occurrence.blocks)


def test_provider_keyword_list_renders_as_distinct_analysis_items() -> None:
    provider = _provider()
    provider["data"]["transcript"]["summary"]["keywords"] = [  # type: ignore[index]
        "launch",
        "checkpoint",
    ]
    dossier = _dossier(provider)

    adapted = adapt_fireflies_analysis_v1(dossier, _configuration(), revision_order=1)

    assert adapted is not None
    text = "\n".join(block.text for block in adapted.occurrence.blocks)
    assert "Keywords:\n- launch\n- checkpoint" in text


def test_summary_only_change_updates_analysis_but_not_human_transcript() -> None:
    first = _dossier()
    provider = _provider()
    provider["data"]["transcript"]["summary"]["overview"] = (  # type: ignore[index]
        "A regenerated provider interpretation."
    )
    second = _dossier(provider)

    first_analysis = adapt_fireflies_analysis_v1(first, _configuration(), revision_order=1)
    second_analysis = adapt_fireflies_analysis_v1(
        second,
        _configuration(),
        revision_order=2,
        predecessor_revision_key=(
            None if first_analysis is None else first_analysis.occurrence.revision_key
        ),
    )
    first_transcript = adapt_fireflies_meeting_v1(first, _configuration(), revision_order=1)
    second_transcript = adapt_fireflies_meeting_v1(second, _configuration(), revision_order=1)

    assert first_analysis is not None and second_analysis is not None
    assert first_analysis.occurrence.revision_key != second_analysis.occurrence.revision_key
    assert first_transcript.occurrence == second_transcript.occurrence


def test_unavailable_analysis_does_not_create_an_empty_or_synthetic_document() -> None:
    provider = _provider()
    provider["data"]["transcript"]["summary"] = None  # type: ignore[index]
    provider["data"]["transcript"]["meeting_info"]["summary_status"] = "processing"  # type: ignore[index]
    dossier = _dossier(provider)

    assert dossier.provider_analysis is None
    assert adapt_fireflies_analysis_v1(dossier, _configuration(), revision_order=1) is None
