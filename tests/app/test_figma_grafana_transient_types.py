"""Source wrappers preserve retry authority without weakening credential failures."""

from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from fyralis.app.source_transport_recovery import retryable_source_transport_failure
from fyralis.connectors.figma import FigmaError, FigmaRetryLater
from fyralis.connectors.grafana import client as grafana
from fyralis.connectors.grafana.errors import GrafanaAcquisitionError
from fyralis.connectors.http import (
    SourceAuthenticationError,
    SourceHttpUnavailable,
    SourceRuntimeCredentialV1,
)


def test_figma_retry_type_retains_source_cleanup_and_shared_retry_authority():
    error = FigmaRetryLater("bounded provider outage")
    assert isinstance(error, FigmaError)
    assert retryable_source_transport_failure(error)


def test_grafana_current_read_preserves_shared_retry_deadline():
    result = grafana.GrafanaReadOnlyClientV1._safe_error(
        SourceHttpUnavailable("bounded outage", retry_after_seconds=7)
    )
    assert isinstance(result, GrafanaAcquisitionError)
    assert retryable_source_transport_failure(result)
    assert result.retry_after_seconds == 7


def test_grafana_discovery_preserves_same_retry_type(monkeypatch):
    def unavailable(*args, **kwargs):
        raise SourceHttpUnavailable("bounded outage", retry_after_seconds=7)

    monkeypatch.setattr(
        grafana, "SourceHttpClient", lambda **kwargs: SimpleNamespace(get=unavailable)
    )
    with pytest.raises(SourceHttpUnavailable) as caught:
        grafana.GrafanaReadOnlyClientV1.discover_installation(
            base_url="https://grafana.example",
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic-fixture-token")),
        )
    assert caught.value.retry_after_seconds == 7


def test_source_authentication_errors_are_still_terminal():
    assert not retryable_source_transport_failure(FigmaError("credential rejected"))
    error = grafana.GrafanaReadOnlyClientV1._safe_error(SourceAuthenticationError("rejected"))
    assert not retryable_source_transport_failure(error)
