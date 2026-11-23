"""Frozen records-only completeness benchmark through actual HTTP Ask and bounded CLI calls."""

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import psycopg

from fyralis.app import compose_runtime
from fyralis.app.human_inquiry_qualification import source_files
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunId,
    TenantId,
)
from fyralis.objects import ObjectKind
from fyralis.product.ask import ProductAskHttpApp
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import STATE_COMPOSITION_GUIDANCE, ProductAskCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    ObjectLocalStateFormationContext,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from scripts.run_human_inquiry_live import SEMANTIC, Database, save
from scripts.serve_company_preview import AskCalls
from tests.product.test_unified_ask import request
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_identity_ingestion import NoModel

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / ".fyralis-local/ask-completeness-benchmark-20261120"
MANIFEST = ROOT / "fyralis_evaluation/ask_completeness_cases.json"
LIMITS = dict(
    calls=6, calls_per_sample=1, wall_seconds=300, input_tokens=200_000, input_bytes=5_000_000
)
PROFILE = dict(model="gpt-6-sol", reasoning_effort="medium", timeout_seconds=120)
NOW = datetime(2026, 11, 19, 12, tzinfo=UTC)


def load(p):
    return json.loads(p.read_text())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()


def who(case):
    return PrincipalContext(
        tenant_id=TenantId("ask-prompt-" + case["key"]),
        principal_id=PrincipalId("comparison-reader"),
        policy_version=1,
    )


def compose(connect, model):
    return compose_runtime(
        connect,
        model,
        identity_model=NoModel(),
        scientific_learning_model=NoModel(),
        clock=FrozenClock(NOW),
        semantic_config=SEMANTIC.model_copy(
            update={"provider_id": "codex-cli", "model_version": PROFILE["model"]}
        ),
    )


def restore(connect, case):
    app = compose(connect, NoModel())
    v = who(case)
    tenant = v.tenant_id
    owners = {
        s["owner"]: register_object(
            app.objects, tenant, s["owner"], "owner:" + s["owner"], kind=ObjectKind(s["kind"])
        )
        for s in case["states"]
    }
    source = "frozen-records"
    app.evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source,
            descriptor_version=1,
            source_type="archived-original",
            semantic_role="Frozen existing source record",
            authority_notes="Attributed record; no inference of unreported execution",
            freshness_notes="Historical dates retained",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    evidence = {}
    for r in case["records"]:
        e = app.evidence.append(
            EvidenceCandidate(
                tenant_id=tenant,
                source_instance_id=source,
                source_item_key=r["key"],
                revision_key="frozen-original",
                kind=EvidenceKind(r["kind"]),
                content=r["content"],
                source_locator=r["locator"],
                author_locator=r["author"],
                source_created_at=datetime.fromisoformat(r["created"]) if r["created"] else None,
                source_updated_at=datetime.fromisoformat(r["updated"]) if r["updated"] else None,
                access=AccessLabel(tenant_id=tenant),
                attributes=tuple(tuple(x) for x in r["attributes"]),
            ),
            "record:" + r["key"],
        ).evidence
        evidence[r["key"]] = e
        # Context associations come from the saved State support, not new model inference.
        linked = tuple(
            {
                s["owner"]: owners[s["owner"]]
                for s in case["states"]
                if r["key"] in s["support"] and owners[s["owner"]].canonical_name in r["content"]
            }.values()
        )
        bind_objects(app.objects, e, linked, v)
    for n, s in enumerate(case["states"]):
        owner = owners[s["owner"]]
        sources = tuple(evidence[k].evidence_id for k in s["support"])
        run = RunId("restore-" + str(n))
        ctx = app.retrieval.bootstrap(
            tenant,
            v,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run,
                trigger_evidence_id=sources[0],
                object_ids=(owner.object_id,),
            ),
        )
        app.journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=run,
                principal=v,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=ctx,
            )
        )
        target = app.object_states.load(tenant, v, ctx.snapshot, (owner.object_id,)).targets[0]
        head = target.current
        entry = "frozen-" + str(n)
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension=s["dimension"],
            entry_id=entry,
            entry_version=1,
            entry_version_id=entry + "-v1",
            statement=s["statement"],
            basis_evidence_ids=sources,
            grounded_object_ids=(),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=owner.object_id,
            expected_object_version=target.object_version,
            expected_state_version=head.state_version if head else 0,
            expected_prior_effect_digest=head.effect_digest if head else None,
            supporting_evidence_ids=sources,
            grounded_object_ids=(owner.object_id,),
            entry_mutations=(mutation,),
            active_entry_version_ids=(
                *(head.active_entry_version_ids if head else ()),
                entry + "-v1",
            ),
            access_scope_digest=ctx.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest="1" * 64,
                model_evidence_ids=sources,
                trigger_evidence_ids=sources,
            ),
        )
        app.object_states.apply_effects(tenant, run, v, (effect,))
    # Every selected Slack thread is complete in the fixture; originals are exact.
    expected = {r["key"]: r for r in case["records"]}
    for key, e in evidence.items():
        actual = app.evidence.get(tenant, e.evidence_id, v)
        assert actual and actual.candidate.content == expected[key]["content"]
        assert actual.candidate.source_locator == expected[key]["locator"]
    for thread in case.get("complete_threads", []):
        assert set(thread["original_ids"]) <= evidence.keys()
    return dict(
        records=len(evidence),
        states=len(case["states"]),
        threads=len(case.get("complete_threads", [])),
        record_digest=digest(case["records"]),
        state_digest=digest(case["states"]),
        new_learning=False,
    )


