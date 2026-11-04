from __future__ import annotations
# Synthetic fixture extracted unchanged from donor32cb34e7 for current-runtime qualification.

import argparse

import hashlib

import json

import os

import subprocess

import threading

import traceback

import uuid

from collections.abc import Callable

from dataclasses import asdict

from datetime import UTC, datetime, timedelta

from pathlib import Path

from typing import Any

import psycopg

from psycopg import Connection, sql

from fyralis.app.companyyear_bundle import file_digest

from fyralis.evaluation import EvaluationOnlyModelAdapter

from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)

from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)

from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)

from fyralis.providers import CodexCliConfig, CodexCliProvider

from fyralis.providers.codex_cli import _run_process

from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval

from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    InlineSearchExecutor,
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)

from scripts.migrate import apply_migrations

def _request(fixture: dict[str, object], scenario: str, index: int) -> SemanticRunRequest:
    retrieval = fixture["retrieval"]
    viewer = fixture["viewer"]
    evidence = fixture["evidence"]
    assert isinstance(retrieval, PostgresRetrieval)
    assert isinstance(viewer, PrincipalContext)
    assert isinstance(evidence, dict)
    triggers: dict[int, tuple[str, ...]] = {
        1: ("direct",),
        2: ("hidden-trigger",),
        3: ("chain-trigger",),
        4: ("conflict-trigger",),
        5: ("lifecycle-trigger",),
    }
    trigger = tuple(evidence[key] for key in triggers[index])
    assert all(isinstance(item, Evidence) for item in trigger)
    scope = RunId(f"{scenario}-{uuid.uuid4().hex[:8]}")
    context = retrieval.bootstrap(
        viewer.tenant_id,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=scope,
            trigger_evidence_ids=tuple(item.evidence_id for item in trigger),
        ),
    )
    trigger_handles = set(context.trigger.evidence_handles)
    trigger_evidence = tuple(
        item for item in context.visible_evidence if item.handle in trigger_handles
    )
    trigger_sources = {item.source_handle for item in trigger_evidence}
    issued_handles = {
        *trigger_handles,
        *trigger_sources,
        *(item.handle for item in context.resolved_objects),
    }
    context = context.model_copy(
        update={
            "visible_evidence": trigger_evidence,
            "source_context": tuple(
                item for item in context.source_context if item.handle in trigger_sources
            ),
            "evidence_candidates": tuple(
                item for item in context.evidence_candidates if item in trigger_handles
            ),
            "counterevidence_candidates": (),
            "current_propositions": (),
            "historical_predecessors": (),
            "directly_affected_propositions": (),
            "retrieval_coverage": context.retrieval_coverage.model_copy(
                update={
                    "searched_sources": tuple(
                        item
                        for item in context.retrieval_coverage.searched_sources
                        if item in trigger_sources
                    )
                }
            ),
            "why_retrieved": tuple(
                item for item in context.why_retrieved if item.handle in issued_handles
            ),
        }
    )
    max_questions = 1 if index == 3 else 4
    config = SemanticExecutionConfig(
        provider_id="codex-cli-mcp-preliminary",
        model_version="live-configured",
        prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        max_search_rounds=2,
        max_questions_per_search=max_questions,
        max_protocol_corrections=0,
        max_semantic_repairs=0,
        max_new_investigations_per_run=1,
        max_activated_investigations_per_run=0,
    )
    return SemanticRunRequest(
        tenant_id=viewer.tenant_id,
        semantic_run_id=scope,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        context=context,
        config=config,
    )

