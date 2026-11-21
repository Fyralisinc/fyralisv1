"""Safe Miro GET outages resume the same bounded capture; OAuth ambiguity stays terminal."""

from urllib.error import URLError

import pytest
from pydantic import SecretStr

from fyralis.app.source_activation_supervisor import (
    SourceAcquisitionBindingV1,
    SourceActivationSupervisorV1,
)
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_miro_oauth import MiroOAuthError
from fyralis.app.source_transport_recovery import retryable_source_transport_failure
from fyralis.connectors.http import SourceHttpUnavailable
from fyralis.connectors.miro.native import MiroReadOnlyClientV1, capture_next
from tests.app.test_source_activation_supervisor import Runner, lifecycle
from tests.connectors.test_miro_native import Opener, Run, authority, http_error


class OutageOpener(Opener):
    def open(self, request, *, timeout):
        if type(self.responses[0]) is URLError:
            self.requests.append(request)
            raise self.responses.pop(0)
        return super().open(request, timeout=timeout)


@pytest.mark.parametrize("status,delay", [(429, 10), (503, 4), (None, 4)])
def test_real_read_outage_waits_then_resumes_same_capture_and_peers(status, delay):
    run = Run(authority(enabled=True))
    client = MiroReadOnlyClientV1(run.config, SecretStr("synthetic-token"), sleep=lambda _: None)
    errors = [
        URLError("synthetic outage") if status is None else http_error(status, "10")
        for _ in range(3)
    ]
    client._http._opener = OutageOpener(errors + run.client.responses)
    source = lifecycle(state=SourceConnectionStateV1.HEALTHY)
    peer = lifecycle(state=SourceConnectionStateV1.HEALTHY, generation=9)
    peer_runner = Runner()
    tick = [0.0]

    class Capture:
        def process_once(self, *, on_initial_backfill_complete):
            capture_next(
                run.config,
                run.checkpoints.current,
                client=client,
                objects=run.objects,
                reader=run.objects,
                broker=run.broker,
                checkpoints=run.checkpoints,
                current_authority=lambda: run.config,
            )

    supervisor = SourceActivationSupervisorV1(
        [
            SourceAcquisitionBindingV1(source, Capture()),
            SourceAcquisitionBindingV1(peer, peer_runner),
        ],
        monotonic=lambda: tick[0],
    )
    supervisor.process_once()
    assert source.snapshot.state is SourceConnectionStateV1.HEALTHY
    assert run.checkpoints.current == run.initial and run.broker.publish_count == 0
    tick[0] = delay - 0.001
    supervisor.process_once()
    assert len(client._http._opener.requests) == 3 and peer_runner.calls == 2
    tick[0] = delay
    for _ in range(4):
        supervisor.process_once()
    assert source.snapshot.state is SourceConnectionStateV1.HEALTHY
    assert run.checkpoints.current.kind == "done" and run.broker.publish_count == 4
    assert len(client._http._opener.requests) == 7


@pytest.mark.parametrize("status", [400, 401, 403, 404, 410])
def test_auth_authority_and_cursor_errors_remain_fenced_without_advancing(status):
    run = Run(authority(enabled=True))
    client = MiroReadOnlyClientV1(run.config, SecretStr("synthetic-token"), sleep=lambda _: None)
    client._http._opener = Opener([http_error(status)])
    source = lifecycle(state=SourceConnectionStateV1.HEALTHY)

    class Capture:
        def process_once(self, *, on_initial_backfill_complete):
            capture_next(
                run.config,
                run.checkpoints.current,
                client=client,
                objects=run.objects,
                reader=run.objects,
                broker=run.broker,
                checkpoints=run.checkpoints,
                current_authority=lambda: run.config,
            )

    supervisor = SourceActivationSupervisorV1([SourceAcquisitionBindingV1(source, Capture())])
    supervisor.process_once()
    assert source.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
    assert supervisor.process_once() == 0
    assert run.checkpoints.current == run.initial and run.broker.publish_count == 0


def test_nested_read_failure_cannot_make_one_use_oauth_exchange_retryable():
    error = MiroOAuthError("Ambiguous one-use exchange; authorize again")
    error.__cause__ = SourceHttpUnavailable("nested read only")
    assert not retryable_source_transport_failure(error)
