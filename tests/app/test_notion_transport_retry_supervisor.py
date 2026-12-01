"""Current source outage types, not generic errors or nested causes, permit retry."""

import pytest

from fyralis.app.source_activation_supervisor import (
    SourceAcquisitionBindingV1,
    SourceActivationSupervisorV1,
)
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_transport_recovery import retryable_source_transport_failure
from fyralis.connectors.http import SourceHttpError, SourceHttpUnavailable
from fyralis.connectors.jira.errors import JiraAcquisitionError, JiraAcquisitionUnavailable
from fyralis.connectors.notion.client import NotionAcquisitionError, NotionAcquisitionUnavailable
from fyralis.connectors.slack.client import SlackAcquisitionError, SlackAcquisitionUnavailable
from tests.app.test_source_activation_supervisor import Runner, lifecycle


@pytest.mark.parametrize(
    "error",
    [
        NotionAcquisitionError("503 unavailable"),
        SourceHttpError("timeout"),
        SourceHttpUnavailable("provider offline"),
        ValueError("authority changed"),
        JiraAcquisitionError("503 unavailable"),
        SlackAcquisitionError("timeout"),
    ],
)
def test_generic_or_nested_outages_cannot_authorize_native_notion_retry(error):
    error.__cause__ = NotionAcquisitionUnavailable("nested only")
    assert not retryable_source_transport_failure(error)


@pytest.mark.parametrize(
    "outage",
    [NotionAcquisitionUnavailable, JiraAcquisitionUnavailable, SlackAcquisitionUnavailable],
)
def test_only_typed_source_outage_preserves_validated_provider_wait_and_other_sources(outage):
    source = lifecycle(state=SourceConnectionStateV1.HEALTHY)
    other = lifecycle(state=SourceConnectionStateV1.HEALTHY, generation=9)
    other_runner = Runner()
    calls = []

    class Notion:
        def process_once(self, *, on_initial_backfill_complete):
            calls.append(True)
            if len(calls) == 1:
                raise outage("rate limited", retry_after_seconds=10)

    tick = [0.0]
    supervisor = SourceActivationSupervisorV1(
        [
            SourceAcquisitionBindingV1(source, Notion()),
            SourceAcquisitionBindingV1(other, other_runner),
        ],
        monotonic=lambda: tick[0],
    )
    supervisor.process_once()
    assert source.snapshot.state is SourceConnectionStateV1.HEALTHY and len(calls) == 1
    tick[0] = 9.999
    supervisor.process_once()
    assert len(calls) == 1 and other_runner.calls == 2
    tick[0] = 10
    supervisor.process_once()
    assert len(calls) == 2 and source.snapshot.state is SourceConnectionStateV1.HEALTHY
