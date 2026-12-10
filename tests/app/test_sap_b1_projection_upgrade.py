"""A richer native profile must retain the independently promised V2 values."""

import copy

import pytest

from fyralis.app.sap_b1_projection_upgrade import require_v2_to_v3_projection_upgrade
from fyralis.connectors.sap_b1.types import SapB1Failure
from tests.connectors.sap_b1_expanded_fixtures import minimal_native_record_v3
from tests.connectors.test_sap_b1_real_extraction import records


@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_v2_to_v3_upgrade_retains_all_old_values_and_children(resource):
    current = records(resource)
    rich = []
    for old in current:
        row = minimal_native_record_v3(resource)
        row.update({name: value for name, value in old.items() if name != "DocumentLines"})
        if "DocumentLines" in old:
            template = minimal_native_record_v3(resource, with_children=True)["DocumentLines"][0]
            row["DocumentLines"] = [{**template, **line} for line in old["DocumentLines"]]
        rich.append(row)
    proposed = tuple(rich)
    require_v2_to_v3_projection_upgrade(resource, current, proposed)
    corrupt = copy.deepcopy(rich)
    field = (
        "ItemName"
        if resource == "Items"
        else "CardName"
        if resource == "BusinessPartners"
        else "DocNum"
    )
    corrupt[0][field] = "changed" if isinstance(corrupt[0][field], str) else 9999
    with pytest.raises(SapB1Failure, match="incompatible_projection_upgrade"):
        require_v2_to_v3_projection_upgrade(resource, current, tuple(corrupt))
    with pytest.raises(SapB1Failure):
        require_v2_to_v3_projection_upgrade(resource, current, proposed[:-1])
    with pytest.raises(SapB1Failure):
        require_v2_to_v3_projection_upgrade(
            resource, current, proposed, approved_loss_paths=("/ItemName",)
        )
