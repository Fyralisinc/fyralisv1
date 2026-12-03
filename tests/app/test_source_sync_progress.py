from contextlib import nullcontext
from datetime import UTC, datetime
from unittest.mock import Mock

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_admin import SourceOnboardingAdminService
from fyralis.app.source_onboarding_admin_http import (
    SourceOnboardingAdminHttpApp,
    SourceOnboardingAdminHttpResponse,
)
from fyralis.app.source_sync_progress import (
    CodeSyncProgress,
    PostgresSourceSyncProgress,
    SourceSyncProgress,
)
from tests.app.test_source_onboarding_admin import service


def active_service(reader):
    original = service()
    binding = original._bindings["slack"]
    lifecycle = binding.lifecycle
    lifecycle.record_authorization_ready(
        installation_generation=3,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://test/slack"),
    )
    lifecycle.record_authority_verified(installation_generation=3, authority_reference="T123")
    lifecycle.record_scope_selected(installation_generation=3, scope_ids=("C123",))
    lifecycle.record_bounded_canary_passed(installation_generation=3, item_count=1)
    lifecycle.record_ready(installation_generation=3)
    lifecycle.activate(installation_generation=3)
    return SourceOnboardingAdminService(bindings={"slack": binding}, sync_progress=reader)


def test_durable_reader_is_read_only_exact_tenant_and_current_generation():
    cursor = Mock()
    cursor.fetchone.return_value = (4, 2, 4, 9, datetime(2026, 11, 18, tzinfo=UTC))
    connection = Mock()
    connection.cursor.return_value = nullcontext(cursor)
    reader = PostgresSourceSyncProgress(lambda: nullcontext(connection), tenant_id="tenant-A")
    result = reader(service()._bindings["slack"].lifecycle.snapshot)
    query, params = cursor.execute.call_args.args
    assert params == ("tenant-A", "slack-installation", 3)
    assert "r.installation_generation = i.installation_generation" in query
    assert "r.source_instance_id = i.source_instance_id" in query
    assert not any(
        word in query for word in ("UPDATE", "INSERT", "DELETE", "credential", "cursor_value")
    )
    assert result == SourceSyncProgress(4, 2, 4, 9, datetime(2026, 11, 18, tzinfo=UTC))
    cursor.fetchone.return_value = (0, 0, 0, 0, None)
    assert reader(service()._bindings["slack"].lifecycle.snapshot) is None


def test_active_progress_renders_checkpoints_and_refresh_on_both_pages_without_state_write():
    reader = Mock(return_value=SourceSyncProgress(4, 2, 4, 9, None))
    controller = active_service(reader)
    detail = controller.get_source("slack")
    assert detail is not None
    for rendered in (
        SourceOnboardingAdminHttpApp._source_page(detail, "csrf"),
        SourceOnboardingAdminHttpApp._secure_mounted_response(
            SourceOnboardingAdminHttpResponse(
                200,
                {"Content-Type": "text/html"},
                b"<html><head></head><body><h1>Connected</h1></body></html>",
            ),
            source=detail,
        ).body.decode(),
    ):
        assert "2 of 4 resource cycles complete" in rendered
        assert "Live resources registered: 4" in rendered
        assert "Checkpoint advances: 9" in rendered
        assert "Refresh progress" in rendered
        assert "managed worker automatically" in rendered
        assert "normalized document counts" in rendered
    assert controller._bindings["slack"].lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert reader.call_args.args[0].installation_generation == 3


def test_progress_failure_is_safe_and_setup_does_not_query_checkpoints():
    reader = Mock(side_effect=RuntimeError("private database error"))
    controller = active_service(reader)
    detail = controller.get_source("slack")
    assert detail is not None and detail.status == "Initial sync"
    rendered = SourceOnboardingAdminHttpApp._source_page(detail, "csrf")
    assert "No checkpoint summary available yet" in rendered
    assert "private database" not in rendered
    reader.reset_mock()
    original = service()
    setup = SourceOnboardingAdminService(bindings=original._bindings, sync_progress=reader)
    assert setup.get_source("slack").sync_progress == ()
    reader.assert_not_called()


def test_google_components_query_independent_snapshots_without_activating_other_services():
    from dataclasses import replace

    reader = Mock(return_value=SourceSyncProgress(1, 1, 1, 2, None))
    active = active_service(reader)._bindings["slack"]
    disabled = service()._bindings["slack"].lifecycle
    combined = replace(active, components={"gmail": active.lifecycle, "drive": disabled})
    controller = SourceOnboardingAdminService(
        bindings={"google_workspace": combined}, sync_progress=reader
    )
    detail = controller.get_source("google_workspace")
    assert detail is not None and detail.status == "Partial setup"
    assert [name for name, _ in detail.sync_progress] == ["gmail"]
    assert disabled.snapshot.state is SourceConnectionStateV1.SETUP


def test_code_status_is_generation_scoped_metadata_and_has_no_completion_percentage():
    cursor = Mock()
    cursor.fetchone.side_effect = [
        (0, 0, 0, 0, None),
        (1, 40, 35, 200, 60, 0, 1, 1, 0, None, 0, 0, 0, 0),
    ]
    connection = Mock()
    connection.cursor.return_value = nullcontext(cursor)
    reader = PostgresSourceSyncProgress(
        lambda: nullcontext(connection),
        tenant_id="tenant-A",
        code_connector_installation_id="slack-installation",
    )
    progress = reader(service()._bindings["slack"].lifecycle.snapshot)
    assert progress.code == CodeSyncProgress(1, 40, 35, 200, 60, 0, 1, 1, 0, None)
    query, params = cursor.execute.call_args.args
    assert params == ("tenant-A", "slack-installation", 3)
    assert "connector_installation_id, installation_generation" in query
    assert not any(value in query for value in ("INSERT", "UPDATE", "DELETE", "code_chunks"))
    detail = active_service(lambda _: progress).get_source("slack")
    rendered = SourceOnboardingAdminHttpApp._source_page(detail, "csrf")
    assert "40 files (35 analyzed)" in rendered
    assert "Complete vector indexes: 0" in rendered
    assert "1 queued, 1 running, 0 failed" in rendered
    assert "keeps the completed lexical index available" in rendered
    code_status = rendered.split("<b>GitHub code indexing</b>", 1)[1].split("</li>", 1)[0]
    assert "%" not in code_status


def test_capture_progress_is_visible_before_the_first_index_job_exists():
    cursor = Mock()
    cursor.fetchone.side_effect = [
        (0, 0, 0, 0, None),
        (0, 0, 0, 0, 0, 0, 0, 0, 0, None, 1, 0, 12, 20),
    ]
    connection = Mock()
    connection.cursor.return_value = nullcontext(cursor)
    reader = PostgresSourceSyncProgress(
        lambda: nullcontext(connection),
        tenant_id="tenant-A",
        code_connector_installation_id="slack-installation",
    )
    result = reader(service()._bindings["slack"].lifecycle.snapshot)
    assert result.code.acquiring_captures == 1 and result.code.repositories == 0
    detail = active_service(lambda _: result).get_source("slack")
    rendered = SourceOnboardingAdminHttpApp._source_page(detail, "csrf")
    assert "12 of 20 discovered API steps saved" in rendered
    assert "inventory can still expand" in rendered
