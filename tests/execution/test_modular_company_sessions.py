from types import SimpleNamespace

import pytest

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import SourceInstanceId
from fyralis.objects import ObjectRegistry, SourceReferenceInput
from tests.retrieval.conftest import principal
from tests.support.modular_company_sessions import session_person


def test_native_observer_identity_reopens_read_only_without_tool_grants(connection_factory, tenant):
    def runtime(connect):
        evidence = EvidenceLedger(connect)
        return SimpleNamespace(evidence=evidence, objects=ObjectRegistry(connect, evidence))

    def read_only_connect():
        connection = connection_factory()
        connection.execute("SET default_transaction_read_only=on")
        connection.commit()
        return connection

    preparer = principal(tenant)
    read_only = runtime(read_only_connect)
    with pytest.raises(LookupError, match="read-only reopen cannot seed"):
        session_person(read_only_connect, read_only, preparer, reopen=True)
    app = runtime(connection_factory)
    observer = session_person(connection_factory, app, preparer)
    assert observer.principal.principal_id != preparer.principal_id
    assert not observer.principal.compartments
    author = app.objects.resolve_source_reference(
        tenant,
        SourceReferenceInput(
            source_instance_id=SourceInstanceId("modular-session-directory"),
            namespace="author",
            value="observer",
        ),
        observer.principal,
    )
    assert author is not None and author.object_id == observer.actor_object_id
    assert session_person(read_only_connect, read_only, preparer, reopen=True) == observer
    assert session_person(read_only_connect, read_only, preparer) == observer
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM tool_execution.grants").fetchone() == (0,)
