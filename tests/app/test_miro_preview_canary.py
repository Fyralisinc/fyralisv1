"""Miro preview correction uses real bounded HTTP/current normalization without publication."""

import json

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_miro_canary import (
    capture_miro_onboarding_canary_v1,
    verify_miro_preview_canary_v1,
)
from fyralis.connectors.http import (
    SourceHttpError,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.miro import MiroRejected
from fyralis.connectors.runtime import TrialCustodyConflict, TrialFileCustody
from tests.app.test_source_activation_miro import BOARD, CONTEXT, NOW, _artifact
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


def bodies(*, items=10, cursor=None):
    payload = {
        "size": items,
        "data": [
            {
                "id": f"item-{i}",
                "type": "text",
                "modifiedAt": NOW.isoformat(),
                "data": {"content": f"Actual bounded Miro work {i}"},
            }
            for i in range(items)
        ],
    }
    if cursor is not None:
        payload["cursor"] = cursor
    else:
        payload["total"] = items
    return [CONTEXT, json.dumps(BOARD).encode(), json.dumps(payload).encode()]


def capture(root, configuration, origin, limit=10, **kwargs):
    return capture_miro_onboarding_canary_v1(
        configuration=configuration,
        credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic-access")),
        root=root,
        current_configuration=lambda: configuration,
        item_limit=limit,
        provider_free_base_url=origin,
        **kwargs,
    )


@pytest.mark.postgres
def test_miro_native_disabled_limit_one_explicit_ten_preview_is_sealed_not_published(
    tmp_path, monkeypatch
):
    configuration = _artifact(enabled=False)
    # Any accidental reuse of production capture/custody must fail this core gate.
    monkeypatch.setattr(
        "fyralis.connectors.miro.native.capture_raw_page_v3",
        lambda *_args, **_kwargs: pytest.fail("preview used production raw publication"),
    )
    for entry in ("MiroCheckpointV1", "MiroRawNormalizerV2"):
        monkeypatch.setattr(
            "fyralis.connectors.miro.native." + entry,
            lambda *_args, **_kwargs: pytest.fail(
                "preview fabricated native checkpoint/authority inputs"
            ),
        )

    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, str(configuration.tenant_id))
            return connection

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=str(configuration.tenant_id))
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            canary_item_limit=10,
            commit_transition=store.commit_transition,
        )
        generation = configuration.installation_generation
        lifecycle.record_authorization_ready(
            installation_generation=generation,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/miro/pair"),
        )
        lifecycle.record_authority_verified(
            installation_generation=generation, authority_reference="team:team-a:user:admin-a"
        )
        lifecycle.record_scope_selected(
            installation_generation=generation, scope_ids=("board:board-a",)
        )
        with mock_source([(200, {}, raw) for raw in bodies(cursor="opaque-next")]) as (
            origin,
            requests,
        ):
            rejected = tmp_path / "low"
            with pytest.raises(MiroRejected, match="10 to 100"):
                capture(rejected, configuration, origin, 1)
            assert not requests and not rejected.exists()
            result = capture(tmp_path / "explicit-ten", configuration, origin, 10)
            assert result.item_count == 10 and len(result.item_projection_digests) == 10
            assert result.provider_has_more and result.item_limit == 10
            assert [path for path, _ in requests] == [
                "/v1/oauth-token",
                "/v2/boards/board-a",
                "/v2/boards/board-a/items?limit=10",
            ]
            assert (
                TrialFileCustody(result.review_root).verify_sealed().capture_digest
                == result.capture_digest
            )
            restarted = capture(result.review_root, configuration, origin, 10)
            assert restarted == result and len(requests) == 3
        snapshot = store.load(
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=generation,
        ).snapshot
        assert snapshot.state.value == "scope_selected" and snapshot.canary_item_count is None
        with connect() as connection:
            assert connection.execute(
                "SELECT count(*) FROM connector_runtime.ingestion_installations"
            ).fetchone() == (0,)
            assert connection.execute(
                "SELECT count(*) FROM connector_runtime.miro_runtime_checkpoints"
            ).fetchone() == (0,)


@pytest.mark.parametrize(
    "failure",
    ["too_many", "bad_cursor", "wrong_team", "auth", "bytes", "item_shape", "changed_authority"],
)
def test_miro_preview_rejects_actual_invalid_response_then_fresh_explicit_correction(
    tmp_path, failure
):
    configuration = _artifact(enabled=False)
    raw = bodies()
    if failure == "too_many":
        raw = bodies(items=11)
    elif failure == "bad_cursor":
        raw = bodies(cursor="x" * 4097)
    elif failure == "wrong_team":
        raw[1] = json.dumps({**BOARD, "team": {"id": "foreign-team"}}).encode()
    elif failure == "bytes":
        configuration = configuration.model_copy(
            update={
                "http_limits": configuration.http_limits.model_copy(
                    update={"max_response_bytes": 1024}
                )
            }
        )
        value = json.loads(raw[2])
        value["padding"] = "x" * 2048
        raw[2] = json.dumps(value).encode()
    elif failure == "item_shape":
        value = json.loads(raw[2])
        value["data"][0].pop("data")
        raw[2] = json.dumps(value).encode()
    replies = [(200, {}, body) for body in raw]
    if failure == "auth":
        replies[0] = (401, {}, b"PRIVATE_PROVIDER_ERROR_BODY")
    failed = tmp_path / "failed"
    with mock_source(replies) as (origin, requests):

        def current():
            if failure == "changed_authority" and len(requests) >= 3:
                return configuration.model_copy(update={"installation_generation": 99})
            return configuration

        with pytest.raises((MiroRejected, SourceHttpError)):
            capture_miro_onboarding_canary_v1(
                configuration=configuration,
                credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic-access")),
                root=failed,
                current_configuration=current,
                item_limit=10,
                provider_free_base_url=origin,
            )
        assert len(requests) <= 3 and not (failed / "manifest.json").exists()
        assert all(
            b"PRIVATE_PROVIDER_ERROR_BODY" not in path.read_bytes()
            for path in failed.rglob("*.json")
        )
    with mock_source(
        [(200, {}, body) for body in bodies(items=1 if failure == "bytes" else 10)]
    ) as (origin, requests):
        result = capture(tmp_path / "explicit-correction", configuration, origin)
        assert result.item_count == (1 if failure == "bytes" else 10) and len(requests) == 3


def test_miro_sealed_raw_tamper_or_changed_scope_cannot_reuse_review(tmp_path):
    configuration = _artifact(enabled=False)
    root = tmp_path / "review"
    with mock_source([(200, {}, body) for body in bodies()]) as (origin, requests):
        result = capture(root, configuration, origin)
        verify_miro_preview_canary_v1(
            configuration=configuration,
            receipt=result,
            directory=tmp_path,
            current_configuration=lambda: configuration,
        )
        with pytest.raises(MiroRejected):
            verify_miro_preview_canary_v1(
                configuration=configuration,
                receipt=result.model_copy(update={"item_count": result.item_count + 1}),
                directory=tmp_path,
                current_configuration=lambda: configuration,
            )
        first = next(TrialFileCustody(root).iter_all_pages("miro"))[0]
        path = root / first.raw_object_key
        path.write_bytes(b"changed")
        with pytest.raises(TrialCustodyConflict):
            capture(root, configuration, origin)
        with pytest.raises(TrialCustodyConflict):
            verify_miro_preview_canary_v1(
                configuration=configuration,
                receipt=result,
                directory=tmp_path,
                current_configuration=lambda: configuration,
            )
        assert len(requests) == 3 and result.item_count == 10