def signature():
    return dict(
        study_root=str(R.resolve()),
        source_files=source_files(ROOT),
        limits=LIMITS,
        profile=PROFILE,
        files={
            str(p.relative_to(ROOT)): sha(p)
            for p in (
                Path(__file__),
                MANIFEST,
                R / "fixtures.json",
                R / "benchmark.json",
                R / "input-freeze.json",
                R / "gates.json",
                R / "protected-ledgers.json",
            )
        },
    )


def protected():
    for p, h in load(R / "protected-ledgers.json").items():
        assert sha(ROOT / p) == h, "Closed ledger changed: " + p


def gate(require_authority=True):
    if (R / "closed.json").exists():
        raise PermissionError("Reader allowance closed")
    p = load(R / "preflight.json")
    g = load(R / "gates.json")
    if not p.get("passed") or p.get("signature") != signature() or not all(p["checks"].values()):
        raise PermissionError("Fresh complete source-bound native proof required")
    if (
        not g.get("passed")
        or g.get("source_files") != source_files(ROOT)
        or any(g.get("checks", {}).get(k) is not True for k in ("preservation", "benchmark_unit"))
    ):
        raise PermissionError("Current focused reader gate required")
    if require_authority:
        a = load(R / "authority.json")
        if not a.get("authorized") or a.get("signature") != signature():
            raise PermissionError("Fresh exact authority required")
    protected()


def rows(connect):
    with connect() as c:
        return [
            r[0]
            for r in c.execute(
                "select to_jsonb(t) from semantic_runs.object_local_state_entry_versions t "
                "order by entry_version_id"
            ).fetchall()
        ]


def sources(connect):
    with connect() as c:
        return digest(
            c.execute(
                "select to_jsonb(t)::text from evidence.items t order by evidence_id"
            ).fetchall()
        )


def check_prompt(command, prompt, case, variant):
    assert (
        "QUESTION_RECORDS_JSON\n" in prompt and "SEMANTIC_TURN_REQUEST_JSON_BEGIN" not in prompt
    ), "Ask-only benchmark: Learning denied"
    assert (
        STATE_COMPOSITION_GUIDANCE in prompt
        and "Answer the relevant supplied company questions directly" in prompt
    )
    assert command[command.index("--model") + 1] == PROFILE["model"]
    schema = load(Path(command[command.index("--output-schema") + 1]))
    assert "state_answer" in json.dumps(schema) and "conditions" in json.dumps(schema)
    wire = json.JSONDecoder().raw_decode(prompt.split("QUESTION_RECORDS_JSON\n", 1)[1])[0]
    supplied = {e["statement"] for t in wire["object_local_states"] for e in t["entries"]}
    assert supplied and supplied <= {s["statement"] for s in case["states"]}, (
        "Only actual fixture State may reach Ask"
    )
    assert wire["context"]["trigger"]["question"] == case["question"]
    assert not set(wire) & {"critical", "details", "facts", "why_material", "witnesses"}
    return wire


