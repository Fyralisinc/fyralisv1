"""Alpen's saved incident through ordinary Goal, authoring, Work and approvals.

Semantic choices below are scripted native controls. The replay executes real Go,
RPC, Loki and Grafana; the reference edits must never enter a real-model request.
"""

import difflib
import hashlib
import json
import tarfile
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from pydantic import Field

from fyralis.app import compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
from fyralis.execution import CompanyReferenceCandidate, GroundedReference, PreparationAuthority
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.execution.workflow_authoring import (
    TrustedVerificationProfile,
    WorkflowCheckCoverage,
    WorkflowDraft,
    WorkflowStep,
)
from fyralis.foundation import AccessLabel, Contract, RunId, SystemClock
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    AuthorityBinding,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalNextAction,
    GoalNextAnswer,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment
from fyralis.semantic_loop.goal_outcomes import (
    GoalExpectationDraft,
    GoalOutcomeAnswer,
    GoalOutcomeLayer,
)
from fyralis.tools import (
    ToolBinding,
    ToolInvocation,
    ToolRef,
    ToolRejected,
    ToolResource,
    canonical_json,
)
from fyralis.tools.reconciliation import ConfirmedReadback, UnknownReadback
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.support.alpen_alerting_runtime import MUTABLE, LocalReplay, revision
from tests.support.goal_work_loop import WorldModel

READ = ToolRef(tool_id="alpen.inspect_source", version=1)
PREPARE = ToolRef(tool_id="alpen.prepare_patch", version=1)
PATCH = ToolRef(tool_id="alpen.patch_source", version=1)
VERIFY = ToolRef(tool_id="alpen.replay_incident", version=1)
GOAL = (
    "Restore reliable error alerting in the isolated replay of Alpen "
    "STR-4366 while preserving healthy RPC traffic."
)


class Scope(Contract):
    resource_id: str
    work_id: str


class Inspect(Scope):
    path: Literal[
        "common/errors.go", "erpc/networks.go", "erpc/projects.go", "erpc/http_server.go", "go.mod"
    ] = "erpc/networks.go"
    needle: str = "filterMethodEligible"
    lines: int = Field(default=70, ge=10, le=100)
    start_line: int | None = Field(default=None, ge=1, exclude_if=lambda value: value is None)


class Edit(Contract):
    path: Literal["common/errors.go", "erpc/networks.go", "erpc/projects.go", "erpc/http_server.go"]
    before: str = Field(min_length=1, max_length=24000)
    after: str = Field(max_length=24000)


class Patch(Scope):
    source_revision: str
    edits: tuple[Edit, ...] = Field(min_length=1, max_length=16)


class PreparedPatch(Contract):
    ready: bool = True
    patch: Patch


class Source(Contract):
    done: bool = True
    source_revision: str
    path: str = ""
    first_line: int = 1
    text: str = ""
    next_line: int | None = Field(default=None, exclude_if=lambda value: value is None)


class Measurement(Contract):
    done: bool = True
    goal_met: bool
    source_revision: str
    run_id: str
    build_ok: bool
    rpc_ok: bool = False
    elapsed_ms: float | None = None
    log_bytes: int | None = None
    alert_delivered: bool = False
    query_status: int | None = None
    feedback: str | None = None


