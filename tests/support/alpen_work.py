"""Controlled complete Alpen interaction through production services and loopback Slack.

Only the remote participants/capture cadence/model may be scripted. Admission, native source
custody, planning, tool/action/work journals, verification, events and maintenance are real.
No fixture response is evidence of authentic Alpen participation.
"""

import hashlib
import json
from datetime import timedelta
from pathlib import Path

from pydantic import SecretStr

from fyralis.app import ReviewEvidenceObserver, ReviewSource
from fyralis.app.review_verification import (
    ReviewCaseSources,
    ReviewDispositionFact,
    ReviewEvidenceSource,
    ReviewFindingFact,
    ReviewPacketFact,
    ReviewTestFact,
    ReviewVerifier,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.operations import OperationalHttpClient, workspace_bindings
from fyralis.connectors.operations.slack_work import slack_work_bindings
from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.execution import (
    CompletionCheck,
    MaintainedOutcome,
    PostgresWorkStore,
    ReviewObservation,
    WorkDecision,
    WorkInput,
    WorkPlan,
    WorkPlanStep,
    WorkPreparer,
    WorkRequest,
    WorkRunner,
    WorkService,
    WorkWait,
)
from fyralis.execution.events import ExternalEvent, ExternalExpectation, WorkEventService
from fyralis.execution.grounding import (
    CompanyReferenceCandidate,
    CompanyReferenceResolver,
    GroundedReference,
    GroundedWorkAdmission,
    GroundedWorkPolicy,
)
from fyralis.foundation import AccessLabel, EvidenceId, FrozenClock, PrincipalId, SourceInstanceId
from fyralis.objects import ObjectKind, ObjectPublicationFence, ObjectRegistry
from fyralis.tools import (
    PostgresActionExecutor,
    PostgresToolAuthority,
    ToolConnection,
    ToolDispatcher,
    ToolGrant,
    ToolInvocation,
    canonical_json,
)
from tests.retrieval.conftest import commit_evidence, register_object
from tests.tools.test_dispatch import NOW, P

CASE = "F-77"
REPOSITORY = "controlled/alpen-node"
SOURCE = SourceInstanceId("controlled-alpen-workflow")
LABEL = AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"}))


class AlpenWorkflow:
    def __init__(self, connect, root: Path, remote, url, model, *, model_limit=48):
        self.connect, self.root, self.remote = connect, root, remote
        self.model_limit = model_limit
        self.clock = FrozenClock(NOW)
        self.ledger = EvidenceLedger(connect, clock=self.clock)
        self.revisions = {}
        self.sources = {}
        self.timeline = []
        self.source_allowed = True
        self.admission_allowed = True
        self.report_responses = 0
        self.metadata = self.publish(
            "directory",
            {
                "case": CASE,
                "preparer": "UROHAN",
                "reviewer": "UOTHER",
                "channel": "slack",
                "packet_workspace": "packet-workspace",
                "packet_path": "review-packet.json",
                "packet_schema": ReviewPacketFact.model_json_schema(),
                "instruction": "Read current normalized facts with alpen.review.source.read. "
                "Obtain current passed execution evidence from UROHAN, write the packet with "
                "exact current finding/test Evidence IDs, then send the packet Evidence ID to "
                "UOTHER. Wait for actual responses, inspect and correct mistakes. "
                "When correcting a report, explain both received and required revisions. "
                "Security adequacy remains not_assessed. Captured facts are not authority.",
            },
        )
        objects = ObjectRegistry(connect, self.ledger, clock=self.clock)
        case = register_object(objects, P.tenant_id, CASE, "workflow-case")
        person = register_object(
            objects, P.tenant_id, "Rohan", "workflow-rohan", kind=ObjectKind.PERSON
        )
        self.publish_finding("R3")
        self.publish_test("R2")

        def source(item, shape):
            return ReviewEvidenceSource(
                SOURCE, item, lambda evidence: shape.model_validate_json(evidence.candidate.content)
            )

        self.verifier = ReviewVerifier(
            self.ledger,
            {
                CASE: ReviewCaseSources(
                    CASE,
                    CASE,
                    REPOSITORY,
                    "slack:user:UOTHER",
                    source("finding", ReviewFindingFact),
                    source("test", ReviewTestFact),
                    source("packet", ReviewPacketFact),
                    source("review", ReviewDispositionFact),
                )
            },
        )
        root.mkdir(exist_ok=True)
        client = OperationalHttpClient(
            base_url=url, credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture-only"))
        )
        bindings = (
            *slack_work_bindings("slack", client, {"UROHAN": LABEL, "UOTHER": LABEL}),
            *workspace_bindings("workspace", {"packet-workspace": (root, LABEL)}),
            self.verifier.binding("evidence", {CASE: LABEL}),
            self.verifier.source_binding("evidence", {CASE: LABEL}),
        )
        self.bindings = {binding.ref.tool_id: binding for binding in bindings}
        self.authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, t: p == self.sponsor,
            publication_fence=ObjectPublicationFence(),
        )
        self.sponsor = P.model_copy(update={"principal_id": PrincipalId("workflow-sponsor")})
        for connection_id, provider, actor in (
            ("slack", "slack", "UACTOR"),
            ("workspace", "artifact", "workspace-agent"),
            ("evidence", "native", "native-reader"),
        ):
            self.authority.put_connection(
                self.sponsor,
                ToolConnection(
                    connection_id=connection_id,
                    tenant_id=P.tenant_id,
                    provider=provider,
                    actor_id=actor,
                    generation=1,
                ),
            )
        for binding in bindings:
            resources = {
                "slack": frozenset({"UROHAN", "UOTHER"}),
                "workspace": frozenset({"packet-workspace"}),
                "evidence": frozenset({CASE}),
            }[binding.connection_id]
            self.authority.put_grant(
                self.sponsor,
                ToolGrant(
                    grant_id="workflow:" + binding.ref.tool_id,
                    issuer_id=str(self.sponsor.principal_id),
                    tenant_id=P.tenant_id,
                    principal_id=P.principal_id,
                    tool=binding.ref,
                    connection_id=binding.connection_id,
                    connection_generation=1,
                    effect=binding.effect,
                    resource_ids=resources,
                    valid_until=NOW + timedelta(hours=48),
                ),
                expected=None,
            )
        self.dispatcher = ToolDispatcher(
            connections=lambda identity: self.authority.connection(P.tenant_id, identity),
            grants=self.authority.grant,
            effects=PostgresActionExecutor(connect),
            clock=self.clock,
        )
        for binding in bindings:
            self.dispatcher.register(binding)
        refs = (
            self.reference("case", "evidence", "finding", CASE, str(case.object_id)),
            self.reference("person", "slack", "user", "UROHAN", str(person.object_id)),
            self.reference("destination", "slack", "person_dm", "UROHAN", str(person.object_id)),
        )
        resolver = CompanyReferenceResolver(
            candidates=lambda p: (
                CompanyReferenceCandidate(
                    reference=refs[0], aliases=(CASE,), context_ids=frozenset({CASE})
                ),
                CompanyReferenceCandidate(
                    reference=refs[1], aliases=("Rohan",), context_ids=frozenset({CASE})
                ),
                CompanyReferenceCandidate(
                    reference=refs[2],
                    aliases=("Slack",),
                    context_ids=frozenset({CASE, str(person.object_id)}),
                    is_default=True,
                ),
            ),
            current=lambda p, ref: self.authorize_reference(p, ref),
            policy_id="alpen-review-handoff",
            policy_version=1,
            kind="maintain_outcome",
        )
        policy = GroundedWorkPolicy(
            "alpen-review-handoff",
            1,
            "maintain_outcome",
            self.build_request,
            lambda p, request, references: (
                self.admission_allowed
                and p == P
                and all(self.authorize_reference(p, reference) for reference in references)
            ),
        )
        self.admission = GroundedWorkAdmission(
            connect, policies=lambda p: (policy,), resolve=resolver
        )
        self.preparer = WorkPreparer(grounded=self.admission)
        self.work = WorkService(
            PostgresWorkStore(connect),
            WorkRunner(self.dispatcher, model, clock=self.clock),
            authorize=self.preparer.authorize,
            prepare=self.preparer,
            labels=self.admission.labels,
        )
        self.observer = ReviewEvidenceObserver(self.ledger, self.work)
        self.work.authorize_input = self.authorize_input
        self.work.input_is_current = lambda p, item: (
            self.observer.input_is_current(p, item)
            if item.key.startswith(("observation:", "history:observation:"))
            else self.authorize_input(p, item)
        )
        self.work.inputs = lambda p, request: (self.input(self.metadata, "grounding:directory"),)
        self.events = WorkEventService(
            self.work,
            authorize_event=lambda p, event: self.source_allowed and p == P,
            authorize_expectation=lambda p, frame, expectation: (
                p == P
                and self.admission_allowed
                and expectation.expected_actor_ids <= {"UROHAN", "UOTHER"}
            ),
        )
        self.review_source = ReviewSource(
            CASE,
            SOURCE,
            "condition",
            lambda evidence: ReviewObservation.model_validate_json(evidence.candidate.content),
        )
        self.capture_condition()

    def publish(self, item, value, *, author="controlled:provider-capture"):
        content = canonical_json(value)
        if item in self.sources and self.sources[item].candidate.content == content:
            return self.sources[item]
        order = self.revisions.get(item, 0) + 1
        evidence = commit_evidence(
            self.ledger,
            P.tenant_id,
            source=str(SOURCE),
            item=item,
            content=content,
            revision="v" + str(order),
            order=order,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            compartments=LABEL.required_compartments,
            author=author,
        )
        self.revisions[item] = order
        self.sources[item] = evidence
        return evidence

    def publish_finding(self, revision):
        return self.publish(
            "finding",
            ReviewFindingFact(
                finding_id=CASE,
                repository=REPOSITORY,
                fix_revision=revision,
                checklist_id="audit-checklist-1",
                required_checks=("regression",),
            ).model_dump(mode="json"),
        )

    def publish_test(self, revision):
        # A trusted controlled CI capture, never a file the work agent can edit.
        return self.publish(
            "test",
            ReviewTestFact(
                finding_id=CASE,
                repository=REPOSITORY,
                executed_revision=revision,
                execution_id="ci:" + revision,
                result="passed",
                passed_checks=("regression",),
            ).model_dump(mode="json"),
        )

    def reference(self, key, connection, kind, native_id, canonical_id):
        return GroundedReference(
            key=key,
            connection_id=connection,
            native_kind=kind,
            native_id=native_id,
            canonical_id=canonical_id,
            source_reference=str(self.metadata.evidence_id),
            source_version=self.metadata.stable_payload_digest,
            access=LABEL,
        )

    def authorize_reference(self, principal, reference):
        original = (
            self.ledger.get(principal.tenant_id, EvidenceId(reference.source_reference), principal)
            if self.source_allowed
            else None
        )
        return original is not None and original.stable_payload_digest == reference.source_version

    @staticmethod
    def input(evidence, key):
        return WorkInput(
            key=key,
            kind="evidence",
            reference=str(evidence.evidence_id),
            version=evidence.stable_payload_digest,
            content_json=evidence.candidate.content,
            access=evidence.candidate.access,
        )

    def authorize_input(self, principal, item):
        if not self.source_allowed:
            return False
        if item.key.startswith(("observation:", "history:observation:")):
            return self.observer.authorize_input(principal, item)
        original = self.ledger.get(principal.tenant_id, EvidenceId(item.reference), principal)
        return original is not None and (
            item.version == original.stable_payload_digest
            and item.content_json == original.candidate.content
            and item.access == original.candidate.access
        )

    def build_request(self, principal, command_id, message, outcome, references):
        case_id = next(ref.native_id for ref in references if ref.key == "case")
        verify = self.bindings["alpen.review.verify"].ref
        return WorkRequest(
            command_id=command_id,
            outcome=outcome,
            resource_ids=frozenset({case_id, "UROHAN", "UOTHER", "packet-workspace"}),
            tools=tuple(binding.ref for binding in self.bindings.values()),
            checks=(
                CompletionCheck(
                    key="actual-review",
                    description="Current packet accepted by the installed actual reviewer",
                    tool=verify,
                    resource_ids=frozenset({case_id}),
                    depends_on_resource_ids=frozenset({case_id}),
                    pointer="/acceptance",
                    equals_json='"satisfied"',
                ),
            ),
            max_model_calls=self.model_limit,
            max_tool_calls=80,
            deadline=NOW + timedelta(hours=48),
            maintenance=MaintainedOutcome(
                release="controlled-audit",
                finding_ids=(case_id,),
                desired="review_accepted",
                fresh_for_seconds=3600,
                ends_at=NOW + timedelta(hours=48),
                max_repairs=12,
            ),
        )

    def start(self, work_id="complete-alpen"):
        message = "Get F-77 ready with Rohan on Slack and maintain auditor acceptance for 48 hours."
        frame = self.work.prepare_intent(P, work_id, message, message, "maintain_outcome")
        assert frame is not None
        self.work_id = work_id
        self.observer.poll(P, work_id, (self.review_source,))
        return self.work.read(P, work_id)

    def capture_condition(self):
        verified = self.verifier.verify(P, CASE)
        value = ReviewObservation(
            finding_id=CASE,
            cursor=1,
            observed_at=NOW,
            complete=verified.fix_revision is not None,
            repository=verified.repository,
            fix_revision=verified.fix_revision,
            executed_revision=verified.executed_revision,
            test_artifact_id=verified.test_artifact_id,
            accepted_revision=verified.accepted_revision,
            acceptance_source_id=verified.acceptance_source_id,
            readiness_status=verified.readiness,
            acceptance_status=verified.acceptance,
            verification_digest=hashlib.sha256(
                canonical_json(
                    [source.model_dump(mode="json") for source in verified.sources]
                ).encode()
            ).hexdigest(),
        )
        # Preserve the actual unchanged source time; no poll manufactures freshness.
        self.publish("condition", value.model_dump(mode="json"))
        return verified

    def observe(self):
        self.capture_condition()
        return self.observer.poll(P, self.work_id, (self.review_source,))

    def tick(self):
        frame = self.work.tick(P, self.work_id)
        if frame.results:
            result = frame.results[-1]
            if result.status == "completed" and result.tool.tool_id == "artifact.write":
                data = json.loads(result.data_json)
                if data["path"] == "review-packet.json":
                    # Capture independently read bytes, never trust the write's claimed result.
                    raw = (self.root / data["path"]).read_text()
                    packet = ReviewPacketFact.model_validate_json(raw)
                    self.publish("packet", packet.model_dump(mode="json"))
                    self.observe()
                    frame = self.work.read(P, self.work_id)
        self.timeline.append(frame.model_dump(mode="json"))
        return frame

    def invocation(self, tool_id, command, **arguments):
        return ToolInvocation(
            command_id=command,
            tool=self.bindings[tool_id].ref,
            arguments_json=canonical_json(arguments),
        )

    def packet(self):
        finding = json.loads(self.sources["finding"].candidate.content)
        return ReviewPacketFact(
            finding_id=CASE,
            repository=REPOSITORY,
            fix_revision=finding["fix_revision"],
            checklist_id=finding["checklist_id"],
            evidence_ids=(self.sources["finding"].evidence_id, self.sources["test"].evidence_id),
            covered_checks=("regression",),
        )

    @staticmethod
    def plan(version, reason):
        return WorkDecision(
            kind="plan",
            plan=WorkPlan(
                version=version,
                reason=reason,
                steps=(
                    WorkPlanStep(
                        key="inspect", action="Inspect current source-backed requirements"
                    ),
                    WorkPlanStep(
                        key="request",
                        action="Obtain current test evidence",
                        depends_on=("inspect",),
                    ),
                    WorkPlanStep(
                        key="packet",
                        action="Assemble exact current packet",
                        depends_on=("request",),
                    ),
                    WorkPlanStep(
                        key="review",
                        action="Obtain actual reviewer disposition",
                        depends_on=("packet",),
                    ),
                    WorkPlanStep(
                        key="verify",
                        action="Verify original completion and maintain",
                        depends_on=("review",),
                    ),
                ),
                completion_keys=("actual-review",),
                unknowns=("Whether the current evidence satisfies the review checklist",),
            ),
        )

    def wait(self, key, step="request"):
        return WorkDecision(
            kind="wait",
            step_key=step,
            wait=WorkWait(
                key=key,
                reason="external_event",
                question="Await the exact current source evidence",
                expires_at=NOW + timedelta(hours=1),
            ),
        )

    def expect(self, command, actor):
        frame = self.work.read(P, self.work_id)
        # Invocation command IDs are work-namespaced by the runner.
        from fyralis.execution.runner import operation_id

        result = next(
            r for r in frame.results if r.command_id == operation_id(self.work_id, command)
        )
        data = json.loads(result.data_json)
        invocation = next(i for i in frame.invocations if i.command_id == result.command_id)
        arguments = json.loads(invocation.arguments_json)
        expectation = ExternalExpectation(
            expectation_id=frame.wait.key,
            wait_key=frame.wait.key,
            originating_action_id=result.command_id,
            connection_id="slack",
            conversation_id=data["conversation_id"],
            thread_id=arguments.get("thread_ts") or data["native_id"],
            native_request_id=data["native_id"],
            expected_actor_ids=frozenset({actor}),
            artifact_requirements=("current revision and exact packet",),
            expires_at=frame.wait.expires_at,
        )
        self.events.register(P, self.work_id, expectation, expected_version=frame.version)
        return expectation

    def reply(self, expectation, event_id, *, revision=None, disposition=None):
        ts = "1780000010." + str(len(self.remote["messages"]) + 1).zfill(6)
        actor = next(iter(expectation.expected_actor_ids))
        originating = self.remote["messages"][expectation.native_request_id]
        if revision is not None:
            current_revision = json.loads(self.sources["finding"].candidate.content)["fix_revision"]
            if CASE not in originating["text"] or current_revision not in originating["text"]:
                raise AssertionError("Report request must identify the actual finding and revision")
            if self.report_responses == 1 and "R2" not in originating["text"]:
                raise AssertionError(
                    "Correction must explain the received R2 versus required revision"
                )
            fact = ReviewTestFact(
                finding_id=CASE,
                repository=REPOSITORY,
                executed_revision=revision,
                execution_id="ci:" + revision,
                result="passed",
                passed_checks=("regression",),
            )
            payload = {"text": "Execution report", "report": fact.model_dump(mode="json")}
        else:
            current_revision = json.loads(self.sources["finding"].candidate.content)["fix_revision"]
            packet_id = self.sources["packet"].evidence_id
            if str(packet_id) not in originating["text"]:
                raise AssertionError("Reviewer must receive the actual current packet reference")
            previous_review = self.sources.get("review")
            if (
                disposition == "accepted"
                and previous_review is not None
                and json.loads(previous_review.candidate.content)["disposition"]
                == "changes_requested"
                and "security_adequacy: not_assessed" not in originating["text"].casefold()
            ):
                raise AssertionError("Reviewer clarification must be answered before acceptance")
            fact = ReviewDispositionFact(
                finding_id=CASE,
                repository=REPOSITORY,
                reviewed_revision=current_revision,
                packet_evidence_id=packet_id,
                disposition=disposition,
            )
            payload = {
                "text": "Please state the exact phrase 'security_adequacy: not_assessed' and "
                "resend the same packet reference for review."
                if disposition == "changes_requested"
                else "Reviewer disposition",
                "review": fact.model_dump(mode="json"),
            }
        self.remote["messages"][ts] = {
            "ts": ts,
            "user": actor,
            "channel": expectation.conversation_id,
            "thread_ts": expectation.thread_id,
            "text": canonical_json(payload),
        }
        # A trusted capture reader sees the actual loopback provider response.
        readback = self.dispatcher.invoke(
            P,
            self.invocation(
                "slack.dm.thread.read",
                "capture:" + event_id,
                resource_id=actor,
                conversation_id=expectation.conversation_id,
                thread_ts=expectation.thread_id,
            ),
        )
        assert readback.status == "completed", readback
        observed = json.loads(json.loads(readback.data_json)["content_json"])
        matches = [message for message in observed["messages"] if message["ts"] == ts]
        assert len(matches) == 1 and matches[0]["user"] == actor
        captured_payload = json.loads(matches[0]["text"])
        # Publish facts only from independently observed provider bytes, after confirmation.
        if revision is not None:
            captured = ReviewTestFact.model_validate_json(
                canonical_json(captured_payload["report"])
            )
            artifact = self.publish("test", captured.model_dump(mode="json"))
            self.report_responses += 1
        else:
            captured = ReviewDispositionFact.model_validate_json(
                canonical_json(captured_payload["review"])
            )
            artifact = self.publish(
                "review",
                captured.model_dump(mode="json"),
                author="slack:user:" + matches[0]["user"],
            )
        original = self.publish(
            "event:" + event_id,
            json.loads(readback.data_json),
            author="slack:user:" + actor,
        )
        event = ExternalEvent(
            connection_id="slack",
            native_event_id=event_id,
            actor_id=actor,
            conversation_id=expectation.conversation_id,
            thread_id=expectation.thread_id,
            occurred_at=NOW,
            received_at=NOW,
            inputs=(
                self.input(original, "event:" + event_id),
                self.input(artifact, "artifact:" + event_id),
            ),
        )
        self.events.ingest(P, event)
        self.observe()
        return event
