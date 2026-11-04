"""Exact failed-canary inputs; authored repair outputs with all providers forbidden."""

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from fyralis.foundation import RunId
from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityEpisode,
    CapabilityGrounding,
    CapabilityHandoff,
    CapabilityPublication,
    CapabilityReference,
    CapabilityStep,
)
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningSeedProposal,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    render_learning_discovery_prompt,
)
from scripts.run_capability_autonomy_alpen import Trial, deny, save
from tests.support.semantic_loop_native_learning_effect import capability_review

PACKET = Path(__file__).parent / "fixtures/alpen-discovery-packet.json"
INCIDENT = "olstev_a82463fed10ac2261bb126135dad104d"
LATER = "olstev_f35a49d46960940a2eaacf3e68ec09a0"


def entries(context):
    return {
        e.entry_version_id: e
        for t in (
            *context.trajectories,
            *(t for r in context.search_rounds for t in r.trajectories),
        )
        for e in t.entries
    }


def ref(context, original_id, clause):
    e = entries(context)["restored:" + original_id + ":1"]
    assert clause in e.statement
    return LearningObservation(entry_version_id=e.entry_version_id, quote=clause)


def partial_publication(context):
    owner = next(o.object_id for o in context.owner_candidates if o.is_company_fallback)
    baseline = ref(
        context,
        INCIDENT,
        "During the September 4 incident, participants found that "
        "release/0.3.0 contained many changes beyond deployed testnet commit d24ebe2.",
    )
    requested = ref(
        context,
        INCIDENT,
        "Others agreed on isolating this fix over the deployed "
        "commit, and infrastructure asked for a separate branch with the fix "
        "cherry-picked so images could be built.",
    )
    condition = ref(
        context,
        INCIDENT,
        "The implementer then said functional-test flakiness would be resolved before doing that.",
    )
    limits = ("Branch creation, image build, deployment and long-term policy are unverified",)
    grounding = CapabilityGrounding(
        basis="reported_action",
        scope="One incident's assessment and agreed branch request",
        observations=(baseline, requested, condition),
        limits=limits,
    )
    first = CapabilityDefinition(
        name="Identify an incident's deployed baseline and release delta",
        outcome="An identified baseline and warning about unrelated release changes",
        inputs=("Current deployed commit and release-branch contents",),
        outputs=("Deployed baseline and unrelated-change warning",),
        unknowns=("No general reliability or automated comparison is established",),
        steps=(
            CapabilityStep(
                key="assess",
                action="Identify deployed baseline and release delta",
                role="Incident participants",
                support=(baseline,),
            ),
        ),
    )
    second = CapabilityDefinition(
        name="Specify and request an isolated hotfix candidate",
        outcome="An agreed, scoped request for an isolated branch",
        inputs=("Identified deployed baseline and required fix",),
        outputs=("Request for a branch with a cherry-picked fix",),
        conditions=("Resolve reported functional-test flakiness before preparing the branch",),
        exclusions=limits,
        unknowns=("Whether the requested branch was prepared",),
        steps=(
            CapabilityStep(
                key="request",
                action="Agree the isolated approach and request a cherry-picked branch",
                role="Incident participants and infrastructure",
                support=(requested, condition),
            ),
        ),
    )
    macro = CapabilityDefinition(
        name="Prepare an agreed isolated-hotfix build request",
        outcome="A scoped incident-to-build-preparation handoff request",
        inputs=first.inputs,
        outputs=second.outputs,
        conditions=second.conditions,
        exclusions=limits,
        unknowns=("Exact branch and subsequent build/deployment completion",),
        steps=(
            CapabilityStep(
                key="assess",
                action=first.steps[0].action,
                role=first.steps[0].role,
                support=(baseline,),
                component=CapabilityReference(capability_id="new:baseline", version=1),
            ),
            CapabilityStep(
                key="request",
                action=second.steps[0].action,
                role=second.steps[0].role,
                support=(requested, condition),
                component=CapabilityReference(capability_id="new:request", version=1),
            ),
        ),
        handoffs=(
            CapabilityHandoff(
                source_step="assess",
                target_step="request",
                condition="Release branch contains unrelated changes",
                transferred="Deployed baseline for the isolated-fix request",
                support=(baseline, requested),
            ),
        ),
    )
    return CapabilityPublication(
        command_id="partial-incident-map-v2",
        changes=tuple(
            CapabilityChange(
                key=key,
                operation="create",
                provider_object_id=owner,
                definition=definition,
                assessment=grounding,
            )
            for key, definition in (("baseline", first), ("request", second), ("macro", macro))
        ),
    )


class BlockedModel:
    run_learning_pass_with_tools = staticmethod(deny)
    discover_learning = staticmethod(deny)
    test_learning_hypothesis = staticmethod(deny)


