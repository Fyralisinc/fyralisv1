"""Frozen Alpen continuation worker. Launch only after explicit run authorization.

This is the worker tested by the repository gate; historical workers are immutable.
"""

import argparse
import hashlib
import json
import re
import signal
import subprocess
import time
import traceback
from pathlib import Path

import psycopg
import tiktoken
from psycopg.rows import dict_row

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport
from fyralis.semantic_loop import RunCapability, SemanticExecutionConfig

TENANT = "tenant-alpen"
PRINCIPAL = PrincipalContext(
    tenant_id=TenantId(TENANT),
    principal_id=PrincipalId("source-trial-live-think"),
    policy_version=1,
)


def read(path):
    return json.loads(Path(path).read_text())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, default=str) + "\n")
    temporary.replace(path)


def append(path, value):
    with Path(path).open("a") as stream:
        stream.write(json.dumps({"unix_time": time.time(), **value}, default=str) + "\n")


def request_digest(prompt, schema):
    return hashlib.sha256(
        json.dumps({"prompt": prompt, "schema": schema}, sort_keys=True).encode()
    ).hexdigest()


def notify_exit(bundle, status):
    """Best effort local notification; failure must never mask the worker result."""
    append(bundle / "notifications.jsonl", {"status": status, "event": "worker_exit"})
    try:
        result = subprocess.run(
            ["osascript", "-", status],
            input=(
                "on run argv\ndisplay notification (item 1 of argv) "
                'with title "Alpen worker"\nend run\n'
            ),
            text=True,
            capture_output=True,
            timeout=5,
            check=False,
        )
        append(
            bundle / "notifications.jsonl",
            {"event": "desktop_delivery", "exit_code": result.returncode},
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        append(
            bundle / "notifications.jsonl",
            {"event": "desktop_delivery_failed", "type": type(error).__name__},
        )


class RecordedProvider(CodexCliProvider):
    def __init__(self, folder, *, replay=None, call_cap=1):
        self.folder = folder
        self.calls = 0
        self.repair_requests = 0
        self.provider_seconds = 0.0
        self.replay = replay
        self.replayed = False
        if call_cap not in (0, 1):
            raise ValueError("semantic physical call cap must be zero or one")
        self.call_cap = call_cap
        super().__init__(
            CodexCliConfig(
                model="gpt-6-sol",
                reasoning_effort="high",
                timeout_seconds=1800,
                stop_on_tool_rejection=True,
            ),
            diagnostic_sink=lambda value: append(folder / "events.jsonl", value),
            mcp_event_sink=lambda value: append(folder / "mcp-events.jsonl", value),
            mcp_tool_result_sink=lambda value: append(folder / "tool-results.jsonl", value),
        )

    def _run_structured_stage(self, *, prompt, schema, **kwargs):
        stage = kwargs.get("stage_slug")
        if self.replay and not self.replayed:
            if (
                stage != self.replay["stage"]
                or request_digest(prompt, schema) != self.replay["request_sha256"]
            ):
                raise RuntimeError("saved_response_request_mismatch: audit context before replay")
            response = Path(self.replay["response"])
            if digest(response) != self.replay["response_sha256"]:
                raise RuntimeError("saved_response_hash_mismatch")
            self.replayed = True
            write(self.folder / "saved-response-replay.json", self.replay)
            return response.read_bytes()
        if self.calls >= self.call_cap:
            self.repair_requests += 1
            write(
                self.folder / "repair-stop.json",
                {
                    "repair_requested": True,
                    "executed_repair_calls": 0,
                    "physical_calls": self.calls,
                    "stage": stage,
                },
            )
            # Preserve the exact repair input for provider-free diagnosis/replay.
            write(self.folder / "blocked-request.json", {"prompt": prompt, "schema": schema})
            raise RuntimeError("repair_paused_before_second_model_call")
        self.calls += 1
        write(self.folder / f"call-{self.calls}-request.json", {"prompt": prompt, "schema": schema})
        started = time.monotonic()
        write(
            self.folder / "call-started.json",
            {"physical_call": self.calls, "stage": stage, "unix_time": time.time()},
        )
        try:
            raw = super()._run_structured_stage(prompt=prompt, schema=schema, **kwargs)
            (self.folder / f"call-{self.calls}-response.json").write_bytes(raw)
            return raw
        finally:
            elapsed = time.monotonic() - started
            self.provider_seconds += elapsed
            append(
                self.folder / "call-summaries.jsonl",
                {
                    "physical_call": self.calls,
                    "stage": stage,
                    "provider_wall_seconds": elapsed,
                    "reported_usage": self.consume_reported_usage(),
                },
            )


class RecordedEmbeddings:
    model_digest = OpenAIEmbeddingTransport.model_digest
    dimensions = OpenAIEmbeddingTransport.dimensions

    def __init__(self, folder, *, api_key=None):
        self.folder = folder
        self.calls = self.tokens = self.request_tokens = 0
        self.tokenizer = tiktoken.get_encoding("cl100k_base")
        self.inner = OpenAIEmbeddingTransport(
            api_key=api_key, max_attempts=3, diagnostic_sink=self.event
        )

    def event(self, value):
        if value["event"] == "embedding_attempt_started":
            if self.calls >= 64 or self.tokens + self.request_tokens > 500000:
                raise RuntimeError("embedding_physical_budget_exhausted")
            self.calls += 1
            self.tokens += self.request_tokens
        append(
            self.folder / "embedding-calls.jsonl",
            {
                **value,
                "physical_calls": self.calls,
                "charged_input_tokens": self.tokens,
                "request_input_tokens": self.request_tokens,
            },
        )

    def embed(self, texts):
        sizes = [len(self.tokenizer.encode(text, disallowed_special=())) for text in texts]
        if max(sizes, default=0) > 8000 or sum(sizes) > 100000:
            raise ValueError("embedding_input_bound")
        self.request_tokens = sum(sizes)
        return self.inner.embed(texts)


def repair_scope(folder):
    path = folder / "blocked-request.json"
    if not path.exists():
        return {}
    prompt = read(path)["prompt"]
    for marker in ("PROPOSAL_TARGET_REVIEW_JSON", "PROPOSAL_REVIEW_JSON"):
        match = re.search(marker + r"_BEGIN\n(.*?)\n" + marker + "_END", prompt, re.S)
        if match:
            packet = json.loads(match.group(1))
            # Only copy diagnostic selectors; source text and proposed answers stay in receipts.
            return {key: packet[key] for key in ("issues", "editable_rows") if key in packet} | {
                "target_paths": [target["path"] for target in packet.get("targets", [])],
            }
    marker = "REPAIR ONE JOINT DECISION:"
    if marker in prompt:
        tail = prompt.split(marker, 1)[1]
        for line in tail.splitlines():
            if line.startswith("{"):
                packet = json.loads(line)
                return {
                    key: packet[key]
                    for key in ("code", "path", "error", "errors", "semantic_rows")
                    if key in packet
                }
    return {"scope": "not_extracted", "action": "inspect blocked-request.json before repair"}


def metadata_events(folder, name):
    path = folder / name
    if not path.exists():
        return []
    events = []
    for line in path.read_text().splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            events.append({"event": "truncated_metadata_line"})
    return events


def failure_summary(folder):
    """Metadata only: never infer root cause or semantic validity from saved answers."""
    failure = read(folder / "failure.json") if (folder / "failure.json").exists() else {}
    repair = read(folder / "repair-stop.json") if (folder / "repair-stop.json").exists() else {}
    summary = (
        read(folder / "execution-summary.json")
        if (folder / "execution-summary.json").exists()
        else {}
    )
    started = read(folder / "call-started.json") if (folder / "call-started.json").exists() else {}
    responses = sorted(p.name for p in folder.glob("call-*-response.json"))
    embedding = []
    if (folder / "embedding-calls.jsonl").exists():
        embedding = [
            json.loads(line) for line in (folder / "embedding-calls.jsonl").read_text().splitlines()
        ]
    phases = metadata_events(folder, "host-phases.jsonl")
    tools = metadata_events(folder, "mcp-events.jsonl")
    failed_phases = [event for event in phases if event.get("succeeded") is False]
    failed_tools = [event for event in tools if event.get("error_code")]
    classification = "inspect_diagnostics"
    if repair:
        classification = "validate_saved_response_then_localized_review_if_needed"
    elif responses:
        classification = "validate_saved_response_before_any_new_call"
    elif failure.get("physical_calls", 0) == 0:
        classification = "fix_preparation_before_model_call"
    else:
        classification = "no_saved_response_investigate_before_retry"
    return {
        "batch": int(folder.name.removeprefix("batch-")),
        "stage": failure.get("stage", repair.get("stage", started.get("stage", "unknown"))),
        "failed_host_phase": failed_phases[-1].get("phase") if failed_phases else None,
        "last_tool_failure": failed_tools[-1] if failed_tools else None,
        "affected_scope": repair_scope(folder),
        "error_type": failure.get("type"),
        "error": failure.get("message"),
        "physical_calls": failure.get("physical_calls", summary.get("physical_calls", 0)),
        "repair_requests": failure.get("repair_requests", summary.get("repair_requests", 0)),
        "saved_responses": responses,
        "saved_response_validity": "not_yet_validated",
        "last_embedding_event": embedding[-1] if embedding else None,
        "recovery_action": classification,
        "repair_input": "blocked-request.json"
        if (folder / "blocked-request.json").exists()
        else None,
        "publication": {
            k: summary[k]
            for k in ("exact_route_publication", "expected_routes", "published_routes")
            if k in summary
        },
    }


def published(connect):
    with connect() as connection:
        return {
            r[0]
            for r in connection.execute(
                "SELECT event_id FROM evidence.route_outbox "
                "WHERE tenant_id=%s AND status='published'",
                (TENANT,),
            )
        }


def run_batch(bundle, batch, config, connect, *, replay=None, call_cap=1):
    folder = bundle / f"batch-{batch['ordinal']:04d}"
    folder.mkdir()  # Never overwrite a failed or partial attempt.
    started = time.monotonic()
    stage = "source_preflight"
    provider = None
    write(bundle / "progress.json", {"status": "running", "batch_ordinal": batch["ordinal"]})
    try:
        with connect() as connection:
            cursor = connection.cursor(row_factory=dict_row)
            sources = cursor.execute(
                "SELECT * FROM evidence.items WHERE tenant_id=%s AND evidence_id=ANY(%s)",
                (TENANT, batch["evidence_ids"]),
            ).fetchall()
            pending = {
                r["event_id"]
                for r in cursor.execute(
                    "SELECT event_id FROM evidence.route_outbox "
                    "WHERE tenant_id=%s AND event_id=ANY(%s) AND status='pending'",
                    (TENANT, batch["route_event_ids"]),
                )
            }
        if len(sources) != len(batch["evidence_ids"]) or pending != set(batch["route_event_ids"]):
            raise RuntimeError("frozen_source_or_route_preflight_mismatch")
        write(folder / "original-sources.json", sources)
        stage = "provider_construction"
        provider = RecordedProvider(folder, replay=replay, call_cap=call_cap)
        stage = "embedding_construction"
        embeddings = RecordedEmbeddings(folder)
        stage = "runtime_composition"
        app = compose_runtime(
            connect,
            provider,
            identity_model=provider,
            semantic_config=config,
            state_embedding_transport=embeddings,
            normal_write_capabilities=frozenset(
                {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
            ),
        )
        before = published(connect)
        stage = "assimilation"
        result = SharedIdentityBatchRunner(
            app,
            provider,
            app.config,
            phase_sink=lambda value: append(folder / "host-phases.jsonl", value),
        ).run(
            PRINCIPAL,
            tuple(EvidenceId(item) for item in batch["evidence_ids"]),
            route_event_ids=tuple(batch["route_event_ids"]),
        )
        write(folder / "result.json", result.model_dump(mode="json"))
        stage = "publication_verification"
        after = published(connect)
        exact = after - before == set(batch["route_event_ids"]) and before <= after
        write(
            folder / "execution-summary.json",
            {
                "batch_ordinal": batch["ordinal"],
                "status": result.batch.status.value,
                "exact_route_publication": exact,
                "physical_calls": provider.calls,
                "repair_requests": provider.repair_requests,
                "provider_wall_seconds": provider.provider_seconds,
                "outside_provider_seconds": time.monotonic() - started - provider.provider_seconds,
                "expected_routes": len(batch["route_event_ids"]),
                "published_routes": len(after & set(batch["route_event_ids"])),
                "wall_seconds": time.monotonic() - started,
            },
        )
        if result.batch.status.value != "complete" or not exact:
            raise RuntimeError("inexact_publication_or_incomplete_batch")
        write(
            bundle / "progress.json",
            {"status": "batch_complete", "batch_ordinal": batch["ordinal"]},
        )
    except BaseException as error:
        write(
            folder / "failure.json",
            {
                "type": type(error).__name__,
                "message": str(error),
                "stage": stage,
                "physical_calls": provider.calls if provider else 0,
                "repair_requests": provider.repair_requests if provider else 0,
                "traceback": traceback.format_exc(),
                "wall_seconds": time.monotonic() - started,
            },
        )
        write(folder / "recovery-summary.json", failure_summary(folder))
        write(bundle / "progress.json", {"status": "failed", "batch_ordinal": batch["ordinal"]})
        raise


def verify_bundle(bundle):
    manifest = read(bundle / "manifest.json")
    if "parent_bundle" in manifest:
        parent = Path(manifest["parent_bundle"])
        if digest(parent / "manifest.json") != manifest["parent_manifest_sha256"]:
            raise RuntimeError("parent_manifest_changed")
        original = read(parent / "manifest.json")
        frozen = {batch["ordinal"]: batch for batch in original["batches"]}
        if not manifest["batches"] or any(
            frozen.get(batch["ordinal"]) != batch for batch in manifest["batches"]
        ):
            raise RuntimeError("frozen_membership_changed")
        if (
            manifest["database"] == original["database"]
            or manifest["source_database"] != original["database"]
        ):
            raise RuntimeError("continuation_database_must_be_isolated")
    for name, checksum in manifest["runtime_file_hashes"].items():
        if digest(bundle / "runtime" / name) != checksum:
            raise RuntimeError(f"frozen_runtime_changed: {name}")
    if (
        read(bundle / "gate-acceptance.json")["runtime_file_hashes"]
        != manifest["runtime_file_hashes"]
    ):
        raise RuntimeError("gate_runtime_mismatch")
    if not read(bundle / "gate-acceptance.json")["passed"]:
        raise RuntimeError("gate_not_passed")
    return manifest


def run(bundle):
    status = "failed"
    try:
        manifest = verify_bundle(bundle)
        config = SemanticExecutionConfig.model_validate(manifest["configuration"])

        def connect():
            return psycopg.connect(dbname=manifest["database"])

        through = manifest.get("through_batch", manifest["batches"][-1]["ordinal"])
        if through not in [batch["ordinal"] for batch in manifest["batches"]]:
            raise RuntimeError("stop_batch_not_in_frozen_plan")
        for batch in manifest["batches"]:
            if batch["ordinal"] > through:
                break
            replay = manifest.get("replay") if batch == manifest["batches"][0] else None
            cap = manifest.get("first_batch_call_cap", 1) if batch == manifest["batches"][0] else 1
            run_batch(bundle, batch, config, connect, replay=replay, call_cap=cap)
        status = "complete"
        write(
            bundle / "progress.json",
            {"status": status, "through_batch": through},
        )
    finally:
        notify_exit(bundle, status)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)

    def interrupted(_signum, _frame):
        raise KeyboardInterrupt("worker stopped by signal")

    signal.signal(signal.SIGTERM, interrupted)
    run(parser.parse_args().bundle.resolve())
