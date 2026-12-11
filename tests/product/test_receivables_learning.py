"""Signed receivables intake through native Assimilation and background Learning."""

import asyncio
import json
from base64 import b64encode
from contextlib import nullcontext
from datetime import datetime
from types import SimpleNamespace

from fyralis.app.receivables_case_evidence import SOURCE, observation_key
from fyralis.connectors.operations.local_formats import CSV, write_table
from fyralis.objects import ObjectKind, RegisterObjectRequest, SourceReferenceInput
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningSeedProposal,
    NoChangeCall,
    RunMode,
    SemanticExecutionConfig,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    UpdateObjectStateCall,
)
from tests.app.test_assimilation_learning_handoff import MilestoneLearning
from tests.support.analytics_host import mount, signed_analytics_session
from tests.support.jagadamba_receivables_fixtures import row

ROOT = "/api/analytics/receivables"
LIVE_PLUGIN = "receivables-learning-model"
CUTOFF = "2026-12-11T17:00:00+05:45"

CASES = (
    (
        "RVT-BUILD",
        "JGD-26-8117",
        340000,
        215000,
        "Ravi AP: bill full amount dekhayo. Damage return CN-184 already approved bhancha. "
        "Thursday 2.15 lakh, revised copy ayepachi.",
        "9 Dec Finance Sita: CN-184 posted; PDF resent. Ravi AP replied aba amount milcha, "
        "Thursday batch ma haleko. Old msg 'bank problem' was for another dealer.",
    ),
    (
        "NPL-DEPOT",
        "JGD-26-9181",
        482000,
        350000,
        "Nabin ko voice summary: 3.5L Thursday. Ghatauti 42k signed Tuesday, their portal still "
        "shows original total; accounts won't release until corrected statement.",
        "On 10 Dec Finance posted CN-227 and AP replied net total now matches. "
        "Counter screenshot forwarded at 11, bank reference was cut off.",
    ),
    (
        "LUMB-STOCK",
        "JGD-26-1138",
        259500,
        180000,
        "Malik says 'payment ready'. Accounts separately says net amount ko paper aayena; "
        "can't close PO match. Sales said road delay yesterday. 1.8L Thu if revised.",
        "11 Dec: PM found signed damage allowance CN-241, posting queue still shows draft. "
        "Customer AP says amount mismatch remains. No cleared amount visible in this cut.",
    ),
    (
        "KVT-TRADING",
        "JGD-26-8118",
        311000,
        210000,
        "Cheque no 09412 deposit bhayo Monday. Net total matched their statement. "
        "Prakash: 2.10L Thursday ma clear huncha re.",
        "Correction from Treasury 11 Dec: bank returned this cheque marked insufficient funds. "
        "Deposit photo said lodged. AP confirmed no invoice dispute.",
    ),
    (
        "HTD-RETAIL",
        "JGD-26-1140",
        209000,
        135000,
        "Trade discount CN-172 already on invoice PDF, customer AP confirms figure. "
        "Payment run Thursday if invoice is in their ticket queue. 135k.",
        "Accounts mailbox changed in November. Invoice went to old sales address. "
        "New copy resent; AP sees it now. No reply on remittance yet.",
    ),
)


class IntakeObservation:
    """Provider-free preflight author. The live run replaces this author."""

    def deliberate(self, turn):
        assert turn.mode == RunMode.ASSIMILATE
        for item in turn.context.visible_evidence:
            if item.handle in turn.context.trigger.evidence_handles and item.bound_object_handles:
                (owner,) = item.bound_object_handles
                return SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=owner,
                            add=(
                                StateEntryAdd(
                                    dimension="What was recorded for this receivable?",
                                    statement=item.content,
                                    epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                    basis_evidence_handles=(item.handle,),
                                ),
                            ),
                        ),
                    )
                )
        return SemanticTurnResponse(calls=(NoChangeCall(reason="No current invoice observation."),))


