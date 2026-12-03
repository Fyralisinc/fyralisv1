"""Complete originals cross the authoring/Work size boundary without widening authority."""

import hashlib
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from fyralis.app.goal_pursuit import GoalPursuitCoordinator
from fyralis.app.knowledge_tools import SEARCH, SOURCE, KnowledgeSourceInput, KnowledgeSourceOutput
from fyralis.evidence import Evidence, EvidenceCandidate, EvidenceKind, RevisionCapability
from fyralis.execution import CompletionCheck, WorkConflict, WorkDecision, WorkRecordRead
from fyralis.foundation import AccessLabel, EvidenceId, SourceInstanceId
from fyralis.providers.workflow_authoring import WorkflowTeachingExample
from fyralis.tools import canonical_json
from tests.app.test_knowledge_tools import invocation, setup
from tests.execution.test_runner import frame
from tests.retrieval.conftest import commit_evidence, principal
from tests.retrieval.conftest import evidence_ledger as evidence_ledger
from tests.retrieval.conftest import memory_ledger as memory_ledger
from tests.retrieval.conftest import retrieval as retrieval


def source(tenant, instant, content):
    return Evidence(
        evidence_id=EvidenceId("large-original"),
        evidence_sequence=1,
        source_descriptor_version=1,
        candidate=EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("large-source"),
            source_item_key="large-document",
            revision_key="r1",
            kind=EvidenceKind.DOCUMENT,
            content=content,
            source_locator="synthetic://large-source/document",
            access=AccessLabel(tenant_id=tenant),
        ),
        stable_payload_digest=hashlib.sha256(content.encode()).hexdigest(),
        recorded_at=instant,
    )


def coordinator(dispatcher, tenant):
    service = GoalPursuitCoordinator()
    service.host = SimpleNamespace(
        dispatcher=dispatcher, knowledge_scopes={"company": AccessLabel(tenant_id=tenant)}
    )
    return service


def state(tools=(SEARCH, SOURCE), resources=frozenset({"company"})):
    return SimpleNamespace(
        pursuit_id="pursuit-source-packet",
        next_run_id="next-source-packet",
        grant=SimpleNamespace(tools=tools, resources=resources),
    )


def test_source_input_origin_is_exclusive_and_search_encoding_is_preserved():
    values = dict(work_id="w", resource_id="r", source_locator="synthetic://original")
    old = KnowledgeSourceInput(**values, search_command_id="search")
    assert old.model_dump(mode="json") == {**values, "search_command_id": "search", "offset": 0}
    for update in ({}, {"search_command_id": "search", "source_input_key": "input"}):
        with pytest.raises(ValueError, match="exactly one"):
            KnowledgeSourceInput(**values, **update)


@pytest.mark.parametrize("failure", ["count", "metadata", "body", "route"])
def test_original_feasibility_is_actionable_next_correction_before_authoring(
    tenant, instant, failure
):
    from fyralis.app.goal_pursuit import PursuitCorrection
    from fyralis.tools import ToolDescription

    tool = ToolDescription(
        tool=SOURCE,
        description="Native read",
        effect="read",
        connection_id="company",
        input_schema_json="{}",
        output_schema_json="{}",
        resource_ids=("company",),
    )
    service = coordinator(SimpleNamespace(discover=lambda p: (tool,)), tenant)
    current = state()
    current.proposal_revision = 0
    contacts = []
    service.proposer = SimpleNamespace(propose=lambda request: contacts.append(request))
    service.oneoff_profiles = (object(),)
    service.authorize_pursuit = lambda *args: object()
    service.pursuits = SimpleNamespace(receipt=lambda *args: None)
    if failure == "count":
        # Exercise step_originals itself, including its issued-Next source count check.
        originals = tuple(EvidenceId(f"source-{i}") for i in range(40))

        def original_packet(actor, *, run_id):
            assert actor == principal(tenant) and run_id == current.next_run_id
            return "goal", "goal-version", originals

        service.runtime = SimpleNamespace(
            goal_next=SimpleNamespace(_store=SimpleNamespace(original_packet=original_packet))
        )
    else:
        original = source(tenant, instant, "x" * (64001 if failure == "body" else 63999))
        if failure == "metadata":
            original = original.model_copy(
                update={
                    "candidate": original.candidate.model_copy(
                        update={"attributes": (("metadata", "x" * 64000),)}
                    )
                }
            )
        if failure == "route":
            current.grant.tools = ()
        service.step_originals = lambda *args: (original,)
    with pytest.raises(PursuitCorrection) as rejected:
        service._prepare_draft(principal(tenant), current, "native-claim", object())
    assert rejected.value.kind == "next" and not rejected.value.automatic
    assert {
        "count": "39 originals",
        "metadata": "metadata exceeds",
        "body": "authoring limit",
        "route": "authorized native company source",
    }[failure] in str(rejected.value)
    assert contacts == []


