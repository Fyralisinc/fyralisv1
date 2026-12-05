"""Offline Finance spot-check rehearsal on synthetic export bytes."""

import hashlib
import json
import subprocess
import sys

import pytest


@pytest.fixture
def synthetic_exports(tmp_path):
    aged = tmp_path / "synthetic-aged.csv"
    aged.write_text("account,bill,overdue_rupees,days_late\nSYN-ACCOUNT,SYN-BILL,275000.25,21\n")
    allocations = tmp_path / "synthetic-allocations.csv"
    control = tmp_path / "synthetic-control.json"
    finance = {
        "account": "SYN-ACCOUNT",
        "bill": "SYN-BILL",
        "expected_balance": "200000.25",
        "aged_amount_basis": "gross",
        "aged_cutoff": "2026-12-03T17:00:00+05:45",
        "allocations_cutoff": "2026-12-03T17:00:00+05:45",
        "balance_cutoff": "2026-12-03T11:15:00Z",
    }

    def run(**changes):
        control.write_text(json.dumps({**finance, **changes}))
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.check_shaurya_collections_exports",
                "--aged",
                str(aged),
                "--allocations",
                str(allocations),
                "--control",
                str(control),
            ],
            capture_output=True,
            text=True,
            check=False,
        )

    def post(amount, *, account="SYN-ACCOUNT", currency="NPR"):
        allocations.write_text(
            "account,bill,posting,allocated_rupees,currency\n"
            f"{account},SYN-BILL,SYN-POSTING,{amount},{currency}\n"
        )

    post("75000")
    return run, post, aged, allocations


def test_wrong_posting_fails_and_corrected_original_passes(synthetic_exports):
    run, post, aged, allocations = synthetic_exports
    post("70000")
    bad_digest = hashlib.sha256(allocations.read_bytes()).hexdigest()
    result = run()
    assert result.returncode == 1
    assert "does not match the independent Finance balance" in result.stderr
    assert not result.stdout

    post("90000")
    with allocations.open("a") as stream:
        stream.write("SYN-ACCOUNT,SYN-BILL,SYN-REVERSAL,-15000,NPR\n")
    result = run()
    assert result.returncode == 0, result.stderr
    receipt = json.loads(result.stdout)
    assert receipt["aged_sha256"] == hashlib.sha256(aged.read_bytes()).hexdigest()
    assert receipt["allocations_sha256"] == hashlib.sha256(allocations.read_bytes()).hexdigest()
    assert receipt["allocations_sha256"] != bad_digest
    assert receipt["cutoff"] == "2026-12-03T11:15:00+00:00"
    assert receipt["result"] == "pass"
    assert not result.stderr
    assert all(
        item not in result.stdout
        for item in ("SYN-ACCOUNT", "SYN-BILL", "SYN-POSTING", "SYN-REVERSAL", "200000.25")
    )


@pytest.mark.parametrize(
    ("control", "error"),
    [
        ({"aged_amount_basis": "already-net"}, "already includes allocations"),
        ({"allocations_cutoff": "2026-12-03T16:59:59+05:45"}, "cutoffs must identify the same"),
        ({"balance_cutoff": "2026-12-03T11:15:00"}, "require an explicit UTC offset"),
    ],
)
def test_requires_a_gross_basis_and_common_offset_bearing_cutoff(synthetic_exports, control, error):
    run, _, _, _ = synthetic_exports
    result = run(**control)
    assert result.returncode == 1
    assert error in result.stderr
    assert not result.stdout


def test_already_net_amount_cannot_pass_when_incorrectly_declared_gross(synthetic_exports):
    run, _, aged, _ = synthetic_exports
    aged.write_text("account,bill,overdue_rupees,days_late\nSYN-ACCOUNT,SYN-BILL,200000.25,21\n")
    result = run()
    assert result.returncode == 1
    assert "does not match the independent Finance balance" in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(
    ("amount", "posting", "error"),
    [
        ("75000", {"account": "WRONG-ACCOUNT"}, "No matching source row"),
        ("75000", {"currency": "USD"}, "No matching source row"),
        ("0", {}, "use a sample with a positive net NPR allocation"),
    ],
)
def test_sample_needs_a_matched_positive_npr_allocation(synthetic_exports, amount, posting, error):
    run, post, _, _ = synthetic_exports
    post(amount, **posting)
    result = run()
    assert result.returncode == 1
    assert error in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(
    ("payment", "expected_balance", "error"),
    [
        ("280000.25", "-5000", "positive outstanding balance"),
        ("275000.25", "0", "positive outstanding balance"),
        ("-75000", "350000.25", "positive net NPR allocation"),
    ],
)
def test_agreement_alone_does_not_qualify_a_nonpartial_payment(
    synthetic_exports, payment, expected_balance, error
):
    run, post, _, _ = synthetic_exports
    post(payment)
    result = run(expected_balance=expected_balance)
    assert result.returncode == 1
    assert error in result.stderr
    assert not result.stdout


def test_agreement_alone_does_not_qualify_an_invoice_that_is_not_overdue(synthetic_exports):
    run, _, aged, _ = synthetic_exports
    aged.write_text("account,bill,overdue_rupees,days_late\nSYN-ACCOUNT,SYN-BILL,275000.25,0\n")
    result = run()
    assert result.returncode == 1
    assert "overdue invoice" in result.stderr
    assert not result.stdout