async def ask(connect, case, model, out, variant):
    app = compose(connect, model)
    v = who(case)
    http = ProductAskHttpApp(app.answering, authenticate=lambda _: v)
    status, body = await request(
        http,
        (),
        "/ask",
        "POST",
        ask_payload(
            case, "completeness-" + case["key"] + "-" + variant + "-" + out.parents[1].name
        ),
    )
    if status == 202:
        status, body = await request(http, (), "/ask/" + body["conversation_id"] + "/events")
    save(out / "http-answer.json", dict(status=status, body=body))
    assert status == 200 and body.get("status") in ("completed", "failed"), body
    row = app.answering.product_requests.read(v, body["conversation_id"])
    save(out / "request-row.json", row)
    assert (
        row["question_request"]["config"]["prompt_version"] == "product-ask-v37-source-wording"
    )
    status, again = await request(http, (), "/ask/" + body["conversation_id"])
    assert (
        status == 200
        and again.get("segments", []) == body.get("segments", [])
        and again["status"] == body["status"]
    )
    return body


def cold(name, case, result, before, source, out):
    p = out / "cold-input.json"
    save(
        p,
        dict(
            database=name,
            case=case,
            request_id=result["conversation_id"],
            expected=result.get("segments", []),
            status=result["status"],
            state_digest=digest(before),
            source_digest=source,
        ),
    )
    v = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--output", str(R), "--cold", str(p)],
        capture_output=True,
        text=True,
        timeout=90,
        env=os.environ | {"PYTHONPATH": "src:."},
    )
    save(out / "cold-result.json", dict(exit_code=v.returncode, stdout=v.stdout, stderr=v.stderr))
    assert v.returncode == 0, v.stderr