class AlertWorld:
    def __init__(self, root, assets):
        self.root, self.assets = Path(root).resolve(), Path(assets).resolve()
        self.path = self.root / "world.json"
        self.checkout = self.root / "workspace/alpen-source"
        self.replay = LocalReplay(assets, self.root / "native-replay")
        self.runtime = self.principal = None

    def config(self):
        return json.loads(self.path.read_text())

    def save(self, value):
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(canonical_json(value))
        temporary.replace(self.path)

    def effects(self):
        return self.config()["effects"]

    def measure(self):
        cfg = self.config()
        measured = Measurement.model_validate_json(canonical_json(cfg["measurement"]))
        return (
            0 if measured.goal_met and measured.source_revision == revision(self.checkout) else 1,
            1,
        )

    def publish(self, clock):
        cfg = self.config()
        measurement = Measurement.model_validate_json(canonical_json(cfg["measurement"]))
        assert measurement.source_revision == revision(self.checkout), (
            "Independent observation is stale"
        )
        digest = hashlib.sha256(measurement.model_dump_json().encode()).hexdigest()
        ledger, p = self.runtime.evidence, self.principal
        head = ledger.head(p.tenant_id, "alpen-local-observations", digest)
        if head is not None:
            value = ledger.get(p.tenant_id, head.evidence_id, p)
            if value is None:
                raise PermissionError("The original local observation is no longer readable")
            return value
        return commit_evidence(
            ledger,
            p.tenant_id,
            source="alpen-local-observations",
            item=digest,
            content="Alpen local observation: "
            + canonical_json(
                {
                    "sequence": len(cfg["effects"]),
                    "observation": measurement.model_dump(mode="json"),
                    "scope": (
                        "Local representative replay; production is not connected or qualified."
                    ),
                }
            ),
        )

    def validate_patch(self, args):
        if args.source_revision != revision(self.checkout):
            raise ToolRejected(
                "source_changed",
                (
                    "Inspect the current source; submit a new explicitly approved patch "
                    "with its current source_revision."
                ),
            )
        replacements = {}
        for edit in args.edits:
            if edit.path not in MUTABLE:
                raise ToolRejected(
                    "outside_scope",
                    "Only the four declared Go files in the isolated checkout may change.",
                )
            path = self.checkout / edit.path
            if path.is_symlink() or any(
                p.is_symlink() for p in path.parents if p != self.checkout.parent
            ):
                raise ToolRejected(
                    "outside_scope", "Source must be a regular file in this checkout."
                )
            text = replacements.get(edit.path, path.read_text())
            if text.count(edit.before) != 1:
                raise ToolRejected(
                    "patch_context_invalid",
                    (
                        "Inspect this file and provide one unique exact before fragment. No "
                        "source was changed."
                    ),
                )
            replacements[edit.path] = text.replace(edit.before, edit.after, 1)
        return replacements

    def patch(self, ctx, args):
        replacements = self.validate_patch(args)
        cfg = self.config()
        # The native executor owns uncertainty. Reconciliation below never repeats writes.
        for name, text in replacements.items():
            path = self.checkout / name
            temporary = path.with_suffix(".go.pending")
            temporary.write_text(text)
            temporary.replace(path)
        after = revision(self.checkout)
        cfg["effects"].append(
            {
                "command_id": ctx.command_id,
                "arguments": args.model_dump(mode="json"),
                "source_revision": after,
            }
        )
        self.save(cfg)
        return Source(source_revision=after)

    def inspect(self, ctx, args):
        if args.path not in (*MUTABLE, "go.mod"):
            raise ToolRejected(
                "outside_scope", "Inspect only the four declared Go files or go.mod."
            )
        source_revision = revision(self.checkout)
        path = self.checkout / args.path
        if path.resolve() != path:
            raise ToolRejected(
                "outside_scope", "Source must be a regular owned path, not a symlink."
            )
        text = path.read_text().splitlines()
        found = next((i for i, line in enumerate(text) if args.needle in line), None)
        if found is None and args.start_line is None:
            return Source(
                source_revision=source_revision,
                path=args.path,
                text="No matching source line. Refine needle; no source changed.",
            )
        first = args.start_line - 1 if args.start_line is not None else max(0, found - 20)
        if first >= len(text):
            raise ToolRejected("line_unavailable", "Choose a source line within this file.")
        end = min(len(text), first + args.lines)
        return Source(
            source_revision=source_revision,
            path=args.path,
            first_line=first + 1,
            text="\n".join(text[first:end]),
            next_line=end + 1 if end < len(text) else None,
        )

    def prepare_patch(self, ctx, args):
        self.validate_patch(args)
        return PreparedPatch(patch=args)

    def verify(self, ctx, args):
        name = "check-" + hashlib.sha256(ctx.command_id.encode()).hexdigest()[:16]
        result_file = self.replay.output / (name + "-measurement.json")
        if result_file.exists():
            raw = json.loads(result_file.read_text())
            assert raw["source_revision"] == revision(self.checkout), (
                "Check command already belongs to an earlier source revision"
            )
        else:
            raw = self.replay.evaluate(self.checkout, name)
        if raw.get("feedback") is not None and not isinstance(raw["feedback"], str):
            raw["feedback"] = canonical_json(raw["feedback"])
        result = Measurement.model_validate_json(canonical_json(raw))
        cfg = self.config()
        cfg["measurement"] = result.model_dump(mode="json")
        self.save(cfg)
        return result


