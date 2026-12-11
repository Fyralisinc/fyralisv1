"""Qualify the hosted Assimilation protocol against each of the previously blocked records."""

import asyncio

import pytest

from fyralis.semantic_loop import InvestigateCall, SemanticTurnResponse
from tests.support.shaurya_ceo_workflow_qualification import (
    CEO,
    LARCH,
    REWA_D9,
    ExpectedWorkspaceSelection,
    changed_morning,
    run_assimilation,
    seed,
)


class LookupBeforeOpening(ExpectedWorkspaceSelection):
    supports_investigation_lookup = True

    def __init__(self):
        super().__init__()
        self.lookups = []

    def deliberate_with_search(
        self,
        request,
        execute_search,
        current_turn,
        *,
        lookup_investigations=None,
    ):
        result = self.deliberate(request)
        call = result.calls[0]
        if "Larch" not in call.add[0].statement:
            return result
        assert lookup_investigations is not None
        question = "What explains the remaining change in Larch electricity costs?"
        resolution = "Compare the dated meter bill, tariff, and tonnes produced."
        page = lookup_investigations(
            {
                "question": question,
                "resolution_need": resolution,
                "focus_objects": [call.object.token],
            }
        )
        self.lookups.append(page)
        assert page["reference_authority"] == "reuse_only"
        return SemanticTurnResponse(
            calls=(
                call,
                InvestigateCall(
                    focus_objects=(call.object,),
                    question=question,
                    resolution_need=resolution,
                    materiality="Management needs the reason for the unexplained bill increase.",
                    seed_evidence_handles=call.add[0].basis_evidence_handles,
                    novelty_reason="The electricity bill comparison leaves its residual unexplained.",
                ),
            )
        )


@pytest.mark.parametrize("target", [LARCH, REWA_D9], ids=["management", "stock"])
def test_signed_assimilation_uses_hosted_lookup_and_saves_state(
    connection_factory,
    tmp_path,
    target,
):
    async def exercise():
        model = LookupBeforeOpening()
        host, ceo, sales, _, exports, originals, subscriptions, publish = await seed(
            connection_factory,
            tmp_path,
            model,
            case_kinds=(target.kind,),
        )
        await changed_morning(exports, publish)
        host.work.staff_cases.poll(host.principals[CEO])
        receipts = await run_assimilation(
            host,
            connection_factory,
            ceo,
            sales,
            originals,
            subscriptions,
            model,
            targets=(target,),
        )
        saved = receipts[target.kind]["terminal"]
        assert saved["object_state_receipt"]["updates"]
        if target == LARCH:
            assert len(model.lookups) == 1
            assert saved["investigation_receipt"]["opened_investigation_ids"]
        else:
            assert not model.lookups

    asyncio.run(exercise())
