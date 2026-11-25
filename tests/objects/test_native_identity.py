import json
from datetime import timedelta

import pytest

from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentEntitlement, EntitlementCapability, EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import adapt_trial_notion_document_v1, trial_source_descriptor_v1
from fyralis.objects import (
    IdentityService,
    MergeObjectsRequest,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from fyralis.objects.native_identity import (
    NativeIdentityClaim,
    admit_native_identity,
)
from tests.support.app_identity_ingestion import NoModel
from tests.support.ingestion_trial_adapter import notion_observation


def test_native_document_identity_survives_actual_section_revision(connection_factory, instant):
    observation = notion_observation()
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(trial_source_descriptor_v1(observation))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    principal = PrincipalContext(
        tenant_id=observation.authority_assertion.tenant_id,
        principal_id=PrincipalId("native-reader"),
        policy_version=1,
    )
    claim = NativeIdentityClaim(
        kind=ObjectKind.DOCUMENT,
        canonical_name="Launch plan",
        source_reference=SourceReferenceInput(
            source_instance_id=observation.authority_assertion.source_instance_id,
            namespace="notion.page.id",
            value="page-root",
        ),
    )
    occurrence = adapt_trial_notion_document_v1(
        observation, AccessLabel(tenant_id=principal.tenant_id)
    ).model_copy(
        update={
            "document_key": "stable-page-root",
            "revision_key": "revision-1",
            "revision_order": 1,
        }
    )
    first_proof = normalize_document(occurrence)
    first = ledger.append_document_revision(first_proof, "native-document-1")
    original = first.inserted_evidence[0]
    mistaken_proof = first_proof.model_copy(
        update={"occurrence": occurrence.model_copy(update={"document_key": "another-page"})}
    )
    with pytest.raises(ValueError, match="normalization proof"):
        admit_native_identity(
            registry, original, principal, claim, "native-mistake", source_proof=mistaken_proof
        )
    admitted = admit_native_identity(
        registry, original, principal, claim, "native-first", source_proof=first_proof
    )
    object_id = admitted.object.object_id
    assert registry.visible_ids(principal.tenant_id, (object_id,), principal) == {object_id}

    revised = occurrence.model_copy(
        update={
            "revision_key": "revision-2",
            "revision_order": 2,
            "predecessor_revision_key": "revision-1",
            "source_updated_at": occurrence.source_updated_at + timedelta(minutes=1),
            "blocks": tuple(
                block.model_copy(update={"text": block.text.replace("October", "November")})
                for block in occurrence.blocks
            ),
        }
    )
    prior = ledger.prior_document_sections(
        principal.tenant_id, occurrence.source_instance_id, occurrence.document_key, "revision-1"
    )
    second_proof = normalize_document(revised, prior_sections=prior)
    second = ledger.append_document_revision(second_proof, "native-document-2")
    assert second.inserted_evidence
    current = second.inserted_evidence[0]
    assert current.evidence_id != original.evidence_id
    revised_claim = claim.model_copy(update={"aliases": ("page-root",)})
    repeated = admit_native_identity(
        registry, current, principal, revised_claim, "native-second", source_proof=second_proof
    )
    assert repeated.object.object_id == object_id
    assert registry.visible_ids(principal.tenant_id, (object_id,), principal) == {object_id}
    reference = registry.resolve_source_reference(
        principal.tenant_id, claim.source_reference, principal
    )
    assert reference.object_id == object_id
    assert "page-root" in registry.get(principal.tenant_id, object_id, principal).aliases
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT objects.native_identity_fact_visible(%s,%s,'object',%s,%s,%s,%s), "
            "objects.native_identity_fact_visible(%s,%s,'alias','page-root',%s,%s,%s)",
            (
                str(principal.tenant_id),
                str(object_id),
                str(object_id),
                str(principal.principal_id),
                [],
                original.evidence_sequence,
                str(principal.tenant_id),
                str(object_id),
                str(principal.principal_id),
                [],
                original.evidence_sequence,
            ),
        ).fetchone() == (True, False)
        # Historical conjunctive proof is preserved, rather than replaced by latest support.
        assert connection.execute(
            "SELECT evidence_ids FROM objects.identity_definition_support "
            "WHERE tenant_id=%s AND object_id=%s",
            (str(principal.tenant_id), str(object_id)),
        ).fetchone() == ([str(original.evidence_id)],)
    ledger.append_document_entitlement(
        principal.tenant_id,
        occurrence.source_instance_id,
        occurrence.document_key,
        DocumentEntitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=occurrence.entitlement.observed_at + timedelta(minutes=2),
        ),
        "native-revoke",
    )
    assert not registry.visible_ids(principal.tenant_id, (object_id,), principal)
    assert (
        registry.resolve_source_reference(principal.tenant_id, claim.source_reference, principal)
        is None
    )
    ledger.append_document_entitlement(
        principal.tenant_id,
        occurrence.source_instance_id,
        occurrence.document_key,
        occurrence.entitlement.model_copy(
            update={"observed_at": occurrence.entitlement.observed_at + timedelta(minutes=3)}
        ),
        "native-restore",
    )
    assert registry.visible_ids(principal.tenant_id, (object_id,), principal) == {object_id}


