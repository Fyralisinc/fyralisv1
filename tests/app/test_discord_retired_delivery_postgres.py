"""Same consumer old Discord wire retirement and current successor delivery."""

import pytest

from tests.app.test_discord_native_prethink_postgres import _exercise_discord_native_boundary


@pytest.mark.postgres
@pytest.mark.parametrize("mode", ["pending", "lost_ack"])
def test_discord_same_consumer_retired_normalized_delivery_advances_after_lost_ack(
    tmp_path, monkeypatch, mode
):
    _exercise_discord_native_boundary(tmp_path, monkeypatch, mode)
