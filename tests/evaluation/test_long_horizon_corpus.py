import gzip
import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from fyralis.evaluation.corpus import CorpusPartition
from fyralis.evaluation.long_horizon import (
    LongHorizonCompanySpec,
    LongHorizonCorpusManifest,
    LongHorizonMinimums,
    LongHorizonSignalRole,
    MassiveCompanyGenerator,
    _entities,
    _routine_content,
    _sources,
    materialize_long_horizon_corpus,
    validate_generated_long_horizon_company,
    validate_materialized_corpus,
)
from fyralis.evaluation.native_sources import (
    NativeSchemaFidelity,
    NativeSourceRecord,
    native_payload_digest,
    native_source_profiles,
    normalize_native_record,
)
from fyralis.foundation import TenantId

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "src" / "fyralis" / "evaluation" / "phase9_long_horizon_manifest_v3.json"
MATERIALIZED = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v3"


def _small_manifest() -> LongHorizonCorpusManifest:
    return LongHorizonCorpusManifest(
        version=1,
        generator_version="massive-company-native-v5",
        start_date=date(2024, 1, 1),
        end_date=date(2025, 2, 3),
        routine_signals_per_day=3,
        arc_instances_per_template=1,
        companies=(
            LongHorizonCompanySpec(
                partition=CorpusPartition.OPEN,
                seed=101,
                company_id="small-open",
                company_name="Small Open",
            ),
            LongHorizonCompanySpec(
                partition=CorpusPartition.SEALED,
                seed=202,
                company_id="small-sealed",
                company_name="Small Sealed",
            ),
        ),
        minimums=LongHorizonMinimums(
            signals_per_company=1_000,
            source_channels=48,
            entities_per_company=540,
            narrative_arcs_per_company=12,
            semantic_events_per_company=140,
            checkpoints_per_company=12,
            questions_per_company=36,
            duplicate_signals_per_company=10,
            revision_signals_per_company=10,
            delayed_signals_per_company=70,
            restricted_signals_per_company=300,
            active_authors_per_company=300,
            cross_source_arcs_per_company=12,
            perspective_conflicts_per_company=5,
            extreme_delays_per_company=2,
            access_compartments_per_company=8,
            longest_arc_days=300,
            long_documents_per_company=40,
            notion_long_documents_per_company=20,
            google_docs_long_documents_per_company=20,
            minimum_long_document_characters=4_000,
        ),
    )


def test_generator_is_deterministic_messy_and_keeps_oracle_hidden() -> None:
    manifest = _small_manifest()
    generator = MassiveCompanyGenerator()
    first = generator.generate(manifest, manifest.companies[0])
    replay = generator.generate(manifest, manifest.companies[0])

    assert first.metrics == replay.metrics
    assert first.signals == replay.signals
    assert first.native_records == replay.native_records
    assert first.metrics.source_channel_count == 48
    assert first.metrics.native_record_count == first.metrics.signal_count
    assert first.metrics.native_profile_count == 48
    assert first.metrics.narrative_arc_count == 12
    assert first.metrics.cross_source_arc_count == 12
    assert first.metrics.longest_arc_days >= 300
    assert first.metrics.duplicate_count > 0
    assert first.metrics.revision_count > 0
    assert first.metrics.perspective_conflict_count > 0
    assert first.metrics.extreme_delay_count > 0
    assert first.metrics.access_compartment_count == 8
    assert first.metrics.long_document_count == 48
    assert first.metrics.notion_long_document_count == 24
    assert first.metrics.google_docs_long_document_count == 24
    assert first.metrics.minimum_long_document_characters >= 4_000
    assert any(item.forbidden_fragments for point in first.checkpoints for item in point.questions)
    provider_document = first.native_records[0].provider_view()
    assert (
        not {
            "expected_effects",
            "operation",
            "fact",
            "slots",
            "required_fact_keys",
        }
        & provider_document.keys()
    )
    tenant = TenantId("long-horizon-test")
    candidate = first.signals[0].evidence_candidate(tenant, first.native_records[0])
    descriptor = first.sources[0].descriptor(tenant, first.spec.company_id)
    registration = first.entities[0].register_request(tenant)
    assert candidate.tenant_id == tenant
    assert candidate.access.tenant_id == tenant
    assert descriptor.tenant_id == tenant
    assert registration.tenant_id == tenant


