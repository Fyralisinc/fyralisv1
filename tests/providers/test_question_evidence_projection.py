"""Only original-source delivery drops duplicate metadata; source meaning remains intact."""

import json

import httpx2
import pytest

from fyralis.providers.ask_responses import AskResponsesProvider
from fyralis.providers.codex_cli import CodexCliConfig
from fyralis.semantic_loop import RunCapability, RunMode, SemanticToolName
from tests.support.providers_codex_cli import _request


@pytest.mark.parametrize("original_sources", [False, True])
@pytest.mark.parametrize("duplicate_heading", [False, True])
def test_original_projection_preserves_content_time_attribution_and_unique_heading(
    original_sources,
    duplicate_heading,
):
    base = _request()
    heading = "Launch requirements" if duplicate_heading else "Private rollout only"
    original = base.context.visible_evidence[0].model_copy(
        update={
            "content": "Launch requirements\nAtlas approval remains conditional.",
            "source_created_at": base.context.snapshot.frozen_at,
            "source_updated_at": base.context.snapshot.frozen_at,
            "author_object_handle": base.context.resolved_objects[0].handle,
            "author_locator": "synthetic://author/rowan",
            "document_key": "docs:launch",
            "document_title": "Launch requirements",
            "section_ordinal": 1,
            "section_key": "requirements",
            "revision_key": "source-revision-1",
            "document_revision_key": "document-revision-1",
            "heading_path": (heading,),
        }
    )
    turn = base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "max_input_characters": 100_000,
            "capabilities": frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
            "allowed_tools": (SemanticToolName.SEARCH_MEMORY, SemanticToolName.ANSWER),
            "context": base.context.model_copy(
                update={
                    "visible_evidence": (original,),
                    "trigger": base.context.trigger.model_copy(
                        update={
                            "question": "Compare the original Atlas launch records."
                            if original_sources
                            else "What is Atlas launch readiness?",
                        }
                    ),
                }
            ),
        }
    )
    provider = AskResponsesProvider(
        CodexCliConfig(),
        invoke=lambda *_: pytest.fail("No provider call"),
        client=httpx2.Client(
            transport=httpx2.MockTransport(lambda _: pytest.fail("No network call"))
        ),
    )
    prompt = provider.render_prompt(turn)
    provider.preflight(turn)
    provider.close()
    packet = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]
    projected = packet["record_catalog"]["evidence"][0]
    assert projected["content"] == original.content
    assert projected["handle"] == original.handle.token
    assert projected["source_handle"] == original.source_handle.token
    assert projected["author_locator"] == original.author_locator
    assert projected["author_object_handle"] == original.author_object_handle.token
    assert projected["bound_object_handles"] == [h.token for h in original.bound_object_handles]
    for field in ("recorded_at", "source_created_at", "source_updated_at"):
        assert projected[field] == original.model_dump(mode="json")[field]
    assert projected["document_key"] == original.document_key
    assert projected["document_title"] == original.document_title
    assert projected["section_ordinal"] == original.section_ordinal
    if original_sources:
        assert "revision_key" not in projected and "document_revision_key" not in projected
        assert projected.get("heading_path") == (None if duplicate_heading else [heading])
    else:
        assert projected["revision_key"] == original.revision_key
        assert projected["heading_path"] == [heading]