def test_private_native_enrichment_preserves_administrator_fact_authority(
    connection_factory, instant
):
    observation = notion_observation()
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(trial_source_descriptor_v1(observation))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    principal = PrincipalContext(
        tenant_id=observation.authority_assertion.tenant_id,
        principal_id=PrincipalId("native-reader"),
        compartments=frozenset({"private"}),
        policy_version=1,
    )
    public = principal.model_copy(update={"compartments": frozenset()})
    reference = SourceReferenceInput(
        source_instance_id=observation.authority_assertion.source_instance_id,
        namespace="notion.page.id",
        value="page-root",
    )
    administrator = registry.register(
        RegisterObjectRequest(
            tenant_id=principal.tenant_id,
            kind=ObjectKind.DOCUMENT,
            canonical_name="Administrator title",
            source_reference=reference,
        ),
        "administrator-page",
    )
    occurrence = adapt_trial_notion_document_v1(
        observation, AccessLabel(tenant_id=principal.tenant_id)
    ).model_copy(
        update={
            "access": AccessLabel(
                tenant_id=principal.tenant_id, required_compartments=frozenset({"private"})
            )
        }
    )
    proof = normalize_document(occurrence)
    appended = ledger.append_document_revision(proof, "native-private-page")
    claim = NativeIdentityClaim(
        kind=ObjectKind.DOCUMENT, canonical_name="Launch plan", source_reference=reference
    )
    result = admit_native_identity(
        registry,
        appended.inserted_evidence[0],
        principal,
        claim,
        "native-private-enrichment",
        source_proof=proof,
    )
    object_id = administrator.object.object_id
    assert result.object.object_id == object_id
    assert registry.get(principal.tenant_id, object_id, public).aliases == ()
    assert "Launch plan" in registry.get(principal.tenant_id, object_id, principal).aliases
    assert (
        registry.resolve_source_reference(principal.tenant_id, reference, public).object_id
        == object_id
    )
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT fact_kind FROM objects.native_identity_support WHERE object_id=%s",
            (str(object_id),),
        ).fetchall() == [("alias",)]