def exercise(live=False):
    if live:
        gate()
    output = R / ("live-01" if live else "native-01")
    output.mkdir(exist_ok=False)
    db = Database(output / "db")
    calls = None
    started = None
    complete = False
    receipt = dict(completed=False, provider_contacts=0, limits=LIMITS, profile=PROFILE, cases=[])
    try:
        prepared = []
        for case in load(R / "fixtures.json"):
            out = output / case["key"]
            out.mkdir()
            name, connect = db.create("Normalized State reader-only " + case["key"])
            fixture = restore(connect, case)
            prepared.append((case, out, name, connect, fixture))
        if live:
            gate()
            started = time.monotonic()
            calls = AskCalls(
                output / "calls",
                calls=LIMITS["calls"],
                input_tokens=LIMITS["input_tokens"],
                input_bytes=LIMITS["input_bytes"],
            )
        for case, case_out, name, connect, fixture in prepared:
            specs = [
                (q, n + 1)
                for q in load(R / "benchmark.json")["questions"]
                if q["fixture"] == case["key"]
                for n in range(q["repetitions"])
            ]
            for question, sample in specs:
                variant = question["id"] + "-" + str(sample)
                ask_case = case | {"question": question["question"]}
                out = case_out / variant
                out.mkdir()
                before = rows(connect)
                source = sources(connect)
                attempts = []
                arm_initial = calls.budget.snapshot()["physical_calls"] if calls else 0

                def guarded(
                    command,
                    prompt,
                    workspace,
                    timeout,
                    environment=None,
                    abort=None,
                    *,
                    arm_initial=arm_initial,
                    out=out,
                    attempts=attempts,
                    ask_case=ask_case,
                    variant=variant,
                ):
                    gate()
                    assert calls.budget.snapshot()["physical_calls"] - arm_initial < 1, (
                        "One contact per frozen final control"
                    )
                    (out / f"schema-wire-{len(attempts) + 1}.txt").write_bytes(
                        Path(command[command.index("--output-schema") + 1]).read_bytes()
                    )
                    wire = check_prompt(command, prompt, ask_case, variant)
                    attempts.append(wire)
                    save(out / f"question-input-{len(attempts)}.json", wire)
                    remaining = LIMITS["wall_seconds"] - (time.monotonic() - started)
                    if remaining <= 0:
                        raise TimeoutError("Comparison dispatch window closed")

                    def stop():
                        if abort:
                            abort()
                        if time.monotonic() - started >= LIMITS["wall_seconds"]:
                            raise TimeoutError("Comparison deadline")

                    return calls.invoke(
                        command, prompt, workspace, min(timeout, remaining), environment, stop
                    )

                def preflight(stage):
                    gate()
                    calls.stage_preflight(stage)

                def scripted(
                    command,
                    prompt,
                    workspace,
                    timeout,
                    *,
                    out=out,
                    attempts=attempts,
                    ask_case=ask_case,
                    variant=variant,
                    case=case,
                    **kw,
                ):
                    (out / f"schema-wire-{len(attempts) + 1}.txt").write_bytes(
                        Path(command[command.index("--output-schema") + 1]).read_bytes()
                    )
                    wire = check_prompt(command, prompt, ask_case, variant)
                    attempts.append(wire)
                    save(out / f"question-input-{len(attempts)}.json", wire)
                    entries = [e for t in wire["object_local_states"] for e in t["entries"]]
                    if case["key"] == "alpen" and len(attempts) == 1:
                        segments = [
                            dict(
                                claim="Unissued reference.",
                                conditions=[],
                                uncertainty=[],
                                factual=True,
                                basis=["unissued-state"],
                            )
                        ]
                    else:
                        if case["key"] == "alpen":
                            assert wire["protocol_issues"], "Actionable correction required"
                        segments = [
                            dict(
                                claim=e["statement"],
                                conditions=[],
                                uncertainty=[],
                                factual=True,
                                basis=[e["entry_version_id"]],
                            )
                            for e in entries
                        ]
                    Path(command[command.index("--output-last-message") + 1]).write_text(
                        json.dumps(
                            dict(
                                calls=[
                                    dict(
                                        tool="answer",
                                        segments=segments,
                                        coverage_statement="Scripted native mechanics only.",
                                    )
                                ]
                            )
                        )
                    )
                    return subprocess.CompletedProcess(command, 0, "", "")

                provider = ProductAskCliProvider
                model = provider(
                    CodexCliConfig(**PROFILE),
                    runner=guarded if live else scripted,
                    tool_runner=guarded if live else scripted,
                    stage_preflight=preflight if live else None,
                    mcp_event_sink=calls.event if live else None,
                )
                result = asyncio.run(ask(connect, ask_case, model, out, variant))
                assert before == rows(connect) and source == sources(connect)
                cold(name, ask_case, result, before, source, out)
                words = sum(len(x["text"].split()) for x in result.get("segments", []))
                item = dict(
                    case=case["key"],
                    question_id=question["id"],
                    sample_id=variant,
                    variant=variant,
                    fixture=fixture,
                    actual_current_product=True,
                    all_normalized_state_delivered=True,
                    status=result["status"],
                    canonical_outcome_saved_and_cold=True,
                    source_and_state_unchanged=True,
                    answer_words=words,
                    word_limit=question["max_words"],
                    delivered_state_questions=[
                        e["dimension"]
                        for t in attempts[0]["object_local_states"]
                        for e in t["entries"]
                    ],
                    physical_contacts=calls.budget.snapshot()["physical_calls"] - arm_initial
                    if live
                    else 0,
                    protocol_attempts=len(attempts),
                )
                receipt["cases"].append(item)
                save(output / "receipt.json", receipt)
                print(
                    ("LIVE " if live else "NATIVE ")
                    + case["key"]
                    + "/"
                    + variant
                    + ": "
                    + result["status"]
                    + " "
                    + str(words)
                    + " words",
                    flush=True,
                )
        complete = True
        receipt["completed"] = True
    finally:
        if calls:
            calls.save_budget()
            receipt["usage"] = calls.budget.snapshot()
            receipt["provider_contacts"] = receipt["usage"]["physical_calls"]
            receipt["elapsed_seconds"] = time.monotonic() - started
            calls.close()
            save(
                R / "closed.json",
                dict(closed=True, new_authority_required=True, usage=receipt["usage"]),
            )
        if complete:
            db.retire()
            receipt["owned_databases_retired"] = True
        else:
            save(
                output / "failure-custody.json",
                dict(
                    retained_owned_databases=db.owned,
                    reason="Preserve until actual Ask/cold failure is understood",
                ),
            )
        receipt["free_bytes"] = shutil.disk_usage(ROOT).free
        save(output / "receipt.json", receipt)
        protected()
    return receipt