def test_v6_separates_source_description_from_routine_observation() -> None:
    spec = _small_manifest().companies[0]
    entities = _entities(spec)
    person = next(item for item in entities if item.entity_type == "person")
    project = next(item for item in entities if item.entity_type == "project")
    customer = next(item for item in entities if item.entity_type == "customer")
    vendor = next(item for item in entities if item.entity_type == "vendor")
    legacy_source = next(
        item for item in _sources(MassiveCompanyGenerator.VERSION) if item.category == "finance"
    )
    state_only_source = next(
        item
        for item in _sources(MassiveCompanyGenerator.STATE_ONLY_VERSION)
        if item.source_key == legacy_source.source_key
    )

    legacy = _routine_content(
        legacy_source,
        _small_manifest().start_date,
        person,
        project,
        customer,
        vendor,
        0,
    )
    observation = _routine_content(
        state_only_source,
        _small_manifest().start_date,
        person,
        project,
        customer,
        vendor,
        0,
        include_source_description=False,
    )
    descriptor = state_only_source.descriptor(TenantId("state-only-source-split"), spec.company_id)

    assert "ledger export distinguishes forecast" in legacy.casefold()
    assert "ledger export distinguishes forecast" not in observation.casefold()
    assert "ledger export distinguishes forecast" in descriptor.authority_notes.casefold()
    assert (
        legacy.replace(
            " The ledger export distinguishes forecast, commitment, invoice, and cash state.", ""
        )
        == observation
    )
    assert project.canonical_name in observation
    assert {
        "massive-company-native-v5",
        "massive-company-native-v6",
        "massive-company-native-v7",
    } == MassiveCompanyGenerator.SUPPORTED_VERSIONS


def test_v7_normalizes_observed_quality_warnings_without_parsing_prose() -> None:
    manifest = _small_manifest().model_copy(
        update={"generator_version": MassiveCompanyGenerator.STATE_ONLY_TEMPORAL_VERSION}
    )
    company = MassiveCompanyGenerator().generate(manifest, manifest.companies[0])
    quality_flags = {
        key
        for signal in company.signals
        for key, value in signal.attributes
        if key.startswith("quality.") and value == "true"
    }

    assert quality_flags == {
        "quality.ambiguous_event_time",
        "quality.missing_owner",
        "quality.stale_replica",
    }
    assert any(
        "native timestamp is ambiguous" in signal.content
        and ("quality.ambiguous_event_time", "true") in signal.attributes
        for signal in company.signals
    )
    assert any(
        "stale replica" in signal.content and ("quality.stale_replica", "true") in signal.attributes
        for signal in company.signals
    )


