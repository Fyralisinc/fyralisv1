"""Run signed synthetic traffic through the packaged application."""

import base64
import csv
import hashlib
import io
import platform
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote, urlencode

from scripts.company_release import verify_release
from tests.support.jagadamba_fixtures import CASE_TIME, CSV_FIELDS, POSTED
from tests.support.jagadamba_soak import (
    BACKUP_SECONDS,
    FULL_SOAK_SECONDS,
    PROBE_SECONDS,
    REFRESH_SECONDS,
    SimulatedSoakClock,
    SoakJournal,
    SoakSamples,
    write_status,
)
from tests.support.jagadamba_soak_host import (
    EXECUTIVES,
    InvoiceFixture,
    disposable_database,
    restore_workspaces,
    snapshot_workspaces,
    tls_application,
)

ASK = "Which receipts make up the posted quantity?"
DOMAINS = ("procurement", "inventory", "receivables")
MINIMUM_FREE_BYTES = 1024**3


def publish_invoice(importer, expected_head: dict | None):
    number = expected_head["logical_revision"] + 1 if expected_head else 1
    received = "15.5" if number % 2 else "17"
    rows = (
        ("invoice", "", "17"),
        ("receipt", "SOAK-RECEIPT", received),
    )
    source = io.StringIO()
    writer = csv.writer(source, lineterminator="\n")
    writer.writerow(CSV_FIELDS)
    for kind, receipt, value in rows:
        writer.writerow(
            (
                kind,
                "SOAK-SUPPLIER",
                "SOAK-INVOICE",
                "SOAK-PLANT",
                str(number),
                "SOAK-LINE",
                "SOAK-ORDER",
                receipt,
                value,
                "t",
                POSTED,
                CASE_TIME if kind == "invoice" else "",
            )
        )
    raw = source.getvalue().encode()
    payload = {
        "command_id": f"jagadamba-soak-invoice-{number}",
        "content_base64": base64.b64encode(raw).decode(),
        "media_type": "text/csv",
        "expected_total": "17",
    }
    if expected_head:
        payload.update(
            expected_revision=expected_head["logical_revision"],
            expected_invoice=expected_head["artifact_id"],
        )
    ref = importer.request("POST", "/api/invoices/import", payload, status=201)
    assert ref["logical_revision"] == number
    return ref, received, hashlib.sha256(raw).hexdigest()


def invoice_query(reader, ref):
    identifier = quote(ref["artifact_id"], safe="")
    arguments = urlencode({"as_of": CASE_TIME})
    return reader.request("GET", f"/api/invoices/{identifier}?{arguments}")


def invoice_ask(reader, ref, label: str):
    response = reader.request(
        "POST",
        "/api/ask",
        {
            "request_id": f"jagadamba-soak-{label}",
            "thread_id": f"jagadamba-thread-{label}",
            "question": ASK,
            "message_text": ASK,
            "invoice_context": {"invoice": ref["artifact_id"], "as_of": CASE_TIME},
        },
    )
    assert response["status"] == "completed" and response["semantic_calls"] == 0
    assert response["invoice_answer"]["context"]["revision"] == ref["logical_revision"]
    assert response["invoice_answer"]["rows"] == [
        {"line_id": "SOAK-LINE", "row": 2, "receipt_id": None},
        {"line_id": "SOAK-LINE", "row": 3, "receipt_id": "SOAK-RECEIPT"},
    ]
    return response


def proof_read(response, signed, ref, received, source_sha):
    assert f"{received} t net received" in response["answer"]
    source = response["invoice_answer"]["source"]
    assert source["sha256"] == source_sha
    identifier = quote(source["artifact_id"], safe="")
    resource = quote(ref["resource_id"], safe="")
    revision = source["logical_revision"]
    original = signed.request(
        "GET",
        f"/api/artifacts/{resource}/{identifier}?download=1&revision={revision}",
        raw=True,
    )
    assert hashlib.sha256(original).hexdigest() == source_sha


def timed(operation, *args, **kwargs):
    start = time.monotonic()
    value = operation(*args, **kwargs)
    return value, time.monotonic() - start


