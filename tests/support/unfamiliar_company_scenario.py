"""Finite native synthetic company setup. No live decisions or hidden expected answers here."""

from __future__ import annotations

import base64
import json
import subprocess
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from fyralis.app import CompanyWorkInstallation, compose_runtime
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.workflow_authoring import (
    WorkflowAuthoringPolicy,
    WorkflowAuthoringService,
    WorkflowOperator,
)
from fyralis.connectors.operations.repository import repository_bindings
from fyralis.execution import (
    CompanyReferenceCandidate,
    GroundedReference,
    NativeSlotResolver,
    PreparationAuthority,
)
from fyralis.execution.workflow_authoring import TrustedVerificationProfile
from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    FrozenClock,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    TenantId,
)
from fyralis.product.artifacts import ArtifactUpload
from fyralis.tools import ToolRef, ToolRejected
from tests.execution.test_workflow_authoring_native import repository_profiles
from tests.support.modular_company_seed import NoSemanticCalls, seed_modular_company
from tests.support.unfamiliar_company_work import document_ability, repository_ability


def profiles():
    return (
        *repository_profiles(),
        TrustedVerificationProfile(
            profile_id="document-handoff-v1",
            tool=ToolRef(tool_id="document.verify_handoff", version=1),
            pointer="/valid",
            semantics=(
                "Independently read full current guidance, all formats, owner and source lineage."
            ),
        ),
    )


def cases():
    owners = {"A": "Mina", "B": "Leah", "C": "Soren"}
    return {
        letter: {
            "case": letter,
            "workspace": "case-" + letter,
            "source_file": letter + "-approved.txt",
            "owner": owners[letter],
            "source_text": (
                f"Approved implementation {letter} guidance. Retain the rollback log. "
                f"Use the {letter.lower()}-queue for retries. "
                "Keep credentials outside handover files. "
                f"Final clause {letter}: record customer acceptance separately."
            ),
            "title": "Customer handover " + letter,
            "owner_line": "Confirmed owner: " + owners[letter] + ".",
            "branch": "fyralis/customer-" + letter.lower(),
            "output": letter + "-source-packet.json",
            "output_word": letter + "-guidance.docx",
            "output_pdf": letter + "-guidance.pdf",
            "output_markdown": letter + "-guidance.md",
        }
        for letter in "ABC"
    }


class FaultInstallation(CompanyWorkInstallation):
    """One declared known-no-effect rejection, installed before any tool registration."""

    def _capture_outputs(self, binding):
        wrapped = super()._capture_outputs(binding)

        def invoke(ctx, value):
            self.source_guard()
            if (
                binding.ref.tool_id == "document.render"
                and value.resource_id == "case-A"
                and not self.faults
            ):
                self.faults.append(ctx.command_id)
                raise ToolRejected(
                    "provider_validation",
                    "Controlled rejection before any file effect. Retry with a new command "
                    "and link corrects_command_id to this rejected action.",
                )
            return wrapped.invoke(ctx, value)

        return replace(wrapped, invoke=invoke)


