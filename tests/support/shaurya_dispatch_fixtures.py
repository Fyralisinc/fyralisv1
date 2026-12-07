"""Provider-free semantic fixtures for the signed Dispatch gate."""

from fyralis.execution import AskTurnIntent
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.semantic_loop import (
    CapabilityHumanQuestion,
    LearningDiscoveryOutput,
    LearningProposal,
    LearningSeedProposal,
    RunMode,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from tests.capabilities.test_inquiry_loop import AnswerIntake
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.shaurya_dispatch_rehearsal import (
    CASE_KEY,
    COMPANY,
    OPEN_ASK,
    RECEIVING,
    ROLE_NAMES,
    UPDATED_ASK,
)


class DispatchFixtureAsk:
    """Keep source-bound numbers and their original references on the signed native path."""

    supports_identity_selectors = True
    supports_atomic_joint_submission = True

    def __init__(self):
        self._intake = AnswerIntake()
        self._intake.company_name = COMPANY
        self._intake.no_state_change = True

    def propose_atomic_joint_batch(self, *args, **kwargs):
        return self._intake.propose_atomic_joint_batch(*args, **kwargs)

    def interpret_ask_turn(self, *, message, context):
        assert message in {OPEN_ASK, UPDATED_ASK} and not context.get("workspace_scope")
        (record,) = [
            entry for entry in context["workspace_records"] if tuple(entry["key"]) == CASE_KEY
        ]
        cells = {cell["id"]: cell["value"] for cell in record["cells"]}
        if cells["accepted"] is None:
            assert cells["unloaded"] is None and cells["awaiting_acceptance"] is None
            reply = (
                f"Kite W90 line 2 shipped {cells['shipped']} bags. "
                "Unloading and signed acceptance are unknown. The pending quantity is unknown."
            )
        else:
            reply = (
                f"Kite W90 line 2 shipped {cells['shipped']} bags; {cells['unloaded']} unloaded "
                f"and {cells['accepted']} signed. "
                f"{cells['awaiting_acceptance']} bags remain pending."
            )
        return AskTurnIntent(
            route="workspace_data",
            reply=reply,
            workspace_record_refs=(record["ref"],),
        )

    def deliberate(self, request):
        assert request.mode == RunMode.ASSIMILATE
        source_handles = request.context.trigger.evidence_handles
        proposals = []
        for item in request.context.visible_evidence:
            if item.handle not in source_handles:
                continue
            if "approved-dispatch-responsibilities" in item.source_locator or all(
                name in item.content for name in ROLE_NAMES.values()
            ):
                dimension = "What does the approved Dispatch and Receiving directory establish?"
            else:
                assert "W90" in item.content, item
                status = (
                    "corrected" if "Native record status: reconciled" in item.content else "opening"
                )
                dimension = f"What does the {status} W90 line 2 observation establish?"
            proposals.extend(
                UpdateObjectStateCall(
                    object=subject,
                    add=(
                        StateEntryAdd(
                            dimension=dimension,
                            statement=item.content,
                            epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                            basis_evidence_handles=(item.handle,),
                        ),
                    ),
                )
                for subject in item.bound_object_handles
            )
        assert proposals, "The fixture requires native publication and identity binding."
        return SemanticTurnResponse(calls=tuple(proposals))


def _accepted_register_state(statement: str) -> bool:
    return all(
        pin in statement
        for pin in (
            "Dispatch shipment line W90 / 2.",
            "Native record status: reconciled.",
            "Receiver notes unloaded: 800 bags",
            "Signed acceptance: 800 bags",
            "Shipped less signed acceptance: 0 bags",
            "receiver-notes.csv, revision 2, rows 5",
        )
    )


class DispatchFixtureLearning:
    """Exercise discovery, signed issuance and human evidence continuation without a provider."""

    def __init__(self):
        self._requested_receipt = False

    def run_learning_pass_with_tools(self, request, select, prepare, **_options):
        target = request.human_need
        corrected = (
            {
                item.entry_version_id
                for item in request.frontier_entries
                if _accepted_register_state(item.statement)
            }
            if target is None
            else set()
        )
        prior = next(
            (item for item in request.resumable_investigations if "W90" in item.question),
            None,
        )
        if corrected:
            assert prior is not None, "The approved receiver note must resume the original inquiry."
        elif target is None and self._requested_receipt:
            select(LearningDiscoveryOutput())
            return
        source_ids = corrected or {item.entry_version_id for item in request.frontier_entries}
        question = "What can Receiving verify for the W90 line 2 signed acceptance?"
        need = "A dated firsthand response from the Receiving custodian on the signed receipt."
        recipient_name = "Employee " + RECEIVING
        selected = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=prior.question if prior else question,
                        why_useful="The signed receipt determines the supported reconciliation.",
                        focus_object_ids=prior.focus_object_ids
                        if prior
                        else tuple(sorted({item.object_id for item in request.frontier_entries})),
                        source_entry_version_ids=tuple(sorted(source_ids)),
                        target_entry_version_id=prior.target_entry_version_id if prior else None,
                        resume_investigation_id=prior.investigation_id if prior else None,
                    ),
                )
            )
        )
        (identifier,) = selected
        tool = prepare(identifier)
        context = tool.current()
        references = tuple(item for history in context.trajectories for item in history.entries)
        proposed = None
        basis = {item.entry_version_id for item in references}
        if corrected:
            assert context.investigation is not None
            assert context.investigation.investigation_id == prior.investigation_id
            basis = {
                item.entry_version_id
                for item in references
                if item.entry_version_id in corrected and _accepted_register_state(item.statement)
            }
            assert basis == corrected, "The exact corrected register State must be visible."
            need = "No signed quantity is pending. Revisit only if the accepted register changes."
            reason = (
                "The revised receiving original for W90 line 2 verifies 800 bags unloaded and "
                "800 signed for. It reconciles all 800 shipped bags."
            )
        elif target is None or target.answer_evidence_id is None:
            recipient = next(
                p for p in context.question_recipients if p.object_name == recipient_name
            )
            observed = next(
                item
                for item in references
                if item.entry_version_id in recipient.state_entry_version_ids
                and ROLE_NAMES[RECEIVING] in item.statement
            )
            reason = "The receiving record for this exact shipment line is missing."
            proposed = CapabilityHumanQuestion(
                question=question,
                condition=need,
                recipient_object_id=recipient.object_id,
                routing_reason="The approved register lists this person as the note custodian.",
                routing_observations=(
                    LearningObservation(
                        entry_version_id=observed.entry_version_id,
                        quote=observed.statement,
                    ),
                ),
                value={
                    "expected_understanding": need,
                    "why_it_matters": "It will locate actual signed acceptance for this shipment.",
                    "why_ask_now": "The accepted files establish only the quantity shipped.",
                },
            )
        else:
            raw = next(
                item.content
                for page in context.source_read_pages
                for item in page.context.evidence
                if item.source_locator.startswith("fyralis://inquiry-answers/")
            )
            need = "Read the next accepted original receipt before verifying signed acceptance."
            reason = f"Receiving reported: {raw} This report leaves signed acceptance unverified."
        output = fixture_output(
            context,
            decision="investigation",
            grounding_trajectory_ids=tuple(
                history.trajectory_id
                for history in context.trajectories
                if any(item.entry_version_id in basis for item in history.entries)
            ),
            basis_entry_version_ids=tuple(sorted(basis)),
            proposal=LearningProposal(text=question, resolution_test=need),
            reason=reason,
        )
        tool.explain(reason)
        context = tool.current()
        effect = native_effect(output, context)
        if proposed is not None:
            effect["human_question"] = proposed.model_dump(mode="json")
        decoded, issues = decode_learning_effect({"result": effect}, context)
        assert decoded is not None and not issues, issues
        tool.submit(decoded)
        if proposed is not None:
            self._requested_receipt = True
