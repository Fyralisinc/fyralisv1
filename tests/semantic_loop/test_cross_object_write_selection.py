"""Discovery does not silently promote supporting owners to direct write roots."""

from types import SimpleNamespace as NS

from fyralis.semantic_loop.runtime import _object_state_target_ids
from fyralis.semantic_loop.types import RunCapability, RunMode


def test_search_reached_owner_needs_explicit_direct_selection():
    trigger = NS(handle="e", bound_object_ids=("trigger-owner",))
    origin = NS(handle="h-origin", object_id="trigger-owner")
    discovered = NS(handle="h-search", object_id="search-owner")
    request = NS(
        direct_state_object_ids=(),
        mode=RunMode.ASSIMILATE,
        capabilities={RunCapability.OBJECT_STATE},
        config=NS(company_state_owner_object_id=None),
        context=NS(
            trigger=NS(evidence_handles=("e",), previous_evidence_handle=None),
            resolved_objects=(origin,),
        ),
        prior_searches=(),
    )
    exposure = NS(evidence=(trigger,), objects=(origin, discovered))
    assert _object_state_target_ids(request, exposure) == ("trigger-owner",)
    # Issuance and Search replay retain visibility without changing write scope.
    request.context.resolved_objects = (origin, discovered)
    assert _object_state_target_ids(request, exposure) == ("trigger-owner",)
    request.prior_searches = (NS(replay=NS(object_ids=("search-owner",))),)
    assert _object_state_target_ids(request, exposure) == ("trigger-owner",)
    request.direct_state_object_ids = ("search-owner",)
    assert _object_state_target_ids(request, exposure) == ("search-owner", "trigger-owner")
    request.mode = RunMode.QUESTION
    assert _object_state_target_ids(request, exposure) == ()