def test_native_original_manifest_authorizer_checks_membership_route_and_currentness(
    tenant, instant, monkeypatch
):
    from fyralis.execution.goal_pursuit import GoalPursuit, GoalPursuitGrant, PursuitAllowance
    from fyralis.tools import ToolDescription

    p, original = principal(tenant), source(tenant, instant, "x" * 63999)
    tools = tuple(
        ToolDescription(
            tool=ref,
            description="Native read",
            effect="read",
            connection_id="company",
            input_schema_json="{}",
            output_schema_json="{}",
            resource_ids=("company",),
        )
        for ref in (SEARCH, SOURCE)
    )
    dispatcher = SimpleNamespace(discover=lambda p: tools)
    service = coordinator(dispatcher, tenant)
    current = GoalPursuit(
        pursuit_id="native-pursuit",
        principal=p,
        goal_id="goal",
        goal_version="goal-v1",
        instruction="Complete the business Goal",
        command_id="pursue",
        next_run_id="native-next",
        grant=GoalPursuitGrant(
            policy_id="owner",
            policy_version=1,
            resources=frozenset({"company"}),
            tools=(SEARCH, SOURCE),
        ),
        allowance=PursuitAllowance(
            model_limit=4, tool_limit=4, deadline=instant + timedelta(hours=1)
        ),
    )
    # These native repository boundaries issue the Next membership and immutable pursuit.
    service.step_originals = lambda actor, next_id: (
        (original,) if actor == p and next_id == current.next_run_id else ()
    )
    service.pursuits = SimpleNamespace(read=lambda actor, pursuit_id: current)

    def original_packet(actor, *, run_id):
        if actor == p and run_id == current.next_run_id:
            return current.goal_id, current.goal_version, (original.evidence_id,)
        return None

    ledger = SimpleNamespace(head=lambda *a: original)
    service.runtime = SimpleNamespace(
        evidence=ledger,
        goal_next=SimpleNamespace(_store=SimpleNamespace(original_packet=original_packet)),
    )
    (packet,) = service.intervention_original_inputs(p, current)
    assert service.authorize_original_input(p, packet)
    assert service.authorize_original_input(p, packet, current=True)
    payload = json.loads(packet.content_json)
    payload["original"]["candidate"]["source_locator"] = "synthetic://forged"
    assert not service.authorize_original_input(
        p, packet.model_copy(update={"content_json": canonical_json(payload)})
    )
    assert not service.authorize_original_input(p, packet.model_copy(update={"version": "other"}))
    assert not service.authorize_original_input(p, packet.model_copy(update={"reference": "other"}))
    monkeypatch.setattr(ledger, "head", lambda *a: None)
    assert service.authorize_original_input(p, packet)
    assert not service.authorize_original_input(p, packet, current=True)
    monkeypatch.setattr(dispatcher, "discover", lambda p: ())
    assert not service.authorize_original_input(p, packet)


