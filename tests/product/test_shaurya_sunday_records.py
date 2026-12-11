"""The signed Sunday import distinguishes missing coverage from a complete no-match."""

import asyncio
import json
from pathlib import Path
from subprocess import CompletedProcess

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app import staff_collections_evidence
from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.runtime_settings import RuntimeSettingsService
from fyralis.providers import CodexCliConfig, CodexCliProvider
from scripts.serve_company_preview import NoModel
from tests.support.shaurya_sunday_records import (
    MATCHED_POSTED_AT,
    MATCHED_POSTING,
    SUNDAY_CLOCK,
    SUNDAY_CUTOFF,
    accept_sunday_aging,
    accept_sunday_bank,
    assert_sunday_case,
    exact_sunday_originals,
)
from tests.support.shaurya_tamarind_qualification import (
    AGING_SOURCE,
    BANK_SOURCE,
    CASES,
    CEO,
    DEALER,
    FRIDAY_CUTOFF,
    IMPORTER,
    INVOICE,
    LEARNING_SETTINGS,
    NOTES,
    NOTES_SOURCE,
    OPENING_CUTOFF,
    OUTSIDER,
    OWNER,
    PROMISE,
    SALES,
    SATURDAY_CUTOFF,
    Clock,
    FixtureAsk,
    activate,
    case_at,
    inbox,
    mount,
    process_observation,
    publish_finance,
    settle_work,
    upload,
)
from tests.support.shaurya_three_role_pilot import set_ceo_source_access
from tests.support.staff_workflow_host import TENANT


class LearningInputProbe(CodexCliProvider):
    """Capture the actual Learning wire input without authoring a result for the business case."""

    def __init__(self):
        self.received = []
        self.feedback = []
        super().__init__(CodexCliConfig(), runner=self.capture, tool_runner=self.capture)

    def capture(self, command, prompt, _workspace, _timeout, *_args, **_kwargs):
        frontier_marker, input_marker = "HOST LEARNING FRONTIER\n", "HOST LEARNING INPUT\n"
        if frontier_marker in prompt:
            packet = json.loads(prompt.split(frontier_marker, 1)[1])["frontier"]
            (entry,) = packet["frontier_entries"]
            self.received.append(entry["statement"])
            output = {
                "selection_json": json.dumps(
                    {
                        "seeds": [
                            {
                                "hypothesis": "Which allocation records the posting time?",
                                "why_useful": "Inspect the issued posting facts.",
                                "source_entry_version_ids": [entry["entry_version_id"]],
                                "focus_object_ids": [entry["object_id"]],
                            }
                        ]
                    }
                )
            }
        else:
            packet = json.loads(prompt.split(input_marker, 1)[1])
            self.received.append("\n".join(row["statement"] for row in packet["state"]))
            self.feedback.append(packet.get("feedback"))
            explanation = (
                "The accepted allocation export reports the posting time. "
                "The original does not supply a bank receipt or a separate file-delivery record."
            )
            effect = {
                "decision": "no_candidate",
                "reason": "These are dated observations rather than a generalization.",
            }
            if "capability_review" in json.dumps(packet["result_contract"]):
                effect["capability_review"] = {
                    "disposition": "not_supported",
                    "reason": "A dated allocation does not establish a reusable capability.",
                    "observations": [
                        {"entry_version_id": row["entry_version_id"], "quote": row["statement"]}
                        for row in packet["state"]
                        if row["kind"] == "observed"
                    ],
                }
            output = {
                "action": "result",
                "explanation": explanation,
                "payload_json": json.dumps(effect),
            }
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
        return CompletedProcess(command, 0, "", "")


