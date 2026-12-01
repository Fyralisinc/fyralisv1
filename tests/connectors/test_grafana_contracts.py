from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.grafana import (
    GrafanaAccessOrExistenceUnknown,
    GrafanaAcquisitionError,
    GrafanaAcquisitionLimitsV1,
    GrafanaApiProfileV1,
    GrafanaAuthenticationError,
    GrafanaCapabilityV1,
    GrafanaInstallationConfigV1,
    GrafanaMalformedResponse,
    GrafanaReadOnlyClientV1,
    GrafanaResourceAudienceV1,
    grafana_authority_digest_v1,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "grafana" / "contracts_v1"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _configuration(base_url: str, **changes: object) -> GrafanaInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "grafana:synthetic",
        "connector_installation_id": "grafana-installation-synthetic",
        "installation_generation": 3,
        "enabled": True,
        "base_url": base_url,
        "credential_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GRAFANA_SERVICE_ACCOUNT_TOKEN"
        ),
        "expected_organization_id": 42,
        "expected_organization_name": "Synthetic Operations",
        "api_profile": GrafanaApiProfileV1.APP_PLATFORM_V1,
        "expected_major_version": 12,
        "api_namespace": "default",
        "selected_folder_uids": ("folder-ops",),
        "selected_dashboard_uids": ("dashboard-checkout",),
        "selected_alert_rule_uids": ("rule-checkout-latency",),
        "limits": GrafanaAcquisitionLimitsV1(page_size=1),
        "http_limits": SourceHttpLimitsV1(max_attempts=1),
    }
    values.update(changes)
    return GrafanaInstallationConfigV1.model_validate(values, strict=True)


