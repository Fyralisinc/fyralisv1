from dataclasses import replace

import pytest

from fyralis.tools import ToolRef
from fyralis.tools.building import (
    CheckerCandidate,
    CheckerFixture,
    ReviewEvidence,
    checker_binding,
    evaluate,
    qualify_checker,
)
from tests.tools.test_dispatch import P, request, setup


def test_candidate_failure_correction_activation_unseen_case_and_withdrawal():
    evidence = ReviewEvidence(
        resource_id="F-1",
        finding_id="finding",
        repository="bridge",
        fix_revision="R2",
        executed_revision="R2",
        test_artifact_id="test-2",
    )
    fixtures = (
        CheckerFixture(evidence, "consistent"),
        CheckerFixture(evidence.model_copy(update={"executed_revision": "R1"}), "mismatch"),
        CheckerFixture(evidence.model_copy(update={"executed_revision": None}), "unknown"),
    )
    bad = CheckerCandidate(
        tool=ToolRef(tool_id="alpen.review_evidence_consistency", version=1),
        required=("finding_id",),
        equalities=(("fix_revision", "fix_revision"),),
    )
    with pytest.raises(ValueError, match="correct the candidate"):
        qualify_checker(bad, fixtures)
    corrected = bad.model_copy(
        update={
            "required": (
                "finding_id",
                "repository",
                "fix_revision",
                "executed_revision",
                "test_artifact_id",
            ),
            "equalities": (("fix_revision", "executed_revision"),),
        }
    )
    qualified = qualify_checker(corrected, fixtures)
    dispatcher, state, _ = setup()
    state["grant"] = state["grant"].model_copy(update={"tool": corrected.tool})
    from fyralis.foundation import AccessLabel

    binding = checker_binding(qualified, "jira", {"F-1": AccessLabel(tenant_id=P.tenant_id)})
    dispatcher.register(binding)
    unseen = evidence.model_copy(
        update={
            "finding_id": "another-finding",
            "fix_revision": "R9",
            "executed_revision": "R9",
            "test_artifact_id": "test-9",
        }
    )
    invocation = request(unseen.model_dump_json()).model_copy(update={"tool": corrected.tool})
    result = dispatcher.invoke(P, invocation)
    assert result.status == "completed" and '"status":"consistent"' in result.data_json
    assert evaluate(corrected, unseen).establishes == "revision_consistency_only"
    dispatcher.withdraw(corrected.tool)
    assert dispatcher.invoke(P, invocation).feedback.code == "tool_unavailable"
    with pytest.raises(ValueError, match="already registered"):
        dispatcher.register(replace(binding))
