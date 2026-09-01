from pathlib import Path

from scripts import run_signal_semantics_plurality


def test_provider_free_plurality_runner_writes_passing_receipt(tmp_path: Path) -> None:
    result = run_signal_semantics_plurality.main(
        (
            "--provider-free",
            "--artifact-root",
            str(tmp_path),
        )
    )

    receipts = tuple(tmp_path.glob("runs/*/receipt.json"))
    assert result == 0
    assert len(receipts) == 1
    assert '"passed": true' in receipts[0].read_text()


def test_live_plurality_runner_requires_complete_call_cap(tmp_path: Path) -> None:
    try:
        run_signal_semantics_plurality.main(
            (
                "--authorize-live",
                "--call-limit",
                "8",
                "--artifact-root",
                str(tmp_path),
            )
        )
    except SystemExit as error:
        assert error.code == 2
    else:
        raise AssertionError("live runner accepted a call cap below the frozen case count")