@pytest.mark.parametrize("content", ["x" * 63999, '"\\\n' * 15000, "雪" * 63999])
def test_complete_serialized_limit_selects_pinned_manifest(tenant, instant, content):
    from fyralis.tools import ToolDescription

    original = source(tenant, instant, content)
    WorkflowTeachingExample(
        reference="original", revision="r1", description="Complete", content=content
    )
    tools = tuple(
        ToolDescription(
            tool=ref,
            description="Native read",
            effect="read",
            connection_id="company",
            input_schema_json="{}",
            output_schema_json="{}",
            resource_ids=("company",),
        )
        for ref in (SEARCH, SOURCE)
    )
    service = coordinator(SimpleNamespace(discover=lambda p: tools), tenant)
    p, current = principal(tenant), state()
    assert (
        len(
            canonical_json(
                {"next_run_id": current.next_run_id, "original": original.model_dump(mode="json")}
            )
        )
        > 64000
    )
    (packet,) = service.intervention_original_inputs(p, current, (original,))
    manifest = json.loads(packet.content_json)
    assert len(packet.content_json) < 64000
    assert manifest["content_delivery"] == "native_source_read"
    assert manifest["content_sha256"] == hashlib.sha256(content.encode()).hexdigest()
    assert manifest["content_characters"] == len(content)
    assert "content" not in manifest["original"]["candidate"]
    assert packet.version == "r1" and packet.access == original.candidate.access
    assert manifest["read_route"]["resource_id"] == "company"
    assert "not evidence of a read" in manifest["read_instruction"]
    assert service.intervention_original_inputs(p, state(tools=(SOURCE,)), (original,)) == (packet,)
    # Inline serialization is unchanged. No route is needed for a small complete source.
    small = source(tenant, instant, "Exact complete text.")
    (inline,) = service.intervention_original_inputs(p, state(tools=()), (small,))
    assert inline == GoalPursuitCoordinator.original_input(current.next_run_id, small)
    assert json.loads(inline.content_json)["original"] == small.model_dump(mode="json")
    for missing in (state(tools=(SEARCH,)), state(resources=frozenset({"other"}))):
        with pytest.raises(WorkConflict, match="authorized native company source"):
            service.intervention_original_inputs(p, missing, (original,))
    with pytest.raises(WorkConflict, match="authoring limit"):
        service.intervention_original_inputs(p, current, (source(tenant, instant, "x" * 64001),))
    with pytest.raises(WorkConflict, match="39 originals"):
        service.intervention_original_inputs(p, current, (small,) * 40)
    metadata_heavy = small.model_copy(
        update={
            "candidate": small.candidate.model_copy(
                update={"attributes": (("metadata", "x" * 64000),)}
            )
        }
    )
    with pytest.raises(WorkConflict, match="metadata exceeds"):
        service.intervention_original_inputs(p, current, (metadata_heavy,))