def test_public_native_rename_cannot_publish_an_old_private_canonical_label(
    connection_factory, instant
):
    observation = notion_observation()
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(trial_source_descriptor_v1(observation))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    public = PrincipalContext(
        tenant_id=observation.authority_assertion.tenant_id,
        principal_id=PrincipalId("native-reader"),
        policy_version=1,
    )
    private = public.model_copy(update={"compartments": frozenset({"private"})})
    reference = SourceReferenceInput(
        source_instance_id=observation.authority_assertion.source_instance_id,
        namespace="notion.page.id",
        value="page-root",
    )
    base = adapt_trial_notion_document_v1(observation, AccessLabel(tenant_id=public.tenant_id))
    object_id = None
    original_sequence = 0
    for revision, (label, viewer) in enumerate(
        (("Private strategy", private), ("Public summary", public), ("Private strategy", public)),
        start=1,
    ):
        occurrence = base.model_copy(
            update={
                "document_key": "sensitive-page",
                "revision_key": f"r{revision}",
                "revision_order": revision,
                "predecessor_revision_key": None if revision == 1 else f"r{revision - 1}",
                "title": label,
                "access": AccessLabel(
                    tenant_id=viewer.tenant_id, required_compartments=viewer.compartments
                ),
                "blocks": (base.blocks[0].model_copy(update={"text": label}), *base.blocks[1:]),
            }
        )
        prior = (
            ()
            if revision == 1
            else ledger.prior_document_sections(
                public.tenant_id, base.source_instance_id, "sensitive-page", f"r{revision - 1}"
            )
        )
        proof = normalize_document(occurrence, prior_sections=prior)
        appended = ledger.append_document_revision(proof, f"sensitive-r{revision}")
        result = admit_native_identity(
            registry,
            appended.inserted_evidence[0],
            viewer,
            NativeIdentityClaim(
                kind=ObjectKind.DOCUMENT, canonical_name=label, source_reference=reference
            ),
            f"sensitive-admit-{revision}",
            source_proof=proof,
        )
        if object_id is None:
            object_id = result.object.object_id
        assert result.object.object_id == object_id
        if revision == 1:
            assert registry.get(public.tenant_id, object_id, public) is None
            assert registry.resolve_source_reference(public.tenant_id, reference, public) is None
            from fyralis.objects import BindEvidenceRequest, EvidenceNotAccessible, Mention
            from tests.retrieval.conftest import commit_evidence

            shared = commit_evidence(
                ledger,
                public.tenant_id,
                source="public-sharing",
                item="document",
                content="document",
            )
            with pytest.raises(EvidenceNotAccessible, match="native identity support exceeds"):
                registry.bind(
                    BindEvidenceRequest(
                        tenant_id=public.tenant_id,
                        principal=private,
                        evidence_id=shared.evidence_id,
                        mention=Mention(text="document", start=0, end=8),
                        source_reference=reference,
                        resolver_version="native-scope-control",
                    ),
                    "cannot-broaden-native-proof",
                )
        else:
            projected = registry.get(public.tenant_id, object_id, public)
            assert projected.canonical_name == label
            assert (
                registry.resolve_source_reference(public.tenant_id, reference, public).object_id
                == object_id
            )
            if revision == 2:
                assert "Private strategy" not in projected.model_dump_json()
                from fyralis.foundation import RunId
                from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
                from fyralis.semantic_loop.object_states import PostgresObjectLocalStateStore

                context = PostgresRetrieval(connection_factory).bootstrap(
                    public.tenant_id,
                    public,
                    BootstrapRequest(
                        mode=BootstrapMode.ANSWER,
                        scope_id=RunId("public-native-label"),
                        question="What is in the public summary?",
                        object_ids=(object_id,),
                    ),
                )
                assert "Private strategy" not in context.model_dump_json()
                current = PostgresObjectLocalStateStore(connection_factory).load(
                    public.tenant_id, public, context.snapshot, (object_id,)
                )
                assert current.targets[0].canonical_name == label
                assert "Private strategy" not in current.model_dump_json()
                from tests.support.semantic_loop_state_discovery import (
                    MeaningVectors,
                    answer_snapshot,
                    seed,
                )

                seed(
                    connection_factory,
                    ledger,
                    registry,
                    public.tenant_id,
                    projected,
                    "The receiving reviewer checks the public document.",
                    viewer=public,
                )
                snap = answer_snapshot(connection_factory, public.tenant_id, public)
                store = PostgresObjectLocalStateStore(connection_factory)
                views = (
                    store.load(public.tenant_id, public, snap, (object_id,)),
                    store.load_referenced_active(public.tenant_id, public, snap, (object_id,)),
                    store.search(public.tenant_id, public, snap, "Public summary"),
                )
                for view in views:
                    assert view.targets[0].canonical_name == label
                    assert "Private strategy" not in view.model_dump_json()
                answers = store.lookup_answers(
                    public.tenant_id, public, snap, "delivery responsibility"
                )
                assert answers[0].canonical_name == label
                assert not store.search(public.tenant_id, public, snap, "Private strategy").targets
                vectors = MeaningVectors()
                discovery = PostgresObjectLocalStateStore(
                    connection_factory, embedding_transport=vectors
                )
                found = discovery.search(public.tenant_id, public, snap, "handoff bottleneck")
                assert found.targets[0].canonical_name == label
                assert "Private strategy" not in found.model_dump_json()
                assert "Private strategy" not in json.dumps(vectors.calls)
                assert (
                    discovery.search(public.tenant_id, public, snap, "handoff bottleneck") == found
                )
                identities = IdentityService(connection_factory, ledger, registry, NoModel())
                names = identities.visible_exact_names(public.tenant_id, public)
                assert "private strategy" not in {name.casefold() for name in names}
                assert "public summary" in {name.casefold() for name in names}
                source = appended.inserted_evidence[0]
                preview = identities.preview_compact(
                    public.tenant_id,
                    public,
                    source.evidence_id,
                    names=(label,),
                    as_of_sequence=source.evidence_sequence,
                )
                assert tuple(candidate.object_id for candidate in preview.candidates) == (
                    object_id,
                )
                assert preview.candidates[0].name == label
                assert "Private strategy" not in preview.model_dump_json()
                prepared = identities.prepare(
                    public.tenant_id,
                    public,
                    source.evidence_id,
                    "public-renamed-prepare",
                    as_of_sequence=source.evidence_sequence,
                    compact=True,
                    candidate_names=(label,),
                )
                assert prepared.context.candidates[0].name == label
                assert "Private strategy" not in prepared.context.model_dump_json()
                with connection_factory() as connection:
                    assert connection.execute(
                        "SELECT canonical_name FROM objects.objects WHERE object_id=%s",
                        (str(object_id),),
                    ).fetchone() == ("Private strategy",)
                    assert connection.execute(
                        "SELECT objects.native_identity_display_name(%s,%s,%s,%s,%s)",
                        (
                            str(public.tenant_id),
                            str(object_id),
                            str(public.principal_id),
                            [],
                            original_sequence,
                        ),
                    ).fetchone() == (None,)
        if revision == 1:
            original_sequence = appended.inserted_evidence[0].evidence_sequence
    ledger.append_document_entitlement(
        public.tenant_id,
        base.source_instance_id,
        "sensitive-page",
        DocumentEntitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=base.entitlement.observed_at + timedelta(minutes=1),
        ),
        "sensitive-revoke",
    )
    assert registry.get(public.tenant_id, object_id, public) is None
    ledger.append_document_entitlement(
        public.tenant_id,
        base.source_instance_id,
        "sensitive-page",
        base.entitlement.model_copy(
            update={"observed_at": base.entitlement.observed_at + timedelta(minutes=2)}
        ),
        "sensitive-restore",
    )
    assert registry.get(public.tenant_id, object_id, public).canonical_name == "Private strategy"