def bindings(world, cid, tenant):
    def resources(ctx, args):
        if args.resource_id != "company-files":
            raise ToolRejected("outside_scope", "Use the isolated company-files workspace.")
        return (
            ToolResource(
                connection_id=cid,
                resource_id="company-files",
                role="target" if isinstance(args, Patch) else "input",
                label=AccessLabel(tenant_id=tenant),
            ),
        )

    def reconcile(ctx, args):
        effect = next((x for x in world.effects() if x["command_id"] == ctx.command_id), None)
        if (
            effect
            and effect["arguments"] == args.model_dump(mode="json")
            and effect["source_revision"] == revision(world.checkout)
        ):
            return ConfirmedReadback(Source(source_revision=effect["source_revision"]))
        return UnknownReadback()

    return (
        ToolBinding(
            READ,
            "Inspect local Go source by substring or start_line; "
            "follow next_line for continuation.",
            "read",
            cid,
            Inspect,
            Source,
            resources,
            world.inspect,
        ),
        ToolBinding(
            PATCH,
            (
                "Apply exact before/after fragments to four isolated Go files after "
                "exact owner approval."
            ),
            "write",
            cid,
            Patch,
            Source,
            resources,
            world.patch,
            reconcile=reconcile,
        ),
        ToolBinding(
            VERIFY,
            (
                "Build Go offline and run real RPC/Loki/Grafana replay. done means "
                "measured; goal_met reports acceptance."
            ),
            "read",
            cid,
            Scope,
            Measurement,
            resources,
            world.verify,
        ),
        ToolBinding(
            PREPARE,
            "Prepare a reviewable exact patch for the current four-file source revision "
            "without writing. Validates unique fragments; "
            "does not approve, apply or prove recovery.",
            "read",
            cid,
            Patch,
            PreparedPatch,
            lambda ctx, args: (
                (
                    ToolResource(
                        connection_id=cid,
                        resource_id="company-files",
                        role="input",
                        label=AccessLabel(tenant_id=tenant),
                    ),
                )
                if args.resource_id == "company-files"
                else resources(ctx, args)
            ),
            world.prepare_patch,
        ),
    )


def reference_edits(assets, *, second=False):
    """Native control only. This reference is never returned by an operational tool."""
    edits = []
    for name in MUTABLE[2:] if second else MUTABLE[:2]:
        before = (Path(assets) / "reference-working" / name).read_text().splitlines(True)
        after = (Path(assets) / "reference-corrected" / name).read_text().splitlines(True)
        groups = list(difflib.SequenceMatcher(a=before, b=after).get_grouped_opcodes(3))
        for group in groups:
            a, b = group[0], group[-1]
            edits.append(
                Edit(
                    path=name,
                    before="".join(before[a[1] : b[2]]),
                    after="".join(after[a[3] : b[4]]),
                )
            )
    return tuple(edits)