def test_large_manifest_native_work_reads_complete_source_and_preserves_custody(
    connection_factory, evidence_ledger, memory_ledger, retrieval, tenant, instant
):
    marker = "Falcon onboarding deployment instructions"
    ending = "Exact final instruction: retain rollback log and customer acceptance separately."
    content = marker + " " + "x " * 31800
    content = content.ljust(63999 - len(ending), "x") + ending
    assert len(content) == 63999
    original = commit_evidence(
        evidence_ledger,
        tenant,
        source="large-manifest",
        item="document",
        locator="synthetic://large-manifest/document",
        content=content,
        compartments=frozenset({"private"}),
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        order=1,
    )

    class Model:
        inspected = ""

        def next(self, context):
            current = context.frame
            if current.record_counts.get("results", 0):
                record = current.records["results"][0]
                offset = 0
                if current.inspection is not None:
                    inspected = current.inspection
                    assert inspected.feedback is None and inspected.text is not None
                    self.inspected += inspected.text
                    if inspected.next_offset is None:
                        assert self.inspected == content and self.inspected.endswith(ending)
                        return WorkDecision(kind="complete", evidence_commands=(record.key,))
                    offset = inspected.next_offset
                return WorkDecision(
                    kind="inspect",
                    inspection=WorkRecordRead(
                        mode="read",
                        collection="results",
                        key=record.key,
                        revision=record.revision,
                        pointer="/data/evidence/0/candidate/content",
                        offset=offset,
                    ),
                )
            packet = next(i for i in current.inputs if i.key.startswith("goal-original:"))
            return WorkDecision(
                kind="invoke",
                invocation=invocation(
                    current.request.command_id,
                    "read",
                    SOURCE,
                    source_input_key=packet.key,
                    source_locator=original.candidate.source_locator,
                ),
            )

    p, dispatcher, work, reopen = setup(
        connection_factory, evidence_ledger, memory_ledger, retrieval, tenant, instant, Model()
    )
    service = coordinator(dispatcher, tenant)
    (packet,) = service.intervention_original_inputs(p, state(), (original,))
    from fyralis.app.goal_source_packet import OriginalReadManifest, original_source_input

    parsed = OriginalReadManifest.model_validate_json(packet.content_json)
    assert (
        original_source_input(parsed.next_run_id, original, read_route=parsed.read_route) == packet
    )
    # Work's actual input issuer is deliberately exact; this fixture isolates delivery from
    # Goal Next admission, which the integrated pursuit journey verifies separately.
    work.authorize_input = lambda p, item: (
        item == packet and evidence_ledger.get(p.tenant_id, original.evidence_id, p) == original
    )
    request = frame(
        command_id="large-source-work",
        tools=(SEARCH, SOURCE),
        resource_ids=frozenset({"company"}),
        deadline=instant + timedelta(hours=1),
        max_model_calls=24,
        max_tool_calls=24,
        checks=(
            CompletionCheck(
                key="complete-source",
                description="Read complete original",
                tool=SOURCE,
                pointer="/complete",
                equals_json="true",
            ),
        ),
    ).request
    work.submit(p, request, inputs=(packet,))
    for _ in range(48):
        current = work.tick(p, request.command_id)
        if current.status == "completed":
            break
    assert current.status == "completed", (
        current.messages,
        [
            (
                r.status,
                r.feedback,
                json.loads(r.data_json or "{}").get("omissions"),
                [e["evidence_id"] for e in json.loads(r.data_json or "{}").get("evidence", [])],
            )
            for r in current.results
        ],
    )
    assert current.inputs == (packet,)
    saved = next(r for r in current.results if r.tool == SOURCE)
    native = next(i for i in current.invocations if i.command_id == saved.command_id)
    assert saved.access == original.candidate.access
    assert KnowledgeSourceOutput.model_validate_json(saved.data_json).evidence == (original,)
    assert dispatcher.result_is_current(p, native, saved)
    cold = reopen()
    cold.authorize_input = work.authorize_input
    assert cold.read(p, request.command_id) == current
    with pytest.raises(PermissionError):
        cold.read(principal(tenant), request.command_id)
    bad = dispatcher.invoke(
        p,
        invocation(
            request.command_id,
            "forged",
            SOURCE,
            source_input_key=packet.key,
            source_locator="synthetic://unissued/document",
        ),
        resource_ids=request.resource_ids,
    )
    assert bad.status == "rejected" and bad.feedback.code == "unissued_source"
    unissued = dispatcher.invoke(
        p,
        invocation(
            request.command_id,
            "unissued-input",
            SOURCE,
            source_input_key="goal-original:unissued",
            source_locator=original.candidate.source_locator,
        ),
        resource_ids=request.resource_ids,
    )
    assert unissued.status == "rejected" and unissued.feedback.code == "unissued_source"
    wrong_scope = dispatcher.invoke(
        p,
        invocation(
            request.command_id,
            "foreign-resource",
            SOURCE,
            source_input_key=packet.key,
            source_locator=original.candidate.source_locator,
            resource_id="other",
        ),
        resource_ids=request.resource_ids,
    )
    assert wrong_scope.status == "rejected"
    assert wrong_scope.feedback.code == "knowledge_scope_denied"
    with pytest.raises(PermissionError, match="current native reader"):
        work.submit(
            p,
            request.model_copy(update={"command_id": "forged-input-work"}),
            inputs=(packet.model_copy(update={"version": "forged"}),),
        )
    foreign = dispatcher.invoke(
        p,
        invocation(
            "another-work",
            "foreign",
            SOURCE,
            source_input_key=packet.key,
            source_locator=original.candidate.source_locator,
        ).model_copy(update={"command_id": native.command_id}),
        resource_ids=request.resource_ids,
    )
    assert foreign.status == "rejected" and foreign.feedback.code == "work_scope_denied"
    commit_evidence(
        evidence_ledger,
        tenant,
        source="large-manifest",
        item="document",
        locator=original.candidate.source_locator,
        content="Revised complete instructions.",
        revision="r2",
        predecessor="r1",
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        order=2,
        compartments=frozenset({"private"}),
    )
    assert not dispatcher.result_is_current(p, native, saved)
    dispatcher.reauthorize(p, native, result=saved)
    stale = dispatcher.invoke(
        p,
        invocation(
            request.command_id,
            "changed-original",
            SOURCE,
            source_input_key=packet.key,
            source_locator=original.candidate.source_locator,
        ),
        resource_ids=request.resource_ids,
    )
    assert stale.status == "rejected" and stale.feedback.code == "source_input_stale"
    dispatcher._grants = lambda p, ref: None
    with pytest.raises(PermissionError, match="Current tool/source permission"):
        dispatcher.reauthorize(p, native, result=saved)
