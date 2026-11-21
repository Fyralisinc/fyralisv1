"""A novel read-only task uses normal preparation and native company knowledge, no saved method."""

import json
from datetime import timedelta

from fyralis.app.knowledge_tools import SEARCH, SOURCE, KnowledgeSourceOutput
from fyralis.app.workflow_authoring import (
    WorkflowAuthoringPolicy,
    WorkflowAuthoringService,
    WorkflowOperator,
)
from fyralis.execution import AskPreparationContext, PreparationCommand
from fyralis.execution.preparation_contracts import LiteralValue
from fyralis.execution.workflow_authoring import (
    TrustedVerificationProfile,
    WorkflowDraft,
    WorkflowSelection,
)
from fyralis.foundation import AccessLabel
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.tools import canonical_json
from tests.execution.test_modular_company_preparation import installed_company
from tests.execution.test_workflow_authoring_native import ProposalWorkModel
from tests.execution.test_workflow_authoring_service import command, preserve_and_retire_checkouts
from tests.retrieval.conftest import commit_evidence
from tests.support.modular_company_workflows import default_seed_abilities


def research_draft(request):
    scope = {"slot": "workspace"}
    tools = {"search": SEARCH.model_dump(), "source": SOURCE.model_dump()}
    args = [
        {"target_step": step, "target_tool": ref, "argument_pointer": pointer, "source": value}
        for step, ref in tools.items()
        for pointer, value in (
            ("/work_id", {"kind": "slot", "slot": "work_id", "field": "value"}),
            ("/resource_id", {"kind": "slot", "slot": "workspace", "field": "native_id"}),
        )
    ]
    args.append(
        {
            "target_step": "search",
            "target_tool": tools["search"],
            "argument_pointer": "/questions",
            "source": {"kind": "literal", "value": [request.instruction]},
        }
    )
    return WorkflowDraft.model_validate_json(
        canonical_json(
            {
                "draft_id": request.draft_id,
                "provider_object_id": request.provider_object_id,
                "name": "Investigate this current question",
                "outcome": {
                    "description": "Read and cite the current original company source.",
                    "outputs": ["Complete original source"],
                },
                "context": {
                    "applicability": ["An authorized company information need."],
                    "sources": [
                        {"reference": e.reference, "revision": e.revision, "kind": "instruction"}
                        for e in request.examples
                    ],
                },
                "method": {
                    "steps": [
                        {"key": k, "action": a, "tools": [tools[k]], "depends_on": dep}
                        for k, a, dep in (
                            ("search", "Find the relevant company source.", []),
                            ("source", "Read its complete original.", ["search"]),
                        )
                    ],
                    "rules": [
                        {
                            "key": "complete",
                            "description": "Read the complete issued original.",
                            "enforcement": "check",
                            "target": "source-complete",
                            "explanation": "The native page reader declares complete membership and continuation.",
                        }
                    ],
                },
                "checks": {
                    "coverage": [
                        {
                            "rule_key": "complete",
                            "check_key": "source-complete",
                            "profile_id": "single-original-v1",
                        }
                    ]
                },
                "limits": {
                    "scope": "Read the authorized current source only.",
                    "effects": ["read"],
                    "stop_conditions": ["Stop when a source is unavailable or incomplete."],
                },
                "preparation": {
                    "slots": [
                        {"key": "workspace", "type": "reference", "reference_kind": "workspace"},
                        {"key": "work_id", "type": "string"},
                    ],
                    "resources": [scope],
                    "checks": [
                        {
                            "key": "source-complete",
                            "description": "Read the sole complete original record.",
                            "tool": tools["source"],
                            "pointer": "/complete",
                            "expected": {"kind": "literal", "value": True},
                            "resources": [scope],
                        }
                    ],
                    "slot_arguments": args,
                    "handoffs": [
                        {
                            "source_step": "search",
                            "target_step": "source",
                            "source_tool": tools["search"],
                            "target_tool": tools["source"],
                            "output_pointer": out,
                            "argument_pointer": target,
                        }
                        for out, target in (("/snapshot/scope_id", "/search_command_id"),)
                    ],
                },
            }
        )
    )


