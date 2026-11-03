from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import ClassVar

from fyralis.connectors.grafana import (
    GrafanaApiProfileV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaServerIdentityV1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
)
from scripts import run_grafana_live_qualification
from tests.ingestion.test_grafana_adapter import _configuration


def _write_configuration(path: Path, *, enabled: bool = True) -> object:
    configuration = _configuration(enabled=enabled)
    path.write_text(configuration.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return configuration


def _page(configuration, kind, resource_id: str, value: object, **changes: object):  # type: ignore[no-untyped-def]
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    values = value["items"] if isinstance(value, dict) else value
    return GrafanaRawPageV1(
        installation_generation=configuration.installation_generation,
        authority_digest=grafana_authority_digest_v1(configuration),
        kind=kind,
        resource_id=resource_id,
        item_count=len(values),
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
        **changes,
    )


class _FakeClient:
    constructed = 0
    fetches: ClassVar[list[str]] = []

    def __init__(self, configuration, credential) -> None:  # type: ignore[no-untyped-def]
        type(self).constructed += 1
        assert credential.secret.get_secret_value() == "synthetic-grafana-token"
        self.configuration = configuration

    def verify_installation(self) -> GrafanaServerIdentityV1:
        return GrafanaServerIdentityV1(
            version="12.2.0",
            major_version=12,
            organization_id=42,
            organization_name="Synthetic Operations",
            api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
        )

    def fetch_folder_page(self, *, cursor: str | None = None) -> GrafanaRawPageV1:
        type(self).fetches.append(f"folders:{cursor}")
        assert cursor is None
        return _page(
            self.configuration,
            GrafanaRawPageKindV1.FOLDERS,
            "folders",
            {
                "apiVersion": "folder.grafana.app/v1",
                "items": [{"metadata": {"name": "folder-ops"}, "spec": {"title": "Operations"}}],
                "kind": "FolderList",
                "metadata": {},
            },
        )

    def fetch_dashboard_page(self, *, cursor: str | None = None) -> GrafanaRawPageV1:
        type(self).fetches.append(f"dashboards:{cursor}")
        assert cursor is None
        return _page(
            self.configuration,
            GrafanaRawPageKindV1.DASHBOARDS,
            "dashboards",
            {
                "apiVersion": "dashboard.grafana.app/v1",
                "items": [
                    {
                        "metadata": {
                            "annotations": {"grafana.app/folder": "folder-ops"},
                            "name": "dashboard-checkout",
                        },
                        "spec": {"title": "Checkout", "uid": "dashboard-checkout"},
                    }
                ],
                "kind": "DashboardList",
                "metadata": {},
            },
        )

    def fetch_alert_rule_page(self) -> GrafanaRawPageV1:
        type(self).fetches.append("alert-rules")
        return _page(
            self.configuration,
            GrafanaRawPageKindV1.ALERT_RULES,
            "alert-rules",
            [
                {
                    "annotations": {
                        "dashboard_uid": "dashboard-checkout",
                        "panel_id": "7",
                    },
                    "condition": "A",
                    "folderUID": "folder-ops",
                    "labels": {"service": "checkout"},
                    "ruleGroup": "checkout",
                    "title": "Checkout latency",
                    "uid": "rule-checkout-latency",
                }
            ],
        )

    def fetch_annotation_page(
        self,
        scope,
        *,
        from_milliseconds: int,
        to_milliseconds: int,  # type: ignore[no-untyped-def]
    ) -> GrafanaRawPageV1:
        type(self).fetches.append(f"annotations:{from_milliseconds}:{to_milliseconds}")
        return _page(
            self.configuration,
            GrafanaRawPageKindV1.ANNOTATIONS,
            grafana_annotation_scope_resource_id_v1(scope),
            [
                {
                    "dashboardUID": "dashboard-checkout",
                    "id": 101,
                    "panelId": 7,
                    "tags": ["deployment"],
                    "text": "Synthetic deployment completed",
                    "time": from_milliseconds + 1,
                    "timeEnd": from_milliseconds + 2,
                    "userId": 7,
                    "userName": "Synthetic Operator",
                }
            ],
            window_from_milliseconds=from_milliseconds,
            window_to_milliseconds=to_milliseconds,
        )


def _arguments(configuration: Path, output: Path) -> list[str]:
    return [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--annotation-from-milliseconds",
        "1793600000000",
        "--annotation-to-milliseconds",
        "1793686400000",
        "--acknowledge-live-read",
    ]


def test_runner_captures_normalizes_and_replays_without_provider(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration_path = tmp_path / "grafana.json"
    _write_configuration(configuration_path)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_GRAFANA_TOKEN", "synthetic-grafana-token")
    monkeypatch.setattr(run_grafana_live_qualification, "GrafanaReadOnlyClientV1", _FakeClient)
    _FakeClient.constructed = 0
    _FakeClient.fetches = []

    assert run_grafana_live_qualification.main(_arguments(configuration_path, output)) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["schema_version"] == "grafana-live-qualification-v1"
    assert receipt["capture"] == {
        "annotation_leaf_pages": 1,
        "annotation_pages": 1,
        "configuration_pages": 3,
        "raw_object_count": 4,
    }
    assert {
        key: receipt["normalized"][key]
        for key in ("alert_rules", "annotations", "dashboards", "folders")
    } == {
        "alert_rules": 1,
        "annotations": 1,
        "dashboards": 1,
        "folders": 1,
    }
    assert len(receipt["normalized"]["semantic_digest"]) == 64
    assert receipt["claims"] == {
        "database_write": False,
        "grafana_write": False,
        "model_egress": False,
        "production_qualified": False,
        "think_activation": False,
    }
    assert "synthetic-grafana-token" not in receipt_bytes.decode()
    assert "Synthetic Operator" not in receipt_bytes.decode()
    assert _FakeClient.constructed == 1
    assert len(_FakeClient.fetches) == 4
    assert "credential_logged=false" in capsys.readouterr().out

    class _ForbiddenClient:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("provider client constructed during replay")

    monkeypatch.setattr(run_grafana_live_qualification, "GrafanaReadOnlyClientV1", _ForbiddenClient)
    monkeypatch.delenv("FYRALIS_GRAFANA_TOKEN")
    replay = _arguments(configuration_path, output)
    replay.remove("--acknowledge-live-read")
    replay.append("--replay-only")
    assert run_grafana_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes


def test_runner_fails_closed_before_provider_without_acknowledgement_or_secret(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "grafana.json"
    _write_configuration(configuration)
    output = tmp_path / "qualification"
    called = False

    class _ForbiddenClient:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            nonlocal called
            called = True

    monkeypatch.setattr(run_grafana_live_qualification, "GrafanaReadOnlyClientV1", _ForbiddenClient)
    command = _arguments(configuration, output)
    command.remove("--acknowledge-live-read")
    assert run_grafana_live_qualification.main(command) == 1
    assert not called
    assert "acknowledged" in capsys.readouterr().err

    command.append("--acknowledge-live-read")
    assert run_grafana_live_qualification.main(command) == 1
    assert not called
    assert "credential reference is unavailable" in capsys.readouterr().err


def test_runner_resumes_completed_resource_without_refetch(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "grafana.json"
    _write_configuration(configuration)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_GRAFANA_TOKEN", "synthetic-grafana-token")

    class _InterruptedClient(_FakeClient):
        def fetch_dashboard_page(self, *, cursor: str | None = None) -> GrafanaRawPageV1:
            raise OSError("synthetic interruption")

    monkeypatch.setattr(
        run_grafana_live_qualification, "GrafanaReadOnlyClientV1", _InterruptedClient
    )
    assert run_grafana_live_qualification.main(_arguments(configuration, output)) == 1
    assert "synthetic interruption" in capsys.readouterr().err

    class _ResumeClient(_FakeClient):
        def fetch_folder_page(self, *, cursor: str | None = None) -> GrafanaRawPageV1:
            raise AssertionError("completed folder capture was fetched again")

    monkeypatch.setattr(run_grafana_live_qualification, "GrafanaReadOnlyClientV1", _ResumeClient)
    assert run_grafana_live_qualification.main(_arguments(configuration, output)) == 0
    assert json.loads((output / "qualification-receipt.json").read_bytes())["capture"] == {
        "annotation_leaf_pages": 1,
        "annotation_pages": 1,
        "configuration_pages": 3,
        "raw_object_count": 4,
    }


def test_runner_rejects_disabled_configuration_and_repository_output(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "grafana.json"
    _write_configuration(configuration, enabled=False)
    monkeypatch.setenv("FYRALIS_GRAFANA_TOKEN", "synthetic-grafana-token")
    assert (
        run_grafana_live_qualification.main(_arguments(configuration, tmp_path / "disabled")) == 1
    )
    assert "disabled" in capsys.readouterr().err

    _write_configuration(configuration)
    repository_output = (
        Path(run_grafana_live_qualification.__file__).resolve().parents[1]
        / ".forbidden-grafana-capture"
    )
    assert run_grafana_live_qualification.main(_arguments(configuration, repository_output)) == 1
    assert "outside the repository" in capsys.readouterr().err
    assert not repository_output.exists()