def test_every_source_emits_a_distinct_provider_shape_and_normalizes() -> None:
    manifest = _small_manifest()
    company = MassiveCompanyGenerator().generate(manifest, manifest.companies[0])
    profiles = native_source_profiles()
    records = {item.source_key: item for item in company.native_records}

    assert len(profiles) == 48
    assert set(records) == {item.source_key for item in profiles}
    assert {item.fidelity for item in profiles} == {
        NativeSchemaFidelity.OFFICIAL_API,
        NativeSchemaFidelity.REPRESENTATIVE_EXPORT,
    }
    assert len({tuple(sorted(item.payload)) for item in records.values()}) >= 40

    assert {"id", "conversationId", "subject", "from", "toRecipients", "body"} <= set(
        records["executive_email"].payload
    )
    assert {"team_id", "event", "event_id", "event_time"} <= set(records["team_chat"].payload)
    assert {"id", "key", "fields", "changelog"} <= set(records["issue_tracker"].payload)
    assert {"ref", "before", "after", "repository", "head_commit", "commits"} <= set(
        records["source_control"].payload
    )
    assert {"attributes", "Id", "AccountId", "StageName", "CloseDate"} <= set(
        records["crm"].payload
    )
    assert {"id", "object", "type", "data", "request"} <= set(records["billing"].payload)
    assert {"Worker_Reference", "Worker_Data"} <= set(records["hris"].payload)
    assert {"id", "incident_number", "service", "assignments"} <= set(
        records["incident_management"].payload
    )
    assert {"query_id", "query_text", "warehouse_name", "execution_status"} <= set(
        records["data_warehouse"].payload
    )
    assert {"uuid", "eventType", "actor", "outcome", "target"} <= set(records["iam_audit"].payload)
    assert {"object", "properties", "children", "url"} <= set(records["wiki"].payload)
    assert {"document", "driveFile"} <= set(records["document_drive"].payload)
    assert records["wiki"].payload["children"][0]["type"] == "heading_1"
    assert records["document_drive"].payload["document"]["body"]["content"][0]["paragraph"][
        "elements"
    ][0]["textRun"]["content"]

    tenant = TenantId("all-profile-normalization")
    for signal, record in zip(company.signals, company.native_records, strict=True):
        candidate = signal.evidence_candidate(tenant, record)
        assert candidate.content == signal.content
        assert candidate.source_locator == signal.source_locator
        assert ("native_payload_digest", record.payload_digest) in candidate.attributes

    duplicates = [item for item in company.native_records if item.duplicate_of_delivery_id]
    by_id = {item.delivery_id: item for item in company.native_records}
    assert duplicates
    assert all(
        item.payload == by_id[item.duplicate_of_delivery_id].payload
        for item in duplicates
        if item.duplicate_of_delivery_id is not None
    )

    email_document = records["executive_email"].model_dump(mode="python")
    email_document["payload"]["subject"] = "tampered subject"
    with pytest.raises(ValueError, match="native payload digest"):
        NativeSourceRecord.model_validate(email_document)

    slack_document = records["team_chat"].model_dump(mode="python")
    del slack_document["payload"]["event"]["text"]
    slack_document["payload_digest"] = native_payload_digest(slack_document["payload"])
    incomplete_slack = NativeSourceRecord.model_validate(slack_document)
    with pytest.raises(ValueError, match=r"event\.text"):
        normalize_native_record(incomplete_slack, tenant)


def test_revisions_and_native_author_references_are_coherent() -> None:
    manifest = _small_manifest()
    company = MassiveCompanyGenerator().generate(manifest, manifest.companies[0])
    signal_by_id = {item.signal_id: item for item in company.signals}
    entity_by_id = {item.entity_id: item for item in company.entities}
    tenant = TenantId("long-horizon-author-coherence")
    author_reference_owners: dict[tuple[str, str], str] = {}

    for signal, record in zip(company.signals, company.native_records, strict=True):
        candidate = signal.evidence_candidate(tenant, record)
        key = (str(candidate.source_instance_id), candidate.author_locator)
        assert author_reference_owners.setdefault(key, signal.author_id) == signal.author_id
        assert entity_by_id[signal.author_id].entity_type == "person"
        assert signal.author_id in signal.entity_ids

    revisions = tuple(
        item for item in company.signals if item.role == LongHorizonSignalRole.REVISION
    )
    assert revisions
    for revision in revisions:
        assert revision.supersedes_signal_id is not None
        predecessor = signal_by_id[revision.supersedes_signal_id]
        assert revision.source_instance_id == predecessor.source_instance_id
        assert revision.source_item_key == predecessor.source_item_key
        assert revision.author_id == predecessor.author_id
        assert revision.entity_ids == predecessor.entity_ids
        assert tuple(
            item for item in revision.attributes if not item[0].startswith("native_")
        ) == tuple(item for item in predecessor.attributes if not item[0].startswith("native_"))

    target = revisions[0]
    changed = target.model_copy(update={"entity_ids": target.entity_ids[:-1]})
    tampered_signals = tuple(
        changed if item.signal_id == target.signal_id else item for item in company.signals
    )
    tampered = replace(company, signals=tampered_signals)
    with pytest.raises(ValueError, match="superseded author or entities"):
        validate_generated_long_horizon_company(tampered)