def executive_round(signed, ref, received, source_sha, label, analytics, exports):
    durations = {}
    _, durations["overview"] = timed(signed.request, "GET", "/api/company/cards?limit=12")
    facts, durations["query"] = timed(invoice_query, signed, ref)
    assert facts["revision"] == ref and facts["lines"][0]["net_received"] == received
    answer, durations["ask"] = timed(invoice_ask, signed, ref, label)
    assert answer["invoice_answer"]["source"]["sha256"] == source_sha
    assert f"{received} t net received" in answer["answer"]
    for domain, revision in analytics.items():
        result, query_seconds = timed(signed.request, "GET", f"/api/analytics/{domain}")
        durations["query"] = max(durations["query"], query_seconds)
        assert result["snapshot"]["logical_revision"] == revision
        assert result["original"]["sha256"] == exports[domain].sha256
    if analytics:
        from tests.support.analytics_browser import _check_oracle

        domain = DOMAINS[int(label.rpartition("-")[2]) % len(DOMAINS)]
        export = exports[domain]
        case = next(item for item in export.cases if item.disposition == "answer")
        expected = signed.request(
            "GET",
            f"/api/analytics/{domain}/original?revision={analytics[domain]}",
            raw=True,
        )
        assert hashlib.sha256(expected).hexdigest() == export.sha256
        result, ask_seconds = timed(
            signed.request,
            "POST",
            "/api/ask",
            {
                "request_id": f"jagadamba-soak-analytics-{label}",
                "thread_id": f"jagadamba-thread-analytics-{label}",
                "question": case.question,
                "message_text": case.question,
                "analytics_context": case.context(domain, revision=analytics[domain]),
            },
        )
        assert result["semantic_calls"] == 0
        _check_oracle(case, result)
        durations["ask"] = max(durations["ask"], ask_seconds)
    return durations


def hosted_fixture(
    connect, directory: Path, *, full: bool, seed: bool, clock: SimulatedSoakClock | None
):
    if full:
        from tests.support.analytics_host import mount

        return mount(connect, directory, executive_count=len(EXECUTIVES), seed=seed, clock=clock)
    return InvoiceFixture(connect, directory, seed=seed)


def five_separate_sessions(clients) -> None:
    principals = {clients[role].identity["principal_id"] for role in (*EXECUTIVES, "importer")}
    assert len(principals) == 6
    wrong_context = clients[EXECUTIVES[1]].headers["X-Fyralis-Session-Context"]
    clients[EXECUTIVES[0]].request(
        "GET",
        "/api/company/cards",
        status=401,
        extra_headers={"X-Fyralis-Session-Context": wrong_context},
    )
    clients[EXECUTIVES[0]].request("POST", "/api/invoices/import", status=403)


def access_gate(service, clients, full: bool, saved: dict) -> str:
    """Leave one source grant withdrawn for snapshot/recovery, then restore live traffic."""
    role = EXECUTIVES[-1]
    if full:
        service.set_access(role, "procurement", granted=False)
        clients[role].request("GET", "/api/analytics/procurement", status=403)
        return "/api/analytics/procurement"
    service.set_invoice_access(role, granted=False)
    path = "/api/ask/" + saved["conversation_id"]
    clients[role].request("GET", path, status=403)
    return path


def restore_access(service, clients, full: bool, path: str) -> None:
    role = EXECUTIVES[-1]
    if full:
        service.set_access(role, "procurement", granted=True)
    else:
        service.set_invoice_access(role, granted=True)
    clients[role].request("GET", path)


def backup_drill(
    *,
    output,
    events,
    release_root,
    release,
    service,
    clients,
    original_answers,
    backup_path,
    database,
    artifacts,
    full,
    imported_at,
    clock,
    latest_invoice,
    replacement_name="replacement",
):
    started = time.monotonic()
    denied = access_gate(service, clients, full, original_answers[EXECUTIVES[-1]])
    try:
        checkpoint = snapshot_workspaces(artifacts, backup_path, database)
        horizon = time.monotonic() - imported_at
    finally:
        restore_access(service, clients, full, denied)
    replacement = output / replacement_name
    replacement.mkdir()
    restored_artifacts = replacement / "artifacts"
    restore_workspaces(backup_path, restored_artifacts, checkpoint["files"])
    with disposable_database(replacement, backup=backup_path / "postgres.dump") as (_, connect):
        restored = hosted_fixture(connect, restored_artifacts, full=full, seed=False, clock=clock)
        with tls_application(release_root, release, restored, replacement / "tls") as signed:
            role = EXECUTIVES[0]
            answer = original_answers[role]
            path = "/api/ask/" + answer["conversation_id"]
            assert signed[role].request("GET", path) == answer
            ref, received = latest_invoice
            facts = invoice_query(signed[role], ref)
            assert facts["revision"] == ref and facts["lines"][0]["net_received"] == received
            signed[EXECUTIVES[-1]].request("GET", denied, status=403)
            restore_access(restored, signed, full, denied)
            assert restored.model_calls == 0
    rto = time.monotonic() - started
    data = {
        "fixture_checkpoint_age_seconds": horizon,
        "replacement_ready_seconds": rto,
        "checkpoint": checkpoint,
        "signed_original_reopened": True,
        "restored_invoice_revision": ref["logical_revision"],
        "restored_source_denial_then_restore": True,
        "physical_model_calls": 0,
    }
    if clock:
        data["simulated_elapsed_seconds"] = clock.elapsed_seconds
    events.write("replacement_drill", data)
    assert horizon <= 15 * 60
    assert rto <= 2 * 60 * 60
    return data


