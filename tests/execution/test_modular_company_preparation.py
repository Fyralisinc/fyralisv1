"""Normal installation + native Learning seed + generic preparation, without providers."""

import base64
import json
import subprocess
from datetime import timedelta

from fyralis.app import compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.connectors.operations.local_formats import (
    DOCX,
    DocumentData,
    DocumentSection,
    render_document,
)
from fyralis.connectors.operations.repository import repository_bindings
from fyralis.execution import CompanyReferenceCandidate, GroundedReference, PreparationAuthority
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.product.artifacts import ArtifactUpload
from tests.retrieval.conftest import principal
from tests.support.modular_company_seed import NoSemanticCalls, seed_modular_company
from tests.support.modular_company_workflows import (
    AuthoredCompanyWorkModel,
    default_seed_abilities,
    onboarding_verifier_module,
    release_verifier_module,
)


def installed_company(
    connect,
    tmp_path,
    tenant,
    instant,
    *,
    ask_model=None,
    abilities=None,
    reopen=None,
    profiles=None,
    wrap_model=None,
    knowledge_scopes=None,
    workflow_authoring_model=None,
    workflow_authoring_policy=None,
    goal_completion_scope=None,
    pursuit_gate=None,
    pursuit_provider_free=False,
):
    p, clock = principal(tenant), FrozenClock(instant)
    workspace, repo, checkouts = (
        tmp_path / "workspace",
        tmp_path / "repository",
        tmp_path / "checkouts",
    )
    workspace.mkdir(exist_ok=reopen is not None)
    repo.mkdir(exist_ok=reopen is not None)

    def git(*args):
        return subprocess.run(
            ["/usr/bin/git", "-C", str(repo), *args], check=True, capture_output=True
        )

    if reopen is None:
        (repo / "bridge.py").write_text("def current_fix():\n    return 'R3'\n")
        git("init")
        git("add", "bridge.py")
        git(
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@invalid",
            "commit",
            "-m",
            "Authored local source",
        )
    abilities = default_seed_abilities() if abilities is None else abilities
    model = AuthoredCompanyWorkModel(instant)
    if wrap_model is not None:
        model = wrap_model(model)
    box = {} if reopen is None else {"seed": reopen}

    def candidates(principal):
        seeded = box.get("seed")
        if seeded is None:
            return ()
        source = host.evidence.get(principal.tenant_id, seeded.sources[0], principal)
        if source is None:
            return ()
        return (
            CompanyReferenceCandidate(
                reference=GroundedReference(
                    key="workspace",
                    connection_id=host.connection_id,
                    native_kind="workspace",
                    native_id="company-files",
                    canonical_id=str(seeded.company.object_id),
                    source_reference=str(source.evidence_id),
                    source_version=source.stable_payload_digest,
                    access=source.candidate.access,
                ),
                aliases=("Company files",),
                is_default=True,
            ),
        )

    def authorized(principal, reference):
        from fyralis.foundation import EvidenceId

        item = host.evidence.get(
            principal.tenant_id, EvidenceId(reference.source_reference), principal
        )
        return item is not None and item.stable_payload_digest == reference.source_version

    def authority(principal, command):
        return PreparationAuthority(
            "modular-local",
            1,
            tuple(b.ref for b in host.bindings),
            frozenset({"company-files"}),
            50,
            32,
            instant + timedelta(hours=2),
        )

    host = CompanyWorkInstallation(
        connect,
        tenant_id=tenant,
        model=model,
        workspaces={"company-files": (workspace, AccessLabel(tenant_id=tenant))},
        profiles=profiles,
        knowledge_scopes=knowledge_scopes,
        workflow_authoring_model=workflow_authoring_model,
        workflow_authoring_policy=workflow_authoring_policy,
        goal_completion_scope=goal_completion_scope,
        pursuit_gate=pursuit_gate,
        pursuit_provider_free=pursuit_provider_free,
        authority=authority,
        references=NativeSlotResolver(candidates=candidates, current=authorized),
        reference_authorized=authorized,
        authorize_binding=lambda principal, b: principal == p,
        can_manage=lambda principal, t: principal == p and t == tenant,
        modules=(
            lambda cid, store: repository_bindings(cid, store, {"company-files": repo}, checkouts),
            release_verifier_module(
                lambda principal, work_id: host.work.read_saved(principal, work_id)
            ),
            onboarding_verifier_module(
                lambda principal, work_id: host.work.read_saved(principal, work_id)
            ),
        ),
        clock=clock,
    )
    runtime = compose_runtime(
        connect,
        NoSemanticCalls() if ask_model is None else ask_model,
        clock=clock,
        company_work_installation=host,
        demonstration_authorizer=lambda principal, owner: GoalDeclarationGrant(
            actor_object_id=box["seed"].actor.object_id
        ),
    )
    if reopen is None:
        host.grant_local_tools(p, (p,), valid_until=instant + timedelta(days=1))
        seeded = seed_modular_company(
            connect, p, abilities=abilities, execution=host.execution, clock=clock
        )
    else:
        seeded = reopen
    box["seed"] = seeded
    if callable(getattr(model, "install", None)):
        model.install(seeded, abilities)

    def upload(identity, raw, media, revision=None):
        args = ArtifactUpload(
            command_id="upload:" + identity + ":" + str(revision),
            resource_id="company-files",
            artifact_id=identity,
            media_type=media,
            data_base64=base64.b64encode(raw).decode(),
            expected_revision=revision,
        )
        return host.upload(p, args, raw)

    if reopen is not None:
        return runtime, host, p, model, seeded, upload

    upload(
        "purchase-orders.csv",
        b"order_id,line_id,ordered_quantity,unit,due_at\nPO-1,1,10,kg,2026-08-01T00:00:00+00:00\nPO-2,1,7,kg,\n",
        "text/csv",
    )
    upload(
        "goods-receipts.csv",
        b"receipt_id,order_id,line_id,received_quantity,unit\nGR-1,PO-1,1,4,kg\nGR-2,PO-1,1,1,kg\n",
        "text/csv",
    )
    upload(
        "onboarding-source.docx",
        render_document(
            DocumentData(
                title="Alpen onboarding",
                sections=(
                    DocumentSection(
                        heading="First day",
                        paragraphs=(
                            "Read the release process and identify the responsible reviewer.",
                            "Complete workspace access before handling company records.",
                            "Owner: unknown.",
                        ),
                    ),
                ),
            ),
            DOCX,
        ),
        DOCX,
    )
    upload("F-77-finding.json", b'{"finding_id":"F-77","fix_revision":"R3"}', "application/json")
    upload(
        "F-77-tests.json",
        b'{"finding_id":"F-77","fix_revision":"R2","passed":true}',
        "application/json",
    )
    return runtime, host, p, model, seeded, upload