@pytest.mark.parametrize(
    ("matched", "legacy_pending"),
    (
        pytest.param(True, False, id="fully-matched"),
        pytest.param(False, False, id="current-no-match"),
        pytest.param(False, True, id="legacy-cutoff-drains"),
    ),
)
def test_sunday_signed_pair_counts_one_match_and_never_acts_on_a_partial_pair(
    postgres_database_url,
    tmp_path,
    matched,
    legacy_pending,
    monkeypatch,
):
    async def journey(connect):
        clock = Clock()
        models = FixtureAsk() if matched or legacy_pending else NoModel()
        learning = LearningInputProbe() if matched else None
        settings = RuntimeSettingsService(
            tmp_path / "settings.json",
            TENANT,
            lambda _: False,
            defaults=LEARNING_SETTINGS.model_copy(
                update={
                    "automation": LEARNING_SETTINGS.automation.model_copy(
                        update={"learning_every_batches": 1}
                    ),
                }
            ),
        )
        host = mount(connect, tmp_path, models, clock, learning, settings)
        set_ceo_source_access(host, connect, (AGING_SOURCE, BANK_SOURCE, NOTES_SOURCE))
        principal = host.principals[OWNER]
        owner = await host.session(OWNER, shaurya_workspace=True)
        ceo = await host.session(CEO, shaurya_workspace=True, company_ask_reader=True)
        sales = await host.session(SALES, shaurya_workspace=True)
        outsider = await host.session(OUTSIDER, shaurya_workspace=True)
        importer = await host.session(IMPORTER)
        await publish_finance(host, importer, OPENING_CUTOFF)
        await upload(
            host,
            importer,
            NOTES_SOURCE,
            NOTES,
            [
                {
                    "account": DEALER,
                    "bill": INVOICE,
                    "currency": "NPR",
                    "staff": SALES,
                    "amount": "1550000",
                    "due_at": FRIDAY_CUTOFF,
                    "text": PROMISE,
                    "reported_at": "2026-12-07T17:05:00+05:45",
                }
            ],
        )
        subscription = await activate(owner)
        cases = host.work.staff_cases
        cases.poll(principal)
        opening = await case_at(owner, subscription)
        await owner(
            "POST",
            f"{CASES}/{subscription}/{opening['case_id']}/promise-review",
            {"logical_revision": 1, "row_number": 2},
        )
        clock.set("2026-12-11T17:10:00+05:45")
        await publish_finance(host, importer, FRIDAY_CUTOFF, revision=1, bank=False)
        clock.set("2026-12-12T17:10:00+05:45")
        await publish_finance(host, importer, SATURDAY_CUTOFF, revision=2, bank=False)
        cases.poll(principal)
        baseline = await case_at(owner, subscription)
        assert baseline["status"] == "unknown" and not baseline["work_ids"]

        clock.set(SUNDAY_CLOCK)
        aging = await accept_sunday_aging(host, importer)
        with monkeypatch.context() as previous:
            if legacy_pending:
                publish = staff_collections_evidence.publish_staff_observation

                def publish_without_order(*args, attributes, **kwargs):
                    legacy = tuple(
                        item for item in attributes if not item[0].startswith("route_ordering_")
                    )
                    return publish(*args, attributes=legacy, **kwargs)

                previous.setattr(
                    staff_collections_evidence, "publish_staff_observation", publish_without_order
                )
            cases.poll(principal)
        incomplete = await case_at(owner, subscription)
        assert incomplete["status"] == "unknown" and incomplete["value"] is None
        assert incomplete["progress"]["posted"] is None and not incomplete["work_ids"]
        assert not await inbox(sales)
        partial = cases.collection_evidence.current(principal, DEALER, INVOICE)
        partial_evidence = partial.sections[0].evidence_id
        unknown, _ = await ceo("GET", "/api/evidence/" + partial_evidence)
        unknown_coverage = f"Finance coverage is unknown at the required cutoff {SUNDAY_CUTOFF}."
        assert unknown_coverage in unknown["content"]

        bank = await accept_sunday_bank(host, importer, matched=matched)
        if matched:
            # Simulate the older publication of the same reviewed source revisions.
            with monkeypatch.context() as before_upgrade:
                before_upgrade.setattr(
                    "fyralis.app.staff_workflow_records.read_finance_postings",
                    lambda *_: {},
                )
                cases.poll(principal)
            prior_case = await case_at(owner, subscription)
            legacy = cases.collection_evidence.current(principal, DEALER, INVOICE)
            legacy_path = "/api/evidence/" + legacy.sections[0].evidence_id
            old_observation, _ = await ceo("GET", legacy_path)
            assert SUNDAY_CUTOFF in old_observation["content"]
            assert MATCHED_POSTING not in old_observation["content"]
        cases.poll(principal)
        current = await case_at(owner, subscription)
        work = assert_sunday_case(current, baseline, aging, bank, matched=matched)
        await exact_sunday_originals(ceo, outsider, aging, bank, matched=matched)
        manifest = cases.collection_evidence.current(principal, DEALER, INVOICE)
        (section,) = manifest.sections
        assert manifest.revision_key != partial.revision_key
        assert (await ceo("GET", "/api/evidence/" + partial_evidence))[0] == unknown
        await outsider("GET", "/api/evidence/" + partial_evidence, status=(403, 404))
        with connect() as conn:

            def document_event(observation):
                return conn.execute(
                    "SELECT event_id, created_at FROM evidence.document_route_outbox "
                    "WHERE tenant_id=%s AND source_instance_id=%s "
                    "AND document_key=%s AND revision_key=%s",
                    (
                        str(TENANT),
                        str(observation.source_instance_id),
                        observation.document_key,
                        observation.revision_key,
                    ),
                ).fetchone()

            partial_event, partial_at = document_event(partial)
            current_event, current_at = document_event(manifest)
        assert partial_at == current_at == clock.now()
        if legacy_pending:
            assert not host.runtime.document_routes.run_once(
                TENANT, "too-early-current-route", event_ids=(current_event,)
            )
            routed_partial = process_observation(host, connect, models, manifest=partial)
            assert routed_partial["input"] == partial_evidence
        source_path = "/api/evidence/" + section.evidence_id
        published, _ = await ceo("GET", source_path)
        await outsider("GET", source_path, status=(403, 404))
        assert f"Matched Finance reporting cutoff: {SUNDAY_CUTOFF}." in published["content"]
        assert (
            f"rows {'2, 3' if matched else '2'}. Evidence {bank['evidence_id']}."
            in published["content"]
        )
        assert all(ref["sha256"] in published["content"] for ref in (aging, bank))
        assert (
            f"row 3 records posting {MATCHED_POSTING} for NPR 1550000. "
            f"The export records a posting time of {MATCHED_POSTED_AT}." in published["content"]
        ) is matched
        assert "TR-90" not in published["content"] and "Juniper" not in published["content"]
        assert (
            "row 2 records posting TR-60 for NPR 210000. "
            "The original has no usable posting timestamp." in published["content"]
        )
        assert (
            "Bank receipt and file-delivery times require their own originals."
            in published["content"]
        )
        if matched:
            assert current == prior_case and manifest.document_key != legacy.document_key
            assert (await ceo("GET", legacy_path))[0] == old_observation
            routed = process_observation(host, connect, models, manifest=manifest)
            assert routed["input"] == section.evidence_id
            observed = host.runtime.learning_worker.run_once(
                principal,
                fallback_owner_object_id=host.policies[OWNER].capability_provider_object_id,
                max_passes=1,
                hold_on_failure=True,
            )
            assert observed["status"] == "completed" and len(learning.received) == 2, (
                observed.get("seed_outcomes"),
                learning.feedback,
            )
            assert [seed["disposition"] for seed in observed["seed_outcomes"]] == ["no_candidate"]
            for text in learning.received:
                assert MATCHED_POSTING in text and MATCHED_POSTED_AT in text, text
                assert SUNDAY_CUTOFF in text and "bank baseline of NPR 210000" in text, text
                assert bank["evidence_id"] in text and "TR-90" not in text, text
            assert not work
            questions = []
        else:
            assert host.runtime.document_routes.run_once(
                TENANT, "confirmed-route", event_ids=(current_event,)
            )
            (work_id,) = work
            assert current["collection_inquiry_work_id"] == work_id
            settle_work(host, current, waiting=True)
            questions = await inbox(sales)
            (question,) = questions
            assert question["recipient"] == SALES and question["case_id"] == current["case_id"]
        if not legacy_pending:
            assert host.runtime.document_routes.run_once(
                TENANT, "late-aging-only-route", event_ids=(partial_event,)
            )
        assert not host.runtime.document_routes.run_once(
            TENANT, "late-aging-only-retry", event_ids=(partial_event,)
        )
        with connect() as conn:
            admitted = conn.execute(
                "SELECT evidence_id FROM evidence.route_outbox "
                "WHERE tenant_id=%s AND evidence_id=ANY(%s)",
                (str(TENANT), [str(partial_evidence), str(section.evidence_id)]),
            ).fetchall()
            assert {item for (item,) in admitted} == (
                {partial_evidence, section.evidence_id} if legacy_pending else {section.evidence_id}
            )
        assert not await inbox(outsider)
        before = await case_at(owner, subscription)
        assert await accept_sunday_aging(host, importer) == aging
        assert await accept_sunday_bank(host, importer, matched=matched) == bank
        for _ in range(2):
            cases.poll(principal)
            assert await case_at(owner, subscription) == before
            assert await inbox(sales) == questions
            if matched:
                assert cases.collection_evidence.current(principal, DEALER, INVOICE) == manifest

    with ConnectionPool(
        postgres_database_url,
        min_size=2,
        max_size=6,
        reset=reset_pool_connection,
    ) as pool:
        asyncio.run(journey(pool.connection))
