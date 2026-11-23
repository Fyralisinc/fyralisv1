from types import SimpleNamespace

import psycopg
import pytest
from psycopg import errors
from psycopg.pq import Ping

from fyralis.app import source_transport_recovery as recovery
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialRefreshTransientError
from fyralis.connectors.github.errors import (
    GitHubAcquisitionError,
    GitHubAcquisitionUnavailable,
    GitHubRequestBudgetExhausted,
)
from fyralis.connectors.runtime import RawCustodyConflict, RawCustodyError
from fyralis.connectors.runtime.kafka import (
    KafkaAdapterError,
    KafkaTopicDrift,
    KafkaTransportUnavailable,
)
from fyralis.connectors.runtime.s3 import (
    RawObjectIntegrityError,
    RawObjectMissing,
    RawObjectPermissionDenied,
    RawObjectStoreUnavailable,
)


@pytest.mark.parametrize(
    "error",
    [
        SourceOAuthCredentialRefreshTransientError("authorization service unavailable"),
        GitHubAcquisitionUnavailable("provider unavailable"),
        GitHubRequestBudgetExhausted(),
        KafkaTransportUnavailable("timeout"),
        RawObjectStoreUnavailable("unavailable"),
        errors.ConnectionFailure(),
        errors.AdminShutdown(),
        errors.CrashShutdown(),
        errors.CannotConnectNow(),
        errors.TooManyConnections(),
    ],
)
def test_only_known_transient_failures_retry(error: Exception) -> None:
    assert recovery.retryable_source_transport_failure(error)


@pytest.mark.parametrize(
    "error",
    [
        KafkaAdapterError("invalid publication"),
        KafkaTopicDrift("topic drift"),
        RawCustodyError("unknown"),
        RawCustodyConflict("receipt differs"),
        RawObjectIntegrityError("digest differs"),
        RawObjectMissing("missing"),
        RawObjectPermissionDenied("access denied"),
        GitHubAcquisitionError("revoked token"),
        errors.InvalidPassword(),
        errors.lookup("08P01")(),
        errors.lookup("08004")(),
        errors.InsufficientPrivilege(),
        ValueError("stale generation"),
    ],
)
def test_authority_integrity_credentials_and_unknown_failures_do_not_retry(
    error: Exception,
) -> None:
    error.__cause__ = KafkaTransportUnavailable("nested transport failure")
    assert not recovery.retryable_source_transport_failure(error)


@pytest.mark.parametrize(
    "ping,expected",
    [
        (Ping.NO_RESPONSE, True),
        (Ping.REJECT, True),
        (Ping.OK, False),
        (Ping.NO_ATTEMPT, False),
    ],
)
def test_sqlstate_absent_uses_bounded_server_status_not_error_text(
    monkeypatch: pytest.MonkeyPatch, ping: Ping, expected: bool
) -> None:
    seen = []

    def unavailable(_conninfo):  # type: ignore[no-untyped-def]
        raise psycopg.OperationalError("unspecified connect failure")

    monkeypatch.setattr(recovery.psycopg, "connect", unavailable)
    monkeypatch.setattr(
        recovery, "PGconn", SimpleNamespace(ping=lambda value: seen.append(value) or ping)
    )
    assert (
        recovery.retryable_source_transport_failure(
            psycopg.OperationalError("same unspecified connection failure"),
            database_url="postgresql://synthetic@localhost/test",
            connect_timeout=2,
        )
        is expected
    )
    assert len(seen) == 1 and b"connect_timeout=2" in seen[0]
    assert not recovery.retryable_source_transport_failure(psycopg.OperationalError())


def test_broken_connection_to_recovered_server_retries_only_after_same_credential_authentication(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import nullcontext

    seen = []
    monkeypatch.setattr(
        recovery.psycopg, "connect", lambda info: seen.append(info) or nullcontext()
    )
    monkeypatch.setattr(
        recovery, "PGconn", SimpleNamespace(ping=lambda _: pytest.fail("authenticated already"))
    )
    assert recovery.retryable_source_transport_failure(
        psycopg.OperationalError("connection reset"),
        database_url="postgresql://same@localhost/test",
    )
    assert len(seen) == 1 and "same" in seen[0]
    monkeypatch.setattr(
        recovery.psycopg, "connect", lambda _: (_ for _ in ()).throw(errors.InvalidPassword())
    )
    assert not recovery.retryable_source_transport_failure(
        psycopg.OperationalError("connection reset"),
        database_url="postgresql://same@localhost/test",
    )


@pytest.mark.postgres
def test_dropped_established_connection_recovers_when_server_is_accepting(
    postgres_database_url: str,
) -> None:
    import time

    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    from scripts.qualify_local_github_recovery_load import FaultProxy

    settings = conninfo_to_dict(postgres_database_url)
    proxy = FaultProxy((settings["host"], int(settings["port"])))
    dsn = make_conninfo(postgres_database_url, port=proxy.server_address[1])
    connection = psycopg.connect(dsn, connect_timeout=2)
    try:
        assert connection.execute("SELECT 1").fetchone() == (1,)
        proxy.enabled.clear()
        time.sleep(0.25)
        proxy.enabled.set()
        with pytest.raises(psycopg.OperationalError) as failure:
            connection.execute("SELECT 1")
        assert failure.value.sqlstate is None
        assert recovery.retryable_source_transport_failure(
            failure.value, database_url=dsn, connect_timeout=2
        )
    finally:
        proxy.enabled.set()
        connection.close()
        proxy.shutdown()
        proxy.server_close()


@pytest.mark.postgres
def test_accepting_postgres_with_rejected_identity_is_not_a_transport_outage(
    postgres_database_url: str,
) -> None:
    from psycopg.conninfo import make_conninfo

    rejected = make_conninfo(postgres_database_url, user="fyralis_intentionally_missing_principal")
    with pytest.raises(psycopg.OperationalError) as failure:
        psycopg.connect(rejected, connect_timeout=2)
    assert not recovery.retryable_source_transport_failure(
        failure.value, database_url=rejected, connect_timeout=2
    )