def publish_analytics(clients, fixture_exports, revisions, sequence, *, as_of: datetime):
    if not fixture_exports:
        return {}
    started = time.monotonic()
    committed = {}
    for domain, export in fixture_exports.items():
        fixture_cutoff = datetime.fromisoformat(export.source_as_of) + timedelta(seconds=sequence)
        refresh_cutoff = max(fixture_cutoff, as_of)
        payload = export.payload(
            f"jagadamba-soak-{domain}-{sequence}",
            expected_revision=revisions.get(domain),
            as_of=refresh_cutoff.isoformat(),
        )
        result = clients["importer"].request(
            "POST",
            f"/api/analytics/{domain}/import",
            payload,
            status=201,
        )
        committed[domain] = result["snapshot"]["logical_revision"]
        expected = revisions.get(domain, 0) + 1
        assert committed[domain] == expected, f"{domain} revision {committed[domain]} != {expected}"
    for domain, revision in committed.items():
        assert (
            clients[EXECUTIVES[0]].request("GET", f"/api/analytics/{domain}")["snapshot"][
                "logical_revision"
            ]
            == revision
        )
    return {"revisions": committed, "seconds": time.monotonic() - started}


def workload_inputs(full: bool) -> dict[Path, str]:
    support = Path(__file__).resolve().parent
    paths = [
        Path(__file__).resolve(),
        support / "jagadamba_soak.py",
        support / "jagadamba_soak_host.py",
        support / "jagadamba_fixtures.py",
        support.parent.parent / "scripts/qualify_jagadamba_soak.py",
    ]
    if full:
        paths.extend(
            support / name
            for name in (
                "analytics_browser.py",
                "analytics_fixtures.py",
                "analytics_host.py",
                "jagadamba_procurement_fixtures.py",
                "jagadamba_receivables_fixtures.py",
            )
        )
        paths.extend(
            path
            for path in (support.parent / "fixtures/jagadamba_analytics").rglob("*")
            if path.is_file()
        )
    return {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(paths)}


def disk_headroom(directory: Path, previous_checkpoint_size: int = 0) -> int:
    available = shutil.disk_usage(directory).free
    if available < MINIMUM_FREE_BYTES + 2 * previous_checkpoint_size:
        raise RuntimeError("Insufficient private staging capacity for the next owned checkpoint")
    return available