def smoke():
    from tests.conftest import _provider_free_popen

    before = source_files(ROOT)
    with patch("subprocess.Popen", _provider_free_popen(subprocess.Popen)):
        result = exercise(False)
    assert source_files(ROOT) == before
    save(
        R / "native-execution.json",
        dict(passed=result["completed"], signature=signature(), result=result, provider_contacts=0),
    )


def native():
    g = load(R / "gates.json")
    n = load(R / "native-execution.json")
    assert g["passed"] and g["source_files"] == source_files(ROOT)
    assert n["passed"] and n["signature"] == signature()
    proof = dict(
        passed=True,
        signature=signature(),
        checks=dict(
            current_focused_gate=True,
            actual_current_product=True,
            all_frozen_state_issued=True,
            correction_save_cold=True,
            owned_copies_retired=n["result"]["owned_databases_retired"],
        ),
    )
    save(R / "preflight.json", proof)
    gate(False)
    try:
        for bad in (
            None,
            {**proof, "passed": False},
            {**proof, "signature": {}},
            {**proof, "signature": {**signature(), "study_root": "foreign"}},
        ):
            if bad is None:
                (R / "preflight.json").unlink()
            else:
                save(R / "preflight.json", bad)
            try:
                gate(False)
            except (PermissionError, FileNotFoundError):
                pass
            else:
                raise AssertionError("Missing/failed/stale/foreign proof admitted")
    finally:
        save(R / "preflight.json", proof)
    gate(False)
    print("Source-bound reader gate PASS; no model contacts")


def validate_benchmark(benchmark, fixtures):
    """Verify gold provenance without projecting any gold into Ask."""
    indexed = {f["key"]: f for f in fixtures}
    assert len(indexed) == len(fixtures), "Duplicate fixture"
    for f in benchmark["synthetic_fixtures"]:
        assert indexed[f["key"]] == f, "Foreign synthetic fixture"
    assert digest(indexed["alpen"]["records"]) == benchmark["alpen_records_sha256"]
    assert digest(indexed["alpen"]["states"]) == benchmark["alpen_state_sha256"]
    ids = [q["id"] for q in benchmark["questions"]]
    assert len(ids) == len(set(ids)), "Duplicate question"
    assert sum(q["repetitions"] for q in benchmark["questions"]) <= LIMITS["calls"]
    for fact in benchmark["facts"].values():
        records = {r["key"]: r["content"] for r in indexed[fact["fixture"]]["records"]}
        assert fact["meaning"] and fact["why_material"] and fact["witnesses"]
        for witness in fact["witnesses"]:
            assert witness["quote"] and witness["quote"] in records[witness["record_key"]], (
                "Foreign source witness"
            )
    for q in benchmark["questions"]:
        assert q["critical"] and 0 < q["repetitions"] <= 2
        assert not set(q["critical"]) & set(q["details"])
        assert len(q["critical"] + q["details"]) == len(set(q["critical"] + q["details"]))
        for fact_id in q["critical"] + q["details"]:
            assert benchmark["facts"][fact_id]["fixture"] == q["fixture"]


def ask_payload(question, request_id):
    # Only user request fields cross the product boundary; gold is evaluation-only.
    return dict(request_id=request_id, question=question["question"], mode="quick_answer")