class PartialModel:
    def __init__(self, directory, later=False):
        self.directory, self.later = directory, later
        self.calls = 0

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        self.calls += 1
        save(self.directory / "discovery.json", request.model_dump(mode="json"))
        (self.directory / "prompt.txt").write_text(render_learning_discovery_prompt(request))
        prior = None
        question_text = (
            "What does the later Testnet report change in the partial hotfix program?"
            if self.later
            else (
                "What existing incident work supports an isolated hotfix request, and which "
                "promotion handoffs remain unverified?"
            )
        )
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=question_text,
                        why_useful=(
                            "Make supported work usable without treating desired mainnet promotion "
                            "or requested work as completed; keep the remaining handoff inquiry."
                        ),
                        focus_object_ids=tuple(
                            dict.fromkeys(e.object_id for e in request.frontier_entries)
                        ),
                        source_entry_version_ids=tuple(
                            e.entry_version_id for e in request.frontier_entries
                        ),
                        resume_investigation_id=prior.investigation_id if prior else None,
                    ),
                )
            )
        )
        q = prepare(ids[0])
        assert q.current().capability_review_required
        assert q.current().goal_context.goals
        if self.later:
            # Recover the earlier observations through the actual native search path.
            q.search(
                ("September 4 isolated hotfix deployed baseline branch request",),
                "Compare the later report with the original request without assuming "
                "that the same branch or handoff was completed.",
            )
        q.read_capabilities({})
        # Exact original-source delivery, not State-only mechanical admission.
        original_count = 0
        for locator in sorted(
            {
                s.source_locator
                for t in q.current().trajectories
                for e in t.entries
                for s in e.source_metadata
                if s.source_locator
            }
        ):
            offset = 0
            while True:
                page = q.read_source(locator, offset)
                original_count += 1
                if page["next_offset"] is None:
                    break
                offset = page["next_offset"]
        self.original_pages = original_count
        q.explain(
            "The actual incident establishes baseline assessment and an agreed branch "
            "request. It does not establish branch preparation, image build, deployment "
            "or reliable mainnet promotion. Preserve those gaps as an investigation "
            "while recording the supported partial operating description."
        )
        if not self.later:
            publication = partial_publication(q.current())
            q.publish_capabilities(publication.model_dump(mode="json"))
        else:
            macro = next(
                v.record
                for v in q.current().capability_context
                if len(v.record.definition.steps) == 2
            )
            late = ref(
                q.current(),
                LATER,
                "The author said that hotfix was absent from the "
                "release branch and had not been deployed on mainnet, and asked whether "
                "to revert testnet to the release code or update the release and deploy "
                "to mainnet.",
            )
            q.publish_capabilities(
                CapabilityPublication(
                    command_id="later-report",
                    changes=(
                        CapabilityChange(
                            key="episode",
                            operation="episode",
                            capability_id=macro.capability_id,
                            expected_version=macro.version,
                            provider_object_id=macro.provider_object_id,
                            episode=CapabilityEpisode(
                                key="reported-friday-hotfix",
                                summary="A Testnet hotfix is reported; exact linkage to the "
                                "September 4 request is unverified",
                                step_status={"assess": "unknown", "request": "unknown"},
                                support=(late,),
                            ),
                        ),
                    ),
                ).model_dump(mode="json")
            )
        context = q.current()
        support = next(
            r for v in context.capability_context for r in v.record.definition.steps[0].support
        )
        effect = {
            "decision": "investigation",
            "reason": "Supported partial operating understanding is published; exact adopted "
            "branch, executed handoffs and promotion decisions still need original evidence.",
            "observations": [support.model_dump(mode="json")],
            "next_needed": "Find the actual branch/commit and engineering-to-infrastructure "
            "handoff trace; verify its relation to the reported hotfix and mainnet decision.",
            "related_entry_version_ids": [],
        }
        if self.later:
            effect = {
                "decision": "no_candidate",
                "reason": "The reported hotfix updates a capability episode, without proving "
                "the original branch request was completed. Keep the earlier inquiry open; "
                "no new scientific conclusion or duplicate inquiry is warranted.",
            }
        else:
            effect["novelty_reason"] = (
                "No equivalent issued inquiry covers this specific "
                "unknown handoff trace; partial descriptive programs do not answer it."
            )
        # Native decoder gives actionable feedback, then accepts the corrected original effect.
        output, issues = decode_learning_effect({"result": effect}, context)
        assert output is None and issues[0]["path"] == "/result/capability_review"
        assert "independently" in issues[0]["message"]
        save(self.directory / "missing-review-feedback.json", issues)
        effect["capability_review"] = capability_review(context).model_dump(mode="json")
        output, issues = decode_learning_effect({"result": effect}, context)
        assert not issues, issues
        save(self.directory / "effect.json", effect)
        receipt = q.submit(output)
        assert receipt["status"] == "accepted", receipt
        save(self.directory / "context.json", q.current().model_dump(mode="json"))
        save(self.directory / "receipt.json", receipt)


