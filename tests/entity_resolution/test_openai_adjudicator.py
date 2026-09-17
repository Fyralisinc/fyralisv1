import json

import pytest

from fyralis.entity_resolution import (
    AmbiguityCaseId,
    LLMEntityCandidate,
    LLMEntityCandidateAuthority,
    LLMEntityResolutionCategory,
    LLMEntityResolutionOutput,
    LLMEntityResolutionRequest,
    OpenAIResponsesEntityResolutionAdjudicator,
)
from fyralis.objects import ObjectKind


def _request() -> LLMEntityResolutionRequest:
    return LLMEntityResolutionRequest(
        ambiguity_case_id=AmbiguityCaseId("case-1"),
        mention_text="Maya Chan",
        local_context="Maya Chan approved the release.",
        candidate_kinds=(ObjectKind.PERSON,),
        candidates=(
            LLMEntityCandidate(
                local_candidate_id="candidate-001",
                authority=LLMEntityCandidateAuthority.CANONICAL_OBJECT,
                object_kind=ObjectKind.PERSON,
                display_name="Maya Chen",
                evidence_reasons=("fuzzy_alias:920000",),
            ),
        ),
    )


def test_openai_adjudicator_sends_isolated_schema_and_parses_output() -> None:
    payloads: list[dict[str, object]] = []
    output = LLMEntityResolutionOutput(
        category=LLMEntityResolutionCategory.EXISTING_OBJECT,
        selected_local_candidate_id="candidate-001",
        possible_kinds=(ObjectKind.PERSON,),
        rationale="The name differs by one character and the kind matches.",
    )

    def transport(payload: dict[str, object]) -> dict[str, object]:
        payloads.append(payload)
        return {
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": output.model_dump_json()}],
                }
            ]
        }

    adjudicator = OpenAIResponsesEntityResolutionAdjudicator(
        "test-key",
        transport=transport,
    )

    assert adjudicator.adjudicate(_request()) == output
    assert adjudicator.model_id == "openai/gpt-5.6-luna"
    assert len(adjudicator.model_digest) == 64
    assert payloads[0]["store"] is False
    assert payloads[0]["reasoning"] == {"effort": "low"}
    serialized = json.dumps(payloads[0], sort_keys=True)
    assert "candidate-001" in serialized
    assert "object_id" not in serialized
    assert '"type": "json_schema"' in serialized


def test_openai_adjudicator_rejects_missing_output_text() -> None:
    adjudicator = OpenAIResponsesEntityResolutionAdjudicator(
        "test-key",
        transport=lambda _payload: {"output": []},
    )

    with pytest.raises(ValueError, match="no structured output text"):
        adjudicator.adjudicate(_request())