def _seed(database_url: str, run_started_at: datetime | None = None) -> dict[str, object]:
    started_at = run_started_at or datetime.now(UTC)
    connect = _connect(database_url)
    tenant = TenantId("codex-mcp-search-preliminary")
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("preliminary-reviewer"),
        compartments=frozenset(),
        policy_version=1,
    )
    clock = FrozenClock(started_at)
    ledger = EvidenceLedger(connect, clock=clock)
    registry = ObjectRegistry(connect, ledger, clock=clock)
    names = (
        ("direct", "Direct Project", ObjectKind.PROJECT),
        ("hidden", "Atlas Hidden", ObjectKind.PROJECT),
        ("chain", "Chain Project", ObjectKind.PROJECT),
        ("nimbus", "Nimbus Service", ObjectKind.SYSTEM),
        ("conflict", "Conflict Project", ObjectKind.PROJECT),
    )
    objects = {
        key: registry.register(
            RegisterObjectRequest(tenant_id=tenant, kind=kind, canonical_name=name),
            f"mcp-preliminary-object-{key}",
        ).object
        for key, name, kind in names
    }
    specs = (
        (
            "direct",
            "direct",
            "Direct Project governing release register records launch approval as granted.",
            "governing registry",
            "Authoritative governing release record.",
            "monitoring.event.text",
        ),
        (
            "hidden-trigger",
            "hidden",
            "Atlas Hidden chat report says launch status is unclear and the governing "
            "record is not attached.",
            "team chat",
            "Non-governing attributed report.",
            "team_chat.events_api.message.event.text",
        ),
        (
            "hidden-authority",
            "hidden",
            "Atlas Hidden governing release register records launch approval as granted.",
            "governing registry",
            "Authoritative governing release record.",
            "monitoring.event.text",
        ),
        (
            "chain-trigger",
            "chain",
            "Chain Project delivery report says readiness is unresolved because dependency "
            "authority is missing.",
            "team report",
            "Non-governing attributed report.",
            "team_chat.events_api.message.event.text",
        ),
        (
            "chain-dependency",
            "chain+nimbus",
            "Chain Project governing dependency register says delivery requires Nimbus "
            "Service approval.",
            "dependency registry",
            "Authoritative dependency record.",
            "architecture_decisions.adr.decision",
        ),
        (
            "nimbus-approval",
            "nimbus",
            "Nimbus Service governing approval register records production approval as granted.",
            "approval registry",
            "Authoritative approval record.",
            "monitoring.event.text",
        ),
        (
            "conflict-trigger",
            "conflict",
            "Conflict Project status report says the authoritative decision is unavailable.",
            "team report",
            "Non-governing attributed report.",
            "team_chat.events_api.message.event.text",
        ),
        (
            "conflict-approved",
            "conflict",
            "Conflict Project governing release register records approval as granted.",
            "release registry",
            "Authoritative governing record.",
            "monitoring.event.text",
        ),
        (
            "conflict-blocked",
            "conflict",
            "Conflict Project risk committee minutes report that launch remains blocked "
            "pending review.",
            "committee minutes",
            "Attributed committee record with different authority.",
            "team_chat.events_api.message.event.text",
        ),
    )
    evidence: dict[str, Evidence] = {}
    for ordinal, (key, owners, content, role, authority, signal_type) in enumerate(specs, start=1):
        source = SourceInstanceId(f"mcp-preliminary-{key}")
        ledger.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role=role,
                authority_notes=authority,
                freshness_notes="Frozen preliminary scenario.",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        item = ledger.append(
            EvidenceCandidate(
                tenant_id=tenant,
                source_instance_id=source,
                source_item_key=key,
                revision_key="r1",
                kind=EvidenceKind.EVENT,
                content=content,
                source_created_at=started_at - timedelta(minutes=30 - ordinal),
                source_updated_at=started_at - timedelta(minutes=30 - ordinal),
                source_locator=f"synthetic://mcp-preliminary/{key}",
                access=AccessLabel(tenant_id=tenant),
                attributes=(("native_signal_type", signal_type),),
            ),
            f"mcp-preliminary-evidence-{key}",
        ).evidence
        for owner_key in owners.split("+"):
            owner = objects[owner_key]
            start = content.index(owner.canonical_name)
            registry.bind(
                BindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=item.evidence_id,
                    mention=Mention(
                        text=owner.canonical_name,
                        start=start,
                        end=start + len(owner.canonical_name),
                    ),
                    resolver_version="exact-v1",
                    principal=viewer,
                ),
                f"mcp-preliminary-bind-{key}-{owner_key}",
            )
        evidence[key] = item
    return {
        "connect": connect,
        "tenant": tenant,
        "viewer": viewer,
        "ledger": ledger,
        "registry": registry,
        "objects": objects,
        "retrieval": PostgresRetrieval(connect),
        "evidence": evidence,
        "clock": clock,
        "run_started_at": started_at,
    }