@contextmanager
def _mock_grafana(
    routes: dict[str, list[tuple[int, dict[str, str], bytes]]],
) -> Iterator[tuple[str, list[tuple[str, str | None, str | None]]]]:
    requests: list[tuple[str, str | None, str | None]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            requests.append(
                (
                    self.path,
                    self.headers.get("Authorization"),
                    self.headers.get("X-Grafana-Org-Id"),
                )
            )
            response_queue = routes.get(self.path)
            if not response_queue:
                self.send_response(500)
                self.end_headers()
                return
            status, headers, body = response_queue.pop(0)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _app_routes() -> dict[str, list[tuple[int, dict[str, str], bytes]]]:
    return {
        "/api/health": [(200, {}, _fixture("health_v12.json"))],
        "/api/org/": [(200, {}, _fixture("organization.json"))],
        "/apis/folder.grafana.app/v1/namespaces/default/folders?limit=1": [
            (200, {}, _fixture("folders_app_page_1.json"))
        ],
        (
            "/apis/folder.grafana.app/v1/namespaces/default/folders"
            "?limit=1&continue=folder-cursor-2"
        ): [(200, {}, _fixture("folders_app_page_2.json"))],
        "/apis/dashboard.grafana.app/v1/namespaces/default/dashboards?limit=1": [
            (200, {}, _fixture("dashboards_app_page_1.json"))
        ],
        (
            "/apis/dashboard.grafana.app/v1/namespaces/default/dashboards"
            "?limit=1&continue=dashboard-cursor-2"
        ): [(200, {}, _fixture("dashboards_app_page_2.json"))],
        "/api/v1/provisioning/alert-rules": [(200, {}, _fixture("alert_rules.json"))],
    }


def _legacy_routes() -> dict[str, list[tuple[int, dict[str, str], bytes]]]:
    return {
        "/api/health": [(200, {}, _fixture("health_v11.json"))],
        "/api/org/": [(200, {}, _fixture("organization.json"))],
        "/api/folders?limit=2&page=1": [(200, {}, _fixture("folders_legacy_page_1.json"))],
        "/api/folders?limit=2&page=2": [(200, {}, _fixture("folders_legacy_page_2.json"))],
        "/api/search?limit=2&page=1&type=dash-db": [
            (200, {}, _fixture("dashboards_legacy_page_1.json"))
        ],
        "/api/search?limit=2&page=2&type=dash-db": [
            (200, {}, _fixture("dashboards_legacy_page_2.json"))
        ],
        "/api/v1/provisioning/alert-rules": [(200, {}, _fixture("alert_rules.json"))],
    }


def test_installation_discovery_derives_identity_profile_and_cloud_namespace() -> None:
    routes = {
        "/api/health": [(200, {}, _fixture("health_v12.json"))],
        "/api/frontend/settings": [(200, {}, b'{"namespace":"stacks-1906083","other":"ignored"}')],
        "/api/org/": [(200, {}, _fixture("organization.json"))],
    }
    credential = SourceRuntimeCredentialV1(secret=SecretStr("read-only-token"))
    with _mock_grafana(routes) as (base_url, requests):
        server, namespace = GrafanaReadOnlyClientV1.discover_installation(
            base_url=base_url, credential=credential, sleep=lambda _: None
        )

    assert server.organization_id == 42
    assert server.organization_name == "Synthetic Operations"
    assert server.major_version == 12
    assert server.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1
    assert namespace == "stacks-1906083"
    assert requests == [
        ("/api/health", "Bearer read-only-token", None),
        ("/api/frontend/settings", "Bearer read-only-token", None),
        ("/api/org/", "Bearer read-only-token", None),
    ]


def test_installation_is_disabled_strict_and_authority_is_deterministic() -> None:
    config = GrafanaInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="grafana:synthetic",
        connector_installation_id="grafana-installation-synthetic",
        installation_generation=3,
        base_url="https://grafana.example.invalid",
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GRAFANA_SERVICE_ACCOUNT_TOKEN"
        ),
        expected_organization_id=42,
        expected_organization_name="Synthetic Operations",
        api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
        expected_major_version=12,
        selected_dashboard_uids=("dashboard-z", "dashboard-a"),
    )

    assert config.enabled is False
    assert config.selected_dashboard_uids == ("dashboard-a", "dashboard-z")
    assert not hasattr(config, "credential")
    first = grafana_authority_digest_v1(config)
    changed = config.model_copy(update={"installation_generation": 4})
    assert first != grafana_authority_digest_v1(changed)
    assert first == grafana_authority_digest_v1(config.model_copy(update={"enabled": True}))

    values = config.model_dump(mode="python")
    values["unexpected"] = True
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        GrafanaInstallationConfigV1.model_validate(values, strict=True)


def test_resource_audience_is_explicit_selected_and_separate_from_acquisition_authority() -> None:
    operations = GrafanaResourceAudienceV1(
        resource_kind="alert_rule",
        resource_uid="rule-checkout-latency",
        required_compartments=frozenset({"operations"}),
    )
    configuration = _configuration("http://127.0.0.1:43123", resource_audiences=(operations,))
    security = operations.model_copy(update={"required_compartments": frozenset({"security"})})

    assert grafana_authority_digest_v1(configuration) == grafana_authority_digest_v1(
        configuration.model_copy(update={"resource_audiences": (security,)})
    )
    with pytest.raises(ValidationError, match="selected resource"):
        _configuration(
            "http://127.0.0.1:43123",
            resource_audiences=(operations.model_copy(update={"resource_uid": "unselected-rule"}),),
        )
    with pytest.raises(ValidationError, match="cannot be empty"):
        _configuration(
            "http://127.0.0.1:43123",
            organization_annotation_required_compartments=frozenset(),
        )


@pytest.mark.parametrize(
    "base_url",
    [
        "http://grafana.example.invalid",
        "http://localhost:3000",
        "http://10.0.0.4:3000",
        "https://user:secret@grafana.example.invalid",
        "https://grafana.example.invalid/path",
        "https://grafana.example.invalid?token=secret",
    ],
)
def test_base_url_is_exact_https_or_literal_loopback(base_url: str) -> None:
    with pytest.raises(ValidationError, match=r"origin|loopback"):
        _configuration(base_url)