def assessment_template(benchmark, answers):
    qs = {q["id"]: q for q in benchmark["questions"]}
    return dict(
        benchmark_sha256=digest(benchmark),
        samples=[
            dict(
                sample_id=a["sample_id"],
                answer_sha256=digest(a["text"]),
                unsupported_reviewed=False,
                unsupported_claims=[],
                facts=[
                    dict(id=f, status="unassessed", answer_quote="", explanation="")
                    for f in qs[a["question_id"]]["critical"] + qs[a["question_id"]]["details"]
                ],
            )
            for a in answers
        ],
    )


def summarize_assessment(benchmark, answers, assessment):
    """Validate source-bound human/agent annotations; this is not a semantic detector."""
    assert assessment["benchmark_sha256"] == digest(benchmark), "Foreign rubric"
    indexed = {a["sample_id"]: a for a in answers}
    reviews = {a["sample_id"]: a for a in assessment["samples"]}
    expected = {
        q["id"] + "-" + str(i + 1) for q in benchmark["questions"] for i in range(q["repetitions"])
    }
    assert set(indexed) == set(reviews) == expected
    assert len(reviews) == len(assessment["samples"]) == len(answers), "Duplicate sample"
    questions = {q["id"]: q for q in benchmark["questions"]}
    result = []
    for sample_id, a in indexed.items():
        review = reviews[sample_id]
        q = questions[a["question_id"]]
        assert type(review["unsupported_reviewed"]) is bool
        assert review["answer_sha256"] == digest(a["text"]), "Changed answer"
        facts = {f["id"]: f for f in review["facts"]}
        assert len(facts) == len(review["facts"]) and set(facts) == set(
            q["critical"] + q["details"]
        )
        for f in facts.values():
            assert f["status"] in ("retained", "omitted", "contradicted", "unassessed")
            if f["status"] != "unassessed":
                assert f["explanation"].strip()
            if f["status"] in ("retained", "contradicted"):
                assert f["answer_quote"] and f["answer_quote"] in a["text"], "Foreign answer quote"
        for claim in review["unsupported_claims"]:
            assert (
                claim["answer_quote"]
                and claim["answer_quote"] in a["text"]
                and claim["explanation"]
            )
        critical = {f: facts[f]["status"] for f in q["critical"]}
        result.append(
            dict(
                sample_id=sample_id,
                critical=critical,
                details={f: facts[f]["status"] for f in q["details"]},
                critical_complete=a["status"] == "completed"
                and all(s == "retained" for s in critical.values()),
                accuracy_reviewed=review["unsupported_reviewed"],
                unsupported_claims=review["unsupported_claims"],
                words=len(a["text"].split()),
                word_target=q["max_words"],
                length_passed=len(a["text"].split()) <= q["max_words"],
            )
        )
    return dict(
        critical_completeness_passed=all(r["critical_complete"] for r in result),
        supported_accuracy_passed=all(
            r["accuracy_reviewed"] and not r["unsupported_claims"] for r in result
        ),
        length_passed=all(r["length_passed"] for r in result),
        samples=result,
        method=(
            "Executing-agent/source-based annotations with exact answer witnesses; "
            "no reviewer model or keyword score."
        ),
        limitation=(
            "Small source-curated suite; staff validation and statistical reliability are unproved."
        ),
    )


def prepare(alpen_path):
    assert not (R / "closed.json").exists() and not (R / "authority.json").exists(), (
        "Fresh output required"
    )
    benchmark = load(MANIFEST)
    alpen = next(c for c in load(alpen_path) if c["key"] == "alpen")
    fixtures = [alpen, *benchmark["synthetic_fixtures"]]
    validate_benchmark(benchmark, fixtures)
    R.mkdir(parents=True, exist_ok=True)
    for name, value in [("fixtures.json", fixtures), ("benchmark.json", benchmark)]:
        p = R / name
        if p.exists():
            assert load(p) == value, "Frozen inputs differ"
        else:
            save(p, value)
    predecessor = ROOT / ".fyralis-local/ask-composition-direct-20261120"
    protected = load(predecessor / "protected-ledgers.json")
    protected.update(
        load(ROOT / ".fyralis-local/source-read-live-20261112/closure.json")["protected_run_files"]
    )
    for name in (
        "authority.json",
        "closed.json",
        "preflight.json",
        "live-01/calls/usage.json",
        "live-01/calls/budget-status.json",
    ):
        p = predecessor / name
        protected[str(p.relative_to(ROOT))] = sha(p)
    save(R / "protected-ledgers.json", protected)
    save(
        R / "input-freeze.json",
        dict(
            benchmark_sha256=sha(R / "benchmark.json"),
            fixtures_sha256=sha(R / "fixtures.json"),
            public_manifest_sha256=sha(MANIFEST),
            alpen_source=str(alpen_path),
            gold_in_model_input=False,
            no_output_seen=True,
            questions=len(benchmark["questions"]),
            samples=sum(q["repetitions"] for q in benchmark["questions"]),
        ),
    )
    print("Prepared source-grounded benchmark; no models or databases.")


