"""Normal document verifier: full bytes, native human custody and correction."""

import json
from types import SimpleNamespace

import pytest

from fyralis.connectors.operations.document_handoff import (
    DocumentHandoffInput,
    document_handoff_bindings,
)
from fyralis.connectors.operations.local_formats import (
    DOCX,
    PDF,
    DocumentData,
    DocumentSection,
    extract_document,
    render_document,
)
from fyralis.tools import ToolContext, canonical_json
from tests.tools.test_dispatch import P, setup
from tests.tools.test_local_formats import store


def fixture(tmp_path):
    files = store(tmp_path)
    data = DocumentData(
        title="Onboarding source",
        sections=(
            DocumentSection(
                heading="Guidance",
                paragraphs=tuple(
                    f"Clause {n}: " + "Retain this exact operational guidance. " * 25
                    for n in range(13)
                ),
            ),
        ),
    )
    source = files.put(P, "source", "local", "source", render_document(data, DOCX), DOCX)
    pages = extract_document(files.read(P, source), DOCX)
    original = "\n".join(page["text"] for page in pages)
    state = {"frame": SimpleNamespace(inputs=(), messages=()), "allowed": True}

    def read_work(principal, work_id):
        if principal != P or work_id != "native-work" or not state["allowed"]:
            raise PermissionError("Restore native work source access")
        return state["frame"]

    binding = document_handoff_bindings("local", files, read_work=read_work)[0]
    _, dispatch_state, _ = setup()
    ctx = ToolContext(P, "verify", dispatch_state["connection"])

    def outputs(owner="Ana", text=original, *, lineage=True, suffix=""):
        document = DocumentData(
            title="Handoff",
            sections=(
                DocumentSection(
                    heading="Original guidance",
                    paragraphs=(text, "Confirmed owner: " + owner + "."),
                ),
            ),
        )
        return tuple(
            files.put(
                P,
                "output:" + name + suffix,
                "local",
                name + suffix,
                render_document(document, media),
                media,
                sources=(source,) if lineage else (),
            )
            for name, media in (("markdown", "text/markdown"), ("docx", DOCX), ("pdf", PDF))
        )

    return files, source, original, state, binding, ctx, outputs


def test_native_owner_required_then_explicit_reply_completes_full_source_readback(tmp_path):
    files, source, original, state, binding, ctx, outputs = fixture(tmp_path)
    assert len(original) > 8000  # The verifier must not use the model preview.
    saved = outputs()
    args = DocumentHandoffInput(work_id="native-work", source=source, outputs=saved)
    unknown = binding.invoke(ctx, args)
    assert not unknown.valid and unknown.owner is None
    assert unknown.checks["complete_original_content"]
    assert not unknown.checks["confirmed_owner"] and unknown.findings
    state["frame"] = SimpleNamespace(inputs=(), messages=("Requester reply: Owner: Ana.",))
    verified = binding.invoke(ctx, args)
    assert verified.valid and verified.owner == "Ana" and all(verified.checks.values())
    assert verified.processing_complete and verified.source_characters > 8000
    assert binding.authorize_output(ctx, args, verified)
    assert binding.output_is_current(ctx, args, verified)
    state["frame"] = SimpleNamespace(inputs=(), messages=("Requester reply: Owner: unknown.",))
    assert not binding.output_is_current(ctx, args, verified)
    state["frame"] = SimpleNamespace(inputs=(), messages=("Requester reply: Owner: Ana.",))
    assert binding.invoke(ctx, args).valid
    for ref in saved:
        assert files.manifest(P, ref).sources == (source,)


def test_last_clause_omission_wrong_owner_lineage_format_and_currentness_cannot_pass(tmp_path):
    files, source, original, state, binding, ctx, outputs = fixture(tmp_path)
    state["frame"] = SimpleNamespace(inputs=(), messages=("Requester reply: Owner: Ana.",))
    wrongs = (
        (outputs(text=original[:8000], suffix="-truncated"), "complete_original_content"),
        (outputs(owner="Invented", suffix="-wrong-owner"), "confirmed_owner"),
        (outputs(lineage=False, suffix="-unlinked"), "source_lineage"),
        (outputs(suffix="-missing-format")[:2], "required_formats"),
    )
    for saved, key in wrongs:
        result = binding.invoke(
            ctx, DocumentHandoffInput(work_id="native-work", source=source, outputs=saved)
        )
        assert not result.valid and not result.checks[key]
    corrected = DocumentHandoffInput(
        work_id="native-work", source=source, outputs=outputs(suffix="-corrected")
    )
    good = binding.invoke(ctx, corrected)
    assert good.valid
    next_source = files.put(
        P,
        "new-source",
        "local",
        "source",
        b"Revised policy",
        "text/plain",
        expected_revision=source.logical_revision,
    )
    assert next_source.logical_revision == 2
    assert not binding.output_is_current(ctx, corrected, good)
    assert not binding.invoke(ctx, corrected).checks["current_sources"]


def test_owner_from_exact_native_approval_overrides_proposal_and_access_restore_succeeds(tmp_path):
    _, source, _, state, binding, ctx, outputs = fixture(tmp_path)
    source_input = {
        "kind": "workflow_instruction",
        "authenticated_principal_id": str(P.principal_id),
        "actor_object_id": "native-actor",
        "message": "Owner: Earlier.",
    }
    approval = {
        "kind": "workflow_trial_approval",
        "authenticated_principal_id": str(P.principal_id),
        "actor_object_id": "native-actor",
        "approved_values": {"owner": "Ana"},
    }
    state["frame"] = SimpleNamespace(
        inputs=tuple(
            SimpleNamespace(key=key, content_json=canonical_json(value))
            for key, value in (
                ("workflow-authoring:approval", approval),
                ("workflow-authoring:teaching", source_input),
            )
        ),
        messages=(),
    )
    args = DocumentHandoffInput(work_id="native-work", source=source, outputs=outputs())
    good = binding.invoke(ctx, args)
    assert good.valid and good.owner == "Ana"
    forged = dict(approval, authenticated_principal_id="different-actor")
    state["frame"] = SimpleNamespace(
        inputs=(
            SimpleNamespace(key="workflow-authoring:approval", content_json=json.dumps(forged)),
        ),
        messages=(),
    )
    assert not binding.invoke(ctx, args).valid
    state["allowed"] = False
    with pytest.raises(PermissionError, match="Restore"):
        binding.authorize_output(ctx, args, good)
    state["allowed"] = True
    state["frame"] = SimpleNamespace(inputs=(), messages=("Requester reply: Owner: Ana.",))
    assert binding.invoke(ctx, args).valid