def test_actual_alpen_partial_capabilities_and_inquiry_publish_update_and_recover(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(subprocess, "Popen", deny)
    from fyralis.providers import codex_transport
    from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport

    monkeypatch.setattr(codex_transport, "_run_process", deny)
    monkeypatch.setattr(OpenAIEmbeddingTransport, "embed", deny)
    root = tmp_path / "partial-v2"
    root.mkdir()
    shutil.copyfile(PACKET, root / "source-packet.json")
    trial = Trial(root, "qualification")
    try:
        trial.create()
        results = []
        for phase in ("initial", "later"):
            directory = trial.directory / phase
            directory.mkdir()
            model = PartialModel(directory, later=phase == "later")
            app = trial.compose(model)
            if phase == "later":
                trial.restore(app, later=True)
                trial.check_inputs(app, later=True)
            from fyralis.retrieval import BootstrapMode, BootstrapRequest

            snapshot = app.retrieval.bootstrap(
                trial.tenant,
                trial.viewer,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=RunId("partial:" + phase),
                    trigger_evidence_id=next(iter(trial.mapping["evidence"].values())),
                    object_ids=tuple(trial.mapping["objects"].values()),
                ),
            ).snapshot
            frontier = ScientificLearningFrontierRequest(
                tenant_id=trial.tenant,
                principal=trial.viewer,
                learning_run_id=RunId("partial:" + phase),
                learning_scope="company",
            )
            seed = ScientificLearningSeedRequest(
                tenant_id=trial.tenant,
                principal=trial.viewer,
                learning_scope="company",
                snapshot=snapshot,
                fallback_owner_object_id=trial.mapping["objects"][
                    trial.packet["goal"]["owner_object_id"]
                ],
            )
            result = app.scientific_learning_loop.run_pass_with_tools(frontier, seed)
            assert result.status == "completed" and model.calls == 1
            assert result.outcomes[0].capability_writes
            assert result.outcomes[0].disposition == (
                "no_candidate" if phase == "later" else "investigation"
            )
            # A fresh composition replays the durable sealed result, without invoking a model.
            replay_app = trial.compose(BlockedModel())
            replayed = replay_app.scientific_learning_loop.run_pass_with_tools(frontier, seed)
            assert replayed.status == "completed" and replayed.replayed
            exclude = {"replayed": True, "outcomes": {"__all__": {"replayed"}}}
            assert replayed.model_dump(exclude=exclude) == result.model_dump(exclude=exclude)
            assert model.calls == 1
            views = replay_app.capabilities.catalog(
                trial.viewer, tuple(trial.mapping["objects"].values())
            )
            assert len(views) == 3
            assert replay_app.capabilities.source_evidence_ids(trial.viewer, views)
            macro = next(v.record for v in views if len(v.record.definition.steps) == 2)
            assert len(macro.definition.handoffs) == 1
            assert macro.definition.exclusions
            if phase == "later":
                assert macro.version == 2 and macro.definition_version == 1
                assert macro.episodes[0].step_status == {"assess": "unknown", "request": "unknown"}
            results.append(
                {
                    "phase": phase,
                    "capabilities": 3,
                    "disposition": result.outcomes[0].disposition,
                    "original_pages_read": model.original_pages,
                    "macro": macro.model_dump(mode="json"),
                    "replay": "passed",
                }
            )
            trial.capture(phase)
        report = {
            "passed": True,
            "proof": "authored native outputs over exact failed-canary inputs",
            "packet_sha256": hashlib.sha256(PACKET.read_bytes()).hexdigest(),
            "physical_model_calls": 0,
            "embedding_calls": 0,
            "phases": results,
        }
        save(root / "proof.json", report)
    finally:
        trial.retire()
        destination = os.environ.get("FYRALIS_PARTIAL_PROOF")
        if destination:
            target = Path(destination) / tmp_path.parent.name / tmp_path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(root, target)


def test_current_native_schema_requires_independent_review_and_legacy_omits_it():
    from fyralis.semantic_loop.scientific_learning import LearningHypothesisOutput
    from tests.support.providers_learning_material import request_with_entries

    assert "capability_review_required" not in request_with_entries().model_dump(mode="json")
    assert "capability_review" not in LearningHypothesisOutput(
        decision="no_candidate", reason="Historical result"
    ).model_dump(mode="json")
    schema = learning_effect_schema(capability_review_required=True)
    assert all("capability_review" in b["required"] for b in schema["anyOf"])