def test_story_stages_have_distinct_immutable_evidence_identities() -> None:
    manifest = _small_manifest()
    company = MassiveCompanyGenerator().generate(manifest, manifest.companies[0])
    tenant = TenantId("long-horizon-story-identity")
    candidates: dict[tuple[str, str, str], object] = {}

    for signal, record in zip(company.signals, company.native_records, strict=True):
        candidate = signal.evidence_candidate(tenant, record)
        key = (
            str(candidate.source_instance_id),
            candidate.source_item_key,
            candidate.revision_key,
        )
        assert candidates.setdefault(key, candidate) == candidate

    story = tuple(
        item for item in company.signals if item.role == LongHorizonSignalRole.STORY_CORROBORATION
    )
    first = next(
        item
        for item in story
        if any(
            other.narrative_arc_id == item.narrative_arc_id
            and other.source_instance_id == item.source_instance_id
            and other.signal_id != item.signal_id
            for other in story
        )
    )
    later = next(
        item
        for item in story
        if item.narrative_arc_id == first.narrative_arc_id
        and item.source_instance_id == first.source_instance_id
        and item.signal_id != first.signal_id
    )
    later_index = company.signals.index(later)
    conflicting_signal = later.model_copy(update={"source_item_key": first.source_item_key})
    conflicting_record = company.native_records[later_index].model_copy(
        update={"source_item_key": first.source_item_key}
    )
    tampered = replace(
        company,
        signals=(
            *company.signals[:later_index],
            conflicting_signal,
            *company.signals[later_index + 1 :],
        ),
        native_records=(
            *company.native_records[:later_index],
            conflicting_record,
            *company.native_records[later_index + 1 :],
        ),
    )
    with pytest.raises(ValueError, match="conflicting immutable Evidence identity"):
        validate_generated_long_horizon_company(tampered)


def test_open_and_sealed_seed_families_produce_different_worlds() -> None:
    manifest = _small_manifest()
    generator = MassiveCompanyGenerator()
    open_company = generator.generate(manifest, manifest.companies[0])
    sealed_company = generator.generate(manifest, manifest.companies[1])

    assert open_company.metrics.signal_digest != sealed_company.metrics.signal_digest
    assert open_company.spec.partition == CorpusPartition.OPEN
    assert sealed_company.spec.partition == CorpusPartition.SEALED
    assert set(open_company.metrics.role_counts) >= {
        LongHorizonSignalRole.ROUTINE,
        LongHorizonSignalRole.LONG_DOCUMENT,
        LongHorizonSignalRole.DUPLICATE,
        LongHorizonSignalRole.REVISION,
        LongHorizonSignalRole.PERSPECTIVE_CONFLICT,
        LongHorizonSignalRole.STORY_PRIMARY,
        LongHorizonSignalRole.STORY_CORROBORATION,
        LongHorizonSignalRole.STORY_RUMOR,
    }


