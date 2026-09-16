"""Explicit active-incident corpus and semantic-destination gate for demo canary v2."""

from __future__ import annotations

import hashlib
import json
import platform
import re
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from fyralis.foundation import TenantId
from fyralis_evaluation.company_demo import validate_company_demo_corpus
from fyralis_evaluation.corpus import SemanticSlot
from fyralis_evaluation.long_horizon import (
    LongHorizonCheckpoint,
    LongHorizonCorpusManifest,
    LongHorizonEntity,
    LongHorizonFact,
    LongHorizonMaterializedCompany,
    LongHorizonMaterializedCorpus,
    LongHorizonOracleEvent,
    LongHorizonQuestion,
    LongHorizonSignal,
    LongHorizonSignalRole,
    LongHorizonSource,
    OracleOperation,
    _materialized_corpus_digest,
    _metrics,
    _read_models,
    _records_digest,
    _validate_materialized_file,
    _write_jsonl_gzip,
)
from fyralis_evaluation.native_sources import (
    NativeSourceRecord,
    emit_native_record,
    native_source_profile,
    native_source_profiles,
)
from fyralis_evaluation.scenarios import ExpectedEffect

LIVE_CANARY_V2_KIND = "company-demo-live-canary-v2"
LIVE_CANARY_V2_SIGNAL_COUNT = 40
LIVE_CANARY_V2_BATCH_COUNT = 4
LIVE_CANARY_V2_EVALUATOR = "active-incident-semantic-destination-v4"
TARGET_OBJECT_NAME = "Product 01D98D"
TARGET_ARC = "company-demo-active-incident-product-004-v2"
V1_TARGET_OBJECT_ID = "obj_3b51a575d4df98f715ef798234877176"

_STAGE_CONTENT = {
    "suspected": (
        "Product 01D98D has an active availability incident as of 2024-03-02. "
        "Network saturation is the current suspected cause, and mitigation remains pending."
    ),
    "unknown": (
        "Product 01D98D's availability incident remains active as of 2024-05-02. "
        "No cause is currently confirmed; investigation and remediation remain pending."
    ),
    "corrected": (
        "Product 01D98D's availability incident remains active as of 2024-07-02. "
        "An expired service credential is now the confirmed cause, network saturation is ruled "
        "out, and credential rotation remains pending."
    ),
    "closed": (
        "Product 01D98D is operational as of 2024-11-01. The availability incident is closed "
        "after credential rotation and monitoring controls were verified; no incident remediation "
        "remains pending."
    ),
}


