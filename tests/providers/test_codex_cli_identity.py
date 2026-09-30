import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.providers.identity_batch import IdentityWireOutput
from tests.support.objects_identity_core import context, proposal


def model_output(**updates):
    updates.setdefault("support", ())
    old = proposal(**updates)
    return IdentityWireOutput.model_validate_json(
        json.dumps(
            {
                "proposals": [
                    {
                        **old.model_dump(exclude={"mention"}),
                        "decision_key": "I1",
                        "subject": "Lantern",
                    }
                ]
            }
        )
    )


def test_candidate_source_excerpts_and_prior_bindings_use_issued_handles():
    from fyralis.foundation import EvidenceId, ObjectId
    from fyralis.objects import IdentityCandidate, IdentityPriorBinding, IdentitySource, ObjectKind

    ctx = context("Keep the notebook.").model_copy(
        update={
            "candidates": (
                IdentityCandidate(
                    object_id=ObjectId("obj_cedar_internal"),
                    name="Cedar notebook",
                    kind=ObjectKind.DOCUMENT,
                    evidence=(
                        IdentitySource(
                            evidence_id=EvidenceId("ev_definition_internal"),
                            text="Cedar owns the customer notebook.",
                            prior_bindings=(
                                IdentityPriorBinding(
                                    mention="customer notebook",
                                    object_ids=(ObjectId("obj_cedar_internal"),),
                                    status="resolved",
                                ),
                            ),
                        ),
                    ),
                ),
            )
        }
    )

    def runner(command, prompt, workspace, timeout):
        assert "obj_cedar_internal" not in prompt and "ev_definition_internal" not in prompt
        assert '"object_ids":["C1"]' in prompt and '"evidence_id":"S2"' in prompt
        raw = {
            "proposals": [
                {
                    "action": "match",
                    "targets": ["C1"],
                    "local_id": None,
                    "name": None,
                    "kind": None,
                    "reason": "The definition identifies the customer notebook.",
                    "decision_key": "I1",
                    "subject": "customer notebook",
                    "support": [{"evidence_id": "S2"}],
                }
            ]
        }
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(raw))
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), runner=runner).identify(ctx)
    assert result.proposals[0].targets == ("obj_cedar_internal",)
    assert {s.evidence_id for s in result.proposals[0].support} == {"ev", "ev_definition_internal"}


def test_identity_transport_uses_strict_schema_and_preserves_sources():
    expected = model_output()
    calls = []

    def runner(command, prompt, workspace, timeout):
        calls.append(prompt)
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert schema["additionalProperties"] is False
        assert schema["required"] == ["proposals"]
        assert "Launch Lantern." in prompt
        policy = " ".join(prompt.split())
        assert "OBJECT ELIGIBILITY BEFORE CREATION" in policy
        assert "minimum mention count or fixed Object quota" in policy
        assert "A maintained notebook or specification can qualify" in policy
        assert "choose unresolved without creating a placeholder" in policy
        assert "Default to no new Object" in policy
        assert "Do not wait for repetition when the introduction is clear" in policy
        assert "not permission to force a match" in policy
        Path(command[command.index("--output-last-message") + 1]).write_text(
            expected.model_dump_json()
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    result = provider.identify(context())
    assert result.proposals[0].decision_key == "I1"
    assert result.proposals[0].mention is None
    assert result.model_response_json == expected.model_dump_json()
    assert len(calls) == 1
    assert "identity-v5" in provider.model_version


@pytest.mark.parametrize(
    "raw",
    [
        b"not json",
        b'{"proposals":[],"unknown":true}',
        model_output(targets=("invented",)).model_dump_json().encode(),
    ],
)
def test_identity_transport_retains_rejected_output_without_retry(raw):
    calls = []

    def runner(command, prompt, workspace, timeout):
        calls.append(prompt)
        Path(command[command.index("--output-last-message") + 1]).write_bytes(raw)
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    with pytest.raises(CodexCliProtocolError) as error:
        provider.identify(context())
    assert error.value.diagnostic_response_bytes == raw
    assert len(calls) == 1


def test_identity_transport_issues_source_support_without_quote():
    raw = model_output().model_dump_json()

    def runner(command, prompt, workspace, timeout):
        assert '"author fallback"' in prompt
        assert "Prefer an explicitly identified group" in prompt
        Path(command[command.index("--output-last-message") + 1]).write_text(raw)
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), runner=runner).identify(context("Launch\nLantern."))
    assert result.proposals[0].support[0].quote is None


def test_short_handles_decode_context_support_and_candidate_and_author():
    from fyralis.foundation import EvidenceId, ObjectId
    from fyralis.objects import ObjectKind
    from fyralis.objects.discovery import IdentityCandidate, IdentitySource

    ctx = context().model_copy(
        update={
            "trigger": IdentitySource(
                evidence_id=EvidenceId("ev_long_trigger"),
                text="Launch Lantern.",
                author_object_id=ObjectId("obj_long_lantern"),
            ),
            "context": (
                IdentitySource(
                    evidence_id=EvidenceId("ev_long_parent"), text="Lantern is the compiler."
                ),
            ),
            "candidates": (
                IdentityCandidate(
                    object_id=ObjectId("obj_long_lantern"), name="Lantern", kind=ObjectKind.PROJECT
                ),
            ),
        }
    )
    raw = json.loads(
        model_output(
            action="match", targets=("C1",), local_id=None, name=None, kind=None
        ).model_dump_json()
    )
    raw["proposals"][0]["support"] = [{"evidence_id": "S2"}]

    def runner(command, prompt, workspace, timeout):
        assert "ev_long" not in prompt and "obj_long" not in prompt
        assert '"author_object_id":"C1"' in prompt
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert schema["$defs"]["IdentitySupport"]["properties"]["evidence_id"]["enum"] == [
            "S1",
            "S2",
        ]
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(raw))
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), runner=runner).identify(ctx)
    assert result.proposals[0].targets == ("obj_long_lantern",)
    assert [str(s.evidence_id) for s in result.proposals[0].support] == [
        "ev_long_trigger",
        "ev_long_parent",
    ]
    raw["proposals"][0]["support"][0]["evidence_id"] = "S9"
    with pytest.raises(CodexCliProtocolError, match="issued"):
        CodexCliProvider(CodexCliConfig(), runner=runner).identify(ctx)


def test_author_fallback_flag_survives_physical_schema_handles_and_anchoring():
    from fyralis.foundation import ObjectId
    from fyralis.objects import IdentityCandidate, IdentitySource, ObjectKind

    ctx = context("We deployed.")
    ctx = ctx.model_copy(
        update={
            "trigger": IdentitySource(
                evidence_id=ctx.trigger.evidence_id,
                text=ctx.trigger.text,
                author_object_id=ObjectId("alice"),
            ),
            "candidates": (
                IdentityCandidate(
                    object_id=ObjectId("alice"), name="Alice", kind=ObjectKind.PERSON
                ),
            ),
        }
    )

    def runner(command, prompt, workspace, timeout):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert "author_fallback" in json.dumps(schema)
        assert "author_fallback=true" in prompt
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(
                {
                    "proposals": [
                        {
                            "action": "match",
                            "targets": ["C1"],
                            "author_fallback": True,
                            "decision_key": "I1",
                            "subject": "author's unspecified group",
                            "reason": "author fallback; group unspecified",
                            "support": [],
                        }
                    ]
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), runner=runner).identify(ctx)
    assert result.proposals[0].author_fallback
    assert result.proposals[0].targets == ("alice",)
