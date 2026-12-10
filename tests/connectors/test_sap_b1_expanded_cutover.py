"""Actual native V2-to-V3 approval/cutover preserves prior promised values and history."""

import copy

import pytest

from fyralis.app.sap_b1_cutover import activate_sap_b1_cutover_v2, assess_sap_b1_cutover_v2
from fyralis.app.sap_b1_source_composition import authority_digest
from fyralis.connectors.runtime import AcquisitionStateConflict
from fyralis.connectors.sap_b1.real_types import REAL_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.types import SapB1Failure
from tests.connectors.sap_b1_expanded_fixtures import expanded_config, minimal_native_record_v3
from tests.connectors.test_sap_b1_acquisition_postgres import NOW
from tests.connectors.test_sap_b1_cutover_postgres import declared_rows, pause, run_current_pipeline
from tests.connectors.test_sap_b1_real_contracts import profile

pytest_plugins = ["tests.connectors.test_sap_b1_acquisition_postgres"]


@pytest.mark.postgres
def test_native_reviewed_projection_upgrade_refuses_changed_values_then_fences_old_generation(
    native,
):
    old = REAL_CONFIG_ADAPTER.validate_python(profile())
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": authority_digest(old),
            "credential_reference": old.credential_ref,
        }
    )
    native.advance_generation()
    executors, _, _ = run_current_pipeline(native, (old,))
    pause(native)
    target = expanded_config()
    successor = native.installation.model_copy(
        update={
            "installation_generation": native.installation.installation_generation + 1,
            "authority_digest": authority_digest(target),
            "credential_reference": target.credential_ref,
            "enabled": False,
        }
    )
    rich = tuple({**minimal_native_record_v3("Items"), **row} for row in declared_rows("Items"))
    before = (list(native.calls), native.objects.write_count, native.broker.publish_count)

    def assess(rows):
        return assess_sap_b1_cutover_v2(
            native.connect,
            executors,
            successor,
            (target,),
            {"Items": rows},
            {"Items": ()},
            scope_equivalence_ref="fixture:same-approved-scope",
            approval_ref="fixture:reviewed-expansion",
            target_extract_ref=target.stable_extract_id,
            target_cutoff_ref=target.cutoff_ref,
            now=NOW,
        )

    wrong = copy.deepcopy(rich)
    wrong[0]["ItemName"] = "changed prior promised value"
    with pytest.raises(SapB1Failure, match="incompatible_projection_upgrade"):
        assess(wrong)
    assessment = assess(rich)
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)
    activated = activate_sap_b1_cutover_v2(
        native.connect, assessment, operator_id="fixture-reviewer", now=NOW
    )
    assert activated.installation_generation == successor.installation_generation
    with pytest.raises(AcquisitionStateConflict):
        executors[0].process_one(resource_id="Items:live")
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)


@pytest.mark.postgres
@pytest.mark.parametrize("reverse", [False, True])
def test_native_shaped_sl_proposal_cannot_bypass_explicit_semantic_cutover_refusal(native, reverse):
    from dataclasses import replace

    target = expanded_config()
    service = native.config
    current, proposed = (service, target) if reverse else (target, service)
    executor = replace(native.executor(), config=current)
    successor = native.installation.model_copy(
        update={
            "installation_generation": 2,
            "authority_digest": authority_digest(proposed),
            "credential_reference": proposed.credential_ref,
            "enabled": False,
        }
    )

    # Exact native-shaped content is deliberately also valid generic Service Layer JSON.
    # Reject the unsupported semantic pair before inspecting captures or touching a DB.
    def forbidden():
        raise AssertionError("unsupported semantic mapping cannot reach persistence")

    with pytest.raises(SapB1Failure, match="expanded_service_layer_semantics_unsupported"):
        assess_sap_b1_cutover_v2(
            forbidden,
            (executor,),
            successor,
            (proposed,),
            {"Items": (minimal_native_record_v3("Items"),)},
            {"Items": ()},
            scope_equivalence_ref="fixture:scope",
            approval_ref="fixture:review",
            target_extract_ref="fixture:extract",
            target_cutoff_ref="fixture:cutoff",
            now=NOW,
        )