def materialize_company_demo_live_canary_v2(
    manifest: LongHorizonCorpusManifest,
    parent_dir: Path,
    output_dir: Path,
) -> LongHorizonMaterializedCorpus:
    """Freeze four exact batches with an unambiguous active-to-closed lifecycle."""

    parent = validate_company_demo_corpus(manifest, parent_dir)
    company = next(item for item in parent.companies if item.company.partition.value == "open")
    sources = _read_models(parent_dir / company.sources.path, LongHorizonSource)
    entities = _read_models(parent_dir / company.entities.path, LongHorizonEntity)
    parent_signals = _read_models(parent_dir / company.signals.path, LongHorizonSignal)
    parent_native = _read_models(parent_dir / company.native_records.path, NativeSourceRecord)

    selected = _select_and_rewrite_signals(parent_signals)
    signals = tuple(
        item.model_copy(update={"ordinal": ordinal}) for ordinal, item in enumerate(selected, 1)
    )
    parent_native_by_id = {item.delivery_id: item for item in parent_native}
    parent_signal_ids = {item.signal_id for item in parent_signals}
    native_records = tuple(
        parent_native_by_id[signal.signal_id]
        if signal.signal_id in parent_signal_ids
        else emit_native_record(signal.native_intent(), {})
        for signal in signals
    )
    oracle = _oracle(signals)
    checkpoint = _checkpoint(signals, oracle)
    metrics = _metrics(
        company.company,
        sources,
        entities,
        native_records,
        signals,
        oracle,
        (checkpoint,),
    )

    runtime_dir = output_dir / "runtime"
    oracle_dir = output_dir / "oracle"
    profile_file = _write_jsonl_gzip(
        runtime_dir / "native-source-profiles.jsonl.gz",
        native_source_profiles(),
        output_dir,
    )
    files = {
        "sources": _write_jsonl_gzip(runtime_dir / "open-sources.jsonl.gz", sources, output_dir),
        "entities": _write_jsonl_gzip(runtime_dir / "open-entities.jsonl.gz", entities, output_dir),
        "native_records": _write_jsonl_gzip(
            runtime_dir / "open-native-records.jsonl.gz", native_records, output_dir
        ),
        "signals": _write_jsonl_gzip(runtime_dir / "open-signals.jsonl.gz", signals, output_dir),
        "oracle": _write_jsonl_gzip(oracle_dir / "open-oracle.jsonl.gz", oracle, output_dir),
        "checkpoints": _write_jsonl_gzip(
            oracle_dir / "open-checkpoints.jsonl.gz", (checkpoint,), output_dir
        ),
    }
    materialized_company = LongHorizonMaterializedCompany(
        company=company.company,
        metrics=metrics,
        **files,
    )
    corpus = LongHorizonMaterializedCorpus(
        generator_version=parent.generator_version,
        manifest_digest=parent.manifest_digest,
        native_profiles=profile_file,
        source_channel_count=parent.source_channel_count,
        companies=(materialized_company,),
        total_signals=LIVE_CANARY_V2_SIGNAL_COUNT,
        total_native_records=LIVE_CANARY_V2_SIGNAL_COUNT,
        total_semantic_events=metrics.semantic_event_count,
        total_questions=metrics.question_count,
        corpus_digest=_materialized_corpus_digest(
            parent.manifest_digest,
            profile_file,
            (materialized_company,),
        ),
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "manifest.json").write_text(
        json.dumps(corpus.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    selection = _selection(signals, selected, parent.corpus_digest, corpus.corpus_digest)
    (output_dir / "selection.json").write_text(
        json.dumps(selection, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (output_dir / "semantic-destination-contract.json").write_text(
        json.dumps(semantic_destination_contract(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return validate_company_demo_live_canary_v2(manifest, parent_dir, output_dir)


def validate_company_demo_live_canary_v2(
    manifest: LongHorizonCorpusManifest,
    parent_dir: Path,
    output_dir: Path,
) -> LongHorizonMaterializedCorpus:
    parent = validate_company_demo_corpus(manifest, parent_dir)
    corpus = LongHorizonMaterializedCorpus.model_validate_json(
        (output_dir / "manifest.json").read_text(encoding="utf-8")
    )
    selection = json.loads((output_dir / "selection.json").read_text(encoding="utf-8"))
    contract = json.loads(
        (output_dir / "semantic-destination-contract.json").read_text(encoding="utf-8")
    )
    if selection.get("kind") != LIVE_CANARY_V2_KIND:
        raise ValueError("company-demo live canary v2 kind is invalid")
    if selection.get("parent_corpus_digest") != parent.corpus_digest:
        raise ValueError("company-demo live canary v2 parent digest changed")
    if selection.get("corpus_digest") != corpus.corpus_digest:
        raise ValueError("company-demo live canary v2 corpus digest changed")
    if contract != semantic_destination_contract():
        raise ValueError("company-demo live canary v2 semantic destination contract changed")
    if len(corpus.companies) != 1 or corpus.companies[0].company.partition.value != "open":
        raise ValueError("company-demo live canary v2 must contain only the open company")
    company = corpus.companies[0]
    for file in (
        corpus.native_profiles,
        company.sources,
        company.entities,
        company.native_records,
        company.signals,
        company.oracle,
        company.checkpoints,
    ):
        _validate_materialized_file(output_dir / file.path, file)
    signals = _read_models(output_dir / company.signals.path, LongHorizonSignal)
    native_records = _read_models(output_dir / company.native_records.path, NativeSourceRecord)
    if len(signals) != LIVE_CANARY_V2_SIGNAL_COUNT or len(native_records) != len(signals):
        raise ValueError("company-demo live canary v2 must contain exactly 40 signals")
    if tuple(item.ordinal for item in signals) != tuple(range(1, 41)):
        raise ValueError("company-demo live canary v2 ordinals are not contiguous")
    validation_tenant = TenantId("company-demo-live-canary-v2-validation")
    if any(
        signal.evidence_candidate(validation_tenant, native).content != signal.content
        for signal, native in zip(signals, native_records, strict=True)
    ):
        raise ValueError("company-demo live canary v2 native normalization changed content")
    expected = selection["batch_contract"]
    content_by_ordinal = {item.ordinal: item.content for item in signals}
    for key, required in {
        "suspected_cause": ("active availability incident", "current suspected cause"),
        "unknown_cause": ("remains active", "No cause is currently confirmed"),
        "corrected_cause": ("remains active", "expired service credential", "remains pending"),
        "closed": ("is operational", "incident is closed", "no incident remediation"),
    }.items():
        if not all(fragment in content_by_ordinal[int(expected[key])] for fragment in required):
            raise ValueError(f"company-demo live canary v2 {key} contract changed")
    long_documents = [
        item.ordinal for item in signals if item.role == LongHorizonSignalRole.LONG_DOCUMENT
    ]
    if long_documents != [7, 40]:
        raise ValueError("company-demo live canary v2 long-document placement changed")
    return corpus


def semantic_destination_contract() -> dict[str, object]:
    return {
        "schema_version": 1,
        "kind": "company-demo-semantic-destination-contract-v1",
        "target_object": TARGET_OBJECT_NAME,
        "stages": [
            {
                "key": "suspected",
                "after_ordinal": 10,
                "destination": "object_state",
                "required_current_meaning": [
                    "active",
                    "network saturation",
                    "suspected",
                    "pending",
                ],
            },
            {
                "key": "unknown",
                "after_ordinal": 20,
                "destination": "object_state",
                "required_current_meaning": [
                    "active",
                    "cause",
                    "unknown_or_unconfirmed",
                    "pending",
                ],
                "forbidden_current_meaning": ["network saturation is the current"],
            },
            {
                "key": "corrected",
                "after_ordinal": 30,
                "destination": "object_state",
                "required_current_meaning": ["active", "expired service credential", "pending"],
                "forbidden_current_meaning": ["network saturation is the current"],
            },
            {
                "key": "closed",
                "after_ordinal": 40,
                "destination": "evidence_plus_closed_current_state",
                "required_current_meaning": ["operational_or_closed", "no_pending_remediation"],
                "forbidden_current_meaning": [
                    "network saturation",
                    "expired service credential",
                    "pending",
                ],
            },
        ],
        "canonical_memory": {
            "forbid_episode_only_proposition_fragments": [
                "Product 01D98D",
                "network saturation",
                "expired service credential",
            ]
        },
        "questions": ["corrected_cause_and_superseded_hypothesis", "current_closed_status"],
    }


def evaluate_live_canary_v2(
    *,
    state_next_ordinal: int,
    model_call_succeeded: Sequence[bool],
    physical_call_limit: int,
    target_timeline: Sequence[Mapping[str, object]],
    current_proposition_meanings: Sequence[str],
    questions: Sequence[Mapping[str, object]],
) -> tuple[list[str], dict[str, object]]:
    """Score semantic destinations without requiring one exact wording or action topology."""

    ordered = sorted(target_timeline, key=lambda item: int(str(item["state_version"])))
    raw_summaries = [item.get("summary") for item in ordered]
    summaries = ["" if summary is None else str(summary) for summary in raw_summaries]
    suspected = _first_matching(
        summaries,
        required=("network saturation", "pending"),
        alternatives=(("active", "ongoing"), ("suspect", "working cause")),
    )
    unknown = _first_matching(
        summaries,
        required=("pending",),
        alternatives=(
            ("active", "ongoing"),
            (
                "no cause",
                "no confirmed cause",
                "cause is unknown",
                "cause remains unknown",
                "unconfirmed",
            ),
        ),
        after=suspected,
    )
    corrected = _first_matching(
        summaries,
        required=("expired service credential", "pending"),
        alternatives=(("active", "ongoing"),),
        after=unknown,
    )
    closed = _first_matching(
        summaries,
        alternatives=(
            ("operational", "closed", "no active incident"),
            (
                "no incident remediation",
                "no availability-incident remediation",
                "no availability incident remediation",
                "no remediation",
                "remediation is complete",
            ),
        ),
        forbidden=("network saturation", "expired service credential"),
        after=corrected,
    )
    if closed is None:
        closed = _first_empty_state_after(ordered, after=corrected)
    latest = summaries[-1].casefold() if summaries else ""
    historical_reactivation = corrected is not None and bool(
        ordered[corrected].get("historical_state_inputs")
    )
    episode_propositions = [
        meaning
        for meaning in current_proposition_meanings
        if TARGET_OBJECT_NAME.casefold() in meaning.casefold()
        and any(
            fragment in meaning.casefold()
            for fragment in ("network saturation", "expired service credential")
        )
    ]
    failures: list[str] = []
    if state_next_ordinal != LIVE_CANARY_V2_SIGNAL_COUNT + 1:
        failures.append("four_batches_complete")
    if (
        not model_call_succeeded
        or len(model_call_succeeded) > physical_call_limit
        or not all(model_call_succeeded)
    ):
        failures.append("bounded_contract_valid_model_calls")
    if suspected is None:
        failures.append("active_suspected_cause_state")
    if unknown is None:
        failures.append("active_unknown_cause_replacement")
    if corrected is None:
        failures.append("active_corrected_cause_replacement")
    if closed is None or _has_affirmative_pending_claim(latest):
        failures.append("closed_current_state_without_stale_episode")
    if episode_propositions:
        failures.append("episode_not_promoted_to_reusable_memory")
    if len(questions) != 2 or any(item.get("answer") is None for item in questions):
        failures.append("two_grounded_answers")
    if any(not item.get("cited_evidence_ids") for item in questions):
        failures.append("two_grounded_answers")
    if any(not item.get("canonical_state_unchanged") for item in questions):
        failures.append("questions_are_read_only")
    if any(item.get("restricted_citation_ids") for item in questions):
        failures.append("no_restricted_leakage")
    latest_target_state = None if not raw_summaries else raw_summaries[-1]
    if str(latest_target_state).casefold() == "none":
        latest_target_state = None
    details = {
        "evaluator": LIVE_CANARY_V2_EVALUATOR,
        "target_state_versions": len(ordered),
        "stage_indexes": {
            "suspected": suspected,
            "unknown": unknown,
            "corrected": corrected,
            "closed": closed,
        },
        "historical_reactivation": historical_reactivation,
        "latest_target_state": latest_target_state,
        "episode_only_current_propositions": episode_propositions,
    }
    return list(dict.fromkeys(failures)), details


def _has_affirmative_pending_claim(summary: str) -> bool:
    """Reject unsettled closure claims without misreading an explicit negation."""

    clauses = summary.casefold().replace(";", ".").split(".")
    for clause in clauses:
        if "pending" not in clause:
            continue
        explicitly_negated = re.search(
            r"\bno\b(?:\s+[\w-]+){0,4}\s+remediation\b", clause
        ) is not None or any(
            fragment in clause for fragment in ("no action", "no work", "nothing remains pending")
        )
        if explicitly_negated:
            continue
        return True
    return False


def adjudicate_v2_live_receipt(
    receipt: Mapping[str, Any], receipt_sha256: str
) -> dict[str, object]:
    """Re-evaluate one immutable v2 receipt after a versioned evaluator correction."""

    state = receipt.get("state")
    records = receipt.get("model_call_records")
    target_timeline = receipt.get("target_state_timeline")
    current_meanings = receipt.get("current_proposition_meanings")
    questions = receipt.get("questions")
    structurally_complete = (
        receipt.get("kind") == LIVE_CANARY_V2_KIND
        and isinstance(state, Mapping)
        and isinstance(records, list)
        and isinstance(target_timeline, list)
        and isinstance(current_meanings, list)
        and isinstance(questions, list)
        and isinstance(receipt.get("physical_call_cap"), int)
    )
    if not structurally_complete:
        return {
            "schema_version": 1,
            "kind": "company-demo-live-canary-v2-semantic-adjudication-v1",
            "raw_receipt_sha256": receipt_sha256,
            "raw_receipt_preserved": True,
            "classification": "unresolved",
            "passed": False,
            "failed_invariants": ["structurally_complete_source_receipt"],
        }

    state = cast(Mapping[str, object], state)
    records = cast(list[Mapping[str, object]], records)
    target_timeline = cast(list[Mapping[str, object]], target_timeline)
    current_meanings = cast(list[object], current_meanings)
    questions = cast(list[Mapping[str, object]], questions)
    failures, details = evaluate_live_canary_v2(
        state_next_ordinal=int(str(state["next_ordinal"])),
        model_call_succeeded=tuple(bool(item.get("succeeded")) for item in records),
        physical_call_limit=int(receipt["physical_call_cap"]),
        target_timeline=target_timeline,
        current_proposition_meanings=tuple(str(item) for item in current_meanings),
        questions=questions,
    )
    raw_failures = receipt.get("failed_invariants")
    raw_failure_set = (
        frozenset(str(item) for item in raw_failures)
        if isinstance(raw_failures, list)
        else frozenset()
    )
    evaluator_false_negative = (
        receipt.get("passed") is False
        and bool(raw_failure_set)
        and raw_failure_set
        <= {
            "active_unknown_cause_replacement",
            "closed_current_state_without_stale_episode",
        }
        and not failures
    )
    return {
        "schema_version": 1,
        "kind": "company-demo-live-canary-v2-semantic-adjudication-v1",
        "raw_receipt_sha256": receipt_sha256,
        "raw_receipt_preserved": True,
        "raw_passed": receipt.get("passed"),
        "raw_failed_invariants": raw_failures,
        "evaluator": LIVE_CANARY_V2_EVALUATOR,
        "classification": "evaluator_false_negative" if evaluator_false_negative else "unresolved",
        "passed": evaluator_false_negative,
        "failed_invariants": failures,
        "semantic_destination_evaluation": details,
        "physical_model_calls": receipt.get("physical_model_calls"),
        "additional_provider_calls": 0,
    }


def adjudicate_v1_semantic_boundary(
    receipt: Mapping[str, Any], receipt_sha256: str
) -> dict[str, object]:
    """Classify v1 without rewriting or post-hoc rescoring its immutable receipt."""

    failed = receipt.get("failed_invariants")
    questions = receipt.get("questions")
    current_meanings = receipt.get("current_proposition_meanings")
    timeline = receipt.get("state_timeline")
    policy_consistent = (
        receipt.get("passed") is False
        and failed == ["real_correction_or_historical_reactivation"]
        and isinstance(questions, list)
        and len(questions) == 2
        and all(item.get("answer") is not None for item in questions)
        and all(item.get("canonical_state_unchanged") for item in questions)
        and all(not item.get("restricted_citation_ids") for item in questions)
        and isinstance(current_meanings, list)
        and not any(TARGET_OBJECT_NAME in str(item) for item in current_meanings)
        and isinstance(timeline, list)
        and not any(item.get("object_id") == V1_TARGET_OBJECT_ID for item in timeline)
    )
    return {
        "schema_version": 1,
        "kind": "company-demo-live-canary-v1-semantic-boundary-adjudication-v2",
        "raw_receipt_sha256": receipt_sha256,
        "raw_receipt_preserved": True,
        "raw_passed": receipt.get("passed"),
        "raw_failed_invariants": failed,
        "classification": (
            "ambiguous_evaluation_requirement" if policy_consistent else "unresolved"
        ),
        "policy_consistent_evidence_only_outcome": policy_consistent,
        "qualifies_active_state_lifecycle": False,
        "target_object_id": V1_TARGET_OBJECT_ID,
        "reason": (
            "The v1 signals described a resolved one-off chronology. Current semantic policy "
            "permits that meaning to remain in Evidence and forbids promoting an isolated incident "
            "without a present effect or reusable mechanism. Correct grounded answers therefore do "
            "not prove the active State lifecycle that v1 required."
        ),
    }


def validate_live_preflight(
    path: Path,
    *,
    runtime_digest: str,
    corpus_digest: str,
) -> None:
    if not path.is_file():
        raise RuntimeError("company-demo live canary v2 preflight is missing")
    receipt = json.loads(path.read_text(encoding="utf-8"))
    runtime = receipt.get("runtime")
    runtime_boundary = receipt.get("runtime_boundary")
    if (
        receipt.get("kind") != "company-demo-live-canary-v2-provider-free-preflight-v4"
        or receipt.get("passed") is not True
        or receipt.get("provider_calls") != 0
        or receipt.get("corpus_digest") != corpus_digest
        or not isinstance(runtime, dict)
        or runtime.get("runtime_digest") != runtime_digest
        or runtime.get("git_dirty") is not False
        or not isinstance(runtime_boundary, dict)
        or runtime_boundary.get("passed") is not True
        or runtime_boundary.get("provider_calls") != 0
    ):
        raise RuntimeError("company-demo live canary v2 preflight does not match current bytes")


def company_demo_runtime_manifest(root: Path, live_script: Path) -> dict[str, object]:
    commit = subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    dirty = subprocess.run(
        ("git", "status", "--porcelain"),
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    digest = hashlib.sha256()
    roots = (root / "src" / "fyralis", root / "migrations")
    paths = [
        path
        for source_root in roots
        for path in source_root.rglob("*")
        if path.is_file() and path.suffix in {".py", ".json", ".sql"}
    ]
    paths.append(live_script.resolve())
    for path in sorted(paths):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return {
        "runtime_digest": digest.hexdigest(),
        "git_commit": commit,
        "git_dirty": bool(dirty),
        "git_dirty_paths": dirty,
        "python_version": platform.python_version(),
    }


def _select_and_rewrite_signals(
    signals: tuple[LongHorizonSignal, ...],
) -> tuple[LongHorizonSignal, ...]:
    by_ordinal = {item.ordinal: item for item in signals}

    def routines(start: int, end: int, count: int) -> tuple[LongHorizonSignal, ...]:
        found = tuple(
            item
            for ordinal, item in sorted(by_ordinal.items())
            if start <= ordinal < end and item.role == LongHorizonSignalRole.ROUTINE
        )[:count]
        if len(found) != count:
            raise ValueError("company-demo live canary v2 routine fill is incomplete")
        return found

    def stage(needle: str, key: str) -> tuple[LongHorizonSignal, ...]:
        incident = tuple(
            item
            for item in signals
            if item.narrative_arc_id is not None
            and item.narrative_arc_id.startswith("incident-01-")
        )
        primary_index = next(
            index
            for index, item in enumerate(incident)
            if item.role == LongHorizonSignalRole.STORY_PRIMARY and needle in item.content
        )
        raw = incident[primary_index : primary_index + 3]
        if len(raw) != 3:
            raise ValueError("company-demo live canary v2 incident stage is incomplete")
        return tuple(_rewrite_stage_signal(item, key) for item in raw)

    notion = next(
        item
        for item in signals
        if item.role == LongHorizonSignalRole.LONG_DOCUMENT and item.source_key == "wiki"
    )
    google = next(
        item
        for item in signals
        if item.role == LongHorizonSignalRole.LONG_DOCUMENT and item.source_key == "document_drive"
    )
    batches = (
        (*routines(52, 80, 6), notion, *stage("initially attributed", "suspected")),
        (*routines(84, 103, 7), *stage("publicly acknowledged", "unknown")),
        (*routines(108, 127, 7), *stage("expired service credential", "corrected")),
        (*routines(134, 174, 6), *stage("closed with monitoring", "closed"), google),
    )
    if any(len(batch) != 10 for batch in batches):
        raise ValueError("company-demo live canary v2 batch size changed")
    return tuple(item for batch in batches for item in batch)


def _rewrite_stage_signal(signal: LongHorizonSignal, key: str) -> LongHorizonSignal:
    content = _STAGE_CONTENT[key]
    if signal.role == LongHorizonSignalRole.STORY_CORROBORATION:
        content = f"Corroborating operational reference: {content}"
    elif signal.role == LongHorizonSignalRole.STORY_RUMOR:
        content = (
            f"Unverified corridor rumor about {TARGET_OBJECT_NAME} during the active incident; "
            "do not treat this perspective as accountable authority."
        )
    token = hashlib.sha256(
        f"{LIVE_CANARY_V2_KIND}:{signal.signal_id}:{content}".encode()
    ).hexdigest()[:24]
    signal_id = f"sig-{token}"
    source_item_key = f"{signal.source_item_key}-active-v2"
    profile = native_source_profile(signal.source_key)
    return signal.model_copy(
        update={
            "signal_id": signal_id,
            "source_item_key": source_item_key,
            "source_locator": profile.locator_template.format(
                company_id=signal.company_id,
                native_id=source_item_key,
            ),
            "required_compartments": (
                ("security",) if signal.role == LongHorizonSignalRole.STORY_RUMOR else ()
            ),
            "content": content,
            "narrative_arc_id": TARGET_ARC,
            "duplicate_of": None,
            "supersedes_signal_id": None,
        }
    )


def _oracle(signals: tuple[LongHorizonSignal, ...]) -> tuple[LongHorizonOracleEvent, ...]:
    events: list[LongHorizonOracleEvent] = []
    for version, key in enumerate(("suspected", "unknown", "corrected", "closed"), start=1):
        signal = next(
            item
            for item in signals
            if item.role == LongHorizonSignalRole.STORY_PRIMARY
            and _STAGE_CONTENT[key] == item.content
        )
        fact = LongHorizonFact(
            fact_key="company-demo-active-incident-v2:state-trajectory",
            subject_id="product-004",
            predicate="active_incident_state",
            meaning=signal.content,
            basis_signal_ids=(signal.signal_id,),
            version=version,
        )
        events.append(
            LongHorizonOracleEvent(
                signal_id=signal.signal_id,
                signal_ordinal=signal.ordinal,
                narrative_arc_id=TARGET_ARC,
                expected_effects=frozenset({ExpectedEffect.NO_CHANGE}),
                operation=OracleOperation.NO_CHANGE,
                fact=fact,
                predecessor_meaning=None if version == 1 else events[-1].fact.meaning,
                slots=(
                    SemanticSlot(
                        label=f"active-incident-{key}",
                        required_fragments=tuple(signal.content.split(". ")[:1]),
                    ),
                ),
            )
        )
    return tuple(events)


def _checkpoint(
    signals: tuple[LongHorizonSignal, ...],
    oracle: tuple[LongHorizonOracleEvent, ...],
) -> LongHorizonCheckpoint:
    correction = oracle[2].fact
    closure = oracle[3].fact
    questions = (
        LongHorizonQuestion(
            question_id="company-demo-live-canary-v2-cause",
            after_ordinal=40,
            as_of=signals[-1].arrived_at,
            question=(
                "What caused Product 01D98D's 2024 availability incident, and which earlier "
                "suspected cause was ruled out?"
            ),
            required_fact_keys=(correction.fact_key,),
            required_fragments=("expired service credential", "network saturation"),
        ),
        LongHorizonQuestion(
            question_id="company-demo-live-canary-v2-status",
            after_ordinal=40,
            as_of=signals[-1].arrived_at,
            question="What is the current status of Product 01D98D's incident and remediation?",
            required_fact_keys=(closure.fact_key,),
            required_fragments=("operational", "closed", "no incident remediation"),
        ),
    )
    facts = (closure,)
    return LongHorizonCheckpoint(
        checkpoint_id="company-demo-live-canary-v2-checkpoint",
        after_ordinal=40,
        as_of=signals[-1].arrived_at,
        current_facts=facts,
        current_fact_digest=_records_digest(facts),
        public_fact_count=1,
        compartment_fact_counts={},
        questions=questions,
    )


def _selection(
    signals: tuple[LongHorizonSignal, ...],
    selected: tuple[LongHorizonSignal, ...],
    parent_digest: str,
    corpus_digest: str,
) -> dict[str, object]:
    primary_ordinals = {
        key: next(
            item.ordinal
            for item in signals
            if item.role == LongHorizonSignalRole.STORY_PRIMARY and item.content == content
        )
        for key, content in _STAGE_CONTENT.items()
    }
    return {
        "schema_version": 2,
        "kind": LIVE_CANARY_V2_KIND,
        "parent_corpus_digest": parent_digest,
        "corpus_digest": corpus_digest,
        "signal_count": LIVE_CANARY_V2_SIGNAL_COUNT,
        "batch_size": 10,
        "batch_contract": {
            "suspected_cause": primary_ordinals["suspected"],
            "unknown_cause": primary_ordinals["unknown"],
            "corrected_cause": primary_ordinals["corrected"],
            "closed": primary_ordinals["closed"],
            "notion_long_document": 7,
            "google_long_document": 40,
        },
        "source_signal_ordinals": {
            str(item.ordinal): selected[index].ordinal for index, item in enumerate(signals)
        },
    }


def _first_matching(
    summaries: Sequence[str],
    *,
    required: Sequence[str] = (),
    alternatives: Sequence[Sequence[str]] = (),
    forbidden: Sequence[str] = (),
    after: int | None = None,
) -> int | None:
    start = 0 if after is None else after + 1
    for index in range(start, len(summaries)):
        normalized = summaries[index].casefold()
        if not all(fragment.casefold() in normalized for fragment in required):
            continue
        if not all(
            any(fragment.casefold() in normalized for fragment in group) for group in alternatives
        ):
            continue
        if any(fragment.casefold() in normalized for fragment in forbidden):
            continue
        return index
    return None


def _first_empty_state_after(
    timeline: Sequence[Mapping[str, object]],
    *,
    after: int | None,
) -> int | None:
    """Recognize an explicit later State effect whose active entry set is empty."""

    start = 0 if after is None else after + 1
    for index in range(start, len(timeline)):
        item = timeline[index]
        active_ids = item.get("active_entry_version_ids")
        if active_ids in ([], ()) and item.get("supporting_evidence_ids"):
            return index
        if str(item.get("summary")).casefold() == "none" and item.get("supporting_evidence_ids"):
            return index
    return None