class NativeController(WorldModel):
    def __init__(self, world):
        super().__init__()
        self.world = world

    def deliberate(self, request):
        self.requests.append(request)
        visible = [
            *request.context.visible_evidence,
            *(e for r in request.search_results for e in r.results.visible_evidence),
        ]
        sources = [
            (e, json.loads(e.content.removeprefix("Alpen local observation: ")))
            for e in visible
            if e.content.startswith("Alpen local observation: ")
        ]
        source, observed = max(sources, key=lambda pair: pair[1]["sequence"])
        achieved = observed["observation"]["goal_met"]
        basis = (source.handle,)
        gap = next_answer = outcome = None
        if request.goal_outcome_context is not None:
            outcome = GoalOutcomeAnswer(
                execution_outcome="completed",
                execution_summary=(
                    "The exact approved source edit and real local experiment completed."
                ),
                execution_basis=basis,
                immediate_effect=GoalOutcomeLayer(
                    status="supported",
                    summary="The source was compiled and its local effects measured.",
                    basis_evidence=basis,
                ),
                parent_effect=GoalOutcomeLayer(
                    status="supported" if achieved else "not_supported",
                    summary="All local alerting acceptance checks pass."
                    if achieved
                    else "The real-error alert is still lost under the fixed log replay.",
                    basis_evidence=basis,
                ),
                observation_sufficiency=(
                    "Same 30-request replay, query, 32KiB limit and real injected error."
                ),
                concurrent_changes="One scoped writer in the isolated public-source checkout.",
                disposition="settle",
                disposition_reason=(
                    "Independent local measurements establish the remaining Goal gap."
                ),
            )
        elif request.goal_next_context is not None:
            second = len(self.world.effects()) > 0
            next_answer = GoalNextAnswer(
                status="ready",
                recommendation=GoalNextAction(
                    statement=(
                        "Consolidate ignored-method failure logging and measure alert recovery."
                    )
                    if second
                    else (
                        "Short-circuit requests excluded by all upstreams and measure local "
                        "alerting."
                    ),
                    intended_effect=(
                        "Restore the real-error alert under the same replay while retaining "
                        "healthy RPC."
                    ),
                    rationale=(
                        "The latest native observations establish the unresolved local failure."
                    ),
                    constraints=(
                        "Only the four local Go files. Exact synthetic release-owner approval "
                        "before every write. No deployment, accounts or alert-rule changes."
                    ),
                    subject_handles=(),
                    state_entry_version_ids=(),
                    capability_entry_version_ids=(),
                    basis_evidence=basis,
                    expectation=GoalExpectationDraft(
                        parent_effect=(
                            "The local error alert is delivered and healthy RPC remains functional."
                        ),
                        observation_basis=(
                            "Compile and independently repeat the fixed incident replay."
                        ),
                    ),
                ),
            )
        elif request.allow_goal_gap:
            gap = GoalGapAnswerDetails(
                brief=GoalGapBrief(
                    title="Restore usable testnet alerts",
                    position="Local alerting passes."
                    if achieved
                    else "The fixed local incident replay still fails.",
                    basis_evidence=basis,
                ),
                achievement=GoalAchievementAssessment(
                    status="achieved" if achieved else "not_achieved",
                    rationale=(
                        "Current native RPC/log/alert measurements determine the local Goal result."
                    ),
                    basis_evidence=basis,
                ),
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(text=source.content, factual=True, citation_handles=basis),
                    ),
                    coverage_statement="Scripted choices; real native effects and observations.",
                    goal_gap=gap,
                    goal_next=next_answer,
                    goal_outcome=outcome,
                ),
            )
        )

    def propose(self, request):
        proposal = super().propose(request)
        draft = proposal.draft
        changes = dict(
            digest="",
            method=draft.method.model_copy(
                update={
                    "steps": (
                        WorkflowStep(
                            key="inspect",
                            action="Read current source and its revision.",
                            tools=(READ,),
                        ),
                        WorkflowStep(
                            key="patch",
                            action="Apply the exact approved local source edit.",
                            tools=(PATCH,),
                            depends_on=("inspect",),
                        ),
                        WorkflowStep(
                            key="verify",
                            action="Build and measure the real incident replay.",
                            tools=(VERIFY,),
                            depends_on=("patch",),
                        ),
                    )
                }
            ),
            preparation=draft.preparation.model_copy(
                update={
                    "checks": tuple(
                        c.model_copy(update={"tool": VERIFY}) for c in draft.preparation.checks
                    )
                }
            ),
            checks=draft.checks.model_copy(
                update={
                    "coverage": (
                        WorkflowCheckCoverage(
                            rule_key="verified", check_key="done", profile_id="alpen-measured"
                        ),
                    )
                }
            ),
        )
        return proposal.model_copy(
            update={
                "draft": WorkflowDraft.model_validate_json(
                    draft.model_copy(update=changes).model_dump_json()
                )
            }
        )

    def next(self, context):
        self.decisions.append(context)
        frame = context.frame
        if not frame.plan_history:
            from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep

            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason=frame.request.outcome,
                    steps=tuple(
                        WorkPlanStep(
                            key=b.key,
                            action=b.key,
                            depends_on=(frame.request.step_bindings[i - 1].key,) if i else (),
                        )
                        for i, b in enumerate(frame.request.step_bindings)
                    ),
                    completion_keys=("done",),
                    unknowns=(),
                ),
            )
        from fyralis.execution import WorkDecision

        for b in frame.request.step_bindings:
            tool = b.tools[0]
            if any(r.tool == tool and r.status == "completed" for r in frame.results):
                continue
            args = dict(resource_id="company-files", work_id=frame.request.command_id)
            if tool == PATCH:
                read = next(r for r in frame.results if r.tool == READ)
                args.update(
                    source_revision=json.loads(read.data_json)["source_revision"],
                    edits=[
                        e.model_dump(mode="json")
                        for e in reference_edits(
                            self.world.assets, second=bool(self.world.effects())
                        )
                    ],
                )
            return WorkDecision(
                kind="invoke",
                step_key=b.key,
                invocation=ToolInvocation(
                    command_id="execute-" + b.key, tool=tool, arguments_json=canonical_json(args)
                ),
            )
        return WorkDecision(
            kind="complete",
            evidence_commands=tuple(r.command_id for r in frame.results if r.tool == VERIFY),
        )