class CadenceProbe(MilestoneLearning):
    """Mechanical proof of discovery, publication and replay before live dispatch."""

    def discover_learning(self, request):
        self.discovery_requests.append(request)
        assert len({entry.object_id for entry in request.frontier_entries}) == len(CASES)
        return LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis="Which independent receivable records warrant investigation?",
                    why_useful="The pending cases need separately verified outcomes.",
                    focus_object_ids=tuple(
                        sorted({entry.object_id for entry in request.frontier_entries})
                    ),
                    source_entry_version_ids=tuple(
                        sorted(entry.entry_version_id for entry in request.frontier_entries)
                    ),
                ),
            )
        )


def test_native_collection_learning(request, tmp_path, pytestconfig):
    live = pytestconfig.pluginmanager.get_plugin(LIVE_PLUGIN)
    connection_factory = live.connect if live else request.getfixturevalue("connection_factory")
    author = live.assimilation if live else IntakeObservation()
    learner = live.learning if live else CadenceProbe()
    config = (
        SemanticExecutionConfig(provider_id="codex-cli", model_version=live.learning.config.model)
        if live
        else None
    )

    async def scenario():
        now = datetime.fromisoformat("2026-12-07T09:00:00+05:45")

        def start_runtime(*, seed):
            return mount(
                connection_factory,
                live.workspace if live else tmp_path,
                seed=seed,
                clock=SimpleNamespace(now=lambda: now),
                ask_model=author,
                scientific_learning_model=learner,
                semantic_config=config,
            )

        def no_model(**_):
            raise AssertionError("Intake staging does not permit model calls")

        recovering = live is not None and live.resume is not None
        if recovering:
            now = datetime.fromisoformat(CUTOFF)
            installation = start_runtime(seed=False)
            _, policy, runtime = next(
                item for item in installation.roles if item[0] == "executive-1"
            )
            operator = policy.principal
            tenant = operator.tenant_id
            worker = runtime.learning_worker
            assert worker is not None and worker.batches_per_learning == len(CASES)
            sales = await signed_analytics_session(installation, tmp_path, "executive-1", no_model)
            witness = json.loads((live.resume / "observations.json").read_text())
            job_id = live.acknowledge_host_repair(runtime, operator, witness)
            live.save("observations", witness)
        else:
            installation = start_runtime(seed=True)
            _, policy, runtime = next(
                item for item in installation.roles if item[0] == "executive-1"
            )
            operator = policy.principal
            tenant = operator.tenant_id
            owner = runtime.objects.register(
                RegisterObjectRequest(
                    tenant_id=tenant,
                    kind=ObjectKind.ORGANIZATION,
                    canonical_name="Jagadamba QA",
                ),
                "receivables-learning-company",
            ).object
            worker = runtime.learning_worker
            assert worker is not None and worker.batches_per_learning == len(CASES)
            assert worker.run_once(operator)["status"] == "not_due"

            finance = await signed_analytics_session(installation, tmp_path, "importer", no_model)
            sales = await signed_analytics_session(installation, tmp_path, "executive-1", no_model)

            async def import_export(revision, payments):
                day = now.date().isoformat()
                rows = []
                total = 0
                for dealer, invoice, balance, _, _, _ in CASES:
                    outstanding = balance - sum(
                        amount for _, amount, _ in payments.get(invoice, ())
                    )
                    total += outstanding
                    rows.extend(
                        (
                            row(
                                "balance",
                                day,
                                dealer,
                                "NPR",
                                str(outstanding),
                                invoice=invoice,
                                issued="2026-10-20",
                                due="2026-11-19",
                            ),
                            row("control", day, dealer, "NPR", str(outstanding)),
                        )
                    )
                    if revision is None:
                        continue
                    for date in (
                        "2026-12-07",
                        "2026-12-08",
                        "2026-12-09",
                        "2026-12-10",
                        "2026-12-11",
                    ):
                        postings = [
                            (key, amount, posted)
                            for key, amount, posted in payments.get(invoice, ())
                            if posted[:10] == date
                        ]
                        # The missing midweek control is deliberately different from a certified zero.
                        if dealer == "LUMB-STOCK" and date == "2026-12-09":
                            assert not postings
                            continue
                        rows.append(
                            row(
                                "payment_control",
                                date,
                                dealer,
                                "NPR",
                                str(sum(amount for _, amount, _ in postings)),
                            )
                        )
                        for key, amount, posted in postings:
                            rows.append(
                                {
                                    **row(
                                        "allocation",
                                        date,
                                        dealer,
                                        "NPR",
                                        str(amount),
                                        invoice=invoice,
                                        allocation=key,
                                    ),
                                    "posted_at": posted,
                                }
                            )
                result, _ = await finance(
                    "POST",
                    ROOT + "/import",
                    {
                        "command_id": f"learning-fixture-export-{revision}",
                        "expected_revision": revision,
                        "expected_rows": len(rows),
                        "content_base64": b64encode(
                            write_table([{"posted_at": "", **item} for item in rows], CSV)
                        ).decode(),
                        "as_of": now.isoformat(),
                        "media_type": CSV,
                        "expected_total": {"NPR": str(total)},
                    },
                    status=201,
                )
                return result["snapshot"]["logical_revision"]

            revision = await import_export(None, {})
            workspace, _ = await sales("GET", ROOT)
            targets = {
                invoice: next(
                    finding["finding_id"]
                    for finding in workspace["findings"]
                    if f"Invoice {invoice} " in finding["description"]
                )
                for _, invoice, *_ in CASES
            }
            prefs, _ = await sales("GET", ROOT + "/preferences")
            for _, invoice, _, amount, initial, _ in CASES:
                prefs, _ = await sales(
                    "POST",
                    ROOT + "/preferences",
                    {
                        "operation": "promise",
                        "command_id": f"intake-{invoice}",
                        "expected_revision": prefs["revision"],
                        "finding_id": targets[invoice],
                        "snapshot_revision": revision,
                        "amount": str(amount),
                        "due_date": "2026-12-10",
                        "note": initial,
                    },
                )

            now = datetime.fromisoformat(CUTOFF)
            for _, invoice, _, _, _, correction in CASES:
                prefs, _ = await sales(
                    "POST",
                    ROOT + "/preferences",
                    {
                        "operation": "collection_follow_up",
                        "command_id": f"correction-{invoice}",
                        "expected_revision": prefs["revision"],
                        "finding_id": targets[invoice],
                        "next_follow_up": "2026-12-14",
                        "note": correction,
                    },
                )
            await import_export(
                revision,
                {
                    "JGD-26-8117": (("ALLOC-4117", 215000, "2026-12-10T14:27:00+05:45"),),
                    "JGD-26-9181": (("ALLOC-4181", 350000, "2026-12-11T11:04:00+05:45"),),
                },
            )
            prefs, _ = await sales("GET", ROOT + "/preferences")
            witness = []
            for dealer, invoice, _, amount, initial, correction in CASES:
                key = json.dumps(
                    [operator.principal_id, dealer, "NPR", invoice], separators=(",", ":")
                )
                current = runtime.evidence.document_manifest(
                    operator.tenant_id, SOURCE, key, operator
                )
                original = runtime.evidence.document_manifest(
                    operator.tenant_id,
                    SOURCE,
                    observation_key(key, current.revision_key),
                    operator,
                )
                records = [
                    runtime.evidence.get(operator.tenant_id, section.evidence_id, operator)
                    for section in original.sections
                ]
                combined = "\n".join(record.candidate.content for record in records)
                case = next(
                    item["collection"]
                    for item in prefs["findings"]
                    if item["collection"]["promise"]["invoice_id"] == invoice
                )
                verified = amount if invoice in {"JGD-26-8117", "JGD-26-9181"} else 0
                assert f"ERP verified NPR {verified}" in combined, combined
                assert initial in combined and correction in combined, combined
                assert case["verified_amount"] == str(verified), case
                reference = SourceReferenceInput(
                    source_instance_id=SOURCE,
                    namespace="erp.receivables.invoice",
                    value=json.dumps([dealer, "NPR", invoice], separators=(",", ":")),
                )
                invoice_owner = runtime.objects.resolve_source_reference(
                    operator.tenant_id, reference, operator
                )
                assert (
                    invoice_owner is not None
                    and invoice_owner.canonical_name == f"Invoice {invoice} for {dealer} in NPR"
                )
                with connection_factory() as conn:
                    (event_id,) = conn.execute(
                        "SELECT event_id FROM evidence.document_route_outbox "
                        "WHERE tenant_id=%s AND source_instance_id=%s "
                        "AND document_key=%s AND revision_key=%s",
                        (
                            str(operator.tenant_id),
                            str(SOURCE),
                            original.document_key,
                            original.revision_key,
                        ),
                    ).fetchone()
                assert runtime.document_routes.run_once(
                    operator.tenant_id, "receivables-learning-intake", event_ids=(event_id,)
                )
                assert not runtime.document_routes.run_once(
                    operator.tenant_id, "receivables-learning-replay", event_ids=(event_id,)
                )
                with connection_factory() as conn:
                    pending = conn.execute(
                        "SELECT evidence_id, status FROM evidence.route_outbox "
                        "WHERE tenant_id=%s AND semantic_route='assimilate' AND evidence_id=ANY(%s)",
                        (str(operator.tenant_id), [str(record.evidence_id) for record in records]),
                    ).fetchall()
                assert set(pending) == {
                    (str(record.evidence_id), "pending") for record in records
                }, pending
                (record,) = records
                admission = live.observation(record) if live else nullcontext()
                with admission:
                    (processed,) = runtime.assimilation.run_once(
                        tenant,
                        operator,
                        "receivables-learning-assimilation",
                        limit=1,
                    )
                assert processed.job.evidence_id == record.evidence_id
                assert processed.acknowledged and processed.job.terminal_outcome, processed.job
                receipt = processed.job.terminal_outcome.object_state_receipt
                assert receipt is not None and receipt.updates, processed.job.terminal_outcome
                current_entries = []
                for update in receipt.updates:
                    state = runtime.object_states.load_version(
                        tenant, operator, update.object_id, update.state_version
                    )
                    assert state is not None and state.effect_digest == update.effect_digest
                    current_entries.extend(
                        entry.model_dump(mode="json")
                        for entry in state.active_entries
                        if entry.formation_mode == "observed"
                        and record.evidence_id in entry.basis_evidence_ids
                    )
                assert current_entries
                witness.append(
                    {
                        "invoice": invoice,
                        "dealer": dealer,
                        "state": case["state"],
                        "verified_amount": verified,
                        "invoice_object_id": str(invoice_owner.object_id),
                        "observations": [
                            {
                                "evidence_id": str(record.evidence_id),
                                "content": record.candidate.content,
                            }
                            for record in records
                        ],
                        "route_event_id": str(event_id),
                        "assimilation_pending_ids": [ident for ident, _ in pending],
                        "observed_entries": current_entries,
                    }
                )
                if live:
                    live.save("observations", witness)
                if len(witness) < len(CASES):
                    assert worker.run_once(operator)["status"] == "not_due"

        admission = live.learning_pass(witness) if live else nullcontext()
        with admission:
            if recovering:
                learned = worker.resume_failed(operator, job_id, max_passes=1)
            else:
                learned = worker.run_once(
                    operator,
                    fallback_owner_object_id=owner.object_id,
                    max_passes=1,
                    hold_on_failure=True,
                )
            if live:
                job_id = learned["job_id"]
                for index in range(live.remaining):
                    if learned.get("status") != "budget_paused" or learned.get(
                        "checkpoint_reason"
                    ) not in {"question_yield", "time_budget"}:
                        break
                    live.save(f"learning-checkpoint-{index + 1}", learned)
                    spent = live.learning_calls.budget.usage.physical_calls
                    learned = worker.run_once(operator, max_passes=1, hold_on_failure=True)
                    assert learned["job_id"] == job_id
                    if live.learning_calls.budget.usage.physical_calls == spent:
                        break
        if live:
            live.save("worker-result", learned)
        with connection_factory() as conn:
            from psycopg.rows import dict_row

            with conn.cursor(row_factory=dict_row) as cursor:
                batch = cursor.execute(
                    "SELECT batch_ids, observed_through_sequence "
                    "FROM semantic_runs.background_learning_jobs "
                    "WHERE tenant_id=%s AND job_id=%s",
                    (str(tenant), learned.get("job_id")),
                ).fetchone()
                attempts = cursor.execute(
                    "SELECT semantic_run_id, status, response_json FROM semantic_runs.attempts "
                    "WHERE tenant_id=%s AND semantic_run_id=ANY(%s) "
                    "ORDER BY semantic_run_id, attempt_number",
                    (str(tenant), [item["seed_id"] for item in learned.get("seed_outcomes", ())]),
                ).fetchall()
                synthesized = cursor.execute(
                    "SELECT entry_version_id, statement, basis_evidence_ids "
                    "FROM semantic_runs.object_local_state_entry_versions "
                    "WHERE tenant_id=%s AND formation_mode='synthesized' ORDER BY entry_version_id",
                    (str(tenant),),
                ).fetchall()
        findings = {
            "cases": witness,
            "worker": learned,
            "batch": batch,
            "attempts": attempts,
            "synthesized": synthesized,
            "ask_readback": [],
        }
        if live:
            live.save("learning-evidence", findings)
        assert learned["status"] == "completed", learned
        assert batch and len(batch["batch_ids"]) == len(CASES)
        assert learned["through_batch_count"] == len(CASES)
        if not live:
            assert learned["seed_outcomes"][0]["disposition"] == "investigation"
            assert attempts and attempts[-1]["response_json"]["assessment"]["cases"]
        else:
            observed = {
                entry["entry_version_id"]: (case["invoice"], entry)
                for case in witness
                for entry in case["observed_entries"]
            }
            dispositions = {
                seed["seed_id"]: seed["disposition"] for seed in learned["seed_outcomes"]
            }
            citations, rejected = {}, {}
            for attempt in attempts:
                effect = attempt["response_json"] or {}
                assessment = effect.get("assessment") or {}
                references = [
                    citation
                    for case in assessment.get("cases", ())
                    for citation in case["observations"]
                ]
                if not references:
                    references = (effect.get("capability_review") or {}).get("observations", ())
                disposition = dispositions[attempt["semantic_run_id"]]
                target = (
                    rejected if disposition in {"admission_rejected", "rejected"} else citations
                )
                for citation in references:
                    identifier = citation["entry_version_id"]
                    if identifier not in observed or not citation.get("quote"):
                        continue
                    invoice, entry = observed[identifier]
                    assert citation["quote"] in entry["statement"]
                    reference = {
                        **citation,
                        "seed_id": attempt["semantic_run_id"],
                        "evidence_ids": entry["basis_evidence_ids"],
                    }
                    group = target.setdefault(invoice, [])
                    if reference not in group:
                        group.append(reference)
            live.save("verified-citations", citations)
            live.save("rejected-draft-citations", rejected)
            allowance = json.loads((live.accounting / "learning" / "allowance.json").read_bytes())
            assert live.learning_calls.budget.usage.input_tokens <= allowance["input_tokens"]

        reopened = start_runtime(seed=False)
        _, _, fresh = next(item for item in reopened.roles if item[0] == "executive-1")
        assert fresh.learning_worker.run_once(operator)["status"] == "not_due"
        read = await signed_analytics_session(reopened, tmp_path, "executive-1", no_model)
        for index, entry in enumerate(synthesized):
            answer, _ = await read(
                "POST",
                "/api/ask",
                {
                    "request_id": f"read-learning-{index}",
                    "question": "What has Fyralis learned?",
                    "state_entry_version_id": entry["entry_version_id"],
                },
            )
            assert (
                answer["status"] == "completed"
                and answer["segments"][0]["text"] == entry["statement"]
            )
            findings["ask_readback"].append(answer["segments"][0])

        installation.set_access("executive-1", "receivables", granted=False)
        assert all(
            runtime.evidence.get_for_grounding(operator.tenant_id, section["evidence_id"], operator)
            is None
            for case in witness
            for section in case["observations"]
        )
        await sales("GET", ROOT + "/preferences", status=403)
        assert installation.model_calls == 0
        if live:
            live.save("learning-evidence", findings)
            live.save(
                "cold-readback",
                {
                    "job_id": learned["job_id"],
                    "status": learned["status"],
                    "full_case_count": learned["through_batch_count"],
                    "no_pending_background_work": True,
                    "loss_of_source_access_verified": True,
                    "learning_input_tokens": live.learning_calls.budget.usage.input_tokens,
                },
            )
            assert citations.keys() == {case["invoice"] for case in witness}, {
                "published": sorted(citations),
                "rejected_drafts": sorted(rejected),
            }

    asyncio.run(scenario())
