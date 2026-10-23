"""Cross-object discovery selects owners independently of direct trigger membership."""

from types import SimpleNamespace as NS

from fyralis.semantic_loop.runtime import _object_state_target_ids
from fyralis.semantic_loop.types import RunCapability, RunMode


def test_search_reached_owner_is_writable_without_trigger_binding():
    trigger = NS(handle="e", bound_object_ids=("trigger-owner",))
    origin = NS(handle="h-origin", object_id="trigger-owner")
    discovered = NS(handle="h-search", object_id="search-owner")
    request = NS(
        mode=RunMode.ASSIMILATE,
        capabilities={RunCapability.OBJECT_STATE},
        config=NS(company_state_owner_object_id=None),
        context=NS(
            trigger=NS(evidence_handles=("e",), previous_evidence_handle=None),
            resolved_objects=(origin,),
        ),
        prior_searches=(),
        direct_state_object_ids=(),
    )
    exposure = NS(evidence=(trigger,), objects=(origin, discovered))
    assert _object_state_target_ids(request, exposure) == ("search-owner", "trigger-owner")
    # Shared-session rehydration includes Search objects in initial context; its trusted recipe
    # still selects them, without making all incidental initial identities direct owners.
    request.context.resolved_objects = (origin, discovered)
    assert _object_state_target_ids(request, exposure) == ("trigger-owner",)
    request.prior_searches = (NS(replay=NS(object_ids=("search-owner",))),)
    assert _object_state_target_ids(request, exposure) == ("search-owner", "trigger-owner")
    request.mode = RunMode.QUESTION
    assert _object_state_target_ids(request, exposure) == ()