def install(
    connect,
    directory,
    work_model,
    author_model,
    *,
    checkpoint=None,
    ask_model=None,
    source_guard=lambda: None,
    operator_rights=("author", "use", "promote"),
):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    # Match the existing native seed harness's snapshot/effect clock. Real allowance
    # elapsed time is independent and enforced by the physical-call runner.
    clock = FrozenClock(
        datetime.now(UTC) if checkpoint is None else datetime.fromisoformat(checkpoint["clock"])
    )
    p = PrincipalContext(
        tenant_id=TenantId("unfamiliar-controlled-company"),
        principal_id=PrincipalId("implementation-lead"),
        policy_version=1,
    )
    deadline = (
        datetime.now(UTC) + timedelta(minutes=90)
        if checkpoint is None
        else datetime.fromisoformat(checkpoint["policy"]["expires_at"])
    )
    workspaces, repositories = {}, {}
    data = cases()
    for letter, case in data.items():
        resource = case["workspace"]
        files = directory / resource
        repo = directory / ("repository-" + letter)
        files.mkdir(exist_ok=True)
        repo.mkdir(exist_ok=True)
        workspaces[resource] = (files, AccessLabel(tenant_id=p.tenant_id))
        repositories[resource] = repo
        if checkpoint is None:
            (repo / "implementation.py").write_text(
                f"def implementation():\n    return {letter!r}\n"
            )
            (repo / "configuration.json").write_text(json.dumps({"implementation": letter}))
            for args in (
                ("init",),
                ("add", "."),
                (
                    "-c",
                    "user.name=Controlled",
                    "-c",
                    "user.email=fixture@invalid",
                    "commit",
                    "-m",
                    "Supplied source " + letter,
                ),
            ):
                subprocess.run(
                    ["/usr/bin/git", "-C", str(repo), *args], check=True, capture_output=True
                )
        case["commit"] = subprocess.check_output(
            ["/usr/bin/git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip()
    box = {}

    def authorized(principal, reference):
        evidence = host.evidence.get(
            principal.tenant_id, EvidenceId(reference.source_reference), principal
        )
        return evidence is not None and evidence.stable_payload_digest == reference.source_version

    def candidates(principal):
        if principal != p or "seed" not in box:
            return ()
        evidence = host.evidence.get(p.tenant_id, box["seed"].sources[0], p)
        return tuple(
            CompanyReferenceCandidate(
                reference=GroundedReference(
                    key="workspace",
                    connection_id=host.connection_id,
                    native_kind="workspace",
                    native_id=resource,
                    canonical_id=str(box["seed"].company.object_id),
                    source_reference=str(evidence.evidence_id),
                    source_version=evidence.stable_payload_digest,
                    access=evidence.candidate.access,
                ),
                aliases=(resource,),
            )
            for resource in workspaces
        )

    host = FaultInstallation(
        connect,
        tenant_id=p.tenant_id,
        model=work_model,
        workspaces=workspaces,
        authority=lambda principal, command: (
            PreparationAuthority(
                "unfamiliar-local-work",
                1,
                tuple(b.ref for b in host.bindings),
                frozenset(workspaces),
                20,
                24,
                deadline,
            )
            if principal == p
            else None
        ),
        references=NativeSlotResolver(candidates=candidates, current=authorized),
        reference_authorized=authorized,
        authorize_binding=lambda principal, binding: principal == p,
        can_manage=lambda principal, tenant: principal == p and tenant == p.tenant_id,
        modules=(
            lambda cid, store: repository_bindings(
                cid, store, repositories, directory / "checkouts"
            ),
        ),
        clock=clock,
        context=lambda principal: {
            "workflow_authoring_available": True,
            "company": "Controlled implementation company",
        },
    )
    host.faults = []
    host.source_guard = source_guard
    runtime = compose_runtime(
        connect,
        ask_model or NoSemanticCalls(),
        clock=clock,
        company_work_installation=host,
        demonstration_authorizer=lambda principal, owner: GoalDeclarationGrant(
            actor_object_id=box["seed"].actor.object_id
        ),
    )
    if checkpoint is None:
        host.grant_local_tools(p, (p,), valid_until=deadline)
        seed = seed_modular_company(
            connect,
            p,
            abilities=(repository_ability(), document_ability()),
            execution=host.execution,
            clock=clock,
            key="unfamiliar-components",
            company_name="Controlled implementation company",
            actor_name="Implementation lead",
        )
    else:
        seed = SimpleNamespace(
            company=runtime.objects.get(p.tenant_id, ObjectId(checkpoint["company_id"]), p),
            actor=runtime.objects.get(p.tenant_id, ObjectId(checkpoint["actor_id"]), p),
            sources=tuple(EvidenceId(s) for s in checkpoint["sources"]),
        )
    box["seed"] = seed
    policy = (
        WorkflowAuthoringPolicy.model_validate_json(json.dumps(checkpoint["policy"]))
        if checkpoint
        else WorkflowAuthoringPolicy(
            policy_id="unfamiliar-composition",
            version=1,
            provider_object_id=str(seed.company.object_id),
            operators=(
                WorkflowOperator(
                    principal_id=str(p.principal_id),
                    actor_object_id=str(seed.actor.object_id),
                    rights=operator_rights,
                ),
            ),
            tools=tuple(t.tool for t in host.dispatcher.discover(p)),
            resource_ids=frozenset(workspaces),
            profiles=profiles(),
            max_model_calls=14,
            max_repairs=2,
            expires_at=deadline,
        )
    )
    service = WorkflowAuthoringService(host, runtime, policy=policy, model=author_model)
    runtime = replace(runtime, workflow_authoring=service)
    host.runtime = runtime
    checkpoint = {
        "company_id": str(seed.company.object_id),
        "actor_id": str(seed.actor.object_id),
        "sources": [str(s) for s in seed.sources],
        "policy": policy.model_dump(mode="json"),
        "clock": clock.now().isoformat(),
    }
    return SimpleNamespace(
        runtime=runtime,
        host=host,
        service=service,
        principal=p,
        seed=seed,
        cases=data,
        checkpoint=checkpoint,
        directory=directory,
    )


def upload(scenario, case, *, old=False):
    name = case["case"] + "-old.txt" if old else case["source_file"]
    raw = (
        "Earlier incomplete guidance. Owner still unconfirmed." if old else case["source_text"]
    ).encode()
    return scenario.host.upload(
        scenario.principal,
        ArtifactUpload(
            command_id="upload:" + name,
            resource_id=case["workspace"],
            artifact_id=name,
            media_type="text/plain",
            data_base64=base64.b64encode(raw).decode(),
        ),
        raw,
    )
