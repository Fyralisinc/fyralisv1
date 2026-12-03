import pytest


def test_inquiry_lookup_obeys_the_shared_pursuit_tool_cap():
    from types import SimpleNamespace

    from fyralis.providers.pursuit_dispatch import PursuitDispatch, pursuit_dispatch
    from fyralis.semantic_loop.runtime import SemanticLoop
    from tests.support.providers_native_belief_search import native_turn

    context = native_turn().context
    searches, reserved = [], set()

    def reserve(key, kind):
        if key not in reserved and reserved:
            raise PermissionError("Shared tool allowance exhausted")
        reserved.add(key)

    def search(*args, **kwargs):
        searches.append(args)
        return SimpleNamespace(items=(), model_dump=lambda **kwargs: {"items": []})

    loop = SimpleNamespace(
        _investigation_store=SimpleNamespace(search_open=search),
        _exposure_resolver=SimpleNamespace(expose=lambda *args: SimpleNamespace(objects=())),
        preview_identity_turn=lambda request: SimpleNamespace(context=context, search_results=()),
    )
    request = SimpleNamespace(
        tenant_id=context.tenant_id, principal=None, context=context, semantic_run_id="lookup-cap"
    )
    scope = PursuitDispatch("bounded", reserve, lambda *a, **k: None, lambda: None, True)
    with pursuit_dispatch(scope):
        SemanticLoop.lookup_investigations(loop, request, {"question": "Which route is approved?"})
        with pytest.raises(PermissionError, match="allowance exhausted"):
            SemanticLoop.lookup_investigations(
                loop, request, {"question": "Which owner is available?"}
            )
    assert len(searches) == 1


from fyralis.foundation import ObjectId  # noqa: E402
from fyralis.semantic_loop.inquiry_lookup import (  # noqa: E402
    InvestigationLookupItem,
    rank_open_inquiries,
    review_inquiry_opening,
)


def item(key, question, need, access=()):
    return InvestigationLookupItem(
        investigation_id=key,
        question=question,
        resolution_need=need,
        focus_object_ids=(ObjectId("harbor"),),
        access_compartments=access,
    )


def test_lookup_is_independent_of_activation_and_ranks_resolution_need():
    old = item(
        "deletion",
        "Which retention lifecycle governs retained copies?",
        "Verified backup purge timing and deletion policy.",
    )
    unrelated = tuple(
        item(str(i), "Has rollback passed?", "Completed restart drill.") for i in range(4)
    )
    found = rank_open_inquiries(
        (*unrelated, old),
        "What is backup purge timing?",
        "Verified deletion policy.",
        (ObjectId("harbor"),),
    )
    assert found == (old,)
    assert (
        review_inquiry_opening(
            found,
            reviewed_ids=("deletion",),
            novelty_reason=None,
            reuse_id="deletion",
            access_compartments=(),
        )
        == "deletion"
    )


def test_distinct_unknowns_require_judgment_not_automatic_similarity_merge():
    old = item("cache", "What governs cache deletion?", "Measured cache expiration after delete.")
    candidates = rank_open_inquiries(
        (old,),
        "What governs backup deletion?",
        "Verified backup purge policy.",
        (ObjectId("harbor"),),
    )
    with pytest.raises(ValueError, match="reviewing"):
        review_inquiry_opening(
            candidates, reviewed_ids=(), novelty_reason=None, reuse_id=None, access_compartments=()
        )
    assert (
        review_inquiry_opening(
            candidates,
            reviewed_ids=("cache",),
            novelty_reason="Cache expiry and retained backup purge require different measurements.",
            reuse_id=None,
            access_compartments=(),
        )
        is None
    )


def test_lookup_reuse_does_not_expand_scope_or_accept_forged_candidate():
    restricted = item("private", "What governs deletion?", "Verify purge.", ("security",))
    with pytest.raises(ValueError, match="same access"):
        review_inquiry_opening(
            (restricted,),
            reviewed_ids=("private",),
            novelty_reason=None,
            reuse_id="private",
            access_compartments=(),
        )
    with pytest.raises(ValueError, match="unavailable"):
        review_inquiry_opening(
            (),
            reviewed_ids=("forged",),
            novelty_reason="different",
            reuse_id=None,
            access_compartments=(),
        )


