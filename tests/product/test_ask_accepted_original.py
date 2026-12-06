"""A saved Ask citation opens an independently authorized, revision-pinned artifact."""

import asyncio

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from fyralis.tools import PostgresToolAuthority, ToolRef
from tests.product.test_staff_workflow_presets import NoModel
from tests.support.shaurya_tamarind_qualification import (
    AGING,
    AGING_SOURCE,
    BANK,
    BANK_SOURCE,
    CEO,
    IMPORTER,
    NOTES,
    NOTES_SOURCE,
    OPENING_CUTOFF,
    OUTSIDER,
    Clock,
    mount,
    publish_finance,
    signed_ask,
    upload,
)
from tests.support.shaurya_three_role_pilot import set_ceo_source_access


def test_saved_ask_opens_only_its_authorized_accepted_original(postgres_database_url, tmp_path):
    class Answer(NoModel):
        calls = 0
        locator = f"workspace-artifact:{AGING_SOURCE}:{AGING}:1"

        def interpret_ask_turn(self, *, message, context):
            return {"route": "answer", "search_question": message}

        def deliberate(self, request):
            self.calls += 1
            source = next(
                item
                for item in request.context.visible_evidence
                if item.source_locator == self.locator
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="Finance's original aging export records the invoice.",
                                factual=True,
                                citation_handles=(source.handle,),
                            ),
                        ),
                        coverage_statement="The accepted aging export.",
                    ),
                )
            )

    async def journey(connect):
        model = Answer()
        host = mount(connect, tmp_path, model, Clock())
        set_ceo_source_access(host, connect, (AGING_SOURCE, BANK_SOURCE))
        owner = await host.session(CEO, shaurya_workspace=True, company_ask_reader=True)
        outsider = await host.session(OUTSIDER, shaurya_workspace=True)
        importer = await host.session(IMPORTER)
        originals = await publish_finance(host, importer, OPENING_CUTOFF)
        sales = await upload(
            host,
            importer,
            NOTES_SOURCE,
            NOTES,
            [
                {"invoice": "T-940", "text": "Finance-only custody marker."},
            ],
        )
        question = f"Read the accepted original {model.locator}."
        _, reply = await asyncio.wait_for(signed_ask(owner, "exact-cited-import", question), 30)
        assert (
            reply["segments"][0]["citations"][0]["evidence_id"] == originals[AGING]["evidence_id"]
        )
        assert model.calls == 1
        request = "/api/ask/" + reply["conversation_id"]
        scoped = request + "/evidence/"
        path = scoped + originals[AGING]["evidence_id"]
        await owner("GET", "/api/evidence/" + originals[AGING]["evidence_id"], status=403)
        cited, _ = await owner("GET", path)
        assert cited["artifact"] == originals[AGING]
        assert "Tamarind" not in cited["content"]
        artifact_path = f"/api/artifacts/{AGING_SOURCE}/{AGING}?revision=1"
        preview, _ = await owner("GET", artifact_path)
        assert "Tamarind" in preview["preview"]["text"]
        assert preview["preview"]["ref"]["sha256"] == cited["artifact"]["sha256"]
        await owner("GET", scoped + originals[BANK]["evidence_id"], status=403)
        await owner("GET", scoped + sales["evidence_id"], status=403)
        await outsider("GET", path, status=403)
        await outsider("GET", artifact_path, status=403)

        issuer = host.principals[IMPORTER]
        principal = host.principals[CEO]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, tenant: p == issuer and tenant == issuer.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        tool = ToolRef(tool_id="artifact.preview", version=1)
        granted = authority.grant(principal, tool)
        withheld = granted.model_copy(
            update={"resource_ids": granted.resource_ids - {AGING_SOURCE}}
        )
        authority.put_grant(issuer, withheld, expected=granted)
        await owner("GET", path, status=403)
        await owner("GET", artifact_path, status=403)
        authority.put_grant(issuer, granted, expected=withheld)
        restored, _ = await owner("GET", path)
        assert restored == cited
        assert model.calls == 1

    with ConnectionPool(
        postgres_database_url,
        min_size=2,
        max_size=12,
        reset=reset_pool_connection,
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
