import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from psycopg import sql
from pydantic import ValidationError

from fyralis.app.github_pull_code_admission import (
    GitHubPullCodeAdmissionActionV1,
    GitHubPullCodeAdmissionConflict,
    GitHubPullCodeAdmissionPermissionV1,
    GitHubPullCodeAdmissionReasonV1,
    PostgresGitHubPullCodeAdmissionStoreV1,
    derive_github_pull_code_admission_command_v1,
    github_pull_code_admission_identity_v1,
)
from fyralis.app.github_pull_code_identity import (
    GitHubPullCodeOidcConfigV1,
    GitHubPullCodeOidcTenantBindingV1,
    OidcAuthenticationError,
    OidcJwksV1,
    OidcRsaJwkV1,
    authenticate_github_pull_code_caller_v1,
)
from fyralis.app.github_pull_code_runtime import (
    GitHubPullCodeGovernedDecisionServiceV1,
    GitHubPullCodeOidcDecisionServiceV1,
    GitHubPullCodePostgresRuntimeConfigV1,
    compose_github_pull_code_postgres_runtime_v1,
)
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from tests.app.test_github_pull_code_governance import _authority
from tests.app.test_github_pull_code_oidc_identity import (
    AUDIENCE,
    ISSUER,
    NOW,
    _b64url,
    _claims,
    _token,
)
from tests.app.test_github_pull_code_runtime import _Bomb, _write_contract
from tests.app.test_github_pull_file_query import (
    _code_authority,
    _composition,
    _FileReader,
    _principal,
    _sealed,
)
from tests.connectors.test_github_acquisition_runtime import authority
from tests.connectors.test_github_normalization_adapter import trusted


def _caller(*, principal_id: str = "operator-synthetic") -> PrincipalContext:
    return PrincipalContext(
        tenant_id=TenantId("tenant-synthetic"),
        principal_id=PrincipalId(principal_id),
        policy_version=91,
    )


def _artifacts(tmp_path: Path):  # type: ignore[no-untyped-def]
    custody, receipt = _sealed(tmp_path, include_additions=True)
    composition = _composition("a" * 40)
    composition_path = tmp_path / "composition.json"
    _write_contract(composition_path, composition)
    identity = github_pull_code_admission_identity_v1(receipt, composition)
    configuration = GitHubPullCodePostgresRuntimeConfigV1(
        enabled=True,
        custody_root=tmp_path / "capture-777",
        composition_receipt_path=composition_path,
        repository_id=501,
        pull_number=94,
        per_file_chunk_limit=2,
        total_chunk_limit=4,
    )
    return custody, composition, identity, configuration


def _admit(identity, connection_factory):  # type: ignore[no-untyped-def]
    decision_authority = _authority()
    command = derive_github_pull_code_admission_command_v1(
        identity,
        authority=decision_authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_decision_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )
    service = GitHubPullCodeGovernedDecisionServiceV1(
        connection_factory,
        authority_reader=lambda: decision_authority,
    )
    return service, service.decide(identity, command, caller=_caller())


@contextmanager
def _least_privilege_connections(postgres_database_url: str):  # type: ignore[no-untyped-def]
    suffix = uuid.uuid4().hex[:12]
    reader_role = f"github_pull_code_reader_{suffix}"
    writer_role = f"github_pull_code_writer_{suffix}"
    password = "synthetic-gh-j19"
    database_name = postgres_database_url.rsplit("/", 1)[1]
    with psycopg.connect(postgres_database_url, autocommit=True) as admin:
        admin.execute(
            sql.SQL("REVOKE CONNECT, TEMPORARY ON DATABASE {} FROM PUBLIC").format(
                sql.Identifier(database_name)
            )
        )
        for role in (reader_role, writer_role):
            admin.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "NOREPLICATION NOBYPASSRLS PASSWORD {}"
                ).format(sql.Identifier(role), sql.Literal(password))
            )
        admin.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(
                sql.Identifier(database_name),
                sql.Identifier(reader_role),
                sql.Identifier(writer_role),
            )
        )
        for role in (reader_role, writer_role):
            admin.execute(
                sql.SQL("GRANT USAGE ON SCHEMA connector_runtime TO {}").format(
                    sql.Identifier(role)
                )
            )
        admin.execute(
            sql.SQL(
                "GRANT SELECT ON connector_runtime.github_pull_code_admission_decisions TO {}"
            ).format(sql.Identifier(reader_role))
        )
        admin.execute(
            sql.SQL(
                "GRANT SELECT, INSERT ON "
                "connector_runtime.github_pull_code_admission_decisions TO {}"
            ).format(sql.Identifier(writer_role))
        )

    def connect_as(role: str):  # type: ignore[no-untyped-def]
        return psycopg.connect(postgres_database_url, user=role, password=password)

    try:
        yield reader_role, writer_role, connect_as
    finally:
        with psycopg.connect(postgres_database_url, autocommit=True) as admin:
            for role in (reader_role, writer_role):
                admin.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
                admin.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))