def test_profiles_versions_and_selection_are_explicit() -> None:
    with pytest.raises(ValidationError, match="Grafana 12 or 13"):
        _configuration("http://127.0.0.1:43123", expected_major_version=11)
    with pytest.raises(ValidationError, match="Grafana 11"):
        _configuration(
            "http://127.0.0.1:43123",
            api_profile=GrafanaApiProfileV1.LEGACY_V11,
            expected_major_version=12,
        )
    with pytest.raises(ValidationError, match="selected resource"):
        _configuration(
            "http://127.0.0.1:43123",
            selected_folder_uids=(),
            selected_dashboard_uids=(),
            selected_alert_rule_uids=(),
        )
    with pytest.raises(ValidationError, match="duplicate"):
        _configuration(
            "http://127.0.0.1:43123",
            selected_dashboard_uids=("dashboard-a", "dashboard-a"),
        )
    with pytest.raises(ValidationError, match="String should match pattern"):
        _configuration("http://127.0.0.1:43123", api_namespace="../other-org")


def test_cloud_v13_identity_accepts_nonsemantic_provider_metadata() -> None:
    routes = {
        "/api/health": [(200, {}, _fixture("health_v13_cloud.json"))],
        "/api/org/": [(200, {}, _fixture("organization_cloud.json"))],
    }
    with _mock_grafana(routes) as (base_url, requests):
        result = GrafanaReadOnlyClientV1(
            _configuration(
                base_url,
                expected_major_version=13,
                expected_organization_id=1,
                expected_organization_name="Main Org.",
                api_namespace="stacks-1906083",
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).verify_installation()

    assert result.version == "13.4.0-40000000000"
    assert result.organization_id == 1
    assert [request[0] for request in requests] == ["/api/health", "/api/org/"]


def test_disabled_client_rejects_before_io_and_never_renders_secret() -> None:
    token = "synthetic-grafana-token-never-log"
    credential = SourceRuntimeCredentialV1(secret=SecretStr(token))
    with _mock_grafana({}) as (base_url, requests):
        client = GrafanaReadOnlyClientV1(_configuration(base_url, enabled=False), credential)
        with pytest.raises(GrafanaAcquisitionError, match="disabled"):
            client.discover_selected_resources()

    assert requests == []
    assert token not in repr(client)
    assert token not in credential.model_dump_json()


def test_app_platform_profile_verifies_authority_and_uses_bounded_continuations() -> None:
    token = "synthetic-grafana-token-never-log"
    with _mock_grafana(_app_routes()) as (base_url, requests):
        discovery = GrafanaReadOnlyClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr(token)),
        ).discover_selected_resources()

    assert discovery.server.version == "12.3.0"
    assert discovery.server.organization_id == 42
    assert discovery.server.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1
    assert discovery.capabilities == (
        GrafanaCapabilityV1.ALERT_RULE_INVENTORY,
        GrafanaCapabilityV1.DASHBOARD_INVENTORY,
        GrafanaCapabilityV1.FOLDER_INVENTORY,
    )
    assert len(discovery.capability_digest) == 64
    assert [item.uid for item in discovery.folders] == ["folder-ops", "folder-platform"]
    assert [item.uid for item in discovery.dashboards] == [
        "dashboard-checkout",
        "dashboard-platform",
    ]
    assert [item.uid for item in discovery.alert_rules] == ["rule-checkout-latency"]
    assert discovery.pages == 4
    assert len(requests) == 7
    assert all(item[1] == f"Bearer {token}" for item in requests)
    assert all(item[2] == "42" for item in requests)
    assert all(token not in item[0] for item in requests)


