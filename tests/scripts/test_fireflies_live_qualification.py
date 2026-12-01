from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from fyralis.connectors.fireflies import (
    FirefliesAcquisitionLimitsV1,
    FirefliesCoverageModeV1,
    FirefliesInstallationConfigV1,
    FirefliesPrincipalV1,
    FirefliesTranscriptHydrationV1,
    FirefliesTranscriptPageV1,
    FirefliesTranscriptReferenceV1,
    fireflies_transcript_query_digest_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceHttpLimitsV1
from scripts import run_fireflies_live_qualification

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "fireflies" / "contracts_v1"
FROM = datetime(2026, 10, 28, 12, 0, tzinfo=UTC)
TO = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)


def _configuration(path: Path) -> FirefliesInstallationConfigV1:
    configuration = FirefliesInstallationConfigV1(
        tenant_id="tenant-live-synthetic",
        source_instance_id="fireflies:live-synthetic",
        connector_installation_id="fireflies-installation-live-synthetic",
        installation_generation=2,
        enabled=True,
        api_url="https://api.fireflies.ai",
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_FIREFLIES_API_TOKEN"
        ),
        expected_user_id="user-1042",
        coverage_mode=FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE,
        limits=FirefliesAcquisitionLimitsV1(
            page_size=50,
            max_pages=5,
            max_transcripts=100,
            max_requests=200,
        ),
        http_limits=SourceHttpLimitsV1(max_attempts=1),
    )
    path.write_text(configuration.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return configuration


def _arguments(configuration: Path, output: Path) -> list[str]:
    return [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--from-date",
        "2026-10-28T12:00:00Z",
        "--to-date",
        "2026-10-29T12:00:00Z",
        "--acknowledge-live-read",
    ]


class _FakeClient:
    fetches = 0
    hydrations = 0

    def __init__(self, configuration, credential) -> None:  # type: ignore[no-untyped-def]
        assert credential.secret.get_secret_value() == "synthetic-fireflies-token"
        self.configuration = configuration

    def verify_principal(self) -> FirefliesPrincipalV1:
        return FirefliesPrincipalV1(
            user_id="user-1042",
            name="Synthetic Owner",
            email="owner@example.test",
            is_admin=False,
        )

    def fetch_transcript_page(
        self, *, from_date: datetime, to_date: datetime, skip: int
    ) -> FirefliesTranscriptPageV1:
        type(self).fetches += 1
        assert (from_date, to_date, skip) == (FROM, TO, 0)
        raw = b'{"data":{"transcripts":[{"date":1793214000000,"id":"meeting-synthetic-001"}]}}'
        return FirefliesTranscriptPageV1(
            installation_generation=2,
            from_date=from_date,
            to_date=to_date,
            request_skip=skip,
            next_skip=None,
            complete=True,
            transcripts=(
                FirefliesTranscriptReferenceV1(
                    transcript_id="meeting-synthetic-001",
                    created_at_milliseconds=1793214000000,
                ),
            ),
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        )

    def parse_transcript_page(
        self, raw_response: bytes, *, from_date: datetime, to_date: datetime, skip: int
    ) -> FirefliesTranscriptPageV1:
        raise AssertionError("runner must use the custody replay contract directly")

    def hydrate_transcript(
        self, reference: FirefliesTranscriptReferenceV1
    ) -> FirefliesTranscriptHydrationV1:
        type(self).hydrations += 1
        raw = (FIXTURES / "transcript_full.json").read_bytes()
        return FirefliesTranscriptHydrationV1(
            installation_generation=2,
            transcript_id=reference.transcript_id,
            discovered_created_at_milliseconds=reference.created_at_milliseconds,
            query_digest=fireflies_transcript_query_digest_v1(),
            variables={"transcriptId": reference.transcript_id},
            provider_response=raw,
            provider_response_digest=hashlib.sha256(raw).hexdigest(),
        )


def _provider_response_with_unavailable_sentences(
    *, transcript_id: str, summary_status: str = "skipped", summary: object = None
) -> bytes:
    value = json.loads((FIXTURES / "transcript_full.json").read_bytes())
    transcript = value["data"]["transcript"]
    transcript["id"] = transcript_id
    transcript["sentences"] = None
    transcript["summary"] = summary
    transcript["meeting_info"]["summary_status"] = summary_status
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


class _OneAvailableOneSkippedClient(_FakeClient):
    def fetch_transcript_page(
        self, *, from_date: datetime, to_date: datetime, skip: int
    ) -> FirefliesTranscriptPageV1:
        type(self).fetches += 1
        assert (from_date, to_date, skip) == (FROM, TO, 0)
        raw = (
            b'{"data":{"transcripts":['
            b'{"date":1793214000000,"id":"meeting-synthetic-001"},'
            b'{"date":1793214000000,"id":"meeting-synthetic-002"}]}}'
        )
        return FirefliesTranscriptPageV1(
            installation_generation=2,
            from_date=from_date,
            to_date=to_date,
            request_skip=skip,
            next_skip=None,
            complete=True,
            transcripts=tuple(
                FirefliesTranscriptReferenceV1(
                    transcript_id=transcript_id,
                    created_at_milliseconds=1793214000000,
                )
                for transcript_id in ("meeting-synthetic-001", "meeting-synthetic-002")
            ),
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        )

    def hydrate_transcript(
        self, reference: FirefliesTranscriptReferenceV1
    ) -> FirefliesTranscriptHydrationV1:
        type(self).hydrations += 1
        if reference.transcript_id == "meeting-synthetic-001":
            raw = (FIXTURES / "transcript_full.json").read_bytes()
        else:
            raw = _provider_response_with_unavailable_sentences(
                transcript_id=reference.transcript_id
            )
        return FirefliesTranscriptHydrationV1(
            installation_generation=2,
            transcript_id=reference.transcript_id,
            discovered_created_at_milliseconds=reference.created_at_milliseconds,
            query_digest=fireflies_transcript_query_digest_v1(),
            variables={"transcriptId": reference.transcript_id},
            provider_response=raw,
            provider_response_digest=hashlib.sha256(raw).hexdigest(),
        )


def test_runner_custodies_normalizes_and_replays_without_provider(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "fireflies.json"
    _configuration(configuration)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_FIREFLIES_API_TOKEN", "synthetic-fireflies-token")
    monkeypatch.setattr(
        run_fireflies_live_qualification,
        "FirefliesGraphQLClientV1",
        _FakeClient,
    )
    _FakeClient.fetches = 0
    _FakeClient.hydrations = 0

    assert run_fireflies_live_qualification.main(_arguments(configuration, output)) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["schema_version"] == "fireflies-live-qualification-v1"
    assert receipt["capture"] == {
        "discovery_pages": 1,
        "raw_object_count": 2,
        "transcripts": 1,
    }
    assert receipt["normalized"]["meetings"] == 1
    assert receipt["normalized"]["sentences"] > 0
    assert receipt["normalized"]["transcript_sections"] > 0
    assert receipt["normalized"]["provider_analysis_documents"] == 1
    assert receipt["normalized"]["skipped"] == 0
    assert receipt["normalization_dispositions"] == []
    assert receipt["claims"] == {
        "database_write": False,
        "fireflies_write": False,
        "model_egress": False,
        "production_qualified": False,
        "think_activation": False,
    }
    assert "synthetic-fireflies-token" not in receipt_bytes.decode()
    assert "Synthetic Owner" not in receipt_bytes.decode()
    assert "owner@example.test" not in receipt_bytes.decode()
    assert len(tuple((output / "normalized").glob("*.json"))) == 1
    assert _FakeClient.fetches == _FakeClient.hydrations == 1
    assert "credential_logged=false" in capsys.readouterr().out

    class _ForbiddenClient:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("provider client constructed during replay")

    monkeypatch.setattr(
        run_fireflies_live_qualification,
        "FirefliesGraphQLClientV1",
        _ForbiddenClient,
    )
    monkeypatch.delenv("FYRALIS_FIREFLIES_API_TOKEN")
    replay = [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--from-date",
        "2026-10-28T12:00:00Z",
        "--to-date",
        "2026-10-29T12:00:00Z",
        "--replay-only",
    ]
    assert run_fireflies_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes


def test_runner_parks_exact_skipped_unavailable_record_and_replays_disposition(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "fireflies.json"
    _configuration(configuration)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_FIREFLIES_API_TOKEN", "synthetic-fireflies-token")
    monkeypatch.setattr(
        run_fireflies_live_qualification,
        "FirefliesGraphQLClientV1",
        _OneAvailableOneSkippedClient,
    )
    _OneAvailableOneSkippedClient.fetches = 0
    _OneAvailableOneSkippedClient.hydrations = 0

    assert run_fireflies_live_qualification.main(_arguments(configuration, output)) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["capture"]["transcripts"] == 2
    assert receipt["normalized"]["meetings"] == 1
    assert receipt["normalized"]["skipped"] == 1
    assert receipt["normalization_dispositions"] == [
        {
            "reason": "sentences_unavailable_summary_skipped",
            "resource_digest": hashlib.sha256(b"meeting-synthetic-002").hexdigest(),
            "status": "skipped",
        }
    ]
    assert len(tuple((output / "normalized").glob("*.json"))) == 1
    assert "meeting-synthetic-002" not in receipt_bytes.decode()
    assert "Synthetic Meeting" not in receipt_bytes.decode()
    assert _OneAvailableOneSkippedClient.fetches == 1
    assert _OneAvailableOneSkippedClient.hydrations == 2
    assert "discovered=2 normalized=1 skipped=1" in capsys.readouterr().out

    class _ForbiddenClient:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("provider client constructed during replay")

    monkeypatch.setattr(
        run_fireflies_live_qualification,
        "FirefliesGraphQLClientV1",
        _ForbiddenClient,
    )
    monkeypatch.delenv("FYRALIS_FIREFLIES_API_TOKEN")
    replay = _arguments(configuration, output)
    replay.remove("--acknowledge-live-read")
    replay.append("--replay-only")
    assert run_fireflies_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes


def test_runner_rejects_other_null_sentences_combinations(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "fireflies.json"
    _configuration(configuration)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_FIREFLIES_API_TOKEN", "synthetic-fireflies-token")

    class _ProcessedNullSentencesClient(_FakeClient):
        def hydrate_transcript(
            self, reference: FirefliesTranscriptReferenceV1
        ) -> FirefliesTranscriptHydrationV1:
            raw = _provider_response_with_unavailable_sentences(
                transcript_id=reference.transcript_id,
                summary_status="processed",
            )
            return FirefliesTranscriptHydrationV1(
                installation_generation=2,
                transcript_id=reference.transcript_id,
                discovered_created_at_milliseconds=reference.created_at_milliseconds,
                query_digest=fireflies_transcript_query_digest_v1(),
                variables={"transcriptId": reference.transcript_id},
                provider_response=raw,
                provider_response_digest=hashlib.sha256(raw).hexdigest(),
            )

    monkeypatch.setattr(
        run_fireflies_live_qualification,
        "FirefliesGraphQLClientV1",
        _ProcessedNullSentencesClient,
    )
    assert run_fireflies_live_qualification.main(_arguments(configuration, output)) == 1
    assert "invalid unavailable Fireflies transcript disposition" in capsys.readouterr().err


def test_runner_fails_before_provider_without_acknowledgement_or_credential(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "fireflies.json"
    _configuration(configuration)
    called = False

    class _ForbiddenClient:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            nonlocal called
            called = True

    monkeypatch.setattr(
        run_fireflies_live_qualification,
        "FirefliesGraphQLClientV1",
        _ForbiddenClient,
    )
    command = _arguments(configuration, tmp_path / "qualification")
    command.remove("--acknowledge-live-read")
    assert run_fireflies_live_qualification.main(command) == 1
    assert not called
    assert "acknowledged" in capsys.readouterr().err

    command.append("--acknowledge-live-read")
    assert run_fireflies_live_qualification.main(command) == 1
    assert not called
    assert "credential reference is unavailable" in capsys.readouterr().err


def test_runner_resumes_custodied_discovery_without_refetch(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "fireflies.json"
    _configuration(configuration)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_FIREFLIES_API_TOKEN", "synthetic-fireflies-token")

    class _InterruptedClient(_FakeClient):
        def hydrate_transcript(
            self, reference: FirefliesTranscriptReferenceV1
        ) -> FirefliesTranscriptHydrationV1:
            raise OSError("synthetic interruption")

    _InterruptedClient.fetches = 0
    monkeypatch.setattr(
        run_fireflies_live_qualification,
        "FirefliesGraphQLClientV1",
        _InterruptedClient,
    )
    assert run_fireflies_live_qualification.main(_arguments(configuration, output)) == 1
    assert _InterruptedClient.fetches == 1
    assert "synthetic-fireflies-token" not in capsys.readouterr().err

    class _ResumeClient(_FakeClient):
        def fetch_transcript_page(
            self, *, from_date: datetime, to_date: datetime, skip: int
        ) -> FirefliesTranscriptPageV1:
            raise AssertionError("completed discovery page was fetched again")

    monkeypatch.setattr(
        run_fireflies_live_qualification,
        "FirefliesGraphQLClientV1",
        _ResumeClient,
    )
    assert run_fireflies_live_qualification.main(_arguments(configuration, output)) == 0
    assert json.loads((output / "qualification-receipt.json").read_bytes())["capture"] == {
        "discovery_pages": 1,
        "raw_object_count": 2,
        "transcripts": 1,
    }


def test_runner_rejects_disabled_configuration_and_invalid_window(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    path = tmp_path / "fireflies.json"
    configuration = _configuration(path)
    path.write_text(
        configuration.model_copy(update={"enabled": False}).model_dump_json(),
        encoding="utf-8",
    )
    path.chmod(0o600)
    monkeypatch.setenv("FYRALIS_FIREFLIES_API_TOKEN", "synthetic-fireflies-token")
    assert run_fireflies_live_qualification.main(_arguments(path, tmp_path / "disabled")) == 1
    assert "disabled" in capsys.readouterr().err

    _configuration(path)
    command = _arguments(path, tmp_path / "window")
    command[command.index("2026-10-28T12:00:00Z")] = "2026-10-30T12:00:00Z"
    assert run_fireflies_live_qualification.main(command) == 1
    assert "strictly ordered" in capsys.readouterr().err


def test_runner_rejects_capture_output_inside_repository(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "fireflies.json"
    _configuration(configuration)
    monkeypatch.setenv("FYRALIS_FIREFLIES_API_TOKEN", "synthetic-fireflies-token")
    repository_output = (
        Path(run_fireflies_live_qualification.__file__).resolve().parents[1]
        / ".forbidden-fireflies-capture"
    )
    monkeypatch.chdir(repository_output.parent / "src")

    assert run_fireflies_live_qualification.main(_arguments(configuration, repository_output)) == 1
    assert "outside the repository" in capsys.readouterr().err
    assert not repository_output.exists()
