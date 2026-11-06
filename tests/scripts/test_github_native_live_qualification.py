from types import SimpleNamespace

import pytest

from fyralis.connectors.runtime import KafkaRuntimeConfig
from scripts.run_github_native_live_qualification import (
    _consumer_settings,
    _durable_outcome_counts,
)


def test_live_consumer_survives_bounded_long_acquisition_without_auto_commit() -> None:
    settings = _consumer_settings(
        KafkaRuntimeConfig(
            bootstrap_servers="127.0.0.1:9092",
            client_id="github-live-test",
            security_protocol="PLAINTEXT",
            allow_insecure_plaintext=True,
        ),
        "github-live-group",
    )

    assert settings["max.poll.interval.ms"] == 3_600_000
    assert settings["enable.auto.commit"] is False
    assert settings["enable.auto.offset.store"] is False
    assert settings["auto.offset.reset"] == "latest"


def test_live_qualification_rejects_any_durable_quarantine() -> None:
    with pytest.raises(RuntimeError, match="quarantined"):
        _durable_outcome_counts(
            [
                SimpleNamespace(outcome="EVIDENCE_STORED_PENDING_GROUNDING"),
                SimpleNamespace(outcome="QUARANTINED"),
            ]
        )

    assert _durable_outcome_counts(
        [
            SimpleNamespace(outcome="CONTROL_COMPLETE"),
            SimpleNamespace(outcome="EVIDENCE_STORED_PENDING_GROUNDING"),
        ]
    ) == {
        "CONTROL_COMPLETE": 1,
        "EVIDENCE_STORED_PENDING_GROUNDING": 1,
    }