def install(
    connect,
    root,
    tenant,
    assets,
    *,
    model=None,
    work_model=None,
    proposer=None,
    clock=None,
    reopen=None,
    provider_free=True,
    gate=None,
    authority_deadline=None,
    admit=True,
    controller_factory=NativeController,
    world_factory=AlertWorld,
):
    root, assets = Path(root), Path(assets)
    root.mkdir(parents=True, exist_ok=True)
    world = world_factory(root, assets)
    controller = controller_factory(world)
    model, work_model, proposer = (
        model or controller,
        work_model or controller,
        proposer or controller,
    )
    clock = clock or SystemClock()
    instant = clock.now()
    p = principal(tenant)
    if reopen is None:
        basic = compose_runtime(connect, model, clock=clock)
        company = register_object(
            basic.objects,
            tenant,
            "Alpen local replay",
            "alpen-company",
            kind=ObjectKind.ORGANIZATION,
        )
        actor = register_object(
            basic.objects, tenant, "Local operator", "alpen-operator", kind=ObjectKind.PERSON
        )
        bob = register_object(
            basic.objects,
            tenant,
            "Synthetic release approver",
            "alpen-approver",
            kind=ObjectKind.PERSON,
        )
        saved = json.loads((assets / "alpen-original.json").read_text())
        original = commit_evidence(
            basic.evidence,
            tenant,
            source="alpen-saved-incident",
            item="STR-4366",
            content=saved["content"],
            attributes=(("original_evidence_id", saved["evidence_id"]),),
        )
        policy_source = commit_evidence(
            basic.evidence,
            tenant,
            source="alpen-local-policy",
            item="scope",
            content=(
                "Isolated replay only. Synthetic release approver must approve every "
                "exact source write. Only common/errors.go, erpc/networks.go, "
                "erpc/projects.go, erpc/http_server.go may change. Keep fixed replay "
                "load, alert expression and query budget. Retain one concise failure "
                "explanation and healthy routing. No company connection, deployment, "
                "delivery or real release approval is authorized."
            ),
        )
        seed = SimpleNamespace(
            company=company, actor=actor, sources=(original.evidence_id, policy_source.evidence_id)
        )
        workspace = root / "workspace"
        workspace.mkdir()
        archive = assets / "erpc-source.tar.gz"
        assert (
            hashlib.sha256(archive.read_bytes()).hexdigest()
            == json.loads((assets / "erpc-source-pin.json").read_text())["sha256"]
        )
        with tarfile.open(archive) as tar:
            tar.extractall(workspace, filter="data")
        extracted = next(workspace.glob("erpc-*"))
        extracted.rename(world.checkout)
        pinned = json.loads((assets / "native-replay-proof.json").read_text())
        for name in MUTABLE:
            assert (
                hashlib.sha256((world.checkout / name).read_bytes()).hexdigest()
                == pinned["sha256"]["reference-working/" + name]
            )
        base = json.loads((assets / "probe-source-baseline/result.json").read_text())
        flood = json.loads((assets / "alerts-flooded-v5/result.json").read_text())
        rpc_ok = (
            base["ignored"]["elapsed_ms"] < 500
            and base["ignored_log_bytes"] < 512
            and base["ignored"]["body"]["error"]["code"] == -32601
        )
        alert_ok = flood["real_fault_alerts"] > 0 and flood["loki_query"]["status"] == 200
        measurement = Measurement(
            goal_met=rpc_ok and alert_ok,
            source_revision=revision(world.checkout),
            run_id="pinned-baseline",
            build_ok=True,
            rpc_ok=rpc_ok,
            elapsed_ms=base["ignored"]["elapsed_ms"],
            log_bytes=base["ignored_log_bytes"],
            alert_delivered=flood["real_fault_alerts"] > 0,
            query_status=flood["loki_query"]["status"],
            feedback="Reused matching pinned-source baseline and actual fixed flood receipts.",
        )
        world.save(
            dict(
                effects=[],
                measurement=measurement.model_dump(mode="json"),
                admitted_at=instant.isoformat(),
            )
        )
    else:
        seed, bob = reopen["seed"], reopen["bob"]
        instant = datetime.fromisoformat(world.config()["admitted_at"])
    policy = WorkflowAuthoringPolicy(
        policy_id="alpen-local",
        version=3,
        provider_object_id=str(seed.company.object_id),
        operators=(
            WorkflowOperator(
                principal_id=str(p.principal_id),
                actor_object_id=str(seed.actor.object_id),
                rights=("author",),
            ),
        ),
        tools=(READ, PATCH, VERIFY, PREPARE),
        resource_ids=frozenset({"company-files"}),
        profiles=(
            TrustedVerificationProfile(
                profile_id="alpen-measured",
                tool=VERIFY,
                pointer="/done",
                semantics=(
                    "Compile the exact local source and record the fixed real incident "
                    "experiment. done does not assert Goal achievement; goal_met and "
                    "observations establish that separately."
                ),
            ),
            TrustedVerificationProfile(
                profile_id="alpen-inspected",
                tool=READ,
                pointer="/done",
                semantics=(
                    "Complete one bounded source inspection in the isolated checkout. "
                    "The returned source revision, path and text record that inspection; "
                    "a missing substring is an explicit negative result. This does not "
                    "assert a source edit, a compiled repair, alert recovery or Goal achievement."
                ),
            ),
            TrustedVerificationProfile(
                profile_id="alpen-prepared",
                tool=PREPARE,
                pointer="/ready",
                semantics=(
                    "Return an exact patch proposal whose fragments apply uniquely to the "
                    "current permitted source revision, without source writes. This is a "
                    "reviewable proposal; it establishes no approval, build or Goal achievement."
                ),
            ),
        ),
        expires_at=authority_deadline or instant + timedelta(hours=2),
    )

    def candidates(who):
        value = host.evidence.get(tenant, seed.sources[0], who)
        if value is None:
            return ()
        return (
            CompanyReferenceCandidate(
                reference=GroundedReference(
                    key="workspace",
                    connection_id=host.connection_id,
                    native_kind="workspace",
                    native_id="company-files",
                    canonical_id=str(seed.company.object_id),
                    source_reference=str(value.evidence_id),
                    source_version=value.stable_payload_digest,
                    access=value.candidate.access,
                ),
                aliases=("Alpen local source",),
                is_default=True,
            ),
        )

    def authorized(who, ref):
        from fyralis.foundation import EvidenceId

        value = host.evidence.get(tenant, EvidenceId(ref.source_reference), who)
        return value is not None and value.stable_payload_digest == ref.source_version

    host = CompanyWorkInstallation(
        connect,
        tenant_id=tenant,
        model=work_model,
        workspaces={"company-files": (root / "workspace", AccessLabel(tenant_id=tenant))},
        workflow_authoring_model=proposer,
        workflow_authoring_policy=policy,
        goal_completion_scope="company-files",
        pursuit_gate=gate,
        pursuit_provider_free=provider_free,
        authority=lambda who, command: PreparationAuthority(
            "alpen-local",
            1,
            tuple(b.ref for b in host.bindings),
            frozenset({"company-files"}),
            40,
            32,
            instant + timedelta(hours=2),
        ),
        references=NativeSlotResolver(candidates=candidates, current=authorized),
        reference_authorized=authorized,
        authorize_binding=lambda who, b: who == p,
        can_manage=lambda who, t: who == p and t == tenant,
        modules=(lambda cid, store: bindings(world, cid, tenant),),
        clock=clock,
    )
    runtime = compose_runtime(
        connect,
        model,
        clock=clock,
        company_work_installation=host,
        demonstration_authorizer=lambda who, owner: GoalDeclarationGrant(
            actor_object_id=seed.actor.object_id
        ),
    )
    world.runtime, world.principal = runtime, p
    runtime.goal_declarations._authorizer = lambda who, owner: (
        GoalDeclarationGrant(actor_object_id=seed.actor.object_id) if who == p else None
    )
    runtime.goal_gaps._authorizer = runtime.goal_gaps._reader_authorizer = lambda who, g: who == p
    runtime.goal_next._authorizer = runtime.goal_next._inquiry_authorizer = (
        runtime.goal_outcomes._authorizer
    ) = lambda who, g: who == p
    runtime.decision_service._authorizer = lambda who, g: who == p
    service = host.goal_completion
    if reopen is None:
        host.grant_local_tools(p, (p,), valid_until=instant + timedelta(hours=2))
        goal = runtime.goal_declarations.create(
            p,
            CreateGoalRequest(
                command_id="alpen-alerting-goal",
                owner_object_id=seed.company.object_id,
                desired_state=GOAL,
            ),
        ).goal
        runtime.authority_bindings.write(
            tenant,
            p,
            runtime.retrieval.freeze_snapshot(tenant, p, RunId("alpen-approval")),
            command_id="alpen-approval",
            expected_version=0,
            binding=AuthorityBinding(
                binding_id="alpen-approval",
                subject_object_id=bob.object_id,
                scope="approval",
                target_goal_ids=(goal.goal_id,),
                rationale="Exact synthetic approval for local edits only.",
                basis_evidence_ids=(seed.sources[1],),
            ),
        )
    else:
        goal = runtime.goal_gaps.read_goal(p, reopen["goal_id"])
    host.goal_completion_approvals = {PATCH.tool_id: "alpen-approval"}
    state = (
        service.read_pursuit(p, reopen["pursuit_id"])
        if reopen
        else service.start_pursuit(
            p, "complete-alpen-alerting", "Complete this local Goal.", goal.goal_id, goal.version_id
        )
        if admit
        else None
    )
    if reopen is None and state is not None:
        observed = world.publish(clock)
        service.supply_pursuit_sources(
            p,
            state.pursuit_id,
            command_id="alpen-baseline",
            evidence_ids=(*seed.sources, observed.evidence_id),
        )
    return runtime, host, p, goal, service, state, world, bob, seed