def _seed_lifecycle(fixture: dict[str, object]) -> None:
    evidence = fixture["evidence"]
    if not isinstance(evidence, dict) or "lifecycle-trigger" in evidence:
        return
    tenant = fixture["tenant"]
    viewer = fixture["viewer"]
    ledger = fixture["ledger"]
    registry = fixture["registry"]
    objects = fixture["objects"]
    run_started_at = fixture["run_started_at"]
    assert isinstance(tenant, str)
    assert isinstance(viewer, PrincipalContext)
    assert isinstance(ledger, EvidenceLedger)
    assert isinstance(registry, ObjectRegistry)
    assert isinstance(objects, dict)
    assert isinstance(run_started_at, datetime)
    owner = objects["hidden"]
    specs = (
        (
            "lifecycle-trigger",
            "Atlas Hidden later alert says the prior approval may no longer be current and "
            "asks for the governing correction.",
            "team alert",
            "Non-governing attributed alert.",
            "team_chat.events_api.message.event.text",
        ),
        (
            "lifecycle-correction",
            "Atlas Hidden governing release register correction revokes approval and records "
            "launch as blocked.",
            "governing registry",
            "Authoritative governing correction.",
            "monitoring.event.text",
        ),
    )
    for ordinal, (key, content, role, authority, signal_type) in enumerate(specs, start=1):
        source = SourceInstanceId(f"mcp-preliminary-{key}")
        ledger.register_source(
            SourceDescriptor(
                tenant_id=TenantId(tenant),
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role=role,
                authority_notes=authority,
                freshness_notes="Frozen preliminary lifecycle scenario.",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        item = ledger.append(
            EvidenceCandidate(
                tenant_id=TenantId(tenant),
                source_instance_id=source,
                source_item_key=key,
                revision_key="r1",
                kind=EvidenceKind.EVENT,
                content=content,
                source_created_at=run_started_at - timedelta(seconds=2 - ordinal),
                source_updated_at=run_started_at - timedelta(seconds=2 - ordinal),
                source_locator=f"synthetic://mcp-preliminary/{key}",
                access=AccessLabel(tenant_id=TenantId(tenant)),
                attributes=(("native_signal_type", signal_type),),
            ),
            f"mcp-preliminary-evidence-{key}",
        ).evidence
        assert hasattr(owner, "canonical_name")
        start = content.index(owner.canonical_name)
        registry.bind(
            BindEvidenceRequest(
                tenant_id=TenantId(tenant),
                evidence_id=item.evidence_id,
                mention=Mention(
                    text=owner.canonical_name,
                    start=start,
                    end=start + len(owner.canonical_name),
                ),
                resolver_version="exact-v1",
                principal=viewer,
            ),
            f"mcp-preliminary-bind-{key}-hidden",
        )
        evidence[key] = item

def _create_database(base_url: str) -> tuple[str, str]:
    database = f"fyralis_mcp_preliminary_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(base_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    parsed = psycopg.conninfo.conninfo_to_dict(base_url)
    parsed["dbname"] = database
    database_url = psycopg.conninfo.make_conninfo("", **parsed)
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)
    return database, database_url

def _connect(database_url: str) -> ConnectionFactory:
    return lambda: psycopg.connect(database_url)

ConnectionFactory = Callable[[], Connection[Any]]