def run_soak(
    release_root: Path, output: Path, *, smoke: bool, preflight: bool, simulate: bool
) -> dict:
    clock = SimulatedSoakClock(datetime.now(UTC)) if simulate else None
    release_manifest = release_root / "release.json"
    release = verify_release(release_manifest, static_root=release_root / "plugins/web/client/dist")
    if release.profile != "jagadamba":
        raise ValueError("Install a sealed Jagadamba release")
    fixture_exports = {}
    if not smoke:
        from tests.support.analytics_fixtures import fixture_exports as load_exports

        fixture_exports = load_exports()
        if set(fixture_exports) != set(DOMAINS):
            raise ValueError("Qualifying soak requires independent fixtures for all three domains")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    receipt = output / "status.json"
    artifacts = output / "artifacts"
    inputs = workload_inputs(full=not smoke)
    duration_key = "simulated_duration_seconds" if clock else "qualifying_duration_seconds"
    status = {
        "status": "preflight",
        "scope": "private loopback TLS and synthetic signed product traffic",
        "host": {
            "platform": platform.system(),
            "hostname": platform.node(),
            "listener": "loopback only",
        },
        "excluded_surfaces": [
            "continuous WhatsApp transport",
            "media object and gateway session recovery",
            "provider timeout behavior",
            "release rollback and deployed infrastructure",
        ],
        "mode": (
            "accelerated_simulation"
            if clock
            else "invoice_bootstrap"
            if smoke
            else "analytics_preflight"
            if preflight
            else "72_hour_soak"
        ),
        duration_key: FULL_SOAK_SECONDS,
        "release": release.release_id,
        "revision": release.source_revision,
        "manifest_sha256": hashlib.sha256(release_manifest.read_bytes()).hexdigest(),
        "workload_inputs": {str(path): digest for path, digest in inputs.items()},
        "configuration": {
            "signed_executives": list(EXECUTIVES),
            "interval_seconds": clock.interval_seconds if clock else PROBE_SECONDS,
            "refresh_interval_seconds": clock.interval_seconds if clock else REFRESH_SECONDS,
            "backup_interval_seconds": clock.backup_interval_seconds if clock else BACKUP_SECONDS,
            "providers": "disabled",
        },
        "physical_model_calls": 0,
    }
    write_status(receipt, status)
    with SoakJournal(output / "events.jsonl") as events:
        events.write("preflight", status)
        try:
            status["free_bytes_on_preflight"] = disk_headroom(output)
            with disposable_database(output) as (database, connect):
                service = hosted_fixture(connect, artifacts, full=not smoke, seed=True, clock=clock)
                with tls_application(release_root, release, service, output / "tls") as clients:
                    five_separate_sessions(clients)
                    status.update(
                        _exercise(
                            release_root=release_root,
                            release=release,
                            output=output,
                            service=service,
                            clients=clients,
                            status=status,
                            events=events,
                            artifacts=artifacts,
                            database=database,
                            fixture_exports=fixture_exports,
                            smoke=smoke,
                            preflight=preflight,
                            inputs=inputs,
                            clock=clock,
                        )
                    )
        except BaseException as error:
            description = str(error)[:500]
            status.update(status="failed", error=type(error).__name__, detail=description)
            events.write("failed", {"error": type(error).__name__, "detail": description})
            write_status(receipt, status)
            raise
        events.write("finished", status)
        write_status(receipt, status)
    return status