def test_normal_one_off_finds_and_reads_company_source_without_publishing_method(
    connection_factory, tmp_path, tenant, instant
):
    runtime, host, p, _model, seed, _upload = installed_company(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        abilities=(default_seed_abilities()[1],),
        knowledge_scopes={"company-files": AccessLabel(tenant_id=tenant)},
    )
    original = commit_evidence(
        host.evidence,
        tenant,
        source="release-plan",
        item="canary",
        locator="jira://company/RELEASE-77",
        content="Falcon release readiness: the canary must stay green for forty-eight hours.",
    )

    class Proposer:
        def select(self, request):
            return WorkflowSelection(status="no_applicable_method")

        def propose(self, request):
            return WorkflowAuthoringProposal(
                kind="draft",
                draft=research_draft(request),
                explanation="Use native discovery and an issued original.",
            )

    policy = WorkflowAuthoringPolicy(
        policy_id="read-only-case",
        version=1,
        provider_object_id=str(seed.company.object_id),
        operators=(
            WorkflowOperator(
                principal_id=str(p.principal_id),
                actor_object_id=str(seed.actor.object_id),
                rights=("author", "use"),
            ),
        ),
        tools=(SEARCH, SOURCE),
        resource_ids=frozenset({"company-files"}),
        profiles=(
            TrustedVerificationProfile(
                profile_id="single-original-v1",
                tool=SOURCE,
                pointer="/complete",
                expected=LiteralValue(value=True),
                semantics="Native pages prove all complete originals in the issued source scope.",
            ),
        ),
        max_model_calls=4,
        max_repairs=1,
        expires_at=instant + timedelta(hours=1),
    )
    service = WorkflowAuthoringService(host, runtime, policy=policy, model=Proposer())
    try:
        started = service.begin(
            p,
            PreparationCommand(
                command_id="read-only-research",
                instruction="Falcon release readiness canary",
                outcome="Find the original release requirement.",
                context=AskPreparationContext(question_run_id="read-only-research"),
            ),
        )
        aid = started["authoring_id"]
        reviewed = service.command(p, aid, command(started, "research-proposal", "advance"))
        assert reviewed["phase"] == "review", reviewed

        class ResearchModel(ProposalWorkModel):
            def next(self, context):
                decision = super().next(context)
                if decision.invocation is not None and decision.invocation.tool == SOURCE:
                    search = next(
                        r
                        for r in reversed(context.frame.results)
                        if r.tool == SEARCH and r.status == "completed"
                    )
                    shown = json.loads(search.data_json)["evidence"]
                    own_inputs = {i.reference for i in context.frame.inputs}
                    selected = next(e for e in shown if e["evidence_id"] not in own_inputs)
                    args = json.loads(decision.invocation.arguments_json)
                    args["source_locator"] = selected["candidate"]["source_locator"]
                    decision = decision.model_copy(
                        update={
                            "invocation": decision.invocation.model_copy(
                                update={"arguments_json": canonical_json(args)}
                            )
                        }
                    )
                return decision

        host.work.runner.model = ResearchModel(
            WorkflowDraft.model_validate_json(canonical_json(reviewed["draft"]))
        )
        accepted = service.command(
            p,
            aid,
            command(reviewed, "research-approval", "approve_trial", values=reviewed["values"]),
        )
        assert accepted["phase"] == "trial", accepted
        for _ in range(8):
            current = host.work.tick(p, accepted["trial_work_id"])
            if current.status == "completed":
                break
        assert current.status == "completed", current.messages
        assert current.request.capability_id is None and current.request.tools == (SEARCH, SOURCE)
        source = next(r for r in current.results if r.tool == SOURCE and r.status == "completed")
        assert KnowledgeSourceOutput.model_validate_json(source.data_json).evidence == (original,)
        assert service.read(p, aid)["method"] is None
        with connection_factory() as conn:
            assert conn.execute(
                "SELECT count(*) FROM semantic_runs.capability_versions"
            ).fetchone()[0] == len(seed.records)
        assert not [r for r in current.results if r.status != "completed"]
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, p)