def test_typed_native_observation_promotes_existing_source_derived_identity(
    connection_factory, instant
):
    observation = notion_observation()
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(trial_source_descriptor_v1(observation))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    principal = PrincipalContext(
        tenant_id=observation.authority_assertion.tenant_id,
        principal_id=PrincipalId("native-reader"),
        policy_version=1,
    )
    reference = SourceReferenceInput(
        source_instance_id=observation.authority_assertion.source_instance_id,
        namespace="notion.page.id",
        value="page-root",
    )
    first = adapt_trial_notion_document_v1(
        observation, AccessLabel(tenant_id=principal.tenant_id)
    ).model_copy(update={"document_key": "semantic-page", "revision_key": "r1"})
    old = ledger.append_document_revision(normalize_document(first), "semantic-source-first")
    old_evidence = old.inserted_evidence[0]
    semantic = registry.register(
        RegisterObjectRequest(
            tenant_id=principal.tenant_id,
            kind=ObjectKind.DOCUMENT,
            canonical_name=first.title,
            source_reference=reference,
        ),
        "semantic-native-object",
    )
    object_id = semantic.object.object_id
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(principal.tenant_id), str(object_id), [str(old_evidence.evidence_id)]),
        )
        connection.execute(
            "INSERT INTO objects.identity_reference_support "
            "SELECT tenant_id,source_reference_id,%s FROM objects.object_source_refs "
            "WHERE object_id=%s",
            ([str(old_evidence.evidence_id)], str(object_id)),
        )
    revised = first.model_copy(
        update={
            "revision_key": "r2",
            "revision_order": 2,
            "predecessor_revision_key": "r1",
            "title": "Updated launch plan",
            "blocks": (
                first.blocks[0].model_copy(update={"text": "Updated launch plan"}),
                *first.blocks[1:],
            ),
        }
    )
    prior = ledger.prior_document_sections(
        principal.tenant_id, first.source_instance_id, first.document_key, "r1"
    )
    proof = normalize_document(revised, prior_sections=prior)
    current = ledger.append_document_revision(proof, "semantic-source-second")
    assert registry.get(principal.tenant_id, object_id, principal) is None
    native = admit_native_identity(
        registry,
        current.inserted_evidence[0],
        principal,
        NativeIdentityClaim(
            kind=ObjectKind.DOCUMENT, canonical_name=revised.title, source_reference=reference
        ),
        "semantic-native-promotion",
        source_proof=proof,
    )
    assert native.object.object_id == object_id
    assert registry.get(principal.tenant_id, object_id, principal).canonical_name == revised.title
    assert (
        registry.resolve_source_reference(principal.tenant_id, reference, principal).object_id
        == object_id
    )
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT evidence_ids FROM objects.identity_definition_support WHERE object_id=%s",
            (str(object_id),),
        ).fetchone() == ([str(old_evidence.evidence_id)],)


