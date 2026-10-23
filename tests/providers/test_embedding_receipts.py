import json

import pytest

from fyralis.providers.embedding_receipts import EmbeddingReceipts


class Transport:
    model_id = "controlled"
    model_digest = "controlled-digest"
    dimensions = 2

    def embed(self, texts):
        return tuple((1.0, 0.0) for _ in texts)


def test_embedding_restart_preserves_history_limits_and_exclusive_ownership(tmp_path):
    path = tmp_path / "ledger"
    first = EmbeddingReceipts(Transport(), path, calls=2)
    first.embed(("first question",))
    before = {p.name: p.read_bytes() for p in path.iterdir()}
    with pytest.raises(BlockingIOError):
        EmbeddingReceipts(Transport(), path, calls=2, resume=True)
    first.close()
    resumed = EmbeddingReceipts(Transport(), path, calls=2, resume=True)
    assert {p.name: p.read_bytes() for p in path.iterdir()} == before
    resumed.embed(("second question",))
    assert (path / "call-0001-request.json").read_bytes() == before["call-0001-request.json"]
    assert json.loads((path / "usage.json").read_text())["physical_calls"] == 2
    with pytest.raises(RuntimeError, match="exhausted"):
        resumed.embed(("third",))
    resumed.close()


def test_embedding_restart_refuses_changed_model_or_allowance_and_unsettled_call(tmp_path):
    path = tmp_path / "ledger"
    first = EmbeddingReceipts(Transport(), path, calls=2)
    first.embed(("first",))
    first.close()
    with pytest.raises(ValueError, match="original allowance/model"):
        EmbeddingReceipts(Transport(), path, calls=3, resume=True)
    (path / "call-0001-response.json").unlink()
    with pytest.raises(ValueError, match="Unsettled"):
        EmbeddingReceipts(Transport(), path, calls=2, resume=True)
    # An explicit settlement repairs the interrupted receipt, never resetting spent usage.
    (path / "call-0001-failure.json").write_text('{"error":"interrupted test call"}')
    resumed = EmbeddingReceipts(Transport(), path, calls=2, resume=True)
    assert resumed._calls == 1
    resumed.close()