def _exercise(
    *,
    release_root,
    release,
    output,
    service,
    clients,
    status,
    events,
    artifacts,
    database,
    fixture_exports,
    smoke,
    preflight,
    inputs,
    clock,
):
    last_import = time.monotonic()
    latest, received, source_sha = publish_invoice(clients["importer"], None)
    original_answers = {}
    for role in EXECUTIVES:
        answer = invoice_ask(clients[role], latest, f"{role}-original")
        proof_read(answer, clients[role], latest, received, source_sha)
        original_answers[role] = answer
    other_answer = "/api/ask/" + original_answers[EXECUTIVES[0]]["conversation_id"]
    clients[EXECUTIVES[1]].request("GET", other_answer, status=403)
    assert service.model_calls == 0
    seed_as_of = clock.now() - timedelta(seconds=1) if clock else datetime.now(UTC)
    initial = publish_analytics(clients, fixture_exports, {}, 1, as_of=seed_as_of)
    revisions = initial.get("revisions", {})
    checkpoint = output / "checkpoint-0"
    recovery_inputs = dict(
        output=output,
        events=events,
        release_root=release_root,
        release=release,
        service=service,
        clients=clients,
        original_answers=original_answers,
        database=database,
        artifacts=artifacts,
        full=not smoke,
        clock=clock,
    )
    recovery = backup_drill(
        **recovery_inputs,
        backup_path=checkpoint,
        imported_at=last_import,
        latest_invoice=(latest, received),
    )
    start_wall, start_monotonic = datetime.now(UTC), time.monotonic()
    status.update(status="running", started_at=start_wall.isoformat())
    write_status(output / "status.json", status)
    events.write("begin", status)
    schedule_start = clock.elapsed_seconds if clock else start_monotonic
    probe_interval = status["configuration"]["interval_seconds"]
    refresh_interval = status["configuration"]["refresh_interval_seconds"]
    backup_interval = status["configuration"]["backup_interval_seconds"]
    samples = SoakSamples(clock.now() if clock else start_wall, schedule_start, probe_interval)
    next_refresh = schedule_start
    next_backup = schedule_start + backup_interval
    last_backup = last_import
    deadline = schedule_start + FULL_SOAK_SECONDS
    sequence = 1
    with ThreadPoolExecutor(max_workers=len(EXECUTIVES)) as workers:
        while True:
            sequence += 1
            round_start = time.monotonic()
            scheduled_at = clock.elapsed_seconds if clock else round_start
            if scheduled_at >= next_refresh:
                last_import = round_start
                latest, received, source_sha = publish_invoice(clients["importer"], latest)
                facts = invoice_query(clients[EXECUTIVES[0]], latest)
                assert facts["revision"] == latest and facts["lines"][0]["net_received"] == received
                elapsed = time.monotonic() - round_start
                if fixture_exports:
                    refreshed = publish_analytics(
                        clients,
                        fixture_exports,
                        revisions,
                        sequence,
                        as_of=clock.now() if clock else datetime.now(UTC),
                    )
                    revisions = refreshed["revisions"]
                    elapsed = time.monotonic() - round_start
                samples.observe_refresh(elapsed)
                next_refresh = scheduled_at + refresh_interval
                events.write(
                    "erp_refresh",
                    {
                        "invoice_revision": latest["logical_revision"],
                        "analytics_revisions": revisions,
                        "observed_seconds": elapsed,
                        "raw_sha256": source_sha,
                        **({"simulated_elapsed_seconds": scheduled_at} if clock else {}),
                    },
                )
            futures = [
                workers.submit(
                    executive_round,
                    clients[role],
                    latest,
                    received,
                    source_sha,
                    f"{role}-round-{sequence}",
                    revisions,
                    fixture_exports,
                )
                for role in EXECUTIVES
            ]
            durations = [future.result() for future in futures]
            observed = datetime.now(UTC)
            monotonic = time.monotonic()
            schedule_now = clock.elapsed_seconds if clock else monotonic
            observed_at = clock.now() if clock else observed
            samples.round(
                observed_at,
                schedule_now,
                {operation: [row[operation] for row in durations] for operation in durations[0]},
            )
            assert service.model_calls == 0
            result = samples.verdict(observed_at, schedule_now)
            if clock:
                result = clock.receipt(result, monotonic - start_monotonic)
            result.update(
                {
                    "last_probe_at": observed.isoformat(),
                    "physical_model_calls": 0,
                    "free_bytes": disk_headroom(output),
                }
            )
            events.write(
                "signed_round",
                {
                    "invoice_revision": latest["logical_revision"],
                    "requests_seconds": durations,
                    "elapsed_seconds": result["elapsed_seconds"],
                    **({"simulated_elapsed_seconds": schedule_now} if clock else {}),
                },
            )
            write_status(
                output / "status.json",
                {**status, **result, "replacement_drill": recovery},
            )
            if smoke or preflight or schedule_now >= deadline:
                break
            if not clock and monotonic - last_backup > 15 * 60:
                raise AssertionError("The most recent synthetic recovery point is too old")
            if schedule_now >= next_backup:
                size = sum(path.stat().st_size for path in checkpoint.rglob("*") if path.is_file())
                disk_headroom(output, size)
                if workload_inputs(full=not smoke) != inputs:
                    raise ValueError("The pinned soak workload changed")
                verify_release(
                    release_root / "release.json",
                    static_root=release_root / "plugins/web/client/dist",
                )
                next_path = output / f"checkpoint-{sequence}"
                manifest = snapshot_workspaces(artifacts, next_path, database)
                events.write(
                    "backup",
                    {**manifest, **({"simulated_elapsed_seconds": schedule_now} if clock else {})},
                )
                if checkpoint.name != "checkpoint-0":
                    if checkpoint.parent != output or checkpoint.is_symlink():
                        raise RuntimeError("The owned checkpoint changed before rotation")
                    shutil.rmtree(checkpoint)
                checkpoint = next_path
                last_backup = monotonic
                next_backup = schedule_now + backup_interval
            if clock:
                clock.advance()
                continue
            sleep_seconds = min(round_start + probe_interval, deadline) - time.monotonic()
            if sleep_seconds > 0:
                time.sleep(sleep_seconds)
    if clock:
        result["final_replacement_drill"] = backup_drill(
            **recovery_inputs,
            backup_path=output / "checkpoint-final",
            imported_at=last_import,
            latest_invoice=(latest, received),
            replacement_name="replacement-final",
        )
    verify_release(
        release_root / "release.json", static_root=release_root / "plugins/web/client/dist"
    )
    if workload_inputs(full=not smoke) != inputs:
        raise ValueError("The pinned soak workload changed")
    schedule_complete = result["simulation_complete"] if clock else result["complete"]
    if not result["thresholds_passed"] or (not (smoke or preflight) and not schedule_complete):
        raise AssertionError("The soak exceeded its timing limits or missed scheduled probes")
    result.update(
        status=(
            "simulation_passed"
            if clock
            else "smoke_passed"
            if smoke or preflight
            else "duration_and_samples_passed"
        ),
        release_id=release.release_id,
        replacement_drill=recovery,
        service_hours=(datetime.now(UTC) - start_wall) / timedelta(hours=1),
        independent_signed_executives=len(EXECUTIVES),
    )
    if clock:
        result["elapsed_seconds"] = time.monotonic() - start_monotonic
    return result
