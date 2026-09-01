import psycopg

from scripts.maintain_evidence_object_postings import maintain_postings


def test_verifier_detects_drift_and_rebuild_restores_canonical_projection(
    postgres_database_url: str,
) -> None:
    with psycopg.connect(postgres_database_url) as connection:
        connection.execute(
            """
            INSERT INTO evidence.source_descriptors (
                tenant_id, source_instance_id, descriptor_version, source_type, semantic_role,
                authority_notes, freshness_notes, revision_capability, payload_digest, registered_at
            ) VALUES (
                'maintenance-test', 'source', 1, 'synthetic', 'test', 'test', 'fixed',
                'immutable_event', repeat('0', 64), now()
            );
            INSERT INTO evidence.tenant_sequences VALUES ('maintenance-test', 1);
            INSERT INTO evidence.items (
                tenant_id, evidence_id, evidence_sequence, source_instance_id,
                source_descriptor_version, source_item_key, revision_key, evidence_kind, content,
                author_locator, source_locator, access_compartments, attributes,
                stable_payload_digest, recorded_at, historical_no_semantic_route
            ) VALUES (
                'maintenance-test', 'e-1', 1, 'source', 1, 'item-1', 'r1', 'event',
                'Atlas changed.', 'author', 'scale://1', '{}', '[]', repeat('0', 64), now(), false
            );
            INSERT INTO objects.registry_versions VALUES ('maintenance-test', 1);
            INSERT INTO objects.binding_sequences VALUES ('maintenance-test', 1);
            INSERT INTO objects.objects (
                tenant_id, object_id, object_kind, canonical_name, normalized_name,
                object_version, created_at, created_registry_version
            ) VALUES ('maintenance-test', 'o-atlas', 'project', 'Atlas', 'atlas', 1, now(), 1);
            INSERT INTO objects.evidence_binding_decisions (
                tenant_id, binding_id, evidence_id, mention_text, mention_start, mention_end,
                resolution_kind, resolver_version, binding_sequence, object_registry_version,
                created_at
            ) VALUES (
                'maintenance-test', 'b-1', 'e-1', 'Atlas', 0, 5, 'resolved', 'test-v1', 1, 1, now()
            );
            INSERT INTO objects.evidence_binding_objects VALUES (
                'maintenance-test', 'b-1', 'o-atlas', 0
            );
            INSERT INTO objects.evidence_object_postings VALUES (
                'maintenance-test', 'o-atlas', 'e-1', 1, 0, 5, 'b-1', 1, NULL
            )
            """
        )
        connection.commit()

        verified = maintain_postings(connection, apply=False)
        assert verified["status"] == "passed"
        assert verified["canonical_parity"] is True

        connection.execute("DELETE FROM objects.evidence_object_postings")
        connection.commit()
        drift = maintain_postings(connection, apply=False)
        assert drift["status"] == "failed"
        assert drift["canonical_parity"] is False

        rebuilt = maintain_postings(connection, apply=True)
        assert rebuilt["status"] == "passed"
        assert rebuilt["canonical_parity_before_rebuild"] is False
        assert rebuilt["canonical_parity_after_rebuild"] is True
        row = connection.execute(
            "SELECT binding_id FROM objects.evidence_object_postings"
        ).fetchone()
        assert row == ("b-1",)