def run_until_wait_or_terminal(host, p, work_id, max_ticks=30):
    for _ in range(max_ticks):
        value = host.work.tick(p, work_id)
        if value.status in {"waiting", "completed", "cancelled", "failed", "needs_attention"}:
            return value
    raise AssertionError("Authored procedure did not reach a bounded result")


def test_native_seed_three_bindings_and_two_unrelated_ordinary_workflows(
    connection_factory, tmp_path, tenant, instant
):
    runtime, host, p, model, seeded, _ = installed_company(
        connection_factory, tmp_path, tenant, instant
    )
    assert len(seeded.records) == len(seeded.bindings) == 3
    assert all(b.demonstration_bases and b.preparation is not None for b in seeded.bindings)
    for key in ("supplier", "onboarding"):
        ability = next(a for a in default_seed_abilities() if a.key == key)
        accepted = host.work.prepare_intent(
            p, "ordinary:" + key, ability.definition.name, ability.definition.outcome, "execute"
        )
        assert accepted.request.preparation_version == 1 and accepted.request.planning_required
        done = run_until_wait_or_terminal(host, p, accepted.request.command_id)
        if key == "onboarding":
            assert done.status == "waiting" and done.wait.key == "onboarding-owner"
            host.work.control(
                p,
                done.request.command_id,
                command_id="confirmed-onboarding-owner",
                expected_version=done.version,
                kind="reply",
                message="Owner: Preparer.",
                wait_key=done.wait.key,
            )
            done = run_until_wait_or_terminal(host, p, done.request.command_id)
        assert done.status == "completed", done.model_dump_json()
        assert done.request == accepted.request and done.invocation_sources
        before = len(model.calls)
        assert (
            host.work.prepare_intent(
                p,
                accepted.request.command_id,
                ability.definition.name,
                ability.definition.outcome,
                "execute",
            )
            == done
        )
        assert len(model.calls) == before
    assert runtime.work is host.work


def test_native_binding_handoffs_wrong_test_revision_human_correction_and_same_work(
    connection_factory, tmp_path, tenant, instant
):
    _, host, p, _, _, upload = installed_company(connection_factory, tmp_path, tenant, instant)
    ability = default_seed_abilities()[2]
    accepted = host.work.prepare_intent(
        p, "ordinary:release", ability.definition.name, ability.definition.outcome, "execute"
    )
    waiting = run_until_wait_or_terminal(host, p, accepted.request.command_id)
    assert waiting.status == "waiting" and waiting.wait.reason == "human_decision", (
        waiting.model_dump_json()
    )
    assert "current fix revision" in waiting.wait.question
    upload(
        "F-77-tests.json",
        b'{"finding_id":"F-77","fix_revision":"R3","passed":true}',
        "application/json",
        revision=1,
    )
    queued = host.work.control(
        p,
        accepted.request.command_id,
        command_id="explicit-reviewer",
        expected_version=waiting.version,
        kind="reply",
        message="Reviewer: Preparer. I supplied the passing R3 test report.",
        wait_key=waiting.wait.key,
    )
    done = run_until_wait_or_terminal(host, p, accepted.request.command_id)
    assert done.status == "completed", done.model_dump_json()
    assert done.request == accepted.request and done.plan_history[-1].version == 2
    assert done.invalidated_commands and done.model_calls < 50 and done.tool_calls < 32
    review = json.loads(done.results[-1].data_json)
    assert (
        review["ready"] and review["reviewer"] == "Preparer" and review["current_revision"] == "R3"
    )
    assert queued.request.command_id == done.request.command_id