def test_each_company_has_rich_provider_native_long_documents() -> None:
    manifest = _small_manifest()
    company = MassiveCompanyGenerator().generate(manifest, manifest.companies[0])
    long_documents = tuple(
        item for item in company.signals if item.role == LongHorizonSignalRole.LONG_DOCUMENT
    )
    records = {item.delivery_id: item for item in company.native_records}
    oracle_signal_ids = {item.signal_id for item in company.oracle}

    assert len(long_documents) == 48
    assert len({item.source_item_key for item in long_documents}) == 48
    assert {dict(item.attributes)["document_kind"] for item in long_documents} == {
        "detailed_project_plan",
        "customer_case_study",
        "meeting_transcript",
        "incident_postmortem",
        "technical_design",
        "operating_review",
        "research_memo",
        "operating_playbook",
    }
    assert all(len(item.content) >= 4_000 for item in long_documents)
    assert all(len(item.entity_ids) == 5 for item in long_documents)
    assert not oracle_signal_ids & {item.signal_id for item in long_documents}

    for signal in long_documents:
        record = records[signal.signal_id]
        if signal.source_key == "wiki":
            assert len(record.payload["children"]) >= 50
        else:
            assert len(record.payload["document"]["body"]["content"]) >= 50


def test_materialization_is_byte_reproducible_and_validated(tmp_path: Path) -> None:
    manifest = _small_manifest()
    first = materialize_long_horizon_corpus(manifest, tmp_path / "first")
    second = materialize_long_horizon_corpus(manifest, tmp_path / "second")

    assert first.corpus_digest == second.corpus_digest
    assert first.total_native_records == first.total_signals
    assert first.runtime_namespace != first.oracle_namespace
    assert first.native_profiles.path.startswith(f"{first.runtime_namespace}/")
    assert first.native_profiles.record_count == 48
    assert first.native_profiles.sha256 == second.native_profiles.sha256
    for first_company, second_company in zip(first.companies, second.companies, strict=True):
        assert first_company.signals.path.startswith(f"{first.runtime_namespace}/")
        assert first_company.native_records.path.startswith(f"{first.runtime_namespace}/")
        assert first_company.oracle.path.startswith(f"{first.oracle_namespace}/")
        for name in (
            "sources",
            "entities",
            "native_records",
            "signals",
            "oracle",
            "checkpoints",
        ):
            left = getattr(first_company, name)
            right = getattr(second_company, name)
            assert left.sha256 == right.sha256
            assert left.uncompressed_sha256 == right.uncompressed_sha256
    assert validate_materialized_corpus(manifest, tmp_path / "first") == first


def test_materialized_validation_rejects_logical_tampering(tmp_path: Path) -> None:
    manifest = _small_manifest()
    result = materialize_long_horizon_corpus(manifest, tmp_path)
    signals = tmp_path / result.companies[0].signals.path
    raw = gzip.decompress(signals.read_bytes())
    document = json.loads(raw.splitlines()[0])
    document["content"] = "tampered"
    changed = json.dumps(document, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    signals.write_bytes(gzip.compress(changed + b"\n".join(raw.splitlines()[1:]), mtime=0))

    with pytest.raises(ValueError, match="digest mismatch"):
        validate_materialized_corpus(manifest, tmp_path)


def test_checked_in_company_year_exceeds_the_accepted_scale_floor() -> None:
    manifest = LongHorizonCorpusManifest.load(MANIFEST)
    materialized = validate_materialized_corpus(manifest, MATERIALIZED)

    assert materialized.total_signals >= 100_000
    assert materialized.total_native_records == materialized.total_signals
    assert materialized.source_channel_count == 48
    assert len(materialized.companies) == 2
    assert all(item.metrics.signal_count >= 50_000 for item in materialized.companies)
    assert all(item.metrics.native_profile_count == 48 for item in materialized.companies)
    assert all(item.metrics.time_span_days >= 1_450 for item in materialized.companies)
    assert all(item.metrics.narrative_arc_count >= 48 for item in materialized.companies)
    assert all(item.metrics.semantic_event_count >= 570 for item in materialized.companies)
    assert all(item.metrics.long_document_count >= 40 for item in materialized.companies)
    assert all(item.metrics.notion_long_document_count >= 20 for item in materialized.companies)
    assert all(
        item.metrics.google_docs_long_document_count >= 20 for item in materialized.companies
    )
    assert all(
        item.metrics.minimum_long_document_characters >= 4_000 for item in materialized.companies
    )