def test_native_admission_replay_after_merge_preserves_receipt_and_fresh_command_uses_head(
    connection_factory, instant
):
    observation = notion_observation()
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(trial_source_descriptor_v1(observation))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    principal = PrincipalContext(
        tenant_id=observation.authority_assertion.tenant_id,
        principal_id=PrincipalId("native-reader"),
        policy_version=1,
    )
    proof = normalize_document(
        adapt_trial_notion_document_v1(observation, AccessLabel(tenant_id=principal.tenant_id))
    )
    evidence = ledger.append_document_revision(proof, "replayed-native-source").inserted_evidence[0]
    claim = NativeIdentityClaim(
        kind=ObjectKind.DOCUMENT,
        canonical_name=proof.occurrence.title,
        source_reference=SourceReferenceInput(
            source_instance_id=observation.authority_assertion.source_instance_id,
            namespace="notion.page.id",
            value="page-root",
        ),
    )
    original = admit_native_identity(
        registry, evidence, principal, claim, "before-merge", source_proof=proof
    )
    target = registry.register(
        RegisterObjectRequest(
            tenant_id=principal.tenant_id,
            kind=ObjectKind.DOCUMENT,
            canonical_name="Authorized survivor",
        ),
        "native-survivor",
    )
    registry.merge(
        MergeObjectsRequest(
            tenant_id=principal.tenant_id,
            source_object_id=original.object.object_id,
            target_object_id=target.object.object_id,
            expected_object_registry_version=registry.object_registry_version(principal.tenant_id),
        ),
        "native-source-merge",
    )
    tables = (
        "objects.objects",
        "objects.object_aliases",
        "objects.object_source_refs",
        "objects.native_identity_support",
        "objects.object_command_receipts",
    )
    with connection_factory() as connection:
        snapshot = {
            table: connection.execute(f"SELECT * FROM {table} ORDER BY 1,2").fetchall()
            for table in tables
        }
    replay = admit_native_identity(
        registry, evidence, principal, claim, "before-merge", source_proof=proof
    )
    assert replay == original  # Historical receipt meaning remains at the original Object.
    with connection_factory() as connection:
        assert {
            table: connection.execute(f"SELECT * FROM {table} ORDER BY 1,2").fetchall()
            for table in tables
        } == snapshot
    fresh = admit_native_identity(
        registry, evidence, principal, claim, "after-merge", source_proof=proof
    )
    assert fresh.object.object_id == target.object.object_id
    assert (
        registry.resolve_source_reference(
            principal.tenant_id, claim.source_reference, principal
        ).object_id
        == target.object.object_id
    )
