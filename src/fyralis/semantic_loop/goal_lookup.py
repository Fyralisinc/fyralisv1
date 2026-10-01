"""Bounded, journalable Goal reads at the run's frozen publication watermark."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fyralis.foundation import Contract, PrincipalContext, TenantId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.goals import (
    GoalLookupCall,
    GoalSnapshot,
    GoalStoreConflict,
    GoalVersion,
    goal_digest,
)

if TYPE_CHECKING:
    from fyralis.retrieval import CanonicalExposure
    from fyralis.semantic_loop.admission import IssuedObject
    from fyralis.semantic_loop.goal_store import PostgresGoalStore
    from fyralis.semantic_loop.types import SemanticRunRequest

MAX_GOAL_QUERIES_PER_CALL = 8
# The non-native staged protocol spends a model round on each Goal lookup.
MAX_STAGED_GOAL_LOOKUPS = 8
MAX_GOAL_LOOKUP_CHARACTERS = 64000


class GoalLookupReceipt(Contract):
    ordinal: int
    attempt_number: int
    call: GoalLookupCall
    snapshot: GoalSnapshot
    history: tuple[GoalVersion, ...] = ()
    after_goal_id: str | None = None
    next_goal_id: str | None = None
    access_complete: bool = True
    next_cursor: str | None = None
    complete: bool = False


def bind_goal_continuation(
    call: GoalLookupCall, receipts: tuple[GoalLookupReceipt, ...]
) -> GoalLookupCall:
    """A delivered continuation owns its scope; caller filters cannot reinterpret it."""
    if call.cursor is None:
        return call
    previous = next((r for r in receipts if r.next_cursor == call.cursor), None)
    if previous is None:
        raise ValueError("goal_lookup_cursor_not_issued")
    return previous.call.model_copy(update={"cursor": call.cursor})


def lookup_goal_page(
    store: PostgresGoalStore,
    request: SemanticRunRequest,
    exposure: CanonicalExposure,
    catalog: GoalSnapshot,
    receipts: tuple[GoalLookupReceipt, ...],
    call: GoalLookupCall,
    attempt_number: int,
    *,
    issued_state_objects: tuple[IssuedObject, ...] = (),
) -> GoalLookupReceipt:
    from fyralis.semantic_loop.goal_admission import goal_contexts, goal_handle

    call = bind_goal_continuation(call, receipts)
    objects = {item.handle: item.object_id for item in exposure.objects}
    objects.update({item.handle: item.object_id for item in issued_state_objects})
    if any(
        handle not in objects for handle in (*call.objects, *((call.owner,) if call.owner else ()))
    ):
        raise ValueError("goal_lookup_scope_not_issued")
    after = None
    prefix_complete = True
    if call.cursor is not None:
        previous = next((r for r in receipts if r.next_cursor == call.cursor), None)
        assert previous is not None  # Bound before scope authorization above.
        after = previous.next_goal_id
        prefix_complete = previous.access_complete
    if call.goal is not None:
        if call.cursor is not None:
            raise ValueError("goal_history_cursor_not_supported")
        version = next((v for v in catalog.goals if goal_handle(v) == call.goal), None)
        if version is None:
            raise ValueError("goal_lookup_handle_not_issued")
        history = store.history(
            request.tenant_id,
            request.principal,
            request.context.snapshot,
            goal_id=version.goal_id,
            publication_sequence=catalog.publication_sequence,
            limit=call.limit,
        )
        snapshot = catalog.model_copy(update={"goals": (), "complete": False})
        complete = len(history) == version.version and all(
            v.version == version.version - i for i, v in enumerate(history)
        )
        result = GoalLookupReceipt(
            ordinal=len(receipts) + 1,
            attempt_number=attempt_number,
            call=call,
            snapshot=snapshot,
            history=history,
            complete=complete,
        )
    else:
        page = store.load_page(
            request.tenant_id,
            request.principal,
            request.context.snapshot,
            object_ids=tuple(objects[h] for h in call.objects),
            owner_object_ids=() if call.owner is None else (objects[call.owner],),
            publication_sequence=catalog.publication_sequence,
            after_goal_id=after,
            limit=call.limit,
        )
        issued = goal_contexts(page.snapshot, request, set(objects))
        access_complete = (
            prefix_complete and page.access_complete and len(issued) == len(page.snapshot.goals)
        )
        next_cursor = (
            None
            if page.next_goal_id is None
            else goal_digest(
                [
                    str(request.semantic_run_id),
                    call.model_dump(mode="json"),
                    page.snapshot.model_dump(mode="json"),
                    page.next_goal_id,
                ]
            )
        )
        result = GoalLookupReceipt(
            ordinal=len(receipts) + 1,
            attempt_number=attempt_number,
            call=call,
            snapshot=page.snapshot,
            after_goal_id=after,
            next_goal_id=page.next_goal_id,
            access_complete=access_complete,
            next_cursor=next_cursor,
            complete=page.next_goal_id is None and access_complete,
        )
    # Overlapping owner/Object scopes can return the same immutable version on
    # several pages. Charge its text once, as the issued context does.
    versions = {
        v.version_id: v for r in (*receipts, result) for v in (*r.snapshot.goals, *r.history)
    }
    characters = sum(len(v.desired_state) for v in versions.values())
    if characters > MAX_GOAL_LOOKUP_CHARACTERS:
        raise ValueError("goal_lookup_character_budget_exhausted")
    return result


def verify_goal_lookup(
    store: PostgresGoalStore, request: SemanticRunRequest, receipt: GoalLookupReceipt
) -> None:
    verify_goal_lookup_receipt(
        store, request.tenant_id, request.principal, request.context.snapshot, receipt
    )


def verify_goal_lookup_receipt(
    store: PostgresGoalStore,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    receipt: GoalLookupReceipt,
) -> None:
    if receipt.call.goal is not None:
        if not receipt.history:
            return
        visible = store.history(
            tenant_id,
            principal,
            snapshot,
            goal_id=receipt.history[0].goal_id,
            publication_sequence=receipt.snapshot.publication_sequence,
            limit=receipt.call.limit,
        )
        if visible != receipt.history:
            raise GoalStoreConflict("goal_lookup_history_access_changed")
    else:
        page = store.load_page(
            tenant_id,
            principal,
            snapshot,
            object_ids=receipt.snapshot.object_ids,
            owner_object_ids=receipt.snapshot.owner_object_ids,
            publication_sequence=receipt.snapshot.publication_sequence,
            after_goal_id=receipt.after_goal_id,
            limit=receipt.call.limit,
        )
        if page.snapshot != receipt.snapshot or page.next_goal_id != receipt.next_goal_id:
            raise GoalStoreConflict("goal_lookup_page_access_changed")


def merge_goal_lookup(catalog: GoalSnapshot, receipt: GoalLookupReceipt) -> GoalSnapshot:
    if (
        catalog.publication_sequence != receipt.snapshot.publication_sequence
        or catalog.access_scope_digest != receipt.snapshot.access_scope_digest
    ):
        raise GoalStoreConflict("goal_lookup_snapshot_changed")
    versions = {v.goal_id: v for v in (*catalog.goals, *receipt.snapshot.goals)}
    # Reading a subset of an already complete catalog does not hide its other
    # owners. In particular, restoring a lookup after identity scope expansion
    # must not demand redundant empty lookups for freshly created owners.
    covered = set(receipt.snapshot.object_ids) <= set(catalog.object_ids) and set(
        receipt.snapshot.owner_object_ids
    ) <= set((*catalog.object_ids, *catalog.owner_object_ids))
    return catalog.model_copy(
        update={
            "goals": tuple(sorted(versions.values(), key=lambda v: v.goal_id)),
            "complete": catalog.complete and (receipt.call.goal is not None or covered),
            "owner_object_ids": tuple(
                sorted(
                    set(catalog.owner_object_ids) | set(receipt.snapshot.owner_object_ids), key=str
                )
            ),
        }
    )


def goal_lookup_result(
    receipt: GoalLookupReceipt,
    request: SemanticRunRequest,
    exposure: CanonicalExposure,
    *,
    issued_state_objects: tuple[IssuedObject, ...] = (),
) -> dict[str, Any]:
    from fyralis.semantic_loop.goal_admission import goal_contexts

    handles = {item.handle for item in exposure.objects} | {
        item.handle for item in issued_state_objects
    }
    current = goal_contexts(receipt.snapshot, request, handles)
    history = goal_contexts(
        receipt.snapshot.model_copy(update={"goals": receipt.history}), request, handles
    )
    return {
        "goals": [item.model_dump(mode="json") for item in current],
        "history": [item.model_dump(mode="json") for item in history],
        "complete": receipt.complete
        and len(current) == len(receipt.snapshot.goals)
        and len(history) == len(receipt.history),
        "next_cursor": receipt.next_cursor,
        "publication_sequence": receipt.snapshot.publication_sequence,
        "authority": (
            "Goal orientation only; history handles cannot authorize mutation. "
            "Cite original Evidence."
        ),
    }
