from fyralis.providers.learning_material import LearningMaterialDelivery
from fyralis.semantic_loop import CapabilityView
from tests.capabilities.test_core import apply, create
from tests.support.providers_learning_material import request_with_entries


def test_old_learning_request_bytes_omit_all_new_optional_capability_fields():
    request = request_with_entries()
    frozen = request.model_dump_json()
    assert "capability_context" not in frozen and "capability_writes" not in frozen
    assert type(request).model_validate_json(frozen).model_dump_json() == frozen


def test_unchanged_programs_reuse_transport_but_question_scope_and_new_versions_replace():
    # Delivery-only fixture. The Alpen test separately proves native authorization.
    (record,) = apply((create(),))
    request = request_with_entries().model_copy(
        update={
            "capability_context": (CapabilityView(record=record),),
        }
    )
    delivery = LearningMaterialDelivery()
    first = delivery.context(request)
    assert first.capability_context_update == "replace" and first.capability_context
    repeated = delivery.context(request)
    assert repeated.capability_context_update == "reuse"
    assert "capability_context" not in repeated.model_dump(mode="json")
    changed = request.model_copy(
        update={
            "capability_context": (CapabilityView(record=record.model_copy(update={"version": 2})),)
        }
    )
    assert delivery.context(changed).capability_context_update == "replace"
    other = request.model_copy(update={"seed_id": "other-question", "capability_context": ()})
    cleared = delivery.context(other)
    assert cleared.capability_context_update == "replace" and not cleared.capability_context
    assert (
        LearningMaterialDelivery().context(request).capability_context == first.capability_context
    )