def test_postgres_composition_is_disabled_without_opening_dependencies() -> None:
    runtime = compose_github_pull_code_postgres_runtime_v1(
        GitHubPullCodePostgresRuntimeConfigV1(),
        connect=_Bomb(),
        acquisition_authority=authority(),
        github_authority_reader=_Bomb(),
        code_authority_reader=_Bomb(),
        code_file_reader=_Bomb(),
    )

    assert runtime.health().status == "disabled"
    with pytest.raises(PermissionError, match="disabled"):
        runtime.query(principal=_principal())


def test_postgres_configuration_requires_complete_absolute_artifacts(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="artifacts"):
        GitHubPullCodePostgresRuntimeConfigV1(enabled=True)
    with pytest.raises(ValidationError, match="absolute"):
        GitHubPullCodePostgresRuntimeConfigV1(
            enabled=True,
            custody_root=Path("relative/custody"),
            composition_receipt_path=tmp_path / "composition.json",
            repository_id=501,
            pull_number=94,
        )
    with pytest.raises(ValidationError, match="postgres_governed_v1"):
        GitHubPullCodePostgresRuntimeConfigV1.model_validate(
            {"admission_backend": "local_file_v1"}, strict=True
        )


def test_governed_decision_service_requires_matching_caller_and_current_authority(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    _, _, identity, _ = _artifacts(tmp_path)
    decision_authority = _authority()
    command = derive_github_pull_code_admission_command_v1(
        identity,
        authority=decision_authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_decision_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )
    service = GitHubPullCodeGovernedDecisionServiceV1(
        connection_factory,
        authority_reader=lambda: decision_authority,
    )

    with pytest.raises(PermissionError, match="caller"):
        service.decide(identity, command, caller=_caller(principal_id="operator-other"))
    with pytest.raises(PermissionError, match="caller"):
        service.decide(
            identity,
            command,
            caller=_caller().model_copy(update={"tenant_id": "tenant-other"}),
        )

    narrowed = decision_authority.model_copy(
        update={"permissions": (GitHubPullCodeAdmissionPermissionV1.REVOKE,)}
    )
    narrowed_service = GitHubPullCodeGovernedDecisionServiceV1(
        connection_factory,
        authority_reader=lambda: narrowed,
    )
    with pytest.raises(PermissionError, match="authority"):
        narrowed_service.decide(identity, command, caller=_caller())


def test_oidc_boundary_injects_only_verified_principal_into_governed_decision(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    _, _, identity, _ = _artifacts(tmp_path)
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = private_key.public_key().public_numbers()
    jwks = OidcJwksV1(
        keys=(
            OidcRsaJwkV1(
                kid="synthetic-key-1",
                n=_b64url(public.n),
                e=_b64url(public.e),
            ),
        )
    )
    oidc = GitHubPullCodeOidcConfigV1(
        enabled=True,
        issuer=ISSUER,
        audience=AUDIENCE,
        tenant_bindings=(
            GitHubPullCodeOidcTenantBindingV1(
                organization_id="org_synthetic_atlas",
                tenant_id=TenantId("tenant-synthetic"),
            ),
        ),
    )
    token = _token(private_key)
    principal = authenticate_github_pull_code_caller_v1(
        token,
        configuration=oidc,
        jwks=jwks,
        now=NOW,
    )
    decision_authority = _authority().model_copy(update={"principal_id": principal.principal_id})
    command = derive_github_pull_code_admission_command_v1(
        identity,
        authority=decision_authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_decision_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )
    requested_key_ids: list[str] = []

    def read_jwks(required_kid: str) -> OidcJwksV1:
        requested_key_ids.append(required_kid)
        return jwks

    service = GitHubPullCodeOidcDecisionServiceV1(
        GitHubPullCodeGovernedDecisionServiceV1(
            connection_factory,
            authority_reader=lambda: decision_authority,
        ),
        configuration=oidc,
        jwks_issuer=ISSUER,
        jwks_reader=read_jwks,
        clock=FrozenClock(datetime.fromtimestamp(NOW, tz=UTC)),
    )

    admitted = service.decide(identity, command, bearer_token=token)
    assert admitted.authority.principal_id == principal.principal_id
    assert requested_key_ids == ["synthetic-key-1"]

    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        service.decide(
            identity,
            command,
            bearer_token=_token(private_key, claims=_claims(aud="wrong")),
        )


def test_oidc_boundary_sanitizes_jwks_reader_failure(tmp_path: Path) -> None:
    _, _, identity, _ = _artifacts(tmp_path)
    decision_authority = _authority()
    command = derive_github_pull_code_admission_command_v1(
        identity,
        authority=decision_authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_decision_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )
    oidc = GitHubPullCodeOidcConfigV1(
        enabled=True,
        issuer=ISSUER,
        audience=AUDIENCE,
        tenant_bindings=(
            GitHubPullCodeOidcTenantBindingV1(
                organization_id="org_synthetic_atlas",
                tenant_id=TenantId("tenant-synthetic"),
            ),
        ),
    )

    def unavailable_jwks() -> OidcJwksV1:
        raise RuntimeError("provider URL and transport detail must not escape")

    service = GitHubPullCodeOidcDecisionServiceV1(
        GitHubPullCodeGovernedDecisionServiceV1(
            _Bomb(),
            authority_reader=lambda: decision_authority,
        ),
        configuration=oidc,
        jwks_issuer=ISSUER,
        jwks_reader=lambda _required_kid: unavailable_jwks(),
        clock=FrozenClock(datetime.fromtimestamp(NOW, tz=UTC)),
    )

    with pytest.raises(OidcAuthenticationError, match="authentication failed") as captured:
        service.decide(identity, command, bearer_token="synthetic.invalid.token")
    assert "provider URL" not in str(captured.value)
    assert captured.value.__cause__ is None


def test_oidc_boundary_rejects_key_reader_from_different_issuer() -> None:
    oidc = GitHubPullCodeOidcConfigV1(
        enabled=True,
        issuer=ISSUER,
        audience=AUDIENCE,
        tenant_bindings=(
            GitHubPullCodeOidcTenantBindingV1(
                organization_id="org_synthetic_atlas",
                tenant_id=TenantId("tenant-synthetic"),
            ),
        ),
    )

    with pytest.raises(ValueError, match="issuer"):
        GitHubPullCodeOidcDecisionServiceV1(
            GitHubPullCodeGovernedDecisionServiceV1(
                _Bomb(),
                authority_reader=_Bomb(),
            ),
            configuration=oidc,
            jwks_issuer="https://other-issuer.invalid/",
            jwks_reader=_Bomb(),
            clock=FrozenClock(datetime.fromtimestamp(NOW, tz=UTC)),
        )


def test_postgres_composition_queries_and_observes_governed_revocation(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    _, _, identity, configuration = _artifacts(tmp_path)
    service, admitted = _admit(identity, connection_factory)
    reader = _FileReader()
    runtime = compose_github_pull_code_postgres_runtime_v1(
        configuration,
        connect=connection_factory,
        acquisition_authority=authority(),
        github_authority_reader=trusted,
        code_authority_reader=_code_authority,
        code_file_reader=reader,
    )

    assert admitted.decision.active is True
    assert runtime.health().status == "admitted"
    assert runtime.query(principal=_principal()).file_query.repository_id == 501
    assert reader.calls

    decision_authority = _authority()
    revoke = derive_github_pull_code_admission_command_v1(
        identity,
        authority=decision_authority,
        action=GitHubPullCodeAdmissionActionV1.REVOKE,
        expected_decision_generation=1,
        reason=GitHubPullCodeAdmissionReasonV1.ACCESS_REVOCATION,
    )
    revoked = service.decide(identity, revoke, caller=_caller())

    assert revoked.decision.active is False
    assert runtime.health().status == "revoked"
    prior_reads = len(reader.calls)
    with pytest.raises(PermissionError, match="not active"):
        runtime.query(principal=_principal())
    assert len(reader.calls) == prior_reads


def test_postgres_composition_sanitizes_database_unavailability(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    _, _, identity, configuration = _artifacts(tmp_path)
    _admit(identity, connection_factory)
    available = True

    def controlled_connect():  # type: ignore[no-untyped-def]
        if not available:
            raise psycopg.OperationalError("synthetic database location must not escape")
        return connection_factory()

    reader = _FileReader()
    runtime = compose_github_pull_code_postgres_runtime_v1(
        configuration,
        connect=controlled_connect,
        acquisition_authority=authority(),
        github_authority_reader=trusted,
        code_authority_reader=_code_authority,
        code_file_reader=reader,
    )
    available = False

    assert runtime.health().status == "unavailable"
    with pytest.raises(GitHubPullCodeAdmissionConflict) as raised:
        runtime.query(principal=_principal())
    assert str(raised.value) == "PostgreSQL pull-code governed admission is unavailable"
    assert not reader.calls


def test_postgres_composition_rejects_legacy_ungoverned_history(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    _, _, identity, configuration = _artifacts(tmp_path)
    PostgresGitHubPullCodeAdmissionStoreV1(connection_factory).decide(
        identity, active=True, expected_decision_generation=0
    )

    with pytest.raises(RuntimeError, match="governed admission"):
        compose_github_pull_code_postgres_runtime_v1(
            configuration,
            connect=connection_factory,
            acquisition_authority=authority(),
            github_authority_reader=trusted,
            code_authority_reader=_code_authority,
            code_file_reader=_FileReader(),
        )


def test_postgres_composition_works_with_exact_local_read_and_writer_privileges(
    tmp_path: Path, postgres_database_url: str
) -> None:
    _, _, identity, configuration = _artifacts(tmp_path)
    with _least_privilege_connections(postgres_database_url) as (
        reader_role,
        writer_role,
        connect_as,
    ):
        decision_authority = _authority()
        command = derive_github_pull_code_admission_command_v1(
            identity,
            authority=decision_authority,
            action=GitHubPullCodeAdmissionActionV1.ADMIT,
            expected_decision_generation=0,
            reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
        )
        service = GitHubPullCodeGovernedDecisionServiceV1(
            lambda: connect_as(writer_role), authority_reader=lambda: decision_authority
        )
        service.decide(identity, command, caller=_caller())
        runtime = compose_github_pull_code_postgres_runtime_v1(
            configuration,
            connect=lambda: connect_as(reader_role),
            acquisition_authority=authority(),
            github_authority_reader=trusted,
            code_authority_reader=_code_authority,
            code_file_reader=_FileReader(),
        )

        assert runtime.health().status == "admitted"
        with connect_as(reader_role) as reader_connection:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                reader_connection.execute(
                    "INSERT INTO connector_runtime.github_pull_code_admission_decisions "
                    "(tenant_id) VALUES ('forbidden')"
                )
            reader_connection.rollback()
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                reader_connection.execute("SELECT * FROM retrieval.code_chunks")
            reader_connection.rollback()
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                reader_connection.execute("CREATE TEMP TABLE forbidden(value integer)")
        with (
            connect_as(writer_role) as writer_connection,
            pytest.raises(psycopg.errors.InsufficientPrivilege),
        ):
            writer_connection.execute("SELECT * FROM retrieval.code_chunks")
        with (
            connect_as(writer_role) as writer_connection,
            pytest.raises(psycopg.errors.InsufficientPrivilege),
        ):
            writer_connection.execute(
                "UPDATE connector_runtime.github_pull_code_admission_decisions SET active = false"
            )
        with (
            connect_as(writer_role) as writer_connection,
            pytest.raises(psycopg.errors.InsufficientPrivilege),
        ):
            writer_connection.execute("CREATE TEMP TABLE forbidden(value integer)")
