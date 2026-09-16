"""Run the deterministic provider-free Jira trial scale rehearsal."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import threading
import time
import tracemalloc
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import parse_qs, urlsplit

import psycopg
from psycopg import Connection
from pydantic import Field, SecretStr, model_validator

from fyralis.app.compose import compose_runtime
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialScriptedThinkControllerV1,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)
from fyralis.app.source_trial_jira import JiraTrialSourceImporterV3
from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    JiraCloudCaptureClientV1,
    JiraCloudCaptureLimitsV1,
    JiraCloudTrialInstallationConfigV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
    normalize_jira_trial_capture_v2,
)
from fyralis.connectors.runtime import JiraTrialObservationSpoolV2, TrialFileCustody
from fyralis.foundation import (
    Contract,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.ingestion import JiraIssueObservationPayloadV2, NormalizedObservationV2
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    NoChangeCall,
    SemanticExecutionConfig,
    SemanticTurnRequest,
    SemanticTurnResponse,
)

ConnectionFactory = Callable[[], Connection[Any]]


class JiraScaleProfileV1(Contract):
    schema_version: Literal["jira-scale-profile-v1"] = "jira-scale-profile-v1"
    project_count: Annotated[int, Field(ge=2, le=100)] = 2
    issues_per_project: Annotated[int, Field(ge=2, le=100_000)] = 500
    comments_per_issue: Annotated[int, Field(ge=2, le=1_000)] = 10
    page_size: Annotated[int, Field(ge=2, le=100)] = 100
    long_body_characters: Annotated[int, Field(ge=1_000, le=1_000_000)] = 20_000
    assimilation_batch_size: Annotated[int, Field(ge=2, le=100)] = 20


class JiraScaleRehearsalReceiptV1(Contract):
    schema_version: Literal["jira-trial-scale-rehearsal-v1"] = "jira-trial-scale-rehearsal-v1"
    corpus_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    project_count: Annotated[int, Field(ge=2)]
    issue_count: Annotated[int, Field(ge=1)]
    comment_count: Annotated[int, Field(ge=1)]
    evidence_count: Annotated[int, Field(ge=1)]
    object_count: Annotated[int, Field(ge=1)]
    binding_count: Annotated[int, Field(ge=1)]
    pending_route_count: Annotated[int, Field(ge=1)]
    planned_batch_count: Annotated[int, Field(ge=1)]
    largest_mandatory_batch_characters: Annotated[int, Field(ge=1)]
    physical_call_ceiling: Annotated[int, Field(ge=1)]
    request_count: Annotated[int, Field(ge=1)]
    requests_per_source_record: Annotated[float, Field(gt=0)]
    retry_429_count: Annotated[int, Field(ge=1)]
    retry_503_count: Annotated[int, Field(ge=1)]
    empty_issue_page_count: Annotated[int, Field(ge=1)]
    duplicate_issue_delivery_count: Annotated[int, Field(ge=1)]
    raw_custody_bytes: Annotated[int, Field(ge=1)]
    normalized_spool_bytes: Annotated[int, Field(ge=1)]
    peak_traced_memory_bytes: Annotated[int, Field(ge=1)]
    stage_elapsed_seconds: tuple[tuple[str, Annotated[float, Field(ge=0)]], ...]
    capture_restart_completed: Literal[True]
    credential_free_replay_verified: Literal[True]
    reverse_import_replay_verified: Literal[True]
    scripted_batches_completed: Literal[1]
    scripted_external_model_calls: Literal[0]
    scripted_state_effect_count: Literal[0]
    revision_route_scheduled: Literal[True]
    revision_waited_for_predecessor: Literal[True]

    @model_validator(mode="after")
    def exact_gate(self) -> JiraScaleRehearsalReceiptV1:
        if self.evidence_count != self.issue_count + self.comment_count:
            raise ValueError("scale Evidence count does not match the source corpus")
        expected_stages = (
            "capture_with_restart",
            "normalize",
            "canonical_import",
            "reverse_import_replay",
            "revision_import",
            "think_preflight",
            "scripted_think_batch",
            "revision_reconciliation",
        )
        if tuple(name for name, _ in self.stage_elapsed_seconds) != expected_stages:
            raise ValueError("scale receipt requires every named stage exactly once and in order")
        if self.scripted_external_model_calls != 0 or self.scripted_state_effect_count != 0:
            raise ValueError("scale rehearsal must remain provider-free and State-free")
        return self


class SyntheticJiraCorpusV1:
    """Generate Jira-shaped JSON deterministically without retaining customer-like input."""

    def __init__(self, profile: JiraScaleProfileV1) -> None:
        self.profile = profile
        self.project_ids = tuple(str(10_001 + index) for index in range(profile.project_count))
        self.issue_count = profile.project_count * profile.issues_per_project
        self.comment_count = self.issue_count * profile.comments_per_issue
        digest_basis = profile.model_dump_json().encode()
        self.digest = hashlib.sha256(digest_basis).hexdigest()

    @property
    def has_long_adf(self) -> bool:
        return self.profile.long_body_characters >= 1_000

    @property
    def has_mixed_adf(self) -> bool:
        return self.issue_count >= 2 and self.comment_count >= 2

    @property
    def has_repeated_actors(self) -> bool:
        return self.issue_count > 4

    @property
    def has_same_name_distinct_actors(self) -> bool:
        return self.issue_count > 1

    @staticmethod
    def _actor(index: int) -> dict[str, str]:
        actor_id = index % 8
        display = "Alex Example" if actor_id in {0, 1} else f"Synthetic Actor {actor_id}"
        return {"accountId": f"synthetic-account-{actor_id}", "displayName": display}

    def _adf(self, text: str, variant: int) -> dict[str, object]:
        if variant % 3 == 0:
            content: list[dict[str, object]] = [
                {"type": "paragraph", "content": [{"type": "text", "text": text}]}
            ]
        elif variant % 3 == 1:
            content = [
                {
                    "type": "bulletList",
                    "content": [
                        {
                            "type": "listItem",
                            "content": [
                                {
                                    "type": "paragraph",
                                    "content": [{"type": "text", "text": text}],
                                }
                            ],
                        }
                    ],
                }
            ]
        else:
            content = [
                {
                    "type": "table",
                    "content": [
                        {
                            "type": "tableRow",
                            "content": [
                                {
                                    "type": "tableCell",
                                    "content": [{"type": "text", "text": text}],
                                },
                                {
                                    "type": "tableCell",
                                    "content": [{"type": "emoji", "attrs": {"text": "✅"}}],
                                },
                            ],
                        }
                    ],
                }
            ]
        return {"version": 1, "type": "doc", "content": content}

    def issues(self, project_id: str) -> tuple[dict[str, object], ...]:
        project_index = self.project_ids.index(project_id)
        result: list[dict[str, object]] = []
        for local_index in range(self.profile.issues_per_project):
            ordinal = project_index * self.profile.issues_per_project + local_index
            issue_id = str(20_001 + ordinal)
            issue_key = f"SYN{project_index + 1}-{local_index + 1}"
            description = f"Synthetic issue {ordinal} exercises deterministic Jira ingestion. "
            if ordinal == 0:
                description += "L" * self.profile.long_body_characters
            occurred = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=ordinal)
            result.append(
                {
                    "id": issue_id,
                    "key": issue_key,
                    "fields": {
                        "assignee": self._actor(ordinal + 1),
                        "comment": {"total": self.profile.comments_per_issue},
                        "created": occurred.isoformat(timespec="milliseconds"),
                        "description": self._adf(description, ordinal),
                        "issuetype": {"name": "Task" if ordinal % 2 == 0 else "Bug"},
                        "labels": ["synthetic", f"cohort-{ordinal % 5}"],
                        "priority": {"name": "High" if ordinal % 7 == 0 else "Medium"},
                        "project": {
                            "id": project_id,
                            "key": f"SYN{project_index + 1}",
                            "name": f"Synthetic Project {project_index + 1}",
                        },
                        "reporter": self._actor(ordinal),
                        "status": {
                            "name": "In Progress" if ordinal % 3 else "Open",
                            "statusCategory": {"key": "indeterminate"},
                        },
                        "summary": f"Synthetic issue {ordinal}",
                        "updated": (occurred + timedelta(seconds=30)).isoformat(
                            timespec="milliseconds"
                        ),
                    },
                }
            )
        return tuple(result)

    def comments(self, issue_id: str) -> tuple[dict[str, object], ...]:
        issue_ordinal = int(issue_id) - 20_001
        result: list[dict[str, object]] = []
        for index in range(self.profile.comments_per_issue):
            comment_id = str(30_000_001 + issue_ordinal * self.profile.comments_per_issue + index)
            text = f"Synthetic comment {index} for issue {issue_id}."
            if issue_ordinal == 0 and index == 0:
                text += " C" * (self.profile.long_body_characters // 2)
            occurred = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(
                minutes=issue_ordinal, seconds=index
            )
            result.append(
                {
                    "id": comment_id,
                    "author": self._actor(issue_ordinal + index + 2),
                    "body": self._adf(text, issue_ordinal + index),
                    "created": occurred.isoformat(timespec="milliseconds"),
                    "updated": occurred.isoformat(timespec="milliseconds"),
                    "visibility": None,
                }
            )
        return tuple(result)


class _SyntheticServerState:
    def __init__(self, corpus: SyntheticJiraCorpusV1) -> None:
        self.corpus = corpus
        self.requests: list[str] = []
        self.retry_429_count = 0
        self.retry_503_count = 0
        self.empty_issue_page_count = 0
        self.duplicate_issue_delivery_count = 0
        self._identity_failed = False
        self._search_failed = False
        self._empty_served = False
        self._lock = threading.Lock()

    def response(self, method: str, path: str, body: bytes) -> tuple[int, dict[str, str], bytes]:
        with self._lock:
            self.requests.append(f"{method} {path}")
            parsed = urlsplit(path)
            if parsed.path == "/rest/api/3/myself":
                if not self._identity_failed:
                    self._identity_failed = True
                    self.retry_429_count += 1
                    return 429, {"Retry-After": "0"}, b"rate limited"
                return (
                    200,
                    {},
                    _json_bytes({"accountId": "synthetic-owner", "displayName": "Synthetic Owner"}),
                )
            if parsed.path == "/rest/api/3/search/jql":
                if not self._search_failed:
                    self._search_failed = True
                    self.retry_503_count += 1
                    return 503, {}, b"temporary"
                request = json.loads(body)
                project_id = str(request["jql"]).split()[2]
                token = request.get("nextPageToken")
                offset = 0 if token is None else int(str(token).removeprefix("empty:"))
                if (
                    project_id == self.corpus.project_ids[-1]
                    and offset == self.corpus.profile.page_size
                    and token == str(offset)
                    and not self._empty_served
                ):
                    self._empty_served = True
                    self.empty_issue_page_count += 1
                    return (
                        200,
                        {},
                        _json_bytes(
                            {
                                "issues": [],
                                "isLast": False,
                                "nextPageToken": f"empty:{offset}",
                            }
                        ),
                    )
                issues = self.corpus.issues(project_id)
                page = list(issues[offset : offset + self.corpus.profile.page_size])
                if offset and page:
                    page.insert(0, issues[offset - 1])
                    self.duplicate_issue_delivery_count += 1
                next_offset = offset + self.corpus.profile.page_size
                is_last = next_offset >= len(issues)
                return (
                    200,
                    {},
                    _json_bytes(
                        {
                            "issues": page,
                            "isLast": is_last,
                            "nextPageToken": None if is_last else str(next_offset),
                        }
                    ),
                )
            if parsed.path.startswith("/rest/api/3/issue/") and parsed.path.endswith("/comment"):
                issue_id = parsed.path.split("/")[5]
                query = parse_qs(parsed.query)
                offset = int(query.get("startAt", ["0"])[0])
                comments = self.corpus.comments(issue_id)
                comment_page = comments[offset : offset + self.corpus.profile.page_size]
                return (
                    200,
                    {},
                    _json_bytes(
                        {
                            "comments": list(comment_page),
                            "startAt": offset,
                            "maxResults": self.corpus.profile.page_size,
                            "total": len(comments),
                        }
                    ),
                )
            return 404, {}, b"not found"


def _json_bytes(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


@contextmanager
def _serve(corpus: SyntheticJiraCorpusV1) -> Iterator[tuple[str, _SyntheticServerState]]:
    state = _SyntheticServerState(corpus)

    class Handler(BaseHTTPRequestHandler):
        def _respond(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            status, headers, payload = state.response(self.command, self.path, body)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(payload)

        do_GET = _respond
        do_POST = _respond

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _configuration(corpus: SyntheticJiraCorpusV1) -> JiraCloudTrialInstallationConfigV1:
    return JiraCloudTrialInstallationConfigV1(
        tenant_id=TenantId("tenant-jira-scale"),
        source_instance_id=SourceInstanceId("jira:synthetic-scale"),
        connector_installation_id="installation-jira-scale",
        installation_generation=1,
        enabled=True,
        site_url="https://synthetic-scale.atlassian.net",
        account_email="scale@example.invalid",
        expected_account_id="synthetic-owner",
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_SYNTHETIC_JIRA_TOKEN"
        ),
        allowed_project_ids=frozenset(corpus.project_ids),
        http_limits=SourceHttpLimitsV1(),
    )


def _limits(corpus: SyntheticJiraCorpusV1) -> JiraCloudCaptureLimitsV1:
    profile = corpus.profile
    return JiraCloudCaptureLimitsV1(
        page_size=profile.page_size,
        acquisition_workers=min(16, corpus.issue_count),
        max_issue_pages_per_project=(profile.issues_per_project // profile.page_size) + 3,
        max_comment_pages_per_issue=(profile.comments_per_issue // profile.page_size) + 2,
        max_issues=corpus.issue_count,
        max_comments=corpus.comment_count,
        max_requests=corpus.issue_count * 3 + corpus.comment_count + 100,
        max_issue_description_characters=profile.long_body_characters + 1_000,
        max_comment_characters=profile.long_body_characters + 1_000,
    )


def _bytes_under(path: Path) -> int:
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _revision(value: NormalizedObservationV2) -> NormalizedObservationV2:
    payload = value.payload
    if not isinstance(payload, JiraIssueObservationPayloadV2):
        raise ValueError("scale revision requires a Jira issue")
    updated = payload.updated_at + timedelta(minutes=1)
    revision = updated.isoformat(timespec="microseconds")
    data = value.model_dump(mode="python")
    data.update(
        provider_revision_id=revision,
        immutable_event_id=f"{value.provider_item_id}:{revision}",
        source_updated_at=updated,
        payload=payload.model_copy(
            update={
                "status": "Done",
                "status_category": "done",
                "updated_at": updated,
            }
        ),
    )
    return NormalizedObservationV2.model_validate(data, strict=True)


class _ProviderFreeNoChange:
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        return SemanticTurnResponse(
            calls=(NoChangeCall(reason=f"provider-free scale {request.mode.value}"),)
        )


def run_rehearsal(
    connect: ConnectionFactory,
    artifact_root: Path,
    receipt_path: Path,
    *,
    profile: JiraScaleProfileV1 | None = None,
) -> JiraScaleRehearsalReceiptV1:
    selected = profile or JiraScaleProfileV1()
    corpus = SyntheticJiraCorpusV1(selected)
    configuration = _configuration(corpus)
    limits = _limits(corpus)
    artifact_root.mkdir(parents=True, exist_ok=False)
    artifact_root.chmod(0o700)
    timings: list[tuple[str, float]] = []

    def timed(name: str, operation: Callable[[], Any]) -> Any:
        started = time.perf_counter()
        result = operation()
        timings.append((name, round(time.perf_counter() - started, 6)))
        return result

    tracemalloc.start()
    with _serve(corpus) as (base_url, server_state):
        capture_root = artifact_root / "capture"
        checkpoints = 0

        def interrupt(stage: str) -> None:
            nonlocal checkpoints
            if stage == "checkpoint_durable":
                checkpoints += 1
                if checkpoints == 3:
                    raise RuntimeError("synthetic scale capture interruption")

        custody = TrialFileCustody(capture_root, after_stage=interrupt)
        client = JiraCloudCaptureClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-jira-token")),
            limits=limits,
            provider_free_base_url=base_url,
            sleep=lambda _: None,
        )
        started = time.perf_counter()
        try:
            client.capture(custody)
        except RuntimeError as error:
            if str(error) != "synthetic scale capture interruption":
                raise
        else:
            raise RuntimeError("scale capture did not exercise restart")
        custody = TrialFileCustody(capture_root)
        summary = JiraCloudCaptureClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-jira-token")),
            limits=limits,
            provider_free_base_url=base_url,
            sleep=lambda _: None,
        ).capture(custody)
        timings.append(("capture_with_restart", round(time.perf_counter() - started, 6)))

    if summary.issue_count != corpus.issue_count or summary.comment_count != corpus.comment_count:
        raise RuntimeError("scale capture counts differ from the generated corpus")
    capture_manifest = custody.verify_sealed()
    spool = JiraTrialObservationSpoolV2(artifact_root / "spool", capture_manifest)

    def normalize() -> object:
        normalization = normalize_jira_trial_capture_v2(
            custody, configuration, spool, limits=limits
        )
        return spool.seal(
            skips=normalization.skip_reasons,
            truncations=normalization.truncation_reasons,
        )

    spool_manifest = timed("normalize", normalize)
    observations = spool.read_verified()
    if len(observations) != corpus.issue_count + corpus.comment_count:
        raise RuntimeError("normalized scale spool is incomplete")
    reverse_spool = JiraTrialObservationSpoolV2(artifact_root / "reverse-spool", capture_manifest)
    for observation in reversed(observations):
        reverse_spool.stage(observation)
    reverse_manifest = reverse_spool.seal(
        skips=spool_manifest.skips,
        truncations=spool_manifest.truncations,
    )
    if reverse_manifest != spool_manifest:
        raise RuntimeError("reverse staging changed the sealed Jira spool")

    clock = FrozenClock(datetime(2026, 9, 8, 12, 0, tzinfo=UTC))
    importer = JiraTrialSourceImporterV3(connect, clock=clock)
    import_limits = TrialImportLimitsV1(
        max_observations=len(observations),
        max_evidence=len(observations),
        cohort_size=min(25, len(observations)),
        assimilation_batch_size=selected.assimilation_batch_size,
        import_workers=min(16, len(observations)),
    )
    import_path = artifact_root / "import.json"
    imported = timed(
        "canonical_import",
        lambda: importer.run(spool, import_path, limits=import_limits),
    )
    reverse_import_path = artifact_root / "reverse-import.json"
    replay = timed(
        "reverse_import_replay",
        lambda: importer.run(reverse_spool, reverse_import_path, limits=import_limits),
    )
    reverse_verified = (
        imported == replay and import_path.read_bytes() == reverse_import_path.read_bytes()
    )
    if not reverse_verified:
        raise RuntimeError("reverse import replay changed its receipt")

    revision_source = next(
        item for item in observations if isinstance(item.payload, JiraIssueObservationPayloadV2)
    )
    revision_spool = JiraTrialObservationSpoolV2(artifact_root / "revision-spool", capture_manifest)
    revision_spool.stage(_revision(revision_source))
    revision_spool.seal(skips=(), truncations=())
    timed(
        "revision_import",
        lambda: importer.run(revision_spool, artifact_root / "revision-import.json"),
    )

    preflight_path = artifact_root / "preflight.json"
    preflight = timed(
        "think_preflight",
        lambda: TrialThinkPlannerV1(connect).freeze(
            import_path,
            hashlib.sha256(import_path.read_bytes()).hexdigest(),
            TrialThinkControlsV1(
                assimilation_batch_size=selected.assimilation_batch_size,
                semantic_config=SemanticExecutionConfig(
                    prompt_version=STATE_ONLY_PROMPT_VERSION,
                    protocol_version=STATE_ONLY_PROTOCOL_VERSION,
                    bootstrap_max_characters=100_000,
                ),
            ),
            preflight_path,
        ),
    )
    scripted_path = artifact_root / "scripted-think.json"
    scripted = timed(
        "scripted_think_batch",
        lambda: TrialScriptedThinkControllerV1(connect, clock=clock).run(
            preflight_path,
            hashlib.sha256(preflight_path.read_bytes()).hexdigest(),
            scripted_path,
            batch_limit=1,
        ),
    )

    application = compose_runtime(connect, _ProviderFreeNoChange(), clock=clock)
    tenant_id = TenantId("tenant-jira-scale")
    principal = PrincipalContext(
        tenant_id=tenant_id,
        principal_id=PrincipalId("jira-scale-reconciliation"),
        policy_version=1,
    )

    def reconcile() -> tuple[bool, bool]:
        scope = application.reconciliation.route_evidence_once(
            tenant_id, principal, "jira-scale-reconciliation"
        )
        if scope is None:
            return False, False
        results = application.reconciliation.work_once(
            tenant_id, principal, "jira-scale-reconciliation", limit=10
        )
        return True, scope.status.value == "pending" and not results

    revision_scheduled, revision_waited = timed("revision_reconciliation", reconcile)
    _, peak_memory = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    source_records = corpus.issue_count + corpus.comment_count
    credential_free_verified = (
        capture_manifest == custody.verify_sealed() and spool_manifest == spool.verified_manifest()
    )
    if not credential_free_verified:
        raise RuntimeError("credential-free replay verification failed")
    if not revision_scheduled or not revision_waited:
        raise RuntimeError("revision did not exercise the predecessor readiness fence")
    if scripted.completed_batches != 1:
        raise RuntimeError("scale rehearsal must complete exactly one scripted Think batch")
    receipt = JiraScaleRehearsalReceiptV1(
        corpus_digest=corpus.digest,
        project_count=len(corpus.project_ids),
        issue_count=corpus.issue_count,
        comment_count=corpus.comment_count,
        evidence_count=imported.evidence_count,
        object_count=imported.object_count,
        binding_count=imported.binding_count,
        pending_route_count=imported.pending_routes,
        planned_batch_count=len(preflight.batches),
        largest_mandatory_batch_characters=max(
            batch.mandatory_context_characters for batch in preflight.batches
        ),
        physical_call_ceiling=preflight.physical_call_ceiling,
        request_count=len(server_state.requests),
        requests_per_source_record=round(len(server_state.requests) / source_records, 6),
        retry_429_count=server_state.retry_429_count,
        retry_503_count=server_state.retry_503_count,
        empty_issue_page_count=server_state.empty_issue_page_count,
        duplicate_issue_delivery_count=server_state.duplicate_issue_delivery_count,
        raw_custody_bytes=_bytes_under(capture_root),
        normalized_spool_bytes=_bytes_under(artifact_root / "spool"),
        peak_traced_memory_bytes=peak_memory,
        stage_elapsed_seconds=tuple(timings),
        capture_restart_completed=True,
        credential_free_replay_verified=True,
        reverse_import_replay_verified=reverse_verified,
        scripted_batches_completed=scripted.completed_batches,
        scripted_external_model_calls=scripted.model_calls_external,
        scripted_state_effect_count=scripted.state_effect_count,
        revision_route_scheduled=True,
        revision_waited_for_predecessor=True,
    )
    write_private_contract(receipt_path, receipt)
    return receipt


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url-env", required=True)
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--projects", type=int, default=2)
    parser.add_argument("--issues-per-project", type=int, default=500)
    parser.add_argument("--comments-per-issue", type=int, default=10)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--long-body-characters", type=int, default=20_000)
    parser.add_argument("--assimilation-batch-size", type=int, default=20)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    database_url = os.environ.get(args.database_url_env)
    if not database_url:
        raise SystemExit("configured database environment variable is absent or blank")
    receipt = run_rehearsal(
        lambda: psycopg.connect(database_url),
        args.artifact_root,
        args.receipt,
        profile=JiraScaleProfileV1(
            project_count=args.projects,
            issues_per_project=args.issues_per_project,
            comments_per_issue=args.comments_per_issue,
            page_size=args.page_size,
            long_body_characters=args.long_body_characters,
            assimilation_batch_size=args.assimilation_batch_size,
        ),
    )
    print(
        "Jira provider-free scale rehearsal complete: "
        f"issues={receipt.issue_count} comments={receipt.comment_count} "
        f"external_model_calls={receipt.scripted_external_model_calls}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