def test_legacy_profile_is_explicit_and_pages_only_legacy_routes() -> None:
    with _mock_grafana(_legacy_routes()) as (base_url, requests):
        discovery = GrafanaReadOnlyClientV1(
            _configuration(
                base_url,
                api_profile=GrafanaApiProfileV1.LEGACY_V11,
                expected_major_version=11,
                limits=GrafanaAcquisitionLimitsV1(page_size=2),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).discover_selected_resources()

    assert discovery.server.version == "11.6.2"
    assert discovery.server.api_profile is GrafanaApiProfileV1.LEGACY_V11
    assert len(discovery.folders) == 3
    assert len(discovery.dashboards) == 3
    assert discovery.pages == 4
    assert not any(path.startswith("/apis/") for path, _, _ in requests)


@pytest.mark.parametrize(
    ("replacement", "match"),
    [
        ({"id": 43, "name": "Other Organization"}, "organization"),
        ({"id": 42, "name": "Other Organization"}, "organization"),
    ],
)
def test_organization_authority_mismatch_fails_closed(
    replacement: dict[str, object], match: str
) -> None:
    routes = _app_routes()
    routes["/api/org/"] = [(200, {}, json.dumps(replacement).encode())]
    with _mock_grafana(routes) as (base_url, _):
        client = GrafanaReadOnlyClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(GrafanaAcquisitionError, match=match):
            client.discover_selected_resources()


def test_version_profile_mismatch_fails_before_inventory() -> None:
    routes = _app_routes()
    routes["/api/health"] = [(200, {}, _fixture("health_v11.json"))]
    with _mock_grafana(routes) as (base_url, requests):
        client = GrafanaReadOnlyClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(GrafanaAcquisitionError, match="version"):
            client.discover_selected_resources()
    assert [item[0] for item in requests] == ["/api/health"]


@pytest.mark.parametrize(
    ("status", "error_type", "match"),
    [
        (401, GrafanaAuthenticationError, "authentication"),
        (403, GrafanaAccessOrExistenceUnknown, "unknown"),
        (404, GrafanaAccessOrExistenceUnknown, "unknown"),
    ],
)
def test_authentication_and_ambiguous_access_fail_without_deletion_claims(
    status: int, error_type: type[Exception], match: str
) -> None:
    routes = _app_routes()
    routes["/api/health"] = [(status, {}, b'{"private":"provider body"}')]
    with _mock_grafana(routes) as (base_url, _):
        client = GrafanaReadOnlyClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(error_type, match=match):
            client.discover_selected_resources()


def test_missing_selected_resource_fails_closed() -> None:
    with _mock_grafana(_app_routes()) as (base_url, _):
        client = GrafanaReadOnlyClientV1(
            _configuration(base_url, selected_dashboard_uids=("dashboard-missing",)),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(GrafanaAcquisitionError, match="selected dashboard"):
            client.discover_selected_resources()


def test_unknown_fields_and_conflicting_duplicates_are_rejected() -> None:
    routes = _app_routes()
    malformed = json.loads(_fixture("organization.json"))
    malformed["credential"] = "must-not-be-accepted"
    routes["/api/org/"] = [(200, {}, json.dumps(malformed).encode())]
    with _mock_grafana(routes) as (base_url, _):
        client = GrafanaReadOnlyClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(GrafanaMalformedResponse, match="organization"):
            client.discover_selected_resources()

    routes = _app_routes()
    duplicate_page = json.loads(_fixture("folders_app_page_2.json"))
    duplicate_page["items"][0] = {
        "apiVersion": "folder.grafana.app/v1",
        "kind": "Folder",
        "metadata": {"name": "folder-ops", "namespace": "default"},
        "spec": {"title": "Conflicting title"},
    }
    routes[
        "/apis/folder.grafana.app/v1/namespaces/default/folders?limit=1&continue=folder-cursor-2"
    ] = [(200, {}, json.dumps(duplicate_page).encode())]
    with _mock_grafana(routes) as (base_url, _):
        client = GrafanaReadOnlyClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(GrafanaMalformedResponse, match="conflicting duplicate"):
            client.discover_selected_resources()

    routes = _legacy_routes()
    routes["/api/folders?limit=2&page=1"] = [(200, {}, b'{"not":"the documented array"}')]
    with _mock_grafana(routes) as (base_url, _):
        client = GrafanaReadOnlyClientV1(
            _configuration(
                base_url,
                api_profile=GrafanaApiProfileV1.LEGACY_V11,
                expected_major_version=11,
                limits=GrafanaAcquisitionLimitsV1(page_size=2),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(GrafanaMalformedResponse, match="malformed JSON"):
            client.discover_selected_resources()


def test_page_and_item_bounds_fail_closed() -> None:
    with _mock_grafana(_app_routes()) as (base_url, _):
        client = GrafanaReadOnlyClientV1(
            _configuration(
                base_url,
                limits=GrafanaAcquisitionLimitsV1(page_size=1, max_pages=1),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(GrafanaAcquisitionError, match="page bound"):
            client.discover_selected_resources()

    routes = _app_routes()
    oversized = json.loads(_fixture("alert_rules.json")) * 2
    routes["/api/v1/provisioning/alert-rules"] = [(200, {}, json.dumps(oversized).encode())]
    with _mock_grafana(routes) as (base_url, _):
        client = GrafanaReadOnlyClientV1(
            _configuration(
                base_url,
                limits=GrafanaAcquisitionLimitsV1(page_size=1, max_alert_rules=1),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(GrafanaMalformedResponse, match="alert-rule bound"):
            client.discover_selected_resources()


def test_rate_limit_retries_without_leaking_body_or_token() -> None:
    routes = _app_routes()
    routes["/api/health"] = [
        (429, {"Retry-After": "0"}, b"synthetic private error body"),
        (200, {}, _fixture("health_v12.json")),
    ]
    with _mock_grafana(routes) as (base_url, requests):
        client = GrafanaReadOnlyClientV1(
            _configuration(
                base_url,
                http_limits=SourceHttpLimitsV1(max_attempts=2),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-secret")),
        )
        result = client.discover_selected_resources()
    assert result.server.version == "12.3.0"
    assert [item[0] for item in requests].count("/api/health") == 2


def test_sanitized_contract_fixtures_are_immutable() -> None:
    expected = dict(
        line.split("  ", 1)
        for line in """\
3ed4a0124851801214cb42c8c9834bd4d4d5274e723074222af4e32b75f5c058  alert_rules.json
c49feb4e49d6caed802d072ad10ff91487f2545bb76e0d04d82f241801c15218  dashboards_app_page_1.json
67f6f99647faf816519ff5b6104496abae8f16fecfb7d0d2ed35df38a9075a3d  dashboards_app_page_2.json
6104eb90de8789a59fc89991fddef971139975310cd374ef24c5f9864c88fc47  dashboards_legacy_page_1.json
65f828f3f935b082bb438ecbfea08a423296e2d0e5cb4e5d99976a4adf39fad3  dashboards_legacy_page_2.json
4549ed97b3e6a548b54dd37ee6db9ffa23159d949ebb7e2b92d966bd4d062d17  folders_app_page_1.json
b0e049079721494bc812f0474bb0d1ba4e1d1fc7214594e9c30513eefc613457  folders_app_page_2.json
5875132893d79f1c0c21b1ba4eebdfe27709b2b3ae48475a5c3f2159899f90ff  folders_legacy_page_1.json
9c236de75994518f10f367e2c29500b81b19429d021bdd139be654aa4a352f40  folders_legacy_page_2.json
7cd13085317f097a8b4c4133057fc822377b01cb12213acdd29e30e2a7e666c6  health_v11.json
ecb88354a85aaf1116d1afba4cdf4b3f5eac87c3b7097040672a5921945d251a  health_v12.json
2a5b76fefce39ef49124c79b196e0d0c2248ae10dc5fbf857a603e389166e784  health_v13_cloud.json
5c810ef98b34284e4d07d65c1bcd7321d22717ca161f6c5b28fee6b911d928e9  organization.json
ab376a52ac1704d91d0be903e4955a5aba4c5c1d2e463ba25f34920f10a1b4da  organization_cloud.json
""".splitlines()
    )
    expected = {name: digest for digest, name in expected.items()}
    actual = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(FIXTURES.glob("*.json"))
    }
    assert actual == expected
