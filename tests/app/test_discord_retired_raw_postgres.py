"""Actual raw factory advances one retained consumer after obsolete Discord custody."""

import pytest

from tests.app.test_discord_native_prethink_postgres import _exercise_discord_native_boundary


@pytest.mark.postgres
def test_discord_same_raw_consumer_stale_generation_dlq_lost_ack_then_current_ready(
    tmp_path, monkeypatch
):
    _exercise_discord_native_boundary(tmp_path, monkeypatch, retired_raw=True)
