"""Disposable G0 coordinator. No persistence or production ingestion qualification."""

from copy import deepcopy
from types import SimpleNamespace

from fyralis.foundation import EvidenceId, HandleKind, ObjectId, RunHandle
from fyralis.objects import ObjectKind
from fyralis.objects.discovery import (
    IdentityCandidate,
    IdentityContext,
    IdentityModelOutput,
    IdentitySource,
    IdentitySupport,
    IdentityValidationError,
    anchor_identity_output,
)
from fyralis.retrieval import ContextObject
from fyralis.semantic_loop import SemanticToolName
from fyralis.semantic_loop.belief_reconciliation import (
    compile_reconciliation,
    reconciliation_request,
)
from tests.support.providers_native_belief_search import native_turn


class SharedFixture:
    """Real identity anchoring/validation and belief compiler; fake registry/retrieval."""

    def __init__(self, scenario="create"):
        self.scenario = scenario
        text = {
            "create": (
                "We are starting Project Lantern, a maintained recovery-engine project. "
                "Its first milestone is a cancellation-safe checkpoint by August 7."
            ),
            "match": (
                "Lantern's recovery milestone moved to August 7. "
                "The project identifier is in the linked release register, not in this message."
            ),
            "uncertain": (
                "The recovery work needs a cancellation-safe checkpoint by August 7. "
                "The project and accountable owner were not identified in this discussion."
            ),
        }[scenario]
        self.context = IdentityContext(
            trigger=IdentitySource(evidence_id=EvidenceId("S1"), text=text),
            candidate_coverage_complete=scenario != "match",
        )
        turn = native_turn()
        source = turn.context.visible_evidence[0].model_copy(
            update={"content": text, "bound_object_handles": ()}
        )
        self.turn = turn.model_copy(
            update={
                "context": turn.context.model_copy(
                    update={"resolved_objects": (), "visible_evidence": (source,)}
                ),
                "object_state_target_handles": (),
                "object_dossiers": (),
                "object_local_states": (),
                "allowed_tools": (
                    SemanticToolName.SEARCH_MEMORY,
                    SemanticToolName.UPDATE_OBJECT_STATE,
                    SemanticToolName.OPEN_INVESTIGATION,
                    SemanticToolName.NO_CHANGE,
                ),
            }
        )
        self.accepted = None
        self.result = None
        self.searches = []
        self.identity_calls = 0
        self.object = RunHandle(kind=HandleKind.OBJECT, token="h_lantern")

    def search(self, questions):
        if len(self.searches) >= 1:
            raise IdentityValidationError("Search budget exhausted; retain remaining uncertainty")
        self.searches.append(questions.questions)
        found = (
            "Release register: Lantern is the recovery-engine project LAN. "
            "Its checkpoint milestone was previously August 1."
        )
        source = IdentitySource(evidence_id=EvidenceId("S2"), text=found)
        if self.scenario == "match":
            self.context = self.context.model_copy(
                update={
                    "context": (source,),
                    "candidate_coverage_complete": True,
                    "candidates": (
                        IdentityCandidate(
                            object_id=ObjectId("C1"),
                            name="Lantern",
                            kind=ObjectKind.PROJECT,
                            evidence=(source,),
                        ),
                    ),
                }
            )
            evidence = self.turn.context.visible_evidence[0].model_copy(
                update={
                    "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_register"),
                    "content": found,
                }
            )
            self.turn = self.turn.model_copy(
                update={
                    "context": self.turn.context.model_copy(
                        update={"visible_evidence": (*self.turn.context.visible_evidence, evidence)}
                    ),
                    "model_evidence_handles": (*self.turn.model_evidence_handles, evidence.handle),
                    "remaining_search_rounds": 0,
                }
            )
        else:
            self.turn = self.turn.model_copy(update={"remaining_search_rounds": 0})
        self.turn = self.turn.model_copy(
            update={
                "allowed_tools": tuple(
                    t for t in self.turn.allowed_tools if t != SemanticToolName.SEARCH_MEMORY
                ),
            }
        )
        payload = {
            "identity_context": self.context.model_dump(mode="json"),
            "reconciliation_context": reconciliation_request(
                self.turn, identity_pending=self.accepted is None
            ).model_dump(mode="json"),
            "remaining_search_rounds": 0,
            "coverage": "G0 synthetic corpus exhausted; no other matching records.",
        }
        return SimpleNamespace(model_dump=lambda **_: deepcopy(payload))

    def apply(self, output: IdentityModelOutput):
        self.identity_calls += 1
        if self.accepted is not None:
            if output != self.accepted:
                raise IdentityValidationError(
                    "identity already accepted; changed decisions need explicit correction"
                )
            return deepcopy(self.result)
        enriched = output.model_copy(
            update={
                "proposals": tuple(
                    p.model_copy(
                        update={
                            "support": (
                                IdentitySupport(
                                    evidence_id=EvidenceId("S1"), quote=p.mention.quote
                                ),
                                *p.support,
                            )
                        }
                    )
                    for p in output.proposals
                )
            }
        )
        anchored = anchor_identity_output(self.context, enriched)
        # Canonical handles are assigned by this disposable registry, never by model output.
        targets = []
        mapping = {}
        for p in anchored.proposals:
            if p.action == "create":
                handle = RunHandle(
                    kind=HandleKind.OBJECT, token="h_created_" + str(len(targets) + 1)
                )
                targets.append(
                    ContextObject(handle=handle, kind=p.kind.value, canonical_name=p.name)
                )
                mapping[p.local_id] = handle.token
            elif p.action == "match":
                for t in p.targets:
                    if t.startswith("C"):
                        c = next(c for c in self.context.candidates if str(c.object_id) == t)
                        targets.append(
                            ContextObject(
                                handle=self.object, kind=c.kind.value, canonical_name=c.name
                            )
                        )
                        mapping[t] = self.object.token
        if not targets:
            targets = [
                ContextObject(
                    handle=RunHandle(kind=HandleKind.OBJECT, token="h_company"),
                    kind="organization",
                    canonical_name="Rook Systems",
                )
            ]
        targets = list({t.handle: t for t in targets}.values())
        source = self.turn.context.visible_evidence[0]
        bound = tuple(t.handle for t in targets if t.kind != "organization")
        self.turn = self.turn.model_copy(
            update={
                "context": self.turn.context.model_copy(
                    update={
                        "resolved_objects": tuple(targets),
                        "visible_evidence": (
                            source.model_copy(update={"bound_object_handles": bound}),
                            *self.turn.context.visible_evidence[1:],
                        ),
                    }
                ),
                "object_state_target_handles": tuple(t.handle for t in targets),
                "company_state_fallback_handle": targets[0].handle if not bound else None,
            }
        )
        result = {
            "status": "accepted",
            "local_to_object_handles": mapping,
            "reconciliation_context": reconciliation_request(self.turn).model_dump(mode="json"),
            "note": "Company fallback owns supported uncertainty; it is not the referent.",
        }
        self.accepted = output
        self.anchored = anchored
        self.result = result
        return deepcopy(result)

    def compile(self, output):
        return compile_reconciliation(reconciliation_request(self.turn), output)
