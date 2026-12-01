import json

import pytest

from fyralis.app.embedding_receipts import EmbeddingReceipts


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


@pytest.mark.parametrize("failure", [KeyboardInterrupt, SystemExit])
def test_embedding_cancellation_remains_charged_on_explicit_legal_restart(tmp_path, failure):
    class Interrupted(Transport):
        def embed(self, texts):
            raise failure("cancelled")

    path = tmp_path / "ledger"
    first = EmbeddingReceipts(Interrupted(), path, calls=2)
    with pytest.raises(failure):
        first.embed(("known input",))
    assert json.loads((path / "usage.json").read_text()) == {
        "physical_calls": 1,
        "input_bytes": len(b"known input"),
    }
    assert json.loads((path / "call-0001-failure.json").read_text())["error"] == failure.__name__
    first.close()
    resumed = EmbeddingReceipts(Transport(), path, calls=2, resume=True)
    assert resumed.embed(("next legal input",)) == ((1.0, 0.0),)
    assert resumed._calls == 2
    with pytest.raises(RuntimeError, match="exhausted"):
        resumed.embed(("cannot reset",))
    resumed.close()


@pytest.mark.parametrize("failure", [KeyboardInterrupt, RuntimeError, None])
def test_embedding_receipt_fault_preserves_primary_and_holds_unsettled_restart(
    tmp_path,
    monkeypatch,
    failure,
):
    primary = failure("transport failed") if failure is not None else None
    armed = False

    class Faulted(Transport):
        def embed(self, texts):
            nonlocal armed
            armed = True
            if primary is not None:
                raise primary
            return super().embed(texts)

    path = tmp_path / "ledger"
    ledger = EmbeddingReceipts(Faulted(), path, calls=2)
    save = ledger._save

    def faulted_save(name, value):
        if armed:
            raise OSError("receipt disk unavailable")
        save(name, value)

    monkeypatch.setattr(ledger, "_save", faulted_save)
    with pytest.raises(type(primary) if primary is not None else OSError) as caught:
        ledger.embed(("known input",))
    if primary is not None:
        assert caught.value is primary
        assert any("receipt also failed: OSError" in note for note in primary.__notes__)
    assert ledger._calls == 1
    assert json.loads((path / "usage.json").read_text())["physical_calls"] == 1
    ledger.close()
    with pytest.raises(ValueError, match="Unsettled"):
        EmbeddingReceipts(Transport(), path, calls=2, resume=True)