def cold_read(path):
    v = load(path)

    def connect():
        return psycopg.connect(dbname=v["database"])

    app = compose(connect, NoModel())
    viewer = who(v["case"])
    http = ProductAskHttpApp(app.answering, authenticate=lambda _: viewer, allow_execution=False)
    assert digest(rows(connect)) == v["state_digest"] and sources(connect) == v["source_digest"]

    async def check():
        status, body = await request(http, (), "/ask/" + v["request_id"])
        assert (
            status == 200
            and body["status"] == v["status"]
            and body.get("segments", []) == v["expected"]
        )

    asyncio.run(check())
    print("Cold read exact; models disabled; sources/State unchanged.")


def export_answers():
    receipt = load(R / "live-01/receipt.json")
    answers = []
    for item in receipt["cases"]:
        folder = R / "live-01" / item["case"] / item["variant"]
        body = load(folder / "http-answer.json")["body"]
        answers.append(
            dict(
                sample_id=item["sample_id"],
                question_id=item["question_id"],
                status=body["status"],
                text="\n\n".join(s["text"] for s in body.get("segments", [])),
                segments=body.get("segments", []),
                delivered_state_questions=item["delivered_state_questions"],
            )
        )
    save(R / "answers.json", answers)
    save(R / "assessment-template.json", assessment_template(load(R / "benchmark.json"), answers))


def main():
    global R
    p = argparse.ArgumentParser(
        description="Source-grounded actual-Ask completeness benchmark; opt-in bounded CLI calls."
    )
    p.add_argument("--output", type=Path, default=R)
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--alpen-records", type=Path)
    p.add_argument("--native", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--cold", type=Path)
    p.add_argument("--score", type=Path)
    a = p.parse_args()
    R = a.output.resolve()
    if a.cold:
        cold_read(a.cold)
    elif a.prepare:
        assert a.alpen_records, "--alpen-records required"
        prepare(a.alpen_records.resolve())
    elif a.native:
        assert not (R / "native-01").exists() and not (R / "closed.json").exists(), (
            "Fresh prepared output required"
        )
        validate_benchmark(load(R / "benchmark.json"), load(R / "fixtures.json"))
        checked = subprocess.run(
            ["make", "consolidation-check"], cwd=ROOT, capture_output=True, text=True
        )
        (R / "preservation.log").write_text(checked.stdout + checked.stderr)
        assert checked.returncode == 0, checked.stdout + checked.stderr
        r = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "tests/product/test_ask_completeness_benchmark.py",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            env=os.environ | {"PYTHONPATH": "src:."},
        )
        (R / "unit.log").write_text(r.stdout + r.stderr)
        assert r.returncode == 0, r.stdout + r.stderr
        save(
            R / "gates.json",
            dict(
                passed=True,
                source_files=source_files(ROOT),
                checks=dict(preservation=True, benchmark_unit=True),
                unit_log_sha256=sha(R / "unit.log"),
                preservation_log_sha256=sha(R / "preservation.log"),
            ),
        )
        smoke()
        native()
    elif a.live:
        exercise(True)
        export_answers()
    elif a.score:
        result = summarize_assessment(
            load(R / "benchmark.json"), load(R / "answers.json"), load(a.score)
        )
        save(R / "metrics.json", result)
        print(json.dumps(result, indent=2))
    else:
        p.error("Choose --prepare, --native, --live, --cold or --score")


if __name__ == "__main__":
    main()
