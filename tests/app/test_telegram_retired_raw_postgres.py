"""Actual raw factory retains failure controls while advancing an obsolete Telegram frame."""

import pytest

from tests.app.test_telegram_native_prethink_postgres import _exercise_telegram_native_boundary


@pytest.mark.postgres
def test_telegram_same_raw_consumer_retired_dlq_lost_ack_then_current_native_ready(
    tmp_path, monkeypatch
):
    _exercise_telegram_native_boundary(tmp_path, monkeypatch, retired_raw=True)