def test_supersession_is_not_resolution_and_cannot_cycle_or_widen_access():
    from fyralis.semantic_loop.inquiry_lookup import validate_inquiry_supersession

    source = item("old", "When purge?", "Exact backup purge.")
    canonical = item("canonical", "What is backup deletion timing?", "Exact purge.")
    validate_inquiry_supersession(source, canonical)
    with pytest.raises(ValueError, match="itself"):
        validate_inquiry_supersession(source, source)
    with pytest.raises(ValueError, match="open"):
        validate_inquiry_supersession(canonical, source.model_copy(update={"status": "superseded"}))
    with pytest.raises(ValueError, match="scope"):
        validate_inquiry_supersession(
            source, canonical.model_copy(update={"access_compartments": ("security",)})
        )


def test_lookup_uses_state_and_search_issued_catalog_not_only_bootstrap():
    from types import SimpleNamespace

    from fyralis.semantic_loop.runtime import SemanticLoop
    from tests.support.providers_native_belief_search import native_turn

    base = native_turn()
    context = base.context
    original = context.resolved_objects[0]
    from fyralis.foundation import HandleKind, RunHandle

    state_owner = original.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.OBJECT, token="h_ac5bb92a3abd8082dfc2ffa5"),
            "canonical_name": "Rook Systems",
        }
    )
    searched = original.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.OBJECT, token="h_2161283538daf169d8a354e6"),
            "canonical_name": "Loom",
        }
    )
    identity = original.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.OBJECT, token="h_7e3dceff8f997f9e8ff4bd68"),
            "canonical_name": "Juniper Fleet",
        }
    )
    current = SimpleNamespace(
        context=context.model_copy(update={"resolved_objects": (state_owner, identity)}),
        search_results=(
            SimpleNamespace(results=context.model_copy(update={"resolved_objects": (searched,)})),
        ),
    )
    captured = []

    def expose(tenant, principal, issued):
        return SimpleNamespace(
            objects=tuple(
                SimpleNamespace(handle=o.handle, object_id=ObjectId(o.canonical_name))
                for o in issued.resolved_objects
            )
        )

    def search(*args, **kwargs):
        captured.append(args[4])
        return SimpleNamespace(model_dump=lambda **kwargs: {"items": []})

    loop = SimpleNamespace(
        _investigation_store=SimpleNamespace(search_open=search),
        _exposure_resolver=SimpleNamespace(expose=expose),
        preview_identity_turn=lambda request: current,
    )
    request = SimpleNamespace(tenant_id=context.tenant_id, principal=None, context=context)
    query = {
        "question": "What customer wording has been approved?",
        "focus_objects": [
            state_owner.handle.token,
            searched.handle.token,
            identity.handle.token,
        ],
    }
    SemanticLoop.lookup_investigations(loop, request, query)
    assert captured == [(ObjectId("Rook Systems"), ObjectId("Loom"), ObjectId("Juniper Fleet"))]
    with pytest.raises(ValueError, match="issued Object handles"):
        SemanticLoop.lookup_investigations(loop, request, {**query, "focus_objects": ["h_forged"]})


def test_novelty_review_allows_a_missed_fuzzy_candidate_without_faking_coverage():
    delivered = item("known", "What governs backup deletion?", "Verify backup purge timing.")
    later = item("later", "What governs cache deletion?", "Measure cache expiry timing.")
    assert (
        review_inquiry_opening(
            (delivered, later),
            reviewed_ids=("known",),
            novelty_reason="This asks about recovery after deletion rather than purge timing.",
            reuse_id=None,
            access_compartments=(),
        )
        is None
    )
    with pytest.raises(ValueError, match="reviewing"):
        review_inquiry_opening(
            (delivered, later),
            reviewed_ids=(),
            novelty_reason="A distinct recovery question.",
            reuse_id=None,
            access_compartments=(),
        )
    with pytest.raises(ValueError, match="reviewed open candidate"):
        review_inquiry_opening(
            (delivered, later),
            reviewed_ids=("known",),
            novelty_reason=None,
            reuse_id="later",
            access_compartments=(),
        )
